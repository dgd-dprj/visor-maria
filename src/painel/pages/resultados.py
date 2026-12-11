"""Tela Resultados: o resultado do que é próprio de cada aplicação (canvas, FluxosGestao, 30/11).

Na Maria, o próprio dela são os fluxos: como terminam as conversas de cada um, semana a
semana, por que foram ao atendimento humano, e o que mudou antes, durante e depois do
incidente do Verde. As contas são as mesmas da Desempenho do atendimento
(componentes/conversas.py), para os números das duas telas baterem.

O que se clica:
- um dia no gráfico do incidente: é o filtro de dia de todas as telas;
- o fluxo, um trecho (semana, dia ou parte do incidente) e o motivo, só nesta tela
  (`Escolha`). Clicar de novo no mesmo ponto tira o filtro.

O período vem do calendário de dois meses (componentes/intervalo, etapa 2 dos filtros,
11/12), e a linha FILTROS ATIVOS mostra o período com ×, "Copiar link" e "Comparar com o
período anterior": desligado por padrão, põe em cada fluxo a diferença para o mesmo número
de dias logo antes. Só dá para comparar até 15 dias, porque o registro guarda 30.

As outras aplicações têm aba com o lugar de cada número, até se conectarem ao Visor.
"""

from __future__ import annotations

import base64
from datetime import date, datetime, timedelta
from functools import partial
from typing import Any, NamedTuple

import dash
from dash import ALL, Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import periodo
from painel.componentes import conversas, filtro_de_dia, intervalo
from painel.componentes.blocos import aria, grafico_a_ler, icone, lista_de_fontes, quadro, quadro_do_canvas, texto_de_falha
from painel.componentes.cabecalho import cabecalho
from painel.componentes.formato import numero
from painel.dados import obter_fonte
from painel.dados.fontes import DIAS_DO_REGISTRO
from painel.dados.modelo import FUSO, NOME_DO_FLUXO, Ambiente, Estado, Leitura, MariaPorHora, TipoDeProblema, nome_do_desfecho, nome_do_fluxo
from painel.dados.telas import ler_ja

dash.register_page(__name__, path="/resultados", name="Resultados", order=3, title="Resultados · Visor")

TELA = "resultados"
ID_DO_PERIODO = "result-periodo"
PADRAO = periodo.Escolha.TRINTA_DIAS
intervalo.registrar(ID_DO_PERIODO, TELA, PADRAO, com_ligados=False)
CLIQUE = "result-clique"
filtro_de_dia.registrar(TELA, "Os fluxos e os motivos passam a ser só daquele dia.", "O semana a semana segue com o período inteiro.")

TOM_DO_TIPO = {
    TipoDeProblema.FORA: "dourado",
    TipoDeProblema.FALHA: "ruim",
    TipoDeProblema.IDENTIFICACAO: "azul",
    TipoDeProblema.ENTENDIMENTO: "rosa",
    TipoDeProblema.SEM_MOTIVO: "suave",
}


class Outra(NamedTuple):
    nome: str
    sigla: str
    icone: str
    proprio: str
    numeros: tuple[tuple[str, str], ...]  # (título, unidade)
    serie: str
    lista_titulo: str
    lista_sub: str
    lista: tuple[str, ...]
    fonte: str


OUTRAS = {
    "email": Outra(
        "Email NUDECON",
        "EMAIL NUDECON",
        "carta",
        "Envios",
        (("Emails enviados", "casos que a Maria mandou ao NUDECON"), ("Entregues", "do total enviado"), ("Devolvidos", "do total enviado")),
        "Envios por dia",
        "Etapas do envio",
        "do caso encaminhado à entrega",
        ("Caso encaminhado pela Maria", "Email montado", "Enviado ao NUDECON", "Entregue"),
        "logs da Lambda e SES",
    ),
    "autoriza": Outra(
        "Autoriza Maria",
        "AUTORIZA MARIA",
        "escudo",
        "Logins",
        (("Pedidos de login", "quem começou a entrar"), ("Voltaram do GOV.BR", "dos pedidos"), ("Sessões criadas", "logins concluídos")),
        "Logins por dia",
        "Etapas do login",
        "do pedido à sessão",
        ("Pediu o login", "Voltou do GOV.BR", "Sessão criada"),
        "logs do Django e GOV.BR",
    ),
    "paineis": Outra(
        "Painéis Analíticos",
        "PAINÉIS ANALÍTICOS",
        "resultado",
        "Cargas dos painéis",
        (("Cargas no horário", "das cargas do período"), ("Cargas atrasadas", "das cargas do período"), ("Cargas com erro", "das cargas do período")),
        "Cargas por dia",
        "Por painel",
        "cargas no horário",
        ("[painel 1]", "[painel 2]", "[painel 3]", "[painel 4]"),
        "BigQuery",
    ),
    "coilab": Outra(
        "CoiLab Web",
        "COILAB WEB",
        "certo",
        "Projetos e tarefas",
        (("Projetos ativos", "agora"), ("Tarefas no prazo", "das entregues"), ("Tarefas atrasadas", "das entregues")),
        "Tarefas entregues por dia",
        "Por projeto",
        "tarefas entregues no prazo",
        ("[projeto 1]", "[projeto 2]", "[projeto 3]", "[projeto 4]"),
        "banco do CoiLab",
    ),
}
ORDEM = ("maria", *OUTRAS)


