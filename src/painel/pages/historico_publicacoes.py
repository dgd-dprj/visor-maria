"""Tela Histórico de publicações, como no desenho (PublicacoesHistorico.dc.html, 04/12): todas as
publicações da Maria em produção, mês a mês, com quem publicou e se deu certo.

De cima para baixo: a volta para Versões e publicações, o título com o calendário do mês, os quatro
últimos meses em cartões, o calendário do mês (dia a dia, com as que deram certo e os erros) e a
tabela das publicações, com o filtro do resultado. Os erros em produção que não vieram de uma
publicação (a credencial do Verde recusada) entram no calendário e na tabela, um por dia enquanto duram.

O pé da tabela escreve com setas de onde vêm os dados (pedido de 04/12, como em Versões e publicações).
A tela fica dentro de Versões e publicações (/versoes/historico): o menu acende a de cima.
"""

from __future__ import annotations

import calendar
import re
from concurrent.futures import Future
from datetime import date, datetime, timedelta
from functools import partial
from typing import Any, NamedTuple

import dash
from dash import ALL, Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel.componentes.blocos import aria, icone, lista_de_fontes, nota_de_fonte
from painel.componentes.cabecalho import filtro_de_mes, registrar_calendario
from painel.componentes.formato import MESES, hora_curta, numero, sem_hifen
from painel.dados import obter_fonte
from painel.dados.fontes import NOMES_NO_GITHUB, REPOSITORIOS
from painel.dados.modelo import FUSO, Ambiente, Estado, IncidenteDeCredencial, Leitura, PublicacaoNoMes
from painel.dados.telas import ler_ja

ENDERECO = "/versoes/historico"
dash.register_page(__name__, path=ENDERECO, name="Histórico de publicações", order=21, title="Histórico de publicações · Visor")

ID_DO_MES = "hist-pub-mes"
registrar_calendario(ID_DO_MES)
CLIQUE = "hist-pub-clique"
CLIQUE_DO_MES = "hist-pub-mes-cartao"
REPOSITORIO = REPOSITORIOS["Maria"]
MESES_NOS_CARTOES = 4
SEMANA = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
RESULTADOS = (("todas", "Todas"), ("ok", "Deram certo"), ("falha", "Com erro"))
GITMOJI = re.compile(r"^(:[a-z_]+:\s*)+")
# O tipo do commit no começo do título ("release:", "feat(api):", "fix:").
TIPO = re.compile(r"^[a-z]+(\([^)]*\))?!?:\s*", re.IGNORECASE)
# A promoção de um ramo para outro, como o Ícaro escreve: o que entrou vem entre parênteses ou depois de ":".
PROMOCAO = re.compile(
    r"^(?:promove|promover|promoção)\b.*?\bpara\s+(?:a\s+)?(?:staging|main|produção)\s*(?:\((?P<entre>.*)\)|:\s*(?P<depois>.*))?$",
    re.IGNORECASE,
)
NUMERO_DE_ISSUE = re.compile(r"\s*\(#\d+\)")
PROMOCAO_SEM_DESCRICAO = "Promoção da staging para a produção"


def limpar(titulo: str) -> str:
    """O título como se lê, como no desenho (PublicacoesHistorico.dc.html): sem o emoji, sem o tipo do commit,
    sem "Promove staging para main" (fica o que entrou), sem os números de issue e sem hífen (regra de texto)."""
    texto = TIPO.sub("", GITMOJI.sub("", titulo).strip()).strip()
    promocao = PROMOCAO.match(texto)
    if promocao:
        texto = (promocao.group("entre") or promocao.group("depois") or "").strip() or PROMOCAO_SEM_DESCRICAO
    texto = NUMERO_DE_ISSUE.sub("", texto).strip()
    texto = texto[:1].upper() + texto[1:]
    # "e-mail" vira "email" (a forma do Visor), e não "e mail".
    return sem_hifen(re.sub(r"\b([eE])-mail", r"\1mail", texto)).strip()


def _nome_do_mes(mes: date) -> str:
    nome = MESES[mes.month - 1]
    return f"{nome[:1].upper()}{nome[1:]} de {mes.year}"


