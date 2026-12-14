"""O botão "?" da barra do topo (14/12): a ajuda da tela aberta, com a ficha do guia."""

from __future__ import annotations

from typing import Any

from painel.componentes.ajuda import QUANTAS_TAREFAS, ajuda_da_tela
from painel.componentes.menu import GUIA_DE_ESTUDO, topo_da_tela
from painel.guia import achar_tela
from tests.test_regras_de_texto import _componentes, _props, _textos


def _texto(montado: Any) -> list[str]:
    return list(_textos(montado))


def test_o_topo_tem_o_botao_de_ajuda() -> None:
    ids = [_props(c).get("id") for c in _componentes(topo_da_tela())]
    assert "topo-ajuda" in ids and "topo-ajuda-conteudo" in ids
    assert ids.index("topo-ajuda") < ids.index("topo-sino")  # o ? fica antes do sino


def test_a_ajuda_traz_a_ficha_da_tela_aberta() -> None:
    custos = achar_tela("/custos")
    assert custos is not None
    ajuda = ajuda_da_tela("/custos?periodo=7d", GUIA_DE_ESTUDO)
    textos = _texto(ajuda)
    assert custos.nome in textos and custos.em_uma_frase in textos
    assert "Como usar" in textos and "O que tem na tela" in textos
    assert [t.titulo for t in custos.tarefas[:QUANTAS_TAREFAS]] == [t for t in textos if t in {x.titulo for x in custos.tarefas}][:QUANTAS_TAREFAS]
    assert all(q.nome in textos for q in custos.quadros)
    links = [c for c in _componentes(ajuda) if _props(c).get("href") == GUIA_DE_ESTUDO]
    assert links and _props(links[0])["target"] == "_blank"


def test_a_tela_de_cada_aplicacao_e_a_sem_ficha() -> None:
    aplicacao = achar_tela("/gestao/maria")
    assert aplicacao is not None and aplicacao.nome in _texto(ajuda_da_tela("/gestao/maria", GUIA_DE_ESTUDO))
    sem_ficha = _texto(ajuda_da_tela("/endereco-que-nao-existe", GUIA_DE_ESTUDO))
    assert "Esta tela ainda não tem ficha no guia." in sem_ficha and "Abrir o Guia do Visor" in sem_ficha


def test_pagina_de_dentro_usa_a_ficha_da_tela_de_cima() -> None:
    """/notificacoes/todas não tem ficha própria: mostra a das Notificações, que explica a tabela."""
    notificacoes = achar_tela("/notificacoes")
    assert notificacoes is not None and notificacoes.nome in _texto(ajuda_da_tela("/notificacoes/todas", GUIA_DE_ESTUDO))
