"""Tela Custos da Gestão (canvas Custos.dc.html, 01/12): quanto a conta da AWS gasta, em quê e
para qual aplicação, mês a mês, e se o gasto cabe no orçamento.

O gasto vem do Cost Explorer (custos_da_conta: 13 meses por serviço e região, dia a dia, o RDS
por tipo de uso e a etiqueta Aplicacao; cada pedido custa US$ 0,01, por isso a leitura vale 6
horas) e o orçamento do AWS Budgets, com a previsão do mês (orcamento_da_conta). A IA modelo a
modelo vem das métricas do Bedrock (gasto_do_mes), com o preço de cada região (painel/precos.py).

O desenho mostrava o detalhe (ritmo, bancos e modelos) só de novembro, o mês que ele tinha; aqui
todo mês lido tem. O que o desenho dizia de cabeça e hoje não vale (a produção de São Paulo sem
tráfego) ficou de fora; o resto é contado na hora.

Cliques: a aba da aplicação; a categoria (os botões, os blocos, a lista e a rosca, o mesmo
clique tira); o mês nos 12 meses (de novo tira); e o mês do calendário do topo.
"""

from __future__ import annotations

import base64
from collections import defaultdict
from datetime import date, datetime
from functools import partial
from typing import Any, NamedTuple

import dash
from dash import ALL, Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import gasto
from painel.aplicacoes import EM_BREVE, ICONES, NOMES, ORDEM
from painel.componentes import regua
from painel.componentes.blocos import aria, icone, lista_de_fontes, quadro_do_canvas, texto_de_falha
from painel.componentes.cabecalho import filtro_de_mes, registrar_calendario
from painel.componentes.conversas import escrever_faixa, faixa_de_horas
from painel.componentes.formato import MESES
from painel.dados import fontes, obter_fonte
from painel.dados.modelo import (
    FUSO,
    Ambiente,
    ContagemPorDia,
    CustosDaConta,
    Estado,
    GastoDeIA,
    Leitura,
    OrcamentoDaConta,
    RecursoDaAplicacao,
    somar_gastos,
)
from painel.dados.telas import ler_ja
from painel.precos import PRECOS, SAO_PAULO, VIRGINIA, Preco, modelo_de_conversa, sem_preco
from painel.precos import total as custo_da_ia

dash.register_page(__name__, path="/custos", name="Custos", order=4, title="Custos · Visor")

CLIQUE = "custos-clique"
ID_DO_MES = "custos-mes"
# A régua de horas só do quadro de IA (11/12): o resto da conta custa o mesmo a qualquer hora.
ID_DAS_HORAS = "custos-horas"
regua.registrar(ID_DAS_HORAS)
NOMES_DA_REGUA = ("centavo de dólar de IA", "centavos de dólar de IA")
registrar_calendario(ID_DO_MES)

CURTOS = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
VERMELHO, VERDE, DOURADO = "#b3261e", "#114e2f", "#9b8748"


class Categoria(NamedTuple):
    nome: str
    cor: str
    exemplo: str


# As categorias do canvas, na ordem dele, e o serviço do Cost Explorer em cada uma.
CATEGORIAS = {
    "computacao": Categoria("Computação", "#114e2f", "ECS, máquinas EC2, discos e imagens"),
    "banco": Categoria("Banco", "#9b8748", "RDS e ElastiCache"),
    "rede": Categoria("Rede", "#2f6f8f", "NAT, IPs, balanceador e CloudFront"),
    "impostos": Categoria("Impostos", "#7c857f", "proporcionais ao gasto de cada uma"),
    "monitoramento": Categoria("Monitoramento", "#3d7a5a", "CloudWatch: logs e métricas"),
    "ia": Categoria("IA", "#7a4f8f", "Bedrock e outros serviços de IA"),
    "seguranca": Categoria("Segurança", "#8f4a3d", "Secrets Manager e GuardDuty"),
    "outros": Categoria("Outros", "#a3aba5", "SQS, S3, e-mail e Cost Explorer"),
}
SERVICOS = {
    "Amazon Elastic Compute Cloud - Compute": ("computacao", "EC2, máquinas"),
    "EC2 - Other": ("computacao", "EC2, outros (discos e IPs)"),
    "Amazon Elastic Container Service": ("computacao", "ECS (Fargate)"),
    "Amazon EC2 Container Registry (ECR)": ("computacao", "ECR, imagens"),
    "AWS Lambda": ("computacao", "Lambda"),
    "AWS Amplify": ("computacao", "Amplify"),
    "Amazon Relational Database Service": ("banco", "RDS (PostgreSQL)"),
    "Amazon ElastiCache": ("banco", "ElastiCache"),
    "Amazon Virtual Private Cloud": ("rede", "VPC (NAT e IPs)"),
    "Amazon Elastic Load Balancing": ("rede", "Balanceador"),
    "Amazon CloudFront": ("rede", "CloudFront"),
    "Amazon Route 53": ("rede", "Route 53"),
    "Amazon API Gateway": ("rede", "API Gateway"),
    "Tax": ("impostos", "Impostos"),
    "AmazonCloudWatch": ("monitoramento", "CloudWatch"),
    "AWS Secrets Manager": ("seguranca", "Secrets Manager"),
    "Amazon GuardDuty": ("seguranca", "GuardDuty"),
    "Amazon Simple Queue Service": ("outros", "SQS"),
    "Amazon Simple Storage Service": ("outros", "S3"),
    "Amazon Simple Email Service": ("outros", "SES (e-mail)"),
    "AWS Cost Explorer": ("outros", "Cost Explorer"),
    "Amazon Textract": ("ia", "Textract"),
    "Amazon Transcribe": ("ia", "Transcribe"),
    "Amazon Comprehend": ("ia", "Comprehend"),
    "Amazon Bedrock": ("ia", "Bedrock (Qwen, Ministral e outros)"),
}
REGIOES = {VIRGINIA: "Virgínia", SAO_PAULO: "São Paulo", "NoRegion": "Sem região (impostos)", "global": "Global (DNS e CDN)", "eu-west-1": "Irlanda"}


def servico(nome: str) -> tuple[str, str]:
    """A categoria e o nome curto de um serviço; o modelo do Bedrock vai para a IA com o nome dele."""
    if nome in SERVICOS:
        return SERVICOS[nome]
    if "Bedrock" in nome:
        return "ia", nome.replace(" (Amazon Bedrock Edition)", "")
    return "outros", nome


class Banco(NamedTuple):
    nome: str
    app: str
    regiao: str
    classe: str
    disco: str
    motor: str
    gb: int
    proxy: bool = False


# A ficha dos bancos da conta (describe_db_instances, conferida em 01/12): cada um tem uma classe
# de máquina só dele na sua região, e é ela que separa o custo da máquina no Cost Explorer. O proxy
# de cada região é o da Maria; disco e cópia se dividem entre os bancos da região.
BANCOS = (
    Banco("maria-chat-sp-pg", "maria", SAO_PAULO, "db.t3.small", "gp3", "PostgreSQL 16", 20, proxy=True),
    Banco("maria-chat-prod-pg", "maria", VIRGINIA, "db.t3.small", "gp3", "PostgreSQL 16", 20, proxy=True),
    Banco("db-dashboards", "paineis", VIRGINIA, "db.t4g.micro", "gp3", "PostgreSQL 17", 20),
)


# ── O dinheiro, como no canvas ("$410,70") ─────────────────────────────────


def _d(valor: float, casas: int = 2) -> str:
    inteiro, _, centavos = f"{valor:,.{casas}f}".partition(".")
    return f"${inteiro.replace(',', '.')},{centavos}"


def _d0(valor: float) -> str:
    return "$" + f"{round(valor):,}".replace(",", ".")


def _pct(parte: float, todo: float) -> str:
    return f"{round(100 * parte / todo) if todo else 0}%"


def _nome_do_mes(mes: date) -> str:
    return f"{MESES[mes.month - 1]} de {mes.year}"


def _svg(texto: str) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(texto.encode()).decode()


# ── A tendência (11/12) ───────────────────────────────────────────────────
# Uma lente, desligada por padrão: o gasto por dia de cada serviço no mês, comparado ao gasto por dia
# do mês anterior inteiro. Comparar por dia deixa o mês corrente (ainda pela metade) justo com o anterior.

TENDENCIAS = {"todos": "Todos os serviços", "subindo": "Subindo", "caindo": "Caindo", "novos": "Novos"}
SINAIS = {"subindo": "↑", "caindo": "↓", "novos": "novo"}
DICAS_DA_TENDENCIA = {
    "todos": "Sem lente: todos os serviços do mês.",
    "subindo": "O gasto por dia passou do anterior em 15% ou mais.",
    "caindo": "O gasto por dia ficou 15% ou mais abaixo do anterior.",
    "novos": "Serviços sem gasto no mês anterior.",
}
VARIACAO_MINIMA = 0.15
GASTO_MINIMO = 0.05  # menos de 5 centavos no mês é ruído, não tendência


# ── A escolha ─────────────────────────────────────────────────────────────


class Escolha(NamedTuple):
    app: str = "todas"
    mes: str | None = None  # o mês do calendário ("2026-11"); nenhum é o último mês com gasto
    clicado: str | None = None  # o mês clicado nos 12 meses: vale por cima do calendário
    cat: str = "todas"
    tend: str = "todos"  # a lente da tendência (11/12): todos, subindo, caindo ou novos

    @staticmethod
    def de(guardado: Any) -> Escolha:
        if not isinstance(guardado, dict):
            return Escolha()

        def mes(v: Any) -> str | None:
            return v if isinstance(v, str) and len(v) == 7 else None

        app, cat, tend = guardado.get("app"), guardado.get("cat"), guardado.get("tend")
        return Escolha(
            app if app in ("todas", *ORDEM) and app not in EM_BREVE else "todas",
            mes(guardado.get("mes")),
            mes(guardado.get("clicado")),
            cat if cat in CATEGORIAS else "todas",
            tend if tend in TENDENCIAS else "todos",
        )

    def guardar(self) -> dict[str, Any]:
        return self._asdict()


