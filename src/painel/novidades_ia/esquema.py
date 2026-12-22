"""O que o modelo devolve: o rascunho de uma novidade (issue #118), em JSON com esquema fixo."""

from __future__ import annotations

import json
from typing import Any

from painel.novidades import TIPOS

VERSAO_DO_ESQUEMA = 1
APLICACOES = ("Visor", "Maria", "Todas as aplicações")
MAXIMO_DE_PASSOS, MINIMO_DE_PASSOS = 5, 2

ESQUEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "tipo",
        "aplicacao",
        "selo",
        "titulo",
        "titulo_chamativo",
        "subtitulo",
        "resumo",
        "onde_fica",
        "passos",
        "legenda_antes_depois",
        "rotulo_do_botao",
        "tela",
        "apenas_administracao",
    ],
    "properties": {
        "tipo": {"type": "string", "enum": list(TIPOS)},
        "aplicacao": {"type": "string", "enum": list(APLICACOES)},
        "selo": {"type": "string", "description": "2 a 3 palavras em maiúsculas, ex.: TELA NOVA"},
        "titulo": {"type": "string", "description": "O título curto da lista, até 60 caracteres"},
        "titulo_chamativo": {"type": "string", "description": "A manchete do anúncio, até 70 caracteres"},
        "subtitulo": {"type": "string", "description": "Uma frase que faz a pessoa querer abrir"},
        "resumo": {"type": "string", "description": "Uma frase: o que mudou e para que serve"},
        "onde_fica": {"type": "string", "description": "Como chegar, ex.: No menu, Gestão, Custos."},
        "passos": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["titulo", "descricao"],
                "properties": {"titulo": {"type": "string"}, "descricao": {"type": "string"}},
            },
        },
        "legenda_antes_depois": {"type": "string", "description": "O que a pessoa vê de diferente entre o antes e o depois; vazio se não há antes"},
        "rotulo_do_botao": {"type": "string", "description": "O texto do botão, ex.: Experimente agora"},
        "tela": {"type": "string", "description": "O endereço da tela que o botão abre, um dos informados"},
        "apenas_administracao": {
            "type": "boolean",
            "description": "true só se a novidade for de uso interno da administração (tela de administração, custos, revisão, permissões); na dúvida, false",
        },
    },
}


def validar(saida: Any, telas: tuple[str, ...]) -> tuple[dict[str, Any], list[str]]:
    """O rascunho lido e os problemas dele (vazia: serve)."""
    if isinstance(saida, str):
        try:
            saida = json.loads(saida)
        except json.JSONDecodeError as erro:
            return {}, [f"não é JSON: {erro}"]
    if not isinstance(saida, dict):
        return {}, ["a resposta não é um objeto"]
    problemas = [f"falta {c}" for c in ESQUEMA["required"] if not saida.get(c) and c not in ("legenda_antes_depois", "apenas_administracao")]
    if saida.get("tipo") not in TIPOS:
        problemas.append("tipo fora de tela, botao ou mudanca")
    if saida.get("aplicacao") not in APLICACOES:
        problemas.append("aplicacao fora da lista")
    if saida.get("tela") not in telas:
        problemas.append(f"tela deve ser uma de {', '.join(telas)}")
    if "apenas_administracao" in saida and not isinstance(saida["apenas_administracao"], bool):
        problemas.append("apenas_administracao deve ser verdadeiro ou falso")
    passos = saida.get("passos")
    if not isinstance(passos, list) or not MINIMO_DE_PASSOS <= len(passos) <= MAXIMO_DE_PASSOS:
        problemas.append(f"passos: de {MINIMO_DE_PASSOS} a {MAXIMO_DE_PASSOS}")
    elif any(not isinstance(p, dict) or not p.get("titulo") or not p.get("descricao") for p in passos):
        problemas.append("cada passo precisa de titulo e descricao")
    for campo, limite in (("titulo", 60), ("titulo_chamativo", 70), ("resumo", 200)):
        if isinstance(saida.get(campo), str) and len(saida[campo]) > limite:
            problemas.append(f"{campo} passa de {limite} caracteres")
    return saida, problemas
