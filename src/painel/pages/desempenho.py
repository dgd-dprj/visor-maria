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

from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from functools import partial
from typing import Any, NamedTuple

import dash
import plotly.graph_objects as go
from dash import ALL, Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import periodo
from painel.componentes import filtro_de_dia, graficos
from painel.componentes.blocos import aria, icone, lista_de_fontes, nota_de_fonte, quadro, texto_de_falha
from painel.componentes.cabecalho import cabecalho, filtro_de_periodo
from painel.componentes.formato import numero
from painel.dados import obter_fonte
from painel.dados.fontes import DIAS_DO_REGISTRO
from painel.dados.modelo import (
    FUSO,
    TIPOS_DE_PROBLEMA,
    Ambiente,
    Destino,
    EncaminhamentoNoDia,
    Estado,
    HoraDoFluxo,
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
CLIQUE = "desemp-clique"
filtro_de_dia.registrar(TELA, "Os indicadores, os motivos e o funil passam a ser só daquele dia.", "As regras do atendimento seguem com hoje e os 30 dias.")

MARIA_TIPOS = ("IA generativa", "Conversa com fluxos", "Integrações externas")
VERDE_NORMAL = 0.9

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


def nome_do(motivo: str) -> str:
    return PARADAS[motivo][0] if motivo in PARADAS else nome_do_desfecho(motivo)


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


class Escolha(NamedTuple):
    fluxo: str | None = None
    grupo: str | None = None
    motivo: str | None = None
    trecho: str | None = None  # "2026-11-16:2026-11-22", uma linha do histórico do funil

    @staticmethod
    def de(guardado: Any) -> Escolha:
        if not isinstance(guardado, dict):
            return Escolha()
        valores = [guardado.get(c) for c in Escolha._fields]
        return Escolha(*(v if isinstance(v, str) and v else None for v in valores))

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
        return atual._replace(fluxo=None if v == "todos" else _trocar(atual.fluxo, v)), False
    if o == "grupo":
        return atual._replace(grupo=None if v == "todos" else _trocar(atual.grupo, v), motivo=None), False
    if o == "motivo":
        return atual._replace(motivo=v), False
    if o == "trecho":
        return atual._replace(trecho=_trocar(atual.trecho, v)), True
    if o == "tirar":
        if v == "tudo":
            return Escolha(), True
        if v == "dia":
            return atual, True
        return {"fluxo": atual._replace(fluxo=None), "trecho": atual._replace(trecho=None)}.get(v, atual), False
    return atual, False


# ── As leituras ──────────────────────────────────────────────────────────────


class Leituras(NamedTuple):
    agora: datetime
    periodo: periodo.Periodo
    horas: Leitura[MariaPorHora]
    encaminhamentos: Leitura[list[EncaminhamentoNoDia]]
    dia: date | None = None

    def todas(self) -> list[Leitura[Any]]:
        return [self.horas, self.encaminhamentos]


def ler(escolha: str | None, data: str | None, mes: str | None, dia: date | None = None) -> Leituras:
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
    )


# ── As contas ────────────────────────────────────────────────────────────────


class Dia(NamedTuple):
    """Um dia de conversas, pelo dia em que começaram."""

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


def _dia_de(momento: datetime) -> date:
    return momento.astimezone(FUSO).date()


def _por_dia(valor: MariaPorHora, fluxo: str | None) -> dict[date, Dia]:
    dias: dict[date, Dia] = defaultdict(Dia)
    for h in valor.fluxos:
        if fluxo is None or h.fluxo == fluxo:
            d = _dia_de(h.hora)
            dias[d] = dias[d].mais(h)
    return dias


def _motivos_por_dia(valor: MariaPorHora, fluxo: str | None) -> dict[date, Counter[str]]:
    dias: dict[date, Counter[str]] = defaultdict(Counter)
    for c in valor.motivos:
        if fluxo is None or c.fluxo == fluxo:
            dias[_dia_de(c.hora)][c.chave] += c.n
    return dias


def _verde_por_dia(valor: MariaPorHora) -> dict[date, Counter[str]]:
    dias: dict[date, Counter[str]] = defaultdict(Counter)
    for c in valor.verde:
        dias[_dia_de(c.hora)][c.chave] += c.n
    return dias


