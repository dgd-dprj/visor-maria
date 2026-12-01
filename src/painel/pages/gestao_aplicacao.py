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
from painel.componentes.blocos import Pendencia, aria, icone, lista_de_fontes, nota_de_fonte, quadro, reservado
from painel.componentes.cabecalho import cabecalho, filtro_de_periodo, registrar_calendario
from painel.componentes.formato import MESES, dinheiro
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


def _numeros(dados: Leituras, c: Cartao) -> html.Section:
    return html.Section(
        [
            html.Div(
                [
                    html.Span(rotulo.upper(), className="porapp-medidor-titulo"),
                    html.Span(valor, className=f"app-numero tom-{tom}" + (" app-numero-sem" if valor == "sem leitura" else "")),
                ],
                className="app-numero-caixa" + (" app-numero-vazio" if valor == "sem leitura" else ""),
            )
            for valor, rotulo, tom in c.numeros
        ]
        + [html.Div(nota_de_fonte(c.leituras, dados.agora), className="app-numeros-fonte")],
        className="app-numeros",
        **aria(label="Números principais"),
    )


def _checagens(dados: Leituras, c: Cartao) -> html.Section:
    itens = [
        html.Li(
            [
                html.Span(icone(SITUACAO[s][1]), className=f"desemp-regra-icone fundo-claro-{SITUACAO[s][0]} tom-{SITUACAO[s][0]}"),
                html.Span([html.Strong(codigo(nome)), " ", *codigo(detalhe)]),
            ],
            className="app-checagem",
        )
        for s, nome, detalhe in c.checagens
    ]
    return quadro(
        "O que está funcionando",
        html.Ul(itens, className="app-checagens"),
        c.leituras,
        dados.agora,
        lateral="pelas métricas da conta e pelos logs",
        classe="porapp-quadro",
    )


def _alertas(dados: Leituras, c: Cartao, alarmes: Leitura[list[Alarme]]) -> html.Section:
    linhas: list[tuple[str, str, str]] = [
        ("ATENÇÃO" if s == "atencao" else "CRÍTICO", f"{nome} {detalhe}", "atencao" if s == "atencao" else "ruim")
        for s, nome, detalhe in c.checagens
        if s in ("atencao", "erro")
    ]
    if alarmes.estado is Estado.OK and alarmes.valor:
        # Os alarmes de infra/alertas são todos da Maria.
        disparados = [a for a in alarmes.valor if a.estado is EstadoDoAlarme.DISPARADO] if c.chave == "maria" else []
        linhas += [("CRÍTICO", f"Alarme disparado: {NOME_DO_ALARME[a.tipo]}", "ruim") for a in disparados]
    elif alarmes.estado is Estado.VAZIO:
        linhas.append(("ATENÇÃO", "Nenhum alarme ligado na conta da AWS: vale para todas as aplicações.", "atencao"))
    if not linhas:
        corpo: Any = html.P("Nada pedindo atenção nesta aplicação agora.", className="texto-vazio")
    else:
        corpo = [
            html.Div(
                [
                    html.Span(className=f"app-alerta-barra fundo-{tom}"),
                    html.Div([html.Span(nivel, className=f"app-alerta-nivel tom-{tom}"), html.Strong(codigo(texto))]),
                ],
                className="app-alerta",
            )
            for nivel, texto, tom in linhas
        ]
    return quadro("Alertas", corpo, [*c.leituras, alarmes], dados.agora, lateral="os avisos desta aplicação", classe="porapp-quadro")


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
                    f"{r.chamadas} execuções, {r.erros} erros em 7 dias",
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
                    "mandou métrica na última hora" if r.no_ar else "nada na última hora",
                )
            )
    if not linhas:
        corpo: Any = html.P(
            "Nenhum recurso desta aplicação nas métricas de serviços, funções ou bancos. Se ela roda em servidor próprio (EC2), o acesso atual não deixa ver.",
            className="texto-vazio",
        )
    else:
        cabeca = html.Tr([html.Th(t) for t in ("Recurso", "Tipo", "Região", "Estado", "Uso")])
        corpo = html.Div(
            html.Table(
                [
                    html.Thead(cabeca),
                    html.Tbody(
                        [
                            html.Tr(
                                [
                                    html.Td(html.Code(nome)),
                                    html.Td(TIPO_EM_PALAVRAS[tipo]),
                                    html.Td(REGIAO_EM_PALAVRAS.get(reg, reg)),
                                    html.Td([html.Span(className=f"porapp-bolinha fundo-{tom}"), " ", estado], className=f"tom-{tom}"),
                                    html.Td(uso, className="tom-suave"),
                                ]
                            )
                            for nome, tipo, reg, estado, tom, uso in linhas
                        ]
                    ),
                ],
                className="tabela app-recursos",
            ),
            className="tabela-rolavel",
        )
    return quadro(
        "Recursos na AWS",
        corpo,
        [dados.aplicacoes, *dados.saude.values()],
        dados.agora,
        lateral="achados pelo nome, nas métricas da conta",
        classe="porapp-quadro",
    )


