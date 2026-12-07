"""Os gráficos do classificador de tom (07/12), os mesmos na conversa real (Conversas), no lote e no chat de
teste (Análise do tom).

- **Emoção nas mensagens** e **Violência**: barras deitadas com o nome e o número escritos. A emoção usa uma
  cor só (o verde da paleta): a barra é quantidade, e o nome diz qual. A violência usa as cores de estado
  (cinza, âmbar, vermelho), sempre com o nome ao lado, nunca a cor sozinha.
- **O tom ao longo da conversa**: uma linha fina pela emoção de cada mensagem da pessoa, em ordem, com o ponto
  na cor da violência daquela mensagem. Serve para ver a conversa piorar ou melhorar.

Cada item é um dicionário com `emocao`, `violencia`, `saida`, `falhou` (o `_asdict()` de classificador.Leitura).
"""

from __future__ import annotations

from collections import Counter
from typing import Any

import plotly.graph_objects as go
from dash import html

from painel.componentes.blocos import aria
from painel.componentes.formato import numero
from painel.componentes.graficos import caixa, cores, layout_base

EMOCOES = (
    ("normal", "Normal"),
    ("triste", "Triste"),
    ("ansioso", "Ansiedade"),
    ("irritado", "Irritação"),
    ("vulneravel", "Vulnerável"),
)
VIOLENCIAS = (("nenhuma", "Sem violência"), ("possivel", "Possível violência"), ("relata", "Relata violência"))
NOME_DA_EMOCAO, NOME_DA_VIOLENCIA = dict(EMOCOES), dict(VIOLENCIAS)
ORDEM_DA_VIOLENCIA = {chave: i for i, (chave, _) in enumerate(VIOLENCIAS)}
ORDEM_DA_EMOCAO = {chave: i for i, (chave, _) in enumerate(EMOCOES)}


