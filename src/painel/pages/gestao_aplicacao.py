"""Tela de uma aplicação na Gestão (canvas, GestaoMaria e as outras 4, 30/11): /gestao/<chave>.

A situação de uma aplicação: o que está funcionando, os alertas, o que ela usa na AWS e
quanto custa. O estado e as checagens são os mesmos da Visão geral (painel/aplicacoes.py).
O custo é o da IA para a Maria, a única aplicação com IA; o resto do custo espera a leitura
da fatura, que ficou de fora (decisão de 30/11), e aparece reservado.
"""

from __future__ import annotations

from datetime import datetime
from functools import partial
from typing import Any

import dash
from dash import Input, Output, State, callback, dcc, html

from painel import aplicacoes, periodo
from painel.aplicacoes import ESTADOS, ICONES, NOMES, O_QUE_FAZ, ORDEM, SIGLAS, Cartao, Leituras, codigo, ler
from painel.componentes.blocos import aria, icone, lista_de_fontes, nota_de_fonte
from painel.componentes.cabecalho import filtro_de_periodo, registrar_calendario
from painel.componentes.formato import MESES, dinheiro, numero
from painel.dados import fontes, obter_fonte
from painel.dados.modelo import Alarme, Estado, EstadoDoAlarme, GastoDeIA, Leitura, TipoDeAlarme
from painel.dados.telas import ler_ja
from painel.precos import total_da_maria

dash.register_page(__name__, path_template="/gestao/<app>", name="Aplicação", title="Aplicação · Visor")

ID_DO_PERIODO = "app-periodo"
registrar_calendario(ID_DO_PERIODO)
SITUACAO = {"ok": ("bom", "certo"), "atencao": ("atencao", "alerta"), "erro": ("ruim", "fechar"), "sem": ("suave", "busca")}
NOME_DO_ALARME = {
    TipoDeAlarme.SEM_HOST_SAUDAVEL: "a Maria saiu do ar",
    TipoDeAlarme.ERROS_5XX: "erros da Maria",
    TipoDeAlarme.CPU_ALTA: "CPU alta",
    TipoDeAlarme.LATENCIA_P99: "respostas lentas",
    TipoDeAlarme.VERDE_RECUSOU: "o Verde recusou a credencial",
}
REGIAO_EM_PALAVRAS = {"us-east-1": "Virgínia", "sa-east-1": "São Paulo"}
TIPO_EM_PALAVRAS = {"funcao": "função (Lambda)", "banco": "banco (RDS)", "servico": "serviço (ECS)"}
# Onde ver mais sobre cada aplicação: (nome, caminho, nota).
LINKS = {
    "maria": (
        ("Por aplicação", "/por-aplicacao", "conversas, calendário e motivos"),
        ("Resultados", "/resultados", "fluxos da Maria"),
        ("Desempenho do atendimento", "/desempenho", "funil e por que não concluíram"),
        ("Custos", "/aplicacao", "o gasto da IA em detalhe"),
    ),
}


def _links(chave: str) -> tuple[tuple[str, str, str], ...]:
    return LINKS.get(chave) or (
        ("Por aplicação", f"/por-aplicacao?app={chave}", f"aba {NOMES[chave]}"),
        ("Resultados", f"/resultados?app={chave}", "o que é próprio dela"),
    )


def _chave(app: str | None) -> str:
    return app if app in ORDEM else "maria"


def _ler_extra(chave: str, agora: datetime) -> tuple[Leitura[list[Alarme]], Leitura[GastoDeIA] | None]:
    fonte = obter_fonte()
    alarmes = ler_ja(fonte.alarmes)
    gasto = ler_ja(partial(fonte.gasto_do_mes, agora.date().replace(day=1))) if chave == "maria" else None
    return alarmes.result(), gasto.result() if gasto else None


# ── As partes ────────────────────────────────────────────────────────────────


def _botoes(chave: str, lista: list[Cartao]) -> html.Nav:
    estado = {c.chave: c.estado for c in lista}
    return html.Nav(
        [
            dcc.Link([icone("grade"), "Todas"], href="/visao-geral", className="geral-botao"),
            *(
                dcc.Link(
                    [icone(ICONES[k]), NOMES[k], html.Span(className=f"geral-ponto geral-{estado[k]}")],
                    href=f"/gestao/{k}",
                    className="geral-botao" + (" atual" if k == chave else ""),
                    title=ESTADOS[estado[k]],
                )
                for k in ORDEM
            ),
        ],
        className="geral-botoes",
        **aria(label="Aplicações"),
    )


CK = {"ok": "certo", "atencao": "alerta", "erro": "fechar", "sem": "mais"}


