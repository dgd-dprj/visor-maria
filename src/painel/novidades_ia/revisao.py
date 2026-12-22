"""A revisão humana do rascunho (issue #118): marcar como revisado, publicar e rejeitar, cada ação com o evento no histórico.

Quem agiu entra como resumo (SHA-256) do email, nunca o email. Publicar só funciona depois de revisado: o status
`rascunho` não passa direto a `publicado`.
"""

from __future__ import annotations

import hashlib
import json
import time
from typing import Any, NamedTuple

from painel import novidades
from painel.dados import banco
from painel.novidades_ia import armazenamento, conteudo, esquema, gerador, pacote, varredura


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
    esquecer_a_lista()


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


def mudar_publico(chave: str, publico: str, por: str) -> None:
    """Quem vê a novidade: todos ou apenas a administração. Vale em qualquer estado e não pede nova revisão; fica no histórico."""
    if publico not in novidades.PUBLICOS:
        raise Recusado("público fora de todos ou apenas administração")
    with banco.conectar() as c:
        linha = c.execute("select id, publico from visor.novidades where chave = %s for update", (chave,)).fetchone()
        if linha is None:
            raise Recusado("novidade não encontrada")
        if linha[1] == publico:
            return
        c.execute("update visor.novidades set publico = %s, atualizado_em = now() where id = %s", (publico, linha[0]))
        c.execute(
            "insert into visor.novidade_eventos (novidade_id, evento, por, detalhe) values (%s, 'editado', %s, %s::jsonb)",
            (linha[0], por, json.dumps({"campos": ["publico"], "publico": publico})),
        )
    novidades.esquecer()
    esquecer_a_lista()


# ── Editar o texto e pedir outra ─────────────────────────────────────────────────────────────────────────────────

MAXIMO_DE_OUTRAS = 5  # quantas vezes se pode pedir outra por novidade (cada uma custa uma chamada ao Bedrock)


class Versao(NamedTuple):
    numero: int
    origem: str  # gerada, editada ou regerada
    por: str
    em: Any  # datetime


def versoes(chave: str) -> list[Versao]:
    with banco.conectar() as c:
        linhas = c.execute(
            """select v.numero, v.origem, coalesce(v.por, ''), v.criado_em from visor.novidade_versoes v
               join visor.novidades n on n.id = v.novidade_id where n.chave = %s order by v.numero""",
            (chave,),
        ).fetchall()
    return [Versao(*linha) for linha in linhas]


def texto_atual(chave: str) -> dict[str, Any]:
    """O texto da última versão (o JSON do esquema); vazio se a novidade não tem versões (as antigas do código)."""
    with banco.conectar() as c:
        linha = c.execute(
            """select v.conteudo from visor.novidade_versoes v join visor.novidades n on n.id = v.novidade_id
               where n.chave = %s order by v.numero desc limit 1""",
            (chave,),
        ).fetchone()
    return dict(linha[0]) if linha else {}


