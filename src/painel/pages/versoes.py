"""Tela Versões e publicações da Técnica (canvas, Publicacoes, 30/11).

Onde está cada versão da Maria (GitLab Flow: develop é o desenvolvimento, staging a QA,
main a produção), o que espera para subir, o que foi publicado em produção nos últimos 30
dias e os pedidos de mudança abertos. Tudo pelo GitHub (dados.versoes).

O clique num dia do gráfico de publicações é o filtro de dia de todas as telas: a lista
mostra só as publicações daquele dia.
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import date, datetime, time, timedelta
from typing import Any

import dash
import plotly.graph_objects as go
from dash import Input, Output, callback, html

from painel.componentes import filtro_de_dia, graficos
from painel.componentes.blocos import aria, icone, lista_de_fontes, nota_de_fonte, quadro
from painel.componentes.cabecalho import cabecalho
from painel.componentes.formato import numero, sem_hifen
from painel.dados import obter_fonte
from painel.dados.fontes import DIAS_DO_REGISTRO, REPOSITORIOS
from painel.dados.modelo import FUSO, Estado, Leitura, Versoes
from painel.dados.telas import ler_ja

dash.register_page(__name__, path="/versoes", name="Versões e publicações", order=20, title="Versões e publicações · Visor")

TELA = "versoes"
# De onde vêm os dados de cada quadro, para a seta do pé (pedido de 04/12).
REPOSITORIO = REPOSITORIOS["Maria"]


def _de(*passos: str) -> list[Any]:
    """O caminho escrito no pé do quadro, depois de GitHub: o repositório e o que foi lido."""
    return [html.Code(REPOSITORIO), *passos]


PEDIDOS_NA_MAIN = "pedidos que entraram na main"
filtro_de_dia.registrar(TELA, "A lista de publicações passa a ser só daquele dia.", "Os ramos e os pedidos abertos seguem com agora.")
# Um pedido aberto há mais que isto pede atenção: ficou parado.
PARADO = timedelta(days=14)
# O código de emoji do GitHub no começo do título (":rocket:", ":sparkles: feat:").
GITMOJI = re.compile(r"^(:[a-z_]+:\s*)+")
REGRAS = (
    "Entrou na develop por pedido de mudança, com os testes passando",
    "develop para a QA (staging) por pedido de mudança",
    "O teste de ponta a ponta passou na staging",
    "QA para a produção (main) por pedido de mudança, com o merge do Ícaro",
)


def limpar(titulo: str) -> str:
    """O título como se lê: sem o código de emoji e sem hífen (regra de texto)."""
    return sem_hifen(GITMOJI.sub("", titulo)).strip()


def ler() -> Leitura[Versoes]:
    return ler_ja(obter_fonte().versoes).result()


def _dias(agora: datetime) -> list[date]:
    hoje = agora.date()
    return [hoje - timedelta(days=n) for n in range(DIAS_DO_REGISTRO - 1, -1, -1)]


def _indicadores(leitura: Leitura[Versoes], agora: datetime) -> html.Section:
    v = leitura.valor
    if leitura.estado is not Estado.OK or v is None:
        aviso = html.P(["Não deu para ler o GitHub agora. ", leitura.motivo or ""], className="texto-aviso")
        return html.Section([html.Div([aviso, nota_de_fonte([leitura], agora)], className="app-numero-caixa")], className="app-numeros")
    ultima = v.publicacoes[0] if v.publicacoes else None

    def cartao(titulo: str, valor: str, nota: Any, tom: str, origem: str = PEDIDOS_NA_MAIN) -> html.Div:
        return html.Div(
            [
                html.Span(titulo, className="porapp-medidor-titulo"),
                html.Span(valor, className=f"app-numero tom-{tom}"),
                html.Span(nota, className="porapp-nota"),
                nota_de_fonte([leitura], agora, _de(origem)),
            ],
            className="app-numero-caixa",
        )

    return html.Section(
        [
            cartao(
                "ÚLTIMA PUBLICAÇÃO EM PRODUÇÃO",
                f"{ultima.quando:%d/%m}" if ultima else "nenhuma",
                # Qual projeto foi publicado (pedido de 04/12), sem a hora nem o número do pedido.
                ["da Maria (", html.Code(REPOSITORIO), ")"] if ultima else ["da Maria (", html.Code(REPOSITORIO), f"), nos últimos {DIAS_DO_REGISTRO} dias"],
                "bom",
            ),
            cartao(
                "ESPERANDO PARA IR À QA",
                numero(v.para_qa),
                "mudança na develop" if v.para_qa == 1 else "mudanças na develop",
                "atencao" if v.para_qa else "bom",
                "comparação da staging com a develop",
            ),
            cartao(
                "ESPERANDO PARA IR À PRODUÇÃO",
                numero(v.para_producao),
                "QA e produção estão iguais" if not v.para_producao else ("mudança na QA" if v.para_producao == 1 else "mudanças na QA"),
                "atencao" if v.para_producao else "bom",
                "comparação da main com a staging",
            ),
            cartao(f"PUBLICAÇÕES EM {DIAS_DO_REGISTRO} DIAS", numero(len(v.publicacoes)), "pedidos que entraram na produção", "azul"),
        ],
        className="app-numeros",
        **aria(label="Indicadores das versões"),
    )


def _trilha(leitura: Leitura[Versoes], agora: datetime) -> html.Section:
    v = leitura.valor
    if leitura.estado is not Estado.OK or v is None:
        return quadro(
            "Onde está cada versão",
            html.P("Sem a leitura do GitHub agora.", className="texto-aviso"),
            [leitura],
            agora,
            classe="porapp-quadro",
            origem=_de("último commit de cada ramo"),
        )
    esperando = {"staging": v.para_qa, "main": v.para_producao}
    pecas: list[Any] = []
    for ambiente in v.ambientes:
        if ambiente.ramo in esperando:
            n = esperando[ambiente.ramo]
            texto = "nada esperando" if not n else f"{n} {'mudança esperando' if n == 1 else 'mudanças esperando'} a promoção"
            pecas.append(html.Div([icone("seta-baixo"), html.Strong(texto)], className="versoes-seta" + (" tom-atencao" if n else " tom-bom")))
        pecas.append(
            html.Article(
                [
                    html.Div([html.Strong(ambiente.nome), html.Code(ambiente.ramo), html.Code(ambiente.sha)], className="versoes-ambiente-topo"),
                    html.Span(f"última mudança {ambiente.quando:%d/%m, %H:%M} · ", className="tom-suave"),
                    html.Code(ambiente.quem),
                    html.P(limpar(ambiente.mensagem), className="versoes-mensagem"),
                ],
                className="versoes-ambiente" + (" versoes-producao" if ambiente.ramo == "main" else ""),
            )
        )
    return quadro(
        "Onde está cada versão",
        html.Div(pecas, className="versoes-trilha"),
        [leitura],
        agora,
        lateral="do desenvolvimento à produção",
        classe="porapp-quadro",
        origem=_de("último commit de cada ramo"),
    )


def _figura(dias: list[date], por_dia: Counter[date], escolhido: date | None, tema: str | None) -> go.Figure:
    c = graficos.cores(tema)
    x = [datetime.combine(d, time(12), tzinfo=FUSO) for d in dias]
    figura = go.Figure(go.Bar(x=x, y=[por_dia[d] for d in dias], marker_color=c["bom"], hovertemplate="%{x|%d/%m}: %{y} publicações<extra></extra>"))
    figura.update_layout(
        **graficos.layout_base(tema),
        height=130,
        barcornerradius=2,
        xaxis={"showgrid": False, "fixedrange": True, "tickformat": "%d/%m"},
        yaxis={"visible": False, "fixedrange": True},
    )
    return filtro_de_dia.destacar(figura, escolhido, tema)


def _publicacoes(leitura: Leitura[Versoes], agora: datetime, escolhido: date | None, tema: str | None) -> html.Section:
    v = leitura.valor
    publicacoes = list(v.publicacoes) if v else []
    dias = _dias(agora)
    por_dia: Counter[date] = Counter(p.quando.astimezone(FUSO).date() for p in publicacoes)
    lista = [p for p in publicacoes if escolhido is None or p.quando.astimezone(FUSO).date() == escolhido]
    itens: Any = [
        html.Li(
            [
                html.Span(f"{p.quando:%d/%m, %H:%M}", className="versoes-quando"),
                html.Div([html.Strong(limpar(p.titulo)), html.Span([f"#{p.numero} · ", html.Code(p.quem)], className="tom-suave")], className="versoes-texto"),
            ],
            className="versoes-publicacao",
        )
        for p in lista
    ]
    if leitura.estado is Estado.INDISPONIVEL:
        itens = html.P(["Não deu para ler o GitHub agora. ", leitura.motivo or ""], className="texto-aviso")
    elif not lista:
        itens = html.P(
            f"Nenhuma publicação em produção em {escolhido:%d/%m}." if escolhido else f"Nenhuma publicação em produção nos últimos {DIAS_DO_REGISTRO} dias.",
            className="texto-vazio",
        )
    corpo = [
        filtro_de_dia.grafico(TELA, "publicacoes", _figura(dias, por_dia, escolhido, tema)),
        html.P("Cada barra é um dia com publicação. Clique num dia para ver só as publicações dele.", className="porapp-nota"),
        html.Ol(itens, className="versoes-publicacoes") if isinstance(itens, list) else itens,
    ]
    # Sem o total ao lado do título (pedido de 04/12): o cartão de cima já conta as publicações.
    return quadro("Publicações em produção", corpo, [leitura], agora, classe="porapp-quadro", origem=_de(PEDIDOS_NA_MAIN))


def _abertos(leitura: Leitura[Versoes], agora: datetime) -> html.Section:
    v = leitura.valor
    if leitura.estado is not Estado.OK or v is None:
        return quadro(
            "Pedidos abertos",
            html.P("Sem a leitura do GitHub agora.", className="texto-aviso"),
            [leitura],
            agora,
            classe="porapp-quadro",
            origem=_de("pedidos abertos"),
        )
    if not v.abertos:
        vazio = html.P(["Nenhum pedido de mudança aberto agora em ", html.Code(REPOSITORIO), "."], className="texto-vazio")
        return quadro("Pedidos abertos", vazio, [leitura], agora, classe="porapp-quadro", origem=_de("pedidos abertos"))
    itens = []
    for p in sorted(v.abertos, key=lambda x: x.aberto_em):
        dias = (agora - p.aberto_em).days
        parado = agora - p.aberto_em > PARADO
        itens.append(
            html.Li(
                [
                    html.Span(
                        [html.Strong(numero(dias)), html.Span("dia" if dias == 1 else "dias")],
                        className="versoes-idade" + (" versoes-parado" if parado else ""),
                    ),
                    html.Div(
                        [
                            html.Strong(limpar(p.titulo)),
                            html.Span([f"#{p.numero} · para a ", html.Code(p.ramo), f" · aberto em {p.aberto_em:%d/%m}"], className="tom-suave"),
                        ],
                        className="versoes-texto",
                    ),
                ],
                className="versoes-aberto",
            )
        )
    nota = html.P(f"Em vermelho, aberto há mais de {PARADO.days} dias: parado, pede uma decisão.", className="porapp-nota")
    return quadro(
        "Pedidos abertos",
        [html.Ul(itens, className="versoes-abertos"), nota],
        [leitura],
        agora,
        lateral="do mais antigo ao mais novo",
        classe="porapp-quadro",
        origem=_de("pedidos abertos"),
    )


def _regras(leitura: Leitura[Versoes], agora: datetime) -> html.Section:
    corpo = [
        html.Ol([html.Li(r) for r in REGRAS], className="versoes-regras"),
        html.P("O caminho de toda mudança até a produção, combinado em 06/11 (#427).", className="porapp-nota"),
    ]
    return quadro(
        "Como uma mudança chega à produção",
        corpo,
        [leitura],
        agora,
        lateral="develop, QA e produção",
        classe="porapp-quadro",
        origem=_de("ramos develop, staging e main"),
    )


def corpo(leitura: Leitura[Versoes], agora: datetime, escolhido: date | None = None, tema: str | None = None) -> list[Any]:
    return [
        _indicadores(leitura, agora),
        _trilha(leitura, agora),
        html.Div(
            [_publicacoes(leitura, agora, escolhido, tema), html.Div([_abertos(leitura, agora), _regras(leitura, agora)], className="versoes-coluna")],
            className="porapp-par",
        ),
    ]


def layout(dia: str | None = None, **_: str) -> html.Div:
    agora = datetime.now(FUSO)
    escolhido = filtro_de_dia.dia_de(filtro_de_dia.ler(dia, agora))
    leitura = ler()
    return html.Div(
        [
            html.P("TÉCNICA · MARIA · VERSÕES E PUBLICAÇÕES", className="tela-sobretitulo"),
            cabecalho("Versões e publicações", "Onde está cada versão da Maria, o que espera para subir e o que mudou em produção."),
            filtro_de_dia.armazem(TELA, escolhido),
            filtro_de_dia.faixa(TELA, escolhido),
            html.Div(corpo(leitura, agora, escolhido), id="versoes-corpo", className="tela-corpo"),
            html.Div(lista_de_fontes([leitura], agora), id="versoes-fontes"),
        ],
        className="tela tela-larga",
    )


@callback(
    Output("versoes-corpo", "children"),
    Output("versoes-fontes", "children"),
    Input("relogio", "n_intervals"),
    Input("tema", "data"),
    filtro_de_dia.entrada(TELA),
)
def atualizar(_: int | None, tema: str | None, guardado: Any) -> tuple[Any, ...]:
    agora = datetime.now(FUSO)
    leitura = ler()
    return corpo(leitura, agora, filtro_de_dia.dia_de(filtro_de_dia.filtro(guardado).quando), tema), lista_de_fontes([leitura], agora)
