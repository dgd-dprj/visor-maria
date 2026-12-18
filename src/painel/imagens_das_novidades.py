"""Serve as imagens das novidades que estão no S3 privado (issue #118): `/imagens-das-novidades/<uuid>.png`.

O bucket não é público: o Visor lê a imagem com o papel da instância e a entrega a quem passou pelo login (o `before_request` do login
cobre esta rota como cobre as telas). Só entrega o que o banco conhece: o nome tem de ser um uuid e estar em `novidade_imagens`.
"""

from __future__ import annotations

from typing import Any

from flask import Flask, Response, abort

from painel.dados import banco
from painel.novidades_ia import armazenamento


def _conhecida(chave: str) -> bool:
    try:
        with banco.conectar() as c:
            return c.execute("select 1 from visor.novidade_imagens where s3_chave = %s", (chave,)).fetchone() is not None
    except banco.BancoIndisponivel:
        return False


def instalar(servidor: Flask, guarda: Any | None = None) -> None:
    """Liga a rota. `guarda` troca o S3 (os testes passam um falso)."""

    @servidor.route("/imagens-das-novidades/<nome>")
    def imagem_da_novidade(nome: str) -> Response:
        chave = armazenamento.chave_do_nome(nome)
        if chave is None or not _conhecida(chave):
            abort(404)
        try:
            dados = (guarda or armazenamento.S3(armazenamento.bucket())).ler(armazenamento.Guardada(s3_chave=chave))
        except Exception:  # sem bucket, sem permissão ou sem o objeto: a imagem some, a página segue
            abort(404)
        resposta = Response(dados, mimetype="image/png")
        resposta.headers["Cache-Control"] = "private, max-age=3600"
        resposta.headers["X-Content-Type-Options"] = "nosniff"
        return resposta