def _aplicar(
    chave: str,
    c: dict[str, Any],
    origem: str,
    evento: str,
    por: str,
    detalhe: dict[str, Any],
    gerado: gerador.Rascunho | None = None,
) -> int:
    """Grava o texto como a versão nova: o rascunho volta a precisar de revisão. Devolve o número da versão."""
    with banco.conectar() as conexao:
        linha = conexao.execute("select id, status from visor.novidades where chave = %s for update", (chave,)).fetchone()
        if linha is None:
            raise Recusado("novidade não encontrada")
        if linha[1] not in ("rascunho", "revisado"):
            raise Recusado(f"uma novidade {linha[1]} não se edita")
        id_ = linha[0]
        com_antes = conexao.execute("select 1 from visor.novidade_imagens where novidade_id = %s and papel = 'antes'", (id_,)).fetchone() is not None
        corpo = conteudo.fazer_corpo(c, com_antes)
        try:
            conexao.execute(
                """update visor.novidades set tipo = %s, aplicacao = %s, titulo = %s, resumo = %s, corpo = %s::jsonb, status = 'rascunho',
                       revisado_em = null, revisado_por = null, atualizado_em = now(),
                       checagem = checagem || '{"revisado_por_pessoa": false, "varredura_de_dado_pessoal": "ok", "texto": "ok"}'::jsonb
                   where id = %s""",
                (c["tipo"], c["aplicacao"], c["titulo"], c["resumo"], json.dumps(corpo, ensure_ascii=False), id_),
            )
        except banco.ViolacaoDeUnicidade as erro:
            raise Recusado("já existe rascunho desta aplicação para este PR") from erro
        if gerado is not None:
            conexao.execute(
                """update visor.novidades set modelo = %s, regiao = %s, versao_prompt = %s,
                       tokens_entrada = coalesce(tokens_entrada, 0) + %s, tokens_saida = coalesce(tokens_saida, 0) + %s where id = %s""",
                (gerado.modelo, gerado.regiao, gerado.versao_prompt, gerado.tokens_entrada, gerado.tokens_saida, id_),
            )
        numero = int(conexao.execute("select coalesce(max(numero), 0) + 1 from visor.novidade_versoes where novidade_id = %s", (id_,)).fetchone()[0])  # type: ignore[index]
        conexao.execute(
            """insert into visor.novidade_versoes (novidade_id, numero, origem, conteudo, modelo, versao_prompt, tokens_entrada, tokens_saida, por)
               values (%s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s)""",
            (
                id_, numero, origem, json.dumps(c, ensure_ascii=False),
                gerado.modelo if gerado else None, gerado.versao_prompt if gerado else None,
                gerado.tokens_entrada if gerado else None, gerado.tokens_saida if gerado else None, por,
            ),
        )  # fmt: skip
        conexao.execute(
            "insert into visor.novidade_eventos (novidade_id, evento, por, detalhe) values (%s, %s, %s, %s::jsonb)",
            (id_, evento, por, json.dumps({**detalhe, "versao": numero}, ensure_ascii=False)),
        )
    novidades.esquecer()
    return numero


def editar(chave: str, novo: dict[str, Any], por: str, telas: tuple[str, ...]) -> int:
    """Grava o texto editado como versão nova. Confere o esquema e a varredura, como na geração: com problema, nada muda."""
    c, problemas = esquema.validar(novo, telas)
    if not problemas:
        problemas = varredura.varrer(c, ignorar=("tela",))
    if problemas:
        raise Recusado("; ".join(problemas))
    antigo = texto_atual(chave)
    mudou = sorted(k for k in c if c.get(k) != antigo.get(k))
    if not mudou:
        raise Recusado("nada mudou no texto")
    return _aplicar(chave, c, "editada", "editado", por, {"campos": mudou})


def regerar(chave: str, instrucao: str, por: str, cliente: Any = None, pasta: Any = None) -> int:
    """ "Pedir outra": o Bedrock escreve de novo, com os mesmos prints e o mesmo PR, e a versão anterior fica guardada.

    Vale até MAXIMO_DE_OUTRAS vezes por novidade. O pedido de quem revisa (`instrucao`) passa pela varredura antes de ir ao modelo."""
    instrucao = instrucao.strip()
    if instrucao and (achados := varredura.varrer(instrucao)):
        raise Recusado("o pedido tem " + "; ".join(achados))
    if len(instrucao) > 300:
        raise Recusado("o pedido passa de 300 caracteres")
    with banco.conectar() as c:
        linha = c.execute("select id, status, entrada from visor.novidades where chave = %s", (chave,)).fetchone()
        if linha is None:
            raise Recusado("novidade não encontrada")
        if linha[1] not in ("rascunho", "revisado"):
            raise Recusado(f"uma novidade {linha[1]} não se edita")
        if not linha[2]:
            raise Recusado("esta novidade não guardou o que o modelo recebeu: gere de novo pelo script")
        feitas = c.execute("select count(*) from visor.novidade_eventos where novidade_id = %s and evento = 'pedida_outra'", (linha[0],)).fetchone()[0]  # type: ignore[index]
        imagens = {
            p: (a, s)
            for p, a, s in c.execute(
                "select papel, arquivo, s3_chave from visor.novidade_imagens where novidade_id = %s and papel in ('antes', 'depois')", (linha[0],)
            )
        }
    if feitas >= MAXIMO_DE_OUTRAS:
        raise Recusado(f"já foram {MAXIMO_DE_OUTRAS} pedidos de outra: edite o texto à mão")
    if "depois" not in imagens:
        raise Recusado("a novidade não tem o print do depois")
    entrada = linha[2]
    gerado = gerador.gerar(
        entrada["titulo_do_pr"], entrada["descricao_do_pr"], entrada["trecho"], tuple(entrada["telas"]),
        armazenamento.ler_imagem(*imagens["antes"], pasta=pasta) if "antes" in imagens else None, armazenamento.ler_imagem(*imagens["depois"], pasta=pasta),
        cliente=cliente, instrucao=instrucao, anterior=texto_atual(chave) or None,
    )  # fmt: skip
    if gerado.problemas:
        raise Recusado("o modelo não acertou o texto: " + "; ".join(gerado.problemas))
    return _aplicar(chave, gerado.conteudo, "regerada", "pedida_outra", por, {"pedido": instrucao, "modelo": gerado.modelo}, gerado)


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
    origem: str = "ia"  # ia ou manual


