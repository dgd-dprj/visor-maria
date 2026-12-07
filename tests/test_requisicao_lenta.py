"""Produção lenta (02/12): a requisição lenta vira uma linha no log do Visor, sem dizer quem
abriu, e as telas são montadas por trás assim que o servidor sobe."""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any

import dash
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


def test_so_um_processo_aquece_na_subida_e_a_entrada_vem_primeiro(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    montagens: list[list[Any]] = []

    def aquecer(telas: Any) -> bool:
        montagens.append(list(telas))
        return True

    monkeypatch.setattr(app, "aquecer", aquecer)
    assert app.aquecer_na_subida(tmp_path) is True
    # O segundo processo do gunicorn encontra o arquivo e não repete as consultas.
    assert app.aquecer_na_subida(tmp_path) is False
    assert len(montagens) == 1
    entrada = next(p for p in dash.page_registry.values() if p["path"] == "/")
    assert montagens[0][0] is entrada["layout"]
    # Todas as telas, menos as "em breve" do menu (07/12: a QA ocupava as vagas do GitHub na subida).
    assert len(montagens[0]) == len(app.paginas_para_aquecer())
    assert len(montagens[0]) < sum(callable(p.get("layout")) for p in dash.page_registry.values())


def test_os_dois_passos_estao_ligados_ao_servidor() -> None:
    assert app._marcar_o_comeco in app.server.before_request_funcs[None]
    assert app._avisar_se_lenta in app.server.teardown_request_funcs[None]
    assert time.perf_counter() > 0
