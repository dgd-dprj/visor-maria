"""Aba Histórico da tela Fluxos (Técnica), como no canvas (Historico.dc.html, 02/12): as
conversas dia a dia, como terminaram, e a parte concluída na Maria.

As contas são as da Gestão (componentes/conversas.py, leitura hora a hora), para os números
baterem com Resultados, Desempenho e o resumo dos Fluxos. "Pararam no meio" é o que sobra das
conversas que começaram, nem concluídas nem no atendimento humano. Os dias do Verde recusando
a credencial são achados nos dados, como na Resultados (a maior sequência de dias com mais de
10% de recusas). Nada identifica uma conversa (regra 4).

O que se clica, só nesta tela (`Escolha`): um dia (nas barras ou na linha), uma semana (na
tabela) e um fluxo. Dia e semana não valem juntos. Clicar de novo no mesmo ponto, ou no x do
filtro, tira a escolha. Passar o mouse num dia mostra os números dele, sem ida ao servidor.

O período (calendário de dois meses) e o horário (régua de horas) ficam no topo, como na aba
Resumo dos fluxos (11/12); o endereço guarda ?periodo=, ?de=&ate=, ?mes= e ?horas=14-16. A régua
recorta todos os números da tela (cada conversa conta na hora em que começou); a faixa do Verde
olha o dia todo, porque marca dias.
"""

from __future__ import annotations

import base64
import math
from datetime import date, datetime
from functools import partial
from typing import Any, NamedTuple

import dash
from dash import ALL, Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import periodo
from painel.componentes import abas_dos_fluxos, conversas, filtro_de_dia, intervalo, regua
from painel.componentes.blocos import aria, lista_de_fontes, quadro_do_canvas, texto_de_falha
from painel.componentes.conversas import escrever_faixa, faixa_de_horas
from painel.componentes.formato import numero
from painel.dados import obter_fonte
from painel.dados.fontes import DIAS_DO_REGISTRO
from painel.dados.modelo import FUSO, NOME_DO_AMBIENTE, NOME_DO_FLUXO, Ambiente, Estado, Leitura, MariaPorHora
from painel.dados.telas import ler_ja

dash.register_page(__name__, path=abas_dos_fluxos.HISTORICO, name="Histórico dos fluxos", order=2, title="Histórico dos fluxos · Visor Maria")

TELA = "historico"
ID_DO_AMBIENTE = "historico-ambiente"
ID_DO_PERIODO = "historico-periodo"
PADRAO = periodo.Escolha.TRINTA_DIAS
intervalo.registrar(ID_DO_PERIODO, TELA, PADRAO, com_ligados=False)
# A régua de horas (11/12), a mesma da aba Resumo dos fluxos.
ID_DAS_HORAS = "historico-horas"
regua.registrar(ID_DAS_HORAS)
CLIQUE = "historico-clique"
PERGUNTA = "Onde as conversas travam e onde o atendimento funciona melhor"

# As cores do canvas: concluídas, atendimento humano e pararam no meio.
COR_CONCLUIDAS, COR_HUMANO, COR_PARARAM = "#114e2f", "#9b8748", "#c9cec5"
# A linha da parte concluída: o desenho tem 600 de largura e 140 de altura útil (160 com as datas).
LARGURA, ALTURA, ALTURA_TODA = 600, 140, 160


# ── O que se escolheu ────────────────────────────────────────────────────────


class Escolha(NamedTuple):
    dia: str | None = None
    # A semana pela chave "primeiro:último" (datas ISO): continua certa se o período mudar.
    semana: str | None = None
    fluxo: str | None = None

    @staticmethod
    def de(guardado: Any) -> Escolha:
        if not isinstance(guardado, dict):
            return Escolha()

        def texto(chave: str) -> str | None:
            valor = guardado.get(chave)
            return valor if isinstance(valor, str) and valor else None

        return Escolha(texto("dia"), texto("semana"), texto("fluxo"))

    def guardar(self) -> dict[str, Any]:
        return self._asdict()


def proxima(atual: Escolha, gatilho: Any) -> Escolha:
    """A escolha depois de um clique. O mesmo ponto de novo tira o filtro; dia e semana se excluem.
    Tirar o período ou o horário não mexe na escolha: eles voltam ao padrão no callback escolher."""
    if not isinstance(gatilho, dict):
        return atual
    o, v = gatilho.get("o"), str(gatilho.get("v", ""))
    if o == "dia":
        return atual._replace(dia=None if atual.dia == v else v, semana=None)
    if o == "semana":
        return atual._replace(semana=None if atual.semana == v else v, dia=None)
    if o == "fluxo":
        return atual._replace(fluxo=None if atual.fluxo == v else v)
    if o == "tirar":
        if v in ("periodo", "horas"):
            return atual
        return atual._replace(**{v: None}) if v in Escolha._fields else Escolha()
    return atual


# ── As leituras ──────────────────────────────────────────────────────────────