def contagens() -> dict[str, int]:
    """Quantas há em cada status (as abas). Antes, importa os pacotes que a CI deixou no S3 (pacote.py), se houver."""
    pacote.importar_se_preciso()
    with banco.conectar() as c:
        achadas = dict(c.execute("select status, count(*) from visor.novidades group by status").fetchall())
    return {s: int(achadas.get(s, 0)) for s in STATUS}


def pendentes() -> int:
    """O que espera uma pessoa: rascunhos a revisar e revisadas a publicar (o contador do menu)."""
    c = contagens()
    return c["rascunho"] + c["revisado"]


VALIDADE_DA_LISTA_EM_SEGUNDOS = 20.0
_lista: tuple[float, tuple[novidades.Novidade, ...]] | None = None


def para_revisar() -> tuple[novidades.Novidade, ...]:
    """Os rascunhos a revisar e as revisadas a publicar, a mais nova primeiro (entram, com a tag, na lista de novidades da administração).

    Com cache curto: o sino pergunta a cada minuto, em cada aba aberta. Importa antes os pacotes da CI (pacote.py), para o aviso
    chegar sem ninguém abrir a fila. Levanta `BancoIndisponivel` se o banco não responde."""
    global _lista
    agora = time.monotonic()
    if _lista and agora - _lista[0] < VALIDADE_DA_LISTA_EM_SEGUNDOS:
        return _lista[1]
    pacote.importar_se_preciso()
    achadas = novidades.ler_para_revisar()
    _lista = (agora, achadas)
    return achadas


def esquecer_a_lista() -> None:
    """Quem muda um estado chama isto, para o sino refletir na hora (os testes também)."""
    global _lista
    _lista = None


def fila(status: str, mes: str = "", aplicacao: str = "", busca: str = "") -> list[Linha]:
    """As novidades do status, a mais nova primeiro. `mes` é AAAA-MM; `busca` olha título, chave e número do PR."""
    if status not in STATUS:
        return []
    with banco.conectar() as c:
        linhas = c.execute(
            """select chave, titulo, status, tipo, aplicacao, pr_numero, pr_url,
                      case when status = 'publicado' then coalesce(publicado_em, criado_em) else criado_em end as quando, checagem, origem
               from visor.novidades
               where status = %s
                 and (%s = '' or to_char((case when status = 'publicado' then coalesce(publicado_em, criado_em) else criado_em end) at time zone 'America/Sao_Paulo', 'YYYY-MM') = %s)
                 and (%s = '' or aplicacao = %s)
                 and (%s = '' or titulo ilike %s or chave ilike %s or coalesce(pr_numero::text, '') = ltrim(%s, '#'))
               order by quando desc, chave""",
            (status, mes, mes, aplicacao, aplicacao, busca, f"%{busca}%", f"%{busca}%", busca.strip()),
        ).fetchall()
    return [Linha(l[0], l[1], l[2], l[3], l[4], l[5], l[6], l[7], _verificacoes(l[8], l[2]), l[9]) for l in linhas]  # noqa: E741


def _sim(valor: Any) -> bool:
    return valor is True or valor == "ok"


def _verificacoes(checagem: dict[str, Any], status: str) -> tuple[bool, bool, bool, bool]:
    return (
        _sim(checagem.get("dados_ficticios")),
        _sim(checagem.get("varredura_de_dado_pessoal")),
        _sim(checagem.get("texto")),
        status in ("revisado", "publicado"),
    )