def proxima(atual: Escolha, gatilho: Any) -> Escolha:
    if not isinstance(gatilho, dict):
        return atual
    o, v = gatilho.get("o"), str(gatilho.get("v", ""))
    if o == "app":
        return atual._replace(app=v) if v in ("todas", *ORDEM) and v not in EM_BREVE else atual
    if o == "cat":
        if v != "todas" and v not in CATEGORIAS:
            return atual
        return atual._replace(cat="todas" if atual.cat == v else v)
    if o == "tend":
        if v not in TENDENCIAS:
            return atual
        return atual._replace(tend="todos" if atual.tend == v else v)
    if o == "mes":
        return atual._replace(clicado=None if atual.clicado == v else v, cat="todas")
    if o == "tirar":
        if v == "cat":
            return atual._replace(cat="todas")
        if v == "tend":
            return atual._replace(tend="todos")
        if v == "mes":
            return atual._replace(clicado=None, cat="todas")
        if v == "tudo":
            return atual._replace(clicado=None, cat="todas", tend="todos")
    return atual


def mes_padrao(custos: Leitura[CustosDaConta], agora: datetime) -> date:
    """O mês corrente; antes do Cost Explorer ter o primeiro dia dele, o último mês com gasto."""
    corrente = agora.astimezone(FUSO).date().replace(day=1)
    if custos.valor is not None and custos.valor.ate < corrente:
        return custos.valor.ate.replace(day=1)
    return corrente


def mes_da_tela(escolha: Escolha, custos: Leitura[CustosDaConta], agora: datetime) -> date:
    for texto in (escolha.clicado, escolha.mes):
        if texto:
            try:
                return date.fromisoformat(f"{texto}-01")
            except ValueError:
                pass
    return mes_padrao(custos, agora)


# ── As leituras ───────────────────────────────────────────────────────────


class Leituras(NamedTuple):
    agora: datetime
    mes: date
    custos: Leitura[CustosDaConta]
    orcamento: Leitura[OrcamentoDaConta]
    ia: Leitura[GastoDeIA]
    atendimentos: Leitura[list[ContagemPorDia]]
    bancos: Leitura[list[RecursoDaAplicacao]]
    ia_por_hora: Leitura[dict[int, GastoDeIA]] | None = None

    def todas(self) -> list[Leitura[Any]]:
        return [self.custos, self.orcamento, self.ia, self.atendimentos, self.bancos]


def ler(escolha: Escolha) -> Leituras:
    agora = datetime.now(FUSO)
    fonte = obter_fonte()
    orcamento, atendimentos = ler_ja(fonte.orcamento_da_conta), ler_ja(partial(fonte.atendimentos_por_dia, Ambiente.PRODUCAO))
    bancos = ler_ja(fonte.aplicacoes_da_dgd)
    custos = fonte.custos_da_conta()
    mes = mes_da_tela(escolha, custos, agora)
    ia, por_hora = ler_ja(partial(fonte.gasto_do_mes, mes)), ler_ja(partial(fonte.gasto_da_ia_por_hora, mes))
    return Leituras(agora, mes, custos, orcamento.result(), ia.result(), atendimentos.result(), bancos.result(), por_hora.result())


# ── As contas do mês ──────────────────────────────────────────────────────


class Item(NamedTuple):
    cat: str
    nome: str
    valor: float
    antes: float | None  # o mesmo serviço no mês anterior inteiro, quando havia uso


class DoMes(NamedTuple):
    mes: date
    itens: list[Item]
    total: float
    anterior: float
    regioes: list[tuple[str, float]]
    dias: list[tuple[date, float]]
    rotulo: str  # "NOVEMBRO ATÉ 25/11" ou "OUTUBRO DE 2026 · MÊS INTEIRO"
    parcial: bool
    dias_lidos: int = 0  # os dias do mês que o Cost Explorer já tem
    dias_antes: int = 0  # os dias do mês anterior inteiro

    def da_categoria(self, cat: str) -> float:
        return sum(i.valor for i in self.itens if i.cat == cat)

    def categorias(self) -> list[str]:
        """As categorias com gasto no mês, da maior para a menor."""
        return sorted((c for c in CATEGORIAS if self.da_categoria(c) > 0.004), key=lambda c: -self.da_categoria(c))


def total_do_mes(c: CustosDaConta, mes: date) -> float:
    return sum(s.valor for s in c.servicos if s.mes == mes)


def do_mes(c: CustosDaConta, mes: date) -> DoMes:
    anterior = gasto.mes_anterior(mes)
    agora: dict[tuple[str, str], float] = defaultdict(float)
    antes: dict[tuple[str, str], float] = defaultdict(float)
    regioes: dict[str, float] = defaultdict(float)
    for s in c.servicos:
        if s.mes == mes:
            agora[servico(s.servico)] += s.valor
            regioes[REGIOES.get(s.regiao, s.regiao)] += s.valor
        elif s.mes == anterior:
            antes[servico(s.servico)] += s.valor
    itens = [Item(cat, nome, v, antes.get((cat, nome))) for (cat, nome), v in agora.items()]
    fim = gasto.ultimo_do_mes(mes)
    parcial = c.ate < fim
    nome = MESES[mes.month - 1].upper()
    rotulo = f"{nome} ATÉ {c.ate:%d/%m}" if parcial else f"{nome} DE {mes.year} · MÊS INTEIRO"
    dias = [(d, v) for d, v in c.por_dia if d.replace(day=1) == mes and d <= c.ate]
    return DoMes(
        mes,
        itens,
        sum(agora.values()),
        total_do_mes(c, anterior),
        sorted(((n, v) for n, v in regioes.items() if v >= 0.005), key=lambda p: -p[1]),
        dias,
        rotulo,
        parcial,
        max(0, (min(c.ate, fim) - mes).days + 1),
        gasto.ultimo_do_mes(anterior).day,
    )


def tendencia(i: Item, m: DoMes) -> str | None:
    """subindo, caindo ou novos, pelo gasto por dia; None quando o serviço anda igual ou é pequeno demais."""
    if not i.antes or i.antes < 0.005:
        return "novos" if i.valor >= GASTO_MINIMO else None
    if m.dias_lidos <= 0 or m.dias_antes <= 0 or max(i.valor, i.antes) < GASTO_MINIMO:
        return None
    razao = (i.valor / m.dias_lidos) / (i.antes / m.dias_antes)
    if razao >= 1 + VARIACAO_MINIMA:
        return "subindo"
    if razao <= 1 - VARIACAO_MINIMA:
        return "caindo"
    return None


def _orcamento(dados: Leituras) -> OrcamentoDaConta | None:
    return dados.orcamento.valor if dados.orcamento.estado is Estado.OK else None


def previsao_do_mes(dados: Leituras, m: DoMes) -> float | None:
    """A previsão do mês corrente: o gasto até o último dia lido mais a previsão do Cost Explorer
    para os dias que faltam (de amanhã ao fim do mês)."""
    orcamento = _orcamento(dados)
    if orcamento is None or orcamento.previsao is None or m.mes != dados.agora.date().replace(day=1):
        return None
    return m.total + orcamento.previsao


def conversas_do_mes(dados: Leituras, mes: date) -> int | None:
    """As conversas da produção no mês, só quando os logs (30 dias) guardam o mês inteiro."""
    if dados.atendimentos.estado is not Estado.OK or dados.atendimentos.valor is None:
        return None
    if fontes.primeiro_dia_nos_logs(dados.agora) > mes:
        return None
    total = sum(d.comecaram for d in dados.atendimentos.valor if d.dia.replace(day=1) == mes)
    return total or None


# ── O topo ────────────────────────────────────────────────────────────────


def _botao(o: str, v: str, filhos: Any, classe: str, escolhido: bool, dica: str = "", k: str = "", **extra: Any) -> html.Button:
    """`k` separa os botões com o mesmo clique (a categoria está no botão, no bloco, na lista e na
    rosca): o Dash não aceita dois componentes com o mesmo id."""
    return html.Button(
        filhos,
        id={"tipo": CLIQUE, "o": o, "v": v, "k": k},
        n_clicks=0,
        type="button",
        className=classe + (" escolhido" if escolhido else ""),
        title=dica or None,
        **aria(pressed="true" if escolhido else "false"),
        **extra,
    )


def _atribuido(c: CustosDaConta | None, mes: date, app: str) -> list[tuple[str, float, str, str]]:
    """O que já dá para ligar a uma aplicação pelo nome do recurso: (nome, valor, como, cor)."""
    if c is None:
        return []
    itens = [
        (f"Banco {b.nome}", t, f"pelo nome do banco · {REGIOES[b.regiao]}", CATEGORIAS["banco"].cor)
        for b, t in ((b, sum(partes)) for b, partes in custo_dos_bancos(c, mes)[0])
        if b.app == app and t >= 0.005
    ]
    if app == "maria":
        ia = sum(s.valor for s in c.servicos if s.mes == mes and servico(s.servico)[0] == "ia")
        if ia >= 0.005:
            itens.append(("IA (Bedrock)", ia, "a Maria é a única aplicação com IA na ficha", CATEGORIAS["ia"].cor))
    return itens