def _numero(rotulo: str, valor: str, nota: str, tom: str = "bom") -> html.Div:
    vazio = valor == "[n]"
    return html.Div(
        [
            html.Span(rotulo, className="app-n-rotulo"),
            html.Span(valor, className=f"app-n-valor tom-{'vazio' if vazio else tom}"),
            html.Span(nota, className="app-n-nota"),
        ],
        className="app-n" + (" app-n-vazio" if vazio else ""),
    )


def _numeros(dados: Leituras, c: Cartao) -> html.Section:
    """Os números principais, como no canvas: quatro na Maria; nas outras, os da Visão geral,
    com "[n]" onde não há leitura."""
    if c.chave == "maria":
        n = aplicacoes.numeros_da_maria(dados)
        if n is None:
            caixas = [_numero(r, "[n]", "sem leitura agora") for r in ("CONVERSAS", "CONCLUÍDAS NA MARIA", "ATENDIMENTO HUMANO", "PARARAM NO MEIO")]
        else:
            caixas = [
                _numero("CONVERSAS", numero(n.conversas), f"que começaram {aplicacoes.rotulo(dados)}"),
                _numero("CONCLUÍDAS NA MARIA", aplicacoes.parte(n.concluidas, n.conversas), f"{numero(n.concluidas)} conversas"),
                _numero("ATENDIMENTO HUMANO", aplicacoes.parte(n.humano, n.conversas), f"{numero(n.humano)} conversas", "dourado"),
                _numero("PARARAM NO MEIO", aplicacoes.parte(n.pararam, n.conversas), f"{numero(n.pararam)} conversas", "suave"),
            ]
    else:
        caixas = [
            _numero(rotulo.upper(), "[n]" if valor == "sem leitura" else valor, "a ler quando conectar" if valor == "sem leitura" else "", tom)
            for valor, rotulo, tom in c.numeros
        ]
    # A fonte e a hora de cada número ficam na lista do pé da tela (regra do projeto), escondidas aqui.
    return html.Section(
        [*caixas, html.Div(nota_de_fonte(c.leituras, dados.agora), className="app-numeros-fonte")], className="app-ns", **aria(label="Números principais")
    )


def _topo_do_quadro(titulo: str, dica: str, lateral: Any = None) -> html.Div:
    return html.Div([html.H2(titulo), html.Span(dica, className="app-q-dica"), lateral], className="app-q-topo")


def _checagens(c: Cartao) -> html.Section:
    itens = [
        html.Li(
            [
                html.Span(icone(CK[s]), className=f"app-ck app-ck-{s}"),
                html.Span([html.Strong(codigo(nome)), " ", html.Span(codigo(detalhe), className="app-ck-detalhe")]),
            ]
        )
        for s, nome, detalhe in c.checagens
    ]
    return html.Section(
        [
            _topo_do_quadro(
                "O que está funcionando",
                "pelas métricas da conta e pelos logs",
                html.Span(f"últimos {fontes.DIAS_DAS_APLICACOES} dias", className="app-q-mono"),
            ),
            html.Ul(itens, className="app-cks"),
        ],
        className="app-q",
    )


def _alertas(c: Cartao, alarmes: Leitura[list[Alarme]]) -> html.Section:
    # (nível, situação, título, quando, tom)
    linhas: list[tuple[str, str, str, str, str]] = [
        ("ATENÇÃO" if s == "atencao" else "CRÍTICO", "Ativo", f"{nome} {detalhe}", "agora", "atencao" if s == "atencao" else "ruim")
        for s, nome, detalhe in c.checagens
        if s in ("atencao", "erro")
    ]
    if alarmes.estado is Estado.OK and alarmes.valor:
        # Os alarmes de infra/alertas são todos da Maria.
        disparados = [a for a in alarmes.valor if a.estado is EstadoDoAlarme.DISPARADO] if c.chave == "maria" else []
        linhas += [("CRÍTICO", "Ativo", f"Alarme disparado: {NOME_DO_ALARME[a.tipo]}", "agora", "ruim") for a in disparados]
    elif alarmes.estado is Estado.VAZIO:
        linhas.append(("ATENÇÃO", "Ativo", "Nenhum alarme ligado na conta da AWS", "vale para todas as aplicações", "atencao"))
    if not linhas:
        corpo: Any = html.P("Nada pedindo atenção nesta aplicação agora.", className="texto-vazio")
    else:
        corpo = [
            html.Div(
                [
                    html.Span(className=f"app-al-barra fundo-{tom}"),
                    html.Div(
                        [
                            html.Span(
                                [html.Span(nivel, className=f"app-al-nivel tom-{tom}"), html.Span(situacao, className="app-al-situacao")],
                                className="app-al-linha",
                            ),
                            html.Strong(codigo(titulo)),
                            html.Span(quando, className="app-al-quando"),
                        ]
                    ),
                ],
                className="app-al",
            )
            for nivel, situacao, titulo, quando, tom in linhas
        ]
    return html.Section([_topo_do_quadro("Alertas", "os avisos desta aplicação"), html.Div(corpo, className="app-als")], className="app-q")


