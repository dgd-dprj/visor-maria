"""Notificações (14/12): as novidades do próprio Visor, e não os alertas das aplicações.

Decisão de 14/12: as Notificações falam só do Visor (tela nova, botão novo, mudança no jeito de
usar), cada uma com o passo a passo e a foto. Os alertas das aplicações (credencial, banco,
alarmes) chegam pelo grupo da equipe no Telegram, cujo link fica embaixo da lista; o cálculo deles
mora em painel/alertas.py, para o conector de IA.

Duas páginas, como Acessos e mudanças (14/12): a tela Notificações mostra as 8 novidades mais novas e,
no fim da lista, "Ver todas as novidades", que abre a página Todas as novidades (/notificacoes/todas).
Ela abre no mês atual, com os filtros MÊS (um mês ou todos) e TIPO no topo; no cartão da lista, a
busca, que não depende de acento nem de maiúscula. As abas Não lidas, Lidas e Salvas contam o que
os filtros deixam ver; o sino do menu conta todas as não lidas. As duas páginas usam os mesmos ids
e callbacks: o campo `modo` da escolha diz qual é ("ultimas" ou vazio), e na tela das últimas a busca
e os filtros existem escondidos.

Lido e salvo ficam guardados por pessoa e valem em qualquer computador (painel/notificacoes.py).
Só o clique numa novidade a marca como lida: trocar de aba ou de filtro não marca nada. A novidade
que aparece sem clique (a primeira da lista) tem o botão "Marcar como lida".
O endereço antigo, /alertas, abre esta tela.
"""

from __future__ import annotations

import re
import time
import unicodedata
from collections.abc import Callable
from datetime import date, datetime
from typing import Any, NamedTuple

import dash
from dash import ALL, Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import notificacoes
from painel.componentes.blocos import aria, icone
from painel.dados.modelo import FUSO
from painel.notificacoes import Marcas
from painel.novidades import MESES, NOVIDADES, TIPOS, Novidade

dash.register_page(
    __name__,
    path="/notificacoes",
    name="Notificações",
    title="Notificações · Visor Maria",
    redirect_from=["/alertas"],
)

CLIQUE = "notif-clique"  # aba, novidade aberta, filtros
NOTA = "notif-nota"  # salvar, lida, não lida e todas lidas
VERSAO = "notificacoes-versao"  # no menu: muda a cada marca, e o sino conta de novo
# A tela avisa o sino por um id com padrão: fora desta tela ele não existe, e o ALL do sino aceita a falta.
LIDO = {"tipo": "notif-lido", "k": "tela"}
BUSCA = "notif-busca"
ID_DO_MES, ID_DO_TIPO = "notif-mes", "notif-tipo"

PERGUNTA = (
    "Todas as novidades do Visor desde novembro: telas novas, botões novos e mudanças. "
    "A página abre no mês atual; o filtro MÊS mostra os outros meses ou todos. Ao clicar numa novidade, ela fica como lida."
)
PERGUNTA_DAS_ULTIMAS = (
    "O que mudou no Visor: as últimas telas novas, botões novos e mudanças, cada uma com o passo a passo e a foto. "
    "Ao clicar numa novidade, ela fica como lida. As mais antigas ficam em Ver todas as novidades."
)
ULTIMAS = "ultimas"  # o modo da tela Notificações; vazio: a página Todas as novidades
ULTIMAS_NA_TELA = 8  # como as 8 mudanças mais recentes de Acessos e mudanças
TODAS_AS_NOVIDADES = "/notificacoes/todas"
ABAS = (("naolidas", "Não lidas"), ("lidas", "Lidas"), ("salvas", "Salvas"))
TODOS = "todos"
TIPOS_DO_FILTRO = (("", "Todos os tipos"), ("tela", "Telas novas"), ("botao", "Botões novos"), ("mudanca", "Mudanças"))
NOMES_DOS_MESES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
_MES = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
# A tela da aplicação (/gestao/<app>) não tem nome próprio no registro do Dash.
NOMES_FORA_DO_REGISTRO = {"/gestao/maria": "a tela da Maria"}


def hoje() -> date:
    return datetime.now(FUSO).date()


def chave_do_mes(d: date) -> str:
    return f"{d.year}-{d.month:02d}"


def nome_do_mes(chave: str) -> str:
    """ "2026-12" -> "dezembro de 2026", como o filtro de mês das outras telas."""
    ano, mes = chave.split("-")
    return f"{MESES[int(mes) - 1]} de {ano}"


