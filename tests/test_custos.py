"""A tela Custos (layout novo, etapa 3): a IA medida e a fatura reservada."""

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
    return next(p for p in dash.page_registry.values() if p["name"] == "Custos")["layout"].__globals__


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


def test_os_cliques_trocam_a_aba_e_o_mes() -> None:
    t = _tela()
    Escolha, proxima = t["Escolha"], t["proxima"]
    assert proxima(Escolha(), {"o": "app", "v": "maria"}) == Escolha("maria")
    assert proxima(Escolha(), {"o": "app", "v": "nao_existe"}) == Escolha()
    assert proxima(Escolha(), {"o": "mes", "v": "2026-10"}).mes == "2026-10"
    assert proxima(Escolha(mes="2026-10"), {"o": "mes", "v": "2026-10"}).mes is None


@pytest.mark.parametrize("app", ["todas", *aplicacoes.ORDEM])
def test_cada_aba_monta_sem_hifen_e_com_a_fatura_reservada(app: str, cenario: str) -> None:
    t = _tela()
    escolha = t["Escolha"](app)
    textos = list(_textos(t["corpo"](t["ler"](escolha), escolha)))
    assert not [x for x in textos if any(h in x for h in HIFENS)], app
    assert not [x for x in textos if "sem dados" in x.lower()]
    assert "Ler a fatura da conta" in " ".join(textos)


def test_um_mes_antigo_monta() -> None:
    t = _tela()
    escolha = t["Escolha"](mes="2026-09")
    assert "setembro de 2026" in " ".join(_textos(t["corpo"](t["ler"](escolha), escolha)))
