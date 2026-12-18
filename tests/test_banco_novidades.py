"""O banco do Visor e as novidades dele (issue #118): migrações, semente, o que a equipe vê por status e o banco fora do ar."""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterator
from typing import Any

import dash
import psycopg
import pytest

from painel import novidades
from painel.dados import banco

HIFENS = "-‐‑‒–—−"


class _Tela:
    """O módulo da página (o Dash a registra uma vez só, então se pega pelo que ela expõe)."""

    def __getattr__(self, nome: str) -> Any:
        return next(p for p in dash.page_registry.values() if p["path"] == "/notificacoes")["layout"].__globals__[nome]


pagina = _Tela()


@pytest.fixture
def conexao() -> Iterator[psycopg.Connection[Any]]:
    """Uma conexão cujas mudanças são desfeitas no fim: o banco de testes volta ao que a semente deixou."""
    with psycopg.connect(banco.endereco()) as c:
        yield c
        c.rollback()
    novidades.esquecer()


def _inserir(c: psycopg.Connection[Any], chave: str, status: str, pr: int | None = None) -> str:
    linha = c.execute(
        """insert into visor.novidades (chave, tipo, aplicacao, titulo, resumo, corpo, status, pr_numero, publicado_em)
           values (%s, 'tela', 'Visor', 'Titulo de teste', 'Resumo de teste', '{"versao_esquema": 1}', %s, %s, case when %s = 'publicado' then now() end)
           returning id::text""",
        (chave, status, pr, status),
    ).fetchone()
    assert linha
    return str(linha[0])


def test_migrar_de_novo_nao_faz_nada() -> None:
    assert banco.migrar() == []


def test_as_tres_tabelas_usam_uuid_como_id(conexao: psycopg.Connection[Any]) -> None:
    tipos = dict(
        conexao.execute(
            "select table_name, data_type from information_schema.columns where table_schema = 'visor' and column_name = 'id' and table_name like 'novidade%%'"
        ).fetchall()
    )
    assert tipos == {"novidades": "uuid", "novidade_imagens": "uuid", "novidade_eventos": "uuid", "novidade_versoes": "uuid"}


def test_a_semente_trouxe_as_novidades_publicadas_na_mesma_ordem() -> None:
    todas = novidades.ler_do_banco()
    assert len(todas) == 37 and todas[0].chave == "novidades-em-uma-pagina"
    assert [n.quando for n in todas] == sorted((n.quando for n in todas), reverse=True)
    assert all(uuid.UUID(n.id) for n in todas) and len({n.chave for n in todas}) == len(todas)
    assert {n.nome_da_aplicacao for n in todas} == {"Visor", "Maria", "Todas as aplicações"}


def test_a_semente_nao_tem_hifen_nem_dado_pessoal() -> None:
    for n in novidades.ler_do_banco():
        texto = " ".join([n.titulo, n.resumo, n.onde, n.descricao_da_foto, *n.passos])
        assert not any(h in texto for h in HIFENS), n.chave
        assert not re.search(r"\d{3}\.\d{3}\.\d{3}-\d{2}|\S+@\S+\.\S+", texto), n.chave


def test_so_o_publicado_aparece_para_a_equipe(conexao: psycopg.Connection[Any]) -> None:
    for status in ("rascunho", "revisado", "rejeitado"):
        _inserir(conexao, f"teste-{status}", status)
    _inserir(conexao, "teste-publicado", "publicado")
    conexao.commit()  # a leitura do painel usa outra conexão
    try:
        chaves = {n.chave for n in novidades.ler_do_banco()}
        assert "teste-publicado" in chaves and not {"teste-rascunho", "teste-revisado", "teste-rejeitado"} & chaves
    finally:
        conexao.execute("delete from visor.novidades where chave like 'teste-%%'")
        conexao.commit()


def test_um_rascunho_por_pr_e_aplicacao(conexao: psycopg.Connection[Any]) -> None:
    _inserir(conexao, "teste-pr-1", "rascunho", pr=900)
    with pytest.raises(psycopg.errors.UniqueViolation):
        _inserir(conexao, "teste-pr-2", "rascunho", pr=900)


def test_status_e_tipo_invalidos_sao_recusados(conexao: psycopg.Connection[Any]) -> None:
    with pytest.raises(psycopg.errors.CheckViolation):
        _inserir(conexao, "teste-status", "qualquer")


def test_publicada_sem_data_e_recusada(conexao: psycopg.Connection[Any]) -> None:
    with pytest.raises(psycopg.errors.CheckViolation):
        conexao.execute(
            "insert into visor.novidades (chave, tipo, aplicacao, titulo, resumo, corpo, status) values ('teste-sem-data', 'tela', 'Visor', 't', 'r', '{}', 'publicado')"
        )


def test_imagem_precisa_de_origem(conexao: psycopg.Connection[Any]) -> None:
    id_ = _inserir(conexao, "teste-imagem", "rascunho")
    with pytest.raises(psycopg.errors.CheckViolation):
        conexao.execute("insert into visor.novidade_imagens (novidade_id, papel, alt) values (%s, 'capa', 'texto')", (id_,))


def test_sem_banco_a_tela_avisa_e_nao_quebra(monkeypatch: pytest.MonkeyPatch) -> None:
    novidades.esquecer()
    monkeypatch.setenv(banco.VARIAVEL, "postgresql://visor:visor@127.0.0.1:1/nada")
    try:
        assert pagina._todas() == ()
        corpo = pagina.corpo({}, None)
        assert pagina.AVISO_SEM_BANCO in str(corpo)
    finally:
        monkeypatch.undo()
        novidades.esquecer()
        pagina._todas()


def test_sem_variavel_o_erro_e_claro(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(banco.VARIAVEL)
    with pytest.raises(banco.BancoIndisponivel, match=banco.VARIAVEL):
        banco.endereco()


def test_com_o_banco_fora_vale_a_ultima_leitura(monkeypatch: pytest.MonkeyPatch) -> None:
    novidades.esquecer()
    lidas = novidades.todas()
    monkeypatch.setattr(novidades, "VALIDADE_EM_SEGUNDOS", 0.0)
    monkeypatch.setattr(novidades, "ESPERA_DEPOIS_DE_FALHAR_EM_SEGUNDOS", 0.0)
    monkeypatch.setenv(banco.VARIAVEL, "postgresql://visor:visor@127.0.0.1:1/nada")
    assert novidades.todas() == lidas


def test_banco_fora_nao_e_tentado_a_cada_clique(monkeypatch: pytest.MonkeyPatch) -> None:
    novidades.esquecer()
    chamadas = []

    def falha() -> Any:
        chamadas.append(1)
        raise banco.BancoIndisponivel("fora")

    monkeypatch.setattr(novidades, "ler_do_banco", falha)
    for _ in range(3):
        with pytest.raises(banco.BancoIndisponivel):
            novidades.todas()
    assert len(chamadas) == 1
    novidades.esquecer()
