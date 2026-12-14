"""Tela Todas as mudanças, como no desenho (MudancasHistorico.dc.html, 07/12): o que mudou em cada aplicação,
com quem fez e onde ficou registrado. É a tabela inteira de "O que mudou" da tela Acessos e mudanças, que mostra
só as 8 mais recentes.

As mesmas fontes (componentes/mudancas.py): os pedidos que entraram na main (GitHub) e as mudanças de
permissão, segredo, parâmetro e login na conta (CloudTrail, nunca o valor), com as renovações das rotinas.
O mês que já passou fica guardado sem prazo (dados/consultas.py, fim_do_mes).

Só a administração, como diz o desenho ("TÉCNICA · SÓ ADMINISTRAÇÃO").

O que se clica (`Escolha`): a aplicação e quem fez; o período vem do calendário do alto ou dos cartões dos meses.

11/12: o mesmo filtro das outras telas no lugar do mês: o período (calendário de dois meses, abre no mês
corrente, como antes) e o horário (régua de horas, pela hora de cada mudança em Brasília). As fontes continuam
lidas mês a mês: o período lê os meses que toca e fica com os dias dele. O endereço guarda ?periodo=, ?de=&ate=,
?mes= (os links antigos continuam abrindo) e ?horas=14-16.
"""

from __future__ import annotations

from collections.abc import Sequence
from concurrent.futures import Future
from datetime import date, datetime, timedelta
from functools import partial
from typing import Any, NamedTuple

import dash
from dash import ALL, Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import periodo
from painel.componentes import filtro_de_dia, intervalo, regua
from painel.componentes.administracao import QuemVe, quem_ve, selo, so_administracao
from painel.componentes.blocos import aria, icone, lista_de_fontes, nota_de_fonte, texto_de_falha
from painel.componentes.conversas import escrever_faixa, faixa_de_horas
from painel.componentes.formato import MESES, data_curta, hora_curta, numero
from painel.componentes.mudancas import Mudanca, mudancas_de
from painel.dados import fontes, obter_fonte
from painel.dados.modelo import FUSO, Estado, Leitura
from painel.dados.telas import ler_ja

ENDERECO = "/acessos/mudancas"
dash.register_page(__name__, path=ENDERECO, name="Todas as mudanças", order=16, title="Todas as mudanças · Visor")

# 11/12: o período e o horário, os mesmos das outras telas. Abre no mês corrente, como o filtro de mês antigo.
TELA = "todas-as-mudancas"
ID_DO_PERIODO = "tmud-periodo"
PADRAO = periodo.Escolha.MES
intervalo.registrar(ID_DO_PERIODO, TELA, PADRAO, com_ligados=False)
ID_DAS_HORAS = "tmud-horas"
regua.registrar(ID_DAS_HORAS)
UNIDADE = ("mudança", "mudanças")
# Sem a administração, os filtros ficam na página, escondidos (o CSS das classes venceria o atributo hidden).
ESCONDIDO = {"display": "none"}
TIRAR, ID_DOS_FILTROS = "tmud-tirar", "tmud-filtros"
CLIQUE = "tmud-clique"
CLIQUE_DO_MES = "tmud-mes-cartao"
ID_DA_ESCOLHA, ID_DO_CORPO, ID_DAS_FONTES = "tmud-escolha", "tmud-corpo", "tmud-fontes"
MESES_NOS_CARTOES = 2
TODAS, TODOS = "todas", "todos"
# As aplicações que o filtro sempre mostra (como no desenho); outras entram quando aparecem no período.
APLICACOES = ("Maria", "Visor")
FONTES_DO_DESENHO = "Fontes: pedidos no GitHub, CloudTrail da AWS e rotinas do GitHub Actions. Nunca mostra valores de segredos. Hora de Brasília."


class Escolha(NamedTuple):
    app: str = TODAS
    quem: str = TODOS

    @staticmethod
    def de(guardado: Any) -> Escolha:
        if not isinstance(guardado, dict):
            return Escolha()
        return Escolha(str(guardado.get("app") or TODAS), str(guardado.get("quem") or TODOS))