def meses_do_filtro(agora: date | None = None, todas: tuple[Novidade, ...] = NOVIDADES) -> list[str]:
    """Os meses que têm novidade e o mês atual, mesmo vazio; o mais novo primeiro."""
    return sorted({chave_do_mes(n.quando) for n in todas} | {chave_do_mes(agora or hoje())}, reverse=True)


class Escolha(NamedTuple):
    aba: str = ""  # vazio: Não lidas se houver alguma, senão Lidas
    aberta: str | None = None  # só o clique numa novidade preenche
    mes: str = ""  # vazio: o mês atual; "todos" ou "AAAA-MM"
    tipo: str = ""  # vazio: todos; senão uma chave de TIPOS
    modo: str = ""  # ULTIMAS: a tela Notificações (as 8 mais novas); vazio: a página Todas as novidades

    def mes_escolhido(self, agora: date | None = None) -> str:
        return self.mes or chave_do_mes(agora or hoje())


def de(guardado: Any) -> Escolha:
    if not isinstance(guardado, dict):
        return Escolha()
    aba, aberta, mes, tipo, modo = (guardado.get(k) for k in ("aba", "aberta", "mes", "tipo", "modo"))
    return Escolha(
        aba if aba in dict(ABAS) else "",
        aberta if isinstance(aberta, str) and aberta else None,
        mes if isinstance(mes, str) and (mes == TODOS or _MES.match(mes)) else "",
        tipo if tipo in TIPOS else "",
        ULTIMAS if modo == ULTIMAS else "",
    )


def proxima(guardado: Any, gatilho: Any) -> dict[str, Any]:
    atual = de(guardado)
    if isinstance(gatilho, dict):
        o, v = gatilho.get("o"), str(gatilho.get("v", ""))
        if o == "aba" and v in dict(ABAS):
            atual = atual._replace(aba=v, aberta=None)
        elif o == "abrir" and v:
            atual = atual._replace(aberta=v)
        elif o == "mes" and (v == TODOS or _MES.match(v)):
            atual = atual._replace(mes=v, aberta=None)
        elif o == "tipo" and (v in TIPOS or v == ""):
            atual = atual._replace(tipo=v, aberta=None)
        elif o == "limpar":
            atual = atual._replace(mes="", tipo="", aberta=None)
    return atual._asdict()


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)).casefold()


def bate_com_a_busca(n: Novidade, busca: str) -> bool:
    """Cada palavra da busca aparece no título, no resumo, em onde fica, nos passos ou no tipo."""
    palavras = _sem_acento(busca).split()
    if not palavras:
        return True
    texto = _sem_acento(" ".join((n.titulo, n.resumo, n.onde, n.nome_do_tipo, *n.passos)))
    return all(p in texto for p in palavras)


def filtradas(esc: Escolha, busca: str = "", agora: date | None = None, todas: tuple[Novidade, ...] = NOVIDADES) -> list[Novidade]:
    mes = esc.mes_escolhido(agora)
    return [n for n in todas if (mes == TODOS or chave_do_mes(n.quando) == mes) and (not esc.tipo or n.tipo == esc.tipo) and bate_com_a_busca(n, busca)]


def nao_lidas(marcas: Marcas, todas: tuple[Novidade, ...] | list[Novidade] = NOVIDADES) -> list[Novidade]:
    return [n for n in todas if n.chave not in marcas.lidos]


def da_aba(n: Novidade, aba: str, marcas: Marcas) -> bool:
    if aba == "naolidas":
        return n.chave not in marcas.lidos
    if aba == "salvas":
        return n.chave in marcas.salvos
    return n.chave in marcas.lidos


def lista_e_aberta(
    esc: Escolha, marcas: Marcas, busca: str = "", agora: date | None = None, todas: tuple[Novidade, ...] = NOVIDADES
) -> tuple[list[Novidade], Novidade | None, str]:
    """A lista da aba e a novidade aberta. A aberta pelo clique continua na aba Não lidas depois de
    lida; os filtros de mês e tipo e a busca valem para ela também. Na tela das últimas, as 8 mais novas."""
    if esc.modo == ULTIMAS:
        ultimas = list(todas[:ULTIMAS_NA_TELA])
        return ultimas, next((n for n in ultimas if n.chave == esc.aberta), ultimas[0] if ultimas else None), ""
    base = filtradas(esc, busca, agora, todas)
    aba = esc.aba or ("naolidas" if nao_lidas(marcas, base) else "lidas")
    visiveis = [n for n in base if da_aba(n, aba, marcas) or n.chave == esc.aberta]
    aberta = next((n for n in visiveis if n.chave == esc.aberta), visiveis[0] if visiveis else None)
    return visiveis, aberta, aba


