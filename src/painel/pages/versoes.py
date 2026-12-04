"""Tela Versões e publicações da Técnica, como no desenho (Publicacoes.dc.html, 04/12).

De cima para baixo: o filtro dos gráficos (só com um dia escolhido), quatro cartões, onde está cada
versão (develop, staging e main em fila, com o que espera entre elas), as publicações em produção
do mês (um gráfico de colunas, dia a dia, e a lista), os pedidos abertos, como as branches funcionam
e as aplicações que ganham a mesma tela quando o repositório for ligado. Tudo pelo GitHub.

Pedidos da Nicole em 04/12 que ficam por cima do desenho: o pé de cada quadro escreve, com setas e
sem link, de onde vêm os dados (GitHub → repositório → o que foi lido); a última publicação diz o
projeto, sem a hora nem o número do pedido. "Histórico completo" abre a tela do histórico
(pages/historico_publicacoes.py, desenho de 04/12).

O que se clica (`Escolha`): um dia do gráfico mostra só as publicações dele. Clicar de novo, ou no
x do filtro, volta ao mês. Trocar o mês tira o dia.
"""

from __future__ import annotations

import calendar
import re
from collections.abc import Sequence
from concurrent.futures import Future
from datetime import date, datetime, timedelta
from functools import partial
from typing import Any, NamedTuple

import dash
from dash import ALL, Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel.componentes.blocos import aria, icone, lista_de_fontes, nota_de_fonte
from painel.componentes.cabecalho import filtro_de_mes, registrar_calendario
from painel.componentes.formato import MESES, data_curta, hora_curta, numero, sem_hifen
from painel.dados import obter_fonte
from painel.dados.fontes import DIAS_DO_REGISTRO, NOMES_NO_GITHUB, REPOSITORIOS
from painel.dados.modelo import (
    FUSO,
    Ambiente,
    Estado,
    IncidenteDeCredencial,
    Leitura,
    PedidoAberto,
    PublicacaoNoMes,
    VersaoNoAmbiente,
    Versoes,
)
from painel.dados.telas import ler_ja

dash.register_page(__name__, path="/versoes", name="Versões e publicações", order=20, title="Versões e publicações · Visor")

ID_DO_MES = "ver-mes"
registrar_calendario(ID_DO_MES)
CLIQUE = "ver-clique"
REPOSITORIO = REPOSITORIOS["Maria"]

# Um pedido aberto há mais que isto fica em alerta (o desenho: "acima de 14 dias").
PARADO = timedelta(days=14)
# As publicações que a lista mostra, sem dia escolhido.
NA_LISTA = 5
# O código de emoji do GitHub no começo do título (":rocket:", ":sparkles: feat:").
GITMOJI = re.compile(r"^(:[a-z_]+:\s*)+")

# O texto do desenho, como está: o dourado da caixa escura e os três passos.
BRANCHES = (
    (
        "1",
        "develop",
        "Desenvolvimento",
        "Cada mudança entra aqui por um pedido (PR), depois que os testes e a revisão de segurança passam. É onde as mudanças se juntam.",
        "quem fez a mudança abre o pedido; qualquer pessoa da equipe revisa",
    ),
    (
        "2",
        "staging",
        "QA, a homologação",
        "Um pedido leva a develop para cá e sobe o ambiente de release. Lá a equipe testa como a pessoa atendida vai usar, "
        "e o teste de ponta a ponta precisa passar.",
        "a promoção é feita por pedido, depois do teste",
    ),
    (
        "3",
        "main",
        "Produção",
        "Um último pedido leva a staging para a main, e a versão vai para o ar para as pessoas atendidas. "
        "Cada publicação avisa no Telegram se deu certo ou falhou.",
        "o merge na main é do Ícaro",
    ),
)
OUTRAS = ("Email NUDECON", "Autoriza Maria", "Painéis Analíticos", "CoiLab Web", "Visor", "Painel do defensor", "Guias")
# O selo de cada ramo, pela rotina dele: os testes na develop, o deploy na staging e na main.
SELOS = {
    "develop": {"ok": "testes ok", "falhou": "testes falharam", "rodando": "testes rodando"},
    "staging": {"ok": "no ar", "falhou": "deploy falhou", "rodando": "publicando"},
    "main": {"ok": "no ar", "falhou": "deploy falhou", "rodando": "publicando"},
}


