"""Grava o rascunho no banco do Visor (issue #118): a novidade, as imagens e o evento "gerado".

A IA decide se a novidade é "Apenas administração" (`apenas_administracao`); na dúvida nasce para todos. Quem revisa ajusta na revisão.

Um PR gera no máximo um rascunho (`unique (aplicacao, pr_numero)`): rodar de novo para o mesmo PR não duplica.
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any

from painel.dados import banco
from painel.novidades_ia import armazenamento, conteudo
from painel.novidades_ia.gerador import Rascunho

PASTA_DAS_IMAGENS = armazenamento.PASTA_LOCAL


def fazer_chave(titulo: str) -> str:
    base = unicodedata.normalize("NFKD", titulo).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", base).strip("-")[:60].strip("-") or "novidade"


def gravar(
    rascunho: Rascunho,
    *,
    pr_numero: int,
    pr_url: str,
    commit_sha: str,
    antes: bytes | None,
    depois: bytes,
    issue_numero: int | None = None,
    entrada: dict[str, Any] | None = None,
    pasta: Path | None = None,
    guarda: armazenamento.Armazenamento | None = None,
) -> tuple[str, bool]:
    """Guarda as imagens (no S3 se VISOR_BUCKET_IMAGENS existir; senão, na pasta) e grava o rascunho.

    Devolve o id da novidade e se foi criada agora (False: este PR já tinha rascunho)."""
    guarda = guarda or armazenamento.do_ambiente(pasta)
    return gravar_guardadas(
        rascunho, pr_numero=pr_numero, pr_url=pr_url, commit_sha=commit_sha, issue_numero=issue_numero, entrada=entrada,
        antes=guarda.guardar(antes) if antes else None, depois=guarda.guardar(depois),
    )  # fmt: skip


def gravar_guardadas(
    rascunho: Rascunho,
    *,
    pr_numero: int,
    pr_url: str,
    commit_sha: str,
    antes: armazenamento.Guardada | None,
    depois: armazenamento.Guardada,
    issue_numero: int | None = None,
    entrada: dict[str, Any] | None = None,
) -> tuple[str, bool]:
    """O mesmo, com as imagens já guardadas (o importador dos pacotes da CI chega aqui)."""
    if rascunho.problemas:
        raise ValueError("rascunho com problemas não é gravado: " + "; ".join(rascunho.problemas))
    c = rascunho.conteudo
    chave = fazer_chave(c["titulo"])
    corpo = conteudo.fazer_corpo(c, antes is not None)
    checagem = {
        "dados_ficticios": True,
        "varredura_de_dado_pessoal": "ok",
        "texto": "ok",
        "revisado_por_pessoa": False,
        "tentativas_do_modelo": rascunho.tentativas,
    }
    with banco.conectar() as conexao:
        ja = conexao.execute("select id::text from visor.novidades where aplicacao = %s and pr_numero = %s", (c["aplicacao"], pr_numero)).fetchone()
        if ja:
            return str(ja[0]), False
        existe = conexao.execute("select 1 from visor.novidades where chave = %s", (chave,)).fetchone()
        if existe:
            chave = f"{chave[:50]}-pr{pr_numero}"
        linha = conexao.execute(
            """insert into visor.novidades (chave, tipo, aplicacao, titulo, resumo, corpo, status, pr_numero, pr_url, issue_numero, commit_sha,
                   modelo, regiao, versao_prompt, tokens_entrada, tokens_saida, checagem, entrada, publico)
               values (%s, %s, %s, %s, %s, %s::jsonb, 'rascunho', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s) returning id::text""",
            (
                chave,
                c["tipo"],
                c["aplicacao"],
                c["titulo"],
                c["resumo"],
                json.dumps(corpo, ensure_ascii=False),
                pr_numero,
                pr_url,
                issue_numero,
                commit_sha,
                rascunho.modelo,
                rascunho.regiao,
                rascunho.versao_prompt,
                rascunho.tokens_entrada,
                rascunho.tokens_saida,
                json.dumps(checagem),
                json.dumps(entrada, ensure_ascii=False) if entrada else None,
                "administracao" if c.get("apenas_administracao") is True else "todos",
            ),
        ).fetchone()
        assert linha
        id_ = str(linha[0])
        imagens = [("depois", depois, "Como a tela ficou")]
        if antes:
            imagens.insert(0, ("antes", antes, "Como a tela era antes"))
        for papel, onde, alt in imagens:
            conexao.execute(
                "insert into visor.novidade_imagens (novidade_id, papel, ordem, arquivo, s3_chave, alt, largura, altura) values (%s, %s, 0, %s, %s, %s, 1400, 900)",
                (id_, papel, onde.arquivo, onde.s3_chave, alt),
            )
        conexao.execute(
            "insert into visor.novidade_versoes (novidade_id, numero, origem, conteudo, modelo, versao_prompt, tokens_entrada, tokens_saida, por) values (%s, 1, 'gerada', %s::jsonb, %s, %s, %s, %s, 'sistema')",
            (id_, json.dumps(c, ensure_ascii=False), rascunho.modelo, rascunho.versao_prompt, rascunho.tokens_entrada, rascunho.tokens_saida),
        )
        conexao.execute(
            "insert into visor.novidade_eventos (novidade_id, evento, por, detalhe) values (%s, 'gerado', 'sistema', %s::jsonb)",
            (
                id_,
                json.dumps(
                    {
                        "modelo": rascunho.modelo,
                        "regiao": rascunho.regiao,
                        "versao_prompt": rascunho.versao_prompt,
                        "tokens": [rascunho.tokens_entrada, rascunho.tokens_saida],
                    }
                ),
            ),
        )
    return id_, True
