"""Tela Histórico de publicações, como no desenho (PublicacoesHistorico.dc.html, 04/12): todas as
publicações da Maria em produção, mês a mês, com quem publicou e se deu certo.

De cima para baixo: a volta para Versões e publicações, a trilha com o período e o horário, o título,
o filtro das publicações, os quatro últimos meses em cartões, o calendário do período (dia a dia, com as
que deram certo e os erros) e a tabela das publicações, com o filtro do resultado. Os erros em produção
que não vieram de uma publicação (a credencial do Verde recusada) entram no calendário e na tabela, um
por dia enquanto duram.

11/12: o mês do alto virou o calendário de dois meses e a régua de horas, os mesmos das outras telas. A
tela abre no mês corrente, como antes. O período e o horário filtram o calendário e a tabela; os cartões
dos meses contam sempre o mês inteiro. O endereço guarda ?periodo=, ?de=&ate=, ?mes= e ?horas=; os
links antigos com ?mes= continuam abrindo aquele mês.

O pé da tabela escreve com setas de onde vêm os dados (pedido de 04/12, como em Versões e publicações).
A tela fica dentro de Versões e publicações (/versoes/historico): o menu acende a de cima.
"""

from __future__ import annotations

import calendar
from concurrent.futures import Future
from datetime import date, datetime, time, timedelta
from functools import partial
from typing import Any, NamedTuple

import dash
from dash import ALL, Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import periodo
from painel.componentes import filtro_de_dia, intervalo, regua
from painel.componentes.blocos import aria, icone, lista_de_fontes, nota_de_fonte
from painel.componentes.conversas import escrever_faixa, faixa_de_horas
from painel.componentes.formato import MESES, hora_curta, numero
from painel.componentes.mudancas import titulo_curto
from painel.dados import fontes, obter_fonte
from painel.dados.fontes import NOMES_NO_GITHUB, REPOSITORIOS
from painel.dados.modelo import FUSO, Ambiente, Estado, IncidenteDeCredencial, Leitura, PublicacaoNoMes
from painel.dados.telas import ler_ja

ENDERECO = "/versoes/historico"
dash.register_page(__name__, path=ENDERECO, name="Histórico de publicações", order=21, title="Histórico de publicações · Visor")

# 11/12: o período e o horário, os mesmos das outras telas. O padrão é o mês corrente, como antes.
TELA = "historico-publicacoes"
ID_DO_PERIODO = "hist-pub-periodo"
PADRAO = periodo.Escolha.MES
intervalo.registrar(ID_DO_PERIODO, TELA, PADRAO, com_ligados=False)
ID_DAS_HORAS = "hist-pub-horas"
regua.registrar(ID_DAS_HORAS)
TIRAR, ID_DOS_FILTROS = "hist-pub-tirar", "hist-pub-filtros"
NOMES_DA_REGUA = ("publicação", "publicações")
CLIQUE = "hist-pub-clique"
CLIQUE_DO_MES = "hist-pub-mes-cartao"
REPOSITORIO = REPOSITORIOS["Maria"]
MESES_NOS_CARTOES = 4
SEMANA = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
RESULTADOS = (("todas", "Todas"), ("ok", "Deram certo"), ("falha", "Com erro"))
# A limpeza do título é comum ao Histórico e a Todas as mudanças (componentes/mudancas.py).
limpar = titulo_curto


def _nome_do_mes(mes: date) -> str:
    nome = MESES[mes.month - 1]
    return f"{nome[:1].upper()}{nome[1:]} de {mes.year}"


def _meses_ate(mes: date, quantos: int) -> list[date]:
    """Os `quantos` meses até `mes`, do mais antigo ao mais novo."""
    saida = [mes.replace(day=1)]
    while len(saida) < quantos:
        saida.insert(0, (saida[0] - timedelta(days=1)).replace(day=1))
    return saida