def limpar(titulo: str) -> str:
    """O título como se lê: sem o código de emoji e sem hífen (regra de texto)."""
    return sem_hifen(GITMOJI.sub("", titulo)).strip()


def _de(*passos: str) -> list[Any]:
    """O caminho escrito no pé do quadro, depois de GitHub: o repositório e o que foi lido (pedido de 04/12)."""
    return [html.Code(REPOSITORIO), *passos]


def _nome(login: str) -> str:
    return NOMES_NO_GITHUB.get(login, login)


# ── O que se escolheu ────────────────────────────────────────────────────────


class Escolha(NamedTuple):
    dia: str | None = None  # "2026-11-30"

    @staticmethod
    def de(guardado: Any) -> Escolha:
        dia = guardado.get("dia") if isinstance(guardado, dict) else None
        try:
            return Escolha(date.fromisoformat(dia).isoformat()) if isinstance(dia, str) else Escolha()
        except ValueError:
            return Escolha()

    @property
    def data(self) -> date | None:
        return date.fromisoformat(self.dia) if self.dia else None


def proxima(atual: Escolha, gatilho: Any) -> Escolha:
    """O mesmo dia de novo, ou o x do filtro, volta ao mês."""
    if not isinstance(gatilho, dict):
        return atual
    if gatilho.get("o") == "dia":
        v = str(gatilho.get("v", ""))
        return Escolha() if atual.dia == v else Escolha.de({"dia": v})
    if gatilho.get("o") == "tirar":
        return Escolha()
    return atual


# ── As leituras ──────────────────────────────────────────────────────────────


class Leituras(NamedTuple):
    agora: datetime
    mes: date
    versoes: Leitura[Versoes]
    do_mes: Leitura[list[PublicacaoNoMes]]
    # As publicações dos 30 dias do cartão: o mês corrente e o anterior.
    recentes: tuple[Leitura[list[PublicacaoNoMes]], ...]
    incidentes: Leitura[list[IncidenteDeCredencial]]

    def todas(self) -> list[Leitura[Any]]:
        return [self.versoes, self.do_mes, *self.recentes, self.incidentes]

    @property
    def hoje(self) -> date:
        return self.agora.astimezone(FUSO).date()


def mes_de(texto: Any, agora: datetime) -> date:
    """O mês do calendário ("2026-11"); sem ele, ou fora do formato, o mês corrente."""
    hoje = agora.astimezone(FUSO).date()
    if isinstance(texto, str):
        try:
            escolhido = date.fromisoformat(f"{texto[:7]}-01")
        except ValueError:
            escolhido = None
        if escolhido is not None and escolhido <= hoje:
            return escolhido
    return hoje.replace(day=1)


def ler(mes: Any = None) -> Leituras:
    agora = datetime.now(FUSO)
    escolhido = mes_de(mes, agora)
    este = agora.astimezone(FUSO).date().replace(day=1)
    anterior = (este - timedelta(days=1)).replace(day=1)
    fonte = obter_fonte()
    pedidos: list[Future[Any]] = [
        ler_ja(fonte.versoes),
        ler_ja(partial(fonte.publicacoes_da_maria, escolhido)),
        ler_ja(partial(fonte.publicacoes_da_maria, este)),
        ler_ja(partial(fonte.publicacoes_da_maria, anterior)),
        ler_ja(fonte.incidentes_de_credencial),
    ]
    versoes, do_mes, deste, do_anterior, incidentes = (f.result() for f in pedidos)
    return Leituras(agora, escolhido, versoes, do_mes, (deste, do_anterior), incidentes)


def _ok[T](leitura: Leitura[T]) -> T | None:
    return leitura.valor if leitura.estado is Estado.OK else None


def _lida(leitura: Leitura[Any]) -> bool:
    return leitura.estado is not Estado.INDISPONIVEL


# ── As contas ────────────────────────────────────────────────────────────────