def _custo(dados: Leituras, chave: str, gasto: Leitura[GastoDeIA] | None) -> html.Section:
    mes = MESES[dados.agora.month - 1]
    pendencia = Pendencia(
        "Ler a fatura da conta",
        "Servidores, bancos, rede e monitoramento só a fatura da AWS separa por aplicação. A leitura dela (Cost Explorer) ficou de fora por enquanto.",
        "Nicole e Ícaro decidem",
    )
    if chave != "maria" or gasto is None:
        return reservado(f"Custo em {mes}", [pendencia], "fatura da AWS, ainda sem leitura")
    if gasto.estado is not Estado.OK or gasto.valor is None:
        valor: Any = html.P("Não deu para ler o gasto da IA agora.", className="texto-aviso")
    else:
        valor = html.Span(dinheiro(total_da_maria(gasto.valor)), className="app-custo-valor")
    corpo = [
        valor,
        html.P(
            "Só os modelos de conversa e de busca da Maria, na produção e no release, cada um com o preço da sua região. Os testes da equipe com outros "
            "modelos ficam na tela Custos. Servidores, bancos e rede esperam a leitura da fatura.",
            className="porapp-nota",
        ),
    ]
    return quadro(
        f"Custo da IA em {mes}",
        html.Div(corpo, className="app-custo"),
        [gasto],
        dados.agora,
        lateral=html.Span("até agora", className="porapp-total"),
        classe="porapp-quadro",
    )


def _onde_ver(chave: str) -> html.Section:
    return html.Section(
        [
            html.Span(f"ONDE VER MAIS SOBRE {SIGLAS[chave]}", className="porapp-rotulo"),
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
        html.Div([_checagens(dados, c), _alertas(dados, c, alarmes)], className="porapp-par result-par-igual"),
        _recursos(dados, chave),
        html.Div([_custo(dados, chave, gasto), _onde_ver(chave)], className="porapp-par result-par-igual"),
        html.P(
            "Leitura pelas métricas da conta (serviços, funções e bancos) em Virgínia e São Paulo. Servidores próprios (EC2) ficam de fora: o acesso atual não permite ler.",
            className="nota-do-cadastro",
        ),
    ]


def _todas(dados: Leituras, alarmes: Leitura[list[Alarme]], gasto: Leitura[GastoDeIA] | None) -> list[Leitura[Any]]:
    return [*dados.todas(), alarmes, *([gasto] if gasto else [])]


def layout(app: str | None = None, **_: str) -> html.Div:
    chave = _chave(app)
    dados = ler(None, None, None)
    alarmes, gasto = _ler_extra(chave, dados.agora)
    estado = next(c.estado for c in aplicacoes.cartoes(dados) if c.chave == chave)
    filtro = filtro_de_periodo(ID_DO_PERIODO, dados.agora, periodo.Escolha.TRINTA_DIAS)
    return html.Div(
        [
            html.P(f"GESTÃO · VISÃO GERAL · {SIGLAS[chave]}", className="tela-sobretitulo"),
            cabecalho(
                NOMES[chave],
                [
                    "A situação de uma aplicação: o que está funcionando, os alertas, o que ela usa na AWS e quanto custa. ",
                    html.Span([html.Span(className=f"geral-ponto geral-{estado}"), ESTADOS[estado]], className=f"geral-estado geral-{estado}"),
                ],
                # O período só muda os números da Maria; nas outras, os números são dos últimos 7 dias.
                filtro=filtro if chave == "maria" else html.Div(filtro, hidden=True),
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
