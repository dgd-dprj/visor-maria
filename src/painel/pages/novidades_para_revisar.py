"""Novidades para revisar (issue #118): a fila da revisão dos rascunhos gerados por IA, só para a administração.

Abas Rascunho, Revisado, Rejeitado e Publicado (com a contagem), lista com o PR de origem, o tipo, a aplicação, a data e as
quatro verificações, e a ação rápida de cada linha: Abrir revisão, Publicar (só se revisado), Rejeitar, Reabrir (rejeitada) e
Abrir o PR. Cada ação grava um evento no histórico da novidade. O contador de rascunhos aparece no menu lateral.
"""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any

import dash
from dash import ALL, Input, Output, State, callback, dcc, html

from painel import notificacoes
from painel.componentes.administracao import QuemVe, quem_ve, registrar, selo
from painel.componentes.blocos import aria, icone
from painel.componentes.cabecalho import cabecalho_da_tela
from painel.dados.banco import BancoIndisponivel
from painel.dados.modelo import FUSO
from painel.novidades import MESES, TIPOS
from painel.novidades_ia import revisao
from painel.novidades_ia.revisao import Linha

NOME = "Novidades para revisar"
dash.register_page(__name__, path="/novidades-para-revisar", name=NOME, title="Novidades para revisar · Visor Maria", layout=lambda **_: layout())

NOMES_DAS_ABAS = {"rascunho": "Rascunho", "revisado": "Revisado", "rejeitado": "Rejeitado", "publicado": "Publicado"}
VERIFICACOES = ("Prints com dados fictícios", "Sem dado pessoal", "Texto sem hífen, em português", "Revisado por uma pessoa")
DESCRICAO = "Rascunhos gerados pela IA a partir dos PRs de feature em produção e novidades escritas à mão. Só a administração vê esta página."
NOVA = "/novidades-para-revisar/nova"
AVISO_SEM_BANCO = "Não consegui ler as novidades agora. Tente de novo em instantes."
APLICACOES = ("Visor", "Maria", "Todas as aplicações")
ABA, MES, APP, BUSCA, LISTA, AVISO = "fila-aba", "fila-mes", "fila-aplicacao", "fila-busca", "fila-lista", "fila-aviso"
ABAS, ACAO = "fila-abas", "fila-acao"
CONTADOR = "menu-revisar-n"


def _quando(lin: Linha) -> str:
    return str(lin.quando.astimezone(FUSO).strftime("%d/%m %H:%M"))


def _selos_de_verificacao(lin: Linha) -> html.Div:
    return html.Div(
        [
            html.Span(
                "✓" if ok else "○",
                className="fil-ver" + (" ok" if ok else ""),
                title=f"{nome}: {'sim' if ok else 'ainda não'}",
                **aria(label=f"{nome}: {'sim' if ok else 'ainda não'}"),
            )
            for nome, ok in zip(VERIFICACOES, lin.verificacoes, strict=True)
        ],
        className="fil-verificacoes",
    )


def _acao(acao: str, chave: str, rotulo: str, desligada: bool = False, perigo: bool = False) -> html.Button:
    return html.Button(
        rotulo,
        id={"tipo": ACAO, "acao": acao, "chave": chave},
        n_clicks=0,
        type="button",
        className="nvt-acao" + (" fil-perigo" if perigo else ""),
        disabled=desligada,
    )


def _menu_da_linha(lin: Linha) -> html.Details:
    itens: list[Any] = [dcc.Link([icone("ler"), "Abrir revisão"], href=f"/notificacoes/{lin.chave}/revisao", className="nvt-acao")]
    if lin.status in ("rascunho", "revisado"):
        itens.append(_acao("publicar", lin.chave, "Publicar (só se revisado)" if lin.status != "revisado" else "Publicar", desligada=lin.status != "revisado"))
        itens.append(_acao("rejeitar", lin.chave, "Rejeitar", perigo=True))
    if lin.status == "rejeitado":
        itens.append(_acao("reabrir", lin.chave, "Voltar a rascunho"))
    if lin.pr_url:
        itens.append(html.A("Abrir o PR ↗", href=lin.pr_url, target="_blank", rel="noopener noreferrer", className="nvt-acao"))
    return html.Details(
        [html.Summary("⋯", className="nvt-acoes-botao", title="Ações", **aria(label=f"Ações: {lin.titulo}")), html.Div(itens, className="nvt-acoes-painel")],
        className="nvt-acoes",
    )


