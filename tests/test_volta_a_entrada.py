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


def test_a_entrada_tem_item_fixo_no_menu() -> None:
    """Pedido de 02/12: "Todas as aplicações" fica sempre no menu, nas duas visões."""
    fixos = [link for link in _links(menu()) if link.to_plotly_json()["props"].get("id") == {"tipo": "menu-link", "caminho": "/"}]
    assert len(fixos) == 1
    # #92: o nome fica num elemento próprio, que o menu recolhido esconde só da vista.
    nomes = [getattr(filho, "children", filho) for filho in fixos[0].to_plotly_json()["props"]["children"]]
    assert "Todas as aplicações" in nomes


def test_marcar_a_tela_atual_nao_apaga_o_botao_da_aplicacao() -> None:
    """Até 01/12 o botão "trocar de aplicação" virava um item comum na primeira troca de tela.
    Desde 02/12 ele nem entra na marcação: a entrada é marcada no item fixo."""
    app = [link for link in _links(menu()) if link.to_plotly_json()["props"].get("className") == "menu-app"]
    assert app and "id" not in app[0].to_plotly_json()["props"]
    assert "menu-app" not in navegador.MARCAR_TELA_ATUAL