def proxima_nao_lida(visiveis: list[Novidade], aberta: Novidade, marcas: Marcas) -> Novidade | None:
    """A próxima não lida depois da aberta, na lista que está na tela; se acabar, volta ao começo."""
    i = visiveis.index(aberta) if aberta in visiveis else -1
    for n in visiveis[i + 1 :] + visiveis[: max(i, 0)]:
        if n.chave not in marcas.lidos and n.chave != aberta.chave:
            return n
    return None


def destino(n: Novidade, nomes: Callable[[str], str | None] | None = None) -> str | None:
    """O texto do botão que leva à tela da novidade, ou nada quando ela é esta mesma tela."""
    caminho = n.tela.split("?")[0]
    if caminho.startswith("/notificacoes"):
        return None
    nome = (nomes or _nome_no_registro)(caminho) or NOMES_FORA_DO_REGISTRO.get(caminho)
    return f"Ir para {nome}" if nome else "Ir para a tela"


def _nome_no_registro(caminho: str) -> str | None:
    return next((p["name"] for p in dash.page_registry.values() if p.get("path") == caminho), None)


def _data(n: Novidade) -> str:
    return f"{n.quando.day} {NOMES_DOS_MESES[n.quando.month - 1]} {n.quando.year}"


def _botao(tipo: str, o: str, v: str, filhos: Any, classe: str, k: str = "", **extra: Any) -> html.Button:
    """`k` separa dois botões que fazem a mesma coisa na mesma tela (o item da lista e "Próxima não lida", o filtro de
    mês e "Ver todos os meses"): com o id repetido, o Dash não dispara o clique de nenhum dos dois."""
    return html.Button(filhos, id={"tipo": tipo, "o": o, "v": v, "k": k}, n_clicks=0, type="button", className=classe, **extra)


# ── Filtros do topo ──────────────────────────────────────────────────────────


def rotulo_do_mes(esc: Escolha, agora: date | None = None) -> str:
    mes = esc.mes_escolhido(agora)
    return "Todos os meses" if mes == TODOS else nome_do_mes(mes)


def rotulo_do_tipo(esc: Escolha) -> str:
    return dict(TIPOS_DO_FILTRO)[esc.tipo]


def opcoes_do_mes(esc: Escolha, agora: date | None = None) -> list[Any]:
    escolhido = esc.mes_escolhido(agora)
    valores = [*meses_do_filtro(agora), TODOS]
    botoes = [
        _botao(
            CLIQUE,
            "mes",
            v,
            "Todos os meses" if v == TODOS else nome_do_mes(v),
            "regua-atalho" + (" ativo" if v == escolhido else ""),
            **aria(pressed="true" if v == escolhido else "false"),
        )
        for v in valores
    ]
    return [html.Div(botoes, className="regua-atalhos"), html.P("A tela abre sempre no mês atual.", className="regua-dica")]


def opcoes_do_tipo(esc: Escolha) -> list[Any]:
    botoes = [
        _botao(CLIQUE, "tipo", v, nome, "regua-atalho" + (" ativo" if v == esc.tipo else ""), **aria(pressed="true" if v == esc.tipo else "false"))
        for v, nome in TIPOS_DO_FILTRO
    ]
    return [html.Div(botoes, className="regua-atalhos")]


def _filtro(id_: str, simbolo: str, rotulo: str, miolo: list[Any], dica: str) -> html.Details:
    return html.Details(
        [
            html.Summary([icone(simbolo), html.Span(rotulo, id=f"{id_}-rotulo"), icone("abaixo")], className="intervalo-botao regua-botao", title=dica),
            html.Div(
                html.Div(miolo, id=f"{id_}-miolo", className="regua-miolo nov-filtro-miolo"),
                className="intervalo-painel regua-painel",
                role="dialog",
                **aria(label=dica),
            ),
        ],
        id=f"{id_}-caixa",
        className="regua-caixa nov-filtro-caixa",
    )


