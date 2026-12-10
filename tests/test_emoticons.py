"""#89: cada emoção tem um emoticon só dela."""

from __future__ import annotations

from painel.componentes.graficos_do_tom import EMOCOES, EMOTICON_DA_EMOCAO


def test_cada_emocao_tem_um_emoticon_diferente() -> None:
    assert set(EMOTICON_DA_EMOCAO) == {chave for chave, _ in EMOCOES}
    assert len(set(EMOTICON_DA_EMOCAO.values())) == len(EMOTICON_DA_EMOCAO), "nenhum emoticon repetido"
