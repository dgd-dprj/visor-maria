"""Resultados com o filtro novo (etapa 2 dos filtros, 11/12): comparar com o período anterior."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from painel.componentes.conversas import anterior, variacao
from painel.dados.modelo import FUSO
from painel.pages import resultados as r

AGORA = datetime(2026, 12, 11, 15, 40, tzinfo=FUSO)


def _dias(de: date, n: int) -> list[date]:
    return [de + timedelta(days=k) for k in range(n)]


def test_periodo_anterior_e_o_mesmo_numero_de_dias_logo_antes() -> None:
    assert anterior(_dias(date(2026, 12, 5), 7), AGORA) == _dias(date(2026, 11, 28), 7)
    assert anterior([date(2026, 12, 10)], AGORA) == [date(2026, 12, 9)]


def test_sem_comparacao_quando_o_anterior_sai_do_registro() -> None:
    # 30 dias: o anterior teria 30 dias antes do registro.
    assert anterior(_dias(date(2026, 11, 12), 30), AGORA) is None
    # 15 dias cabem; 16 não.
    assert anterior(_dias(date(2026, 11, 27), 15), AGORA) is not None
    assert anterior(_dias(date(2026, 11, 26), 16), AGORA) is None
    assert anterior([], AGORA) is None


def test_variacao_em_quantidade_e_em_pontos() -> None:
    assert variacao(112, 100, False, None) == ("▲ 12%", "suave")
    assert variacao(40, 43, True, True) == ("▼ 3 p.p.", "ruim")
    assert variacao(45, 40, True, True) == ("▲ 5 p.p.", "bom")
    assert variacao(5, 0, False, None) == ("▲ novo", "suave")
    assert variacao(7, 7, True, True) == ("= igual", "suave")


def test_comparar_liga_e_desliga_e_limpar_tira() -> None:
    ligado, _ = r.proxima(r.Escolha(), {"o": "comparar", "v": "sim"})
    assert ligado.comparar == "sim"
    desligado, _ = r.proxima(ligado, {"o": "comparar", "v": "sim"})
    assert desligado.comparar is None
    limpo, _ = r.proxima(ligado, {"o": "tirar", "v": "tudo"})
    assert limpo.comparar is None
    # Tirar o período não mexe na escolha da tela nem no dia (o calendário volta ao padrão no callback).
    assert r.proxima(ligado, {"o": "tirar", "v": "periodo"}) == (ligado, False)
    assert r.Escolha.de(ligado.guardar()) == ligado