def filtros_do_topo(esc: Escolha, agora: date | None = None) -> html.Div:
    return html.Div(
        [
            html.Div(
                [
                    html.P("MÊS", className="tela-filtro-rotulo"),
                    _filtro(ID_DO_MES, "calendario", rotulo_do_mes(esc, agora), opcoes_do_mes(esc, agora), "Escolher o mês"),
                ],
                className="tela-filtro",
            ),
            html.Div(
                [html.P("TIPO", className="tela-filtro-rotulo"), _filtro(ID_DO_TIPO, "camadas", rotulo_do_tipo(esc), opcoes_do_tipo(esc), "Escolher o tipo")],
                className="tela-filtro",
            ),
        ],
        className="nov-filtros-topo",
    )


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


def _detalhe(n: Novidade, marcas: Marcas, seguinte: Novidade | None = None) -> list[Any]:
    lida, salva = n.chave in marcas.lidos, n.chave in marcas.salvos
    ir = destino(n)
    return [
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
                        _botao(NOTA, "naolida", n.chave, "Marcar como não lida", "alr-naolida")
                        if lida
                        else _botao(NOTA, "lida", n.chave, "Marcar como lida", "alr-naolida"),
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
        html.Div(
            [
                dcc.Link(ir, href=n.tela, className="alr-tg-entrar nov-ir") if ir else None,
                _botao(CLIQUE, "abrir", seguinte.chave, ["Próxima não lida", icone("seta-direita")], "nov-proxima", k="proxima", title=seguinte.titulo)
                if seguinte
                else None,
            ],
            className="nov-acoes",
        )
        if ir or seguinte
        else None,
    ]


def _vazio_dos_filtros(esc: Escolha, busca: str, agora: date | None) -> list[Any]:
    """Nada passou pelos filtros: diz o porquê e oferece o caminho de volta."""
    mes = esc.mes_escolhido(agora)
    em = "" if mes == TODOS else f" em {nome_do_mes(mes)}"
    botoes: list[Any] = []
    if busca.strip():
        texto = f"Nenhuma novidade com “{busca.strip()}”{em}."
        if mes != TODOS:
            botoes.append(_botao(CLIQUE, "mes", TODOS, "Buscar em todos os meses", "nov-vazio-botao", k="vazio"))
        botoes.append(_botao(CLIQUE, "limpar", "tudo", "Limpar busca e filtros", "nov-vazio-botao", k="vazio"))
    elif esc.tipo:
        texto = f"Nenhuma novidade do tipo {TIPOS[esc.tipo].lower()}{em}."
        if mes != TODOS:
            botoes.append(_botao(CLIQUE, "mes", TODOS, "Ver todos os meses", "nov-vazio-botao", k="vazio"))
        botoes.append(_botao(CLIQUE, "limpar", "tudo", "Limpar busca e filtros", "nov-vazio-botao", k="vazio"))
    else:
        texto = f"Nenhuma novidade{em} ainda."
        botoes.append(_botao(CLIQUE, "mes", TODOS, "Ver todos os meses", "nov-vazio-botao", k="vazio"))
    return [html.P(texto, className="alr-nenhum texto-vazio"), html.Div(botoes, className="nov-vazio-botoes")]


def _classe_do_par(esc: Escolha, aberta: Novidade | None) -> str:
    # No celular a lista e o detalhe ficam um embaixo do outro: a novidade aberta pelo clique vem antes da lista.
    return "quadro alr-solto alr-par nov-par" + (" com-aberta" if esc.aberta and aberta is not None and aberta.chave == esc.aberta else "")


def montar_ultimas(esc: Escolha, marcas: Marcas) -> tuple[list[Any], list[Any], str]:
    """A tela Notificações: as 8 mais novas, sem abas nem filtros, e no fim o link para Todas as novidades,
    como "Todas as mudanças" em Acessos e mudanças."""
    visiveis, aberta, _ = lista_e_aberta(esc, marcas)
    itens: list[Any] = [html.Div([html.H2("Últimas novidades"), html.Span(resumo_do_sino(marcas), className="gov-sub")], className="nov-ultimas-topo")]
    if nao_lidas(marcas):
        itens.append(_botao(NOTA, "todaslidas", "todas", "Marcar todas como lidas", "alr-todas-lidas"))
    if not visiveis:
        itens.append(html.P("Ainda não há novidades.", className="alr-nenhum texto-vazio"))
    itens += [_item(n, n is aberta, marcas) for n in visiveis]
    itens.append(
        html.Div(
            dcc.Link(
                ["Ver todas as novidades", icone("seguir")],
                href=TODAS_AS_NOVIDADES,
                className="ver-historico nov-ver-todas",
                title="Todas as novidades, com filtro de mês e de tipo, busca e as abas",
            ),
            className="nov-ver-todas-linha",
        )
    )
    detalhe = (
        _detalhe(aberta, marcas, proxima_nao_lida(visiveis, aberta, marcas))
        if aberta is not None
        else [html.P("Ainda não há novidades.", className="texto-vazio")]
    )
    return itens, detalhe, _classe_do_par(esc, aberta)


