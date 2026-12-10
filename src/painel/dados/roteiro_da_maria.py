"""#89: a continuação simulada da conversa de teste, do pedido de documento até o desfecho.

A Maria do release conversa de verdade até pedir o número do processo ou o CPF. Dali em diante o fluxo consulta e grava
no Verde de homologação, que tem cópia de dados reais, e o teste nunca manda documento lá. Para a administração ver a
conversa até o fim (encaminhada ou no atendimento humano), o Visor segue o fluxo de violência doméstica sozinho:

- as falas são as da Maria, copiadas do código (maria-langgraph-pp, develop de 2026-12-10), na mesma ordem e com os
  mesmos desvios: `fluxos/violencia_domestica/graph.py` e `api.py`, `subgrafos/identificar_assistido`,
  `subgrafos/cadastro_pessoa` e `subgrafos/coletar_endereco` (pelo caminho do CEP achado);
- o que o Verde responderia (achou a pessoa, não achou, cadastrou, achou o órgão...) a administração escolhe;
- nada sai do Visor: nem a API da Maria nem o Verde são chamados, e os dados da pessoa são só "inventado".

Se as falas mudarem na Maria, mudam aqui também (o teste `test_roteiro_da_maria` lista as que foram copiadas).
"""

from __future__ import annotations

import re
from typing import Any, NamedTuple

# Falas da Maria (copiadas, ver acima).
TEXTO_EH_VITIMA = "Você é a vítima de violência doméstica?"
TEXTO_TEM_PROCESSO = "Existe algum processo relacionado ao seu caso?"
TEXTO_NUMERO_PROCESSO = "Qual o número do processo? Informe apenas os números."
MENSAGEM_NAO_VITIMA = "Esse atendimento é destinado apenas para quem é vítima da violência. Vou encaminhar você para um atendente humano."
MENSAGEM_CPF_NAO_ENCONTRADO = "Não consegui localizar seus dados com o CPF informado. Vou encaminhar seu atendimento pra um atendente confirmar manualmente."
TEXTO_TEM_RO = "Você já registrou o Boletim de Ocorrência (RO) na delegacia?"
TEXTO_CPF = "Qual o seu CPF? Informe apenas os números."
TEXTO_CPF_INVALIDO = "Esse CPF não está certo. Confira os 11 números e escreva de novo."
TEXTO_NOME = "Não encontrei seu cadastro no sistema. Pra criar um novo, qual o seu nome completo?"
TEXTO_DATA_NASCIMENTO = "Qual a sua data de nascimento? (dd/mm/aaaa)"
TEXTO_CEP = "Qual o CEP do seu endereço?"
TEXTO_NUMERO = "Qual o número?"
TEXTO_COMPLEMENTO = 'Tem complemento (apartamento, bloco, etc)? Se não tiver, pode responder "não".'
MENSAGEM_HANDOFF = "Vou encaminhar seu atendimento para um atendente humano."
MENSAGEM_SEM_ORGAO_DISPONIVEL = (
    "Não encontrei um órgão disponível pra encaminhar seu caso agora. Por favor, ligue 129 pra Central de Relacionamento com o Cidadão."
)
MENSAGEM_SEM_ORGAO_DIA_UTIL = "Não encontrei um órgão disponível agora pra encaminhar seu caso. Vou transferir você para um atendente humano."
MENSAGEM_FALHA_ENCAMINHAMENTO = (
    "Identifiquei o órgão certo pro seu caso, mas tive um problema técnico ao registrar o encaminhamento. "
    "Vou passar seu atendimento pra equipe confirmar manualmente."
)
MENSAGEM_FALHA_CADASTRO = "Não consegui localizar nem cadastrar seus dados no sistema. Vou encaminhar seu atendimento pra um atendente confirmar manualmente."

# O que o Verde devolveria, inventado: o nome mascarado como a Maria mostra ("Clara S. S."), o órgão e o protocolo.
NOME_INVENTADO = "Clara S. S."
NOME_DO_CADASTRO = "Clara Souza Santos"
ORGAO_INVENTADO = "o Núcleo de Exemplo (nome inventado)"
PROTOCOLO_INVENTADO = "000000"


def texto_tentar_novamente(tentativa: int) -> str:
    return f"Não encontrei ninguém com esse CPF (tentativa {tentativa} de 3). Quer tentar de novo?"


