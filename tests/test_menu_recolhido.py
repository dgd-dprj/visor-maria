"""#92: o menu recolhido aos símbolos, como no VS Code, e o menu no tablet e no celular."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import painel.app  # noqa: F401  (registra as telas)
from painel import navegador
from painel.componentes.menu import EXPANDIR, ICONE_DA_VISAO, RECOLHER, VISOES, menu

CSS = (Path(__file__).resolve().parents[1] / "src" / "painel" / "assets" / "painel.css").read_text(encoding="utf-8")


def _todos(no: Any) -> list[Any]:
    filhos = getattr(no, "children", None)
    if filhos is None:
        return [no]
    lista = filhos if isinstance(filhos, list | tuple) else [filhos]
    return [no, *(n for filho in lista for n in _todos(filho))]


def _componentes() -> list[Any]:
    return [n for raiz in menu() for n in _todos(raiz) if hasattr(n, "to_plotly_json")]


def _props(no: Any) -> dict[str, Any]:
    props: dict[str, Any] = no.to_plotly_json()["props"]
    return props


def test_o_botao_de_recolher_existe_e_diz_o_que_faz() -> None:
    botoes = [n for n in _componentes() if _props(n).get("id") == "menu-recolher"]
    assert len(botoes) == 1
    props = _props(botoes[0])
    assert props["aria-controls"] == "menu"
    assert props["aria-expanded"] == "true"
    assert props["aria-label"] == props["title"] == RECOLHER


def test_cada_item_tem_o_nome_em_elemento_proprio_e_no_title() -> None:
    itens = [n for n in _componentes() if isinstance(_props(n).get("id"), dict) and _props(n)["id"].get("tipo") == "menu-link"]
    assert itens
    for item in itens:
        props = _props(item)
        assert props.get("title"), props["id"]
        rotulos = [f for f in _todos(item) if hasattr(f, "to_plotly_json") and "menu-item-rotulo" in (_props(f).get("className") or "")]
        assert rotulos, props["id"]


def test_gestao_e_tecnica_tem_simbolo_e_nome() -> None:
    for visao, rotulo, _ in VISOES:
        botao = next(n for n in _componentes() if _props(n).get("id") == f"visao-{visao}")
        classes = [_props(f).get("className", "") for f in _todos(botao) if hasattr(f, "to_plotly_json")]
        assert f"icone icone-{ICONE_DA_VISAO[visao]}" in classes
        assert "visao-rotulo" in classes
        assert _props(botao)["title"] == rotulo


def test_o_css_recolhe_no_tablet_e_no_computador_e_deixa_o_celular_como_antes() -> None:
    assert '@media (min-width: 600px) {\n  :root[data-menu="recolhido"] { --largura-menu: 72px; }' in CSS
    assert "@media (min-width: 600px) and (max-width: 1279px)" in CSS
    # O botão "Menu" de cima e o fundo escuro, só no celular.
    celular = CSS.split("@media (max-width: 599px) {", 1)[1].split("\n}\n", 1)[0]
    assert ".topo-movel" in celular and ".menu.aberto" in celular and ".menu-recolher { display: none; }" in celular
    for simbolo in ("painel-lateral", *ICONE_DA_VISAO.values()):
        assert f".icone-{simbolo} {{" in CSS


def test_o_navegador_guarda_a_escolha_e_troca_os_textos() -> None:
    assert "window.visorMenu" in navegador.NO_CABECALHO_DA_PAGINA
    assert '"menu-recolhido"' in navegador.NO_CABECALHO_DA_PAGINA
    assert "(min-width: 1280px)" in navegador.NO_CABECALHO_DA_PAGINA
    for codigo in (navegador.NO_CABECALHO_DA_PAGINA, navegador.RECOLHER_MENU):
        assert f'"{EXPANDIR}"' in codigo and f'"{RECOLHER}"' in codigo
        assert '"EXPANDIR"' not in codigo and '"RECOLHER"' not in codigo


def test_a_marca_do_visor_no_menu_no_celular_e_na_aba() -> None:
    from painel.app import PAGINA
    from painel.componentes.menu import SIMBOLO, SIMBOLO_EM_FUNDO

    pasta = Path(__file__).resolve().parents[1] / "src" / "painel" / "assets"
    for endereco in (SIMBOLO, SIMBOLO_EM_FUNDO):
        assert (pasta / endereco.rsplit("/", 1)[1]).is_file()
    imagens = [_props(n).get("src") for n in _componentes()]
    assert SIMBOLO in imagens and SIMBOLO_EM_FUNDO in imagens
    icone = f'<link rel="icon" type="image/svg+xml" href="{SIMBOLO_EM_FUNDO}">'
    assert icone in PAGINA and "{%favicon%}" not in PAGINA
    login = (Path(__file__).resolve().parents[1] / "src" / "painel" / "login.py").read_text(encoding="utf-8")
    assert icone in login


def test_ctrl_b_recolhe_e_abre_o_menu() -> None:
    # Ctrl+B clica no botão de recolher (computador e tablet) ou no "Menu" de cima (celular).
    js = navegador.NO_CABECALHO_DA_PAGINA
    assert 'evento.key || "").toLowerCase() !== "b"' in js
    assert "evento.ctrlKey" in js
    assert 'getElementById("menu-recolher")' in js and 'getElementById("menu-botao")' in js