class Leituras(NamedTuple):
    agora: datetime
    ambiente: Ambiente
    periodo: periodo.Periodo
    horas: Leitura[MariaPorHora]
    # A faixa da régua de horas; None é o dia todo.
    horas_do_dia: tuple[int, int] | None = None

    def todas(self) -> list[Leitura[Any]]:
        return [self.horas]

    @property
    def dias(self) -> list[date]:
        """Os dias do período que os logs ainda guardam."""
        guardados = set(conversas.trinta(self.agora))
        return [d for d in self.periodo.dias if d in guardados]

    @property
    def passa_dos_logs(self) -> bool:
        """O período começa antes dos dias que os logs guardam."""
        return (self.agora.astimezone(FUSO).date() - self.periodo.primeiro_dia).days >= DIAS_DO_REGISTRO

    @property
    def valor(self) -> MariaPorHora:
        """A leitura hora a hora inteira, o dia todo."""
        h = self.horas
        return h.valor if h.estado is Estado.OK and h.valor is not None else MariaPorHora((), (), ())

    @property
    def nas_horas(self) -> MariaPorHora:
        """A leitura só na faixa da régua: as conversas que começaram nessas horas."""
        return conversas.so_nas_horas(self.valor, self.horas_do_dia)


def ler(ambiente: str | None, escolha: str | None, data: str | None, mes: str | None, horas_do_dia: tuple[int, int] | None = None) -> Leituras:
    agora = datetime.now(FUSO)
    qual = Ambiente(ambiente) if ambiente in {a.value for a in Ambiente} else Ambiente.PRODUCAO
    horas = ler_ja(partial(obter_fonte().maria_por_hora, qual)).result()
    return Leituras(agora, qual, periodo.montar(escolha or PADRAO, data, agora, mes), horas, horas_do_dia)


# ── As contas ────────────────────────────────────────────────────────────────


class Contas(NamedTuple):
    """Como terminaram as conversas que começaram num dia ou num trecho."""

    concluidas: int = 0
    humano: int = 0
    pararam: int = 0

    @property
    def total(self) -> int:
        return self.concluidas + self.humano + self.pararam

    @staticmethod
    def de(t: conversas.Dia) -> Contas:
        return Contas(t.concluidas, t.humano, max(0, t.comecaram - t.concluidas - t.humano))


class Recorte(NamedTuple):
    """O que vale na tela: os dias do período, o trecho escolhido (dia ou semana) e o fluxo."""

    dias: list[date]
    trecho: list[date]
    dia: date | None
    semana: list[date] | None
    fluxo: str | None
    por_dia: dict[date, conversas.Dia]
    # Os dias seguidos do Verde recusando a credencial, dentro do período.
    incidente: list[date]

    def contas(self, quais: list[date]) -> Contas:
        return Contas.de(conversas.somar(self.por_dia, quais))

    def do_dia(self, d: date) -> Contas:
        return Contas.de(self.por_dia.get(d, conversas.Dia()))


def semanas(dias: list[date]) -> list[list[date]]:
    """Semanas de 7 dias, contadas de trás para a frente a partir do último dia; a mais nova primeiro."""
    return [dias[max(0, fim - 6) : fim + 1] for fim in range(len(dias) - 1, -1, -7)]


def _chave(dias: list[date]) -> str:
    return f"{dias[0].isoformat()}:{dias[-1].isoformat()}"


def recortar(dados: Leituras, escolha: Escolha) -> Recorte:
    dias = dados.dias
    dia = next((d for d in dias if d.isoformat() == escolha.dia), None)
    semana = None if dia else next((s for s in semanas(dias) if _chave(s) == escolha.semana), None)
    # A faixa do Verde marca dias: olha o dia todo, mesmo com um horário escolhido.
    incidente = [d for d in conversas.maior_sequencia(conversas.dias_do_verde_recusando(dados.valor)) if d in set(dias)]
    trecho = [dia] if dia else semana or dias
    return Recorte(dias, trecho, dia, semana, escolha.fluxo, conversas.por_dia(dados.nas_horas, escolha.fluxo), incidente)


def faixa(dias: list[date]) -> str:
    """ "19/11", "27/10 a 25/11"."""
    if not dias:
        return "nenhum dia"
    return f"{dias[0]:%d/%m}" if len(dias) == 1 else f"{dias[0]:%d/%m} a {dias[-1]:%d/%m}"


def faixa_curta(dias: list[date]) -> str:
    """ "19 a 23/11" no mesmo mês, como no canvas; "28/10 a 02/11" entre meses."""
    if len(dias) > 1 and dias[0].month == dias[-1].month:
        return f"{dias[0]:%d} a {dias[-1]:%d/%m}"
    return faixa(dias)


def blocos(dias: list[date]) -> list[list[date]]:
    """Os dias em trechos seguidos: [19, 20, 21, 25] vira [[19, 20, 21], [25]]."""
    partes: list[list[date]] = []
    for d in dias:
        if partes and (d - partes[-1][-1]).days == 1:
            partes[-1].append(d)
        else:
            partes.append([d])
    return partes