def _somar(dias: dict[date, Dia], quais: Any) -> Dia:
    total = Dia()
    for d in quais:
        total = total + dias.get(d, Dia())
    return total


def _pc(parte: float, total: float) -> int:
    return round(100 * parte / total) if total else 0


def _parte(parte: int, total: int) -> str:
    """ "<1%" para o que existe mas arredonda para zero."""
    return "<1%" if parte and _pc(parte, total) == 0 else f"{_pc(parte, total)}%"


def _trinta(agora: datetime) -> list[date]:
    hoje = agora.date()
    return [hoje - timedelta(days=n) for n in range(DIAS_DO_REGISTRO - 1, -1, -1)]


def _dias_do_recorte(dados: Leituras, escolha: Escolha) -> list[date]:
    """Os dias que os indicadores, os motivos e o funil contam: o período, o dia escolhido
    no gráfico ou o trecho do histórico."""
    if dados.dia:
        return [dados.dia]
    trecho = escolha.dias_do_trecho
    if trecho:
        return [d for d in dados.periodo.dias if trecho[0] <= d <= trecho[1]]
    return list(dados.periodo.dias)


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


def _mini(valores: list[float], tom: str) -> html.Div:
    """A tendência dos 30 dias em barrinhas, sem eixo: só a forma."""
    maior = max(valores, default=0) or 1
    return html.Div(
        [html.Span(className=f"desemp-mini-barra fundo-{tom}", style={"height": f"{max(4.0, 100 * v / maior):.0f}%"}) for v in valores],
        className="desemp-mini",
        **aria(hidden="true"),
    )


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
                html.Span(barra, className="desemp-barra-texto") if barra else None,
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
            html.Div([nota_de_fonte(leituras, agora), html.Span([icone("pessoa"), "DGD"], className="desemp-resp")], className="desemp-cartao-pe"),
        ],
        className="desemp-cartao",
        **aria(label=f"{titulo}: {valor}, {unidade}"),
    )


def _indicadores(dados: Leituras, escolha: Escolha, valor: MariaPorHora) -> html.Section:
    por_dia = _por_dia(valor, escolha.fluxo)
    motivos = _motivos_por_dia(valor, escolha.fluxo)
    verde = _verde_por_dia(valor)
    trinta = _trinta(dados.agora)
    dias = _dias_do_recorte(dados, escolha)
    rotulo = _rotulo(dias)
    t = _somar(por_dia, dias)
    leitura = [dados.horas]
    cartoes: list[Any] = []

    recorde_dia = max(trinta, key=lambda d: por_dia.get(d, Dia()).comecaram)
    recorde = por_dia.get(recorde_dia, Dia()).comecaram
    if len(dias) == 1:
        barra = f"{_pc(t.comecaram, recorde)}% do recorde: {numero(recorde)} em {recorde_dia:%d/%m}" if recorde else ""
        cartoes.append(
            _cartao(
                f"CONVERSAS EM {dias[0]:%d/%m}",
                numero(t.comecaram),
                "conversas que começaram no dia",
                "bom",
                [float(por_dia.get(d, Dia()).comecaram) for d in trinta],
                leitura,
                dados.agora,
                barra=barra,
            )
        )
    else:
        media = t.comecaram / max(len(dias), 1)
        cartoes.append(
            _cartao(
                "CONVERSAS",
                numero(t.comecaram),
                f"em {rotulo} · média de {media:.1f} por dia".replace(".", ","),
                "bom",
                [float(por_dia.get(d, Dia()).comecaram) for d in trinta],
                leitura,
                dados.agora,
                barra=f"recorde: {numero(recorde)} em {recorde_dia:%d/%m}" if recorde else "",
            )
        )

    def parte_do_dia(campo: str) -> list[float]:
        return [_pc(getattr(por_dia.get(d, Dia()), campo), por_dia.get(d, Dia()).comecaram) for d in trinta]

    for titulo, campo, tom in (
        ("CONCLUÍDAS NA MARIA", "concluidas", "bom"),
        ("ATENDIMENTO HUMANO", "humano", "dourado"),
        ("PARARAM NO MEIO", "pararam", "suave"),
    ):
        n = getattr(t, campo)
        cartoes.append(
            _cartao(
                titulo,
                numero(n),
                f"de {numero(t.comecaram)} conversas · {rotulo}",
                tom,
                parte_do_dia(campo),
                leitura,
                dados.agora,
                parte=n / t.comecaram if t.comecaram else 0.0,
            )
        )

    v = Counter[str]()
    for d in dias:
        v.update(verde.get(d, Counter()))
    total_verde = sum(v.values())
    aceitas = v["aceitas"] / total_verde if total_verde else 0.0
    cartoes.append(
        _cartao(
            "VERDE ACEITOU A CONSULTA",
            numero(v["aceitas"]) if total_verde else "nenhuma",
            f"de {numero(total_verde)} consultas · {numero(v['recusadas'])} com a credencial recusada" if total_verde else f"consulta em {rotulo}",
            "bom" if aceitas >= VERDE_NORMAL or not total_verde else "atencao",
            [_pc(verde.get(d, Counter())["aceitas"], sum(verde.get(d, Counter()).values())) for d in trinta],
            leitura,
            dados.agora,
            parte=aceitas if total_verde else None,
        )
    )

    m = Counter[str]()
    for d in dias:
        m.update(motivos.get(d, Counter()))
    if m:
        maior, n = m.most_common(1)[0]
        total = sum(m.values())
        cartoes.append(
            _cartao(
                "MAIOR MOTIVO DO ATENDIMENTO HUMANO",
                numero(n),
                nome_do(maior),
                "dourado",
                [float(motivos.get(d, Counter())[maior]) for d in trinta],
                leitura,
                dados.agora,
                barra=f"{_pc(n, total)}% dos {numero(total)} encaminhamentos de {rotulo}",
            )
        )
    else:
        cartoes.append(
            _cartao("MAIOR MOTIVO DO ATENDIMENTO HUMANO", "nenhum", f"encaminhamento em {rotulo}", "suave", [0.0] * len(trinta), leitura, dados.agora)
        )
    return quadro(
        "Indicadores do atendimento",
        html.Div(cartoes, className="desemp-cartoes"),
        leitura,
        dados.agora,
        lateral="os números que mostram se a Maria está atendendo bem · 6 indicadores, nenhum com meta ainda",
        classe="desemp-quadro",
    )


