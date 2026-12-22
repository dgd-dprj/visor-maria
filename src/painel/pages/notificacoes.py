"""Novidades do Visor (14/12, unida em 18/12): as novidades do próprio Visor, e não os alertas das aplicações.

Decisão de 14/12: as Notificações falam só do Visor (tela nova, botão novo, mudança no jeito de usar), cada uma com o
passo a passo e a foto. Os alertas das aplicações (credencial, banco, alarmes) chegam pelo grupo da equipe no Telegram;
o cálculo deles mora em painel/alertas.py, para o conector de IA.

Desde 18/12 (issue #114) há uma página só, /notificacoes, no lugar da lista com o painel e da tabela Todas as novidades
(/notificacoes/todas agora redireciona para cá). Como no Outlook, a pessoa escolhe como ver:
- os filtros (mês e tipo no alto, as abas Todas, Não lidas, Lidas e Salvas, a busca) dizem O QUE aparece;
- o menu Exibir diz COMO aparece: o painel de leitura (à direita, embaixo ou desligado), a densidade (confortável ou
  compacta), o agrupamento (data, tipo, aplicação ou nenhum), a ordem e as colunas. Fica guardado no navegador da pessoa
  (`dcc.Store` local) e "Restaurar padrão" volta ao começo;
- com o painel desligado, a novidade abre numa página só dela, /notificacoes/<chave> (a chave é fixa e única, escrita em
  banco do Visor, issue #118), com ← Voltar para a lista; o endereço pode ser compartilhado.

O sino da barra do topo continua abrindo as 20 últimas (`?n=<chave>` abre e marca a novidade).
Lido e salvo ficam guardados por pessoa e valem em qualquer computador (painel/notificacoes.py).
Só abrir uma novidade a marca como lida; filtrar, ordenar e mudar o Exibir não marcam nada.
O endereço antigo, /alertas, também abre esta página.
"""

from __future__ import annotations

import re
import time
import unicodedata
from collections.abc import Callable, Sequence
from datetime import date, datetime
from typing import Any, NamedTuple

import dash
from dash import ALL, Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import notificacoes, novidades
from painel.componentes.administracao import quem_ve
from painel.componentes.anuncio import anuncio, eh_anuncio
from painel.componentes.blocos import aria, icone
from painel.componentes.cabecalho import cabecalho_da_tela
from painel.dados.banco import BancoIndisponivel
from painel.dados.modelo import FUSO
from painel.notificacoes import Marcas
from painel.novidades import MESES, TIPOS, Novidade
from painel.novidades_ia import revisao, tela_de_revisao

PAGINA = "/notificacoes"
dash.register_page(
    __name__,
    path=PAGINA,
    name="Notificações",
    title="Novidades do Visor · Visor Maria",
    redirect_from=["/alertas", "/notificacoes/todas"],
)

dash.register_page(
    "painel.pages.notificacao",
    path_template="/notificacoes/<chave>",
    name="Novidade",
    title="Novidade · Visor Maria",
    layout=lambda chave=None, **_: layout_da_novidade(chave),
)

CLIQUE = "notif-clique"  # a novidade aberta (lista, tabela ou "Próxima não lida")
NOTA = "notif-nota"  # salvar, lida, não lida e todas lidas
VERSAO = "notificacoes-versao"  # no menu: muda a cada marca, e o sino conta de novo
# A tela avisa o sino por um id com padrão: fora desta tela ele não existe, e o ALL do sino aceita a falta.
LIDO = {"tipo": "notif-lido", "k": "tela"}

DESCRICAO = "Todas as novidades do Visor, desde {desde}. Escolha como ver em Exibir."
NOMES_DOS_MESES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
_MES = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
# A tela da aplicação (/gestao/<app>) não tem nome próprio no registro do Dash.
NOMES_FORA_DO_REGISTRO = {"/gestao/maria": "a tela da Maria"}

EXIBIR = "nov-exibir"  # o que a pessoa escolheu em Exibir (guardado no navegador)
FILTRO = "nov-filtro"  # mês, tipo, situação e página (só nesta visita)
CLIQUE_DA_TABELA = "nvt-clique"  # os cliques dos filtros, do Exibir e da lista
BUSCA = "nov-busca"
ID_DO_MES, ID_DO_TIPO = "nov-mes", "nov-tipo"
CAMPO_DA_PAGINA = "nov-pagina-campo"


def hoje() -> date:
    return datetime.now(FUSO).date()


def chave_do_mes(d: date) -> str:
    return f"{d.year}-{d.month:02d}"


def nome_do_mes(chave: str) -> str:
    """ "2026-12" -> "dezembro de 2026", como o filtro de mês das outras telas."""
    ano, mes = chave.split("-")
    return f"{MESES[int(mes) - 1]} de {ano}"


AVISO_SEM_BANCO = "Não consegui ler as novidades agora. Tente de novo em instantes."
_banco_fora = False


def _todas(todas: Sequence[Novidade] | None = None) -> Sequence[Novidade]:
    """As novidades publicadas, lidas do banco (issue #118). Com o banco fora do ar, a lista vem vazia e a tela avisa."""
    global _banco_fora
    if todas is not None:
        return todas
    try:
        lidas = novidades.todas()
        if quem_ve().administracao:
            lidas = _com_os_a_revisar(lidas, revisao.para_revisar())
        else:
            lidas = tuple(n for n in lidas if not n.so_administracao)  # a novidade apenas da administração não chega à equipe
    except BancoIndisponivel:
        _banco_fora = True
        return ()
    _banco_fora = False
    return lidas


def _com_os_a_revisar(publicadas: Sequence[Novidade], a_revisar: Sequence[Novidade]) -> tuple[Novidade, ...]:
    """Para a administração, os rascunhos e as revisadas entram junto das novidades, a mais nova primeiro e, no mesmo dia, antes das publicadas."""
    return tuple(sorted([*a_revisar, *publicadas], key=lambda n: (n.quando, n.a_revisar), reverse=True))


def _lida(n: Novidade, marcas: Marcas) -> bool:
    """Uma novidade a revisar nunca conta como lida: o aviso fica até ela ser publicada ou rejeitada."""
    return not n.a_revisar and n.chave in marcas.lidos


def meses_do_filtro(todas: Sequence[Novidade] | None = None) -> list[str]:
    """Os meses que têm novidade, o mais novo primeiro."""
    todas = _todas(todas)
    return sorted({chave_do_mes(n.quando) for n in todas}, reverse=True)


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)).casefold()


def bate_com_a_busca(n: Novidade, busca: str) -> bool:
    """Cada palavra da busca aparece no título, no resumo, em onde fica, nos passos ou no tipo."""
    palavras = _sem_acento(busca).split()
    if not palavras:
        return True
    texto = _sem_acento(" ".join((n.titulo, n.resumo, n.onde, n.nome_do_tipo, *n.passos)))
    return all(p in texto for p in palavras)


def nao_lidas(marcas: Marcas, todas: Sequence[Novidade] | None = None) -> list[Novidade]:
    todas = _todas(todas)
    return [n for n in todas if not _lida(n, marcas)]


def destino(n: Novidade, nomes: Callable[[str], str | None] | None = None) -> str | None:
    """O texto do botão que leva à tela da novidade, ou nada quando ela é a própria Notificações."""
    caminho = n.tela.split("?")[0]
    if caminho.startswith("/notificacoes"):
        return None
    nome = (nomes or _nome_no_registro)(caminho) or NOMES_FORA_DO_REGISTRO.get(caminho)
    return f"Ir para {nome}" if nome else "Ir para a tela"


def _nome_no_registro(caminho: str) -> str | None:
    return next((p["name"] for p in dash.page_registry.values() if p.get("path") == caminho), None)


def _data(n: Novidade) -> str:
    return f"{n.quando.day} {NOMES_DOS_MESES[n.quando.month - 1]} {n.quando.year}"


def ha_quanto(d: date, agora: date | None = None) -> str:
    """Como a coluna de entrada da MarIA: "hoje", "ontem", "há 3 dias", "há 1 mês"."""
    dias = ((agora or hoje()) - d).days
    if dias <= 0:
        return "hoje"
    if dias == 1:
        return "ontem"
    if dias < 30:
        return f"há {dias} dias"
    if dias < 365:
        meses = dias // 30
        return "há 1 mês" if meses == 1 else f"há {meses} meses"
    anos = dias // 365
    return "há 1 ano" if anos == 1 else f"há {anos} anos"


def _botao(tipo: str, o: str, v: str, filhos: Any, classe: str, k: str = "", **extra: Any) -> html.Button:
    """`k` separa dois botões que fazem a mesma coisa na mesma tela (o item da lista e "Próxima não lida", o
    marcar do detalhe e o da tabela): com o id repetido, o Dash não dispara o clique de nenhum dos dois."""
    return html.Button(filhos, id={"tipo": tipo, "o": o, "v": v, "k": k}, n_clicks=0, type="button", className=classe, **extra)


