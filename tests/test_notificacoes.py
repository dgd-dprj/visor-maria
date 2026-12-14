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


TODOS = {"mes": "todos"}
DEZ_14 = date(2026, 12, 14)


def _com_foto_e_outra_tela() -> Novidade:
    return next(n for n in NOVIDADES if n.foto and n.tela.split("?")[0] not in ("/notificacoes", "/gestao/maria"))


def test_a_lista_vem_separada_por_mes() -> None:
    textos = list(_textos(_tela()["corpo"](TODOS, Marcas())))
    assert textos.index("Dezembro de 2026") < textos.index("Novembro de 2026")
    sem_foto = next(n for n in NOVIDADES if not n.foto)
    montado = _tela()["corpo"]({**TODOS, "aberta": sem_foto.chave}, Marcas())
    assert not [c for c in _componentes(montado) if "nov-foto" in str(_props(c).get("className", ""))]


# ── Na tela ───────────────────────────────────────────────────────────────────


def _tela() -> dict[str, Any]:
    return next(p for p in dash.page_registry.values() if p["path"] == "/notificacoes")["layout"].__globals__


def test_o_endereco_antigo_abre_as_notificacoes() -> None:
    import painel.app

    servidor = getattr(painel.app, "server", None) or painel.app.app.server
    # Chama a regra direto: outros testes deixam ganchos de login no servidor compartilhado.
    with servidor.test_request_context("/alertas"):
        resposta = servidor.view_functions["/alertas"]()
    assert resposta.status_code == 301
    assert resposta.headers["Location"].endswith("/notificacoes")


def test_as_abas_sao_nao_lidas_lidas_e_salvas() -> None:
    tela = _tela()
    primeira, segunda = NOVIDADES[0], NOVIDADES[1]
    marcas = Marcas((primeira.chave,), (segunda.chave,))
    textos = list(_textos(tela["corpo"](TODOS, marcas)))
    n = len(NOVIDADES)
    assert f"Não lidas {n - 1}" in textos and "Lidas 1" in textos and "Salvas 1" in textos
    # Sem escolha, abre em Não lidas; sem nenhuma não lida, em Lidas.
    assert tela["lista_e_aberta"](tela["Escolha"](mes="todos"), marcas)[2] == "naolidas"
    todas = Marcas(tuple(x.chave for x in NOVIDADES))
    assert tela["lista_e_aberta"](tela["Escolha"](mes="todos"), todas)[2] == "lidas"
    assert "Tudo lido." in list(_textos(tela["corpo"]({**TODOS, "aba": "naolidas"}, todas)))
    assert "Nenhuma novidade salva. Abra uma e use ☆ para salvar." in list(_textos(tela["corpo"]({**TODOS, "aba": "salvas"}, Marcas())))


def test_as_abas_contam_so_o_que_os_filtros_deixam_ver() -> None:
    tela = _tela()
    de_novembro = [n for n in NOVIDADES if n.quando.month == 11]
    textos = list(_textos(tela["corpo"]({"mes": "2026-11"}, Marcas())))
    assert f"Não lidas {len(de_novembro)}" in textos
    # O sino continua contando todas as não lidas.
    assert len(tela["nao_lidas"](Marcas())) == len(NOVIDADES)


def test_a_tela_abre_no_mes_atual_e_o_filtro_mostra_os_outros() -> None:
    tela = _tela()
    Escolha = tela["Escolha"]
    assert {n.quando.month for n in tela["filtradas"](Escolha(), agora=DEZ_14)} == {12}
    assert {n.quando.month for n in tela["filtradas"](Escolha(mes="2026-11"), agora=DEZ_14)} == {11}
    assert len(tela["filtradas"](Escolha(mes="todos"), agora=DEZ_14)) == len(NOVIDADES)
    assert tela["rotulo_do_mes"](Escolha(), DEZ_14) == "dezembro de 2026"
    assert tela["rotulo_do_mes"](Escolha(mes="todos"), DEZ_14) == "Todos os meses"
    # O mês atual entra no filtro mesmo sem novidade, e a tela diz que não há nada ainda.
    janeiro = date(2027, 1, 5)
    assert tela["meses_do_filtro"](janeiro)[:3] == ["2027-01", "2026-12", "2026-11"]
    textos = list(_textos(tela["corpo"]({}, Marcas(), agora=janeiro)))
    assert "Nenhuma novidade em janeiro de 2027 ainda." in textos and "Ver todos os meses" in textos
    chips = list(_textos(tela["opcoes_do_mes"](Escolha(), janeiro)))
    assert chips[:3] == ["janeiro de 2027", "dezembro de 2026", "novembro de 2026"] and "Todos os meses" in chips


