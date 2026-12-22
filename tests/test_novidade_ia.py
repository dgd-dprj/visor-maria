"""A novidade gerada por IA (issue #118): checagens, esquema, o modelo (sem chamar a AWS), a gravação e a revisão."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from painel import novidades
from painel.componentes.anuncio import anuncio, eh_anuncio
from painel.dados import banco
from painel.novidades_ia import esquema, gerador, gravar, revisao, tela_de_revisao, varredura

TELAS = ("/notificacoes", "/custos")
BOM: dict[str, Any] = {
    "tipo": "tela",
    "aplicacao": "Visor",
    "selo": "TELA NOVA",
    "titulo": "Tela de teste da novidade",
    "titulo_chamativo": "Veja tudo numa tela só",
    "subtitulo": "Menos cliques para chegar ao que importa.",
    "resumo": "Uma tela reúne tudo o que a equipe consultava em duas.",
    "onde_fica": "No menu, Gestão, Teste.",
    "passos": [{"titulo": "Abra a tela", "descricao": "Clique em Teste no menu."}, {"titulo": "Escolha o mês", "descricao": "Use o filtro do alto."}],
    "legenda_antes_depois": "Antes eram duas telas, agora é uma.",
    "rotulo_do_botao": "Experimente agora",
    "tela": "/custos",
}


# ── Varredura e esquema ──────────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("texto", "problema"),
    [
        ("Fale com ana@exemplo.org", "email"),
        ("CPF 123.456.789-09 da pessoa", "cpf"),
        ("Ligue para (21) 99999-8888", "telefone"),
        ("Máquina 10.0.0.12 fora", "ip"),
        ("Conta 185327115563 da AWS", "conta_aws"),
        ("Chave AKIAABCDEFGHIJKLMNOP", "chave_de_acesso"),
        ("Recebe e-mail do sistema", "hífen"),
    ],
)
def test_a_varredura_pega_dado_pessoal_segredo_e_hifen(texto: str, problema: str) -> None:
    assert any(problema in p for p in varredura.varrer({"resumo": texto}))


def test_texto_limpo_passa_e_o_endereco_do_botao_e_ignorado() -> None:
    assert varredura.varrer({"resumo": "Veja o gasto do mês por aplicação.", "passos": [{"titulo": "Abra", "descricao": "Clique em Custos."}]}) == []
    assert varredura.varrer({"tela": "/gestao/maria-1", "resumo": "ok"}, ignorar=("tela",)) == []


def test_o_esquema_aceita_o_bom_e_recusa_o_ruim() -> None:
    assert esquema.validar(json.dumps(BOM), TELAS)[1] == []
    assert any("tela deve ser" in p for p in esquema.validar({**BOM, "tela": "/outra"}, TELAS)[1])
    assert any("passos" in p for p in esquema.validar({**BOM, "passos": [BOM["passos"][0]]}, TELAS)[1])
    assert any("passa de 60" in p for p in esquema.validar({**BOM, "titulo": "x" * 61}, TELAS)[1])
    assert esquema.validar("isto não é json", TELAS)[1] and esquema.validar([1], TELAS)[1]


# ── O modelo, com um cliente de mentira ───────────────────────────────────────────────────────────────────────


class _Cliente:
    def __init__(self, respostas: list[str]) -> None:
        self.respostas, self.pedidos = respostas, []  # type: list[str], list[dict[str, Any]]

    def converse(self, **pedido: Any) -> dict[str, Any]:
        self.pedidos.append(pedido)
        texto = self.respostas[min(len(self.pedidos), len(self.respostas)) - 1]
        return {"output": {"message": {"content": [{"text": texto}]}}, "usage": {"inputTokens": 100, "outputTokens": 50}}


def _gerar(cliente: _Cliente, antes: bytes | None = b"a") -> gerador.Rascunho:
    return gerador.gerar("Título do PR", "Descrição", "diff", TELAS, antes, b"d", cliente=cliente)


def test_o_modelo_roda_em_sao_paulo_com_retencao_zero_e_esquema_json() -> None:
    cliente = _Cliente([json.dumps(BOM)])
    r = _gerar(cliente)
    pedido = cliente.pedidos[0]
    assert r.problemas == [] and r.tentativas == 1 and (r.tokens_entrada, r.tokens_saida) == (100, 50) and r.regiao == "sa-east-1"
    assert pedido["modelId"] == "global.anthropic.claude-sonnet-5-5" and pedido["projectIdentifier"].startswith("proj_")
    assert pedido["outputConfig"]["textFormat"]["type"] == "json_schema"
    imagens = [b for b in pedido["messages"][0]["content"] if "image" in b]
    assert len(imagens) == 2 and "temperature" not in pedido.get("inferenceConfig", {})


def test_tela_nova_manda_so_o_print_do_depois() -> None:
    cliente = _Cliente([json.dumps(BOM)])
    _gerar(cliente, antes=None)
    assert sum("image" in b for b in cliente.pedidos[0]["messages"][0]["content"]) == 1


def test_resposta_com_problema_volta_ao_modelo_com_o_aviso() -> None:
    ruim = {**BOM, "resumo": "Recebe e-mail com o resumo."}
    cliente = _Cliente([json.dumps(ruim), json.dumps(BOM)])
    r = _gerar(cliente)
    assert r.tentativas == 2 and r.problemas == [] and r.tokens_entrada == 200
    assert "hífen" in json.dumps(cliente.pedidos[1]["messages"][-1], ensure_ascii=False)


def test_sem_conserto_o_rascunho_sai_com_problemas_e_nao_e_gravado(tmp_path: Path) -> None:
    ruim = {**BOM, "resumo": "Escreva para ana@exemplo.org"}
    r = _gerar(_Cliente([json.dumps(ruim)]))
    assert r.tentativas == gerador.TENTATIVAS and r.problemas
    with pytest.raises(ValueError, match="não é gravado"):
        gravar.gravar(r, pr_numero=9001, pr_url="", commit_sha="x", antes=None, depois=b"d", pasta=tmp_path)


# ── Gravar e revisar, no banco de testes ─────────────────────────────────────────────────────────────────────


@pytest.fixture
def rascunho_gravado(tmp_path: Path) -> Iterator[str]:
    r = _gerar(_Cliente([json.dumps(BOM)]))
    entrada = {"titulo_do_pr": "Título do PR", "descricao_do_pr": "Descrição", "trecho": "diff", "telas": list(TELAS)}
    id_, novo = gravar.gravar(
        r,
        pr_numero=9001,
        pr_url="https://github.com/x/y/pull/9001",
        commit_sha="abc",
        antes=b"antes",
        depois=b"depois",
        pasta=tmp_path / "geradas",
        entrada=entrada,
    )
    assert novo
    novidades.esquecer()
    yield gravar.fazer_chave(BOM["titulo"])
    with banco.conectar() as c:
        c.execute("delete from visor.novidades where id = %s::uuid", (id_,))
    novidades.esquecer()


def test_um_pr_gera_um_rascunho_so(rascunho_gravado: str, tmp_path: Path) -> None:
    id_, novo = gravar.gravar(_gerar(_Cliente([json.dumps(BOM)])), pr_numero=9001, pr_url="", commit_sha="abc", antes=None, depois=b"d", pasta=tmp_path)
    assert not novo and id_
    n = novidades.ler_uma(rascunho_gravado)
    assert n is not None and n.status == "rascunho" and sorted(i.papel for i in n.imagens) == ["antes", "depois"]
    assert rascunho_gravado not in {x.chave for x in novidades.ler_do_banco()}  # a equipe não vê rascunho


def test_so_publica_depois_de_revisar_e_cada_passo_entra_no_historico(rascunho_gravado: str) -> None:
    with pytest.raises(revisao.Recusado):
        revisao.publicar(rascunho_gravado, "p")
    revisao.marcar_revisado(rascunho_gravado, "p")
    assert rascunho_gravado not in {x.chave for x in novidades.ler_do_banco()}
    revisao.publicar(rascunho_gravado, "p")
    n = novidades.ler_uma(rascunho_gravado)
    assert n is not None and n.status == "publicado" and rascunho_gravado in {x.chave for x in novidades.ler_do_banco()}
    assert [e.evento for e in revisao.eventos(rascunho_gravado)] == ["gerado", "revisado", "publicado"]
    with pytest.raises(revisao.Recusado):
        revisao.rejeitar(rascunho_gravado, "p")  # publicada não volta


def test_rejeitado_nao_aparece_e_nao_publica(rascunho_gravado: str) -> None:
    revisao.rejeitar(rascunho_gravado, "p")
    with pytest.raises(revisao.Recusado):
        revisao.publicar(rascunho_gravado, "p")
    assert rascunho_gravado not in {x.chave for x in novidades.ler_do_banco()}


def test_quem_agiu_nunca_e_o_email() -> None:
    assert "@" not in revisao.quem_agiu("ana@exemplo.org") and revisao.quem_agiu("local") == "local"


def _textos(no: Any) -> str:
    return json.dumps(no.to_plotly_json() if hasattr(no, "to_plotly_json") else no, default=lambda o: o.to_plotly_json(), ensure_ascii=False)


def test_o_anuncio_tem_capa_slider_passos_e_botao(rascunho_gravado: str) -> None:
    n = novidades.ler_uma(rascunho_gravado)
    assert n is not None and eh_anuncio(n)
    texto = _textos(anuncio(n))
    assert "Experimente agora" in texto and "Veja a diferença" in texto and "Passo a passo" in texto and "nov-slider-valor" in texto
    assert "Abra a tela" in texto and "/custos" in texto


def test_a_tela_de_revisao_mostra_estado_checagens_origem_e_historico(rascunho_gravado: str) -> None:
    texto = _textos(tela_de_revisao.layout(rascunho_gravado))
    for esperado in ("Rascunho", "CHECAGENS", "ORIGEM", "#9001", "global.anthropic.claude-sonnet-5-5", "sa-east-1", "HISTÓRICO", "Marcar como revisado"):
        assert esperado in texto, esperado
    assert "Rascunho não encontrado" in _textos(tela_de_revisao.layout("nao-existe"))


# ── A fila Novidades para revisar ─────────────────────────────────────────────────────────────────────────────


def _fila() -> Any:
    import dash

    return next(p for p in dash.page_registry.values() if p["path"] == "/novidades-para-revisar")["layout"].__globals__


def test_a_fila_conta_e_lista_por_status(rascunho_gravado: str) -> None:
    antes = revisao.contagens()
    assert antes["rascunho"] >= 1 and antes["publicado"] >= 37 and revisao.pendentes() == antes["rascunho"]
    linha = next(x for x in revisao.fila("rascunho") if x.chave == rascunho_gravado)
    assert linha.pr_numero == 9001 and linha.verificacoes == (True, True, True, False) and linha.aplicacao == "Visor"
    assert [x.chave for x in revisao.fila("rascunho", busca="9001")] == [rascunho_gravado]
    assert revisao.fila("rascunho", aplicacao="Maria") == [] and revisao.fila("qualquer") == []
    assert revisao.fila("rascunho", mes="2001-01") == []


def test_a_fila_acompanha_o_ciclo_e_a_rejeitada_volta(rascunho_gravado: str) -> None:
    revisao.marcar_revisado(rascunho_gravado, "p")
    assert next(x for x in revisao.fila("revisado") if x.chave == rascunho_gravado).verificacoes[3]
    revisao.rejeitar(rascunho_gravado, "p")
    assert rascunho_gravado in {x.chave for x in revisao.fila("rejeitado")}
    revisao.reabrir(rascunho_gravado, "p")
    linha = next(x for x in revisao.fila("rascunho") if x.chave == rascunho_gravado)
    assert not linha.verificacoes[3]
    assert [e.evento for e in revisao.eventos(rascunho_gravado)] == ["gerado", "revisado", "rejeitado", "reaberto"]
    with pytest.raises(revisao.Recusado):
        revisao.reabrir(rascunho_gravado, "p")  # só a rejeitada volta


def test_a_pagina_da_fila_mostra_abas_lista_e_acoes(rascunho_gravado: str) -> None:
    tela = _fila()
    texto = _textos(tela["layout"]())
    for esperado in ("Novidades para revisar", "VISOR · NOVIDADES DO VISOR · REVISÃO", "fila-busca", "Prints com dados fictícios"):
        assert esperado in texto, esperado
    lista = _textos(tela["montar_lista"](revisao.fila("rascunho"), "rascunho"))
    for esperado in ("#9001", "Abrir revisão", "Publicar (só se revisado)", "Rejeitar", "Abrir o PR", "GERADA EM"):
        assert esperado in lista, esperado
    assert "PUBLICADA EM" in _textos(tela["montar_lista"](revisao.fila("publicado"), "publicado"))
    assert "Nenhuma novidade em rejeitado" in _textos(tela["montar_lista"]([], "rejeitado"))
    abas = _textos(tela["_abas"]("revisado", revisao.contagens()))
    assert all(nome in abas for nome in ("Rascunho", "Revisado", "Rejeitado", "Publicado"))


def test_a_acao_rapida_publica_so_o_revisado_e_grava_o_evento(rascunho_gravado: str) -> None:
    tela = _fila()
    ve = tela["quem_ve"]()
    assert "Não deu" in tela["_agir"]("publicar", rascunho_gravado, ve)  # rascunho ainda não publica
    revisao.marcar_revisado(rascunho_gravado, "p")
    assert tela["_agir"]("publicar", rascunho_gravado, ve) == "Publicada."
    assert [e.evento for e in revisao.eventos(rascunho_gravado)][-1] == "publicado"
    assert tela["_agir"]("apagar", rascunho_gravado, ve) == ""


def test_pendentes_soma_rascunhos_e_revisadas(rascunho_gravado: str) -> None:
    c = revisao.contagens()
    assert revisao.pendentes() == c["rascunho"] + c["revisado"] >= 1


# ── Editar o texto e pedir outra ──────────────────────────────────────────────────────────────────────────────


def _outro(**mudancas: Any) -> dict[str, Any]:
    return {**BOM, "titulo": "Tela de teste, outra versão", "resumo": "Um resumo novo e curto.", **mudancas}


def test_a_primeira_versao_nasce_com_a_novidade(rascunho_gravado: str) -> None:
    v = revisao.versoes(rascunho_gravado)
    assert [(x.numero, x.origem) for x in v] == [(1, "gerada")]
    assert revisao.texto_atual(rascunho_gravado)["titulo"] == BOM["titulo"]


def test_editar_grava_versao_nova_evento_e_pede_nova_revisao(rascunho_gravado: str) -> None:
    revisao.marcar_revisado(rascunho_gravado, "p")
    assert revisao.editar(rascunho_gravado, _outro(), "p", TELAS) == 2
    n = novidades.ler_uma(rascunho_gravado)
    assert n is not None and n.titulo == "Tela de teste, outra versão" and n.status == "rascunho"  # editar uma revisada a devolve a rascunho
    assert n.corpo["capa"]["cta"]["destino"] == "/custos" and n.corpo["antes_depois"]["legenda"] == BOM["legenda_antes_depois"]
    assert [(v.numero, v.origem) for v in revisao.versoes(rascunho_gravado)] == [(1, "gerada"), (2, "editada")]
    ultimo = revisao.eventos(rascunho_gravado)[-1]
    assert ultimo.evento == "editado" and ultimo.detalhe["versao"] == 2 and "resumo" in ultimo.detalhe["campos"]
    with pytest.raises(revisao.Recusado, match="nada mudou"):
        revisao.editar(rascunho_gravado, _outro(), "p", TELAS)


def test_editar_recusa_texto_com_problema_e_nada_muda(rascunho_gravado: str) -> None:
    for ruim, parte in (
        ({"resumo": "Fale com ana@exemplo.org"}, "email"),
        ({"resumo": "Recebe e-mail"}, "hífen"),
        ({"tela": "/nao-existe"}, "tela"),
        ({"passos": [BOM["passos"][0]]}, "passos"),
    ):
        with pytest.raises(revisao.Recusado, match=parte):
            revisao.editar(rascunho_gravado, _outro(**ruim), "p", TELAS)
    assert [v.numero for v in revisao.versoes(rascunho_gravado)] == [1]


def test_publicada_nao_se_edita(rascunho_gravado: str) -> None:
    revisao.marcar_revisado(rascunho_gravado, "p")
    revisao.publicar(rascunho_gravado, "p")
    with pytest.raises(revisao.Recusado, match="publicado"):
        revisao.editar(rascunho_gravado, _outro(), "p", TELAS)


def test_pedir_outra_guarda_a_versao_anterior_e_usa_o_pedido(rascunho_gravado: str, tmp_path: Path) -> None:
    cliente = _Cliente([json.dumps(_outro(titulo_chamativo="Outra manchete para a tela"))])
    assert revisao.regerar(rascunho_gravado, "mais curto", "p", cliente=cliente, pasta=tmp_path) == 2
    texto = json.dumps([b.get("text", "") for b in cliente.pedidos[0]["messages"][0]["content"]], ensure_ascii=False)
    assert "mais curto" in texto and BOM["titulo_chamativo"] in texto and sum("image" in b for b in cliente.pedidos[0]["messages"][0]["content"]) == 2
    n = novidades.ler_uma(rascunho_gravado)
    assert n is not None and n.corpo["capa"]["titulo_chamativo"] == "Outra manchete para a tela"
    assert [(v.numero, v.origem) for v in revisao.versoes(rascunho_gravado)] == [(1, "gerada"), (2, "regerada")]
    assert revisao.eventos(rascunho_gravado)[-1].detalhe["pedido"] == "mais curto"
    with banco.conectar() as c:
        assert c.execute("select tokens_entrada, tokens_saida from visor.novidades where chave = %s", (rascunho_gravado,)).fetchone() == (
            200,
            100,
        )  # a geração e a outra


def test_pedir_outra_tem_limite_e_recusa_pedido_com_dado_pessoal(rascunho_gravado: str, tmp_path: Path) -> None:
    with pytest.raises(revisao.Recusado, match="email"):
        revisao.regerar(rascunho_gravado, "avise ana@exemplo.org", "p", cliente=_Cliente([json.dumps(BOM)]), pasta=tmp_path)
    with pytest.raises(revisao.Recusado, match="300"):
        revisao.regerar(rascunho_gravado, "x" * 301, "p", cliente=_Cliente([json.dumps(BOM)]), pasta=tmp_path)
    for k in range(revisao.MAXIMO_DE_OUTRAS):
        revisao.regerar(rascunho_gravado, "", "p", cliente=_Cliente([json.dumps(_outro(titulo=f"Tela de teste número {k}"))]), pasta=tmp_path)
    with pytest.raises(revisao.Recusado, match="já foram"):
        revisao.regerar(rascunho_gravado, "", "p", cliente=_Cliente([json.dumps(BOM)]), pasta=tmp_path)


def test_pedir_outra_com_texto_ruim_do_modelo_nao_muda_nada(rascunho_gravado: str, tmp_path: Path) -> None:
    ruim = json.dumps(_outro(resumo="Escreva para ana@exemplo.org"))
    with pytest.raises(revisao.Recusado, match="não acertou"):
        revisao.regerar(rascunho_gravado, "", "p", cliente=_Cliente([ruim]), pasta=tmp_path)
    assert [v.numero for v in revisao.versoes(rascunho_gravado)] == [1]


def test_a_tela_de_revisao_tem_o_editor_e_o_pedir_outra(rascunho_gravado: str) -> None:
    texto = _textos(tela_de_revisao.layout(rascunho_gravado))
    for esperado in (
        "EDITAR O TEXTO",
        "Salvar o texto",
        "PEDIR OUTRA À IA",
        "Pedir outra",
        "Usadas 0 de 5",
        "Versão 1 de 1",
        "ed-passos",
        "Abra a tela | Clique em Teste no menu.",
    ):
        assert esperado in texto, esperado
    revisao.marcar_revisado(rascunho_gravado, "p")
    revisao.publicar(rascunho_gravado, "p")
    assert "não se edita" in _textos(tela_de_revisao.editor(novidades.ler_uma(rascunho_gravado)))  # type: ignore[arg-type]


def test_os_passos_viram_texto_e_voltam() -> None:
    passos = [{"titulo": "Abra", "descricao": "Clique no sino."}, {"titulo": "Leia", "descricao": "Veja o texto."}]
    assert conteudo_dos_passos(passos) == passos


def conteudo_dos_passos(passos: list[dict[str, str]]) -> list[dict[str, str]]:
    from painel.novidades_ia import conteudo

    return conteudo.passos_do_texto(conteudo.passos_em_texto(passos) + "\n\n")


# ── Os rascunhos junto das novidades, com a tag (sino, lista e tabela) ─────────────────────────────────────────


def _notificacoes() -> Any:
    import dash

    return next(p for p in dash.page_registry.values() if p["path"] == "/notificacoes")["layout"].__globals__


def _arvore(no: Any) -> Iterator[Any]:
    yield no
    filhos = getattr(no, "children", None)
    for f in filhos if isinstance(filhos, list) else [filhos] if filhos is not None else []:
        yield from _arvore(f)


def _textos_de(no: Any) -> list[str]:
    return [str(x) for x in _arvore(no) if isinstance(x, str)]


def _como_equipe(monkeypatch: pytest.MonkeyPatch) -> None:
    from painel.componentes.administracao import QuemVe

    monkeypatch.setitem(_notificacoes(), "quem_ve", lambda: QuemVe(False, "a@b", None))


def test_a_administracao_ve_o_rascunho_junto_das_novidades_com_a_tag_e_a_equipe_nao(rascunho_gravado: str, monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _notificacoes()
    com = [n.chave for n in tela["_todas"]()]
    assert rascunho_gravado in com and com.index(rascunho_gravado) == 0  # a mais nova, antes das publicadas do mesmo dia
    achada = next(n for n in tela["_todas"]() if n.chave == rascunho_gravado)
    assert achada.tag_da_revisao == "Revisar" and achada.a_revisar
    _como_equipe(monkeypatch)
    assert rascunho_gravado not in [n.chave for n in tela["_todas"]()]


def test_o_sino_mostra_a_tag_conta_e_leva_a_revisao_so_para_a_administracao(rascunho_gravado: str, monkeypatch: pytest.MonkeyPatch) -> None:
    from painel import notificacoes
    from painel.notificacoes import Marcas

    tela = _notificacoes()
    monkeypatch.setattr(notificacoes, "guarda", lambda: notificacoes.Guarda())
    lista = tela["lista_do_sino"](Marcas())
    item = next(x for x in lista if getattr(x, "href", "") == f"/notificacoes/{rascunho_gravado}/revisao")
    assert "revisar" in item.className.split() and "nao-lida" in item.className.split()
    assert "Revisar" in _textos_de(item) and "@" not in " ".join(_textos_de(item))
    # lida pela pessoa não tira o aviso: ele fica até publicar ou rejeitar
    lida = tela["lista_do_sino"](Marcas((rascunho_gravado,)))
    assert "nao-lida" in next(x for x in lida if getattr(x, "href", "").endswith("/revisao")).className.split()
    com = int(tela["contar_no_sino"](0, 0)[0])
    _como_equipe(monkeypatch)
    sem = int(tela["contar_no_sino"](0, 0)[0])
    assert com == sem + 1


def test_a_tag_vira_publicar_depois_de_revisado_e_o_aviso_some_ao_publicar(rascunho_gravado: str) -> None:
    revisao.marcar_revisado(rascunho_gravado, "p")
    pend = revisao.para_revisar()
    assert [(p.chave, p.tag_da_revisao) for p in pend] == [(rascunho_gravado, "Publicar")]
    assert revisao.pendentes() >= 1
    revisao.publicar(rascunho_gravado, "p")
    assert revisao.para_revisar() == ()


def test_a_lista_e_a_tabela_levam_o_rascunho_a_revisao(rascunho_gravado: str) -> None:
    from painel.notificacoes import Marcas

    tela = _notificacoes()
    n = next(n for n in tela["_todas"]() if n.chave == rascunho_gravado)
    item = tela["_item"](n, False, Marcas(), tela["Exibir"]())
    assert item.href == f"/notificacoes/{rascunho_gravado}/revisao"
    assert "Revisar" in _textos_de(item)
    linha = tela["_linha"](n, Marcas(), tela["Exibir"]())
    textos = " ".join(_textos_de(linha))
    assert "Revisar" in textos and "Marcar como lida" not in textos
    assert tela["_botoes_de_marcar"](n, Marcas())[0].href.endswith("/revisao")


def test_o_painel_de_leitura_nunca_abre_um_rascunho_sozinho(rascunho_gravado: str) -> None:
    tela = _notificacoes()
    todas = list(tela["_todas"]())
    assert todas[0].chave == rascunho_gravado
    assert tela["Exibir"]().painel != "desligado"
    aberta = tela["aberta_da_lista"](tela["Escolha"](), todas, tela["Exibir"]())
    assert aberta is not None and not aberta.a_revisar


def test_o_menu_lateral_tem_o_item_da_fila_e_a_notificacoes_tem_o_atalho(rascunho_gravado: str) -> None:
    from painel.componentes import menu

    assert any(nome == "Novidades para revisar" for nome, *_ in menu.TECNICA)
    assert _fila()["contar_no_menu"](0, "/") == str(revisao.pendentes())
    atalho = _notificacoes()["_atalho_da_fila"]()
    assert atalho and atalho[0].href == "/novidades-para-revisar" and "Fila de revisão" in _textos_de(atalho[0])


def test_o_sino_nao_quebra_com_o_banco_fora(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _notificacoes()

    def fora() -> Any:
        raise banco.BancoIndisponivel("fora")

    monkeypatch.setattr(revisao, "para_revisar", fora)
    assert tela["_todas"]() == ()


def test_o_script_acha_as_telas_pelo_path_mesmo_com_constante() -> None:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    import gerar_novidade

    codigo = 'import dash\nPAGINA = "/x"\ndash.register_page(__name__, path=PAGINA)\ndash.register_page("m", path_template="/x/<c>")\ndash.register_page(__name__, path="/y")\n'
    assert gerar_novidade.enderecos_da_pagina(codigo) == ["/x", "/y"]


def _gravar_com(adm: object, pr: int, tmp_path: Path) -> str:
    conteudo = {**BOM, "titulo": f"Novidade da IA {pr}"} | ({} if adm is None else {"apenas_administracao": adm})
    r = _gerar(_Cliente([json.dumps(conteudo)]))
    id_, novo = gravar.gravar(r, pr_numero=pr, pr_url="", commit_sha="abc", antes=None, depois=b"d", pasta=tmp_path)
    assert novo
    novidades.esquecer()
    return id_


def test_a_ia_decide_se_a_novidade_e_so_da_administracao(tmp_path: Path) -> None:
    ids = {adm: _gravar_com(adm, 9100 + i, tmp_path) for i, adm in enumerate((True, False, None))}
    try:
        for adm, esperado in ((True, "administracao"), (False, "todos"), (None, "todos")):  # sem resposta: para todos
            with banco.conectar() as c:
                assert c.execute("select publico from visor.novidades where id = %s::uuid", (ids[adm],)).fetchone() == (esperado,)
        assert esquema.validar({**BOM, "apenas_administracao": "sim"}, TELAS)[1]
    finally:
        with banco.conectar() as c:
            for id_ in ids.values():
                c.execute("delete from visor.novidades where id = %s::uuid", (id_,))
        novidades.esquecer()
