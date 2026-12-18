"""As checagens do texto gerado, antes de gravar (issue #118): dado pessoal, segredo e as regras de texto do Visor.

Devolve a lista de problemas; vazia, o texto pode ser gravado. Não corrige nada: quem gerou tenta de novo com o aviso.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any

HIFENS = "-‐‑‒–—−"

# (nome do problema, padrão). O texto de uma novidade fala de telas e botões: nada disto deveria aparecer nele.
PADROES = (
    ("email", re.compile(r"[\w.+%]+@[\w-]+\.[\w.-]+")),
    ("cpf", re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")),
    ("cnpj", re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b")),
    ("telefone", re.compile(r"(?<!\d)(?:\+?55\s?)?\(?\d{2}\)?\s?9?\d{4}[\s.-]?\d{4}(?!\d)")),
    ("ip", re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")),
    ("conta_aws", re.compile(r"\b\d{12}\b")),
    ("arn", re.compile(r"arn:aws[\w-]*:")),
    ("chave_de_acesso", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|\bsk-[A-Za-z0-9]{16,}|\bgh[pousr]_[A-Za-z0-9]{20,}")),
    ("sequencia_longa", re.compile(r"\b[0-9a-fA-F]{32,}\b")),
)


def _textos(valor: Any) -> Iterable[tuple[str, str]]:
    """Todos os textos do conteúdo, com o caminho de cada um."""
    if isinstance(valor, str):
        yield "", valor
    elif isinstance(valor, Mapping):
        for chave, filho in valor.items():
            for caminho, texto in _textos(filho):
                yield (f"{chave}.{caminho}" if caminho else str(chave)), texto
    elif isinstance(valor, (list, tuple)):
        for i, filho in enumerate(valor):
            for caminho, texto in _textos(filho):
                yield (f"{i}.{caminho}" if caminho else str(i)), texto


def varrer(conteudo: Any, ignorar: Iterable[str] = ()) -> list[str]:
    """Os problemas do conteúdo (texto, lista ou dicionário). `ignorar`: caminhos que não são texto de tela (ex.: o endereço do botão)."""
    pular = tuple(ignorar)
    problemas: list[str] = []
    for caminho, texto in _textos(conteudo):
        if any(caminho == p or caminho.startswith(f"{p}.") for p in pular):
            continue
        for nome, padrao in PADROES:
            if padrao.search(texto):
                problemas.append(f"{caminho}: parece {nome}")
        if any(h in texto for h in HIFENS):
            problemas.append(f"{caminho}: tem hífen ou travessão (escreva sem; 'email', não 'e-mail')")
    return problemas
