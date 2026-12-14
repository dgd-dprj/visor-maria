"""Custos com a lente da tendência (11/12): o gasto por dia de cada serviço contra o do mês anterior inteiro."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

import dash

from painel.dados.fontes import fonte_custos_da_conta
from painel.dados.modelo import FUSO, Estado, Leitura
from painel.pages import custos as cus
from painel.pages.custos import DoMes, Escolha, Item, proxima, tendencia
from tests.test_regras_de_texto import _textos

# Dezembro lido até o dia 10 (10 dias); novembro tem 30.
MES = DoMes(date(2026, 12, 1), [], 0.0, 0.0, [], [], "DEZEMBRO ATÉ 10/12", True, 10, 30)


def test_compara_pelo_gasto_por_dia() -> None:
    # 10 dias a US$ 1 por dia contra 30 dias a US$ 0,50 por dia: dobrou, mesmo com o total menor.
    assert tendencia(Item("ia", "Bedrock", 10.0, 15.0), MES) == "subindo"
    assert tendencia(Item("ia", "Bedrock", 3.0, 15.0), MES) == "caindo"
    assert tendencia(Item("ia", "Bedrock", 5.0, 15.0), MES) is None, "o mesmo ritmo não é tendência"
    assert tendencia(Item("rede", "NAT", 1.0, None), MES) == "novos"


def test_gasto_pequeno_nao_vira_tendencia() -> None:
    assert tendencia(Item("rede", "DNS", 0.03, 0.01), MES) is None
    assert tendencia(Item("rede", "DNS", 0.02, None), MES) is None
    assert tendencia(Item("ia", "Bedrock", 10.0, 15.0), MES._replace(dias_lidos=0)) is None


def test_a_escolha_liga_desliga_e_limpa() -> None:
    subindo = proxima(Escolha(), {"o": "tend", "v": "subindo"})
    assert subindo.tend == "subindo"
    assert proxima(subindo, {"o": "tend", "v": "subindo"}).tend == "todos", "de novo desliga"
    assert proxima(Escolha(), {"o": "tend", "v": "outra"}) == Escolha()
    assert proxima(subindo, {"o": "tirar", "v": "tend"}).tend == "todos"
    assert proxima(subindo._replace(cat="ia"), {"o": "tirar", "v": "tudo"}) == Escolha()
    assert proxima(subindo, {"o": "tirar", "v": "mes"}).tend == "subindo", "tirar o mês não tira a lente"
    assert Escolha.de({"tend": "subindo"}).tend == "subindo"
    assert Escolha.de({"tend": "qualquer"}).tend == "todos"


def test_a_lista_mostra_so_o_que_sobe_com_o_sinal() -> None:
    m = MES._replace(itens=[Item("ia", "Bedrock", 10.0, 15.0), Item("banco", "RDS", 5.0, 15.0), Item("rede", "NAT", 1.0, None)], total=16.0)
    agora = datetime(2026, 12, 11, tzinfo=FUSO)
    dados: Any = type("D", (), {"custos": Leitura(None, Estado.OK, fonte_custos_da_conta(), agora), "agora": agora})()
    texto = " ".join(_textos(cus._detalhe(dados, m, Escolha(tend="subindo"))))
    assert "Subindo em dezembro" in texto and "Bedrock" in texto and "↑" in texto
    assert "RDS" not in texto and "NAT" not in texto
    assert "gasto por dia comparado ao de novembro inteiro" in texto
    vazio = " ".join(_textos(cus._detalhe(dados, m, Escolha(tend="caindo"))))
    assert "Nenhum serviço caindo neste mês." in vazio
    sem_lente = " ".join(_textos(cus._detalhe(dados, m, Escolha())))
    assert "Os 10 maiores gastos" in sem_lente and "↑" not in sem_lente


def test_o_chip_da_lente_no_filtro() -> None:
    texto = " ".join(_textos(cus._filtros_dos_graficos(Escolha(tend="novos"), date(2026, 12, 1))))
    assert "Tendência: Novos" in texto and "Limpar" in texto
    assert cus._filtros_dos_graficos(Escolha(), date(2026, 12, 1)) is None


def test_a_tela_abre_com_a_lente_desligada() -> None:
    pagina = next(p for p in dash.page_registry.values() if p["name"] == "Custos")
    texto = " ".join(_textos(pagina["layout"]()))
    assert "TENDÊNCIA" in texto and "Todos os serviços" in texto
    assert "Subindo" in texto and "Novos" in texto