def _meses_ate(mes: date, quantos: int) -> list[date]:
    """Os `quantos` meses até `mes`, do mais antigo ao mais novo."""
    saida = [mes.replace(day=1)]
    while len(saida) < quantos:
        saida.insert(0, (saida[0] - timedelta(days=1)).replace(day=1))
    return saida


# ── O que se escolheu ────────────────────────────────────────────────────────


class Escolha(NamedTuple):
    dia: str | None = None
    res: str = "todas"

    @staticmethod
    def de(guardado: Any) -> Escolha:
        if not isinstance(guardado, dict):
            return Escolha()
        dia, res = guardado.get("dia"), guardado.get("res")
        try:
            dia = date.fromisoformat(dia).isoformat() if isinstance(dia, str) else None
        except ValueError:
            dia = None
        return Escolha(dia, res if res in dict(RESULTADOS) else "todas")

    @property
    def data(self) -> date | None:
        return date.fromisoformat(self.dia) if self.dia else None


def proxima(atual: Escolha, gatilho: Any) -> Escolha:
    if not isinstance(gatilho, dict):
        return atual
    o, v = gatilho.get("o"), str(gatilho.get("v", ""))
    if o == "dia":
        return atual._replace(dia=None if atual.dia == v else Escolha.de({"dia": v}).dia)
    if o == "res" and v in dict(RESULTADOS):
        return atual._replace(res=v)
    return atual


# ── As leituras ──────────────────────────────────────────────────────────────


class Leituras(NamedTuple):
    agora: datetime
    mes: date
    por_mes: dict[date, Leitura[list[PublicacaoNoMes]]]
    incidentes: Leitura[list[IncidenteDeCredencial]]

    @property
    def do_mes(self) -> Leitura[list[PublicacaoNoMes]]:
        return self.por_mes[self.mes]

    @property
    def cartoes(self) -> list[date]:
        return _meses_ate(self.agora.astimezone(FUSO).date(), MESES_NOS_CARTOES)

    def todas(self) -> list[Leitura[Any]]:
        return [*self.por_mes.values(), self.incidentes]


def mes_de(texto: Any, agora: datetime) -> date:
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
    meses = list(dict.fromkeys([*_meses_ate(agora.astimezone(FUSO).date(), MESES_NOS_CARTOES), escolhido]))
    fonte = obter_fonte()
    pedidos: dict[date, Future[Any]] = {m: ler_ja(partial(fonte.publicacoes_da_maria, m)) for m in meses}
    incidentes = ler_ja(fonte.incidentes_de_credencial)
    return Leituras(agora, escolhido, {m: f.result() for m, f in pedidos.items()}, incidentes.result())


# ── As contas ────────────────────────────────────────────────────────────────


class Incidente(NamedTuple):
    inicio: date
    fim: date  # o último dia com erro (hoje, se ainda aberto)
    hora: str
    texto: str


def incidentes(dados: Leituras) -> list[Incidente]:
    """Os erros em produção (a credencial do Verde recusada na produção), com o primeiro e o último dia."""
    saida = []
    for i in dados.incidentes.valor or [] if dados.incidentes.estado is Estado.OK else []:
        if i.ambiente is not Ambiente.PRODUCAO:
            continue
        fim = (i.fim or dados.agora).astimezone(FUSO)
        volta = f" Voltou em {fim:%d/%m}, às {fim:%H:%M}." if i.fim else " Ainda não voltou."
        conversas = f", e {numero(i.atendimentos)} {'conversa bateu' if i.atendimentos == 1 else 'conversas bateram'} na recusa" if i.atendimentos else ""
        texto = f"O Verde recusou a credencial (401 ou 403) {numero(i.recusadas)} {'vez' if i.recusadas == 1 else 'vezes'}{conversas}.{volta}"
        saida.append(Incidente(i.inicio.astimezone(FUSO).date(), fim.date(), hora_curta(i.inicio), texto))
    return saida


def incidentes_no_dia(dados: Leituras, dia: date) -> list[Incidente]:
    return [i for i in incidentes(dados) if i.inicio <= dia <= i.fim]


def dias_com_erro_no_mes(dados: Leituras, mes: date) -> int:
    ultimo = mes.replace(day=calendar.monthrange(mes.year, mes.month)[1])
    dias: set[date] = set()
    for i in incidentes(dados):
        d = max(i.inicio, mes)
        while d <= min(i.fim, ultimo):
            dias.add(d)
            d += timedelta(days=1)
    return len(dias)