# ── O que se escolheu ────────────────────────────────────────────────────────


class Escolha(NamedTuple):
    app: str = "maria"
    fluxo: str | None = None
    trecho: str | None = None  # "2026-11-16:2026-11-22"
    motivo: str | None = None
    comparar: str | None = None  # "sim": cada fluxo mostra a diferença para o período anterior

    @staticmethod
    def de(guardado: Any) -> Escolha:
        if not isinstance(guardado, dict):
            return Escolha()
        app, fluxo, trecho, motivo, comparar = (guardado.get(c) for c in Escolha._fields)
        limpo = [v if isinstance(v, str) and v else None for v in (fluxo, trecho, motivo, comparar)]
        return Escolha(app if app in ORDEM else "maria", *limpo)

    def guardar(self) -> dict[str, Any]:
        return self._asdict()

    @property
    def dias_do_trecho(self) -> tuple[date, date] | None:
        try:
            inicio, fim = (date.fromisoformat(p) for p in (self.trecho or "").split(":"))
        except ValueError:
            return None
        return inicio, fim


def _trocar(atual: str | None, novo: str) -> str | None:
    return None if atual == novo else novo


def proxima(atual: Escolha, gatilho: Any) -> tuple[Escolha, bool]:
    """A escolha depois de um clique, e se o dia escolhido também sai."""
    if not isinstance(gatilho, dict):
        return atual, False
    o, v = gatilho.get("o"), str(gatilho.get("v", ""))
    if o == "app":
        return (Escolha(v), False) if v in ORDEM else (atual, False)
    if o == "fluxo":
        return atual._replace(fluxo=_trocar(atual.fluxo, v)), False
    if o == "trecho":
        return atual._replace(trecho=_trocar(atual.trecho, v)), True
    if o == "motivo":
        return atual._replace(motivo=_trocar(atual.motivo, v)), False
    if o == "comparar":
        return atual._replace(comparar=_trocar(atual.comparar, "sim")), False
    if o == "tirar":
        if v == "tudo":
            return Escolha(atual.app), True
        if v in ("dia", "periodo"):
            # O período sai em `escolher`, que volta o calendário ao padrão.
            return atual, v == "dia"
        sem = {"fluxo": atual._replace(fluxo=None), "trecho": atual._replace(trecho=None), "motivo": atual._replace(motivo=None)}
        return sem.get(v, atual), False
    return atual, False


# ── As leituras ──────────────────────────────────────────────────────────────


class Leituras(NamedTuple):
    agora: datetime
    periodo: periodo.Periodo
    horas: Leitura[MariaPorHora]
    dia: date | None = None

    def todas(self) -> list[Leitura[Any]]:
        return [self.horas]


def ler(escolha: str | None, data: str | None, mes: str | None, dia: date | None = None) -> Leituras:
    agora = datetime.now(FUSO)
    horas = ler_ja(partial(obter_fonte().maria_por_hora, Ambiente.PRODUCAO))
    return Leituras(agora, periodo.montar(escolha or periodo.Escolha.TRINTA_DIAS, data, agora, mes), horas.result(), dia)


# ── As contas da tela ────────────────────────────────────────────────────────


def _no_registro(dados: Leituras) -> list[date]:
    """Os dias do período que os logs ainda guardam."""
    guardados = set(conversas.trinta(dados.agora))
    return [d for d in dados.periodo.dias if d in guardados]


def _dias_do_recorte(dados: Leituras, escolha: Escolha) -> list[date]:
    if dados.dia:
        return [dados.dia]
    trecho = escolha.dias_do_trecho
    dias = _no_registro(dados)
    return [d for d in dias if trecho[0] <= d <= trecho[1]] if trecho else dias


def anterior(dias: list[date], agora: datetime) -> list[date] | None:
    """O mesmo número de dias logo antes do recorte, para comparar. None se algum desses dias
    já saiu do registro (30 dias): por isso a comparação vai até 15 dias."""
    if not dias:
        return None
    n = (dias[-1] - dias[0]).days + 1
    antes = [dias[0] - timedelta(days=k) for k in range(n, 0, -1)]
    guardados = set(conversas.trinta(agora))
    return antes if all(d in guardados for d in antes) else None


