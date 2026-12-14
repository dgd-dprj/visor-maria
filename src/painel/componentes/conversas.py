"""As contas das conversas da Maria por dia, para as telas da Gestão do layout novo.

Tudo sai da leitura hora a hora (dados.maria_por_hora, só contagens). Cada conversa conta
no dia (e na hora) em que começou, e o motivo do atendimento humano também (11/12); o Verde,
no dia em que aconteceu. As telas Desempenho do atendimento e Resultados usam as mesmas contas, para
os números delas baterem.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from typing import NamedTuple

from painel.dados.fontes import DIAS_DO_REGISTRO
from painel.dados.modelo import FUSO, HoraDoFluxo, MariaPorHora

# Acima disso, o dia conta como um dia do Verde recusando a credencial.
RECUSA_QUE_MARCA = 0.1

# Os motivos do atendimento humano com o nome e as cores do canvas (FluxosGestao, 01/12):
# (nome, cor da barra, cor do número). Resultados e Fluxos usam os mesmos nomes.
MOTIVOS_DO_DESENHO = {
    "origem_processo_nao_suportada": ("Origem do processo não atendida", "#9b8748", "#7a6a35"),
    "rg_nao_encontrado": ("RG não encontrado no Verde", "#c98a12", "#8a5a00"),
    "falha_infra_verde": ("Falha ao consultar o Verde", "#b3261e", "#b3261e"),
    "sem_numero_processo": ("Sem o número do processo", "#55605a", "#3d4741"),
    "dados_pessoa_nao_atendidos": ("Pessoa presa fora do perfil", "#9b8748", "#7a6a35"),
    "rg_formato_invalido": ("RG em formato inválido", "#c98a12", "#8a5a00"),
    "nome_nao_confirmado": ("Nome não confirmado", "#c98a12", "#8a5a00"),
}
# Um motivo fora do desenho fica com o nome do modelo e cinza.
OUTRO_MOTIVO = ("#55605a", "#3d4741")


class Dia(NamedTuple):
    """As conversas que começaram num dia (ou num trecho de dias), e como terminaram."""

    comecaram: int = 0
    terminaram: int = 0
    humano: int = 0
    sem_resposta: int = 0
    pararam_ate2: int = 0
    pararam_ate4: int = 0
    pararam_mais: int = 0

    @property
    def concluidas(self) -> int:
        return max(self.terminaram - self.humano, 0)

    @property
    def pararam(self) -> int:
        return self.sem_resposta + self.pararam_ate2 + self.pararam_ate4 + self.pararam_mais

    def mais(self, h: HoraDoFluxo) -> Dia:
        return Dia(
            self.comecaram + h.comecaram,
            self.terminaram + h.terminaram,
            self.humano + h.humano,
            self.sem_resposta + h.sem_resposta,
            self.pararam_ate2 + h.pararam_ate2,
            self.pararam_ate4 + h.pararam_ate4,
            self.pararam_mais + h.pararam_5_ou_mais,
        )

    def __add__(self, outro: object) -> Dia:
        if not isinstance(outro, Dia):
            return NotImplemented
        return Dia(*(a + b for a, b in zip(self, outro, strict=True)))


def dia_de(momento: datetime) -> date:
    return momento.astimezone(FUSO).date()


def por_dia(valor: MariaPorHora, fluxo: str | None) -> dict[date, Dia]:
    dias: dict[date, Dia] = defaultdict(Dia)
    for h in valor.fluxos:
        if fluxo is None or h.fluxo == fluxo:
            d = dia_de(h.hora)
            dias[d] = dias[d].mais(h)
    return dias


def motivos_por_dia(valor: MariaPorHora, fluxo: str | None) -> dict[date, Counter[str]]:
    dias: dict[date, Counter[str]] = defaultdict(Counter)
    for c in valor.motivos:
        if fluxo is None or c.fluxo == fluxo:
            dias[dia_de(c.hora)][c.chave] += c.n
    return dias


def verde_por_dia(valor: MariaPorHora) -> dict[date, Counter[str]]:
    dias: dict[date, Counter[str]] = defaultdict(Counter)
    for c in valor.verde:
        dias[dia_de(c.hora)][c.chave] += c.n
    return dias


def somar(dias: dict[date, Dia], quais: Iterable[date]) -> Dia:
    total = Dia()
    for d in quais:
        total = total + dias.get(d, Dia())
    return total


def somar_motivos(dias: dict[date, Counter[str]], quais: Iterable[date]) -> Counter[str]:
    total: Counter[str] = Counter()
    for d in quais:
        total.update(dias.get(d, Counter()))
    return total


def pc(parte: float, total: float) -> int:
    return round(100 * parte / total) if total else 0


def parte(n: int, total: int) -> str:
    """ "<1%" para o que existe mas arredonda para zero."""
    return "<1%" if n and pc(n, total) == 0 else f"{pc(n, total)}%"


def trinta(agora: datetime) -> list[date]:
    """Os dias que os logs guardam, do mais velho a hoje."""
    hoje = agora.astimezone(FUSO).date()
    return [hoje - timedelta(days=n) for n in range(DIAS_DO_REGISTRO - 1, -1, -1)]


def anterior(dias: list[date], agora: datetime) -> list[date] | None:
    """O mesmo número de dias logo antes do recorte, para comparar. None se algum desses dias
    já saiu do registro (30 dias): por isso a comparação vai até 15 dias."""
    if not dias:
        return None
    n = (dias[-1] - dias[0]).days + 1
    antes = [dias[0] - timedelta(days=k) for k in range(n, 0, -1)]
    guardados = set(trinta(agora))
    return antes if all(d in guardados for d in antes) else None


def variacao(agora_: int, antes: int, em_pontos: bool, bom_subir: bool | None) -> tuple[str, str]:
    """(texto, tom) da diferença: "▲ 12%" para quantidade, "▼ 3 p.p." para porcentagem.
    O tom é bom ou ruim quando subir é bom (`bom_subir`), e suave quando não se sabe."""
    if em_pontos:
        d = agora_ - antes
        texto = "= igual" if d == 0 else f"{'▲' if d > 0 else '▼'} {abs(d)} p.p."
    elif antes == 0:
        d = agora_
        texto = "= igual" if agora_ == 0 else "▲ novo"
    else:
        d = round(100 * (agora_ - antes) / antes)
        texto = "= igual" if d == 0 else f"{'▲' if d > 0 else '▼'} {abs(d)}%"
    tom = "suave" if d == 0 or bom_subir is None else ("bom" if (d > 0) == bom_subir else "ruim")
    return texto, tom


# ── A faixa de horas (régua de horas, 11/12) ─────────────────────────────────


def faixa_de_horas(texto: object) -> tuple[int, int] | None:
    """ "14-16" vira (14, 16): das 14h às 16h, a hora do fim fora. None é o dia todo
    (também para um texto que não é uma faixa)."""
    if not isinstance(texto, str):
        return None
    try:
        de, ate = (int(p) for p in texto.split("-"))
    except ValueError:
        return None
    if not 0 <= de < ate <= 24 or (de, ate) == (0, 24):
        return None
    return de, ate


def escrever_faixa(faixa: tuple[int, int] | None) -> str:
    """ "das 14h às 16h", "das 14h às 15h", "o dia todo"."""
    return "o dia todo" if faixa is None else f"das {faixa[0]}h às {faixa[1]}h"


def hora_de(momento: datetime) -> int:
    return momento.astimezone(FUSO).hour


def so_nas_horas(valor: MariaPorHora, faixa: tuple[int, int] | None) -> MariaPorHora:
    """Só as horas da faixa, em todos os dias: as conversas que começaram nelas, e os motivos e o
    Verde que aconteceram nelas."""
    if faixa is None:
        return valor
    de, ate = faixa
    return MariaPorHora(
        tuple(h for h in valor.fluxos if de <= hora_de(h.hora) < ate),
        tuple(c for c in valor.motivos if de <= hora_de(c.hora) < ate),
        tuple(c for c in valor.verde if de <= hora_de(c.hora) < ate),
    )


def por_hora_do_dia(valor: MariaPorHora, fluxo: str | None, dias: Iterable[date]) -> list[int]:
    """As conversas que começaram em cada hora (0h a 23h), somando os dias: o volume da régua."""
    quais = set(dias)
    horas = [0] * 24
    for h in valor.fluxos:
        if (fluxo is None or h.fluxo == fluxo) and dia_de(h.hora) in quais:
            horas[hora_de(h.hora)] += h.comecaram
    return horas


def dias_do_verde_recusando(valor: MariaPorHora) -> set[date]:
    return {d for d, c in verde_por_dia(valor).items() if sum(c.values()) and c["recusadas"] / sum(c.values()) > RECUSA_QUE_MARCA}


def maior_sequencia(dias: Iterable[date]) -> list[date]:
    """A maior sequência de dias seguidos (o incidente do Verde mais longo); a mais nova no empate."""
    melhor: list[date] = []
    atual: list[date] = []
    for d in sorted(set(dias)):
        atual = [*atual, d] if atual and d - atual[-1] == timedelta(days=1) else [d]
        if len(atual) >= len(melhor):
            melhor = atual
    return melhor
