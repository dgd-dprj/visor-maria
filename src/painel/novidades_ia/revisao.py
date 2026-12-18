"""A revisão humana do rascunho (issue #118): marcar como revisado, publicar e rejeitar, cada ação com o evento no histórico.

Quem agiu entra como resumo (SHA-256) do email, nunca o email. Publicar só funciona depois de revisado: o status
`rascunho` não passa direto a `publicado`.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, NamedTuple

from painel import novidades
from painel.dados import banco


class Evento(NamedTuple):
    evento: str
    por: str
    em: Any  # datetime
    detalhe: dict[str, Any]


class Recusado(ValueError):
    """A mudança de status não é permitida a partir do estado de agora."""


def quem_agiu(pessoa: str) -> str:
    return "local" if pessoa in ("", "local") else hashlib.sha256(pessoa.encode()).hexdigest()[:16]


def eventos(chave: str) -> list[Evento]:
    with banco.conectar() as c:
        linhas = c.execute(
            """select e.evento, coalesce(e.por, ''), e.em, e.detalhe from visor.novidade_eventos e
               join visor.novidades n on n.id = e.novidade_id where n.chave = %s order by e.em, e.id""",
            (chave,),
        ).fetchall()
    return [Evento(*linha) for linha in linhas]


def _mudar(chave: str, de: tuple[str, ...], para: str, evento: str, por: str, sql_extra: str = "") -> None:
    with banco.conectar() as c:
        linha = c.execute("select id, status from visor.novidades where chave = %s for update", (chave,)).fetchone()
        if linha is None:
            raise Recusado("novidade não encontrada")
        if linha[1] not in de:
            raise Recusado(f"de {linha[1]} não vai a {para}")
        c.execute(f"update visor.novidades set status = %s, atualizado_em = now(){sql_extra} where id = %s", (para, linha[0]))  # noqa: S608
        c.execute(
            "insert into visor.novidade_eventos (novidade_id, evento, por, detalhe) values (%s, %s, %s, %s::jsonb)",
            (linha[0], evento, por, json.dumps({"de": linha[1]})),
        )
    novidades.esquecer()


def marcar_revisado(chave: str, por: str) -> None:
    _mudar(
        chave, ("rascunho",), "revisado", "revisado", por,
        ", revisado_em = now(), revisado_por = '" + por.replace("'", "") + "', checagem = checagem || '{\"revisado_por_pessoa\": true}'::jsonb",
    )  # fmt: skip


def publicar(chave: str, por: str) -> None:
    _mudar(chave, ("revisado",), "publicado", "publicado", por, ", publicado_em = now()")


def rejeitar(chave: str, por: str) -> None:
    _mudar(chave, ("rascunho", "revisado"), "rejeitado", "rejeitado", por)
