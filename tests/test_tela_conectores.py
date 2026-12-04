"""Tela Conectores de IA: as 14 ferramentas do desenho, as chamadas de cada uma, quem liga e desliga,
o programa da IA e os comandos do plugin."""

from __future__ import annotations

import importlib
import logging
from datetime import datetime, timedelta
from typing import Any

import pytest

from painel import conector_ia, ferramentas_ia, periodo
from painel.dados import fontes
from painel.dados.fontes import fonte_acessos, fonte_chamadas_da_ia
from painel.dados.modelo import FUSO, AcessoNoDia, ChamadaDaIA, ChamadasDaIA, Estado, Leitura

conectores = importlib.import_module("painel.pages.conectores")


def _tela() -> Any:
    return conectores


AGORA = datetime(2026, 12, 3, 18, 0, tzinfo=FUSO)


def _dados(acessos: list[AcessoNoDia] | None, estado: Estado = Estado.OK, escolha: str = "7dias") -> Any:
    tela = _tela()
    lida = Leitura(acessos if estado is Estado.OK else None, estado, fonte_acessos(), AGORA, None if estado is Estado.OK else "sem rede")
    chamadas = Leitura(ChamadasDaIA((), {}), Estado.OK, fonte_chamadas_da_ia(), AGORA)
    return tela.Leituras(AGORA, periodo.montar(escolha, None, AGORA), lida, chamadas, frozenset(), "https://visor.example/mcp", True)


def test_a_tabela_tem_as_14_ferramentas_do_conector() -> None:
    assert list(_tela().NA_TELA) == list(ferramentas_ia.FERRAMENTAS)
    assert len(ferramentas_ia.FERRAMENTAS) == 14


def test_chamadas_por_ferramenta_no_periodo() -> None:
    hoje, velho = AGORA.date(), AGORA.date() - timedelta(days=9)
    acessos = [
        AcessoNoDia(hoje, "ia_chamada", "resumo_do_dia:ok:tecnica:claude-code", 3),
        AcessoNoDia(hoje, "ia_chamada", "resumo_do_dia:recusada_papel:gestao", 2),  # antes do programa no log
        AcessoNoDia(hoje, "ia_chamada", "custos:ok:gestao:claude-ai", 1),
        AcessoNoDia(velho, "ia_chamada", "custos:ok:gestao:claude-ai", 7),  # fora dos 7 dias
        AcessoNoDia(hoje, "ia_recusada", "invalid_token", 4),
        AcessoNoDia(hoje, "tela_aberta", "/conectores", 5),
    ]
    contagem = _tela().chamadas_por_ferramenta(_dados(acessos))
    assert contagem["resumo_do_dia"] == 5
    assert contagem["custos"] == 1
    assert contagem["prazos"] == 0
    assert _tela().chamadas_por_ferramenta(_dados(None, Estado.INDISPONIVEL)) is None


@pytest.mark.parametrize(
    ("escolha", "rotulo"),
    [("7dias", "Chamadas, 7 dias"), ("15dias", "Chamadas, 15 dias"), ("hoje", "Chamadas, hoje"), ("mes", "Chamadas, dezembro")],
)
def test_o_titulo_da_coluna_segue_o_periodo(escolha: str, rotulo: str) -> None:
    assert _tela().rotulo_das_chamadas(periodo.montar(escolha, None, AGORA)) == rotulo


