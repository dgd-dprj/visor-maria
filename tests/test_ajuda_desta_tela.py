"""O botão "?" da barra do topo: desde 15/12, um tour guiado pela tela aberta, com a ficha do guia."""

from __future__ import annotations

from painel import navegador
from painel.componentes.ajuda import QUANTAS_TAREFAS, SEM_FICHA, passos_do_tour
from painel.componentes.menu import GUIA_DE_ESTUDO, topo_da_tela
from painel.guia import achar_tela
from tests.test_regras_de_texto import _componentes, _props


def test_o_topo_tem_o_botao_de_ajuda_e_os_passos() -> None:
    ids = [_props(c).get("id") for c in _componentes(topo_da_tela())]
    assert "topo-ajuda" in ids and "topo-ajuda-passos" in ids
    assert ids.index("topo-ajuda") < ids.index("topo-sino")  # o ? fica antes do sino


def test_o_tour_abre_com_a_tela_passa_por_cada_quadro_e_fecha_com_as_tarefas() -> None:
    custos = achar_tela("/custos")
    assert custos is not None
    passos = passos_do_tour("/custos?periodo=7d", GUIA_DE_ESTUDO)
    assert passos[0]["titulo"] == custos.nome and passos[0]["texto"] == custos.em_uma_frase and "alvo" not in passos[0]
    assert [p["alvo"] for p in passos[1:-1]] == [q.nome for q in custos.quadros]
    assert all(p["texto"] for p in passos)
    fim = passos[-1]
    assert fim["itens"] == [t.titulo for t in custos.tarefas[:QUANTAS_TAREFAS]] and fim["link"] == GUIA_DE_ESTUDO


def test_o_balao_e_curto_so_a_primeira_frase_do_como_ler() -> None:
    custos = achar_tela("/custos")
    assert custos is not None
    for passo, quadro in zip(passos_do_tour("/custos", GUIA_DE_ESTUDO)[1:-1], custos.quadros, strict=True):
        assert quadro.como_ler.startswith(passo["detalhe"]) and len(passo["detalhe"]) <= len(quadro.como_ler)


def test_a_tela_de_cada_aplicacao_e_a_sem_ficha() -> None:
    aplicacao = achar_tela("/gestao/maria")
    assert aplicacao is not None and passos_do_tour("/gestao/maria", GUIA_DE_ESTUDO)[0]["titulo"] == aplicacao.nome
    assert passos_do_tour("/endereco-que-nao-existe", GUIA_DE_ESTUDO) == [{"titulo": "Ajuda", "texto": SEM_FICHA, "link": GUIA_DE_ESTUDO}]


def test_pagina_de_dentro_usa_a_ficha_da_tela_de_cima() -> None:
    """/notificacoes/todas não tem ficha própria: mostra a das Notificações, que explica a tabela."""
    notificacoes = achar_tela("/notificacoes")
    assert notificacoes is not None and passos_do_tour("/notificacoes/todas", GUIA_DE_ESTUDO)[0]["titulo"] == notificacoes.nome


def test_o_tour_roda_no_navegador_sem_arquivo_js() -> None:
    assert navegador.TOUR.startswith("(function () {") and "window.visorTour" in navegador.TOUR
    assert navegador.ABRIR_TOUR.strip().startswith("function (") and "visorTour.abrir" in navegador.ABRIR_TOUR
    for tecla in ("Escape", "ArrowRight", "ArrowLeft"):
        assert tecla in navegador.TOUR