def montar(esc: Escolha, marcas: Marcas, busca: str = "", agora: date | None = None) -> tuple[list[Any], list[Any], str]:
    """A parte da lista que muda (abas e itens), o detalhe e a classe do par lista e detalhe."""
    if esc.modo == ULTIMAS:
        return montar_ultimas(esc, marcas)
    base = filtradas(esc, busca, agora)
    visiveis, aberta, aba = lista_e_aberta(esc, marcas, busca, agora)
    contas = {chave: sum(da_aba(n, chave, marcas) for n in base) for chave, _ in ABAS}
    abas = html.Div(
        [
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
        ],
        className="alr-abas",
        role="tablist",
        **aria(label="Novidades"),
    )
    itens: list[Any] = []
    if nao_lidas(marcas):
        itens.append(_botao(NOTA, "todaslidas", "todas", "Marcar todas como lidas", "alr-todas-lidas"))
    if not base:
        itens.extend(_vazio_dos_filtros(esc, busca, agora))
    elif not visiveis:
        vazio = {"naolidas": "Tudo lido.", "lidas": "Nenhuma novidade lida ainda.", "salvas": "Nenhuma novidade salva. Abra uma e use ☆ para salvar."}
        itens.append(html.P(vazio.get(aba, "Ainda não há novidades."), className="alr-nenhum texto-vazio"))
    # Separada por mês (14/12): o que entrou no Visor em cada mês, útil em "Todos os meses".
    mes = ""
    for n in visiveis:
        if n.mes != mes:
            mes = n.mes
            itens.append(html.H3(mes, className="nov-mes"))
        itens.append(_item(n, n is aberta, marcas))
    detalhe = (
        _detalhe(aberta, marcas, proxima_nao_lida(visiveis, aberta, marcas))
        if aberta is not None
        else [html.P("Escolha uma novidade na lista.", className="texto-vazio")]
    )
    return [abas, *itens], detalhe, _classe_do_par(esc, aberta)


# ── O grupo do Telegram ──────────────────────────────────────────────────────


AVISOS_DO_GRUPO = (
    "Token do Verde: renovação e vencimento.",
    "Verde fora do ar e conversa enviada ao atendimento humano por erro (só produção).",
    "Publicação na produção concluída ou com falha.",
    "Infraestrutura: produção sem tarefa rodando, banco com pouco espaço ou CPU alta, orçamento do ECR.",
    "Versão nova de fluxo registrada.",
    "Terraform diferente da AWS (checagem diária às 8h).",
)
RESUMOS_DO_GRUPO = ("Todo dia às 9h: o dia anterior.", "Todo dia 1º às 10h: o mês anterior.")
COMANDOS_DO_GRUPO = (
    ("/status", "saúde da produção, do banco e do Verde, com a validade do token"),
    ("/hoje", "parcial do dia"),
    ("/ontem", "resumo de ontem"),
    ("/mes", "resumo do mês"),
)


def _bloco_do_grupo(titulo: str, itens: list[Any], dica: str = "") -> html.Div:
    return html.Div(
        [html.H3(titulo, className="nov-tg-bloco-titulo"), html.P(dica, className="nov-tg-dica") if dica else None, html.Ul(itens, className="nov-tg-lista")],
        className="nov-tg-bloco",
    )


