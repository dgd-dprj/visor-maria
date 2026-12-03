"""Tela Sistema (Técnica), como no canvas (Sistema.dc.html, 03/12): tudo o que faz a Maria
funcionar por baixo, em nove abas, e a linha do tempo do sistema embaixo de todas.

O período (1 h, 24 h, 7 ou 14 dias, ou um mês) vale para os gráficos e as contas; o ambiente,
para o que é de um ambiente (a infraestrutura, o Verde, o banco). As abas Ambientes e Servidores
mostram os três serviços da Maria no ECS lado a lado. Na última hora, os pedaços dos gráficos
são de 5 minutos; em 24 horas, de uma hora; em 7 e 14 dias e no mês, de um dia.

Clicar num pedaço dos gráficos filtra a Visão geral; clicar de novo, ou no x, tira. A saúde de
cada parte e a linha do tempo são de agora e não mudam com ele. Passar o mouse num pedaço mostra
os números dele, sem ida ao servidor.

Quem recebe o WhatsApp sai dos pedidos do CloudFront de cada serviço (em 03/12, São Paulo; a
Virgínia, sem tráfego: o contrário do texto do desenho). O que o Visor não tem permissão de ler
fica marcado em cinza, como no desenho ("[n]", "[data e hora]"): a versão no ar (ECR), a troca
do segredo (CloudTrail), o disco e as cópias do banco (RDS), a falta de memória dos containers,
as cotas, a segurança da conta (GuardDuty, Inspector, Security Hub), a demora do Verde, da IA e
do email, e a Tykhe. Onde o desenho dizia "já liberado", a tela diz "falta a permissão": a
função do Visor (infra/painel/iam.tf) não tem essas leituras. Nada identifica uma conversa.
"""

from __future__ import annotations

import base64
from collections.abc import Callable
from datetime import date, datetime, timedelta
from functools import partial
from typing import Any, NamedTuple

import dash
from dash import ALL, Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel.componentes.blocos import aria, lista_de_fontes, nota_de_fonte
from painel.componentes.cabecalho import filtro_de_ambiente, filtro_de_periodo, registrar_calendario
from painel.componentes.formato import numero, segundos, sem_hifen
from painel.componentes.infraestrutura import estado_agora
from painel.dados import fontes, obter_fonte
from painel.dados.modelo import (
    FUSO,
    LIMITE_DA_CPU,
    LIMITE_DO_CORTE_S,
    Alarme,
    AlertaDeCodigo,
    Ambiente,
    ChamadasAoVerde,
    Credencial,
    Estado,
    EstadoDaParte,
    EstadoDoAlarme,
    GrupoDeLog,
    HoraDaInfra,
    IncidenteDeCredencial,
    Leitura,
    MudancaNaAplicacao,
    Renovacao,
    ServicoNoAr,
)
from painel.dados.telas import ler_ja

dash.register_page(__name__, path="/sistema", name="Sistema", order=3, title="Sistema · Visor Maria")

ID_DO_AMBIENTE = "sistema-ambiente"
ID_DO_PERIODO = "sistema-periodo"
registrar_calendario(ID_DO_PERIODO)
CLIQUE = "sistema-clique"
BOTAO_DA_ABA = "sistema-aba-botao"
PERGUNTA = "Tudo o que faz a Maria funcionar por baixo: onde roda, servidores, banco, serviços de fora, versões, erros, segurança e limites"

# Os períodos do canvas (Filtros com periodo="horas"); o mês vem do calendário ("2026-11").
PERIODOS = (("1h", "1 h"), ("24h", "24 h"), ("7dias", "7 dias"), ("14dias", "14 dias"))
MES = "mes"
MESES = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro")

# As abas do canvas: a chave, o nome e o desenho do ícone (SVG de 24 por 24).
ABAS = (
    ("geral", "Visão geral", "M22 12h-4l-3 9L9 3l-3 9H2"),
    ("ambientes", "Ambientes", "M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zM2 12h20M12 2a15 15 0 0 1 0 20M12 2a15 15 0 0 0 0 20"),
    (
        "servidores",
        "Servidores",
        "M4 3h16a2 2 0 0 1 2 2v4a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2zM4 13h16a2 2 0 0 1 2 2v4a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-4a2 2 0 0 1 2-2z",
    ),
    ("banco", "Banco", "M12 3c4.4 0 8 1.3 8 3s-3.6 3-8 3-8-1.3-8-3 3.6-3 8-3zM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"),
    ("fora", "Serviços de fora", "M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"),
    ("versoes", "Implantações", "M12 2v6M12 22v-6M4.9 4.9l4.2 4.2M14.9 14.9l4.2 4.2M2 12h6M16 12h6"),
    ("erros", "Erros e logs", "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6M9 13h6M9 17h6"),
    ("seguranca", "Segurança", "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"),
    ("cotas", "Cotas e limites", "M12 20a8 8 0 1 0-8-8M12 12l4-4"),
)
NOME_DA_ABA = {chave: nome for chave, nome, _ in ABAS}

# As cores do canvas.
VERDE, DOURADO, AZUL = "#114e2f", "#9b8748", "#2f6f8f"
FALTA = "sis-falta"

# O que cada aba lê, além da linha do tempo (que está em todas).
PRECISA: dict[str, set[str]] = {
    "geral": {"infra", "agora", "alarmes"},
    "ambientes": {"servicos", "credencial:producao", "credencial:release"},
    "servidores": {"servicos", "infra"},
    "banco": {"agora"},
    "fora": {"verde", "infra"},
    "versoes": {"mudancas", "renovacoes", "servicos"},
    "erros": {"verde", "grupos"},
    "seguranca": {"alertas"},
    "cotas": set(),
}
DA_LINHA_DO_TEMPO = {"mudancas", "renovacoes", "incidentes", "servicos"}
DIAS_DA_LINHA_DO_TEMPO = 14


# ── As leituras ──────────────────────────────────────────────────────────────


def janela_de(escolha: str | None, mes: str | None) -> str:
    """O período do filtro como janela de fontes.py: "1h", "24h", "7dias", "14dias" ou "2026-11"."""
    if escolha == MES and mes and fontes.mes_da_janela(mes) is not None:
        return mes
    return escolha if escolha in fontes.JANELAS_DO_SISTEMA else "24h"


class Leituras(NamedTuple):
    agora: datetime
    ambiente: Ambiente
    janela: str
    aba: str
    lidas: dict[str, Leitura[Any]]

    def todas(self) -> list[Leitura[Any]]:
        return list(self.lidas.values())

    def leitura(self, chave: str) -> Leitura[Any] | None:
        return self.lidas.get(chave)

    def valor(self, chave: str) -> Any:
        lida = self.lidas.get(chave)
        return lida.valor if lida is not None and lida.estado is Estado.OK else None

    def falhou(self, chave: str) -> bool:
        lida = self.lidas.get(chave)
        return lida is None or lida.estado is Estado.INDISPONIVEL

    @property
    def horas(self) -> list[HoraDaInfra]:
        return self.valor("infra") or []

    @property
    def servicos(self) -> list[ServicoNoAr]:
        return self.valor("servicos") or []


def ler(ambiente: str | None, janela: str, aba: str) -> Leituras:
    agora = datetime.now(FUSO)
    qual = Ambiente(ambiente) if ambiente in {a.value for a in Ambiente} else Ambiente.PRODUCAO
    aba = aba if aba in NOME_DA_ABA else "geral"
    fonte = obter_fonte()
    chamadas: dict[str, Callable[[], Leitura[Any]]] = {
        "infra": partial(fonte.infra_da_janela, qual, janela),
        "agora": partial(fonte.infra_por_hora, qual),
        "alarmes": fonte.alarmes,
        "servicos": partial(fonte.servicos_no_ar, janela),
        "credencial:producao": partial(fonte.credencial, Ambiente.PRODUCAO),
        "credencial:release": partial(fonte.credencial, Ambiente.RELEASE),
        "verde": partial(fonte.chamadas_ao_verde, qual, janela),
        "mudancas": fonte.mudancas_nas_aplicacoes,
        "renovacoes": fonte.renovacoes,
        "incidentes": fonte.incidentes_de_credencial,
        "grupos": fonte.grupos_de_log,
        "alertas": fonte.alertas_de_codigo,
    }
    quais = [c for c in chamadas if c in PRECISA[aba] | DA_LINHA_DO_TEMPO]
    futuros = {c: ler_ja(chamadas[c]) for c in quais}
    return Leituras(agora, qual, janela, aba, {c: f.result() for c, f in futuros.items()})