def _abas(escolha: Escolha, c: CustosDaConta | None, mes: date) -> html.Section:
    abas: list[Any] = [
        _botao(
            "app",
            "todas",
            [icone("grade"), "Todas", html.Span(className="porapp-ponto porapp-ponto-real", title="conta inteira, dados reais")],
            "porapp-aba",
            escolha.app == "todas",
        )
    ]
    for chave in ORDEM:
        if chave in EM_BREVE:  # 15/12: apagada e sem clique (aplicacoes.EM_BREVE)
            abas.append(html.Span([icone(ICONES[chave]), NOMES[chave], html.Small("em breve")], className="porapp-aba desativado", title="Em breve"))
            continue
        parte = bool(_atribuido(c, mes, chave))
        dica = "parte atribuída pelo nome do recurso" if parte else "a separar com a etiqueta Aplicacao"
        ponto = html.Span(className="porapp-ponto " + ("cus-ponto-parte" if parte else "porapp-ponto-falta"), title=dica)
        abas.append(_botao("app", chave, [icone(ICONES[chave]), NOMES[chave], ponto], "porapp-aba", escolha.app == chave))
    nota = "conta inteira da AWS" if escolha.app == "todas" else "custo separado só pelo nome do recurso, por enquanto"
    return html.Section(
        [html.Div(abas, className="porapp-abas", role="group", **aria(label="Escolher aplicação")), html.Span(nota, className="cus-aba-nota")],
        className="porapp-aplicacao",
        **aria(label="Aplicação"),
    )


def _filtros_dos_graficos(escolha: Escolha, mes: date) -> html.Div | None:
    chips = []
    if escolha.clicado:
        chips.append(_chip_de_tirar("mes", f"Mês: {_nome_do_mes(mes)}", f"Tirar o filtro do mês {MESES[mes.month - 1]}"))
    if escolha.cat != "todas":
        nome = CATEGORIAS[escolha.cat].nome
        chips.append(_chip_de_tirar("cat", f"Categoria: {nome}", f"Tirar o filtro da categoria {nome}"))
    if escolha.tend != "todos":
        nome = TENDENCIAS[escolha.tend]
        chips.append(_chip_de_tirar("tend", f"Tendência: {nome}", f"Tirar a lente {nome}"))
    if not chips:
        return None
    return html.Div(
        [
            html.Span("FILTRO DOS GRÁFICOS", className="cus-filtros-rotulo"),
            *chips,
            html.Button("Limpar", id={"tipo": CLIQUE, "o": "tirar", "v": "tudo", "k": ""}, n_clicks=0, type="button", className="cus-limpar"),
            html.Span(
                "clique de novo no gráfico para tirar" if escolha.clicado or escolha.cat != "todas" else "a tendência vale para a lista dos maiores gastos",
                className="porapp-nota",
            ),
        ],
        className="cus-filtros",
        role="group",
        **aria(label="Filtros escolhidos nos gráficos"),
    )


def _chip_de_tirar(v: str, rotulo: str, rotulo_aria: str) -> html.Button:
    return html.Button(
        [rotulo, html.Span("✕", className="cus-chip-x", **aria(hidden="true"))],
        id={"tipo": CLIQUE, "o": "tirar", "v": v, "k": "chip"},
        n_clicks=0,
        type="button",
        className="cus-chip-tirar",
        **aria(label=rotulo_aria),
    )


def _anel(fracao: float, cor: str, centro: str, sob: str, rotulo_aria: str, tracejado: bool = False) -> html.Div:
    return html.Div(
        [html.Span(centro, className="porapp-anel-valor"), html.Span(sob, className="porapp-anel-unidade")],
        className="porapp-anel cus-anel" + (" porapp-anel-vazio" if tracejado else ""),
        style={"--parte": f"{max(0.0, min(fracao, 1.0)):.3f}", "--cor": cor},
        role="img",
        **aria(label=rotulo_aria),
    )


def _cartao_do_anel(anel: html.Div, titulo: str, detalhe: str, nota: str) -> html.Div:
    return html.Div(
        [
            anel,
            html.Div(
                [
                    html.Span(titulo, className="porapp-medidor-titulo"),
                    html.Span(detalhe, className="cus-anel-detalhe"),
                    html.Span(nota, className="porapp-nota"),
                ],
                className="porapp-medidor-texto",
            ),
        ],
        className="cus-cartao cus-cartao-anel",
    )


def _numeros(dados: Leituras, m: DoMes, escolha: Escolha) -> html.Section:
    cat = escolha.cat
    if cat != "todas":
        cartao = [
            html.Span(f"{m.rotulo} · {CATEGORIAS[cat].nome.upper()}", className="cus-cartao-rotulo"),
            html.Span(_d(m.da_categoria(cat)), className="cus-cartao-valor"),
            html.Span(f"{_pct(m.da_categoria(cat), m.total)} dos {_d(m.total)} do mês", className="cus-cartao-nota cus-tom-dourado"),
        ]
    else:
        if m.anterior > 0:
            p = round((m.total - m.anterior) / m.anterior * 100)
            variacao = f"{'▲' if p >= 0 else '▼'} {abs(p)}% sobre {MESES[gasto.mes_anterior(m.mes).month - 1]} inteiro"
            tom = "cus-tom-atencao" if p > 0 else "cus-tom-bom"
        else:
            variacao, tom = "primeiro mês com gasto na conta", "cus-tom-suave"
        cartao = [
            html.Span(m.rotulo, className="cus-cartao-rotulo"),
            html.Span(_d(m.total), className="cus-cartao-valor"),
            html.Span(variacao, className=f"cus-cartao-nota {tom}"),
        ]
    filhos: list[Any] = [html.Div(cartao, className="cus-cartao cus-cartao-mes")]

    orcamento = _orcamento(dados)
    corrente = m.mes == dados.agora.date().replace(day=1)
    if orcamento is not None:
        limite = orcamento.limite
        filhos.append(
            _cartao_do_anel(
                _anel(m.total / limite, VERDE, _pct(m.total, limite), f"DE {_d0(limite)}", f"{_pct(m.total, limite)} do orçamento de {_d0(limite)} usado"),
                "ORÇAMENTO USADO",
                f"{_d(m.total)} de {_d0(limite)}",
                "mês corrente · orçamento da AWS" if corrente else "mês fechado · orçamento atual",
            )
        )
    else:
        # Sem a permissão (budgets:ViewBudget), o motivo da leitura diz isso; sem orçamento na conta, também.
        if dados.orcamento.estado is Estado.INDISPONIVEL:
            motivo = dados.orcamento.motivo or "Não deu para ler o orçamento agora."
        else:
            motivo = "A conta não tem orçamento mensal."
        filhos.append(_cartao_do_anel(_anel(0, VERDE, "[n]", "SEM LEITURA", "Orçamento sem leitura", tracejado=True), "ORÇAMENTO USADO", _d(m.total), motivo))

    previsao = previsao_do_mes(dados, m)
    if previsao is not None and orcamento is not None:
        filhos.append(
            _cartao_do_anel(
                _anel(
                    previsao / orcamento.limite,
                    DOURADO,
                    _pct(previsao, orcamento.limite),
                    "PREVISTO",
                    f"Previsão de {_pct(previsao, orcamento.limite)} do orçamento",
                ),
                "PREVISÃO DO MÊS",
                _d(previsao),
                "previsão do Cost Explorer",
            )
        )
    else:
        maior = next(iter(m.categorias()), None)
        if maior is not None:
            v = m.da_categoria(maior)
            filhos.append(
                _cartao_do_anel(
                    _anel(v / m.total, CATEGORIAS[maior].cor, _pct(v, m.total), "DO MÊS", f"{CATEGORIAS[maior].nome} foi {_pct(v, m.total)} do mês"),
                    "MAIOR GASTO DO MÊS",
                    f"{CATEGORIAS[maior].nome} {_d(v)}",
                    "a categoria que mais pesou",
                )
            )
    filhos.append(_rosca(dados, m, escolha))
    return html.Section(filhos, className="cus-numeros", **aria(label="Indicadores de custo"))


def _rosca(dados: Leituras, m: DoMes, escolha: Escolha) -> html.Div:
    """Como o mês se divide: no máximo 4 fatias (Computação, Banco, Rede e o resto em Outros);
    por conversa quando os logs guardam o mês inteiro."""
    resto = sum(m.da_categoria(c) for c in ("impostos", "monitoramento", "ia", "seguranca", "outros"))
    fatias = [
        (n, v, cor, chave)
        for n, v, cor, chave in (
            ("Computação", m.da_categoria("computacao"), "#114e2f", "computacao"),
            ("Banco", m.da_categoria("banco"), "#9b8748", "banco"),
            ("Rede", m.da_categoria("rede"), "#ccc692", "rede"),
            ("Outros", resto, "#c9cec5", None),
        )
        if v > 0.004
    ]
    conversas = conversas_do_mes(dados, m.mes)
    partes, acumulado = [], 0.0
    for _, v, cor, _ in fatias:
        ini, fim = acumulado / m.total * 360, (acumulado + v) / m.total * 360
        acumulado += v
        corte = max(ini, fim - (1.5 if fim - ini > 4 else 0))
        partes.append(f"{cor} {ini:.2f}deg {corte:.2f}deg, var(--superficie) {corte:.2f}deg {fim:.2f}deg")
    fundo = f"conic-gradient({', '.join(partes)})" if partes else "var(--borda)"
    legenda: list[Any] = []
    for nome, v, cor, chave in fatias:
        valor = (f"{_d(v / conversas, 3)} · " if conversas else "") + _pct(v, m.total)
        filhos = [html.Span(className="cus-quadradinho", style={"background": cor}), html.Span(nome, className="cus-legenda-nome"), html.Strong(valor)]
        if chave:
            escolhido = escolha.cat == chave
            dica = f"Clique para tirar o filtro de {nome}" if escolhido else f"Clique para ver só {nome}"
            legenda.append(_botao("cat", chave, filhos, "cus-legenda-item", escolhido, dica, k="rosca"))
        else:
            legenda.append(html.Span(filhos, className="cus-legenda-item", title="Outros junta várias categorias: escolha em Para onde vai o dinheiro"))
    if conversas:
        titulo, centro, sob = "CUSTO POR CONVERSA", _d(m.total / conversas), "POR CONVERSA"
        quantas = f"{conversas:,}".replace(",", ".")
        nota = f"Outros: impostos, monitoramento, IA e segurança · conta ÷ {quantas} conversas"
    else:
        titulo, centro, sob, nota = "COMO O MÊS SE DIVIDE", _d0(m.total), "NO MÊS", "conversas do mês: os logs guardam só 30 dias"
    rotulo = ("Custo por conversa dividido em " if conversas else "Gasto do mês dividido em ") + ", ".join(f"{n} {_pct(v, m.total)}" for n, v, _, _ in fatias)
    return html.Div(
        [
            html.Div(
                html.Div([html.Span(centro, className="cus-rosca-centro"), html.Span(sob, className="cus-rosca-sob")], className="cus-rosca-miolo"),
                className="cus-rosca",
                style={"background": fundo},
                role="img",
                **aria(label=rotulo),
            ),
            html.Div(
                [html.Span(titulo, className="porapp-medidor-titulo"), *legenda, html.Span(nota, className="cus-rosca-nota")], className="cus-rosca-texto"
            ),
        ],
        className="cus-cartao cus-cartao-rosca",
    )