def _recursos(dados: Leituras, chave: str) -> html.Section:
    regiao = {nome: r for _, _, nome, r in fontes.RECURSOS_DAS_APLICACOES}
    linhas: list[tuple[str, str, str, str, str, str]] = []  # (nome, tipo, região, estado, tom, uso)
    if chave == "maria":
        for ambiente, leitura in dados.saude.items():
            saude = leitura.valor if leitura.estado is Estado.OK else None
            nome = fontes.SERVICO_ECS[ambiente]
            if saude is None:
                linhas.append((nome, "servico", fontes.REGIAO[ambiente], "sem leitura", "suave", "não deu para ler o balanceador"))
            else:
                no_ar = saude.hosts_saudaveis > 0
                linhas.append(
                    (
                        nome,
                        "servico",
                        fontes.REGIAO[ambiente],
                        "no ar" if no_ar else "fora do ar",
                        "ok" if no_ar else "ruim",
                        f"{saude.hosts_saudaveis} de {saude.hosts_desejados} rodando",
                    )
                )
    for r in aplicacoes.recursos_de(dados, chave) or []:
        if r.tipo == "funcao":
            linhas.append(
                (
                    r.nome,
                    "funcao",
                    regiao.get(r.nome, ""),
                    "com erro" if r.erros else "funcionando",
                    "ruim" if r.erros else "ok",
                    f"{r.chamadas} execuções, {r.erros} erros",
                )
            )
        else:
            linhas.append(
                (
                    r.nome,
                    "banco",
                    regiao.get(r.nome, ""),
                    "disponível" if r.no_ar else "sem métrica",
                    "ok" if r.no_ar else "ruim",
                    "em uso" if r.no_ar else "nada na última hora",
                )
            )
    cabeca = html.Div(
        [html.Span(t) for t in ("RECURSO", "TIPO", "REGIÃO", "ESTADO", f"ÚLTIMOS {fontes.DIAS_DAS_APLICACOES} DIAS")], className="app-rc app-rc-cabeca"
    )
    corpo: list[Any] = [cabeca]
    corpo += [
        html.Div(
            [
                html.Code(nome),
                html.Span(TIPO_EM_PALAVRAS[tipo]),
                html.Span(REGIAO_EM_PALAVRAS.get(reg, reg)),
                html.Span([html.Span(className=f"app-rc-ponto fundo-{tom}"), estado], className=f"app-rc-estado tom-{tom}"),
                html.Span(uso, className="app-rc-uso"),
            ],
            className="app-rc",
        )
        for nome, tipo, reg, estado, tom, uso in linhas
    ]
    if not linhas:
        corpo.append(
            html.P(
                "Nenhum recurso com o nome desta aplicação em ECS, Lambda ou RDS. Se ela roda em servidor próprio (EC2), o acesso atual não deixa ver.",
                className="app-rc-vazio",
            )
        )
    return html.Section(
        [
            html.Div([html.H2("Recursos na AWS"), html.Span("achados pelo nome, nas métricas da conta", className="app-q-dica")], className="app-q-topo"),
            html.Div(html.Div(corpo, className="app-rcs"), className="tabela-rolavel"),
        ],
        className="app-q app-q-largo",
        **aria(label="Recursos na AWS"),
    )


def _custo(dados: Leituras, chave: str, gasto: Leitura[GastoDeIA] | None) -> html.Section:
    rotulo = f"CUSTO EM {MESES[dados.agora.month - 1].upper()} (ATÉ {dados.agora:%d/%m})"
    if chave == "maria" and gasto is not None and gasto.estado is Estado.OK and gasto.valor is not None:
        valor, tom = dinheiro(total_da_maria(gasto.valor)), "bom"
        nota = "Só a inteligência artificial da Maria. Bancos, serviços e rede ainda não são separados por aplicação."
    elif chave == "maria" and gasto is not None and gasto.estado is Estado.INDISPONIVEL:
        valor, tom, nota = "[n]", "vazio", "Não deu para ler o gasto da IA agora."
    else:
        valor, tom = "[n]", "vazio"
        nota = "Entra no custo da conta. Fica separado quando os recursos tiverem a etiqueta Aplicacao."
    return html.Section(
        [
            html.Span(rotulo, className="app-custo-rotulo"),
            html.Span(valor, className=f"app-custo-valor tom-{tom}"),
            html.Span(nota, className="app-custo-nota"),
        ],
        className="app-custo",
        **aria(label="Custo"),
    )