def topo_das_barras(maximo: int) -> int:
    """O topo do eixo: quatro passos redondos (4, 8, 20, 40, 100, 200, 400...) onde cabe o maior dia."""
    for ordem in range(9):
        for passo in (1.0, 2.0, 5.0) if ordem == 0 else (1.0, 2.5, 5.0):
            topo = int(4 * passo * 10**ordem)
            if topo >= maximo:
                return topo
    return maximo


def topo_da_linha(maior: float) -> float:
    """O topo da linha, em fração: 40% como no canvas, ou mais, de 20 em 20 pontos."""
    return 0.4 if maior <= 0.4 else min(1.0, math.ceil(maior * 5) / 5)


def _pc(n: int, total: int) -> str:
    return f"{conversas.pc(n, total)}%"


# ── O filtro dos gráficos ────────────────────────────────────────────────────


def _filtro(dados: Leituras, r: Recorte) -> html.Section:
    tirar: list[tuple[str, str, str]] = []
    no_padrao = dados.periodo.escolha is PADRAO
    if not no_padrao:
        tirar.append(("periodo", f"Período {periodo.curto(dados.periodo)}", "Tirar o filtro do período"))
    if dados.horas_do_dia is not None:
        tirar.append(("horas", f"Horário {regua.rotulo(dados.horas_do_dia)}", "Tirar o filtro do horário"))
    if r.dia:
        tirar.append(("dia", f"Dia {r.dia:%d/%m}", "Tirar o filtro do dia"))
    if r.semana:
        tirar.append(("semana", f"Semana {faixa(r.semana)}", "Tirar o filtro da semana"))
    if r.fluxo:
        tirar.append(("fluxo", f"Fluxo {abas_dos_fluxos.nome_curto(r.fluxo)}", "Tirar o filtro do fluxo"))
    chips: list[Any] = [
        html.Button(
            [texto, html.Span("×", className="flx-chip-x", **aria(hidden="true"))],
            id={"tipo": CLIQUE, "o": "tirar", "v": campo, "k": ""},
            n_clicks=0,
            className="flx-chip",
            **aria(label=rotulo),
        )
        for campo, texto, rotulo in tirar
    ]
    if tirar:
        chips.append(html.Button("Limpar", id={"tipo": CLIQUE, "o": "tirar", "v": "tudo", "k": ""}, n_clicks=0, className="flx-limpar"))
    dica = "Clique de novo no mesmo ponto, ou no x, para tirar." if tirar else "Clique num dia, numa semana ou num fluxo para filtrar a tela toda."
    return html.Section(
        [
            html.Span("FILTRO DOS GRÁFICOS", className="flx-filtro-rotulo"),
            html.Strong(periodo.curto(dados.periodo), className="flx-filtro-periodo") if no_padrao else None,
            *chips,
            html.Span(dica, className="flx-filtro-dica"),
            html.Span(intervalo.botao_copiar(ID_DO_PERIODO), className="result-filtros-acoes"),
        ],
        className="flx-filtro",
        **aria(label="Filtro dos gráficos"),
    )


def _aviso_dos_logs(dados: Leituras) -> html.P | None:
    """Quando o período começa antes dos dias que os logs guardam (e algum dia ainda está neles:
    sem nenhum, os quadros já dizem que o período fica fora)."""
    if not dados.passa_dos_logs or not dados.dias:
        return None
    return html.P(f"O período passa dos {DIAS_DO_REGISTRO} dias que os logs guardam: os números cobrem só esses dias.", className="texto-aviso")


# ── Os cartões ───────────────────────────────────────────────────────────────


def _cartao(titulo: str, numero_: str, nota: str, classe: str = "") -> html.Div:
    return html.Div(
        [html.Span(titulo, className="hist-cartao-titulo"), html.Span(numero_, className="hist-cartao-n"), html.Span(nota, className="hist-cartao-nota")],
        className=f"hist-cartao {classe}".strip(),
    )


def _media(r: Recorte, total: int) -> str:
    if len(r.trecho) == 1:
        return f"no dia {r.trecho[0]:%d/%m}"
    uteis = [d for d in r.trecho if d.weekday() < 5]
    if uteis:
        return f"média de {numero(round(sum(r.do_dia(d).total for d in uteis) / len(uteis)))} por dia útil"
    return f"média de {total / len(r.trecho):.1f} por dia".replace(".", ",")


