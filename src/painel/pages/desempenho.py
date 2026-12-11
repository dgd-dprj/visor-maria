"""Tela Desempenho do atendimento: se a Maria está resolvendo as conversas (canvas, NegocioApp, 30/11).

Quantas conversas terminam na Maria, quantas vão para o atendimento humano e por quê, onde
quem conversa para de responder, e se as regras do atendimento estão sendo cumpridas. Tudo
sai da mesma leitura hora a hora da tela Por aplicação (dados.maria_por_hora, só contagens),
mais os encaminhamentos por dia para a regra do motivo registrado.

O que se clica:
- um dia no gráfico de 30 dias: é o filtro de dia de todas as telas (a faixa do topo);
- o fluxo, o grupo e o motivo de "Por que não concluíram" e um trecho do histórico do
  funil, só nesta tela (`Escolha`). Clicar de novo no mesmo ponto tira o filtro.

As regras do atendimento olham sempre para os 30 dias e para hoje, com todos os fluxos:
são o que precisa ser verdade todo dia, e não mudam com o filtro.

Os exemplos de conversa usam os textos da Maria (fluxos/pessoa_presa) e respostas
fictícias, entre colchetes: nada vem de uma conversa real (regra 4).
"""

from __future__ import annotations

import base64
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from datetime import date, datetime, time, timedelta
from functools import partial
from typing import Any, NamedTuple

import dash
import plotly.graph_objects as go
from dash import ALL, Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import periodo
from painel.componentes import conversas, filtro_de_dia, graficos, intervalo, regua
from painel.componentes.blocos import aria, icone, lista_de_fontes, nota_de_fonte, quadro_do_canvas, texto_de_falha
from painel.componentes.conversas import Dia, anterior, faixa_de_horas, maior_sequencia, variacao
from painel.componentes.conversas import dia_de as _dia_de
from painel.componentes.conversas import dias_do_verde_recusando as _dias_do_verde_recusando
from painel.componentes.conversas import motivos_por_dia as _motivos_por_dia
from painel.componentes.conversas import parte as _parte
from painel.componentes.conversas import pc as _pc
from painel.componentes.conversas import por_dia as _por_dia
from painel.componentes.conversas import somar as _somar
from painel.componentes.conversas import trinta as _trinta
from painel.componentes.conversas import verde_por_dia as _verde_por_dia
from painel.componentes.formato import MESES, numero
from painel.dados import obter_fonte
from painel.dados.fontes import DIAS_DO_REGISTRO
from painel.dados.modelo import (
    FUSO,
    NOME_DO_FLUXO,
    TIPOS_DE_PROBLEMA,
    Ambiente,
    Destino,
    EncaminhamentoNoDia,
    Estado,
    Leitura,
    MariaPorHora,
    TipoDeProblema,
    nome_do_desfecho,
    nome_do_fluxo,
    tipo_do_motivo,
)
from painel.dados.telas import ler_ja

dash.register_page(__name__, path="/desempenho", name="Desempenho do atendimento", order=2, title="Desempenho do atendimento · Visor")

TELA = "desempenho"
ID_DO_PERIODO = "desemp-periodo"
PADRAO = periodo.Escolha.TRINTA_DIAS
intervalo.registrar(ID_DO_PERIODO, TELA, PADRAO, com_ligados=False)
# A régua de horas (11/12): a faixa de horas vale para todos os dias do período.
ID_DAS_HORAS = "desemp-horas"
regua.registrar(ID_DAS_HORAS)
CLIQUE = "desemp-clique"
filtro_de_dia.registrar(TELA, "Os indicadores, os motivos e o funil passam a ser só daquele dia.", "As regras do atendimento seguem com hoje e os 30 dias.")

MARIA_TIPOS = ("IA generativa", "Conversa com fluxos", "Integrações externas")
VERDE_NORMAL = 0.9
# O nome curto do fluxo de plano de saúde, como no canvas.
NOME_CURTO_DO_FLUXO = {"84433c84-4776-4b05-a5a0-af8012d8eced": "Plano de saúde"}

# ── Os grupos e os motivos ───────────────────────────────────────────────────

PARARAM = "pararam"
# As conversas que pararam, pelo número de respostas que deram (contadas no dia em que começaram).
PARADAS = {
    "parou_0": ("Pararam na 1ª pergunta, sem responder", "nenhuma"),
    "parou_2": ("Pararam no número do processo ou no RG", "1 ou 2"),
    "parou_4": ("Pararam na confirmação do nome ou no parentesco", "3 ou 4"),
    "parou_5": ("Pararam no CPF ou no cadastro de quem conversa", "5 ou mais"),
}
GRUPOS: dict[str, tuple[str, str, str]] = {  # chave: (nome, tom, quem pode agir)
    TipoDeProblema.FORA: (TIPOS_DE_PROBLEMA[TipoDeProblema.FORA][0], "dourado", "Regra do serviço"),
    TipoDeProblema.FALHA: (TIPOS_DE_PROBLEMA[TipoDeProblema.FALHA][0], "ruim", "Equipe técnica e Verde"),
    TipoDeProblema.IDENTIFICACAO: (TIPOS_DE_PROBLEMA[TipoDeProblema.IDENTIFICACAO][0], "azul", "Perguntas da conversa"),
    TipoDeProblema.ENTENDIMENTO: (TIPOS_DE_PROBLEMA[TipoDeProblema.ENTENDIMENTO][0], "rosa", "Perguntas da conversa"),
    TipoDeProblema.SEM_MOTIVO: (TIPOS_DE_PROBLEMA[TipoDeProblema.SEM_MOTIVO][0], "suave", "Equipe técnica"),
    PARARAM: ("Pararam no meio", "suave", "Perguntas da conversa"),
}


def grupo_do(motivo: str) -> str:
    return PARARAM if motivo in PARADAS else str(tipo_do_motivo(motivo))


# Os nomes do canvas (NegocioApp, 01/12) nesta tela.
NOME_DO_DESENHO = {
    "falha_infra_verde": "Verde fora do ar",
    "rg_nao_encontrado": "RG não encontrado no Verde",
    "sem_numero_processo": "Não tinha o número do processo",
    "dados_pessoa_nao_atendidos": "Pessoa presa fora do perfil que a Maria atende",
    "origem_processo_nao_suportada": "Origem do processo não atendida",
    "rg_formato_invalido": "RG em formato inválido",
}
NOME_DO_GRUPO_NO_DESENHO: dict[str, str] = {TipoDeProblema.FORA: "Fora do que a Maria atende", TipoDeProblema.IDENTIFICACAO: "Não deu para identificar o caso"}


def nome_do(motivo: str) -> str:
    return PARADAS[motivo][0] if motivo in PARADAS else NOME_DO_DESENHO.get(motivo) or nome_do_desfecho(motivo)


def nome_do_grupo(grupo: str, motivos: Iterable[str]) -> str:
    """O nome do grupo como no canvas. "Falha do Verde" só quando a falha é toda do Verde."""
    if grupo == TipoDeProblema.FALHA:
        return "Falha do Verde" if all(m == "falha_infra_verde" for m in motivos if grupo_do(m) == grupo) else GRUPOS[grupo][0]
    return NOME_DO_GRUPO_NO_DESENHO.get(grupo, GRUPOS[grupo][0])


# O caminho do fluxo de pessoa presa e o que cada motivo quer dizer nele.
PASSOS = ("Tem o número do processo?", "Número do processo", "RG da pessoa presa", "Confirma o nome", "Parentesco", "CPF de quem conversa", "Conclusão")
TX = {
    "tem_proc": "Você tem o número do processo da pessoa que está presa?",
    "num_proc": "Qual o número do processo? Informe apenas os números.",
    "rg": "Qual o RG da pessoa presa? Pode escrever só os números ou com pontos e traço.",
    "confirma": "Confirma que a pessoa presa é [nome que o Verde devolveu]?",
    "parentesco": "Qual seu parentesco com a pessoa presa?",
    "cpf": "Qual o seu CPF? Informe apenas os números.",
    "handoff": "Não consegui confirmar os dados da pessoa presa. Vou encaminhar seu atendimento pra equipe verificar com mais calma.",
    "origem": "Já confirmei os dados da pessoa presa, mas o processo informado tem uma origem que ainda não consigo tratar por aqui. "
    "Vou encaminhar seu atendimento pra equipe dar continuidade.",
    "sem_num": "Já confirmei os dados da pessoa presa, mas como você não tem o número do processo, vou encaminhar seu atendimento "
    "pra equipe localizar isso e dar continuidade.",
    "rg_nao": "Não encontrei ninguém com esse RG (tentativa 1 de 3). Quer tentar de novo?",
    "rg_fmt": "Não consegui ler esse RG (tentativa 1 de 3). Escreva só os números do RG da pessoa presa, sem letras. Por exemplo: 123456789.",
}
ENCAMINHOU = "encaminhou ao atendimento humano"
PAROU = "parou aqui"


class Explica(NamedTuple):
    quer: str
    feitos: tuple[int, ...]
    fim: int
    nota: str
    conversa: tuple[tuple[str, str], ...]  # (quem: "maria", "pessoa", "evento" ou "fim", texto)
    parou: bool = False
    pulou: tuple[int, ...] = ()
    regra: tuple[tuple[str, tuple[str, ...]], ...] = ()


