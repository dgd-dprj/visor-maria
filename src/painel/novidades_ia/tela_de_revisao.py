"""A revisão do rascunho de uma novidade (issue #118): /notificacoes/<chave>/revisao.

Não é uma página registrada à parte: o Dash casa o endereço pelo `*`, que atravessa a barra, e /notificacoes/<chave> pegaria
o caminho todo. Quem decide é `pages/notificacoes.layout_da_novidade`, que entrega a esta tela quando a chave termina em /revisao.

Mostra o anúncio como a equipe vai ver, as checagens, a origem (PR, modelo, tokens) e o histórico. Quem revisa marca "Revisado
por uma pessoa", marca como revisado, publica ou rejeita. Publicar só vale depois de revisado.
"""

from __future__ import annotations

from typing import Any

import dash
from dash import Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import notificacoes, novidades
from painel.componentes.anuncio import anuncio
from painel.componentes.blocos import aria
from painel.componentes.cabecalho import cabecalho_da_tela
from painel.dados.banco import BancoIndisponivel
from painel.novidades import Novidade
from painel.novidades_ia import revisao

NOMES_DO_STATUS = {"rascunho": "Rascunho", "revisado": "Revisado", "publicado": "Publicado", "rejeitado": "Rejeitado"}
ROTULOS_DA_CHECAGEM = {
    "dados_ficticios": "Prints com dados fictícios",
    "varredura_de_dado_pessoal": "Varredura de dado pessoal",
    "texto": "Regras de texto (sem hífen, em português)",
    "revisado_por_pessoa": "Revisado por uma pessoa",
}
CHECAGEM = "rev-confere"
PAINEL = "rev-painel"
CHAVE = "rev-chave"
VOLTAR = ("Novidades do Visor", "/notificacoes")


def _sim(valor: Any) -> bool:
    return valor is True or valor == "ok"


def _linha(rotulo: str, valor: Any) -> html.Div:
    return html.Div([html.Span(rotulo, className="rev-rotulo"), html.Span(valor, className="rev-valor")], className="rev-linha")


def painel_de_revisao(n: Novidade, aviso: str = "") -> list[Any]:
    """A coluna da direita: estado, checagens, origem, ações e histórico."""
    origem = _origem(n)
    checagem = origem["checagem"]
    historico = origem["eventos"]
    revisado = n.status in ("revisado", "publicado")
    return [
        html.Div(
            [html.Span("ESTADO", className="alr-rotulo"), html.Span(NOMES_DO_STATUS.get(n.status, n.status), className=f"rev-estado rev-estado-{n.status}")],
            className="rev-bloco",
        ),
        html.Div(
            [
                html.Span("CHECAGENS", className="alr-rotulo"),
                html.Ul(
                    [
                        html.Li(
                            [
                                html.Span(
                                    "✓" if _sim(checagem.get(k)) else "○",
                                    className="rev-marca" + (" ok" if _sim(checagem.get(k)) else ""),
                                    **aria(hidden="true"),
                                ),
                                rotulo,
                            ]
                        )
                        for k, rotulo in ROTULOS_DA_CHECAGEM.items()
                    ],
                    className="rev-lista",
                ),
            ],
            className="rev-bloco",
        ),
        html.Div(
            [
                html.Span("ORIGEM", className="alr-rotulo"),
                _linha("PR", html.A(f"#{origem['pr']}", href=origem["pr_url"], target="_blank", rel="noopener noreferrer") if origem["pr"] else "sem PR"),
                _linha("Modelo", origem["modelo"] or "nenhum"),
                _linha("Região", origem["regiao"] or "nenhuma"),
                _linha("Prompt", origem["versao_prompt"] or "nenhum"),
                _linha(
                    "Tokens", f"{origem['tokens_entrada']} de entrada, {origem['tokens_saida']} de saída" if origem["tokens_entrada"] is not None else "nenhum"
                ),
            ],
            className="rev-bloco",
        ),
        html.Div(
            [
                html.Span("REVISÃO", className="alr-rotulo"),
                dcc.Checklist(
                    id=CHECAGEM,
                    options=[{"label": " Li o texto e os prints: não há dado pessoal e está correto", "value": "ok"}],
                    value=["ok"] if revisado else [],
                    className="rev-confere",
                ),
                html.Div(
                    [
                        html.Button("Marcar como revisado", id="rev-revisar", n_clicks=0, className="alr-naolida", disabled=n.status != "rascunho"),
                        html.Button("Publicar", id="rev-publicar", n_clicks=0, className="alr-tg-entrar", disabled=n.status != "revisado"),
                        html.Button("Rejeitar", id="rev-rejeitar", n_clicks=0, className="alr-naolida", disabled=n.status not in ("rascunho", "revisado")),
                    ],
                    className="rev-botoes",
                ),
                html.P(aviso, className="rev-aviso", role="status") if aviso else None,
                dcc.Link("Ver como a equipe vê", href=f"/notificacoes/{n.chave}", className="rev-ver") if n.status == "publicado" else None,
            ],
            className="rev-bloco",
        ),
        html.Div(
            [
                html.Span("HISTÓRICO", className="alr-rotulo"),
                html.Ul(
                    [
                        html.Li(f"{e.em.astimezone().strftime('%d/%m %H:%M')} · {e.evento} · {'sistema' if e.por == 'sistema' else 'uma pessoa'}")
                        for e in historico
                    ],
                    className="rev-lista",
                ),
            ],
            className="rev-bloco",
        ),
    ]


