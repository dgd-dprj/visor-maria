"""Notificações (14/12): as novidades do próprio Visor, e não os alertas das aplicações.

Decisão da Nicole em 14/12: as Notificações falam só do Visor (tela nova, botão novo, mudança no
jeito de usar), cada uma com o passo a passo e a foto. Os alertas das aplicações (credencial,
banco, alarmes) chegam pelo grupo da equipe no Telegram, cujo link fica embaixo da lista; o
cálculo deles mora em painel/alertas.py, para o conector de IA.

Lido e salvo ficam guardados por pessoa e valem em qualquer computador (painel/notificacoes.py).
Abrir uma novidade pelo clique marca como lida; o número do sino no menu conta as não lidas.
O endereço antigo, /alertas, abre esta tela.
"""

from __future__ import annotations

import time
from typing import Any, NamedTuple

import dash
from dash import ALL, Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import notificacoes
from painel.componentes.blocos import aria
from painel.notificacoes import Marcas
from painel.novidades import NOVIDADES, Novidade

dash.register_page(
    __name__,
    path="/notificacoes",
    name="Notificações",
    title="Notificações · Visor Maria",
    redirect_from=["/alertas"],
)

CLIQUE = "notif-clique"  # aba e novidade aberta
NOTA = "notif-nota"  # salvar, não lida e todas lidas
VERSAO = "notificacoes-versao"  # no menu: muda a cada marca, e o sino conta de novo
# A tela avisa o sino por um id com padrão: fora desta tela ele não existe, e o ALL do sino aceita a falta.
LIDO = {"tipo": "notif-lido", "k": "tela"}

PERGUNTA = "O que mudou no Visor: telas novas, botões novos e mudanças, com o passo a passo e a foto. Ao abrir uma novidade, ela fica como lida."
ABAS = (("naolidas", "Não lidas"), ("lidas", "Lidas"), ("salvas", "Salvas"))
NOMES_DOS_MESES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")


class Escolha(NamedTuple):
    aba: str = ""  # vazio: Não lidas se houver alguma, senão Lidas
    aberta: str | None = None


def de(guardado: Any) -> Escolha:
    if not isinstance(guardado, dict):
        return Escolha()
    aba, aberta = guardado.get("aba"), guardado.get("aberta")
    return Escolha(aba if aba in dict(ABAS) else "", aberta if isinstance(aberta, str) and aberta else None)


def proxima(guardado: Any, gatilho: Any) -> dict[str, Any]:
    atual = de(guardado)
    if isinstance(gatilho, dict):
        o, v = gatilho.get("o"), str(gatilho.get("v", ""))
        if o == "aba" and v in dict(ABAS):
            atual = atual._replace(aba=v, aberta=None)
        elif o == "abrir" and v:
            atual = atual._replace(aberta=v)
    return atual._asdict()


def nao_lidas(marcas: Marcas, todas: tuple[Novidade, ...] = NOVIDADES) -> list[Novidade]:
    return [n for n in todas if n.chave not in marcas.lidos]


def da_aba(n: Novidade, aba: str, marcas: Marcas) -> bool:
    if aba == "naolidas":
        return n.chave not in marcas.lidos
    if aba == "salvas":
        return n.chave in marcas.salvos
    return n.chave in marcas.lidos


def lista_e_aberta(esc: Escolha, marcas: Marcas, todas: tuple[Novidade, ...] = NOVIDADES) -> tuple[list[Novidade], Novidade | None, str]:
    """A lista da aba e a novidade aberta. A aberta pelo clique fica na lista de Não lidas mesmo depois de lida."""
    aba = esc.aba or ("naolidas" if nao_lidas(marcas, todas) else "lidas")
    visiveis = [n for n in todas if da_aba(n, aba, marcas) or n.chave == esc.aberta]
    aberta = next((n for n in visiveis if n.chave == esc.aberta), visiveis[0] if visiveis else None)
    return visiveis, aberta, aba


def _data(n: Novidade) -> str:
    return f"{n.quando.day} {NOMES_DOS_MESES[n.quando.month - 1]} {n.quando.year}"


def _botao(tipo: str, o: str, v: str, filhos: Any, classe: str, **extra: Any) -> html.Button:
    return html.Button(filhos, id={"tipo": tipo, "o": o, "v": v, "k": ""}, n_clicks=0, type="button", className=classe, **extra)


# ── Lista e detalhe ──────────────────────────────────────────────────────────