def texto_confirma(nome: str) -> str:
    return f"Confirma que seus dados são: {nome}?"


def mensagem_encaminhamento(urgente: bool) -> str:
    protocolo = f" Protocolo: {PROTOCOLO_INVENTADO}."
    if urgente:
        return (
            f"Como você já tem Boletim de Ocorrência, vou encaminhar seu atendimento com urgência para {ORGAO_INVENTADO}"
            f" — sem necessidade de agendamento.{protocolo}"
        )
    return f"Vou encaminhar seu caso para {ORGAO_INVENTADO}.{protocolo}"


def texto_tentar_novamente_processo(tentativa: int) -> str:
    return f"Não encontrei esse número de processo (tentativa {tentativa} de 3). Quer tentar de novo?"


# Todas as falas do fluxo de violência doméstica, na ordem, para o quadro "como a Maria responde em cada etapa".
ETAPAS: tuple[tuple[str, str], ...] = (
    ("É vítima?", TEXTO_EH_VITIMA),
    ("Tem processo?", TEXTO_TEM_PROCESSO),
    ("Número do processo", TEXTO_NUMERO_PROCESSO),
    ("Processo não achado", texto_tentar_novamente_processo(1)),
    ("Tem RO?", TEXTO_TEM_RO),
    ("CPF", TEXTO_CPF),
    ("CPF com a conta errada", TEXTO_CPF_INVALIDO),
    ("CPF não achado", texto_tentar_novamente(1)),
    ("Confirma os dados", texto_confirma(NOME_INVENTADO)),
    ("Cadastro: nome", TEXTO_NOME),
    ("Cadastro: nascimento", TEXTO_DATA_NASCIMENTO),
    ("Cadastro: CEP", TEXTO_CEP),
    ("Cadastro: número", TEXTO_NUMERO),
    ("Cadastro: complemento", TEXTO_COMPLEMENTO),
    ("Fim: encaminhado com RO", mensagem_encaminhamento(True)),
    ("Fim: encaminhado sem RO", mensagem_encaminhamento(False)),
    ("Fim: não é vítima", MENSAGEM_NAO_VITIMA),
    ("Fim: CPF não achado", MENSAGEM_CPF_NAO_ENCONTRADO),
    ("Fim: falha no cadastro", MENSAGEM_FALHA_CADASTRO),
    ("Fim: sem órgão", MENSAGEM_SEM_ORGAO_DISPONIVEL),
    ("Fim: sem órgão, dia útil", MENSAGEM_SEM_ORGAO_DIA_UTIL),
    ("Fim: falha no encaminhamento", MENSAGEM_FALHA_ENCAMINHAMENTO),
    ("Fim: atendimento humano", MENSAGEM_HANDOFF),
)

# Passos de Sim/Não em que a pessoa pode escrever a resposta (vai ao classificador, e a fala seguinte ganha o acolhimento).
COM_ESCRITA = frozenset({"ro", "tentar", "confirma", "confirma_cadastro"})


class Passo(NamedTuple):
    """O que a tela espera: a resposta da pessoa (botões) ou a escolha do que o Verde responderia."""

    quem: str  # "pessoa" ou "verde"
    opcoes: tuple[str, ...]


SIM_NAO = ("Sim", "Não")
_INVENTADO = {
    "cpf": ("Responder com um CPF inventado", "CPF inventado (não sai do Visor)"),
    "nome": ("Responder com um nome inventado", "Nome inventado"),
    "data": ("Responder com uma data inventada", "Data inventada"),
    "cep": ("Responder com um CEP inventado", "CEP inventado"),
    "numero": ("Responder com um número inventado", "Número inventado"),
}
VERDE_CPF = ("Acha a pessoa", "Não acha a pessoa", "CPF com a conta errada", "O Verde não responde")
VERDE_CADASTRO = ("Cadastra a pessoa", "O cadastro falha")
VERDE_ORGAO = (
    "Acha o órgão e registra o encaminhamento",
    "Não acha órgão",
    "Plantão sem órgão para a vítima, em dia útil",
    "Falha ao registrar o encaminhamento",
)