def _categorias(m: DoMes, escolha: Escolha) -> html.Section:
    botoes = [
        _botao(
            "cat",
            chave,
            [html.Span(className="cus-bolinha", style={"background": cor}), nome, " ", html.Span(_d(v), className="cus-chip-valor")],
            "porapp-chip cus-chip",
            escolha.cat == chave,
            k="chip",
        )
        for chave, nome, v, cor in [("todas", "Todas", m.total, VERDE)]
        + [(c, CATEGORIAS[c].nome, m.da_categoria(c), CATEGORIAS[c].cor) for c in m.categorias()]
    ]
    regioes = [html.Span([nome, " ", html.Span(_d(v), className="cus-chip-valor")], className="cus-regiao") for nome, v in m.regioes]
    return html.Section(
        [
            html.Div([html.Span("CATEGORIA", className="porapp-rotulo"), *botoes], className="cus-linha-de-chips"),
            html.Div([html.Span("POR REGIÃO", className="porapp-rotulo"), *regioes], className="cus-linha-de-chips"),
        ],
        className="cus-filtrar",
        **aria(label="Filtrar os custos"),
    )


def _blocos(dados: Leituras, m: DoMes, escolha: Escolha) -> html.Section:
    def bloco(c: str, grande: bool) -> html.Button:
        v, escolhido = m.da_categoria(c), escolha.cat == c
        filhos = [html.Span(CATEGORIAS[c].nome, className="cus-bloco-nome"), html.Span(_d(v), className="cus-bloco-valor")]
        if grande:
            filhos.append(html.Span(f"{_pct(v, m.total)} do mês", className="cus-bloco-pct"))
        dica = f"{CATEGORIAS[c].nome}: {_d(v)}" + (" · clique para tirar o filtro" if escolhido else " · clique para filtrar")
        return _botao(
            "cat",
            c,
            filhos,
            "cus-bloco" + (" cus-bloco-grande" if grande else ""),
            escolhido,
            dica,
            k="bloco",
            style={"flex": f"{max(1, round(v * 10))} 1 0", "background": CATEGORIAS[c].cor},
        )

    cats = m.categorias()
    rotulo = f"Gasto por categoria em {MESES[m.mes.month - 1]}: " + "; ".join(f"{CATEGORIAS[c].nome} {_d(m.da_categoria(c))}" for c in cats)
    corpo = html.Div(
        [
            html.Div([bloco(c, True) for c in cats[:3]], className="cus-blocos-linha cus-blocos-1"),
            html.Div([bloco(c, False) for c in cats[3:]], className="cus-blocos-linha cus-blocos-2") if cats[3:] else None,
        ],
        className="cus-blocos",
        role="img",
        **aria(label=rotulo),
    )
    sub = html.Span("área = gasto do mês · clique num bloco para filtrar, de novo para tirar", className="porapp-nota")
    return quadro_do_canvas("Para onde vai o dinheiro", None, sub, corpo, [dados.custos], dados.agora, "cus-quadro cus-quadro-blocos")


def _detalhe(dados: Leituras, m: DoMes, escolha: Escolha) -> html.Section:
    cat, tend = escolha.cat, escolha.tend
    lista = [i for i in m.itens if (cat == "todas" or i.cat == cat) and (tend == "todos" or tendencia(i, m) == tend)]
    top = sorted(lista, key=lambda i: -i.valor)[:10]
    maximo = max([0.01, *(max(i.valor, i.antes or 0) for i in top)])
    linhas = []
    for n, i in enumerate(top):
        escolhido = cat == i.cat
        dica = f"Clique para tirar o filtro de {CATEGORIAS[i.cat].nome}" if escolhido else f"Clique para ver só {CATEGORIAS[i.cat].nome}"
        barra = html.Div(
            [
                html.Div(className="cus-barra-valor", style={"width": f"{100 * i.valor / maximo:.1f}%", "background": CATEGORIAS[i.cat].cor}),
                html.Span(className="cus-barra-antes", style={"left": f"{100 * i.antes / maximo:.1f}%"}) if i.antes else None,
            ],
            className="cus-barra",
        )
        linhas.append(
            html.Li(
                _botao(
                    "cat",
                    i.cat,
                    [
                        html.Span(
                            [i.nome, html.Span(SINAIS[tend], className="cus-sinal") if tend != "todos" else None],
                            className="cus-detalhe-nome",
                        ),
                        barra,
                        html.Strong(_d(i.valor)),
                    ],
                    "cus-detalhe-linha",
                    escolhido,
                    dica,
                    k=f"lista{n}",
                )
            )
        )
    titulo = "Os 10 maiores gastos" if cat == "todas" else CATEGORIAS[cat].nome
    total = m.total if cat == "todas" else m.da_categoria(cat)
    antes = MESES[gasto.mes_anterior(m.mes).month - 1]
    nota = f"serviço a serviço · traço cinza = {antes} inteiro, quando havia uso"
    if tend != "todos":
        titulo = f"{TENDENCIAS[tend]} em {MESES[m.mes.month - 1]}" + ("" if cat == "todas" else f" · {CATEGORIAS[cat].nome}")
        total = sum(i.valor for i in lista)
        nota = f"gasto por dia comparado ao de {antes} inteiro · traço cinza = {antes}"
    vazio = html.P(f"Nenhum serviço {TENDENCIAS[tend].lower()} neste mês.", className="texto-vazio") if not linhas else None
    return quadro_do_canvas(
        titulo,
        None,
        html.Span(_d(total), className="cus-total"),
        [html.Span(nota, className="porapp-nota"), html.Ul(linhas, className="cus-detalhe") if linhas else vazio],
        [dados.custos],
        dados.agora,
        "cus-quadro cus-quadro-detalhe",
    )


# ── O ritmo do mês e os 12 meses ──────────────────────────────────────────


def _texto_svg(x: float, y: float, texto: str, cor: str = "#55605a", tamanho: int = 10, ancora: str = "start", negrito: bool = False) -> str:
    peso = ' font-weight="700"' if negrito else ""
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{ancora}" font-family="JetBrains Mono, monospace" font-size="{tamanho}"{peso} fill="{cor}">{texto}</text>'
    )