EXPLICA = {
    "origem_processo_nao_suportada": Explica(
        "A Maria confirmou a pessoa presa, mas o processo é de um sistema que ela ainda não consulta, ou o Verde não achou o número informado.",
        (0, 1, 2, 3, 4, 5),
        6,
        ENCAMINHOU,
        (
            ("maria", TX["num_proc"]),
            ("pessoa", "[número do processo]"),
            ("evento", "o Verde diz de qual sistema é o processo"),
            ("maria", TX["confirma"]),
            ("pessoa", "Sim"),
            ("evento", "parentesco e CPF respondidos"),
            ("fim", TX["origem"]),
        ),
    ),
    "dados_pessoa_nao_atendidos": Explica(
        "A pessoa presa foi confirmada, mas o cadastro dela no Verde não bate com a regra abaixo (por exemplo, não é condenada ou está em "
        "outro regime). A equipe avalia o caso.",
        (0, 1, 2, 3, 4, 5),
        6,
        ENCAMINHOU,
        (
            ("maria", TX["confirma"]),
            ("pessoa", "Sim"),
            ("evento", "parentesco e CPF respondidos"),
            ("evento", "o Verde devolve tipo de preso, situação e regime"),
            ("fim", TX["handoff"]),
        ),
        regra=(
            ("Tipo de preso", ("CONDENADO",)),
            ("Regime", ("FECHADO", "SEMIABERTO")),
            (
                "Situação",
                (
                    "ATIVO",
                    "RESDOM",
                    "TRABALHO EXTRAMURO",
                    "BAIXA HOSPITALAR",
                    "VPF",
                    "VPF/TRABALHO EXTRAMURO",
                    "VPF/ATIVIDADE EDUCACIONAL",
                    "ABERTO/DOMICÍLIO COVID 19",
                ),
            ),
        ),
    ),
    "falha_infra_verde": Explica(
        "A Maria consultou o Verde e ele não respondeu (fora do ar ou credencial recusada). Quem conversava fez tudo certo.",
        (0, 1),
        2,
        "o Verde não respondeu",
        (("maria", TX["rg"]), ("pessoa", "[RG]"), ("evento", "o Verde não respondeu"), ("fim", TX["handoff"])),
    ),
    "rg_nao_encontrado": Explica(
        "O Verde não achou nenhuma pessoa presa com o RG informado, nas 3 tentativas.",
        (0, 1),
        2,
        "3 tentativas sem achar",
        (
            ("maria", TX["rg"]),
            ("pessoa", "[RG]"),
            ("maria", TX["rg_nao"]),
            ("pessoa", "Sim"),
            ("evento", "mais 2 RGs que o Verde também não achou"),
            ("fim", TX["handoff"]),
        ),
    ),
    "sem_numero_processo": Explica(
        "Quem conversava não tinha o número do processo. A Maria confirma a pessoa presa pelo RG e encaminha para a equipe localizar o processo.",
        (0, 2, 3, 4, 5),
        6,
        ENCAMINHOU,
        (
            ("maria", TX["tem_proc"]),
            ("pessoa", "Não"),
            ("maria", TX["rg"]),
            ("pessoa", "[RG]"),
            ("evento", "nome confirmado, parentesco e CPF respondidos"),
            ("fim", TX["sem_num"]),
        ),
        pulou=(1,),
    ),
    "rg_formato_invalido": Explica(
        "O que foi escrito no lugar do RG não pôde ser lido (letras, um CPF ou outro número), 3 vezes seguidas.",
        (0, 1),
        2,
        "3 vezes sem conseguir ler",
        (
            ("maria", TX["rg"]),
            ("pessoa", "[texto que não é um RG]"),
            ("maria", TX["rg_fmt"]),
            ("evento", "mais 2 vezes sem conseguir ler"),
            ("fim", TX["handoff"]),
        ),
    ),
    "nome_nao_confirmado": Explica(
        "O Verde achou alguém com o RG, mas quem conversava disse que o nome não é o da pessoa presa.",
        (0, 1, 2),
        3,
        "respondeu que não",
        (("maria", TX["rg"]), ("pessoa", "[RG]"), ("maria", TX["confirma"]), ("pessoa", "Não"), ("fim", TX["handoff"])),
    ),
    "parou_0": Explica(
        "A conversa começou, a Maria fez a primeira pergunta e ninguém respondeu.",
        (),
        0,
        PAROU,
        (("maria", TX["tem_proc"]), ("evento", "sem resposta")),
        parou=True,
    ),
    "parou_2": Explica(
        "Deram 1 ou 2 respostas: disseram se têm o processo e pararam quando a Maria pediu o número do processo ou o RG.",
        (0, 1),
        2,
        PAROU,
        (
            ("maria", TX["tem_proc"]),
            ("pessoa", "Sim"),
            ("maria", TX["num_proc"]),
            ("pessoa", "[número do processo]"),
            ("maria", TX["rg"]),
            ("evento", "sem resposta"),
        ),
        parou=True,
    ),
    "parou_4": Explica(
        "Deram 3 ou 4 respostas: passaram do processo e do RG, e pararam quando a Maria pediu para confirmar o nome, perguntou se queriam "
        "tentar outro RG ou pediu o parentesco.",
        (0, 1, 2, 3),
        4,
        PAROU,
        (
            ("maria", TX["rg"]),
            ("pessoa", "[RG]"),
            ("maria", TX["confirma"]),
            ("pessoa", "Sim"),
            ("maria", TX["parentesco"]),
            ("evento", "sem resposta"),
        ),
        parou=True,
    ),
    "parou_5": Explica(
        "Deram 5 respostas ou mais: chegaram perto do fim e pararam no CPF de quem conversa ou no cadastro (nome e data de nascimento).",
        (0, 1, 2, 3, 4),
        5,
        PAROU,
        (("maria", TX["parentesco"]), ("pessoa", "[parentesco]"), ("maria", TX["cpf"]), ("evento", "sem resposta")),
        parou=True,
    ),
}


# ── O que se escolheu ────────────────────────────────────────────────────────


PESSOA_PRESA = "3df874f2-675a-4c43-9ec7-480f7c702f50"


class Escolha(NamedTuple):
    # Como no canvas (NegocioApp, 01/12): a tela abre no fluxo Pessoa presa, e os botões trocam de fluxo.
    fluxo: str | None = PESSOA_PRESA
    grupo: str | None = None
    motivo: str | None = None
    trecho: str | None = None  # "2026-11-16:2026-11-22", uma linha do histórico do funil
    faixa: str | None = None  # "Por que não concluíram": "mes" ou uma semana "2026-11-01:2026-11-07"
    comparar: str | None = None  # "sim": os indicadores mostram a diferença para o período anterior

    @staticmethod
    def de(guardado: Any) -> Escolha:
        if not isinstance(guardado, dict):
            return Escolha()
        valores = [guardado.get(c) for c in Escolha._fields]
        limpo = [v if isinstance(v, str) and v else None for v in valores]
        return Escolha(limpo[0] or PESSOA_PRESA, *limpo[1:])

    @property
    def dias_da_faixa(self) -> tuple[date, date] | None:
        try:
            inicio, fim = (date.fromisoformat(p) for p in (self.faixa or "").split(":"))
        except ValueError:
            return None
        return inicio, fim

    def guardar(self) -> dict[str, Any]:
        return self._asdict()

    @property
    def dias_do_trecho(self) -> tuple[date, date] | None:
        try:
            inicio, fim = (date.fromisoformat(p) for p in (self.trecho or "").split(":"))
        except ValueError:
            return None
        return inicio, fim


def _trocar(atual: str | None, novo: str) -> str | None:
    return None if atual == novo else novo


def proxima(atual: Escolha, gatilho: Any) -> tuple[Escolha, bool]:
    """A escolha depois de um clique, e se o dia escolhido também sai."""
    if not isinstance(gatilho, dict):
        return atual, False
    o, v = gatilho.get("o"), str(gatilho.get("v", ""))
    if o == "fluxo":
        return atual._replace(fluxo=v or PESSOA_PRESA), False
    if o == "grupo":
        return atual._replace(grupo=None if v == "todos" else _trocar(atual.grupo, v), motivo=None), False
    if o == "motivo":
        return atual._replace(motivo=v), False
    if o == "faixa":
        # A faixa do mês vale para "Por que não concluíram"; o dia e o trecho escolhidos saem.
        return atual._replace(faixa=None if v == "filtro" else v, trecho=None, motivo=None), True
    if o == "trecho":
        return atual._replace(trecho=_trocar(atual.trecho, v)), True
    if o == "comparar":
        return atual._replace(comparar=_trocar(atual.comparar, "sim")), False
    if o == "tirar":
        if v == "tudo":
            return Escolha(atual.fluxo), True
        if v in ("dia", "periodo", "horas"):
            # O período e as horas saem em `escolher`, que volta os dois filtros ao padrão.
            return atual, v == "dia"
        return {"trecho": atual._replace(trecho=None), "grupo": atual._replace(grupo=None, motivo=None)}.get(v, atual), False
    return atual, False


# ── As leituras ──────────────────────────────────────────────────────────────


class Leituras(NamedTuple):
    agora: datetime
    periodo: periodo.Periodo
    horas: Leitura[MariaPorHora]
    encaminhamentos: Leitura[list[EncaminhamentoNoDia]]
    dia: date | None = None
    horas_do_dia: tuple[int, int] | None = None  # a faixa da régua; None é o dia todo

    def todas(self) -> list[Leitura[Any]]:
        return [self.horas, self.encaminhamentos]


def ler(escolha: str | None, data: str | None, mes: str | None, dia: date | None = None, horas_do_dia: tuple[int, int] | None = None) -> Leituras:
    agora = datetime.now(FUSO)
    fonte = obter_fonte()
    horas = ler_ja(partial(fonte.maria_por_hora, Ambiente.PRODUCAO))
    encaminhamentos = ler_ja(partial(fonte.encaminhamentos_por_dia, Ambiente.PRODUCAO))
    return Leituras(
        agora,
        periodo.montar(escolha or periodo.Escolha.TRINTA_DIAS, data, agora, mes),
        horas.result(),
        encaminhamentos.result(),
        dia,
        horas_do_dia,
    )


# ── As contas ────────────────────────────────────────────────────────────────