def _origem(n: Novidade) -> dict[str, Any]:
    from painel.dados import banco

    with banco.conectar() as c:
        linha = c.execute(
            "select pr_numero, pr_url, modelo, regiao, versao_prompt, tokens_entrada, tokens_saida, checagem from visor.novidades where chave = %s", (n.chave,)
        ).fetchone()
    pr, pr_url, modelo, regiao, versao, entrada, saida, checagem = linha or (None,) * 8
    return {
        "pr": pr, "pr_url": pr_url, "modelo": modelo, "regiao": regiao, "versao_prompt": versao, "tokens_entrada": entrada, "tokens_saida": saida,
        "checagem": {**(checagem or {}), "revisado_por_pessoa": n.status in ("revisado", "publicado")},
        "eventos": revisao.eventos(n.chave),
    }  # fmt: skip


def layout(chave: str | None) -> html.Div:
    try:
        n = novidades.ler_uma(chave or "")
    except BancoIndisponivel:
        n = None
    if n is None:
        return html.Div(
            [
                cabecalho_da_tela(
                    "Rascunho não encontrado",
                    "Esse rascunho não existe ou o banco não respondeu.",
                    trilha="VISOR · NOVIDADES DO VISOR · REVISÃO",
                    voltar=VOLTAR,
                    icone_do_titulo="sino",
                )
            ],
            className="tela tela-larga nov-tela nov-pagina",
        )
    return html.Div(
        [
            cabecalho_da_tela(f"Revisão: {n.titulo}", n.resumo, trilha="VISOR · NOVIDADES DO VISOR · REVISÃO", voltar=VOLTAR, icone_do_titulo="sino"),
            html.P("Este é o rascunho. A equipe só vê depois de publicado.", className="rev-faixa", role="note") if n.status != "publicado" else None,
            dcc.Store(id=CHAVE, data=n.chave),
            html.Div(
                [
                    html.Article(anuncio(n), className="alr-detalhe rev-anuncio", **aria(label="Como a equipe vai ver")),
                    html.Aside(painel_de_revisao(n), id=PAINEL, className="rev-lateral", **aria(label="Revisão")),
                ],
                className="rev-colunas",
            ),
        ],
        className="tela tela-larga nov-tela nov-pagina",
    )


@callback(
    Output(PAINEL, "children"),
    Input("rev-revisar", "n_clicks"),
    Input("rev-publicar", "n_clicks"),
    Input("rev-rejeitar", "n_clicks"),
    State(CHECAGEM, "value"),
    State(CHAVE, "data"),
    prevent_initial_call=True,
)
def agir(_r: Any, _p: Any, _x: Any, confere: Any, chave: Any) -> list[Any]:
    acao = dash.ctx.triggered_id
    if acao not in ("rev-revisar", "rev-publicar", "rev-rejeitar") or not chave:
        raise PreventUpdate
    por = revisao.quem_agiu(notificacoes.quem())
    aviso = ""
    try:
        if acao == "rev-revisar":
            if "ok" not in (confere or []):
                aviso = "Marque que leu o texto e os prints antes de revisar."
            else:
                revisao.marcar_revisado(chave, por)
        elif acao == "rev-publicar":
            revisao.publicar(chave, por)
        else:
            revisao.rejeitar(chave, por)
    except (revisao.Recusado, BancoIndisponivel) as erro:
        aviso = f"Não deu: {erro}"
    n = novidades.ler_uma(chave)
    if n is None:
        raise PreventUpdate
    return painel_de_revisao(n, aviso)
