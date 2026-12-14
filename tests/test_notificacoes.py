"""Notificações (14/12): as novidades do Visor, com lido, não lido e salvo por pessoa, valendo em qualquer computador."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import dash
import pytest

from painel import notificacoes
from painel.notificacoes import Guarda, Marcas
from painel.novidades import NOVIDADES, TIPOS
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


def test_a_lista_vem_separada_por_mes() -> None:
    textos = list(_textos(_tela()["corpo"]({}, Marcas())))
    assert textos.index("Dezembro de 2026") < textos.index("Novembro de 2026")
    sem_foto = next(n for n in NOVIDADES if not n.foto)
    montado = _tela()["corpo"]({"aberta": sem_foto.chave}, Marcas())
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
    textos = list(_textos(tela["corpo"]({}, marcas)))
    n = len(NOVIDADES)
    assert f"Não lidas {n - 1}" in textos and "Lidas 1" in textos and "Salvas 1" in textos
    # Sem escolha, abre em Não lidas; sem nenhuma não lida, em Lidas.
    assert tela["lista_e_aberta"](tela["Escolha"](), marcas)[2] == "naolidas"
    todas = Marcas(tuple(x.chave for x in NOVIDADES))
    assert tela["lista_e_aberta"](tela["Escolha"](), todas)[2] == "lidas"
    assert "Tudo lido." in list(_textos(tela["corpo"]({"aba": "naolidas"}, todas)))
    assert "Nenhuma novidade salva. Abra uma e use ☆ para salvar." in list(_textos(tela["corpo"]({"aba": "salvas"}, Marcas())))


def test_o_detalhe_tem_foto_passos_e_os_botoes() -> None:
    tela = _tela()
    n = NOVIDADES[0]
    montado = tela["corpo"]({"aberta": n.chave}, Marcas((n.chave,), (n.chave,)))
    textos = list(_textos(montado))
    assert n.titulo in textos and "COMO USAR" in textos and "★ Salva" in textos and "Marcar como não lida" in textos
    fotos = [c for c in _componentes(montado) if _props(c).get("alt") == n.descricao_da_foto]
    assert fotos and str(_props(fotos[0])["src"]).endswith(f"novidades/{n.foto}")
    assert [c for c in _componentes(montado) if _props(c).get("href") == n.tela]
    # Não lida: ponto verde e nada de "Marcar como não lida".
    nao_lida = tela["corpo"]({"aberta": n.chave}, Marcas())
    assert "Marcar como não lida" not in list(_textos(nao_lida))
    assert [c for c in _componentes(nao_lida) if "alr-item-ponto" in str(_props(c).get("className", ""))]


def test_a_aberta_continua_na_lista_de_nao_lidas_depois_de_lida() -> None:
    tela = _tela()
    n = NOVIDADES[1]
    visiveis, aberta, aba = tela["lista_e_aberta"](tela["Escolha"]("naolidas", n.chave), Marcas((n.chave,)))
    assert aba == "naolidas" and aberta is n and n in visiveis


def test_o_telegram_tem_o_link_e_diz_que_os_alertas_estao_la(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    monkeypatch.delenv("PAINEL_TELEGRAM_GRUPO", raising=False)
    sem_link = " ".join(_textos(tela["_telegram"]()))
    assert "Os alertas das aplicações não aparecem aqui" in sem_link and "Peça o link de entrada" in sem_link
    monkeypatch.setenv("PAINEL_TELEGRAM_GRUPO", "https://t.me/+exemplo")
    links = [c for c in _componentes(tela["_telegram"]()) if _props(c).get("href") == "https://t.me/+exemplo"]
    assert links and "Entrar no grupo do Telegram" in " ".join(_textos(links[0]))
    monkeypatch.setenv("PAINEL_TELEGRAM_GRUPO", "javascript:alert(1)")
    assert not [c for c in _componentes(tela["_telegram"]()) if _props(c).get("href")]


class _Ctx:
    def __init__(self, triggered_id: Any, valor: int = 1) -> None:
        self.triggered_id = triggered_id
        self.triggered = [{"value": valor}]


def test_abrir_marca_como_lida_e_o_sino_cai(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    g = Guarda()
    monkeypatch.setattr(notificacoes, "guarda", lambda: g)
    assert tela["contar_no_menu"](0, 0) == (str(len(NOVIDADES)), False)
    n = NOVIDADES[0]
    monkeypatch.setattr(dash, "ctx", _Ctx("notif-escolha"))
    _, lido = tela["atualizar"]({"aberta": n.chave}, 0)
    assert lido is not dash.no_update and n.chave in g.marcas(notificacoes.LOCAL).lidos
    assert tela["contar_no_menu"](0, 1) == (str(len(NOVIDADES) - 1), len(NOVIDADES) == 1)
    # Salvar, não lida e todas lidas não marcam pela escolha.
    monkeypatch.setattr(dash, "ctx", _Ctx("notif-marcou"))
    assert tela["atualizar"]({"aberta": NOVIDADES[-1].chave}, 1)[1] is dash.no_update


def test_salvar_nao_lida_e_todas_lidas(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    g = Guarda()
    monkeypatch.setattr(notificacoes, "guarda", lambda: g)
    nota = tela["NOTA"]
    for o, v in (("todaslidas", "todas"), ("naolida", NOVIDADES[0].chave), ("salvar", NOVIDADES[0].chave), ("salvar", "nao-existe")):
        monkeypatch.setattr(dash, "ctx", _Ctx({"tipo": nota, "o": o, "v": v, "k": ""}))
        tela["anotar"]([1])
    marcas = g.marcas(notificacoes.LOCAL)
    assert set(marcas.lidos) == {n.chave for n in NOVIDADES[1:]} and marcas.salvos == (NOVIDADES[0].chave,)
    assert tela["contar_no_menu"](0, 0) == ("1", False)
    monkeypatch.setattr(dash, "ctx", _Ctx({"tipo": nota, "o": "salvar", "v": NOVIDADES[0].chave, "k": ""}, 0))
    with pytest.raises(dash.exceptions.PreventUpdate):
        tela["anotar"]([0])


def test_o_sino_nao_troca_a_visao_do_menu() -> None:
    """14/12: abrir as Notificações deixa o menu na visão em que a pessoa estava."""
    from painel.componentes.menu import caminhos_por_visao

    assert all("/notificacoes" not in caminhos for caminhos in caminhos_por_visao().values())
