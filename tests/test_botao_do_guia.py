"""#78: o item "Guia do Visor" (até 14/12, "Guia de estudo") no pé do menu abre o guia publicado em outra aba, sempre
na versão mais nova."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

from dash import html
from dash.development.base_component import Component

import painel.app  # noqa: F401  (registra as telas)
from painel.componentes.menu import GUIA_DE_ESTUDO, menu


def _ancoras(no: Any) -> Iterator[html.A]:
    if isinstance(no, (list, tuple)):
        for filho in no:
            yield from _ancoras(filho)
    elif isinstance(no, Component):
        if isinstance(no, html.A):
            yield no
        yield from _ancoras(getattr(no, "children", None))


def test_o_guia_abre_em_outra_aba_com_seguranca() -> None:
    guias = [a.to_plotly_json()["props"] for a in _ancoras(menu()) if a.to_plotly_json()["props"].get("href") == GUIA_DE_ESTUDO]
    assert len(guias) == 1
    props = guias[0]
    assert props["target"] == "_blank"
    assert set(props["rel"].split()) == {"noopener", "noreferrer"}
    assert "outra aba" in props["title"]
    assert GUIA_DE_ESTUDO == "https://d29v3dwrs3ucgh.cloudfront.net/paginas/guia-visor/index.html"
    assert "185327115563" not in GUIA_DE_ESTUDO, "o endereço do guia não mostra o número da conta"


def test_o_guia_fica_no_pe_do_menu_e_tem_icone_e_aviso_para_leitor_de_tela() -> None:
    nav = menu()[-1]
    classes = [str(getattr(filho, "className", "")) for filho in nav.children]
    # 14/12: a conta saiu do pé do menu (fica no perfil da barra do topo); o guia é o último item.
    assert classes[-1] == "menu-notificacoes menu-guia" and "menu-conta" not in classes
    texto = str(nav.children[-1].to_plotly_json())
    assert "icone icone-livro" in texto and "(abre em outra aba)" in texto and "visualmente-oculto" in texto


def test_o_icone_e_a_classe_oculta_existem_no_css() -> None:
    css = (Path(painel.app.__file__).parent / "assets" / "painel.css").read_text(encoding="utf-8")
    assert ".icone-livro {" in css and ".visualmente-oculto {" in css and ".menu-guia {" in css


def test_o_botao_se_chama_guia_do_visor() -> None:
    """14/12, pedido da Nicole: "Guia de estudo" virou "Guia do Visor"."""
    texto = str(menu()[-1].children[-1].to_plotly_json())
    assert "Guia do Visor" in texto and "Guia de estudo" not in texto
