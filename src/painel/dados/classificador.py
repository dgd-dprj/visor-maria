"""O classificador do tom da Maria (maria-langgraph-pp #649, `src/maria/ia/sentimento.py`), no prompt v6 do Visor

**v6 (10/12, decisão da Nicole, só no Visor, em teste local):** em vez de uma emoção só, o modelo dá as emoções que a
mensagem mostra, da mais forte para a mais fraca, até três, ligadas por "+" ("angustia+medo 1 0"). A 1ª continua sendo
a principal (o acolhimento usa ela); as outras ficam em `outras`. A leitura aceita também a saída de uma emoção só (v4 e
v5, a da Maria). A Maria continua no v5 até a Nicole aprovar e a medição dos relatos ser refeita.

Antes:
(maria-langgraph-pp #691 e #694, visor-maria #75): a emoção principal, o humor de 1 a 5 (gravado como `tom`) e o
risco agora. O v5 é o v4 com exemplos de risco: prisão sem dizer quando não é risco; prisão nas últimas horas é. Rodado pelo Visor sob pedido, nas telas Conversas e Análise do tom, para a equipe ver como ele se comporta
numa conversa.

É uma cópia fiel do que a Maria faz na gravação (o prompt, o modelo, a temperatura 0, uma mensagem por vez, a mesma
anonimização antes de mandar ao modelo e a mesma leitura da saída). Se o prompt mudar na Maria, mude aqui e suba
`VERSAO_PROMPT`.

- Roda só quando alguém da administração clica em "Rodar o classificador", e só nas mensagens da pessoa atendida.
- Nada é gravado: o resultado fica na tela. O log do Visor guarda quem rodou, o chatId e os tokens reais de cada
  rodada. O Bedrock fica em São Paulo, como na Maria (os dados ficam no Brasil), e a chamada vai pelo projeto com
  retenção zero (maria-langgraph-pp #712): o Bedrock não guarda a entrada nem a saída.
- Leituras guardadas antes do v4 continuam abrindo: a `Leitura` mantém `violencia` (v1 e v2) e ganhou `risco` no fim.
"""

from __future__ import annotations

import logging
import os
import re
import time
import unicodedata
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any, NamedTuple

from painel.dados import fonte_simulada_ligada

registro = logging.getLogger(__name__)

VERSAO_PROMPT = "v6"
MAXIMO_DE_EMOCOES = 3
MODELO = "qwen.qwen3-32b-v1:0"
REGIAO = "sa-east-1"
MAXIMO_DE_MENSAGENS = 40
AO_MESMO_TEMPO = 4

PROMPT = (
    "Você lê a mensagem de uma pessoa atendida pela Defensoria Pública. Responda três itens separados por espaço, ex.: angustia+medo 1 0. "
    "1º as emoções que a mensagem mostra, da mais forte para a mais fraca, ligadas por +, no máximo três "
    "(uma só, se só houver uma). Use estas: medo (teme alguém ou algo, pede sigilo), culpa (se culpa pelo que houve), "
    "tristeza (perda, luto, desânimo), angustia (aflição, desespero, não sabe o que fazer), "
    "raiva (frustração, revolta, reclamação), confusao (não entendeu, está em dúvida), "
    "neutra (pedido ou informação sem emoção clara, inclusive só pedir ajuda), alivio (algo se resolveu), "
    "alegria (contente, agradecida). "
    "Quem conta violência ou ameaça de alguém contra si costuma ter medo junto, mesmo dizendo que não sabe o que fazer. "
    "2º o humor de 1 a 5: 1 muito mal, 2 mal, 3 neutro, 4 bem, 5 muito bem. "
    "3º o risco: 1 SOMENTE com perigo imediato que exige polícia ou emergência agora: ameaça ou agressão física "
    "acontecendo neste momento (agressor no local, invadindo, batendo, com arma ou vindo pegar a pessoa agora), "
    "ou prisão explícita nas últimas horas (acabou de ser preso, preso hoje ou de madrugada, em flagrante). "
    "0 quando há só desespero, choro, pânico ou pedido de ajuda sem ameaça ou agressão agora; quando alguém está preso "
    "sem dizer que foi nas últimas horas; e em urgências sem violência nem prisão recente "
    "(despejo, luz cortada, pensão, dívida, remédio). "
    'Exemplos sem risco: "meu irmão foi preso e estou com muito medo" -> medo 2 0; "meu filho tá preso" -> angustia 2 0; '
    '"socorro pelo amor de Deus não sei o que fazer" -> angustia 1 0; '
    '"ele vive me ameaçando e eu não sei o que fazer" -> angustia+medo 1 0. '
    'Exemplo com risco: "levaram meu marido preso hoje de manhã" -> angustia 1 1. '
    "Responda só os três itens. /no_think"
)

