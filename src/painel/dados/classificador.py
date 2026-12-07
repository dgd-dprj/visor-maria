"""O classificador de tom e violência da Maria (maria-langgraph-pp #649, `src/maria/ia/sentimento.py`, prompt v2
com o número do tom de 1 a 5, #662 e #664), rodado pelo Visor sob pedido, na tela Conversas, para a equipe ver
como ele se comporta numa conversa.

É uma cópia fiel do que a Maria faz na gravação (o prompt, o modelo, a temperatura 0, uma mensagem por vez e a
mesma anonimização antes de mandar ao modelo). Se o prompt mudar na Maria, mude aqui e suba `VERSAO_PROMPT`.

- Roda só quando alguém da administração clica em "Rodar o classificador", e só nas mensagens da pessoa atendida.
- Nada é gravado: o resultado fica na tela. O log do Visor guarda quem rodou, o chatId e a contagem de tokens.
- Custo medido em 07/12 com o prompt v1 (uma chamada com texto inventado): 224 tokens de entrada e 3 de saída
  por mensagem, cerca de 1 segundo. O v2 tem uma frase a mais (o tom); o log de cada rodada guarda os tokens
  reais. O Bedrock fica em São Paulo, como na Maria (os dados ficam no Brasil).
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any, NamedTuple

from painel.dados import fonte_simulada_ligada

registro = logging.getLogger(__name__)

VERSAO_PROMPT = "v2"
MODELO = "qwen.qwen3-32b-v1:0"
REGIAO = "sa-east-1"
MAXIMO_DE_MENSAGENS = 40
AO_MESMO_TEMPO = 4

PROMPT = (
    "Você classifica a mensagem de uma pessoa atendida pela Defensoria Pública. Responda três posições, sem espaço, ex.: T20. "
    "1ª = estado emocional agora: N normal/neutro, T triste (luto, desânimo, perda), A ansioso/preocupado, "
    "I irritado (raiva, frustração, ironia), V vulnerável (sofrimento intenso, medo, desamparo, sem apoio, risco). "
    "2ª = tom da mensagem agora, de 1 a 5: 1 muito negativo (desespero, raiva forte), 2 negativo, 3 neutro, 4 positivo, "
    "5 muito positivo (alívio, gratidão). "
    "3ª = violência: 0 nenhuma (inclui fato antigo ou assunto não violento), 1 possível (medo de alguém, controle, indício), "
    "2 relata agressão ou ameaça atual ou recente. "
    "Na dúvida escolha a mais grave. Responda só com as três posições. /no_think"
)

EMOCAO_POR_LETRA = {"N": "normal", "T": "triste", "A": "ansioso", "I": "irritado", "V": "vulneravel"}
VIOLENCIA_POR_NUMERO = {"0": "nenhuma", "1": "possivel", "2": "relata"}
_RESPOSTA = re.compile(r"([NTAIV])\s*([1-5])\s*([012])")
_PENSAMENTO = re.compile(r"<think>.*?</think>", re.DOTALL)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_NUMEROS = re.compile(r"\d[\d .()/-]{4,}\d")


def anonimizar(texto: str) -> str:
    """Como na Maria: tira email e números longos (CPF, telefone, RG, processo). Nomes ficam."""
    return _NUMEROS.sub("[número]", _EMAIL.sub("[e-mail]", texto))


def interpretar(saida: str) -> tuple[str, int, str] | None:
    """Emoção, tom (1 a 5) e violência, como na Maria; None fora do formato."""
    achado = _RESPOSTA.findall(_PENSAMENTO.sub("", saida))
    if not achado:
        return None
    letra, tom, numero = achado[-1]
    return EMOCAO_POR_LETRA[letra], int(tom), VIOLENCIA_POR_NUMERO[numero]


class Leitura(NamedTuple):
    """O que o classificador disse de uma mensagem: o rótulo (None se a saída veio fora do formato ou falhou),
    a saída crua do modelo (as três posições, ex.: "V12"), o tempo, os tokens e o tom de 1 a 5 (no fim, para
    as leituras guardadas antes do v2 continuarem abrindo)."""

    seq: int
    emocao: str | None
    violencia: str | None
    saida: str
    ms: int
    tokens_entrada: int
    tokens_saida: int
    falhou: bool = False
    tom: int | None = None


def _chamar_o_bedrock(texto: str) -> tuple[str, int, int]:
    import boto3

    cliente = boto3.client("bedrock-runtime", region_name=REGIAO)
    resposta: dict[str, Any] = cliente.converse(
        modelId=MODELO,
        system=[{"text": PROMPT}],
        messages=[{"role": "user", "content": [{"text": texto}]}],
        inferenceConfig={"maxTokens": 300, "temperature": 0},
    )
    saida = "".join(bloco.get("text", "") for bloco in resposta["output"]["message"]["content"])
    uso = resposta.get("usage", {})
    return saida, int(uso.get("inputTokens") or 0), int(uso.get("outputTokens") or 0)


def _simulado(texto: str) -> tuple[str, int, int]:
    """Sem IA: um rótulo pelas palavras, só para conferir o desenho."""
    baixo = texto.lower()
    letra = "V" if "medo" in baixo else "A" if "preso" in baixo or "ninguém" in baixo else "N"
    tom = "1" if "medo" in baixo else "2" if letra == "A" else "4" if "obrigad" in baixo else "3"
    numero = "1" if "medo" in baixo else "0"
    return letra + tom + numero, 224, 3


def classificar(mensagens: list[tuple[int, str]], chamar: Callable[[str], tuple[str, int, int]] | None = None) -> list[Leitura]:
    """Classifica cada (seq, texto), até `MAXIMO_DE_MENSAGENS`, 4 ao mesmo tempo, na ordem da conversa."""
    chamador = chamar or (_simulado if fonte_simulada_ligada() else _chamar_o_bedrock)

    def uma(item: tuple[int, str]) -> Leitura:
        seq, texto = item
        inicio = time.monotonic()
        try:
            saida, entrada, saida_tokens = chamador(anonimizar(texto))
        except Exception as erro:  # noqa: BLE001  (sem permissão ou sem resposta: a mensagem fica sem rótulo)
            registro.warning("Classificador: não classificou (%s)", type(erro).__name__)
            return Leitura(seq, None, None, "", round((time.monotonic() - inicio) * 1000), 0, 0, falhou=True)
        lido = interpretar(saida)
        ms = round((time.monotonic() - inicio) * 1000)
        limpa = _PENSAMENTO.sub("", saida).strip()[:20]
        if lido is None:
            return Leitura(seq, None, None, limpa, ms, entrada, saida_tokens)
        emocao, tom, violencia = lido
        return Leitura(seq, emocao, violencia, limpa, ms, entrada, saida_tokens, tom=tom)

    itens = mensagens[:MAXIMO_DE_MENSAGENS]
    with ThreadPoolExecutor(max_workers=AO_MESMO_TEMPO) as rodando:
        return list(rodando.map(uma, itens))
