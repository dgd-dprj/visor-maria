"""Análise do tom com o período e o horário (11/12): as conversas da rodada, as falhas da Maria e o código do caso."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

import dash
import pytest

from painel import periodo
from painel.componentes.administracao import QuemVe
from painel.dados import conversas as dados_das_conversas
from painel.dados import fontes
from painel.dados.conversas import ConversaRecente
from painel.dados.modelo import FUSO, Ambiente, Estado, Leitura
from painel.pages import analise_do_tom as tom
from tests.test_regras_de_texto import _textos

AGORA = datetime(2026, 12, 11, 15, 0, tzinfo=FUSO)


def _historico() -> Leitura[list[ConversaRecente]]:
    conversas = [
        ConversaRecente(f"c{d}{h}", datetime(2026, 12, d, h, 0, tzinfo=FUSO), datetime(2026, 12, d, h, 30, tzinfo=FUSO), "", 3, ambiente=amb)
        for d in (1, 9, 11)
        for h in (9, 14)
        for amb in (Ambiente.RELEASE, Ambiente.PRODUCAO)
    ]
    conversas.sort(key=lambda c: c.fim, reverse=True)
    return Leitura(conversas, Estado.OK, fontes.fonte_historico_de_conversas(), AGORA)


def test_a_rodada_pega_so_o_release_do_periodo_e_do_horario() -> None:
    sete = periodo.montar("7dias", None, AGORA)
    escolhidas = tom.conversas_do_periodo(_historico(), sete, None)
    assert [c.chat_id for c in escolhidas] == ["c1114", "c119", "c914", "c99"], "só o release, da mais recente"
    assert [c.chat_id for c in tom.conversas_do_periodo(_historico(), sete, (12, 18))] == ["c1114", "c914"]
    assert tom.conversas_do_periodo(None, sete, None) == []
    assert tom.nome_da_rodada(sete, (14, 16)) == "7 dias · 05/12 a 11/12, das 14h às 16h"


def test_o_botao_diz_quantas_e_o_teto_da_rodada() -> None:
    assert tom.texto_do_botao(6) == "Rodar nas 6 conversas do período"
    assert tom.texto_do_botao(1) == "Rodar na conversa do período"
    assert tom.texto_do_botao(0) == "Nenhuma conversa do release no período"
    assert (
        tom.texto_do_botao(tom.CONVERSAS_POR_RODADA + 12)
        == f"Rodar nas {tom.CONVERSAS_POR_RODADA} mais recentes de {tom.CONVERSAS_POR_RODADA + 12} conversas do período"
    )


def test_os_limites_do_periodo_param_em_agora() -> None:
    hoje = periodo.montar("hoje", None, AGORA)
    assert tom.limites_do_periodo(hoje, AGORA) == (datetime(2026, 12, 11, tzinfo=FUSO), AGORA)
    ontem = periodo.montar("intervalo", "2026-12-10/2026-12-10", AGORA)
    assert tom.limites_do_periodo(ontem, AGORA) == (datetime(2026, 12, 10, tzinfo=FUSO), datetime(2026, 12, 11, tzinfo=FUSO))


def test_as_falhas_da_maria_seguem_o_periodo_e_o_horario(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PAINEL_FONTE", "real")
    pedidos: list[tuple[datetime, datetime, str]] = []

    def consultar(inicio: datetime, fim: datetime, consulta: str) -> list[dict[str, str]]:
        pedidos.append((inicio, fim, consulta))
        return [{"evento": "sentimento_nao_classificou", "n": "2"}]

    inicio, fim = datetime(2026, 12, 9, tzinfo=FUSO), datetime(2026, 12, 10, tzinfo=FUSO)
    lida = dados_das_conversas.ler_eventos_do_tom(consultar, inicio, fim, (14, 16))
    assert lida.valor == {"sentimento_nao_classificou": 2, "sentimento_saida_invalida": 0}
    assert pedidos[0][:2] == (inicio, fim)
    assert "msNoDia >= 50400000 and msNoDia < 57600000" in pedidos[0][2] and "sentimento_" in pedidos[0][2]


def test_o_filtro_da_rodada_mostra_e_tira() -> None:
    padrao = " ".join(_textos(tom._filtro(periodo.montar("7dias", None, AGORA), None, AGORA)))
    assert "FILTRO DA RODADA" in padrao and "Limpar" not in padrao
    filtrado = " ".join(_textos(tom._filtro(periodo.montar("hoje", None, AGORA), (14, 16), AGORA)))
    assert "Período" in filtrado and "Horário" in filtrado and "Limpar" in filtrado
    antigo = " ".join(_textos(tom._filtro(periodo.montar("intervalo", "2026-10-01/2026-10-03", AGORA), None, AGORA)))
    assert "Os logs guardam só os últimos" in antigo


def test_tirar_volta_aos_sete_dias(monkeypatch: pytest.MonkeyPatch) -> None:
    class Ctx:
        def __init__(self, v: str) -> None:
            self.triggered_id = {"tipo": tom.TIRAR, "v": v}
            self.triggered = [{"value": 1}]

    monkeypatch.setattr(dash, "ctx", Ctx("tudo"))
    periodo_, horas = tom.tirar([1])
    assert periodo_["escolha"] == "7dias" and horas is None
    monkeypatch.setattr(dash, "ctx", Ctx("horas"))
    assert tom.tirar([1])[0] is dash.no_update


def test_a_rodada_le_as_conversas_do_periodo_e_guarda_o_nome(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    monkeypatch.setattr(tom, "quem_ve", lambda: QuemVe(True, "admin@exemplo.org", None))
    monkeypatch.setattr(tom, "ler_historico_de_conversas", _historico)

    class Ctx:
        triggered_id = tom.ID_DO_RODAR
        triggered = [{"value": 1}]

    monkeypatch.setattr(dash, "ctx", Ctx())
    agora = datetime.now(FUSO)
    hoje = {"escolha": "intervalo", "data": f"{agora:%Y}-12-09/{agora:%Y}-12-11", "mes": None}
    with caplog.at_level(logging.WARNING):
        fila, resultados, total, parado, rodada = tom.comecar_ou_parar(1, 0, hoje, "12-18")
    assert [f[0] for f in fila] == ["c1114", "c914"] and resultados == [] and total == 2 and not parado
    assert rodada.endswith("das 12h às 18h")
    assert "evento=tom_em_lote" in caplog.text


def test_a_tabela_por_conversa_mostra_o_codigo_do_caso(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tom, "codigo_do_caso", lambda chat: "K7F2Q")
    resultados: list[dict[str, Any]] = [{"chat": "c1", "fluxo": "", "fim": "", "mensagens": 0, "erro": None, "itens": []}]
    texto = " ".join(_textos(tom._tabela_por_conversa(resultados)))
    assert "Caso" in texto and "K7F2Q" in texto and tom._caso("c1") == "K7F2Q"
    monkeypatch.setattr(tom, "codigo_do_caso", lambda chat: None)
    assert tom._caso("c1") == "c1", "sem o segredo, o chatId como antes"


def test_a_analise_diz_de_que_periodo_foi_a_rodada() -> None:
    resultados: list[dict[str, Any]] = [{"chat": "c1", "fluxo": "", "fim": "", "mensagens": 0, "erro": "nao_gravada", "itens": []}]
    texto = " ".join(_textos(tom.analise(resultados, [], 1, AGORA, "7 dias · 05/12 a 11/12")))
    assert "Rodada de 7 dias · 05/12 a 11/12." in texto


def test_o_endereco_abre_a_tela_filtrada() -> None:
    pagina = next(p for p in dash.page_registry.values() if p["name"] == "Análise do tom")
    texto = " ".join(_textos(pagina["layout"](periodo="7dias", horas="14-16")))
    assert "PERÍODO E HORÁRIO" in texto and "FILTRO DA RODADA" in texto and "das 14h às 16h" in texto
    assert AGORA - timedelta(days=1) < AGORA
