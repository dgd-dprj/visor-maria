"""Os gráficos do classificador de tom (07/12; prompt v4 em 08/12, #75), os mesmos na conversa real (Conversas),
no lote e no chat de teste (Análise do tom).

- **Emoção nas mensagens** e **Risco agora**: barras deitadas com o nome e o número escritos. A emoção usa uma
  cor só (o verde da paleta): a barra é quantidade, e o nome diz qual. São as 9 emoções do v4; as 5 dos prompts
  v1 e v2 só aparecem quando alguma mensagem as tem. O risco usa as cores de estado (cinza, vermelho), sempre com
  o nome ao lado, nunca a cor sozinha. Um conjunto só com rótulos antigos (v1, v2) mostra a **Violência** no lugar
  do risco, como antes.
- **O tom ao longo da conversa**: uma linha fina pelo tom (o humor) de cada mensagem da pessoa (de 1 muito
  negativo a 5 muito positivo), em ordem, com o ponto na cor do risco (v4) ou da violência (v1, v2) daquela
  mensagem. Serve para ver a conversa piorar ou melhorar. Se alguma mensagem veio sem o número (prompt v1), a
  linha vai pela emoção.

Cada item é um dicionário com `emocao`, `violencia`, `saida`, `falhou`, `tom` e `risco` (o `_asdict()` de
classificador.Leitura). Uma mensagem do v3 tem só o `tom`: entra na linha, e fica fora das barras de emoção.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

import plotly.graph_objects as go
from dash import html

from painel.componentes.blocos import aria
from painel.componentes.formato import numero
from painel.componentes.graficos import caixa, cores, layout_base

# As 9 emoções do prompt v4 (#75), na ordem do desenho da condução (#299 da Maria).
EMOCOES_V4 = (
    ("medo", "Medo"),
    ("culpa", "Culpa"),
    ("tristeza", "Tristeza"),
    ("angustia", "Angústia"),
    ("raiva", "Raiva"),
    ("confusao", "Confusão"),
    ("neutra", "Neutra"),
    ("alivio", "Alívio"),
    ("alegria", "Alegria"),
)
# As dos prompts v1 e v2, que ainda aparecem nas conversas gravadas antes do v4.
EMOCOES_ANTIGAS = (
    ("normal", "Normal"),
    ("triste", "Triste"),
    ("ansioso", "Ansiedade"),
    ("irritado", "Irritação"),
    ("vulneravel", "Vulnerável"),
)
EMOCOES = EMOCOES_V4 + EMOCOES_ANTIGAS
VIOLENCIAS = (("nenhuma", "Sem violência"), ("possivel", "Possível violência"), ("relata", "Relata violência"))
RISCOS = (("sem_risco", "Sem risco agora"), ("risco", "Risco agora"))
NOME_DA_EMOCAO, NOME_DA_VIOLENCIA, NOME_DO_RISCO = dict(EMOCOES), dict(VIOLENCIAS), dict(RISCOS)
# #89 (visor): o emoticon de cada emoção, sempre junto do nome (nunca sozinho, para quem não enxerga o desenho).
EMOTICON_DA_EMOCAO = {
    "medo": "😨",
    "culpa": "😔",
    "tristeza": "😢",
    "angustia": "😣",
    "raiva": "😠",
    "confusao": "😕",
    "neutra": "😐",
    "alivio": "😌",
    "alegria": "😊",
    # As emoções antigas (v1, v2) têm o seu próprio, para não repetir o de nenhuma do v4.
    "normal": "🙂",
    "triste": "😞",
    "ansioso": "😟",
    "irritado": "😤",
    "vulneravel": "🥺",
}
ORDEM_DA_VIOLENCIA = {chave: i for i, (chave, _) in enumerate(VIOLENCIAS)}
ORDEM_DA_EMOCAO = {chave: i for i, (chave, _) in enumerate(EMOCOES_ANTIGAS)}
TONS = ((1, "1 muito negativo"), (2, "2 negativo"), (3, "3 neutro"), (4, "4 positivo"), (5, "5 muito positivo"))
NOME_DO_TOM = dict(TONS)
SO_O_NUMERO = "Estas mensagens têm só o número do tom (prompt v3): não há emoção nem risco para contar."


def com_numero_do_tom(lidos: list[dict[str, Any]]) -> bool:
    """Todas as mensagens lidas têm o número do tom (1 a 5)."""
    return bool(lidos) and all(i.get("tom") in NOME_DO_TOM for i in lidos)


def bons(itens: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Os itens com rótulo: sem falha e com a emoção ou o número do tom (o v3 grava só o número)."""
    return [i for i in itens if not i.get("falhou") and (i.get("emocao") or i.get("tom") in NOME_DO_TOM)]


