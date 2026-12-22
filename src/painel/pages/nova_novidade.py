"""Nova novidade (issue #123): a administração escreve uma novidade à mão, e ela entra no mesmo fluxo da IA.

Salvar cria um rascunho com origem Manual e abre a tela de revisão. O texto passa pelo mesmo esquema e pela mesma varredura de
dado pessoal do texto gerado, no servidor. A prévia ao lado usa o mesmo componente da página da novidade (sem os prints, que só
aparecem depois de salvar).
"""

from __future__ import annotations

import base64
from datetime import date
from typing import Any

import dash
from dash import Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import notificacoes
from painel.componentes.administracao import quem_ve, registrar, selo
from painel.componentes.anuncio import anuncio
from painel.componentes.blocos import aria
from painel.componentes.cabecalho import cabecalho_da_tela
from painel.dados.banco import BancoIndisponivel
from painel.novidades import TIPOS, Novidade
from painel.novidades_ia import conteudo, manual, revisao
from painel.novidades_ia.esquema import APLICACOES, MAXIMO_DE_PASSOS, MINIMO_DE_PASSOS
from painel.novidades_ia.tela_de_revisao import telas_do_visor

NOME = "Nova novidade"
CAMINHO = "/novidades-para-revisar/nova"
FILA = "/novidades-para-revisar"
dash.register_page(__name__, path=CAMINHO, name=NOME, title="Nova novidade · Visor Maria", layout=lambda **_: layout())

TIPO, APP, TITULO, RESUMO, ONDE, PASSOS, TELA, BOTAO, LEGENDA, PUBLICO = (
    f"nova-{c}" for c in "tipo aplicacao titulo resumo onde passos tela botao legenda publico".split()
)
DEPOIS, ANTES, FICTICIOS, SALVAR, AVISO, PREVIA, DESTINO = (
    "nova-depois",
    "nova-antes",
    "nova-ficticios",
    "nova-salvar",
    "nova-aviso",
    "nova-previa",
    "nova-destino",
)
TELA_PADRAO = "/notificacoes"
CAMPOS = (TIPO, APP, TITULO, RESUMO, ONDE, PASSOS, TELA, BOTAO, LEGENDA, PUBLICO)


def _campo(rotulo: str, controle: Any, dica: str = "") -> html.Label:
    return html.Label(
        [html.Span(rotulo, className="rev-rotulo"), controle, html.Span(dica, className="rev-dica") if dica else None], className="rev-rotulo-campo"
    )


def _seletor(id_: str, valor: Any, opcoes: list[dict[str, str]]) -> dcc.Dropdown:
    return dcc.Dropdown(id=id_, options=opcoes, value=valor, clearable=False, searchable=False, className="rev-seletor")


def _envio(id_: str, rotulo: str) -> html.Div:
    return html.Div(
        [
            html.Span(rotulo, className="rev-rotulo"),
            dcc.Upload(
                html.Span("Arraste um PNG ou escolha o arquivo", className="nova-envio-texto"),
                id=id_,
                accept="image/png",
                max_size=manual.MAXIMO_DA_IMAGEM,
                multiple=False,
                className="nova-envio",
            ),
            html.Span("", id=f"{id_}-nome", className="rev-dica", role="status"),
        ],
        className="rev-rotulo-campo",
    )


def _formulario() -> html.Div:
    return html.Div(
        [
            html.Div(
                [
                    _campo("Tipo", _seletor(TIPO, "mudanca", [{"label": nome, "value": chave} for chave, nome in TIPOS.items()])),
                    _campo("Aplicação", _seletor(APP, "Visor", [{"label": a, "value": a} for a in APLICACOES])),
                ],
                className="nova-par",
            ),
            _campo("Título (até 60 caracteres)", dcc.Input(id=TITULO, type="text", maxLength=60, className="rev-campo", autoComplete="off")),
            _campo(
                "Resumo (uma frase, até 200 caracteres)",
                dcc.Textarea(id=RESUMO, rows=2, maxLength=200, className="rev-campo"),
            ),
            _campo("Onde fica", dcc.Input(id=ONDE, type="text", className="rev-campo", placeholder="Ex.: No menu, Gestão, Custos.", autoComplete="off")),
            _campo(
                f"Passos, de {MINIMO_DE_PASSOS} a {MAXIMO_DE_PASSOS} (um por linha: título | descrição)",
                dcc.Textarea(
                    id=PASSOS,
                    rows=5,
                    className="rev-campo",
                    placeholder="Abra a tela | Clique em Custos no menu.\nEscolha o período | Use o calendário do topo.",
                ),
                "Para mudar a ordem, mova a linha de lugar.",
            ),
            html.Div(
                [
                    _campo("Tela que o botão abre", _seletor(TELA, TELA_PADRAO, [{"label": t, "value": t} for t in telas_do_visor()])),
                    _campo("Texto do botão", dcc.Input(id=BOTAO, type="text", value="Experimente agora", className="rev-campo", autoComplete="off")),
                ],
                className="nova-par",
            ),
            html.Div([_envio(DEPOIS, "Print do depois (PNG)"), _envio(ANTES, "Print do antes (PNG, opcional)")], className="nova-par"),
            _campo("Legenda do antes e depois (opcional)", dcc.Textarea(id=LEGENDA, rows=2, className="rev-campo")),
            dcc.Checklist(
                id=PUBLICO,
                options=[{"label": " Apenas administração (a equipe não vê esta novidade)", "value": "adm"}],
                value=[],
                className="rev-confere",
            ),
            dcc.Checklist(
                id=FICTICIOS,
                options=[{"label": " Os prints usam só dados fictícios, nunca de pessoa atendida", "value": "ok"}],
                value=[],
                className="rev-confere",
            ),
            html.P("", id=AVISO, className="rev-aviso", role="alert"),
            html.Div(
                [
                    html.Button("Salvar como rascunho", id=SALVAR, n_clicks=0, type="button", className="alr-tg-entrar"),
                    dcc.Link("Cancelar", href=FILA, className="alr-naolida nova-cancelar"),
                ],
                className="rev-botoes",
            ),
        ],
        className="nova-formulario",
    )