class Leituras(NamedTuple):
    agora: datetime
    p: periodo.Periodo
    faixa: tuple[int, int] | None
    ve: QuemVe
    cartoes: tuple[date, ...]
    pedidos: dict[date, Leitura[Any]]
    conta: dict[date, Leitura[Any]]

    def do_mes(self, mes: date) -> list[Mudanca]:
        return mudancas_de(self.pedidos.get(mes), self.conta.get(mes))

    def do_periodo(self) -> list[Mudanca]:
        """As mudanças dos dias do período (o dia todo), da mais nova para a mais velha."""
        dias = (self.p.primeiro_dia, self.p.ultimo_dia)
        linhas = [m for mes in meses_do_periodo(self.p) for m in self.do_mes(mes) if dias[0] <= m.quando.astimezone(FUSO).date() <= dias[1]]
        return sorted(linhas, key=lambda m: m.quando, reverse=True)

    def do_periodo_lidas(self) -> list[Leitura[Any]]:
        meses = meses_do_periodo(self.p)
        return [leitura for mes in meses for leitura in (self.pedidos.get(mes), self.conta.get(mes)) if leitura is not None]

    def todas(self) -> list[Leitura[Any]]:
        return [*self.pedidos.values(), *self.conta.values()]


def meses_do_periodo(p: periodo.Periodo) -> tuple[date, ...]:
    """O dia 1 de cada mês que o período toca, do mais velho para o mais novo."""
    meses = [p.primeiro_dia.replace(day=1)]
    while meses[-1] < p.ultimo_dia.replace(day=1):
        meses.append((meses[-1].replace(day=28) + timedelta(days=4)).replace(day=1))
    return tuple(meses)


def meses_dos_cartoes(agora: datetime) -> tuple[date, ...]:
    """O mês anterior e o corrente, do mais velho para o mais novo (como no desenho)."""
    corrente = agora.astimezone(FUSO).date().replace(day=1)
    meses = [corrente]
    for _ in range(MESES_NOS_CARTOES - 1):
        meses.insert(0, (meses[0] - timedelta(days=1)).replace(day=1))
    return tuple(meses)


def no_padrao(p: periodo.Periodo) -> bool:
    """O período com que a tela abre: o mês corrente."""
    return p.escolha is PADRAO and p.primeiro_dia == p.agora.astimezone(FUSO).date().replace(day=1)


def ler(guardado: Any, ve: QuemVe, horas: Any = None) -> Leituras:
    """`guardado` é o valor do calendário (intervalo.valor); None é o mês corrente."""
    agora = datetime.now(FUSO)
    p = intervalo.montar(guardado, agora, PADRAO)
    faixa = faixa_de_horas(horas)
    cartoes = meses_dos_cartoes(agora)
    if not ve.administracao:
        return Leituras(agora, p, faixa, ve, cartoes, {}, {})
    fonte = obter_fonte()
    meses = sorted({*cartoes, *meses_do_periodo(p)})
    pedidos: dict[date, Future[Any]] = {m: ler_ja(partial(fonte.pedidos_do_mes, m)) for m in meses}
    conta: dict[date, Future[Any]] = {m: ler_ja(partial(fonte.mudancas_na_conta, m)) for m in meses}
    return Leituras(agora, p, faixa, ve, cartoes, {m: f.result() for m, f in pedidos.items()}, {m: f.result() for m, f in conta.items()})


def _nome_do_mes(mes: date) -> str:
    nome = MESES[mes.month - 1]
    return f"{nome[:1].upper()}{nome[1:]} de {mes.year}"


def nas_horas(mudancas: list[Mudanca], faixa: tuple[int, int] | None) -> list[Mudanca]:
    """Só as mudanças feitas na faixa de horas (hora de Brasília), em qualquer dia do período."""
    if faixa is None:
        return mudancas
    return [m for m in mudancas if faixa[0] <= m.quando.astimezone(FUSO).hour < faixa[1]]


def por_hora(mudancas: list[Mudanca]) -> list[int]:
    """Quantas mudanças houve em cada hora do dia, para as barras da régua."""
    horas = [0] * 24
    for m in mudancas:
        horas[m.quando.astimezone(FUSO).hour] += 1
    return horas


def filtradas(dados: Leituras, escolha: Escolha) -> list[Mudanca]:
    return [
        m
        for m in nas_horas(dados.do_periodo(), dados.faixa)
        if (escolha.app == TODAS or m.app == escolha.app) and (escolha.quem == TODOS or m.quem == escolha.quem)
    ]


def pessoas(dados: Leituras) -> list[str]:
    """Quem fez alguma mudança nos meses lidos, na ordem em que aparece (a mais recente primeiro)."""
    vistas: dict[str, None] = {}
    for mes in sorted(dados.pedidos, reverse=True):
        for m in dados.do_mes(mes):
            vistas.setdefault(m.quem, None)
    return list(vistas)


