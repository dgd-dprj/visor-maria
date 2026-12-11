"""Tela Visão geral: todas as aplicações da DGD na Gestão (canvas, GestaoGeral).

O que está funcionando, o que pede atenção e quanto a conta gasta, uma aplicação por
cartão. A Maria tem os números de negócio (conversas, quanto ela conclui sozinha, quanto
vai para o atendimento humano), no período escolhido. As outras aparecem pelo que as
métricas da conta mostram nos últimos 7 dias (dados.aplicacoes_da_dgd): chamadas e erros
das funções e se o banco está no ar. O gasto da conta vem do Cost Explorer.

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
from datetime import datetime
from typing import Any

import dash
from dash import Input, Output, callback, dcc, html

from painel import aplicacoes, periodo
from painel.aplicacoes import ESTADOS, ICONES, NOMES, ORDEM, TIPOS, Cartao, Leituras, codigo, ler
from painel.componentes import filtro_de_dia, intervalo
from painel.componentes.blocos import Valor, aria, icone, indicador, lista_de_fontes
from painel.componentes.cabecalho import cabecalho
from painel.componentes.formato import MESES, numero
from painel.dados.fontes import DIAS_DAS_APLICACOES, DIAS_DO_REGISTRO
from painel.dados.modelo import (
    FUSO,
)

dash.register_page(__name__, path="/visao-geral", name="Visão geral", order=0, title="Visão geral · Visor")

ID_DO_PERIODO = "geral-periodo"
TELA = "geral"
PADRAO = periodo.Escolha.TRINTA_DIAS
# O filtro novo (etapa 1 dos filtros, 11/12): calendário de dois meses, filtros ligados e link.
intervalo.registrar(ID_DO_PERIODO, TELA, PADRAO)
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


def cartoes(dados: Leituras, _tema: str | None = None) -> list[Cartao]:
    """As regras de cada aplicação ficam em painel/aplicacoes.py. Sem gráfico, como no canvas (01/12)."""
    return aplicacoes.cartoes(dados, None)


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

    # O cartão dourado do canvas: o gasto da conta inteira, pelo Cost Explorer (01/12).
    gasto = dados.gasto

    def valor_do_gasto() -> Valor:
        g = gasto.valor if gasto is not None else None
        assert g is not None
        quando = f"{MESES[g.mes.month - 1]} inteiro" if g.inteiro else f"{MESES[g.mes.month - 1]} até {g.ate:%d/%m}"
        return Valor("$" + f"{g.valor:,.2f}".replace(",", " ").replace(".", ",").replace(" ", "."), legenda=f"{quando} · todas juntas")

    custo = indicador("Gasto da conta", "carteira", [gasto], valor_do_gasto, "Nenhum gasto lido no mês.", dados.agora) if gasto is not None else None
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
            indicador(
                "Funcionando",
                "certo",
                leituras,
                lambda: Valor(numero(conta("ok")), "bom", legenda=f"sem erro nos últimos {DIAS_DAS_APLICACOES} dias"),
                "Nenhuma leitura.",
                dados.agora,
            ),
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
                            # Sem leitura, "[n]" em cinza no lugar do número, como no canvas (01/12).
                            html.Span("[n]", className="geral-numero geral-numero-sem", title="sem leitura", **aria(label="sem leitura"))
                            if valor == "sem leitura"
                            else html.Span(valor, className=f"geral-numero tom-{tom}"),
                            html.Span(rotulo, className="geral-numero-rotulo"),
                        ]
                    )
                    for valor, rotulo, tom in c.numeros
                ],
                className="geral-numeros" + (" geral-numeros-maria" if c.chave == "maria" else ""),
            ),
            # Como no canvas (01/12): os números, uma frase e o botão; as checagens de cada recurso
            # e o gráfico ficam na tela da aplicação, que o botão abre.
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
                        html.Span("cada cartão abre a tela da aplicação", className="geral-secao-dica"),
                        html.Span(f"últimos {DIAS_DAS_APLICACOES} dias", className="geral-secao-etiqueta"),
                    ],
                    className="geral-secao-topo",
                ),
                html.Div([_cartao(dados, c) for c in lista], className="geral-cartoes"),
            ],
            className="geral-secao",
        ),
        html.Section(
            [
                html.Div(
                    [
                        html.H2(f"Na conta, sem uso nos últimos {DIAS_DAS_APLICACOES} dias"),
                        html.Span("não pertencem a nenhuma das 5 aplicações · candidatos a revisão", className="geral-parados-dica"),
                    ],
                    className="geral-parados-topo",
                ),
                html.Div([html.Span([html.Code(nome), html.Span(detalhe)], className="geral-parado") for nome, detalhe in PARADOS], className="geral-parados"),
            ],
            className="geral-parados-quadro",
            **aria(label="Recursos parados"),
        ),
        html.Footer(
            [
                html.Span(
                    "Varredura só de leitura em 27/11: serviços (ECS), funções (Lambda), bancos (RDS) e métricas do CloudWatch, em Virgínia e São Paulo."
                ),
                html.Span("Servidores (EC2) e balanceador ficaram de fora: o acesso atual não permite ler."),
            ],
            className="geral-rodape",
        ),
        lista_de_fontes(dados.todas(), dados.agora),
    ]


def layout(dia: str | None = None, periodo: str | None = None, de: str | None = None, ate: str | None = None, mes: str | None = None, **_: str) -> html.Div:
    """O endereço guarda o filtro: ?periodo=7dias, ?de=2026-11-02&ate=2026-11-15, ?mes=2026-11 e ?dia=."""
    agora = datetime.now(FUSO)
    escolhido = filtro_de_dia.dia_de(filtro_de_dia.ler(dia, agora))
    inicial = intervalo.da_url(agora, PADRAO, periodo, de, ate, mes)
    dados = ler(*intervalo.argumentos(inicial, PADRAO), escolhido)
    return html.Div(
        [
            html.P("GESTÃO · TODAS AS APLICAÇÕES", className="tela-sobretitulo"),
            cabecalho(
                "Visão geral",
                "Todas as aplicações da DGD num só lugar: o que está funcionando, o que pede atenção e quanto a conta gasta. Abra cada aplicação para ver o detalhe.",
                filtro=intervalo.filtro_de_intervalo(ID_DO_PERIODO, dados.agora, inicial, intervalo.calor_de(dados.por_dia.valor)),
            ),
            intervalo.ligados(ID_DO_PERIODO, inicial, filtro_de_dia.Filtro(escolhido), dados.agora, PADRAO),
            filtro_de_dia.armazem(TELA, escolhido),
            filtro_de_dia.faixa(TELA, escolhido),
            html.Div(corpo(dados), id="geral-corpo", className="tela-corpo"),
        ],
        className="tela tela-larga",
    )


@callback(
    Output(f"{ID_DO_PERIODO}-texto", "children"),
    Output(f"{ID_DO_PERIODO}-calor", "data"),
    Output("geral-corpo", "children"),
    Input("relogio", "n_intervals"),
    Input(ID_DO_PERIODO, "data"),
    Input("tema", "data"),
    filtro_de_dia.entrada(TELA),
)
def atualizar(_: int | None, escolhido: Any, tema: str | None, guardado: Any) -> tuple[Any, ...]:
    dados = ler(*intervalo.argumentos(escolhido, PADRAO), filtro_de_dia.dia_de(filtro_de_dia.filtro(guardado).quando))
    texto = f"{periodo.descrever(dados.periodo)} · {intervalo.FUSO_ESCRITO.lower()}"
    return texto, intervalo.calor_de(dados.por_dia.valor), corpo(dados, tema)