def _ritmo(dados: Leituras, m: DoMes) -> html.Section:
    orcamento = _orcamento(dados)
    limite = orcamento.limite if orcamento else None
    previsao = previsao_do_mes(dados, m)
    n = gasto.ultimo_do_mes(m.mes).day
    acumulados: list[float] = []
    for _, v in m.dias:
        acumulados.append((acumulados[-1] if acumulados else 0.0) + v)
    escala = max([limite or 0.0, acumulados[-1] if acumulados else 0.0, previsao or 0.0]) or 1.0

    def x(dia: int) -> float:
        return 40 + dia / n * 676

    def y(valor: float) -> float:
        return 220 - valor / escala * 200

    mm = f"{m.mes:%m}"
    partes = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 250">',
        '<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#114e2f" stop-opacity="0.25"/>'
        '<stop offset="1" stop-color="#114e2f" stop-opacity="0"/></linearGradient></defs>',
        '<line x1="40" y1="220" x2="720" y2="220" stroke="#e6e9e2"/>',
    ]
    if limite:
        partes += [
            f'<line x1="40" y1="{y(limite):.1f}" x2="720" y2="{y(limite):.1f}" stroke="#f2c2bd" stroke-dasharray="3 4"/>',
            _texto_svg(0, y(limite) + 4, f"{round(limite)}", VERMELHO),
            f'<line x1="40" y1="220" x2="716" y2="{y(limite):.1f}" stroke="{VERMELHO}" stroke-width="1.5" stroke-opacity="0.6"/>',
        ]
    if not limite or escala > limite * 1.05:
        partes.append(_texto_svg(0, 24, f"{round(escala)}"))
    partes += [_texto_svg(0, 124, f"{round(escala / 2)}"), _texto_svg(0, 224, "0")]
    pontos = [(40.0, 220.0)] + [(x(d.day), y(a)) for (d, _), a in zip(m.dias, acumulados, strict=True)]
    if len(pontos) > 1:
        linha = " ".join(f"{px:.1f},{py:.1f}" for px, py in pontos)
        fim_x, fim_y = pontos[-1]
        partes += [
            f'<path d="M40,220 L{" L".join(f"{px:.1f},{py:.1f}" for px, py in pontos)} L{fim_x:.1f},220 Z" fill="url(#g)"/>',
            f'<polyline points="{linha}" fill="none" stroke="#114e2f" stroke-width="3" stroke-linejoin="round"/>',
        ]
        if previsao is not None:
            partes += [
                f'<line x1="{fim_x:.1f}" y1="{fim_y:.1f}" x2="716" y2="{y(previsao):.1f}" stroke="{DOURADO}" stroke-width="2" stroke-dasharray="6 5"/>',
                f'<circle cx="716" cy="{y(previsao):.1f}" r="5" fill="{DOURADO}"/>',
                _texto_svg(712, y(previsao) - 12, f"{_d0(previsao)} previsto", "#7a6a35", 12, "end", True),
            ]
        ultimo = m.dias[-1][0]
        ancora, rx = ("end", fim_x - 10) if fim_x > 300 else ("start", fim_x + 10)
        partes += [
            f'<circle cx="{fim_x:.1f}" cy="{fim_y:.1f}" r="5" fill="#114e2f" stroke="#ffffff" stroke-width="2"/>',
            _texto_svg(rx, fim_y - 14, f"{_d(acumulados[-1])} · {ultimo:%d/%m}", "#114e2f", 12, ancora, True),
        ]
    partes += [_texto_svg(40, 240, f"01/{mm}"), _texto_svg(x(15), 240, f"15/{mm}"), _texto_svg(716, 240, f"{n:02d}/{mm}", ancora="end"), "</svg>"]

    media = sum(v for _, v in m.dias[1:]) / max(len(m.dias) - 1, 1)
    zonas = []
    for i, ((d, v), a) in enumerate(zip(m.dias, acumulados, strict=True)):
        px = x(d.day) / 720 * 100
        lado = "esquerda" if px > 70 else "direita" if px < 25 else "meio"
        linhas = [
            html.Span(f"{d:%d/%m}" + (" · inclui as cobranças do mês" if i == 0 and d.day == 1 and v > 2 * media else ""), className="cus-dica-data"),
            html.Span(["gasto no dia", html.Strong(_d(v))], className="cus-dica-linha"),
            html.Span(["acumulado", html.Strong(_d(a), className="cus-tom-bom")], className="cus-dica-linha"),
        ]
        if limite:
            ritmo = limite * d.day / n
            linhas += [
                html.Span(["ritmo do orçamento", html.Strong(_d(ritmo), className="cus-tom-ruim")], className="cus-dica-linha"),
                html.Span(
                    f"abaixo do ritmo do orçamento ({_d(ritmo - a)} de folga)" if a <= ritmo else "acima do ritmo do orçamento",
                    className="cus-dica-sit " + ("cus-tom-bom" if a <= ritmo else "cus-tom-ruim"),
                ),
            ]
        zonas.append(
            html.Div(
                [
                    html.Span(className="cus-zona-linha"),
                    html.Span(className="cus-zona-ponto", style={"top": f"{y(a) / 250 * 100:.2f}%"}),
                    html.Div(linhas, className=f"cus-dica cus-dica-{lado}"),
                ],
                className="cus-zona",
                tabIndex=0,
                style={"left": f"{(x(d.day) - 338 / n) / 720 * 100:.2f}%", "width": f"{676 / n / 720 * 100:.2f}%"},
                **aria(label=f"{d:%d/%m}: {_d(v)} no dia, {_d(a)} acumulado"),
            )
        )
    resumo = f"Gasto acumulado de {MESES[m.mes.month - 1]} chega a {_d(acumulados[-1]) if acumulados else _d(0)}" + (
        f", com previsão de {_d0(previsao)} no fim do mês" if previsao is not None else ""
    )
    legenda = html.Span(
        [
            html.Span([html.Span(className="cus-traco cus-traco-acumulado"), "gasto acumulado"]),
            html.Span([html.Span(className="cus-traco cus-traco-orcamento"), "ritmo do orçamento"]) if limite else None,
            html.Span([html.Span(className="cus-traco cus-traco-previsao"), "previsão"]) if previsao is not None else None,
        ],
        className="porapp-legenda",
    )
    corpo = [
        html.Div(
            html.Div(
                [html.Img(src=_svg("".join(partes)), alt=resumo, className="cus-ritmo-svg"), *zonas],
                className="cus-ritmo",
            ),
            className="cus-rolavel cus-rolavel-fim",
        ),
        html.Span("Passe o mouse (ou toque) num dia para ver os valores.", className="porapp-nota"),
    ]
    sub = "quanto já foi gasto, dia a dia, contra o ritmo do orçamento" if limite else "quanto já foi gasto, dia a dia"
    return quadro_do_canvas("Ritmo do mês", sub, legenda, corpo, [dados.custos, dados.orcamento], dados.agora, "cus-quadro cus-quadro-ritmo")


def _doze_meses(dados: Leituras, c: CustosDaConta, m: DoMes, escolha: Escolha) -> html.Section:
    corrente = dados.agora.date().replace(day=1)
    meses = [corrente]
    while len(meses) < 12:
        meses.insert(0, gasto.mes_anterior(meses[0]))
    orcamento = _orcamento(dados)
    limite = orcamento.limite if orcamento else None
    valores = {mes: total_do_mes(c, mes) for mes in meses}
    previsao = None
    if orcamento is not None and orcamento.previsao is not None:
        previsao = valores[corrente] + orcamento.previsao
    topo = max([limite or 0.0, *valores.values(), previsao or 0.0]) * 1.07 or 1.0
    textos, barras, nomes = [], [], []
    for mes in meses:
        v, escolhido = valores[mes], mes == m.mes
        com_previsao = mes == corrente and previsao is not None
        clicado = escolha.clicado == f"{mes:%Y-%m}"
        classe = " cus-mes-escolhido" if escolhido else ""
        textos.append(html.Span(f"{round(v)}", className="cus-mes-txt" + classe))
        nomes.append(html.Span(CURTOS[mes.month - 1], className="cus-mes-nome" + classe))
        cor = VERDE if escolhido else DOURADO if com_previsao else "#c3d3c9"
        barras.append(
            _botao(
                "mes",
                f"{mes:%Y-%m}",
                [
                    html.Span(className="cus-mes-previsto", style={"height": f"{100 * previsao / topo:.1f}%"}) if com_previsao and previsao else None,
                    html.Span(className="cus-mes-barra", style={"height": f"{100 * v / topo:.1f}%", "background": cor}),
                ],
                "cus-mes",
                escolhido,
                f"{_nome_do_mes(mes)}: {_d(v)}" + (" · clique para tirar" if clicado else " · clique para ver este mês"),
                **aria(label=f"{_nome_do_mes(mes)}: {_d(v)}"),
            )
        )
    grade = []
    if limite:
        altura = f"{100 * limite / topo:.1f}%"
        grade = [
            html.Span(className="cus-meses-orcamento", style={"bottom": altura}),
            html.Span(f"{round(limite)}", className="cus-meses-orcamento-txt", style={"bottom": f"calc({altura} + 2px)"}),
        ]
    rotulo = f"Gasto por mês, de {_nome_do_mes(meses[0])} a {_nome_do_mes(meses[-1])}: " + ", ".join(
        f"{CURTOS[mes.month - 1]} {round(valores[mes])}" for mes in meses
    )
    if limite:
        rotulo += f"; orçamento de {round(limite)}"
    corpo: list[Any] = [
        html.Div(
            [
                html.Div(textos, className="cus-meses-grade", **aria(hidden="true")),
                html.Div([*grade, *barras], className="cus-meses-grade cus-meses-barras"),
                html.Div(nomes, className="cus-meses-grade", **aria(hidden="true")),
            ],
            className="cus-meses",
            role="group",
            **aria(label=rotulo),
        )
    ]
    if previsao is not None:
        corpo.append(html.Span(f"Contorno tracejado em {MESES[corrente.month - 1]}: previsão de {_d0(previsao)} para o mês.", className="porapp-nota"))
    direita = html.Span("US$ · clique num mês para ver", className="cus-mono-nota")
    return quadro_do_canvas("12 meses", None, direita, corpo, [dados.custos, dados.orcamento], dados.agora, "cus-quadro cus-quadro-meses")


# ── Os bancos e a IA ──────────────────────────────────────────────────────


def custo_dos_bancos(c: CustosDaConta, mes: date) -> tuple[list[tuple[Banco, tuple[float, float, float, float]]], float]:
    """Cada banco da ficha com (máquina, proxy, disco, cópia) no mês, e o que ficou de fora
    (transferência e usos que a ficha não liga a um banco)."""
    partes = {b.nome: [0.0, 0.0, 0.0, 0.0] for b in BANCOS}
    fora = 0.0

    def dividir(valor: float, bancos: list[Banco], parte: int) -> bool:
        for b in bancos:
            partes[b.nome][parte] += valor / len(bancos)
        return bool(bancos)

    for u in c.bancos:
        if u.mes != mes:
            continue
        da_regiao = [b for b in BANCOS if b.regiao == u.regiao]
        if "InstanceUsage:" in u.uso:
            classe = u.uso.split("InstanceUsage:", 1)[1]
            ligado = dividir(u.valor, [b for b in da_regiao if b.classe == classe], 0)
        elif u.uso.endswith("ProxyUsage"):
            ligado = dividir(u.valor, [b for b in da_regiao if b.proxy], 1)
        elif "Storage" in u.uso:
            tipo = "gp3" if "GP3" in u.uso else "gp2" if "GP2" in u.uso else ""
            # 15/12 (pedido da Nicole): disco de um tipo que nenhum banco da ficha usa (o gp2 do
            # banco que saiu da ficha) fica de fora, e não vai para os bancos de outro tipo.
            ligado = dividir(u.valor, [b for b in da_regiao if b.disco == tipo] or ([] if tipo else da_regiao), 2)
        elif "BackupUsage" in u.uso:
            ligado = dividir(u.valor, da_regiao, 3)
        else:
            ligado = False
        if not ligado:
            fora += u.valor
    lista = [(b, (p[0], p[1], p[2], p[3])) for b in BANCOS if sum(p := partes[b.nome]) >= 0.005]
    return sorted(lista, key=lambda par: -sum(par[1])), fora