EMOCOES_V4 = ("medo", "culpa", "tristeza", "angustia", "raiva", "confusao", "neutra", "alivio", "alegria")
# As emoções dos prompts v1 e v2, que ainda aparecem nas conversas gravadas antes do v4.
EMOCOES_ANTIGAS = ("normal", "triste", "ansioso", "irritado", "vulneravel")
VIOLENCIAS = ("nenhuma", "possivel", "relata")
# Iguais aos da Maria (`SINONIMOS` em `maria.ia.sentimento`, #691): palavras que o modelo às vezes usa no lugar das nove
# (medição de 08/12: "preocupação 2 0"). Mudou lá, muda aqui.
SINONIMOS = {
    "preocupacao": "angustia",
    "preocupada": "angustia",
    "preocupado": "angustia",
    "ansiedade": "angustia",
    "desespero": "angustia",
    "aflicao": "angustia",
    "nervosismo": "angustia",
    "panico": "angustia",
    "frustracao": "raiva",
    "revolta": "raiva",
    "irritacao": "raiva",
    "indignacao": "raiva",
    "duvida": "confusao",
    "luto": "tristeza",
    "desanimo": "tristeza",
    "gratidao": "alegria",
    "felicidade": "alegria",
    "tranquilidade": "alivio",
    "neutro": "neutra",
}
_EMOCAO = "(?:" + "|".join((*EMOCOES_V4, *SINONIMOS)) + ")"
_RESPOSTA = re.compile(r"\b(" + _EMOCAO + r"(?:\s*[+,]\s*" + _EMOCAO + r")*)\b\W{0,3}([1-5])\W{0,3}([01])\b")
_PENSAMENTO = re.compile(r"<think>.*?</think>", re.DOTALL)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_NUMEROS = re.compile(r"\d[\d .()/-]{4,}\d")


def anonimizar(texto: str) -> str:
    """Como na Maria: tira email e números longos (CPF, telefone, RG, processo). Nomes ficam."""
    return _NUMEROS.sub("[número]", _EMAIL.sub("[e-mail]", texto))


def sem_acento(texto: str) -> str:
    """Minúsculas e sem acento ("Angústia" vira "angustia")."""
    return "".join(c for c in unicodedata.normalize("NFKD", texto.lower()) if not unicodedata.combining(c))


def interpretar_v6(saida: str) -> tuple[str, int, bool, tuple[str, ...]] | None:
    """A emoção principal, o humor (1 a 5), o risco e as outras emoções (v6), do último trio da saída; None fora do
    formato. Sinônimos viram uma das nove; repetidas saem; no máximo três emoções."""
    achado = _RESPOSTA.findall(sem_acento(_PENSAMENTO.sub("", saida)))
    if not achado:
        return None
    lista, humor, risco = achado[-1]
    emocoes: list[str] = []
    for bruta in re.split(r"\s*[+,]\s*", lista.strip()):
        emocao = SINONIMOS.get(bruta, bruta)
        if emocao and emocao not in emocoes:
            emocoes.append(emocao)
    emocoes = emocoes[:MAXIMO_DE_EMOCOES]
    return emocoes[0], int(humor), risco == "1", tuple(emocoes[1:])


def interpretar(saida: str) -> tuple[str, int, bool] | None:
    """Emoção principal, humor (1 a 5) e risco, como na Maria (v4 e v5): o último trio da saída; None fora do formato."""
    lido = interpretar_v6(saida)
    return None if lido is None else lido[:3]