def publicacoes_em_30_dias(dados: Leituras) -> list[PublicacaoNoMes] | None:
    """As publicações dos últimos 30 dias, pelos dois meses lidos; None se algum não foi lido."""
    if not all(_lida(r) for r in dados.recentes):
        return None
    desde = dados.agora - timedelta(days=DIAS_DO_REGISTRO)
    vistas: dict[int, PublicacaoNoMes] = {}
    for leitura in dados.recentes:
        for p in leitura.valor or []:
            if p.quando >= desde:
                vistas[p.numero] = p
    return sorted(vistas.values(), key=lambda p: p.quando, reverse=True)


def dias_com_incidente(dados: Leituras) -> set[date]:
    """Os dias do mês com erro em produção: a credencial do Verde recusada (401 ou 403) na produção."""
    dias: set[date] = set()
    for i in _ok(dados.incidentes) or []:
        if i.ambiente is not Ambiente.PRODUCAO:
            continue
        d, fim = i.inicio.astimezone(FUSO).date(), (i.fim or dados.agora).astimezone(FUSO).date()
        while d <= fim:
            if (d.year, d.month) == (dados.mes.year, dados.mes.month):
                dias.add(d)
            d += timedelta(days=1)
    return dias


def incidentes_do_mes(dados: Leituras) -> list[IncidenteDeCredencial]:
    dias = dias_com_incidente(dados)
    return [
        i
        for i in _ok(dados.incidentes) or []
        if i.ambiente is Ambiente.PRODUCAO and any(i.inicio.astimezone(FUSO).date() <= d <= (i.fim or dados.agora).astimezone(FUSO).date() for d in dias)
    ]


def resumo_do_mes(dados: Leituras) -> str:
    nome = f"{MESES[dados.mes.month - 1]} de {dados.mes.year}"
    if not _lida(dados.do_mes):
        return f"{nome}: [n] publicações"
    lista = dados.do_mes.valor or []
    if not lista:
        return f"{nome}: nenhuma publicação"
    falhas = sum(1 for p in lista if p.deu_certo is False)
    total = f"{numero(len(lista))} {'publicação' if len(lista) == 1 else 'publicações'}"
    return f"{nome}: {total}, " + (f"{numero(falhas)} com falha" if falhas else "nenhuma falhou")


# ── Pedaços ──────────────────────────────────────────────────────────────────


def _pe(leituras: Sequence[Leitura[Any]], agora: datetime, *caminho: str) -> html.Footer:
    """O pé de um quadro, com o caminho de onde os dados vêm escrito com setas (pedido de 04/12)."""
    return html.Footer(nota_de_fonte(leituras, agora, _de(*caminho)), className="ver-pe")


def _filtro(escolha: Escolha) -> html.Section | None:
    if escolha.data is None:
        return None
    return html.Section(
        [
            html.Span("FILTRO DOS GRÁFICOS", className="flx-filtro-rotulo"),
            html.Button(
                [f"Dia {escolha.data:%d/%m}", html.Span("×", className="flx-chip-x", **aria(hidden="true"))],
                id={"tipo": CLIQUE, "o": "tirar", "v": "dia"},
                n_clicks=0,
                className="flx-chip",
                **aria(label="Tirar o filtro do dia"),
            ),
            html.Span("clique de novo no dia do gráfico para tirar", className="flx-filtro-dica"),
        ],
        className="flx-filtro",
        **aria(label="Filtro dos gráficos"),
    )


# ── Os cartões ───────────────────────────────────────────────────────────────

VERDE, DOURADO, AZUL, VERMELHO = "verde", "dourado", "azul", "vermelho"


def _cartao(nome: str, valor: str, sub: Any, cor: str, tom_sub: str, pe: html.Footer) -> html.Div:
    return html.Div(
        [
            html.Span(nome, className="ver-kpi-nome"),
            html.Span(valor, className="ver-kpi-valor" + (" ver-falta" if valor == "[n]" else "")),
            html.Span(sub, className=f"ver-kpi-sub ver-tom-{tom_sub}"),
            pe,
        ],
        className=f"ver-kpi ver-borda-{cor}",
    )


