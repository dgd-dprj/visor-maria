"""Sobe o app uma vez (Dash Pages só registra telas depois de o app existir)."""

from __future__ import annotations

import os
import tempfile
from collections.abc import Callable, Iterator
from typing import Any

import dash
import pytest

os.environ.setdefault("PAINEL_FONTE", "simulado")
# Cada execução dos testes com o seu cache, longe do cache do painel aberto.
os.environ.setdefault("PAINEL_CACHE", tempfile.mkdtemp(prefix="painel-testes-"))


def _preparar_o_banco() -> None:
    """O banco de testes (issue #118): um Postgres só do Visor, com o schema refeito do zero a cada execução.

    Sem ele os testes não rodam: as novidades vivem no banco. Suba um com
    `docker compose up -d banco` e crie o banco de testes (veja o README), ou aponte `VISOR_BANCO_URL_TESTE`."""
    import psycopg

    url = os.environ.get("VISOR_BANCO_URL_TESTE", "postgresql://visor:visor@127.0.0.1:5442/visor_teste")
    os.environ["VISOR_BANCO_URL"] = url
    try:
        with psycopg.connect(url, connect_timeout=3, autocommit=True) as conexao:
            conexao.execute("drop schema if exists visor cascade")
    except psycopg.Error as erro:
        pytest.exit(f"Sem banco de testes em {url.rsplit('@', 1)[-1]}: {erro}", returncode=2)
    from painel.dados import banco

    banco.migrar()


_preparar_o_banco()

import painel.app  # noqa: E402,F401  (registra as telas)
from painel.dados import obter_fonte  # noqa: E402


@pytest.fixture(params=["normal", "vazio", "falha"])
def cenario(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    monkeypatch.setenv("PAINEL_CENARIO", request.param)
    obter_fonte.cache_clear()
    yield request.param
    obter_fonte.cache_clear()


@pytest.fixture
def layout_da_tela() -> Callable[[str], Any]:
    def montar(nome: str) -> Any:
        pagina = next(p for p in dash.page_registry.values() if p["name"] == nome)
        return pagina["layout"]()

    return montar


@pytest.fixture(autouse=True)
def _esquecer_a_lista_do_sino() -> Iterator[None]:
    """A lista do sino da administração tem cache curto: um teste não pode herdar a do anterior."""
    from painel.novidades_ia import revisao

    revisao.esquecer_a_lista()
    yield
    revisao.esquecer_a_lista()