def _atalho_da_fila() -> list[Any] | None:
    """Só para a administração: o caminho para a fila de revisão, com quantas esperam (rascunhos e revisadas). Sem o item do menu."""
    if not quem_ve().administracao:
        return None
    try:
        quantas = revisao.pendentes()
    except BancoIndisponivel:
        quantas = 0
    return [
        dcc.Link(
            ["Fila de revisão", html.Span(str(quantas), className="menu-contador") if quantas else None],
            href="/novidades-para-revisar",
            className="alr-naolida nov-fila-de-revisao",
            title="Os rascunhos a revisar e as revisadas a publicar",
        )
    ]


def _link_da_novidade(n: Novidade) -> str:
    """O endereço próprio da novidade (/notificacoes/<chave>): a chave é fixa e única, então o link dura e pode ser compartilhado.
    A que ainda espera revisão leva à tela de revisão."""
    return f"{PAGINA}/{n.chave}/revisao" if n.a_revisar else f"{PAGINA}/{n.chave}"


def _tag(n: Novidade) -> html.Span | None:
    """A tag Revisar ou Publicar, só nas que esperam a administração."""
    if n.a_revisar:
        return html.Span(n.tag_da_revisao, className=f"nov-tag-revisar {n.status}", title="Espera a revisão da administração")
    return None


def _tag_do_publico(n: Novidade) -> html.Span | None:
    """ "Apenas administração" nas novidades que a equipe não vê (quem vê esta lista é a administração)."""
    return html.Span("Apenas administração", className="nov-tag-adm", title="A equipe não vê esta novidade") if n.so_administracao else None


# ── Como ver: o menu Exibir ──────────────────────────────────────────────────

PAINEIS = (("direita", "À direita"), ("embaixo", "Embaixo"), ("desligado", "Desligado"))
DENSIDADES = (("confortavel", "Confortável (título, resumo e data)"), ("compacta", "Compacta (uma linha por novidade)"))
AGRUPAMENTOS = (("data", "Data"), ("tipo", "Tipo"), ("aplicacao", "Aplicação"), ("publico", "Quem vê"), ("nenhum", "Nenhum"))
CAMPOS_DA_ORDEM = (("data", "Data"), ("titulo", "Título"), ("tipo", "Tipo"), ("aplicacao", "Aplicação"))
ORDEM_PADRAO = {"data": "data-desc", "titulo": "titulo-asc", "tipo": "tipo-asc", "aplicacao": "aplicacao-asc"}  # o primeiro clique numa coluna
ORDENS = ("data-desc", "data-asc", "titulo-asc", "titulo-desc", "tipo-asc", "tipo-desc", "aplicacao-asc", "aplicacao-desc")
# O que o clique faz no Exibir; o resto dos cliques (mês, tipo, situação, página, limpar) é filtro.
DO_EXIBIR = ("painel", "densidade", "agrupar", "ordem", "resumo", "colunas", "ponto", "restaurar")
LINHAS_POR_PAGINA = 10  # só com o painel desligado (15/12, pedido da Nicole: a pessoa digita a página)
COLUNAS = 5
# Cada aplicação com a sua cor, diferente da cor do tipo (verde): Maria em dourado, Visor em branco, todas em cinza.
CHIP_DA_APLICACAO = {"Maria": "alr-chip-ouro", "Visor": "nvt-app-visor", "Todas as aplicações": "alr-chip-cinza"}


# A badge da aplicação na lista: Maria em dourado claro, Visor e todas as aplicações em branco com borda.
CHIP_DO_ITEM = {"Maria": "nov-app-maria"}


class Exibir(NamedTuple):
    painel: str = "direita"  # direita, embaixo ou desligado
    densidade: str = "confortavel"
    agrupar: str = "data"
    ordem: str = "data-desc"
    resumo: bool = True  # a frase da novidade embaixo do título
    colunas: bool = True  # Tipo e Aplicação nas linhas em tabela
    ponto: bool = True  # a bolinha de não lida


def de_exibir(guardado: Any) -> Exibir:
    """Lê o que está guardado no navegador; o que vier estragado volta ao padrão."""
    padrao = Exibir()
    if not isinstance(guardado, dict):
        return padrao

    def um(nome: str, validos: Any) -> str:
        valor = guardado.get(nome)
        return valor if isinstance(valor, str) and valor in validos else str(getattr(padrao, nome))

    def sim(nome: str) -> bool:
        valor = guardado.get(nome)
        return valor if isinstance(valor, bool) else bool(getattr(padrao, nome))

    return Exibir(
        um("painel", dict(PAINEIS)),
        um("densidade", dict(DENSIDADES)),
        um("agrupar", dict(AGRUPAMENTOS)),
        um("ordem", ORDENS),
        sim("resumo"),
        sim("colunas"),
        sim("ponto"),
    )


def proximo_exibir(guardado: Any, gatilho: Any) -> dict[str, Any]:
    ex = de_exibir(guardado)
    if isinstance(gatilho, dict):
        o, v = gatilho.get("o"), str(gatilho.get("v", ""))
        if o == "painel" and v in dict(PAINEIS):
            ex = ex._replace(painel=v)
        elif o == "densidade" and v in dict(DENSIDADES):
            ex = ex._replace(densidade=v)
        elif o == "agrupar" and v in dict(AGRUPAMENTOS):
            ex = ex._replace(agrupar=v)
        elif o == "ordem" and v in ORDEM_PADRAO:
            campo, sentido = ex.ordem.split("-")
            ex = ex._replace(ordem=f"{v}-{'asc' if sentido == 'desc' else 'desc'}" if campo == v else ORDEM_PADRAO[v])
        elif o == "resumo":
            ex = ex._replace(resumo=not ex.resumo)
        elif o == "colunas":
            ex = ex._replace(colunas=not ex.colunas)
        elif o == "ponto":
            ex = ex._replace(ponto=not ex.ponto)
        elif o == "restaurar":
            ex = Exibir()
    return ex._asdict()


def descricao_do_exibir(ex: Exibir) -> str:
    """ "agrupadas por data · mais recentes primeiro": o que a lista está fazendo, escrito embaixo das abas."""
    campo, sentido = ex.ordem.split("-")
    ordem = {
        "data": "mais recentes primeiro" if sentido == "desc" else "mais antigas primeiro",
        "titulo": "título de A a Z" if sentido == "asc" else "título de Z a A",
        "tipo": "tipo de A a Z" if sentido == "asc" else "tipo de Z a A",
        "aplicacao": "aplicação de A a Z" if sentido == "asc" else "aplicação de Z a A",
    }[campo]
    agrupar = "sem agrupar" if ex.agrupar == "nenhum" else f"agrupadas por {dict(AGRUPAMENTOS)[ex.agrupar].lower()}"
    return f"{agrupar} · {ordem}"


def _opcao(o: str, v: str, rotulo: Any, ligado: bool, classe: str = "nov-exibir-opcao") -> html.Button:
    return _botao(CLIQUE_DA_TABELA, o, v, rotulo, classe + (" ativo" if ligado else ""), **aria(pressed="true" if ligado else "false"))


def _marca(o: str, rotulo: str, ligado: bool) -> html.Button:
    return _botao(
        CLIQUE_DA_TABELA,
        o,
        "alternar",
        [html.Span("✓" if ligado else "", className="nov-exibir-caixinha"), rotulo],
        "nov-exibir-marca" + (" ativo" if ligado else ""),
        role="checkbox",
        **{"aria-checked": "true" if ligado else "false"},
    )


