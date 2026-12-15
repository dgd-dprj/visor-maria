"""A tela de cada aplicação na Gestão (layout novo, etapa 3): /gestao/<chave>."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import dash
import pytest
from dash.development.base_component import Component

import painel.app  # noqa: F401  (registra as telas)
from painel import aplicacoes

HIFENS = "-‐‑‒–—−"


def _tela() -> dict[str, Any]:
    return next(p for p in dash.page_registry.values() if p["name"] == "Aplicação")["layout"].__globals__


def _componentes(no: Any) -> Iterator[Component]:
    if isinstance(no, (list, tuple)):
        for filho in no:
            yield from _componentes(filho)
    elif isinstance(no, Component):
        yield no
        yield from _componentes(no.to_plotly_json()["props"].get("children"))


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


def _classes(c: Component) -> set[str]:
    return set(str(c.to_plotly_json()["props"].get("className") or "").split())


@pytest.mark.parametrize("app", aplicacoes.ORDEM)
def test_a_tela_de_cada_aplicacao_segue_as_regras(app: str, cenario: str) -> None:
    tela = _tela()["layout"](app=app)
    textos = list(_textos(tela))
    assert aplicacoes.NOMES[app] in textos
    assert not [t for t in textos if any(h in t for h in HIFENS)], app
    assert not [t for t in textos if "sem dados" in t.lower()]
    for bloco in (c for c in _componentes(tela) if {"indicador", "quadro"} & _classes(c)):
        notas = [c for c in _componentes(bloco) if "fonte-curta" in _classes(c)]
        assert notas, f"{app}: bloco sem fonte"
        if "reservado" not in _classes(bloco):
            assert "lido " in "".join(_textos(notas[0])), f"{app}: fonte sem hora"


def test_aplicacao_desconhecida_abre_a_maria() -> None:
    assert "Maria" in list(_textos(_tela()["layout"](app="nao_existe")))


def test_o_custo_so_e_lido_para_a_maria() -> None:
    # Como no canvas (01/12): nas outras, "[n]" e a etiqueta que falta; na Maria, o custo da IA.
    texto = " ".join(_textos(_tela()["layout"](app="paineis")))
    assert "etiqueta Aplicacao" in texto and "inteligência artificial da Maria" not in texto
    assert "Só a inteligência artificial da Maria" in " ".join(_textos(_tela()["layout"](app="maria")))


def test_a_visao_geral_abre_a_tela_de_cada_aplicacao() -> None:
    geral = next(p for p in dash.page_registry.values() if p["name"] == "Visão geral")["layout"].__globals__
    assert geral["TELA_DA_APLICACAO"] == {k: f"/gestao/{k}" for k in aplicacoes.ORDEM}


def test_a_aplicacao_em_breve_nao_abre_e_fica_apagada_nas_abas() -> None:
    """15/12: o Email NUDECON fica em breve: o endereço direto abre a Maria e a aba dele não tem link."""
    textos = " ".join(_textos(_tela()["layout"](app="email")))
    assert "GESTÃO · VISÃO GERAL · MARIA" in textos
    from types import SimpleNamespace

    from painel.aplicacoes import ORDEM

    botoes = _tela()["_botoes"]("maria", [SimpleNamespace(chave=k, estado="ok") for k in ORDEM])
    nudecon = [c for c in botoes.children if "Email NUDECON" in " ".join(_textos(c))]
    assert len(nudecon) == 1 and "desativado" in nudecon[0].className and not getattr(nudecon[0], "href", None)