def _origem(lin: Linha) -> Any:
    """ "IA · PR #N" (com o link do PR) ou "Manual"."""
    if lin.origem == "manual":
        return html.Span("Manual", className="fil-origem")
    if lin.pr_numero and lin.pr_url:
        return html.Span(
            ["IA · ", html.A(f"PR #{lin.pr_numero}", href=lin.pr_url, target="_blank", rel="noopener noreferrer", className="fil-pr")], className="fil-origem"
        )
    return html.Span("IA", className="fil-origem")


def _linha(lin: Linha) -> html.Tr:
    return html.Tr(
        [
            html.Td([dcc.Link(lin.titulo, href=f"/notificacoes/{lin.chave}/revisao", className="nvt-titulo"), html.Div(lin.chave, className="fil-chave")]),
            html.Td(_origem(lin)),
            html.Td(html.Span(TIPOS.get(lin.tipo, lin.tipo), className="nov-badge-tipo")),
            html.Td(html.Span(lin.aplicacao, className="nov-badge-app")),
            html.Td(_quando(lin)),
            html.Td(_selos_de_verificacao(lin)),
            html.Td(
                html.Div(
                    [dcc.Link("Abrir revisão", href=f"/notificacoes/{lin.chave}/revisao", className="fil-abrir"), _menu_da_linha(lin)],
                    className="fil-acoes",
                )
            ),
        ],
        className="nvt-linha",
    )


def montar_lista(linhas: list[Linha], aba: str) -> Any:
    if not linhas:
        return html.P(f"Nenhuma novidade em {NOMES_DAS_ABAS[aba].lower()} com esses filtros.", className="texto-vazio fil-vazio")
    titulos = ("NOVIDADE", "ORIGEM", "TIPO", "APLICAÇÃO", "PUBLICADA EM" if aba == "publicado" else "GERADA EM", "VERIFICAÇÕES", "AÇÕES")
    return html.Table(
        [html.Thead(html.Tr([html.Th(t, scope="col") for t in titulos])), html.Tbody([_linha(lin) for lin in linhas])],
        className="nvt-tabela fil-tabela",
    )


def _abas(aba: str, contagens: dict[str, int]) -> list[Any]:
    return [
        html.Button(
            [NOMES_DAS_ABAS[s], html.Span(str(contagens.get(s, 0)), className="fil-aba-n")],
            id={"tipo": ABA, "aba": s},
            n_clicks=0,
            type="button",
            className="fil-aba" + (" ativa" if s == aba else ""),
            **aria(pressed="true" if s == aba else "false"),
        )
        for s in revisao.STATUS
    ]


def _opcoes_do_mes() -> list[dict[str, str]]:
    hoje = datetime.now(FUSO)
    meses = [(hoje.year, hoje.month)]
    for _ in range(5):
        a, m = meses[-1]
        meses.append((a - 1, 12) if m == 1 else (a, m - 1))
    return [{"label": "Todos os meses", "value": ""}] + [{"label": f"{MESES[m - 1].capitalize()} de {a}", "value": f"{a}-{m:02d}"} for a, m in meses]


def so_administracao(ve: QuemVe) -> html.Section:
    return html.Section(
        [
            html.H2(NOME),
            html.P("Esta página aparece só para a administração: ela publica o que a equipe vai ler em Novidades do Visor.", className="cnv-vazio"),
        ],
        className="cnv-quadro",
        **aria(label=NOME),
    )


