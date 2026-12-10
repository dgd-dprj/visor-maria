"""#89 e #720: as perguntas de feedback no fim da conversa de teste."""

from __future__ import annotations

from typing import Any

import pytest
from dash.exceptions import PreventUpdate

from painel.dados import classificador
from painel.dados import feedback_do_atendimento as f
from painel.pages import analise_do_tom as tom


def _textos(componente: Any) -> list[str]:
    if isinstance(componente, str):
        return [componente]
    if isinstance(componente, (list, tuple)):
        return [t for c in componente for t in _textos(c)]
    filhos = getattr(componente, "children", None)
    return _textos(filhos) if filhos is not None else []


def _maria(fb: dict[str, Any]) -> list[str]:
    return [m["texto"] for m in fb["mensagens"] if m["autor"] == "maria"]


def test_em_violencia_domestica_pergunta_nota_acolhimento_e_frase() -> None:
    fb = f.iniciar(True)
    fb = f.escolher(fb, 3)  # nota 4
    fb = f.escolher(fb, 0)  # Sim
    fb = f.escrever(fb, "fui ouvida sem pressa", {"emocao": "alivio"})
    assert _maria(fb) == [f.TEXTO_NOTA, f.TEXTO_ACOLHIMENTO, f.TEXTO_FRASE]
    assert (fb["nota"], fb["acolhimento"], fb["frase"], fb["passo"]) == (4, True, "fui ouvida sem pressa", None)
    assert dict(f.resumo(fb)) == {"Nota do atendimento": "4 de 5", "Sentiu acolhimento": "sim", "A frase sobre o atendimento": "fui ouvida sem pressa"}


def test_fora_da_violencia_domestica_nao_pergunta_acolhimento_e_zero_e_sem_frase() -> None:
    fb = f.escolher(f.iniciar(False), 0)
    assert f.passo(fb) == f.Passo((f.SEM_FRASE,), True)
    fb = f.escolher(fb, 0)
    assert _maria(fb) == [f.TEXTO_NOTA, f.TEXTO_FRASE]
    assert dict(f.resumo(fb)) == {"Nota do atendimento": "1 de 5", "A frase sobre o atendimento": "não quis escrever"}
    assert fb["mensagens"][-1]["botao"] is True
    with pytest.raises(ValueError):
        f.escolher(fb, 0)


def test_reconhece_violencia_domestica() -> None:
    assert f.e_violencia_domestica([{"autor": "maria", "texto": "Você é a vítima de violência doméstica?"}], False)
    assert f.e_violencia_domestica([], True)
    assert not f.e_violencia_domestica([{"autor": "maria", "texto": "Qual o plano de saúde?"}], False)


def _classificar(itens: list[tuple[int, str]]) -> list[classificador.Leitura]:
    return [classificador.Leitura(s, "alivio", None, "alivio 4 0", 900, 224, 4, False, 2, True) for s, _ in itens]


def test_na_tela_o_feedback_vem_depois_do_desfecho(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(classificador, "classificar", _classificar)
    estado = tom._com_feedback(
        {"chat": "teste-visor-x", "mensagens": [{"autor": "maria", "texto": "Você é a vítima de violência doméstica?"}], "fim": "Concluído", "erro": None}
    )
    assert estado["feedback"]["passo"] == "nota" and estado["feedback"]["vd"] is True
    estado = tom.responder_feedback(estado, "4")
    estado = tom.responder_feedback(estado, "1")
    with pytest.raises(PreventUpdate):
        tom.responder_feedback(estado, frase="   ")
    estado = tom.responder_feedback(estado, frase="fui ouvida sem pressa")
    frase = estado["feedback"]["mensagens"][-1]
    assert frase["emocao"] == "alivio" and not frase["botao"]
    texto = " ".join(_textos(tom.conversa_com_a_maria(estado)))
    assert "Feedback do atendimento" in texto and "5 de 5" in texto and "Sentiu acolhimento" in texto and "não" in texto
    assert "fui ouvida sem pressa" in texto
    with pytest.raises(PreventUpdate):
        tom.responder_feedback(estado, "0")


def test_parou_no_documento_nao_pergunta_feedback() -> None:
    from painel.dados import conversa_com_a_maria as maria

    estado = {"mensagens": [], "fim": maria.PAROU_NO_DOCUMENTO}
    assert "feedback" not in tom._com_feedback(estado)
