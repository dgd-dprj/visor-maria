"""Escreve o rascunho da novidade no Bedrock (issue #118).

- Região `sa-east-1`, como o resto do Visor; chamada pelo projeto com retenção zero (o Bedrock não guarda entrada nem saída).
- Modelo: o perfil de inferência global do Claude Sonnet 5.5 (aceito pelo Icaro em 18/12: a entrada não tem dado pessoal).
  `NOVIDADE_IA_MODELO` troca.
- Entrada: título e descrição do PR, o trecho do diff das telas e os prints antes e depois, tirados com dados fictícios.
- Saída: JSON no esquema de `esquema.py`, checado por `esquema.validar` e `varredura.varrer`; com problema, o modelo tenta de novo
  (até 3 vezes) vendo o que falhou.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, NamedTuple

from painel.dados.classificador import projeto_do_bedrock
from painel.novidades_ia import esquema, varredura

registro = logging.getLogger(__name__)

REGIAO = "sa-east-1"
MODELO = "global.anthropic.claude-sonnet-5-5"
VERSAO_PROMPT = "v2"
TENTATIVAS = 3

PROMPT = """Você escreve o anúncio de uma novidade do Visor Maria, o painel da equipe da Defensoria Pública que acompanha a Maria, \
a assistente de atendimento. Quem lê é a equipe (defensoras, defensores e quem cuida do sistema), não programadores.

Escreva em português do Brasil, com tom de anúncio de produto: direto, animado sem exagero, falando do que a pessoa ganha \
(economiza tempo, vê mais rápido, erra menos), nunca de código, PR, branch, banco ou arquivo.

Regras:
- Use só o que está no PR, no trecho do código e nos prints. Não invente botão, atalho ou tela que não apareça neles.
- Nunca use hífen nem travessão (escreva "email", "pré" vira "pre" só se for inevitável; prefira reescrever a frase).
- Nenhum dado pessoal, nome de pessoa, email, telefone, CPF, número de processo, endereço de máquina ou chave. Os prints usam dados
  inventados: não copie nenhum número ou nome deles.
- O título da lista tem até 60 caracteres; a manchete, até 70; o resumo é uma frase.
- Os passos (de 2 a 5) começam com verbo no imperativo e dizem o que clicar e o que a pessoa vai ver.
- "tela" é o endereço da tela que o botão abre, um dos informados.
- Sem print do "antes" (tela nova), deixe a legenda_antes_depois vazia.
- "apenas_administracao" é true só quando a novidade serve a quem administra o sistema (telas de administração, custos, fila de revisão,
  permissões, ajustes internos). Se a equipe toda usa ou percebe a mudança, ou se há dúvida, é false.
"""


class Rascunho(NamedTuple):
    conteudo: dict[str, Any]
    modelo: str
    regiao: str
    versao_prompt: str
    tokens_entrada: int
    tokens_saida: int
    tentativas: int
    problemas: list[str]  # vazia: serve


def modelo_usado() -> str:
    return os.environ.get("NOVIDADE_IA_MODELO", MODELO).strip() or MODELO


def _pedido(
    titulo_do_pr: str,
    descricao_do_pr: str,
    trecho: str,
    telas: tuple[str, ...],
    antes: bytes | None,
    depois: bytes,
    instrucao: str = "",
    anterior: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    texto = (
        f"PR (título): {titulo_do_pr}\n\nPR (descrição):\n{descricao_do_pr[:3000]}\n\n"
        f"Telas que o botão pode abrir: {', '.join(telas)}\n\nTrecho do código das telas que mudaram:\n{trecho[:6000]}\n"
    )
    if anterior:
        texto += (
            "\nJá existe uma versão do texto, que a pessoa que revisa quer trocar. Escreva OUTRA, diferente na manchete, no subtítulo e nos passos, "
            "sem repetir as mesmas frases:\n" + json.dumps(anterior, ensure_ascii=False)[:3000] + "\n"
        )
    if instrucao:
        texto += f"\nPedido de quem revisa (siga, sem sair das regras): {instrucao}\n"
    blocos: list[dict[str, Any]] = [{"text": texto}]
    if antes:
        blocos += [{"text": "Print do ANTES:"}, {"image": {"format": "png", "source": {"bytes": antes}}}]
    blocos += [{"text": "Print do DEPOIS:"}, {"image": {"format": "png", "source": {"bytes": depois}}}]
    return blocos


def _chamar(cliente: Any, mensagens: list[dict[str, Any]]) -> tuple[str, int, int]:
    projeto = projeto_do_bedrock()
    resposta: dict[str, Any] = cliente.converse(
        modelId=modelo_usado(),
        system=[{"text": PROMPT}],
        messages=mensagens,
        inferenceConfig={"maxTokens": 1500},
        outputConfig={"textFormat": {"type": "json_schema", "structure": {"jsonSchema": {"name": "novidade", "schema": json.dumps(esquema.ESQUEMA)}}}},
        **({"projectIdentifier": projeto} if projeto else {}),
    )
    saida = "".join(b.get("text", "") for b in resposta["output"]["message"]["content"])
    uso = resposta.get("usage", {})
    return saida, int(uso.get("inputTokens") or 0), int(uso.get("outputTokens") or 0)


def gerar(
    titulo_do_pr: str,
    descricao_do_pr: str,
    trecho: str,
    telas: tuple[str, ...],
    antes: bytes | None,
    depois: bytes,
    cliente: Any = None,
    instrucao: str = "",
    anterior: dict[str, Any] | None = None,
) -> Rascunho:
    """Escreve o rascunho; devolve o último, com os problemas se nenhuma das tentativas serviu."""
    if cliente is None:
        import boto3

        cliente = boto3.client("bedrock-runtime", region_name=REGIAO)
    mensagens: list[dict[str, Any]] = [{"role": "user", "content": _pedido(titulo_do_pr, descricao_do_pr, trecho, telas, antes, depois, instrucao, anterior)}]
    entrada = saida_tokens = 0
    conteudo: dict[str, Any] = {}
    problemas: list[str] = []
    for tentativa in range(1, TENTATIVAS + 1):
        texto, e, s = _chamar(cliente, mensagens)
        entrada, saida_tokens = entrada + e, saida_tokens + s
        conteudo, problemas = esquema.validar(texto, telas)
        if not problemas:
            problemas = varredura.varrer(conteudo, ignorar=("tela",))
        if not problemas:
            break
        registro.warning("rascunho da novidade com problemas (tentativa %s): %s", tentativa, problemas)
        mensagens += [
            {"role": "assistant", "content": [{"text": texto or "{}"}]},
            {"role": "user", "content": [{"text": "Corrija e responda de novo o JSON inteiro. Problemas: " + "; ".join(problemas)}]},
        ]
    return Rascunho(conteudo, modelo_usado(), REGIAO, VERSAO_PROMPT, entrada, saida_tokens, tentativa, problemas)
