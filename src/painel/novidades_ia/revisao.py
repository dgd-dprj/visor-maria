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


def reabrir(chave: str, por: str) -> None:
    """Uma rejeitada volta a rascunho (e a revisão recomeça)."""
    _mudar(
        chave,
        ("rejeitado",),
        "rascunho",
        "reaberto",
        por,
        ", revisado_em = null, revisado_por = null, checagem = checagem || '{\"revisado_por_pessoa\": false}'::jsonb",
    )


# ── A fila Novidades para revisar ────────────────────────────────────────────────────────────────────────────────

STATUS = ("rascunho", "revisado", "rejeitado", "publicado")


class Linha(NamedTuple):
    chave: str
    titulo: str
    status: str
    tipo: str
    aplicacao: str
    pr_numero: int | None
    pr_url: str | None
    quando: Any  # datetime: a geração (publicado: a publicação)
    verificacoes: tuple[bool, bool, bool, bool]  # prints fictícios, sem dado pessoal, texto, revisado por pessoa


def contagens() -> dict[str, int]:
    """Quantas há em cada status (as abas)."""
    with banco.conectar() as c:
        achadas = dict(c.execute("select status, count(*) from visor.novidades group by status").fetchall())
    return {s: int(achadas.get(s, 0)) for s in STATUS}


def pendentes() -> int:
    """Os rascunhos que esperam uma pessoa (o contador do menu)."""
    return contagens()["rascunho"]


def fila(status: str, mes: str = "", aplicacao: str = "", busca: str = "") -> list[Linha]:
    """As novidades do status, a mais nova primeiro. `mes` é AAAA-MM; `busca` olha título, chave e número do PR."""
    if status not in STATUS:
        return []
    with banco.conectar() as c:
        linhas = c.execute(
            """select chave, titulo, status, tipo, aplicacao, pr_numero, pr_url,
                      case when status = 'publicado' then coalesce(publicado_em, criado_em) else criado_em end as quando, checagem
               from visor.novidades
               where status = %s
                 and (%s = '' or to_char((case when status = 'publicado' then coalesce(publicado_em, criado_em) else criado_em end) at time zone 'America/Sao_Paulo', 'YYYY-MM') = %s)
                 and (%s = '' or aplicacao = %s)
                 and (%s = '' or titulo ilike %s or chave ilike %s or coalesce(pr_numero::text, '') = ltrim(%s, '#'))
               order by quando desc, chave""",
            (status, mes, mes, aplicacao, aplicacao, busca, f"%{busca}%", f"%{busca}%", busca.strip()),
        ).fetchall()
    return [Linha(l[0], l[1], l[2], l[3], l[4], l[5], l[6], l[7], _verificacoes(l[8], l[2])) for l in linhas]  # noqa: E741


def _sim(valor: Any) -> bool:
    return valor is True or valor == "ok"


def _verificacoes(checagem: dict[str, Any], status: str) -> tuple[bool, bool, bool, bool]:
    return (
        _sim(checagem.get("dados_ficticios")),
        _sim(checagem.get("varredura_de_dado_pessoal")),
        _sim(checagem.get("texto")),
        status in ("revisado", "publicado"),
    )
