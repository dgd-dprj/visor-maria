"""Notificações (14/12): as novidades do Visor, com lido, não lido e salvo por pessoa, valendo em qualquer computador."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import dash
import pytest

from painel import notificacoes, novidades
from painel.notificacoes import Guarda, Marcas
from painel.novidades import TIPOS, Novidade

NOVIDADES = novidades.ler_do_banco()  # as publicadas, da semente da migração 0002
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


def test_os_enderecos_antigos_levam_para_a_pagina_unica() -> None:
    import painel.app

    servidor = getattr(painel.app, "server", None) or painel.app.app.server
    # Chama a regra direto: outros testes deixam ganchos de login no servidor compartilhado.
    for antigo in ("/alertas", "/notificacoes/todas"):
        with servidor.test_request_context(antigo):
            resposta = servidor.view_functions[antigo]()
        assert resposta.status_code == 301
        assert resposta.headers["Location"].endswith("/notificacoes")
    # Uma página só: a tabela Todas as novidades deixou de ter página própria.
    assert sorted(p.get("path_template") or p["path"] for p in dash.page_registry.values() if "/notificacoes" in str(p.get("path_template") or p["path"])) == [
        "/notificacoes",
        "/notificacoes/<chave>",
    ]


def test_a_pagina_tem_o_topo_padrao_as_abas_a_busca_e_o_exibir(monkeypatch: pytest.MonkeyPatch) -> None:
    """#114: ← Voltar, trilha, ícone + título, descrição, mês e tipo à direita; abas, busca e Exibir numa linha."""
    tela = _tela()
    monkeypatch.setattr(notificacoes, "guarda", lambda: Guarda())
    montado = tela["layout"]()
    textos = list(_textos(montado))
    assert "VISOR · NOVIDADES DO VISOR" in textos and "Novidades do Visor" in textos and "Todas as aplicações" in textos
    assert any(t.startswith("Todas as novidades do Visor, desde novembro de 2026.") for t in textos)
    assert _props(_com_classe(montado, "hpub-voltar")[0])["href"] == "/"
    assert "tela-nome-icone" in [c for x in _componentes(montado) for c in str(_props(x).get("className", "")).split()]
    assert "MÊS" in textos and "TIPO" in textos and "Todos os meses" in textos and "Todos os tipos" in textos
    barra = _com_classe(montado, "nov-barra")[0]
    segmentos = _com_classe(barra, "nvt-segmento")
    assert [list(_textos(s)) for s in segmentos] == [["Todas", str(len(NOVIDADES))], ["Não lidas", str(len(NOVIDADES))], ["Lidas", "0"], ["Salvas", "0"]]
    assert "nov-busca" in [_props(c).get("id") for c in _componentes(barra)] and "Exibir" in list(_textos(barra))
    assert f"{len(NOVIDADES)} novidades · agrupadas por data · mais recentes primeiro" in textos
    assert "Marcar todas como lidas" in textos
    assert "Grupo do Telegram: Monitoramento Maria CRC" not in textos  # 18/12: saiu da tela, vai para o Guia do Visor
    assert not [t for t in textos if t == "Últimas novidades"]