def chave_do_risco(item: dict[str, Any]) -> str | None:
    """ "risco" ou "sem_risco" no v4; None quando o rótulo não diz o risco (v1, v2, v3)."""
    risco = item.get("risco")
    return None if risco is None else "risco" if risco else "sem_risco"


def com_risco(itens: list[dict[str, Any]]) -> bool:
    """Alguma mensagem tem o risco (prompt v4)."""
    return any(chave_do_risco(i) for i in bons(itens))


def com_violencia(itens: list[dict[str, Any]]) -> bool:
    """Alguma mensagem tem a violência (prompts v1 e v2)."""
    return any(i.get("violencia") for i in bons(itens))


def contagem_de_emocoes(itens: list[dict[str, Any]]) -> list[tuple[str, int]]:
    """As 9 emoções do v4, sempre; as antigas só quando aparecem. No v6 contam também as outras emoções de cada
    mensagem (uma mensagem com angústia e medo conta nas duas)."""
    conta = Counter(e for i in bons(itens) if i.get("emocao") for e in (i["emocao"], *(i.get("outras") or ())))
    return [(chave, conta[chave]) for chave, _ in EMOCOES_V4] + [(chave, conta[chave]) for chave, _ in EMOCOES_ANTIGAS if conta[chave]]


def contagem_de_violencia(itens: list[dict[str, Any]]) -> list[tuple[str, int]]:
    conta = Counter(i.get("violencia") or "nenhuma" for i in bons(itens) if i.get("emocao"))
    return [(chave, conta[chave]) for chave, _ in VIOLENCIAS]


def contagem_de_risco(itens: list[dict[str, Any]]) -> list[tuple[str, int]]:
    """Só as mensagens que têm o risco (v4); as outras não contam como "sem risco"."""
    conta = Counter(chave for i in bons(itens) if (chave := chave_do_risco(i)))
    return [(chave, conta[chave]) for chave, _ in RISCOS]


# As cores das barras e dos pontos (desenho de 08/12): cinza para "sem", âmbar para o intermediário e vermelho
# para o pior, sempre com o nome escrito ao lado.
SEM, INTERMEDIARIO, PIOR, VERDE = "#8f9893", "#d4921a", "#b3261e", "#114e2f"


def cor_da_violencia() -> dict[str, str]:
    return {"nenhuma": SEM, "possivel": INTERMEDIARIO, "relata": PIOR}


def cor_do_risco() -> dict[str, str]:
    return {"sem_risco": SEM, "risco": PIOR}


def marca_do_ponto(item: dict[str, Any]) -> tuple[str, str]:
    """O nome e a cor do ponto de uma mensagem na linha: o risco (v4), a violência (v1, v2) ou nada (v3)."""
    risco = chave_do_risco(item)
    if risco:
        return NOME_DO_RISCO[risco], cor_do_risco()[risco]
    violencia = item.get("violencia")
    if violencia in NOME_DA_VIOLENCIA:
        return NOME_DA_VIOLENCIA[violencia], cor_da_violencia()[violencia]
    return "", SEM


def grafico_de_barras(pares: list[tuple[str, int]], nomes: dict[str, str], cor_de: dict[str, str], titulo: str) -> html.Div:
    """Barras compactas em HTML (desenho de 08/12): o nome numa coluna fixa, o trilho com a parte do total
    preenchida e o número com a porcentagem, em monoespaçada. Uma linha por item, na ordem dos pares."""
    total = sum(n for _, n in pares)
    linhas = []
    for chave, n in pares:
        parte = round(100 * n / total) if total else 0
        linhas.append(
            html.Div(
                [
                    html.Span(nomes[chave], className="tom-bc-nome"),
                    html.Span(
                        html.Span(className="tom-bc-cheio", style={"width": f"{parte}%", "background": cor_de.get(chave, VERDE)}),
                        className="tom-bc-trilho",
                    ),
                    html.Span(f"{numero(n)} ({parte}%)" if n else "0", className="tom-bc-valor"),
                ],
                className="tom-bc-linha",
            )
        )
    return html.Div(linhas, className="tom-bc", role="img", **aria(label=titulo))