# ── Os 30 dias por fluxo ─────────────────────────────────────────────────────


def _dias_do_verde_recusando(valor: MariaPorHora) -> set[date]:
    return {d for d, c in _verde_por_dia(valor).items() if sum(c.values()) and c["recusadas"] / sum(c.values()) > 0.1}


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


def _trinta_dias(dados: Leituras, escolha: Escolha, valor: MariaPorHora | None, tema: str | None) -> html.Section:
    fluxos: Counter[str] = Counter()
    trinta = set(_trinta(dados.agora))
    for h in valor.fluxos if valor else ():
        if _dia_de(h.hora) in trinta:
            fluxos[h.fluxo] += h.comecaram
    botoes = [
        _botao("fluxo", "todos", ["Todos os fluxos ", html.Span(numero(sum(fluxos.values())), className="porapp-n")], "porapp-chip", escolha.fluxo is None)
    ]
    botoes += [
        _botao("fluxo", f, [nome_do_fluxo(f), " ", html.Span(numero(n), className="porapp-n")], "porapp-chip", escolha.fluxo == f)
        for f, n in sorted(fluxos.items(), key=lambda par: -par[1])
    ]
    por_dia = _por_dia(valor, escolha.fluxo) if valor else {}
    legenda = html.Div(
        [
            html.Span([html.Span(className="porapp-escala desemp-cor-bom"), "concluídas na Maria"]),
            html.Span([html.Span(className="porapp-escala desemp-cor-dourado"), "atendimento humano"]),
            html.Span([html.Span(className="porapp-escala desemp-cor-outro"), "pararam"]),
            html.Span([html.Span(className="porapp-legenda-barra desemp-linha"), "% concluídas (eixo da direita)"]),
            html.Span([html.Span(className="porapp-escala porapp-escala-verde"), "dias com o Verde recusando a credencial"]),
        ],
        className="porapp-legenda",
    )
    corpo = [
        html.Div(botoes, className="porapp-linha", role="group", **aria(label="Escolher fluxo")),
        filtro_de_dia.grafico(TELA, "dias", _figura_dos_30_dias(dados, por_dia, _dias_do_verde_recusando(valor) if valor else set(), tema)),
        legenda,
        html.P(
            "Clique num dia para ver só ele nos indicadores, nos motivos e no funil; clique de novo para tirar. Cada conversa conta no dia "
            "em que começou; as de hoje que ainda não terminaram aparecem como paradas.",
            className="porapp-nota",
        ),
    ]
    if valor is None:
        corpo.insert(
            1,
            texto_de_falha(dados.horas)
            if dados.horas.estado is Estado.INDISPONIVEL
            else html.P("Nenhuma conversa nos logs dos últimos 30 dias.", className="texto-vazio"),
        )
    titulo = f"30 dias de {nome_do_fluxo(escolha.fluxo).lower()}" if escolha.fluxo else "30 dias de conversas"
    total = sum(d.comecaram for d in por_dia.values())
    return quadro(titulo, corpo, [dados.horas], dados.agora, lateral=html.Span(f"{numero(total)} conversas", className="porapp-total"), classe="desemp-quadro")