def test_o_filtro_de_tipo() -> None:
    tela = _tela()
    telas_novas = tela["filtradas"](tela["Escolha"](mes="todos", tipo="tela"))
    assert telas_novas and all(n.tipo == "tela" for n in telas_novas)
    assert tela["rotulo_do_tipo"](tela["Escolha"](tipo="botao")) == "Botões novos"
    assert [v for v, _ in tela["TIPOS_DO_FILTRO"]] == ["", "tela", "botao", "mudanca"]


def test_a_busca_nao_depende_de_acento_nem_de_maiuscula() -> None:
    tela = _tela()
    historico = next(n for n in NOVIDADES if n.chave == "historico-de-publicacoes")
    assert historico in tela["filtradas"](tela["Escolha"](mes="todos"), "HISTORICO publicacoes")
    botao = next(n for n in NOVIDADES if n.tipo == "botao")
    assert tela["bate_com_a_busca"](botao, "botao novo") and tela["bate_com_a_busca"](botao, "  ")
    assert not tela["filtradas"](tela["Escolha"](mes="todos"), "palavra que não existe")
    textos = list(_textos(tela["corpo"]({}, Marcas(), "zzz", DEZ_14)))
    assert "Nenhuma novidade com “zzz” em dezembro de 2026." in textos
    assert "Buscar em todos os meses" in textos and "Limpar busca e filtros" in textos