def _telegram() -> html.Section:
    """Os alertas das aplicações saíram daqui: chegam no grupo Monitoramento Maria CRC. O link fica fora do código."""
    link = notificacoes.link_do_telegram()
    entrada: Any = (
        html.A("Entrar no grupo do Telegram", href=link, target="_blank", rel="noopener noreferrer", className="alr-tg-entrar")
        if link
        else html.Span("Peça o link de entrada à equipe técnica.", className="alr-sub")
    )
    return html.Section(
        [
            html.Div([html.H2("Grupo do Telegram: Monitoramento Maria CRC")], className="alr-q-topo"),
            html.P(
                "Os alertas das aplicações chegam no grupo da equipe, e não nesta tela. Dados da produção, no horário de Brasília.",
                className="alr-tg-texto",
            ),
            html.Div(
                [
                    _bloco_do_grupo("Avisos", [html.Li(a) for a in AVISOS_DO_GRUPO], "Chegam sozinhos, na hora."),
                    _bloco_do_grupo("Resumos", [html.Li(r) for r in RESUMOS_DO_GRUPO], "Automáticos."),
                    _bloco_do_grupo(
                        "Comandos",
                        [html.Li([html.Code(c), f": {o}."]) for c, o in COMANDOS_DO_GRUPO],
                        "Digite no grupo; a resposta chega como imagem.",
                    ),
                ],
                className="nov-tg-blocos",
            ),
            html.P(
                "Como ler: “voltou ao normal” quer dizer que o problema passou. Os avisos não trazem dado da pessoa atendida, só o protocolo e o motivo.",
                className="nov-tg-como-ler",
            ),
            entrada,
        ],
        className="alr-q alr-tg-quadro",
        **aria(label="Grupo do Telegram: Monitoramento Maria CRC"),
    )


# ── A tela ───────────────────────────────────────────────────────────────────


def _marcas(fresco: bool = False) -> Marcas:
    return notificacoes.guarda().marcas(notificacoes.quem(), fresco=fresco)


def abrir_pelo_endereco(n: str | None, mostradas: tuple[Novidade, ...] = NOVIDADES) -> tuple[Escolha, bool]:
    """`/notificacoes?n=<chave>` (a lista do sino, 14/12): abre a novidade no mês dela e a marca como lida.
    Só vale para as que a página mostra (`mostradas`). Devolve a escolha e se marcou algo agora."""
    novidade = next((x for x in mostradas if x.chave == n), None)
    if novidade is None:
        return Escolha(), False
    pessoa, g = notificacoes.quem(), notificacoes.guarda()
    marcou = novidade.chave not in g.marcas(pessoa, fresco=True).lidos
    if marcou:
        notificacoes.marcar_lidos(g, pessoa, [novidade.chave], [x.chave for x in NOVIDADES])
    return Escolha(aberta=novidade.chave, mes=chave_do_mes(novidade.quando)), marcou


def corpo(guardado: Any, marcas: Marcas | None = None, busca: str = "", agora: date | None = None) -> list[Any]:
    """O par lista e detalhe (com a busca, que não é redesenhada) e, na tela das últimas, o quadro do Telegram.
    Nas últimas a busca existe escondida: o callback da lista lê o campo nas duas páginas."""
    esc = de(guardado)
    ultimas = esc.modo == ULTIMAS
    lista, detalhe, classe = montar(esc, marcas or Marcas(), busca, agora)
    campo = html.Label(
        [
            icone("busca"),
            html.Span("Buscar nas novidades", className="visualmente-oculto"),
            dcc.Input(
                id=BUSCA,
                type="search",
                value=busca,
                placeholder="Buscar nas novidades",
                debounce=0.3,
                autoComplete="off",
                className="nov-busca-campo",
            ),
        ],
        className="nov-busca",
        hidden=ultimas,
    )
    return [
        html.Section(
            [
                html.Div([campo, html.Div(lista, id="notif-lista", className="nov-lista-miolo")], className="alr-lista"),
                html.Article(detalhe, id="notif-detalhe", className="alr-detalhe", **aria(label="Detalhe da novidade")),
            ],
            id="notif-par",
            className=classe,
        ),
        _telegram() if ultimas else None,
    ]


def layout(n: str | None = None, **_: str) -> html.Div:
    """A tela Notificações: as 8 mais novas e "Ver todas as novidades" no fim da lista."""
    esc, marcou = abrir_pelo_endereco(n, NOVIDADES[:ULTIMAS_NA_TELA])
    return montar_pagina(esc._replace(modo=ULTIMAS), marcou)


def layout_todas(n: str | None = None, **_: str) -> html.Div:
    """A página Todas as novidades: MÊS, TIPO, busca e abas, com a volta para as Notificações no alto."""
    esc, marcou = abrir_pelo_endereco(n)
    return montar_pagina(esc, marcou)