def opcoes_do_exibir(ex: Exibir) -> list[Any]:
    """O miolo do menu Exibir: painel de leitura, densidade, agrupar, ordenar, mostrar e restaurar o padrão."""
    atual, sentido = ex.ordem.split("-")
    return [
        html.Div(
            [
                html.Span("PAINEL DE LEITURA", className="nov-exibir-rotulo"),
                html.Div(
                    [
                        _botao(
                            CLIQUE_DA_TABELA,
                            "painel",
                            v,
                            [html.Span(html.Span(), className=f"nov-miniatura nov-miniatura-{v}"), html.Span(nome)],
                            "nov-exibir-escolha" + (" ativo" if v == ex.painel else ""),
                            **aria(pressed="true" if v == ex.painel else "false"),
                        )
                        for v, nome in PAINEIS
                    ],
                    className="nov-exibir-paineis",
                ),
            ],
            className="nov-exibir-bloco",
        ),
        html.Div(
            [
                html.Span("DENSIDADE", className="nov-exibir-rotulo"),
                *[_opcao("densidade", v, nome, v == ex.densidade, "nov-exibir-radio") for v, nome in DENSIDADES],
            ],
            className="nov-exibir-bloco",
        ),
        html.Div(
            [
                html.Span("AGRUPAR POR", className="nov-exibir-rotulo"),
                html.Div([_opcao("agrupar", v, nome, v == ex.agrupar, "nov-exibir-pilula") for v, nome in AGRUPAMENTOS], className="nov-exibir-pilulas"),
            ],
            className="nov-exibir-bloco",
        ),
        html.Div(
            [
                html.Span("ORDENAR POR", className="nov-exibir-rotulo"),
                html.Div(
                    [
                        _opcao(
                            "ordem",
                            v,
                            [nome, html.Span(("↓" if sentido == "desc" else "↑") if v == atual else "", className="nvt-seta ativa")],
                            v == atual,
                            "nov-exibir-pilula",
                        )
                        for v, nome in CAMPOS_DA_ORDEM
                    ],
                    className="nov-exibir-pilulas",
                ),
                html.Span("Clique de novo no mesmo campo para inverter.", className="nov-exibir-dica"),
            ],
            className="nov-exibir-bloco",
        ),
        html.Div(
            [
                html.Span("MOSTRAR", className="nov-exibir-rotulo"),
                _marca("resumo", "Resumo da novidade", ex.resumo),
                _marca("colunas", "Colunas Tipo e Aplicação (na lista em tabela)", ex.colunas),
                _marca("ponto", "Bolinha de não lida", ex.ponto),
            ],
            className="nov-exibir-bloco",
        ),
        html.Div([_botao(CLIQUE_DA_TABELA, "restaurar", "padrao", "Restaurar padrão", "nov-exibir-restaurar")], className="nov-exibir-rodape"),
    ]


def _menu_exibir(ex: Exibir) -> html.Details:
    return html.Details(
        [
            html.Summary([icone("ajustes"), html.Span("Exibir"), icone("abaixo")], className="nov-exibir-botao", title="Como ver as novidades"),
            html.Div(
                html.Div(opcoes_do_exibir(ex), id=f"{EXIBIR}-miolo", className="nov-exibir-miolo"),
                className="nov-exibir-painel",
                role="dialog",
                **aria(label="Como ver as novidades"),
            ),
        ],
        id=f"{EXIBIR}-caixa",
        className="nov-exibir-caixa",
    )


# ── O que ver: filtros, busca, abas ──────────────────────────────────────────

SITUACOES = (("", "Todas"), ("naolidas", "Não lidas"), ("lidas", "Lidas"), ("salvas", "Salvas"))
# Ícones do Lucide (lucide.dev), desenhados em painel.css como os demais.
ICONE_DA_SITUACAO = {"": "caixa", "naolidas": "envelope", "lidas": "envelope-aberto", "salvas": "marcador"}
TIPOS_DO_FILTRO = (("", "Todos os tipos"), ("tela", "Telas novas"), ("botao", "Botões novos"), ("mudanca", "Mudanças"))
# Trocar o filtro ou a situação volta para a primeira página; trocar de página, não.
MUDAM_A_PAGINA = ("situacao", "tipo", "mes", "limpar")


class Filtro(NamedTuple):
    situacao: str = ""  # vazio: todas
    tipo: str = ""  # vazio: todos
    mes: str = ""  # vazio: todos os meses; senão "AAAA-MM"
    pagina: int = 1  # a página da lista em tabela (painel desligado), a partir de 1


def de_filtro(guardado: Any) -> Filtro:
    if not isinstance(guardado, dict):
        return Filtro()
    situacao, tipo, mes, pagina = (guardado.get(k) for k in ("situacao", "tipo", "mes", "pagina"))
    return Filtro(
        situacao if situacao in dict(SITUACOES) else "",
        tipo if tipo in dict(TIPOS_DO_FILTRO) else "",
        mes if isinstance(mes, str) and _MES.match(mes) else "",
        pagina if isinstance(pagina, int) and pagina >= 1 else 1,
    )


def proximo_filtro(guardado: Any, gatilho: Any) -> dict[str, Any]:
    f = de_filtro(guardado)
    if isinstance(gatilho, dict):
        o, v = gatilho.get("o"), str(gatilho.get("v", ""))
        if o == "situacao" and v in dict(SITUACOES):
            f = f._replace(situacao=v)
        elif o == "tipo" and v in dict(TIPOS_DO_FILTRO):
            f = f._replace(tipo=v)
        elif o == "mes" and (v == "" or _MES.match(v)):
            f = f._replace(mes=v)
        elif o == "limpar":
            f = Filtro()
        elif o == "pagina" and v.isdigit():
            f = f._replace(pagina=max(1, int(v)))
        if o in MUDAM_A_PAGINA or o in DO_EXIBIR:
            f = f._replace(pagina=1)
    return f._asdict()


def da_situacao(n: Novidade, situacao: str, marcas: Marcas) -> bool:
    if situacao == "naolidas":
        return not _lida(n, marcas)
    if situacao == "lidas":
        return _lida(n, marcas)
    if situacao == "salvas":
        return n.chave in marcas.salvos
    return True


def _do_mes_e_da_busca(f: Filtro, busca: str, todas: Sequence[Novidade]) -> list[Novidade]:
    return [n for n in todas if (not f.mes or chave_do_mes(n.quando) == f.mes) and bate_com_a_busca(n, busca)]


def linhas_da_lista(f: Filtro, ex: Exibir, marcas: Marcas, busca: str = "", todas: Sequence[Novidade] | None = None) -> list[Novidade]:
    """As novidades que aparecem, filtradas e na ordem escolhida em Exibir."""
    todas = _todas(todas)
    linhas = [n for n in _do_mes_e_da_busca(f, busca, todas) if (not f.tipo or n.tipo == f.tipo) and da_situacao(n, f.situacao, marcas)]
    campo, sentido = ex.ordem.split("-")
    # A lista já vem da mais nova para a mais antiga: a ordenação estável mantém a ordem dentro do mesmo dia.
    if campo == "titulo":
        linhas.sort(key=lambda n: _sem_acento(n.titulo), reverse=sentido == "desc")
    elif campo == "tipo":
        linhas.sort(key=lambda n: _sem_acento(TIPOS[n.tipo]), reverse=sentido == "desc")
    elif campo == "aplicacao":
        linhas.sort(key=lambda n: _sem_acento(n.nome_da_aplicacao), reverse=sentido == "desc")
    else:
        linhas.sort(key=lambda n: n.quando, reverse=sentido == "desc")
    return linhas


def contagens(f: Filtro, marcas: Marcas, busca: str = "", todas: Sequence[Novidade] | None = None) -> tuple[dict[str, int], dict[str, int]]:
    """Quantas há em cada situação (dentro do tipo escolhido) e em cada tipo (dentro da situação escolhida),
    sempre no mês e na busca: o número diz o que aparece ao clicar."""
    todas = _todas(todas)
    base = _do_mes_e_da_busca(f, busca, todas)
    do_tipo = [n for n in base if not f.tipo or n.tipo == f.tipo]
    da_escolhida = [n for n in base if da_situacao(n, f.situacao, marcas)]
    por_situacao = {v: sum(da_situacao(n, v, marcas) for n in do_tipo) for v, _ in SITUACOES}
    por_tipo = {v: sum(1 for n in da_escolhida if not v or n.tipo == v) for v, _ in TIPOS_DO_FILTRO}
    return por_situacao, por_tipo


def nome_do_grupo(n: Novidade, modo: str, agora: date | None = None) -> str:
    """O título do grupo da novidade: "Hoje · 15/12", "Ontem · 14/12", "Últimos 7 dias", o mês, o tipo ou a aplicação."""
    if modo == "tipo":
        return n.nome_do_tipo
    if modo == "aplicacao":
        return n.nome_da_aplicacao
    if modo == "publico":
        return n.nome_do_publico
    if modo != "data":
        return ""
    dias = ((agora or hoje()) - n.quando).days
    dia = f"{n.quando.day:02d}/{n.quando.month:02d}"
    if dias <= 0:
        return f"Hoje · {dia}"
    if dias == 1:
        return f"Ontem · {dia}"
    if dias < 7:
        return "Últimos 7 dias"
    return nome_do_mes(chave_do_mes(n.quando)).capitalize()


def agrupar(linhas: list[Novidade], modo: str, agora: date | None = None) -> list[tuple[str, list[Novidade]]]:
    """Os grupos na ordem em que aparecem; sem agrupar, um grupo só e sem título."""
    grupos: dict[str, list[Novidade]] = {}
    for n in linhas:
        grupos.setdefault(nome_do_grupo(n, modo, agora), []).append(n)
    return list(grupos.items())


def rotulo_do_mes(f: Filtro) -> str:
    return nome_do_mes(f.mes).capitalize() if f.mes else "Todos os meses"


