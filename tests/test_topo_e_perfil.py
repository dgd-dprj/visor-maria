"""A barra do topo (14/12): o sino e o perfil, com o nome, o e-mail e a foto da conta Google; no menu, o nome embaixo
de Maria."""

from __future__ import annotations

from typing import Any

import dash
import pytest

from painel import login
from painel.componentes.menu import SEM_LOGIN, menu, nome_de_quem_entrou, quem_mostrar, topo_da_tela
from tests.test_regras_de_texto import _componentes, _props, _textos

FOTO = "https://lh3.googleusercontent.com/a/exemplo=s96-c"


def _ids(montado: Any) -> list[Any]:
    return [_props(c).get("id") for c in _componentes(montado)]


def test_o_topo_tem_o_sino_e_o_perfil() -> None:
    topo = topo_da_tela()
    ids = _ids(topo)
    for i in ("topo-sino", "topo-sino-n", "topo-sino-lista", "topo-sino-resumo", "topo-perfil", "topo-perfil-inicial", "topo-perfil-foto"):
        assert i in ids, i
    assert "topo-perfil-nome" in ids and "topo-perfil-email" in ids
    links = {_props(c).get("href") for c in _componentes(topo) if _props(c).get("href")}
    assert {"/notificacoes", "/notificacoes/todas", "/sair"} <= links
    textos = list(_textos(topo))
    assert SEM_LOGIN in textos and "Sair" in textos and "Ver todas" in textos


def test_o_nome_vem_da_conta_google_ou_do_email_de_trabalho() -> None:
    assert nome_de_quem_entrou("qualquer@exemplo.org", "Ana Souza") == "Ana Souza"
    assert nome_de_quem_entrou("nicole.silva@exemplo.org") == "Nicole Silva"
    assert nome_de_quem_entrou("icaro_eduardo@exemplo.org") == "Ícaro Eduardo"  # o acento da equipe
    assert nome_de_quem_entrou("joao.carlos.lima.santos@exemplo.org") == "Joao Carlos Lima"  # até três partes
    assert nome_de_quem_entrou("equipe@exemplo.org") == "equipe@exemplo.org"  # sem nome no e-mail


def test_o_perfil_mostra_nome_email_e_foto() -> None:
    quem, email, circulo, grande, lateral = quem_mostrar("ana.souza@exemplo.org", "Ana Souza", FOTO)
    assert (quem, email, lateral) == ("Ana Souza", "ana.souza@exemplo.org", "Ana Souza")
    for img in (circulo, grande):
        assert isinstance(img, dash.html.Img) and _props(img)["src"] == FOTO and _props(img)["referrerPolicy"] == "no-referrer"
    # Sem foto, a inicial do nome; sem login, o símbolo de pessoa.
    assert quem_mostrar("nicole.silva@exemplo.org")[2] == "N"
    quem, email, circulo, _, lateral = quem_mostrar(None)
    assert quem == SEM_LOGIN and lateral == email == "" and "icone-pessoa" in _props(circulo)["className"]


def test_no_menu_o_usuario_fica_embaixo_de_maria() -> None:
    montado = menu()
    assert "trocar de aplicação" not in list(_textos(montado)) and "Maria" in list(_textos(montado))
    usuario = next(c for c in _componentes(montado) if _props(c).get("id") == "menu-app-usuario")
    # Sem login, nada embaixo de Maria (14/12); com login, o callback põe o nome.
    assert not [x for x in _textos(usuario) if x.strip()] and SEM_LOGIN not in list(_textos(montado))
    # Os dois sinos (o do menu e o do topo) têm ids próprios: nenhum repete.
    ids = [i for i in _ids(montado) + _ids(topo_da_tela()) if isinstance(i, str)]
    assert len(ids) == len(set(ids))


def test_o_callback_poe_nome_email_e_foto_de_quem_entrou(monkeypatch: pytest.MonkeyPatch) -> None:
    import painel.app

    # A sessão do login guarda o e-mail, o nome e a foto (login.py); aqui, um dicionário no lugar dela.
    monkeypatch.setattr(painel.app, "session", {"email": "ana.souza@exemplo.org", "nome": "Ana Souza", "foto": FOTO})
    monkeypatch.setattr(login, "login_ligado", lambda: True)
    nome, email, titulo, circulo, grande, lateral, dica = painel.app.mostrar_quem_entrou("/")
    assert (nome, email, lateral, dica) == ("Ana Souza", "ana.souza@exemplo.org", "Ana Souza", "ana.souza@exemplo.org")
    assert titulo == email  # o e-mail inteiro ao passar o mouse
    assert _props(circulo)["src"] == FOTO and _props(grande)["src"] == FOTO
    # Quem entrou antes de 14/12 não tem nome nem foto na sessão: o nome sai do e-mail, e o círculo leva a inicial.
    monkeypatch.setattr(painel.app, "session", {"email": "nicole.silva@exemplo.org"})
    saida = painel.app.mostrar_quem_entrou("/")
    assert (saida[0], saida[1], saida[3]) == ("Nicole Silva", "nicole.silva@exemplo.org", "N")
    # Sem login (na máquina), mesmo com algo na sessão: não há conta.
    monkeypatch.setattr(login, "login_ligado", lambda: False)
    nome, email, _, _, _, lateral, _ = painel.app.mostrar_quem_entrou("/")
    assert nome == SEM_LOGIN and lateral == email == ""


def test_o_nome_da_conta_google_sai_da_caixa_alta() -> None:
    """14/12: a conta Google pode trazer o nome todo em maiúsculas; o perfil mostra "Ana Pereira da Souza"."""
    assert nome_de_quem_entrou("x@exemplo.org", "ANA PEREIRA DA SOUZA") == "Ana Pereira da Souza"
    assert nome_de_quem_entrou("x@exemplo.org", "joão dos santos e lima") == "João dos Santos e Lima"
    assert nome_de_quem_entrou("x@exemplo.org", "Ana McDonald") == "Ana McDonald"  # já com maiúsculas e minúsculas: igual
