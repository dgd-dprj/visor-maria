"""Custos: a régua de horas só do quadro de IA (11/12). O resto da conta custa o mesmo a qualquer hora."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

import dash
import pytest

from painel.dados import obter_fonte
from painel.dados.fontes import fonte_gasto_de_ia
from painel.dados.modelo import FUSO, Estado, GastoDeIA, Leitura, TokensDoModelo
from painel.pages import custos as cus
from painel.precos import SAO_PAULO, total
from tests.test_regras_de_texto import _textos

AGORA = datetime(2026, 12, 11, 15, 0, tzinfo=FUSO)
QWEN = "qwen.qwen3-coder-30b-a3b-v1:0"


def _hora(entrada: int, saida: int) -> GastoDeIA:
    return GastoDeIA(date(2026, 12, 1), entrada, saida, 0, (TokensDoModelo(SAO_PAULO, QWEN, entrada, saida),))


def _dados(por_hora: dict[int, GastoDeIA] | None, estado: Estado = Estado.OK) -> Any:
    lida = Leitura(por_hora, estado, fonte_gasto_de_ia(), AGORA)
    return type("D", (), {"ia_por_hora": lida, "mes": date(2026, 12, 1), "ia": Leitura(None, Estado.OK, fonte_gasto_de_ia(), AGORA)})()


def test_o_volume_da_regua_e_o_gasto_de_cada_hora_em_centavos() -> None:
    horas = {9: _hora(2_000_000, 100_000), 15: _hora(1_000_000, 50_000)}
    volume = cus.volume_da_ia(_dados(horas))
    assert len(volume) == 24 and volume[0] == 0
    assert volume[9] == round(100 * total(horas[9])) and volume[9] > volume[15] > 0
    assert cus.volume_da_ia(_dados(None, Estado.INDISPONIVEL)) == [0] * 24


def test_a_faixa_soma_so_as_horas_dela() -> None:
    horas = {8: _hora(1_000, 10), 9: _hora(2_000, 20), 14: _hora(4_000, 40)}
    lida = cus.ia_na_faixa(_dados(horas), (8, 10))
    assert lida.estado is Estado.OK and lida.valor is not None
    assert (lida.valor.lido, lida.valor.escrito) == (3_000, 30)
    falha = cus.ia_na_faixa(_dados(None, Estado.INDISPONIVEL), (8, 10))
    assert falha.estado is Estado.INDISPONIVEL and falha.valor is None


def test_o_simulado_por_hora_soma_o_mes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PAINEL_FONTE", "simulado")
    fonte = obter_fonte()
    mes, por_hora = fonte.gasto_do_mes(date(2026, 11, 1)).valor, fonte.gasto_da_ia_por_hora(date(2026, 11, 1)).valor
    assert mes is not None and por_hora is not None and set(por_hora) == set(range(24))
    assert 0 <= mes.lido - sum(g.lido for g in por_hora.values()) < 24, "só o arredondamento de cada hora"


def test_o_endereco_abre_o_quadro_de_ia_na_faixa() -> None:
    pagina = next(p for p in dash.page_registry.values() if p["name"] == "Custos")
    texto = " ".join(_textos(pagina["layout"](horas="14-16")))
    assert "das 14h às 16h, somando todos os dias" in texto
    assert "Só no dia todo: as conversas são contadas no dia inteiro" in texto
    dia_todo = " ".join(_textos(pagina["layout"]()))
    assert "somando todos os dias" not in dia_todo and "Dia todo" in dia_todo
