"""A requisição lenta vira uma linha no log do Visor (02/12), sem dizer quem abriu."""

from __future__ import annotations

import logging
import time

import pytest
from flask import g

import painel.app as app


def _pedido(segundos: float, caplog: pytest.LogCaptureFixture) -> list[str]:
    corpo = {"output": "flx-corpo.children", "inputs": []}
    with caplog.at_level(logging.WARNING, logger="painel.app"), app.server.test_request_context("/_dash-update-component", method="POST", json=corpo):
        app._marcar_o_comeco()
        g.comeco -= segundos
        # Ao fechar o pedido, o Flask chama o teardown (_avisar_se_lenta).
    return [r.getMessage() for r in caplog.records if app.MARCA_DA_LENTA in r.getMessage()]


def test_a_requisicao_lenta_vai_ao_log_com_o_callback(caplog: pytest.LogCaptureFixture) -> None:
    linhas = _pedido(app.LENTA_S + 1, caplog)
    assert len(linhas) == 1
    assert "caminho=/_dash-update-component" in linhas[0] and "saida=flx-corpo.children" in linhas[0]


def test_a_requisicao_rapida_nao_vai_ao_log(caplog: pytest.LogCaptureFixture) -> None:
    assert _pedido(0, caplog) == []


def test_os_dois_passos_estao_ligados_ao_servidor() -> None:
    assert app._marcar_o_comeco in app.server.before_request_funcs[None]
    assert app._avisar_se_lenta in app.server.teardown_request_funcs[None]
    assert time.perf_counter() > 0