def _item(n: Novidade, aberta: bool, marcas: Marcas) -> html.Button:
    lida, salva = n.chave in marcas.lidos, n.chave in marcas.salvos
    rotulo = n.titulo if lida else f"Não lida: {n.titulo}"
    return _botao(
        CLIQUE,
        "abrir",
        n.chave,
        [
            html.Span(className="alr-item-barra nov-item-barra"),
            html.Span(
                [
                    html.Span(
                        [
                            html.Span(className="alr-item-ponto", title="Não lida") if not lida else None,
                            html.Span(n.nome_do_tipo, className="alr-item-sit nov-tipo"),
                            html.Span("★", className="alr-item-salvo", title="Salva") if salva else None,
                        ],
                        className="alr-item-linha",
                    ),
                    html.Strong(n.titulo),
                    html.Span(_data(n), className="alr-item-quando"),
                ],
                className="alr-item-corpo",
            ),
        ],
        "alr-item" + (" aberto" if aberta else "") + ("" if lida else " nao-lida"),
        **aria(pressed="true" if aberta else "false", label=rotulo),
    )


def _detalhe(n: Novidade, marcas: Marcas) -> html.Article:
    lida, salva = n.chave in marcas.lidos, n.chave in marcas.salvos
    return html.Article(
        [
            html.Div(
                [
                    html.Div(
                        [
                            html.Span(f"{n.nome_do_tipo} · {_data(n)}", className="alr-selo nov-selo"),
                            html.H2(n.titulo),
                            html.Span(n.resumo, className="alr-sub nov-resumo"),
                        ],
                        className="alr-det-titulo",
                    ),
                    html.Div(
                        [
                            _botao(
                                NOTA,
                                "salvar",
                                n.chave,
                                "★ Salva" if salva else "☆ Salvar para ler depois",
                                "alr-salvar" + (" ligado" if salva else ""),
                                **aria(pressed="true" if salva else "false"),
                            ),
                            _botao(NOTA, "naolida", n.chave, "Marcar como não lida", "alr-naolida") if lida else None,
                        ],
                        className="alr-det-botoes",
                    ),
                ],
                className="alr-det-topo",
            ),
            html.Figure(
                [html.Img(src=dash.get_asset_url(f"novidades/{n.foto}"), alt=n.descricao_da_foto, className="nov-foto")],
                className="nov-figura",
            )
            if n.foto
            else None,
            html.Div([html.Span("ONDE FICA", className="alr-rotulo"), html.Span(n.onde)], className="alr-bloco"),
            html.Div(
                [html.Span("COMO USAR", className="alr-rotulo"), html.Ol([html.Li(p) for p in n.passos], className="alr-passos-lista")],
                className="alr-bloco",
            ),
            dcc.Link("Abrir a tela", href=n.tela, className="alr-tg-entrar nov-abrir"),
        ],
        className="alr-detalhe",
        **aria(label="Detalhe da novidade"),
    )


def _lista_e_detalhe(esc: Escolha, marcas: Marcas) -> html.Section:
    visiveis, aberta, aba = lista_e_aberta(esc, marcas)
    contas = {chave: sum(da_aba(n, chave, marcas) for n in NOVIDADES) for chave, _ in ABAS}
    abas = [
        _botao(
            CLIQUE,
            "aba",
            chave,
            f"{nome} {contas[chave]}",
            "alr-aba" + (" ativa" if chave == aba else ""),
            role="tab",
            **aria(selected="true" if chave == aba else "false"),
        )
        for chave, nome in ABAS
    ]
    # A lista separada por mês (14/12): o que entrou no Visor em cada mês.
    itens: list[Any] = []
    mes = ""
    for n in visiveis:
        if n.mes != mes:
            mes = n.mes
            itens.append(html.H3(mes, className="nov-mes"))
        itens.append(_item(n, n is aberta, marcas))
    if contas["naolidas"]:
        itens.insert(0, _botao(NOTA, "todaslidas", "todas", "Marcar todas como lidas", "alr-todas-lidas"))
    if not visiveis:
        vazio = {"naolidas": "Tudo lido.", "lidas": "Nenhuma novidade lida ainda.", "salvas": "Nenhuma novidade salva. Abra uma e use ☆ para salvar."}
        itens.append(html.P(vazio.get(aba, "Ainda não há novidades."), className="alr-nenhum texto-vazio"))
    lado = html.Div([html.Div(abas, className="alr-abas", role="tablist", **aria(label="Novidades")), *itens], className="alr-lista")
    detalhe: Any = (
        _detalhe(aberta, marcas)
        if aberta is not None
        else html.Article(html.P("Escolha uma novidade na lista.", className="texto-vazio"), className="alr-detalhe")
    )
    # No celular a lista e o detalhe ficam um embaixo do outro: a novidade aberta pelo clique vem antes da lista.
    classe = "quadro alr-solto alr-par nov-par" + (" com-aberta" if esc.aberta else "")
    return html.Section([lado, detalhe], className=classe)


# ── O grupo do Telegram ──────────────────────────────────────────────────────