# ── Por que não concluíram ───────────────────────────────────────────────────


def _contagens(dados: Leituras, escolha: Escolha, valor: MariaPorHora) -> tuple[Counter[str], dict[str, dict[date, int]]]:
    """Os motivos (no dia em que terminaram) e as paradas (no dia em que começaram), no recorte
    e por dia, para o detalhe."""
    dias = _dias_do_recorte(dados, escolha)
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
                        className=f"desemp-passo-marca desemp-passo-{estado} fundo-{tom}"
                        if estado in ("fim", "parou")
                        else f"desemp-passo-marca desemp-passo-{estado}"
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
    nome_do_grupo, tom, quem = GRUPOS[grupo]
    ex = EXPLICA.get(motivo)
    quer = ex.quer if ex else TIPOS_DE_PROBLEMA.get(TipoDeProblema(grupo), ("", "", "As conversas que pararam antes do fim."))[2] if grupo != PARARAM else ""
    valores = [serie.get(d, 0) for d in dias]
    maior = max(valores, default=0) or 1
    pico = max(range(len(valores)), key=lambda i: valores[i]) if valores else 0
    semanas = [dias[i : i + 7] for i in range(0, len(dias), 7)] if len(dias) > 7 else [[d] for d in dias]
    somas = [sum(serie.get(d, 0) for d in s) for s in semanas]
    semana_maior = max(range(len(somas)), key=lambda i: somas[i]) if somas else -1
    esquerda: list[Any] = [
        html.Span(nome_do_grupo, className=f"desemp-grupo-selo fundo-claro-{tom} tom-{tom}"),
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


def _por_que(dados: Leituras, escolha: Escolha, valor: MariaPorHora) -> html.Section:
    total_por_motivo, serie = _contagens(dados, escolha, valor)
    dias = _dias_do_recorte(dados, escolha)
    total = sum(total_por_motivo.values())
    if not total:
        corpo: Any = html.P(f"Todas as conversas de {_rotulo(dias)} foram concluídas na Maria, ou nenhuma começou.", className="texto-vazio")
        return quadro("Por que não concluíram", corpo, [dados.horas], dados.agora, lateral=_rotulo(dias), classe="desemp-quadro")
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
                f"{GRUPOS[g][0]}: {numero(por_grupo[g])}",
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
            [html.Span(className=f"desemp-ponto fundo-{GRUPOS[g][1]}"), GRUPOS[g][0], " ", html.Span(numero(por_grupo[g]), className="porapp-n")],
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
            ],
            "desemp-motivo",
            m == motivo,
            EXPLICA[m].quer if m in EXPLICA else nome_do(m),
        )
        for m in visiveis
    ]
    corpo = [
        barra,
        html.Div(chips, className="porapp-linha"),
        html.Div(linhas, className="desemp-motivos", role="group", **aria(label="Motivos")),
        _detalhe(motivo, total_por_motivo[motivo], total, serie[motivo], dias),
    ]
    return quadro(
        "Por que não concluíram",
        corpo,
        [dados.horas],
        dados.agora,
        lateral=f"{numero(total)} conversas não concluídas na Maria em {_rotulo(dias)} · os motivos contam no dia em que terminaram; as paradas, no dia em que começaram",
        classe="desemp-quadro",
    )