# ── Os pedaços dos gráficos ──────────────────────────────────────────────────


class Pedaco(NamedTuple):
    """Um pedaço dos gráficos: 5 minutos, uma hora ou um dia."""

    inicio: datetime
    pedidos: int
    erros: int
    p99: float | None
    cpu: float | None
    memoria: float | None
    fora: int | None
    reinicios: int


def _maior(valores: list[float | None]) -> float | None:
    presentes = [v for v in valores if v is not None]
    return max(presentes) if presentes else None


def _juntar(inicio: datetime, horas: list[HoraDaInfra]) -> Pedaco:
    foras = [h.minutos_fora for h in horas if h.minutos_fora is not None]
    return Pedaco(
        inicio,
        sum(h.pedidos_balanceador for h in horas),
        sum(h.erros_balanceador for h in horas),
        _maior([h.p99 for h in horas]),
        _maior([h.cpu for h in horas]),
        _maior([h.memoria for h in horas]),
        sum(foras) if foras else None,
        sum(h.reinicios for h in horas),
    )


def por_dia(janela: str) -> bool:
    return janela not in ("1h", "24h")


def pedacos(horas: list[HoraDaInfra], janela: str) -> list[Pedaco]:
    if not por_dia(janela):
        return [_juntar(h.hora, [h]) for h in horas]
    dias: dict[date, list[HoraDaInfra]] = {}
    for h in horas:
        dias.setdefault(h.hora.date(), []).append(h)
    return [_juntar(datetime.combine(d, datetime.min.time(), tzinfo=FUSO), hs) for d, hs in dias.items()]


def nome_do_pedaco(p: Pedaco, janela: str, hoje: date) -> str:
    """ "10:25", "13h", "18h de ontem", "02/12"."""
    if janela == "1h":
        return f"{p.inicio:%H:%M}"
    if por_dia(janela):
        return f"{p.inicio:%d/%m}"
    return f"{p.inicio.hour}h" + (" de ontem" if p.inicio.date() < hoje else "")


def quando(p: Pedaco, janela: str, hoje: date) -> str:
    """ "às 13h", "às 10:25", "em 02/12"."""
    return ("em " if por_dia(janela) else "às ") + nome_do_pedaco(p, janela, hoje)


def nome_da_janela(janela: str) -> str:
    """ "última hora", "últimas 24 h", "novembro de 2026"."""
    mes = fontes.mes_da_janela(janela)
    if mes is not None:
        return f"{MESES[mes.month - 1]} de {mes.year}"
    return {"1h": "última hora", "7dias": "últimos 7 dias", "14dias": "últimos 14 dias"}.get(janela, "últimas 24 h")


def em_janela(janela: str) -> str:
    """ "na última hora", "em 24 h", "em novembro de 2026"."""
    if fontes.mes_da_janela(janela) is not None:
        return f"em {nome_da_janela(janela)}"
    return {"1h": "na última hora", "7dias": "em 7 dias", "14dias": "em 14 dias"}.get(janela, "em 24 h")


def descrever_periodo(janela: str, agora: datetime) -> str:
    inicio, fim, _ = fontes.limites_da_janela(janela, agora)
    passo = "de 5 em 5 minutos" if janela == "1h" else "dia a dia" if por_dia(janela) else "hora a hora"
    if fontes.mes_da_janela(janela) is not None:
        ate = " até agora" if fim >= agora else ""
        return f"{nome_da_janela(janela).capitalize()}{ate}, {passo}"
    return f"De {inicio:%d/%m, %H:%M} até agora, {passo}"


def pc(valor: float) -> str:
    """ "3", "0,6": a porcentagem sem o símbolo."""
    return f"{valor:.0f}" if valor >= 1 or valor == 0 else f"{valor:.1f}".replace(".", ",")


# ── O que se escolheu ────────────────────────────────────────────────────────


def escolhido(guardado: Any, janela: str, lista: list[Pedaco]) -> int | None:
    """O índice do pedaço escolhido, se ele é desta janela e ainda está no gráfico."""
    if not isinstance(guardado, dict) or guardado.get("janela") != janela:
        return None
    alvo = guardado.get("pedaco")
    return next((i for i, p in enumerate(lista) if p.inicio.isoformat() == alvo), None)


def proxima(guardado: Any, gatilho: Any, janela: str) -> dict[str, Any]:
    atual = guardado if isinstance(guardado, dict) and guardado.get("janela") == janela else {}
    if not isinstance(gatilho, dict) or gatilho.get("o") != "pedaco":
        return {"janela": janela, "pedaco": None}
    v = str(gatilho.get("v", ""))
    return {"janela": janela, "pedaco": None if atual.get("pedaco") == v else v}


# ── Topo, filtro e abas ──────────────────────────────────────────────────────


def _trilha(aba: str) -> list[Any]:
    partes: list[Any] = []
    for i, nome in enumerate(["Maria", "Técnica", "Sistema", NOME_DA_ABA.get(aba, "Visão geral")]):
        partes += ([" ", html.Span("›", **aria(hidden="true")), " "] if i else []) + [nome]
    return partes


def _grupo(rotulo: str, filtro: Any) -> html.Div:
    return html.Div([html.P(rotulo, className="tela-filtro-rotulo"), filtro], className="tela-filtro flx-grupo")


def _topo(agora: datetime, aba: str) -> html.Div:
    return html.Div(
        [
            html.P(_trilha(aba), id="sistema-trilha", className="flx-trilha"),
            html.Div(
                [
                    _grupo("AMBIENTE", filtro_de_ambiente(ID_DO_AMBIENTE)),
                    _grupo("PERÍODO", filtro_de_periodo(ID_DO_PERIODO, agora, "24h", opcoes=PERIODOS)),
                ],
                className="flx-filtros",
            ),
        ],
        className="flx-topo",
    )


def _filtro(nome: str | None) -> html.Section:
    chips: list[Any] = []
    if nome:
        chips = [
            html.Button(
                [nome, html.Span("×", className="flx-chip-x", **aria(hidden="true"))],
                id={"tipo": CLIQUE, "o": "tirar", "v": "", "k": "x"},
                n_clicks=0,
                className="flx-chip",
                **aria(label="Tirar o filtro do pedaço escolhido"),
            ),
            html.Button("Limpar", id={"tipo": CLIQUE, "o": "tirar", "v": "", "k": "limpar"}, n_clicks=0, className="flx-limpar"),
        ]
    dica = (
        "A aba Visão geral mostra só esse pedaço. Clique de novo no mesmo, ou no x, para tirar."
        if nome
        else "Clique num pedaço dos gráficos para filtrar a aba Visão geral."
    )
    return html.Section(
        [html.Span("FILTRO DOS GRÁFICOS", className="flx-filtro-rotulo"), *chips, html.Span(dica, className="flx-filtro-dica")],
        className="flx-filtro",
        **aria(label="Filtro dos gráficos"),
    )


def _abas(aba: str) -> html.Div:
    """Os ícones são máscaras em painel.css (.sis-icone-*), na cor do texto da aba."""
    botoes = []
    for chave, nome, _ in ABAS:
        ativa = chave == aba
        botoes.append(
            html.Button(
                [html.Span(className=f"icone sis-icone-{chave}", **aria(hidden="true")), nome],
                id={"tipo": BOTAO_DA_ABA, "aba": chave},
                n_clicks=0,
                type="button",
                role="tab",
                className="sis-aba" + (" ativa" if ativa else ""),
                **aria(selected="true" if ativa else "false"),
            )
        )
    return html.Div(botoes, role="tablist", className="sis-abas", **aria(label="Partes do sistema"))


def _imagem(svg: str) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def _falta(texto: str = "[n]") -> html.Span:
    return html.Span(texto, className=FALTA)


def _aviso(leitura: Leitura[Any] | None) -> html.P:
    motivo = leitura.motivo if leitura is not None and leitura.motivo else "A fonte não respondeu."
    return html.P(["Não deu para ler agora. ", motivo], className="texto-aviso")


# ── Os gráficos ──────────────────────────────────────────────────────────────

X0, LARGURA = 40, 730
TEXTO_SVG = 'font-family="Inter, system-ui, sans-serif"'
# Os rótulos por cima das barras e das linhas ganham um contorno branco, para ler sem esforço.
HALO = 'stroke="#ffffff" stroke-width="4" stroke-linejoin="round" paint-order="stroke"'


def _slot(n: int) -> float:
    return (LARGURA - X0) / max(n, 1)


