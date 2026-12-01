"""A tela Versões e publicações (layout novo, etapa 4)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Any

import dash
from dash.development.base_component import Component

import painel.app  # noqa: F401  (registra as telas)
from painel.dados.modelo import FUSO

HIFENS = "-‐‑‒–—−"


def _tela() -> dict[str, Any]:
    return next(p for p in dash.page_registry.values() if p["name"] == "Versões e publicações")["layout"].__globals__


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


def test_o_titulo_perde_o_emoji_e_o_hifen() -> None:
    limpar = _tela()["limpar"]
    assert limpar(":rocket: release: staging → main (produção), versão de 13/11") == "release: staging → main (produção), versão de 13/11"
    assert "-" not in limpar(":sparkles: feat: multi-formato")


def test_o_dia_escolhido_filtra_as_publicacoes(cenario: str) -> None:
    t = _tela()
    agora = datetime.now(FUSO)
    leitura = t["ler"]()
    for dia in (None, (agora - timedelta(days=4)).date(), (agora - timedelta(days=2)).date()):
        textos = list(_textos(t["corpo"](leitura, agora, dia)))
        assert not [x for x in textos if any(h in x for h in HIFENS)]
        assert not [x for x in textos if "sem dados" in x.lower()]
    if cenario == "normal":
        sem_publicacao = " ".join(_textos(t["corpo"](leitura, agora, (agora - timedelta(days=2)).date())))
        assert "Nenhuma publicação em produção em" in sem_publicacao