def variacao(agora_: int, antes: int, em_pontos: bool, bom_subir: bool | None) -> tuple[str, str]:
    """(texto, tom) da diferença: "▲ 12%" para quantidade, "▼ 3 p.p." para porcentagem.
    O tom é bom ou ruim quando subir é bom (`bom_subir`), e suave quando não se sabe."""
    if em_pontos:
        d = agora_ - antes
        texto = "= igual" if d == 0 else f"{'▲' if d > 0 else '▼'} {abs(d)} p.p."
    elif antes == 0:
        d = agora_
        texto = "= igual" if agora_ == 0 else "▲ novo"
    else:
        d = round(100 * (agora_ - antes) / antes)
        texto = "= igual" if d == 0 else f"{'▲' if d > 0 else '▼'} {abs(d)}%"
    tom = "suave" if d == 0 or bom_subir is None else ("bom" if (d > 0) == bom_subir else "ruim")
    return texto, tom


def _comparacao(t: conversas.Dia, antes: conversas.Dia, rotulo_antes: str) -> html.Span:
    """A linha do cartão: conversas e concluídas, contra o período anterior."""
    itens = (
        ("conversas", *variacao(t.comecaram, antes.comecaram, False, None)),
        ("concluídas", *variacao(conversas.pc(t.concluidas, t.comecaram), conversas.pc(antes.concluidas, antes.comecaram), True, True)),
    )
    return html.Span(
        [html.Span(f"vs {rotulo_antes}", className="result-compara-quando")]
        + [html.Span([html.Strong(texto, className=f"tom-{tom}"), " ", nome]) for nome, texto, tom in itens],
        className="result-compara",
    )


def _rotulo(dias: list[date]) -> str:
    if not dias:
        return "nenhum dia"
    return f"{dias[0]:%d/%m}" if len(dias) == 1 else f"{dias[0]:%d/%m} a {dias[-1]:%d/%m}"


def _chave(dias: list[date]) -> str:
    return f"{dias[0].isoformat()}:{dias[-1].isoformat()}"


def _botao(o: str, v: Any, filhos: Any, classe: str, escolhido: bool, dica: str = "", **extra: Any) -> html.Button:
    return html.Button(
        filhos,
        id={"tipo": CLIQUE, "o": o, "v": str(v)},
        n_clicks=0,
        className=classe + (" escolhido" if escolhido else ""),
        title=dica or None,
        **aria(pressed="true" if escolhido else "false"),
        **extra,
    )


def _barra(d: conversas.Dia) -> html.Span:
    larguras = [conversas.pc(n, d.comecaram) for n in (d.concluidas, d.humano)]
    larguras.append(max(0, 100 - sum(larguras)) if d.comecaram else 0)
    return html.Span(
        [html.Span(className=f"fundo-{tom}", style={"width": f"{w}%"}) for w, tom in zip(larguras, ("bom", "dourado", "outro"), strict=True)],
        className="result-barra",
        **aria(hidden="true"),
    )


# ── O topo ───────────────────────────────────────────────────────────────────


def _abas(escolha: Escolha) -> html.Section:
    abas = [
        html.Button(
            [
                icone("conversa" if chave == "maria" else OUTRAS[chave].icone),
                "Maria" if chave == "maria" else OUTRAS[chave].nome,
                html.Span(
                    className=f"porapp-ponto porapp-ponto-{'real' if chave == 'maria' else 'falta'}",
                    title="dados reais" if chave == "maria" else "a ler quando conectar",
                ),
            ],
            id={"tipo": CLIQUE, "o": "app", "v": chave},
            n_clicks=0,
            className="porapp-aba" + (" escolhido" if escolha.app == chave else ""),
            **aria(pressed="true" if escolha.app == chave else "false"),
        )
        for chave in ORDEM
    ]
    proprio = "Fluxos" if escolha.app == "maria" else OUTRAS[escolha.app].proprio
    return html.Section(
        [
            html.Div(abas, className="porapp-abas", role="group", **aria(label="Escolher aplicação")),
            html.Div([html.Span("O QUE É PRÓPRIO DELA", className="porapp-rotulo"), html.Span(proprio, className="porapp-tipo")], className="porapp-tipos"),
        ],
        className="porapp-aplicacao",
        **aria(label="Aplicação"),
    )