def so_administracao() -> html.Section:
    return html.Section(
        [html.H2(NOME), html.P("Esta página aparece só para a administração.", className="cnv-vazio")],
        className="cnv-quadro",
        **aria(label=NOME),
    )


def layout() -> html.Div:
    ve = quem_ve()
    cabecalho = cabecalho_da_tela(
        NOME,
        "Escreva uma novidade à mão. Ela entra como rascunho, passa pela revisão e só chega à equipe depois de publicada.",
        trilha="VISOR · NOVIDADES DO VISOR · REVISÃO · NOVA",
        tela=NOME,
        voltar=("Novidades para revisar", FILA),
        selo=selo(ve) if ve.administracao else None,
    )
    if not ve.administracao:
        return html.Div([cabecalho, so_administracao()], className="tela tela-larga nov-tela")
    return html.Div(
        [
            cabecalho,
            dcc.Location(id=DESTINO, refresh=False),
            html.Div(
                [
                    _formulario(),
                    html.Section(
                        [html.Span("PRÉVIA", className="alr-rotulo"), html.Div(id=PREVIA, className="nova-previa-conteudo")],
                        className="nova-previa",
                        **aria(label="Prévia da novidade"),
                    ),
                ],
                className="nova-grade",
            ),
        ],
        className="tela tela-larga nov-tela",
    )


def _campos(valores: tuple[Any, ...]) -> dict[str, Any]:
    tipo, app, titulo, resumo, onde, passos, tela, botao, legenda, publico = valores
    return {
        "tipo": tipo, "aplicacao": app, "titulo": titulo, "resumo": resumo, "onde_fica": onde,
        "passos": passos, "tela": tela, "rotulo_do_botao": botao, "legenda": legenda, "publico": "administracao" if publico else "todos",
    }  # fmt: skip


@callback(Output(PREVIA, "children"), *(Input(c, "value") for c in CAMPOS))
def desenhar_previa(*valores: Any) -> Any:
    campos = _campos(valores)
    texto = manual.montar_texto(campos)
    if not texto["titulo"] and not texto["resumo"]:
        return html.P("A prévia aparece conforme você escreve.", className="rev-dica")
    corpo = conteudo.fazer_corpo(texto, False)
    n = Novidade(
        chave="previa", quando=date.today(), tipo=str(texto["tipo"]) if texto["tipo"] in TIPOS else "mudanca", titulo=texto["titulo"], resumo=texto["resumo"],
        onde=texto["onde_fica"], passos=tuple(p["titulo"] for p in texto["passos"]), tela=str(texto["tela"] or ""), aplicacao=str(texto["aplicacao"] or "Visor"),
        status="rascunho", corpo=corpo, publico=str(campos.get("publico") or "todos"),
    )  # fmt: skip
    return html.Div(anuncio(n), className="anu-previa")


for _id in (DEPOIS, ANTES):

    @callback(Output(f"{_id}-nome", "children"), Input(_id, "filename"))
    def _nome_do_arquivo(nome: Any) -> str:
        return f"Escolhido: {nome}" if nome else ""


def _bytes_do_envio(conteudo_enviado: Any) -> bytes | None:
    if not conteudo_enviado:
        return None
    _, _, dados = str(conteudo_enviado).partition(",")
    return base64.b64decode(dados)


@callback(
    Output(AVISO, "children"),
    Output(DESTINO, "pathname"),
    Input(SALVAR, "n_clicks"),
    State(DEPOIS, "contents"),
    State(ANTES, "contents"),
    State(FICTICIOS, "value"),
    *(State(c, "value") for c in CAMPOS),
    prevent_initial_call=True,
)
def salvar(cliques: Any, depois: Any, antes: Any, ficticios: Any, *valores: Any) -> tuple[str, Any]:
    if not cliques:
        raise PreventUpdate
    ve = quem_ve()
    if not ve.administracao:
        return "Só a administração cria novidade.", dash.no_update
    prints = tuple(manual.Print(papel, dados) for papel, dados in (("antes", _bytes_do_envio(antes)), ("depois", _bytes_do_envio(depois))) if dados)
    if prints and not ficticios:
        return "Marque que os prints usam só dados fictícios.", dash.no_update
    try:
        chave = manual.criar(_campos(valores), revisao.quem_agiu(notificacoes.quem()), telas_do_visor(), prints)
    except (manual.Recusada, ValueError) as erro:
        return f"Não salvei: {erro}", dash.no_update
    except BancoIndisponivel:
        return "Não consegui salvar agora. Tente de novo em instantes.", dash.no_update
    registrar("novidade_criada_manualmente", chave, ve)
    return "", f"/notificacoes/{chave}/revisao"
