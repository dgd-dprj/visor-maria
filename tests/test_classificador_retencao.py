"""O classificador do Visor vai pelo projeto do Bedrock com retenção zero (maria-langgraph-pp #712), sem rede nem custo."""

from __future__ import annotations

from typing import Any

import pytest

from painel.dados import classificador


class _ClienteFalso:
    def __init__(self) -> None:
        self.argumentos: dict[str, Any] = {}

    def converse(self, **argumentos: Any) -> dict[str, Any]:
        self.argumentos = argumentos
        return {"output": {"message": {"content": [{"text": "neutra 3 0"}]}}, "usage": {"inputTokens": 120, "outputTokens": 3}}


def test_vai_pelo_projeto_com_retencao_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SENTIMENTO_PROJETO_BEDROCK", raising=False)
    cliente = _ClienteFalso()
    assert classificador._chamar_o_bedrock("texto", cliente) == ("neutra 3 0", 120, 3)
    assert cliente.argumentos["projectIdentifier"] == classificador.PROJETO_COM_RETENCAO_ZERO


def test_variavel_troca_o_projeto(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SENTIMENTO_PROJETO_BEDROCK", " proj_outro ")
    cliente = _ClienteFalso()
    classificador._chamar_o_bedrock("texto", cliente)
    assert cliente.argumentos["projectIdentifier"] == "proj_outro"


def test_variavel_vazia_vai_pelo_projeto_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SENTIMENTO_PROJETO_BEDROCK", "")
    cliente = _ClienteFalso()
    classificador._chamar_o_bedrock("texto", cliente)
    assert "projectIdentifier" not in cliente.argumentos
