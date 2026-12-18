"""Onde ficam as imagens das novidades geradas (issue #118): uma pasta, no teste local, ou o S3 (bucket privado), em produção.

O nome do arquivo é sempre um uuid: ninguém adivinha o endereço de uma imagem de rascunho. O bucket vem de `VISOR_BUCKET_IMAGENS`;
sem ele, as imagens vão para `assets/novidades/geradas/` (que o git ignora). O cliente do S3 é injetável: os testes usam um falso.
"""

from __future__ import annotations

import os
import re
import uuid
from pathlib import Path
from typing import Any, NamedTuple, Protocol

VARIAVEL_DO_BUCKET = "VISOR_BUCKET_IMAGENS"
PREFIXO_DAS_IMAGENS = "novidades/"
PREFIXO_DOS_PENDENTES = "pendentes/"
PREFIXO_DOS_PROCESSADOS = "processados/"
PASTA_LOCAL = Path(__file__).resolve().parent.parent / "assets" / "novidades" / "geradas"
NOME_DA_IMAGEM = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.png$")


class Guardada(NamedTuple):
    """Onde a imagem ficou: `arquivo` (relativo a assets/novidades/) ou `s3_chave`, nunca os dois."""

    arquivo: str | None = None
    s3_chave: str | None = None


class Armazenamento(Protocol):
    def guardar(self, dados: bytes) -> Guardada: ...
    def ler(self, onde: Guardada) -> bytes: ...


class Local:
    def __init__(self, pasta: Path = PASTA_LOCAL) -> None:
        self.pasta = pasta

    def guardar(self, dados: bytes) -> Guardada:
        self.pasta.mkdir(parents=True, exist_ok=True)
        nome = f"{uuid.uuid4()}.png"
        (self.pasta / nome).write_bytes(dados)
        return Guardada(arquivo=f"geradas/{nome}")

    def ler(self, onde: Guardada) -> bytes:
        if not onde.arquivo:
            raise FileNotFoundError("a imagem não está na pasta local")
        return (self.pasta.parent / onde.arquivo).read_bytes()


class S3:
    """Bucket privado: criptografia do lado do S3, chave `novidades/<uuid>.png`. `cliente` é um cliente boto3 do S3 (ou um falso)."""

    def __init__(self, bucket: str, cliente: Any | None = None) -> None:
        self.bucket = bucket
        if cliente is None:
            import boto3

            cliente = boto3.client("s3")
        self.cliente = cliente

    def guardar(self, dados: bytes) -> Guardada:
        chave = f"{PREFIXO_DAS_IMAGENS}{uuid.uuid4()}.png"
        self.cliente.put_object(Bucket=self.bucket, Key=chave, Body=dados, ContentType="image/png", ServerSideEncryption="AES256")
        return Guardada(s3_chave=chave)

    def ler(self, onde: Guardada) -> bytes:
        if not onde.s3_chave:
            raise FileNotFoundError("a imagem não está no S3")
        return bytes(self.cliente.get_object(Bucket=self.bucket, Key=onde.s3_chave)["Body"].read())

    # Os pacotes da CI (pacote.py): um JSON por PR, em pendentes/.
    def colocar(self, chave: str, dados: bytes) -> None:
        self.cliente.put_object(Bucket=self.bucket, Key=chave, Body=dados, ContentType="application/json", ServerSideEncryption="AES256")

    def ler_chave(self, chave: str) -> bytes:
        return bytes(self.cliente.get_object(Bucket=self.bucket, Key=chave)["Body"].read())

    def listar(self, prefixo: str) -> list[str]:
        resposta = self.cliente.list_objects_v2(Bucket=self.bucket, Prefix=prefixo)
        return sorted(o["Key"] for o in resposta.get("Contents", []))

    def apagar(self, chave: str) -> None:
        self.cliente.delete_object(Bucket=self.bucket, Key=chave)


def bucket() -> str:
    return os.environ.get(VARIAVEL_DO_BUCKET, "").strip()


def do_ambiente(pasta: Path | None = None) -> Armazenamento:
    """O S3 se `VISOR_BUCKET_IMAGENS` existir; senão, a pasta local."""
    return S3(bucket()) if bucket() else Local(pasta or PASTA_LOCAL)


def ler_imagem(arquivo: str | None, s3_chave: str | None, pasta: Path | None = None) -> bytes:
    """Lê uma imagem pelas colunas da tabela. `pasta` é a raiz de `arquivo` (padrão: assets/novidades/)."""
    if s3_chave:
        return S3(bucket()).ler(Guardada(s3_chave=s3_chave))
    if not arquivo:
        raise FileNotFoundError("a imagem não tem arquivo nem chave do S3")
    return ((pasta or PASTA_LOCAL.parent) / arquivo).read_bytes()


def chave_do_nome(nome: str) -> str | None:
    """A chave do S3 de um nome vindo da URL (`<uuid>.png`); None se o nome não for um uuid."""
    return f"{PREFIXO_DAS_IMAGENS}{nome}" if NOME_DA_IMAGEM.match(nome) else None
