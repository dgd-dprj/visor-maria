"""Preços por milhão de tokens, de cada modelo em cada região, com a fonte.

A conta do custo só usa preço daqui, e a tela mostra a fonte ao lado. Desde 30/11 os
preços saem da tabela pública da AWS (Bedrock, publicada em 29/11/2026), no preço padrão
sob demanda: o mesmo arquivo que a API de preços devolve, lido em
pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonBedrock (e AmazonBedrockFoundationModels,
para o Claude). Quando a fatura estiver legível (leitura de custo, pedido ao Ícaro), ela
substitui esta conta: o preço de tabela vira só conferência.

A conta mede todos os modelos da conta nas duas regiões (Virgínia e São Paulo): a
produção da Maria usa o Qwen em São Paulo desde 26/11, e antes o Claude Haiku na Virgínia;
o release, o Qwen desde 16/11. Modelo que aparece sem preço aqui não entra na soma e
aparece na tela como sem preço (`sem_preco`), para a tabela ser completada.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from painel.dados.fontes import MODELO_DE_CHAT, MODELO_DE_EMBEDDING, MODELO_DO
from painel.dados.modelo import Ambiente, GastoDeIA, GastoDoAssunto

VIRGINIA = "us-east-1"
SAO_PAULO = "sa-east-1"
FONTE_DA_TABELA = "tabela pública de preços da AWS (Bedrock, publicada em 29/11/2026), preço padrão sob demanda"


@dataclass(frozen=True)
class Preco:
    nome: str  # o nome técnico, para a lista de fontes
    papel: str  # para quem lê de finanças: o que o modelo faz, sem o nome dele
    entrada: float  # US$ por milhão de tokens lidos
    saida: float  # US$ por milhão de tokens escritos
    fonte: str
    confirmado: bool
    busca: bool = False  # modelo de embeddings: a busca por semelhança


PRECOS: dict[tuple[str, str], Preco] = {
    (SAO_PAULO, MODELO_DO[Ambiente.PRODUCAO]): Preco("Qwen3 VL 235B", "Conversa da Maria, desde 26/11", 0.64, 3.22, FONTE_DA_TABELA, True),
    (VIRGINIA, MODELO_DE_CHAT): Preco("Claude Haiku 4.5, perfil regional (us)", "Conversa da Maria, até 26/11", 1.10, 5.50, FONTE_DA_TABELA, True),
    (SAO_PAULO, MODELO_DE_EMBEDDING): Preco("Titan Text Embeddings v2", "Busca por semelhança", 0.20, 0.0, FONTE_DA_TABELA, True, busca=True),
    (VIRGINIA, MODELO_DE_EMBEDDING): Preco("Titan Text Embeddings v2", "Busca por semelhança", 0.02, 0.0, FONTE_DA_TABELA, True, busca=True),
    (SAO_PAULO, "mistral.ministral-3-14b-instruct"): Preco("Ministral 14B 3.0", "Testes da equipe, modelo médio", 0.24, 0.24, FONTE_DA_TABELA, True),
    (SAO_PAULO, "qwen.qwen3-coder-30b-a3b-v1:0"): Preco("Qwen3 Coder 30B", "Testes da equipe, modelo de código", 0.18, 0.73, FONTE_DA_TABELA, True),
    (VIRGINIA, "us.amazon.nova-2-lite-v1:0"): Preco(
        "Amazon Nova 2 Lite, perfil regional (us)", "Testes da equipe, modelo leve", 0.33, 2.75, FONTE_DA_TABELA, True
    ),
    # O Claude Opus usado pela equipe na conta (apareceu nas métricas em 30/11). O perfil "global."
    # cobra o preço global; o "us.", o regional, 10% acima.
    (VIRGINIA, "global.anthropic.claude-opus-5-5"): Preco("Claude Opus 5.5, perfil global", "Uso da equipe, modelo grande", 4.00, 20.00, FONTE_DA_TABELA, True),
    (SAO_PAULO, "global.anthropic.claude-opus-5-5"): Preco(
        "Claude Opus 5.5, perfil global", "Uso da equipe, modelo grande", 4.00, 20.00, FONTE_DA_TABELA, True
    ),
    (VIRGINIA, "us.anthropic.claude-opus-5-5"): Preco(
        "Claude Opus 5.5, perfil regional (us)", "Uso da equipe, modelo grande", 4.40, 22.00, FONTE_DA_TABELA, True
    ),
    (SAO_PAULO, "global.anthropic.claude-opus-5"): Preco(
        "Claude Opus 5, perfil global", "Uso da equipe, modelo grande anterior", 5.00, 25.00, FONTE_DA_TABELA, True
    ),
    (VIRGINIA, "global.anthropic.claude-opus-5"): Preco(
        "Claude Opus 5, perfil global", "Uso da equipe, modelo grande anterior", 5.00, 25.00, FONTE_DA_TABELA, True
    ),
    (VIRGINIA, "global.anthropic.claude-opus-4-8"): Preco(
        "Claude Opus 4.8, perfil global", "Uso da equipe, modelo grande anterior", 5.00, 25.00, FONTE_DA_TABELA, True
    ),
}

# Quando cada ambiente passou a conversar com o Qwen de São Paulo (antes, o Haiku da Virgínia).
QWEN_DESDE = {Ambiente.PRODUCAO: date(2026, 11, 26), Ambiente.RELEASE: date(2026, 11, 16)}


def modelo_de_conversa(ambiente: Ambiente, dia: date) -> tuple[str, str]:
    """A região e o modelo com que um ambiente conversava num dia."""
    return (SAO_PAULO, MODELO_DO[ambiente]) if dia >= QWEN_DESDE[ambiente] else (VIRGINIA, MODELO_DE_CHAT)


def custo(regiao: str, modelo: str, entrada: int, saida: int) -> float | None:
    preco = PRECOS.get((regiao, modelo))
    if preco is None:
        return None
    return (entrada * preco.entrada + saida * preco.saida) / 1_000_000


class Parcela(StrEnum):
    """De onde vem o gasto, nos nomes que a tela financeira mostra."""

    LIDO = "lido"
    ESCRITO = "escrito"
    BUSCA = "busca"


NOME_DA_PARCELA = {
    Parcela.LIDO: "Inteligência artificial: texto lido",
    Parcela.ESCRITO: "Inteligência artificial: texto escrito",
    Parcela.BUSCA: "Busca por semelhança",
}

# "Servidores e rede" é a quarta parcela, e fica reservada: só a fatura diz
# quanto custa (pendência com o Ícaro). Não entra em nenhuma soma daqui.
NOME_DOS_SERVIDORES = "Servidores e rede"


def parcelas(gasto: GastoDeIA) -> dict[Parcela, float]:
    """O gasto de cada parcela, modelo a modelo, cada um com o preço da sua região. Uma
    leitura sem o detalhe por modelo (guardada antes de 30/11) conta como a Virgínia."""
    if not gasto.modelos:
        chat, embedding = PRECOS[(VIRGINIA, MODELO_DE_CHAT)], PRECOS[(VIRGINIA, MODELO_DE_EMBEDDING)]
        return {
            Parcela.LIDO: gasto.lido * chat.entrada / 1_000_000,
            Parcela.ESCRITO: gasto.escrito * chat.saida / 1_000_000,
            Parcela.BUSCA: gasto.busca * embedding.entrada / 1_000_000,
        }
    valores = dict.fromkeys(Parcela, 0.0)
    for m in gasto.modelos:
        preco = PRECOS.get((m.regiao, m.modelo))
        if preco is None:
            continue
        if preco.busca:
            valores[Parcela.BUSCA] += m.entrada * preco.entrada / 1_000_000
        else:
            valores[Parcela.LIDO] += m.entrada * preco.entrada / 1_000_000
            valores[Parcela.ESCRITO] += m.saida * preco.saida / 1_000_000
    return valores


def sem_preco(gasto: GastoDeIA) -> list[str]:
    """Os modelos que gastaram tokens e não têm preço na tabela: ficam fora da soma."""
    return sorted({f"{m.modelo} ({m.regiao})" for m in gasto.modelos if (m.entrada or m.saida) and (m.regiao, m.modelo) not in PRECOS})


def total(gasto: GastoDeIA) -> float:
    return sum(parcelas(gasto).values())


# Os modelos que a Maria usa (produção e release): a conversa, o Haiku na Virgínia até 26/11 e o
# Qwen em São Paulo, e a busca nas duas regiões. O resto da conta são testes da equipe.
MODELOS_DA_MARIA = frozenset(
    {(VIRGINIA, MODELO_DE_CHAT), (SAO_PAULO, MODELO_DO[Ambiente.PRODUCAO]), (VIRGINIA, MODELO_DE_EMBEDDING), (SAO_PAULO, MODELO_DE_EMBEDDING)}
)


def total_da_maria(gasto: GastoDeIA) -> float:
    """Só os modelos da Maria. Uma leitura sem o detalhe por modelo conta inteira, como antes."""
    if not gasto.modelos:
        return total(gasto)
    return sum(custo(m.regiao, m.modelo, m.entrada, m.saida) or 0.0 for m in gasto.modelos if (m.regiao, m.modelo) in MODELOS_DA_MARIA)


def custo_do_assunto(assunto: GastoDoAssunto) -> float:
    """Só o que veio dividido. O que veio só como total fica fora: não dá para pôr preço
    sem saber quanto foi lido e quanto foi escrito (#340 na Maria). Somado em vários dias,
    o custo vem pronto (`custo`), feito dia a dia com o modelo de cada dia."""
    if assunto.custo is not None:
        return assunto.custo
    return custo(VIRGINIA, MODELO_DE_CHAT, assunto.lido, assunto.escrito) or 0.0


def custo_do_assunto_no_dia(assunto: GastoDoAssunto, ambiente: Ambiente, dia: date) -> float:
    regiao, modelo = modelo_de_conversa(ambiente, dia)
    return custo(regiao, modelo, assunto.lido, assunto.escrito) or 0.0
