"""A revisão do rascunho de uma novidade (issue #118): /notificacoes/<chave>/revisao.

Não é uma página registrada à parte: o Dash casa o endereço pelo `*`, que atravessa a barra, e /notificacoes/<chave> pegaria
o caminho todo. Quem decide é `pages/notificacoes.layout_da_novidade`, que entrega a esta tela quando a chave termina em /revisao.

Mostra o anúncio como a equipe vai ver, as checagens, a origem (PR, modelo, tokens) e o histórico. Quem revisa marca "Revisado
por uma pessoa", marca como revisado, publica ou rejeita. Publicar só vale depois de revisado.
"""

from __future__ import annotations

import time
from typing import Any

import dash
from dash import Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import notificacoes, novidades
from painel.componentes.anuncio import anuncio
from painel.componentes.blocos import aria
from painel.componentes.cabecalho import cabecalho_da_tela
from painel.dados.banco import BancoIndisponivel
from painel.novidades import TIPOS, Novidade
from painel.novidades_ia import conteudo, revisao
from painel.novidades_ia.esquema import APLICACOES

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
ANUNCIO = "rev-anuncio"
EDITOR = "rev-editor"
# Os campos do formulário de edição: (id, rótulo, chave no texto, linhas; 0 é uma linha só).
CAMPOS = (
    ("ed-titulo", "Título da lista (até 60 caracteres)", "titulo", 0),
    ("ed-resumo", "Resumo (uma frase)", "resumo", 2),
    ("ed-selo", "Selo da capa", "selo", 0),
    ("ed-manchete", "Manchete do anúncio (até 70 caracteres)", "titulo_chamativo", 0),
    ("ed-subtitulo", "Subtítulo", "subtitulo", 2),
    ("ed-botao", "Texto do botão", "rotulo_do_botao", 0),
    ("ed-onde", "Onde fica", "onde_fica", 0),
    ("ed-legenda", "Legenda do antes e depois", "legenda_antes_depois", 2),
)
ED_TIPO, ED_APP, ED_TELA, ED_PASSOS, ED_PEDIDO = "ed-tipo", "ed-aplicacao", "ed-tela", "ed-passos", "ed-pedido"
SO_ADM = "rev-apenas-adm"
SALVAR, OUTRA = "rev-salvar", "rev-outra"


def telas_do_visor() -> tuple[str, ...]:
    """Os endereços que o botão da novidade pode abrir: as telas registradas, sem os caminhos com variável."""
    return tuple(sorted({p["path"] for p in dash.page_registry.values() if "<" not in p["path"] and not p["path"].startswith("/_")}))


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
            [
                html.Span("ESTADO", className="alr-rotulo"),
                html.Span(NOMES_DO_STATUS.get(n.status, n.status), className=f"rev-estado rev-estado-{n.status}"),
                _versao(n.chave),
            ],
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
                _linha("Origem", "Manual (escrita por uma pessoa)") if origem["manual"] else None,
                *(
                    []
                    if origem["manual"]
                    else [
                        _linha(
                            "PR", html.A(f"#{origem['pr']}", href=origem["pr_url"], target="_blank", rel="noopener noreferrer") if origem["pr"] else "sem PR"
                        ),
                        _linha("Modelo", origem["modelo"] or "nenhum"),
                        _linha("Região", origem["regiao"] or "nenhuma"),
                        _linha("Prompt", origem["versao_prompt"] or "nenhum"),
                        _linha(
                            "Tokens",
                            f"{origem['tokens_entrada']} de entrada, {origem['tokens_saida']} de saída" if origem["tokens_entrada"] is not None else "nenhum",
                        ),
                    ]
                ),
            ],
            className="rev-bloco",
        ),
        html.Div(
            [
                html.Span("REVISÃO", className="alr-rotulo"),
                dcc.Checklist(
                    id=SO_ADM,
                    options=[{"label": " Administração (a equipe não vê esta novidade)", "value": "adm"}],
                    value=["adm"] if n.so_administracao else [],
                    className="rev-confere",
                ),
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
                    [html.Li(_evento_em_texto(e)) for e in historico],
                    className="rev-lista",
                ),
            ],
            className="rev-bloco",
        ),
    ]


def _versao(chave: str) -> Any:
    v = revisao.versoes(chave)
    if not v:
        return None
    return html.Span(
        f"Versão {v[-1].numero} de {len(v)} ({ {'gerada': 'gerada pela IA', 'editada': 'editada à mão', 'regerada': 'outra da IA', 'manual': 'escrita à mão'}[v[-1].origem] })",
        className="rev-versao",
    )


def _evento_em_texto(e: revisao.Evento) -> str:
    quem = "sistema" if e.por == "sistema" else "uma pessoa"
    extra = f" (versão {e.detalhe['versao']})" if e.detalhe.get("versao") else ""
    return f"{e.em.astimezone().strftime('%d/%m %H:%M')} · {NOMES_DOS_EVENTOS.get(e.evento, e.evento)}{extra} · {quem}"