def _bancos(dados: Leituras, c: CustosDaConta, m: DoMes) -> html.Section | None:
    lista, fora = custo_dos_bancos(c, m.mes)
    if not lista:
        return None
    no_ar = {r.nome: r.no_ar for r in dados.bancos.valor or [] if r.tipo == "banco"} if dados.bancos.estado is Estado.OK else {}
    cartoes = []
    for b, (maquina, proxy, disco, copia) in lista:
        t = maquina + proxy + disco + copia
        selo = None
        if b.nome in no_ar:
            selo = html.Span("no ar" if no_ar[b.nome] else "parado", className="cus-selo " + ("cus-selo-bom" if no_ar[b.nome] else "cus-selo-atencao"))
        cartoes.append(
            html.Article(
                [
                    html.Div(
                        [
                            html.Div(
                                [html.Code(b.nome, className="cus-banco-nome"), html.Span(f"{NOMES[b.app]} · {REGIOES[b.regiao]}", className="porapp-nota")]
                            ),
                            selo,
                        ],
                        className="cus-banco-topo",
                    ),
                    html.Span(_d(t), className="cus-banco-total"),
                    html.Div(
                        [
                            html.Span(style={"width": f"{100 * p / t:.1f}%", "background": cor})
                            for p, cor in ((maquina, "#114e2f"), (proxy, "#9b8748"), (disco, "#6fae8a"), (copia, "#c9cec5"))
                        ],
                        className="cus-banco-barra",
                        role="img",
                        **aria(label=f"Banco de {NOMES[b.app]} em {REGIOES[b.regiao]}: {_d(t)}"),
                    ),
                    html.Dl(
                        [
                            html.Div([html.Dt(nome), html.Dd(_d(v) if v >= 0.005 else "nenhum")])
                            for nome, v in (("Máquina", maquina), ("Proxy", proxy), ("Disco", disco), ("Cópia", copia))
                        ],
                        className="cus-banco-partes",
                    ),
                    html.Span(f"{b.classe} · {b.motor} · {b.gb} GB", className="cus-banco-tecnico"),
                ],
                className="cus-banco",
            )
        )
    soma = sum(sum(p) for _, p in lista)
    proxies = [p[1] for _, p in lista if p[1] >= 0.005]
    avisos: list[Any] = []
    if proxies:
        quanto = sum(proxies)
        frase = f"Os {len(proxies)} proxies custam" if len(proxies) > 1 else "O proxy custa"
        avisos.append(html.Span(f"{frase} {_d(quanto)}: {_pct(quanto, soma)} do gasto com banco", className="cus-aviso"))
    avisos.append(html.Span("Disco e cópia divididos entre os bancos da mesma região, pela categoria de uso da AWS", className="cus-aviso-nota"))
    if fora >= 0.01:
        avisos.append(html.Span(f"Mais {_d(fora)} em transferência e outros usos do RDS, fora dos bancos", className="cus-aviso-nota"))
    legenda = html.Span(
        [
            html.Span([html.Span(className="cus-quadradinho", style={"background": cor}), nome])
            for nome, cor in (("máquina", "#114e2f"), ("proxy", "#9b8748"), ("disco", "#6fae8a"), ("cópia de segurança", "#c9cec5"))
        ],
        className="porapp-legenda",
    )
    sub = html.Span(["quanto custa cada banco e em quê ", html.Strong(f"{_d(soma)} · {len(lista)} bancos PostgreSQL", className="cus-mono")])
    return quadro_do_canvas(
        "Bancos de dados",
        sub,
        legenda,
        [html.Div(cartoes, className="cus-bancos"), html.Div(avisos, className="cus-avisos")],
        [dados.custos, dados.bancos],
        dados.agora,
        "cus-quadro",
    )


def _familia(preco: Preco) -> str:
    palavras = preco.nome.split(",")[0].split()
    return palavras[1] if palavras[0] == "Amazon" and len(palavras) > 1 else palavras[0]


def _tokens(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f} mi".replace(".", ",")
    if n >= 1_000:
        return f"{round(n / 1_000)} mil"
    return str(n)


def volume_da_ia(dados: Leituras) -> list[int]:
    """O gasto de IA de cada hora de Brasília no mês, em centavos de dólar, para as barras da régua."""
    lida = dados.ia_por_hora
    if lida is None or lida.estado is not Estado.OK or not lida.valor:
        return [0] * 24
    return [round(100 * custo_da_ia(lida.valor[h])) if h in lida.valor else 0 for h in range(24)]


def ia_na_faixa(dados: Leituras, faixa: tuple[int, int]) -> Leitura[GastoDeIA]:
    """Os tokens das horas da faixa, somados em todos os dias do mês."""
    lida = dados.ia_por_hora
    if lida is None or lida.estado is not Estado.OK or lida.valor is None:
        return dados.ia if lida is None else Leitura(None, lida.estado, lida.fonte, lida.lido_em, lida.motivo)
    de, ate = faixa
    return Leitura(somar_gastos(dados.mes, [lida.valor[h] for h in range(de, ate) if h in lida.valor]), Estado.OK, lida.fonte, lida.lido_em)


def regua_da_ia(dados: Leituras, faixa: tuple[int, int] | None) -> html.Div:
    """Só o botão e o quadro da régua: o Store e o marcador ficam fora do corpo, que é redesenhado."""
    inteira = regua.filtro_de_horas(ID_DAS_HORAS, regua.valor(faixa), volume_da_ia(dados), NOMES_DA_REGUA)
    caixa = [filho for filho in (inteira.children or []) if isinstance(filho, html.Details)]
    return html.Div(caixa, className="filtro-regua cus-ia-regua", role="group", **aria(label="Horário da IA"))