def layout() -> html.Div:
    ve = quem_ve()
    cabecalho = cabecalho_da_tela(
        NOME,
        DESCRICAO,
        trilha="VISOR · NOVIDADES DO VISOR · REVISÃO",
        tela=NOME,
        voltar=("Novidades do Visor", "/notificacoes"),
        selo=selo(ve) if ve.administracao else None,
        acoes=[dcc.Link("+ Nova novidade", href=NOVA, className="alr-tg-entrar nov-nova")] if ve.administracao else None,
        filtros=[
            ("MÊS", dcc.Dropdown(id=MES, options=_opcoes_do_mes(), value="", clearable=False, searchable=False, className="fil-filtro")),
            (
                "APLICAÇÃO",
                dcc.Dropdown(
                    id=APP,
                    options=[{"label": "Todas", "value": ""}] + [{"label": a, "value": a} for a in APLICACOES],
                    value="",
                    clearable=False,
                    searchable=False,
                    className="fil-filtro",
                ),
            ),
        ]
        if ve.administracao
        else None,
    )
    if not ve.administracao:
        return html.Div([cabecalho, so_administracao(ve)], className="tela tela-larga nov-tela")
    return html.Div(
        [
            cabecalho,
            dcc.Store(id="fila-aba-escolhida", data="rascunho"),
            html.Div(
                [
                    html.Div(id=ABAS, className="fil-abas", role="group", **aria(label="Estado das novidades")),
                    dcc.Input(
                        id=BUSCA, type="search", placeholder="Buscar por título, PR ou palavra", debounce=True, className="fil-busca", autoComplete="off"
                    ),
                ],
                className="fil-barra",
            ),
            html.P("", id=AVISO, className="fil-aviso", role="status"),
            html.Section(id=LISTA, className="nvt-tabela-quadro fil-quadro", **aria(label="Lista de novidades")),
            html.Ul([html.Li([html.Span("✓", className="fil-ver ok"), nome]) for nome in VERIFICACOES], className="fil-legenda"),
        ],
        className="tela tela-larga nov-tela",
    )


@callback(
    Output(ABAS, "children"),
    Output(LISTA, "children"),
    Output(AVISO, "children"),
    Output("fila-aba-escolhida", "data"),
    Output("notificacoes-versao", "data", allow_duplicate=True),  # publicar, rejeitar ou reabrir: o sino lê de novo
    Input({"tipo": ABA, "aba": ALL}, "n_clicks"),
    Input({"tipo": ACAO, "acao": ALL, "chave": ALL}, "n_clicks"),
    Input(MES, "value"),
    Input(APP, "value"),
    Input(BUSCA, "value"),
    State("fila-aba-escolhida", "data"),
    prevent_initial_call="initial_duplicate",
)
def desenhar(_abas_cliques: Any, _acoes_cliques: Any, mes: Any, app: Any, busca: Any, aba_anterior: Any) -> tuple[Any, Any, str, str, Any]:
    aba = aba_anterior if aba_anterior in revisao.STATUS else "rascunho"
    aviso = ""
    agiu = False
    gatilho = dash.ctx.triggered_id
    ve = quem_ve()
    if not ve.administracao:
        return [], [], "", aba, dash.no_update
    try:
        if isinstance(gatilho, dict) and gatilho.get("tipo") == ABA and dash.ctx.triggered[0]["value"]:
            aba = str(gatilho["aba"])
        elif isinstance(gatilho, dict) and gatilho.get("tipo") == ACAO and dash.ctx.triggered[0]["value"]:
            aviso = _agir(str(gatilho["acao"]), str(gatilho["chave"]), ve)
            agiu = True
        linhas = revisao.fila(aba, str(mes or ""), str(app or ""), str(busca or "").strip())
        return _abas(aba, revisao.contagens()), montar_lista(linhas, aba), aviso, aba, time.time() if agiu else dash.no_update
    except BancoIndisponivel:
        return [], html.P(AVISO_SEM_BANCO, className="texto-vazio", role="alert"), "", aba, dash.no_update


def _agir(acao: str, chave: str, ve: QuemVe) -> str:
    por = revisao.quem_agiu(notificacoes.quem())
    funcoes = {"publicar": revisao.publicar, "rejeitar": revisao.rejeitar, "reabrir": revisao.reabrir}
    if acao not in funcoes:
        return ""
    try:
        funcoes[acao](chave, por)
    except revisao.Recusado as erro:
        return f"Não deu: {erro}"
    registrar("novidade_" + acao, chave, ve)
    return {"publicar": "Publicada.", "rejeitar": "Rejeitada.", "reabrir": "Voltou a rascunho."}[acao]


@callback(Output(CONTADOR, "children"), Input("relogio", "n_intervals"), Input("url", "pathname"))
def contar_no_menu(_n: Any, _caminho: Any) -> str:
    """O contador no menu lateral: rascunhos a revisar e revisadas a publicar (só a administração vê; vazio quando não há nenhum)."""
    if not quem_ve().administracao:
        return ""
    try:
        n = revisao.pendentes()
    except BancoIndisponivel:
        return ""
    return str(n) if n else ""