def linha_do_tom(itens: list[dict[str, Any]], titulo: str = "O tom ao longo da conversa") -> html.Div:
    """O tom (1 a 5, o humor do v4) de cada mensagem da pessoa, em ordem (1ª, 2ª…), com o ponto na cor do risco
    (v4) ou da violência (v1, v2); sem o número em alguma (v1), a emoção antiga."""
    c = cores(None)
    lidos = bons(itens)
    xs = list(range(1, len(lidos) + 1))
    pelo_numero = com_numero_do_tom(lidos)
    if pelo_numero:
        ys = [int(i["tom"]) for i in lidos]
        escala, nomes, faixa = [t for t, _ in TONS], [nome for _, nome in TONS], [0.5, 5.5]
    else:
        ys = [ORDEM_DA_EMOCAO.get(i.get("emocao") or "", 0) for i in lidos]
        escala, nomes = list(range(len(EMOCOES_ANTIGAS))), [nome for _, nome in EMOCOES_ANTIGAS]
        faixa = [-0.5, len(EMOCOES_ANTIGAS) - 0.5]
    marcas = [marca_do_ponto(i) for i in lidos]
    dicas = [
        "<br>".join(
            parte
            for parte in (
                f"{n}ª mensagem",
                " · ".join(
                    p
                    for p in (
                        NOME_DA_EMOCAO.get(i.get("emocao") or "", i.get("emocao") or ""),
                        f"tom {NOME_DO_TOM[i['tom']]}" if i.get("tom") in NOME_DO_TOM else "",
                        nome,
                    )
                    if p
                ),
                f"saída {i['saida']}" if i.get("saida") else "",
            )
            if parte
        )
        for n, i, (nome, _) in zip(xs, lidos, marcas, strict=True)
    ]
    figura = go.Figure(
        go.Scatter(
            x=xs,
            y=ys,
            mode="lines+markers",
            line={"color": c["bom"], "width": 2, "shape": "linear"},
            marker={"size": 12, "color": [cor for _, cor in marcas], "line": {"color": "#ffffff", "width": 2}},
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
            "tickvals": escala,
            "ticktext": nomes,
            "range": faixa,
            "gridcolor": c["grade"],
            "zeroline": False,
            "tickfont": {"color": c["texto"], "size": 12},
            "ticksuffix": "  ",
        },
    )
    figura.update_layout(margin={"l": 0, "r": 8, "t": 8, "b": 0})
    return html.Div(caixa(figure=figura, config={"displayModeBar": False}, className="tom-grafico"), role="img", **aria(label=titulo))


def legenda(pares: tuple[tuple[str, str], ...], cor_de: dict[str, str]) -> html.Div:
    """A legenda dos pontos da linha: o nome ao lado de cada cor."""
    return html.Div(
        [html.Span([html.Span(className="tom-ponto", style={"background": cor_de[chave]}), nome], className="tom-legenda-item") for chave, nome in pares],
        className="tom-legenda",
    )


def legenda_da_violencia() -> html.Div:
    return legenda(VIOLENCIAS, cor_da_violencia())


def legenda_do_risco() -> html.Div:
    return legenda(RISCOS, cor_do_risco())


def graficos(itens: list[dict[str, Any]], vazio: str, com_linha: bool = False) -> list[Any]:
    """Os gráficos de um conjunto de rótulos; com `com_linha`, também o tom ao longo da conversa.

    O risco (v4) toma o lugar da violência; só um conjunto sem nenhum rótulo v4 e com violência (v1, v2) mostra a
    violência. Um conjunto só com o número do tom (v3) não tem barras: fica a linha e um aviso."""
    if not bons(itens):
        return [html.P(vazio, className="cnv-vazio")] if vazio else []
    tem_emocao = any(i.get("emocao") for i in bons(itens))
    pelo_risco = com_risco(itens) or not com_violencia(itens)
    caixas: list[Any] = []
    if tem_emocao:
        verde = {chave: VERDE for chave, _ in EMOCOES}
        caixas.append(
            html.Div(
                [html.H3("Emoção nas mensagens"), grafico_de_barras(contagem_de_emocoes(itens), NOME_DA_EMOCAO, verde, "Emoção nas mensagens")],
                className="tom-grafico-caixa",
            )
        )
        if pelo_risco:
            if com_risco(itens):
                caixas.append(
                    html.Div(
                        [html.H3("Risco agora"), grafico_de_barras(contagem_de_risco(itens), NOME_DO_RISCO, cor_do_risco(), "Risco agora nas mensagens")],
                        className="tom-grafico-caixa",
                    )
                )
        else:
            caixas.append(
                html.Div(
                    [html.H3("Violência"), grafico_de_barras(contagem_de_violencia(itens), NOME_DA_VIOLENCIA, cor_da_violencia(), "Violência nas mensagens")],
                    className="tom-grafico-caixa",
                )
            )
    pecas: list[Any] = []
    if com_linha and len(bons(itens)) > 1:
        pecas.append(
            html.Div(
                [html.H3("O tom ao longo da conversa"), linha_do_tom(itens), legenda_do_risco() if pelo_risco else legenda_da_violencia()],
                className="tom-grafico-caixa",
            )
        )
    if caixas:
        pecas.append(html.Div(caixas, className="tom-graficos"))
    else:
        pecas.append(html.P(SO_O_NUMERO, className="cnv-vazio"))
    return pecas