def _marcas(lista: list[Pedaco], janela: str, hoje: date) -> list[tuple[int, str]]:
    """Até cinco rótulos no eixo: o primeiro, o último e três no meio."""
    n = len(lista)
    indices = sorted({0, n // 4, n // 2, 3 * n // 4, n - 1}) if n > 4 else list(range(n))
    rotulos = []
    for i in indices:
        nome = nome_do_pedaco(lista[i], janela, hoje).replace(" de ontem", " ontem" if i == 0 else "")
        if " ontem" in nome and i:
            nome = nome.replace(" ontem", "")
        rotulos.append((i, nome))
    return rotulos


def _eixo_x(lista: list[Pedaco], janela: str, hoje: date, y: int) -> str:
    n, slot = len(lista), _slot(len(lista))
    partes = []
    for i, nome in _marcas(lista, janela, hoje):
        x: float
        if i == 0:
            x, ancora = float(X0), "start"
        elif i == n - 1:
            x, ancora = float(LARGURA - 18), "end"
        else:
            x, ancora = X0 + i * slot + slot / 2, "middle"
        partes.append(f'<text x="{x:.1f}" y="{y}" text-anchor="{ancora}" font-size="11" fill="#55605a" {TEXTO_SVG}>{nome}</text>')
    return "".join(partes)


def _y_do_tempo(s: float) -> float:
    return 200 - min(s, LIMITE_DO_CORTE_S) * 160 / LIMITE_DO_CORTE_S


def desenho_dos_pedidos(lista: list[Pedaco], janela: str, hoje: date, marcado: int | None) -> str:
    slot = _slot(len(lista))
    topo = max((p.pedidos for p in lista), default=0) or 1
    figuras = []
    if marcado is not None:
        figuras.append(
            f'<rect x="{X0 + marcado * slot + 1:.1f}" y="40" width="{max(slot - 2, 2):.1f}" height="160" rx="4" fill="#f5f4e9" stroke="#9b8748" stroke-width="1.5"/>'
        )
    figuras.append('<line x1="40" y1="40" x2="730" y2="40" stroke="#b3261e" stroke-width="1.5" stroke-dasharray="6 5"/>')
    figuras.append(f'<text x="726" y="34" text-anchor="end" font-size="11" font-weight="700" fill="#8c1d18" {TEXTO_SVG}>limite de 30 s</text>')
    figuras.append('<line x1="40" y1="200" x2="730" y2="200" stroke="#e6e9e2"/>')
    largura = max(slot * 0.64, 1.0)
    barras = []
    for i, p in enumerate(lista):
        if not p.pedidos:
            continue
        h = max(p.pedidos * 150 / topo, 1.5)
        x = X0 + i * slot + (slot - largura) / 2
        r = min(3.0, largura / 2, h)
        barras.append(f"M{x:.1f},200v{-(h - r):.1f}q0,{-r:.1f} {r:.1f},{-r:.1f}h{largura - 2 * r:.1f}q{r:.1f},0 {r:.1f},{r:.1f}v{h - r:.1f}z")
    if barras:
        figuras.append(f'<path d="{"".join(barras)}" fill="{VERDE}" opacity="0.85"/>')
    pontos = [(X0 + i * slot + slot / 2, _y_do_tempo(p.p99)) for i, p in enumerate(lista) if p.p99 is not None]
    if len(pontos) > 1:
        figuras.append(
            f'<polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in pontos)}" fill="none" stroke="{DOURADO}" stroke-width="2.5" stroke-linejoin="round"/>'
        )
    ultimo = next((p for p in reversed(lista) if p.p99 is not None), None)
    if ultimo is not None and pontos:
        x, y = pontos[-1]
        figuras.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="#ccc692" stroke="{VERDE}" stroke-width="2"/>')
        ancora, dx = ("end", -10) if x > 400 else ("start", 10)
        figuras.append(
            f'<text x="{x + dx:.1f}" y="{max(y - 12, 54):.1f}" text-anchor="{ancora}" font-size="12" font-weight="700" fill="#7a6a35" {TEXTO_SVG} {HALO}>'
            f"99 em 100 até {segundos(ultimo.p99 or 0)} s</text>"
        )
    figuras.append(_eixo_x(lista, janela, hoje, 222))
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 730 240">{"".join(figuras)}</svg>'


def _y_da_cpu(p: float) -> float:
    return 180 - min(p, 100.0) * 1.6


def desenho_da_cpu(lista: list[Pedaco], janela: str, hoje: date, marcado: int | None) -> str:
    slot = _slot(len(lista))
    figuras = []
    if marcado is not None:
        figuras.append(
            f'<rect x="{X0 + marcado * slot + 1:.1f}" y="20" width="{max(slot - 2, 2):.1f}" height="160" rx="4" fill="#f5f4e9" stroke="#9b8748" stroke-width="1.5"/>'
        )
    y_alerta = _y_da_cpu(LIMITE_DA_CPU)
    figuras.append(f'<line x1="40" y1="{y_alerta:.0f}" x2="730" y2="{y_alerta:.0f}" stroke="#c98a12" stroke-width="1.5" stroke-dasharray="6 5"/>')
    figuras.append(
        f'<text x="726" y="{y_alerta - 6:.0f}" text-anchor="end" font-size="11" font-weight="700" fill="#7a4f00" {TEXTO_SVG}>alerta {LIMITE_DA_CPU:.0f}%</text>'
    )
    figuras.append('<line x1="40" y1="180" x2="730" y2="180" stroke="#e6e9e2"/>')

    def linha(campo: str, cor: str) -> list[tuple[float, float]]:
        pontos = [(X0 + i * slot + slot / 2, _y_da_cpu(getattr(p, campo))) for i, p in enumerate(lista) if getattr(p, campo) is not None]
        if len(pontos) > 1:
            figuras.append(
                f'<polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in pontos)}" fill="none" stroke="{cor}" stroke-width="2.5" stroke-linejoin="round"/>'
            )
        return pontos

    memoria = linha("memoria", AZUL)
    cpu = linha("cpu", VERDE)
    com_cpu = [(i, p) for i, p in enumerate(lista) if p.cpu is not None]
    if com_cpu:
        i, pico = max(com_cpu, key=lambda par: par[1].cpu or 0)
        x, y = X0 + i * slot + slot / 2, _y_da_cpu(pico.cpu or 0)
        figuras.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="#ccc692" stroke="{VERDE}" stroke-width="2"/>')
        texto = f"pico de {pc(pico.cpu or 0)}% {quando(pico, janela, hoje)}" + (" · reinício" if pico.reinicios else "")
        ancora, dx = ("end", -10) if x > 420 else ("start", 12)
        figuras.append(
            f'<text x="{x + dx:.1f}" y="{max(y - 8, 30):.1f}" text-anchor="{ancora}" font-size="12" font-weight="700" fill="{VERDE}" {TEXTO_SVG} {HALO}>{texto}</text>'
        )
    ultimo = lista[-1] if lista else None
    if ultimo is not None and memoria and ultimo.memoria is not None:
        figuras.append(
            f'<text x="726" y="{memoria[-1][1] - 8:.1f}" text-anchor="end" font-size="12" font-weight="700" fill="{AZUL}" {TEXTO_SVG} {HALO}>'
            f"memória {pc(ultimo.memoria)}%</text>"
        )
    if ultimo is not None and cpu and ultimo.cpu is not None:
        y_cpu = min(cpu[-1][1] + 16, 176.0)
        if memoria and abs(y_cpu - (memoria[-1][1] - 8)) < 14:
            y_cpu = min(memoria[-1][1] + 10, 176.0)
        figuras.append(
            f'<text x="726" y="{y_cpu:.1f}" text-anchor="end" font-size="12" font-weight="700" fill="{VERDE}" {TEXTO_SVG} {HALO}>CPU {pc(ultimo.cpu)}%</text>'
        )
    figuras.append(_eixo_x(lista, janela, hoje, 196))
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 730 200">{"".join(figuras)}</svg>'


def _deslocar(fracao: float) -> str:
    if fracao > 0.7:
        return "translateX(calc(-100% - 10px))"
    return "translateX(10px)" if fracao < 0.25 else "translateX(-50%)"


def _tempo(p: Pedaco) -> str:
    return f"{segundos(p.p99)} s" if p.p99 is not None else "sem pedidos"


def _dica(p: Pedaco, janela: str, hoje: date, fracao: float, e_o_escolhido: bool) -> html.Span:
    linhas = [
        ("Pedidos", numero(p.pedidos), VERDE),
        ("99 em 100 até", _tempo(p), "#7a6a35"),
        ("CPU", f"{pc(p.cpu)}%" if p.cpu is not None else "sem ponto", VERDE),
        ("Memória", f"{pc(p.memoria)}%" if p.memoria is not None else "sem ponto", AZUL),
    ]
    alvo = "este dia" if por_dia(janela) else "esta hora" if janela == "24h" else "estes 5 minutos"
    return html.Span(
        [
            html.Span(nome_do_pedaco(p, janela, hoje), className="sis-dica-hora"),
            *[html.Span([nome, html.Strong(v, style={"color": cor})], className="sis-dica-linha") for nome, v, cor in linhas],
            html.Span("escolhido · clique para tirar" if e_o_escolhido else f"clique para ver a aba só de {alvo}", className="sis-dica-nota"),
        ],
        className="sis-dica",
        style={"left": "50%", "transform": _deslocar(fracao)},
        **aria(hidden="true"),
    )


def _zonas(lista: list[Pedaco], janela: str, hoje: date, marcado: int | None, classe: str, clicavel: bool) -> list[Any]:
    slot = _slot(len(lista))
    zonas: list[Any] = []
    for i, p in enumerate(lista):
        esquerda = (X0 + i * slot) / LARGURA * 100
        e_o_escolhido = marcado == i
        rotulo = f"{nome_do_pedaco(p, janela, hoje)}: {numero(p.pedidos)} pedidos, CPU {pc(p.cpu) + '%' if p.cpu is not None else 'sem ponto'}"
        filhos = [_dica(p, janela, hoje, (i + 0.5) / len(lista), e_o_escolhido)]
        estilo = {"left": f"{esquerda:.3f}%", "width": f"{slot / LARGURA * 100:.3f}%"}
        if clicavel:
            zonas.append(
                html.Button(
                    filhos,
                    id={"tipo": CLIQUE, "o": "pedaco", "v": p.inicio.isoformat(), "k": classe},
                    n_clicks=0,
                    type="button",
                    className=f"sis-zona {classe}" + (" escolhido" if e_o_escolhido else ""),
                    style=estilo,
                    **aria(pressed="true" if e_o_escolhido else "false", label=rotulo),
                )
            )
        else:
            zonas.append(html.Span(filhos, className=f"sis-zona {classe}", style=estilo, tabIndex="0", **aria(label=rotulo)))
    return zonas


def grafico_dos_pedidos(lista: list[Pedaco], janela: str, hoje: date, marcado: int | None) -> html.Div:
    pior = _maior([p.p99 for p in lista])
    rotulo = f"Pedidos e o tempo das respostas mais lentas, {nome_da_janela(janela)}" + (f"; no pior, 99 em 100 até {segundos(pior)} s" if pior else "")
    imagem = html.Img(src=_imagem(desenho_dos_pedidos(lista, janela, hoje, marcado)), alt=rotulo, className="sis-grafico-img")
    return html.Div(
        html.Div([imagem, *_zonas(lista, janela, hoje, marcado, "sis-zona-pedidos", True)], className="sis-grafico sis-grafico-pedidos"),
        className="sis-rolavel",
    )


def grafico_da_cpu(lista: list[Pedaco], janela: str, hoje: date, marcado: int | None, clicavel: bool = True) -> html.Div:
    pico = _maior([p.cpu for p in lista])
    rotulo = f"CPU e memória do servidor, {nome_da_janela(janela)}" + (f"; pico de CPU de {pc(pico)}%" if pico is not None else "")
    imagem = html.Img(src=_imagem(desenho_da_cpu(lista, janela, hoje, marcado)), alt=rotulo, className="sis-grafico-img")
    return html.Div(
        html.Div([imagem, *_zonas(lista, janela, hoje, marcado, "sis-zona-cpu", clicavel)], className="sis-grafico sis-grafico-cpu"),
        className="sis-rolavel",
    )


# ── Visão geral ──────────────────────────────────────────────────────────────


def _anel(saudaveis: float | None, desejadas: float | None) -> html.Img:
    if saudaveis is None:
        texto, parte, rotulo = "[n]", 0.0, "Cópias rodando: sem leitura"
    else:
        d = max(desejadas or 1, 1)
        texto, parte, rotulo = f"{saudaveis:.0f}/{d:.0f}", min(saudaveis / d, 1.0), f"{saudaveis:.0f} de {d:.0f} cópias rodando"
    volta = 226.2
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 92 92">'
        '<circle cx="46" cy="46" r="36" fill="none" stroke="#eef0ea" stroke-width="10"/>'
        f'<circle cx="46" cy="46" r="36" fill="none" stroke="{VERDE}" stroke-width="10" stroke-dasharray="{volta * parte:.1f} {volta:.1f}" transform="rotate(-90 46 46)"/>'
        f'<text x="46" y="53" text-anchor="middle" font-size="20" font-weight="800" fill="{VERDE if saudaveis is not None else "#8a928c"}" {TEXTO_SVG}>{texto}</text>'
        "</svg>"
    )
    return html.Img(src=_imagem(svg), alt=rotulo, className="sis-anel")


def _medidor(titulo: str, valor: float | None, nota: str) -> html.Div:
    numero_ = html.Span(f"{pc(valor)}%" if valor is not None else "[n]%", className="sis-cartao-n" + ("" if valor is not None else f" {FALTA}"))
    marca = html.Span(className="sis-medidor-marca", style={"left": f"{min(valor or 0, 100):.1f}%"}) if valor is not None else None
    return html.Div(
        [
            html.Div([html.Span(titulo, className="sis-cartao-titulo"), numero_], className="sis-cartao-topo"),
            html.Div(marca, className="sis-medidor"),
            html.Span(nota, className="sis-cartao-nota"),
        ],
        className="sis-cartao sis-cartao-medidor",
    )


def _ultimo(lista: list[Pedaco], campo: str) -> Pedaco | None:
    return next((p for p in reversed(lista) if getattr(p, campo) is not None), None)


def _cartoes(dados: Leituras, lista: list[Pedaco], marcado: int | None) -> html.Section:
    hoje = dados.agora.date()
    horas = dados.horas
    if dados.falhou("infra"):
        return html.Section(_aviso(dados.leitura("infra")), className="sis-cartoes")
    ultima_hora = next((h for h in reversed(horas) if h.saudaveis is not None), None)
    reinicios = sum(p.reinicios for p in lista)
    com_cpu = [p for p in lista if p.cpu is not None]
    pico = max(com_cpu, key=lambda p: p.cpu or 0) if com_cpu else None
    nota_do_pico = f"pico de {pc(pico.cpu or 0)}% {quando(pico, dados.janela, hoje)}" if pico else "sem ponto de CPU no período"
    memorias = [p.memoria for p in lista if p.memoria is not None]
    if not memorias:
        nota_da_memoria = "sem ponto de memória no período"
    elif max(memorias) - min(memorias) < 3:
        nota_da_memoria = f"estável {em_janela(dados.janela)}"
    else:
        nota_da_memoria = f"entre {pc(min(memorias))}% e {pc(max(memorias))}% {em_janela(dados.janela)}"
    if marcado is not None:
        p = lista[marcado]
        nome = quando(p, dados.janela, hoje)
        cpu = _medidor(f"CPU {nome}", p.cpu, f"alerta em {LIMITE_DA_CPU:.0f}% · {nota_do_pico}")
        memoria = _medidor(f"Memória {nome}", p.memoria, nota_da_memoria)
        titulo_pedidos, pedidos, erros, fora = f"Pedidos {nome}", p.pedidos, p.erros, p.fora
        tempo = f"99 em 100 até {_tempo(p)}"
        nota_das_copias = "situação de agora"
    else:
        cpu_agora, memoria_agora = _ultimo(lista, "cpu"), _ultimo(lista, "memoria")
        cpu = _medidor("CPU agora", cpu_agora.cpu if cpu_agora else None, f"alerta em {LIMITE_DA_CPU:.0f}% · {nota_do_pico}")
        memoria = _medidor("Memória agora", memoria_agora.memoria if memoria_agora else None, nota_da_memoria)
        titulo_pedidos = f"Pedidos {em_janela(dados.janela)}"
        pedidos, erros = sum(p.pedidos for p in lista), sum(p.erros for p in lista)
        foras = [p.fora for p in lista if p.fora is not None]
        fora = sum(foras) if foras else None
        pior = _maior([p.p99 for p in lista])
        tempo = f"99 em 100 até {segundos(pior)} s no pior" if pior is not None else "99 em 100 até: sem pedidos"
        nota_das_copias = (
            f"{reinicios} reinício" if reinicios == 1 else f"{reinicios} reinícios" if reinicios else "nenhum reinício"
        ) + f" {em_janela(dados.janela)}"
    saudaveis = ultima_hora.saudaveis if ultima_hora else None
    desejadas = ultima_hora.desejados if ultima_hora else None
    estado_das_copias = (
        "todas saudáveis" if saudaveis is not None and saudaveis >= (desejadas or 1) else "sem cópia saudável" if saudaveis == 0 else "nem todas saudáveis"
    )
    copias = html.Div(
        [
            _anel(saudaveis, desejadas),
            html.Div(
                [
                    html.Span("Cópias rodando", className="sis-cartao-titulo"),
                    html.Span(estado_das_copias if saudaveis is not None else "sem leitura", className="sis-cartao-forte"),
                    html.Span(nota_das_copias, className="sis-cartao-nota"),
                ],
                className="sis-cartao-coluna",
            ),
        ],
        className="sis-cartao sis-cartao-copias",
    )
    selos = [
        html.Span(f"{numero(erros)} {'erro' if erros == 1 else 'erros'} 5xx", className="sis-selo" + (" sis-selo-ruim" if erros else "")),
        html.Span([f"{numero(fora)}" if fora is not None else _falta(), " min fora do ar"], className="sis-selo" + (" sis-selo-ruim" if fora else "")),
        html.Span(tempo, className="sis-selo sis-selo-dourado"),
    ]
    pedidos_ = html.Div(
        [
            html.Span(titulo_pedidos, className="sis-cartao-titulo"),
            html.Span(numero(pedidos), className="sis-cartao-n sis-cartao-n-grande"),
            html.Div(selos, className="sis-selos"),
        ],
        className="sis-cartao sis-cartao-pedidos",
    )
    return html.Section([copias, cpu, memoria, pedidos_], className="sis-cartoes", **aria(label="Resumo do período"))


def _secao(dados: Leituras, chaves: list[str], filhos: list[Any], classe: str = "sis-quadro-simples") -> html.Section:
    """Um quadro da tela. A fonte e a hora da leitura vão no pé, escondido nas telas do desenho
    (como nas outras); a lista de fontes fica no fim da tela."""
    leituras = [lida for c in chaves if (lida := dados.leitura(c)) is not None]
    if not leituras:
        return html.Section(filhos, className=f"sis-quadro {classe}".strip())
    return html.Section([*filhos, html.Footer(nota_de_fonte(leituras, dados.agora), className="quadro-pe")], className=f"quadro sis-quadro {classe}".strip())


def _quadro(dados: Leituras, titulo: str, sub: str, corpo: list[Any], classe: str = "") -> html.Section:
    return _secao(dados, ["infra"], [html.Div([html.H2(titulo), html.Span(sub, className="sis-sub")], className="sis-quadro-topo"), *corpo], classe)


def _legenda_dos_pedidos(janela: str) -> html.Div:
    pedidos = "pedidos por dia" if por_dia(janela) else "pedidos de 5 em 5 minutos" if janela == "1h" else "pedidos por hora"
    return html.Div(
        [
            html.Span([html.Span(className="sis-cor", style={"background": VERDE}), pedidos], className="sis-legenda-item"),
            html.Span([html.Span(className="sis-traco", style={"background": DOURADO}), "tempo das 1% mais lentas"], className="sis-legenda-item"),
        ],
        className="sis-legenda",
    )


NOME_DO_ESTADO_DA_PARTE = {
    EstadoDaParte.BOM: ("funciona", "sis-ok"),
    EstadoDaParte.ATENCAO: ("atenção", "sis-atencao"),
    EstadoDaParte.RUIM: ("com problema", "sis-ruim"),
    EstadoDaParte.SEM_USO: ("sem uso", "sis-neutro"),
}


def _saude(dados: Leituras, com_filtro: bool) -> html.Aside:
    horas: list[HoraDaInfra] = dados.valor("agora") or []
    linhas: list[tuple[str, str, str]] = []
    if not horas:
        linhas = [(nome, "sem leitura", "sis-neutro") for nome in ("Servidor (ECS)", "Entrada", "Banco", "Verde", "Modelo de IA", "Email NUDECON")]
    else:

        def parte(nome: str, chave: str) -> tuple[str, str, str]:
            estado, _ = estado_agora(chave, horas)
            texto, classe = NOME_DO_ESTADO_DA_PARTE[estado]
            return nome, texto, classe

        banco = next((h for h in reversed(horas) if h.banco_cpu is not None), None)
        nome_do_banco = "Banco"
        if banco is not None:
            nome_do_banco += f" · CPU {pc(banco.banco_cpu or 0)}%"
            if banco.banco_conexoes is not None:
                nome_do_banco += f", {banco.banco_conexoes:.0f} conexões"
        verde = max(horas[-2:], key=lambda h: h.verde_falhas)
        nome_do_verde = (
            f"Verde · {verde.verde_falhas} {'falha' if verde.verde_falhas == 1 else 'falhas'} às {verde.hora.hour}h" if verde.verde_falhas else "Verde"
        )
        email_erros = sum(h.email_erros for h in horas[-2:])
        linhas = [
            parte("Servidor (ECS)", "containers"),
            parte("Entrada", "entrada"),
            parte(nome_do_banco, "banco"),
            parte(nome_do_verde, "verde"),
            parte("Modelo de IA", "ia"),
            ("Email NUDECON", f"{email_erros} {'erro' if email_erros == 1 else 'erros'}", "sis-ruim" if email_erros else "sis-ok"),
        ]
    alarmes: list[Alarme] | None = dados.valor("alarmes")
    if dados.falhou("alarmes"):
        linhas.append(("Alarmes da conta", "sem leitura", "sis-neutro"))
    else:
        do_ambiente = [a for a in alarmes or [] if a.ambiente is dados.ambiente]
        disparados = [a for a in do_ambiente if a.estado is EstadoDoAlarme.DISPARADO]
        if disparados:
            linhas.append(("Alarmes da conta", f"{len(disparados)} {'disparado' if len(disparados) == 1 else 'disparados'}", "sis-ruim"))
        elif do_ambiente:
            linhas.append(("Alarmes da conta", "nenhum disparado", "sis-ok"))
        else:
            # Como no desenho: a conta não tem nenhum alarme do Visor (infra/alertas) criado.
            linhas.append(("Alarmes da conta", "nenhum ligado", "sis-ruim"))
    itens = [html.Li([html.Span(nome), html.Span(f"● {texto}", className=f"sis-saude-estado {classe}")]) for nome, texto, classe in linhas]
    return html.Aside(
        [
            html.Strong("Saúde de cada parte", className="sis-saude-titulo"),
            html.Span("É a situação de agora: não muda com o pedaço escolhido.", className="sis-saude-aviso") if com_filtro else None,
            html.Ul(itens, className="sis-saude-lista"),
        ],
        className="sis-saude",
    )


def aba_geral(dados: Leituras, lista: list[Pedaco], marcado: int | None) -> list[Any]:
    hoje = dados.agora.date()
    sub = nome_da_janela(dados.janela)
    if dados.falhou("infra"):
        corpo_pedidos: list[Any] = [_aviso(dados.leitura("infra"))]
        corpo_cpu: list[Any] = [_aviso(dados.leitura("infra"))]
    elif not lista:
        corpo_pedidos = corpo_cpu = [html.P("Nenhum ponto neste período.", className="texto-vazio")]
    else:
        corpo_pedidos = [grafico_dos_pedidos(lista, dados.janela, hoje, marcado), _legenda_dos_pedidos(dados.janela)]
        corpo_cpu = [
            grafico_da_cpu(lista, dados.janela, hoje, marcado),
            html.P("Passe o mouse num pedaço para ver os valores; clique para ver a aba só dele e clique de novo para tirar.", className="sis-nota"),
        ]
    titulo = "Pedidos por dia e o tempo das respostas mais lentas" if por_dia(dados.janela) else "Pedidos por hora e o tempo das respostas mais lentas"
    if dados.janela == "1h":
        titulo = "Pedidos de 5 em 5 minutos e o tempo das respostas mais lentas"
    return [
        _cartoes(dados, lista, marcado),
        html.Div(
            [_quadro(dados, titulo, f"{sub} · balanceador", corpo_pedidos, "sis-quadro-largo"), _saude(dados, marcado is not None)],
            className="sis-par",
        ),
        _quadro(dados, "CPU e memória do servidor", f"{sub} · ECS", corpo_cpu),
    ]


# ── Ambientes e servidores ───────────────────────────────────────────────────

NOME_DA_REGIAO = {"us-east-1": "Virgínia", "sa-east-1": "São Paulo"}


def _codigo(texto: str) -> html.Code:
    """Um nome técnico com hífen (região, serviço): vai como código, fora da regra do hífen."""
    return html.Code(texto, className="sis-codigo")


def _onde(regiao: str) -> list[Any]:
    return [NOME_DA_REGIAO.get(regiao, ""), " · ", _codigo(regiao)]


def _nome_curto(s: ServicoNoAr) -> str:
    """ "maria-langgraph-pp" na Virgínia (o cluster), "api-prod-sp" e "api-release-sp" em São Paulo."""
    cluster, _, servico = s.servico.partition("/")
    return cluster if servico == "api" else servico


def _subiu(s: ServicoNoAr) -> Any:
    return f"{s.subiu_em:%d/%m, %H:%M}" if s.subiu_em is not None else _falta("[data e hora]")


def _copias(s: ServicoNoAr) -> Any:
    if s.copias is None:
        return [_falta(), " de ", _falta()]
    return f"{s.copias} de {s.desejadas if s.desejadas is not None else '[n]'}"


def _validade(dados: Leituras, s: ServicoNoAr) -> Any:
    # A conferência diária lê o segredo de São Paulo; o da Virgínia é trocado à parte.
    if s.regiao != "sa-east-1":
        return ["vence ", _falta("[data]")]
    credencial: Credencial | None = dados.valor(f"credencial:{s.ambiente.value}")
    return f"vence {credencial.valida_ate:%d/%m}" if credencial is not None else ["vence ", _falta("[data]")]


def _aviso_das_producoes(dados: Leituras) -> html.Div | None:
    producoes = [s for s in dados.servicos if s.ambiente is Ambiente.PRODUCAO]
    if len(producoes) < 2:
        return None
    onde = {s.regiao: NOME_DA_REGIAO.get(s.regiao, s.regiao) for s in producoes}
    recebem = [onde[s.regiao] for s in producoes if s.pedidos]
    paradas = [onde[s.regiao] for s in producoes if not s.pedidos]
    if len(recebem) == 1:
        texto = f"{recebem[0]} recebe o WhatsApp; {paradas[0]} está sem tráfego."
    elif recebem:
        texto = "As duas receberam pedidos " + em_janela(dados.janela) + "."
    else:
        texto = "Nenhuma das duas recebeu pedidos " + em_janela(dados.janela) + "."
    return html.Div(
        [html.Strong("Duas produções no ar."), f" {texto} Quando a credencial do Verde for renovada, as duas precisam receber a nova."],
        className="sis-aviso-amarelo",
    )


def aba_ambientes(dados: Leituras) -> list[Any]:
    if dados.falhou("servicos"):
        return [_aviso(dados.leitura("servicos"))]
    cartoes = []
    for s in dados.servicos:
        if s.ambiente is Ambiente.RELEASE:
            selo, classe = "Testes da equipe", "sis-selo-claro"
        elif s.pedidos:
            selo, classe = "Recebe o WhatsApp", "sis-selo-escuro"
        else:
            selo, classe = "Sem tráfego", "sis-selo-claro"
        campos = [
            ("Serviço", _codigo(_nome_curto(s))),
            ("Versão no ar", _falta("[imagem]")),
            ("Subiu em", _subiu(s)),
            ("Cópias", _copias(s)),
            ("Segredo trocado em", _falta("[data e hora]")),
            ("Credencial do Verde", _validade(dados, s)),
        ]
        cartoes.append(
            html.Article(
                [
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.Strong("Produção" if s.ambiente is Ambiente.PRODUCAO else "Release", className="sis-amb-nome"),
                                    html.Span(_onde(s.regiao)),
                                ],
                                className="sis-amb-titulo",
                            ),
                            html.Span(selo, className=f"sis-amb-selo {classe}"),
                        ],
                        className="sis-amb-topo",
                    ),
                    html.Dl([html.Div([html.Dt(n), html.Dd(v)]) for n, v in campos], className="sis-amb-campos"),
                ],
                className="sis-amb",
            )
        )
    return [x for x in (_aviso_das_producoes(dados), html.Div(cartoes, className="sis-amb-grade")) if x is not None]