def _telegram() -> html.Section:
    """Os alertas das aplicações saíram daqui: chegam no grupo. O link fica fora do código."""
    link = notificacoes.link_do_telegram()
    entrada: Any = (
        html.A("Entrar no grupo do Telegram", href=link, target="_blank", rel="noopener noreferrer", className="alr-tg-entrar")
        if link
        else html.Span("Peça o link de entrada à equipe técnica.", className="alr-sub")
    )
    return html.Section(
        [
            html.Div([html.H2("Alertas das aplicações: no Telegram")], className="alr-q-topo"),
            html.P(
                "Os alertas das aplicações não aparecem aqui: chegam na hora no grupo da equipe no Telegram. Quando o Verde cai, quando uma "
                "conversa vai para o atendimento humano por erro, os alarmes da produção, as falhas de publicação e das rotinas, e o resumo do dia.",
                className="alr-tg-texto",
            ),
            entrada,
        ],
        className="alr-q alr-tg-quadro",
        **aria(label="Alertas das aplicações no Telegram"),
    )


# ── A tela ───────────────────────────────────────────────────────────────────


def _marcas() -> Marcas:
    return notificacoes.guarda().marcas(notificacoes.quem())


def corpo(guardado: Any, marcas: Marcas | None = None) -> list[Any]:
    return [_lista_e_detalhe(de(guardado), marcas or Marcas()), _telegram()]


def layout(**_: str) -> html.Div:
    return html.Div(
        [
            html.Header(
                [html.H1("Novidades do Visor", className="tela-nome"), html.P(PERGUNTA, className="tela-pergunta alr-pergunta")],
                className="flx-cabecalho",
            ),
            dcc.Store(id="notif-escolha", data={}),
            dcc.Store(id="notif-marcou", data=0),  # muda a cada salvar, não lida ou todas lidas
            dcc.Store(id=LIDO, data=0),  # muda quando o clique marca uma novidade como lida
            html.Div(corpo({}, _marcas()), id="notif-corpo", className="tela-corpo flx-corpo alr-corpo"),
        ],
        className="tela tela-larga tela-porapp flx-tela alr-tela",
    )


@callback(
    Output("notif-corpo", "children"),
    Output(LIDO, "data"),
    Input("notif-escolha", "data"),
    Input("notif-marcou", "data"),
    prevent_initial_call=True,
)
def atualizar(guardado: Any, _marcou: Any) -> tuple[Any, Any]:
    pessoa, g = notificacoes.quem(), notificacoes.guarda()
    lido: Any = dash.no_update
    # O clique que abre (ou troca de aba) marca como lida a novidade que aparece no detalhe.
    if dash.ctx.triggered_id == "notif-escolha":
        aberta = lista_e_aberta(de(guardado), g.marcas(pessoa))[1]
        if aberta is not None and aberta.chave not in g.marcas(pessoa).lidos:
            notificacoes.marcar_lidos(g, pessoa, [aberta.chave], [n.chave for n in NOVIDADES])
            lido = time.time()
    return corpo(guardado, g.marcas(pessoa)), lido


@callback(
    Output("notif-escolha", "data"),
    Input({"tipo": CLIQUE, "o": ALL, "v": ALL, "k": ALL}, "n_clicks"),
    State("notif-escolha", "data"),
    prevent_initial_call=True,
)
def escolher(_cliques: list[Any], guardado: Any) -> Any:
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    # Um botão que acabou de nascer na tela redesenhada também dispara, sem clique.
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    return proxima(guardado, gatilho)


def aplicar_nota(o: str, v: str) -> None:
    pessoa, g = notificacoes.quem(), notificacoes.guarda()
    chaves = [n.chave for n in NOVIDADES]
    if o == "salvar" and v in chaves:
        notificacoes.alternar_salvo(g, pessoa, v)
    elif o == "naolida" and v:
        notificacoes.marcar_nao_lido(g, pessoa, v)
    elif o == "todaslidas":
        notificacoes.marcar_lidos(g, pessoa, chaves, chaves)


@callback(
    Output("notif-marcou", "data"),
    Output(VERSAO, "data", allow_duplicate=True),
    Input({"tipo": NOTA, "o": ALL, "v": ALL, "k": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def anotar(_cliques: list[Any]) -> tuple[float, float]:
    """Salvar, marcar como não lida e marcar todas como lidas: grava por pessoa, e o sino conta de novo."""
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    aplicar_nota(str(gatilho.get("o")), str(gatilho.get("v", "")))
    agora = time.time()
    return agora, agora


@callback(
    Output("menu-alertas-n", "children"),
    Output("menu-alertas-n", "hidden"),
    Input("relogio", "n_intervals"),
    Input(VERSAO, "data"),
    Input({"tipo": "notif-lido", "k": ALL}, "data"),
)
def contar_no_menu(_: int | None, _versao: Any, _lido: Any = None) -> tuple[str, bool]:
    """O número no sino do menu: as novidades do Visor que a pessoa ainda não abriu."""
    n = len(nao_lidas(_marcas()))
    return str(n), n == 0