def opcoes_do_mes(f: Filtro, todas: Sequence[Novidade] | None = None) -> list[Any]:
    todas = _todas(todas)
    botoes = [
        _botao(
            CLIQUE_DA_TABELA,
            "mes",
            v,
            nome_do_mes(v).capitalize() if v else "Todos os meses",
            "regua-atalho" + (" ativo" if v == f.mes else ""),
            **aria(pressed="true" if v == f.mes else "false"),
        )
        for v in ("", *meses_do_filtro(todas))
    ]
    return [html.Div(botoes, className="regua-atalhos")]


def _filtro_do_mes(f: Filtro) -> html.Details:
    return html.Details(
        [
            html.Summary(
                [icone("calendario"), html.Span(rotulo_do_mes(f), id=f"{ID_DO_MES}-rotulo"), icone("abaixo")],
                className="intervalo-botao regua-botao",
                title="Filtrar por mês",
            ),
            html.Div(
                html.Div(opcoes_do_mes(f), id=f"{ID_DO_MES}-miolo", className="regua-miolo nov-filtro-miolo"),
                className="intervalo-painel regua-painel",
                role="dialog",
                **aria(label="Filtrar por mês"),
            ),
        ],
        id=f"{ID_DO_MES}-caixa",
        className="regua-caixa nov-filtro-caixa nvt-mes-caixa",
    )


def seletor_da_situacao(f: Filtro, por_situacao: dict[str, int]) -> html.Div:
    """As abas Todas, Não lidas, Lidas e Salvas, num seletor segmentado, cada uma com o número; a escolhida fica em branco."""
    return html.Div(
        [
            _botao(
                CLIQUE_DA_TABELA,
                "situacao",
                v,
                [icone(ICONE_DA_SITUACAO[v]), html.Span(nome), html.Span(str(por_situacao[v]), className="nvt-n")],
                "nvt-segmento" + (" ativo" if v == f.situacao else ""),
                **aria(pressed="true" if v == f.situacao else "false"),
            )
            for v, nome in SITUACOES
        ],
        className="nvt-segmentos",
        role="group",
        **aria(label="Situação"),
    )


def rotulo_do_tipo(f: Filtro) -> str:
    return dict(TIPOS_DO_FILTRO)[f.tipo]


def opcoes_do_tipo(f: Filtro, por_tipo: dict[str, int]) -> list[Any]:
    botoes = [
        _botao(
            CLIQUE_DA_TABELA,
            "tipo",
            v,
            [nome, html.Span(str(por_tipo[v]), className="nvt-n")],
            "regua-atalho nvt-tipo-opcao" + (" ativo" if v == f.tipo else ""),
            **aria(pressed="true" if v == f.tipo else "false"),
        )
        for v, nome in TIPOS_DO_FILTRO
    ]
    return [html.Div(botoes, className="regua-atalhos")]


def _filtro_do_tipo(f: Filtro, por_tipo: dict[str, int]) -> html.Details:
    """O botão de lista do tipo, ao lado do mês, com quantas novidades há de cada tipo."""
    return html.Details(
        [
            html.Summary(
                [icone("camadas"), html.Span(rotulo_do_tipo(f), id=f"{ID_DO_TIPO}-rotulo"), icone("abaixo")],
                className="intervalo-botao regua-botao",
                title="Filtrar por tipo",
            ),
            html.Div(
                html.Div(opcoes_do_tipo(f, por_tipo), id=f"{ID_DO_TIPO}-miolo", className="regua-miolo nov-filtro-miolo"),
                className="intervalo-painel regua-painel",
                role="dialog",
                **aria(label="Filtrar por tipo"),
            ),
        ],
        id=f"{ID_DO_TIPO}-caixa",
        className="regua-caixa nov-filtro-caixa nvt-tipo-caixa",
    )


# ── A lista (painel à direita) ───────────────────────────────────────────────


class Escolha(NamedTuple):
    aberta: str | None = None  # a novidade aberta; vazio: a primeira da lista (com o painel ligado)


def de(guardado: Any) -> Escolha:
    aberta = guardado.get("aberta") if isinstance(guardado, dict) else None
    return Escolha(aberta if isinstance(aberta, str) and aberta else None)


def proxima(guardado: Any, gatilho: Any) -> dict[str, Any]:
    atual = de(guardado)
    if isinstance(gatilho, dict) and gatilho.get("o") == "abrir" and gatilho.get("v"):
        atual = atual._replace(aberta=str(gatilho["v"]))
    return atual._asdict()


def aberta_da_lista(esc: Escolha, visiveis: list[Novidade], ex: Exibir) -> Novidade | None:
    """A novidade aberta: a escolhida (no sino, na lista ou na tabela), mesmo que o filtro a esconda; sem escolha, a primeira
    da lista, mas só com o painel ligado (desligado, só abre pelo clique)."""
    escolhida = next((n for n in _todas() if n.chave == esc.aberta), None)
    if escolhida is not None:
        return escolhida
    primeira = next((n for n in visiveis if not n.a_revisar), None)  # o painel abre uma publicada, nunca um rascunho
    return primeira if ex.painel != "desligado" else None


def proxima_nao_lida(visiveis: list[Novidade], aberta: Novidade, marcas: Marcas) -> Novidade | None:
    """A próxima não lida depois da aberta, na lista que está na tela; se acabar, volta ao começo."""
    i = visiveis.index(aberta) if aberta in visiveis else -1
    for n in visiveis[i + 1 :] + visiveis[: max(i, 0)]:
        if not _lida(n, marcas) and n.chave != aberta.chave:
            return n
    return None


def _ponto(lida: bool, ex: Exibir) -> html.Span | None:
    return html.Span(className="alr-item-ponto" + (" lida" if lida else ""), title="Lida" if lida else "Não lida") if ex.ponto else None


def _item(n: Novidade, aberta: bool, marcas: Marcas, ex: Exibir) -> Any:
    lida, salva = _lida(n, marcas), n.chave in marcas.salvos
    rotulo = n.titulo if lida else f"Não lida: {n.titulo}"
    compacta = ex.densidade == "compacta"
    filhos = [
        html.Span(className="alr-item-barra nov-item-barra"),
        html.Span(
            [
                html.Span(
                    [
                        _ponto(lida, ex),
                        _tag(n),
                        _tag_do_publico(n),
                        html.Span(n.nome_do_tipo, className="alr-item-sit nov-tipo") if not compacta else None,
                        html.Span(n.nome_da_aplicacao, className="alr-item-sit nov-app " + CHIP_DO_ITEM.get(n.nome_da_aplicacao, "")) if not compacta else None,
                        html.Span("★", className="alr-item-salvo", title="Salva") if salva else None,
                        html.Span(_data(n), className="nov-item-data") if compacta else None,
                    ],
                    className="alr-item-linha",
                ),
                html.Strong(n.titulo),
                html.Span(n.resumo, className="nov-item-resumo") if ex.resumo and not compacta else None,
                html.Span(_data(n), className="alr-item-quando") if not compacta else None,
            ],
            className="alr-item-corpo",
        ),
    ]
    classe = "alr-item" + (" aberto" if aberta else "") + (" lida" if lida else " nao-lida") + (" compacta" if compacta else "")
    if n.a_revisar:  # a que espera a administração não abre no painel: leva à revisão
        return dcc.Link(filhos, href=_link_da_novidade(n), className=classe, title=f"{n.tag_da_revisao}: {n.titulo}")
    return _botao(CLIQUE, "abrir", n.chave, filhos, classe, **aria(pressed="true" if aberta else "false", label=rotulo))


# ── O painel de leitura ─────────────────────────────────────────────────────


def _botoes_de_marcar(n: Novidade, marcas: Marcas) -> list[Any]:
    """Salvar para ler depois e Marcar como lida ou não lida. A que espera a administração só leva à revisão."""
    if n.a_revisar:
        return [dcc.Link("Abrir a revisão", href=_link_da_novidade(n), className="alr-tg-entrar")]
    lida, salva = _lida(n, marcas), n.chave in marcas.salvos
    return [
        _botao(
            NOTA,
            "salvar",
            n.chave,
            "★ Salva" if salva else "☆ Salvar para ler depois",
            "alr-salvar" + (" ligado" if salva else ""),
            **aria(pressed="true" if salva else "false"),
        ),
        _botao(NOTA, "naolida", n.chave, "Marcar como não lida", "alr-naolida") if lida else _botao(NOTA, "lida", n.chave, "Marcar como lida", "alr-naolida"),
    ]


