"""Lido, não lido e salvo nas Notificações (14/12): por pessoa, valendo em qualquer computador."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import dash
import pytest

from painel import notificacoes
from painel.dados.modelo import FUSO
from painel.notificacoes import Guarda, Marcas
from tests.test_regras_de_texto import _componentes, _props, _textos
from tests.test_tela_de_alertas import AGORA, HOJE, _dados, _tela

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


# ── Na tela ───────────────────────────────────────────────────────────────────


def _alertas() -> tuple[dict[str, Any], Any, list[Any]]:
    tela = _tela()
    dados = _dados(vazias=("alarmes",), **HOJE)
    return tela, dados, tela["todos_os_alertas"](dados)


def test_a_identidade_muda_quando_o_alerta_piora_ou_volta() -> None:
    tela, _, todos = _alertas()
    a = todos[0]
    assert tela["identidade"](a) != tela["identidade"](a._replace(nivel="critico"))
    assert tela["identidade"](a) != tela["identidade"](a._replace(inicio=datetime(2026, 12, 1, tzinfo=FUSO) + timedelta(days=3)))


def test_o_sino_conta_so_os_ativos_nao_lidos() -> None:
    tela, _, todos = _alertas()
    ativos = [a for a in todos if a.ativo]
    assert len(tela["nao_lidos"](todos, Marcas())) == len(ativos) >= 1
    lido = Marcas(tuple(tela["identidade"](a) for a in ativos))
    assert tela["nao_lidos"](todos, lido) == []


def test_abas_ponto_e_estrela() -> None:
    tela, dados, todos = _alertas()
    f = tela["filtros"](None, None, None, None, AGORA)
    base = [a for a in todos if tela["da_tela"](a, f)]
    ativo = next(a for a in base if a.ativo)
    resolvido = next(a for a in base if not a.ativo)
    marcas = Marcas((tela["identidade"](ativo),), (resolvido.chave,))
    n = len(base) - 1
    montado = tela["corpo"](dados, f, {}, None, marcas)
    textos = list(_textos(montado))
    assert f"Não lidas {n}" in textos and "Salvas 1" in textos and "Para você ler" in textos
    pontos = [c for c in _componentes(montado) if "alr-item-ponto" in str(_props(c).get("className", ""))]
    assert len(pontos) == n
    # Na aba Salvas, só o salvo, com a estrela e o botão ligado.
    salvas = tela["corpo"](dados, f, {"sit": "salvas"}, None, marcas)
    itens = [c for c in _componentes(salvas) if "alr-item " in str(_props(c).get("className", "")) + " "]
    assert len(itens) == 1 and "★ Salvo" in list(_textos(salvas))
    # Sem nada salvo, a aba explica como salvar.
    assert "Nenhum alerta salvo. Abra um alerta e use ☆ para salvar." in list(_textos(tela["corpo"](dados, f, {"sit": "salvas"}, None, Marcas())))


def test_o_aberto_continua_na_lista_de_nao_lidas_depois_de_lido() -> None:
    tela, _, todos = _alertas()
    f = tela["filtros"](None, None, None, None, AGORA)
    a = todos[1]
    lido = Marcas((tela["identidade"](a),))
    visiveis, aberto, sit = tela["visiveis_e_aberto"](todos, f, tela["Escolha"]("naolidas", a.chave), lido)
    assert sit == "naolidas" and aberto is a and a in visiveis


class _Ctx:
    def __init__(self, triggered_id: Any, valor: int = 1) -> None:
        self.triggered_id = triggered_id
        self.triggered = [{"value": valor}]


def test_o_clique_que_abre_marca_como_lido_e_o_sino_cai(monkeypatch: pytest.MonkeyPatch) -> None:
    tela, dados, todos = _alertas()
    g = Guarda()
    monkeypatch.setattr(notificacoes, "guarda", lambda: g)
    monkeypatch.setattr(tela["notificacoes"], "guarda", lambda: g)
    monkeypatch.setitem(tela, "ler", lambda: dados)
    f = tela["filtros"](None, None, None, None, dados.agora)
    ativo = next(a for a in todos if a.ativo and tela["da_tela"](a, f))
    antes = len(tela["nao_lidos"](todos, Marcas()))
    assert tela["contar_no_menu"](0, 0) == (str(antes), False)
    monkeypatch.setattr(dash, "ctx", _Ctx("alertas-escolha"))
    saida = tela["atualizar"](0, None, None, None, None, {"aberto": ativo.chave}, None, 0)
    assert saida[-1] is not dash.no_update
    assert tela["identidade"](ativo) in g.marcas(notificacoes.LOCAL).lidos
    assert tela["contar_no_menu"](0, 1) == (str(antes - 1), antes == 1)
    # O relógio redesenha sem marcar nada.
    monkeypatch.setattr(dash, "ctx", _Ctx("relogio"))
    assert tela["atualizar"](0, None, None, None, None, {}, None, 0)[-1] is dash.no_update


def test_salvar_nao_lida_e_todas_lidas(monkeypatch: pytest.MonkeyPatch) -> None:
    tela, dados, todos = _alertas()
    g = Guarda()
    monkeypatch.setattr(tela["notificacoes"], "guarda", lambda: g)
    monkeypatch.setitem(tela, "ler", lambda: dados)
    nota = tela["NOTA"]
    monkeypatch.setattr(dash, "ctx", _Ctx({"tipo": nota, "o": "todaslidas", "v": "todas", "k": ""}))
    tela["anotar"]([1])
    assert set(g.marcas(notificacoes.LOCAL).lidos) == {tela["identidade"](a) for a in todos}
    um = tela["identidade"](todos[0])
    monkeypatch.setattr(dash, "ctx", _Ctx({"tipo": nota, "o": "naolida", "v": um, "k": ""}))
    tela["anotar"]([1])
    assert um not in g.marcas(notificacoes.LOCAL).lidos
    monkeypatch.setattr(dash, "ctx", _Ctx({"tipo": nota, "o": "salvar", "v": todos[0].chave, "k": ""}))
    tela["anotar"]([1])
    assert g.marcas(notificacoes.LOCAL).salvos == (todos[0].chave,)
    # O botão que acabou de nascer (sem clique) não faz nada.
    monkeypatch.setattr(dash, "ctx", _Ctx({"tipo": nota, "o": "salvar", "v": todos[0].chave, "k": ""}, 0))
    with pytest.raises(dash.exceptions.PreventUpdate):
        tela["anotar"]([0])


def test_o_sino_nao_troca_a_visao_do_menu() -> None:
    """14/12: abrir as Notificações deixa o menu na visão em que a pessoa estava."""
    from painel.componentes.menu import caminhos_por_visao

    assert all("/alertas" not in caminhos for caminhos in caminhos_por_visao().values())
