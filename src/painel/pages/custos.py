"""Tela Custos da Gestão (canvas, Custos, 30/11): quanto a conta gasta, por aplicação e por mês.

Decisão de 30/11: a fatura da AWS (Cost Explorer) fica de fora por enquanto, e não há
orçamento definido. A tela mostra o que o Visor mede de verdade, a inteligência artificial
(cada modelo com o preço da sua região, painel/precos.py), e deixa reservados, com o que
falta e de quem depende, os quadros que só a fatura responde: para onde vai o dinheiro e os
bancos de dados.

O clique num dia do ritmo do mês é o filtro de dia de todas as telas; o clique num mês dos
12 meses troca o mês da tela.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from functools import partial
from typing import Any, NamedTuple

import dash
import plotly.graph_objects as go
from dash import ALL, Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import gasto
from painel.aplicacoes import ICONES, NOMES, ORDEM
from painel.componentes import filtro_de_dia, graficos
from painel.componentes.blocos import Pendencia, aria, icone, lista_de_fontes, nota_de_fonte, quadro, reservado
from painel.componentes.cabecalho import cabecalho
from painel.componentes.formato import MESES, dinheiro, numero
from painel.dados import obter_fonte
from painel.dados.modelo import FUSO, Estado, GastoDeIA, Leitura, juntar
from painel.dados.telas import ler_ja
from painel.precos import PRECOS, SAO_PAULO, VIRGINIA, Parcela, parcelas, sem_preco, total

dash.register_page(__name__, path="/custos", name="Custos", order=4, title="Custos · Visor")

TELA = "custos"
CLIQUE = "custos-clique"
MESES_NA_TELA = 12
filtro_de_dia.registrar(TELA, "Os números do topo passam a ser só daquele dia.", "O ritmo e os 12 meses seguem com o mês inteiro.")
REGIAO_EM_PALAVRAS = {VIRGINIA: "Virgínia", SAO_PAULO: "São Paulo"}
FATURA = Pendencia(
    "Ler a fatura da conta",
    "Servidores, bancos, rede, monitoramento e impostos só a fatura da AWS mostra. A leitura dela (Cost Explorer) ficou de fora por enquanto.",
    "Nicole e Ícaro decidem",
)


class Escolha(NamedTuple):
    app: str = "todas"
    mes: str | None = None  # "2026-11"; nenhum é o mês corrente

    @staticmethod
    def de(guardado: Any) -> Escolha:
        if not isinstance(guardado, dict):
            return Escolha()
        app, mes = guardado.get("app"), guardado.get("mes")
        return Escolha(app if app in ("todas", *ORDEM) else "todas", mes if isinstance(mes, str) and len(mes) == 7 else None)

    def guardar(self) -> dict[str, Any]:
        return self._asdict()

    def primeiro_dia(self, agora: datetime) -> date:
        try:
            return date.fromisoformat(f"{self.mes}-01") if self.mes else agora.date().replace(day=1)
        except ValueError:
            return agora.date().replace(day=1)


def proxima(atual: Escolha, gatilho: Any) -> Escolha:
    if not isinstance(gatilho, dict):
        return atual
    o, v = gatilho.get("o"), str(gatilho.get("v", ""))
    if o == "app":
        return atual._replace(app=v) if v in ("todas", *ORDEM) else atual
    if o == "mes":
        return atual._replace(mes=None if atual.mes == v else v)
    return atual


class Leituras(NamedTuple):
    agora: datetime
    primeiro: date
    dias: dict[date, Leitura[GastoDeIA]]
    meses: list[tuple[date, Leitura[GastoDeIA]]]
    dia: date | None = None

    def todas(self) -> list[Leitura[Any]]:
        return [*self.dias.values(), *(m for _, m in self.meses)]

    @property
    def ultimo(self) -> date:
        fim = gasto.ultimo_do_mes(self.primeiro)
        return min(fim, self.agora.date())


def _meses_ate(mes: date, quantos: int) -> list[date]:
    lista = [mes]
    while len(lista) < quantos:
        lista.insert(0, gasto.mes_anterior(lista[0]))
    return lista


def ler(escolha: Escolha, dia: date | None = None) -> Leituras:
    agora = datetime.now(FUSO)
    fonte = obter_fonte()
    primeiro = escolha.primeiro_dia(agora)
    ultimo = min(gasto.ultimo_do_mes(primeiro), agora.date())
    dias_do_mes = [primeiro + timedelta(days=n) for n in range((ultimo - primeiro).days + 1)]
    dias = {d: ler_ja(partial(fonte.gasto_do_dia, d)) for d in dias_do_mes}
    meses = [(m, ler_ja(partial(fonte.gasto_do_mes, m))) for m in _meses_ate(agora.date().replace(day=1), MESES_NA_TELA)]
    return Leituras(agora, primeiro, {d: f.result() for d, f in dias.items()}, [(m, f.result()) for m, f in meses], dia)


def _nome_do_mes(mes: date) -> str:
    return f"{MESES[mes.month - 1]} de {mes.year}"


def _botao(o: str, v: str, filhos: Any, classe: str, escolhido: bool, dica: str = "") -> html.Button:
    return html.Button(
        filhos,
        id={"tipo": CLIQUE, "o": o, "v": v},
        n_clicks=0,
        className=classe + (" escolhido" if escolhido else ""),
        title=dica or None,
        **aria(pressed="true" if escolhido else "false"),
    )


# ── O topo ───────────────────────────────────────────────────────────────────


def _abas(escolha: Escolha) -> html.Section:
    abas = [_botao("app", "todas", [icone("grade"), "Todas"], "porapp-aba", escolha.app == "todas")]
    abas += [_botao("app", k, [icone(ICONES[k]), NOMES[k]], "porapp-aba", escolha.app == k) for k in ORDEM]
    return html.Section(html.Div(abas, className="porapp-abas", role="group", **aria(label="Escolher aplicação")), className="porapp-aplicacao")


def _mes_do_gasto(dados: Leituras) -> Leitura[GastoDeIA]:
    leitura = next((m for primeiro, m in dados.meses if primeiro == dados.primeiro), None)
    if leitura is not None:
        return leitura
    return juntar(list(dados.dias.values()), partial(gasto.somar, dados.primeiro))


def _indicadores(dados: Leituras) -> html.Section:
    mes = _mes_do_gasto(dados)
    nome = _nome_do_mes(dados.primeiro)
    cartoes: list[Any] = []

    def cartao(titulo: str, valor: str, nota: str, leituras: list[Leitura[Any]], tom: str = "bom") -> html.Div:
        return html.Div(
            [
                html.Span(titulo, className="porapp-medidor-titulo"),
                html.Span(valor, className=f"app-numero tom-{tom}"),
                html.Span(nota, className="porapp-nota"),
                nota_de_fonte(leituras, dados.agora),
            ],
            className="app-numero-caixa",
        )

    if mes.estado is not Estado.OK or mes.valor is None:
        corpo_do_mes: Any = html.P(
            "Não deu para ler o gasto da IA agora." if mes.estado is Estado.INDISPONIVEL else f"Nenhum gasto de IA em {nome}.",
            className="texto-aviso" if mes.estado is Estado.INDISPONIVEL else "texto-vazio",
        )
        cartoes.append(
            html.Div(
                [html.Span(f"IA EM {nome.upper()}", className="porapp-medidor-titulo"), corpo_do_mes, nota_de_fonte([mes], dados.agora)],
                className="app-numero-caixa",
            )
        )
    else:
        cartoes.append(cartao(f"IA EM {nome.upper()}", dinheiro(total(mes.valor)), "cada modelo com o preço da sua região", [mes]))
        corrente = dados.primeiro == dados.agora.date().replace(day=1)
        if corrente:
            dias_passados = dados.agora.day
            dias_do_mes = gasto.ultimo_do_mes(dados.primeiro).day
            previsao = total(mes.valor) / dias_passados * dias_do_mes if dias_passados else 0.0
            cartoes.append(
                cartao(
                    "PREVISÃO DO MÊS",
                    dinheiro(previsao),
                    "no ritmo de hoje" if dias_passados == 1 else f"no ritmo dos {dias_passados} dias até hoje",
                    [mes],
                    "dourado",
                )
            )
        anterior = next((m for primeiro, m in dados.meses if primeiro == gasto.mes_anterior(dados.primeiro)), None)
        if anterior is not None and anterior.estado is Estado.OK and anterior.valor is not None:
            cartoes.append(
                cartao(
                    "MÊS ANTERIOR",
                    dinheiro(total(anterior.valor)),
                    f"{MESES[gasto.mes_anterior(dados.primeiro).month - 1]} inteiro",
                    [anterior],
                    "suave",
                )
            )
    if dados.dia:
        do_dia = dados.dias.get(dados.dia)
        if do_dia is not None and do_dia.estado is Estado.OK and do_dia.valor is not None:
            cartoes.insert(0, cartao(f"IA EM {dados.dia:%d/%m}", dinheiro(total(do_dia.valor)), "o dia escolhido no ritmo do mês", [do_dia]))
    return html.Section(cartoes, className="app-numeros custos-numeros", **aria(label="Indicadores de custo"))


# ── Os quadros ───────────────────────────────────────────────────────────────


def _figura_do_ritmo(dados: Leituras, tema: str | None) -> go.Figure:
    c = graficos.cores(tema)
    dias = sorted(dados.dias)
    valores = [total(g) if (g := dados.dias[d].valor) is not None else 0.0 for d in dias]
    acumulado: list[float] = []
    for v in valores:
        acumulado.append((acumulado[-1] if acumulado else 0.0) + v)
    x = [datetime.combine(d, time(12), tzinfo=FUSO) for d in dias]
    figura = go.Figure()
    figura.add_bar(x=x, y=valores, marker_color=c["grade"], hovertemplate="%{x|%d/%m}: US$ %{y:.2f} no dia<extra></extra>")
    figura.add_scatter(
        x=x, y=acumulado, mode="lines", line={"color": c["bom"], "width": 3}, hovertemplate="%{x|%d/%m}: US$ %{y:.2f} no mês até aqui<extra></extra>"
    )
    corrente = dados.primeiro == dados.agora.date().replace(day=1)
    if corrente and acumulado and dias:
        fim = gasto.ultimo_do_mes(dados.primeiro)
        previsao = acumulado[-1] / len(dias) * fim.day
        figura.add_scatter(
            x=[x[-1], datetime.combine(fim, time(12), tzinfo=FUSO)],
            y=[acumulado[-1], previsao],
            mode="lines",
            line={"color": c.get("dourado", c["rosa"]), "width": 2, "dash": "dash"},
            hovertemplate="previsão no ritmo atual: US$ %{y:.2f}<extra></extra>",
        )
    figura.update_layout(
        **graficos.layout_base(tema),
        height=240,
        barcornerradius=2,
        xaxis={"showgrid": False, "fixedrange": True, "tickformat": "%d/%m"},
        yaxis={"gridcolor": c["grade"], "fixedrange": True, "tickprefix": "US$ ", "rangemode": "tozero"},
    )
    return filtro_de_dia.destacar(figura, dados.dia, tema)


def _ritmo(dados: Leituras, tema: str | None) -> html.Section:
    leituras = list(dados.dias.values())
    falha = next((leitura for leitura in leituras if leitura.estado is Estado.INDISPONIVEL), None)
    corpo: list[Any] = []
    if falha is not None:
        corpo.append(html.P(["Não deu para ler o gasto de algum dia. ", falha.motivo or ""], className="texto-aviso"))
    corpo += [
        filtro_de_dia.grafico(TELA, "ritmo", _figura_do_ritmo(dados, tema)),
        html.Div(
            [
                html.Span([html.Span(className="porapp-escala desemp-cor-outro"), "gasto do dia"]),
                html.Span([html.Span(className="porapp-legenda-barra desemp-linha"), "acumulado no mês"]),
                html.Span([html.Span(className="porapp-legenda-media"), "previsão no ritmo atual"]),
            ],
            className="porapp-legenda",
        ),
        html.P(
            "Ainda não há orçamento definido para a conta; quando houver, a linha dele entra aqui. Clique num dia para ver só ele no topo.",
            className="porapp-nota",
        ),
    ]
    return quadro("Ritmo do mês da IA", corpo, leituras, dados.agora, lateral=_nome_do_mes(dados.primeiro), classe="porapp-quadro")


def _doze_meses(dados: Leituras, escolha: Escolha) -> html.Section:
    valores = [(m, total(leitura.valor) if leitura.estado is Estado.OK and leitura.valor is not None else None) for m, leitura in dados.meses]
    maior = max((v for _, v in valores if v), default=0.0) or 1.0
    colunas = [
        _botao(
            "mes",
            f"{m:%Y-%m}",
            [
                html.Span(className="custos-barra", style={"height": f"{100 * (v or 0) / maior:.0f}%"}),
                html.Span(MESES[m.month - 1][:3], className="custos-mes-nome"),
            ],
            "custos-coluna" + (" custos-sem" if v is None else ""),
            m == dados.primeiro,
            f"{_nome_do_mes(m)}: {dinheiro(v) if v is not None else 'sem leitura'} · clique para ver este mês",
        )
        for m, v in valores
    ]
    nota = "A métrica do Bedrock guarda 15 meses; o gasto antes disso só a fatura mostra."
    return quadro(
        "12 meses da IA",
        [html.Div(colunas, className="custos-colunas", role="group", **aria(label="Gasto da IA por mês")), html.P(nota, className="porapp-nota")],
        [m for _, m in dados.meses],
        dados.agora,
        lateral="US$ · clique num mês para ver",
        classe="porapp-quadro",
    )


def _por_modelo(dados: Leituras) -> html.Section:
    mes = _mes_do_gasto(dados)
    if mes.estado is not Estado.OK or mes.valor is None:
        corpo: Any = html.P(
            "Não deu para ler o gasto da IA agora." if mes.estado is Estado.INDISPONIVEL else "Nenhum gasto de IA neste mês.", className="texto-vazio"
        )
        return quadro("Inteligência artificial por uso", corpo, [mes], dados.agora, classe="porapp-quadro")
    g = mes.valor
    # A tabela do canvas (01/12): uso, região, tokens lidos e escritos, o custo de cada parte e
    # o total com a barra (verde o lido, dourado o escrito).
    usos = []
    for m in g.modelos:
        preco = PRECOS.get((m.regiao, m.modelo))
        if preco is None or not (m.entrada or m.saida):
            continue
        usos.append((preco, m, m.entrada * preco.entrada / 1_000_000, m.saida * preco.saida / 1_000_000))
    usos.sort(key=lambda u: -(u[2] + u[3]))
    maior = max((lido + escrito for _, _, lido, escrito in usos), default=0.0) or 1.0
    cabeca = html.Tr([html.Th(t, scope="col") for t in ("Uso", "Região", "Tokens lidos", "Tokens escritos", "Custo lido", "Custo escrito", "Total")])
    linhas = [
        html.Tr(
            [
                html.Th(preco.papel, scope="row"),
                html.Td(REGIAO_EM_PALAVRAS.get(m.regiao, m.regiao), className="custos-regiao"),
                html.Td(numero(m.entrada), className="numero"),
                html.Td("—" if preco.busca else numero(m.saida), className="numero"),
                html.Td(dinheiro(lido), className="numero"),
                html.Td("—" if preco.busca else dinheiro(escrito), className="numero"),
                html.Td(
                    html.Span(
                        [
                            html.Span(
                                [
                                    html.Span(className="fundo-bom", style={"width": f"{100 * lido / maior:.1f}%"}),
                                    html.Span(className="fundo-dourado", style={"width": f"{100 * escrito / maior:.1f}%"}),
                                ],
                                className="custos-total-barra",
                                **aria(hidden="true"),
                            ),
                            html.Strong(dinheiro(lido + escrito)),
                        ],
                        className="custos-total",
                    )
                ),
            ]
        )
        for preco, m, lido, escrito in usos
    ]
    p = parcelas(g)
    soma = total(g)
    partes = html.Div(
        [
            html.Span(
                [
                    html.Span(className=f"porapp-escala fundo-{tom}"),
                    nome,
                    " ",
                    html.Strong(dinheiro(p[parcela])),
                    f" {round(100 * p[parcela] / soma) if soma else 0}%",
                ]
            )
            for parcela, nome, tom in (
                (Parcela.LIDO, "texto lido", "bom"),
                (Parcela.ESCRITO, "texto escrito", "dourado"),
                (Parcela.BUSCA, "busca por semelhança", "outro"),
            )
        ],
        className="porapp-legenda",
    )
    tabela = html.Div(html.Table([html.Thead(cabeca), html.Tbody(linhas)], className="tabela custos-tabela"), className="tabela-rolavel")
    corpo = [partes, tabela]
    if not g.modelos:
        corpo.append(html.P("Este mês foi lido antes do detalhe por modelo: o gasto aparece todo pelo preço da Virgínia.", className="porapp-nota"))
    faltam = sem_preco(g)
    if faltam:
        nomes = [peca for i, f in enumerate(faltam) for peca in ([", "] if i else []) + [html.Code(f)]]
        corpo.append(html.P(["Fora do total, sem preço na tabela do Visor: ", *nomes, "."], className="texto-aviso"))
    return quadro(
        "Inteligência artificial por uso",
        corpo,
        [mes],
        dados.agora,
        lateral=html.Span(f"{dinheiro(soma)} em {_nome_do_mes(dados.primeiro)}", className="porapp-total"),
        classe="porapp-quadro",
    )


def _da_aplicacao(dados: Leituras, chave: str) -> list[Any]:
    """A aba de uma aplicação: a Maria tem a IA; as outras, só a fatura vai separar."""
    if chave != "maria":
        return [
            html.P(
                f"{NOMES[chave]} não usa inteligência artificial: o custo dela está todo nos servidores, bancos e rede, que só a fatura separa por aplicação.",
                className="app-resumo",
            ),
            reservado(f"Custo de {NOMES[chave]}", [FATURA], "fatura da AWS, ainda sem leitura"),
        ]
    return [
        html.P(
            "A Maria é a única aplicação com inteligência artificial: o gasto da IA abaixo é dela, mais os testes da equipe na mesma conta.",
            className="app-resumo",
        ),
        _por_modelo(dados),
        dcc.Link(
            [
                html.Strong(["O custo da Maria em detalhe", icone("encaminhar")]),
                html.Span("por assunto, a parte que as conversas registram e o gasto fora do atendimento"),
            ],
            href="/aplicacao",
            className="app-link custos-detalhe",
        ),
        reservado("Servidores, bancos e rede da Maria", [FATURA], "fatura da AWS, ainda sem leitura"),
    ]


def corpo(dados: Leituras, escolha: Escolha, tema: str | None = None) -> list[Any]:
    topo = [_abas(escolha), _indicadores(dados)]
    if escolha.app != "todas":
        return [*topo, *_da_aplicacao(dados, escolha.app), _ritmo(dados, tema)]
    # A ordem do canvas, com o que o Visor lê primeiro (01/12): o ritmo e os 12 meses, a IA por
    # uso em tabela, e no fim o que espera a fatura (para onde vai o dinheiro e os bancos).
    return [
        *topo,
        html.Div([_ritmo(dados, tema), _doze_meses(dados, escolha)], className="porapp-par result-par-igual"),
        _por_modelo(dados),
        html.Div(
            [
                reservado("Para onde vai o dinheiro", [FATURA], "fatura da AWS, ainda sem leitura"),
                reservado("Bancos de dados", [FATURA], "fatura da AWS, ainda sem leitura"),
            ],
            className="porapp-par result-par-igual",
        ),
    ]


def layout(dia: str | None = None, app: str | None = None, **_: str) -> html.Div:
    agora = datetime.now(FUSO)
    escolhido = filtro_de_dia.dia_de(filtro_de_dia.ler(dia, agora))
    # ?app=email abre a aba da aplicação (o atalho "Custos" da tela de cada aplicação, 01/12).
    escolha = Escolha(app=app) if app in ORDEM else Escolha()
    dados = ler(escolha, escolhido)
    return html.Div(
        [
            html.P("GESTÃO · CUSTOS", className="tela-sobretitulo"),
            cabecalho(
                "Custos",
                "Quanto a conta gasta, por aplicação e por mês. Por enquanto, o que o Visor mede é a inteligência artificial; o resto espera a leitura da fatura.",
            ),
            filtro_de_dia.armazem(TELA, escolhido),
            filtro_de_dia.faixa(TELA, escolhido),
            dcc.Store(id="custos-escolha", data=escolha.guardar()),
            html.Div(corpo(dados, escolha), id="custos-corpo", className="tela-corpo"),
            html.Div(lista_de_fontes(dados.todas(), dados.agora), id="custos-fontes"),
        ],
        className="tela tela-larga",
    )


@callback(
    Output("custos-corpo", "children"),
    Output("custos-fontes", "children"),
    Input("relogio", "n_intervals"),
    Input("tema", "data"),
    filtro_de_dia.entrada(TELA),
    Input("custos-escolha", "data"),
)
def atualizar(_: int | None, tema: str | None, guardado: Any, da_tela: Any) -> tuple[Any, ...]:
    escolha = Escolha.de(da_tela)
    dados = ler(escolha, filtro_de_dia.dia_de(filtro_de_dia.filtro(guardado).quando))
    return corpo(dados, escolha, tema), lista_de_fontes(dados.todas(), dados.agora)


@callback(
    Output("custos-escolha", "data"),
    Output({"tipo": filtro_de_dia.ARMAZEM, "tela": TELA}, "data", allow_duplicate=True),
    Input({"tipo": CLIQUE, "o": ALL, "v": ALL}, "n_clicks"),
    State("custos-escolha", "data"),
    prevent_initial_call=True,
)
def escolher(_cliques: list[Any], guardado: Any) -> tuple[Any, Any]:
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    nova = proxima(Escolha.de(guardado), gatilho)
    # Trocar de mês tira o dia escolhido, que era do outro mês.
    return nova.guardar(), (None if gatilho.get("o") == "mes" else dash.no_update)
