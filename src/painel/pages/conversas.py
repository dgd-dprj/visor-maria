"""Tela Conversas (Técnica, 07/12): a conversa inteira de um atendimento, como a Maria gravou (#649), com
quem escreveu cada mensagem (a pessoa atendida, a Maria ou o atendimento humano) e o tom que a Maria leu.

Sem desenho no canvas: segue o padrão das outras telas (pedido de 07/12). Dado sensível, então:

- **Só a administração** vê a lista e o texto (a lista `/visor-maria/emails-administracao`, a mesma da tela
  Acessos e mudanças). A tela confere de novo a cada pedido, não só ao abrir: um callback chamado por fora
  não lê nada sem estar na lista. Sem a lista (antes do apply), ninguém com login vê.
- **Cada abertura fica registrada** no log do Visor, com o email e o chatId (`visor_quem evento=conversa_aberta`).
- **O texto não fica no Visor**: é lido na API do release a cada abertura (dados/conversas.py), fora do cache
  em disco, e não vai para o log.
- **Só o release.** A produção não grava a conversa até as decisões de LGPD da #649.

A lista das conversas recentes vem dos logs do release (o chatId, a primeira e a última linha e o fluxo), sem
texto. Clicar abre; dá também para colar um chatId.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from typing import Any, NamedTuple

import dash
import flask
from dash import ALL, Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import conector_ia, login
from painel.componentes.blocos import aria, icone, lista_de_fontes, nota_de_fonte, texto_de_falha
from painel.componentes.formato import data_e_hora_curta, hora_curta, lista, numero
from painel.dados import fontes
from painel.dados.conversas import ConversaRecente, MensagemDaConversa, ler_conversa, ler_conversas_recentes
from painel.dados.modelo import FUSO, Estado, Leitura, nome_do_fluxo

dash.register_page(__name__, path="/conversas", name="Conversas", order=14, title="Conversas · Visor Maria")

APRESENTACAO = "A conversa inteira de cada atendimento do release: quem escreveu cada mensagem, o texto e o tom que a Maria leu · gravação da Maria"
CLIQUE = "cnv-abrir"
ID_DO_CAMPO, ID_DO_BOTAO = "cnv-campo", "cnv-ir"
ID_DA_ESCOLHA, ID_DA_LISTA, ID_DA_CONVERSA, ID_DAS_FONTES = "cnv-escolhida", "cnv-lista", "cnv-conversa", "cnv-fontes"
EVENTO_DA_ABERTURA = "conversa_aberta"

# Quem escreveu, como a tela chama, e a classe de cada balão.
AUTORES = {
    "assistido": ("Pessoa atendida", "cnv-assistido"),
    "maria": ("Maria", "cnv-maria"),
    "humano": ("Atendimento humano", "cnv-humano"),
}
# O tom que a Maria leu (#649): a emoção sempre que houver rótulo; a violência só quando não é "nenhuma".
EMOCOES = {"normal": "tom normal", "triste": "triste", "ansioso": "ansiedade", "irritado": "irritação", "vulneravel": "vulnerável"}
VIOLENCIAS = {"possivel": "possível violência", "relata": "relata violência"}


# ── Quem está vendo ──────────────────────────────────────────────────────────


class QuemVe(NamedTuple):
    administracao: bool
    email: str
    # Os primeiros nomes da administração, para o selo; None sem a lista (antes do apply).
    nomes: tuple[str, ...] | None


def quem_ve() -> QuemVe:
    """Fora de uma requisição (testes), como na máquina sem login: administração, sem a lista."""
    email = str(flask.session.get("email") or "") if flask.has_request_context() and login.login_ligado() else ""
    lista_da_adm = conector_ia.lista_da_administracao() if flask.has_request_context() and login.login_ligado() else None
    nomes = tuple(sorted(fontes.primeiro_nome(e) for e in lista_da_adm)) if lista_da_adm else None
    return QuemVe(conector_ia.eh_administracao(email or None), email, nomes)


# ── A lista ──────────────────────────────────────────────────────────────────


def _ok[T](leitura: Leitura[T] | None) -> T | None:
    return leitura.valor if leitura is not None and leitura.estado is Estado.OK else None


def _curto(chat_id: str) -> str:
    return chat_id if len(chat_id) <= 14 else f"{chat_id[:6]}…{chat_id[-6:]}"


def _lista(leitura: Leitura[list[ConversaRecente]], escolhida: str, agora: datetime) -> list[Any]:
    conversas = _ok(leitura) or []
    campo = html.Div(
        [
            html.Label("Abrir pelo chatId", htmlFor=ID_DO_CAMPO, className="tela-filtro-rotulo"),
            html.Div(
                [
                    dcc.Input(id=ID_DO_CAMPO, type="text", placeholder="Cole o chatId", debounce=False, className="cnv-campo", autoComplete="off"),
                    html.Button("Abrir", id=ID_DO_BOTAO, n_clicks=0, className="cnv-botao"),
                ],
                className="cnv-campo-linha",
            ),
        ],
        className="cnv-abrir",
    )
    itens = []
    for c in conversas:
        escolhido = c.chat_id == escolhida
        itens.append(
            html.Li(
                html.Button(
                    [
                        html.Span(data_e_hora_curta(c.fim), className="cnv-item-quando"),
                        html.Span(nome_do_fluxo(c.fluxo) if c.fluxo else "Antes do fluxo", className="cnv-item-fluxo"),
                        html.Span(_curto(c.chat_id), className="cnv-item-chat"),
                    ],
                    id={"tipo": CLIQUE, "chat": c.chat_id},
                    n_clicks=0,
                    className="cnv-item" + (" cnv-item-escolhido" if escolhido else ""),
                    title=f"Abrir a conversa {c.chat_id}",
                    **aria(pressed="true" if escolhido else "false"),
                )
            )
        )
    pecas: list[Any] = [
        html.Div(
            [html.H2("Conversas recentes"), html.Span(f"release, últimos {fontes.DIAS_DAS_CONVERSAS} dias", className="cnv-sub")],
            className="cnv-quadro-topo",
        ),
        campo,
    ]
    if leitura.estado is Estado.INDISPONIVEL:
        pecas.append(texto_de_falha(leitura))
    elif not conversas:
        pecas.append(html.P(f"Nenhuma conversa no release nos últimos {fontes.DIAS_DAS_CONVERSAS} dias.", className="cnv-vazio"))
    else:
        pecas.append(html.Ul(itens, className="cnv-itens"))
        pecas.append(
            html.Span(
                f"As {numero(len(conversas))} mais recentes. Conversas de antes de 04/12, quando a gravação começou, abrem sem mensagens.",
                className="cnv-nota",
            )
        )
    pecas.append(html.Footer(nota_de_fonte([leitura], agora), className="quadro-pe"))
    return pecas


# ── A conversa ───────────────────────────────────────────────────────────────


def _tom(m: MensagemDaConversa) -> list[Any]:
    chips = []
    if m.emocao:
        chips.append(html.Span(EMOCOES.get(m.emocao, m.emocao), className=f"cnv-tom cnv-tom-{m.emocao}"))
    if m.violencia in VIOLENCIAS:
        chips.append(html.Span(VIOLENCIAS[m.violencia], className=f"cnv-tom cnv-violencia-{m.violencia}"))
    return [html.Div(chips, className="cnv-tons")] if chips else []


def _balao(m: MensagemDaConversa) -> html.Li:
    nome, classe = AUTORES.get(m.autor, AUTORES["maria"])
    texto: Any = m.texto if m.texto is not None else html.Span("texto indisponível (expirado ou não gravado)", className="cnv-sem-texto")
    return html.Li(
        [
            html.Div([html.Strong(nome), html.Span(hora_curta(m.quando), className="cnv-hora")], className="cnv-balao-topo"),
            html.P(texto, className="cnv-texto"),
            *_tom(m),
        ],
        className=f"cnv-balao {classe}",
    )


def resumo_da_conversa(mensagens: list[MensagemDaConversa]) -> str:
    por_autor = Counter(m.autor for m in mensagens)
    partes = [f"{numero(por_autor[a])} de {AUTORES[a][0].lower() if a != 'maria' else 'Maria'}" for a in AUTORES if por_autor[a]]
    inicio, fim = mensagens[0].quando, mensagens[-1].quando
    return f"{numero(len(mensagens))} mensagens ({lista(partes)}), de {data_e_hora_curta(inicio)} a {hora_curta(fim)}"


def violencia_relatada(mensagens: list[MensagemDaConversa]) -> bool:
    return any(m.violencia == "relata" for m in mensagens)


# Os rótulos só vêm com CLASSIFICAR_TOM ligado na gravação (Swagger da #653); em 07/12 ele está desligado no release.
SEM_TOM = "Sem tom nesta conversa: a Maria só lê o tom quando a classificação está ligada (CLASSIFICAR_TOM), e no release ela ainda está desligada."


def sem_tom(mensagens: list[MensagemDaConversa]) -> bool:
    """Nenhuma mensagem da pessoa atendida tem rótulo."""
    return not any(m.emocao or m.violencia for m in mensagens if m.autor == "assistido")


def _conversa(chat_id: str, leitura: Leitura[list[MensagemDaConversa]] | None) -> list[Any]:
    topo = html.Div([html.H2("Conversa"), html.Span(chat_id or "nenhuma aberta", className="cnv-sub cnv-mono")], className="cnv-quadro-topo")
    legenda = html.Div(
        [html.Span(nome, className=f"cnv-legenda {classe}") for nome, classe in AUTORES.values()],
        className="cnv-legendas",
        **aria(label="Quem escreveu"),
    )
    if leitura is None:
        return [topo, legenda, html.P("Escolha uma conversa na lista, ou cole um chatId.", className="cnv-vazio")]
    pecas: list[Any] = [topo, legenda]
    mensagens = _ok(leitura)
    if not mensagens:
        pecas.append(texto_de_falha(leitura) if leitura.estado is Estado.INDISPONIVEL else html.P(leitura.motivo or "", className="cnv-vazio"))
    else:
        pecas.append(html.P(resumo_da_conversa(mensagens), className="cnv-resumo"))
        if violencia_relatada(mensagens):
            pecas.append(html.P("A Maria leu relato de violência nesta conversa.", className="cnv-alerta", role="note"))
        if sem_tom(mensagens):
            pecas.append(html.P(SEM_TOM, className="cnv-vazio"))
        pecas.append(html.Ol([_balao(m) for m in mensagens], className="cnv-baloes", **aria(label="Mensagens, da primeira à última")))
    pecas.append(
        html.Span(
            "Cada abertura fica registrada com o seu email. O texto é lido na hora e não fica guardado no Visor. "
            "O tom é o que a Maria leu, só para orientar: ela não muda o que diz por causa dele. "
            "A mensagem do atendimento humano aparece quando a Maria passar a gravá-la.",
            className="cnv-nota",
        )
    )
    pecas.append(html.Footer(nota_de_fonte([leitura], leitura.lido_em), className="quadro-pe"))
    return pecas


def abrir(chat_id: str, ve: QuemVe) -> Leitura[list[MensagemDaConversa]]:
    """Registra quem abriu e lê a conversa. Só para a administração."""
    if not ve.administracao:
        raise PermissionError("só a administração abre conversas")
    login.registrar_quem(EVENTO_DA_ABERTURA, chat_id, conector_ia.ADMINISTRACAO, ve.email)
    return ler_conversa(chat_id)


# ── A tela ───────────────────────────────────────────────────────────────────


def _so_administracao(ve: QuemVe) -> html.Section:
    texto = "As conversas aparecem só para a administração: o texto é dado sensível, inclusive de vítimas de violência."
    if ve.nomes is None and login.login_ligado():
        texto += " A lista da administração ainda não existe no Parameter Store (infra/painel/governanca.tf)."
    return html.Section([html.H2("Conversas"), html.P(texto, className="cnv-vazio")], className="cnv-quadro", **aria(label="Conversas"))


def _selo(ve: QuemVe) -> html.Span:
    texto = f"Só administração: {lista(list(ve.nomes))}" if ve.nomes else "Só administração"
    return html.Span([icone("cadeado"), texto], className="gov-selo")


def corpo(ve: QuemVe, escolhida: str, leitura_da_lista: Leitura[list[ConversaRecente]] | None, agora: datetime) -> list[Any]:
    if not ve.administracao or leitura_da_lista is None:
        return [_so_administracao(ve)]
    return [
        html.Div(
            [
                html.Section(
                    _lista(leitura_da_lista, escolhida, agora),
                    id=ID_DA_LISTA,
                    className="quadro cnv-quadro cnv-quadro-lista",
                    **aria(label="Conversas recentes"),
                ),
                html.Section(_conversa("", None), id=ID_DA_CONVERSA, className="cnv-quadro cnv-quadro-conversa", **aria(label="Conversa")),
            ],
            className="cnv-par",
        )
    ]


def layout(**_: str) -> html.Div:
    ve = quem_ve()
    agora = datetime.now(FUSO)
    leitura = ler_conversas_recentes() if ve.administracao else None
    trilha: list[Any] = ["Maria", " ", html.Span("›", **aria(hidden="true")), " ", "Técnica", " ", html.Span("›", **aria(hidden="true")), " ", "Conversas"]
    return html.Div(
        [
            html.Div(html.P(trilha, className="flx-trilha"), className="flx-topo"),
            html.Header(
                [
                    html.Div([html.H1("Conversas", className="tela-nome"), html.P(APRESENTACAO, className="tela-pergunta")], className="gov-cabecalho-texto"),
                    _selo(ve),
                ],
                className="gov-cabecalho",
            ),
            dcc.Store(id=ID_DA_ESCOLHA, data=""),
            html.Div(corpo(ve, "", leitura, agora), className="cnv-corpo"),
            html.Div(lista_de_fontes([leitura] if leitura is not None else [], agora), id=ID_DAS_FONTES),
        ],
        className="tela tela-larga tela-porapp flx-tela gov-tela cnv-tela",
    )


@callback(
    Output(ID_DA_ESCOLHA, "data"),
    Input({"tipo": CLIQUE, "chat": ALL}, "n_clicks"),
    Input(ID_DO_BOTAO, "n_clicks"),
    Input(ID_DO_CAMPO, "n_submit"),
    State(ID_DO_CAMPO, "value"),
    prevent_initial_call=True,
)
def escolher(_cliques: list[Any], _botao: Any, _enter: Any, digitado: Any) -> str:
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    # Um botão que acabou de nascer na lista redesenhada também dispara, sem clique.
    if not valor:
        raise PreventUpdate
    if isinstance(gatilho, dict) and gatilho.get("tipo") == CLIQUE:
        return str(gatilho.get("chat") or "")
    texto = str(digitado or "").strip()
    if not texto:
        raise PreventUpdate
    return texto


@callback(Output(ID_DA_CONVERSA, "children"), Input(ID_DA_ESCOLHA, "data"), prevent_initial_call=True)
def mostrar(chat_id: Any) -> list[Any]:
    ve = quem_ve()
    if not ve.administracao:
        return [_so_administracao(ve)]
    chat_id = str(chat_id or "").strip()
    if not chat_id:
        return _conversa("", None)
    return _conversa(chat_id, abrir(chat_id, ve))


@callback(
    Output(ID_DA_LISTA, "children"),
    Output(ID_DAS_FONTES, "children"),
    Input("relogio", "n_intervals"),
    Input(ID_DA_ESCOLHA, "data"),
    prevent_initial_call=True,
)
def atualizar_a_lista(_: Any, escolhida: Any) -> tuple[Any, Any]:
    ve = quem_ve()
    if not ve.administracao:
        raise PreventUpdate
    agora = datetime.now(FUSO)
    leitura = ler_conversas_recentes()
    return _lista(leitura, str(escolhida or ""), agora), lista_de_fontes([leitura], agora)
