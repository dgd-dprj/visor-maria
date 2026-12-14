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
    assert "menu-app" not in classes  # 14/12: o bloco da Maria ("trocar de aplicação") saiu do menu
    assert all(link.to_plotly_json()["props"].get("title") for link in para_a_entrada)
    assert "entrada" in VOLTAR_A_ENTRADA


def test_a_entrada_tem_item_fixo_no_menu() -> None:
    """Pedido de 02/12: "Todas as aplicações" fica sempre no menu, nas duas visões."""
    fixos = [link for link in _links(menu()) if link.to_plotly_json()["props"].get("id") == {"tipo": "menu-link", "caminho": "/"}]
    assert len(fixos) == 1
    # #92: o nome fica num elemento próprio, que o menu recolhido esconde só da vista.
    nomes = [getattr(filho, "children", filho) for filho in fixos[0].to_plotly_json()["props"]["children"]]
    assert "Todas as aplicações" in nomes


def test_o_bloco_da_maria_saiu_do_menu() -> None:
    """14/12 (Nicole): o bloco da Maria (foto, nome da pessoa e setas de trocar de aplicação) saiu do menu; a entrada
    continua marcada no item fixo, e a pessoa fica no perfil da barra do topo."""
    assert not [link for link in _links(menu()) if link.to_plotly_json()["props"].get("className") == "menu-app"]
    assert "menu-app" not in navegador.MARCAR_TELA_ATUAL
