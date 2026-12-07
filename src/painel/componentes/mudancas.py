"""O que mudou nas aplicações, das duas fontes: os pedidos que entraram na main (GitHub) e as mudanças de
permissão, segredo, parâmetro e login na conta (CloudTrail, nunca o valor), com as renovações das rotinas, que o
CloudTrail mostra feitas pelo papel do GitHub Actions. Usado por Acessos e mudanças (as 8 mais recentes) e por
Todas as mudanças (o mês inteiro), 07/12."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, NamedTuple

from dash import html

from painel.componentes.formato import sem_hifen
from painel.dados import fontes
from painel.dados.modelo import Estado, Leitura, MudancaNaAplicacao, MudancaNaConta

# O prefixo dos títulos dos pedidos: ":rocket: release:", ":sparkles: feat:", "fix:".
PREFIXO_DO_TITULO = re.compile(r"^((:[a-z_]+:\s*)+)?([a-z]+(\([^)]*\))?!?:\s*)?", re.IGNORECASE)

GITMOJI = re.compile(r"^(:[a-z_]+:\s*)+")
# O tipo do commit no começo do título ("release:", "feat(api):", "fix:").
TIPO = re.compile(r"^[a-z]+(\([^)]*\))?!?:\s*", re.IGNORECASE)
# A promoção de um ramo para outro, como o Ícaro escreve: o que entrou vem entre parênteses ou depois de ":".
PROMOCAO = re.compile(
    r"^(?:promove|promover|promoção)\b.*?\bpara\s+(?:a\s+)?(?:staging|main|produção)\s*(?:\((?P<entre>.*)\)|:\s*(?P<depois>.*))?$",
    re.IGNORECASE,
)
NUMERO_DE_ISSUE = re.compile(r"\s*\(#\d+\)")
PROMOCAO_SEM_DESCRICAO = "Promoção da staging para a produção"


def titulo_curto(titulo: str) -> str:
    """O título como se lê, como no desenho (PublicacoesHistorico.dc.html): sem o emoji, sem o tipo do commit,
    sem "Promove staging para main" (fica o que entrou), sem os números de issue e sem hífen (regra de texto)."""
    texto = TIPO.sub("", GITMOJI.sub("", titulo).strip()).strip()
    promocao = PROMOCAO.match(texto)
    if promocao:
        texto = (promocao.group("entre") or promocao.group("depois") or "").strip() or PROMOCAO_SEM_DESCRICAO
    texto = NUMERO_DE_ISSUE.sub("", texto).strip()
    texto = texto[:1].upper() + texto[1:]
    # "e-mail" vira "email" (a forma do Visor), e não "e mail".
    return sem_hifen(re.sub(r"\b([eE])-mail", r"\1mail", texto)).strip()


class Mudanca(NamedTuple):
    quando: datetime
    app: str
    texto: list[Any]
    quem: str
    onde: str


def aplicacao_de(texto: str) -> str:
    baixo = texto.lower()
    if "visor" in baixo:
        return "Visor"
    if "maria" in baixo:
        return "Maria"
    if "coilab" in baixo:
        return "CoiLab"
    return "Conta"


def titulo_do_pedido(titulo: str) -> str:
    """Sem o código de emoji e o tipo do começo (":rocket: release:"), e sem hífen."""
    limpo = sem_hifen(PREFIXO_DO_TITULO.sub("", titulo, count=1)).strip()
    return (limpo[:1].upper() + limpo[1:]) if limpo else sem_hifen(titulo)


def _codigo(nome: str) -> html.Code:
    return html.Code(nome)


def texto_da_conta(m: MudancaNaConta) -> list[Any]:
    """A mudança da conta em palavras, com os nomes técnicos em código. Nunca o valor."""
    r, d = _codigo(m.recurso), _codigo(m.detalhe) if m.detalhe else None
    com = [" ", d] if d is not None else []
    textos: dict[str, list[Any]] = {
        "CreateRole": ["Papel ", r, " criado"],
        "DeleteRole": ["Papel ", r, " apagado"],
        "PutRolePolicy": ["Permissão", *com, " gravada no papel ", r],
        "DeleteRolePolicy": ["Permissão", *com, " tirada do papel ", r],
        "AttachRolePolicy": ["Política", *com, " ligada ao papel ", r],
        "DetachRolePolicy": ["Política", *com, " desligada do papel ", r],
        "PutUserPolicy": ["Permissão", *com, f" dada a {m.recurso}"],
        "AttachUserPolicy": ["Política", *com, f" ligada a {m.recurso}"],
        "DetachUserPolicy": ["Política", *com, f" tirada de {m.recurso}"],
        "CreatePolicyVersion": ["Política ", r, " mudou"],
        "CreateUserPoolClient": ["Cliente do login ", r, " criado"],
        "UpdateUserPoolClient": ["Cliente do login ", r, " mudou"],
        "CreateSecret": ["Segredo ", r, " criado"],
        "PutSecretValue": ["Credencial renovada pela rotina, no segredo ", r] if m.rotina else ["Segredo ", r, " gravado"],
        "UpdateSecret": ["Segredo ", r, " mudou"],
        "PutParameter": ["Parâmetro ", r, " gravado"],
        "DeleteParameter": ["Parâmetro ", r, " apagado"],
    }
    return textos.get(m.evento, [m.evento, " em ", r])


def _ok[T](leitura: Leitura[T] | None) -> T | None:
    return leitura.valor if leitura is not None and leitura.estado is Estado.OK else None


def mudancas_de(pedidos: Leitura[list[MudancaNaAplicacao]] | None, conta: Leitura[list[MudancaNaConta]] | None) -> list[Mudanca]:
    """As do mês, das duas fontes, da mais nova para a mais velha."""
    linhas = [
        Mudanca(p.quando, p.aplicacao, [f"{titulo_curto(p.titulo)} (#{p.numero})"], fontes.NOMES_NO_GITHUB.get(p.quem, p.quem), "GitHub")
        for p in _ok(pedidos) or []
    ]
    linhas += [
        Mudanca(m.quando, aplicacao_de(f"{m.recurso} {m.detalhe}"), texto_da_conta(m), m.quem, "GitHub Actions" if m.rotina else "CloudTrail")
        for m in _ok(conta) or []
    ]
    return sorted(linhas, key=lambda m: m.quando, reverse=True)
