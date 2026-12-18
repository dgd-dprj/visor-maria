"""Tela Todas as aplicações: a entrada do Visor, como no canvas do layout novo (Main).

O resumo das aplicações da DGD num lugar só: quantas estão conectadas, os avisos ativos,
o que vence em 30 dias e o custo do mês; o cartão da Maria, a única conectada, com os
números dela e os últimos 30 dias; as outras aplicações; e a cobertura do monitoramento.

O que é medido vem das leituras de sempre (alarmes, credencial, resumo do dia, conversas
por dia e o Verde do mês). O catálogo das aplicações e a cobertura são o cadastro do
Visor, escrito aqui, e dizem isso no pé. O custo do mês espera a leitura de custo da conta
(README, Permissões, item 3).

Os gráficos e a tabela filtram a tela: o dia no gráfico da Maria (o filtro de dia de
sempre), a aplicação no cartão ou na linha da tabela, e o aspecto na coluna da tabela.
Clicar de novo, no x ou em "Limpar" tira o filtro.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from functools import partial
from typing import Any, NamedTuple

import dash
import plotly.graph_objects as go
from dash import ALL, Input, Output, State, callback, dcc, html

from painel.componentes import filtro_de_dia, graficos
from painel.componentes.blocos import (
    Valor,
    aria,
    celula_de_leitura,
    icone,
    indicador,
    lista_de_fontes,
    nota_de_fonte,
    ponto,
    texto_de_falha,
)
from painel.componentes.cabecalho import cabecalho_da_tela
from painel.componentes.filtro_de_dia import Filtro
from painel.componentes.formato import contagem, data_curta, dinheiro, numero
from painel.dados import obter_fonte
from painel.dados.modelo import (
    FUSO,
    Alarme,
    Ambiente,
    ContagemPorDia,
    Credencial,
    DiaDoVerde,
    Estado,
    EstadoDoAlarme,
    GastoDeIA,
    Leitura,
    ResumoDoDia,
)
from painel.dados.telas import dias_passados, ler_ja, preparar
from painel.precos import total

dash.register_page(__name__, path="/", name="Todas as aplicações", order=-1, title="Todas as aplicações · Visor")

TELA = "todas"
FILTRADO = "No cartão da Maria, as conversas e o Verde passam a ser daquele dia."
DE_AGORA = "Os avisos, o que vence e a credencial continuam sendo de agora."
filtro_de_dia.registrar(TELA, FILTRADO, DE_AGORA)

DIAS_DO_GRAFICO = 30


# ── O cadastro do Visor: as aplicações da DGD e o que se acompanha de cada uma ──


class Aplicacao(NamedTuple):
    nome: str
    descricao: str
    tecnologias: tuple[str, ...]
    grupo: str  # "breve" (em breve) ou "nao" (não conectada)


OUTRAS = (
    # 15/12 (pedido da Nicole): o Email NUDECON fica como em breve.
    Aplicacao("Email NUDECON", "Envia ao NUDECON os casos que a Maria encaminha.", ("AWS Lambda", "SES"), "breve"),
    Aplicacao("Painéis Analíticos", "Indicadores do Verde, da MarIA e dos projetos da DGD.", ("Django", "BigQuery"), "nao"),
    Aplicacao("Autoriza Maria", "Login Único GOV.BR para os sistemas da Defensoria.", ("Django", "GOV.BR"), "nao"),
    Aplicacao("Guias", "Guia Maria e Guia de estudo de IA.", ("Páginas estáticas",), "nao"),
)
# 15/12: sem o Visor na lista (pedido da Nicole), nenhuma aplicação fica "pronta para conectar", e a aba saiu.
SELOS = {"breve": "Em breve", "nao": "Não conectada"}
GRUPOS = (("todas", "Todas"), ("breve", "Em breve"), ("nao", "Não conectadas"))

ASPECTOS = ("No ar", "Erros", "Tempo de resposta", "Implantações", "Credenciais", "Custo", "Segurança")
# Por aplicação, o estado de cada aspecto: "ok" (monitorado), "parcial" ou "nao".
COBERTURA: dict[str, tuple[str, ...]] = {
    "Maria": ("ok", "ok", "ok", "ok", "ok", "parcial", "parcial"),
    **{a.nome: ("nao",) * len(ASPECTOS) for a in OUTRAS},
}
NOME_DO_ESTADO = {"ok": "monitorado", "parcial": "parcial", "nao": "não conectado"}
CONECTADAS = sum(1 for estados in COBERTURA.values() if any(e != "nao" for e in estados))
NOTA_DA_COBERTURA = (
    "Na Maria, o custo é parcial porque os recursos ainda não têm a etiqueta da aplicação, e a segurança é parcial porque faltam duas permissões."
)
CADASTRO = "cadastro do Visor"


def _cobertos(nome: str) -> int:
    """Os aspectos monitorados por inteiro; o parcial não conta."""
    return sum(1 for e in COBERTURA[nome] if e == "ok")


# ── As leituras ──────────────────────────────────────────────────────────────


class Leituras(NamedTuple):
    agora: datetime
    dia: date
    escolhido: bool
    alarmes: Leitura[list[Alarme]]
    credenciais: dict[Ambiente, Leitura[Credencial]]
    resumo: Leitura[ResumoDoDia]
    por_dia: Leitura[list[ContagemPorDia]]
    verde: list[Leitura[list[DiaDoVerde]]]
    gasto: Leitura[GastoDeIA]

    def todas(self) -> list[Leitura[Any]]:
        return [self.alarmes, *self.credenciais.values(), self.resumo, self.por_dia, *self.verde, self.gasto]


def _meses(dia: date) -> list[date]:
    """O mês do dia e o anterior: os 30 dias do gráfico atravessam a virada."""
    primeiro = dia.replace(day=1)
    return [(primeiro - timedelta(days=1)).replace(day=1), primeiro]


def ler(escolha: Filtro) -> Leituras:
    agora = datetime.now(FUSO)
    dia = filtro_de_dia.dia_de(escolha.quando) or agora.date()
    fonte = obter_fonte()
    alarmes = ler_ja(fonte.alarmes)
    credenciais = {a: ler_ja(partial(fonte.credencial, a)) for a in Ambiente}
    resumo = ler_ja(lambda: fonte.resumo_do_dia(Ambiente.PRODUCAO, None if dia == agora.date() else dia))
    por_dia = ler_ja(lambda: fonte.atendimentos_por_dia(Ambiente.PRODUCAO))
    verde = [ler_ja(partial(fonte.verde_do_mes, Ambiente.PRODUCAO, m)) for m in _meses(agora.date())]
    gasto = ler_ja(partial(fonte.gasto_do_mes, agora.date().replace(day=1)))
    return Leituras(
        agora=agora,
        dia=dia,
        escolhido=escolha.quando is not None,
        alarmes=alarmes.result(),
        credenciais={a: f.result() for a, f in credenciais.items()},
        resumo=resumo.result(),
        por_dia=por_dia.result(),
        verde=[f.result() for f in verde],
        gasto=gasto.result(),
    )


# ── O resumo no topo ─────────────────────────────────────────────────────────


def _disparados(alarmes: list[Alarme]) -> list[Alarme]:
    return [a for a in alarmes if a.estado is EstadoDoAlarme.DISPARADO]


def _vencem(dados: Leituras) -> list[Credencial]:
    limite = dados.agora + timedelta(days=30)
    return [c.valor for c in dados.credenciais.values() if c.estado is Estado.OK and c.valor is not None and c.valor.valida_ate <= limite]


def _conectadas() -> html.Section:
    total = len(COBERTURA)
    return html.Section(
        [
            html.P([icone("elo"), "Conectadas ao Visor"], className="indicador-rotulo"),
            html.P([numero(CONECTADAS), html.Span(f" de {total}", className="unidade")], className="indicador-valor"),
            html.Div(
                [html.Span(className="segmento cheio" if i < CONECTADAS else "segmento") for i in range(total)],
                className="segmentos",
                **aria(hidden="true"),
            ),
            html.P(CADASTRO, className="nota-do-cadastro"),
        ],
        className="cartao-cadastro",
    )


def _resumo(dados: Leituras) -> html.Div:
    def avisos() -> Valor:
        ativos = _disparados(dados.alarmes.valor or [])
        return Valor(numero(len(ativos)), "ruim" if ativos else "bom", legenda="os mesmos do email, quando ele entrar")

    def vencem() -> Valor:
        lista = _vencem(dados)
        if not lista:
            return Valor("0", "bom", legenda="nenhuma credencial vence nos próximos 30 dias")
        primeira = min(c.valida_ate for c in lista)
        return Valor(numero(len(lista)), "atencao", legenda=f"credencial do Verde, a primeira em {data_curta(primeira)}")

    def custo() -> Valor:
        # A IA é o que o Visor mede; o resto da conta espera a leitura da fatura (decisão de 30/11).
        return Valor(dinheiro(total(dados.gasto.valor)) if dados.gasto.valor else "US$ 0,00", legenda="a conta inteira espera a leitura da fatura")

    return html.Div(
        [
            _conectadas(),
            indicador("Avisos ativos", "sino", [dados.alarmes], avisos, "Nenhum alarme lido.", dados.agora),
            indicador("Vencem em 30 dias", "chave", list(dados.credenciais.values()), vencem, "Nenhuma conferência da credencial.", dados.agora),
            indicador("Custo da IA no mês", "carteira", [dados.gasto], custo, "Nenhum gasto de IA neste mês.", dados.agora),
        ],
        className="grade-indicadores todas-resumo",
    )


# ── O cartão da Maria ────────────────────────────────────────────────────────


def _recusas_por_dia(dados: Leituras) -> dict[date, int]:
    """Os dias em que o Verde recusou consultas (o 401 da credencial), dos dois meses lidos."""
    return {d.dia: d.recusadas for leitura in dados.verde if leitura.estado is Estado.OK for d in leitura.valor or [] if d.recusadas}


# As cores do cartão da Maria no canvas: o fundo verde escuro, a curva dourada e o vermelho
# dos dias em que o Verde recusou a credencial.
DOURADO_CLARO = "#ccc692"
TEXTO_NO_VERDE = "#b5c4ba"


def _figura(dados: Leituras, dias: list[ContagemPorDia], tema: str | None) -> go.Figure:
    recusas = _recusas_por_dia(dados)
    meio_dia = [datetime.combine(d.dia, time(12), tzinfo=FUSO) for d in dias]
    notas = [f" · o Verde recusou {numero(recusas[d.dia])}" if recusas.get(d.dia) else "" for d in dias]
    figura = go.Figure()
    for d in dias:
        if recusas.get(d.dia):
            inicio = datetime.combine(d.dia, time(), tzinfo=FUSO)
            figura.add_vrect(x0=inicio, x1=inicio + timedelta(days=1), fillcolor="rgba(240,110,95,0.55)", layer="below", line_width=0)
    figura.add_scatter(
        x=meio_dia,
        y=[d.comecaram for d in dias],
        mode="lines+markers",
        line={"color": DOURADO_CLARO, "width": 2, "shape": "spline", "smoothing": 0.6},
        marker={"size": 5, "color": DOURADO_CLARO},
        fill="tozeroy",
        fillcolor="rgba(204,198,146,0.18)",
        customdata=notas,
        hovertemplate="%{x|%d/%m}: %{y} conversas%{customdata}<extra></extra>",
    )
    figura.update_layout(
        **{
            **graficos.layout_base(tema),
            "font": {"family": "Archivo, system-ui, sans-serif", "color": TEXTO_NO_VERDE, "size": 11},
            # 15/12: as datas embaixo têm espaço próprio (b) e o pico tem folga (t e o teto do eixo): antes, com
            # margem zero, a curva e as datas encostavam na borda e cortavam, mais ainda com os números da produção.
            "margin": {"l": 8, "r": 8, "t": 10, "b": 24},
        },
        height=124,
        xaxis={"showgrid": False, "fixedrange": True, "tickformat": "%d/%m", "color": TEXTO_NO_VERDE, "automargin": True},
        yaxis={"visible": False, "fixedrange": True, "range": [0, _teto(dias)]},
    )
    figura.update_traces(cliponaxis=False)
    return figura


def _teto(dias: list[ContagemPorDia]) -> float:
    """O topo do eixo: 25% acima do dia mais alto, para a curva arredondada (spline) não passar da borda."""
    return max((d.comecaram for d in dias), default=0) * 1.25 or 1


def conteudo_do_grafico(dados: Leituras, tema: str | None) -> list[Any]:
    leitura = dados.por_dia
    dias = (leitura.valor or [])[-DIAS_DO_GRAFICO:]
    if leitura.estado is Estado.INDISPONIVEL:
        return [texto_de_falha(leitura)]
    if not any(d.comecaram for d in dias):
        return [html.P(f"Nenhuma conversa em produção nos últimos {DIAS_DO_GRAFICO} dias.", className="texto-vazio")]
    figura = filtro_de_dia.destacar(_figura(dados, dias, tema), dados.dia if dados.escolhido else None, tema)
    return [filtro_de_dia.grafico(TELA, "dias", figura)]


def _numeros_da_maria(dados: Leituras) -> html.Dl:
    no_dia = "hoje" if dados.dia == dados.agora.date() else f"em {data_curta(dados.dia)}"

    def conversas(r: ResumoDoDia) -> str:
        return numero(r.comecaram)

    def aceitas(r: ResumoDoDia) -> str:
        return f"{round(100 * r.aceitas_verde / r.consultas_verde)}%" if r.consultas_verde else "nenhuma consulta"

    def credencial(c: Credencial) -> Any:
        if c.valida_ate <= dados.agora:
            return html.Span("vencida", className="tom-ruim")
        return data_curta(c.valida_ate)

    pares = [
        (f"Conversas {no_dia}", celula_de_leitura(dados.resumo, conversas, "nenhuma")),
        (f"Consultas ao Verde aceitas {no_dia}", celula_de_leitura(dados.resumo, aceitas, "nenhuma consulta")),
        ("Credencial do Verde vale até", celula_de_leitura(dados.credenciais[Ambiente.PRODUCAO], credencial, "sem conferência")),
    ]
    return html.Dl(
        [peca for rotulo, valor in pares for peca in (html.Div([html.Dt(rotulo), html.Dd(valor)], className="todas-numero"),)], className="todas-numeros"
    )


def _situacao_da_maria(dados: Leituras) -> Any:
    if dados.alarmes.estado is Estado.INDISPONIVEL:
        return ponto("Avisos sem leitura", "atencao")
    if dados.alarmes.estado is not Estado.OK or not dados.alarmes.valor:
        return ponto("Nenhum alarme lido", "neutro")
    ativos = _disparados(dados.alarmes.valor)
    if ativos:
        return ponto(contagem(len(ativos), "aviso ativo", "avisos ativos"), "ruim")
    return ponto("Sem aviso agora", "bom")


def _cartao_da_maria(dados: Leituras, escolhida: str | None) -> html.Section:
    """O cartão em destaque do canvas: a única aplicação conectada, em verde escuro."""
    leituras: list[Leitura[Any]] = [dados.resumo, dados.credenciais[Ambiente.PRODUCAO], dados.por_dia, *dados.verde, dados.alarmes]
    return html.Section(
        [
            html.Div(
                [
                    html.Img(src="/assets/maria-rosto.webp", alt="", className="todas-maria-rosto"),
                    html.Div(
                        [
                            html.Div([html.Strong("Maria", className="todas-maria-nome"), _situacao_da_maria(dados)], className="todas-maria-linha"),
                            html.P("Assistente da Defensoria no WhatsApp", className="todas-maria-descricao"),
                            html.Div(
                                [html.Span(t, className="todas-etiqueta") for t in ("LangGraph", "AWS · Virgínia e São Paulo", "Nível 5 de 5")],
                                className="todas-etiquetas",
                            ),
                        ]
                    ),
                ],
                className="todas-maria-topo",
            ),
            _numeros_da_maria(dados),
            dcc.Link([html.Span("Abrir a Maria"), icone("encaminhar")], href="/gestao/maria", className="todas-abrir"),
            html.Div(
                [
                    html.Div(conteudo_do_grafico(dados, None), id="todas-grafico"),
                    html.P(
                        f"conversas por dia, produção, últimos {DIAS_DO_GRAFICO} dias · em vermelho, os dias em que o Verde recusou consultas · clique num dia para filtrar",
                        className="todas-grafico-legenda",
                    ),
                    nota_de_fonte(leituras, dados.agora),
                ],
                className="todas-grafico",
            ),
        ],
        className="todas-heroi" + (" escolhida" if escolhida == "Maria" else ""),
        **aria(label="Aplicação conectada: Maria"),
    )


# ── As outras aplicações e a cobertura (cadastro do Visor) ───────────────────


class Escolha(NamedTuple):
    """O que o clique escolheu nas aplicações e na cobertura."""

    app: str | None = None
    aspecto: str | None = None
    grupo: str = "todas"
    busca: str = ""

    @staticmethod
    def de(guardado: Any) -> Escolha:
        if not isinstance(guardado, dict):
            return Escolha()
        return Escolha(guardado.get("app"), guardado.get("aspecto"), guardado.get("grupo") or "todas", guardado.get("busca") or "")

    def guardar(self) -> dict[str, Any]:
        return {"app": self.app, "aspecto": self.aspecto, "grupo": self.grupo, "busca": self.busca}


def _nivel(nome: str) -> html.Span:
    n = _cobertos(nome) if nome in COBERTURA else 0
    return html.Span(
        [*(html.Span(className="nivel-ponto cheio" if i < n else "nivel-ponto") for i in range(5)), html.Span(f"{n}/5", className="nivel-texto")],
        className="nivel",
        role="img",
        **aria(label=f"Nível de conexão: {n} de 5"),
    )


def _cartoes(escolha: Escolha) -> list[Any]:
    busca = escolha.busca.strip().lower()
    apps = [
        a
        for a in OUTRAS
        if (escolha.grupo == "todas" or a.grupo == escolha.grupo)
        and (not escolha.app or a.nome == escolha.app)
        and (not escolha.aspecto or COBERTURA[a.nome][ASPECTOS.index(escolha.aspecto)] != "nao")
        and (not busca or busca in a.nome.lower() or busca in a.descricao.lower())
    ]
    cartoes: list[Any] = [
        html.Button(
            [
                html.Span(SELOS[a.grupo], className=f"todas-selo todas-selo-{a.grupo}"),
                html.Strong(a.nome, className="todas-app-nome"),
                html.Span(a.descricao, className="todas-app-descricao"),
                html.Div([html.Span(t, className="todas-etiqueta") for t in a.tecnologias], className="todas-etiquetas"),
                html.Div([html.Span("Nível de conexão", className="todas-nivel-rotulo"), _nivel(a.nome)], className="todas-nivel"),
            ],
            id={"tipo": "todas-app", "nome": a.nome},
            n_clicks=0,
            # 15/12: o grupo vira classe, para o "em breve" aparecer apagado (o clique continua igual).
            className=f"todas-app todas-app-{a.grupo}" + (" escolhida" if escolha.app == a.nome else ""),
            title="Clique para tirar o filtro" if escolha.app == a.nome else f"Clique para ver só {a.nome}",
        )
        for a in apps
    ]
    if not cartoes:
        if escolha.app == "Maria":
            texto = "A Maria está no quadro acima."
        elif escolha.aspecto:
            texto = f"Nenhuma destas aplicações tem o aspecto {escolha.aspecto.lower()} acompanhado ainda; só a Maria."
        else:
            texto = "Nenhuma aplicação com esse filtro."
        cartoes.append(html.P(texto, className="texto-vazio todas-nenhuma"))
    if not escolha.app and not escolha.aspecto and not busca:
        cartoes.append(
            dcc.Link(
                [icone("mais"), html.Strong("Conectar aplicação"), html.Span("Cadastro, fontes de dados e avisos, em 6 passos")],
                href="/conectar",
                className="todas-conectar",
            )
        )
    return cartoes


def _abas(escolha: Escolha) -> html.Div:
    contas = {"todas": len(OUTRAS), **{g: sum(1 for a in OUTRAS if a.grupo == g) for g in SELOS}}
    return html.Div(
        [
            html.Button(
                [nome, html.Span(numero(contas[chave]), className="todas-aba-conta")],
                id={"tipo": "todas-grupo", "nome": chave},
                n_clicks=0,
                role="tab",
                className="todas-aba" + (" ativa" if escolha.grupo == chave else ""),
                **aria(selected="true" if escolha.grupo == chave else "false"),
            )
            for chave, nome in GRUPOS
        ],
        className="todas-abas",
        role="tablist",
        **aria(label="Filtrar aplicações"),
    )


def _celula(app: str, aspecto: str, escolha: Escolha) -> html.Td:
    estado = COBERTURA[app][ASPECTOS.index(aspecto)]
    ambos = escolha.app == app and escolha.aspecto == aspecto
    marcada = escolha.app == app or escolha.aspecto == aspecto
    return html.Td(
        html.Button(
            [html.Span(className=f"cobertura-marca cobertura-{estado}"), html.Span(NOME_DO_ESTADO[estado], className="visualmente-escondido")],
            id={"tipo": "todas-celula", "app": app, "aspecto": aspecto},
            n_clicks=0,
            className="cobertura-botao" + (" ambos" if ambos else ""),
            title=f"{app} · {aspecto}: {NOME_DO_ESTADO[estado]} · " + ("clique para tirar" if ambos else "clique para filtrar"),
        ),
        className="cobertura-celula" + (" marcada" if marcada else ""),
    )


def _cobertura(escolha: Escolha) -> html.Section:
    cabeca = html.Tr(
        [
            html.Th("Aplicação", scope="col"),
            *(
                html.Th(
                    html.Button(
                        aspecto,
                        id={"tipo": "todas-aspecto", "nome": aspecto},
                        n_clicks=0,
                        className="cobertura-titulo" + (" escolhida" if escolha.aspecto == aspecto else ""),
                        title="Clique para tirar o filtro" if escolha.aspecto == aspecto else f"Clique para ver só {aspecto.lower()}",
                        **aria(pressed="true" if escolha.aspecto == aspecto else "false"),
                    ),
                    scope="col",
                )
                for aspecto in ASPECTOS
            ),
            html.Th("Cobertura", scope="col"),
        ]
    )
    linhas = [
        html.Tr(
            [
                html.Th(
                    html.Button(
                        nome,
                        id={"tipo": "todas-linha", "nome": nome},
                        n_clicks=0,
                        className="cobertura-titulo" + (" escolhida" if escolha.app == nome else ""),
                        title="Clique para tirar o filtro" if escolha.app == nome else f"Clique para ver só {nome}",
                        **aria(pressed="true" if escolha.app == nome else "false"),
                    ),
                    scope="row",
                ),
                *(_celula(nome, aspecto, escolha) for aspecto in ASPECTOS),
                html.Td(html.Span(f"{_cobertos(nome)} de {len(ASPECTOS)}", className="cobertura-total")),
            ]
        )
        for nome in COBERTURA
    ]
    notas: list[Any] = []
    if escolha.app or escolha.aspecto:
        partes = []
        if escolha.app:
            partes.append(f"{escolha.app}: {_cobertos(escolha.app)} de {len(ASPECTOS)} acompanhados.")
        if escolha.aspecto:
            com = [n for n in COBERTURA if COBERTURA[n][ASPECTOS.index(escolha.aspecto)] != "nao"]
            partes.append(f"{escolha.aspecto}: {', '.join(com) if com else 'nenhuma aplicação ainda'}.")
        notas.append(html.P(" ".join(partes), className="todas-nota-filtro"))
    return html.Section(
        [
            html.Header(
                [
                    html.Div([html.H2("Cobertura do monitoramento"), html.P("O que o Visor já acompanha em cada aplicação", className="quadro-lateral")]),
                    html.Ul(
                        [html.Li([html.Span(className=f"cobertura-marca cobertura-{e}"), NOME_DO_ESTADO[e].capitalize()]) for e in ("ok", "parcial", "nao")],
                        className="cobertura-legenda",
                        **aria(label="Legenda"),
                    ),
                ],
                className="quadro-topo",
            ),
            html.Div(html.Table([html.Thead(cabeca), html.Tbody(linhas)], className="tabela cobertura"), className="tabela-rolavel"),
            *notas,
            html.P(NOTA_DA_COBERTURA, className="nota-do-pe"),
            html.P(CADASTRO, className="nota-do-cadastro"),
        ],
        className="todas-cobertura",
    )


def _chips(escolha: Escolha) -> list[Any]:
    chips: list[Any] = []
    if escolha.app:
        chips.append(
            html.Button(
                [f"Aplicação: {escolha.app}", icone("fechar")],
                id={"tipo": "todas-tirar", "nome": "app"},
                n_clicks=0,
                className="todas-chip",
                **aria(label="Tirar o filtro da aplicação"),
            )
        )
    if escolha.aspecto:
        chips.append(
            html.Button(
                [f"Aspecto: {escolha.aspecto}", icone("fechar")],
                id={"tipo": "todas-tirar", "nome": "aspecto"},
                n_clicks=0,
                className="todas-chip",
                **aria(label="Tirar o filtro do aspecto"),
            )
        )
    if chips:
        chips.append(html.Button("Limpar", id={"tipo": "todas-tirar", "nome": "tudo"}, n_clicks=0, className="todas-limpar"))
    return chips


def _outras(escolha: Escolha) -> list[Any]:
    return [
        html.Div(_chips(escolha), className="todas-chips"),
        html.Section(
            [
                html.Header([html.H2("Aplicações da DGD"), _abas(escolha)], className="quadro-topo todas-outras-topo"),
                html.Div(_cartoes(escolha), className="todas-grade"),
                html.P(CADASTRO, className="nota-do-cadastro"),
            ],
            className="todas-outras",
        ),
        _cobertura(escolha),
    ]


# ── A tela ───────────────────────────────────────────────────────────────────


def _corpo(dados: Leituras, escolha: Escolha) -> list[Any]:
    return [_resumo(dados), _cartao_da_maria(dados, escolha.app)]


def _tela(escolha_do_dia: Filtro) -> html.Div:
    dados = ler(escolha_do_dia)
    escolha = Escolha()
    return html.Div(
        [
            cabecalho_da_tela(
                "Todas as aplicações",
                "A saúde, os custos e os prazos de cada aplicação da DGD, num lugar só.",
                trilha="DIRETORIA DE GESTÃO DE DADOS",
                tela="Todas as aplicações",
                acoes=[
                    html.Label(
                        [
                            html.Span("Procurar aplicação", className="visualmente-escondido"),
                            dcc.Input(id="todas-busca", type="search", placeholder="Procurar aplicação", debounce=True, className="todas-busca"),
                        ]
                    ),
                    dcc.Link([icone("mais"), "Conectar aplicação"], href="/conectar", className="botao-primario"),
                ],
            ),
            filtro_de_dia.armazem(TELA, escolha_do_dia),
            filtro_de_dia.faixa(TELA, escolha_do_dia),
            dcc.Store(id="todas-escolha", data=escolha.guardar()),
            html.Div(_corpo(dados, escolha), id="todas-corpo", className="tela-corpo"),
            html.Div(_outras(escolha), id="todas-outras", className="tela-corpo"),
            html.Div(lista_de_fontes(dados.todas(), dados.agora), id="todas-fontes"),
        ],
        className="tela tela-larga",
    )


def layout(dia: str | None = None, **_: str) -> html.Div:
    agora = datetime.now(FUSO)
    escolhido = filtro_de_dia.ler(dia, agora)
    # Os dias do gráfico, lidos por trás: o clique num deles já encontra a leitura.
    for passado in dias_passados(DIAS_DO_GRAFICO, agora):
        preparar("resumo_do_dia", Ambiente.PRODUCAO, passado)
    return _tela(Filtro(escolhido))


@callback(
    Output("todas-corpo", "children"),
    Output("todas-fontes", "children"),
    Input("relogio", "n_intervals"),
    filtro_de_dia.entrada(TELA),
    Input("todas-escolha", "data"),
    prevent_initial_call=True,
)
def atualizar(_: int | None, guardado: Any, escolha: Any) -> tuple[list[Any], Any]:
    dados = ler(filtro_de_dia.filtro(guardado))
    return _corpo(dados, Escolha.de(escolha)), lista_de_fontes(dados.todas(), dados.agora)


# Sem prevent_initial_call: na subida, aplica o tema guardado no navegador.
@callback(
    Output("todas-grafico", "children"),
    Input("tema", "data"),
    Input("relogio", "n_intervals"),
    filtro_de_dia.entrada(TELA),
)
def atualizar_o_grafico(tema: str | None, _: int | None, guardado: Any) -> list[Any]:
    return conteudo_do_grafico(ler(filtro_de_dia.filtro(guardado)), tema)


@callback(
    Output("todas-escolha", "data"),
    Input({"tipo": "todas-app", "nome": ALL}, "n_clicks"),
    Input({"tipo": "todas-linha", "nome": ALL}, "n_clicks"),
    Input({"tipo": "todas-aspecto", "nome": ALL}, "n_clicks"),
    Input({"tipo": "todas-celula", "app": ALL, "aspecto": ALL}, "n_clicks"),
    Input({"tipo": "todas-grupo", "nome": ALL}, "n_clicks"),
    Input({"tipo": "todas-tirar", "nome": ALL}, "n_clicks"),
    Input("todas-busca", "value"),
    State("todas-escolha", "data"),
    prevent_initial_call=True,
)
def escolher(*argumentos: Any) -> dict[str, Any]:
    atual = Escolha.de(argumentos[-1])
    gatilho = dash.ctx.triggered_id
    # Um botão que acabou de nascer na tela redesenhada também dispara, com zero cliques.
    if isinstance(gatilho, dict) and not (dash.ctx.triggered and dash.ctx.triggered[0].get("value")):
        return atual.guardar()
    return proxima(atual, gatilho, argumentos[-2]).guardar()


def proxima(atual: Escolha, gatilho: Any, busca: str | None) -> Escolha:
    """A escolha depois de um clique: o mesmo ponto de novo tira o filtro."""
    if gatilho == "todas-busca":
        return Escolha(atual.app, atual.aspecto, atual.grupo, busca or "")
    if not isinstance(gatilho, dict):
        return atual
    tipo = gatilho.get("tipo")
    if tipo in ("todas-app", "todas-linha"):
        nome = gatilho["nome"]
        return Escolha(None if atual.app == nome else nome, atual.aspecto, atual.grupo, atual.busca)
    if tipo == "todas-aspecto":
        nome = gatilho["nome"]
        return Escolha(atual.app, None if atual.aspecto == nome else nome, atual.grupo, atual.busca)
    if tipo == "todas-celula":
        app, aspecto = gatilho["app"], gatilho["aspecto"]
        if atual.app == app and atual.aspecto == aspecto:
            return Escolha(None, None, atual.grupo, atual.busca)
        return Escolha(app, aspecto, atual.grupo, atual.busca)
    if tipo == "todas-grupo":
        return Escolha(atual.app, atual.aspecto, gatilho["nome"], atual.busca)
    if tipo == "todas-tirar":
        nome = gatilho["nome"]
        if nome == "app":
            return Escolha(None, atual.aspecto, atual.grupo, atual.busca)
        if nome == "aspecto":
            return Escolha(atual.app, None, atual.grupo, atual.busca)
        return Escolha(None, None, atual.grupo, atual.busca)
    return atual


@callback(Output("todas-outras", "children"), Input("todas-escolha", "data"), prevent_initial_call=True)
def mostrar_as_outras(guardado: Any) -> list[Any]:
    return _outras(Escolha.de(guardado))