def _cartoes(dados: Leituras) -> html.Section:
    v = _ok(dados.versoes)
    recentes = publicacoes_em_30_dias(dados)
    ultima = recentes[0] if recentes else None
    resultado = {True: "deu certo", False: "falhou", None: ""}[ultima.deu_certo] if ultima else ""
    # Pedido de 04/12: o projeto no lugar da hora e do número do pedido.
    projeto: list[Any] = ["Maria (", html.Code(REPOSITORIO), ")"] + ([f" · {resultado}"] if resultado else [])
    cartoes = [
        _cartao(
            "Última publicação em produção",
            data_curta(ultima.quando) if ultima else ("[n]" if recentes is None else "nenhuma"),
            projeto if ultima else ["Maria (", html.Code(REPOSITORIO), f"), nos últimos {DIAS_DO_REGISTRO} dias"],
            VERMELHO if ultima and ultima.deu_certo is False else VERDE,
            VERMELHO if ultima and ultima.deu_certo is False else VERDE,
            _pe([dados.recentes[0]], dados.agora, "pedidos que entraram na main e o deploy da produção"),
        )
    ]
    if v is None:
        cartoes += [
            _cartao(n, "[n]", "sem a leitura do GitHub agora", VERDE, "suave", _pe([dados.versoes], dados.agora, c))
            for n, c in (
                ("Esperando para ir à QA", "comparação da staging com a develop"),
                ("Esperando para ir à produção", "comparação da main com a staging"),
            )
        ]
    else:
        for nome, n, iguais, onde, caminho in (
            ("Esperando para ir à QA", v.para_qa, "develop e staging estão iguais", "na develop", "comparação da staging com a develop"),
            ("Esperando para ir à produção", v.para_producao, "staging e main estão iguais", "na QA", "comparação da main com a staging"),
        ):
            sub = iguais if not n else f"{'mudança' if n == 1 else 'mudanças'} {onde}"
            cartoes.append(_cartao(nome, numero(n), sub, DOURADO if n else VERDE, DOURADO if n else VERDE, _pe([dados.versoes], dados.agora, caminho)))
    if recentes is None:
        valor, sub, tom = "[n]", "sem a leitura do GitHub agora", "suave"
    else:
        falhas = sum(1 for p in recentes if p.deu_certo is False)
        valor, sub, tom = numero(len(recentes)), ("nenhuma falhou" if not falhas else f"{numero(falhas)} com falha"), (VERMELHO if falhas else "suave")
    cartoes.append(
        _cartao(f"Publicações em {DIAS_DO_REGISTRO} dias", valor, sub, AZUL, tom, _pe(list(dados.recentes), dados.agora, "pedidos que entraram na main"))
    )
    return html.Section(cartoes, className="ver-kpis", **aria(label="Indicadores das versões"))


# ── Onde está cada versão ────────────────────────────────────────────────────


def _selo(ambiente: VersaoNoAmbiente) -> html.Span:
    texto = SELOS.get(ambiente.ramo, {}).get(ambiente.situacao)
    if texto is None:
        return html.Span("[n]", className="ver-selo ver-selo-falta", title="Sem a execução da rotina deste commit")
    return html.Span(texto, className=f"ver-selo ver-selo-{ambiente.situacao}")


def _quando(ambiente: VersaoNoAmbiente) -> str:
    momento = f"{data_curta(ambiente.quando)}, {hora_curta(ambiente.quando)}"
    if ambiente.ramo == "develop":
        return f"última mudança {momento}"
    verbo = "promovida" if ambiente.ramo == "staging" else "publicada"
    pedido = f" (#{ambiente.pedido})" if ambiente.pedido else ""
    return f"{verbo} {momento} · {_nome(ambiente.quem)}{pedido}"


def _o_que(ambiente: VersaoNoAmbiente, v: Versoes) -> str:
    if ambiente.ramo == "staging" and not v.para_qa:
        return "Igual à develop"
    if ambiente.ramo == "main" and not v.para_producao:
        return "Igual à QA"
    return limpar(ambiente.titulo or ambiente.mensagem)


def _seta(n: int) -> html.Div:
    texto = "nada esperando" if not n else f"{numero(n)} {'mudança esperando' if n == 1 else 'mudanças esperando'}"
    return html.Div(
        [
            html.Span(numero(n), className="ver-seta-n"),
            html.Span(className="ver-seta-linha", **aria(hidden="true")),
            html.Span(texto, className="ver-seta-texto"),
        ],
        className="ver-seta" + (" ver-seta-espera" if n else ""),
    )