def meses_do_periodo(p: periodo.Periodo) -> list[date]:
    """O primeiro dia de cada mês que o período toca, do mais antigo ao mais novo."""
    saida = [p.primeiro_dia.replace(day=1)]
    while saida[-1] < p.ultimo_dia.replace(day=1):
        saida.append((saida[-1].replace(day=28) + timedelta(days=4)).replace(day=1))
    return saida


def no_padrao(p: periodo.Periodo) -> bool:
    """O período com que a tela abre: o mês corrente ("Este mês" dá o mesmo)."""
    return p.escolha is PADRAO and p.primeiro_dia == p.agora.astimezone(FUSO).date().replace(day=1)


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
    periodo: periodo.Periodo
    por_mes: dict[date, Leitura[list[PublicacaoNoMes]]]
    incidentes: Leitura[list[IncidenteDeCredencial]]
    faixa: tuple[int, int] | None = None

    @property
    def mes(self) -> date:
        """O primeiro dia do mês em que o período termina (o mês corrente, no padrão)."""
        return self.periodo.ultimo_dia.replace(day=1)

    @property
    def do_periodo(self) -> list[Leitura[list[PublicacaoNoMes]]]:
        return [self.por_mes[m] for m in meses_do_periodo(self.periodo)]

    @property
    def cartoes(self) -> list[date]:
        return _meses_ate(self.agora.astimezone(FUSO).date(), MESES_NOS_CARTOES)

    def todas(self) -> list[Leitura[Any]]:
        return [*self.por_mes.values(), self.incidentes]


def ler(guardado: Any = None, faixa: tuple[int, int] | None = None) -> Leituras:
    """Os meses que o período toca e os quatro dos cartões, cada um uma vez: o mês que já passou fica
    guardado sem prazo (consultas.py), então trocar o período não repete a leitura do GitHub."""
    agora = datetime.now(FUSO)
    p = intervalo.montar(guardado, agora, PADRAO)
    meses = list(dict.fromkeys([*_meses_ate(agora.astimezone(FUSO).date(), MESES_NOS_CARTOES), *meses_do_periodo(p)]))
    fonte = obter_fonte()
    pedidos: dict[date, Future[Any]] = {m: ler_ja(partial(fonte.publicacoes_da_maria, m)) for m in meses}
    incidentes = ler_ja(fonte.incidentes_de_credencial)
    return Leituras(agora, p, {m: f.result() for m, f in pedidos.items()}, incidentes.result(), faixa)


# ── As contas ────────────────────────────────────────────────────────────────


class Incidente(NamedTuple):
    inicio: date
    fim: date  # o último dia com erro (hoje, se ainda aberto)
    hora: str
    texto: str
    comeco: datetime | None = None
    termino: datetime | None = None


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
        saida.append(Incidente(i.inicio.astimezone(FUSO).date(), fim.date(), hora_curta(i.inicio), texto, i.inicio.astimezone(FUSO), fim))
    return saida


def na_faixa(i: Incidente, dia: date, faixa: tuple[int, int] | None) -> bool:
    """O erro estava acontecendo naquele dia e, com a régua, em algum momento das horas dela."""
    if not i.inicio <= dia <= i.fim:
        return False
    if faixa is None or i.comeco is None or i.termino is None:
        return True
    de = datetime.combine(dia, time(), tzinfo=FUSO) + timedelta(hours=faixa[0])
    ate = datetime.combine(dia, time(), tzinfo=FUSO) + timedelta(hours=faixa[1])
    return i.comeco < ate and i.termino > de


def incidentes_no_dia(dados: Leituras, dia: date) -> list[Incidente]:
    return [i for i in incidentes(dados) if na_faixa(i, dia, dados.faixa)]


