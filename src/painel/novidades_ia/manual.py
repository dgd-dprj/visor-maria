"""Criar uma novidade à mão (issue #123): entra no mesmo fluxo da IA (rascunho, revisado, publicado), com origem `manual`.

O texto passa pelo mesmo esquema e pela mesma varredura de dado pessoal do texto gerado, no servidor. Texto recusado não é salvo.
Os prints vão para o armazenamento das novidades (S3 em produção, pasta local em teste) com nome uuid.
"""

from __future__ import annotations

import json
from typing import Any, NamedTuple

from painel import novidades
from painel.dados import banco
from painel.novidades import PUBLICOS
from painel.novidades_ia import armazenamento, conteudo, esquema, gravar, revisao, varredura

ASSINATURA_PNG = b"\x89PNG\r\n\x1a\n"
MAXIMO_DA_IMAGEM = 5 * 1024 * 1024
SELOS = {"tela": "TELA NOVA", "botao": "BOTÃO NOVO", "mudanca": "MUDANÇA"}


class Recusada(ValueError):
    """A novidade não foi salva: a mensagem diz o motivo."""


class Print(NamedTuple):
    papel: str  # antes ou depois
    dados: bytes


def montar_texto(campos: dict[str, Any]) -> dict[str, Any]:
    """O texto no esquema do Visor, a partir dos campos do formulário (o selo, a manchete e o subtítulo saem deles)."""
    titulo = str(campos.get("titulo") or "").strip()
    resumo = str(campos.get("resumo") or "").strip()
    return {
        "tipo": campos.get("tipo"),
        "aplicacao": campos.get("aplicacao"),
        "selo": SELOS.get(str(campos.get("tipo")), "NOVIDADE"),
        "titulo": titulo,
        "titulo_chamativo": titulo,
        "subtitulo": resumo,
        "resumo": resumo,
        "onde_fica": str(campos.get("onde_fica") or "").strip(),
        "passos": conteudo.passos_do_texto(str(campos.get("passos") or "")),
        "legenda_antes_depois": str(campos.get("legenda") or "").strip(),
        "rotulo_do_botao": str(campos.get("rotulo_do_botao") or "").strip() or "Experimente agora",
        "tela": campos.get("tela"),
    }


def conferir_print(dados: bytes) -> None:
    if not dados.startswith(ASSINATURA_PNG):
        raise Recusada("o print precisa ser um arquivo PNG")
    if len(dados) > MAXIMO_DA_IMAGEM:
        raise Recusada("o print passa de 5 MB")


def conferir(campos: dict[str, Any], telas: tuple[str, ...]) -> dict[str, Any]:
    """O texto pronto para gravar, ou `Recusada` com todos os motivos."""
    texto, problemas = esquema.validar(montar_texto(campos), telas)
    if campos.get("publico", "todos") not in PUBLICOS:
        problemas.append("público fora de todos ou apenas administração")
    if not problemas:
        problemas = varredura.varrer(texto, ignorar=("tela",))
    if problemas:
        raise Recusada("; ".join(problemas))
    return texto


def criar(
    campos: dict[str, Any],
    por: str,
    telas: tuple[str, ...],
    prints: tuple[Print, ...] = (),
    guarda: armazenamento.Armazenamento | None = None,
) -> str:
    """Grava a novidade como rascunho manual (versão 1, evento `criado_manualmente`) e devolve a chave."""
    texto = conferir(campos, telas)
    papeis = [p.papel for p in prints]
    if any(p not in ("antes", "depois") for p in papeis) or len(set(papeis)) != len(papeis):
        raise Recusada("os prints são o antes e o depois, um de cada")
    if "antes" in papeis and "depois" not in papeis:
        raise Recusada("com o print do antes, falta o do depois")
    for p in prints:
        conferir_print(p.dados)
    guarda = guarda or armazenamento.do_ambiente()
    guardadas = [(p.papel, guarda.guardar(p.dados)) for p in prints]
    corpo = conteudo.fazer_corpo(texto, "antes" in papeis)
    checagem = {"dados_ficticios": bool(prints), "varredura_de_dado_pessoal": "ok", "texto": "ok", "revisado_por_pessoa": False, "origem": "manual"}
    with banco.conectar() as c:
        chave = gravar.fazer_chave(texto["titulo"])
        if c.execute("select 1 from visor.novidades where chave = %s", (chave,)).fetchone():
            chave = f"{chave[:48]}-{c.execute('select substr(gen_random_uuid()::text, 1, 8)').fetchone()[0]}"  # type: ignore[index]
        linha = c.execute(
            """insert into visor.novidades (chave, tipo, aplicacao, titulo, resumo, corpo, status, origem, checagem, publico)
               values (%s, %s, %s, %s, %s, %s::jsonb, 'rascunho', 'manual', %s::jsonb, %s) returning id""",
            (
                chave,
                texto["tipo"],
                texto["aplicacao"],
                texto["titulo"],
                texto["resumo"],
                json.dumps(corpo, ensure_ascii=False),
                json.dumps(checagem),
                campos.get("publico", "todos"),
            ),
        ).fetchone()
        assert linha
        for papel, onde in guardadas:
            c.execute(
                "insert into visor.novidade_imagens (novidade_id, papel, ordem, arquivo, s3_chave, alt, largura, altura) values (%s, %s, 0, %s, %s, %s, 1400, 900)",
                (linha[0], papel, onde.arquivo, onde.s3_chave, "Como a tela era antes" if papel == "antes" else "Como a tela ficou"),
            )
        c.execute(
            "insert into visor.novidade_versoes (novidade_id, numero, origem, conteudo, por) values (%s, 1, 'manual', %s::jsonb, %s)",
            (linha[0], json.dumps(texto, ensure_ascii=False), por),
        )
        c.execute(
            "insert into visor.novidade_eventos (novidade_id, evento, por, detalhe) values (%s, 'criado_manualmente', %s, '{}'::jsonb)",
            (linha[0], por),
        )
    novidades.esquecer()
    revisao.esquecer_a_lista()
    return chave