def _cartoes(dados: Leituras, r: Recorte) -> html.Section:
    rotulo = {"label": "Resumo do período"}
    if dados.horas.estado is Estado.INDISPONIVEL:
        return html.Section(texto_de_falha(dados.horas), className="hist-cartoes", **aria(**rotulo))
    t = r.contas(r.trecho)
    if r.dia:
        titulo = f"Conversas em {r.dia:%d/%m}"
    elif r.semana:
        titulo = f"Conversas de {faixa(r.semana)}"
    else:
        titulo = f"Conversas em {r.dias[0]:%d/%m}" if len(r.dias) == 1 else f"Conversas em {len(r.dias)} dias"
    zerados = [d for d in r.trecho if r.do_dia(d).total and not r.do_dia(d).concluidas]
    if zerados:
        lista = ", ".join(faixa(b) for b in blocos(zerados))
        no_incidente = set(zerados) & set(r.incidente)
        verde = f" · o 401 do Verde foi {'em' if len(r.incidente) == 1 else 'de'} {faixa(r.incidente)}" if no_incidente else ""
        quarto = _cartao("Dias sem concluir nenhuma", str(len(zerados)), lista + verde, "hist-cartao-ruim")
    else:
        nota = "todo dia com conversa teve alguma concluída" if t.total else "sem conversas neste recorte"
        quarto = _cartao("Dias sem concluir nenhuma", "0", nota, "hist-cartao-bom")
    return html.Section(
        [
            _cartao(titulo, numero(t.total), _media(r, t.total) if r.trecho else "nenhum dia no registro"),
            _cartao("Concluídas na Maria", _pc(t.concluidas, t.total), f"{numero(t.concluidas)} conversas"),
            _cartao("Atendimento humano", _pc(t.humano, t.total), f"{numero(t.humano)} conversas", "hist-cartao-humano"),
            quarto,
        ],
        className="hist-cartoes",
        **aria(**rotulo),
    )


# ── Conversas por dia ────────────────────────────────────────────────────────


def _legenda() -> html.Ul:
    return html.Ul(
        [
            html.Li([html.Span(className="hist-cor", style={"background": cor}), nome])
            for cor, nome in ((COR_CONCLUIDAS, "Concluídas na Maria"), (COR_HUMANO, "Atendimento humano"), (COR_PARARAM, "Pararam no meio"))
        ],
        className="hist-legenda",
    )


def _deslocar(fracao: float, margem: int) -> str:
    """Para a caixa da dica não sair do quadro: à esquerda no fim, à direita no começo."""
    if fracao > 0.72:
        return f"translateX(calc(-100% - {margem}px))"
    return f"translateX({margem}px)" if fracao < 0.25 else "translateX(-50%)"


def _nota_do_dia(r: Recorte, d: date) -> tuple[str, str]:
    if d in r.incidente:
        return "dias do 401 do Verde", "hist-dica-nota-ruim"
    return ("dia escolhido · clique para tirar", "") if r.dia == d else ("clique para ver só este dia", "")


def _dica_da_barra(r: Recorte, d: date, fracao: float) -> html.Span:
    c = r.do_dia(d)
    linhas = [
        html.Span(
            [
                html.Span(className="hist-cor", style={"background": cor}),
                html.Span(nome, className="hist-dica-nome"),
                html.Strong(numero(n)),
                html.Span(_pc(n, c.total) if c.total else "", className="hist-dica-pc"),
            ],
            className="hist-dica-linha",
        )
        for nome, n, cor in (
            ("Concluídas na Maria", c.concluidas, COR_CONCLUIDAS),
            ("Atendimento humano", c.humano, COR_HUMANO),
            ("Pararam", c.pararam, COR_PARARAM),
        )
    ]
    nota, classe = _nota_do_dia(r, d)
    return html.Span(
        [
            html.Span([f"{d:%d/%m}", html.Span(f"{numero(c.total)} {'conversa' if c.total == 1 else 'conversas'}")], className="hist-dica-topo"),
            *linhas,
            html.Span(nota, className=f"hist-dica-nota {classe}".strip()),
        ],
        className="hist-dica",
        style={"transform": _deslocar(fracao, 8)},
        **aria(hidden="true"),
    )


def _barras(dados: Leituras, r: Recorte) -> html.Div:
    n = len(r.dias)
    topo = topo_das_barras(max((r.do_dia(d).total for d in r.dias), default=0))
    eixo = [str(round(topo * f)) for f in (1, 0.75, 0.5, 0.25, 0)]
    colunas = []
    rotulos = []
    for i, d in enumerate(r.dias):
        c = r.do_dia(d)
        escolhido = r.dia == d
        classe = "hist-dia" + (" escolhido" if escolhido else " na-semana" if r.semana and d in r.semana else "")
        segmentos = [
            html.Span(className="hist-seg", style={"height": f"{100 * v / topo:.2f}%", "background": cor})
            for v, cor in ((c.concluidas, COR_CONCLUIDAS), (c.humano, COR_HUMANO), (c.pararam, COR_PARARAM))
        ]
        colunas.append(
            html.Button(
                [*segmentos, _dica_da_barra(r, d, (i + 0.5) / n)],
                id={"tipo": CLIQUE, "o": "dia", "v": d.isoformat(), "k": "barra"},
                n_clicks=0,
                className=classe,
                **aria(
                    pressed="true" if escolhido else "false",
                    label=f"{d:%d/%m}: {numero(c.total)} conversas · {numero(c.concluidas)} concluídas, {numero(c.humano)} ao atendimento humano, {numero(c.pararam)} pararam",
                ),
            )
        )
        mostra = i % 5 == 0 or i == n - 1 or escolhido
        rotulos.append(html.Span(f"{d:%d}" if mostra else "", className="hist-rotulo" + (" escolhido" if escolhido else "")))
    faixa_do_verde: list[Any] = []
    if r.incidente:
        i0 = r.dias.index(r.incidente[0])
        esquerda, largura = 100 * i0 / n, 100 * len(r.incidente) / n
        faixa_do_verde = [
            html.Div(
                className="hist-verde",
                style={"left": f"calc(36px + (100% - 36px) * {esquerda / 100:.4f})", "width": f"calc((100% - 36px) * {largura / 100:.4f})"},
            ),
            html.Span(
                "Verde recusando a credencial", className="hist-verde-rotulo", style={"left": f"calc(36px + (100% - 36px) * {esquerda / 100:.4f} + 8px)"}
            ),
        ]
    return html.Div(
        html.Div(
            [
                html.Div([html.Span(e) for e in eixo], className="hist-eixo", **aria(hidden="true")),
                html.Div([html.Span(style={"top": f"{p}%"}) for p in (0, 25, 50, 75)], className="hist-grade", **aria(hidden="true")),
                *faixa_do_verde,
                html.Div(colunas, className="hist-colunas", role="group", **aria(label="Barras de conversas por dia; clique num dia para filtrar a tela")),
                html.Div(rotulos, className="hist-rotulos", **aria(hidden="true")),
            ],
            className="hist-grafico",
        ),
        className="hist-rolavel",
    )