def _filtros(dados: Leituras, escolha: Escolha) -> html.Section:
    tirar: list[tuple[str, str]] = []
    if dados.periodo.escolha is not PADRAO:
        tirar.append(("periodo", f"Período {periodo.curto(dados.periodo)}"))
    if escolha.fluxo:
        tirar.append(("fluxo", f"Fluxo: {nome_do_fluxo(escolha.fluxo)}"))
    if dados.dia:
        tirar.append(("dia", f"Dia {dados.dia:%d/%m}"))
    trecho = escolha.dias_do_trecho
    if trecho and not dados.dia:
        tirar.append(("trecho", f"Trecho {_rotulo([trecho[0], trecho[1]])}"))
    if escolha.motivo:
        tirar.append(("motivo", f"Motivo: {nome_do_desfecho(escolha.motivo)}"))
    chips: list[Any] = [
        html.Button(
            [texto, icone("fechar")],
            id={"tipo": CLIQUE, "o": "tirar", "v": campo},
            n_clicks=0,
            className="porapp-tirar",
            **aria(label=f"Tirar o filtro: {texto}"),
        )
        for campo, texto in tirar
    ]
    if tirar:
        chips.append(html.Button("Limpar", id={"tipo": CLIQUE, "o": "tirar", "v": "tudo"}, n_clicks=0, className="porapp-limpar"))
    dica = "Clique de novo no mesmo ponto, ou no x, para tirar." if tirar else "Clique num fluxo, num trecho, num motivo ou num dia para filtrar a tela toda."
    dias = _dias_do_recorte(dados, escolha)
    antes = anterior(dias, dados.agora)
    if antes is None:
        comparar: Any = html.Button(
            "Comparar com o período anterior",
            type="button",
            disabled=True,
            className="result-comparar",
            title=f"Só para períodos de até {DIAS_DO_REGISTRO // 2} dias: o registro guarda {DIAS_DO_REGISTRO}, e o período anterior precisa caber nele.",
        )
    elif escolha.comparar:
        comparar = _botao(
            "comparar",
            "sim",
            [f"Comparando com {_rotulo(antes)}", icone("fechar")],
            "result-comparar",
            True,
            "Tirar a comparação",
        )
    else:
        comparar = _botao(
            "comparar", "sim", "Comparar com o período anterior", "result-comparar", False, f"Mostrar a diferença para {_rotulo(antes)} em cada fluxo"
        )
    return html.Section(
        html.Div(
            [
                html.Span("FILTROS ATIVOS", className="porapp-rotulo"),
                html.Strong(periodo.curto(dados.periodo)) if dados.periodo.escolha is PADRAO else None,
                *chips,
                html.Span(dica, className="porapp-dica"),
                html.Span([comparar, intervalo.botao_copiar(ID_DO_PERIODO)], className="result-filtros-acoes"),
            ],
            className="porapp-linha",
        ),
        className="porapp-filtros",
        **aria(label="Filtro dos gráficos"),
    )


# ── Os fluxos ────────────────────────────────────────────────────────────────


PESSOA_PRESA = "3df874f2-675a-4c43-9ec7-480f7c702f50"
# O nome curto de cada fluxo nos cartões, como no canvas.
NOME_DO_CARTAO_DO_FLUXO = {"84433c84-4776-4b05-a5a0-af8012d8eced": "Plano de saúde"}
# Os motivos com o nome e as cores do canvas (FluxosGestao, 01/12), também usados na Fluxos da Técnica.
MOTIVOS_DO_DESENHO = conversas.MOTIVOS_DO_DESENHO
OUTRO_MOTIVO = conversas.OUTRO_MOTIVO


def _motivo(m: str) -> tuple[str, str, str]:
    if m in MOTIVOS_DO_DESENHO:
        return MOTIVOS_DO_DESENHO[m]
    nome = nome_do_desfecho(m)
    return (nome[:1].upper() + nome[1:], *OUTRO_MOTIVO)


def _fluxos(dados: Leituras, escolha: Escolha, valor: MariaPorHora) -> html.Section:
    dias = _dias_do_recorte(dados, escolha)
    antes = anterior(dias, dados.agora) if escolha.comparar else None
    vistos = {h.fluxo for h in valor.fluxos if h.fluxo}
    cartoes = []
    for fluxo in [*NOME_DO_FLUXO, *sorted(vistos - set(NOME_DO_FLUXO))]:
        t = conversas.somar(conversas.por_dia(valor, fluxo), dias)
        motivos = sum(conversas.somar_motivos(conversas.motivos_por_dia(valor, fluxo), dias).values())
        anterior_t = conversas.somar(conversas.por_dia(valor, fluxo), antes or [])
        escolhido = escolha.fluxo == fluxo
        nome = NOME_DO_CARTAO_DO_FLUXO.get(fluxo, nome_do_fluxo(fluxo))
        # As notas do canvas, só quando são verdade nos dados.
        nota = (
            "nenhuma conversa na produção no período"
            if not t.comecaram
            else "motivos só são registrados em Pessoa presa"
            if fluxo != PESSOA_PRESA and t.humano and not motivos
            else "clique para ver só este fluxo"
        )
        cartoes.append(
            _botao(
                "fluxo",
                fluxo,
                [
                    html.Span([nome.upper(), html.Span("filtrando ✓" if escolhido else "", className="result-marca")], className="result-fluxo-topo"),
                    html.Span(
                        [html.Span(numero(t.comecaram), className="result-fluxo-n" + ("" if t.comecaram else " result-vazio")), html.Span("conversas")],
                        className="result-fluxo-total",
                    ),
                    _barra(t),
                    html.Span(
                        [
                            html.Span(
                                [html.Strong(f"{conversas.pc(n, t.comecaram)}%" if t.comecaram else "nenhuma", className=f"tom-{tom}"), html.Span(rotulo)]
                            )
                            for n, rotulo, tom in ((t.concluidas, "concluídas", "bom"), (t.humano, "atend. humano", "dourado"), (t.pararam, "pararam", "suave"))
                        ],
                        className="result-fluxo-partes",
                    ),
                    _comparacao(t, anterior_t, _rotulo(antes)) if antes and (t.comecaram or anterior_t.comecaram) else None,
                    html.Span(nota, className="porapp-nota"),
                ],
                "result-fluxo" + ("" if t.comecaram else " result-fluxo-vazio"),
                escolhido,
                f"{nome}: {numero(t.comecaram)} conversas, {numero(t.concluidas)} concluídas, {numero(t.humano)} ao atendimento humano, {numero(t.pararam)} pararam",
            )
        )
    # Como no canvas: os cartões soltos, sem moldura; a fonte fica na lista do pé da tela.
    return html.Section(cartoes, className="result-fluxos result-fluxos-soltos", **aria(label=f"Fluxos: como terminaram as conversas · {_rotulo(dias)}"))