def _pc_ou_falta(valor: float | None) -> Any:
    return f"{pc(valor)}%" if valor is not None else [_falta(), "%"]


def aba_servidores(dados: Leituras, lista: list[Pedaco]) -> list[Any]:
    corpo: list[Any]
    if dados.falhou("servicos"):
        corpo = [_aviso(dados.leitura("servicos"))]
    else:
        nomes = {"us-east-1": "Produção"}
        linhas = [
            html.Tr(
                [
                    html.Td(nomes[s.regiao] if s.ambiente is Ambiente.PRODUCAO and s.regiao in nomes else _codigo(_nome_curto(s))),
                    html.Td(_codigo(s.regiao)),
                    html.Td(_copias(s)),
                    html.Td([*([_pc_ou_falta(s.cpu_media)]), " / ", _pc_ou_falta(s.cpu_pico)]),
                    html.Td(_pc_ou_falta(s.memoria_pico)),
                    html.Td(numero(s.reinicios)),
                    html.Td(_falta()),
                ]
            )
            for s in dados.servicos
        ]
        cabeca = ("Serviço", "Região", "Cópias", "CPU média / pico", "Memória pico", "Reinícios", "Sem memória (OOM)")
        corpo = [
            html.Div(
                html.Table([html.Thead(html.Tr([html.Th(c) for c in cabeca])), html.Tbody(linhas)], className="flx-tabela sis-tabela"),
                className="flx-rolagem",
            )
        ]
    hoje = dados.agora.date()
    if dados.falhou("infra"):
        grafico: Any = _aviso(dados.leitura("infra"))
    elif lista:
        grafico = html.Div(
            [
                html.P(
                    f"CPU e memória {'dia a dia' if por_dia(dados.janela) else 'hora a hora'} do ambiente escolhido, com o limite do alerta",
                    className="sis-nota",
                ),
                grafico_da_cpu(lista, dados.janela, hoje, None, clicavel=False),
            ],
            className="sis-caixa-grafico",
        )
    else:
        grafico = html.P("Nenhum ponto neste período.", className="texto-vazio")
    return [_secao(dados, ["servicos", "infra"], [html.H2("Containers de cada serviço", className="sis-h2"), *corpo, grafico])]