def _quadro_por_dia(dados: Leituras, r: Recorte) -> html.Section:
    lido = dados.horas.lido_em.astimezone(FUSO)
    fluxo = f"{abas_dos_fluxos.nome_curto(r.fluxo)} · " if r.fluxo else ""
    horario = f", {escrever_faixa(dados.horas_do_dia)}" if dados.horas_do_dia is not None else ""
    sub = f"{NOME_DO_AMBIENTE[dados.ambiente]} · {fluxo}{faixa(r.dias)}{horario} · logs do CloudWatch, lidos às {lido:%H:%M}"
    titulo = "Conversas por dia, e como terminaram"
    if dados.horas.estado is Estado.INDISPONIVEL:
        return quadro_do_canvas(titulo, sub, _legenda(), texto_de_falha(dados.horas), [dados.horas], dados.agora, "flx-quadro hist-quadro hist-por-dia")
    if not r.dias:
        vazio = html.P("O período fica fora dos dias que os logs guardam.", className="texto-vazio")
        return quadro_do_canvas(titulo, sub, _legenda(), vazio, [dados.horas], dados.agora, "flx-quadro hist-quadro hist-por-dia")
    hoje = dados.agora.date()
    ate = f" {hoje:%d/%m} vai até as {lido:%H:%M}." if r.dias[-1] == hoje else ""
    verde = " A faixa do Verde olha o dia todo." if r.incidente and dados.horas_do_dia is not None else ""
    nota = html.P(
        "Os dias baixos são fins de semana e feriados. Passe o mouse num dia para ver os números; clique para ver a tela só dele e clique de novo para tirar."
        + ate
        + verde,
        className="hist-nota",
    )
    return quadro_do_canvas(titulo, sub, _legenda(), [_barras(dados, r), nota], [dados.horas], dados.agora, "flx-quadro hist-quadro hist-por-dia")


# ── A parte concluída, dia a dia ─────────────────────────────────────────────


def _x(i: int, n: int) -> float:
    return i * LARGURA / (n - 1) if n > 1 else LARGURA / 2


def _desenho_da_linha(r: Recorte, partes: list[float], topo: float) -> str:
    n = len(r.dias)
    passo = LARGURA / (n - 1) if n > 1 else LARGURA
    y = [ALTURA - min(p / topo, 1) * ALTURA for p in partes]
    pontos = " ".join(f"{_x(i, n):.1f},{y[i]:.1f}" for i in range(n))
    figuras = []
    if r.incidente:
        i0 = r.dias.index(r.incidente[0])
        x0 = max(0.0, (i0 - 0.3) * passo)
        figuras.append(f'<rect x="{x0:.1f}" y="0" width="{min(LARGURA - x0, len(r.incidente) * passo):.1f}" height="{ALTURA}" fill="#fdeceb"/>')
    if r.trecho != r.dias:
        a, b = r.dias.index(r.trecho[0]), r.dias.index(r.trecho[-1])
        xs = max(0.0, _x(a, n) - 6)
        figuras.append(
            f'<rect x="{xs:.1f}" y="0" width="{_x(b, n) - _x(a, n) + 12:.1f}" height="{ALTURA}" fill="#f5f4e9" stroke="#9b8748" stroke-width="1.5"/>'
        )
    linha = (
        f'<polyline points="{pontos}" fill="none" stroke="#114e2f" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>'
        if n > 1
        else f'<circle cx="{_x(0, n):.1f}" cy="{y[0]:.1f}" r="4" fill="#114e2f"/>'
    )
    texto = 'font-size="11" fill="#55605a" font-family="Inter, system-ui, sans-serif"'
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {LARGURA} {ALTURA_TODA}">'
        + "".join(figuras)
        + f'<line x1="0" y1="{ALTURA}" x2="{LARGURA}" y2="{ALTURA}" stroke="#e6e9e2"/>'
        + f'<line x1="0" y1="{ALTURA / 2:.0f}" x2="{LARGURA}" y2="{ALTURA / 2:.0f}" stroke="#f1f3ee"/>'
        + linha
        + f'<text x="0" y="{ALTURA / 2 - 4:.0f}" {texto}>{round(topo * 50)}%</text>'
        + f'<text x="0" y="156" {texto}>{r.dias[0]:%d/%m}</text>'
        + (f'<text x="{LARGURA}" y="156" {texto} text-anchor="end">{r.dias[-1]:%d/%m}</text>' if n > 1 else "")
        + "</svg>"
    )


