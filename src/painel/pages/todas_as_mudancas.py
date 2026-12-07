"""Tela Todas as mudanças, como no desenho (MudancasHistorico.dc.html, 07/12): o que mudou em cada aplicação,
mês a mês, com quem fez e onde ficou registrado. É a tabela inteira de "O que mudou" da tela Acessos e
mudanças, que mostra só as 8 mais recentes.

As mesmas fontes (componentes/mudancas.py): os pedidos que entraram na main (GitHub) e as mudanças de
permissão, segredo, parâmetro e login na conta (CloudTrail, nunca o valor), com as renovações das rotinas.
O mês que já passou fica guardado sem prazo (dados/consultas.py, fim_do_mes).

Só a administração, como diz o desenho ("TÉCNICA · SÓ ADMINISTRAÇÃO").

O que se clica (`Escolha`): a aplicação e quem fez; o mês vem do calendário do alto ou dos cartões.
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

from painel.componentes.administracao import QuemVe, quem_ve, selo, so_administracao
from painel.componentes.blocos import aria, icone, lista_de_fontes, nota_de_fonte, texto_de_falha
from painel.componentes.cabecalho import filtro_de_mes, registrar_calendario
from painel.componentes.formato import MESES, data_curta, hora_curta, numero
from painel.componentes.mudancas import Mudanca, mudancas_de
from painel.dados import fontes, obter_fonte
from painel.dados.modelo import FUSO, Estado, Leitura
from painel.dados.telas import ler_ja

ENDERECO = "/acessos/mudancas"
dash.register_page(__name__, path=ENDERECO, name="Todas as mudanças", order=16, title="Todas as mudanças · Visor")

ID_DO_MES = "tmud-mes"
registrar_calendario(ID_DO_MES)
CLIQUE = "tmud-clique"
CLIQUE_DO_MES = "tmud-mes-cartao"
ID_DA_ESCOLHA, ID_DO_CORPO, ID_DAS_FONTES = "tmud-escolha", "tmud-corpo", "tmud-fontes"
MESES_NOS_CARTOES = 2
TODAS, TODOS = "todas", "todos"
# As aplicações que o filtro sempre mostra (como no desenho); outras entram quando aparecem no mês.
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
    mes: date
    ve: QuemVe
    cartoes: tuple[date, ...]
    pedidos: dict[date, Leitura[Any]]
    conta: dict[date, Leitura[Any]]

    def do_mes(self, mes: date) -> list[Mudanca]:
        return mudancas_de(self.pedidos.get(mes), self.conta.get(mes))

    def todas(self) -> list[Leitura[Any]]:
        return [*self.pedidos.values(), *self.conta.values()]


def mes_de(texto: Any, agora: datetime) -> date:
    """O mês do calendário ("2026-11"); sem ele, ou fora do formato, o mês corrente."""
    hoje = agora.astimezone(FUSO).date()
    if isinstance(texto, str):
        try:
            escolhido = date.fromisoformat(f"{texto[:7]}-01")
        except ValueError:
            escolhido = None
        if escolhido is not None and escolhido <= hoje:
            return escolhido
    return hoje.replace(day=1)


def meses_dos_cartoes(agora: datetime) -> tuple[date, ...]:
    """O mês anterior e o corrente, do mais velho para o mais novo (como no desenho)."""
    corrente = agora.astimezone(FUSO).date().replace(day=1)
    meses = [corrente]
    for _ in range(MESES_NOS_CARTOES - 1):
        meses.insert(0, (meses[0] - timedelta(days=1)).replace(day=1))
    return tuple(meses)


def ler(mes: Any, ve: QuemVe) -> Leituras:
    agora = datetime.now(FUSO)
    escolhido = mes_de(mes, agora)
    cartoes = meses_dos_cartoes(agora)
    if not ve.administracao:
        return Leituras(agora, escolhido, ve, cartoes, {}, {})
    fonte = obter_fonte()
    meses = sorted({*cartoes, escolhido})
    pedidos: dict[date, Future[Any]] = {m: ler_ja(partial(fonte.pedidos_do_mes, m)) for m in meses}
    conta: dict[date, Future[Any]] = {m: ler_ja(partial(fonte.mudancas_na_conta, m)) for m in meses}
    return Leituras(agora, escolhido, ve, cartoes, {m: f.result() for m, f in pedidos.items()}, {m: f.result() for m, f in conta.items()})


def _nome_do_mes(mes: date) -> str:
    nome = MESES[mes.month - 1]
    return f"{nome[:1].upper()}{nome[1:]} de {mes.year}"


def filtradas(dados: Leituras, escolha: Escolha) -> list[Mudanca]:
    return [m for m in dados.do_mes(dados.mes) if (escolha.app == TODAS or m.app == escolha.app) and (escolha.quem == TODOS or m.quem == escolha.quem)]


def pessoas(dados: Leituras) -> list[str]:
    """Quem fez alguma mudança nos meses lidos, na ordem em que aparece (a mais recente primeiro)."""
    vistas: dict[str, None] = {}
    for mes in sorted(dados.pedidos, reverse=True):
        for m in dados.do_mes(mes):
            vistas.setdefault(m.quem, None)
    return list(vistas)


def aplicacoes(dados: Leituras) -> list[str]:
    no_mes = {m.app for m in dados.do_mes(dados.mes)}
    return [*APLICACOES, *sorted(no_mes - set(APLICACOES))]


# ── As partes ────────────────────────────────────────────────────────────────


def _falhou(dados: Leituras, mes: date) -> bool:
    leituras = [dados.pedidos.get(mes), dados.conta.get(mes)]
    return all(leitura is None or leitura.estado is Estado.INDISPONIVEL for leitura in leituras)


def _cartoes(dados: Leituras) -> html.Section:
    cartoes = []
    for mes in dados.cartoes:
        escolhido = mes == dados.mes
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
    falhas = [
        leitura for leitura in (dados.pedidos.get(dados.mes), dados.conta.get(dados.mes)) if leitura is not None and leitura.estado is Estado.INDISPONIVEL
    ]
    pecas += [texto_de_falha(leitura) for leitura in falhas]
    limite = dados.agora.astimezone(FUSO).date() - timedelta(days=fontes.DIAS_DO_CLOUDTRAIL)
    if dados.mes <= limite:
        pecas.append(
            html.Span(f"O CloudTrail guarda {fontes.DIAS_DO_CLOUDTRAIL} dias: o que mudou na conta antes de {limite:%d/%m} não aparece.", className="ver-nota")
        )
    pecas.append(html.Span(FONTES_DO_DESENHO, className="ver-nota"))
    lidas = [leitura for leitura in (dados.pedidos.get(dados.mes), dados.conta.get(dados.mes)) if leitura is not None]
    if lidas:
        pecas.append(html.Footer(nota_de_fonte(lidas, dados.agora), className="quadro-pe"))
    return html.Section(pecas, className="quadro ver-quadro tmud-quadro", **aria(label="Mudanças do mês"))


def corpo(dados: Leituras, escolha: Escolha) -> list[Any]:
    if not dados.ve.administracao:
        return [so_administracao(dados.ve, "Todas as mudanças")]
    return [_cartoes(dados), _tabela(dados, escolha)]


def layout(**_: str) -> html.Div:
    ve = quem_ve()
    dados = ler(None, ve)
    return html.Div(
        [
            dcc.Link([icone("voltar"), "Acessos e mudanças"], href="/acessos", className="hpub-voltar"),
            html.Header(
                [
                    html.Div(
                        [
                            html.Span("TÉCNICA · SÓ ADMINISTRAÇÃO", className="hpub-sobre"),
                            html.H1("Todas as mudanças", className="tela-nome"),
                            html.P("O que mudou em cada aplicação, mês a mês, com quem fez e onde ficou registrado.", className="tela-pergunta"),
                        ],
                        className="ver-cabecalho-texto",
                    ),
                    html.Div(
                        [
                            selo(ve),
                            html.Div([html.P("MÊS", className="tela-filtro-rotulo"), filtro_de_mes(ID_DO_MES, dados.agora, dados.mes)], className="ver-mes"),
                        ],
                        className="tmud-cabecalho-direita",
                    ),
                ],
                className="ver-cabecalho",
            ),
            dcc.Store(id=ID_DA_ESCOLHA, data=Escolha()._asdict()),
            html.Div(corpo(dados, Escolha()), id=ID_DO_CORPO, className="ver-corpo"),
            html.Div(lista_de_fontes(dados.todas(), dados.agora), id=ID_DAS_FONTES),
        ],
        className="tela tela-larga flx-tela ver-tela hpub-tela tmud-tela",
    )


@callback(
    Output(ID_DO_CORPO, "children"),
    Output(ID_DAS_FONTES, "children"),
    Input("relogio", "n_intervals"),
    Input(f"{ID_DO_MES}-mes", "value"),
    Input(ID_DA_ESCOLHA, "data"),
)
def atualizar(_: int | None, mes: str | None, guardado: Any) -> tuple[Any, ...]:
    dados = ler(mes, quem_ve())
    return corpo(dados, Escolha.de(guardado)), lista_de_fontes(dados.todas(), dados.agora)


@callback(
    Output(f"{ID_DO_MES}-mes", "value", allow_duplicate=True),
    Input({"tipo": CLIQUE_DO_MES, "v": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def escolher_o_mes(_cliques: list[Any]) -> Any:
    """O cartão de um mês põe aquele mês no calendário do alto."""
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    return gatilho.get("v")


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