def dias_com_erro_no_mes(dados: Leituras, mes: date) -> int:
    """Para os cartões: o mês inteiro, todas as horas."""
    ultimo = mes.replace(day=calendar.monthrange(mes.year, mes.month)[1])
    dias: set[date] = set()
    for i in incidentes(dados):
        d = max(i.inicio, mes)
        while d <= min(i.fim, ultimo):
            dias.add(d)
            d += timedelta(days=1)
    return len(dias)


def publicacoes(dados: Leituras) -> list[PublicacaoNoMes]:
    """As publicações dos dias do período e, com a régua, das horas dela (hora de Brasília)."""
    p, faixa = dados.periodo, dados.faixa
    saida: dict[int, PublicacaoNoMes] = {}
    for leitura in dados.do_periodo:
        for pub in leitura.valor or [] if leitura.estado is not Estado.INDISPONIVEL else []:
            quando = pub.quando.astimezone(FUSO)
            if p.primeiro_dia <= quando.date() <= p.ultimo_dia and (faixa is None or faixa[0] <= quando.hour < faixa[1]):
                saida[pub.numero] = pub
    return sorted(saida.values(), key=lambda pub: pub.quando, reverse=True)


def por_hora(dados: Leituras) -> list[int]:
    """Quantas publicações houve em cada hora do dia, nos dias do período, para as barras da régua."""
    horas = [0] * 24
    for pub in publicacoes(dados._replace(faixa=None)):
        horas[pub.quando.astimezone(FUSO).hour] += 1
    return horas


def antes_dos_logs(dados: Leituras) -> bool:
    """Os erros em produção vêm dos logs, que guardam só os últimos 30 dias."""
    return dados.periodo.primeiro_dia < fontes.primeiro_dia_nos_logs(dados.agora)


class Linha(NamedTuple):
    dia: date
    data: str
    hora: str
    pedido: str
    oque: str
    quem: str
    resultado: str  # "deu certo", "falhou", "sem o deploy lido" ou "erro em produção"
    erro: bool


def dia_escolhido(dados: Leituras, escolha: Escolha) -> date | None:
    """O dia clicado no calendário, se ainda está no período."""
    d = escolha.data
    return d if d is not None and dados.periodo.primeiro_dia <= d <= dados.periodo.ultimo_dia else None


def linhas(dados: Leituras, escolha: Escolha) -> list[Linha]:
    """As publicações do período (ou do dia) e os erros em produção, do dia mais novo ao mais velho."""
    dia = dia_escolhido(dados, escolha)
    saida = []
    for p in publicacoes(dados):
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
    primeiro, ultimo = dados.periodo.primeiro_dia, dados.periodo.ultimo_dia
    for i in incidentes(dados):
        dias = [d for d in ([dia] if dia else dados.periodo.dias) if na_faixa(i, d, dados.faixa)]
        if not dias or i.fim < primeiro or i.inicio > ultimo:
            continue
        de, ate = dias[0], dias[-1]
        if de == ate:
            data = f"{de:%d/%m}"
        else:
            data = f"{de:%d} a {ate:%d/%m}" if de.month == ate.month else f"{de:%d/%m} a {ate:%d/%m}"
        saida.append(Linha(de, data, i.hora, "sem pedido", i.texto, "não veio de publicação", "erro em produção", True))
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
        escolhido = dados.periodo.escolha is periodo.Escolha.MES and mes == dados.periodo.primeiro_dia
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


def _grade_do_mes(dados: Leituras, escolha: Escolha, mes: date, lista: list[PublicacaoNoMes]) -> list[Any]:
    """As células de um mês, só com os dias do período (os outros ficam vazios), segunda primeiro."""
    p = dados.periodo
    inicio = date(mes.year, mes.month, 1).weekday()  # segunda é 0, como o desenho
    celulas: list[Any] = [html.Span(className="hpub-dia hpub-dia-vazio", **aria(hidden="true")) for _ in range(inicio)]
    for d in range(1, calendar.monthrange(mes.year, mes.month)[1] + 1):
        dia = date(mes.year, mes.month, d)
        if not p.primeiro_dia <= dia <= p.ultimo_dia:
            celulas.append(html.Span(className="hpub-dia hpub-dia-vazio", **aria(hidden="true")))
            continue
        do_dia = [pub for pub in lista if pub.quando.astimezone(FUSO).date() == dia]
        ok = sum(1 for pub in do_dia if pub.deu_certo is not False)
        erros = sum(1 for pub in do_dia if pub.deu_certo is False) + (1 if incidentes_no_dia(dados, dia) else 0)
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
    return celulas