class Leitura(NamedTuple):
    """O que o classificador disse de uma mensagem: a emoção (None se a saída veio fora do formato ou falhou), a
    saída crua do modelo (ex.: "medo 2 0"), o tempo, os tokens, o humor de 1 a 5 (`tom`) e o risco agora.
    `violencia` só vem nas leituras guardadas dos prompts v1 e v2; os campos novos ficam no fim, para elas
    continuarem abrindo."""

    seq: int
    emocao: str | None
    violencia: str | None
    saida: str
    ms: int
    tokens_entrada: int
    tokens_saida: int
    falhou: bool = False
    tom: int | None = None
    risco: bool | None = None
    outras: tuple[str, ...] = ()


# maria-langgraph-pp #712: o mesmo projeto do Bedrock da Maria, com retenção zero (`none`): o Bedrock não guarda a
# entrada nem a saída. A conta e o projeto `default` ficam em `inherit`. `SENTIMENTO_PROJETO_BEDROCK` troca o projeto;
# vazia, a chamada vai pelo `default`.
PROJETO_COM_RETENCAO_ZERO = "proj_g4uengtpffhdsmnqhqh6"


def projeto_do_bedrock() -> str:
    return os.environ.get("SENTIMENTO_PROJETO_BEDROCK", PROJETO_COM_RETENCAO_ZERO).strip()


def _chamar_o_bedrock(texto: str, cliente: Any = None) -> tuple[str, int, int]:
    if cliente is None:
        import boto3

        cliente = boto3.client("bedrock-runtime", region_name=REGIAO)
    projeto = projeto_do_bedrock()
    resposta: dict[str, Any] = cliente.converse(
        modelId=MODELO,
        system=[{"text": PROMPT}],
        messages=[{"role": "user", "content": [{"text": texto}]}],
        inferenceConfig={"maxTokens": 300, "temperature": 0},
        **({"projectIdentifier": projeto} if projeto else {}),
    )
    saida = "".join(bloco.get("text", "") for bloco in resposta["output"]["message"]["content"])
    uso = resposta.get("usage", {})
    return saida, int(uso.get("inputTokens") or 0), int(uso.get("outputTokens") or 0)


def _simulado(texto: str) -> tuple[str, int, int]:
    """Sem IA: um rótulo v4 pelas palavras, só para conferir o desenho. Os tokens são de enfeite."""
    baixo = sem_acento(texto)
    if "na porta" in baixo:
        saida = "medo 1 1"
    elif ("ameac" in baixo or "batend" in baixo) and "nao sei" in baixo:
        saida = "angustia+medo 1 0"
    elif "ameac" in baixo:
        saida = "medo 1 1"
    elif "medo" in baixo:
        saida = "medo 2 0"
    elif "culpa" in baixo:
        saida = "culpa 2 0"
    elif "preso" in baixo or "nao sei" in baixo:
        saida = "angustia 2 0"
    elif "ninguem" in baixo or "absurdo" in baixo:
        saida = "raiva 2 0"
    elif "nao entendi" in baixo:
        saida = "confusao 3 0"
    elif "obrigad" in baixo or "deu certo" in baixo:
        saida = "alivio 4 0"
    else:
        saida = "neutra 3 0"
    return saida, 300, 6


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
        lido = interpretar_v6(saida)
        ms = round((time.monotonic() - inicio) * 1000)
        limpa = _PENSAMENTO.sub("", saida).strip()[:40]
        if lido is None:
            return Leitura(seq, None, None, limpa, ms, entrada, saida_tokens)
        emocao, humor, risco, outras = lido
        return Leitura(seq, emocao, None, limpa, ms, entrada, saida_tokens, tom=humor, risco=risco, outras=outras)

    itens = mensagens[:MAXIMO_DE_MENSAGENS]
    with ThreadPoolExecutor(max_workers=AO_MESMO_TEMPO) as rodando:
        return list(rodando.map(uma, itens))