# ── O funil ──────────────────────────────────────────────────────────────────


def _funil(dados: Leituras, escolha: Escolha, valor: MariaPorHora) -> html.Section:
    por_dia = _por_dia(valor, escolha.fluxo)
    dias = _dias_do_recorte(dados, escolha)
    t = _somar(por_dia, dias)
    if not t.comecaram:
        return quadro(
            "Funil",
            html.P(f"Nenhuma conversa começou em {_rotulo(dias)}.", className="texto-vazio"),
            [dados.horas],
            dados.agora,
            lateral=_rotulo(dias),
            classe="desemp-quadro",
        )
    etapas = (
        ("Começaram", t.comecaram, "", ""),
        ("Responderam à primeira pergunta", t.comecaram - t.sem_resposta, f"{numero(t.sem_resposta)} não responderam nada", "suave"),
        ("Chegaram ao fim", t.terminaram, f"{numero(t.pararam - t.sem_resposta)} pararam no meio", "suave"),
        ("Concluídas na Maria", t.concluidas, f"{numero(t.humano)} foram ao atendimento humano", "dourado"),
    )
    linhas: list[Any] = []
    for i, (nome, n, perda, _tom) in enumerate(etapas):
        if perda:
            linhas.append(html.P([icone("seta-baixo"), html.Strong(perda)], className="desemp-perda"))
        linhas.append(
            html.Div(
                [
                    html.Div(
                        [
                            html.Span(str(i + 1), className="desemp-etapa-num"),
                            html.Span(nome, className="desemp-etapa-nome"),
                            html.Span(numero(n), className="desemp-etapa-n"),
                            html.Span(f"{_pc(n, t.comecaram)}%", className="desemp-etapa-pc"),
                        ],
                        className="desemp-etapa-topo",
                    ),
                    html.Div(html.Span(style={"width": f"{100 * n / t.comecaram:.1f}%"}), className="desemp-etapa-trilho"),
                ],
                className="desemp-etapa",
            )
        )
    fins = (("Concluídas na Maria", t.concluidas, "bom"), ("Atendimento humano", t.humano, "dourado"), ("Pararam", t.pararam, "outro"))
    como = html.Div(
        [
            html.Span(f"COMO TERMINARAM AS {numero(t.comecaram)} CONVERSAS", className="porapp-rotulo"),
            html.Div(
                [
                    html.Span(
                        f"{_pc(n, t.comecaram)}%" if _pc(n, t.comecaram) >= 8 else "",
                        className=f"desemp-fim fundo-{tom}",
                        style={"flexGrow": n},
                        title=f"{nome}: {numero(n)}",
                    )
                    for nome, n, tom in fins
                    if n
                ],
                className="desemp-fins",
                role="img",
                **aria(label="; ".join(f"{nome}: {numero(n)}" for nome, n, _ in fins)),
            ),
            html.Div(
                [
                    html.Span([html.Span(className=f"porapp-escala fundo-{tom}"), nome, " ", html.Strong(numero(n)), f" {_pc(n, t.comecaram)}%"])
                    for nome, n, tom in fins
                ],
                className="porapp-legenda",
            ),
        ],
        className="desemp-como",
    )
    # O histórico em semanas do período, da mais nova para a mais velha.
    periodo_dias = list(dados.periodo.dias)
    blocos = [periodo_dias[max(0, i - 7) : i] for i in range(len(periodo_dias), 0, -7)] if len(periodo_dias) > 7 else [[d] for d in reversed(periodo_dias)]
    historico = []
    for bloco in blocos:
        s = _somar(por_dia, bloco)
        chave = f"{bloco[0].isoformat()}:{bloco[-1].isoformat()}"
        larguras = [_pc(x, s.comecaram) for x in (s.concluidas, s.humano, s.pararam)]
        historico.append(
            _botao(
                "trecho",
                chave,
                [
                    html.Span(_rotulo(bloco), className="desemp-hist-rotulo"),
                    html.Span(numero(s.comecaram), className="desemp-hist-n"),
                    html.Span(
                        [html.Span(className=f"fundo-{tom}", style={"width": f"{w}%"}) for w, tom in zip(larguras, ("bom", "dourado", "outro"), strict=True)],
                        className="desemp-hist-barra",
                    ),
                    html.Span(f"{_pc(s.concluidas, s.comecaram)}%", className="desemp-hist-pc"),
                ],
                "desemp-hist-linha",
                escolha.trecho == chave,
                f"{_rotulo(bloco)}: {numero(s.comecaram)} conversas, {_pc(s.concluidas, s.comecaram)}% concluídas · clique para ver só este trecho",
            )
        )
    lado = html.Div(
        [
            html.Span("HISTÓRICO POR SEMANA" if len(periodo_dias) > 7 else "HISTÓRICO POR DIA", className="porapp-rotulo"),
            html.Div(
                [html.Span("PERÍODO"), html.Span("COMEÇ."), html.Span("COMO TERMINARAM"), html.Span("CONCL.")],
                className="desemp-hist-cabeca",
                **aria(hidden="true"),
            ),
            *historico,
            html.P("Clique numa linha para ver só aquele trecho. Concluídas é a parte das que começaram e terminaram na Maria.", className="porapp-nota"),
        ],
        className="desemp-historico",
    )
    return quadro(
        "Funil",
        html.Div([html.Div([*linhas, como], className="desemp-funil-etapas"), lado], className="desemp-funil"),
        [dados.horas],
        dados.agora,
        lateral=f"da conversa que começa até a concluída na Maria · {_rotulo(dias)}",
        classe="desemp-quadro",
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
                f"{_pc(verde['aceitas'], consultas)}% hoje · {numero(verde['recusadas'])} com a credencial recusada",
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
    return quadro(
        "Regras do atendimento",
        [
            html.Div(
                [html.P("o que precisa ser verdade todo dia; vermelho é regra não cumprida", className="porapp-nota"), placar], className="desemp-regras-topo"
            ),
            html.Div(linhas, className="desemp-regras"),
        ],
        dados.todas(),
        dados.agora,
        lateral="hoje e os 30 dias, todos os fluxos",
        classe="desemp-quadro",
    )


# ── A tela ───────────────────────────────────────────────────────────────────


def _situacao(dados: Leituras) -> html.Div:
    ok = dados.horas.estado is Estado.OK
    texto = f"dados reais · logs até {dados.agora:%d/%m, %H:%M}" if ok else "sem a leitura das conversas agora"
    return html.Div(
        [
            html.Span([html.Span(className="porapp-selo-ponto"), texto], className="porapp-selo" + (" porapp-selo-ok" if ok else "")),
            html.Span("TIPOS", className="porapp-rotulo"),
            *(html.Span(t, className="porapp-tipo") for t in MARIA_TIPOS),
            html.Span("Só a Maria tem estes indicadores lidos. As outras aplicações aparecem juntas na Visão geral.", className="desemp-so-maria"),
        ],
        className="desemp-situacao",
    )


def _filtros(dados: Leituras, escolha: Escolha) -> html.Div | None:
    tirar: list[tuple[str, str]] = []
    if escolha.fluxo:
        tirar.append(("fluxo", f"Fluxo: {nome_do_fluxo(escolha.fluxo)}"))
    if dados.dia:
        tirar.append(("dia", f"Dia {dados.dia:%d/%m}"))
    trecho = escolha.dias_do_trecho
    if trecho and not dados.dia:
        tirar.append(("trecho", f"Trecho {trecho[0]:%d/%m} a {trecho[1]:%d/%m}"))
    if not tirar:
        return None
    return html.Div(
        [
            html.Span("FILTRO DOS GRÁFICOS", className="porapp-rotulo"),
            *(
                html.Button(
                    [texto, icone("fechar")],
                    id={"tipo": CLIQUE, "o": "tirar", "v": campo},
                    n_clicks=0,
                    className="porapp-tirar",
                    **aria(label=f"Tirar o filtro: {texto}"),
                )
                for campo, texto in tirar
            ),
            html.Button("Limpar", id={"tipo": CLIQUE, "o": "tirar", "v": "tudo"}, n_clicks=0, className="porapp-limpar"),
            html.Span("clique de novo no gráfico para tirar", className="porapp-dica"),
        ],
        className="porapp-filtros desemp-filtros",
        role="group",
        **aria(label="Filtros escolhidos nos gráficos"),
    )


def corpo(dados: Leituras, escolha: Escolha, tema: str | None = None) -> list[Any]:
    valor = dados.horas.valor if dados.horas.estado is Estado.OK else None
    topo: list[Any] = [_situacao(dados)]
    if valor is None:
        return [*topo, _trinta_dias(dados, escolha, None, tema), _regras(dados)]
    aviso: list[Any] = []
    if (dados.agora.date() - dados.periodo.primeiro_dia).days >= DIAS_DO_REGISTRO:
        aviso = [html.P(f"O período passa dos {DIAS_DO_REGISTRO} dias que os logs guardam: os números cobrem só esses dias.", className="texto-aviso")]
    return [
        *topo,
        *aviso,
        _indicadores(dados, escolha, valor),
        _trinta_dias(dados, escolha, valor, tema),
        _filtros(dados, escolha),
        _por_que(dados, escolha, valor),
        _funil(dados, escolha, valor),
        _regras(dados),
    ]


def layout(dia: str | None = None, **_: str) -> html.Div:
    agora = datetime.now(FUSO)
    escolhido = filtro_de_dia.dia_de(filtro_de_dia.ler(dia, agora))
    dados = ler(None, None, None, escolhido)
    return html.Div(
        [
            html.P("MARIA · GESTÃO · DESEMPENHO DO ATENDIMENTO", className="tela-sobretitulo"),
            cabecalho(
                "Desempenho do atendimento",
                "Se a Maria está resolvendo as conversas: quantas terminam nela, quantas vão para o atendimento humano e por quê, e se as "
                "regras do atendimento estão sendo cumpridas.",
                filtro=filtro_de_periodo(ID_DO_PERIODO, dados.agora, periodo.Escolha.TRINTA_DIAS),
            ),
            filtro_de_dia.armazem(TELA, escolhido),
            filtro_de_dia.faixa(TELA, escolhido),
            dcc.Store(id="desemp-escolha", data=Escolha().guardar()),
            html.Div(corpo(dados, Escolha()), id="desemp-corpo", className="tela-corpo"),
            html.Div(lista_de_fontes(dados.todas(), dados.agora), id="desemp-fontes"),
        ],
        className="tela tela-larga",
    )


@callback(
    Output(f"{ID_DO_PERIODO}-texto", "children"),
    Output(f"{ID_DO_PERIODO}-caixa-da-data", "hidden"),
    Output(f"{ID_DO_PERIODO}-caixa-do-mes", "hidden"),
    Output("desemp-corpo", "children"),
    Output("desemp-fontes", "children"),
    Input("relogio", "n_intervals"),
    Input(ID_DO_PERIODO, "value"),
    Input(f"{ID_DO_PERIODO}-data", "value"),
    Input(f"{ID_DO_PERIODO}-mes", "value"),
    Input("tema", "data"),
    filtro_de_dia.entrada(TELA),
    Input("desemp-escolha", "data"),
)
def atualizar(_: int | None, escolha: str | None, data: str | None, mes: str | None, tema: str | None, guardado: Any, da_tela: Any) -> tuple[Any, ...]:
    dados = ler(escolha, data, mes, filtro_de_dia.dia_de(filtro_de_dia.filtro(guardado).quando))
    return (
        periodo.descrever(dados.periodo),
        escolha != "data",
        escolha != "mes",
        corpo(dados, Escolha.de(da_tela), tema),
        lista_de_fontes(dados.todas(), dados.agora),
    )


@callback(
    Output("desemp-escolha", "data"),
    Output({"tipo": filtro_de_dia.ARMAZEM, "tela": TELA}, "data", allow_duplicate=True),
    Input({"tipo": CLIQUE, "o": ALL, "v": ALL}, "n_clicks"),
    State("desemp-escolha", "data"),
    prevent_initial_call=True,
)
def escolher(_cliques: list[Any], guardado: Any) -> tuple[Any, Any]:
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    # Um botão que acabou de nascer na tela redesenhada também dispara, sem clique.
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    nova, tirar_o_dia = proxima(Escolha.de(guardado), gatilho)
    return nova.guardar(), (None if tirar_o_dia else dash.no_update)
