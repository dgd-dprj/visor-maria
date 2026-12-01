"""A tela de entrada (todas as aplicações) se abre de qualquer tela, não só ao entrar (01/12):
pela marca VISOR no menu, por "Visor Maria" no topo do celular e pelo botão da aplicação aberta."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from dash import dcc
from dash.development.base_component import Component

import painel.app  # noqa: F401  (registra as telas)
from painel import navegador
from painel.componentes.menu import VOLTAR_A_ENTRADA, menu


def _links(no: Any) -> Iterator[dcc.Link]:
    if isinstance(no, (list, tuple)):
        for filho in no:
            yield from _links(filho)
    elif isinstance(no, Component):
        if isinstance(no, dcc.Link):
            yield no
        yield from _links(getattr(no, "children", None))


def test_a_marca_e_o_topo_do_celular_levam_a_entrada() -> None:
    para_a_entrada = [link for link in _links(menu()) if link.to_plotly_json()["props"].get("href") == "/"]
    classes = {str(link.to_plotly_json()["props"].get("className")) for link in para_a_entrada}
    assert "menu-topo menu-topo-link" in classes  # VISOR, no menu
    assert "topo-marca" in classes  # Visor Maria, no topo do celular
    assert "menu-app" in classes  # o botão "trocar de aplicação"
    assert all(link.to_plotly_json()["props"].get("title") for link in para_a_entrada)
    assert "entrada" in VOLTAR_A_ENTRADA


def test_marcar_a_tela_atual_nao_apaga_o_botao_da_aplicacao() -> None:
    """Até 01/12 o botão "trocar de aplicação" virava um item comum na primeira troca de tela."""
    assert '"menu-app"' in navegador.MARCAR_TELA_ATUAL and 'id.caminho === "/"' in navegador.MARCAR_TELA_ATUAL
