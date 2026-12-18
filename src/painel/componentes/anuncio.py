"""A novidade em estilo de anúncio (issue #118): capa, antes e depois com slider, passo a passo e o botão "Experimente agora".

Serve a página da novidade (quando ela tem `corpo.capa`) e a tela de revisão do rascunho. As imagens vêm de assets/novidades/
(antigas e, em teste local, as geradas) e, em produção, do S3.
"""

from __future__ import annotations

from typing import Any

import dash
from dash import Input, Output, dcc, html

from painel.componentes.blocos import aria
from painel.novidades import Imagem, Novidade

SLIDER = "nov-slider-valor"
ECO = "nov-slider-eco"


def eh_anuncio(n: Novidade) -> bool:
    return bool(n.corpo.get("capa"))


def _imagem(i: Imagem, classe: str = "") -> html.Img:
    if i.s3_chave:
        endereco = f"/imagens-das-novidades/{i.nome_no_s3}"
    else:
        endereco = dash.get_asset_url(f"novidades/{i.arquivo}")  # type: ignore[no-untyped-call]
    return html.Img(src=endereco, alt=i.alt, className=classe)


def _do_papel(n: Novidade, papel: str) -> list[Imagem]:
    return [i for i in n.imagens if i.papel == papel]


def _comparador(n: Novidade) -> Any:
    antes, depois = _do_papel(n, "antes"), _do_papel(n, "depois")
    if not antes or not depois:
        return None
    legenda = (n.corpo.get("antes_depois") or {}).get("legenda", "")
    return html.Section(
        [
            html.H3("Veja a diferença", className="anu-subtitulo"),
            html.Div(
                [
                    _imagem(depois[0], "anu-depois"),
                    html.Div(_imagem(antes[0], "anu-antes-img"), className="anu-antes"),
                    html.Span("ANTES", className="anu-rotulo anu-rotulo-antes"),
                    html.Span("DEPOIS", className="anu-rotulo anu-rotulo-depois"),
                    html.Div(html.Span("‹ ›", className="anu-botao-arrastar", **aria(hidden="true")), className="anu-alca"),
                    html.Label(
                        [
                            html.Span("Arraste para comparar o antes e o depois", className="anu-so-leitor"),
                            dcc.Input(id=SLIDER, type="range", min=0, max=100, step=1, value=50, className="anu-controle"),
                        ],
                        className="anu-rotulo-do-controle",
                    ),
                ],
                className="anu-slider",
                id="nov-slider",
            ),
            html.P("Arraste para comparar. O print usa dados inventados.", className="anu-dica"),
            html.P(legenda, className="anu-legenda") if legenda else None,
        ],
        className="anu-bloco",
    )


def anuncio(n: Novidade) -> list[Any]:
    capa: dict[str, Any] = n.corpo.get("capa", {})
    cta = capa.get("cta", {})
    achadas = _do_papel(n, "depois") or _do_papel(n, "capa")
    heroi = achadas[0] if achadas else None
    passos = n.corpo.get("passos", [])
    imagens_dos_passos = _do_papel(n, "passo")
    return [
        html.Section(
            [
                html.Div(
                    [
                        html.Span(capa.get("selo", n.nome_do_tipo).upper(), className="anu-selo"),
                        html.H2(capa.get("titulo_chamativo", n.titulo), className="anu-manchete"),
                        html.P(capa.get("subtitulo", n.resumo), className="anu-sub"),
                        dcc.Link([cta.get("rotulo", "Experimente agora"), " →"], href=cta.get("destino", n.tela), className="anu-botao")
                        if cta or n.tela
                        else None,
                    ],
                    className="anu-capa-texto",
                ),
                html.Div(_imagem(heroi), className="anu-capa-imagem") if heroi else None,
            ],
            className="anu-capa",
        ),
        _comparador(n),
        html.Section(
            [
                html.H3("Passo a passo", className="anu-subtitulo"),
                html.Ol(
                    [
                        html.Li(
                            [
                                html.Span(str(k), className="anu-numero", **aria(hidden="true")),
                                html.Div(
                                    [html.Strong(p["titulo"]), html.P(p.get("descricao", ""))]
                                    + ([_imagem(imagens_dos_passos[k - 1], "anu-passo-imagem")] if k <= len(imagens_dos_passos) else [])
                                ),
                            ],
                            className="anu-passo",
                        )
                        for k, p in enumerate(passos, start=1)
                    ],
                    className="anu-passos",
                ),
            ],
            className="anu-bloco",
        )
        if passos
        else None,
        html.Section(
            [html.Span("ONDE FICA", className="alr-rotulo"), html.Span(n.onde)],
            className="anu-bloco anu-onde",
        )
        if n.onde
        else None,
        dcc.Store(id=ECO),
    ]


dash.clientside_callback(
    """
    function (valor) {
      var caixa = document.getElementById("nov-slider");
      if (caixa) caixa.style.setProperty("--pos", (valor == null ? 50 : valor) + "%");
      return valor;
    }
    """,
    Output(ECO, "data"),
    Input(SLIDER, "value"),
)