class Linha(NamedTuple):
    dia: date
    data: str
    hora: str
    pedido: str
    oque: str
    quem: str
    resultado: str  # "deu certo", "falhou", "sem o deploy lido" ou "erro em produção"
    erro: bool


def linhas(dados: Leituras, escolha: Escolha) -> list[Linha]:
    """As publicações do mês (ou do dia) e os erros em produção, do dia mais novo ao mais velho."""
    dia = escolha.data if escolha.data and (escolha.data.year, escolha.data.month) == (dados.mes.year, dados.mes.month) else None
    saida = []
    for p in dados.do_mes.valor or []:
        quando = p.quando.astimezone(FUSO)
        if dia and quando.date() != dia:
            continue
        resultado = {True: "deu certo", False: "falhou", None: "sem o deploy lido"}[p.deu_certo]
        saida.append(
            Linha(
                quando.date(),
                f"{quando:%d/%m}",
                f"{quando:%H:%M}",
                f"#{p.numero}",
                limpar(p.titulo),
                NOMES_NO_GITHUB.get(p.quem, p.quem),
                resultado,
                p.deu_certo is False,
            )
        )
    ultimo = dados.mes.replace(day=calendar.monthrange(dados.mes.year, dados.mes.month)[1])
    for i in incidentes(dados):
        if i.fim < dados.mes or i.inicio > ultimo or (dia and not i.inicio <= dia <= i.fim):
            continue
        de, ate = max(i.inicio, dados.mes), min(i.fim, ultimo)
        data = f"{dia:%d/%m}" if dia else (f"{de:%d} a {ate:%d/%m}" if de != ate else f"{de:%d/%m}")
        saida.append(Linha(dia or de, data, i.hora, "sem pedido", i.texto, "não veio de publicação", "erro em produção", True))
    if escolha.res == "ok":
        saida = [linha for linha in saida if not linha.erro]
    elif escolha.res == "falha":
        saida = [linha for linha in saida if linha.erro]
    return sorted(saida, key=lambda linha: (linha.dia, linha.hora), reverse=True)


# ── Pedaços ──────────────────────────────────────────────────────────────────


def _pe(dados: Leituras, *leituras: Leitura[Any]) -> html.Footer:
    caminho = [html.Code(REPOSITORIO), "pedidos que entraram na main e o deploy da produção"]
    return html.Footer([nota_de_fonte(list(leituras), dados.agora, caminho)], className="ver-pe hpub-pe")


def _cartoes_dos_meses(dados: Leituras) -> html.Section:
    cartoes = []
    for mes in dados.cartoes:
        leitura = dados.por_mes.get(mes)
        lista = leitura.valor or [] if leitura is not None and leitura.estado is not Estado.INDISPONIVEL else None
        escolhido = mes == dados.mes
        if lista is None:
            n, nota = "[n]", "sem a leitura do GitHub agora"
        else:
            falhas = sum(1 for p in lista if p.deu_certo is False)
            nota = f"{numero(falhas)} {'falhou' if falhas == 1 else 'falharam'}" if falhas else ("nenhuma falhou" if lista else "nenhuma publicação")
            erros = dias_com_erro_no_mes(dados, mes)
            if erros:
                nota += f" · {numero(erros)} {'dia' if erros == 1 else 'dias'} com erro em produção"
            n = numero(len(lista))
        cartoes.append(
            html.Button(
                [
                    html.Span(_nome_do_mes(mes), className="hpub-mes-nome"),
                    html.Span(n, className="hpub-mes-n" + (" ver-falta" if n == "[n]" else "")),
                    html.Span(nota, className="hpub-mes-nota"),
                ],
                id={"tipo": CLIQUE_DO_MES, "v": f"{mes:%Y-%m}"},
                n_clicks=0,
                className="hpub-mes" + (" escolhido" if escolhido else ""),
                **aria(pressed="true" if escolhido else "false"),
            )
        )
    return html.Section(cartoes, className="hpub-meses", **aria(label="Meses"))