NOMES_DOS_EVENTOS = {
    "gerado": "gerado pela IA",
    "criado_manualmente": "criada à mão",
    "editado": "texto editado",
    "pedida_outra": "outra versão pedida à IA",
    "revisado": "revisado",
    "publicado": "publicado",
    "rejeitado": "rejeitado",
    "reaberto": "voltou a rascunho",
}


def _origem(n: Novidade) -> dict[str, Any]:
    from painel.dados import banco

    with banco.conectar() as c:
        linha = c.execute(
            "select pr_numero, pr_url, modelo, regiao, versao_prompt, tokens_entrada, tokens_saida, checagem, origem from visor.novidades where chave = %s",
            (n.chave,),
        ).fetchone()
    pr, pr_url, modelo, regiao, versao, entrada, saida, checagem, de_onde = linha or (None,) * 8 + ("ia",)
    return {
        "manual": de_onde == "manual",
        "pr": pr, "pr_url": pr_url, "modelo": modelo, "regiao": regiao, "versao_prompt": versao, "tokens_entrada": entrada, "tokens_saida": saida,
        "checagem": {**(checagem or {}), "revisado_por_pessoa": n.status in ("revisado", "publicado")},
        "eventos": revisao.eventos(n.chave),
    }  # fmt: skip


def _seletor(id_: str, valor: Any, opcoes: list[dict[str, str]]) -> dcc.Dropdown:
    return dcc.Dropdown(id=id_, options=opcoes, value=valor, clearable=False, searchable=False, className="rev-seletor")


def editor(n: Novidade, aviso: str = "") -> list[Any]:
    """Editar o texto e pedir outra. Vale para rascunho e revisado; editar uma revisada a devolve a rascunho."""
    atual = revisao.texto_atual(n.chave)
    if n.status not in ("rascunho", "revisado") or not atual:
        motivo = (
            "Uma novidade publicada ou rejeitada não se edita." if atual else "Esta novidade é das antigas, escritas no código: não tem texto para editar aqui."
        )
        return [html.Span("EDITAR O TEXTO", className="alr-rotulo"), html.P(motivo, className="rev-dica")]
    feitas = sum(1 for e in revisao.eventos(n.chave) if e.evento == "pedida_outra")
    manual = any(e.evento == "criado_manualmente" for e in revisao.eventos(n.chave))
    telas = telas_do_visor()
    campos: list[Any] = []
    for id_, rotulo, chave, linhas in CAMPOS:
        entrada = (
            dcc.Textarea(id=id_, value=str(atual.get(chave, "")), rows=linhas, className="rev-campo")
            if linhas
            else dcc.Input(id=id_, type="text", value=str(atual.get(chave, "")), className="rev-campo", debounce=False)
        )
        campos.append(html.Label([html.Span(rotulo, className="rev-rotulo"), entrada], className="rev-rotulo-campo"))
    return [
        html.Span("EDITAR O TEXTO", className="alr-rotulo"),
        html.Div(
            [
                html.Label(
                    [html.Span("Tipo", className="rev-rotulo"), _seletor(ED_TIPO, atual.get("tipo"), [{"label": v, "value": k} for k, v in TIPOS.items()])],
                    className="rev-rotulo-campo",
                ),
                html.Label(
                    [html.Span("Aplicação", className="rev-rotulo"), _seletor(ED_APP, atual.get("aplicacao"), [{"label": a, "value": a} for a in APLICACOES])],
                    className="rev-rotulo-campo",
                ),
                html.Label(
                    [
                        html.Span("Tela que o botão abre", className="rev-rotulo"),
                        _seletor(ED_TELA, atual.get("tela"), [{"label": c, "value": c} for c in telas]),
                    ],
                    className="rev-rotulo-campo",
                ),
            ],
            className="rev-trio",
        ),
        *campos,
        html.Label(
            [
                html.Span("Passos (um por linha: título | descrição; de 2 a 5)", className="rev-rotulo"),
                dcc.Textarea(id=ED_PASSOS, value=conteudo.passos_em_texto(atual.get("passos", [])), rows=6, className="rev-campo"),
            ],
            className="rev-rotulo-campo",
        ),
        html.Div(
            [
                html.Button("Salvar o texto", id=SALVAR, n_clicks=0, className="alr-tg-entrar"),
                html.Span("Salvar cria uma versão nova e pede nova revisão.", className="rev-dica"),
            ],
            className="rev-botoes",
        ),
        html.Div(  # só a IA pede outra; os ids ficam na página para os callbacks
            [
                html.Span("PEDIR OUTRA À IA", className="alr-rotulo rev-separador"),
                html.Label(
                    [
                        html.Span("O que mudar? (opcional, até 300 caracteres)", className="rev-rotulo"),
                        dcc.Textarea(
                            id=ED_PEDIDO,
                            value="",
                            rows=2,
                            maxLength=300,
                            placeholder="Ex.: mais curto, falando de quem usa o Visor no dia a dia",
                            className="rev-campo",
                        ),
                    ],
                    className="rev-rotulo-campo",
                ),
                html.Div(
                    [
                        html.Button("Pedir outra", id=OUTRA, n_clicks=0, className="alr-naolida", disabled=feitas >= revisao.MAXIMO_DE_OUTRAS),
                        html.Span(f"Usadas {feitas} de {revisao.MAXIMO_DE_OUTRAS}. A versão de agora fica guardada.", className="rev-dica"),
                    ],
                    className="rev-botoes",
                ),
            ],
            hidden=manual,
        ),
        html.P(aviso, className="rev-aviso", role="status") if aviso else None,
    ]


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
                    html.Div(
                        [
                            html.Article(anuncio(n), id=ANUNCIO, className="alr-detalhe rev-anuncio", **aria(label="Como a equipe vai ver")),
                            html.Section(editor(n), id=EDITOR, className="rev-bloco rev-editor", **aria(label="Editar o texto")),
                        ],
                        className="rev-esquerda",
                    ),
                    html.Aside(painel_de_revisao(n), id=PAINEL, className="rev-lateral", **aria(label="Revisão")),
                ],
                className="rev-colunas",
            ),
        ],
        className="tela tela-larga nov-tela nov-pagina",
    )


