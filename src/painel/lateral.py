"""A coluna da direita de cada tela: mais sinais, no espaço que sobrava.

Em tela larga (1600 px ou mais), a coluna fica ao lado da tela, presa no topo ao
rolar. Em tela menor, ela desce para depois do conteúdo. Cada bloco segue as
mesmas regras dos outros: fonte e hora ao lado, vazio com texto próprio, falha
dizendo o motivo, ambiente como filtro.

Os blocos saem do que a proposta de 26/10 aprovou para cada tela, menos o mapa
de dia da semana contra hora e "o banco aguenta" (cortados pela Nicole).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping
from datetime import date, datetime, timedelta
from functools import partial
from typing import Any

import plotly.graph_objects as go
from dash import dcc, html

from painel import gasto
from painel.componentes import filtro_de_dia, graficos
from painel.componentes.blocos import aria, quadro, texto_de_falha
from painel.componentes.filtro_de_dia import Filtro
from painel.componentes.formato import MESES, data_curta, dinheiro, numero
from painel.dados import obter_fonte
from painel.dados.modelo import (
    FUSO,
    NOME_DO_PROBLEMA,
    Ambiente,
    Destino,
    DiaDoModelo,
    EncaminhamentoNoDia,
    Estado,
    Leitura,
    ProblemaNoDia,
    TipoDeProblema,
    nome_do_desfecho,
    tipo_do_motivo,
)
from painel.dados.telas import LeiturasDaAplicacao, ler_ja
from painel.precos import total

# O gráfico de texto escrito por chamada, na tela financeira: o clique escolhe a data do período.
ID_DOS_ESCRITOS = "aplicacao-grafico-escritos"


# ── Peças ─────────────────────────────────────────────────────────────────


def _mini(
    figura: go.Figure,
    tema: str | None,
    altura: int = 170,
    clicavel: tuple[str, str] | None = None,
    por: str = "dia",
    series: tuple[str, ...] = (),
    id_: str | None = None,
) -> dcc.Graph:
    """Um gráfico compacto. Com `clicavel` (a tela e o nome do gráfico nela), o clique
    filtra a tela; `por` e `series` dizem o que ele escolhe (componentes/filtro_de_dia.py).
    Com `id_`, um gráfico clicável que a própria tela trata (a financeira)."""
    figura.update_layout(**graficos.layout_base(tema), height=altura, bargap=0.25, separators=",.")
    figura.update_xaxes(showgrid=False, fixedrange=True)
    figura.update_yaxes(showgrid=True, gridcolor=graficos.cores(tema)["grade"], fixedrange=True, rangemode="tozero")
    if clicavel is not None:
        return filtro_de_dia.grafico(*clicavel, figura, "grafico grafico-compacto", por=por, series=series)
    if id_ is not None:
        return graficos.caixa(id=id_, figure=figura, config={"displayModeBar": False}, className="grafico grafico-compacto grafico-clicavel")
    return graficos.caixa(figure=figura, config={"displayModeBar": False}, className="grafico grafico-compacto")


def bloco(
    titulo: str, leitura: Leitura[Any], montar: Callable[[Any], Any], vazio: str, agora: datetime, lateral: Any = None, extras: list[Leitura[Any]] | None = None
) -> html.Section:
    """Um quadro compacto: o conteúdo, ou o texto do vazio, ou o motivo da falha."""
    leituras = [leitura, *(extras or [])]
    falha = next((item for item in leituras if item.estado is Estado.INDISPONIVEL), None)
    if falha is not None:
        corpo: Any = texto_de_falha(falha)
    elif leitura.valor is None or leitura.valor == []:
        corpo = html.P(vazio, className="texto-vazio")
    else:
        corpo = montar(leitura.valor)
    return quadro(titulo, corpo, leituras, agora, lateral=lateral, classe="compacto")


def _legenda(itens: list[tuple[str, str]]) -> html.Div:
    return html.Div([html.Span([html.Span(className=f"legenda-cor tom-{tom}"), texto]) for tom, texto in itens], className="legenda")


def _titulo_da_lateral() -> html.P:
    return html.P("Mais sinais", className="lateral-titulo")


# ── Atendimentos por hora ─────────────────────────────────────────────────


# ── Requisições e recursos ────────────────────────────────────────────────


# ── Como terminaram ───────────────────────────────────────────────────────


# ── Cada tela ─────────────────────────────────────────────────────────────
# Cada função recebe o filtro da tela (componentes/filtro_de_dia.py): as consultas
# leem `escolha.quando` (o dia ou a hora), e os gráficos destacam o que foi clicado.


def _quando(quando: date | None, agora: datetime) -> str:
    """ "hoje", ou o que foi escolhido num gráfico da tela: "em 22/10", "em 22/10, das 14h às 15h"."""
    return "hoje" if quando is None or quando == agora.date() else f"em {filtro_de_dia.rotulo(quando)}"


def _contas_do_dia(encerrados: list[EncaminhamentoNoDia], dia: date) -> dict[str, int]:
    do_dia = [e for e in encerrados if e.dia == dia]
    humano = [e for e in do_dia if e.destino is Destino.HUMANO]
    return {
        "terminaram": sum(e.atendimentos for e in do_dia),
        "maria": sum(e.atendimentos for e in do_dia if e.destino is Destino.IA),
        "humano": sum(e.atendimentos for e in humano),
        "falha": sum(e.atendimentos for e in humano if tipo_do_motivo(e.motivo) is TipoDeProblema.FALHA),
    }


def _contra_a_semana(encerrados: list[EncaminhamentoNoDia], dia: date, hoje: date) -> Any:
    """O dia ao lado da média dos 7 dias antes. As partes (quanto a Maria resolveu) se
    comparam mesmo com o dia em curso; as contagens de hoje ainda vão crescer."""
    no_dia = _contas_do_dia(encerrados, dia)
    semana = [_contas_do_dia(encerrados, dia - timedelta(days=n)) for n in range(1, 8)]
    media = {campo: sum(s[campo] for s in semana) / 7 for campo in no_dia}

    def parte(contas: Mapping[str, float], campo: str) -> float:
        return contas[campo] / contas["terminaram"] * 100 if contas["terminaram"] else 0.0

    def diferenca(agora_: float, antes: float, unidade: str, melhor_se_menor: bool, contagem_do_dia: bool = False) -> html.Td:
        # A contagem de hoje ainda vai crescer: comparar com o dia inteiro seria alarme falso.
        if contagem_do_dia and dia == hoje:
            return html.Td("dia em curso", className="tom-suave")
        if abs(agora_ - antes) < 0.5:
            return html.Td("igual", className="tom-suave")
        mais = agora_ > antes
        tom = "ruim" if mais == melhor_se_menor else "bom"
        return html.Td(f"{round(abs(agora_ - antes))}{unidade} a {'mais' if mais else 'menos'}", className=f"tom-{tom}")

    linhas = [
        (
            "Terminaram",
            numero(no_dia["terminaram"]),
            numero(round(media["terminaram"])),
            diferenca(no_dia["terminaram"], media["terminaram"], "", False, contagem_do_dia=True),
        ),
        (
            "Resolvidos pela Maria",
            f"{round(parte(no_dia, 'maria'))}%",
            f"{round(parte(media, 'maria'))}%",
            diferenca(parte(no_dia, "maria"), parte(media, "maria"), " pontos", False),
        ),
        (
            "Foram para pessoa",
            f"{round(parte(no_dia, 'humano'))}%",
            f"{round(parte(media, 'humano'))}%",
            diferenca(parte(no_dia, "humano"), parte(media, "humano"), " pontos", True),
        ),
        (
            "Por falha técnica",
            numero(no_dia["falha"]),
            f"{media['falha']:.1f}".replace(".", ","),
            diferenca(no_dia["falha"], media["falha"], "", True, contagem_do_dia=True),
        ),
    ]
    tabela = html.Table(
        [
            html.Thead(html.Tr([html.Th(""), html.Th("No dia", className="numero"), html.Th("Média", className="numero"), html.Th("Diferença")])),
            html.Tbody(
                [html.Tr([html.Th(n, scope="row"), html.Td(a, className="numero mono"), html.Td(b, className="numero mono"), d]) for n, a, b, d in linhas]
            ),
        ],
        className="tabela tabela-compacta",
    )
    nota = "Hoje ainda está em curso: compare as partes; as contagens vão crescer." if dia == hoje else "A média é a dos 7 dias antes, dia a dia."
    return [tabela, html.P(nota, className="lateral-resumo")]


# O que aconteceu com a conversa em cada problema do caminho (dados/modelo.py, NOME_DO_PROBLEMA).
PARA_PESSOA = "A conversa foi para atendimento humano."
NAO_CHEGOU = "A resposta não chegou à pessoa."
DESTINO_DO_PROBLEMA = {
    "falha_infra_verde": PARA_PESSOA,
    "orquestrador_inconsistencia": PARA_PESSOA,
    "atendimento_expirado": "A conversa terminou sem resposta da pessoa.",
    "atendimento_sem_checkpoint": "A conversa perdeu o ponto em que estava.",
    "whatsapp_envio_falhou": NAO_CHEGOU,
    "whatsapp_envio_erro": NAO_CHEGOU,
    "whatsapp_status_entrega": NAO_CHEGOU,
    "whatsapp_bridge_erro": NAO_CHEGOU,
}


def _problemas_do_dia(problemas: list[ProblemaNoDia], encerrados: list[EncaminhamentoNoDia], dia: date) -> Any:
    por_problema = Counter[str]()
    for p in problemas:
        if p.dia == dia:
            por_problema[p.problema] += p.vezes
    linhas = [(n, NOME_DO_PROBLEMA.get(nome, nome), DESTINO_DO_PROBLEMA.get(nome, "A conversa seguiu.")) for nome, n in por_problema.items()]
    # As outras falhas de sistema que levaram a pessoa ao atendimento humano (o Verde já está acima).
    for motivo in ("falha_cadastro", "falha_encaminhamento", "sem_orgao_disponivel"):
        n = sum(e.atendimentos for e in encerrados if e.dia == dia and e.motivo == motivo and e.destino is Destino.HUMANO)
        if n:
            linhas.append((n, nome_do_desfecho(motivo), PARA_PESSOA))
    if not linhas:
        return html.P("Nenhum problema registrado no caminho das conversas neste dia.", className="texto-vazio miolo")
    itens = [
        html.Li(
            [
                html.Span(numero(n), className="mono problema-vezes"),
                html.Div([html.P(nome, className="atencao-titulo"), html.P(destino, className="atencao-descricao")]),
            ]
        )
        for n, nome, destino in sorted(linhas, key=lambda linha: -linha[0])
    ]
    return html.Ul(itens, className="problemas-do-dia")


def do_dia(tema: str | None, escolha: Filtro = Filtro()) -> list[Any]:
    """Só o que é do relatório: o dia contra a semana e o que aconteceu em cada problema.
    O dia hora a hora e como terminaram ficam na Agora."""
    del tema
    fonte, agora = obter_fonte(), datetime.now(FUSO)
    dia = escolha.dia or agora.date()
    encaminhamentos = ler_ja(partial(fonte.encaminhamentos_por_dia, Ambiente.PRODUCAO))
    problemas = ler_ja(partial(fonte.problemas_por_dia, Ambiente.PRODUCAO))
    encerrados, de_problemas = encaminhamentos.result(), problemas.result()
    no_dia = _quando(escolha.dia, agora)
    return [
        _titulo_da_lateral(),
        bloco(
            "O dia contra a semana anterior",
            encerrados,
            lambda v: _contra_a_semana(v, dia, agora.date()),
            f"Nenhum atendimento terminou {no_dia}.",
            agora,
            lateral="produção",
        ),
        bloco(
            "Os problemas do dia",
            de_problemas,
            lambda v: _problemas_do_dia(v, encerrados.valor or [], dia),
            "Nenhum problema registrado no caminho das conversas em 30 dias.",
            agora,
            lateral=f"produção, {no_dia}; e o que aconteceu com a conversa",
            extras=[encerrados],
        ),
    ]


def _projecao(dados: LeiturasDaAplicacao) -> Any:
    """Se o ritmo do mês continuar: o gasto até a âncora, dividido pelos dias que
    passaram, vezes os dias do mês. É conta sobre o medido, e diz isso."""
    ancora = dados.periodo.ultimo_dia
    t = gasto.trechos(ancora).mes
    leitura = dados.gasto(t.primeiro, t.ultimo)
    if leitura.estado is Estado.INDISPONIVEL:
        return texto_de_falha(leitura)
    if leitura.valor is None or not total(leitura.valor):
        return html.P("Nenhum gasto medido no mês até aqui.", className="texto-vazio")
    passados = (ancora - t.primeiro).days + 1
    dias_do_mes = gasto.ultimo_do_mes(ancora).day
    ate_agora = total(leitura.valor)
    if passados == dias_do_mes:
        return html.Div(
            html.P([html.Strong(dinheiro(ate_agora)), f" em {MESES[ancora.month - 1]}, mês inteiro."], className="lateral-resumo"),
            className="miolo",
        )
    projecao = ate_agora / passados * dias_do_mes
    return html.Div(
        [
            html.P([f"Se o ritmo de {MESES[ancora.month - 1]} continuar, o mês fecha em ", html.Strong(dinheiro(projecao)), "."], className="lateral-resumo"),
            html.P(
                f"Conta: {dinheiro(ate_agora)} em {passados} dias, até {data_curta(ancora)}, vezes {dias_do_mes} dias. Só a inteligência artificial; servidores e rede esperam a fatura.",
                className="quadro-explicacao",
            ),
        ],
        className="miolo",
    )


def da_aplicacao(dados: LeiturasDaAplicacao, tema: str | None) -> list[Any]:
    modelo = obter_fonte().saude_do_modelo()
    t = gasto.trechos(dados.periodo.ultimo_dia).mes
    leitura_do_mes = dados.gasto(t.primeiro, t.ultimo)
    return [
        _titulo_da_lateral(),
        quadro("Projeção do mês", _projecao(dados), [leitura_do_mes], dados.agora, lateral="conta sobre o medido", classe="compacto"),
        bloco(
            "Texto escrito por chamada",
            modelo,
            lambda dias: _escritos(dias, tema),
            "O modelo não foi chamado em 14 dias.",
            dados.agora,
            lateral="14 dias",
        ),
    ]


def _escritos(dias: list[DiaDoModelo], tema: str | None) -> Any:
    """O texto escrito custa 5 vezes o lido: se cada chamada passa a escrever mais, o gasto sobe."""
    c = graficos.cores(tema)
    figura = go.Figure()
    figura.add_bar(
        x=[d.dia for d in dias],
        y=[d.escritos_por_chamada for d in dias],
        marker_color=c["rosa"],
        hovertemplate="%{x|%d/%m}: %{y:.0f} tokens por chamada<extra></extra>",
    )
    figura.update_xaxes(tickformat="%d/%m")
    com_chamada = [d for d in dias if d.chamadas]
    media = sum(d.escritos_por_chamada for d in com_chamada) / len(com_chamada) if com_chamada else 0.0
    return [
        # A tela financeira tem o filtro de período dela: o clique num dia escolhe a data (pages/relatorio_aplicacao.py).
        _mini(figura, tema, id_=ID_DOS_ESCRITOS),
        html.P(
            f"Em média, {round(media)} tokens escritos por chamada. O texto escrito custa 5 vezes o lido: se este número sobe, o gasto sobe junto.",
            className="lateral-resumo",
        ),
    ]


def coluna(id_: str, filhos: list[Any]) -> html.Aside:
    return html.Aside(filhos, id=id_, className="tela-lateral", **aria(label="Mais sinais"))


def com_lateral(tela: Any, lateral: html.Aside) -> html.Div:
    return html.Div([tela, lateral], className="tela-e-lateral")