def test_so_a_tecnica_liga_e_desliga(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    tela = _tela()
    chaves = conector_ia.Desligadas()
    monkeypatch.setattr(conector_ia, "desligadas", lambda: chaves)
    monkeypatch.setattr(conector_ia, "papel_de", lambda _email: "gestao")
    assert tela.mudar_chave("custos", False, None) == tela.SO_A_TECNICA
    assert chaves.agora() == frozenset()
    monkeypatch.setattr(conector_ia, "papel_de", lambda _email: "tecnica")
    with caplog.at_level(logging.WARNING):
        assert tela.mudar_chave("custos", False, None) == ""
    assert chaves.agora() == {"custos"}
    assert "visor_acesso evento=ferramenta_desligada detalhe=custos" in caplog.text
    assert tela.mudar_chave("apagar_tudo", False, None) == ""  # nome de fora: nada muda


def test_sem_permissao_de_gravar_avisa_e_nada_muda(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()

    def recusar(_valor: str) -> None:
        raise PermissionError("AccessDenied")

    chaves = conector_ia.Desligadas(lambda: None, recusar)
    monkeypatch.setattr(conector_ia, "desligadas", lambda: chaves)
    monkeypatch.setattr(conector_ia, "papel_de", lambda _email: "tecnica")
    assert tela.mudar_chave("custos", False, None) == tela.NAO_GRAVOU
    assert chaves.agora() == frozenset()


def test_o_programa_na_tela() -> None:
    tela = _tela()
    assert tela.nome_do_programa("claude-code") == "Claude Code"
    assert tela.nome_do_programa("claude-ai", na_lista=True) == "Claude (Anthropic)"
    assert tela.nome_do_programa("outra-ia") == "Outra ia"  # sem hífen na tela
    assert tela.nome_do_programa("") is None
    assert tela.nome_do_programa(conector_ia.SEM_PROGRAMA) is None


def test_os_comandos_do_plugin() -> None:
    tela = _tela()
    assert tela.comando("claude", "windows") == r"git clone https://github.com/dgd-dprj/visor-plugin; .\visor-plugin\install.ps1 -Ia claude"
    assert tela.comando("gpt", "linux") == "git clone https://github.com/dgd-dprj/visor-plugin && ./visor-plugin/install.sh gpt"


def test_a_ia_conectada_sem_data_quando_o_log_ja_perdeu_o_comeco() -> None:
    tela = _tela()
    dados = _dados([])
    antigo = ChamadasDaIA(
        (ChamadaDaIA(AGORA, "custos", "ok", "gestao", "claude-ai"),),
        {"claude-ai": AGORA - timedelta(days=40), "claude-code": AGORA - timedelta(days=1)},
        {"claude-ai": "Pessoa Antiga", "claude-code": "Pessoa Um"},
    )
    dados = dados._replace(chamadas=Leitura(antigo, Estado.OK, fonte_chamadas_da_ia(), AGORA))
    textos = str(tela._ias(dados))
    assert "[dd/mm] às [hh:mm]" in textos  # a do claude-ai: a mais antiga que sobrou no log
    assert "Pessoa Antiga" not in textos  # sem a data certa, também não se sabe quem
    assert f"{(AGORA - timedelta(days=1)):%d/%m} às" in textos
    assert "Pessoa Um" in textos


def test_quem_e_ia_nas_ultimas_chamadas() -> None:
    tela = _tela()
    chamadas = ChamadasDaIA(
        (
            ChamadaDaIA(AGORA, "custos", "ok", "tecnica", "claude-code", "pessoa.um@exemplo.org", "Pessoa Um"),
            # Sem o nome (o login da IA ainda não pedia o profile): o email.
            ChamadaDaIA(AGORA - timedelta(minutes=5), "custos", "ok", "gestao", "claude-ai", "pessoa.dois@exemplo.org"),
            # Uma de antes de o log guardar o programa e quem chamou: Claude, e [nome] em cinza.
            ChamadaDaIA(AGORA - timedelta(hours=1), "resumo_do_dia", "ok", "gestao", fontes.PROGRAMA_DAS_ANTIGAS),
        ),
        {},
    )
    dados = _dados([])._replace(chamadas=Leitura(chamadas, Estado.OK, fonte_chamadas_da_ia(), AGORA))
    linhas = tela._ultimas(dados).children[1].children.children[1].children
    textos = [[str(td.children) for td in tr.children] for tr in linhas]
    assert textos[0][2] == "Pessoa Um" and textos[0][3] == "Claude Code"
    assert textos[1][2] == "pessoa.dois@exemplo.org" and textos[1][3] == "Claude"
    assert "[nome]" in textos[2][2] and textos[2][3] == "Claude"