def _ia(dados: Leituras, c: CustosDaConta, m: DoMes, faixa: tuple[int, int] | None = None) -> html.Section:
    nome_do_mes = MESES[m.mes.month - 1]
    leitura = ia_na_faixa(dados, faixa) if faixa else dados.ia
    if leitura.estado is not Estado.OK or leitura.valor is None:
        corpo: Any = (
            texto_de_falha(leitura) if leitura.estado is Estado.INDISPONIVEL else html.P(f"Nenhum gasto de IA em {nome_do_mes}.", className="texto-vazio")
        )
        return quadro_do_canvas("Inteligência artificial", None, regua_da_ia(dados, faixa), corpo, [leitura], dados.agora, "cus-quadro")
    g = leitura.valor
    usos = []
    for t in g.modelos:
        preco = PRECOS.get((t.regiao, t.modelo))
        if preco is None or not (t.entrada or t.saida):
            continue
        usos.append((preco, t, t.entrada * preco.entrada / 1_000_000, t.saida * preco.saida / 1_000_000))
    usos.sort(key=lambda u: -(u[2] + u[3]))
    lidos, escritos = sum(u[2] for u in usos), sum(u[3] for u in usos)
    soma = lidos + escritos
    fracao = lidos / soma if soma else 0.0

    rosca = html.Div(
        [
            html.Div(
                html.Div(
                    [html.Span(_pct(lidos, soma), className="cus-rosca-centro"), html.Span("LIDOS", className="cus-rosca-sob")], className="cus-rosca-miolo"
                ),
                className="cus-rosca cus-rosca-ia",
                style={"background": f"conic-gradient(#114e2f 0 {fracao * 360:.1f}deg, #9b8748 {fracao * 360:.1f}deg 360deg)"},
                role="img",
                **aria(label=f"Custo da IA: {_pct(lidos, soma)} em tokens lidos, {_pct(escritos, soma)} em tokens escritos"),
            ),
            html.Div(
                [
                    html.Span(
                        [html.Span(className="cus-quadradinho", style={"background": "#114e2f"}), "lidos ", html.Strong(_d(lidos), className="cus-mono")]
                    ),
                    html.Span(
                        [html.Span(className="cus-quadradinho", style={"background": "#9b8748"}), "escritos ", html.Strong(_d(escritos), className="cus-mono")]
                    ),
                ],
                className="cus-ia-legenda",
            ),
        ],
        className="cus-ia-caixa cus-ia-rosca",
    )

    por_regiao: dict[str, list[tuple[Preco, float]]] = defaultdict(list)
    for preco, t, lido, escrito in usos:
        por_regiao[t.regiao].append((preco, lido + escrito))
    regioes: list[Any] = [html.Span("POR REGIÃO", className="porapp-rotulo")]
    for regiao, itens in sorted(por_regiao.items(), key=lambda par: -sum(v for _, v in par[1])):
        familias = list(dict.fromkeys(_familia(p) for p, _ in itens))
        texto = familias[0] if len(familias) == 1 else ", ".join(familias[:-1][:2]) + " e " + (familias[-1] if len(familias) <= 3 else "outros")
        v = sum(x for _, x in itens)
        regioes += [
            html.Div([html.Span(f"{REGIOES.get(regiao, regiao)} · {texto}"), html.Strong(_d(v), className="cus-mono")], className="cus-ia-regiao"),
            html.Div(
                html.Div(
                    className="cus-barra-valor",
                    style={"width": f"{100 * v / soma if soma else 0:.1f}%", "background": "#2f6f8f" if regiao == VIRGINIA else VERDE},
                ),
                className="cus-barra",
            ),
        ]
    regiao_box = html.Div(regioes, className="cus-ia-caixa cus-ia-regioes")

    # Por conversa: a IA da região onde a Maria conversava no fim do mês ÷ as conversas do mês.
    regiao_da_maria = modelo_de_conversa(Ambiente.PRODUCAO, min(gasto.ultimo_do_mes(m.mes), dados.agora.date()))[0]
    conversas = conversas_do_mes(dados, m.mes)
    da_regiao = [u for u in usos if u[1].regiao == regiao_da_maria]
    lidos_r, escritos_r = sum(u[2] for u in da_regiao), sum(u[3] for u in da_regiao)
    tokens_l, tokens_e = sum(u[1].entrada for u in da_regiao), sum(u[1].saida for u in da_regiao)
    if conversas:
        valor = _d((lidos_r + escritos_r) / conversas, 4)
        partes = [
            (f"≈ {round(tokens_l / conversas):,} tokens".replace(",", "."), _d(lidos_r / conversas, 4)),
            (f"≈ {round(tokens_e / conversas):,} tokens".replace(",", "."), _d(escritos_r / conversas, 4)),
        ]
        quantas = f"{conversas:,}".replace(",", ".")
        nota = f"IA de {REGIOES[regiao_da_maria]} ÷ {quantas} conversas de {nome_do_mes}; inclui os testes de modelos"
    else:
        valor, partes = "[n]", [("[n]", "[n]"), ("[n]", "[n]")]
        nota = f"conversas de {nome_do_mes}: os logs guardam só 30 dias"
    por_conversa = html.Div(
        [
            html.Span("CUSTO DA IA POR CONVERSA DA MARIA", className="cus-cartao-rotulo"),
            html.Span(valor, className="cus-ia-valor"),
            html.Div(
                [
                    html.Div(
                        [html.Span(rotulo, className="porapp-nota"), html.Strong(tokens, className="cus-mono"), html.Span(custo, className="cus-mono-nota")]
                    )
                    for rotulo, (tokens, custo) in zip(("lidos por conversa", "escritos por conversa"), partes, strict=True)
                ],
                className="cus-ia-partes",
            ),
            html.Span(nota, className="cus-rosca-nota"),
        ],
        className="cus-ia-caixa cus-ia-conversa",
    )
    if faixa:
        por_conversa = html.Div(
            [
                html.Span("CUSTO DA IA POR CONVERSA DA MARIA", className="cus-cartao-rotulo"),
                html.P("Só no dia todo: as conversas são contadas no dia inteiro, e não por hora.", className="cus-ia-fora"),
            ],
            className="cus-ia-caixa cus-ia-conversa",
        )

    maior = max((lido + escrito for _, _, lido, escrito in usos), default=0.0) or 1.0
    cabeca = html.Tr([html.Th(t, scope="col") for t in ("MODELO", "REGIÃO", "TOKENS LIDOS", "TOKENS ESCRITOS", "CUSTO LIDO", "CUSTO ESCRITO", "TOTAL")])
    linhas = [
        html.Tr(
            [
                html.Th(preco.nome.split(",")[0], scope="row"),
                html.Td(REGIOES.get(t.regiao, t.regiao), className="cus-tabela-regiao"),
                html.Td(_tokens(t.entrada), className="numero"),
                html.Td(_tokens(t.saida), className="numero"),
                html.Td(_d(lido), className="numero"),
                html.Td(_d(escrito), className="numero"),
                html.Td(
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.Span(style={"width": f"{100 * lido / maior:.1f}%", "background": "#114e2f"}),
                                    html.Span(style={"width": f"{100 * escrito / maior:.1f}%", "background": "#9b8748"}),
                                ],
                                className="cus-tabela-barra",
                                **aria(hidden="true"),
                            ),
                            html.Strong(_d(lido + escrito), className="cus-mono"),
                        ],
                        className="cus-tabela-total",
                    )
                ),
            ]
        )
        for preco, t, lido, escrito in usos
    ]
    corpo = [
        html.Div([rosca, regiao_box, por_conversa], className="cus-ia-linha"),
        html.Div(html.Table([html.Thead(cabeca), html.Tbody(linhas)], className="cus-tabela"), className="cus-rolavel"),
    ]
    faltam = sem_preco(g)
    if faltam:
        nomes = [peca for i, f in enumerate(faltam) for peca in ([", "] if i else []) + [html.Code(f)]]
        corpo.append(html.P(["Fora do total, sem preço na tabela do Visor: ", *nomes, "."], className="texto-aviso"))
    if not _etiquetado(c, m.mes):
        corpo.append(
            html.Span(
                "Cada aplicação vai aparecer separada quando os recursos tiverem a etiqueta Aplicacao; hoje o custo é da conta inteira.",
                className="porapp-nota",
            )
        )
    faixa_escrita = f", {escrever_faixa(faixa)}, somando todos os dias" if faixa else ""
    sub = html.Span([html.Strong(f"{_d(soma)} em {nome_do_mes}", className="cus-mono"), faixa_escrita])
    direita = html.Div(
        [
            regua_da_ia(dados, faixa),
            html.Span("Amazon Bedrock · tokens lidos = o que a IA recebe · tokens escritos = o que ela responde", className="porapp-nota"),
        ],
        className="cus-ia-direita",
    )
    return quadro_do_canvas("Inteligência artificial", sub, direita, corpo, [leitura, dados.atendimentos], dados.agora, "cus-quadro")


def _etiquetado(c: CustosDaConta, mes: date) -> float:
    """O gasto do mês que já tem a etiqueta Aplicacao."""
    return sum(v for m, etiqueta, v in c.etiquetas if m == mes and etiqueta)


# ── A aba de uma aplicação ────────────────────────────────────────────────


def _da_aplicacao(dados: Leituras, c: CustosDaConta, m: DoMes, app: str) -> list[Any]:
    itens = _atribuido(c, m.mes, app)
    soma = sum(v for _, v, _, _ in itens)
    nome = NOMES[app]
    rotulo_do_mes = m.rotulo.replace(" · MÊS INTEIRO", "")
    tem = bool(itens)
    cartao = html.Div(
        [
            html.Span(f"{nome.upper()} · {rotulo_do_mes}", className="cus-cartao-rotulo"),
            html.Span(_d(soma) if tem else "[n]", className="cus-cartao-valor" + ("" if tem else " cus-vazio")),
            html.Span("já atribuído pelo nome do recurso", className="porapp-nota"),
        ],
        className="cus-cartao cus-cartao-mes",
    )
    parte = _cartao_do_anel(
        _anel(
            soma / m.total if tem and m.total else 0,
            VERDE,
            _pct(soma, m.total) if tem else "[n]",
            "DA CONTA",
            f"{nome}: {_pct(soma, m.total)} da conta já atribuído" if tem else f"{nome}: nada atribuído ainda",
            tracejado=not tem,
        ),
        "PARTE DA CONTA",
        f"{_d(soma) if tem else '[n]'} de {_d(m.total)}",
        "o resto ainda está junto, sem dono",
    )
    etiquetado = _etiquetado(c, m.mes)
    quando = f"{MESES[m.mes.month - 1]} (até {c.ate:%d/%m})" if m.parcial else MESES[m.mes.month - 1]
    if etiquetado < 0.005:
        titulo = "Vazia em todos os recursos"
        texto = f"No Cost Explorer, os {_d(m.total)} de {quando} aparecem todos sem etiqueta. Com ela, esta aba mostra o custo inteiro de cada aplicação."
    else:
        titulo = "Em parte dos recursos"
        texto = f"No Cost Explorer, {_d(etiquetado)} dos {_d(m.total)} de {quando} já têm a etiqueta."
    etiqueta = html.Div(
        [
            html.Span("ETIQUETA APLICACAO", className="cus-etiqueta-rotulo"),
            html.Span(titulo, className="cus-etiqueta-titulo"),
            html.Span(texto, className="cus-etiqueta-texto"),
        ],
        className="cus-cartao cus-cartao-etiqueta",
    )
    if tem:
        maior = max(v for _, v, _, _ in itens)
        conteudo: Any = html.Ul(
            [
                html.Li(
                    [
                        html.Div(
                            [
                                html.Span(["Banco ", html.Code(n[6:])] if n.startswith("Banco ") else n, className="cus-forte"),
                                html.Strong(_d(v), className="cus-mono"),
                            ],
                            className="cus-ia-regiao",
                        ),
                        html.Div(html.Div(className="cus-barra-valor", style={"width": f"{100 * v / maior:.1f}%", "background": cor}), className="cus-barra"),
                        html.Span(como, className="porapp-nota"),
                    ],
                    className="cus-atribuido",
                )
                for n, v, como, cor in itens
            ],
            className="cus-atribuidos",
        )
    else:
        conteudo = html.Div(
            [
                html.Span("Nenhum recurso com o nome desta aplicação", className="cus-forte"),
                html.Span(
                    "O custo dela está dentro dos serviços compartilhados ao lado. Aparece aqui quando os recursos tiverem a etiqueta Aplicacao.",
                    className="porapp-nota",
                ),
            ],
            className="cus-vazio-caixa",
        )
    ja = quadro_do_canvas(
        "Já é desta aplicação",
        "o que já dá para ligar a ela pelo nome do recurso",
        html.Span(_d(soma) if tem else "[n]", className="cus-total"),
        conteudo,
        [dados.custos],
        dados.agora,
        "cus-quadro",
    )
    faltam = ["computacao", "rede", "monitoramento", "seguranca", "impostos", *([] if app == "maria" else ["ia"])]
    falta = quadro_do_canvas(
        "Falta separar",
        "o que ainda está só no custo da conta inteira",
        html.Span("a separar com a etiqueta", className="cus-selo-tracejado"),
        [
            *(
                html.Div(
                    [
                        html.Span(className="cus-quadradinho", style={"background": CATEGORIAS[k].cor}),
                        html.Span(
                            [html.Span(CATEGORIAS[k].nome, className="cus-forte"), html.Span(CATEGORIAS[k].exemplo, className="porapp-nota")],
                            className="cus-falta-nome",
                        ),
                        html.Span("[n]", className="cus-n"),
                    ],
                    className="cus-falta",
                )
                for k in faltam
            ),
            html.Span("Esses serviços são usados por mais de uma aplicação. Sem a etiqueta, não dá para dizer quanto é de cada uma.", className="porapp-nota"),
        ],
        [dados.custos],
        dados.agora,
        "cus-quadro cus-quadro-tracejado",
    )
    return [html.Section([cartao, parte, etiqueta], className="cus-numeros"), html.Div([ja, falta], className="cus-par cus-par-igual")]


# ── A tela ────────────────────────────────────────────────────────────────