def _calendario(dados: Leituras, escolha: Escolha) -> html.Section:
    mes = dados.mes
    lista = dados.do_mes.valor or []
    inicio = date(mes.year, mes.month, 1).weekday()  # segunda é 0, como o desenho
    celulas: list[Any] = [html.Span(className="hpub-dia hpub-dia-vazio", **aria(hidden="true")) for _ in range(inicio)]
    for d in range(1, calendar.monthrange(mes.year, mes.month)[1] + 1):
        dia = date(mes.year, mes.month, d)
        do_dia = [p for p in lista if p.quando.astimezone(FUSO).date() == dia]
        ok = sum(1 for p in do_dia if p.deu_certo is not False)
        erros = sum(1 for p in do_dia if p.deu_certo is False) + (1 if incidentes_no_dia(dados, dia) else 0)
        tem = bool(do_dia) or bool(erros)
        escolhido = escolha.data == dia
        rotulo = (
            f"{dia:%d/%m}: "
            + (f"{ok} {'publicação deu certo' if ok == 1 else 'publicações deram certo'}" if ok else "nenhuma publicação que deu certo")
            + (f", {erros} {'erro' if erros == 1 else 'erros'}" if erros else ", nenhum erro")
        )
        tom = " hpub-dia-escolhido" if escolhido else (" hpub-dia-erro" if erros else (" hpub-dia-ok" if ok else ""))
        celulas.append(
            html.Button(
                [
                    html.Span(str(d), className="hpub-dia-d"),
                    html.Span(
                        [html.Span(str(ok) if ok else "", className="hpub-dia-n"), html.Span(str(erros) if erros else "", className="hpub-dia-e")],
                        className="hpub-dia-conta",
                    ),
                ],
                id={"tipo": CLIQUE, "o": "dia", "v": dia.isoformat()},
                n_clicks=0,
                disabled=not tem,
                title=rotulo,
                className="hpub-dia" + tom,
                **aria(label=rotulo, pressed="true" if escolhido else "false"),
            )
        )
    return html.Section(
        [
            html.Div([html.H2(_nome_do_mes(mes)), html.Span("clique num dia", className="hpub-sub")], className="hpub-quadro-topo"),
            html.Div([html.Span(s, className="hpub-semana") for s in SEMANA], className="hpub-grade", **aria(hidden="true")),
            html.Div(celulas, className="hpub-grade", role="group", **aria(label=f"Calendário de {_nome_do_mes(mes)}: {len(lista)} publicações")),
            html.Div(
                [
                    html.Span([html.Strong("2", className="hpub-leg-n"), "publicações que deram certo"]),
                    html.Span([html.Strong("1", className="hpub-leg-e"), "erros: publicação que falhou ou erro em produção"]),
                ],
                className="hpub-legenda",
            ),
        ],
        className="ver-quadro hpub-calendario",
        **aria(label="Calendário do mês"),
    )


def _tabela(dados: Leituras, escolha: Escolha) -> html.Section:
    dia = escolha.data if escolha.data and (escolha.data.year, escolha.data.month) == (dados.mes.year, dados.mes.month) else None
    titulo = f"Publicações de {dia:%d/%m}" if dia else f"Publicações de {MESES[dados.mes.month - 1]}"
    botoes = [
        html.Button(
            nome,
            id={"tipo": CLIQUE, "o": "res", "v": chave},
            n_clicks=0,
            className="hpub-res" + (" escolhido" if escolha.res == chave else ""),
            **aria(pressed="true" if escolha.res == chave else "false"),
        )
        for chave, nome in RESULTADOS
    ]
    topo = html.Div([html.H2(titulo), html.Div(botoes, className="hpub-resultados", role="group", **aria(label="Resultado"))], className="hpub-quadro-topo")
    if dados.do_mes.estado is Estado.INDISPONIVEL:
        return html.Section(
            [topo, html.P(["Não deu para ler o GitHub agora. ", dados.do_mes.motivo or ""], className="ver-vazio"), _pe(dados, dados.do_mes)],
            className="quadro ver-quadro hpub-tabela-quadro",
        )
    corpo = [
        html.Tr(
            [
                html.Td(linha.data, className="hpub-data"),
                html.Td(linha.hora, className="hpub-hora"),
                html.Td(html.Span(linha.pedido, className="ver-pub-pr")),
                html.Td(linha.oque),
                html.Td(linha.quem),
                html.Td(
                    html.Span(
                        linha.resultado,
                        className="ver-res "
                        + ("ver-res-falhou" if linha.erro else ("ver-res-falta" if linha.resultado == "sem o deploy lido" else "ver-res-ok")),
                    )
                ),
            ]
        )
        for linha in linhas(dados, escolha)
    ]
    cabeca = html.Thead(html.Tr([html.Th(t) for t in ("DATA", "HORA", "PEDIDO", "O QUE MUDOU", "QUEM PUBLICOU", "RESULTADO")]))
    pecas: list[Any] = [topo, html.Div(html.Table([cabeca, html.Tbody(corpo)], className="hpub-tabela"), className="hpub-rolagem")]
    if not corpo:
        pecas.append(html.Span("Nenhuma publicação com esse filtro.", className="ver-vazio"))
    pecas.append(html.Span("Fonte: as publicações da main no GitHub e a rotina de deploy da produção. Hora de Brasília.", className="ver-nota"))
    pecas.append(_pe(dados, dados.do_mes))
    return html.Section(pecas, className="quadro ver-quadro hpub-tabela-quadro", **aria(label="Publicações"))