def _botoes_de_ir(n: Novidade, seguinte: Novidade | None, na_pagina: bool) -> list[Any]:
    """Ir para a tela de que a novidade fala e Próxima não lida (na página própria, um link; no painel, o clique)."""
    ir = destino(n)
    corpo_da_proxima: list[Any] = ["Próxima não lida", icone("seta-direita")]
    proxima_ = (
        None
        if seguinte is None
        else dcc.Link(corpo_da_proxima, href=_link_da_novidade(seguinte), className="nov-proxima", title=seguinte.titulo)
        if na_pagina
        else _botao(CLIQUE, "abrir", seguinte.chave, corpo_da_proxima, "nov-proxima", k="proxima", title=seguinte.titulo)
    )
    return [dcc.Link(ir, href=n.tela, className="alr-tg-entrar nov-ir") if ir else None, proxima_]


def _detalhe(n: Novidade, marcas: Marcas, seguinte: Novidade | None = None, na_pagina: bool = False) -> list[Any]:
    """O painel de leitura. Na página própria (`na_pagina`), o título e o resumo ficam no cabeçalho e os botões, em cima,
    à direita do cabeçalho (`_botoes_da_pagina`); aqui ficam só a data, a foto e o texto."""
    ir = destino(n)
    abrir_em_pagina = dcc.Link(
        [icone("ler"), "Abrir em página"], href=_link_da_novidade(n), className="alr-naolida nov-abrir-pagina", title="Abrir só esta novidade numa página"
    )
    nova_janela = html.A(
        icone("janela-nova"),
        href=_link_da_novidade(n),
        target="_blank",
        rel="noopener noreferrer",
        className="nov-nova-janela",
        title="Abrir em nova janela",
        **aria(label="Abrir esta novidade em nova janela"),
    )
    return [
        None if na_pagina else nova_janela,
        html.Div(
            [
                html.Div(
                    [
                        html.Span(f"{n.nome_do_tipo} · {_data(n)}", className="alr-selo nov-selo"),
                        None if na_pagina else html.H2(n.titulo),
                        None if na_pagina else html.Span(n.resumo, className="alr-sub nov-resumo"),
                    ],
                    className="alr-det-titulo",
                ),
                None if na_pagina else html.Div([*_botoes_de_marcar(n, marcas), abrir_em_pagina], className="alr-det-botoes"),
            ],
            className="alr-det-topo",
        ),
        *(
            anuncio(n)
            if eh_anuncio(n)
            else [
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
            ]
        ),
        html.Div(_botoes_de_ir(n, seguinte, False), className="nov-acoes") if not na_pagina and (ir or seguinte) else None,
    ]


def _botoes_da_pagina(n: Novidade, marcas: Marcas, seguinte: Novidade | None) -> list[Any]:
    """Os botões da página própria, em cima, à direita: Salvar, Marcar como lida, Ir para e Próxima não lida."""
    return [*_botoes_de_marcar(n, marcas), *_botoes_de_ir(n, seguinte, True)]


# ── A lista em tabela (painel embaixo ou desligado) ──────────────────────────


def _ordenar(rotulo: str, campo: str, ex: Exibir) -> html.Button:
    atual, sentido = ex.ordem.split("-")
    ativo = atual == campo
    seta = ("↓" if sentido == "desc" else "↑") if ativo else "↕"
    return _botao(
        CLIQUE_DA_TABELA,
        "ordem",
        campo,
        [rotulo, html.Span(seta, className="nvt-seta" + (" ativa" if ativo else ""), **aria(hidden="true"))],
        "nvt-ordenar",
        title=f"Ordenar por {rotulo.lower()}",
    )


def _ordem_aria(campo: str, ex: Exibir) -> str:
    atual, sentido = ex.ordem.split("-")
    return ("descending" if sentido == "desc" else "ascending") if atual == campo else "none"


def cabeca(ex: Exibir) -> html.Thead:
    return html.Thead(
        html.Tr(
            [
                html.Th(_ordenar("Novidade", "titulo", ex), scope="col", **aria(sort=_ordem_aria("titulo", ex))),
                html.Th(_ordenar("Tipo", "tipo", ex), scope="col", className="nvt-col-tipo", **aria(sort=_ordem_aria("tipo", ex))),
                html.Th(_ordenar("Aplicação", "aplicacao", ex), scope="col", className="nvt-col-aplicacao", **aria(sort=_ordem_aria("aplicacao", ex))),
                html.Th(_ordenar("Data", "data", ex), scope="col", **aria(sort=_ordem_aria("data", ex))),
                html.Th(html.Span("Ações", className="visualmente-oculto"), scope="col"),
            ]
        )
    )


def _acoes(n: Novidade, marcas: Marcas, em_pagina: bool = False) -> html.Details:
    """O menu ⋯ da linha: abrir, marcar como lida ou não lida, salvar e ir para a tela de que ela fala."""
    lida, salva = _lida(n, marcas), n.chave in marcas.salvos
    ir = destino(n)
    return html.Details(
        [
            html.Summary("⋯", className="nvt-acoes-botao", title="Ações", **aria(label=f"Ações: {n.titulo}")),
            html.Div(
                [
                    dcc.Link([icone("ler"), "Abrir a revisão" if n.a_revisar else "Abrir"], href=_link_da_novidade(n), className="nvt-acao")
                    if em_pagina or n.a_revisar
                    else _botao(CLIQUE, "abrir", n.chave, [icone("ler"), "Abrir"], "nvt-acao", k="acoes"),
                    None
                    if n.a_revisar
                    else _botao(
                        NOTA,
                        "naolida" if lida else "lida",
                        n.chave,
                        [icone("envelope" if lida else "envelope-aberto"), "Marcar como não lida" if lida else "Marcar como lida"],
                        "nvt-acao",
                        k="tabela",
                    ),
                    None
                    if n.a_revisar
                    else _botao(
                        NOTA,
                        "salvar",
                        n.chave,
                        [icone("marcador-x" if salva else "marcador"), "Tirar dos salvos" if salva else "Salvar para ler depois"],
                        "nvt-acao",
                        k="tabela",
                    ),
                    dcc.Link([icone("grade"), ir], href=n.tela, className="nvt-acao") if ir and not n.a_revisar else None,
                ],
                className="nvt-acoes-painel",
            ),
        ],
        className="nvt-acoes",
    )


def _linha(n: Novidade, marcas: Marcas, ex: Exibir, aberta: bool = False, agora: date | None = None) -> html.Tr:
    lida, salva = _lida(n, marcas), n.chave in marcas.salvos
    return html.Tr(
        [
            html.Td(
                [
                    html.Div(
                        [
                            _ponto(lida, ex),
                            dcc.Link(n.titulo, href=_link_da_novidade(n), className="nvt-titulo")
                            if ex.painel == "desligado" or n.a_revisar
                            else _botao(CLIQUE, "abrir", n.chave, n.titulo, "nvt-titulo", k="linha", **aria(pressed="true" if aberta else "false")),
                            _tag(n),
                            _tag_do_publico(n),
                            html.Span("★", className="nvt-salva", title="Salva") if salva else None,
                        ],
                        className="nvt-titulo-linha",
                    ),
                    html.Span(n.resumo, className="nvt-resumo") if ex.resumo and ex.densidade != "compacta" else None,
                ],
                className="nvt-col-novidade",
            ),
            html.Td(html.Span(n.nome_do_tipo, className=f"alr-chip nvt-tipo nvt-tipo-{n.tipo}"), className="nvt-col-tipo"),
            # 14/12: no lugar da situação (que já está na bolinha e no fundo da linha), a aplicação de que ela fala.
            html.Td(
                html.Span(n.nome_da_aplicacao, className="alr-chip " + CHIP_DA_APLICACAO.get(n.nome_da_aplicacao, "alr-chip-cinza")),
                className="nvt-col-aplicacao",
            ),
            html.Td(
                [html.Span(f"{n.quando.day:02d}/{n.quando.month:02d}/{n.quando.year}"), html.Span(ha_quanto(n.quando, agora), className="nvt-ha")],
                className="nvt-col-data",
            ),
            html.Td(_acoes(n, marcas, ex.painel == "desligado"), className="nvt-col-acoes"),
        ],
        className="nvt-linha" + (" lida" if lida else " nao-lida") + (" aberta" if aberta else ""),
    )