def _titulo_do_periodo(dados: Leituras) -> str:
    p = dados.periodo
    texto = _nome_do_mes(p.primeiro_dia) if p.escolha is periodo.Escolha.MES else periodo.curto(p)
    return texto + (f", {escrever_faixa(dados.faixa)}" if dados.faixa else "")


def _calendario(dados: Leituras, escolha: Escolha) -> html.Section:
    lista = publicacoes(dados)
    meses = meses_do_periodo(dados.periodo)
    pecas: list[Any] = [
        html.Div([html.H2(_titulo_do_periodo(dados)), html.Span("clique num dia", className="hpub-sub")], className="hpub-quadro-topo"),
        html.Div([html.Span(s, className="hpub-semana") for s in SEMANA], className="hpub-grade", **aria(hidden="true")),
    ]
    for mes in meses:
        if len(meses) > 1:
            pecas.append(html.Span(_nome_do_mes(mes), className="hpub-sub"))
        pecas.append(
            html.Div(
                _grade_do_mes(dados, escolha, mes, lista),
                className="hpub-grade",
                role="group",
                **aria(label=f"Calendário de {_nome_do_mes(mes)}"),
            )
        )
    pecas.append(
        html.Div(
            [
                html.Span([html.Strong("2", className="hpub-leg-n"), "publicações que deram certo"]),
                html.Span([html.Strong("1", className="hpub-leg-e"), "erros: publicação que falhou ou erro em produção"]),
            ],
            className="hpub-legenda",
        )
    )
    return html.Section(pecas, className="ver-quadro hpub-calendario", **aria(label=f"Calendário do período: {len(lista)} publicações"))