# ── Banco, serviços de fora, implantações, erros, segurança e cotas ──────────


def _lista(itens: list[tuple[str, Any]]) -> html.Ul:
    return html.Ul([html.Li([html.Span(n), html.Strong(v)]) for n, v in itens], className="sis-itens")


def aba_banco(dados: Leituras) -> list[Any]:
    horas: list[HoraDaInfra] = dados.valor("agora") or []
    banco = next((h for h in reversed(horas) if h.banco_cpu is not None), None)
    cpu: Any = f"{pc(banco.banco_cpu or 0)}%" if banco is not None else [_falta(), "%"]
    conexoes: Any = f"{banco.banco_conexoes:.0f}" if banco is not None and banco.banco_conexoes is not None else _falta()
    bancos = _secao(
        dados,
        ["agora"],
        [
            html.H2("Bancos (RDS)", className="sis-h2"),
            html.Span("4 instâncias na conta: 3 na Virgínia e 1 em São Paulo", className="sis-sub sis-sub-maior"),
            _aviso(dados.leitura("agora")) if dados.falhou("agora") else None,
            _lista(
                [
                    ("CPU do banco agora", cpu),
                    ("Disco usado", [_falta(), "% de ", _falta(), " GB"]),
                    ("Conexões abertas", conexoes),
                    ("Conversas guardadas", _falta()),
                ]
            ),
        ],
    )
    copias = html.Section(
        [
            html.H2("Cópias de segurança", className="sis-h2"),
            _lista(
                [
                    ("Última cópia da produção", _falta("[data e hora]")),
                    ("Cópias guardadas", _falta()),
                    ("Retenção", [_falta(), " dias"]),
                ]
            ),
            html.Span("rds:DescribeDBSnapshots, falta a permissão", className="sis-sub"),
        ],
        className="sis-quadro sis-quadro-simples",
    )
    return [html.Div([bancos, copias], className="sis-grade-2")]