PASSOS: dict[str, Passo] = {
    "ro": Passo("pessoa", SIM_NAO),
    "cpf": Passo("pessoa", (_INVENTADO["cpf"][0],)),
    "verde_cpf": Passo("verde", VERDE_CPF),
    "tentar": Passo("pessoa", SIM_NAO),
    "confirma": Passo("pessoa", SIM_NAO),
    "nome": Passo("pessoa", (_INVENTADO["nome"][0],)),
    "data": Passo("pessoa", (_INVENTADO["data"][0],)),
    "cep": Passo("pessoa", (_INVENTADO["cep"][0],)),
    "numero": Passo("pessoa", (_INVENTADO["numero"][0],)),
    "complemento": Passo("pessoa", ("Não", "Responder com um complemento inventado")),
    "verde_cadastro": Passo("verde", VERDE_CADASTRO),
    "confirma_cadastro": Passo("pessoa", SIM_NAO),
    "verde_orgao": Passo("verde", VERDE_ORGAO),
}

_PROCESSO = re.compile(r"processo", re.IGNORECASE)
_CPF = re.compile(r"\bCPF\b", re.IGNORECASE)
_RO = re.compile(r"Ocorr[eê]ncia|\bRO\b", re.IGNORECASE)
_TENTATIVA_CPF = re.compile(r"CPF não está certo|ninguém com esse CPF", re.IGNORECASE)


def pode_seguir(texto_da_maria: str) -> bool:
    """O roteiro cobre o pedido de processo e o de CPF da violência doméstica. RG (pessoa presa) não."""
    return bool(_PROCESSO.search(texto_da_maria) or _CPF.search(texto_da_maria))


def _ro_da_conversa(mensagens: list[dict[str, Any]]) -> bool:
    """A resposta da pessoa à pergunta do RO, se já houve (a Maria pergunta antes do CPF)."""
    ro = False
    for anterior, seguinte in zip(mensagens, mensagens[1:], strict=False):
        if anterior.get("autor") == "maria" and _RO.search(str(anterior.get("texto") or "")) and seguinte.get("autor") == "assistido":
            ro = str(seguinte.get("texto") or "").strip().lower() in ("sim", "true")
    return ro