def _onde_ver(chave: str) -> html.Section:
    return html.Section(
        [
            html.Span(f"ONDE VER MAIS SOBRE {SIGLAS[chave]}", className="app-onde-rotulo"),
            html.Div(
                [
                    dcc.Link([html.Strong([nome, icone("encaminhar")]), html.Span(nota)], href=caminho, className="app-link")
                    for nome, caminho, nota in _links(chave)
                ],
                className="app-links",
            ),
        ],
        className="app-onde",
        **aria(label="Onde ver mais"),
    )


def corpo(dados: Leituras, chave: str, alarmes: Leitura[list[Alarme]], gasto: Leitura[GastoDeIA] | None) -> list[Any]:
    lista = aplicacoes.cartoes(dados)
    c = next(x for x in lista if x.chave == chave)
    return [
        _botoes(chave, lista),
        html.P([O_QUE_FAZ[chave], " ", *codigo(c.frase)], className="app-resumo"),
        _numeros(dados, c),
        html.Div([_checagens(c), _alertas(c, alarmes)], className="app-par"),
        _recursos(dados, chave),
        html.Div([_custo(dados, chave, gasto), _onde_ver(chave)], className="app-par app-par-custo"),
        html.Footer(
            "Leitura pelas métricas da conta (serviços, funções e bancos) em Virgínia e São Paulo. Servidores próprios (EC2) e balanceador ficam de fora: o acesso atual não permite ler.",
            className="geral-rodape",
        ),
    ]


def _todas(dados: Leituras, alarmes: Leitura[list[Alarme]], gasto: Leitura[GastoDeIA] | None) -> list[Leitura[Any]]:
    return [*dados.todas(), alarmes, *([gasto] if gasto else [])]


def layout(app: str | None = None, **_: str) -> html.Div:
    chave = _chave(app)
    dados = ler(None, None, None)
    alarmes, gasto = _ler_extra(chave, dados.agora)
    filtro = filtro_de_periodo(ID_DO_PERIODO, dados.agora, periodo.Escolha.TRINTA_DIAS)
    return html.Div(
        [
            # Como no canvas (01/12): o ícone, o sobretítulo e o nome; o estado fica nos botões das aplicações.
            html.Header(
                [
                    html.Div(
                        [
                            html.Span(icone(ICONES[chave]), className="app-titulo-icone"),
                            html.Div(
                                [html.P(f"GESTÃO · VISÃO GERAL · {SIGLAS[chave]}", className="app-sobretitulo"), html.H1(NOMES[chave], className="tela-nome")]
                            ),
                        ],
                        className="app-titulo",
                    ),
                    # O período só muda os números da Maria; nas outras, os números são dos últimos 7 dias.
                    html.Div([html.P("PERÍODO", className="tela-filtro-rotulo"), filtro], className="tela-filtro", hidden=chave != "maria"),
                ],
                className="tela-cabecalho app-cabecalho",
            ),
            html.P(
                "A situação de uma aplicação: o que está funcionando, os alertas, o que ela usa na AWS e quanto custa. Os botões abaixo trocam de aplicação.",
                className="tela-pergunta",
            ),
            dcc.Store(id="app-chave", data=chave),
            html.Div(corpo(dados, chave, alarmes, gasto), id="app-corpo", className="tela-corpo"),
            html.Div(lista_de_fontes(_todas(dados, alarmes, gasto), dados.agora), id="app-fontes"),
        ],
        className="tela tela-larga",
    )


@callback(
    Output(f"{ID_DO_PERIODO}-texto", "children"),
    Output(f"{ID_DO_PERIODO}-caixa-da-data", "hidden"),
    Output(f"{ID_DO_PERIODO}-caixa-do-mes", "hidden"),
    Output("app-corpo", "children"),
    Output("app-fontes", "children"),
    Input("relogio", "n_intervals"),
    Input(ID_DO_PERIODO, "value"),
    Input(f"{ID_DO_PERIODO}-data", "value"),
    Input(f"{ID_DO_PERIODO}-mes", "value"),
    State("app-chave", "data"),
)
def atualizar(_: int | None, escolha: str | None, data: str | None, mes: str | None, app: str | None) -> tuple[Any, ...]:
    chave = _chave(app)
    dados = ler(escolha, data, mes)
    alarmes, gasto = _ler_extra(chave, dados.agora)
    return (
        periodo.descrever(dados.periodo),
        escolha != "data",
        escolha != "mes",
        corpo(dados, chave, alarmes, gasto),
        lista_de_fontes(_todas(dados, alarmes, gasto), dados.agora),
    )