def aba_fora(dados: Leituras) -> list[Any]:
    verde: ChamadasAoVerde | None = dados.valor("verde")
    horas = dados.horas
    tem_infra = not dados.falhou("infra")
    if verde is not None:
        verde_chamadas: Any = numero(verde.chamadas)
        verde_erros: Any = html.Span(numero(verde.com_erro), className="sis-vermelho" if verde.com_erro else "")
    elif dados.falhou("verde"):
        verde_chamadas, verde_erros = _falta(), _falta()
    else:
        verde_chamadas, verde_erros = "0", "0"

    def soma(campo: str) -> Any:
        return numero(sum(getattr(h, campo) for h in horas)) if tem_infra else _falta()

    linhas = [
        ("Verde", verde_chamadas, verde_erros, "a conversa vai ao atendimento humano"),
        ("Modelo de IA", soma("ia_chamadas"), soma("ia_recusas"), "a triagem por escrita livre para"),
        ("Email (SES)", soma("email_chamadas"), soma("email_erros"), "o NUDECON não recebe o caso"),
        ("Tykhe", _falta(), _falta(), "a mensagem não chega"),
    ]
    cabeca = ("Serviço", "Chamadas", "Com erro", "9 em 10 até", "Se cair")
    tabela = html.Table(
        [
            html.Thead(html.Tr([html.Th(c) for c in cabeca])),
            html.Tbody([html.Tr([html.Td(n), html.Td(c), html.Td(e), html.Td([_falta(), " s"]), html.Td(s)]) for n, c, e, s in linhas]),
        ],
        className="flx-tabela sis-tabela",
    )
    lido = dados.leitura("verde")
    sub = f"{'Produção' if dados.ambiente is Ambiente.PRODUCAO else 'Release'} · {nome_da_janela(dados.janela)}"
    if lido is not None:
        sub += f" · lido às {lido.lido_em.astimezone(FUSO):%H:%M}"
    return [
        _secao(
            dados,
            ["verde", "infra"],
            [html.H2("Serviços de fora", className="sis-h2"), html.Div(tabela, className="flx-rolagem"), html.Span(sub, className="sis-sub")],
        )
    ]