def _trilha(dados: Leituras) -> html.Section:
    titulo = html.H2("Onde está cada versão")
    v = _ok(dados.versoes)
    pe = _pe([dados.versoes], dados.agora, "último commit de cada ramo e a rotina dele")
    if v is None:
        return html.Section([titulo, html.P("Sem a leitura do GitHub agora.", className="ver-vazio"), pe], className="quadro ver-quadro")
    esperando = {"staging": v.para_qa, "main": v.para_producao}
    pecas: list[Any] = []
    for ambiente in v.ambientes:
        if ambiente.ramo in esperando:
            pecas.append(_seta(esperando[ambiente.ramo]))
        pecas.append(
            html.Div(
                [
                    html.Div(
                        [
                            html.Span(
                                [html.Span(ambiente.nome, className="ver-amb-nome"), html.Span(f"{ambiente.ramo} · {ambiente.sha}", className="ver-amb-ramo")],
                                className="ver-amb-titulo",
                            ),
                            _selo(ambiente),
                        ],
                        className="ver-amb-topo",
                    ),
                    html.Div(
                        [html.Span(_quando(ambiente), className="ver-amb-quando"), html.Span(_o_que(ambiente, v), className="ver-amb-oque")],
                        className="ver-amb-texto",
                    ),
                ],
                className="ver-amb" + (" ver-amb-producao" if ambiente.ramo == "main" else ""),
            )
        )
    return html.Section([titulo, html.Div(pecas, className="ver-trilha"), pe], className="quadro ver-quadro", **aria(label="Onde está cada versão"))


# ── Publicações em produção ──────────────────────────────────────────────────


def _colunas(dados: Leituras, escolha: Escolha) -> html.Div:
    lista = dados.do_mes.valor or []
    n_dias = calendar.monthrange(dados.mes.year, dados.mes.month)[1]
    por_dia: dict[int, list[PublicacaoNoMes]] = {}
    for p in lista:
        por_dia.setdefault(p.quando.astimezone(FUSO).day, []).append(p)
    maior = max([1, *(len(x) for x in por_dia.values())])
    incidente = {d.day for d in dias_com_incidente(dados)}
    colunas, rotulos = [], []
    for d in range(1, n_dias + 1):
        do_dia = por_dia.get(d, [])
        falhas = sum(1 for p in do_dia if p.deu_certo is False)
        ok = len(do_dia) - falhas
        dia = date(dados.mes.year, dados.mes.month, d)
        escolhido = escolha.data == dia
        h_ok, h_falha = ok / maior * 85, falhas / maior * 85
        partes = (
            f"{len(do_dia)} {'publicação' if len(do_dia) == 1 else 'publicações'}"
            + (f", {falhas} {'falhou' if falhas == 1 else 'falharam'}" if falhas else ", todas deram certo")
            if do_dia
            else "nenhuma publicação"
        )
        rotulo = f"{dia:%d/%m}: {partes}" + ("; erro em produção" if d in incidente else "")
        colunas.append(
            html.Button(
                [
                    html.Span(className="ver-col-falha", style={"bottom": f"{h_ok:.1f}%", "height": f"{h_falha:.1f}%"}),
                    html.Span(className="ver-col-ok" + (" ver-col-ok-base" if falhas else ""), style={"height": f"{h_ok:.1f}%"}),
                    html.Span(str(len(do_dia)) if do_dia else "", className="ver-col-n", style={"bottom": f"calc({h_ok + h_falha:.1f}% + 3px)"}),
                ],
                id={"tipo": CLIQUE, "o": "dia", "v": dia.isoformat()},
                n_clicks=0,
                disabled=not do_dia,
                title=rotulo,
                className="ver-col" + (" escolhido" if escolhido else "") + (" ver-col-incidente" if d in incidente else ""),
                **aria(label=rotulo, pressed="true" if escolhido else "false"),
            )
        )
        rotulos.append(
            html.Span(
                f"{d:02d}",
                className="ver-col-dia"
                + (" ver-col-dia-incidente" if d in incidente else (" ver-col-dia-com" if do_dia else ""))
                # No celular, só os marcos: 1, 5, 10, 15, 20, 25 e 30.
                + (" ver-col-dia-marco" if d == 1 or d % 5 == 0 else ""),
            )
        )
    estilo = {"gridTemplateColumns": f"repeat({n_dias}, minmax(0, 1fr))"}
    falhas_mes = sum(1 for p in lista if p.deu_certo is False)
    descricao = f"Publicações em produção por dia em {MESES[dados.mes.month - 1]}: {len(lista)} no mês, {falhas_mes} falharam"
    return html.Div(
        [html.Div(colunas, className="ver-colunas", style=estilo), html.Div(rotulos, className="ver-dias", style=estilo, **aria(hidden="true"))],
        className="ver-grafico",
        role="group",
        **aria(label=descricao),
    )