def montar_pagina(esc: Escolha, marcou: bool) -> html.Div:
    ultimas = esc.modo == ULTIMAS
    nome = "Novidades do Visor" if ultimas else "Todas as novidades"
    return html.Div(
        [
            # Como Todas as mudanças: a volta para a tela de cima.
            None if ultimas else dcc.Link([icone("voltar"), "Novidades do Visor"], href="/notificacoes", className="hpub-voltar"),
            # Como Custos: o sobretítulo e o nome à esquerda, os filtros à direita (nas últimas, escondidos).
            html.Header(
                [
                    html.Div(
                        html.Div([html.P("VISOR · O QUE MUDOU", className="app-sobretitulo"), html.H1(nome, className="tela-nome")]),
                        className="app-titulo",
                    ),
                    html.Div(filtros_do_topo(esc), hidden=True) if ultimas else filtros_do_topo(esc),
                ],
                className="tela-cabecalho app-cabecalho",
            ),
            html.P(PERGUNTA_DAS_ULTIMAS if ultimas else PERGUNTA, className="tela-pergunta"),
            dcc.Store(id="notif-escolha", data=esc._asdict()),
            dcc.Store(id="notif-marcou", data=0),  # muda a cada salvar, lida, não lida ou todas lidas
            # Muda quando o clique marca uma novidade como lida; aberta pelo sino, já nasce marcada, e o sino conta de novo.
            dcc.Store(id=LIDO, data=time.time() if marcou else 0),
            html.Div(corpo(esc._asdict(), _marcas()), id="notif-corpo", className="tela-corpo flx-corpo alr-corpo"),
        ],
        className="tela tela-larga tela-porapp alr-tela nov-tela" + (" nov-ultimas" if ultimas else " nov-todas"),
    )


dash.register_page(
    "painel.pages.notificacoes_todas",
    path=TODAS_AS_NOVIDADES,
    name="Todas as novidades",
    title="Todas as novidades · Visor Maria",
    layout=layout_todas,
)


@callback(
    Output("notif-lista", "children"),
    Output("notif-detalhe", "children"),
    Output("notif-par", "className"),
    Output(f"{ID_DO_MES}-rotulo", "children"),
    Output(f"{ID_DO_MES}-miolo", "children"),
    Output(f"{ID_DO_TIPO}-rotulo", "children"),
    Output(f"{ID_DO_TIPO}-miolo", "children"),
    Output(LIDO, "data"),
    Input("notif-escolha", "data"),
    Input("notif-marcou", "data"),
    Input(BUSCA, "value"),
    prevent_initial_call=True,
)
def atualizar(guardado: Any, _marcou: Any, busca: Any = "") -> tuple[Any, ...]:
    pessoa, g = notificacoes.quem(), notificacoes.guarda()
    esc, texto = de(guardado), busca if isinstance(busca, str) else ""
    lido: Any = dash.no_update
    # Fresco: a marca pode ter sido gravada pelo outro processo da produção (painel/notificacoes.py).
    g.marcas(pessoa, fresco=True)
    # Só o clique numa novidade marca como lida; aba, filtro e busca não marcam nada.
    if dash.ctx.triggered_id == "notif-escolha" and esc.aberta:
        aberta = lista_e_aberta(esc, g.marcas(pessoa), texto)[1]
        if aberta is not None and aberta.chave == esc.aberta and aberta.chave not in g.marcas(pessoa).lidos:
            notificacoes.marcar_lidos(g, pessoa, [aberta.chave], [n.chave for n in NOVIDADES])
            lido = time.time()
    lista, detalhe, classe = montar(esc, g.marcas(pessoa), texto)
    return lista, detalhe, classe, rotulo_do_mes(esc), opcoes_do_mes(esc), rotulo_do_tipo(esc), opcoes_do_tipo(esc), lido


@callback(
    Output("notif-escolha", "data"),
    Output(BUSCA, "value"),
    Input({"tipo": CLIQUE, "o": ALL, "v": ALL, "k": ALL}, "n_clicks"),
    State("notif-escolha", "data"),
    prevent_initial_call=True,
)
def escolher(_cliques: list[Any], guardado: Any) -> tuple[Any, Any]:
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    # Um botão que acabou de nascer na tela redesenhada também dispara, sem clique.
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    # "Limpar busca e filtros" também esvazia a busca.
    return proxima(guardado, gatilho), "" if gatilho.get("o") == "limpar" else dash.no_update