class Acontecimento(NamedTuple):
    momento: datetime | None
    texto: str
    origem: str
    cor: str


DO_AMBIENTE = {Ambiente.PRODUCAO: "a produção", Ambiente.RELEASE: "o release"}
NA_REGIAO = {"us-east-1": "na Virgínia", "sa-east-1": "em São Paulo"}


def _subidas(dados: Leituras) -> list[Acontecimento]:
    return [
        Acontecimento(
            s.subiu_em, f"Container novo no ar: {'produção' if s.ambiente is Ambiente.PRODUCAO else 'release'} {NA_REGIAO[s.regiao]}", "logs do ECS", VERDE
        )
        for s in dados.servicos
        if s.subiu_em is not None
    ]


def _renovacoes(dados: Leituras) -> list[Acontecimento]:
    renovacoes: list[Renovacao] = dados.valor("renovacoes") or []
    return [
        Acontecimento(
            r.momento,
            f"A rotina renovou a credencial do Verde e reiniciou {DO_AMBIENTE[r.ambiente]}"
            + ("" if r.container_novo_no_ar else "; o container novo não subiu"),
            "GitHub Actions",
            "#c98a12",
        )
        for r in renovacoes
    ]


def _publicacoes(dados: Leituras, com_titulo: bool) -> list[Acontecimento]:
    mudancas: list[MudancaNaAplicacao] = dados.valor("mudancas") or []
    return [
        Acontecimento(m.quando, f"PR #{m.numero} entrou na produção" + (f": {sem_hifen(m.titulo)}" if com_titulo else ""), "GitHub", VERDE)
        for m in mudancas
        if m.aplicacao == "Maria"
    ]


def aba_versoes(dados: Leituras) -> list[Any]:
    limite = dados.agora - timedelta(days=fontes.DIAS_DO_REGISTRO)
    acontecimentos = sorted(
        (a for a in [*_publicacoes(dados, True), *_renovacoes(dados), *_subidas(dados)] if a.momento and a.momento >= limite),
        key=lambda a: a.momento or dados.agora,
        reverse=True,
    )[:12]
    itens = [
        html.Li(
            [
                html.Span(f"{a.momento:%d/%m, %H:%M}" if a.momento else "", className="sis-ev-quando"),
                html.Span(a.texto, className="sis-ev-texto"),
                html.Span(a.origem, className="sis-ev-origem"),
            ]
        )
        for a in acontecimentos
    ]
    # O que o Visor não lê, como no desenho: a troca do segredo e a imagem nova.
    itens += [
        html.Li(
            [
                html.Span(_falta("[data e hora]"), className="sis-ev-quando"),
                html.Span(["Segredo trocado · ", _falta("[ambiente]")], className="sis-ev-texto"),
                html.Span("CloudTrail", className="sis-ev-origem"),
            ]
        ),
        html.Li(
            [
                html.Span(_falta("[data]"), className="sis-ev-quando"),
                html.Span(["Imagem nova publicada na produção · ", _falta("[versão]")], className="sis-ev-texto"),
                html.Span("ECS", className="sis-ev-origem"),
            ]
        ),
    ]
    falhas = [dados.leitura(c) for c in ("mudancas", "renovacoes", "servicos") if dados.falhou(c)]
    filhos = [html.H2("Implantações e mudanças", className="sis-h2"), *[_aviso(f) for f in falhas[:1]], html.Ol(itens, className="sis-eventos")]
    return [_secao(dados, ["mudancas", "renovacoes", "servicos"], filhos)]


NOME_DO_GRUPO = {
    "/aws/lambda/maria-email-nudecon": "Email NUDECON",
    "/aws/rds/proxy/maria-chat-prod-proxy": "o proxy do banco de produção",
    "/aws/rds/proxy/maria-chat-sp-proxy": "o proxy do banco de São Paulo",
}


def _juntar_nomes(nomes: list[str]) -> str:
    return nomes[0] if len(nomes) == 1 else ", ".join(nomes[:-1]) + " e " + nomes[-1]


def aba_erros(dados: Leituras) -> list[Any]:
    verde: ChamadasAoVerde | None = dados.valor("verde")
    if dados.falhou("verde"):
        frequentes: Any = _aviso(dados.leitura("verde"))
    elif verde is None or not verde.erros:
        frequentes = html.P(f"Nenhuma consulta ao Verde falhou {em_janela(dados.janela)}.", className="texto-vazio")
    else:
        frequentes = _lista([(f"Verde respondeu {e.status}" if e.status else "O Verde não respondeu", numero(e.vezes)) for e in verde.erros[:3]])
    grupos: list[GrupoDeLog] = dados.valor("grupos") or []
    da_maria = [g for g in grupos if g.nome.startswith("/ecs/") and g.dias is not None]
    sem_prazo = [g for g in grupos if g.dias is None]
    if dados.falhou("grupos"):
        guarda: list[Any] = [_aviso(dados.leitura("grupos"))]
    else:
        dias = min(g.dias or 0 for g in da_maria) if da_maria else None
        guarda = [
            _lista(
                [
                    ("Logs da Maria", f"{dias} dias" if dias is not None else [_falta(), " dias"]),
                    ("Grupos sem prazo para apagar", html.Span(str(len(sem_prazo)), className="sis-marrom" if sem_prazo else "")),
                ]
            ),
            html.Span(
                f"{_juntar_nomes([NOME_DO_GRUPO.get(g.nome, f'um grupo da aplicação {g.aplicacao}') for g in sem_prazo])} {'guarda' if len(sem_prazo) == 1 else 'guardam'} para sempre"
                if sem_prazo
                else "Todos os grupos têm prazo para apagar",
                className="sis-sub",
            ),
        ]
    return [
        html.Div(
            [
                _secao(
                    dados,
                    ["verde"],
                    [
                        html.H2("Erros mais frequentes", className="sis-h2"),
                        frequentes,
                        html.Span("Só contagens de eventos. Nunca o texto de uma conversa.", className="sis-sub"),
                    ],
                ),
                _secao(dados, ["grupos"], [html.H2("Guarda dos logs", className="sis-h2"), *guarda]),
            ],
            className="sis-grade-2",
        )
    ]


ALTOS, MEDIOS = {"critical", "high", "error", "alta", "critica"}, {"medium", "warning", "media"}


def _cartao_seguranca(titulo: str, meio: Any, pe: str, classe: str = "") -> html.Div:
    return html.Div([html.Strong(titulo), meio, html.Span(pe, className="sis-sub")], className=f"sis-seg {classe}".strip())