def _zonas(r: Recorte, partes: list[float], topo: float) -> list[html.Button]:
    n = len(r.dias)
    meio = LARGURA / (n - 1) / 2 if n > 1 else LARGURA / 2
    zonas = []
    for i, d in enumerate(r.dias):
        x = _x(i, n)
        esquerda, direita = max(0.0, x - meio), min(float(LARGURA), x + meio)
        c = r.do_dia(d)
        y = ALTURA - min(partes[i] / topo, 1) * ALTURA
        dentro = 100 * (x - esquerda) / (direita - esquerda)
        texto = f"{d:%d/%m} · " + (f"{_pc(c.concluidas, c.total)} concluídas ({numero(c.concluidas)} de {numero(c.total)})" if c.total else "sem conversas")
        escolhido = r.dia == d
        zonas.append(
            html.Button(
                [
                    html.Span(className="hist-ponto", style={"left": f"{dentro:.2f}%", "top": f"{100 * y / ALTURA:.2f}%"}),
                    html.Span(texto, className="hist-dica-linha-txt", style={"left": f"{dentro:.2f}%", "transform": _deslocar(x / LARGURA, 10)}),
                ],
                id={"tipo": CLIQUE, "o": "dia", "v": d.isoformat(), "k": "linha"},
                n_clicks=0,
                className="hist-zona" + (" escolhido" if escolhido else ""),
                style={"left": f"{100 * esquerda / LARGURA:.2f}%", "width": f"{100 * (direita - esquerda) / LARGURA:.2f}%"},
                **aria(pressed="true" if escolhido else "false", label=f"{d:%d/%m}: {_pc(c.concluidas, c.total)} concluídas"),
            )
        )
    return zonas


def _texto_da_linha(r: Recorte) -> str:
    if r.incidente:
        antes = r.contas([d for d in r.dias if d < r.incidente[0]])
        durante = r.contas(r.incidente)
        partes = [f"Antes do incidente, a Maria concluía cerca de {_pc(antes.concluidas, antes.total)} das conversas."] if antes.total else []
        quando = f"Em {faixa(r.incidente)}" if len(r.incidente) == 1 else f"De {faixa_curta(r.incidente)}"
        if not durante.total:
            partes.append(f"{quando}, nenhuma conversa.")
        else:
            partes.append(f"{quando}, {'nenhuma' if not durante.concluidas else _pc(durante.concluidas, durante.total)}.")
        return " ".join(partes)
    t = r.contas(r.dias)
    return f"De {faixa_curta(r.dias)}, a Maria concluiu {_pc(t.concluidas, t.total)} das conversas." if t.total else "Nenhuma conversa no período."


def _quadro_da_linha(dados: Leituras, r: Recorte) -> html.Section:
    titulo = "Parte concluída na Maria, dia a dia"
    if dados.horas.estado is Estado.INDISPONIVEL or not r.dias:
        corpo: Any = texto_de_falha(dados.horas) if r.dias else html.P("O período fica fora dos dias que os logs guardam.", className="texto-vazio")
        return quadro_do_canvas(titulo, None, None, corpo, [dados.horas], dados.agora, "flx-quadro hist-quadro hist-linha")
    partes = [c.concluidas / c.total if c.total else 0.0 for c in map(r.do_dia, r.dias)]
    topo = topo_da_linha(max(partes, default=0.0))
    rotulo = f"Linha da parte concluída na Maria por dia, de {faixa(r.dias)}" + (f", {abas_dos_fluxos.nome_curto(r.fluxo)}" if r.fluxo else "")
    imagem = "data:image/svg+xml;base64," + base64.b64encode(_desenho_da_linha(r, partes, topo).encode()).decode()
    grafico = html.Div(
        html.Div([html.Img(src=imagem, alt=rotulo, className="hist-linha-img"), *_zonas(r, partes, topo)], className="hist-linha-caixa"),
        className="hist-rolavel",
    )
    return quadro_do_canvas(
        titulo, None, None, [grafico, html.P(_texto_da_linha(r), className="hist-nota")], [dados.horas], dados.agora, "flx-quadro hist-quadro hist-linha"
    )


# ── Por fluxo ────────────────────────────────────────────────────────────────


def _fluxos(valor: MariaPorHora) -> list[str]:
    """Os fluxos conhecidos, na ordem do canvas, e depois os novos que apareceram nos logs."""
    vistos = {h.fluxo for h in valor.fluxos if h.fluxo}
    return [*NOME_DO_FLUXO, *sorted(vistos - set(NOME_DO_FLUXO))]


