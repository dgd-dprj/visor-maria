"""A tela Todas as mudanças (MudancasHistorico.dc.html, 07/12): os meses, os filtros e quem vê."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
from typing import Any

from painel.componentes.administracao import QuemVe
from painel.dados.modelo import FUSO
from painel.pages import todas_as_mudancas as tm
from painel.pages.todas_as_mudancas import Escolha

ADM = QuemVe(True, "", None)


def _textos(componente: Any) -> list[str]:
    if isinstance(componente, str):
        return [componente]
    if isinstance(componente, (list, tuple)):
        return [t for c in componente for t in _textos(c)]
    filhos = getattr(componente, "children", None)
    return _textos(filhos) if filhos is not None else []


def test_os_cartoes_sao_o_mes_anterior_e_o_corrente() -> None:
    assert tm.meses_dos_cartoes(datetime(2026, 12, 7, 11, 0, tzinfo=FUSO)) == (date(2026, 11, 1), date(2026, 12, 1))
    assert tm.meses_dos_cartoes(datetime(2027, 1, 3, 11, 0, tzinfo=FUSO)) == (date(2026, 12, 1), date(2027, 1, 1))


def test_o_mes_do_calendario() -> None:
    agora = datetime(2026, 12, 7, 11, 0, tzinfo=FUSO)
    assert tm.mes_de("2026-10", agora) == date(2026, 10, 1)
    assert tm.mes_de("2027-02", agora) == date(2026, 12, 1), "mês que ainda não chegou volta ao corrente"
    assert tm.mes_de(None, agora) == date(2026, 12, 1)


def test_a_tabela_tem_o_mes_inteiro_e_os_filtros_de_aplicacao_e_quem_fez() -> None:
    dados = tm.ler(None, ADM)
    todas = tm.filtradas(dados, Escolha())
    assert todas, "a fonte simulada tem mudanças no mês"
    app = todas[0].app
    assert all(m.app == app for m in tm.filtradas(dados, Escolha(app=app)))
    quem = todas[0].quem
    assert all(m.quem == quem for m in tm.filtradas(dados, Escolha(quem=quem)))
    assert tm.filtradas(dados, Escolha(quem="ninguém")) == []
    texto = " ".join(_textos(tm.corpo(dados, Escolha(quem="ninguém"))))
    assert "Nenhuma mudança com esse filtro." in texto
    assert "APLICAÇÃO" in texto and "QUEM FEZ" in texto and "Nunca mostra valores de segredos" in texto
    assert {"Maria", "Visor"} <= set(tm.aplicacoes(dados))


def test_quem_nao_e_da_administracao_nao_le_nem_ve() -> None:
    dados = tm.ler(None, QuemVe(False, "x@exemplo.org", None))
    assert not dados.pedidos and not dados.conta, "nem lê"
    texto = " ".join(_textos(tm.corpo(dados, Escolha())))
    assert "só para a administração" in texto


def test_a_tela_abre(layout_da_tela: Callable[[str], Any]) -> None:
    texto = " ".join(_textos(layout_da_tela("Todas as mudanças")))
    assert "Todas as mudanças" in texto and "TÉCNICA · SÓ ADMINISTRAÇÃO" in texto and "Acessos e mudanças" in texto
