"""O cabeçalho de cada tela, como no rascunho: o nome da tela em destaque, a
pergunta que ela responde logo abaixo, e à direita o tema e as ações da tela."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime
from typing import Any, cast

from dash import Input, Output, clientside_callback, dcc, html

from painel.componentes.blocos import aria, icone
from painel.dados.modelo import FUSO, NOME_DO_AMBIENTE, Ambiente
from painel.periodo import ESCOLHAS_DO_FILTRO, ROTULOS, Escolha, opcoes_de_data

TEMAS = (("claro", "Claro", "sol"), ("escuro", "Escuro", "lua"), ("noturno", "Noturno", "noturno"))


def seletor_de_tema() -> html.Div:
    """Os três temas do rascunho. A troca roda no navegador (painel.js)."""
    return html.Div(
        [
            html.Button(
                [icone(nome_do_icone), rotulo],
                id=f"tema-{valor}",
                className="tema-opcao",
                n_clicks=0,
                **aria(pressed="false"),
            )
            for valor, rotulo, nome_do_icone in TEMAS
        ],
        className="seletor-de-tema",
        role="group",
        **aria(label="Tema"),
    )


def filtro_de_ambiente(id_: str, valor: Ambiente = Ambiente.PRODUCAO) -> dcc.RadioItems:
    """Ambiente é filtro, nunca duas séries no mesmo gráfico."""
    return dcc.RadioItems(
        id=id_,
        # O tipo do Dash não aceita lista de dicionários, que ele aceita na prática.
        options=cast(Any, [{"label": NOME_DO_AMBIENTE[a], "value": a.value} for a in Ambiente]),
        value=valor.value,
        inline=True,
        className="filtro-ambiente",
        inputClassName="filtro-ambiente-entrada",
        labelClassName="filtro-ambiente-opcao",
    )


def acao_em_breve(texto: str, nome_do_icone: str, motivo: str = "Tela em breve") -> html.Span:
    """Botão desligado: aparece, mas não leva a lugar nenhum. `motivo` vai na dica."""
    return html.Span(
        [icone(nome_do_icone), texto],
        className="botao botao-desativado",
        title=motivo,
        **aria(disabled="true"),
    )


# Os textos da lista do Dash 4 (a busca e o vazio), que viriam em inglês.
TEXTOS_DA_LISTA = {"search": "Procurar um dia", "clear_search": "Limpar a busca", "no_options_found": "Nenhum dia com esse texto", "clear_selection": "Limpar"}


def grade_de_meses(id_: str, opcoes: list[dict[str, str]], valor: str) -> dcc.RadioItems:
    """Os meses lado a lado, do mais antigo ao mais novo ("set 2026"), num clique só,
    no lugar da lista que abre (layout novo, 27/11). O valor é o mesmo: "2026-09"."""
    curtas = [{"label": f"{o['label'][:3]} {o['value'][:4]}", "value": o["value"]} for o in reversed(opcoes)]
    return dcc.RadioItems(
        id=id_,
        options=cast(Any, curtas),
        value=valor,
        className="grade-de-meses",
        inputClassName="filtro-ambiente-entrada",
        labelClassName="grade-de-meses-opcao",
    )


CURTOS = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")


def meses_do_ano(ano: int, agora: datetime) -> list[dict[str, Any]]:
    """Os 12 meses de um ano para a grade do calendário: os que ainda não chegaram e os que
    passam de um ano para trás (o alcance do período) ficam desligados."""
    hoje = agora.astimezone(FUSO).date()
    limite = hoje.replace(year=hoje.year - 1, day=1)
    return [
        {"label": nome, "value": f"{ano}-{m:02d}", "disabled": not (limite <= datetime(ano, m, 1).date() <= hoje)} for m, nome in enumerate(CURTOS, start=1)
    ]


def _calendario(id_: str, agora: datetime, mes: date | None = None) -> html.Details:
    """O botão "Mês inteiro" do canvas (01/12): abre um quadro com o ano, os 12 meses e "Este
    mês". É um <details>: abre e fecha no navegador, sem ida ao servidor. Escolher um mês
    põe o período em Mês (registrar_calendario). `mes` é o mês que já vem escolhido."""
    hoje = agora.astimezone(FUSO).date()
    mes = mes or hoje
    return html.Details(
        [
            html.Summary(
                [icone("calendario"), html.Span("Mês inteiro", id=f"{id_}-mes-rotulo"), icone("abaixo")],
                className="periodo-mes-botao",
            ),
            html.Div(
                [
                    html.Div(
                        [
                            html.Strong("Escolha o mês"),
                            html.Button(icone("fechar"), type="button", className="periodo-mes-fechar", **aria(label="Fechar")),
                        ],
                        className="periodo-mes-topo",
                    ),
                    dcc.RadioItems(
                        id=f"{id_}-ano",
                        options=cast(Any, [{"label": str(a), "value": a} for a in (hoje.year - 1, hoje.year)]),
                        value=mes.year,
                        inline=True,
                        className="periodo-anos",
                        inputClassName="filtro-ambiente-entrada",
                        labelClassName="periodo-ano",
                    ),
                    dcc.RadioItems(
                        id=f"{id_}-mes",
                        options=cast(Any, meses_do_ano(mes.year, agora)),
                        value=f"{mes:%Y-%m}",
                        className="grade-de-meses periodo-meses",
                        inputClassName="filtro-ambiente-entrada",
                        labelClassName="grade-de-meses-opcao",
                    ),
                    html.Button("Este mês", id=f"{id_}-este-mes", type="button", n_clicks=0, className="periodo-este-mes"),
                ],
                className="periodo-mes-painel",
                role="dialog",
                **aria(label="Escolher mês e ano"),
            ),
        ],
        id=f"{id_}-calendario",
        className="periodo-calendario",
    )


# O código do calendário no navegador (registrar_calendario). Os meses em português, a data de
# hoje no fuso de Brasília.
_HOJE_EM_SP = """
  var p = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Sao_Paulo" }).format(new Date()).split("-");
  var y = parseInt(p[0], 10), m = parseInt(p[1], 10);