def _nota_do_fluxo(dados: Leituras, por_dia: dict[date, conversas.Dia], trecho: list[date], n: int, todas: int) -> str:
    if not n:
        return f"nenhuma {abas_dos_fluxos.no_ambiente(dados.ambiente)}"
    com_conversa = [d for d in trecho if por_dia.get(d, conversas.Dia()).comecaram]
    if len(com_conversa) == 1 and len(trecho) > 1:
        return f"a conversa do recorte foi em {com_conversa[0]:%d/%m}" if n == 1 else f"as {numero(n)} conversas do recorte foram em {com_conversa[0]:%d/%m}"
    return "quase todas as conversas" if conversas.pc(n, todas) >= 90 else f"{conversas.parte(n, todas)} das conversas"


def _quadro_por_fluxo(dados: Leituras, r: Recorte) -> html.Section:
    recorte = html.Span(faixa(r.trecho), className="flx-sub")
    if dados.horas.estado is Estado.INDISPONIVEL:
        return quadro_do_canvas("Por fluxo", None, recorte, texto_de_falha(dados.horas), [dados.horas], dados.agora, "flx-quadro hist-quadro hist-fluxos")
    valor = dados.nas_horas
    por_fluxo = {f: conversas.por_dia(valor, f) for f in _fluxos(dados.valor)}
    contas = {f: Contas.de(conversas.somar(dias, r.trecho)).total for f, dias in por_fluxo.items()}
    todas = Contas.de(conversas.somar(conversas.por_dia(valor, None), r.trecho)).total
    maior = max(1, *contas.values())
    botoes = []
    for f, n in contas.items():
        escolhido = r.fluxo == f
        botoes.append(
            html.Button(
                [
                    html.Span([html.Strong(abas_dos_fluxos.nome_curto(f)), html.Span(numero(n))], className="hist-fluxo-topo"),
                    html.Span(
                        html.Span(className="hist-fluxo-cheio", style={"width": f"{round(100 * n / maior)}%", "minWidth": "4px" if n else "0"}),
                        className="hist-fluxo-trilho",
                    ),
                    html.Span(_nota_do_fluxo(dados, por_fluxo[f], r.trecho, n, todas), className="hist-fluxo-nota"),
                ],
                id={"tipo": CLIQUE, "o": "fluxo", "v": f, "k": ""},
                n_clicks=0,
                className="hist-fluxo" + (" escolhido" if escolhido else ""),
                title="Clique para tirar o filtro" if escolhido else "Clique para ver a tela só deste fluxo",
                **aria(pressed="true" if escolhido else "false"),
            )
        )
    return quadro_do_canvas(
        "Por fluxo", None, recorte, html.Div(botoes, className="hist-fluxos-lista"), [dados.horas], dados.agora, "flx-quadro hist-quadro hist-fluxos"
    )


# ── Semana a semana ──────────────────────────────────────────────────────────


COLUNAS = ("Semana", "Conversas", "Concluídas na Maria", "Atendimento humano", "Pararam no meio")


def _com_parte(n: int, total: int) -> str:
    """ "86 (12%)", como no canvas; sem conversa na semana, só o número."""
    return f"{numero(n)} ({_pc(n, total)})" if total else numero(n)


def _quadro_das_semanas(dados: Leituras, r: Recorte) -> html.Section:
    direita = html.Span("clique numa semana para filtrar a tela", className="flx-sub")
    if dados.horas.estado is Estado.INDISPONIVEL:
        return quadro_do_canvas("Semana a semana", None, direita, texto_de_falha(dados.horas), [dados.horas], dados.agora, "flx-quadro hist-quadro")
    linhas: list[Any] = [html.Div([html.Span(c) for c in COLUNAS], className="hist-semana hist-semana-cabeca")]
    for s in semanas(r.dias):
        t = r.contas(s)
        escolhido = r.semana == s
        contem = r.dia is not None and r.dia in s
        linhas.append(
            html.Button(
                [
                    html.Span(faixa(s)),
                    html.Span(numero(t.total)),
                    html.Span(_com_parte(t.concluidas, t.total)),
                    html.Span(_com_parte(t.humano, t.total)),
                    html.Span(numero(t.pararam)),
                ],
                id={"tipo": CLIQUE, "o": "semana", "v": _chave(s), "k": ""},
                n_clicks=0,
                className="hist-semana" + (" escolhido" if escolhido else " contem" if contem else ""),
                title="Clique para tirar o filtro" if escolhido else "Clique para ver a tela só desta semana",
                **aria(pressed="true" if escolhido else "false"),
            )
        )
    if not r.dias:
        linhas.append(html.P("O período fica fora dos dias que os logs guardam.", className="texto-vazio"))
    return quadro_do_canvas("Semana a semana", None, direita, html.Div(linhas, className="hist-semanas"), [dados.horas], dados.agora, "flx-quadro hist-quadro")


# ── A tela ───────────────────────────────────────────────────────────────────


