"""O histórico dos fluxos (tela Fluxos): as contas, sem o desenho.

A fonte traz os 30 dias de logs numa leitura só, por dia em que a conversa
começou, fluxo e fim. Aqui o período escolhido no quadro (7, 15 ou 30 dias)
recorta essa leitura, sem consulta nova; os fluxos de menos volume vão juntos em
"Outros fluxos"; e cada fluxo é comparado com o período anterior, do mesmo
tamanho, quando os logs ainda guardam esse período.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from painel.dados.fontes import DIAS_DO_REGISTRO, PERIODO_PADRAO_DO_HISTORICO, PERIODOS_DO_HISTORICO
from painel.dados.modelo import ConversasNoDia, FimDaConversa, nome_do_fluxo

# Fluxos com linha própria no gráfico e na comparação; os outros vão juntos.
FLUXOS_EM_DESTAQUE = 5
# A chave dos fluxos juntos: não é código de fluxo nenhum.
OUTROS = "*outros*"


def nome(fluxo: str) -> str:
    return "Outros fluxos" if fluxo == OUTROS else nome_do_fluxo(fluxo)


def periodo(valor: Any) -> int:
    """O período escolhido no quadro, ou o padrão quando o valor não é um dos oferecidos."""
    try:
        dias = int(valor)
    except (TypeError, ValueError):
        return PERIODO_PADRAO_DO_HISTORICO
    return dias if dias in PERIODOS_DO_HISTORICO else PERIODO_PADRAO_DO_HISTORICO


def dias_do_periodo(hoje: date, dias: int, para_tras: int = 0) -> list[date]:
    """Os dias do período, do mais velho a hoje. `para_tras=1` é o período anterior,
    do mesmo tamanho, que termina na véspera do primeiro dia deste."""
    ultimo = hoje - timedelta(days=dias * para_tras)
    return [ultimo - timedelta(days=n) for n in range(dias - 1, -1, -1)]


def cabe_o_anterior(dias: int) -> bool:
    """Os logs guardam DIAS_DO_REGISTRO dias: o período e o anterior precisam caber neles."""
    return 2 * dias <= DIAS_DO_REGISTRO


def _nos_dias(linhas: Iterable[ConversasNoDia], dias: Iterable[date]) -> list[ConversasNoDia]:
    escolhidos = set(dias)
    return [x for x in linhas if x.dia in escolhidos]


def fluxos_por_volume(linhas: Iterable[ConversasNoDia]) -> list[str]:
    """Os fluxos, do que tem mais conversas ao que tem menos (no empate, pelo nome)."""
    por_fluxo = Counter[str]()
    for x in linhas:
        por_fluxo[x.fluxo] += x.conversas
    return sorted((f for f in por_fluxo if por_fluxo[f]), key=lambda f: (-por_fluxo[f], nome_do_fluxo(f)))


def _grupo(principais: Sequence[str]) -> dict[str, str]:
    return {f: f for f in principais}


def _chave(grupos: dict[str, str], fluxo: str) -> str:
    return grupos.get(fluxo, OUTROS)


def conversas_por_dia(linhas: Sequence[ConversasNoDia], dias: Sequence[date]) -> list[tuple[str, list[int]]]:
    """Uma série por fluxo em destaque e, por último, "Outros fluxos", se houver:
    as conversas que começaram em cada dia do período."""
    no_periodo = _nos_dias(linhas, dias)
    ordem = fluxos_por_volume(no_periodo)
    principais = ordem[:FLUXOS_EM_DESTAQUE]
    grupos = _grupo(principais)
    contas: dict[str, Counter[date]] = {}
    for x in no_periodo:
        contas.setdefault(_chave(grupos, x.fluxo), Counter())[x.dia] += x.conversas
    chaves = principais + ([OUTROS] if len(ordem) > FLUXOS_EM_DESTAQUE else [])
    return [(chave, [contas[chave][dia] for dia in dias]) for chave in chaves]


def fins_por_dia(linhas: Sequence[ConversasNoDia], fluxo: str, dias: Sequence[date]) -> dict[FimDaConversa, list[int]]:
    """Como as conversas de um fluxo terminaram, dia a dia, pelo dia em que começaram."""
    contas = {fim: Counter[date]() for fim in FimDaConversa}
    for x in _nos_dias(linhas, dias):
        if x.fluxo == fluxo:
            contas[x.fim][x.dia] += x.conversas
    return {fim: [contas[fim][dia] for dia in dias] for fim in FimDaConversa}


@dataclass(frozen=True)
class Contas:
    conversas: int = 0
    concluiram: int = 0
    humano: int = 0

    def parte(self, quantas: int) -> int | None:
        """A parte das conversas, em porcentagem inteira; None sem conversa."""
        return round(quantas / self.conversas * 100) if self.conversas else None


def _somar(linhas: Iterable[ConversasNoDia]) -> Contas:
    conversas = concluiram = humano = 0
    for x in linhas:
        conversas += x.conversas
        concluiram += x.conversas if x.fim is FimDaConversa.CONCLUIU else 0
        humano += x.conversas if x.fim is FimDaConversa.ENCAMINHOU else 0
    return Contas(conversas, concluiram, humano)


@dataclass(frozen=True)
class Comparacao:
    """Um fluxo (ou "Outros fluxos") neste período e no anterior, do mesmo tamanho."""

    fluxo: str
    agora: Contas
    antes: Contas


def comparar(linhas: Sequence[ConversasNoDia], hoje: date, dias: int) -> list[Comparacao]:
    """Cada fluxo em destaque, e os outros juntos, neste período e no anterior.
    Vazio quando o período anterior não cabe nos logs (veja `cabe_o_anterior`)."""
    if not cabe_o_anterior(dias):
        return []
    agora = _nos_dias(linhas, dias_do_periodo(hoje, dias))
    antes = _nos_dias(linhas, dias_do_periodo(hoje, dias, para_tras=1))
    # A ordem é a deste período; um fluxo que só teve conversa antes vem depois.
    ordem = fluxos_por_volume(agora) + [f for f in fluxos_por_volume(antes) if f not in {x.fluxo for x in agora}]
    principais = ordem[:FLUXOS_EM_DESTAQUE]
    grupos = _grupo(principais)
    chaves = principais + ([OUTROS] if len(ordem) > FLUXOS_EM_DESTAQUE else [])
    return [
        Comparacao(
            chave,
            _somar(x for x in agora if _chave(grupos, x.fluxo) == chave),
            _somar(x for x in antes if _chave(grupos, x.fluxo) == chave),
        )
        for chave in chaves
    ]


def mudanca(agora: int | None, antes: int | None) -> str:
    """A mudança em palavras: "subiu", "caiu" ou "igual"; sem o número de antes, nada."""
    if agora is None or antes is None:
        return ""
    if agora > antes:
        return "subiu"
    if agora < antes:
        return "caiu"
    return "igual"