def _incidente(dados: Leituras) -> html.Div | None:
    incidentes = incidentes_do_mes(dados)
    if not incidentes:
        return None
    textos = []
    for i in incidentes:
        fim = i.fim.astimezone(FUSO).date() if i.fim else None
        quando = f"de {i.inicio:%d/%m} a {fim:%d/%m}" if fim and fim != i.inicio.astimezone(FUSO).date() else f"em {i.inicio:%d/%m}"
        if i.fim is None:
            quando = f"desde {i.inicio:%d/%m}, ainda aberto"
        conversas = f", e {numero(i.atendimentos)} {'conversa bateu' if i.atendimentos == 1 else 'conversas bateram'} na recusa" if i.atendimentos else ""
        textos.append(
            html.Span(
                [
                    html.Strong(f"Erro em produção {quando}:"),
                    f" o Verde recusou a credencial (401 ou 403) {numero(i.recusadas)} {'vez' if i.recusadas == 1 else 'vezes'}{conversas}.",
                ],
                className="ver-incidente-texto",
            )
        )
    return html.Div(
        [html.Span(className="ver-incidente-ponto", **aria(hidden="true")), html.Div(textos, className="ver-incidente-textos")], className="ver-incidente"
    )


def _resultado(p: PublicacaoNoMes) -> html.Span:
    texto, classe = {True: ("deu certo", "ok"), False: ("falhou", "falhou"), None: ("sem o deploy lido", "falta")}[p.deu_certo]
    return html.Span(texto, className=f"ver-res ver-res-{classe}")


def publicacoes(dados: Leituras, escolha: Escolha) -> list[Any]:
    """O corpo do quadro: a legenda, o gráfico, o erro em produção, a lista e a nota."""
    if dados.do_mes.estado is Estado.INDISPONIVEL:
        return [
            html.P(["Não deu para ler o GitHub agora. ", dados.do_mes.motivo or ""], className="ver-vazio"),
            _pe([dados.do_mes], dados.agora, "pedidos que entraram na main e o deploy da produção"),
        ]
    lista = dados.do_mes.valor or []
    legenda = html.Div(
        [
            html.Span([html.Span(className="ver-leg ver-leg-ok"), "deu certo"]),
            html.Span([html.Span(className="ver-leg ver-leg-falhou"), "falhou"]),
            html.Span([html.Span(className="ver-leg ver-leg-incidente"), "erro em produção"]),
        ],
        className="ver-legenda",
    )
    dia = escolha.data if escolha.data and (escolha.data.year, escolha.data.month) == (dados.mes.year, dados.mes.month) else None
    mostrar = [p for p in lista if p.quando.astimezone(FUSO).date() == dia] if dia else lista[:NA_LISTA]
    itens = [
        html.Div(
            [
                html.Span(
                    [html.Span(data_curta(p.quando), className="ver-pub-data"), html.Span(hora_curta(p.quando), className="ver-pub-hora")],
                    className="ver-pub-quando",
                ),
                html.Span([html.Span(limpar(p.titulo), className="ver-pub-oque"), _resultado(p)], className="ver-pub-meio"),
                html.Span([html.Span(f"#{p.numero}", className="ver-pub-pr"), html.Span(_nome(p.quem), className="ver-pub-quem")], className="ver-pub-lado"),
            ],
            className="ver-pub",
        )
        for p in mostrar
    ]
    if dia:
        nota = f"Só o dia {dia:%d/%m}. Clique de novo no dia para ver o mês."
    elif len(lista) > NA_LISTA:
        nota = f"As {NA_LISTA} mais recentes do mês. As outras {numero(len(lista) - NA_LISTA)} estão no histórico completo."
    elif lista:
        nota = "Clique num dia do gráfico para ver só ele."
    else:
        nota = "Nenhuma publicação em produção neste mês."
    return [
        legenda,
        _colunas(dados, escolha),
        _incidente(dados),
        html.Div([*itens, html.Span(nota, className="ver-nota")], className="ver-pubs"),
        _pe([dados.do_mes], dados.agora, "pedidos que entraram na main e o deploy da produção"),
    ]


