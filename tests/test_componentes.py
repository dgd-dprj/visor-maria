"""Formatos e a marca do corte de versão."""

from __future__ import annotations

from datetime import datetime, timedelta

import plotly.graph_objects as go

from painel.componentes.formato import hora_da_leitura, numero
from painel.componentes.graficos import CORTE_DE_VERSAO, marcar_corte_de_versao
from painel.dados.modelo import FUSO

AGORA = datetime(2026, 10, 26, 15, 0, tzinfo=FUSO)


def test_numero_usa_ponto_de_milhar() -> None:
    assert numero(1831240) == "1.831.240"


def test_hora_da_leitura_diz_o_dia_quando_nao_e_hoje() -> None:
    assert hora_da_leitura(AGORA - timedelta(seconds=30), AGORA) == "lido às 14:59"
    assert hora_da_leitura(AGORA - timedelta(days=1), AGORA) == "lido em 25/10 às 15:00"


def test_serie_que_cruza_o_corte_ganha_a_marca() -> None:
    figura = marcar_corte_de_versao(go.Figure(), CORTE_DE_VERSAO - timedelta(days=1), AGORA)
    assert len(figura.layout.shapes) == 1
    assert figura.layout.annotations[0].text == "Versão Python a partir daqui"


def test_serie_que_nao_cruza_o_corte_fica_sem_marca() -> None:
    figura = marcar_corte_de_versao(go.Figure(), AGORA - timedelta(hours=24), AGORA)
    assert not figura.layout.shapes