def iniciar(texto_da_maria: str, mensagens: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Começa o roteiro onde a Maria do release parou. Devolve o estado do roteiro e as mensagens a acrescentar."""
    if _CPF.search(texto_da_maria):
        tentativas = sum(1 for m in mensagens if m.get("autor") == "maria" and _TENTATIVA_CPF.search(str(m.get("texto") or "")))
        return {"passo": "cpf", "tentativas": tentativas, "ro": _ro_da_conversa(mensagens)}, []
    # Pedido do número do processo: achado ou não (depois de 3 tentativas), o fluxo segue para o RO.
    novas = [
        _da_pessoa("Número de processo inventado (não sai do Visor)"),
        _do_verde("Consulta do processo: achado ou não, o fluxo segue para o RO"),
        _da_maria(TEXTO_TEM_RO),
    ]
    return {"passo": "ro", "tentativas": 0, "ro": False}, novas


def passo(roteiro: dict[str, Any]) -> Passo:
    return PASSOS[str(roteiro.get("passo"))]


def _da_pessoa(texto: str) -> dict[str, Any]:
    return {"autor": "assistido", "texto": texto, "botao": True, "simulada": True}


def _da_maria(texto: str) -> dict[str, Any]:
    return {"autor": "maria", "texto": texto, "opcoes": [], "simulada": True}


def _do_verde(texto: str) -> dict[str, Any]:
    return {"autor": "verde", "texto": texto}


class Escolha(NamedTuple):
    roteiro: dict[str, Any]
    mensagens: list[dict[str, Any]]
    status: str | None  # concluido ou handoff_humano, quando acabou
    motivo: str | None


def _fim(roteiro: dict[str, Any], novas: list[dict[str, Any]], mensagem: str, status: str, motivo: str) -> Escolha:
    return Escolha({**roteiro, "passo": None}, [*novas, _da_maria(mensagem)], status, motivo)


def _seguir(roteiro: dict[str, Any], novas: list[dict[str, Any]], proximo: str, fala: str | None = None) -> Escolha:
    return Escolha({**roteiro, "passo": proximo}, [*novas, *([_da_maria(fala)] if fala else [])], None, None)


def escolher(roteiro: dict[str, Any], indice: int) -> Escolha:
    """Aplica o botão número `indice` do passo atual e devolve o roteiro seguinte. Fora da lista, ValueError."""
    nome = str(roteiro.get("passo"))
    atual = PASSOS[nome]
    if not 0 <= indice < len(atual.opcoes):
        raise ValueError(indice)
    opcao = atual.opcoes[indice]
    tentativas = int(roteiro.get("tentativas") or 0)
    if atual.quem == "verde":
        novas = [_do_verde(opcao)]
    elif nome in _INVENTADO:
        novas = [_da_pessoa(_INVENTADO[nome][1])]
    elif nome == "complemento" and indice == 1:
        novas = [_da_pessoa("Complemento inventado")]
    else:
        novas = [_da_pessoa(opcao)]
    sim = opcao == "Sim"

    if nome == "ro":
        return _seguir({**roteiro, "ro": sim}, novas, "cpf", TEXTO_CPF)
    if nome == "cpf":
        return _seguir(roteiro, novas, "verde_cpf")
    if nome == "verde_cpf":
        if indice == 0:
            return _seguir(roteiro, novas, "confirma", texto_confirma(NOME_INVENTADO))
        if indice == 3:
            # Falha de infraestrutura: sem o "quer tentar de novo?" e sem mensagem própria (#172).
            return _fim(roteiro, novas, MENSAGEM_HANDOFF, "handoff_humano", "falha_infra_verde")
        tentativas += 1
        roteiro = {**roteiro, "tentativas": tentativas}
        if tentativas >= 3:
            # Esgotado, vindo do orquestrador: a Maria oferece o cadastro.
            return _seguir(roteiro, novas, "nome", TEXTO_NOME)
        if indice == 1:
            return _seguir(roteiro, novas, "tentar", texto_tentar_novamente(tentativas))
        return _seguir(roteiro, novas, "cpf", TEXTO_CPF_INVALIDO)
    if nome == "tentar":
        return _seguir(roteiro, novas, "cpf", TEXTO_CPF) if sim else _seguir(roteiro, novas, "nome", TEXTO_NOME)
    if nome in ("confirma", "confirma_cadastro"):
        if sim:
            return _seguir(roteiro, novas, "verde_orgao")
        return _fim(roteiro, novas, MENSAGEM_HANDOFF, "handoff_humano", "assistido_nao_confirmado")
    if nome == "nome":
        return _seguir(roteiro, novas, "data", TEXTO_DATA_NASCIMENTO)
    if nome == "data":
        return _seguir(roteiro, novas, "cep", TEXTO_CEP)
    if nome == "cep":
        # Pelo caminho do CEP achado: rua, bairro, município e UF vêm do CEP, e a Maria só pergunta número e complemento.
        return _seguir(roteiro, [*novas, _do_verde("Acha o CEP (rua, bairro, município e UF vêm dele)")], "numero", TEXTO_NUMERO)
    if nome == "numero":
        return _seguir(roteiro, novas, "complemento", TEXTO_COMPLEMENTO)
    if nome == "complemento":
        return _seguir(roteiro, novas, "verde_cadastro")
    if nome == "verde_cadastro":
        if indice == 0:
            return _seguir(roteiro, novas, "confirma_cadastro", texto_confirma(NOME_DO_CADASTRO))
        return _fim(roteiro, novas, MENSAGEM_FALHA_CADASTRO, "handoff_humano", "falha_cadastro")
    # verde_orgao
    if indice == 0:
        urgente = bool(roteiro.get("ro"))
        return _fim(roteiro, novas, mensagem_encaminhamento(urgente), "concluido", "encaminhamento urgente" if urgente else "encaminhamento padrão")
    if indice == 1:
        return _fim(roteiro, novas, MENSAGEM_SEM_ORGAO_DISPONIVEL, "handoff_humano", "sem_orgao_disponivel")
    if indice == 2:
        return _fim(roteiro, novas, MENSAGEM_SEM_ORGAO_DIA_UTIL, "handoff_humano", "sem_orgao_disponivel")
    return _fim(roteiro, novas, MENSAGEM_FALHA_ENCAMINHAMENTO, "handoff_humano", "falha_encaminhamento")
