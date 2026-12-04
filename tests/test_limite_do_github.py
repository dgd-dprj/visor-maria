"""O limite de pedidos do GitHub (04/12): sem cota, a leitura desiste na hora e não segura a tela."""

from __future__ import annotations

import email.message
import time
import urllib.error
from typing import Any

import pytest

from painel.dados import real


def _erro(codigo: int, **cabecalhos: str) -> urllib.error.HTTPError:
    mensagem = email.message.Message()
    for nome, valor in cabecalhos.items():
        mensagem[nome.replace("_", "-")] = valor
    return urllib.error.HTTPError("https://api.github.com/x", codigo, "erro", mensagem, None)


class Abridor:
    def __init__(self, erro: urllib.error.HTTPError) -> None:
        self.erro, self.vezes = erro, 0

    def open(self, _pedido: Any, timeout: float) -> Any:
        self.vezes += 1
        raise self.erro


@pytest.fixture
def github(monkeypatch: pytest.MonkeyPatch) -> real.GitHub:
    monkeypatch.setattr(real, "_GITHUB_SEM_COTA_ATE", 0.0)
    monkeypatch.setenv("GITHUB_TOKEN", "token-de-teste")
    esperas: list[float] = []
    monkeypatch.setattr("painel.dados.real.relogio.sleep", esperas.append)
    g = real.GitHub("dgd-dprj/teste")
    g.esperas = esperas  # type: ignore[attr-defined]
    return g


def test_sem_cota_desiste_na_hora_e_as_proximas_nem_pedem(github: real.GitHub) -> None:
    volta = time.time() + 600
    abridor = Abridor(_erro(403, x_ratelimit_remaining="0", x_ratelimit_reset=str(int(volta))))
    github._abrir = abridor  # type: ignore[assignment]
    with pytest.raises(real.FalhaDeLeitura, match="volta sozinha às"):
        github.json("pulls")
    with pytest.raises(real.FalhaDeLeitura, match="volta sozinha às"):
        real.GitHub("dgd-dprj/outro").json("pulls")
    assert abridor.vezes == 1, "depois do limite, nenhum outro pedido sai"
    assert github.esperas == []  # type: ignore[attr-defined]


def test_403_sem_sinal_de_limite_e_falta_de_permissao(github: real.GitHub) -> None:
    abridor = Abridor(_erro(403))
    github._abrir = abridor  # type: ignore[assignment]
    with pytest.raises(urllib.error.HTTPError):
        github.json("code-scanning/alerts")
    assert abridor.vezes == 1 and github.esperas == []  # type: ignore[attr-defined]


def test_limite_secundario_longo_nao_espera(github: real.GitHub) -> None:
    abridor = Abridor(_erro(429, Retry_After="60"))
    github._abrir = abridor  # type: ignore[assignment]
    with pytest.raises(real.FalhaDeLeitura, match="esperar"):
        github.json("pulls")
    assert abridor.vezes == 1 and github.esperas == []  # type: ignore[attr-defined]


def test_limite_secundario_curto_espera_e_tenta_de_novo(github: real.GitHub) -> None:
    abridor = Abridor(_erro(429, Retry_After="2"))
    github._abrir = abridor  # type: ignore[assignment]
    with pytest.raises(real.FalhaDeLeitura):
        github.json("pulls")
    assert abridor.vezes == 3 and github.esperas == [2.0, 2.0]  # type: ignore[attr-defined]