def aplicacoes(dados: Leituras) -> list[str]:
    no_periodo = {m.app for m in dados.do_periodo()}
    return [*APLICACOES, *sorted(no_periodo - set(APLICACOES))]


def antes_do_cloudtrail(dados: Leituras) -> date | None:
    """O primeiro dia que o CloudTrail ainda guarda, quando o período começa antes dele."""
    limite = dados.agora.astimezone(FUSO).date() - timedelta(days=fontes.DIAS_DO_CLOUDTRAIL)
    return limite if dados.p.primeiro_dia <= limite else None


# ── As partes ────────────────────────────────────────────────────────────────


def _falhou(dados: Leituras, mes: date) -> bool:
    leituras = [dados.pedidos.get(mes), dados.conta.get(mes)]
    return all(leitura is None or leitura.estado is Estado.INDISPONIVEL for leitura in leituras)


def _cartoes(dados: Leituras) -> html.Section:
    cartoes = []
    for mes in dados.cartoes:
        escolhido = dados.p.escolha is periodo.Escolha.MES and dados.p.primeiro_dia == mes
        if _falhou(dados, mes):
            n, nota = "[n]", "sem a leitura agora"
        else:
            lista = dados.do_mes(mes)
            gente = list(dict.fromkeys(m.quem for m in lista))
            n, nota = numero(len(lista)), ", ".join(gente) or "nenhuma mudança"
        cartoes.append(
            html.Button(
                [
                    html.Span(_nome_do_mes(mes), className="hpub-mes-nome"),
                    html.Span(n, className="hpub-mes-n" + (" ver-falta" if n == "[n]" else "")),
                    html.Span(nota, className="hpub-mes-nota"),
                ],
                id={"tipo": CLIQUE_DO_MES, "v": f"{mes:%Y-%m}"},
                n_clicks=0,
                className="hpub-mes tmud-mes" + (" escolhido" if escolhido else ""),
                **aria(pressed="true" if escolhido else "false"),
            )
        )
    return html.Section(cartoes, className="hpub-meses", **aria(label="Meses"))


def _chips(rotulo: str, campo: str, opcoes: Sequence[tuple[str, str]], atual: str) -> html.Div:
    return html.Div(
        [
            html.Span(rotulo, className="tmud-rotulo"),
            *[
                html.Button(
                    nome,
                    id={"tipo": CLIQUE, "o": campo, "v": valor},
                    n_clicks=0,
                    className="hpub-res" + (" escolhido" if valor == atual else ""),
                    **aria(pressed="true" if valor == atual else "false"),
                )
                for valor, nome in opcoes
            ],
        ],
        className="tmud-filtro",
        role="group",
        **aria(label=rotulo.capitalize()),
    )


def _tabela(dados: Leituras, escolha: Escolha) -> html.Section:
    filtros = html.Div(
        [
            _chips("APLICAÇÃO", "app", [(TODAS, "Todas"), *[(a, a) for a in aplicacoes(dados)]], escolha.app),
            _chips("QUEM FEZ", "quem", [(TODOS, "Todos"), *[(p, p) for p in pessoas(dados)]], escolha.quem),
        ],
        className="tmud-filtros",
    )
    linhas = [
        html.Tr(
            [
                html.Td(data_curta(m.quando), className="hpub-data"),
                html.Td(hora_curta(m.quando), className="hpub-hora"),
                html.Td(m.app, className="tmud-app"),
                html.Td(m.texto),
                html.Td(m.quem, className="tmud-quem"),
                html.Td(m.onde, className="tmud-onde"),
            ]
        )
        for m in filtradas(dados, escolha)
    ]
    cabeca = html.Thead(html.Tr([html.Th(t) for t in ("DATA", "HORA", "APLICAÇÃO", "O QUE MUDOU", "QUEM FEZ", "ONDE")]))
    pecas: list[Any] = [filtros, html.Div(html.Table([cabeca, html.Tbody(linhas)], className="hpub-tabela tmud-tabela"), className="hpub-rolagem")]
    if not linhas:
        pecas.append(html.Span("Nenhuma mudança com esse filtro.", className="ver-vazio"))
    lidas = dados.do_periodo_lidas()
    # Uma falha por fonte (GitHub e CloudTrail), mesmo quando o período toca vários meses.
    for de_cada in (dados.pedidos, dados.conta):
        falha = next((de_cada[m] for m in meses_do_periodo(dados.p) if m in de_cada and de_cada[m].estado is Estado.INDISPONIVEL), None)
        if falha is not None:
            pecas.append(texto_de_falha(falha))
    limite = antes_do_cloudtrail(dados)
    if limite is not None:
        pecas.append(
            html.Span(f"O CloudTrail guarda {fontes.DIAS_DO_CLOUDTRAIL} dias: o que mudou na conta antes de {limite:%d/%m} não aparece.", className="ver-nota")
        )
    pecas.append(html.Span(FONTES_DO_DESENHO, className="ver-nota"))
    if lidas:
        pecas.append(html.Footer(nota_de_fonte(lidas, dados.agora), className="quadro-pe"))
    return html.Section(pecas, className="quadro ver-quadro tmud-quadro", **aria(label="Mudanças do período"))


