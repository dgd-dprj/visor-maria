"""#89 e #720 da Maria: o feedback do atendimento, no fim da conversa de teste.

A Maria ainda não pergunta (a #720 espera a aprovação dos textos e o contrato com a Tykhe). Para testar a coleta e ver
como o tom da frase é lido, o Visor faz as perguntas propostas na #720 depois do desfecho, simuladas: nada vai à Maria.

1. a nota, de 1 a 5 (botões), com o texto revisado da tabela de acessibilidade (situação 20);
2. em violência doméstica, se a pessoa sentiu acolhimento (Sim ou Não);
3. uma frase livre, opcional ("0" para não escrever), que vai ao classificador de tom como as outras mensagens.
"""

from __future__ import annotations

import re
from typing import Any, NamedTuple

# A nota é a da tabela revisada pela acessibilidade (situação 20, Débora, 16/11; `NOTA` em orquestrador/conducao.py da Maria).
TEXTO_NOTA = "Sua opinião é importante para nós! De 1 a 5, como você avalia o atendimento que recebeu?"
TEXTO_ACOLHIMENTO = "Você sentiu acolhimento neste atendimento?"
TEXTO_FRASE = "Se quiser, escreva numa frase o que fez diferença no atendimento, ou o que podia ser melhor. Se não quiser, é só responder 0."
NOTAS = ("1", "2", "3", "4", "5")
SIM_NAO = ("Sim", "Não")
SEM_FRASE = "Não quero escrever"

_VIOLENCIA_DOMESTICA = re.compile(r"v[ií]tima|Ocorr[eê]ncia|viol[eê]ncia", re.IGNORECASE)


def e_violencia_domestica(mensagens: list[dict[str, Any]], com_roteiro: bool) -> bool:
    """Violência doméstica: a conversa seguiu o roteiro simulado, ou a Maria falou de vítima, RO ou violência."""
    return com_roteiro or any(m.get("autor") == "maria" and _VIOLENCIA_DOMESTICA.search(str(m.get("texto") or "")) for m in mensagens)


def iniciar(violencia_domestica: bool) -> dict[str, Any]:
    return {"passo": "nota", "vd": violencia_domestica, "mensagens": [_da_maria(TEXTO_NOTA)], "nota": None, "acolhimento": None, "frase": None}


class Passo(NamedTuple):
    opcoes: tuple[str, ...]
    escrita: bool  # a frase aceita texto


def passo(feedback: dict[str, Any]) -> Passo | None:
    nome = feedback.get("passo")
    if nome == "nota":
        return Passo(NOTAS, False)
    if nome == "acolhimento":
        return Passo(SIM_NAO, False)
    if nome == "frase":
        return Passo((SEM_FRASE,), True)
    return None


def _da_maria(texto: str) -> dict[str, Any]:
    return {"autor": "maria", "texto": texto}


def _proximo(feedback: dict[str, Any], depois_da_nota: bool) -> dict[str, Any]:
    if depois_da_nota and feedback.get("vd"):
        return {**feedback, "passo": "acolhimento", "mensagens": [*feedback["mensagens"], _da_maria(TEXTO_ACOLHIMENTO)]}
    return {**feedback, "passo": "frase", "mensagens": [*feedback["mensagens"], _da_maria(TEXTO_FRASE)]}


def escolher(feedback: dict[str, Any], indice: int) -> dict[str, Any]:
    """Um botão do passo atual (nota, acolhimento ou "não quero escrever"). Fora da lista, ValueError."""
    atual = passo(feedback)
    if atual is None or not 0 <= indice < len(atual.opcoes):
        raise ValueError(indice)
    opcao = atual.opcoes[indice]
    nome = feedback["passo"]
    if nome == "frase":
        return escrever(feedback, "0", None)
    resposta = {"autor": "assistido", "texto": opcao, "botao": True}
    feedback = {**feedback, "mensagens": [*feedback["mensagens"], resposta]}
    if nome == "nota":
        return _proximo({**feedback, "nota": int(opcao)}, depois_da_nota=True)
    return _proximo({**feedback, "acolhimento": opcao == "Sim"}, depois_da_nota=False)


def escrever(feedback: dict[str, Any], texto: str, leitura: dict[str, Any] | None) -> dict[str, Any]:
    """A frase da pessoa (ou "0"). `leitura` é o que o classificador leu, quando houve frase."""
    if feedback.get("passo") != "frase":
        raise ValueError(texto)
    texto = texto.strip()
    sem = texto in ("", "0")
    resposta = {"autor": "assistido", "texto": texto or "0", "botao": sem, **(leitura or {})}
    return {**feedback, "passo": None, "frase": None if sem else texto, "mensagens": [*feedback["mensagens"], resposta]}


def resumo(feedback: dict[str, Any]) -> list[tuple[str, str]]:
    """As fichas do feedback: nota, acolhimento (só em violência doméstica) e a frase."""
    nota = feedback.get("nota")
    pares = [("Nota do atendimento", f"{nota} de 5" if nota else "sem resposta")]
    if feedback.get("vd"):
        acolhimento = feedback.get("acolhimento")
        pares.append(("Sentiu acolhimento", "sem resposta" if acolhimento is None else "sim" if acolhimento else "não"))
    pares.append(("A frase sobre o atendimento", feedback.get("frase") or "não quis escrever"))
    return pares
