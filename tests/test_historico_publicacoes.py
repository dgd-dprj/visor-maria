"""A tela Histórico de publicações (desenho de 04/12, PublicacoesHistorico.dc.html)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime
from typing import Any

from dash.development.base_component import Component

import painel.app  # noqa: F401  (registra as telas)
from painel.dados.modelo import FUSO, Ambiente, Estado, IncidenteDeCredencial, Leitura
from painel.pages import historico_publicacoes as hist
from painel.pages.historico_publicacoes import Escolha

HIFENS = "-‐‑‒–—−"


def _textos(no: Any) -> Iterator[str]:
    if isinstance(no, str):
        yield no
    elif isinstance(no, (list, tuple)):
        for filho in no:
            yield from _textos(filho)
    elif isinstance(no, Component):
        if type(no).__name__ == "Code":
            return
        props = no.to_plotly_json()["props"]
        for atributo in ("aria-label", "title"):
            if isinstance(props.get(atributo), str):
                yield props[atributo]
        yield from _textos(props.get("children"))


def test_a_tela_nao_tem_hifen_nem_sem_dados(cenario: str) -> None:
    dados = hist.ler()
    for escolha in (Escolha(), Escolha(res="falha"), Escolha(dados.mes.replace(day=1).isoformat())):
        textos = list(_textos(hist.corpo(dados, escolha)))
        assert not [x for x in textos if any(h in x for h in HIFENS)]
        assert not [x for x in textos if "sem dados" in x.lower()]


def test_quatro_meses_ate_o_corrente() -> None:
    assert hist._meses_ate(date(2026, 2, 10), 4) == [date(2025, 11, 1), date(2025, 12, 1), date(2026, 1, 1), date(2026, 2, 1)]
    dados = hist.ler()
    assert len(dados.cartoes) == hist.MESES_NOS_CARTOES and dados.cartoes[-1] == dados.mes


def test_o_dia_e_o_resultado_filtram_a_tabela() -> None:
    dados = hist.ler()
    todas = hist.linhas(dados, Escolha())
    assert todas, "o simulado tem publicações no mês"
    dia = todas[-1].dia
    so_o_dia = hist.linhas(dados, hist.proxima(Escolha(), {"o": "dia", "v": dia.isoformat()}))
    assert so_o_dia and all(linha.dia == dia for linha in so_o_dia)
    assert hist.proxima(Escolha(dia.isoformat()), {"o": "dia", "v": dia.isoformat()}).dia is None
    com_erro = hist.linhas(dados, Escolha(res="falha"))
    assert all(linha.erro for linha in com_erro)
    assert all(not linha.erro for linha in hist.linhas(dados, Escolha(res="ok")))
    assert len(com_erro) + len(hist.linhas(dados, Escolha(res="ok"))) == len(todas)


def test_o_erro_em_producao_entra_um_por_periodo_e_no_calendario() -> None:
    dados = hist.ler()
    mes = dados.mes
    inicio = datetime(mes.year, mes.month, 2, 16, 51, tzinfo=FUSO)
    fim = datetime(mes.year, mes.month, 3, 19, 0, tzinfo=FUSO)
    incidente = IncidenteDeCredencial(Ambiente.PRODUCAO, inicio, fim, 7, 3)
    com_erro = dados._replace(incidentes=Leitura([incidente], Estado.OK, dados.incidentes.fonte, dados.agora))
    erros = [linha for linha in hist.linhas(com_erro, Escolha()) if linha.resultado == "erro em produção"]
    assert len(erros) == 1 and erros[0].data == f"02 a 03/{mes:%m}" and erros[0].pedido == "sem pedido"
    assert "7 vezes" in erros[0].oque and "Voltou em" in erros[0].oque
    assert hist.dias_com_erro_no_mes(com_erro, mes) == 2
    calendario = " ".join(_textos(hist._calendario(com_erro, Escolha())))
    assert f"02/{mes:%m}:" in calendario and "erro" in calendario


def test_o_pe_escreve_de_onde_vem_com_setas() -> None:
    dados = hist.ler()
    pe = " ".join(t for t in _textos(hist._tabela(dados, Escolha())))
    assert "GitHub" in pe and "→" in pe and "lido " in pe


def test_o_que_mudou_fica_curto_como_no_desenho() -> None:
    assert hist.limpar(":rocket: release: Promove staging para main (aviso do Verde fora do Telegram)") == "Aviso do Verde fora do Telegram"
    assert hist.limpar("Promover staging para main: aviso de versão de fluxo (#586) e de drift (#584)") == "Aviso de versão de fluxo e de drift"
    assert hist.limpar("Promoção para a produção: painel em /hoje e /mes") == "Painel em /hoje e /mes"
    assert hist.limpar(":sparkles: feat: Resumo diário em imagem de painel (#587)") == "Resumo diário em imagem de painel"
    assert hist.limpar("release: Promove staging para main") == "Promoção da staging para a produção"
    assert hist.limpar("Painel do resumo diário mostra todas as linhas") == "Painel do resumo diário mostra todas as linhas"
    assert hist.limpar("release: Promove staging para main (variáveis da Lambda de e-mail)") == "Variáveis da Lambda de email"