def corpo(dados: Leituras, escolha: Escolha) -> list[Any]:
    if not dados.ve.administracao:
        return [so_administracao(dados.ve, "Todas as mudanças")]
    return [_cartoes(dados), _tabela(dados, escolha)]


def _filtro(p: periodo.Periodo, faixa: tuple[int, int] | None) -> list[Any]:
    """11/12: o filtro da tabela, como nas outras telas: o período e o horário escolhidos, com x, e Limpar."""
    tirar: list[tuple[str, str, str]] = []
    if not no_padrao(p):
        tirar.append(("periodo", f"Período {periodo.curto(p)}", "Tirar o filtro do período"))
    if faixa is not None:
        tirar.append(("horas", f"Horário {regua.rotulo(faixa)}", "Tirar o filtro do horário"))
    chips: list[Any] = [
        html.Button(
            [texto, html.Span("×", className="flx-chip-x", **aria(hidden="true"))],
            id={"tipo": TIRAR, "v": campo},
            n_clicks=0,
            className="flx-chip",
            **aria(label=rotulo),
        )
        for campo, texto, rotulo in tirar
    ]
    if tirar:
        chips.append(html.Button("Limpar", id={"tipo": TIRAR, "v": "tudo"}, n_clicks=0, className="flx-limpar"))
    dica = "A tabela mostra as mudanças feitas no período e no horário." if tirar else "Escolha o período e o horário no alto para filtrar a tabela."
    return [
        html.Span("FILTRO DA TABELA", className="flx-filtro-rotulo"),
        html.Strong(periodo.curto(p), className="flx-filtro-periodo") if no_padrao(p) else None,
        *chips,
        html.Span(dica, className="flx-filtro-dica"),
        html.Span(intervalo.botao_copiar(ID_DO_PERIODO), className="result-filtros-acoes"),
    ]


def _trilha() -> list[Any]:
    seta = html.Span("›", **aria(hidden="true"))
    return ["Maria", " ", seta, " ", "Técnica", " ", seta, " ", "Acessos e mudanças", " ", seta, " ", "Todas as mudanças"]


def _topo(filtros: Any, visivel: bool) -> html.Div:
    """Sem a administração, os filtros ficam escondidos, sem dado nenhum: os callbacks da tela precisam deles na
    página (sem eles, o Dash acusa erro no console a cada volta do relógio)."""
    return html.Div(
        [
            html.P(_trilha(), className="flx-trilha"),
            html.Div(
                html.Div([html.P("PERÍODO E HORÁRIO", className="tela-filtro-rotulo"), filtros], className="tela-filtro flx-grupo"),
                className="flx-filtros",
                style=None if visivel else ESCONDIDO,
            ),
        ],
        className="flx-topo",
    )


def texto_do_periodo(p: periodo.Periodo, faixa: tuple[int, int] | None) -> str:
    return f"{periodo.descrever(p)}{', ' + escrever_faixa(faixa) if faixa else ''} · {intervalo.FUSO_ESCRITO.lower()}"


