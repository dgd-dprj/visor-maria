"""As consultas contam por hora e por dia na hora de Brasília.

O Logs Insights ignora "@timestamp - 3h" dentro do datefloor (conferido na AWS em 01/12): a conta
saía na hora de Greenwich, 3 horas adiantada em relação às conversas. A forma que funciona é
fromMillis(toMillis(@timestamp) - 10800000).
"""

from __future__ import annotations

from pathlib import Path

import painel.dados.real as real


def test_nenhuma_consulta_tira_3h_direto_do_timestamp() -> None:
    texto = Path(real.__file__).read_text(encoding="utf-8")
    assert "@timestamp - 3h" not in texto
    assert "datefloor(fromMillis(toMillis(@timestamp) - 10800000)" in texto