def test_os_filtros_mudam_a_escolha_e_limpar_volta_ao_comeco(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    proxima = tela["proxima"]
    assert proxima({"aberta": "x"}, {"o": "mes", "v": "2026-11"}) == tela["Escolha"](mes="2026-11")._asdict()
    assert proxima({}, {"o": "mes", "v": "2026-13"}) == tela["Escolha"]()._asdict()
    assert proxima({}, {"o": "tipo", "v": "tela"})["tipo"] == "tela"
    assert proxima({"mes": "todos", "tipo": "tela", "aba": "lidas"}, {"o": "limpar", "v": "tudo"}) == tela["Escolha"](aba="lidas")._asdict()
    monkeypatch.setattr(dash, "ctx", _Ctx({"tipo": tela["CLIQUE"], "o": "limpar", "v": "tudo", "k": ""}))
    assert tela["escolher"]([1], {"mes": "todos"})[1] == ""
    monkeypatch.setattr(dash, "ctx", _Ctx({"tipo": tela["CLIQUE"], "o": "tipo", "v": "tela", "k": ""}))
    assert tela["escolher"]([1], {})[1] is dash.no_update


def test_o_detalhe_tem_foto_passos_e_os_botoes() -> None:
    tela = _tela()
    n = _com_foto_e_outra_tela()
    montado = tela["corpo"]({**TODOS, "aberta": n.chave}, Marcas((n.chave,), (n.chave,)))
    textos = list(_textos(montado))
    assert n.titulo in textos and "COMO USAR" in textos and "★ Salva" in textos and "Marcar como não lida" in textos
    fotos = [c for c in _componentes(montado) if _props(c).get("alt") == n.descricao_da_foto]
    assert fotos and str(_props(fotos[0])["src"]).endswith(f"novidades/{n.foto}")
    links = [c for c in _componentes(montado) if _props(c).get("href") == n.tela]
    assert links and " ".join(_textos(links[0])).startswith("Ir para ")
    # Não lida: ponto verde e "Marcar como lida" no lugar de "Marcar como não lida".
    nao_lida = list(_textos(tela["corpo"]({**TODOS, "aberta": n.chave}, Marcas())))
    assert "Marcar como não lida" not in nao_lida and "Marcar como lida" in nao_lida
    assert [c for c in _componentes(tela["corpo"]({**TODOS, "aberta": n.chave}, Marcas())) if "alr-item-ponto" in str(_props(c).get("className", ""))]


def test_ir_para_diz_a_tela_e_some_na_propria_tela() -> None:
    tela = _tela()
    custos = next(n for n in NOVIDADES if n.tela == "/custos")
    assert tela["destino"](custos) == "Ir para Custos"
    propria = next(n for n in NOVIDADES if n.tela == "/notificacoes")
    assert tela["destino"](propria) is None
    maria = next(n for n in NOVIDADES if n.tela == "/gestao/maria")
    assert tela["destino"](maria) == "Ir para a tela da Maria"
    assert tela["destino"](custos, lambda _: None) == "Ir para a tela"
    textos = list(_textos(tela["corpo"]({**TODOS, "aberta": propria.chave}, Marcas())))
    assert not [x for x in textos if x.startswith("Ir para")]


def test_proxima_nao_lida() -> None:
    tela = _tela()
    a, b, c = NOVIDADES[0], NOVIDADES[1], NOVIDADES[2]
    assert tela["proxima_nao_lida"]([a, b, c], a, Marcas((b.chave,))) is c
    assert tela["proxima_nao_lida"]([a, b, c], c, Marcas()) is a
    assert tela["proxima_nao_lida"]([a, b], a, Marcas((b.chave,))) is None
    textos = list(_textos(tela["corpo"]({**TODOS, "aberta": a.chave}, Marcas((a.chave,)))))
    assert "Próxima não lida" in textos
    todas_lidas = Marcas(tuple(n.chave for n in NOVIDADES))
    assert "Próxima não lida" not in list(_textos(tela["corpo"]({**TODOS, "aba": "lidas", "aberta": a.chave}, todas_lidas)))


def test_a_aberta_continua_na_lista_de_nao_lidas_depois_de_lida() -> None:
    tela = _tela()
    n = NOVIDADES[1]
    visiveis, aberta, aba = tela["lista_e_aberta"](tela["Escolha"]("naolidas", n.chave, "todos"), Marcas((n.chave,)))
    assert aba == "naolidas" and aberta is n and n in visiveis
    # A exceção vale só para a aba: a busca e o tipo tiram a aberta da lista.
    outro_tipo = next(t for t in ("tela", "botao", "mudanca") if t != n.tipo)
    visiveis = tela["lista_e_aberta"](tela["Escolha"]("naolidas", n.chave, "todos", outro_tipo), Marcas((n.chave,)))[0]
    assert n not in visiveis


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


class _Ctx:
    def __init__(self, triggered_id: Any, valor: int = 1) -> None:
        self.triggered_id = triggered_id
        self.triggered = [{"value": valor}]


def test_so_o_clique_marca_como_lida_e_o_sino_cai(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    g = Guarda()
    monkeypatch.setattr(notificacoes, "guarda", lambda: g)
    assert tela["contar_no_menu"](0, 0)[:2] == (str(len(NOVIDADES)), False)
    # Trocar de aba, de mês ou de tipo não marca a primeira da lista.
    monkeypatch.setattr(dash, "ctx", _Ctx("notif-escolha"))
    for escolha in ({"aba": "naolidas"}, TODOS, {"tipo": "tela"}):
        assert tela["atualizar"](escolha, 0, "")[-1] is dash.no_update
    assert g.marcas(notificacoes.LOCAL).lidos == ()
    # O clique numa novidade marca.
    n = NOVIDADES[0]
    lido = tela["atualizar"]({**TODOS, "aberta": n.chave}, 0, "")[-1]
    assert lido is not dash.no_update and n.chave in g.marcas(notificacoes.LOCAL).lidos
    assert tela["contar_no_menu"](0, 1)[:2] == (str(len(NOVIDADES) - 1), len(NOVIDADES) == 1)
    # Salvar, não lida, todas lidas e a busca não marcam pela escolha.
    for gatilho in ("notif-marcou", tela["BUSCA"]):
        monkeypatch.setattr(dash, "ctx", _Ctx(gatilho))
        assert tela["atualizar"]({**TODOS, "aberta": NOVIDADES[-1].chave}, 1, "")[-1] is dash.no_update


def test_salvar_lida_nao_lida_e_todas_lidas(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    g = Guarda()
    monkeypatch.setattr(notificacoes, "guarda", lambda: g)
    nota = tela["NOTA"]
    monkeypatch.setattr(dash, "ctx", _Ctx({"tipo": nota, "o": "lida", "v": NOVIDADES[3].chave, "k": ""}))
    tela["anotar"]([1])
    assert g.marcas(notificacoes.LOCAL).lidos == (NOVIDADES[3].chave,)
    for o, v in (("todaslidas", "todas"), ("naolida", NOVIDADES[0].chave), ("salvar", NOVIDADES[0].chave), ("salvar", "nao-existe")):
        monkeypatch.setattr(dash, "ctx", _Ctx({"tipo": nota, "o": o, "v": v, "k": ""}))
        tela["anotar"]([1])
    marcas = g.marcas(notificacoes.LOCAL)
    assert set(marcas.lidos) == {n.chave for n in NOVIDADES[1:]} and marcas.salvos == (NOVIDADES[0].chave,)
    assert tela["contar_no_menu"](0, 0)[:2] == ("1", False)
    monkeypatch.setattr(dash, "ctx", _Ctx({"tipo": nota, "o": "salvar", "v": NOVIDADES[0].chave, "k": ""}, 0))
    with pytest.raises(dash.exceptions.PreventUpdate):
        tela["anotar"]([0])


def test_o_sino_nao_troca_a_visao_do_menu() -> None:
    """14/12: abrir as Notificações deixa o menu na visão em que a pessoa estava."""
    from painel.componentes.menu import caminhos_por_visao

    assert all("/notificacoes" not in caminhos for caminhos in caminhos_por_visao().values())


# ── O sino do menu ──────────────────────────────────────────────────────────


def test_o_sino_mostra_as_ultimas_e_o_que_falta_ler() -> None:
    tela = _tela()
    primeira = NOVIDADES[0]
    lista = tela["lista_do_sino"](Marcas((primeira.chave,)))
    assert len(lista) == min(len(NOVIDADES), tela["ULTIMAS_NO_SINO"]) == 5
    assert [_props(x)["href"] for x in lista] == [f"/notificacoes?n={n.chave}" for n in NOVIDADES[:5]]
    classes = [str(_props(x)["className"]) for x in lista]
    assert "nao-lida" not in classes[0] and all("nao-lida" in c for c in classes[1:])
    assert primeira.titulo in list(_textos(lista[0]))
    assert tela["resumo_do_sino"](Marcas()) == f"{len(NOVIDADES)} não lidas"
    assert tela["resumo_do_sino"](Marcas(tuple(n.chave for n in NOVIDADES[1:]))) == "1 não lida"
    assert tela["resumo_do_sino"](Marcas(tuple(n.chave for n in NOVIDADES))) == "Tudo lido"
    assert list(_textos(tela["lista_do_sino"](Marcas(), ()))) == ["Ainda não há novidades."]


def test_o_sino_conta_e_lista_para_cada_pessoa(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    g = Guarda()
    monkeypatch.setattr(notificacoes, "guarda", lambda: g)
    numero, escondido, lista, resumo = tela["contar_no_menu"](0, 0)
    assert (numero, escondido, resumo) == (str(len(NOVIDADES)), False, f"{len(NOVIDADES)} não lidas") and len(lista) == 5
    notificacoes.marcar_lidos(g, notificacoes.LOCAL, [n.chave for n in NOVIDADES], [n.chave for n in NOVIDADES])
    numero, escondido, lista, resumo = tela["contar_no_menu"](0, 1)
    assert (numero, escondido, resumo) == ("0", True, "Tudo lido")
    assert not [x for x in lista if "nao-lida" in str(_props(x)["className"])]


def _store(montado: Any, id_: Any) -> Any:
    return next(_props(c)["data"] for c in _componentes(montado) if _props(c).get("id") == id_)


def test_a_novidade_do_sino_abre_na_tela_e_fica_lida(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    g = Guarda()
    monkeypatch.setattr(notificacoes, "guarda", lambda: g)
    recente = NOVIDADES[2]
    montado = tela["layout"](n=recente.chave)
    escolha = _store(montado, "notif-escolha")
    assert escolha["aberta"] == recente.chave and escolha["modo"] == "ultimas"
    assert recente.chave in g.marcas(notificacoes.LOCAL).lidos and _store(montado, tela["LIDO"])  # o sino conta de novo
    assert recente.titulo in list(_textos(montado))
    # Aberta de novo, já lida: não marca nada; chave que não existe abre a tela como sempre.
    assert tela["abrir_pelo_endereco"](recente.chave)[1] is False
    assert tela["abrir_pelo_endereco"]("nao-existe") == (tela["Escolha"](), False)
    assert tela["abrir_pelo_endereco"](None) == (tela["Escolha"](), False)
    # A antiga, fora das últimas, não é marcada pela tela das últimas; na página Todas as novidades, abre no mês dela.
    antiga = next(n for n in NOVIDADES if n.quando.month == 11)
    tela["layout"](n=antiga.chave)
    assert antiga.chave not in g.marcas(notificacoes.LOCAL).lidos
    montado = tela["layout_todas"](n=antiga.chave)
    escolha = _store(montado, "notif-escolha")
    assert escolha["aberta"] == antiga.chave and escolha["mes"] == "2026-11" and escolha["modo"] == ""
    assert antiga.chave in g.marcas(notificacoes.LOCAL).lidos and antiga.titulo in list(_textos(montado))


def test_a_tela_mostra_as_ultimas_e_ver_todas_leva_a_pagina_inteira(monkeypatch: pytest.MonkeyPatch) -> None:
    """14/12, como Acessos e mudanças: as 8 mais novas e, no fim da lista, "Ver todas as novidades"."""
    tela = _tela()
    monkeypatch.setattr(notificacoes, "guarda", lambda: Guarda())
    montado = tela["layout"]()
    textos = list(_textos(montado))
    assert "Novidades do Visor" in textos and "Últimas novidades" in textos and f"{len(NOVIDADES)} não lidas" in textos
    itens = [c for c in _componentes(montado) if "alr-item" in str(_props(c).get("className", "")).split()]
    assert len(itens) == tela["ULTIMAS_NA_TELA"] == 8
    assert [_props(i)["id"]["v"] for i in itens] == [n.chave for n in NOVIDADES[:8]]
    link = next(c for c in _componentes(montado) if "nov-ver-todas" in str(_props(c).get("className", "")).split())
    assert _props(link)["href"] == "/notificacoes/todas" and "ver-historico" in _props(link)["className"]
    assert "Ver todas as novidades" in list(_textos(link))
    # Sem abas, sem busca nem filtros à vista (existem escondidos, para os callbacks), e com o quadro do Telegram.
    assert not [c for c in _componentes(montado) if "alr-aba" in str(_props(c).get("className", "")).split()]
    busca = next(c for c in _componentes(montado) if _props(c).get("className") == "nov-busca")
    assert _props(busca).get("hidden") is True
    filtros = next(c for c in _componentes(montado) if isinstance(c, dash.html.Div) and _props(c).get("hidden") is True)
    assert "notif-mes-caixa" in [_props(c).get("id") for c in _componentes(filtros)]
    assert "Grupo do Telegram: Monitoramento Maria CRC" in textos
    # A página Todas as novidades: a volta, o nome, os filtros e as abas; sem o Telegram.
    pagina = next(p for p in dash.page_registry.values() if p["path"] == "/notificacoes/todas")
    assert pagina["name"] == "Todas as novidades"
    todas = pagina["layout"]()
    textos = list(_textos(todas))
    voltar = next(c for c in _componentes(todas) if _props(c).get("className") == "hpub-voltar")
    assert _props(voltar)["href"] == "/notificacoes" and "Todas as novidades" in textos and "MÊS" in textos
    assert [c for c in _componentes(todas) if "alr-aba" in str(_props(c).get("className", "")).split()]
    assert "Grupo do Telegram: Monitoramento Maria CRC" not in textos


def test_o_clique_nas_ultimas_marca_como_lida(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    g = Guarda()
    monkeypatch.setattr(notificacoes, "guarda", lambda: g)
    monkeypatch.setattr(dash, "ctx", _Ctx("notif-escolha"))
    n = NOVIDADES[3]
    saida = tela["atualizar"]({"modo": "ultimas", "aberta": n.chave}, 0, "")
    assert saida[-1] is not dash.no_update and n.chave in g.marcas(notificacoes.LOCAL).lidos
    lista = saida[0]
    assert len([c for c in _componentes(lista) if "alr-item" in str(_props(c).get("className", "")).split()]) == 8
    # A escolha guarda o modo: trocar de novidade não leva para a página inteira.
    assert tela["proxima"]({"modo": "ultimas"}, {"o": "abrir", "v": n.chave})["modo"] == "ultimas"


def test_o_menu_tem_o_quadro_do_sino_com_ver_todas() -> None:
    from painel.componentes.menu import sino

    quadro = sino()
    ids = [_props(c).get("id") for c in _componentes(quadro)]
    assert {"tipo": "menu-link", "caminho": "/notificacoes"} in ids and "menu-alertas-n" in ids
    assert "menu-sino-lista" in ids and "menu-sino-resumo" in ids
    todas = [c for c in _componentes(quadro) if _props(c).get("className") == "menu-sino-todas"]
    assert todas and _props(todas[0])["href"] == "/notificacoes/todas" and "Ver todas" in list(_textos(todas[0]))
    tela = [c for c in _componentes(quadro) if _props(c).get("className") == "menu-sino-tela"]
    assert tela and _props(tela[0])["href"] == "/notificacoes"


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
        tela["corpo"]({"modo": "ultimas"}, lida),
        tela["corpo"](TODOS, lida),
        tela["corpo"]({}, Marcas(), "palavra que não existe", DEZ_14),  # o vazio com "Buscar em todos os meses"
        dash.html.Div([tela["filtros_do_topo"](tela["Escolha"]()), tela["corpo"]({"tipo": "tela", "mes": "2027-01"}, Marcas())]),
    ]
    for montado in montados:
        ids = _ids(montado)
        repetidos = {i for i in ids if ids.count(i) > 1}
        assert not repetidos, repetidos