def bons(itens: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Os itens com rótulo: sem falha e com a saída no formato."""
    return [i for i in itens if not i.get("falhou") and i.get("emocao")]


def contagem_de_emocoes(itens: list[dict[str, Any]]) -> list[tuple[str, int]]:
    conta = Counter(i["emocao"] for i in bons(itens))
    return [(chave, conta[chave]) for chave, _ in EMOCOES]


def contagem_de_violencia(itens: list[dict[str, Any]]) -> list[tuple[str, int]]:
    conta = Counter(i.get("violencia") or "nenhuma" for i in bons(itens))
    return [(chave, conta[chave]) for chave, _ in VIOLENCIAS]


def cor_da_violencia() -> dict[str, str]:
    c = cores(None)
    return {"nenhuma": c["outro"], "possivel": c["atencao"], "relata": c["ruim"]}


def grafico_de_barras(pares: list[tuple[str, int]], nomes: dict[str, str], cor_de: dict[str, str], titulo: str) -> html.Div:
    """Barras deitadas; o nome e o número (com a parte do total) escritos ao lado."""
    c = cores(None)
    valores = [n for _, n in pares]
    total = sum(valores) or 1
    figura = go.Figure(
        go.Bar(
            x=valores,
            y=[nomes[chave] for chave, _ in pares],
            orientation="h",
            marker={"color": [cor_de.get(chave, c["bom"]) for chave, _ in pares], "cornerradius": 4},
            text=[f"{numero(n)} ({round(100 * n / total)}%)" if n else "0" for n in valores],
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{y}: %{x} mensagens<extra></extra>",
        )
    )
    figura.update_layout(
        **layout_base(None),
        height=44 * len(pares) + 30,
        bargap=0.35,
        xaxis={"visible": False, "range": [0, max([*valores, 1]) * 1.35]},
        yaxis={"autorange": "reversed", "tickfont": {"color": c["texto"], "size": 12}, "ticksuffix": "  "},
    )
    figura.update_layout(margin={"l": 0, "r": 8, "t": 4, "b": 0})
    return html.Div(caixa(figure=figura, config={"displayModeBar": False}, className="tom-grafico"), role="img", **aria(label=titulo))


def linha_do_tom(itens: list[dict[str, Any]], titulo: str = "O tom ao longo da conversa") -> html.Div:
    """A emoção de cada mensagem da pessoa, em ordem (1ª, 2ª…), com o ponto na cor da violência."""
    c = cores(None)
    lidos = bons(itens)
    cor_de = cor_da_violencia()
    xs = list(range(1, len(lidos) + 1))
    ys = [ORDEM_DA_EMOCAO.get(i["emocao"], 0) for i in lidos]
    violencias = [i.get("violencia") or "nenhuma" for i in lidos]
    dicas = [
        f"{n}ª mensagem<br>{NOME_DA_EMOCAO.get(i['emocao'], i['emocao'])} · {NOME_DA_VIOLENCIA.get(v, v)}<br>saída {i.get('saida') or ''}"
        for n, i, v in zip(xs, lidos, violencias, strict=True)
    ]
    figura = go.Figure(
        go.Scatter(
            x=xs,
            y=ys,
            mode="lines+markers",
            line={"color": c["bom"], "width": 2, "shape": "linear"},
            marker={"size": 12, "color": [cor_de[v] for v in violencias], "line": {"color": "#ffffff", "width": 2}},
            hovertext=dicas,
            hoverinfo="text",
        )
    )
    figura.update_layout(
        **layout_base(None),
        height=230,
        xaxis={
            "tickvals": xs,
            "ticktext": [f"{n}ª" for n in xs],
            "showgrid": False,
            "zeroline": False,
            "range": [0.5, max(len(xs), 1) + 0.5],
            "tickfont": {"color": c["suave"], "size": 11},
        },
        yaxis={
            "tickvals": list(range(len(EMOCOES))),
            "ticktext": [nome for _, nome in EMOCOES],
            "range": [-0.5, len(EMOCOES) - 0.5],
            "gridcolor": c["grade"],
            "zeroline": False,
            "tickfont": {"color": c["texto"], "size": 12},
            "ticksuffix": "  ",
        },
    )
    figura.update_layout(margin={"l": 0, "r": 8, "t": 8, "b": 0})
    return html.Div(caixa(figure=figura, config={"displayModeBar": False}, className="tom-grafico"), role="img", **aria(label=titulo))


def legenda_da_violencia() -> html.Div:
    """A legenda dos pontos da linha: o nome ao lado de cada cor."""
    cor_de = cor_da_violencia()
    return html.Div(
        [html.Span([html.Span(className="tom-ponto", style={"background": cor_de[chave]}), nome], className="tom-legenda-item") for chave, nome in VIOLENCIAS],
        className="tom-legenda",
    )


def graficos(itens: list[dict[str, Any]], vazio: str, com_linha: bool = False) -> list[Any]:
    """Os gráficos de um conjunto de rótulos; com `com_linha`, também o tom ao longo da conversa."""
    if not bons(itens):
        return [html.P(vazio, className="cnv-vazio")] if vazio else []
    verde = {chave: cores(None)["bom"] for chave, _ in EMOCOES}
    caixas = [
        html.Div(
            [html.H3("Emoção nas mensagens"), grafico_de_barras(contagem_de_emocoes(itens), NOME_DA_EMOCAO, verde, "Emoção nas mensagens")],
            className="tom-grafico-caixa",
        ),
        html.Div(
            [html.H3("Violência"), grafico_de_barras(contagem_de_violencia(itens), NOME_DA_VIOLENCIA, cor_da_violencia(), "Violência nas mensagens")],
            className="tom-grafico-caixa",
        ),
    ]
    pecas: list[Any] = []
    if com_linha and len(bons(itens)) > 1:
        pecas.append(
            html.Div(
                [html.H3("O tom ao longo da conversa"), linha_do_tom(itens), legenda_da_violencia()],
                className="tom-grafico-caixa",
            )
        )
    pecas.append(html.Div(caixas, className="tom-graficos"))
    return pecas