"""
MESES_DO_ANO_JS = (
    """
function (ano) {"""
    + _HOJE_EM_SP
    + """
  var curtos = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
  return curtos.map(function (nome, i) {
    var mes = i + 1, n = ano * 12 + mes, agora = y * 12 + m;
    return { label: nome, value: ano + "-" + (mes < 10 ? "0" : "") + mes, disabled: n > agora || n < agora - 12 };
  });
}
"""
)
ESTE_MES_JS = (
    """
function (n) {
  if (!n) return window.dash_clientside.no_update;"""
    + _HOJE_EM_SP
    + """
  return [y + "-" + (m < 10 ? "0" : "") + m, y];
}
"""
)
POR_EM_MES_JS = """
function () {
  if (!window.dash_clientside.callback_context.triggered_id) return window.dash_clientside.no_update;
  return "mes";
}
"""
ROTULO_DO_MES_JS = """
function (escolha, mes) {
  var nomes = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
  document.querySelectorAll("details.periodo-calendario[open]").forEach(function (d) { d.removeAttribute("open"); });
  var ativo = escolha === "mes" && mes;
  return [ativo ? nomes[parseInt(mes.slice(5), 10) - 1] + " de " + mes.slice(0, 4) : "Mês inteiro", ativo ? "periodo-calendario ativo" : "periodo-calendario"];
}
"""


def registrar_calendario(id_: str) -> None:
    """Liga o calendário do filtro `id_` (chamar uma vez, no módulo da tela): o ano troca os
    meses da grade, "Este mês" escolhe o mês corrente, escolher um mês põe o período em Mês, e o
    botão passa a dizer o mês escolhido ("novembro de 2026")."""
    clientside_callback(MESES_DO_ANO_JS, Output(f"{id_}-mes", "options"), Input(f"{id_}-ano", "value"), prevent_initial_call=True)
    clientside_callback(
        ESTE_MES_JS, Output(f"{id_}-mes", "value"), Output(f"{id_}-ano", "value"), Input(f"{id_}-este-mes", "n_clicks"), prevent_initial_call=True
    )
    clientside_callback(POR_EM_MES_JS, Output(id_, "value"), Input(f"{id_}-mes", "value"), Input(f"{id_}-este-mes", "n_clicks"), prevent_initial_call=True)
    clientside_callback(
        ROTULO_DO_MES_JS,
        Output(f"{id_}-mes-rotulo", "children"),
        Output(f"{id_}-calendario", "className"),
        Input(id_, "value"),
        Input(f"{id_}-mes", "value"),
    )


def filtro_de_periodo(
    id_: str, agora: datetime, inicial: Escolha | str = Escolha.HOJE, com_data: bool = False, opcoes: Sequence[tuple[str, str]] | None = None
) -> html.Div:
    """Hoje, 7, 15 e 30 dias e o mês inteiro, como no canvas, com o período coberto escrito embaixo.

    O mês se escolhe no calendário (`_calendario`); a tela chama `registrar_calendario(id_)`.
    `com_data` acrescenta "Data específica", uma lista de dias (o calendário do Dash escreve os
    meses em inglês). Os ids derivados: `{id_}-data` (a lista de dias), `{id_}-mes` (o mês),
    `{id_}-caixa-da-data` e `{id_}-caixa-do-mes` (que as telas escondem e mostram) e
    `{id_}-texto` (o período, refeito a cada minuto). `opcoes` troca os períodos de dias por
    outros, como (valor, rótulo): a tela Sistema usa 1 h, 24 h, 7 e 14 dias (Filtros com
    periodo="horas", 03/12)."""
    escolhas = [e for e in ESCOLHAS_DO_FILTRO if e is not Escolha.MES and (com_data or e is not Escolha.DATA)]
    lista = list(opcoes) if opcoes is not None else [(e.value, ROTULOS[e]) for e in escolhas]
    return html.Div(
        [
            html.Div(
                [
                    dcc.RadioItems(
                        id=id_,
                        options=cast(Any, [{"label": rotulo, "value": valor} for valor, rotulo in lista]),
                        value=str(inicial),
                        inline=True,
                        className="filtro-ambiente periodo-opcoes",
                        inputClassName="filtro-ambiente-entrada",
                        labelClassName="filtro-ambiente-opcao",
                    ),
                    _calendario(id_, agora),
                ],
                className="periodo-caixa",
            ),
            html.Div(
                dcc.Dropdown(
                    id=f"{id_}-data",
                    options=cast(Any, opcoes_de_data(agora)),
                    value=agora.astimezone(FUSO).date().isoformat(),
                    clearable=False,
                    searchable=True,
                    placeholder="Escolha o dia",
                    labels=cast(Any, TEXTOS_DA_LISTA),
                    className="filtro-data",
                ),
                id=f"{id_}-caixa-da-data",
                className="filtro-data-caixa",
                hidden=True,
            ),
            # O mês agora fica no calendário; a caixa antiga só existe porque as telas a escondem e mostram.
            html.Div(id=f"{id_}-caixa-do-mes", hidden=True),
            html.P(id=f"{id_}-texto", className="periodo-texto", **aria(live="polite")),
        ],
        className="filtro-periodo",
        role="group",
        **aria(label="Período"),
    )


def filtro_de_mes(id_: str, agora: datetime, mes: date) -> html.Div:
    """O filtro "MÊS" do canvas (Filtros com periodo="mes", tela Custos, 01/12): só o botão do
    calendário, que já diz o mês escolhido ("novembro de 2026"). O valor vem em `{id_}-mes`
    ("2026-11"); `id_` é um período escondido, sempre em Mês, para o calendário funcionar como
    nas outras telas (a tela chama `registrar_calendario(id_)`)."""
    return html.Div(
        [
            dcc.RadioItems(id=id_, options=cast(Any, [{"label": "Mês", "value": Escolha.MES.value}]), value=Escolha.MES.value, style={"display": "none"}),
            html.Div(_calendario(id_, agora, mes), className="periodo-caixa"),
        ],
        className="filtro-periodo filtro-so-mes",
        role="group",
        **aria(label="Mês"),
    )


def cabecalho(nome: Any, pergunta: Any, acoes: list[Any] | None = None, filtro: Any = None) -> html.Header:
    """Como no canvas (01/12): o nome à esquerda e o `filtro` (o período) no canto direito, com o
    rótulo "PERÍODO" em cima; a `pergunta` vem embaixo, na largura toda. Em tela estreita o
    filtro desce para baixo do nome. `pergunta` pode ser um componente com id, para um callback trocá-la."""
    return html.Header(
        [
            html.H1(nome, className="tela-nome"),
            html.Div([html.P("PERÍODO", className="tela-filtro-rotulo"), filtro], className="tela-filtro") if filtro is not None else None,
            html.P(pergunta, className="tela-pergunta"),
            html.Div(acoes or [], className="tela-acoes") if acoes else None,
        ],
        className="tela-cabecalho" + (" com-filtro" if filtro is not None else ""),
    )