def _pagina_da_tabela(linhas: list[Novidade], pagina: int) -> tuple[list[Novidade], int, int]:
    """As linhas da página escolhida, a página e o total de páginas (a página é limitada ao que existe, p. ex. depois da busca)."""
    paginas = max(1, -(-len(linhas) // LINHAS_POR_PAGINA))
    atual = min(max(1, pagina), paginas)
    inicio = (atual - 1) * LINHAS_POR_PAGINA
    return linhas[inicio : inicio + LINHAS_POR_PAGINA], atual, paginas


def _botao_de_pagina(alvo: int, nome: str, icone_da_seta: str, desligado: bool, k: str) -> html.Button:
    # `k` separa as setas que levam à mesma página (na página 2, a primeira e a anterior; na penúltima, a próxima e
    # a última): com o id repetido, o Dash não disparava o clique (achado em 15/12).
    return _botao(
        CLIQUE_DA_TABELA,
        "pagina",
        str(alvo),
        [icone(icone_da_seta)],
        "nvt-pagina-botao",
        k,
        disabled=desligado,
        title=nome,
        **aria(label=nome),
    )


def miolo_do_rodape(f: Filtro, ex: Exibir, marcas: Marcas, busca: str = "") -> list[Any]:
    """Embaixo da lista em tabela (painel desligado), à direita: "Página [n] de N", com o número para digitar (Enter ou
    sair do campo leva até ela; o número passa do limite e cai na última), e as setas. Nos outros painéis, a lista rola."""
    if ex.painel != "desligado":
        return []
    _, atual, paginas = _pagina_da_tabela(linhas_da_lista(f, ex, marcas, busca), f.pagina)
    return [
        html.Label(
            [
                html.Span("Página", className="nvt-pagina-texto"),
                dcc.Input(
                    id=CAMPO_DA_PAGINA,
                    type="number",
                    step=1,
                    value=atual,
                    debounce=True,
                    inputMode="numeric",
                    className="nvt-pagina-campo",
                ),
                html.Span(f"de {paginas}", className="nvt-pagina-texto"),
            ],
            className="nvt-pagina-digitar",
            title=f"Digite a página, de 1 a {paginas}, e tecle Enter",
        ),
        html.Div(
            [
                _botao_de_pagina(1, "Primeira página", "setas-esquerda", atual == 1, "primeira"),
                _botao_de_pagina(atual - 1, "Página anterior", "seta-esquerda", atual == 1, "anterior"),
                _botao_de_pagina(atual + 1, "Próxima página", "seta-direita", atual == paginas, "proxima"),
                _botao_de_pagina(paginas, "Última página", "setas-direita", atual == paginas, "ultima"),
            ],
            className="nvt-pagina-botoes",
        ),
    ]


def _grupo_titulo(nome: str, n: int) -> html.Div:
    return html.Div([html.Span(nome.upper()), html.Span(str(n), className="nov-grupo-n")], className="nov-grupo", role="heading", **aria(level="3"))


def montar_tabela(linhas: list[Novidade], f: Filtro, ex: Exibir, marcas: Marcas, aberta: Novidade | None = None, agora: date | None = None) -> html.Table:
    """A lista em tabela. Com o painel desligado, é paginada; embaixo do painel, rola por dentro."""
    fatia = _pagina_da_tabela(linhas, f.pagina)[0] if ex.painel == "desligado" else linhas
    corpo: list[Any] = []
    for nome, grupo in agrupar(fatia, ex.agrupar, agora):
        if nome:
            corpo.append(html.Tr(html.Td(_grupo_titulo(nome, len(grupo)), colSpan=COLUNAS), className="nov-grupo-linha"))
        corpo += [_linha(n, marcas, ex, aberta is not None and n.chave == aberta.chave, agora) for n in grupo]
    if not corpo:
        corpo = [
            html.Tr(
                html.Td(
                    [
                        html.P("Nenhuma novidade com esses filtros.", className="texto-vazio"),
                        _botao(CLIQUE_DA_TABELA, "limpar", "tudo", "Limpar busca e filtros", "nov-vazio-botao"),
                    ],
                    colSpan=COLUNAS,
                ),
                className="nvt-vazio",
            )
        ]
    classe = "nvt-tabela" + (" sem-colunas" if not ex.colunas else "") + (" compacta" if ex.densidade == "compacta" else "")
    return html.Table([cabeca(ex), html.Tbody(corpo)], className=classe)


def montar_lista(linhas: list[Novidade], ex: Exibir, marcas: Marcas, aberta: Novidade | None, agora: date | None = None) -> list[Any]:
    """A lista de cartões do painel à direita, agrupada."""
    if not linhas:
        return [
            html.P("Nenhuma novidade com esses filtros.", className="alr-nenhum texto-vazio"),
            _botao(CLIQUE_DA_TABELA, "limpar", "tudo", "Limpar busca e filtros", "nov-vazio-botao"),
        ]
    itens: list[Any] = []
    for nome, grupo in agrupar(linhas, ex.agrupar, agora):
        if nome:
            itens.append(_grupo_titulo(nome, len(grupo)))
        itens += [_item(n, aberta is not None and n.chave == aberta.chave, marcas, ex) for n in grupo]
    return itens


def corpo(
    guardado: Any,
    marcas: Marcas | None = None,
    f: Filtro | None = None,
    ex: Exibir | None = None,
    busca: str = "",
    agora: date | None = None,
) -> list[Any]:
    """O que fica embaixo das abas: a contagem, a lista e o painel de leitura."""
    marcas, f, ex, esc = marcas or Marcas(), f or Filtro(), ex or Exibir(), de(guardado)
    linhas = linhas_da_lista(f, ex, marcas, busca)
    if _banco_fora:
        return [html.P(AVISO_SEM_BANCO, className="texto-vazio", role="alert")]
    aberta = aberta_da_lista(esc, linhas, ex)
    seguinte = proxima_nao_lida(linhas, aberta, marcas) if aberta is not None else None
    total = len(_todas())
    conta = f"{total} novidades" if len(linhas) == total else f"{len(linhas)} de {total} novidades"
    topo = html.Div(
        [
            html.Span(f"{conta} · {descricao_do_exibir(ex)}", className="nvt-conta"),
            _botao(NOTA, "todaslidas", "todas", "Marcar todas como lidas", "alr-todas-lidas", k="tabela") if nao_lidas(marcas) else None,
        ],
        className="nvt-resumo-linha",
    )
    if ex.painel == "direita":
        lista = html.Div(html.Div(montar_lista(linhas, ex, marcas, aberta, agora), id="notif-lista", className="nov-lista-miolo"), className="alr-lista")
        detalhe = html.Article(
            _detalhe(aberta, marcas, seguinte) if aberta is not None else [html.P("Nenhuma novidade para ler.", className="texto-vazio")],
            id="notif-detalhe",
            className="alr-detalhe",
            **aria(label="Detalhe da novidade"),
        )
        # No celular a lista e o detalhe ficam um embaixo do outro: a novidade aberta pelo clique vem antes da lista.
        classe = "quadro alr-solto alr-par nov-par" + (" com-aberta" if esc.aberta and aberta is not None and aberta.chave == esc.aberta else "")
        return [topo, html.Section([lista, detalhe], id="notif-par", className=classe)]
    tabela = html.Section(montar_tabela(linhas, f, ex, marcas, aberta, agora), id="nvt-tabela", className="nvt-tabela-quadro nov-tabela-rolagem")
    if ex.painel == "embaixo":
        detalhe = html.Article(
            _detalhe(aberta, marcas, seguinte) if aberta is not None else [html.P("Nenhuma novidade para ler.", className="texto-vazio")],
            id="notif-detalhe",
            className="alr-detalhe nov-detalhe-embaixo",
            **aria(label="Detalhe da novidade"),
        )
        return [topo, tabela, detalhe]
    # Desligado: só a lista; cada novidade abre na página própria dela (/notificacoes/<chave>).
    return [topo, tabela]


# ── A tela ───────────────────────────────────────────────────────────────────


def _marcas(fresco: bool = False) -> Marcas:
    return notificacoes.guarda().marcas(notificacoes.quem(), fresco=fresco)


def abrir_pelo_endereco(n: str | None) -> tuple[Escolha, bool]:
    """`/notificacoes?n=<chave>` (o sino): abre a novidade, mesmo antiga, e a marca como lida.
    Devolve a escolha e se marcou algo agora."""
    novidade = next((x for x in _todas() if x.chave == n), None)
    if novidade is None:
        return Escolha(), False
    pessoa, g = notificacoes.quem(), notificacoes.guarda()
    marcou = novidade.chave not in g.marcas(pessoa, fresco=True).lidos
    if marcou:
        notificacoes.marcar_lidos(g, pessoa, [novidade.chave], [x.chave for x in _todas()])
    return Escolha(aberta=novidade.chave), marcou


def _filtros_do_topo(f: Filtro, por_tipo: dict[str, int]) -> html.Div:
    return html.Div(
        [
            html.Div([html.Span("MÊS", className="nov-filtro-rotulo"), _filtro_do_mes(f)], className="nov-filtro-grupo"),
            html.Div([html.Span("TIPO", className="nov-filtro-rotulo"), _filtro_do_tipo(f, por_tipo)], className="nov-filtro-grupo"),
        ],
        className="nov-filtros-topo",
    )


def layout(n: str | None = None, **_: str) -> html.Div:
    """A página Novidades do Visor: o topo padrão, as abas, a busca, o Exibir e a lista com o painel."""
    esc, marcou = abrir_pelo_endereco(n)
    f, ex, marcas = Filtro(), Exibir(), _marcas()
    por_situacao, por_tipo = contagens(f, marcas)
    todas = _todas()
    desde = nome_do_mes(min(chave_do_mes(n.quando) for n in todas)) if todas else "novembro de 2026"
    busca = html.Label(
        [
            icone("busca"),
            html.Span("Buscar nas novidades", className="visualmente-oculto"),
            dcc.Input(
                id=BUSCA, type="search", value="", placeholder="Buscar por título ou palavra", debounce=0.3, autoComplete="off", className="nov-busca-campo"
            ),
        ],
        className="nov-busca nvt-busca",
    )
    return html.Div(
        [
            # O cabeçalho padrão (#112): ← Voltar, trilha, ícone, título, descrição e os filtros à direita.
            cabecalho_da_tela(
                "Novidades do Visor",
                DESCRICAO.format(desde=desde),
                trilha="VISOR · NOVIDADES DO VISOR",
                voltar=("Todas as aplicações", "/"),
                icone_do_titulo="sino",
                filtros=[("FILTRAR", _filtros_do_topo(f, por_tipo))],
                acoes=_atalho_da_fila(),
                classe="nvt-cabecalho nvt-frase-do-topo",
            ),
            dcc.Store(id="notif-escolha", data=esc._asdict()),
            dcc.Store(id=FILTRO, data=f._asdict()),
            dcc.Store(id=EXIBIR, data=ex._asdict(), storage_type="local"),  # fica no navegador da pessoa
            dcc.Store(id="notif-marcou", data=0),  # muda a cada salvar, lida, não lida ou todas lidas
            # Muda quando o clique marca uma novidade como lida; aberta pelo sino, já nasce marcada, e o sino conta de novo.
            dcc.Store(id=LIDO, data=time.time() if marcou else 0),
            html.Div(
                [html.Div(seletor_da_situacao(f, por_situacao), id="nvt-situacao", className="nvt-situacao-abas"), busca, _menu_exibir(ex)],
                className="nvt-barra nov-barra",
            ),
            html.Div(corpo(esc._asdict(), marcas, f, ex), id="notif-corpo", className="nov-corpo"),
            html.Div(miolo_do_rodape(f, ex, marcas), id="nvt-paginacao", className="nvt-paginacao"),
        ],
        className="tela tela-larga nov-tela nvt-tela nov-unica",
    )


# ── A página de uma novidade: /notificacoes/<chave> ─────────────────────────


def _partes_da_novidade(n: Novidade, marcas: Marcas) -> tuple[list[Any], list[Any]]:
    """Os botões do alto e o detalhe da página própria."""
    seguinte = proxima_nao_lida(list(_todas()), n, marcas)
    return _botoes_da_pagina(n, marcas, seguinte), _detalhe(n, marcas, seguinte, na_pagina=True)


def layout_da_novidade(chave: str | None) -> html.Div:
    """A novidade numa página só dela (painel de leitura desligado, o sino e os links compartilhados): o topo padrão com ←
    Voltar para a lista, o título e o resumo, e o detalhe. Abrir a página marca como lida."""
    if chave and chave.endswith("/revisao"):
        return tela_de_revisao.layout(chave.removesuffix("/revisao"))
    n = next((x for x in _todas() if x.chave == chave), None)
    voltar = ("Novidades do Visor", PAGINA)
    if n is None:
        return html.Div(
            [
                cabecalho_da_tela(
                    "Novidade não encontrada",
                    "Essa novidade não existe mais ou o endereço está errado. Volte para a lista.",
                    trilha="VISOR · NOVIDADES DO VISOR",
                    voltar=voltar,
                    icone_do_titulo="sino",
                )
            ],
            className="tela tela-larga nov-tela nov-pagina",
        )
    marcou = abrir_pelo_endereco(n.chave)[1]
    botoes, detalhe = _partes_da_novidade(n, _marcas())
    return html.Div(
        [
            # O cabeçalho padrão à esquerda e, em cima, à direita, os botões (como no painel de leitura).
            html.Div(
                [
                    cabecalho_da_tela(
                        n.titulo, n.resumo, trilha=f"VISOR · NOVIDADES DO VISOR · {n.nome_do_tipo.upper()}", voltar=voltar, icone_do_titulo="sino"
                    ),
                    html.Div(botoes, id="nov-pagina-botoes", className="alr-det-botoes nov-pagina-botoes"),
                ],
                className="nov-pagina-topo",
            ),
            dcc.Store(id="nov-pagina-chave", data=n.chave),
            dcc.Store(id="notif-marcou", data=0),
            dcc.Store(id=LIDO, data=time.time() if marcou else 0),  # o sino conta de novo
            html.Article(detalhe, id="notif-detalhe", className="alr-detalhe nov-detalhe-pagina", **aria(label="Detalhe da novidade")),
        ],
        className="tela tela-larga nov-tela nov-pagina",
    )


@callback(
    Output("nov-pagina-botoes", "children"),
    Output("notif-detalhe", "children"),
    Input("notif-marcou", "data"),
    State("nov-pagina-chave", "data"),
    prevent_initial_call=True,
)
def atualizar_a_pagina(_marcou: Any, chave: Any) -> tuple[list[Any], list[Any]]:
    """Salvar e marcar como lida ou não lida, na página da novidade: lê fresco e redesenha o detalhe."""
    n = next((x for x in _todas() if x.chave == chave), None)
    if n is None:
        raise PreventUpdate
    return _partes_da_novidade(n, _marcas(fresco=True))


@callback(
    Output("notif-corpo", "children"),
    Output("nvt-situacao", "children"),
    Output(f"{ID_DO_MES}-rotulo", "children"),
    Output(f"{ID_DO_MES}-miolo", "children"),
    Output(f"{ID_DO_TIPO}-rotulo", "children"),
    Output(f"{ID_DO_TIPO}-miolo", "children"),
    Output(f"{EXIBIR}-miolo", "children"),
    Output("nvt-paginacao", "children"),
    Output(LIDO, "data"),
    Input("notif-escolha", "data"),
    Input(FILTRO, "data"),
    Input(EXIBIR, "data"),
    Input("notif-marcou", "data"),
    Input(BUSCA, "value"),
)
def atualizar(guardado: Any, filtro: Any, exibir: Any, _marcou: Any, busca: Any = "") -> tuple[Any, ...]:
    pessoa, g = notificacoes.quem(), notificacoes.guarda()
    esc, f, ex, texto = de(guardado), de_filtro(filtro), de_exibir(exibir), busca if isinstance(busca, str) else ""
    lido: Any = dash.no_update
    # Fresco: a marca pode ter sido gravada pelo outro processo da produção (painel/notificacoes.py).
    g.marcas(pessoa, fresco=True)
    # Só o clique numa novidade a marca como lida.
    if dash.ctx.triggered_id == "notif-escolha" and esc.aberta:
        aberta = next((n for n in _todas() if n.chave == esc.aberta), None)
        if aberta is not None and aberta.chave not in g.marcas(pessoa).lidos:
            notificacoes.marcar_lidos(g, pessoa, [aberta.chave], [n.chave for n in _todas()])
            lido = time.time()
    marcas = g.marcas(pessoa)
    por_situacao, por_tipo = contagens(f, marcas, texto)
    return (
        corpo(guardado, marcas, f, ex, texto),
        seletor_da_situacao(f, por_situacao),
        rotulo_do_mes(f),
        opcoes_do_mes(f),
        rotulo_do_tipo(f),
        opcoes_do_tipo(f, por_tipo),
        opcoes_do_exibir(ex),
        miolo_do_rodape(f, ex, marcas, texto),
        lido,
    )


def _clicou() -> dict[str, Any]:
    """O id do botão clicado. Um botão que acabou de nascer na tela redesenhada também dispara, sem clique."""
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    return dict(gatilho)


@callback(
    Output("notif-escolha", "data"),
    Input({"tipo": CLIQUE, "o": ALL, "v": ALL, "k": ALL}, "n_clicks"),
    State("notif-escolha", "data"),
    prevent_initial_call=True,
)
def escolher(_cliques: list[Any], guardado: Any) -> dict[str, Any]:
    return proxima(guardado, _clicou())


def aplicar_nota(o: str, v: str) -> None:
    pessoa, g = notificacoes.quem(), notificacoes.guarda()
    chaves = [n.chave for n in _todas()]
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
    gatilho = _clicou()
    aplicar_nota(str(gatilho.get("o")), str(gatilho.get("v", "")))
    agora = time.time()
    return agora, agora


@callback(
    Output(FILTRO, "data"),
    Output(EXIBIR, "data"),
    Output(BUSCA, "value"),
    Input({"tipo": CLIQUE_DA_TABELA, "o": ALL, "v": ALL, "k": ALL}, "n_clicks"),
    State(FILTRO, "data"),
    State(EXIBIR, "data"),
    prevent_initial_call=True,
)
def escolher_na_lista(_cliques: list[Any], filtro: Any, exibir: Any) -> tuple[Any, Any, Any]:
    """Os cliques dos filtros (mês, tipo, situação, página, limpar) e do Exibir. "Limpar busca e filtros" também esvazia a busca."""
    gatilho = _clicou()
    do_exibir = gatilho.get("o") in DO_EXIBIR
    return (
        proximo_filtro(filtro, gatilho),
        proximo_exibir(exibir, gatilho) if do_exibir else dash.no_update,
        "" if gatilho.get("o") == "limpar" else dash.no_update,
    )


@callback(
    Output(FILTRO, "data", allow_duplicate=True),
    Output(CAMPO_DA_PAGINA, "value"),
    Input(CAMPO_DA_PAGINA, "value"),
    State(FILTRO, "data"),
    State(EXIBIR, "data"),
    State(BUSCA, "value"),
    prevent_initial_call=True,
)
def digitar_a_pagina(valor: Any, guardado: Any, exibir: Any, busca: Any = "") -> tuple[Any, Any]:
    """A página digitada no rodapé, acertada entre 1 e a última (99 leva à última; 0, à primeira), e o campo mostra a
    página acertada. Vazio não muda nada; a mesma página só acerta o campo (o rodapé redesenhado não volta a disparar)."""
    if not isinstance(valor, int | float):
        raise PreventUpdate
    f, ex, marcas, texto = de_filtro(guardado), de_exibir(exibir), _marcas(), busca if isinstance(busca, str) else ""
    linhas = linhas_da_lista(f, ex, marcas, texto)
    atual = _pagina_da_tabela(linhas, f.pagina)[1]
    pagina = _pagina_da_tabela(linhas, max(1, int(valor)))[1]
    campo = pagina if pagina != valor else dash.no_update
    if pagina == atual:
        if campo is dash.no_update:
            raise PreventUpdate
        return dash.no_update, campo
    return f._replace(pagina=pagina)._asdict(), campo


# Fecha o Exibir, os filtros de mês e de tipo e os menus ⋯ ao clicar fora, com o Esc, depois de uma escolha e depois de
# marcar ou salvar (menos o próprio Exibir depois de uma escolha dele: dá para ajustar várias coisas seguidas); abrir um
# menu ⋯ fecha o outro (o <details> é do navegador). Atalhos como no Outlook: ↑ e ↓
# trocam de novidade, E marca como lida, S salva (fora dos campos de texto).
dash.clientside_callback(
    """
    function (_filtro, _marcou, _escolha) {
      function abertos() { return Array.prototype.slice.call(document.querySelectorAll("#nov-mes-caixa[open], #nov-tipo-caixa[open], #nov-exibir-caixa[open], .nvt-acoes[open]")); }
      function clicar(seletor) { var b = document.querySelector(seletor); if (b) b.click(); return !!b; }
      if (!window.visorNovidades) {
        window.visorNovidades = true;
        document.addEventListener("click", function (ev) {
          var alvo = ev.target instanceof Element ? ev.target : null;
          abertos().forEach(function (d) {
            if (!alvo || !d.contains(alvo) || alvo.closest(".nvt-acoes-painel a, .nvt-acoes-painel button")) d.removeAttribute("open");
          });
        });
        document.addEventListener("keydown", function (ev) {
          var alvo = ev.target instanceof Element ? ev.target : null;
          if (ev.key === "Escape") {
            var a = abertos();
            if (a.length) { a.forEach(function (d) { d.removeAttribute("open"); var s = d.querySelector("summary"); if (s) s.focus(); }); return; }
            return;
          }
          if (!document.getElementById("notif-corpo") || ev.ctrlKey || ev.metaKey || ev.altKey) return;
          if (alvo && alvo.closest("input, textarea, select, [contenteditable]")) return;
          if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
            var itens = Array.prototype.slice.call(document.querySelectorAll("#notif-corpo .alr-item, #notif-corpo .nvt-linha .nvt-titulo"));
            var i = itens.findIndex(function (x) { return x.classList.contains("aberto") || x.closest(".nvt-linha.aberta"); });
            var j = i + (ev.key === "ArrowDown" ? 1 : -1);
            if (itens[j]) { ev.preventDefault(); itens[j].click(); }
          } else if (ev.key === "e" || ev.key === "E") {
            clicar("#notif-detalhe .alr-naolida");
          } else if (ev.key === "s" || ev.key === "S") {
            clicar("#notif-detalhe .alr-salvar");
          }
        });
        document.addEventListener("toggle", function (ev) {
          var d = ev.target;
          if (!(d instanceof Element) || !d.classList.contains("nvt-acoes") || !d.open) return;
          document.querySelectorAll(".nvt-acoes[open]").forEach(function (o) { if (o !== d) o.removeAttribute("open"); });
        }, true);
      }
      abertos().forEach(function (d) { if (d.id !== "nov-exibir-caixa") d.removeAttribute("open"); });
      return window.dash_clientside.no_update;
    }
    """,
    Output(f"{ID_DO_MES}-caixa", "className"),
    Input(FILTRO, "data"),
    Input("notif-marcou", "data"),
    Input("notif-escolha", "data"),
)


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


# ── O sino da barra do topo ─────────────────────────────────────────────────

ULTIMAS_NO_SINO = 20  # 14/12, pedido da Nicole: até 20, com rolagem na lista; o resto em Ver todas


def lista_do_sino(marcas: Marcas, todas: Sequence[Novidade] | None = None) -> list[Any]:
    """As últimas novidades no quadro do sino (14/12): a mais nova primeiro; a não lida com o ponto verde e em negrito,
    a lida com o ponto cinza e o fundo cinza claro. Cada uma abre a novidade nas Notificações (`?n=`), o que a marca
    como lida. Para a administração, os rascunhos a revisar e as revisadas a publicar entram aqui, com a tag Revisar ou Publicar, e
    levam à revisão (#118)."""
    todas = _todas(todas)
    itens: list[Any] = []
    for n in todas[:ULTIMAS_NO_SINO]:
        lida = _lida(n, marcas)
        itens.append(
            dcc.Link(
                [
                    html.Span(
                        className="menu-sino-ponto" + (" lida" if lida else "") + (f" revisar {n.status}" if n.a_revisar else ""),
                        title="Lida" if lida else "Não lida",
                    ),
                    html.Span(
                        [
                            html.Span(n.titulo, className="menu-sino-titulo"),
                            html.Span(
                                [_tag(n), " " if n.a_revisar else "", _tag_do_publico(n), " " if n.so_administracao else "", f"{n.nome_do_tipo} · {_data(n)}"],
                                className="menu-sino-quando",
                            ),
                        ],
                        className="menu-sino-texto",
                    ),
                ],
                href=_link_da_novidade(n),
                className="menu-sino-item" + (" lida" if lida else " nao-lida") + (" revisar" if n.a_revisar else ""),
                title=f"{n.tag_da_revisao}: {n.titulo}" if n.a_revisar else (n.titulo if lida else f"Não lida: {n.titulo}"),
            )
        )
    return itens or [html.P("Ainda não há novidades.", className="menu-sino-vazio")]


def resumo_do_sino(marcas: Marcas, todas: Sequence[Novidade] | None = None) -> str:
    todas = _todas(todas)
    n = len(nao_lidas(marcas, todas))
    return "Tudo lido" if n == 0 else ("1 não lida" if n == 1 else f"{n} não lidas")


@callback(
    Output("topo-sino-n", "children"),
    Output("topo-sino-n", "hidden"),
    Output("topo-sino-lista", "children"),
    Output("topo-sino-resumo", "children"),
    Input("relogio", "n_intervals"),
    Input(VERSAO, "data"),
    Input({"tipo": "notif-lido", "k": ALL}, "data"),
)
def contar_no_sino(_: int | None, _versao: Any, _lido: Any = None) -> tuple[Any, ...]:
    """O número no sino da barra do topo (as novidades do Visor que a pessoa ainda não abriu e, para a administração, também os rascunhos a
    revisar e as revisadas a publicar) e as últimas no quadro dele.
    No relógio vale a leitura guardada; depois de uma marca, lê fresco (a marca pode ter ido pelo outro processo)."""
    try:
        gatilho = dash.ctx.triggered_id
    except dash.exceptions.MissingCallbackContextException:
        gatilho = None
    marcas = _marcas(fresco=gatilho not in (None, "relogio"))
    n = len(nao_lidas(marcas))
    return str(n), n == 0, lista_do_sino(marcas), resumo_do_sino(marcas)