def _legenda_das_barras() -> html.Div:
    return html.Div(
        [
            html.Span([html.Span(className="porapp-escala", style={"background": cor}), nome])
            for cor, nome in (("#114e2f", "concluídas"), ("#9b8748", "atend. humano"), ("#c9cec5", "pararam"))
        ],
        className="porapp-legenda",
    )


def _trechos(dados: Leituras, escolha: Escolha, valor: MariaPorHora) -> html.Section:
    dias = _no_registro(dados)
    passo = 1 if len(dias) <= 14 else 7
    pedacos = [dias[i : i + passo] for i in range(0, len(dias), passo)]
    por_dia = conversas.por_dia(valor, escolha.fluxo)
    motivos = conversas.motivos_por_dia(valor, escolha.fluxo)
    recusando = conversas.dias_do_verde_recusando(valor)
    total = conversas.somar(por_dia, dias)
    media = conversas.pc(total.concluidas, total.comecaram)
    linhas = []
    for pedaco in pedacos:
        t = conversas.somar(por_dia, pedaco)
        pc = conversas.pc(t.concluidas, t.comecaram)
        casos = conversas.somar_motivos(motivos, pedaco)[escolha.motivo] if escolha.motivo else None
        abaixo = t.comecaram and pc < media - 4
        incidente = any(d in recusando for d in pedaco)
        linhas.append(
            _botao(
                "trecho",
                _chave(pedaco),
                [
                    html.Span(_rotulo(pedaco), className="result-trecho-rotulo" + (" tom-ruim" if incidente else "")),
                    _barra(t),
                    html.Span(
                        [
                            html.Strong(f"{pc}%" if t.comecaram else "nenhuma", className="tom-ruim" if abaixo else "tom-bom"),
                            html.Span(f"{numero(casos)} casos" if casos is not None else f"{numero(t.comecaram)} conv."),
                        ],
                        className="result-trecho-numeros",
                    ),
                ],
                "result-trecho",
                escolha.trecho == _chave(pedaco),
                f"{_rotulo(pedaco)}: {numero(t.comecaram)} conversas, {pc}% concluídas, {conversas.pc(t.humano, t.comecaram)}% atendimento humano, "
                f"{conversas.pc(t.pararam, t.comecaram)}% pararam" + (f"; {numero(casos or 0)} casos do motivo escolhido" if casos is not None else ""),
            )
        )
    nota = ("À direita, quantos casos do motivo escolhido em cada trecho. " if escolha.motivo else "") + (
        f"Em vermelho, abaixo da média do período ({media}% concluídas). Datas em vermelho: dias do 401 do Verde."
    )
    corpo: Any = [html.Div(linhas, className="result-trechos", role="group", **aria(label="Trechos do período")), html.P(nota, className="porapp-nota")]
    if not dias:
        corpo = html.Div(f"O período fica fora dos {DIAS_DO_REGISTRO} dias que os logs guardam.", className="porapp-vazio")
    return quadro_do_canvas(
        "Dia a dia" if passo == 1 else "Semana a semana",
        "como terminaram as conversas que começaram em cada trecho · clique para filtrar",
        _legenda_das_barras(),
        corpo,
        [dados.horas],
        dados.agora,
        "result-semanas",
    )


