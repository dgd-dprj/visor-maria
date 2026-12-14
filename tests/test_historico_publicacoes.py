"""A tela Histórico de publicações (desenho de 04/12, PublicacoesHistorico.dc.html)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime, timedelta
from typing import Any

from dash.development.base_component import Component

import painel.app  # noqa: F401  (registra as telas)
from painel import periodo
from painel.componentes import intervalo, regua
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


def test_abre_no_mes_corrente_como_antes() -> None:
    dados = hist.ler()
    hoje = dados.agora.astimezone(FUSO).date()
    assert dados.periodo.escolha is periodo.Escolha.MES and dados.periodo.primeiro_dia == hoje.replace(day=1)
    assert hist.no_padrao(dados.periodo)
    filtro = " ".join(_textos(hist._filtro(dados.periodo, None)))
    assert "Período" not in filtro and "Limpar" not in filtro


def test_o_link_antigo_com_mes_continua_abrindo_o_mes() -> None:
    agora = datetime.now(FUSO)
    anterior = (agora.date().replace(day=1) - timedelta(days=1)).replace(day=1)
    inicial = intervalo.da_url(agora, hist.PADRAO, mes=f"{anterior:%Y-%m}")
    dados = hist.ler(inicial)
    assert dados.periodo.primeiro_dia == anterior and not hist.no_padrao(dados.periodo)
    assert anterior in dados.por_mes
    assert all(anterior <= linha.dia < agora.date().replace(day=1) for linha in hist.linhas(dados, Escolha()))
    filtro = " ".join(_textos(hist._filtro(dados.periodo, None)))
    assert "Período" in filtro and "Limpar" in filtro


def test_o_periodo_de_dois_meses_le_os_dois_e_mostra_os_dois() -> None:
    agora = datetime.now(FUSO)
    hoje = agora.date()
    de = (hoje.replace(day=1) - timedelta(days=1)).replace(day=20)
    dados = hist.ler(intervalo.intervalo(de, hoje))
    assert hist.meses_do_periodo(dados.periodo) == [de.replace(day=1), hoje.replace(day=1)]
    assert all(de <= linha.dia <= hoje for linha in hist.linhas(dados, Escolha()))
    assert {p.quando.astimezone(FUSO).date().month for p in hist.publicacoes(dados)} <= {de.month, hoje.month}
    calendario = " ".join(_textos(hist._calendario(dados, Escolha())))
    assert hist._nome_do_mes(de) in calendario and hist._nome_do_mes(hoje) in calendario
    assert f"{de - timedelta(days=1):%d/%m}:" not in calendario


def test_a_regua_recorta_as_horas_e_conta_publicacoes() -> None:
    dados = hist.ler()
    todas = hist.publicacoes(dados)
    assert todas
    hora = todas[0].quando.astimezone(FUSO).hour
    so_a_hora = hist.publicacoes(dados._replace(faixa=(hora, hora + 1)))
    assert so_a_hora and all(p.quando.astimezone(FUSO).hour == hora for p in so_a_hora)
    assert sum(hist.por_hora(dados)) == len(todas)
    # As barras contam o período inteiro, mesmo com a régua ligada.
    assert hist.por_hora(dados._replace(faixa=(hora, hora + 1))) == hist.por_hora(dados)
    rotulos = " ".join(_textos(regua.miolo(hist.ID_DAS_HORAS, None, hist.por_hora(dados), hist.NOMES_DA_REGUA)))
    assert "publicaç" in rotulos and "conversa" not in rotulos
    filtro = " ".join(_textos(hist._filtro(dados.periodo, (hora, hora + 1))))
    assert f"Horário {hora}h às {hora + 1}h" in filtro and "Limpar" in filtro


def test_o_erro_em_producao_segue_a_regua() -> None:
    dados = hist.ler()
    hoje = dados.agora.astimezone(FUSO).date()
    inicio = datetime.combine(hoje, datetime.min.time(), tzinfo=FUSO).replace(hour=1)
    fim = inicio.replace(hour=2)
    incidente = IncidenteDeCredencial(Ambiente.PRODUCAO, inicio, fim, 3, None)
    com_erro = dados._replace(incidentes=Leitura([incidente], Estado.OK, dados.incidentes.fonte, dados.agora))

    def erros(faixa: tuple[int, int] | None) -> list[hist.Linha]:
        return [linha for linha in hist.linhas(com_erro._replace(faixa=faixa), Escolha()) if linha.resultado == "erro em produção"]

    assert len(erros(None)) == 1 and len(erros((0, 6))) == 1
    assert erros((12, 18)) == []


def test_avisa_quando_o_periodo_passa_dos_logs() -> None:
    agora = datetime.now(FUSO)
    hoje = agora.date()
    curto = hist.ler(intervalo.valor("7dias"))
    assert not hist.antes_dos_logs(curto)
    longo = hist.ler(intervalo.intervalo(hoje - timedelta(days=60), hoje))
    assert hist.antes_dos_logs(longo)
    assert "guardam só os últimos" in " ".join(_textos(hist._tabela(longo, Escolha())))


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
