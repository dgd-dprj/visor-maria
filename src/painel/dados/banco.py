"""O banco do Visor (issue #118): um Postgres só do Visor, separado do banco da Maria.

O endereço vem de `VISOR_BANCO_URL` (postgresql://usuario:senha@maquina:porta/banco). As tabelas ficam no
schema `visor`; o esquema vive em `painel/migracoes/*.sql`, aplicadas em ordem e uma vez só:

    python -m painel.dados.banco migrar

Nada aqui guarda dado pessoal. Sem `VISOR_BANCO_URL`, `conectar` levanta `BancoIndisponivel`.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from importlib import resources
from typing import Any

import psycopg

VARIAVEL = "VISOR_BANCO_URL"
# Para quem grava saber de uma violação de unicidade sem importar o driver.
ViolacaoDeUnicidade = psycopg.errors.UniqueViolation
# Trava para duas máquinas não migrarem ao mesmo tempo.
_TRAVA = 118_000_001


class BancoIndisponivel(RuntimeError):
    """O banco não está configurado ou não respondeu."""


def endereco() -> str:
    url = os.environ.get(VARIAVEL, "").strip()
    if not url:
        raise BancoIndisponivel(f"{VARIAVEL} não está definida")
    return url


@contextmanager
def conectar() -> Iterator[psycopg.Connection[Any]]:
    """Uma conexão; confirma ao sair e desfaz se deu erro."""
    try:
        conexao = psycopg.connect(endereco(), connect_timeout=5)
    except psycopg.Error as erro:
        raise BancoIndisponivel(str(erro)) from erro
    with conexao:
        yield conexao


def _arquivos_de_migracao() -> list[tuple[str, str]]:
    pasta = resources.files("painel").joinpath("migracoes")
    return sorted((p.name, p.read_text(encoding="utf-8")) for p in pasta.iterdir() if p.name.endswith(".sql"))


def migrar() -> list[str]:
    """Aplica as migrações que faltam e devolve os nomes das aplicadas agora."""
    aplicadas_agora: list[str] = []
    with conectar() as conexao:
        conexao.execute("select pg_advisory_xact_lock(%s)", (_TRAVA,))
        conexao.execute("create schema if not exists visor")
        conexao.execute("create table if not exists visor.migracoes (nome text primary key, aplicada_em timestamptz not null default now())")
        ja = {linha[0] for linha in conexao.execute("select nome from visor.migracoes")}
        for nome, sql in _arquivos_de_migracao():
            if nome in ja:
                continue
            conexao.execute(sql.encode())  # sem parâmetros: o arquivo tem vários comandos
            conexao.execute("insert into visor.migracoes (nome) values (%s)", (nome,))
            aplicadas_agora.append(nome)
    return aplicadas_agora


def principal(argumentos: list[str]) -> int:
    if argumentos != ["migrar"]:
        print("uso: python -m painel.dados.banco migrar", file=sys.stderr)
        return 2
    try:
        feitas = migrar()
    except BancoIndisponivel as erro:
        print(f"Banco indisponível: {erro}", file=sys.stderr)
        return 1
    print("Migrações aplicadas: " + (", ".join(feitas) if feitas else "nenhuma (já estava em dia)"))
    return 0


if __name__ == "__main__":
    raise SystemExit(principal(sys.argv[1:]))