def _motivos(dados: Leituras, escolha: Escolha, valor: MariaPorHora) -> html.Section:
    dias = _dias_do_recorte(dados, escolha)
    contagem = conversas.somar_motivos(conversas.motivos_por_dia(valor, escolha.fluxo), dias)
    if escolha.motivo and escolha.motivo not in contagem:
        contagem[escolha.motivo] = 0
    total = sum(contagem.values())
    maior = max(contagem.values(), default=0) or 1
    linhas = []
    for m, n in contagem.most_common():
        nome, barra, cor = _motivo(m)
        linhas.append(
            _botao(
                "motivo",
                m,
                [
                    html.Span([html.Span(nome), html.Strong(numero(n), style={"color": cor})], className="result-motivo-topo"),
                    html.Span(html.Span(style={"width": f"{max(2, round(100 * n / maior))}%", "background": barra}), className="result-motivo-trilho"),
                ],
                "result-motivo",
                escolha.motivo == m,
                f"{nome}: {numero(n)} ({conversas.parte(n, total)} das idas ao atendimento humano)",
            )
        )
    so_pessoa_presa = escolha.fluxo is not None and escolha.fluxo != PESSOA_PRESA
    vazio = "Os motivos só são registrados no fluxo Pessoa presa." if so_pessoa_presa else "Nenhuma ida ao atendimento humano no recorte."
    corpo: Any = html.Div(linhas, className="result-motivos", role="group", **aria(label="Motivos")) if linhas else html.Div(vazio, className="porapp-vazio")
    return quadro_do_canvas(
        "Por que foram ao atendimento humano",
        "motivo registrado ao encaminhar · clique para filtrar",
        html.Span(f"{numero(total)} no recorte", className="porapp-mono"),
        corpo,
        [dados.horas],
        dados.agora,
        "result-por-que",
    )


# ── Antes, durante e depois do 401 do Verde ──────────────────────────────────


class Parte(NamedTuple):
    nome: str
    dias: list[date]
    valor: int | None
    durante: bool


def _partes_do_incidente(dias: list[date], incidente: list[date], valor_de: Any) -> list[Parte]:
    if not incidente:
        return []
    antes = [d for d in dias if d < incidente[0]]
    durante = [d for d in dias if incidente[0] <= d <= incidente[-1]]
    depois = [d for d in dias if d > incidente[-1]]
    nomes = ("antes do 401", _rotulo(durante), _rotulo(depois))
    return [Parte(nome, p, valor_de(p), p is durante) for nome, p in zip(nomes, (antes, durante, depois), strict=True) if p]