@callback(
    Output(PAINEL, "children"),
    Output(ANUNCIO, "children"),
    Output(EDITOR, "children"),
    Output("notificacoes-versao", "data", allow_duplicate=True),  # o sino lê de novo: Publicar ou Revisar vira a novidade normal
    Input("rev-revisar", "n_clicks"),
    Input("rev-publicar", "n_clicks"),
    Input("rev-rejeitar", "n_clicks"),
    Input(SALVAR, "n_clicks"),
    Input(OUTRA, "n_clicks"),
    Input(SO_ADM, "value"),
    State(CHECAGEM, "value"),
    State(CHAVE, "data"),
    State(ED_TIPO, "value"),
    State(ED_APP, "value"),
    State(ED_TELA, "value"),
    State(ED_PASSOS, "value"),
    State(ED_PEDIDO, "value"),
    *(State(id_, "value") for id_, _r, _c, _l in CAMPOS),
    prevent_initial_call=True,
)
def agir(
    _r: Any, _p: Any, _x: Any, _s: Any, _o: Any, so_adm: Any, confere: Any, chave: Any, tipo: Any, app: Any, tela: Any, passos: Any, pedido: Any, *textos: Any
) -> tuple[list[Any], list[Any], list[Any], float]:
    acao = dash.ctx.triggered_id
    if acao not in ("rev-revisar", "rev-publicar", "rev-rejeitar", SALVAR, OUTRA, SO_ADM) or not chave:
        raise PreventUpdate
    por = revisao.quem_agiu(notificacoes.quem())
    aviso = ""
    try:
        if acao == SO_ADM:
            revisao.mudar_publico(chave, "administracao" if "adm" in (so_adm or []) else "todos", por)
            aviso = "Só a administração vê esta novidade." if so_adm else "A equipe também vê esta novidade, depois de publicada."
        elif acao == "rev-revisar":
            if "ok" not in (confere or []):
                aviso = "Marque que leu o texto e os prints antes de revisar."
            else:
                revisao.marcar_revisado(chave, por)
        elif acao == "rev-publicar":
            revisao.publicar(chave, por)
        elif acao == "rev-rejeitar":
            revisao.rejeitar(chave, por)
        elif acao == SALVAR:
            novo: dict[str, Any] = {"tipo": tipo, "aplicacao": app, "tela": tela, "passos": conteudo.passos_do_texto(str(passos or ""))}
            novo.update({c: str(v or "").strip() for (_i, _r, c, _l), v in zip(CAMPOS, textos, strict=True)})
            aviso = f"Texto salvo como versão {revisao.editar(chave, novo, por, telas_do_visor())}. Revise de novo."
        else:
            aviso = f"Pronto: versão {revisao.regerar(chave, str(pedido or ''), por)} da IA. Revise de novo."
    except (revisao.Recusado, BancoIndisponivel) as erro:
        aviso = f"Não deu: {erro}"
    except Exception as erro:  # a AWS pode falhar; a tela avisa em vez de quebrar
        aviso = f"Não deu: {type(erro).__name__}"
    n = novidades.ler_uma(chave)
    if n is None:
        raise PreventUpdate
    return (
        painel_de_revisao(n, aviso if acao in ("rev-revisar", "rev-publicar", "rev-rejeitar", SO_ADM) else ""),
        anuncio(n),
        editor(n, aviso if acao in (SALVAR, OUTRA) else ""),
        time.time(),
    )
