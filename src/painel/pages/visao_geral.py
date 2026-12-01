"""Tela Visão geral: todas as aplicações da DGD na Gestão (canvas, GestaoGeral).

O que está funcionando, o que pede atenção e quanto a conta gasta, uma aplicação por
cartão. A Maria tem os números de negócio (conversas, quanto ela conclui sozinha, quanto
vai para o atendimento humano), no período escolhido. As outras aparecem pelo que as
métricas da conta mostram nos últimos 7 dias (dados.aplicacoes_da_dgd): chamadas e erros
das funções e se o banco está no ar. O gasto da conta espera a leitura de custo.

O estado de cada cartão sai de regra sobre o dado, e não de texto fixo:
- Maria: atenção se a credencial do Verde vence em até 14 dias, se menos de 90% das
  consultas ao Verde de hoje foram aceitas ou se a API não tem container saudável;
- Email NUDECON e CoiLab: atenção com qualquer erro nos 7 dias;
- Painéis: só em parte, porque só o banco aparece;
- Autoriza Maria: sem leitura, porque nada dela aparece nas métricas.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import date, datetime, time
from typing import Any

import dash
import plotly.graph_objects as go
from dash import Input, Output, callback, dcc, html

from painel import aplicacoes, periodo
from painel.aplicacoes import ESTADOS, ICONES, NOMES, ORDEM, TIPOS, Cartao, Leituras, codigo, ler
from painel.componentes import filtro_de_dia, graficos
from painel.componentes.blocos import Valor, aria, icone, indicador, lista_de_fontes, texto_de_falha
from painel.componentes.cabecalho import cabecalho, filtro_de_periodo, registrar_calendario
from painel.componentes.formato import numero
from painel.dados.fontes import DIAS_DAS_APLICACOES, DIAS_DO_REGISTRO
from painel.dados.modelo import (
    FUSO,
    ContagemPorDia,
    Estado,
)

dash.register_page(__name__, path="/visao-geral", name="Visão geral", order=0, title="Visão geral · Visor")

ID_DO_PERIODO = "geral-periodo"
registrar_calendario(ID_DO_PERIODO)
TELA = "geral"
FILTRADO = "Os números da Maria passam a ser só daquele dia."
DE_AGORA = "As outras aplicações seguem com os últimos 7 dias, e a API, o banco e o Verde, com agora."
filtro_de_dia.registrar(TELA, FILTRADO, DE_AGORA)
# A tela de cada aplicação (etapa 3, /gestao/<chave>); tela que ainda não existe deixa o botão "em breve".
TELA_DA_APLICACAO = {chave: f"/gestao/{chave}" for chave in ORDEM}
# A varredura de 27/11 (só leitura): funções da conta sem nenhuma execução em 7 dias, que não
# são de nenhuma das cinco aplicações. Função parada não manda métrica, então o Visor não as
# acha sozinho; a lista fica com a data até a permissão de listar funções.
PARADOS = (
    ("api-consulta-processo", "função · 0 execuções"),
    ("tesseract-ocr-pipeline-dev", "2 funções de teste · 0 execuções"),
    ("action_group_quick_start", "5 funções de exemplo do Bedrock · 0 execuções"),
)


# ── As regras de cada aplicação ──────────────────────────────────────────────


def _figura(dias: list[ContagemPorDia], tema: str | None, escolhido: date | None) -> go.Figure:
    c = graficos.cores(tema)
    meio_dia = [datetime.combine(d.dia, time(12), tzinfo=FUSO) for d in dias]
    figura = go.Figure()
    figura.add_bar(x=meio_dia, y=[d.comecaram for d in dias], marker_color=c["bom"], hovertemplate="%{x|%d/%m}: %{y} conversas<extra></extra>")
    figura.update_layout(
        **graficos.layout_base(tema),
        barcornerradius=2,
        height=110,
        xaxis={"showgrid": False, "fixedrange": True, "tickformat": "%d/%m"},
        yaxis={"visible": False, "fixedrange": True},
    )
    return filtro_de_dia.destacar(figura, escolhido, tema)


def _grafico_da_maria(dados: Leituras, tema: str | None) -> Any:
    """As conversas por dia do período; o clique num dia faz os números da Maria serem dele."""
    if dados.por_dia.estado is Estado.INDISPONIVEL:
        return texto_de_falha(dados.por_dia)
    periodo_dias = set(dados.periodo.dias)
    dias = [d for d in dados.por_dia.valor or [] if d.dia in periodo_dias]
    if not any(d.comecaram for d in dias):
        return html.P("Nenhuma conversa no período.", className="texto-vazio")
    return html.Div(
        [
            filtro_de_dia.grafico(TELA, "dias", _figura(dias, tema, dados.dia)),
            html.P("conversas por dia, produção · clique num dia para ver os números dele", className="todas-grafico-legenda"),
        ]
    )


def cartoes(dados: Leituras, tema: str | None = None) -> list[Cartao]:
    """As regras de cada aplicação ficam em painel/aplicacoes.py; aqui, só o gráfico da Maria."""
    return aplicacoes.cartoes(dados, _grafico_da_maria(dados, tema))


# ── A tela ───────────────────────────────────────────────────────────────────


def _existe(caminho: str) -> bool:
    """A tela existe: pelo caminho, ou pelo modelo do caminho ("/gestao/<app>")."""
    base = caminho.split("?")[0]
    modelos = (re.sub(r"<[^>]+>", "[^/]+", p["path_template"]) for p in dash.page_registry.values() if p.get("path_template"))
    return any(p["relative_path"] == base for p in dash.page_registry.values()) or any(re.fullmatch(m, base) for m in modelos)


def _ir(chave: str, conteudo: list[Any], classe: str, dica: str = "") -> Any:
    caminho = TELA_DA_APLICACAO[chave]
    if _existe(caminho):
        return dcc.Link(conteudo, href=caminho, className=classe, title=dica or None)
    return html.Span([*conteudo, html.Small("em breve")], className=f"{classe} desativado", title="Tela em breve")


def _botoes(lista: Sequence[Cartao]) -> html.Nav:
    return html.Nav(
        [
            html.Span([icone("grade"), "Todas"], className="geral-botao atual", **aria(current="page")),
            *(
                _ir(c.chave, [icone(ICONES[c.chave]), NOMES[c.chave], html.Span(className=f"geral-ponto geral-{c.estado}")], "geral-botao", ESTADOS[c.estado])
                for c in lista
            ),
        ],
        className="geral-botoes",
        **aria(label="Aplicações"),
    )


def _resumo(dados: Leituras, lista: Sequence[Cartao]) -> html.Div:
    leituras = [leitura for c in lista for leitura in c.leituras]

    def conta(*estados: str) -> int:
        return sum(1 for c in lista if c.estado in estados)

    def nomes(*estados: str) -> str:
        return ", ".join(NOMES[c.chave] for c in lista if c.estado in estados) or "nenhuma"

    # O cartão dourado do canvas. Sem o Cost Explorer (decisão de 30/11), o gasto da conta
    # inteira não é lido: o cartão diz isso e leva ao custo que o Visor mede, o da IA.
    custo = html.Section(
        [
            html.P("Gasto da conta", className="indicador-rotulo"),
            html.P("sem leitura", className="indicador-valor tom-neutro geral-gasto-valor"),
            html.P(["A fatura da AWS não é lida. ", dcc.Link("O custo da IA está em Custos", href="/custos")], className="indicador-legenda"),
            html.P("fatura da AWS, ainda sem leitura", className="fonte-curta"),
        ],
        className="indicador reservado geral-gasto",
    )
    return html.Div(
        [
            indicador(
                "Aplicações no Visor",
                "grade",
                leituras,
                lambda: Valor(numero(len(lista)), legenda="1 com dados de negócio (Maria)"),
                "Nenhuma leitura.",
                dados.agora,
            ),
            indicador("Funcionando", "certo", leituras, lambda: Valor(numero(conta("ok")), "bom", legenda=nomes("ok")), "Nenhuma leitura.", dados.agora),
            indicador(
                "Pedem atenção",
                "alerta",
                leituras,
                lambda: Valor(numero(conta("atencao")), "atencao" if conta("atencao") else "bom", legenda=nomes("atencao")),
                "Nenhuma leitura.",
                dados.agora,
            ),
            indicador(
                "Sem leitura completa",
                "busca",
                leituras,
                lambda: Valor(numero(conta("parcial", "sem")), legenda=nomes("parcial", "sem")),
                "Nenhuma leitura.",
                dados.agora,
            ),
            custo,
        ],
        className="grade-indicadores geral-resumo",
    )


def _cartao(dados: Leituras, c: Cartao) -> html.Article:
    return html.Article(
        [
            html.Div(
                [
                    html.Span(icone(ICONES[c.chave]), className="geral-icone"),
                    html.Div([html.Strong(NOMES[c.chave]), html.Span(TIPOS[c.chave], className="geral-tipos")]),
                    html.Span([html.Span(className=f"geral-ponto geral-{c.estado}"), ESTADOS[c.estado]], className=f"geral-estado geral-{c.estado}"),
                ],
                className="geral-cartao-topo",
            ),
            html.Div(
                [
                    html.Div(
                        [
                            html.Span(valor, className=f"geral-numero tom-{tom}" + (" geral-numero-sem" if valor == "sem leitura" else "")),
                            html.Span(rotulo, className="geral-numero-rotulo"),
                        ]
                    )
                    for valor, rotulo, tom in c.numeros
                ],
                className="geral-numeros" + (" geral-numeros-maria" if c.chave == "maria" else ""),
            ),
            # Como no canvas (01/12): os números, uma frase e o botão; as checagens de cada recurso
            # ficam na tela da aplicação. Fica só o gráfico de dias da Maria: é o que filtra a tela por dia.
            c.extra,
            html.P(codigo(c.frase), className="geral-frase"),
            _ir(c.chave, [f"Abrir {NOMES[c.chave]}", icone("encaminhar")], "geral-abrir"),
        ],
        className=f"geral-cartao geral-borda-{c.estado}",
        **aria(label=NOMES[c.chave]),
    )


def corpo(dados: Leituras, tema: str | None = None) -> list[Any]:
    lista = cartoes(dados, tema)
    aviso: list[Any] = []
    if (dados.agora.date() - dados.periodo.primeiro_dia).days >= DIAS_DO_REGISTRO:
        aviso = [html.P(f"Os números da Maria cobrem só os últimos {DIAS_DO_REGISTRO} dias: é o que o registro guarda.", className="texto-aviso")]
    return [
        _botoes(lista),
        _resumo(dados, lista),
        *aviso,
        html.Section(
            [
                html.Header(
                    [
                        html.H2("Aplicações"),
                        html.P("cada cartão abre a tela da aplicação", className="geral-secao-dica"),
                        html.Span(f"as outras: últimos {DIAS_DAS_APLICACOES} dias", className="geral-secao-etiqueta"),
                    ],
                    className="geral-secao-topo",
                ),
                html.Div([_cartao(dados, c) for c in lista], className="geral-cartoes"),
            ],
            className="geral-secao",
        ),
        html.Section(
            [
                html.Header(
                    [
                        html.H2(f"Na conta, sem uso nos últimos {DIAS_DAS_APLICACOES} dias"),
                        html.P("não pertencem a nenhuma das 5 aplicações · candidatos a revisão", className="quadro-lateral"),
                    ],
                    className="quadro-topo",
                ),
                html.Div([html.Span([html.Code(nome), html.Span(detalhe)], className="geral-parado") for nome, detalhe in PARADOS], className="geral-parados"),
                html.P(
                    "Varredura só de leitura em 27/11. Função parada não manda métrica, por isso esta lista não se atualiza sozinha.",
                    className="nota-do-cadastro",
                ),
            ],
            className="todas-outras",
        ),
        lista_de_fontes(dados.todas(), dados.agora),
    ]


def layout(dia: str | None = None, **_: str) -> html.Div:
    agora = datetime.now(FUSO)
    escolhido = filtro_de_dia.dia_de(filtro_de_dia.ler(dia, agora))
    dados = ler(None, None, None, escolhido)
    return html.Div(
        [
            html.P("GESTÃO · TODAS AS APLICAÇÕES", className="tela-sobretitulo"),
            cabecalho(
                "Visão geral",
                "Todas as aplicações da DGD num só lugar: o que está funcionando, o que pede atenção e quanto a conta gasta. Abra cada aplicação para ver o detalhe.",
                filtro=filtro_de_periodo(ID_DO_PERIODO, dados.agora, periodo.Escolha.TRINTA_DIAS),
            ),
            filtro_de_dia.armazem(TELA, escolhido),
            filtro_de_dia.faixa(TELA, escolhido),
            html.Div(corpo(dados), id="geral-corpo", className="tela-corpo"),
        ],
        className="tela tela-larga",
    )


@callback(
    Output(f"{ID_DO_PERIODO}-texto", "children"),
    Output(f"{ID_DO_PERIODO}-caixa-da-data", "hidden"),
    Output(f"{ID_DO_PERIODO}-caixa-do-mes", "hidden"),
    Output("geral-corpo", "children"),
    Input("relogio", "n_intervals"),
    Input(ID_DO_PERIODO, "value"),
    Input(f"{ID_DO_PERIODO}-data", "value"),
    Input(f"{ID_DO_PERIODO}-mes", "value"),
    Input("tema", "data"),
    filtro_de_dia.entrada(TELA),
)
def atualizar(_: int | None, escolha: str | None, data: str | None, mes: str | None, tema: str | None, guardado: Any) -> tuple[Any, ...]:
    dados = ler(escolha, data, mes, filtro_de_dia.dia_de(filtro_de_dia.filtro(guardado).quando))
    return periodo.descrever(dados.periodo), escolha != "data", escolha != "mes", corpo(dados, tema)