# ── A tela ───────────────────────────────────────────────────────────────────


def corpo(dados: Leituras, escolha: Escolha) -> list[Any]:
    return [_cartoes_dos_meses(dados), html.Div([_calendario(dados, escolha), _tabela(dados, escolha)], className="hpub-par")]


def layout(**_: str) -> html.Div:
    dados = ler()
    return html.Div(
        [
            dcc.Link([icone("voltar"), "Versões e publicações"], href="/versoes", className="hpub-voltar"),
            html.Header(
                [
                    html.Div(
                        [
                            html.Span("MARIA · TÉCNICA", className="hpub-sobre"),
                            html.H1("Histórico de publicações", className="tela-nome"),
                            html.P("Todas as publicações em produção, mês a mês, com quem publicou e se deu certo.", className="tela-pergunta"),
                        ],
                        className="ver-cabecalho-texto",
                    ),
                    html.Div([html.P("MÊS", className="tela-filtro-rotulo"), filtro_de_mes(ID_DO_MES, dados.agora, dados.mes)], className="ver-mes"),
                ],
                className="ver-cabecalho",
            ),
            dcc.Store(id="hist-pub-escolha", data=Escolha()._asdict()),
            html.Div(corpo(dados, Escolha()), id="hist-pub-corpo", className="ver-corpo"),
            html.Div(lista_de_fontes(dados.todas(), dados.agora), id="hist-pub-fontes"),
        ],
        className="tela tela-larga flx-tela ver-tela hpub-tela",
    )


@callback(
    Output("hist-pub-corpo", "children"),
    Output("hist-pub-fontes", "children"),
    Input("relogio", "n_intervals"),
    Input(f"{ID_DO_MES}-mes", "value"),
    Input("hist-pub-escolha", "data"),
)
def atualizar(_: int | None, mes: str | None, guardado: Any) -> tuple[Any, ...]:
    dados = ler(mes)
    return corpo(dados, Escolha.de(guardado)), lista_de_fontes(dados.todas(), dados.agora)


@callback(
    Output(f"{ID_DO_MES}-mes", "value", allow_duplicate=True),
    Input({"tipo": CLIQUE_DO_MES, "v": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def escolher_o_mes(_cliques: list[Any]) -> Any:
    """O cartão de um mês põe aquele mês no calendário (que também diz o mês escolhido)."""
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    return gatilho.get("v")


@callback(
    Output("hist-pub-escolha", "data"),
    Input({"tipo": CLIQUE, "o": ALL, "v": ALL}, "n_clicks"),
    Input(f"{ID_DO_MES}-mes", "value"),
    State("hist-pub-escolha", "data"),
    prevent_initial_call=True,
)
def escolher(_cliques: list[Any], _mes: Any, guardado: Any) -> Any:
    gatilho = dash.ctx.triggered_id
    atual = Escolha.de(guardado)
    # Trocar o mês tira o dia, como no desenho.
    if gatilho == f"{ID_DO_MES}-mes":
        if atual.dia is None:
            raise PreventUpdate
        return atual._replace(dia=None)._asdict()
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    return proxima(atual, gatilho)._asdict()