def aba_seguranca(dados: Leituras) -> list[Any]:
    sem_permissao = html.Span("falta a permissão", className="sis-seg-falta")
    alertas: list[AlertaDeCodigo] | None = dados.valor("alertas")
    if dados.falhou("alertas"):
        codigo: Any = ["Os alertas abertos de cada repositório, por gravidade: ", _falta(), " altos, ", _falta(), " médios. Vem da tela QA de hoje."]
    else:
        lista = alertas or []
        altos = sum(1 for a in lista if a.gravidade.lower() in ALTOS)
        medios = sum(1 for a in lista if a.gravidade.lower() in MEDIOS)
        codigo = f"Os alertas abertos de cada repositório, por gravidade: {altos} {'alto' if altos == 1 else 'altos'}, {medios} {'médio' if medios == 1 else 'médios'}. Vem da tela QA de hoje."
    return [
        html.Div(
            [
                _cartao_seguranca("Vulnerabilidades nas imagens", sem_permissao, "ecr:DescribeImageScanFindings"),
                _cartao_seguranca("Ameaças (GuardDuty)", html.Span("falta a permissão", className="sis-seg-falta"), "guardduty:ListDetectors"),
                _cartao_seguranca("Falhas (Inspector)", html.Span("[n]", className=f"sis-seg-n {FALTA}"), "inspector2:ListFindings, falta a permissão"),
                _cartao_seguranca("Security Hub", html.Span("[estado]", className=f"sis-seg-estado {FALTA}"), "securityhub:DescribeHub, falta a permissão"),
                html.Div([html.Strong("Código (CodeQL e dependências)"), html.Span(codigo, className="sis-seg-texto")], className="sis-seg sis-seg-larga"),
            ],
            className="sis-seg-grade",
        )
    ]


def aba_cotas() -> list[Any]:
    return [
        html.Section(
            [
                html.H2("Cotas e limites perto do teto", className="sis-h2"),
                html.Span("Só aparecem as que passam de 70% do limite da conta", className="sis-sub sis-sub-maior"),
                html.Ul(
                    html.Li(
                        [
                            html.Span([_falta("[cota]"), " · ", _falta("[serviço]")], className="sis-cota-nome"),
                            html.Div(html.Div(className="sis-cota-cheio"), className="sis-cota-trilho"),
                            html.Strong([_falta(), "%"], className="sis-cota-pc"),
                        ]
                    ),
                    className="sis-cotas",
                ),
                html.Span("servicequotas:ListServiceQuotas e GetServiceQuota, falta a permissão", className="sis-sub"),
            ],
            className="sis-quadro sis-quadro-simples",
        )
    ]


# ── A linha do tempo do sistema ──────────────────────────────────────────────


def _incidentes(dados: Leituras) -> list[Acontecimento]:
    incidentes: list[IncidenteDeCredencial] = dados.valor("incidentes") or []
    nome = {Ambiente.PRODUCAO: "na produção", Ambiente.RELEASE: "no release"}
    resultado = []
    for i in incidentes:
        resultado.append(Acontecimento(i.inicio, f"Início do 401 do Verde {nome[i.ambiente]}", "logs", "#b3261e"))
        if i.fim is not None:
            resultado.append(Acontecimento(i.fim, f"Último 401 do Verde {nome[i.ambiente]}; as consultas voltaram", "logs", VERDE))
    return resultado


def linha_do_tempo(dados: Leituras) -> html.Section:
    limite = dados.agora - timedelta(days=DIAS_DA_LINHA_DO_TEMPO)
    acontecimentos = sorted(
        (
            a
            for a in [*_publicacoes(dados, False), *_renovacoes(dados), *_subidas(dados), *_incidentes(dados)]
            if a.momento is not None and limite <= a.momento <= dados.agora
        ),
        key=lambda a: a.momento or dados.agora,
        reverse=True,
    )[:8]
    if acontecimentos:
        corpo: Any = html.Ol(
            [
                html.Li(
                    [
                        html.Span(className="sis-tl-ponto", style={"background": a.cor}),
                        html.Span(f"{a.momento:%d/%m, %H:%M}" if a.momento else "", className="sis-tl-quando"),
                        html.Span(a.texto, className="sis-tl-texto"),
                    ]
                )
                for a in acontecimentos
            ],
            className="sis-tl",
        )
    else:
        corpo = html.P(f"Nada registrado nos últimos {DIAS_DA_LINHA_DO_TEMPO} dias.", className="texto-vazio")
    topo = html.Div(
        [html.H2("Linha do tempo do sistema"), html.Span("aparece em todas as abas · últimos 14 dias · não muda com o pedaço escolhido", className="sis-sub")],
        className="sis-quadro-topo",
    )
    return _secao(dados, sorted(DA_LINHA_DO_TEMPO), [topo, corpo], "sis-linha-do-tempo")


# ── A tela ───────────────────────────────────────────────────────────────────


def corpo(dados: Leituras, guardado: Any) -> list[Any]:
    lista = pedacos(dados.horas, dados.janela)
    marcado = escolhido(guardado, dados.janela, lista)
    nome = f"{'Dia' if por_dia(dados.janela) else 'Hora'} {nome_do_pedaco(lista[marcado], dados.janela, dados.agora.date())}" if marcado is not None else None
    aba = dados.aba
    conteudo: list[Any]
    if aba == "ambientes":
        conteudo = aba_ambientes(dados)
    elif aba == "servidores":
        conteudo = aba_servidores(dados, lista)
    elif aba == "banco":
        conteudo = aba_banco(dados)
    elif aba == "fora":
        conteudo = aba_fora(dados)
    elif aba == "versoes":
        conteudo = aba_versoes(dados)
    elif aba == "erros":
        conteudo = aba_erros(dados)
    elif aba == "seguranca":
        conteudo = aba_seguranca(dados)
    elif aba == "cotas":
        conteudo = aba_cotas()
    else:
        conteudo = aba_geral(dados, lista, marcado)
    return [
        _filtro(nome),
        _abas(aba),
        html.Div(conteudo, className="sis-aba-corpo", role="tabpanel", **aria(label=NOME_DA_ABA[aba])),
        linha_do_tempo(dados),
    ]


def layout(aba: str | None = None, **_: str) -> html.Div:
    """`?aba=ambientes` abre direto numa aba (um link de outra tela, por exemplo)."""
    inicial = aba if aba in NOME_DA_ABA else "geral"
    dados = ler(None, "24h", inicial)
    return html.Div(
        [
            _topo(dados.agora, inicial),
            html.Header([html.H1("Sistema", className="tela-nome"), html.P(PERGUNTA, className="tela-pergunta")], className="flx-cabecalho"),
            dcc.Store(id="sistema-aba", data=inicial),
            dcc.Store(id="sistema-escolha", data={}),
            html.Div(corpo(dados, {}), id="sistema-corpo", className="tela-corpo flx-corpo sis-corpo"),
            html.Div(lista_de_fontes(dados.todas(), dados.agora), id="sistema-fontes"),
        ],
        className="tela tela-larga tela-porapp flx-tela sis-tela",
    )


@callback(
    Output(f"{ID_DO_PERIODO}-texto", "children"),
    Output("sistema-trilha", "children"),
    Output("sistema-corpo", "children"),
    Output("sistema-fontes", "children"),
    Input("relogio", "n_intervals"),
    Input(ID_DO_AMBIENTE, "value"),
    Input(ID_DO_PERIODO, "value"),
    Input(f"{ID_DO_PERIODO}-mes", "value"),
    Input("sistema-aba", "data"),
    Input("sistema-escolha", "data"),
)
def atualizar(_: int | None, ambiente: str | None, escolha: str | None, mes: str | None, aba: str | None, guardado: Any) -> tuple[Any, ...]:
    dados = ler(ambiente, janela_de(escolha, mes), aba or "geral")
    return descrever_periodo(dados.janela, dados.agora), _trilha(dados.aba), corpo(dados, guardado), lista_de_fontes(dados.todas(), dados.agora)


@callback(
    Output("sistema-aba", "data"),
    Input({"tipo": BOTAO_DA_ABA, "aba": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def abrir_aba(_cliques: list[Any]) -> str:
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    # Um botão que acabou de nascer na tela redesenhada também dispara, sem clique.
    if not isinstance(gatilho, dict) or not valor or gatilho.get("aba") not in NOME_DA_ABA:
        raise PreventUpdate
    return str(gatilho["aba"])


@callback(
    Output("sistema-escolha", "data"),
    Input({"tipo": CLIQUE, "o": ALL, "v": ALL, "k": ALL}, "n_clicks"),
    State("sistema-escolha", "data"),
    State(ID_DO_PERIODO, "value"),
    State(f"{ID_DO_PERIODO}-mes", "value"),
    prevent_initial_call=True,
)
def escolher(_cliques: list[Any], guardado: Any, escolha: str | None, mes: str | None) -> Any:
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    return proxima(guardado, gatilho, janela_de(escolha, mes))
