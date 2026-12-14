"""A barra do topo (14/12): o sino e o perfil, que mostra só o e-mail; no menu, o usuário embaixo de Maria."""

from __future__ import annotations

from typing import Any

import pytest

from painel import login
from painel.componentes.menu import SEM_LOGIN, menu, quem_mostrar, topo_da_tela
from tests.test_regras_de_texto import _componentes, _props, _textos


def _ids(montado: Any) -> list[Any]:
    return [_props(c).get("id") for c in _componentes(montado)]


def test_o_topo_tem_o_sino_e_o_perfil() -> None:
    topo = topo_da_tela()
    ids = _ids(topo)
    for i in ("topo-sino", "topo-sino-n", "topo-sino-lista", "topo-sino-resumo", "topo-perfil", "topo-perfil-inicial", "topo-perfil-email"):
        assert i in ids, i
    links = {_props(c).get("href") for c in _componentes(topo) if _props(c).get("href")}
    assert {"/notificacoes", "/notificacoes/todas", "/sair"} <= links
    textos = list(_textos(topo))
    assert "CONTA" in textos and SEM_LOGIN in textos and "Sair" in textos and "Ver todas" in textos


def test_o_perfil_mostra_so_o_email() -> None:
    assert quem_mostrar("ana@exemplo.org") == ("ana@exemplo.org", "A", "ana@exemplo.org")
    texto, inicial, lateral = quem_mostrar(None)
    assert texto == lateral == SEM_LOGIN and "icone-pessoa" in _props(inicial)["className"]


def test_no_menu_o_usuario_fica_embaixo_de_maria() -> None:
    montado = menu()
    assert "trocar de aplicação" not in list(_textos(montado)) and "Maria" in list(_textos(montado))
    usuario = next(c for c in _componentes(montado) if _props(c).get("id") == "menu-app-usuario")
    # Sem login nesta máquina; com login, o callback põe o e-mail.
    assert list(_textos(usuario)) == [SEM_LOGIN]
    # Os dois sinos (o do menu e o do topo) têm ids próprios: nenhum repete.
    ids = [i for i in _ids(montado) + _ids(topo_da_tela()) if isinstance(i, str)]
    assert len(ids) == len(set(ids))


def test_o_callback_poe_o_email_de_quem_entrou(monkeypatch: pytest.MonkeyPatch) -> None:
    import painel.app

    # A sessão do login guarda o e-mail (login.py); aqui, um dicionário no lugar dela.
    monkeypatch.setattr(painel.app, "session", {"email": "ana@exemplo.org"})
    monkeypatch.setattr(login, "login_ligado", lambda: True)
    assert painel.app.mostrar_quem_entrou("/") == ("ana@exemplo.org", "A", "ana@exemplo.org", "ana@exemplo.org")
    # Sem login (na máquina), mesmo com algo na sessão: não há conta.
    monkeypatch.setattr(login, "login_ligado", lambda: False)
    texto, _, lateral, _ = painel.app.mostrar_quem_entrou("/")
    assert texto == lateral == SEM_LOGIN
