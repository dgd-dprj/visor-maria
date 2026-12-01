"""A tela Desempenho do atendimento (layout novo, etapa 2): os cliques, os recortes e as regras."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Any

import dash
import pytest
from dash.development.base_component import Component

import painel.app  # noqa: F401  (registra as telas)
from painel.dados.modelo import FUSO

HIFENS = "-‐‑‒–—−"
PESSOA_PRESA = "3df874f2-675a-4c43-9ec7-480f7c702f50"


def _tela() -> dict[str, Any]:
    return next(p for p in dash.page_registry.values() if p["name"] == "Desempenho do atendimento")["layout"].__globals__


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
    return {"tipo": "desemp-clique", "o": o, "v": v}


def test_os_cliques_escolhem_e_tiram() -> None:
    t = _tela()
    Escolha, proxima = t["Escolha"], t["proxima"]
    e, _ = proxima(Escolha(), _clique("grupo", "fora"))
    assert e.grupo == "fora"
    assert proxima(e, _clique("grupo", "fora"))[0].grupo is None
    e, _ = proxima(Escolha(grupo="fora", motivo="x"), _clique("grupo", "falha"))
    assert (e.grupo, e.motivo) == ("falha", None)
    e, tira_o_dia = proxima(Escolha(), _clique("trecho", "2026-11-16:2026-11-22"))
    assert e.dias_do_trecho is not None and tira_o_dia
    assert proxima(Escolha(PESSOA_PRESA, "fora", "x", "a:b"), _clique("tirar", "tudo")) == (Escolha(), True)
    # Como no canvas: a tela abre em Pessoa presa e o botão de cada fluxo troca de fluxo.
    assert Escolha().fluxo == PESSOA_PRESA
    assert proxima(Escolha(), _clique("fluxo", "cabb2495-4e12-4f4a-9956-3d20649059bc"))[0].fluxo == "cabb2495-4e12-4f4a-9956-3d20649059bc"
    # A faixa do mês de "Por que não concluíram": tira o trecho e o dia; "filtro" volta ao período.
    e, tira_o_dia = proxima(Escolha(trecho="a:b"), _clique("faixa", "mes"))
    assert (e.faixa, e.trecho, tira_o_dia) == ("mes", None, True)
    assert proxima(e, _clique("faixa", "filtro"))[0].faixa is None


ESCOLHAS = [
    {},
    {"fluxo": PESSOA_PRESA},
    {"grupo": "pararam"},
    {"grupo": "pararam", "motivo": "parou_2"},
    {"grupo": "falha", "motivo": "falha_infra_verde"},
    {"motivo": "dados_pessoa_nao_atendidos"},
    {"motivo": "motivo_que_nao_existe"},
]


@pytest.mark.parametrize("escolha", ESCOLHAS, ids=lambda e: ",".join(f"{k}={v[:8]}" for k, v in e.items()) or "nada")
@pytest.mark.parametrize("com_dia", [False, True], ids=["periodo", "dia"])
def test_cada_recorte_monta_a_tela_sem_hifen(escolha: dict[str, str], com_dia: bool, cenario: str) -> None:
    t = _tela()
    dia = (datetime.now(FUSO) - timedelta(days=1)).date() if com_dia else None
    dados = t["ler"]("30dias", None, None, dia)
    textos = list(_textos(t["corpo"](dados, t["Escolha"](**escolha))))
    assert textos
    assert not [x for x in textos if any(h in x for h in HIFENS)]
    assert not [x for x in textos if "sem dados" in x.lower()]


def test_o_trecho_do_historico_corta_o_funil() -> None:
    t = _tela()
    dados = t["ler"]("30dias", None, None)
    ontem = (datetime.now(FUSO) - timedelta(days=1)).date()
    texto = " ".join(_textos(t["corpo"](dados, t["Escolha"](trecho=f"{ontem.isoformat()}:{ontem.isoformat()}"))))
    assert f"Trecho {ontem:%d/%m} a {ontem:%d/%m}" in texto


def test_as_regras_tem_um_estado_cada(cenario: str) -> None:
    t = _tela()
    lista = t["regras"](t["ler"]("30dias", None, None))
    assert len(lista) == 4
    assert {r.estado for r in lista} <= {"cumpre", "atencao", "nao", "ler"}
    if cenario == "falha":
        assert all(r.estado == "ler" for r in lista)