def _dias_do_recorte(dados: Leituras, escolha: Escolha) -> list[date]:
    """Os dias que os indicadores, os motivos e o funil contam: o período, o dia escolhido
    no gráfico ou o trecho do histórico."""
    if dados.dia:
        return [dados.dia]
    trecho = escolha.dias_do_trecho
    if trecho:
        return [d for d in dados.periodo.dias if trecho[0] <= d <= trecho[1]]
    return list(dados.periodo.dias)


def _mes_da_faixa(dados: Leituras) -> date:
    """O mês da linha "dentro de": o mês do filtro, ou o mês de hoje (como no canvas)."""
    return dados.periodo.primeiro_dia if dados.periodo.escolha is periodo.Escolha.MES else dados.agora.date()


def _semanas_do_mes(dados: Leituras) -> list[list[date]]:
    """As semanas do mês (1 a 7, 8 a 14, ...), só com os dias que os logs guardam."""
    mes = _mes_da_faixa(dados)
    guardados = set(_trinta(dados.agora))
    semanas = []
    for inicio in (1, 8, 15, 22, 29):
        dias = [mes.replace(day=d) for d in range(inicio, inicio + 7) if _dia_existe(mes, d)]
        dias = [d for d in dias if d in guardados]
        if dias:
            semanas.append(dias)
    return semanas


def _dia_existe(mes: date, dia: int) -> bool:
    try:
        mes.replace(day=dia)
    except ValueError:
        return False
    return True


def _dias_do_por_que(dados: Leituras, escolha: Escolha) -> list[date]:
    """Os dias de "Por que não concluíram": o dia ou o trecho escolhidos; senão a faixa do mês
    (o mês todo ou uma semana); senão o período do filtro."""
    if dados.dia or escolha.dias_do_trecho or not escolha.faixa:
        return _dias_do_recorte(dados, escolha)
    semanas = _semanas_do_mes(dados)
    if escolha.faixa == "mes":
        return [d for s in semanas for d in s]
    faixa = escolha.dias_da_faixa
    return [d for s in semanas for d in s if faixa and faixa[0] <= d <= faixa[1]]


def _rotulo(dias: list[date]) -> str:
    if not dias:
        return "nenhum dia"
    return f"{dias[0]:%d/%m}" if len(dias) == 1 else f"{dias[0]:%d/%m} a {dias[-1]:%d/%m}"


def _botao(o: str, v: Any, filhos: Any, classe: str, escolhido: bool, dica: str = "", **extra: Any) -> html.Button:
    return html.Button(
        filhos,
        id={"tipo": CLIQUE, "o": o, "v": str(v)},
        n_clicks=0,
        className=classe + (" escolhido" if escolhido else ""),
        title=dica or None,
        **aria(pressed="true" if escolhido else "false"),
        **extra,
    )


COR_DO_TOM = {"bom": "#114e2f", "dourado": "#9b8748", "suave": "#55605a", "atencao": "#c98a12", "ruim": "#b3261e"}