# ── A coluna da direita ──────────────────────────────────────────────────────


def _aberto(p: PedidoAberto, agora: datetime) -> html.Div:
    dias = (agora - p.aberto_em).days
    alerta = agora - p.aberto_em > PARADO
    return html.Div(
        [
            html.Span(
                [html.Span(numero(dias), className="ver-aberto-n"), html.Span("dia" if dias == 1 else "dias", className="ver-aberto-d")],
                className="ver-aberto-idade",
            ),
            html.Span(
                [
                    html.Span(limpar(p.titulo), className="ver-aberto-titulo"),
                    html.Span(f"#{p.numero} · aberto em {p.aberto_em:%d/%m}", className="ver-aberto-pr"),
                ],
                className="ver-aberto-texto",
            ),
        ],
        className="ver-aberto" + (" ver-aberto-alerta" if alerta else ""),
    )


def direita(dados: Leituras) -> list[Any]:
    v = _ok(dados.versoes)
    abertos = [p for p in v.abertos if p.ramo == "develop"] if v else []
    if v is None:
        corpo: list[Any] = [html.P("Sem a leitura do GitHub agora.", className="ver-vazio")]
    elif not abertos:
        corpo = [html.P(["Nenhum pedido aberto para a develop agora em ", html.Code(REPOSITORIO), "."], className="ver-vazio")]
    else:
        corpo = [_aberto(p, dados.agora) for p in sorted(abertos, key=lambda p: p.aberto_em)]
    pedidos = html.Section(
        [
            html.H2("Abertos, ainda fora da develop"),
            *corpo,
            html.Span(f"acima de {PARADO.days} dias fica em alerta", className="ver-nota"),
            _pe([dados.versoes], dados.agora, "pedidos abertos para a develop"),
        ],
        className="quadro ver-quadro ver-abertos",
        **aria(label="Pedidos abertos"),
    )
    passos = [
        html.Li(
            [
                html.Span([html.Span(n, className="ver-passo-n"), html.Span(className="ver-passo-linha") if n != "3" else None], className="ver-passo-marca"),
                html.Span(
                    [
                        html.Span([html.Code(ramo), html.Span(nome, className="ver-passo-nome")], className="ver-passo-topo"),
                        html.Span(texto, className="ver-passo-texto"),
                        html.Span(quem, className="ver-passo-quem"),
                    ],
                    className="ver-passo-corpo",
                ),
            ],
            className="ver-passo",
        )
        for n, ramo, nome, texto, quem in BRANCHES
    ]
    branches = html.Section(
        [
            html.Div(
                [
                    html.Span("COMO AS BRANCHES FUNCIONAM", className="ver-escuro-rotulo"),
                    html.Span(
                        "Toda mudança passa pelas três, nesta ordem, sempre por pedido (PR). Ninguém escreve direto na staging nem na main.",
                        className="ver-escuro-sub",
                    ),
                ],
                className="ver-escuro-topo",
            ),
            html.Ol(passos, className="ver-passos"),
        ],
        className="ver-escuro",
        **aria(label="Como as branches funcionam"),
    )
    return [pedidos, branches]


# ── A tela ───────────────────────────────────────────────────────────────────


def acima(dados: Leituras, escolha: Escolha) -> list[Any]:
    return [_filtro(escolha), _cartoes(dados), _trilha(dados)]


def _lido_em(dados: Leituras) -> str:
    return f"lido em {data_curta(dados.versoes.lido_em)}"


