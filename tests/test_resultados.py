"""A tela Resultados (layout novo, etapa 2): os cliques, os recortes, o incidente e as outras aplicações."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime, timedelta
from typing import Any

import dash
import pytest
from dash.development.base_component import Component

import painel.app  # noqa: F401  (registra as telas)
from painel.componentes import conversas
from painel.dados.modelo import FUSO

HIFENS = "-‐‑‒–—−"
PESSOA_PRESA = "3df874f2-675a-4c43-9ec7-480f7c702f50"


def _tela() -> dict[str, Any]:
    return next(p for p in dash.page_registry.values() if p["name"] == "Resultados")["layout"].__globals__


def _textos(no: Any) -> Iterator[str]:
    if isinstance(no, str):
        yield no
    elif isinstance(no, (list, tuple)):
        for filho in no:
            yield from _textos(filho)
    elif isinstance(no, Component):
        if type(no).__name__ == "Code":
            return
        props = no.to_plotly_json()["props"]
        for atributo in ("aria-label", "title"):
            if isinstance(props.get(atributo), str):
                yield props[atributo]
        yield from _textos(props.get("children"))


def _clique(o: str, v: str) -> dict[str, Any]:
    return {"tipo": "result-clique", "o": o, "v": v}


def test_os_cliques_escolhem_e_tiram() -> None:
    t = _tela()
    Escolha, proxima = t["Escolha"], t["proxima"]
    e, _ = proxima(Escolha(), _clique("fluxo", PESSOA_PRESA))
    assert e.fluxo == PESSOA_PRESA and proxima(e, _clique("fluxo", PESSOA_PRESA))[0].fluxo is None
    e, tira_o_dia = proxima(Escolha(), _clique("trecho", "2026-11-19:2026-11-24"))
    assert e.dias_do_trecho == (date(2026, 11, 19), date(2026, 11, 24)) and tira_o_dia
    assert proxima(Escolha("maria", PESSOA_PRESA, "a:b", "x"), _clique("tirar", "tudo")) == (Escolha(), True)
    assert proxima(Escolha(), _clique("app", "coilab"))[0] == Escolha("coilab")


def test_a_maior_sequencia_de_dias_e_o_incidente() -> None:
    d = date(2026, 11, 1)
    dias = [d, d + timedelta(days=5), d + timedelta(days=6), d + timedelta(days=7), d + timedelta(days=20)]
    assert conversas.maior_sequencia(dias) == dias[1:4]
    assert conversas.maior_sequencia([]) == []


ESCOLHAS = [{}, {"fluxo": PESSOA_PRESA}, {"motivo": "rg_nao_encontrado"}, {"motivo": "motivo_que_nao_existe"}, {"fluxo": "fluxo_sem_conversa"}]


@pytest.mark.parametrize("escolha", ESCOLHAS, ids=lambda e: ",".join(f"{k}={v[:8]}" for k, v in e.items()) or "nada")
@pytest.mark.parametrize("com_dia", [False, True], ids=["periodo", "dia"])
def test_cada_recorte_monta_a_tela_sem_hifen(escolha: dict[str, str], com_dia: bool, cenario: str) -> None:
    t = _tela()
    dia = (datetime.now(FUSO) - timedelta(days=1)).date() if com_dia else None
    textos = list(_textos(t["corpo"](t["ler"]("30dias", None, None, dia), t["Escolha"](**escolha))))
    assert textos
    assert not [x for x in textos if any(h in x for h in HIFENS)]
    assert not [x for x in textos if "sem dados" in x.lower()]


def test_o_incidente_simulado_aparece_em_tres_partes() -> None:
    t = _tela()
    texto = " ".join(_textos(t["corpo"](t["ler"]("30dias", None, None), t["Escolha"]())))
    assert "Antes, durante e depois do incidente do Verde" in texto and "antes de" in texto and "depois de" in texto


@pytest.mark.parametrize("app", ["email", "autoriza", "paineis", "coilab"])
def test_a_outra_aplicacao_mostra_o_lugar_dos_numeros(app: str) -> None:
    t = _tela()
    texto = " ".join(_textos(t["corpo"](t["ler"]("30dias", None, None), t["Escolha"](app))))
    assert "ainda não está conectada ao Visor" in texto and texto.count("[n]") >= 3
