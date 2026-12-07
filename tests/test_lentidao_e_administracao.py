"""07/12: o que saiu da análise da produção. A QA não cai com um erro do GitHub numa execução e guarda o que leu
em disco; o aquecimento pula as telas "em breve"; a leitura vencida serve até 12 horas; e, antes do apply do
governanca.tf, a administração é a lista da Técnica."""

from __future__ import annotations

import urllib.error
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from painel import conector_ia, login
from painel.dados.cache import VENCIDA_AINDA_SERVE, CacheEmDisco
from painel.dados.modelo import FUSO
from painel.dados.real import FonteReal

AGORA = datetime(2026, 12, 7, 11, 0, tzinfo=FUSO)
EXECUCAO = {"id": 501, "created_at": "2026-12-04T14:00:00Z", "head_branch": "develop", "head_sha": "abcdef1234", "pull_requests": [{"number": 70}]}
JOB = {"id": 9001, "name": "ponta_a_ponta", "conclusion": "success", "completed_at": "2026-12-04T14:10:00Z"}


class GitHubDoQA:
    """Responde aos jobs de uma execução e ao log do job; `erro_nos_jobs` faz o GitHub responder 502 na primeira."""

    def __init__(self, erro_nos_jobs: bool = False) -> None:
        self.erro_nos_jobs = erro_nos_jobs
        self.pedidos: list[str] = []

    def json(self, caminho: str, _parametros: dict[str, Any] | None = None) -> Any:
        self.pedidos.append(caminho)
        if self.erro_nos_jobs:
            self.erro_nos_jobs = False
            raise urllib.error.HTTPError(caminho, 502, "Bad Gateway", None, None)  # type: ignore[arg-type]
        return {"jobs": [JOB]}

    def texto(self, caminho: str) -> str:
        self.pedidos.append(caminho)
        return ""


def _fonte(pasta: Path, github: GitHubDoQA, monkeypatch: pytest.MonkeyPatch) -> FonteReal:
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "falso")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "falso")
    return FonteReal(CacheEmDisco(pasta), agora=lambda: AGORA, github=github)  # type: ignore[arg-type]


def test_um_502_numa_execucao_nao_derruba_a_qa_e_ela_volta_na_proxima(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    github = GitHubDoQA(erro_nos_jobs=True)
    fonte = _fonte(tmp_path, github, monkeypatch)
    assert fonte._rodada_do_ponta_a_ponta(EXECUCAO, {}) is None, "a execução fica de fora desta leitura"
    rodada = fonte._rodada_do_ponta_a_ponta(EXECUCAO, {})
    assert rodada is not None and rodada[0].pr == 70, "e volta na próxima, sem ter ficado guardada a falha"


def test_a_execucao_lida_fica_em_disco_para_os_outros_processos(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    primeiro = GitHubDoQA()
    _fonte(tmp_path, primeiro, monkeypatch)._rodada_do_ponta_a_ponta(EXECUCAO, {})
    assert primeiro.pedidos, "o primeiro processo pede ao GitHub"
    segundo = GitHubDoQA()
    rodada = _fonte(tmp_path, segundo, monkeypatch)._rodada_do_ponta_a_ponta(EXECUCAO, {})
    assert rodada is not None and not segundo.pedidos, "o segundo lê do disco, sem pedir de novo"


def test_a_leitura_vencida_serve_a_noite_inteira() -> None:
    # A máquina desliga às 21h e liga às 8h: 11 horas.
    assert timedelta(hours=11) < VENCIDA_AINDA_SERVE


def test_o_aquecimento_pula_as_telas_em_breve() -> None:
    from painel import app

    nomes = {p["name"] for p in app.paginas_para_aquecer()}
    assert "QA" not in nomes and "Fluxos" in nomes
    assert app.paginas_para_aquecer()[0]["path"] == "/", "a entrada primeiro"


class LeitorFalso:
    def __init__(self, administracao: frozenset[str] | None, tecnica: frozenset[str] | None) -> None:
        self._administracao, self._tecnica = administracao, tecnica

    def administracao(self) -> frozenset[str]:
        if self._administracao is None:
            raise login.FalhaDoLogin("sem o parâmetro")
        return self._administracao

    def tecnica(self) -> frozenset[str]:
        if self._tecnica is None:
            raise login.FalhaDoLogin("sem o parâmetro")
        return self._tecnica


def test_antes_do_apply_a_administracao_e_a_tecnica(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(conector_ia, "_leitor", lambda: LeitorFalso(None, frozenset({"tecnica@exemplo.org"})))
    assert conector_ia.lista_da_administracao() == frozenset({"tecnica@exemplo.org"})


def test_com_a_lista_da_administracao_vale_so_ela(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(conector_ia, "_leitor", lambda: LeitorFalso(frozenset({"adm@exemplo.org"}), frozenset({"tecnica@exemplo.org"})))
    assert conector_ia.lista_da_administracao() == frozenset({"adm@exemplo.org"})


def test_sem_nenhuma_das_duas_ninguem_e_da_administracao(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(conector_ia, "_leitor", lambda: LeitorFalso(None, None))
    assert conector_ia.lista_da_administracao() is None