def layout(
    periodo: str | None = None,
    de: str | None = None,
    ate: str | None = None,
    mes: str | None = None,
    horas: str | None = None,
    **_: str,
) -> html.Div:
    """O endereço guarda o filtro, como nas outras telas: ?periodo=, ?de=&ate=, ?mes= (o link antigo) e ?horas=14-16."""
    ve = quem_ve()
    agora = datetime.now(FUSO)
    inicial = intervalo.da_url(agora, PADRAO, periodo, de, ate, mes)
    dados = ler(inicial, ve, horas)
    filtros = html.Div(
        [
            intervalo.filtro_de_intervalo(ID_DO_PERIODO, agora, inicial),
            regua.filtro_de_horas(ID_DAS_HORAS, regua.valor(dados.faixa), por_hora(dados.do_periodo()), UNIDADE),
        ],
        className="filtros-lado",
    )
    return html.Div(
        [
            _topo(filtros, ve.administracao),
            dcc.Link([icone("voltar"), "Acessos e mudanças"], href="/acessos", className="hpub-voltar"),
            html.Header(
                [
                    html.Div(
                        [
                            html.Span("TÉCNICA · SÓ ADMINISTRAÇÃO", className="hpub-sobre"),
                            html.H1("Todas as mudanças", className="tela-nome"),
                            html.P("O que mudou em cada aplicação no período, com quem fez e onde ficou registrado.", className="tela-pergunta"),
                        ],
                        className="ver-cabecalho-texto",
                    ),
                    html.Div(selo(ve), className="tmud-cabecalho-direita"),
                ],
                className="ver-cabecalho",
            ),
            dcc.Store(id=ID_DA_ESCOLHA, data=Escolha()._asdict()),
            # O calendário lê e grava o dia escolhido da tela; esta tela não tem filtro de dia, e ele fica vazio.
            filtro_de_dia.armazem(TELA, None),
            html.Section(
                _filtro(dados.p, dados.faixa) if ve.administracao else [],
                id=ID_DOS_FILTROS,
                className="flx-filtro",
                style=None if ve.administracao else ESCONDIDO,
                **aria(label="Filtro da tabela"),
            ),
            html.Div(corpo(dados, Escolha()), id=ID_DO_CORPO, className="ver-corpo"),
            html.Div(lista_de_fontes(dados.todas(), dados.agora), id=ID_DAS_FONTES),
        ],
        className="tela tela-larga flx-tela ver-tela hpub-tela tmud-tela",
    )


@callback(
    Output(ID_DO_CORPO, "children"),
    Output(ID_DAS_FONTES, "children"),
    Output(f"{ID_DO_PERIODO}-texto", "children"),
    Output(ID_DOS_FILTROS, "children"),
    Output(f"{ID_DAS_HORAS}-miolo", "children"),
    Output(f"{ID_DAS_HORAS}-rotulo", "children"),
    Input("relogio", "n_intervals"),
    Input(ID_DO_PERIODO, "data"),
    Input(ID_DAS_HORAS, "data"),
    Input(ID_DA_ESCOLHA, "data"),
)
def atualizar(_: int | None, escolhido: Any, horas: Any, guardado: Any) -> tuple[Any, ...]:
    ve = quem_ve()
    if not ve.administracao:
        raise PreventUpdate
    dados = ler(escolhido, ve, horas)
    return (
        corpo(dados, Escolha.de(guardado)),
        lista_de_fontes(dados.todas(), dados.agora),
        texto_do_periodo(dados.p, dados.faixa),
        _filtro(dados.p, dados.faixa),
        regua.miolo(ID_DAS_HORAS, dados.faixa, por_hora(dados.do_periodo()), UNIDADE),
        regua.rotulo(dados.faixa),
    )


@callback(
    Output(ID_DO_PERIODO, "data", allow_duplicate=True),
    Input({"tipo": CLIQUE_DO_MES, "v": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def escolher_o_mes(_cliques: list[Any]) -> Any:
    """O cartão de um mês põe aquele mês no calendário do alto."""
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    return intervalo.valor(periodo.Escolha.MES, mes=str(gatilho.get("v") or "")[:7] or None)


@callback(
    Output(ID_DO_PERIODO, "data", allow_duplicate=True),
    Output(ID_DAS_HORAS, "data", allow_duplicate=True),
    Input({"tipo": TIRAR, "v": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def tirar(_cliques: list[Any]) -> tuple[Any, Any]:
    """O x de cada filtro e o Limpar: o período volta ao mês corrente, o horário ao dia todo."""
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    v = gatilho.get("v")
    return (
        intervalo.valor(PADRAO) if v in ("periodo", "tudo") else dash.no_update,
        None if v in ("horas", "tudo") else dash.no_update,
    )


@callback(
    Output(ID_DA_ESCOLHA, "data"),
    Input({"tipo": CLIQUE, "o": ALL, "v": ALL}, "n_clicks"),
    State(ID_DA_ESCOLHA, "data"),
    prevent_initial_call=True,
)
def escolher(_cliques: list[Any], guardado: Any) -> Any:
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    atual = Escolha.de(guardado)
    campo, v = gatilho.get("o"), str(gatilho.get("v") or "")
    if campo == "app":
        return atual._replace(app=v or TODAS)._asdict()
    if campo == "quem":
        return atual._replace(quem=v or TODOS)._asdict()
    raise PreventUpdate