def layout(**_: str) -> html.Div:
    dados = ler()
    escolha = Escolha()
    trilha: list[Any] = [
        "Maria",
        " ",
        html.Span("›", **aria(hidden="true")),
        " ",
        "Técnica",
        " ",
        html.Span("›", **aria(hidden="true")),
        " ",
        "Versões e publicações",
    ]
    topo_das_publicacoes = html.Div(
        [
            html.Div([html.H2("Publicações em produção"), html.Span(resumo_do_mes(dados), id="ver-resumo", className="ver-sub")], className="ver-titulo"),
            html.Div(
                [
                    html.Div([html.P("MÊS", className="tela-filtro-rotulo"), filtro_de_mes(ID_DO_MES, dados.agora, dados.mes)], className="ver-mes"),
                    dcc.Link(
                        ["Histórico completo", icone("seguir")],
                        href="/versoes/historico",
                        className="ver-historico",
                        title="Ver o histórico completo das publicações",
                    ),
                ],
                className="ver-acoes",
            ),
        ],
        className="ver-quadro-topo",
    )
    return html.Div(
        [
            html.Div(html.P(trilha, className="flx-trilha"), className="flx-topo"),
            html.Header(
                [
                    html.Div(
                        [
                            html.H1("Versões e publicações", className="tela-nome"),
                            html.P(
                                "O que está em cada ambiente, o que espera para subir e como foi cada publicação · lido do GitHub", className="tela-pergunta"
                            ),
                        ],
                        className="ver-cabecalho-texto",
                    ),
                    html.Span(_lido_em(dados), id="ver-lido", className="ver-lido"),
                ],
                className="ver-cabecalho",
            ),
            dcc.Store(id="ver-escolha", data=escolha._asdict()),
            html.Div(acima(dados, escolha), id="ver-acima", className="ver-corpo"),
            html.Div(
                [
                    html.Section(
                        [topo_das_publicacoes, html.Div(publicacoes(dados, escolha), id="ver-publicacoes", className="ver-publicacoes")],
                        className="quadro ver-quadro ver-quadro-publicacoes",
                        **aria(label="Publicações em produção"),
                    ),
                    html.Div(direita(dados), id="ver-direita", className="ver-direita"),
                ],
                className="ver-par",
            ),
            html.Section(
                [
                    html.Span("Mesma tela, quando o repositório for ligado:", className="ver-outras-rotulo"),
                    *(html.Span(o, className="ver-outra") for o in OUTRAS),
                ],
                className="ver-outras",
            ),
            html.Div(lista_de_fontes(dados.todas(), dados.agora), id="ver-fontes"),
        ],
        className="tela tela-larga flx-tela ver-tela",
    )


@callback(
    Output("ver-acima", "children"),
    Output("ver-lido", "children"),
    Output("ver-resumo", "children"),
    Output("ver-publicacoes", "children"),
    Output("ver-direita", "children"),
    Output("ver-fontes", "children"),
    Input("relogio", "n_intervals"),
    Input(f"{ID_DO_MES}-mes", "value"),
    Input("ver-escolha", "data"),
)
def atualizar(_: int | None, mes: str | None, guardado: Any) -> tuple[Any, ...]:
    dados = ler(mes)
    escolha = Escolha.de(guardado)
    return (
        acima(dados, escolha),
        _lido_em(dados),
        resumo_do_mes(dados),
        publicacoes(dados, escolha),
        direita(dados),
        lista_de_fontes(dados.todas(), dados.agora),
    )


@callback(
    Output("ver-escolha", "data"),
    Input({"tipo": CLIQUE, "o": ALL, "v": ALL}, "n_clicks"),
    Input(f"{ID_DO_MES}-mes", "value"),
    State("ver-escolha", "data"),
    prevent_initial_call=True,
)
def escolher(_cliques: list[Any], _mes: Any, guardado: Any) -> Any:
    gatilho = dash.ctx.triggered_id
    atual = Escolha.de(guardado)
    # Trocar o mês tira o dia, como no desenho.
    if gatilho == f"{ID_DO_MES}-mes":
        if atual.dia is None:
            raise PreventUpdate
        return Escolha()._asdict()
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    # Um botão que acabou de nascer na tela redesenhada também dispara, sem clique.
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    return proxima(atual, gatilho)._asdict()
