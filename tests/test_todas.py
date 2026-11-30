"""A tela Todas as aplicações (layout novo, 30/11): o filtro pelos cartões e pela tabela
de cobertura, e a conta da cobertura."""

from __future__ import annotations

import importlib
from typing import Any

todas = importlib.import_module("painel.pages.todas")
Escolha = todas.Escolha


def _clique(atual: Any, tipo: str, **chaves: str) -> Any:
    return todas.proxima(atual, {"tipo": tipo, **chaves}, None)


def test_clicar_na_aplicacao_filtra_e_clicar_de_novo_tira() -> None:
    escolha = _clique(Escolha(), "todas-app", nome="Visor")
    assert escolha.app == "Visor"
    assert _clique(escolha, "todas-app", nome="Visor").app is None
    # A linha da tabela filtra do mesmo jeito que o cartão.
    assert _clique(Escolha(), "todas-linha", nome="Maria").app == "Maria"


def test_a_celula_escolhe_aplicacao_e_aspecto_juntos() -> None:
    escolha = _clique(Escolha(), "todas-celula", app="Maria", aspecto="Custo")
    assert (escolha.app, escolha.aspecto) == ("Maria", "Custo")
    assert _clique(escolha, "todas-celula", app="Maria", aspecto="Custo") == Escolha()


def test_o_x_tira_um_filtro_e_limpar_tira_todos() -> None:
    escolha = Escolha(app="Maria", aspecto="Erros")
    assert _clique(escolha, "todas-tirar", nome="app") == Escolha(aspecto="Erros")
    assert _clique(escolha, "todas-tirar", nome="aspecto") == Escolha(app="Maria")
    assert _clique(escolha, "todas-tirar", nome="tudo") == Escolha()


def test_a_aba_e_a_busca_nao_mexem_no_filtro_do_grafico() -> None:
    escolha = _clique(Escolha(app="Maria"), "todas-grupo", nome="nao")
    assert (escolha.app, escolha.grupo) == ("Maria", "nao")
    assert todas.proxima(escolha, "todas-busca", "lab").busca == "lab"


def test_a_cobertura_so_conta_o_monitorado_por_inteiro() -> None:
    # Na Maria, custo e segurança são parciais: 5 de 7, como no canvas.
    assert todas._cobertos("Maria") == 5
    assert all(todas._cobertos(a.nome) == 0 for a in todas.OUTRAS)
    assert todas.CONECTADAS == 1