def corpo(dados: Leituras, escolha: Escolha) -> list[Any]:
    r = recortar(dados, escolha)
    return [
        _filtro(dados, r),
        _aviso_dos_logs(dados),
        _cartoes(dados, r),
        _quadro_por_dia(dados, r),
        html.Div([_quadro_da_linha(dados, r), _quadro_por_fluxo(dados, r)], className="hist-par"),
        _quadro_das_semanas(dados, r),
    ]


def _volume(dados: Leituras, escolha: Escolha) -> list[int]:
    """As conversas de cada hora no recorte (o dia todo, do fluxo escolhido), para as barras da régua."""
    return conversas.por_hora_do_dia(dados.valor, escolha.fluxo, recortar(dados, escolha).trecho)


def _texto(dados: Leituras) -> str:
    horario = f" · {escrever_faixa(dados.horas_do_dia)}" if dados.horas_do_dia is not None else ""
    return f"{periodo.descrever(dados.periodo)}{horario} · {intervalo.FUSO_ESCRITO.lower()}"


def layout(
    periodo: str | None = None,
    de: str | None = None,
    ate: str | None = None,
    mes: str | None = None,
    horas: str | None = None,
    **_: str,
) -> html.Div:
    """O endereço guarda o filtro, como na aba Resumo dos fluxos: ?periodo=, ?de=&ate=, ?mes= e ?horas=14-16."""
    agora = datetime.now(FUSO)
    inicial = intervalo.da_url(agora, PADRAO, periodo, de, ate, mes)
    faixa_ = faixa_de_horas(horas)
    dados = ler(None, *intervalo.argumentos(inicial, PADRAO), faixa_)
    filtros = html.Div(
        [
            intervalo.filtro_de_intervalo(ID_DO_PERIODO, dados.agora, inicial),
            regua.filtro_de_horas(ID_DAS_HORAS, regua.valor(faixa_), _volume(dados, Escolha())),
        ],
        className="filtros-lado",
    )
    return html.Div(
        [
            abas_dos_fluxos.cabecalho_da_tela_de_fluxos(
                "Histórico dos fluxos",
                html.P(PERGUNTA, id="hist-pergunta", className="tela-pergunta"),
                ["Maria", "Técnica", "Fluxos", "Histórico"],
                "Histórico dos fluxos",
                ID_DO_AMBIENTE,
                ID_DO_PERIODO,
                dados.agora,
                periodo_e_horas=filtros,
                icone_do_titulo="calendario",
            ),
            abas_dos_fluxos.abas(abas_dos_fluxos.HISTORICO),
            # O calendário lê e grava o dia escolhido da tela; o Histórico guarda o dia dele no
            # hist-escolha, e este fica vazio.
            filtro_de_dia.armazem(TELA, None),
            dcc.Store(id="hist-escolha", data=Escolha().guardar()),
            html.Div(corpo(dados, Escolha()), id="hist-corpo", className="tela-corpo flx-corpo"),
            html.Div(lista_de_fontes(dados.todas(), dados.agora), id="hist-fontes"),
        ],
        className="tela tela-larga tela-porapp flx-tela",
    )


@callback(
    Output(f"{ID_DO_PERIODO}-texto", "children"),
    Output("hist-corpo", "children"),
    Output("hist-fontes", "children"),
    Output(f"{ID_DAS_HORAS}-miolo", "children"),
    Output(f"{ID_DAS_HORAS}-rotulo", "children"),
    Input("relogio", "n_intervals"),
    Input(ID_DO_AMBIENTE, "value"),
    Input(ID_DO_PERIODO, "data"),
    Input(ID_DAS_HORAS, "data"),
    Input("hist-escolha", "data"),
)
def atualizar(_: int | None, ambiente: str | None, escolhido: Any, horas: Any, da_tela: Any) -> tuple[Any, ...]:
    faixa_ = faixa_de_horas(horas)
    dados = ler(ambiente, *intervalo.argumentos(escolhido, PADRAO), faixa_)
    esta = Escolha.de(da_tela)
    return (
        _texto(dados),
        corpo(dados, esta),
        lista_de_fontes(dados.todas(), dados.agora),
        regua.miolo(ID_DAS_HORAS, faixa_, _volume(dados, esta)),
        regua.rotulo(faixa_),
    )


@callback(
    Output("hist-escolha", "data"),
    Output(ID_DO_PERIODO, "data", allow_duplicate=True),
    Output(ID_DAS_HORAS, "data", allow_duplicate=True),
    Input({"tipo": CLIQUE, "o": ALL, "v": ALL, "k": ALL}, "n_clicks"),
    State("hist-escolha", "data"),
    prevent_initial_call=True,
)
def escolher(_cliques: list[Any], guardado: Any) -> tuple[Any, Any, Any]:
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    # Um botão que acabou de nascer na tela redesenhada também dispara, sem clique.
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    tirar = gatilho.get("v") if gatilho.get("o") == "tirar" else None
    return (
        proxima(Escolha.de(guardado), gatilho).guardar(),
        intervalo.valor(PADRAO) if tirar in ("periodo", "tudo") else dash.no_update,
        None if tirar in ("horas", "tudo") else dash.no_update,
    )