def _incidente(dados: Leituras, escolha: Escolha, valor: MariaPorHora) -> html.Section:
    """Os três pontos do canvas (01/12): antes, durante e depois dos dias em que o Verde recusou a
    credencial (o 401), ligados por uma linha. Cada ponto é botão: filtra a tela por aquele trecho."""
    dias = _no_registro(dados)
    por_dia = conversas.por_dia(valor, escolha.fluxo)
    motivos = conversas.motivos_por_dia(valor, escolha.fluxo)
    incidente = [d for d in conversas.maior_sequencia(conversas.dias_do_verde_recusando(valor)) if d in set(dias)]

    def valor_de(quais: list[date]) -> int | None:
        t = conversas.somar(por_dia, quais)
        if escolha.motivo:
            return conversas.pc(conversas.somar_motivos(motivos, quais)[escolha.motivo], t.humano) if t.humano else None
        return conversas.pc(t.concluidas, t.comecaram) if t.comecaram else None

    medida = "% das idas ao atendimento humano por este motivo" if escolha.motivo else "% concluídas na Maria"
    partes = [p for p in _partes_do_incidente(dias, incidente, valor_de) if p.valor is not None]
    if not partes:
        corpo: Any = html.Div(f"Nenhum dia com o 401 do Verde em {_rotulo(dias)}.", className="porapp-vazio")
    else:
        maior = max(10, *(p.valor or 0 for p in partes))
        xs = {1: [50], 2: [25, 75], 3: [16, 50, 84]}[len(partes)]
        pontos = [(x, 80 - (p.valor or 0) / maior * 62, p) for x, p in zip(xs, partes, strict=True)]
        linha = " ".join(f"{x / 100 * 420:.1f},{y / 100 * 200:.1f}" for x, y, _ in pontos)
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 200" preserveAspectRatio="none">'
            '<line x1="0" y1="170" x2="420" y2="170" stroke="#e6e9e2"/>'
            f'<polyline points="{linha}" fill="none" stroke="#114e2f" stroke-width="3" stroke-linejoin="round"/></svg>'
        )
        filhos: list[Any] = [html.Img(src="data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode(), alt="", className="result-inc-linha")]
        for x, y, p in pontos:
            cor = "#b3261e" if p.durante else "#114e2f"
            escolhido = escolha.trecho == _chave(p.dias)
            filhos += [
                _botao(
                    "trecho",
                    _chave(p.dias),
                    None,
                    "result-inc-ponto",
                    escolhido,
                    f"{p.nome}: {p.valor}%" + (" · clique para tirar" if escolhido else " · clique para ver só este trecho"),
                    style={"left": f"{x}%", "top": f"{y:.1f}%", "background": cor},
                    **aria(label=f"{p.nome}: {p.valor}%"),
                ),
                html.Span(f"{p.valor}%", className="result-inc-valor", style={"left": f"{x}%", "top": f"calc({y:.1f}% - 30px)", "color": cor}),
                html.Span(p.nome, className="result-inc-nome", style={"left": f"{x}%"}),
            ]
        corpo = html.Div(html.Div(filhos, className="result-inc"), className="porapp-rolavel")
    return quadro_do_canvas(
        "Antes, durante e depois do 401", f"{medida} · clique num ponto para filtrar", None, corpo, [dados.horas], dados.agora, "result-401"
    )


def _alavanca(dados: Leituras, escolha: Escolha, valor: MariaPorHora) -> html.Section:
    dias = _dias_do_recorte(dados, escolha)
    contagem = conversas.somar_motivos(conversas.motivos_por_dia(valor, escolha.fluxo), dias)
    total = sum(contagem.values())
    if escolha.motivo:
        motivo, n, rotulo = escolha.motivo, contagem[escolha.motivo], "MOTIVO ESCOLHIDO"
    elif contagem:
        (motivo, n), rotulo = contagem.most_common(1)[0], "MAIOR ALAVANCA"
    else:
        motivo, n, rotulo = "", 0, "MAIOR ALAVANCA"
    nome, barra, _ = _motivo(motivo) if motivo else ("", "#eef0ea", "")
    so_pessoa_presa = escolha.fluxo is not None and escolha.fluxo != PESSOA_PRESA
    cheios = round(30 * n / total) if total else 0
    corpo = [
        html.Span(rotulo, className="porapp-rotulo"),
        html.Strong(
            nome or ("Motivos só existem para Pessoa presa" if so_pessoa_presa else "Nenhuma ida ao atendimento humano"), className="result-alavanca-nome"
        ),
        html.Span(f"{numero(n)} de {numero(total)} idas ao atendimento humano · {conversas.parte(n, total)}" if total else "0", className="result-alavanca-n"),
        html.Span(
            [html.Span(className="porapp-bloco", style={"background": barra} if b < cheios else None) for b in range(30)],
            className="porapp-blocos",
            **aria(hidden="true"),
        ),
        html.Span("a causa que mais leva ao atendimento humano no recorte: é onde mexer primeiro", className="porapp-nota"),
    ]
    # Como no canvas: o cartão dourado sozinho, sem a moldura de quadro.
    return html.Section(corpo, className="result-alavanca result-alavanca-solta", **aria(label=f"Onde mexer primeiro · {_rotulo(dias)}"))


# ── As outras aplicações ─────────────────────────────────────────────────────


def _outra(dados: Leituras, chave: str) -> list[Any]:
    app = OUTRAS[chave]
    aviso = html.P(
        [
            html.Span(className="porapp-selo-ponto"),
            f"{app.nome} ainda não está conectada ao Visor. A tela mostra onde cada número vai ficar; período escolhido: ",
            html.Strong(periodo.curto(dados.periodo)),
            ".",
        ],
        className="porapp-selo porapp-selo-falta result-aviso",
    )
    numeros = html.Section(
        [
            html.Div(
                [
                    html.Span(titulo.upper(), className="porapp-medidor-titulo"),
                    html.Span("[n]", className="result-n-vazio"),
                    html.Span(unidade, className="porapp-nota"),
                    html.Span(className="result-trilho-vazio"),
                ],
                className="result-cartao-vazio",
            )
            for titulo, unidade in app.numeros
        ],
        className="result-cartoes-vazios",
        **aria(label=app.proprio),
    )
    serie = html.Section(
        [
            html.Header([html.H2(app.serie), html.P("por dia, quando a aplicação for conectada", className="quadro-lateral")], className="quadro-topo"),
            grafico_a_ler(),
        ],
        className="porapp-tendencia",
    )
    lista = html.Section(
        [
            html.Header([html.H2(app.lista_titulo), html.P(app.lista_sub, className="quadro-lateral")], className="quadro-topo"),
            *(
                html.Div(
                    [html.Span(item), html.Span(className="result-trilho-vazio"), html.Span("[n]", className="result-lista-n")], className="result-lista-item"
                )
                for item in app.lista
            ),
            html.Span(f"fonte: {app.fonte}", className="porapp-medidor-fonte"),
        ],
        className="porapp-tendencia",
    )
    return [aviso, numeros, html.Div([serie, lista], className="porapp-par result-par-semanas")]


# ── A tela ───────────────────────────────────────────────────────────────────


def corpo(dados: Leituras, escolha: Escolha, tema: str | None = None) -> list[Any]:
    if escolha.app != "maria":
        return [_abas(escolha), *_outra(dados, escolha.app)]
    valor = dados.horas.valor if dados.horas.estado is Estado.OK else None
    if valor is None:
        aviso = (
            texto_de_falha(dados.horas)
            if dados.horas.estado is Estado.INDISPONIVEL
            else html.P("Nenhuma conversa nos logs dos últimos 30 dias.", className="texto-vazio")
        )
        return [
            _abas(escolha),
            quadro("Fluxos", aviso, [dados.horas], dados.agora, classe="porapp-quadro"),
            _incidente(dados, Escolha(), MariaPorHora((), (), ())),
        ]
    aviso_dos_logs: list[Any] = []
    if (dados.agora.date() - dados.periodo.primeiro_dia).days >= DIAS_DO_REGISTRO:
        aviso_dos_logs = [html.P(f"O período passa dos {DIAS_DO_REGISTRO} dias que os logs guardam: os números cobrem só esses dias.", className="texto-aviso")]
    return [
        _abas(escolha),
        _filtros(dados, escolha),
        *aviso_dos_logs,
        _fluxos(dados, escolha, valor),
        html.Div([_trechos(dados, escolha, valor), _motivos(dados, escolha, valor)], className="porapp-par result-par-semanas"),
        html.Div([_incidente(dados, escolha, valor), _alavanca(dados, escolha, valor)], className="porapp-par result-par-igual"),
    ]


def layout(
    dia: str | None = None, app: str | None = None, periodo: str | None = None, de: str | None = None, ate: str | None = None, mes: str | None = None, **_: str
) -> html.Div:
    """O endereço guarda o filtro, como na Visão geral: ?periodo=, ?de=&ate=, ?mes= e ?dia=."""
    agora = datetime.now(FUSO)
    escolhido = filtro_de_dia.dia_de(filtro_de_dia.ler(dia, agora))
    escolha = Escolha(app if app in ORDEM else "maria")
    inicial = intervalo.da_url(agora, PADRAO, periodo, de, ate, mes)
    dados = ler(*intervalo.argumentos(inicial, PADRAO), escolhido)
    return html.Div(
        [
            html.P(_sobretitulo(escolha), className="tela-sobretitulo", id="result-sobretitulo"),
            cabecalho(
                html.Span(_titulo(escolha), id="result-titulo"),
                "O resultado do que é próprio de cada aplicação: na Maria, como terminam as conversas de cada fluxo; nas outras, envios, logins, cargas ou projetos.",
                filtro=intervalo.filtro_de_intervalo(ID_DO_PERIODO, dados.agora, inicial),
            ),
            filtro_de_dia.armazem(TELA, escolhido),
            filtro_de_dia.faixa(TELA, escolhido),
            dcc.Store(id="result-escolha", data=escolha.guardar()),
            html.Div(corpo(dados, escolha), id="result-corpo", className="tela-corpo"),
            html.Div(lista_de_fontes(dados.todas(), dados.agora), id="result-fontes"),
        ],
        className="tela tela-larga tela-porapp",
    )


TITULO = {
    "maria": "Resultados · Fluxos da Maria",
    "email": "Resultados · Envios do Email NUDECON",
    "autoriza": "Resultados · Logins do Autoriza Maria",
    "paineis": "Resultados · Cargas dos Painéis Analíticos",
    "coilab": "Resultados · Projetos e tarefas do CoiLab Web",
}


def _titulo(escolha: Escolha) -> str:
    """O título do canvas, com o que é próprio da aplicação aberta."""
    return TITULO.get(escolha.app, "Resultados")


def _sobretitulo(escolha: Escolha) -> str:
    sigla = "MARIA" if escolha.app == "maria" else OUTRAS[escolha.app].sigla
    return f"{sigla} · GESTÃO · RESULTADOS"


@callback(
    Output(f"{ID_DO_PERIODO}-texto", "children"),
    Output("result-corpo", "children"),
    Output("result-fontes", "children"),
    Output("result-sobretitulo", "children"),
    Output("result-titulo", "children"),
    Input("relogio", "n_intervals"),
    Input(ID_DO_PERIODO, "data"),
    Input("tema", "data"),
    filtro_de_dia.entrada(TELA),
    Input("result-escolha", "data"),
)
def atualizar(_: int | None, escolhido: Any, tema: str | None, guardado: Any, da_tela: Any) -> tuple[Any, ...]:
    dados = ler(*intervalo.argumentos(escolhido, PADRAO), filtro_de_dia.dia_de(filtro_de_dia.filtro(guardado).quando))
    esta = Escolha.de(da_tela)
    return (
        f"{periodo.descrever(dados.periodo)} · {intervalo.FUSO_ESCRITO.lower()}",
        corpo(dados, esta, tema),
        lista_de_fontes(dados.todas(), dados.agora),
        _sobretitulo(esta),
        _titulo(esta),
    )


@callback(
    Output("result-escolha", "data"),
    Output({"tipo": filtro_de_dia.ARMAZEM, "tela": TELA}, "data", allow_duplicate=True),
    Output(ID_DO_PERIODO, "data", allow_duplicate=True),
    Input({"tipo": CLIQUE, "o": ALL, "v": ALL}, "n_clicks"),
    State("result-escolha", "data"),
    prevent_initial_call=True,
)
def escolher(_cliques: list[Any], guardado: Any) -> tuple[Any, Any, Any]:
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    # Um botão que acabou de nascer na tela redesenhada também dispara, sem clique.
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    nova, tirar_o_dia = proxima(Escolha.de(guardado), gatilho)
    tirar_o_periodo = gatilho.get("o") == "tirar" and gatilho.get("v") in ("periodo", "tudo")
    return nova.guardar(), (None if tirar_o_dia else dash.no_update), (intervalo.valor(PADRAO) if tirar_o_periodo else dash.no_update)