def _sem_gasto(dados: Leituras, m: DoMes) -> html.Section:
    c = dados.custos.valor
    if c is not None and m.mes > c.ate:
        texto = f"O Cost Explorer ainda não tem gasto de {MESES[m.mes.month - 1]}: ele chega com cerca de 1 dia de atraso."
    else:
        texto = f"O Cost Explorer não tem gasto da conta em {_nome_do_mes(m.mes)}. Escolha outro mês."
    return html.Section(
        [
            html.Span(f"{MESES[m.mes.month - 1].upper()} DE {m.mes.year}", className="porapp-rotulo"),
            html.H2("Sem gasto registrado neste mês"),
            html.Span(texto, className="porapp-nota"),
        ],
        className="cus-sem-gasto",
    )


def _rodape(dados: Leituras, m: DoMes | None) -> html.Footer:
    if m is None:
        direita = ""
    elif m.parcial:
        direita = (
            f"{MESES[m.mes.month - 1].capitalize()} até {dados.custos.valor.ate:%d/%m}, o último dia que o Cost Explorer já tem." if dados.custos.valor else ""
        )
    else:
        direita = f"Mês fechado, consulta de {dados.custos.lido_em.astimezone(FUSO):%d/%m/%Y}."
    return html.Footer([html.Span("Fonte: Cost Explorer da AWS, gasto sem desconto, por serviço e região."), html.Span(direita)], className="cus-rodape")


def corpo(dados: Leituras, escolha: Escolha, faixa: tuple[int, int] | None = None) -> list[Any]:
    c = dados.custos.valor
    if dados.custos.estado is not Estado.OK or c is None:
        aviso = (
            texto_de_falha(dados.custos)
            if dados.custos.estado is Estado.INDISPONIVEL
            else html.P("O Cost Explorer não devolveu gasto da conta.", className="texto-vazio")
        )
        quadro = quadro_do_canvas("Gasto da conta", None, None, aviso, [dados.custos, dados.orcamento], dados.agora, "cus-quadro")
        return [_abas(escolha, None, dados.mes), quadro, _rodape(dados, None)]
    m = do_mes(c, dados.mes)
    topo: list[Any] = [_abas(escolha, c, m.mes)]
    if m.total < 0.005:
        return [*topo, _sem_gasto(dados, m), _rodape(dados, None)]
    if escolha.app != "todas":
        return [*topo, *_da_aplicacao(dados, c, m, escolha.app), _rodape(dados, m)]
    filtros = _filtros_dos_graficos(escolha, m.mes)
    return [
        *topo,
        filtros,
        _numeros(dados, m, escolha),
        _categorias(m, escolha),
        html.Div([_blocos(dados, m, escolha), _detalhe(dados, m, escolha)], className="cus-par cus-par-blocos"),
        html.Div([_ritmo(dados, m), _doze_meses(dados, c, m, escolha)], className="cus-par cus-par-ritmo"),
        _bancos(dados, c, m),
        _ia(dados, c, m, faixa),
        _rodape(dados, m),
    ]


ID_DA_TENDENCIA = "custos-tend"


def opcoes_da_tendencia(escolha: Escolha) -> list[Any]:
    botoes = [
        html.Button(
            nome,
            id={"tipo": CLIQUE, "o": "tend", "v": chave, "k": "topo"},
            n_clicks=0,
            type="button",
            className="regua-atalho" + (" ativo" if escolha.tend == chave else ""),
            title=DICAS_DA_TENDENCIA[chave],
            **aria(pressed="true" if escolha.tend == chave else "false"),
        )
        for chave, nome in TENDENCIAS.items()
    ]
    return [
        html.Div(botoes, className="regua-atalhos"),
        html.P("Gasto por dia de cada serviço, comparado ao do mês anterior inteiro.", className="regua-dica"),
    ]


def filtro_de_tendencia(escolha: Escolha) -> html.Details:
    return html.Details(
        [
            html.Summary(
                [icone("atividade"), html.Span(TENDENCIAS[escolha.tend], id=f"{ID_DA_TENDENCIA}-rotulo"), icone("abaixo")],
                className="intervalo-botao regua-botao",
                title="Escolher a tendência",
            ),
            html.Div(
                html.Div(opcoes_da_tendencia(escolha), id=f"{ID_DA_TENDENCIA}-miolo", className="regua-miolo cus-tend-miolo"),
                className="intervalo-painel regua-painel",
                role="dialog",
                **aria(label="Escolher a tendência"),
            ),
        ],
        id=f"{ID_DA_TENDENCIA}-caixa",
        className="regua-caixa cus-tend-caixa",
    )


def _pergunta(dados: Leituras) -> str:
    """O texto explicativo do topo (14/12): o que a tela acompanha e o que é fixo nela (o teto)."""
    orcamento = _orcamento(dados)
    tela = "Esta tela acompanha o gasto da conta da AWS: quanto saiu no mês, em quais serviços e para qual aplicação."
    if orcamento is None:
        return f"{tela} Não há teto de gasto cadastrado no orçamento da AWS, por isso a tela não compara o gasto com um limite."
    return (
        f"{tela} O teto de {_d0(orcamento.limite)} é fixo: é o orçamento mensal cadastrado na AWS e só muda se for mudado lá. "
        "Os outros números se atualizam sozinhos."
    )


def layout(app: str | None = None, horas: str | None = None, **_: str) -> html.Div:
    # ?app=email abre a aba da aplicação (o atalho "Custos" da tela de cada aplicação, 01/12);
    # ?horas=14-16 abre o quadro de IA naquela faixa.
    escolha = Escolha(app=app) if app in ORDEM else Escolha()
    faixa = faixa_de_horas(horas)
    dados = ler(escolha)
    return html.Div(
        [
            # Como no canvas (Custos, 01/12): o sobretítulo, o nome e o filtro de mês à direita.
            html.Header(
                [
                    html.Div(
                        html.Div([html.P("GESTÃO · CONTA DA AWS", className="app-sobretitulo"), html.H1("Custos", className="tela-nome")]),
                        className="app-titulo",
                    ),
                    html.Div(
                        [
                            html.Div(
                                [html.P("MÊS", className="tela-filtro-rotulo"), filtro_de_mes(ID_DO_MES, dados.agora, mes_padrao(dados.custos, dados.agora))],
                                className="tela-filtro",
                            ),
                            html.Div([html.P("TENDÊNCIA", className="tela-filtro-rotulo"), filtro_de_tendencia(escolha)], className="tela-filtro"),
                        ],
                        className="cus-filtros-topo",
                    ),
                ],
                className="tela-cabecalho app-cabecalho",
            ),
            html.P(_pergunta(dados), id="custos-pergunta", className="tela-pergunta"),
            dcc.Store(id="custos-escolha", data=escolha.guardar()),
            # A faixa da régua do quadro de IA mora fora do corpo: o corpo é redesenhado a cada volta.
            dcc.Store(id=ID_DAS_HORAS, data=regua.valor(faixa)),
            html.Span(id=f"{ID_DAS_HORAS}-feito", hidden=True),
            html.Div(corpo(dados, escolha, faixa), id="custos-corpo", className="tela-corpo cus-corpo"),
            html.Div(lista_de_fontes(dados.todas(), dados.agora), id="custos-fontes"),
        ],
        className="tela tela-larga tela-porapp",
    )


@callback(
    Output("custos-corpo", "children"),
    Output("custos-fontes", "children"),
    Output("custos-pergunta", "children"),
    Output(f"{ID_DA_TENDENCIA}-rotulo", "children"),
    Output(f"{ID_DA_TENDENCIA}-miolo", "children"),
    Input("relogio", "n_intervals"),
    Input("custos-escolha", "data"),
    Input(ID_DAS_HORAS, "data"),
)
def atualizar(_: int | None, guardado: Any, horas: Any) -> tuple[Any, ...]:
    escolha = Escolha.de(guardado)
    dados = ler(escolha)
    return (
        corpo(dados, escolha, faixa_de_horas(horas if isinstance(horas, str) else None)),
        lista_de_fontes(dados.todas(), dados.agora),
        _pergunta(dados),
        TENDENCIAS[escolha.tend],
        opcoes_da_tendencia(escolha),
    )


# Fecha o quadro da tendência depois da escolha, e com clique fora ou Esc (o <details> é do navegador).
dash.clientside_callback(
    """
    function (_escolha) {
      if (!window.visorTendencia) {
        window.visorTendencia = true;
        document.addEventListener("click", function (ev) {
          var caixa = document.getElementById("custos-tend-caixa");
          if (caixa && caixa.open && !caixa.contains(ev.target)) caixa.removeAttribute("open");
        });
        document.addEventListener("keydown", function (ev) {
          var caixa = document.getElementById("custos-tend-caixa");
          if (ev.key === "Escape" && caixa && caixa.open) { caixa.removeAttribute("open"); var b = caixa.querySelector("summary"); if (b) b.focus(); }
        });
      }
      var caixa = document.getElementById("custos-tend-caixa");
      if (caixa) caixa.removeAttribute("open");
      return window.dash_clientside.no_update;
    }
    """,
    Output(f"{ID_DA_TENDENCIA}-caixa", "className"),
    Input("custos-escolha", "data"),
)


@callback(
    Output("custos-escolha", "data"),
    Input({"tipo": CLIQUE, "o": ALL, "v": ALL, "k": ALL}, "n_clicks"),
    Input(f"{ID_DO_MES}-mes", "value"),
    State("custos-escolha", "data"),
    prevent_initial_call=True,
)
def escolher(_cliques: list[Any], mes: str | None, guardado: Any) -> Any:
    gatilho = dash.ctx.triggered_id
    atual = Escolha.de(guardado)
    if gatilho == f"{ID_DO_MES}-mes":
        if not mes or mes == atual.mes:
            raise PreventUpdate
        return atual._replace(mes=mes, clicado=None, cat="todas").guardar()
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    return proxima(atual, gatilho).guardar()
