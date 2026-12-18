"""Notificações (14/12): as novidades do Visor, com lido, não lido e salvo por pessoa, valendo em qualquer computador."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import dash
import pytest

from painel import notificacoes
from painel.notificacoes import Guarda, Marcas
from painel.novidades import NOVIDADES, TIPOS, Novidade
from tests.test_regras_de_texto import _componentes, _props, _textos

# ── O módulo ──────────────────────────────────────────────────────────────────


def test_cada_pessoa_tem_as_suas_marcas_e_elas_voltam_do_servidor() -> None:
    servidor: dict[str, str] = {}
    relogio = [0.0]
    g = Guarda(servidor.get, servidor.__setitem__, lambda: relogio[0])
    notificacoes.marcar_lidos(g, "ana@x", ["a|critico|1"], ["a|critico|1", "b|info|"])
    notificacoes.alternar_salvo(g, "ana@x", "b")
    assert g.marcas("ana@x") == Marcas(("a|critico|1",), ("b",))
    assert g.marcas("bia@x") == Marcas()
    # Outro computador: outra guarda, o mesmo servidor.
    outro = Guarda(servidor.get, servidor.__setitem__)
    assert outro.marcas("ana@x") == Marcas(("a|critico|1",), ("b",))
    notificacoes.marcar_nao_lido(outro, "ana@x", "a|critico|1")
    notificacoes.alternar_salvo(outro, "ana@x", "b")
    # A primeira guarda lê de novo depois do tempo de memória.
    relogio[0] = notificacoes.GUARDAR_NA_MEMORIA_S + 1
    assert g.marcas("ana@x") == Marcas()


def test_o_lido_de_alerta_que_saiu_da_lista_e_esquecido() -> None:
    g = Guarda()
    notificacoes.marcar_lidos(g, "p", ["a", "b"], ["a", "b"])
    notificacoes.marcar_lidos(g, "p", ["c"], ["b", "c"])
    assert g.marcas("p").lidos == ("b", "c")


def test_cabe_no_parametro() -> None:
    muitos = Marcas(tuple(f"recusa:producao:{i:020d}|critico|202612141200" for i in range(200)), tuple(f"s{i}" for i in range(80)))
    cabe = notificacoes.caber(muitos)
    assert len(cabe.para_texto().encode()) <= notificacoes.LIMITE_DO_PARAMETRO
    assert cabe.lidos[-1] == muitos.lidos[-1] and len(cabe.salvos) == notificacoes.MAXIMO_DE_SALVOS


def test_texto_estragado_vira_marcas_vazias() -> None:
    assert notificacoes.de_texto("não é json") == Marcas()
    assert notificacoes.de_texto("[1, 2]") == Marcas()
    assert notificacoes.de_texto('{"lidos": ["a", 3, "a"], "salvos": "x"}') == Marcas(("a",), ())


def test_servidor_fora_nao_derruba_a_tela() -> None:
    def falha(*_: Any) -> Any:
        raise RuntimeError("fora")

    g = Guarda(falha, falha)
    assert g.marcas("p") == Marcas()
    assert notificacoes.alternar_salvo(g, "p", "x") is False


def test_o_nome_do_parametro_nao_mostra_o_email() -> None:
    nome = notificacoes.nome_do_parametro("ana@exemplo.org")
    assert nome.startswith("/visor-maria/notificacoes/") and "ana" not in nome and "exemplo" not in nome


def test_sem_login_a_pessoa_e_local() -> None:
    assert notificacoes.quem() == notificacoes.LOCAL


def test_o_parametro_guarda_codigos_curtos_e_cabe_muito_mais() -> None:
    """14/12: no parâmetro vão códigos de 8 letras, não as chaves inteiras; o formato antigo continua sendo lido."""
    servidor: dict[str, str] = {}
    chaves = [n.chave for n in NOVIDADES]
    g = Guarda(servidor.get, servidor.__setitem__, conhecidas=lambda: chaves)
    notificacoes.marcar_lidos(g, "p", chaves[:3], chaves)
    notificacoes.alternar_salvo(g, "p", chaves[0])
    gravado = servidor["p"]
    assert '"v":2' in gravado and chaves[0] not in gravado and notificacoes.curto(chaves[0]) in gravado
    assert notificacoes.de_texto(gravado, chaves) == Marcas(tuple(chaves[:3]), (chaves[0],))
    # Novidade que saiu da lista some das marcas; o formato antigo (as chaves inteiras) ainda é lido.
    assert notificacoes.de_texto(gravado, chaves[1:]) == Marcas(tuple(chaves[1:3]), ())
    assert notificacoes.de_texto(Marcas((chaves[0],)).para_texto(), chaves) == Marcas((chaves[0],))
    # Os códigos das novidades de hoje não se repetem, e cabem mais de 300 lidas com 50 salvas.
    assert len({notificacoes.curto(c) for c in chaves}) == len(chaves)
    muitas = [f"novidade-{i}" for i in range(400)]
    cabe = notificacoes.caber(Marcas(tuple(muitas), tuple(muitas[:50])), compacto=True)
    assert len(cabe.para_texto(True).encode()) <= notificacoes.LIMITE_DO_PARAMETRO and len(cabe.lidos) > 300


def test_dois_processos_nao_perdem_marca_nem_mostram_a_velha() -> None:
    """A produção roda 2 processos, cada um com a sua memória: a marca de um não pode apagar a do outro."""
    servidor: dict[str, str] = {}
    parado = lambda: 0.0  # noqa: E731  (o tempo de memória nunca passa)
    um, outro = Guarda(servidor.get, servidor.__setitem__, parado), Guarda(servidor.get, servidor.__setitem__, parado)
    assert um.marcas("ana") == outro.marcas("ana") == Marcas()  # os dois guardam "nada" na memória
    notificacoes.marcar_lidos(um, "ana", ["a"], ["a", "b"])
    notificacoes.marcar_lidos(outro, "ana", ["b"], ["a", "b"])
    notificacoes.alternar_salvo(um, "ana", "b")
    assert notificacoes.de_texto(servidor["ana"]) == Marcas(("a", "b"), ("b",))
    # Logo depois de uma marca, a tela lê fresco e vê o que o outro processo gravou.
    assert outro.marcas("ana", fresco=True) == Marcas(("a", "b"), ("b",))


# ── A lista de novidades ──────────────────────────────────────────────────────

ASSETS = Path(__file__).resolve().parents[1] / "src" / "painel" / "assets"


def test_cada_novidade_tem_passo_a_passo_e_foto() -> None:
    chaves = [n.chave for n in NOVIDADES]
    assert len(chaves) == len(set(chaves))
    assert [n.quando for n in NOVIDADES] == sorted((n.quando for n in NOVIDADES), reverse=True)
    for n in NOVIDADES:
        assert n.tipo in TIPOS and n.titulo and n.resumo and n.onde and n.passos and n.tela.startswith("/")
        if n.foto:
            assert n.descricao_da_foto and (ASSETS / "novidades" / n.foto).is_file(), n.foto
    # Novembro e dezembro de 2026, puxados dos PRs do visor-maria (14/12); a maioria com foto.
    assert {n.mes for n in NOVIDADES} >= {"Novembro de 2026", "Dezembro de 2026"}
    assert sum(bool(n.foto) for n in NOVIDADES) > len(NOVIDADES) / 2


DEZ_14 = date(2026, 12, 14)


def _com_foto_e_outra_tela() -> Novidade:
    return next(n for n in NOVIDADES if n.foto and not n.tela.startswith("/notificacoes") and n.tela.split("?")[0] != "/gestao/maria")


def _tela() -> dict[str, Any]:
    return next(p for p in dash.page_registry.values() if p["path"] == "/notificacoes")["layout"].__globals__


def _store(montado: Any, id_: Any) -> Any:
    return next(_props(c)["data"] for c in _componentes(montado) if _props(c).get("id") == id_)


def _com_classe(montado: Any, classe: str) -> list[Any]:
    return [c for c in _componentes(montado) if classe in str(_props(c).get("className", "")).split()]


class _Ctx:
    def __init__(self, triggered_id: Any, valor: int = 1) -> None:
        self.triggered_id = triggered_id
        self.triggered = [{"value": valor}]


# ── A tela Notificações: as últimas e a aberta ──────────────────────────────


def test_o_endereco_antigo_abre_as_notificacoes() -> None:
    import painel.app

    servidor = getattr(painel.app, "server", None) or painel.app.app.server
    # Chama a regra direto: outros testes deixam ganchos de login no servidor compartilhado.
    with servidor.test_request_context("/alertas"):
        resposta = servidor.view_functions["/alertas"]()
    assert resposta.status_code == 301
    assert resposta.headers["Location"].endswith("/notificacoes")


def test_a_tela_mostra_as_ultimas_e_ver_todas_leva_a_tabela(monkeypatch: pytest.MonkeyPatch) -> None:
    """14/12, no modelo do Ícaro: as 8 mais novas e, no fim da lista, "Ver todas as novidades"."""
    tela = _tela()
    monkeypatch.setattr(notificacoes, "guarda", lambda: Guarda())
    montado = tela["layout"]()
    textos = list(_textos(montado))
    assert "Novidades do Visor" in textos and "Últimas novidades" in textos and f"{len(NOVIDADES)} não lidas" in textos
    itens = _com_classe(montado, "alr-item")
    assert len(itens) == tela["ULTIMAS_NA_TELA"] == 8
    assert [_props(i)["id"]["v"] for i in itens] == [n.chave for n in NOVIDADES[:8]]
    link = _com_classe(montado, "nov-ver-todas")[0]
    assert _props(link)["href"] == "/notificacoes/todas" and "ver-historico" in _props(link)["className"]
    assert "Ver todas as novidades" in list(_textos(link))
    assert "Grupo do Telegram: Monitoramento Maria CRC" in textos
    assert not _com_classe(montado, "alr-aba") and not _com_classe(montado, "nov-busca")


def test_o_detalhe_tem_foto_passos_e_os_botoes() -> None:
    tela = _tela()
    n = _com_foto_e_outra_tela()
    montado = tela["corpo"]({"aberta": n.chave}, Marcas((n.chave,), (n.chave,)))
    textos = list(_textos(montado))
    assert n.titulo in textos and "COMO USAR" in textos and "★ Salva" in textos and "Marcar como não lida" in textos
    fotos = [c for c in _componentes(montado) if _props(c).get("alt") == n.descricao_da_foto]
    assert fotos and str(_props(fotos[0])["src"]).endswith(f"novidades/{n.foto}")
    links = [c for c in _componentes(montado) if _props(c).get("href") == n.tela]
    assert links and " ".join(_textos(links[0])).startswith("Ir para ")
    nao_lida = list(_textos(tela["corpo"]({"aberta": n.chave}, Marcas())))
    assert "Marcar como não lida" not in nao_lida and "Marcar como lida" in nao_lida
    sem_foto = next(x for x in NOVIDADES if not x.foto)
    assert not _com_classe(tela["corpo"]({"aberta": sem_foto.chave}, Marcas()), "nov-foto")


def test_ir_para_diz_a_tela_e_some_na_propria_tela() -> None:
    tela = _tela()
    custos = next(n for n in NOVIDADES if n.tela == "/custos")
    assert tela["destino"](custos) == "Ir para Custos"
    propria = next(n for n in NOVIDADES if n.tela.startswith("/notificacoes"))
    assert tela["destino"](propria) is None
    maria = next(n for n in NOVIDADES if n.tela == "/gestao/maria")
    assert tela["destino"](maria) == "Ir para a tela da Maria"
    assert tela["destino"](custos, lambda _: None) == "Ir para a tela"
    textos = list(_textos(tela["corpo"]({"aberta": propria.chave}, Marcas())))
    assert not [x for x in textos if x.startswith("Ir para")]


def test_proxima_nao_lida() -> None:
    tela = _tela()
    a, b, c = NOVIDADES[0], NOVIDADES[1], NOVIDADES[2]
    assert tela["proxima_nao_lida"]([a, b, c], a, Marcas((b.chave,))) is c
    assert tela["proxima_nao_lida"]([a, b, c], c, Marcas()) is a
    assert tela["proxima_nao_lida"]([a, b], a, Marcas((b.chave,))) is None
    assert "Próxima não lida" in list(_textos(tela["corpo"]({"aberta": a.chave}, Marcas((a.chave,)))))
    todas_lidas = Marcas(tuple(n.chave for n in NOVIDADES))
    assert "Próxima não lida" not in list(_textos(tela["corpo"]({"aberta": a.chave}, todas_lidas)))


def test_o_telegram_tem_o_link_e_diz_que_os_alertas_estao_la(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    monkeypatch.delenv("PAINEL_TELEGRAM_GRUPO", raising=False)
    sem_link = " ".join(_textos(tela["_telegram"]()))
    assert "Os alertas das aplicações chegam no grupo da equipe, e não nesta tela." in sem_link and "Peça o link de entrada" in sem_link
    assert "Grupo do Telegram: Monitoramento Maria CRC" in sem_link and "Como ler" in sem_link
    comandos = [_props(c).get("children") for c in _componentes(tela["_telegram"]()) if isinstance(c, dash.html.Code)]
    assert comandos == ["/status", "/hoje", "/ontem", "/mes"]
    assert "handoff" not in sem_link.lower() and "atendimento humano" in sem_link
    monkeypatch.setenv("PAINEL_TELEGRAM_GRUPO", "https://t.me/+exemplo")
    links = [c for c in _componentes(tela["_telegram"]()) if _props(c).get("href") == "https://t.me/+exemplo"]
    assert links and "Entrar no grupo do Telegram" in " ".join(_textos(links[0]))
    monkeypatch.setenv("PAINEL_TELEGRAM_GRUPO", "javascript:alert(1)")
    assert not [c for c in _componentes(tela["_telegram"]()) if _props(c).get("href")]


def test_so_o_clique_marca_como_lida_e_o_sino_cai(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    g = Guarda()
    monkeypatch.setattr(notificacoes, "guarda", lambda: g)
    assert tela["contar_no_sino"](0, 0)[:2] == (str(len(NOVIDADES)), False)
    # Abrir a tela sem escolher nada não marca a primeira da lista.
    monkeypatch.setattr(dash, "ctx", _Ctx("notif-escolha"))
    assert tela["atualizar"]({}, 0)[-1] is dash.no_update and g.marcas(notificacoes.LOCAL).lidos == ()
    # O clique numa novidade marca; a escolha guarda a aberta.
    n = NOVIDADES[3]
    assert tela["proxima"]({}, {"o": "abrir", "v": n.chave}) == {"aberta": n.chave}
    lista, _, _, lido = tela["atualizar"]({"aberta": n.chave}, 0)
    assert lido is not dash.no_update and n.chave in g.marcas(notificacoes.LOCAL).lidos and len(_com_classe(lista, "alr-item")) == 8
    assert tela["contar_no_sino"](0, 1)[:2] == (str(len(NOVIDADES) - 1), len(NOVIDADES) == 1)
    # Salvar, não lida e todas lidas não marcam pela escolha.
    monkeypatch.setattr(dash, "ctx", _Ctx("notif-marcou"))
    assert tela["atualizar"]({"aberta": NOVIDADES[-1].chave}, 1)[-1] is dash.no_update


def test_a_novidade_do_sino_ou_da_tabela_abre_na_tela_e_fica_lida(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    g = Guarda()
    monkeypatch.setattr(notificacoes, "guarda", lambda: g)
    for n in (NOVIDADES[2], next(x for x in NOVIDADES if x.quando.month == 11)):  # uma recente e uma antiga
        montado = tela["layout"](n=n.chave)
        assert _store(montado, "notif-escolha") == {"aberta": n.chave} and _store(montado, tela["LIDO"])  # o sino conta de novo
        assert n.chave in g.marcas(notificacoes.LOCAL).lidos and n.titulo in list(_textos(_com_classe(montado, "alr-detalhe")[0]))
        assert tela["abrir_pelo_endereco"](n.chave)[1] is False  # já lida: não marca de novo
    assert tela["abrir_pelo_endereco"]("nao-existe") == (tela["Escolha"](), False)
    assert tela["abrir_pelo_endereco"](None) == (tela["Escolha"](), False)


def test_salvar_lida_nao_lida_e_todas_lidas(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    g = Guarda()
    monkeypatch.setattr(notificacoes, "guarda", lambda: g)
    nota = tela["NOTA"]
    monkeypatch.setattr(dash, "ctx", _Ctx({"tipo": nota, "o": "lida", "v": NOVIDADES[3].chave, "k": ""}))
    tela["anotar"]([1])
    assert g.marcas(notificacoes.LOCAL).lidos == (NOVIDADES[3].chave,)
    for o, v in (("todaslidas", "todas"), ("naolida", NOVIDADES[0].chave), ("salvar", NOVIDADES[0].chave), ("salvar", "nao-existe")):
        monkeypatch.setattr(dash, "ctx", _Ctx({"tipo": nota, "o": o, "v": v, "k": "tabela"}))
        tela["anotar"]([1])
    marcas = g.marcas(notificacoes.LOCAL)
    assert set(marcas.lidos) == {n.chave for n in NOVIDADES[1:]} and marcas.salvos == (NOVIDADES[0].chave,)
    assert tela["contar_no_sino"](0, 0)[:2] == ("1", False)
    monkeypatch.setattr(dash, "ctx", _Ctx({"tipo": nota, "o": "salvar", "v": NOVIDADES[0].chave, "k": ""}, 0))
    with pytest.raises(dash.exceptions.PreventUpdate):
        tela["anotar"]([0])


def test_o_sino_nao_troca_a_visao_do_menu() -> None:
    """14/12: abrir as Notificações deixa o menu na visão em que a pessoa estava."""
    from painel.componentes.menu import caminhos_por_visao

    assert all("/notificacoes" not in caminhos for caminhos in caminhos_por_visao().values())


# ── A página Todas as novidades: a tabela completa ──────────────────────────


def test_a_tabela_tem_todas_as_novidades_com_as_colunas(monkeypatch: pytest.MonkeyPatch) -> None:
    """14/12, como a tela Atendimentos da MarIA: busca e mês em cima, situação e tipo à esquerda, a tabela."""
    monkeypatch.setattr(notificacoes, "guarda", lambda: Guarda())
    pagina = next(p for p in dash.page_registry.values() if p["path"] == "/notificacoes/todas")
    assert pagina["name"] == "Todas as novidades"
    montado = pagina["layout"]()
    textos = list(_textos(montado))
    assert "Todas as novidades" in textos and "Lista de todas as novidades do Visor, desde novembro de 2026." in textos
    voltar = _com_classe(montado, "hpub-voltar")[0]
    assert _props(voltar)["href"] == "/notificacoes"
    cabeca = list(_textos(next(c for c in _componentes(montado) if isinstance(c, dash.html.Thead))))
    assert [x for x in cabeca if x in ("Novidade", "Tipo", "Aplicação", "Data")] == ["Novidade", "Tipo", "Aplicação", "Data"]
    assert "Situação" not in cabeca
    linhas = _com_classe(montado, "nvt-linha")
    # 16/12: a tabela mostra uma página (10 linhas por padrão), com a paginação embaixo.
    assert len(linhas) == min(len(NOVIDADES), 10) and all("nao-lida" in _props(x)["className"] for x in linhas)
    titulos = [c for c in _componentes(montado) if "nvt-titulo" in str(_props(c).get("className", "")).split()]
    assert [_props(x)["href"] for x in titulos] == [f"/notificacoes?n={n.chave}" for n in NOVIDADES[:10]]
    # 14/12 (Nicole): o alto só com o título e a frase; numa linha em cima da tabela, a busca, o mês, o tipo (botão de
    # lista) e a situação (seletor segmentado).
    cabecalho = list(_textos(_com_classe(montado, "nvt-cabecalho")[0]))
    assert "Todas as novidades" in cabecalho and "Não lidas" not in cabecalho and "Telas novas" not in cabecalho
    barra = _com_classe(montado, "nvt-barra")[0]
    segmentos = _com_classe(barra, "nvt-segmento")
    assert [list(_textos(s)) for s in segmentos] == [["Todas", str(len(NOVIDADES))], ["Não lidas", str(len(NOVIDADES))], ["Lidas", "0"], ["Salvas", "0"]]
    assert "ativo" in _props(segmentos[0])["className"].split() and not _com_classe(montado, "nvt-aba")
    assert "nvt-busca" in [_props(c).get("id") for c in _componentes(barra)] and f"{len(NOVIDADES)} novidades" in textos
    tipo = list(_textos(next(c for c in _componentes(montado) if _props(c).get("id") == "nvt-tipo-caixa")))
    assert "Todos os tipos" in tipo and "Telas novas" in tipo and "Mudanças" in tipo
    assert not _com_classe(montado, "nvt-facetas") and not _com_classe(montado, "nvt-lado")
    assert "Buscar por título ou palavra" == _props(next(c for c in _componentes(montado) if _props(c).get("id") == "nvt-busca"))["placeholder"]
    assert "Grupo do Telegram: Monitoramento Maria CRC" not in textos


def test_os_filtros_da_tabela_e_as_contagens() -> None:
    tela = _tela()
    Filtro, linhas, contagens = tela["Filtro"], tela["linhas_da_tabela"], tela["contagens"]
    lidas = Marcas(tuple(n.chave for n in NOVIDADES[:3]), (NOVIDADES[1].chave,))
    assert linhas(Filtro(situacao="lidas"), lidas) == list(NOVIDADES[:3])
    assert linhas(Filtro(situacao="salvas"), lidas) == [NOVIDADES[1]]
    assert len(linhas(Filtro(situacao="naolidas"), lidas)) == len(NOVIDADES) - 3
    assert all(n.tipo == "tela" for n in linhas(Filtro(tipo="tela"), lidas)) and linhas(Filtro(tipo="tela"), lidas)
    assert {n.quando.month for n in linhas(Filtro(mes="2026-11"), lidas)} == {11}
    historico = next(n for n in NOVIDADES if n.chave == "historico-de-publicacoes")
    assert historico in linhas(Filtro(), lidas, "HISTORICO publicacoes")  # sem acento nem maiúscula
    assert not linhas(Filtro(), lidas, "palavra que não existe")
    # Cada número diz o que aparece ao clicar: a situação dentro do tipo, o tipo dentro da situação.
    por_situacao, por_tipo = contagens(Filtro(), lidas)
    assert por_situacao == {"": len(NOVIDADES), "naolidas": len(NOVIDADES) - 3, "lidas": 3, "salvas": 1}
    assert por_tipo[""] == len(NOVIDADES) == sum(v for k, v in por_tipo.items() if k)
    por_situacao, por_tipo = contagens(Filtro(situacao="lidas", tipo="tela"), lidas)
    assert por_tipo[""] == 3 and por_situacao[""] == sum(1 for n in NOVIDADES if n.tipo == "tela")


def test_ordenar_e_filtrar_mudam_o_filtro_e_limpar_volta_ao_comeco() -> None:
    tela = _tela()
    proximo, Filtro, linhas = tela["proximo_filtro"], tela["Filtro"], tela["linhas_da_tabela"]
    assert proximo({}, {"o": "ordem", "v": "data"})["ordem"] == "data-asc"  # a padrão é a mais nova primeiro
    assert proximo({"ordem": "data-asc"}, {"o": "ordem", "v": "data"})["ordem"] == "data-desc"
    assert proximo({}, {"o": "ordem", "v": "titulo"})["ordem"] == "titulo-asc"
    assert proximo({"ordem": "titulo-asc"}, {"o": "ordem", "v": "titulo"})["ordem"] == "titulo-desc"
    assert proximo({}, {"o": "mes", "v": "2026-13"}) == Filtro()._asdict()
    escolhido = proximo(proximo({}, {"o": "tipo", "v": "botao"}), {"o": "situacao", "v": "salvas"})
    assert (escolhido["tipo"], escolhido["situacao"]) == ("botao", "salvas")
    assert proximo({**escolhido, "ordem": "titulo-desc"}, {"o": "limpar", "v": "tudo"}) == Filtro(ordem="titulo-desc")._asdict()
    titulos = [n.titulo for n in linhas(Filtro(ordem="titulo-asc"), Marcas())]
    assert titulos == sorted(titulos, key=tela["_sem_acento"])
    datas = [n.quando for n in linhas(Filtro(ordem="data-asc"), Marcas())]
    assert datas == sorted(datas)


def test_a_linha_tem_as_acoes_a_aplicacao_e_mostra_lida_e_salva(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    custos = next(n for n in NOVIDADES if n.tela == "/custos")
    linha = tela["_linha"](custos, Marcas(), DEZ_14)
    textos = list(_textos(linha))
    assert "Abrir" in textos and "Marcar como lida" in textos and "Salvar para ler depois" in textos
    assert "Ir para Custos" in textos and f"{custos.quando.day:02d}/{custos.quando.month:02d}/2026" in textos
    assert "Todas as aplicações" in textos and "nao-lida" in _props(linha)["className"].split()  # Custos é da conta inteira
    botoes = [_props(c)["id"] for c in _componentes(linha) if isinstance(c, dash.html.Button)]
    assert {"tipo": tela["NOTA"], "o": "lida", "v": custos.chave, "k": "tabela"} in botoes
    lida = tela["_linha"](custos, Marcas((custos.chave,), (custos.chave,)), DEZ_14)
    textos = list(_textos(lida))
    assert "lida" in _props(lida)["className"].split() and "★" in textos and "Marcar como não lida" in textos and "Tirar dos salvos" in textos
    ponto = next(c for c in _componentes(lida) if "alr-item-ponto" in str(_props(c).get("className", "")))
    assert "lida" in _props(ponto)["className"].split()
    assert [tela["ha_quanto"](date(2026, 12, d), DEZ_14) for d in (14, 13, 4)] == ["hoje", "ontem", "há 10 dias"]
    assert tela["ha_quanto"](date(2026, 11, 10), DEZ_14) == "há 1 mês" and tela["ha_quanto"](date(2026, 9, 1), DEZ_14) == "há 3 meses"


def test_cada_novidade_diz_a_aplicacao() -> None:
    """14/12: a coluna Aplicação da tabela, no lugar da situação."""
    app = {n.chave: n.nome_da_aplicacao for n in NOVIDADES}
    assert app["conversas"] == app["credenciais-e-prazos"] == app["fluxos"] == app["resultados-e-desempenho"] == "Maria"
    assert app["custos"] == app["acessos-e-mudancas"] == app["todas-as-mudancas"] == app["telas-das-outras-aplicacoes"] == "Todas as aplicações"
    assert app["periodo-e-horario"] == app["notificacoes-novidades"] == app["login-google"] == app["conectores-de-ia"] == "Visor"
    assert set(app.values()) <= {"Maria", "Todas as aplicações", "Visor"}


def test_a_lida_fica_com_a_bolinha_cinza_na_lista() -> None:
    tela = _tela()
    n = NOVIDADES[0]
    lida, nao_lida = tela["_item"](n, False, Marcas((n.chave,))), tela["_item"](n, False, Marcas())
    assert "lida" in _props(lida)["className"].split() and "nao-lida" in _props(nao_lida)["className"].split()
    for item, cinza in ((lida, True), (nao_lida, False)):
        ponto = next(c for c in _componentes(item) if "alr-item-ponto" in str(_props(c).get("className", "")))
        assert ("lida" in _props(ponto)["className"].split()) is cinza


def test_a_tabela_reage_ao_filtro_a_busca_e_as_marcas(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    g = Guarda()
    monkeypatch.setattr(notificacoes, "guarda", lambda: g)
    tabela, _, rotulo, _, rotulo_do_tipo, _, _ = tela["atualizar_tabela"]({"mes": "2026-11"}, 0, "")
    assert rotulo == "Novembro de 2026" and rotulo_do_tipo == "Todos os tipos"
    assert len(_com_classe(tabela, "nvt-linha")) == min(10, sum(1 for n in NOVIDADES if n.quando.month == 11))
    notificacoes.marcar_lidos(g, notificacoes.LOCAL, [NOVIDADES[0].chave], [n.chave for n in NOVIDADES])
    tabela, _, rotulo, _, rotulo_do_tipo, _, _ = tela["atualizar_tabela"]({"situacao": "lidas", "tipo": "tela"}, 1, "")
    assert rotulo == "Todos os meses" and rotulo_do_tipo == "Telas novas"
    tabela, situacao, *_ = tela["atualizar_tabela"]({"situacao": "lidas"}, 1, "")
    assert len(_com_classe(tabela, "nvt-linha")) == 1 and f"1 de {len(NOVIDADES)} novidades" in list(_textos(tabela))
    lidas = next(s for s in _com_classe(situacao, "nvt-segmento") if "Lidas" in list(_textos(s)))
    assert list(_textos(lidas)) == ["Lidas", "1"] and "ativo" in _props(lidas)["className"].split()
    tabela = tela["atualizar_tabela"]({}, 1, "zzz")[0]
    assert "Nenhuma novidade com esses filtros." in list(_textos(tabela)) and "Limpar busca e filtros" in list(_textos(tabela))
    monkeypatch.setattr(dash, "ctx", _Ctx({"tipo": tela["CLIQUE_DA_TABELA"], "o": "limpar", "v": "tudo", "k": ""}))
    assert tela["escolher_na_tabela"]([1], {"tipo": "tela"}) == (tela["Filtro"]()._asdict(), "")
    monkeypatch.setattr(dash, "ctx", _Ctx({"tipo": tela["CLIQUE_DA_TABELA"], "o": "tipo", "v": "tela", "k": ""}))
    assert tela["escolher_na_tabela"]([1], {})[1] is dash.no_update


def _campo_da_pagina(rodape: Any) -> Any:
    return next(c for c in _componentes(rodape) if _props(c).get("id") == "nvt-pagina-campo")


def test_a_paginacao_da_tabela_vai_e_volta_e_aceita_a_pagina_digitada(monkeypatch: pytest.MonkeyPatch) -> None:
    """15/12, pedido da Nicole: sem o menu de linhas por página; "Página [n] de N", com o número para digitar."""
    tela = _tela()
    g = Guarda()
    monkeypatch.setattr(notificacoes, "guarda", lambda: g)
    *_, rodape = tela["atualizar_tabela"]({"pagina": 2}, 1, "")
    paginas = -(-len(NOVIDADES) // tela["LINHAS_POR_PAGINA"])
    assert _props(_campo_da_pagina(rodape))["value"] == 2 and paginas >= 3 and f"de {paginas}" in list(_textos(rodape))
    assert "Linhas por página" not in list(_textos(rodape))
    # Passar da última página cai na última; trocar o filtro volta para a primeira.
    *_, rodape = tela["atualizar_tabela"]({"pagina": 99}, 1, "")
    assert _props(_campo_da_pagina(rodape))["value"] == paginas
    *_, rodape = tela["atualizar_tabela"]({"pagina": 2, "situacao": "lidas"}, 1, "")
    assert _props(_campo_da_pagina(rodape))["value"] == 1 and "de 1" in list(_textos(rodape))
    monkeypatch.setattr(dash, "ctx", _Ctx({"tipo": tela["CLIQUE_DA_TABELA"], "o": "pagina", "v": "3", "k": ""}))
    assert tela["escolher_na_tabela"]([1], {"pagina": 1})[0]["pagina"] == 3
    monkeypatch.setattr(dash, "ctx", _Ctx({"tipo": tela["CLIQUE_DA_TABELA"], "o": "tipo", "v": "tela", "k": ""}))
    assert tela["escolher_na_tabela"]([1], {"pagina": 3})[0]["pagina"] == 1
    # A página digitada: vai até ela, e o campo fica como está.
    assert tela["digitar_a_pagina"](3, {"pagina": 1}, "") == ({**tela["Filtro"]()._asdict(), "pagina": 3}, dash.no_update)
    # Passar do limite leva à última, e zero à primeira; o campo mostra a página acertada.
    assert tela["digitar_a_pagina"](99, {"pagina": 1}, "") == ({**tela["Filtro"]()._asdict(), "pagina": paginas}, paginas)
    assert tela["digitar_a_pagina"](0, {"pagina": 1}, "") == (dash.no_update, 1)
    # Vazio, ou a mesma página, não muda nada.
    for nada in (None, 1):
        with pytest.raises(dash.exceptions.PreventUpdate):
            tela["digitar_a_pagina"](nada, {"pagina": 1}, "")


def test_as_setas_da_paginacao_nunca_repetem_o_id(monkeypatch: pytest.MonkeyPatch) -> None:
    """Na página 2, a primeira e a anterior levam à mesma página; com o mesmo id, o Dash não disparava o clique
    (achado em 15/12)."""
    tela = _tela()
    monkeypatch.setattr(notificacoes, "guarda", lambda: Guarda())
    paginas = -(-len(NOVIDADES) // tela["LINHAS_POR_PAGINA"])
    for pagina in range(1, paginas + 1):
        *_, rodape = tela["atualizar_tabela"]({"pagina": pagina}, 1, "")
        ids = [str(_props(c)["id"]) for c in _componentes(rodape) if _props(c).get("id")]
        assert len(ids) == len(set(ids)), pagina


# ── O sino do menu ──────────────────────────────────────────────────────────


def test_o_sino_mostra_as_ultimas_e_o_que_falta_ler() -> None:
    tela = _tela()
    primeira = NOVIDADES[0]
    lista = tela["lista_do_sino"](Marcas((primeira.chave,)))
    # 14/12: até 20, com rolagem na lista (o resto fica em Ver todas).
    assert len(lista) == min(len(NOVIDADES), tela["ULTIMAS_NO_SINO"]) == 20
    assert [_props(x)["href"] for x in lista] == [f"/notificacoes?n={n.chave}" for n in NOVIDADES[:20]]
    classes = [str(_props(x)["className"]) for x in lista]
    assert "nao-lida" not in classes[0] and all("nao-lida" in c for c in classes[1:])
    # 14/12: a lida fica com a bolinha cinza e o bloco em cinza claro (a classe "lida").
    assert "lida" in classes[0].split()
    ponto = next(c for c in _componentes(lista[0]) if "menu-sino-ponto" in str(_props(c).get("className", "")))
    assert "lida" in _props(ponto)["className"].split()
    assert primeira.titulo in list(_textos(lista[0]))
    assert tela["resumo_do_sino"](Marcas()) == f"{len(NOVIDADES)} não lidas"
    assert tela["resumo_do_sino"](Marcas(tuple(n.chave for n in NOVIDADES[1:]))) == "1 não lida"
    assert tela["resumo_do_sino"](Marcas(tuple(n.chave for n in NOVIDADES))) == "Tudo lido"
    assert list(_textos(tela["lista_do_sino"](Marcas(), ()))) == ["Ainda não há novidades."]


def test_o_sino_conta_e_lista_para_cada_pessoa(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    g = Guarda()
    monkeypatch.setattr(notificacoes, "guarda", lambda: g)
    numero, escondido, lista, resumo, menu_n, menu_escondido = tela["contar_no_sino"](0, 0)
    assert (numero, escondido, resumo) == (str(len(NOVIDADES)), False, f"{len(NOVIDADES)} não lidas") and len(lista) == 20
    assert (menu_n, menu_escondido) == (numero, escondido)  # o número de Novidades no menu é o mesmo do sino
    notificacoes.marcar_lidos(g, notificacoes.LOCAL, [n.chave for n in NOVIDADES], [n.chave for n in NOVIDADES])
    numero, escondido, lista, resumo, menu_n, menu_escondido = tela["contar_no_sino"](0, 1)
    assert (numero, escondido, resumo) == ("0", True, "Tudo lido")
    assert not [x for x in lista if "nao-lida" in str(_props(x)["className"])]


def test_o_menu_lateral_tem_novidades_e_nao_repete_a_conta() -> None:
    """14/12: o perfil fica só na barra do topo. 18/12 (pedido do Icaro): as Novidades voltam ao menu, com o número
    das não lidas; o sino do topo continua."""
    from painel.componentes.menu import menu

    montado = menu()
    ids = [_props(c).get("id") for c in _componentes(montado)]
    assert {"tipo": "menu-link", "caminho": "/notificacoes"} in ids and "menu-novidades-n" in ids and "menu-sino" not in ids
    textos = list(_textos(montado))
    assert "Novidades" in textos and "Sem login nesta máquina" not in textos and "Entrou com o Google" not in textos


def _ids(montado: Any) -> list[str]:
    import json

    return [json.dumps(i, sort_keys=True) if isinstance(i, dict) else str(i) for c in _componentes(montado) if (i := _props(c).get("id")) is not None]


def test_nenhum_id_repetido_nas_duas_paginas(monkeypatch: pytest.MonkeyPatch) -> None:
    """Com id repetido o Dash não dispara o clique: o item da lista e "Próxima não lida" da mesma novidade
    tinham o mesmo id, e clicar nela na lista não abria nada (achado em 14/12)."""
    tela = _tela()
    monkeypatch.setattr(notificacoes, "guarda", lambda: Guarda())
    lida = Marcas((NOVIDADES[0].chave,))
    montados = [
        tela["layout"](),
        tela["layout_todas"](),
        tela["corpo"]({}, lida),
        dash.html.Div(tela["montar_tabela"](tela["Filtro"](), lida)),
        dash.html.Div(tela["montar_tabela"](tela["Filtro"](), lida, "palavra que não existe")),
    ]
    for montado in montados:
        ids = _ids(montado)
        repetidos = {i for i in ids if ids.count(i) > 1}
        assert not repetidos, repetidos
