"""Tela Visão geral: todas as aplicações da DGD na Gestão (canvas, GestaoGeral).

O que está funcionando, o que pede atenção e quanto a conta gasta, uma aplicação por
cartão. A Maria tem os números de negócio (conversas, quanto ela conclui sozinha, quanto
vai para o atendimento humano), no período escolhido. As outras aparecem pelo que as
métricas da conta mostram nos últimos 7 dias (dados.aplicacoes_da_dgd): chamadas e erros
das funções e se o banco está no ar. O gasto da conta espera a leitura de custo.

O estado de cada cartão sai de regra sobre o dado, e não de texto fixo:
- Maria: atenção se a credencial do Verde vence em até 14 dias, se menos de 90% das
  consultas ao Verde de hoje foram aceitas ou se a API não tem container saudável;
- Email NUDECON e CoiLab: atenção com qualquer erro nos 7 dias;
- Painéis: só em parte, porque só o banco aparece;
- Autoriza Maria: sem leitura, porque nada dela aparece nas métricas.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import date, datetime, time, timedelta
from functools import partial
from typing import Any, NamedTuple

import dash
import plotly.graph_objects as go
from dash import Input, Output, callback, dcc, html

from painel import periodo
from painel.componentes import filtro_de_dia, graficos
from painel.componentes.blocos import Pendencia, Valor, aria, icone, indicador, lista_de_fontes, nota_de_fonte, reservado, texto_de_falha
from painel.componentes.cabecalho import cabecalho, filtro_de_periodo
from painel.componentes.formato import data_curta, numero
from painel.dados import obter_fonte
from painel.dados.fontes import DIAS_DAS_APLICACOES, DIAS_DO_REGISTRO
from painel.dados.modelo import (
    FUSO,
    Ambiente,
    ContagemPorDia,
    Credencial,
    Destino,
    EncaminhamentoNoDia,
    Estado,
    Leitura,
    RecursoDaAplicacao,
    ResumoDoDia,
    SaudeServico,
)
from painel.dados.telas import ler_ja

dash.register_page(__name__, path="/visao-geral", name="Visão geral", order=0, title="Visão geral · Visor")

ID_DO_PERIODO = "geral-periodo"
TELA = "geral"
FILTRADO = "Os números da Maria passam a ser só daquele dia."
DE_AGORA = "As outras aplicações seguem com os últimos 7 dias, e a API, o banco e o Verde, com agora."
filtro_de_dia.registrar(TELA, FILTRADO, DE_AGORA)
# Nome de recurso da AWS ("maria-email-nudecon"): vai em código, e não como texto lido.
NOME_TECNICO = re.compile(r"([a-z0-9]+(?:[-_][a-z0-9]+)+)")

# A aba de cada aplicação na tela Por aplicação; tela que ainda não existe deixa o botão "em breve".
TELA_DA_APLICACAO = {
    "maria": "/por-aplicacao",
    "email": "/por-aplicacao?app=email",
    "autoriza": "/por-aplicacao?app=autoriza",
    "paineis": "/por-aplicacao?app=paineis",
    "coilab": "/por-aplicacao?app=coilab",
}
NOMES = {"maria": "Maria", "email": "Email NUDECON", "autoriza": "Autoriza Maria", "paineis": "Painéis Analíticos", "coilab": "CoiLab Web"}
TIPOS = {
    "maria": "IA generativa · conversa com fluxos · integrações",
    "email": "envio de mensagens · integrações",
    "autoriza": "usuários e login · integrações",
    "paineis": "dados e painéis · usuários e login",
    "coilab": "usuários e login",
}
ICONES = {"maria": "conversa", "email": "carta", "autoriza": "escudo", "paineis": "resultado", "coilab": "certo"}
ESTADOS = {"ok": "funcionando", "atencao": "atenção", "parcial": "só em parte", "sem": "sem leitura"}
# A varredura de 27/11 (só leitura): funções da conta sem nenhuma execução em 7 dias, que não
# são de nenhuma das cinco aplicações. Função parada não manda métrica, então o Visor não as
# acha sozinho; a lista fica com a data até a permissão de listar funções.
PARADOS = (
    ("api-consulta-processo", "função · 0 execuções"),
    ("tesseract-ocr-pipeline-dev", "2 funções de teste · 0 execuções"),
    ("action_group_quick_start", "5 funções de exemplo do Bedrock · 0 execuções"),
)


class Leituras(NamedTuple):
    agora: datetime
    periodo: periodo.Periodo
    por_dia: Leitura[list[ContagemPorDia]]
    destinos: Leitura[list[EncaminhamentoNoDia]]
    aplicacoes: Leitura[list[RecursoDaAplicacao]]
    saude: dict[Ambiente, Leitura[SaudeServico]]
    credencial: Leitura[Credencial]
    hoje: Leitura[ResumoDoDia]
    dia: date | None = None  # o dia escolhido no gráfico da Maria

    def todas(self) -> list[Leitura[Any]]:
        return [self.por_dia, self.destinos, self.aplicacoes, *self.saude.values(), self.credencial, self.hoje]


def ler(escolha: str | None, data: str | None, mes: str | None, dia: date | None = None) -> Leituras:
    agora = datetime.now(FUSO)
    fonte = obter_fonte()
    por_dia = ler_ja(lambda: fonte.atendimentos_por_dia(Ambiente.PRODUCAO))
    destinos = ler_ja(lambda: fonte.encaminhamentos_por_dia(Ambiente.PRODUCAO))
    aplicacoes = ler_ja(fonte.aplicacoes_da_dgd)
    saude = {a: ler_ja(partial(fonte.saude_servico, a)) for a in Ambiente}
    credencial = ler_ja(lambda: fonte.credencial(Ambiente.PRODUCAO))
    hoje = ler_ja(lambda: fonte.resumo_do_dia(Ambiente.PRODUCAO))
    return Leituras(
        agora,
        periodo.montar(escolha or periodo.Escolha.TRINTA_DIAS, data, agora, mes),
        por_dia.result(),
        destinos.result(),
        aplicacoes.result(),
        {a: f.result() for a, f in saude.items()},
        credencial.result(),
        hoje.result(),
        dia,
    )


# ── As regras de cada aplicação ──────────────────────────────────────────────


class Cartao(NamedTuple):
    chave: str
    estado: str  # "ok", "atencao", "parcial" ou "sem"
    numeros: list[tuple[str, str, str]]  # (valor, rótulo, tom)
    checagens: list[tuple[str, str, str]]  # (situação "ok", "atencao", "erro" ou "sem", nome, detalhe)
    frase: str
    leituras: list[Leitura[Any]]
    extra: Any = None  # o gráfico da Maria


def _recursos(dados: Leituras, aplicacao: str) -> list[RecursoDaAplicacao] | None:
    if dados.aplicacoes.estado is not Estado.OK or dados.aplicacoes.valor is None:
        return None
    return [r for r in dados.aplicacoes.valor if r.aplicacao == aplicacao]


def _dias(dados: Leituras) -> set[date]:
    """Os dias dos números da Maria: o escolhido no gráfico, ou os do período."""
    return {dados.dia} if dados.dia else set(dados.periodo.dias)


def _rotulo(dados: Leituras) -> str:
    return f"em {data_curta(datetime.combine(dados.dia, time(12), tzinfo=FUSO))}" if dados.dia else periodo.descrever(dados.periodo)


def _figura(dias: list[ContagemPorDia], tema: str | None, escolhido: date | None) -> go.Figure:
    c = graficos.cores(tema)
    meio_dia = [datetime.combine(d.dia, time(12), tzinfo=FUSO) for d in dias]
    figura = go.Figure()
    figura.add_bar(x=meio_dia, y=[d.comecaram for d in dias], marker_color=c["bom"], hovertemplate="%{x|%d/%m}: %{y} conversas<extra></extra>")
    figura.update_layout(
        **graficos.layout_base(tema),
        barcornerradius=2,
        height=110,
        xaxis={"showgrid": False, "fixedrange": True, "tickformat": "%d/%m"},
        yaxis={"visible": False, "fixedrange": True},
    )
    return filtro_de_dia.destacar(figura, escolhido, tema)


def _grafico_da_maria(dados: Leituras, tema: str | None) -> Any:
    """As conversas por dia do período; o clique num dia faz os números da Maria serem dele."""
    if dados.por_dia.estado is Estado.INDISPONIVEL:
        return texto_de_falha(dados.por_dia)
    periodo_dias = set(dados.periodo.dias)
    dias = [d for d in dados.por_dia.valor or [] if d.dia in periodo_dias]
    if not any(d.comecaram for d in dias):
        return html.P("Nenhuma conversa no período.", className="texto-vazio")
    return html.Div(
        [
            filtro_de_dia.grafico(TELA, "dias", _figura(dias, tema, dados.dia)),
            html.P("conversas por dia, produção · clique num dia para ver os números dele", className="todas-grafico-legenda"),
        ]
    )


def _cartao_da_maria(dados: Leituras, tema: str | None = None) -> Cartao:
    dias, rotulo = _dias(dados), _rotulo(dados)
    leituras: list[Leitura[Any]] = [dados.por_dia, dados.destinos, *dados.saude.values(), dados.credencial, dados.hoje, dados.aplicacoes]
    numeros: list[tuple[str, str, str]] = []
    if dados.por_dia.estado is Estado.OK and dados.por_dia.valor is not None:
        conversas = sum(d.comecaram for d in dados.por_dia.valor if d.dia in dias)
        numeros.append((numero(conversas), f"conversas, {rotulo}", "bom"))
    else:
        numeros.append(("sem leitura", "conversas", "neutro"))
    if dados.destinos.estado is Estado.OK and dados.destinos.valor is not None:
        por_destino = {d: sum(e.atendimentos for e in dados.destinos.valor if e.dia in dias and e.destino is d) for d in Destino}
        total = sum(por_destino.values())

        def parte(d: Destino) -> str:
            return f"{round(100 * por_destino[d] / total)}%" if total else "nenhuma"

        numeros += [(parte(Destino.IA), "concluídas na Maria", "bom"), (parte(Destino.HUMANO), "atendimento humano", "rosa")]
    else:
        numeros += [("sem leitura", "concluídas na Maria", "neutro"), ("sem leitura", "atendimento humano", "neutro")]

    checagens: list[tuple[str, str, str]] = []
    problemas: list[str] = []
    saudes = {a: s.valor for a, s in dados.saude.items() if s.estado is Estado.OK and s.valor is not None}
    if saudes:
        partes = [f"{'produção' if a is Ambiente.PRODUCAO else 'release'} {s.hosts_saudaveis} de {s.hosts_desejados}" for a, s in saudes.items()]
        caida = any(s.hosts_saudaveis < 1 for s in saudes.values())
        checagens.append(("erro" if caida else "ok", "API no ar em São Paulo:", "; ".join(partes)))
        if caida:
            problemas.append("a API está sem container saudável")
    else:
        checagens.append(("sem", "API no ar:", "não deu para ler o balanceador"))
    banco = next(iter(_recursos(dados, "maria") or []), None)
    if banco is not None:
        checagens.append(("ok" if banco.no_ar else "erro", "Banco das conversas:", f"{banco.nome}, {'no ar' if banco.no_ar else 'sem métrica na última hora'}"))
    verde: list[str] = []
    if dados.hoje.estado is Estado.OK and dados.hoje.valor is not None and dados.hoje.valor.consultas_verde:
        aceitas = round(100 * dados.hoje.valor.aceitas_verde / dados.hoje.valor.consultas_verde)
        verde.append(f"{aceitas}% das consultas aceitas hoje")
        if aceitas < 90:
            problemas.append(f"só {aceitas}% das consultas ao Verde foram aceitas hoje")
    if dados.credencial.estado is Estado.OK and dados.credencial.valor is not None:
        vence = dados.credencial.valor.valida_ate
        verde.append(f"a credencial vale até {data_curta(vence)}")
        if vence - dados.agora <= timedelta(days=14):
            problemas.append(f"a credencial do Verde vence em {data_curta(vence)}")
    checagens.append(("atencao" if problemas else "ok", "Verde:", "; ".join(verde) or "sem leitura"))
    frase = "No ar em São Paulo. Atenção: " + "; ".join(problemas) + "." if problemas else "No ar em São Paulo, sem nada pedindo atenção agora."
    return Cartao("maria", "atencao" if problemas else "ok", numeros, checagens, frase, leituras, _grafico_da_maria(dados, tema))


def _funcao(recursos: list[RecursoDaAplicacao], nome: str) -> RecursoDaAplicacao | None:
    return next((r for r in recursos if r.nome == nome), None)


def _cartao_do_email(dados: Leituras) -> Cartao:
    recursos = _recursos(dados, "email")
    funcao = _funcao(recursos or [], "maria-email-nudecon")
    if funcao is None:
        return Cartao(
            "email",
            "sem",
            [("sem leitura", "envios em 7 dias", "neutro")],
            [("sem", "Função:", "não deu para ler as métricas")],
            "Sem leitura agora.",
            [dados.aplicacoes],
        )
    estado = "atencao" if funcao.erros else "ok"
    return Cartao(
        "email",
        estado,
        [
            (numero(funcao.chamadas), f"envios em {DIAS_DAS_APLICACOES} dias", "bom"),
            (numero(funcao.erros), f"erros em {DIAS_DAS_APLICACOES} dias", "ruim" if funcao.erros else "bom"),
            ("sem leitura", "entregues", "neutro"),
        ],
        [
            ("atencao" if funcao.erros else "ok", f"Função {funcao.nome}:", f"{numero(funcao.chamadas)} execuções, {numero(funcao.erros)} com erro"),
            ("sem", "Entrega e devolução:", "a ler quando conectar o SES"),
        ],
        f"{numero(funcao.chamadas)} envios ao NUDECON em {DIAS_DAS_APLICACOES} dias, "
        + (f"{numero(funcao.erros)} com erro." if funcao.erros else "nenhum erro."),
        [dados.aplicacoes],
    )


def _cartao_do_coilab(dados: Leituras) -> Cartao:
    recursos = _recursos(dados, "coilab")
    if recursos is None:
        return Cartao(
            "coilab", "sem", [("sem leitura", "chamadas à API", "neutro")], [("sem", "Métricas:", "não deu para ler")], "Sem leitura agora.", [dados.aplicacoes]
        )
    api, login = _funcao(recursos, "coilab-api-prod-api"), _funcao(recursos, "coilab-pre-authentication")
    banco = next((r for r in recursos if r.tipo == "banco"), None)
    checagens: list[tuple[str, str, str]] = []
    numeros: list[tuple[str, str, str]] = []
    if api:
        numeros += [
            (numero(api.chamadas), f"chamadas à API em {DIAS_DAS_APLICACOES} dias", "bom"),
            (numero(api.erros), "erros da API", "ruim" if api.erros else "bom"),
        ]
        checagens.append(("atencao" if api.erros else "ok", f"API {api.nome}:", f"{numero(api.chamadas)} chamadas, {numero(api.erros)} com erro"))
    if login:
        numeros.append((f"{numero(login.erros)} de {numero(login.chamadas)}", "logins com erro", "ruim" if login.erros else "bom"))
        checagens.append(
            (
                "erro" if login.erros else "ok",
                f"Login ({login.nome}):",
                f"{numero(login.erros)} erros em {numero(login.chamadas)} tentativas; é o login que o Visor também usa",
            )
        )
    if banco:
        checagens.append(("ok" if banco.no_ar else "erro", f"Banco {banco.nome}:", "no ar" if banco.no_ar else "sem métrica na última hora"))
    com_erro = any(r.erros for r in recursos) or (banco is not None and not banco.no_ar)
    partes = []
    if api:
        partes.append("API sem erro" if not api.erros else f"a API teve {numero(api.erros)} erros")
    if login and login.erros:
        partes.append(f"o login falhou {numero(login.erros)} vezes em {numero(login.chamadas)}")
    frase = ("; ".join(partes) + ".")[:1].upper() + ("; ".join(partes) + ".")[1:] if partes else "Sem uso nos últimos 7 dias."
    return Cartao("coilab", "atencao" if com_erro else "ok", numeros, checagens, frase, [dados.aplicacoes])


def _cartao_dos_paineis(dados: Leituras) -> Cartao:
    banco = next(iter(_recursos(dados, "paineis") or []), None)
    checagens: list[tuple[str, str, str]] = [("sem", "Site dos painéis:", "se roda num servidor EC2, o acesso atual não deixa ver")]
    if banco:
        checagens.insert(0, ("ok" if banco.no_ar else "erro", f"Banco {banco.nome}:", "no ar" if banco.no_ar else "sem métrica na última hora"))
    frase = (
        ("Só o banco aparece, e está no ar." if banco.no_ar else "Só o banco aparece, e está sem métrica na última hora.") if banco else "Sem leitura agora."
    )
    numeros = [("sem leitura", "painéis atualizados", "neutro"), ("sem leitura", "atraso da carga", "neutro"), ("sem leitura", "acessos", "neutro")]
    return Cartao("paineis", "parcial" if banco and banco.no_ar else "sem", numeros, checagens, frase, [dados.aplicacoes])


def _cartao_da_autoriza(dados: Leituras) -> Cartao:
    return Cartao(
        "autoriza",
        "sem",
        [("sem leitura", "logins concluídos", "neutro"), ("sem leitura", "falhas no login", "neutro"), ("sem leitura", "tempo do GOV.BR", "neutro")],
        [
            ("sem", "Recursos:", "nada com este nome nas métricas de funções, serviços ou bancos"),
            ("sem", "Servidor:", "se roda num servidor EC2, o acesso atual não deixa ver"),
        ],
        "Nenhum recurso visível com o acesso atual.",
        [dados.aplicacoes],
    )


def cartoes(dados: Leituras, tema: str | None = None) -> list[Cartao]:
    return [_cartao_da_maria(dados, tema), _cartao_do_email(dados), _cartao_da_autoriza(dados), _cartao_dos_paineis(dados), _cartao_do_coilab(dados)]


# ── A tela ───────────────────────────────────────────────────────────────────


def _existe(caminho: str) -> bool:
    return any(p["relative_path"] == caminho.split("?")[0] for p in dash.page_registry.values())


def _ir(chave: str, conteudo: list[Any], classe: str, dica: str = "") -> Any:
    caminho = TELA_DA_APLICACAO[chave]
    if _existe(caminho):
        return dcc.Link(conteudo, href=caminho, className=classe, title=dica or None)
    return html.Span([*conteudo, html.Small("em breve")], className=f"{classe} desativado", title="Tela em breve")


def _botoes(lista: Sequence[Cartao]) -> html.Nav:
    return html.Nav(
        [
            html.Span([icone("grade"), "Todas"], className="geral-botao atual", **aria(current="page")),
            *(
                _ir(c.chave, [icone(ICONES[c.chave]), NOMES[c.chave], html.Span(className=f"geral-ponto geral-{c.estado}")], "geral-botao", ESTADOS[c.estado])
                for c in lista
            ),
        ],
        className="geral-botoes",
        **aria(label="Aplicações"),
    )


def _resumo(dados: Leituras, lista: Sequence[Cartao]) -> html.Div:
    leituras = [leitura for c in lista for leitura in c.leituras]

    def conta(*estados: str) -> int:
        return sum(1 for c in lista if c.estado in estados)

    def nomes(*estados: str) -> str:
        return ", ".join(NOMES[c.chave] for c in lista if c.estado in estados) or "nenhuma"

    custo = reservado(
        "Gasto da conta",
        [Pendencia("Ler o custo da conta", "O gasto de todas as aplicações juntas vem do Cost Explorer, que espera a leitura ser aprovada.", "Ícaro decide")],
        "Cost Explorer, ainda sem leitura",
    )
    return html.Div(
        [
            indicador(
                "Aplicações no Visor",
                "grade",
                leituras,
                lambda: Valor(numero(len(lista)), legenda="1 com dados de negócio (Maria)"),
                "Nenhuma leitura.",
                dados.agora,
            ),
            indicador("Funcionando", "certo", leituras, lambda: Valor(numero(conta("ok")), "bom", legenda=nomes("ok")), "Nenhuma leitura.", dados.agora),
            indicador(
                "Pedem atenção",
                "alerta",
                leituras,
                lambda: Valor(numero(conta("atencao")), "atencao" if conta("atencao") else "bom", legenda=nomes("atencao")),
                "Nenhuma leitura.",
                dados.agora,
            ),
            indicador(
                "Sem leitura completa",
                "busca",
                leituras,
                lambda: Valor(numero(conta("parcial", "sem")), legenda=nomes("parcial", "sem")),
                "Nenhuma leitura.",
                dados.agora,
            ),
            custo,
        ],
        className="grade-indicadores geral-resumo",
    )


def _codigo(texto: str) -> list[Any]:
    """O texto com cada nome de recurso da AWS em código."""
    return [html.Code(parte) if i % 2 else parte for i, parte in enumerate(NOME_TECNICO.split(texto)) if parte]


def _cartao(dados: Leituras, c: Cartao) -> html.Article:
    return html.Article(
        [
            html.Div(
                [
                    html.Span(icone(ICONES[c.chave]), className="geral-icone"),
                    html.Div([html.Strong(NOMES[c.chave]), html.Span(TIPOS[c.chave], className="geral-tipos")]),
                    html.Span([html.Span(className=f"geral-ponto geral-{c.estado}"), ESTADOS[c.estado]], className=f"geral-estado geral-{c.estado}"),
                ],
                className="geral-cartao-topo",
            ),
            html.Div(
                [
                    html.Div(
                        [
                            html.Span(valor, className=f"geral-numero tom-{tom}" + (" geral-numero-sem" if valor == "sem leitura" else "")),
                            html.Span(rotulo, className="geral-numero-rotulo"),
                        ]
                    )
                    for valor, rotulo, tom in c.numeros
                ],
                className="geral-numeros" + (" geral-numeros-maria" if c.chave == "maria" else ""),
            ),
            c.extra,
            html.Ul(
                [
                    html.Li([html.Span(className=f"geral-check geral-check-{s}"), html.Strong(_codigo(nome)), " ", *_codigo(detalhe)])
                    for s, nome, detalhe in c.checagens
                ],
                className="geral-checagens",
            ),
            html.P(_codigo(c.frase), className="geral-frase"),
            _ir(c.chave, [f"Abrir {NOMES[c.chave]}", icone("encaminhar")], "geral-abrir"),
            nota_de_fonte(c.leituras, dados.agora),
        ],
        className=f"geral-cartao geral-borda-{c.estado}",
        **aria(label=NOMES[c.chave]),
    )


def corpo(dados: Leituras, tema: str | None = None) -> list[Any]:
    lista = cartoes(dados, tema)
    aviso: list[Any] = []
    if (dados.agora.date() - dados.periodo.primeiro_dia).days >= DIAS_DO_REGISTRO:
        aviso = [html.P(f"Os números da Maria cobrem só os últimos {DIAS_DO_REGISTRO} dias: é o que o registro guarda.", className="texto-aviso")]
    return [
        _botoes(lista),
        _resumo(dados, lista),
        *aviso,
        html.Section(
            [
                html.Header(
                    [
                        html.H2("Aplicações"),
                        html.P(f"cada cartão abre a tela da aplicação · as outras, nos últimos {DIAS_DAS_APLICACOES} dias", className="quadro-lateral"),
                    ],
                    className="quadro-topo",
                ),
                html.Div([_cartao(dados, c) for c in lista], className="geral-cartoes"),
            ],
            className="todas-outras",
        ),
        html.Section(
            [
                html.Header(
                    [html.H2("Na conta, sem uso"), html.P("não são de nenhuma das cinco aplicações · candidatos a revisão", className="quadro-lateral")],
                    className="quadro-topo",
                ),
                html.Div([html.Span([html.Code(nome), html.Span(detalhe)], className="geral-parado") for nome, detalhe in PARADOS], className="geral-parados"),
                html.P(
                    "Varredura só de leitura em 27/11. Função parada não manda métrica, por isso esta lista não se atualiza sozinha.",
                    className="nota-do-cadastro",
                ),
            ],
            className="todas-outras",
        ),
        lista_de_fontes(dados.todas(), dados.agora),
    ]


def layout(dia: str | None = None, **_: str) -> html.Div:
    agora = datetime.now(FUSO)
    escolhido = filtro_de_dia.dia_de(filtro_de_dia.ler(dia, agora))
    dados = ler(None, None, None, escolhido)
    return html.Div(
        [
            html.P("GESTÃO · TODAS AS APLICAÇÕES", className="tela-sobretitulo"),
            cabecalho(
                "Visão geral",
                "Todas as aplicações da DGD num só lugar: o que está funcionando, o que pede atenção e quanto a conta gasta. Abra cada aplicação para ver o detalhe.",
                filtro=filtro_de_periodo(ID_DO_PERIODO, dados.agora, periodo.Escolha.TRINTA_DIAS),
            ),
            filtro_de_dia.armazem(TELA, escolhido),
            filtro_de_dia.faixa(TELA, escolhido),
            html.Div(corpo(dados), id="geral-corpo", className="tela-corpo"),
        ],
        className="tela tela-larga",
    )


@callback(
    Output(f"{ID_DO_PERIODO}-texto", "children"),
    Output(f"{ID_DO_PERIODO}-caixa-da-data", "hidden"),
    Output(f"{ID_DO_PERIODO}-caixa-do-mes", "hidden"),
    Output("geral-corpo", "children"),
    Input("relogio", "n_intervals"),
    Input(ID_DO_PERIODO, "value"),
    Input(f"{ID_DO_PERIODO}-data", "value"),
    Input(f"{ID_DO_PERIODO}-mes", "value"),
    Input("tema", "data"),
    filtro_de_dia.entrada(TELA),
)
def atualizar(_: int | None, escolha: str | None, data: str | None, mes: str | None, tema: str | None, guardado: Any) -> tuple[Any, ...]:
    dados = ler(escolha, data, mes, filtro_de_dia.dia_de(filtro_de_dia.filtro(guardado).quando))
    return periodo.descrever(dados.periodo), escolha != "data", escolha != "mes", corpo(dados, tema)