def aplicar_nota(o: str, v: str) -> None:
    pessoa, g = notificacoes.quem(), notificacoes.guarda()
    chaves = [n.chave for n in NOVIDADES]
    if o == "salvar" and v in chaves:
        notificacoes.alternar_salvo(g, pessoa, v)
    elif o == "lida" and v in chaves:
        notificacoes.marcar_lidos(g, pessoa, [v], chaves)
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
    """Salvar, marcar como lida ou não lida e marcar todas como lidas: grava por pessoa, e o sino conta de novo."""
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    aplicar_nota(str(gatilho.get("o")), str(gatilho.get("v", "")))
    agora = time.time()
    return agora, agora


# Fecha os quadros de MÊS e TIPO depois da escolha, e com clique fora ou Esc (o <details> é do navegador).
dash.clientside_callback(
    """
    function (_escolha) {
      var ids = ["notif-mes-caixa", "notif-tipo-caixa"];
      if (!window.visorNovidades) {
        window.visorNovidades = true;
        document.addEventListener("click", function (ev) {
          ids.forEach(function (id) {
            var caixa = document.getElementById(id);
            if (caixa && caixa.open && !caixa.contains(ev.target)) caixa.removeAttribute("open");
          });
        });
        document.addEventListener("keydown", function (ev) {
          if (ev.key !== "Escape") return;
          ids.forEach(function (id) {
            var caixa = document.getElementById(id);
            if (caixa && caixa.open) { caixa.removeAttribute("open"); var b = caixa.querySelector("summary"); if (b) b.focus(); }
          });
        });
      }
      ids.forEach(function (id) { var caixa = document.getElementById(id); if (caixa) caixa.removeAttribute("open"); });
      return window.dash_clientside.no_update;
    }
    """,
    Output(f"{ID_DO_MES}-caixa", "className"),
    Input("notif-escolha", "data"),
)


ULTIMAS_NO_SINO = 5


def lista_do_sino(marcas: Marcas, todas: tuple[Novidade, ...] = NOVIDADES) -> list[Any]:
    """As últimas novidades no quadro do sino (14/12): a mais nova primeiro, a não lida com o ponto e em negrito.
    Cada uma abre a novidade nas Notificações (`?n=`), o que a marca como lida."""
    itens: list[Any] = []
    for n in todas[:ULTIMAS_NO_SINO]:
        lida = n.chave in marcas.lidos
        itens.append(
            dcc.Link(
                [
                    html.Span(className="menu-sino-ponto", title="Não lida") if not lida else html.Span(className="menu-sino-ponto vazio"),
                    html.Span(
                        [
                            html.Span(n.titulo, className="menu-sino-titulo"),
                            html.Span(f"{n.nome_do_tipo} · {_data(n)}", className="menu-sino-quando"),
                        ],
                        className="menu-sino-texto",
                    ),
                ],
                href=f"/notificacoes?n={n.chave}",
                className="menu-sino-item" + ("" if lida else " nao-lida"),
                title=n.titulo if lida else f"Não lida: {n.titulo}",
            )
        )
    return itens or [html.P("Ainda não há novidades.", className="menu-sino-vazio")]


def resumo_do_sino(marcas: Marcas, todas: tuple[Novidade, ...] = NOVIDADES) -> str:
    n = len(nao_lidas(marcas, todas))
    return "Tudo lido" if n == 0 else ("1 não lida" if n == 1 else f"{n} não lidas")


@callback(
    Output("menu-alertas-n", "children"),
    Output("menu-alertas-n", "hidden"),
    Output("menu-sino-lista", "children"),
    Output("menu-sino-resumo", "children"),
    Input("relogio", "n_intervals"),
    Input(VERSAO, "data"),
    Input({"tipo": "notif-lido", "k": ALL}, "data"),
)
def contar_no_menu(_: int | None, _versao: Any, _lido: Any = None) -> tuple[str, bool, list[Any], str]:
    """O número no sino do menu (as novidades do Visor que a pessoa ainda não abriu) e as últimas no quadro dele.
    No relógio vale a leitura guardada; depois de uma marca, lê fresco (a marca pode ter ido pelo outro processo)."""
    try:
        gatilho = dash.ctx.triggered_id
    except dash.exceptions.MissingCallbackContextException:
        gatilho = None
    marcas = _marcas(fresco=gatilho not in (None, "relogio"))
    n = len(nao_lidas(marcas))
    return str(n), n == 0, lista_do_sino(marcas), resumo_do_sino(marcas)