def _mini(valores: list[float], tom: str) -> html.Img:
    """A tendência dos 30 dias numa linha com a área clara embaixo, como no canvas: só a forma."""
    cor = COR_DO_TOM.get(tom, "#55605a")
    largura, altura, folga = 220, 40, 4
    maior, menor = max(valores, default=0), min(valores, default=0)
    if len(valores) < 2 or maior == menor:
        linha, area = "M0,26L220,26", ""
    else:
        k = (altura - 2 * folga) / (maior - menor)
        pontos = [f"{i * largura / (len(valores) - 1):.1f},{altura - folga - (v - menor) * k:.1f}" for i, v in enumerate(valores)]
        linha = "M" + "L".join(pontos)
        area = f"{linha}L{largura},{altura}L0,{altura}Z"
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {largura} {altura}" preserveAspectRatio="none">'
        + (f'<path d="{area}" fill="{cor}" fill-opacity="0.12"/>' if area else "")
        + f'<path d="{linha}" fill="none" stroke="{cor}" stroke-width="2" stroke-linejoin="round" vector-effect="non-scaling-stroke"/></svg>'
    )
    return html.Img(src="data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode(), alt="", className="desemp-mini")


def _quanto(dados: Leituras, escolha: Escolha, dias: list[date]) -> str:
    """O recorte em palavras curtas, como no canvas: "30 dias", "7 dias", "hoje", "novembro"."""
    if dados.dia or escolha.dias_do_trecho:
        return _rotulo(dias)
    p = dados.periodo
    if p.escolha is periodo.Escolha.MES:
        return MESES[p.primeiro_dia.month - 1]
    if p.escolha is periodo.Escolha.HOJE:
        return "hoje"
    if p.escolha in (periodo.Escolha.SETE_DIAS, periodo.Escolha.QUINZE_DIAS, periodo.Escolha.TRINTA_DIAS):
        return periodo.ROTULOS[p.escolha]
    return _rotulo(dias)


# ── Os indicadores ───────────────────────────────────────────────────────────


def _cartao(
    titulo: str,
    valor: str,
    unidade: str,
    tom: str,
    tendencia: list[float],
    leituras: list[Leitura[Any]],
    agora: datetime,
    parte: float | None = None,
    barra: str = "",
    barra_parte: float | None = None,
    fonte: str = "logs dos fluxos",
    compara: Any = None,
) -> html.Article:
    centro: list[Any] = []
    if parte is not None:
        centro.append(
            html.Div(
                html.Span(f"{round(100 * parte)}%", className="desemp-anel-texto"),
                className=f"porapp-anel desemp-anel porapp-anel-{tom}",
                style={"--parte": f"{max(0.0, min(parte, 1.0)):.3f}"},
                **aria(hidden="true"),
            )
        )
    centro.append(
        html.Div(
            [
                html.Span(valor, className=f"desemp-valor tom-{tom}"),
                html.Span(unidade, className="desemp-unidade"),
                html.Span(
                    html.Span(style={"width": f"{100 * max(0.0, min(barra_parte, 1.0)):.0f}%", "background": COR_DO_TOM.get(tom, "#114e2f")}),
                    className="desemp-barra",
                )
                if barra_parte is not None
                else None,
                html.Span(barra, className="desemp-barra-texto") if barra else None,
                compara,
            ],
            className="desemp-numeros",
        )
    )
    return html.Article(
        [
            html.Div(
                [html.Span(titulo, className="porapp-medidor-titulo"), html.Span("meta a definir", className="desemp-meta")], className="desemp-cartao-topo"
            ),
            html.Div(centro, className="desemp-cartao-meio"),
            _mini(tendencia, tom),
            html.Div(
                [
                    html.Span([icone("camadas"), fonte], className="desemp-fonte"),
                    nota_de_fonte(leituras, agora),
                    html.Span([icone("pessoa"), "DGD"], className="desemp-resp"),
                ],
                className="desemp-cartao-pe",
            ),
        ],
        className="desemp-cartao",
        **aria(label=f"{titulo}: {valor}, {unidade}"),
    )


def ultimo_dia(dias: list[date], agora: datetime, faixa: tuple[int, int] | None) -> tuple[date, bool]:
    """O dia dos três cartões de um dia só (conversas, Verde e maior motivo): o último do recorte.
    Com uma faixa de horas que hoje ainda não começou (Noite às 15h), o dia anterior do recorte,
    para o cartão não dizer "nenhuma" só porque a hora não chegou (11/12). Se o recorte é só hoje,
    (hoje, True): a faixa de hoje ainda não chegou."""
    hoje = agora.astimezone(FUSO).date()
    dia = dias[-1] if dias else hoje
    if faixa is None or dia != hoje or agora.astimezone(FUSO).hour >= faixa[0]:
        return dia, False
    return (dias[-2], False) if len(dias) > 1 else (dia, True)


def _indicadores(dados: Leituras, escolha: Escolha, valor: MariaPorHora) -> html.Section:
    """Os seis indicadores do canvas: as conversas, o Verde e o maior motivo no último dia do
    recorte; concluídas, atendimento humano e paradas no recorte inteiro."""
    por_dia = _por_dia(valor, escolha.fluxo)
    motivos = _motivos_por_dia(valor, escolha.fluxo)
    verde = _verde_por_dia(valor)
    trinta = _trinta(dados.agora)
    dias = _dias_do_recorte(dados, escolha)
    quanto = _quanto(dados, escolha, dias)
    if dados.horas_do_dia is not None:
        quanto += f", {regua.rotulo(dados.horas_do_dia)}"
    t = _somar(por_dia, dias)
    leitura = [dados.horas]
    faixa = dados.horas_do_dia
    dia, ainda_nao = ultimo_dia(dias, dados.agora, faixa)
    no_dia = "hoje" if dia == dados.agora.date() else f"em {dia:%d/%m}"
    nao_chegou = f"hoje ainda não chegou às {faixa[0]}h" if faixa else ""
    cartoes: list[Any] = []

    recorde_dia = max(trinta, key=lambda d: por_dia.get(d, Dia()).comecaram)
    recorde = por_dia.get(recorde_dia, Dia()).comecaram
    n_dia = por_dia.get(dia, Dia()).comecaram
    cartoes.append(
        _cartao(
            f"CONVERSAS EM {dia:%d/%m}",
            "ainda não" if ainda_nao else numero(n_dia),
            nao_chegou if ainda_nao else "conversas que começaram no dia" + (f", {regua.rotulo(faixa)}" if faixa else ""),
            "suave" if ainda_nao else "bom",
            [float(por_dia.get(d, Dia()).comecaram) for d in trinta],
            leitura,
            dados.agora,
            barra=f"{_pc(n_dia, recorde)}% do recorde: {numero(recorde)} em {recorde_dia:%d/%m}" if recorde and not ainda_nao else "",
            barra_parte=n_dia / recorde if recorde and not ainda_nao else None,
        )
    )

    def parte_do_dia(campo: str) -> list[float]:
        return [_pc(getattr(por_dia.get(d, Dia()), campo), por_dia.get(d, Dia()).comecaram) for d in trinta]

    # Comparar com o período anterior (desligado por padrão): a diferença em pontos percentuais.
    antes = anterior(dias, dados.agora) if escolha.comparar else None
    t_antes = _somar(por_dia, antes) if antes else None

    def compara(campo: str, bom_subir: bool) -> html.Span | None:
        if antes is None or t_antes is None or not (t.comecaram or t_antes.comecaram):
            return None
        texto, tom_ = variacao(_pc(getattr(t, campo), t.comecaram), _pc(getattr(t_antes, campo), t_antes.comecaram), True, bom_subir)
        return html.Span(
            [html.Strong(texto, className=f"tom-{tom_}"), html.Span(f"vs {_rotulo(antes)}", className="desemp-compara-quando")],
            className="result-compara desemp-compara",
        )

    for titulo, campo, tom, bom_subir in (
        ("CONCLUÍDAS NA MARIA", "concluidas", "bom", True),
        ("ATENDIMENTO HUMANO", "humano", "dourado", False),
        ("PARARAM NO MEIO", "pararam", "suave", False),
    ):
        n = getattr(t, campo)
        cartoes.append(
            _cartao(
                titulo,
                numero(n),
                f"de {numero(t.comecaram)} conversas · {quanto}",
                tom,
                parte_do_dia(campo),
                leitura,
                dados.agora,
                parte=n / t.comecaram if t.comecaram else 0.0,
                compara=compara(campo, bom_subir),
            )
        )

    v = verde.get(dia, Counter())
    total_verde = sum(v.values())
    aceitas = v["aceitas"] / total_verde if total_verde else 0.0
    cartoes.append(
        _cartao(
            "VERDE ACEITOU A CONSULTA",
            "ainda não" if ainda_nao else numero(v["aceitas"]) if total_verde else "nenhuma",
            nao_chegou
            if ainda_nao
            else f"de {numero(total_verde)} consultas {no_dia} · {numero(total_verde - v['aceitas'])} com erro"
            if total_verde
            else f"consulta {no_dia}",
            "suave" if ainda_nao else "bom" if aceitas >= VERDE_NORMAL or not total_verde else "atencao",
            [_pc(verde.get(d, Counter())["aceitas"], sum(verde.get(d, Counter()).values())) for d in trinta],
            leitura,
            dados.agora,
            parte=aceitas if total_verde else None,
            fonte="integração Verde",
        )
    )

    m = motivos.get(dia, Counter())
    if m:
        maior, n = m.most_common(1)[0]
        total = sum(m.values())
        nome = nome_do(maior)
        cartoes.append(
            _cartao(
                "MAIOR MOTIVO DO ATEND. HUMANO",
                numero(n),
                nome[:1].lower() + nome[1:],
                "dourado",
                [float(motivos.get(d, Counter())[maior]) for d in trinta],
                leitura,
                dados.agora,
                barra=f"{_pc(n, total)}% dos {numero(total)} encaminhamentos de {dia:%d/%m}",
                barra_parte=n / total,
            )
        )
    else:
        cartoes.append(
            _cartao(
                "MAIOR MOTIVO DO ATEND. HUMANO",
                "ainda não" if ainda_nao else "nenhum",
                nao_chegou if ainda_nao else f"encaminhamento {no_dia}",
                "suave",
                [0.0] * len(trinta),
                leitura,
                dados.agora,
            )
        )
    return html.Section(
        [
            html.Div(
                [
                    html.Div(
                        [html.H2("Indicadores do atendimento"), html.Span("os números que mostram se a Maria está atendendo bem", className="porapp-sub")],
                        className="porapp-topo-titulo",
                    ),
                    html.Span(f"{len(cartoes)} indicadores declarados · 0 com meta", className="desemp-resumo"),
                ],
                className="desemp-indicadores-topo",
            ),
            html.Div(cartoes, className="desemp-cartoes"),
        ],
        className="desemp-indicadores",
        **aria(label="Indicadores do atendimento"),
    )


# ── Os 30 dias por fluxo ─────────────────────────────────────────────────────


def _figura_dos_30_dias(dados: Leituras, por_dia: dict[date, Dia], recusando: set[date], tema: str | None) -> go.Figure:
    c = graficos.cores(tema)
    dourado = c.get("dourado", c["rosa"])
    trinta = _trinta(dados.agora)
    x = [datetime.combine(d, time(12), tzinfo=FUSO) for d in trinta]
    dias = [por_dia.get(d, Dia()) for d in trinta]
    figura = go.Figure()
    for nome, valores, cor in (
        ("concluídas na Maria", [d.concluidas for d in dias], c["bom"]),
        ("atendimento humano", [d.humano for d in dias], dourado),
        ("pararam", [d.pararam for d in dias], c["outro"]),
    ):
        figura.add_bar(x=x, y=valores, name=nome, marker_color=cor, hovertemplate=f"%{{x|%d/%m}}: %{{y}} {nome}<extra></extra>")
    figura.add_scatter(
        x=x,
        y=[_pc(d.concluidas, d.comecaram) if d.comecaram else None for d in dias],
        yaxis="y2",
        mode="lines+markers",
        line={"color": c["bom"], "width": 2},
        marker={"size": 4},
        hovertemplate="%{x|%d/%m}: %{y}% concluídas<extra></extra>",
    )
    for d in sorted(recusando):
        inicio = datetime.combine(d, time(), tzinfo=FUSO)
        figura.add_vrect(x0=inicio, x1=inicio + timedelta(days=1), fillcolor=c["ruim"], opacity=0.08, layer="below", line_width=0)
    # O rótulo do canvas no meio da maior sequência de dias do 401.
    seguidos = maior_sequencia(recusando)
    if seguidos:
        meio = (
            datetime.combine(seguidos[0], time(), tzinfo=FUSO)
            + (datetime.combine(seguidos[-1], time(), tzinfo=FUSO) + timedelta(days=1) - datetime.combine(seguidos[0], time(), tzinfo=FUSO)) / 2
        )
        figura.add_annotation(
            x=meio,
            y=1,
            yref="paper",
            yanchor="bottom",
            text="<b>401 do Verde</b>",
            showarrow=False,
            font={"family": "JetBrains Mono", "size": 11, "color": c["ruim"]},
        )
    maior_pc = max((_pc(d.concluidas, d.comecaram) for d in dias if d.comecaram), default=0)
    figura.update_layout(
        **graficos.layout_base(tema),
        barmode="stack",
        barcornerradius=2,
        height=240,
        xaxis={"showgrid": False, "fixedrange": True, "tickformat": "%d/%m"},
        yaxis={"gridcolor": c["grade"], "fixedrange": True},
        yaxis2={
            "overlaying": "y",
            "side": "right",
            "range": [0, max(40, maior_pc + 5)],
            "dtick": 10,
            "ticksuffix": "%",
            "showgrid": False,
            "fixedrange": True,
            "tickfont": {"color": c["bom"]},
        },
    )
    return filtro_de_dia.destacar(figura, dados.dia, tema)


def _trinta_dias(dados: Leituras, escolha: Escolha, valor: MariaPorHora | None, tema: str | None, recusando: set[date] | None = None) -> html.Section:
    """Os 30 dias de um fluxo, como no canvas: um botão por fluxo (também os sem conversa), as
    barras de como terminaram e a parte concluída na linha. O clique num dia filtra a tela.
    `recusando`: os dias do 401 do Verde, contados no dia todo (a régua de horas não muda isso)."""
    fluxos: Counter[str] = Counter()
    trinta = _trinta(dados.agora)
    for h in valor.fluxos if valor else ():
        if _dia_de(h.hora) in set(trinta):
            fluxos[h.fluxo] += h.comecaram
    todos = [*NOME_DO_FLUXO, *(f for f in sorted(fluxos, key=lambda f: -fluxos[f]) if f not in NOME_DO_FLUXO)]
    botoes = [
        _botao(
            "fluxo",
            f,
            [NOME_CURTO_DO_FLUXO.get(f, nome_do_fluxo(f)), html.Span(numero(fluxos[f]), className="desemp-fluxo-n")],
            "desemp-fluxo",
            escolha.fluxo == f,
            f"{nome_do_fluxo(f)}: {numero(fluxos[f])} conversas em 30 dias",
        )
        for f in todos
    ]
    por_dia = _por_dia(valor, escolha.fluxo) if valor else {}
    legenda = html.Div(
        [
            html.Span([html.Span(className="porapp-escala", style={"background": "#114e2f"}), "concluídas na Maria"]),
            html.Span([html.Span(className="porapp-escala", style={"background": "#9b8748"}), "atendimento humano"]),
            html.Span([html.Span(className="porapp-escala", style={"background": "#c9cec5"}), "pararam"]),
            html.Span([html.Span(className="porapp-legenda-barra desemp-linha"), "% concluídas (eixo da direita)"]),
        ],
        className="porapp-legenda",
    )
    total = sum(d.comecaram for d in por_dia.values())
    nome = NOME_CURTO_DO_FLUXO.get(escolha.fluxo or PESSOA_PRESA, nome_do_fluxo(escolha.fluxo or PESSOA_PRESA)).lower()
    corpo: list[Any] = [html.Div(botoes, className="desemp-fluxos", role="group", **aria(label="Escolher fluxo"))]
    if valor is None:
        corpo.append(
            texto_de_falha(dados.horas)
            if dados.horas.estado is Estado.INDISPONIVEL
            else html.P("Nenhuma conversa nos logs dos últimos 30 dias.", className="texto-vazio")
        )
    if recusando is None:
        recusando = _dias_do_verde_recusando(valor) if valor else set()
    corpo.append(filtro_de_dia.grafico(TELA, "dias", _figura_dos_30_dias(dados, por_dia, recusando, tema)))
    if valor is not None and not total:
        corpo.append(html.Div(f"Nenhuma conversa de {nome} nos 30 dias.", className="porapp-vazio"))
    corpo.append(
        html.P(
            'Clique num dia para ver só ele nos indicadores, em "Por que não concluíram" e no funil; clique de novo para tirar. '
            "Cada conversa conta no dia em que começou; as de hoje que ainda não terminaram aparecem como paradas.",
            className="porapp-nota",
        )
    )
    sub = f"{numero(total)} {'conversa' if total == 1 else 'conversas'} · {trinta[0]:%d/%m} a {trinta[-1]:%d/%m}"
    if dados.horas_do_dia is not None:
        sub += f" · {conversas.escrever_faixa(dados.horas_do_dia)}"
    return quadro_do_canvas(f"30 dias de {nome}", sub, legenda, corpo, [dados.horas], dados.agora, "desemp-quadro")


# ── Por que não concluíram ───────────────────────────────────────────────────


def _contagens(dados: Leituras, escolha: Escolha, valor: MariaPorHora) -> tuple[Counter[str], dict[str, dict[date, int]]]:
    """Os motivos e as paradas, no dia em que a conversa começou (11/12), no recorte
    e por dia, para o detalhe."""
    dias = _dias_do_por_que(dados, escolha)
    motivos = _motivos_por_dia(valor, escolha.fluxo)
    por_dia = _por_dia(valor, escolha.fluxo)
    serie: dict[str, dict[date, int]] = defaultdict(dict)
    total: Counter[str] = Counter()
    for d in dias:
        for m, n in motivos.get(d, Counter()).items():
            serie[m][d] = n
            total[m] += n
        dia = por_dia.get(d, Dia())
        for chave, n in (("parou_0", dia.sem_resposta), ("parou_2", dia.pararam_ate2), ("parou_4", dia.pararam_ate4), ("parou_5", dia.pararam_mais)):
            serie[chave][d] = n
            total[chave] += n
    return +total, serie


def _caminho(ex: Explica, tom: str) -> html.Ol:
    passos = []
    for i, nome in enumerate(PASSOS):
        if i == ex.fim:
            estado, nota = ("parou" if ex.parou else "fim"), ex.nota
        elif i in ex.pulou:
            estado, nota = "pulou", "pulou"
        elif i in ex.feitos:
            estado, nota = "feito", ""
        else:
            estado, nota = "nao", ""
        passos.append(
            html.Li(
                [
                    html.Span(
                        icone({"feito": "certo", "fim": "encaminhar", "parou": "alerta"}[estado]) if estado in ("feito", "fim", "parou") else None,
                        className=f"desemp-passo-marca desemp-passo-{estado} fundo-{tom}"
                        if estado in ("fim", "parou")
                        else f"desemp-passo-marca desemp-passo-{estado}",
                    ),
                    html.Span(nome),
                    html.Span(nota, className=f"desemp-passo-nota tom-{tom}") if nota else None,
                ],
                className=f"desemp-passo desemp-passo-linha-{estado}",
            )
        )
    return html.Ol(passos, className="desemp-caminho")


def _previa(ex: Explica, tom: str) -> html.Div:
    quem = {"maria": "MARIA", "pessoa": "QUEM CONVERSA", "fim": "MARIA · ENCAMINHA", "evento": ""}
    bolhas = [
        html.Div(
            [
                html.Span(quem[k], className="desemp-bolha-quem") if quem[k] else None,
                html.Span(texto, className=f"desemp-bolha-texto desemp-bolha-{k}" + (f" borda-{tom}" if k == "fim" or texto == "sem resposta" else "")),
            ],
            className=f"desemp-bolha desemp-bolha-lado-{k}",
        )
        for k, texto in ex.conversa
    ]
    return html.Div(
        [
            html.Div(
                [
                    html.Span("PRÉVIA DA CONVERSA", className="porapp-rotulo"),
                    html.Span("exemplo: textos da Maria, respostas fictícias", className="desemp-exemplo"),
                ],
                className="desemp-previa-topo",
            ),
            html.Div(bolhas, className="desemp-conversa"),
        ],
        className="desemp-previa",
    )


def _detalhe(motivo: str, n: int, total: int, serie: dict[date, int], dias: list[date]) -> html.Div:
    grupo = grupo_do(motivo)
    _, tom, quem = GRUPOS[grupo]
    nome_do_grupo_aqui = nome_do_grupo(grupo, [motivo])
    ex = EXPLICA.get(motivo)
    quer = ex.quer if ex else TIPOS_DE_PROBLEMA.get(TipoDeProblema(grupo), ("", "", "As conversas que pararam antes do fim."))[2] if grupo != PARARAM else ""
    valores = [serie.get(d, 0) for d in dias]
    maior = max(valores, default=0) or 1
    pico = max(range(len(valores)), key=lambda i: valores[i]) if valores else 0
    semanas = [dias[i : i + 7] for i in range(0, len(dias), 7)] if len(dias) > 7 else [[d] for d in dias]
    somas = [sum(serie.get(d, 0) for d in s) for s in semanas]
    semana_maior = max(range(len(somas)), key=lambda i: somas[i]) if somas else -1
    esquerda: list[Any] = [
        html.Span(nome_do_grupo_aqui, className=f"desemp-grupo-selo fundo-claro-{tom} tom-{tom}"),
        html.H3(nome_do(motivo), className="desemp-detalhe-nome"),
        html.P(quer, className=f"desemp-quer borda-{tom}") if quer else None,
        html.Div(
            [html.Span(numero(n), className=f"desemp-detalhe-n tom-{tom}"), html.Span(f"{_parte(n, total)} das que não concluíram")],
            className="desemp-detalhe-numero",
        ),
        html.Div([icone("pessoa"), "Quem pode agir ", html.Strong(quem)], className="desemp-quem"),
    ]
    direita = [
        html.Div(
            [
                html.Span(f"POR DIA · {_rotulo(dias).upper()}", className="porapp-rotulo"),
                html.Span(
                    f"pico: {numero(valores[pico])} em {dias[pico]:%d/%m}" if valores and valores[pico] else "nenhum caso no período", className="desemp-pico"
                ),
            ],
            className="desemp-detalhe-topo",
        ),
        html.Div(
            [
                html.Span(className=f"desemp-dia-barra fundo-{tom}", style={"height": f"{100 * v / maior:.0f}%"}, title=f"{d:%d/%m}: {numero(v)}")
                for d, v in zip(dias, valores, strict=True)
            ],
            className="desemp-dias",
            role="img",
            **aria(label=f"{nome_do(motivo)} por dia, {_rotulo(dias)}"),
        ),
        html.Div(
            [
                html.Div(
                    [html.Span(_rotulo(s)), html.Strong(numero(somas[i]), className=f"tom-{tom}" if i == semana_maior and somas[i] else "")],
                    className="desemp-semana" + (f" borda-{tom}" if i == semana_maior and somas[i] else ""),
                )
                for i, s in enumerate(semanas)
            ],
            className="desemp-semanas",
        ),
    ]
    partes: list[Any] = [
        html.Div(
            [html.Div(esquerda, className="desemp-detalhe-esquerda"), html.Div(direita, className="desemp-detalhe-direita")], className="desemp-detalhe-cima"
        )
    ]
    if ex:
        baixo: list[Any] = [html.Span("CAMINHO DA CONVERSA", className="porapp-rotulo"), _caminho(ex, tom)]
        if ex.regra:
            baixo.append(
                html.Div(
                    [
                        html.Span("A MARIA SÓ SEGUE QUANDO O VERDE MOSTRA", className="porapp-rotulo"),
                        *(
                            html.Div(
                                [html.Span(nome), html.Div([html.Code(v) for v in vals], className="desemp-regra-valores")], className="desemp-regra-linha"
                            )
                            for nome, vals in ex.regra
                        ),
                        html.Span("Fora disso, ou sem o dado no Verde, vai para o atendimento humano.", className="porapp-nota"),
                    ],
                    className="desemp-regra",
                )
            )
        tecnico = "conversa sem fim registrado" if ex.parou else f"motivoHandoff: {motivo}"
        baixo.append(html.Code(tecnico, className="desemp-tecnico"))
        partes.append(html.Div([html.Div(baixo, className="desemp-detalhe-caminho"), _previa(ex, tom)], className="desemp-detalhe-baixo"))
    else:
        partes.append(html.Code(f"motivoHandoff: {motivo}", className="desemp-tecnico"))
    return html.Div(partes, className="desemp-detalhe", **aria(live="polite"))


def _minibarras(por_dia: dict[date, int], dias: Sequence[date], tom: str) -> html.Span:
    """O motivo dia a dia, em barrinhas ao lado do número, como no canvas (01/12). Só desenho:
    o número de cada dia aparece no detalhe do motivo, ao clicar."""
    maior = max((por_dia.get(d, 0) for d in dias), default=0) or 1
    return html.Span(
        [html.Span(className=f"fundo-{tom}", style={"height": f"{max(6, round(100 * por_dia.get(d, 0) / maior)) if por_dia.get(d) else 0}%"}) for d in dias],
        className="desemp-minibarras",
        **aria(hidden="true"),
    )


def _linha_do_mes(dados: Leituras, escolha: Escolha) -> html.Div:
    """A linha do canvas acima dos motivos: o período do filtro, o mês todo ou uma semana do mês."""
    mes = _mes_da_faixa(dados)
    nome_do_filtro = {
        periodo.Escolha.HOJE: "Hoje",
        periodo.Escolha.SETE_DIAS: "7 dias",
        periodo.Escolha.QUINZE_DIAS: "15 dias",
        periodo.Escolha.TRINTA_DIAS: "30 dias",
        periodo.Escolha.MES: "mês do filtro",
    }.get(dados.periodo.escolha, "data escolhida")
    livre = not dados.dia and not escolha.dias_do_trecho
    opcoes = [("filtro", f"Como no filtro: {nome_do_filtro}", livre and not escolha.faixa)]
    if dados.periodo.escolha is not periodo.Escolha.MES:
        opcoes.append(("mes", "Mês todo", livre and escolha.faixa == "mes"))
    for s in _semanas_do_mes(dados):
        chave = f"{s[0].isoformat()}:{s[-1].isoformat()}"
        opcoes.append((chave, _rotulo(s), livre and escolha.faixa == chave))
    return html.Div(
        [
            html.Span([icone("calendario"), f"DENTRO DE {MESES[mes.month - 1].upper()}"], className="desemp-mes-rotulo"),
            *(_botao("faixa", chave, nome, "desemp-mes-chip", escolhido) for chave, nome, escolhido in opcoes),
        ],
        className="desemp-mes",
        role="group",
        **aria(label="Escolher o período dentro do mês"),
    )


def _rotulo_do_por_que(dados: Leituras, escolha: Escolha, dias: list[date]) -> str:
    if dados.dia:
        return f"Dia {dados.dia:%d/%m} · escolhido no gráfico"
    if escolha.dias_do_trecho:
        return f"{_rotulo(dias)} · escolhido no funil"
    if escolha.faixa:
        return f"{MESES[_mes_da_faixa(dados).month - 1]} · {_rotulo(dias)}"
    return _rotulo(dias) + (" · o que os logs guardam" if dados.periodo.escolha is periodo.Escolha.TRINTA_DIAS else "")


def _por_que(dados: Leituras, escolha: Escolha, valor: MariaPorHora) -> html.Section:
    total_por_motivo, serie = _contagens(dados, escolha, valor)
    dias = _dias_do_por_que(dados, escolha)
    total = sum(total_por_motivo.values())
    sub = f"{numero(total)} conversas não concluídas na Maria · contadas no dia em que começaram"
    direita = html.Span(_rotulo_do_por_que(dados, escolha, dias), className="porapp-total desemp-rotulo-cinza")
    if not total:
        corpo: Any = [
            _linha_do_mes(dados, escolha),
            html.Div(f"Todas as conversas de {_rotulo(dias)} foram concluídas na Maria, ou nenhuma começou.", className="porapp-vazio"),
        ]
        return quadro_do_canvas("Por que não concluíram", sub, direita, corpo, [dados.horas], dados.agora, "desemp-quadro")
    por_grupo: Counter[str] = Counter()
    for m, n in total_por_motivo.items():
        por_grupo[grupo_do(m)] += n
    grupos = [g for g in GRUPOS if por_grupo[g]]
    escolhido = escolha.grupo if escolha.grupo in grupos else None
    barra = html.Div(
        [
            _botao(
                "grupo",
                g,
                f"{_pc(por_grupo[g], total)}%",
                f"desemp-grupo-bloco fundo-{GRUPOS[g][1]}",
                escolhido == g,
                f"{nome_do_grupo(g, total_por_motivo)}: {numero(por_grupo[g])}",
                style={"flexGrow": por_grupo[g]},
            )
            for g in grupos
        ],
        className="desemp-grupos-barra",
        role="group",
        **aria(label="Grupos de motivo"),
    )
    chips = [_botao("grupo", "todos", ["Todos ", html.Span(numero(total), className="porapp-n")], "porapp-chip", escolhido is None)]
    chips += [
        _botao(
            "grupo",
            g,
            [
                html.Span(className=f"desemp-ponto fundo-{GRUPOS[g][1]}"),
                nome_do_grupo(g, total_por_motivo),
                " ",
                html.Span(numero(por_grupo[g]), className="porapp-n"),
            ],
            "porapp-chip",
            escolhido == g,
        )
        for g in grupos
    ]
    visiveis = sorted((m for m in total_por_motivo if escolhido is None or grupo_do(m) == escolhido), key=lambda m: -total_por_motivo[m])
    motivo = escolha.motivo if escolha.motivo in visiveis else visiveis[0]
    maior = total_por_motivo[visiveis[0]] or 1
    linhas = [
        _botao(
            "motivo",
            m,
            [
                html.Span(className=f"desemp-ponto fundo-{GRUPOS[grupo_do(m)][1]}"),
                html.Span(
                    [
                        html.Span(nome_do(m), className="desemp-motivo-nome"),
                        html.Span(
                            html.Span(className=f"fundo-{GRUPOS[grupo_do(m)][1]}", style={"width": f"{max(2, round(100 * total_por_motivo[m] / maior))}%"}),
                            className="desemp-motivo-trilho",
                        ),
                    ],
                    className="desemp-motivo-meio",
                ),
                html.Span(numero(total_por_motivo[m]), className="desemp-motivo-n"),
                html.Span(_parte(total_por_motivo[m], total), className="desemp-motivo-pc"),
                _minibarras(serie[m], dias, GRUPOS[grupo_do(m)][1]),
            ],
            "desemp-motivo",
            m == motivo,
            EXPLICA[m].quer if m in EXPLICA else nome_do(m),
        )
        for m in visiveis
    ]
    corpo = [
        _linha_do_mes(dados, escolha),
        barra,
        html.Div(chips, className="porapp-linha"),
        html.Div(linhas, className="desemp-motivos", role="group", **aria(label="Motivos")),
        _detalhe(motivo, total_por_motivo[motivo], total, serie[motivo], dias),
    ]
    return quadro_do_canvas("Por que não concluíram", sub, direita, corpo, [dados.horas], dados.agora, "desemp-quadro")


# ── O funil ──────────────────────────────────────────────────────────────────


def _funil(dados: Leituras, escolha: Escolha, valor: MariaPorHora) -> html.Section:
    """O funil do canvas: as quatro etapas, o que se perde entre uma e outra, como terminaram e o
    histórico por semana (ou por dia, em período curto), do mais velho para o mais novo."""
    por_dia = _por_dia(valor, escolha.fluxo)
    dias = _dias_do_recorte(dados, escolha)
    t = _somar(por_dia, dias)
    direita = html.Span(_rotulo_do_por_que(dados, escolha._replace(faixa=None), dias), className="porapp-total desemp-rotulo-cinza")
    if not t.comecaram:
        corpo_vazio = html.Div(f"Nenhuma conversa começou em {_rotulo(dias)}.", className="porapp-vazio")
        return quadro_do_canvas("Funil", "da conversa que começa até a concluída na Maria", direita, corpo_vazio, [dados.horas], dados.agora, "desemp-quadro")
    responderam = t.comecaram - t.sem_resposta
    etapas = (
        ("Começaram a conversa", t.comecaram, f"{_pc(responderam, t.comecaram)}% responderam", f"{numero(t.sem_resposta)} não responderam a 1ª pergunta"),
        (
            "Responderam à 1ª pergunta",
            responderam,
            f"{_pc(t.terminaram, responderam)}% chegaram ao fim",
            f"{numero(responderam - t.terminaram)} pararam no meio",
        ),
        (
            "Chegaram ao fim da conversa",
            t.terminaram,
            f"{_pc(t.concluidas, t.terminaram)}% concluídas na Maria",
            f"{numero(t.humano)} foram para o atendimento humano",
        ),
        ("Concluídas na Maria", t.concluidas, "", ""),
    )
    linhas: list[Any] = []
    for i, (nome, n, passo, perda) in enumerate(etapas):
        ultima = i == len(etapas) - 1
        linhas.append(
            html.Div(
                [
                    html.Div(
                        [
                            html.Span(str(i + 1), className="desemp-etapa-num" + (" desemp-etapa-num-fim" if ultima else "")),
                            html.Span(nome, className="desemp-etapa-nome"),
                            html.Span(numero(n), className="desemp-etapa-n"),
                            html.Span(f"{_pc(n, t.comecaram)}%", className="desemp-etapa-pc" + (" tom-dourado" if ultima else "")),
                        ],
                        className="desemp-etapa-topo",
                    ),
                    html.Div(
                        html.Span(style={"width": f"{100 * n / t.comecaram:.1f}%"}),
                        className="desemp-etapa-trilho" + (" desemp-etapa-trilho-fim" if ultima else ""),
                    ),
                ],
                className="desemp-etapa",
            )
        )
        if passo:
            linhas.append(html.P([icone("seta-baixo"), html.Strong(passo), html.Span(perda)], className="desemp-perda"))
    fins = (("Concluídas na Maria", t.concluidas, "#114e2f"), ("Atendimento humano", t.humano, "#9b8748"), ("Pararam no meio", t.pararam, "#c9cec5"))
    como = html.Div(
        [
            html.Span(f"COMO TERMINARAM AS {numero(t.comecaram)} CONVERSAS", className="porapp-rotulo"),
            html.Div(
                [
                    html.Span(
                        f"{_pc(n, t.comecaram)}%" if _pc(n, t.comecaram) >= 8 else "",
                        className="desemp-fim",
                        style={"flexGrow": n, "background": cor, "color": "#1d2a24" if cor == "#c9cec5" else "#ffffff"},
                        title=f"{nome}: {numero(n)}",
                    )
                    for nome, n, cor in fins
                    if n
                ],
                className="desemp-fins",
                role="img",
                **aria(label="; ".join(f"{nome}: {numero(n)}" for nome, n, _ in fins)),
            ),
            html.Div(
                [
                    html.Span([html.Span(className="porapp-escala", style={"background": cor}), nome, " ", html.Strong(numero(n)), f" {_pc(n, t.comecaram)}%"])
                    for nome, n, cor in fins
                ],
                className="porapp-legenda",
            ),
        ],
        className="desemp-como",
    )
    # O histórico em semanas (ou dias, em período curto), do mais velho para o mais novo.
    periodo_dias = list(dados.periodo.dias)
    passo_h = 1 if len(periodo_dias) <= 15 else 7
    blocos = [periodo_dias[i : i + passo_h] for i in range(0, len(periodo_dias), passo_h)]
    media = _pc(t.concluidas, t.comecaram)
    historico = []
    for bloco in blocos:
        s = _somar(por_dia, bloco)
        chave = f"{bloco[0].isoformat()}:{bloco[-1].isoformat()}"
        larguras = [_pc(x, s.comecaram) for x in (s.concluidas, s.humano, s.pararam)]
        pc = _pc(s.concluidas, s.comecaram)
        historico.append(
            _botao(
                "trecho",
                chave,
                [
                    html.Span(_rotulo(bloco), className="desemp-hist-rotulo"),
                    html.Span(numero(s.comecaram), className="desemp-hist-n"),
                    html.Span(
                        [html.Span(style={"width": f"{w}%", "background": cor}) for w, cor in zip(larguras, ("#114e2f", "#9b8748", "#c9cec5"), strict=True)],
                        className="desemp-hist-barra",
                    ),
                    html.Span(f"{pc}%", className="desemp-hist-pc" + (" tom-ruim" if s.comecaram and pc < media - 4 else "")),
                ],
                "desemp-hist-linha",
                escolha.trecho == chave,
                f"{_rotulo(bloco)}: {numero(s.concluidas)} concluídas, {numero(s.humano)} atendimento humano, {numero(s.pararam)} pararam",
            )
        )
    legenda = html.Div(
        [
            html.Span([html.Span(className="porapp-escala", style={"background": cor}), nome])
            for cor, nome in (("#114e2f", "concluídas"), ("#9b8748", "atendimento humano"), ("#c9cec5", "pararam"))
        ],
        className="porapp-legenda desemp-hist-legenda",
    )
    lado = html.Div(
        [
            html.Div(
                [html.Span("HISTÓRICO POR SEMANA" if passo_h == 7 else "HISTÓRICO POR DIA", className="porapp-rotulo"), legenda], className="desemp-hist-topo"
            ),
            html.Div(
                [html.Span("PERÍODO"), html.Span("COMEÇ."), html.Span("COMO TERMINARAM"), html.Span("CONCL.")],
                className="desemp-hist-cabeca",
                **aria(hidden="true"),
            ),
            *historico,
            html.P(
                "Clique numa linha para ver só aquele trecho. Cada conversa conta no dia em que começou. Concluídas = % das que começaram e terminaram na Maria.",
                className="porapp-nota",
            ),
        ],
        className="desemp-historico",
    )
    return quadro_do_canvas(
        "Funil",
        "da conversa que começa até a concluída na Maria",
        direita,
        html.Div([html.Div([*linhas, como], className="desemp-funil-etapas"), lado], className="desemp-funil"),
        [dados.horas],
        dados.agora,
        "desemp-quadro",
    )


# ── As regras do atendimento ─────────────────────────────────────────────────


class Regra(NamedTuple):
    texto: str
    detalhe: str
    estado: str  # "cumpre", "atencao", "nao" ou "ler"


ESTADO_DA_REGRA = {
    "cumpre": ("cumpre", "bom", "certo"),
    "atencao": ("atenção", "atencao", "alerta"),
    "nao": ("não cumpre", "ruim", "fechar"),
    "ler": ("a ler", "suave", "busca"),
}


def regras(dados: Leituras) -> list[Regra]:
    """O que precisa ser verdade todo dia, com todos os fluxos: hoje e os 30 dias."""
    hoje = dados.agora.date()
    lista: list[Regra] = []
    enc = dados.encaminhamentos.valor if dados.encaminhamentos.estado is Estado.OK else None
    if enc is None and dados.encaminhamentos.estado is Estado.INDISPONIVEL:
        lista.append(Regra("Todo atendimento humano sai com motivo registrado", "não deu para ler os encaminhamentos", "ler"))
    else:
        de_hoje = [e for e in enc or [] if e.dia == hoje and e.destino is Destino.HUMANO]
        sem = sum(e.atendimentos for e in de_hoje if not e.motivo)
        total = sum(e.atendimentos for e in de_hoje)
        lista.append(
            Regra(
                "Todo atendimento humano sai com motivo registrado",
                f"{numero(total - sem)} de {numero(total)} hoje" if total else "nenhum encaminhamento hoje",
                "nao" if sem else "cumpre",
            )
        )
    valor = dados.horas.valor if dados.horas.estado is Estado.OK else None
    if valor is None:
        lista += [
            Regra(t, "sem a leitura das conversas", "ler")
            for t in ("Concluídas na Maria na média de 30 dias ou acima", "Consulta ao Verde aceita", "Nenhuma semana com queda forte nas concluídas")
        ]
        return lista
    por_dia = _por_dia(valor, None)
    trinta = _trinta(dados.agora)
    t30, dia = _somar(por_dia, trinta), por_dia.get(hoje, Dia())
    media, de_hoje_pc = _pc(t30.concluidas, t30.comecaram), _pc(dia.concluidas, dia.comecaram)
    if dia.comecaram < 10:
        lista.append(Regra("Concluídas na Maria na média de 30 dias ou acima", f"poucas conversas hoje ({numero(dia.comecaram)}) · média: {media}%", "ler"))
    else:
        lista.append(
            Regra("Concluídas na Maria na média de 30 dias ou acima", f"hoje: {de_hoje_pc}% · média: {media}%", "cumpre" if de_hoje_pc >= media else "atencao")
        )
    verde = _verde_por_dia(valor).get(hoje, Counter())
    consultas = sum(verde.values())
    if not consultas:
        lista.append(Regra("Consulta ao Verde aceita", "nenhuma consulta hoje", "ler"))
    else:
        aceitas = verde["aceitas"] / consultas
        lista.append(
            Regra(
                "Consulta ao Verde aceita",
                f"{_pc(verde['aceitas'], consultas)}% hoje · {numero(consultas - verde['aceitas'])} com erro",
                "cumpre" if aceitas >= VERDE_NORMAL else "atencao" if aceitas >= 0.5 else "nao",
            )
        )
    semanas = [trinta[i : i + 7] for i in range(len(trinta) - 28, len(trinta), 7)]
    pcs = [(s, _pc(_somar(por_dia, s).concluidas, _somar(por_dia, s).comecaram)) for s in semanas]
    queda = next(((s, p, antes) for (_, antes), (s, p) in zip(pcs, pcs[1:], strict=False) if antes >= 5 and p < antes / 2), None)
    if queda:
        s, p, antes = queda
        lista.append(Regra("Nenhuma semana com queda forte nas concluídas", f"semana de {s[0]:%d/%m}: {p}% (antes, {antes}%)", "nao"))
    else:
        lista.append(Regra("Nenhuma semana com queda forte nas concluídas", " · ".join(f"{s[0]:%d/%m}: {p}%" for s, p in pcs), "cumpre"))
    return lista


def _regras(dados: Leituras) -> html.Section:
    lista = regras(dados)
    cumpridas = sum(1 for r in lista if r.estado == "cumpre")
    placar = html.Span(
        [html.Span(className=f"desemp-placar-bloco fundo-{ESTADO_DA_REGRA[r.estado][1]}") for r in lista],
        className="desemp-placar",
        role="img",
        **aria(label=f"{cumpridas} de {len(lista)} regras cumpridas"),
    )
    linhas = [
        html.Div(
            [
                html.Span(
                    icone(ESTADO_DA_REGRA[r.estado][2]),
                    className=f"desemp-regra-icone fundo-claro-{ESTADO_DA_REGRA[r.estado][1]} tom-{ESTADO_DA_REGRA[r.estado][1]}",
                ),
                html.Div([html.Strong(r.texto), html.Span(r.detalhe, className="desemp-regra-detalhe")], className="desemp-regra-texto"),
                html.Span(
                    ESTADO_DA_REGRA[r.estado][0], className=f"desemp-regra-selo fundo-claro-{ESTADO_DA_REGRA[r.estado][1]} tom-{ESTADO_DA_REGRA[r.estado][1]}"
                ),
            ],
            className="desemp-regra-item",
        )
        for r in lista
    ]
    return quadro_do_canvas(
        "Regras do atendimento",
        "o que precisa ser verdade todo dia; vermelho é regra não cumprida",
        placar,
        html.Div(linhas, className="desemp-regras"),
        dados.todas(),
        dados.agora,
        "desemp-quadro",
    )


# ── A tela ───────────────────────────────────────────────────────────────────


def _selo(dados: Leituras) -> html.Span:
    """O selo do canvas ao lado do nome: se os números são reais e até quando os logs vão (sem a hora)."""
    ok = dados.horas.estado is Estado.OK
    texto = f"dados reais · logs até {dados.agora:%d/%m}" if ok else "sem a leitura das conversas agora"
    return html.Span([html.Span(className="porapp-selo-ponto"), texto], className="porapp-selo" + (" porapp-selo-ok" if ok else ""))


def _situacao() -> html.Div:
    return html.Div(
        [
            html.Span("TIPOS", className="porapp-rotulo"),
            *(html.Span(t, className="porapp-tipo") for t in MARIA_TIPOS),
            html.Span("Só a Maria tem estes indicadores lidos. As outras aplicações aparecem juntas na Visão geral da Gestão.", className="desemp-so-maria"),
        ],
        className="desemp-situacao",
    )


def _botao_comparar(dados: Leituras, escolha: Escolha) -> html.Button:
    """ "Comparar com o período anterior", como na Resultados: desligado por padrão, e apagado
    quando o período anterior não cabe nos 30 dias do registro."""
    antes = anterior(_dias_do_recorte(dados, escolha), dados.agora)
    if antes is None:
        return html.Button(
            "Comparar com o período anterior",
            type="button",
            disabled=True,
            className="result-comparar",
            title=f"Só para períodos de até {DIAS_DO_REGISTRO // 2} dias: o registro guarda {DIAS_DO_REGISTRO}, e o período anterior precisa caber nele.",
        )
    if escolha.comparar:
        return _botao("comparar", "sim", [f"Comparando com {_rotulo(antes)}", icone("fechar")], "result-comparar", True, "Tirar a comparação")
    return _botao("comparar", "sim", "Comparar com o período anterior", "result-comparar", False, f"Mostrar nos indicadores a diferença para {_rotulo(antes)}")


def _filtros(dados: Leituras, escolha: Escolha) -> html.Section:
    """A linha dos filtros ativos, como na Resultados: o período, as horas, o dia e o trecho com ×,
    "Limpar", e à direita "Comparar com o período anterior" e "Copiar link"."""
    tirar: list[tuple[str, str]] = []
    if dados.periodo.escolha is not PADRAO:
        tirar.append(("periodo", f"Período {periodo.curto(dados.periodo)}"))
    if dados.horas_do_dia is not None:
        tirar.append(("horas", f"Horário {regua.rotulo(dados.horas_do_dia)}"))
    if dados.dia:
        tirar.append(("dia", f"Dia {dados.dia:%d/%m}"))
    trecho = escolha.dias_do_trecho
    if trecho and not dados.dia:
        tirar.append(("trecho", f"Trecho {trecho[0]:%d/%m} a {trecho[1]:%d/%m}"))
    chips: list[Any] = [
        html.Button(
            [texto, icone("fechar")],
            id={"tipo": CLIQUE, "o": "tirar", "v": campo},
            n_clicks=0,
            className="porapp-tirar",
            **aria(label=f"Tirar o filtro: {texto}"),
        )
        for campo, texto in tirar
    ]
    if tirar:
        chips.append(html.Button("Limpar", id={"tipo": CLIQUE, "o": "tirar", "v": "tudo"}, n_clicks=0, className="porapp-limpar"))
    dica = "Clique de novo no mesmo ponto, ou no x, para tirar." if tirar else "Clique num dia do gráfico ou num trecho do funil para filtrar."
    return html.Section(
        html.Div(
            [
                html.Span("FILTROS ATIVOS", className="porapp-rotulo"),
                html.Strong(periodo.curto(dados.periodo)) if dados.periodo.escolha is PADRAO else None,
                *chips,
                html.Span(dica, className="porapp-dica"),
                html.Span([_botao_comparar(dados, escolha), intervalo.botao_copiar(ID_DO_PERIODO)], className="result-filtros-acoes"),
            ],
            className="porapp-linha",
        ),
        className="porapp-filtros",
        **aria(label="Filtros ativos"),
    )


def corpo(dados: Leituras, escolha: Escolha, tema: str | None = None) -> list[Any]:
    inteiro = dados.horas.valor if dados.horas.estado is Estado.OK else None
    topo: list[Any] = [_situacao()]
    if inteiro is None:
        return [*topo, _trinta_dias(dados, escolha, None, tema), _regras(dados)]
    # A régua de horas recorta tudo menos as regras, que olham sempre o dia todo.
    valor = conversas.so_nas_horas(inteiro, dados.horas_do_dia)
    aviso: list[Any] = []
    if (dados.agora.date() - dados.periodo.primeiro_dia).days >= DIAS_DO_REGISTRO:
        aviso = [html.P(f"O período passa dos {DIAS_DO_REGISTRO} dias que os logs guardam: os números cobrem só esses dias.", className="texto-aviso")]
    return [
        *topo,
        _filtros(dados, escolha),
        *aviso,
        _indicadores(dados, escolha, valor),
        _trinta_dias(dados, escolha, valor, tema, _dias_do_verde_recusando(inteiro)),
        _por_que(dados, escolha, valor),
        _funil(dados, escolha, valor),
        _regras(dados),
    ]


def _volume(dados: Leituras, escolha: Escolha) -> list[int]:
    """As conversas de cada hora no recorte (o dia todo), para as barras da régua."""
    valor = dados.horas.valor if dados.horas.estado is Estado.OK else None
    return conversas.por_hora_do_dia(valor, escolha.fluxo, _dias_do_recorte(dados, escolha)) if valor else [0] * 24


def layout(
    dia: str | None = None,
    periodo: str | None = None,
    de: str | None = None,
    ate: str | None = None,
    mes: str | None = None,
    horas: str | None = None,
    **_: str,
) -> html.Div:
    """O endereço guarda o filtro, como na Visão geral e na Resultados: ?periodo=, ?de=&ate=,
    ?mes=, ?dia= e a faixa de horas, ?horas=14-16."""
    agora = datetime.now(FUSO)
    escolhido = filtro_de_dia.dia_de(filtro_de_dia.ler(dia, agora))
    inicial = intervalo.da_url(agora, PADRAO, periodo, de, ate, mes)
    faixa = faixa_de_horas(horas)
    dados = ler(*intervalo.argumentos(inicial, PADRAO), escolhido, faixa)
    filtros = html.Div(
        [
            intervalo.filtro_de_intervalo(ID_DO_PERIODO, dados.agora, inicial),
            regua.filtro_de_horas(ID_DAS_HORAS, regua.valor(faixa), _volume(dados, Escolha())),
        ],
        className="filtros-lado",
    )
    return html.Div(
        [
            # Como no canvas (NegocioApp, 01/12): o ícone, o sobretítulo, o nome e o selo dos dados.
            html.Header(
                [
                    html.Div(
                        [
                            html.Span(icone("conversa"), className="app-titulo-icone porapp-titulo-icone"),
                            html.Div(
                                [
                                    html.P("MARIA · GESTÃO · CAMADA 3 DO PADRÃO", className="app-sobretitulo"),
                                    html.H1("Desempenho do atendimento", className="tela-nome"),
                                ]
                            ),
                            html.Span(_selo(dados), id="desemp-selo"),
                        ],
                        className="app-titulo",
                    ),
                    html.Div([html.P("PERÍODO E HORÁRIO", className="tela-filtro-rotulo"), filtros], className="tela-filtro"),
                ],
                className="tela-cabecalho app-cabecalho",
            ),
            html.P(
                "Se a Maria está resolvendo as conversas: quantas terminam nela, quantas vão para o atendimento humano e por quê, e se as "
                "regras do atendimento estão sendo cumpridas.",
                className="tela-pergunta",
            ),
            filtro_de_dia.armazem(TELA, escolhido),
            filtro_de_dia.faixa(TELA, escolhido),
            dcc.Store(id="desemp-escolha", data=Escolha().guardar()),
            html.Div(corpo(dados, Escolha()), id="desemp-corpo", className="tela-corpo"),
            html.Div(lista_de_fontes(dados.todas(), dados.agora), id="desemp-fontes"),
        ],
        className="tela tela-larga tela-porapp",
    )


def _texto(dados: Leituras) -> str:
    horas = f" · {conversas.escrever_faixa(dados.horas_do_dia)}" if dados.horas_do_dia is not None else ""
    return f"{periodo.descrever(dados.periodo)}{horas} · {intervalo.FUSO_ESCRITO.lower()}"


@callback(
    Output(f"{ID_DO_PERIODO}-texto", "children"),
    Output("desemp-corpo", "children"),
    Output("desemp-fontes", "children"),
    Output("desemp-selo", "children"),
    Output(f"{ID_DAS_HORAS}-miolo", "children"),
    Output(f"{ID_DAS_HORAS}-rotulo", "children"),
    Input("relogio", "n_intervals"),
    Input(ID_DO_PERIODO, "data"),
    Input(ID_DAS_HORAS, "data"),
    Input("tema", "data"),
    filtro_de_dia.entrada(TELA),
    Input("desemp-escolha", "data"),
)
def atualizar(_: int | None, escolhido: Any, horas: Any, tema: str | None, guardado: Any, da_tela: Any) -> tuple[Any, ...]:
    faixa = faixa_de_horas(horas)
    dados = ler(*intervalo.argumentos(escolhido, PADRAO), filtro_de_dia.dia_de(filtro_de_dia.filtro(guardado).quando), faixa)
    esta = Escolha.de(da_tela)
    return (
        _texto(dados),
        corpo(dados, esta, tema),
        lista_de_fontes(dados.todas(), dados.agora),
        _selo(dados),
        regua.miolo(ID_DAS_HORAS, faixa, _volume(dados, esta)),
        regua.rotulo(faixa),
    )


@callback(
    Output("desemp-escolha", "data"),
    Output({"tipo": filtro_de_dia.ARMAZEM, "tela": TELA}, "data", allow_duplicate=True),
    Output(ID_DO_PERIODO, "data", allow_duplicate=True),
    Output(ID_DAS_HORAS, "data", allow_duplicate=True),
    Input({"tipo": CLIQUE, "o": ALL, "v": ALL}, "n_clicks"),
    State("desemp-escolha", "data"),
    prevent_initial_call=True,
)
def escolher(_cliques: list[Any], guardado: Any) -> tuple[Any, Any, Any, Any]:
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    # Um botão que acabou de nascer na tela redesenhada também dispara, sem clique.
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    nova, tirar_o_dia = proxima(Escolha.de(guardado), gatilho)
    tirar = gatilho.get("v") if gatilho.get("o") == "tirar" else None
    return (
        nova.guardar(),
        (None if tirar_o_dia else dash.no_update),
        (intervalo.valor(PADRAO) if tirar in ("periodo", "tudo") else dash.no_update),
        (None if tirar in ("horas", "tudo") else dash.no_update),
    )