def test_o_padrao_e_o_painel_a_direita_com_todas_as_novidades_agrupadas(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    monkeypatch.setattr(notificacoes, "guarda", lambda: Guarda())
    montado = tela["layout"]()
    itens = _com_classe(montado, "alr-item")
    assert [_props(i)["id"]["v"] for i in itens] == [n.chave for n in NOVIDADES]  # todas, e não só as 8 mais novas
    assert _com_classe(montado, "alr-par") and not _com_classe(montado, "nvt-tabela")
    assert _com_classe(montado, "nov-grupo")  # agrupadas por data
    primeira = _com_classe(montado, "alr-detalhe")[0]
    assert NOVIDADES[0].titulo in list(_textos(primeira))  # sem escolha, abre a primeira
    assert (
        _store(montado, "nov-exibir") == tela["Exibir"]()._asdict()
        and _props(next(c for c in _componentes(montado) if _props(c).get("id") == "nov-exibir"))["storage_type"] == "local"
    )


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


# ── O menu Exibir ────────────────────────────────────────────────────────────


def test_o_exibir_guarda_e_valida_cada_escolha() -> None:
    tela = _tela()
    Exibir, de_exibir, proximo = tela["Exibir"], tela["de_exibir"], tela["proximo_exibir"]
    assert de_exibir(None) == Exibir() and de_exibir({"painel": "lado"}) == Exibir() and de_exibir({"resumo": "sim"}) == Exibir()
    assert (Exibir().painel, Exibir().densidade, Exibir().agrupar, Exibir().ordem) == ("direita", "confortavel", "data", "data-desc")
    ex = proximo({}, {"o": "painel", "v": "embaixo"})
    ex = proximo(ex, {"o": "densidade", "v": "compacta"})
    ex = proximo(ex, {"o": "agrupar", "v": "tipo"})
    assert (ex["painel"], ex["densidade"], ex["agrupar"]) == ("embaixo", "compacta", "tipo")
    assert proximo(ex, {"o": "painel", "v": "no-meio"}) == ex  # valor desconhecido não muda nada
    assert proximo({}, {"o": "ordem", "v": "data"})["ordem"] == "data-asc"  # a padrão é a mais nova primeiro
    assert proximo({"ordem": "data-asc"}, {"o": "ordem", "v": "data"})["ordem"] == "data-desc"
    assert proximo({}, {"o": "ordem", "v": "titulo"})["ordem"] == "titulo-asc"
    assert proximo({"ordem": "titulo-asc"}, {"o": "ordem", "v": "titulo"})["ordem"] == "titulo-desc"
    desligada = proximo({}, {"o": "resumo", "v": "alternar"})
    assert desligada["resumo"] is False and proximo(desligada, {"o": "resumo", "v": "alternar"})["resumo"] is True
    assert proximo({**ex, "resumo": False, "ponto": False}, {"o": "restaurar", "v": "padrao"}) == Exibir()._asdict()


def test_o_menu_tem_todas_as_opcoes_e_marca_a_escolhida() -> None:
    tela = _tela()
    miolo = tela["opcoes_do_exibir"](tela["Exibir"]())
    textos = list(_textos(miolo))
    for esperado in (
        "PAINEL DE LEITURA",
        "À direita",
        "Embaixo",
        "Desligado",
        "DENSIDADE",
        "AGRUPAR POR",
        "Data",
        "Tipo",
        "Aplicação",
        "Nenhum",
        "ORDENAR POR",
        "MOSTRAR",
        "Restaurar padrão",
    ):
        assert esperado in textos, esperado
    assert any(t.startswith("Confortável") for t in textos) and any(t.startswith("Compacta") for t in textos)
    ativos = [list(_textos(b)) for b in _componentes(miolo) if isinstance(b, dash.html.Button) and "ativo" in str(_props(b).get("className", "")).split()]
    assert ["Data", "↓"] in ativos or ["Data", "↓"] == next((a for a in ativos if a and a[0] == "Data" and len(a) > 1), None)
    escolhido = tela["opcoes_do_exibir"](tela["Exibir"](painel="desligado", agrupar="nenhum"))
    ligados = {
        _props(b)["id"]["o"] + ":" + _props(b)["id"]["v"]
        for b in _componentes(escolhido)
        if isinstance(b, dash.html.Button) and _props(b).get("aria-pressed") == "true"
    }
    assert {"painel:desligado", "agrupar:nenhum", "densidade:confortavel"} <= ligados and "painel:direita" not in ligados


def test_painel_embaixo_tem_a_lista_em_tabela_e_a_leitura_embaixo(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    ex = tela["Exibir"](painel="embaixo")
    montado = dash.html.Div(tela["corpo"]({}, Marcas(), tela["Filtro"](), ex))
    assert _com_classe(montado, "nvt-tabela") and _com_classe(montado, "nov-detalhe-embaixo") and not _com_classe(montado, "alr-par")
    assert len(_com_classe(montado, "nvt-linha")) == len(NOVIDADES)  # embaixo a lista rola por dentro: todas
    assert "aberta" in _props(_com_classe(montado, "nvt-linha")[0])["className"].split()  # a primeira abre
    assert NOVIDADES[0].titulo in list(_textos(_com_classe(montado, "nov-detalhe-embaixo")[0]))


def test_painel_desligado_abre_a_novidade_numa_pagina_propria(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    ex = tela["Exibir"](painel="desligado")
    lista = dash.html.Div(tela["corpo"]({"aberta": NOVIDADES[3].chave}, Marcas(), tela["Filtro"](), ex))
    assert _com_classe(lista, "nvt-tabela") and not _com_classe(lista, "alr-detalhe") and not _com_classe(lista, "nov-janela")
    # O título e o "Abrir" da linha são links para /notificacoes/<chave>; nenhum botão abre modal.
    titulos = _com_classe(lista, "nvt-titulo")
    assert [_props(t)["href"] for t in titulos] == [f"/notificacoes/{n.chave}" for n in NOVIDADES[: tela["LINHAS_POR_PAGINA"]]]
    assert all(isinstance(t, dash.dcc.Link) for t in titulos)
    # Em qualquer visualização, o botão "Abrir em página" leva ao endereço próprio da novidade.
    for painel in ("direita", "embaixo"):
        painel_aberto = dash.html.Div(tela["corpo"]({"aberta": NOVIDADES[3].chave}, Marcas(), tela["Filtro"](), tela["Exibir"](painel=painel)))
        abrir = _com_classe(painel_aberto, "nov-abrir-pagina")
        assert len(abrir) == 1 and _props(abrir[0])["href"] == f"/notificacoes/{NOVIDADES[3].chave}" and "Abrir em página" in list(_textos(abrir[0]))
        # No canto do cartão, o botão de ícone abre a mesma novidade em nova janela, sem tirar o "Abrir em página".
        janela = _com_classe(painel_aberto, "nov-nova-janela")
        assert len(janela) == 1
        assert _props(janela[0])["href"] == f"/notificacoes/{NOVIDADES[3].chave}"
        assert _props(janela[0])["target"] == "_blank" and "noopener" in _props(janela[0])["rel"]
        assert _props(janela[0])["title"] == "Abrir em nova janela"
    # Nos outros painéis o título continua abrindo no painel, pelo clique.
    embaixo = dash.html.Div(tela["corpo"]({}, Marcas(), tela["Filtro"](), tela["Exibir"](painel="embaixo")))
    assert all(isinstance(t, dash.html.Button) for t in _com_classe(embaixo, "nvt-titulo"))
    assert tela["proxima"]({}, {"o": "abrir", "v": NOVIDADES[3].chave}) == {"aberta": NOVIDADES[3].chave}
    # Só 10 por página, com a paginação embaixo.
    assert len(_com_classe(lista, "nvt-linha")) == min(len(NOVIDADES), tela["LINHAS_POR_PAGINA"])
    assert tela["miolo_do_rodape"](tela["Filtro"](), ex, Marcas()) and not tela["miolo_do_rodape"](tela["Filtro"](), tela["Exibir"](), Marcas())


def test_a_pagina_da_novidade_tem_voltar_cabecalho_detalhe_e_marca_como_lida(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    g = Guarda()
    monkeypatch.setattr(notificacoes, "guarda", lambda: g)
    n = _com_foto_e_outra_tela()
    montado = tela["layout_da_novidade"](n.chave)
    textos = list(_textos(montado))
    assert f"VISOR · NOVIDADES DO VISOR · {n.nome_do_tipo.upper()}" in textos and "Novidades do Visor" in textos and "COMO USAR" in textos
    assert _props(_com_classe(montado, "hpub-voltar")[0])["href"] == "/notificacoes"
    assert textos.count(n.titulo) == 1 and textos.count(n.resumo) == 1  # o título e o resumo só no cabeçalho, sem repetir
    assert n.chave in g.marcas(notificacoes.LOCAL).lidos and _store(montado, tela["LIDO"])  # abrir marca como lida e o sino conta de novo
    assert _store(montado, "nov-pagina-chave") == n.chave and "Marcar como não lida" in textos
    botoes, detalhe = tela["atualizar_a_pagina"](1, n.chave)
    assert "Marcar como não lida" in list(_textos(botoes)) and "COMO USAR" in list(_textos(detalhe))
    # Em cima, à direita do cabeçalho: salvar, marcar e (se houver) Ir para; o corpo não repete os botões.
    topo = list(_textos(_com_classe(montado, "nov-pagina-botoes")[0]))
    assert "☆ Salvar para ler depois" in topo and any(x.startswith("Ir para") for x in topo)
    assert "Salvar para ler depois" not in " ".join(_textos(_com_classe(montado, "nov-detalhe-pagina")[0]))
    with pytest.raises(dash.exceptions.PreventUpdate):
        tela["atualizar_a_pagina"](1, "nao-existe")
    # Chave desconhecida: aviso e volta, sem marcar nada.
    sem = list(_textos(tela["layout_da_novidade"]("nao-existe")))
    assert "Novidade não encontrada" in sem and "Novidades do Visor" in sem
    # Próxima não lida é um link para a página da seguinte.
    nao_lidas = Marcas(tuple(x.chave for x in NOVIDADES[:1]))
    proximo = [
        c for c in _componentes(tela["_botoes_da_pagina"](NOVIDADES[0], nao_lidas, NOVIDADES[1])) if "nov-proxima" in str(_props(c).get("className", ""))
    ]
    assert proximo and _props(proximo[0])["href"] == f"/notificacoes/{NOVIDADES[1].chave}"


def test_cada_novidade_tem_chave_unica_e_estavel_para_o_endereco() -> None:
    chaves = [n.chave for n in NOVIDADES]
    assert len(set(chaves)) == len(chaves)
    assert all(c == c.lower() and " " not in c and "/" not in c and "?" not in c for c in chaves)  # serve de caminho no endereço


def test_densidade_resumo_colunas_e_bolinha(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    f, n = tela["Filtro"](), NOVIDADES[0]
    confortavel = dash.html.Div(tela["corpo"]({}, Marcas(), f, tela["Exibir"]()))
    assert _com_classe(confortavel, "nov-item-resumo") and _com_classe(confortavel, "alr-item-ponto") and not _com_classe(confortavel, "compacta")
    compacta = dash.html.Div(tela["corpo"]({}, Marcas(), f, tela["Exibir"](densidade="compacta")))
    assert (
        not _com_classe(compacta, "nov-item-resumo")
        and _com_classe(compacta, "alr-item")
        and "compacta" in _props(_com_classe(compacta, "alr-item")[0])["className"].split()
    )
    assert _com_classe(compacta, "nov-item-data") and not _com_classe(compacta, "alr-item-quando")
    sem = dash.html.Div(tela["corpo"]({}, Marcas(), f, tela["Exibir"](resumo=False, ponto=False)))
    assert not _com_classe(sem, "nov-item-resumo") and not _com_classe(sem, "alr-item-ponto")
    tabela = dash.html.Div(tela["corpo"]({}, Marcas(), f, tela["Exibir"](painel="embaixo", colunas=False, densidade="compacta")))
    classes = _props(_com_classe(tabela, "nvt-tabela")[0])["className"].split()
    assert "sem-colunas" in classes and "compacta" in classes and not _com_classe(tabela, "nvt-resumo")
    assert n.resumo in list(_textos(dash.html.Div(tela["corpo"]({}, Marcas(), f, tela["Exibir"](painel="embaixo")))))


def test_agrupar_por_data_tipo_aplicacao_ou_nenhum() -> None:
    tela = _tela()
    agrupar, nome = tela["agrupar"], tela["nome_do_grupo"]
    hoje = DEZ_14
    nov = lambda **kw: Novidade("x", kw.pop("quando"), kw.pop("tipo", "mudanca"), "t", "r", "o", ("p",), kw.pop("tela", "/"), **kw)  # noqa: E731
    assert nome(nov(quando=hoje), "data", hoje) == "Hoje · 14/12"
    assert nome(nov(quando=date(2026, 12, 13)), "data", hoje) == "Ontem · 13/12"
    assert nome(nov(quando=date(2026, 12, 10)), "data", hoje) == "Últimos 7 dias"
    assert nome(nov(quando=date(2026, 12, 1)), "data", hoje) == "Dezembro de 2026" and nome(nov(quando=date(2026, 11, 9)), "data", hoje) == "Novembro de 2026"
    assert (
        nome(nov(quando=hoje, tipo="tela"), "tipo") == "Tela nova"
        and nome(nov(quando=hoje, aplicacao="Todas as aplicações"), "aplicacao") == "Todas as aplicações"
    )
    assert nome(nov(quando=hoje), "nenhum") == ""
    por_data = agrupar(list(NOVIDADES), "data", date(2026, 12, 18))
    assert sum(len(g) for _, g in por_data) == len(NOVIDADES) and por_data[0][0] == "Hoje · 18/12"
    assert [n for _, g in por_data for n in g] == list(NOVIDADES)  # a ordem da lista não muda
    assert len(agrupar(list(NOVIDADES), "nenhum")) == 1 and agrupar(list(NOVIDADES), "nenhum")[0][0] == ""
    assert {t for t, _ in agrupar(list(NOVIDADES), "tipo")} == {"Tela nova", "Botão novo", "Mudança"}


def test_a_descricao_diz_o_que_a_lista_esta_fazendo() -> None:
    tela = _tela()
    d, Exibir = tela["descricao_do_exibir"], tela["Exibir"]
    assert d(Exibir()) == "agrupadas por data · mais recentes primeiro"
    assert d(Exibir(agrupar="nenhum", ordem="titulo-desc")) == "sem agrupar · título de Z a A"
    assert d(Exibir(agrupar="aplicacao", ordem="data-asc")) == "agrupadas por aplicação · mais antigas primeiro"


# ── O que ver: filtros, busca e abas ─────────────────────────────────────────


def test_os_filtros_e_as_contagens() -> None:
    tela = _tela()
    Filtro, Exibir, linhas, contagens = tela["Filtro"], tela["Exibir"], tela["linhas_da_lista"], tela["contagens"]
    lidas = Marcas(tuple(n.chave for n in NOVIDADES[:3]), (NOVIDADES[1].chave,))
    assert linhas(Filtro(situacao="lidas"), Exibir(), lidas) == list(NOVIDADES[:3])
    assert linhas(Filtro(situacao="salvas"), Exibir(), lidas) == [NOVIDADES[1]]
    assert len(linhas(Filtro(situacao="naolidas"), Exibir(), lidas)) == len(NOVIDADES) - 3
    assert all(n.tipo == "tela" for n in linhas(Filtro(tipo="tela"), Exibir(), lidas)) and linhas(Filtro(tipo="tela"), Exibir(), lidas)
    assert {n.quando.month for n in linhas(Filtro(mes="2026-11"), Exibir(), lidas)} == {11}
    historico = next(n for n in NOVIDADES if n.chave == "historico-de-publicacoes")
    assert historico in linhas(Filtro(), Exibir(), lidas, "HISTORICO publicacoes")  # sem acento nem maiúscula
    assert not linhas(Filtro(), Exibir(), lidas, "palavra que não existe")
    # Os filtros valem juntos: não lidas, do tipo Mudança, com a palavra na busca.
    juntos = linhas(Filtro(situacao="naolidas", tipo="mudanca"), Exibir(), lidas, "perfil")
    assert juntos and all(n.tipo == "mudanca" and n.chave not in lidas.lidos for n in juntos)
    # Cada número diz o que aparece ao clicar: a situação dentro do tipo, o tipo dentro da situação.
    por_situacao, por_tipo = contagens(Filtro(), lidas)
    assert por_situacao == {"": len(NOVIDADES), "naolidas": len(NOVIDADES) - 3, "lidas": 3, "salvas": 1}
    assert por_tipo[""] == len(NOVIDADES) == sum(v for k, v in por_tipo.items() if k)
    por_situacao, por_tipo = contagens(Filtro(situacao="lidas", tipo="tela"), lidas)
    assert por_tipo[""] == 3 and por_situacao[""] == sum(1 for n in NOVIDADES if n.tipo == "tela")


def test_a_ordem_do_exibir_ordena_a_lista() -> None:
    tela = _tela()
    Filtro, Exibir, linhas = tela["Filtro"], tela["Exibir"], tela["linhas_da_lista"]
    titulos = [n.titulo for n in linhas(Filtro(), Exibir(ordem="titulo-asc"), Marcas())]
    assert titulos == sorted(titulos, key=tela["_sem_acento"])
    datas = [n.quando for n in linhas(Filtro(), Exibir(ordem="data-asc"), Marcas())]
    assert datas == sorted(datas)
    apps = [n.nome_da_aplicacao for n in linhas(Filtro(), Exibir(ordem="aplicacao-desc"), Marcas())]
    assert apps == sorted(apps, key=tela["_sem_acento"], reverse=True)


def test_filtrar_muda_o_filtro_e_limpar_volta_ao_comeco() -> None:
    tela = _tela()
    proximo, Filtro = tela["proximo_filtro"], tela["Filtro"]
    assert proximo({}, {"o": "mes", "v": "2026-13"}) == Filtro()._asdict()
    escolhido = proximo(proximo({}, {"o": "tipo", "v": "botao"}), {"o": "situacao", "v": "salvas"})
    assert (escolhido["tipo"], escolhido["situacao"]) == ("botao", "salvas")
    assert proximo(escolhido, {"o": "limpar", "v": "tudo"}) == Filtro()._asdict()
    assert proximo({"pagina": 3}, {"o": "tipo", "v": "tela"})["pagina"] == 1 and proximo({"pagina": 3}, {"o": "pagina", "v": "4"})["pagina"] == 4
    assert proximo({"pagina": 3}, {"o": "agrupar", "v": "tipo"})["pagina"] == 1  # mudar o Exibir volta à primeira página


def test_a_linha_tem_as_acoes_a_aplicacao_e_mostra_lida_e_salva(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    ex = tela["Exibir"]()
    custos = next(n for n in NOVIDADES if n.tela == "/custos")
    linha = tela["_linha"](custos, Marcas(), ex, False, DEZ_14)
    textos = list(_textos(linha))
    assert "Abrir" in textos and "Marcar como lida" in textos and "Salvar para ler depois" in textos
    assert "Ir para Custos" in textos and f"{custos.quando.day:02d}/{custos.quando.month:02d}/2026" in textos
    assert "Todas as aplicações" in textos and "nao-lida" in _props(linha)["className"].split()  # Custos é da conta inteira
    botoes = [_props(c)["id"] for c in _componentes(linha) if isinstance(c, dash.html.Button)]
    assert {"tipo": tela["NOTA"], "o": "lida", "v": custos.chave, "k": "tabela"} in botoes
    assert {"tipo": tela["CLIQUE"], "o": "abrir", "v": custos.chave, "k": "linha"} in botoes  # o título abre a novidade
    lida = tela["_linha"](custos, Marcas((custos.chave,), (custos.chave,)), ex, True, DEZ_14)
    textos = list(_textos(lida))
    assert {"lida", "aberta"} <= set(_props(lida)["className"].split()) and "★" in textos and "Marcar como não lida" in textos and "Tirar dos salvos" in textos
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


def test_o_item_mostra_a_badge_do_tipo_e_a_da_aplicacao() -> None:
    tela = _tela()
    maria = next(n for n in NOVIDADES if n.nome_da_aplicacao == "Maria")
    item = tela["_item"](maria, True, Marcas(), tela["Exibir"]())
    textos = list(_textos(item))
    assert maria.nome_do_tipo in textos and "Maria" in textos
    assert [c for c in _componentes(item) if "nov-app" in str(_props(c).get("className", "")).split()]
    compacta = list(_textos(tela["_item"](maria, False, Marcas(), tela["Exibir"](densidade="compacta"))))
    assert "Maria" not in compacta


def test_a_lida_fica_com_a_bolinha_cinza_na_lista() -> None:
    tela = _tela()
    n, ex = NOVIDADES[0], tela["Exibir"]()
    lida, nao_lida = tela["_item"](n, False, Marcas((n.chave,)), ex), tela["_item"](n, False, Marcas(), ex)
    assert "lida" in _props(lida)["className"].split() and "nao-lida" in _props(nao_lida)["className"].split()
    for item, cinza in ((lida, True), (nao_lida, False)):
        ponto = next(c for c in _componentes(item) if "alr-item-ponto" in str(_props(c).get("className", "")))
        assert ("lida" in _props(ponto)["className"].split()) is cinza


def test_so_o_clique_marca_como_lida_e_o_sino_cai(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    g = Guarda()
    monkeypatch.setattr(notificacoes, "guarda", lambda: g)
    padrao_f, padrao_e = tela["Filtro"]()._asdict(), tela["Exibir"]()._asdict()
    assert tela["contar_no_sino"](0, 0)[:2] == (str(len(NOVIDADES)), False)
    # Abrir a tela sem escolher nada não marca a primeira da lista.
    monkeypatch.setattr(dash, "ctx", _Ctx("notif-escolha"))
    assert tela["atualizar"]({}, padrao_f, padrao_e, 0, "")[-1] is dash.no_update and g.marcas(notificacoes.LOCAL).lidos == ()
    # O clique numa novidade marca; a escolha guarda a aberta.
    n = NOVIDADES[3]
    assert tela["proxima"]({}, {"o": "abrir", "v": n.chave}) == {"aberta": n.chave}
    corpo, *_, lido = tela["atualizar"]({"aberta": n.chave}, padrao_f, padrao_e, 0, "")
    assert lido is not dash.no_update and n.chave in g.marcas(notificacoes.LOCAL).lidos and len(_com_classe(dash.html.Div(corpo), "alr-item")) == len(NOVIDADES)
    assert tela["contar_no_sino"](0, 1)[:2] == (str(len(NOVIDADES) - 1), len(NOVIDADES) == 1)
    # Salvar, não lida, todas lidas, filtrar e mudar o Exibir não marcam pela escolha.
    for gatilho in ("notif-marcou", tela["FILTRO"], tela["EXIBIR"]):
        monkeypatch.setattr(dash, "ctx", _Ctx(gatilho))
        assert tela["atualizar"]({"aberta": NOVIDADES[-1].chave}, padrao_f, padrao_e, 1, "")[-1] is dash.no_update


def test_a_pagina_reage_ao_filtro_a_busca_ao_exibir_e_as_marcas(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    g = Guarda()
    monkeypatch.setattr(notificacoes, "guarda", lambda: g)
    monkeypatch.setattr(dash, "ctx", _Ctx("nov-filtro"))
    f, e = tela["Filtro"]()._asdict(), tela["Exibir"]()._asdict()
    corpo, _, rotulo, _, rotulo_do_tipo, *_ = tela["atualizar"]({}, {**f, "mes": "2026-11"}, e, 0, "")
    assert rotulo == "Novembro de 2026" and rotulo_do_tipo == "Todos os tipos"
    assert len(_com_classe(dash.html.Div(corpo), "alr-item")) == sum(1 for n in NOVIDADES if n.quando.month == 11)
    notificacoes.marcar_lidos(g, notificacoes.LOCAL, [NOVIDADES[0].chave], [n.chave for n in NOVIDADES])
    _, _, rotulo, _, rotulo_do_tipo, *_ = tela["atualizar"]({}, {**f, "situacao": "lidas", "tipo": "tela"}, e, 1, "")
    assert rotulo == "Todos os meses" and rotulo_do_tipo == "Telas novas"
    corpo, situacao, *_ = tela["atualizar"]({}, {**f, "situacao": "lidas"}, e, 1, "")
    assert len(_com_classe(dash.html.Div(corpo), "alr-item")) == 1 and f"1 de {len(NOVIDADES)} novidades" in " ".join(_textos(dash.html.Div(corpo)))
    lidas = next(s for s in _com_classe(situacao, "nvt-segmento") if "Lidas" in list(_textos(s)))
    assert list(_textos(lidas)) == ["Lidas", "1"] and "ativo" in _props(lidas)["className"].split()
    corpo = tela["atualizar"]({}, f, e, 1, "zzz")[0]
    textos = list(_textos(dash.html.Div(corpo)))
    assert "Nenhuma novidade com esses filtros." in textos and "Limpar busca e filtros" in textos
    # O Exibir muda a lista e o miolo do menu.
    corpo, *_, miolo, rodape, _ = tela["atualizar"]({}, f, {**e, "painel": "desligado"}, 1, "")
    assert _com_classe(dash.html.Div(corpo), "nvt-tabela") and rodape and "Restaurar padrão" in list(_textos(dash.html.Div(miolo)))


def test_os_cliques_do_exibir_e_dos_filtros(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    clique = tela["CLIQUE_DA_TABELA"]
    monkeypatch.setattr(dash, "ctx", _Ctx({"tipo": clique, "o": "limpar", "v": "tudo", "k": ""}))
    assert tela["escolher_na_lista"]([1], {"tipo": "tela"}, {}) == (tela["Filtro"]()._asdict(), dash.no_update, "")
    monkeypatch.setattr(dash, "ctx", _Ctx({"tipo": clique, "o": "tipo", "v": "tela", "k": ""}))
    filtro, exibir, busca = tela["escolher_na_lista"]([1], {}, {})
    assert filtro["tipo"] == "tela" and exibir is dash.no_update and busca is dash.no_update
    monkeypatch.setattr(dash, "ctx", _Ctx({"tipo": clique, "o": "painel", "v": "desligado", "k": ""}))
    filtro, exibir, busca = tela["escolher_na_lista"]([1], {"tipo": "tela", "pagina": 2}, {})
    assert exibir["painel"] == "desligado" and filtro["tipo"] == "tela" and filtro["pagina"] == 1 and busca is dash.no_update
    monkeypatch.setattr(dash, "ctx", _Ctx({"tipo": clique, "o": "restaurar", "v": "padrao", "k": ""}))
    assert tela["escolher_na_lista"]([1], {}, {"painel": "embaixo"})[1] == tela["Exibir"]()._asdict()
    monkeypatch.setattr(dash, "ctx", _Ctx({"tipo": clique, "o": "painel", "v": "embaixo", "k": ""}, 0))
    with pytest.raises(dash.exceptions.PreventUpdate):
        tela["escolher_na_lista"]([0], {}, {})


def _campo_da_pagina(rodape: Any) -> Any:
    return next(c for c in _componentes(rodape) if _props(c).get("id") == "nov-pagina-campo")


def test_a_paginacao_so_com_o_painel_desligado_vai_e_volta_e_aceita_a_pagina_digitada(monkeypatch: pytest.MonkeyPatch) -> None:
    """15/12, pedido da Nicole: sem o menu de linhas por página; "Página [n] de N", com o número para digitar."""
    tela = _tela()
    g = Guarda()
    monkeypatch.setattr(notificacoes, "guarda", lambda: g)
    monkeypatch.setattr(dash, "ctx", _Ctx("nov-filtro"))
    f, e = tela["Filtro"]()._asdict(), {**tela["Exibir"]()._asdict(), "painel": "desligado"}
    *_, rodape, _ = tela["atualizar"]({}, {**f, "pagina": 2}, e, 1, "")
    paginas = -(-len(NOVIDADES) // tela["LINHAS_POR_PAGINA"])
    assert _props(_campo_da_pagina(rodape))["value"] == 2 and paginas >= 3 and f"de {paginas}" in list(_textos(dash.html.Div(rodape)))
    assert "Linhas por página" not in list(_textos(dash.html.Div(rodape)))
    # Passar da última página cai na última; trocar o filtro volta para a primeira.
    *_, rodape, _ = tela["atualizar"]({}, {**f, "pagina": 99}, e, 1, "")
    assert _props(_campo_da_pagina(rodape))["value"] == paginas
    *_, rodape, _ = tela["atualizar"]({}, {**f, "pagina": 2, "situacao": "lidas"}, e, 1, "")
    assert _props(_campo_da_pagina(rodape))["value"] == 1 and "de 1" in list(_textos(dash.html.Div(rodape)))
    # Com o painel ligado, a lista rola por dentro e não há paginação.
    *_, rodape, _ = tela["atualizar"]({}, f, tela["Exibir"]()._asdict(), 1, "")
    assert rodape == []
    clique = tela["CLIQUE_DA_TABELA"]
    monkeypatch.setattr(dash, "ctx", _Ctx({"tipo": clique, "o": "pagina", "v": "3", "k": ""}))
    assert tela["escolher_na_lista"]([1], {"pagina": 1}, e)[0]["pagina"] == 3
    # A página digitada: vai até ela, e o campo fica como está.
    assert tela["digitar_a_pagina"](3, {"pagina": 1}, e, "") == ({**tela["Filtro"]()._asdict(), "pagina": 3}, dash.no_update)
    # Passar do limite leva à última, e zero à primeira; o campo mostra a página acertada.
    assert tela["digitar_a_pagina"](99, {"pagina": 1}, e, "") == ({**tela["Filtro"]()._asdict(), "pagina": paginas}, paginas)
    assert tela["digitar_a_pagina"](0, {"pagina": 1}, e, "") == (dash.no_update, 1)
    # Vazio, ou a mesma página, não muda nada.
    for nada in (None, 1):
        with pytest.raises(dash.exceptions.PreventUpdate):
            tela["digitar_a_pagina"](nada, {"pagina": 1}, e, "")


def test_as_setas_da_paginacao_nunca_repetem_o_id(monkeypatch: pytest.MonkeyPatch) -> None:
    """Na página 2, a primeira e a anterior levam à mesma página; com o mesmo id, o Dash não disparava o clique
    (achado em 15/12)."""
    tela = _tela()
    monkeypatch.setattr(notificacoes, "guarda", lambda: Guarda())
    paginas = -(-len(NOVIDADES) // tela["LINHAS_POR_PAGINA"])
    ex = tela["Exibir"](painel="desligado")
    for pagina in range(1, paginas + 1):
        rodape = dash.html.Div(tela["miolo_do_rodape"](tela["Filtro"](pagina=pagina), ex, Marcas()))
        ids = [str(_props(c)["id"]) for c in _componentes(rodape) if _props(c).get("id")]
        assert len(ids) == len(set(ids)), pagina


def test_o_sino_leva_para_a_pagina_unica() -> None:
    from painel.componentes.menu import topo_da_tela

    links = [c for c in _componentes(topo_da_tela()) if "menu-sino-todas" in str(_props(c).get("className", ""))]
    assert links and _props(links[0])["href"] == "/notificacoes"


# ── O sino do menu ──────────────────────────────────────────────────────────


def test_o_sino_mostra_as_ultimas_e_o_que_falta_ler() -> None:
    tela = _tela()
    primeira = NOVIDADES[0]
    lista = tela["lista_do_sino"](Marcas((primeira.chave,)))
    # 14/12: até 20, com rolagem na lista (o resto fica em Ver todas).
    assert len(lista) == min(len(NOVIDADES), tela["ULTIMAS_NO_SINO"]) == 20
    assert [_props(x)["href"] for x in lista] == [f"/notificacoes/{n.chave}" for n in NOVIDADES[:20]]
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
    numero, escondido, lista, resumo = tela["contar_no_sino"](0, 0)
    assert (numero, escondido, resumo) == (str(len(NOVIDADES)), False, f"{len(NOVIDADES)} não lidas") and len(lista) == 20
    notificacoes.marcar_lidos(g, notificacoes.LOCAL, [n.chave for n in NOVIDADES], [n.chave for n in NOVIDADES])
    numero, escondido, lista, resumo = tela["contar_no_sino"](0, 1)
    assert (numero, escondido, resumo) == ("0", True, "Tudo lido")
    assert not [x for x in lista if "nao-lida" in str(_props(x)["className"])]


def test_o_menu_lateral_nao_tem_mais_notificacoes_nem_a_conta() -> None:
    """14/12: o sino e o perfil ficam só na barra do topo; o menu lateral não repete nenhum dos dois."""
    from painel.componentes.menu import menu

    montado = menu()
    ids = [_props(c).get("id") for c in _componentes(montado)]
    assert {"tipo": "menu-link", "caminho": "/notificacoes"} not in ids and "menu-sino" not in ids and "menu-alertas-n" not in ids
    textos = list(_textos(montado))
    assert "Sem login nesta máquina" not in textos and "Entrou com o Google" not in textos and "Notificações" not in textos


def _ids(montado: Any) -> list[str]:
    import json

    return [json.dumps(i, sort_keys=True) if isinstance(i, dict) else str(i) for c in _componentes(montado) if (i := _props(c).get("id")) is not None]


def test_nenhum_id_repetido_em_nenhuma_visualizacao(monkeypatch: pytest.MonkeyPatch) -> None:
    """Com id repetido o Dash não dispara o clique: o item da lista e "Próxima não lida" da mesma novidade
    tinham o mesmo id, e clicar nela na lista não abria nada (achado em 14/12)."""
    tela = _tela()
    monkeypatch.setattr(notificacoes, "guarda", lambda: Guarda())
    lida = Marcas((NOVIDADES[0].chave,))
    montados = [tela["layout"](), dash.html.Div(tela["corpo"]({}, lida)), dash.html.Div(tela["corpo"]({"aberta": NOVIDADES[2].chave}, lida))]
    for painel in ("direita", "embaixo", "desligado"):
        for densidade in ("confortavel", "compacta"):
            for agrupar in ("data", "nenhum"):
                ex = tela["Exibir"](painel=painel, densidade=densidade, agrupar=agrupar)
                montados.append(dash.html.Div(tela["corpo"]({"aberta": NOVIDADES[1].chave}, lida, tela["Filtro"](), ex)))
                montados.append(dash.html.Div(tela["corpo"]({}, lida, tela["Filtro"](), ex, "palavra que não existe")))
    for montado in montados:
        ids = _ids(montado)
        repetidos = {i for i in ids if ids.count(i) > 1}
        assert not repetidos, repetidos