def _tabela(dados: Leituras, escolha: Escolha) -> html.Section:
    dia = dia_escolhido(dados, escolha)
    p = dados.periodo
    if dia:
        titulo = f"Publicações de {dia:%d/%m}"
    elif p.escolha is periodo.Escolha.MES:
        titulo = f"Publicações de {MESES[p.primeiro_dia.month - 1]}"
    else:
        titulo = f"Publicações de {periodo.curto(p)}"
    if dados.faixa:
        titulo += f", {escrever_faixa(dados.faixa)}"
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
    do_periodo = dados.do_periodo
    sem_leitura = [leitura for leitura in do_periodo if leitura.estado is Estado.INDISPONIVEL]
    if sem_leitura and len(sem_leitura) == len(do_periodo):
        return html.Section(
            [topo, html.P(["Não deu para ler o GitHub agora. ", sem_leitura[0].motivo or ""], className="ver-vazio"), _pe(dados, *do_periodo)],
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
    if sem_leitura:
        pecas.append(html.Span("Não deu para ler o GitHub de parte do período agora: a tabela mostra só o que foi lido.", className="ver-nota"))
    if antes_dos_logs(dados):
        pecas.append(
            html.Span(
                f"Os erros em produção vêm dos logs, que guardam só os últimos {fontes.DIAS_DO_REGISTRO} dias: antes disso, a tabela mostra só as publicações.",
                className="ver-nota",
            )
        )
    pecas.append(html.Span("Fonte: as publicações da main no GitHub e a rotina de deploy da produção. Hora de Brasília.", className="ver-nota"))
    pecas.append(_pe(dados, *do_periodo))
    return html.Section(pecas, className="quadro ver-quadro hpub-tabela-quadro", **aria(label="Publicações"))


def _filtro(p: periodo.Periodo, faixa: tuple[int, int] | None) -> list[Any]:
    """11/12: o filtro das publicações, como nas outras telas: o período e o horário escolhidos, com x, e Limpar."""
    tirar: list[tuple[str, str, str]] = []
    if not no_padrao(p):
        tirar.append(("periodo", f"Período {periodo.curto(p)}", "Tirar o filtro do período"))
    if faixa is not None:
        tirar.append(("horas", f"Horário {regua.rotulo(faixa)}", "Tirar o filtro do horário"))
    chips: list[Any] = [
        html.Button(
            [texto, html.Span("×", className="flx-chip-x", **aria(hidden="true"))],
            id={"tipo": TIRAR, "v": campo},
            n_clicks=0,
            className="flx-chip",
            **aria(label=rotulo),
        )
        for campo, texto, rotulo in tirar
    ]
    if tirar:
        chips.append(html.Button("Limpar", id={"tipo": TIRAR, "v": "tudo"}, n_clicks=0, className="flx-limpar"))
    dica = "O período e o horário filtram o calendário e a tabela; os cartões dos meses contam sempre o mês inteiro."
    return [
        html.Span("FILTRO DAS PUBLICAÇÕES", className="flx-filtro-rotulo"),
        html.Strong(periodo.curto(p), className="flx-filtro-periodo") if no_padrao(p) else None,
        *chips,
        html.Span(dica, className="flx-filtro-dica"),
        html.Span(intervalo.botao_copiar(ID_DO_PERIODO), className="result-filtros-acoes"),
    ]


def _trilha() -> list[Any]:
    seta = html.Span("›", **aria(hidden="true"))
    # Versões e publicações fica no link de voltar, logo acima.
    return ["Maria", " ", seta, " ", "Técnica", " ", seta, " ", "Histórico"]


def _topo(filtros: Any) -> html.Div:
    return html.Div(
        [
            html.P(_trilha(), className="flx-trilha"),
            html.Div(
                html.Div([html.P("PERÍODO E HORÁRIO", className="tela-filtro-rotulo"), filtros], className="tela-filtro flx-grupo"),
                className="flx-filtros",
            ),
        ],
        className="flx-topo",
    )


def _texto(dados: Leituras) -> str:
    return f"{periodo.descrever(dados.periodo)}{', ' + escrever_faixa(dados.faixa) if dados.faixa else ''} · {intervalo.FUSO_ESCRITO.lower()}"


# ── A tela ───────────────────────────────────────────────────────────────────


def corpo(dados: Leituras, escolha: Escolha) -> list[Any]:
    return [_cartoes_dos_meses(dados), html.Div([_calendario(dados, escolha), _tabela(dados, escolha)], className="hpub-par")]


def layout(
    periodo: str | None = None,
    de: str | None = None,
    ate: str | None = None,
    mes: str | None = None,
    horas: str | None = None,
    **_: str,
) -> html.Div:
    """O endereço guarda o filtro, como nas outras telas: ?periodo=, ?de=&ate=, ?mes= e ?horas=14-16."""
    agora = datetime.now(FUSO)
    inicial = intervalo.da_url(agora, PADRAO, periodo, de, ate, mes)
    faixa = faixa_de_horas(horas)
    dados = ler(inicial, faixa)
    filtros = html.Div(
        [
            intervalo.filtro_de_intervalo(ID_DO_PERIODO, dados.agora, inicial),
            regua.filtro_de_horas(ID_DAS_HORAS, regua.valor(faixa), por_hora(dados), NOMES_DA_REGUA),
        ],
        className="filtros-lado",
    )
    return html.Div(
        [
            dcc.Link([icone("voltar"), "Versões e publicações"], href="/versoes", className="hpub-voltar"),
            _topo(filtros),
            html.Header(
                html.Div(
                    [
                        html.H1("Histórico de publicações", className="tela-nome"),
                        html.P("Todas as publicações em produção, mês a mês, com quem publicou e se deu certo.", className="tela-pergunta"),
                    ],
                    className="ver-cabecalho-texto",
                ),
                className="ver-cabecalho",
            ),
            # O calendário lê e grava o dia escolhido da tela; aqui o dia é o do calendário do período, e ele fica vazio.
            filtro_de_dia.armazem(TELA, None),
            html.Section(_filtro(dados.periodo, faixa), id=ID_DOS_FILTROS, className="flx-filtro", **aria(label="Filtro das publicações")),
            dcc.Store(id="hist-pub-escolha", data=Escolha()._asdict()),
            html.Div(corpo(dados, Escolha()), id="hist-pub-corpo", className="ver-corpo"),
            html.Div(lista_de_fontes(dados.todas(), dados.agora), id="hist-pub-fontes"),
        ],
        className="tela tela-larga flx-tela ver-tela hpub-tela",
    )


@callback(
    Output("hist-pub-corpo", "children"),
    Output("hist-pub-fontes", "children"),
    Output(f"{ID_DO_PERIODO}-texto", "children"),
    Output(ID_DOS_FILTROS, "children"),
    Output(f"{ID_DAS_HORAS}-miolo", "children"),
    Output(f"{ID_DAS_HORAS}-rotulo", "children"),
    Input("relogio", "n_intervals"),
    Input(ID_DO_PERIODO, "data"),
    Input(ID_DAS_HORAS, "data"),
    Input("hist-pub-escolha", "data"),
)
def atualizar(_: int | None, escolhido: Any, horas: Any, guardado: Any) -> tuple[Any, ...]:
    faixa = faixa_de_horas(horas)
    dados = ler(escolhido, faixa)
    return (
        corpo(dados, Escolha.de(guardado)),
        lista_de_fontes(dados.todas(), dados.agora),
        _texto(dados),
        _filtro(dados.periodo, faixa),
        regua.miolo(ID_DAS_HORAS, faixa, por_hora(dados), NOMES_DA_REGUA),
        regua.rotulo(faixa),
    )


@callback(
    Output(ID_DO_PERIODO, "data", allow_duplicate=True),
    Input({"tipo": CLIQUE_DO_MES, "v": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def escolher_o_mes(_cliques: list[Any]) -> Any:
    """O cartão de um mês põe aquele mês no período (o calendário do alto também diz o mês)."""
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    return intervalo.valor(periodo.Escolha.MES, mes=str(gatilho.get("v")))


@callback(
    Output("hist-pub-escolha", "data"),
    Input({"tipo": CLIQUE, "o": ALL, "v": ALL}, "n_clicks"),
    Input(ID_DO_PERIODO, "data"),
    State("hist-pub-escolha", "data"),
    prevent_initial_call=True,
)
def escolher(_cliques: list[Any], _periodo: Any, guardado: Any) -> Any:
    gatilho = dash.ctx.triggered_id
    atual = Escolha.de(guardado)
    # Trocar o período tira o dia, como no desenho.
    if gatilho == ID_DO_PERIODO:
        if atual.dia is None:
            raise PreventUpdate
        return atual._replace(dia=None)._asdict()
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    return proxima(atual, gatilho)._asdict()


@callback(
    Output(ID_DO_PERIODO, "data", allow_duplicate=True),
    Output(ID_DAS_HORAS, "data", allow_duplicate=True),
    Input({"tipo": TIRAR, "v": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def tirar(_cliques: list[Any]) -> tuple[Any, Any]:
    """O x de cada filtro e o Limpar: o período volta ao mês corrente, o horário ao dia todo."""
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    v = gatilho.get("v")
    return (
        intervalo.valor(PADRAO) if v in ("periodo", "tudo") else dash.no_update,
        None if v in ("horas", "tudo") else dash.no_update,
    )
