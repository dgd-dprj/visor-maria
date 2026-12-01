"""Tela Por aplicação: o dia a dia de cada aplicação, na Gestão (canvas, MariaGeral, 30/11).

A Maria tem os números de verdade, de uma leitura só dos logs de produção hora a hora
(dados.maria_por_hora): quantas conversas, como cada uma terminou, em que dias e horas, e o
que pede atenção. Tudo é cortado pelo período de cima e pelo que se clica:

- o dia, no calendário de conversas: é o filtro de dia de todas as telas (a faixa do topo e
  o link com ?dia=);
- o fluxo, a hora do dia, o dia da semana e o motivo, só nesta tela (`Escolha`): os botões
  de fluxo, as barras de hora a hora, o mapa de dia da semana e hora, os motivos e o fluxo
  do atendimento. Clicar de novo no mesmo ponto tira o filtro.

As outras aplicações têm aba própria com o lugar de cada número e a fonte declarada, até
se conectarem ao Visor: nenhum número inventado.
"""

from __future__ import annotations

import base64
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from functools import partial
from html import escape
from typing import Any, NamedTuple

import dash
import plotly.graph_objects as go
from dash import ALL, Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import periodo
from painel.componentes import filtro_de_dia, graficos
from painel.componentes.blocos import aria, icone, lista_de_fontes, nota_de_fonte, quadro, texto_de_falha
from painel.componentes.cabecalho import cabecalho, filtro_de_periodo, registrar_calendario
from painel.componentes.formato import DIAS_DA_SEMANA, MESES, data_curta, numero
from painel.dados import obter_fonte
from painel.dados.fontes import DIAS_DAS_APLICACOES, DIAS_DO_REGISTRO
from painel.dados.modelo import (
    FUSO,
    Ambiente,
    Credencial,
    EnvioDoWhatsapp,
    ErroDaIA,
    Estado,
    Leitura,
    MariaPorHora,
    RecursoDaAplicacao,
    ResumoDoDia,
    SaudeServico,
    nome_do_desfecho,
    nome_do_fluxo,
)
from painel.dados.telas import ler_ja

dash.register_page(__name__, path="/por-aplicacao", name="Por aplicação", order=1, title="Por aplicação · Visor")

TELA = "porapp"
ID_DO_PERIODO = "porapp-periodo"
registrar_calendario(ID_DO_PERIODO)
CLIQUE = "porapp-clique"
SANKEY = "porapp-sankey"
filtro_de_dia.registrar(TELA, "A tela toda passa a ser só daquele dia.", "A credencial do Verde e o mapa da Maria seguem com agora.")

CONCLUIU = "concluiu"
PAROU = "parou"
SEMANA = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
SEMANA_NO_PLURAL = ("segundas", "terças", "quartas", "quintas", "sextas", "sábados", "domingos")
# Abaixo disso, a parte das consultas aceitas pelo Verde pede atenção (a mesma regra da Visão geral).
VERDE_NORMAL = 0.9
CREDENCIAL_PERTO = timedelta(days=14)


# ── As aplicações ────────────────────────────────────────────────────────────


class Outra(NamedTuple):
    """Uma aplicação ainda não conectada: o lugar de cada número e de onde ele virá."""

    nome: str
    sigla: str
    icone: str
    tipos: tuple[str, ...]
    numeros: tuple[tuple[str, str, str], ...]  # (título, unidade, fonte)
    fontes: tuple[str, ...]
    serie: str


MARIA_TIPOS = ("IA generativa", "Conversa com fluxos", "Integrações externas")
OUTRAS = {
    "email": Outra(
        "Email NUDECON",
        "EMAIL NUDECON",
        "carta",
        ("Envio de mensagens", "Integrações externas"),
        (
            ("Casos enviados ao NUDECON", "emails por dia", "logs da Lambda"),
            ("Falhas de envio", "do total enviado", "SES"),
            ("Devolvidos", "do total enviado", "SES"),
            ("Tempo até o envio", "minutos, mediana", "logs da Lambda"),
        ),
        ("logs da Lambda", "SES"),
        "enviados e falhas por dia",
    ),
    "autoriza": Outra(
        "Autoriza Maria",
        "AUTORIZA MARIA",
        "escudo",
        ("Usuários e login", "Integrações externas"),
        (
            ("Logins concluídos", "por dia", "logs do Django"),
            ("Falhas no login", "das tentativas", "logs do Django"),
            ("Tempo do login GOV.BR", "segundos, mediana", "GOV.BR"),
            ("Sistemas atendidos", "com login ativo", "cadastro"),
        ),
        ("logs do Django", "GOV.BR", "cadastro"),
        "logins e falhas por dia",
    ),
    "paineis": Outra(
        "Painéis Analíticos",
        "PAINÉIS ANALÍTICOS",
        "resultado",
        ("Dados e painéis", "Usuários e login"),
        (
            ("Painéis atualizados no dia", "do total de painéis", "BigQuery"),
            ("Atraso da carga", "horas", "BigQuery"),
            ("Acessos aos painéis", "por dia", "logs do Django"),
            ("Painéis com erro", "agora", "BigQuery"),
        ),
        ("BigQuery", "logs do Django"),
        "atualizações e atraso por dia",
    ),
    "coilab": Outra(
        "CoiLab Web",
        "COILAB WEB",
        "certo",
        ("Usuários e login",),
        (
            ("Projetos ativos", "agora", "banco do CoiLab"),
            ("Tarefas no prazo", "das entregues", "banco do CoiLab"),
            ("Entregas no mês", "concluídas", "banco do CoiLab"),
            ("Pessoas ativas", "na semana", "logs de acesso"),
        ),
        ("banco do CoiLab", "logs de acesso"),
        "tarefas entregues por dia",
    ),
}
ORDEM = ("maria", *OUTRAS)

# Onde cada motivo de atendimento humano se decide, na ordem do fluxo do atendimento.
ETAPAS = ("Consulta ao Verde", "Análise do processo", "Pedido do RG", "Número do processo", "Outros motivos")
ETAPA_DO_MOTIVO = {
    "rg_nao_encontrado": "Consulta ao Verde",
    "falha_infra_verde": "Consulta ao Verde",
    "cpf_nao_encontrado": "Consulta ao Verde",
    "origem_processo_nao_suportada": "Análise do processo",
    "dados_pessoa_nao_atendidos": "Análise do processo",
    "processo_nao_vinculado_ao_rg": "Análise do processo",
    "rg_formato_invalido": "Pedido do RG",
    "nome_nao_confirmado": "Pedido do RG",
    "sem_numero_processo": "Número do processo",
}
# O tom de cada motivo: problema do Verde em vermelho, o que a pessoa não tinha em âmbar.
TOM_DO_MOTIVO = {
    "falha_infra_verde": "ruim",
    "rg_nao_encontrado": "atencao",
    "cpf_nao_encontrado": "atencao",
    "rg_formato_invalido": "atencao",
    "nome_nao_confirmado": "atencao",
    "sem_numero_processo": "suave",
}
NOME_CURTO = {CONCLUIU: "Concluiu", PAROU: "Parou de responder"}


def nome_do_motivo(motivo: str) -> str:
    return NOME_CURTO.get(motivo) or nome_do_desfecho(motivo)


# ── O que se escolheu ────────────────────────────────────────────────────────


class Escolha(NamedTuple):
    """A aplicação aberta e os filtros desta tela (o dia fica no filtro de dia)."""

    app: str = "maria"
    fluxo: str | None = None
    hora: int | None = None
    sem: int | None = None
    motivo: str | None = None

    @staticmethod
    def de(guardado: Any) -> Escolha:
        if not isinstance(guardado, dict):
            return Escolha()
        app, fluxo, hora, sem, motivo = (guardado.get(c) for c in Escolha._fields)
        return Escolha(
            app if app in ORDEM else "maria",
            fluxo if isinstance(fluxo, str) and fluxo else None,
            hora if isinstance(hora, int) and 0 <= hora < 24 else None,
            sem if isinstance(sem, int) and 0 <= sem < 7 else None,
            motivo if isinstance(motivo, str) and motivo else None,
        )

    def guardar(self) -> dict[str, Any]:
        return self._asdict()

    @property
    def tem_filtro(self) -> bool:
        return any(v is not None for v in (self.fluxo, self.hora, self.sem, self.motivo))


def _trocar[T](atual: T | None, novo: T) -> T | None:
    """Clicar de novo no mesmo ponto tira o filtro."""
    return None if atual == novo else novo


def proxima(atual: Escolha, gatilho: Any, valor: Any) -> tuple[Escolha, bool]:
    """A escolha depois de um clique, e se o dia escolhido também sai."""
    if not isinstance(gatilho, dict):
        return atual, False
    if gatilho.get("tipo") == SANKEY:
        pontos = (valor or {}).get("points") if isinstance(valor, dict) else None
        ponto = pontos[0] if pontos else {}
        motivo = ponto.get("customdata")
        if not isinstance(motivo, str):
            # Sem o customdata no clique, o nome do nó diz o motivo ("RG não encontrado · 12").
            nome = str(ponto.get("label", "")).split(" · ")[0]
            motivo = next((m for m in [*ETAPA_DO_MOTIVO, CONCLUIU, PAROU] if nome_do_motivo(m) == nome), None)
        return (atual._replace(motivo=_trocar(atual.motivo, motivo)), False) if motivo else (atual, False)
    o, v = gatilho.get("o"), str(gatilho.get("v", ""))
    if o == "app":
        return Escolha(v) if v in ORDEM else atual, False
    if o == "fluxo":
        return atual._replace(fluxo=None if v == "todos" else _trocar(atual.fluxo, v)), False
    if o == "hora" and v.isdigit():
        return atual._replace(hora=_trocar(atual.hora, int(v))), False
    if o == "sem" and v.isdigit():
        return atual._replace(sem=_trocar(atual.sem, int(v))), False
    if o == "celula":
        sem, hora = (int(p) for p in v.split(":"))
        if atual.sem == sem and atual.hora == hora:
            return atual._replace(sem=None, hora=None), False
        return atual._replace(sem=sem, hora=hora), False
    if o == "motivo":
        return atual._replace(motivo=_trocar(atual.motivo, v)), False
    if o == "tirar":
        if v == "tudo":
            return Escolha(atual.app), True
        if v == "dia":
            return atual, True
        sem_ele = {
            "fluxo": atual._replace(fluxo=None),
            "hora": atual._replace(hora=None),
            "sem": atual._replace(sem=None),
            "motivo": atual._replace(motivo=None),
        }
        return sem_ele.get(v, atual), False
    return atual, False


# ── As leituras ──────────────────────────────────────────────────────────────


class Leituras(NamedTuple):
    agora: datetime
    periodo: periodo.Periodo
    horas: Leitura[MariaPorHora]
    credencial: Leitura[Credencial]
    saude: Leitura[SaudeServico]
    hoje: Leitura[ResumoDoDia]
    aplicacoes: Leitura[list[RecursoDaAplicacao]]
    erros_da_ia: Leitura[list[ErroDaIA]]
    whatsapp: Leitura[list[EnvioDoWhatsapp]]
    dia: date | None = None

    def todas(self) -> list[Leitura[Any]]:
        return [self.horas, self.credencial, self.saude, self.hoje, self.aplicacoes, self.erros_da_ia, self.whatsapp]

    def do_mapa(self) -> list[Leitura[Any]]:
        return [self.saude, self.hoje, self.aplicacoes, self.erros_da_ia, self.whatsapp, self.horas]


def ler(escolha: str | None, data: str | None, mes: str | None, dia: date | None = None) -> Leituras:
    agora = datetime.now(FUSO)
    fonte = obter_fonte()
    hoje = agora.date()
    p = Ambiente.PRODUCAO
    horas = ler_ja(partial(fonte.maria_por_hora, p))
    credencial = ler_ja(partial(fonte.credencial, p))
    saude = ler_ja(partial(fonte.saude_servico, p))
    resumo = ler_ja(partial(fonte.resumo_do_dia, p))
    aplicacoes = ler_ja(fonte.aplicacoes_da_dgd)
    erros = ler_ja(partial(fonte.erros_da_ia, p, hoje))
    whatsapp = ler_ja(partial(fonte.envios_do_whatsapp, p, hoje))
    return Leituras(
        agora,
        periodo.montar(escolha or periodo.Escolha.TRINTA_DIAS, data, agora, mes),
        horas.result(),
        credencial.result(),
        saude.result(),
        resumo.result(),
        aplicacoes.result(),
        erros.result(),
        whatsapp.result(),
        dia,
    )


# ── O recorte: o período, o dia e os filtros da tela ─────────────────────────


class Recorte(NamedTuple):
    dias: frozenset[date]
    dia: date | None
    hora: int | None
    sem: int | None

    def passa(self, momento: datetime, *, com_hora: bool = True, com_dia: bool = True) -> bool:
        d = momento.astimezone(FUSO).date()
        if d not in self.dias or (com_dia and self.dia is not None and d != self.dia):
            return False
        if self.sem is not None and d.weekday() != self.sem:
            return False
        return not (com_hora and self.hora is not None and momento.astimezone(FUSO).hour != self.hora)


class Totais(NamedTuple):
    comecaram: int
    terminaram: int
    humano: int
    pararam: int

    @property
    def concluidas(self) -> int:
        return max(self.terminaram - self.humano, 0)


def _recorte(dados: Leituras, escolha: Escolha) -> Recorte:
    return Recorte(frozenset(dados.periodo.dias), dados.dia, escolha.hora, escolha.sem)


def _do_fluxo(fluxo: str, escolha: Escolha) -> bool:
    return escolha.fluxo is None or fluxo == escolha.fluxo


def _totais(valor: MariaPorHora, escolha: Escolha, recorte: Recorte) -> Totais:
    somas = [0, 0, 0, 0]
    for h in valor.fluxos:
        if _do_fluxo(h.fluxo, escolha) and recorte.passa(h.hora):
            for i, n in enumerate((h.comecaram, h.terminaram, h.humano, h.sem_resposta + h.pararam)):
                somas[i] += n
    return Totais(*somas)


def _motivos(valor: MariaPorHora, escolha: Escolha, recorte: Recorte) -> Counter[str]:
    contagem: Counter[str] = Counter()
    for c in valor.motivos:
        if _do_fluxo(c.fluxo, escolha) and recorte.passa(c.hora):
            contagem[c.chave] += c.n
    return contagem


def _verde(valor: MariaPorHora, recorte: Recorte) -> Counter[str]:
    contagem: Counter[str] = Counter()
    for c in valor.verde:
        if recorte.passa(c.hora):
            contagem[c.chave] += c.n
    return contagem


def _base(valor: MariaPorHora, escolha: Escolha) -> dict[datetime, int]:
    """O que o calendário, o hora a hora e o mapa contam em cada hora: as conversas que
    começaram, ou só as do motivo escolhido no fluxo do atendimento."""
    base: dict[datetime, int] = defaultdict(int)
    if escolha.motivo in (None, CONCLUIU, PAROU):
        for h in valor.fluxos:
            if _do_fluxo(h.fluxo, escolha):
                if escolha.motivo is None:
                    base[h.hora] += h.comecaram
                elif escolha.motivo == CONCLUIU:
                    base[h.hora] += max(h.terminaram - h.humano, 0)
                else:
                    base[h.hora] += h.sem_resposta + h.pararam
    else:
        for c in valor.motivos:
            if c.chave == escolha.motivo and _do_fluxo(c.fluxo, escolha):
                base[c.hora] += c.n
    return base


def _por_dia(base: dict[datetime, int]) -> Counter[date]:
    dias: Counter[date] = Counter()
    for hora, n in base.items():
        dias[hora.astimezone(FUSO).date()] += n
    return dias


def _pc(parte: int, total: int) -> int:
    return round(100 * parte / total) if total else 0


def _quando(dados: Leituras, escolha: Escolha) -> str:
    """O recorte em palavras: "20/11 a 26/11, só terças, às 14h"."""
    texto = f"{dados.dia:%d/%m}" if dados.dia else periodo.descrever(dados.periodo)
    if escolha.sem is not None:
        texto += f", só {SEMANA_NO_PLURAL[escolha.sem]}"
    if escolha.hora is not None:
        texto += f", às {escolha.hora:02d}h"
    return texto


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


# ── O topo: abas, fluxos e o que está filtrado ───────────────────────────────


def _abas(escolha: Escolha, atencao: int | None) -> html.Section:
    abas = []
    for chave in ORDEM:
        nome = "Maria" if chave == "maria" else OUTRAS[chave].nome
        nome_do_icone = "conversa" if chave == "maria" else OUTRAS[chave].icone
        dica = "dados reais" if chave == "maria" else "a ler quando conectar"
        abas.append(
            html.Button(
                [icone(nome_do_icone), nome, html.Span(className=f"porapp-ponto porapp-ponto-{'real' if chave == 'maria' else 'falta'}", title=dica)],
                id={"tipo": CLIQUE, "o": "app", "v": chave},
                n_clicks=0,
                className="porapp-aba" + (" escolhido" if escolha.app == chave else ""),
                **aria(pressed="true" if escolha.app == chave else "false"),
            )
        )
    tipos = MARIA_TIPOS if escolha.app == "maria" else OUTRAS[escolha.app].tipos
    selo: Any = None
    if escolha.app == "maria" and atencao is not None:
        selo = html.Span(
            [
                html.Span(className="porapp-selo-ponto"),
                "nada pedindo atenção" if not atencao else f"{atencao} {'ponto' if atencao == 1 else 'pontos'} de atenção",
            ],
            className="porapp-selo" + (" porapp-selo-ok" if not atencao else ""),
        )
    elif escolha.app != "maria":
        selo = html.Span([html.Span(className="porapp-selo-ponto"), "a ler quando conectar"], className="porapp-selo porapp-selo-falta")
    return html.Section(
        [
            html.Div(abas, className="porapp-abas", role="group", **aria(label="Escolher aplicação")),
            html.Div(
                [selo, html.Span("TIPOS", className="porapp-rotulo"), *(html.Span(t, className="porapp-tipo") for t in tipos)],
                className="porapp-tipos",
            ),
        ],
        className="porapp-aplicacao",
        **aria(label="Aplicação"),
    )


def _filtros(dados: Leituras, escolha: Escolha, valor: MariaPorHora | None) -> html.Section:
    por_fluxo: Counter[str] = Counter()
    dias = set(dados.periodo.dias)
    for h in valor.fluxos if valor else ():
        if h.hora.astimezone(FUSO).date() in dias:
            por_fluxo[h.fluxo] += h.comecaram
    botoes = [
        _botao("fluxo", "todos", ["Todos os fluxos ", html.Span(numero(sum(por_fluxo.values())), className="porapp-n")], "porapp-chip", escolha.fluxo is None)
    ]
    botoes += [
        _botao("fluxo", fluxo, [nome_do_fluxo(fluxo), " ", html.Span(numero(n), className="porapp-n")], "porapp-chip", escolha.fluxo == fluxo)
        for fluxo, n in sorted(por_fluxo.items(), key=lambda par: -par[1])
    ]
    tirar: list[tuple[str, str]] = []
    if escolha.motivo:
        tirar.append(("motivo", f"Só: {nome_do_motivo(escolha.motivo)}"))
    if dados.dia:
        tirar.append(("dia", f"Dia {dados.dia:%d/%m}"))
    if escolha.hora is not None:
        tirar.append(("hora", f"Às {escolha.hora:02d}h"))
    if escolha.sem is not None:
        tirar.append(("sem", f"Só {SEMANA_NO_PLURAL[escolha.sem]}"))
    chips = [
        html.Button(
            [texto, icone("fechar")],
            id={"tipo": CLIQUE, "o": "tirar", "v": campo},
            n_clicks=0,
            className="porapp-tirar",
            **aria(label=f"Tirar o filtro: {texto}"),
        )
        for campo, texto in tirar
    ]
    if tirar or escolha.fluxo:
        chips.append(html.Button("Limpar filtros", id={"tipo": CLIQUE, "o": "tirar", "v": "tudo"}, n_clicks=0, className="porapp-limpar"))
    dica = (
        "Clique de novo no mesmo ponto do gráfico, ou no x, para tirar."
        if tirar
        else "Clique num dia, numa hora ou num quadrado do mapa para filtrar a tela toda."
    )
    if escolha.motivo:
        dica = f"O calendário, o hora a hora e o mapa mostram só: {nome_do_motivo(escolha.motivo)}. {dica}"
    return html.Section(
        [
            html.Div([html.Span("FLUXO", className="porapp-rotulo"), *botoes], className="porapp-linha"),
            html.Div(
                [
                    html.Span("VENDO", className="porapp-rotulo"),
                    html.Strong(periodo.descrever(dados.periodo)),
                    *chips,
                    html.Span(dica, className="porapp-dica"),
                ],
                className="porapp-linha",
            ),
        ],
        className="porapp-filtros",
        **aria(label="Filtros dos gráficos"),
    )


# ── Os quatro medidores ──────────────────────────────────────────────────────


def _medidor(
    titulo: str, valor: str, unidade: str, fracao: float, tom: str, detalhe: str, nota: str, tom_da_nota: str, leituras: list[Leitura[Any]], agora: datetime
) -> html.Div:
    return html.Div(
        [
            html.Div(
                [html.Span(valor, className="porapp-anel-valor"), html.Span(unidade, className="porapp-anel-unidade")],
                className=f"porapp-anel porapp-anel-{tom}",
                style={"--parte": f"{max(0.0, min(fracao, 1.0)):.3f}"},
                role="img",
                **aria(label=f"{titulo}: {valor} ({unidade.lower()})"),
            ),
            html.Div(
                [
                    html.Span(titulo, className="porapp-medidor-titulo"),
                    html.Span(detalhe, className="porapp-medidor-detalhe"),
                    html.Span(nota, className=f"porapp-medidor-nota tom-{tom_da_nota}"),
                    nota_de_fonte(leituras, agora),
                ],
                className="porapp-medidor-texto",
            ),
        ],
        className="porapp-medidor",
    )


def _medidores(dados: Leituras, escolha: Escolha, valor: MariaPorHora, recorte: Recorte, base: dict[datetime, int]) -> html.Section:
    t = _totais(valor, escolha, recorte)
    dias_com_conversa = {h.hora.astimezone(FUSO).date() for h in valor.fluxos if _do_fluxo(h.fluxo, escolha) and recorte.passa(h.hora)}
    media = t.comecaram / max(len(dias_com_conversa), 1)
    por_dia = _por_dia(base) if escolha.motivo is None else _por_dia(_base(valor, escolha._replace(motivo=None)))
    recorde_dia, recorde = max(por_dia.items(), key=lambda par: par[1], default=(None, 0))
    quando = _quando(dados, escolha)
    leitura = [dados.horas]
    conversas = _medidor(
        "CONVERSAS",
        numero(t.comecaram),
        "no recorte",
        media / recorde if recorde else 0.0,
        "bom",
        f"média de {media:.1f} por dia".replace(".", ",") if len(dias_com_conversa) > 1 else f"em {quando}",
        f"recorde: {numero(recorde)} em {recorde_dia:%d/%m}" if recorde_dia else "nenhuma conversa nos 30 dias",
        "suave",
        leitura,
        dados.agora,
    )
    verde = _verde(valor, recorte)
    total_verde = sum(verde.values())
    aceitas = verde["aceitas"] / total_verde if total_verde else 0.0
    verde_ok = aceitas >= VERDE_NORMAL
    consultas = _medidor(
        "VERDE ACEITOU",
        f"{_pc(verde['aceitas'], total_verde)}%" if total_verde else "nenhuma",
        f"{numero(verde['aceitas'])} de {numero(total_verde)}" if total_verde else "consulta",
        aceitas,
        "bom" if verde_ok or not total_verde else "atencao",
        f"{numero(verde['recusadas'])} com a credencial recusada, {numero(verde['outras'])} outras",
        "dentro do normal" if verde_ok or not total_verde else "atenção",
        "bom" if verde_ok or not total_verde else "atencao",
        leitura,
        dados.agora,
    )
    concluidas = _medidor(
        "CONCLUÍDAS NA MARIA",
        f"{_pc(t.concluidas, t.comecaram)}%" if t.comecaram else "nenhuma",
        f"{numero(t.concluidas)} de {numero(t.comecaram)}" if t.comecaram else "conversa",
        t.concluidas / t.comecaram if t.comecaram else 0.0,
        "dourado",
        f"atendimento humano: {_pc(t.humano, t.comecaram)}%",
        f"pararam no meio: {_pc(t.pararam, t.comecaram)}%",
        "suave",
        leitura,
        dados.agora,
    )
    return html.Section([conversas, consultas, concluidas, _medidor_da_credencial(dados)], className="porapp-medidores", **aria(label="Indicadores"))


def _medidor_da_credencial(dados: Leituras) -> html.Div:
    leitura = dados.credencial
    if leitura.estado is not Estado.OK or leitura.valor is None:
        corpo = texto_de_falha(leitura) if leitura.estado is Estado.INDISPONIVEL else html.P("Nenhuma conferência da credencial lida.", className="texto-vazio")
        return html.Div(
            [
                html.Div(
                    [html.Span("CREDENCIAL DO VERDE", className="porapp-medidor-titulo"), corpo, nota_de_fonte([leitura], dados.agora)],
                    className="porapp-medidor-texto",
                )
            ],
            className="porapp-medidor",
        )
    c = leitura.valor
    restam = max((c.valida_ate - dados.agora).days, 0)
    total = max((c.valida_ate - c.emitida_em).days, 1) if c.emitida_em else 30
    perto = c.valida_ate - dados.agora <= CREDENCIAL_PERTO
    return _medidor(
        "CREDENCIAL DO VERDE",
        f"{_pc(restam, total)}%",
        f"{restam} de {total} dias",
        restam / total,
        "atencao" if perto else "dourado",
        f"vale até {data_curta(c.valida_ate)}",
        "agora · renova perto do fim" if not perto else "agora · vence em menos de 14 dias",
        "atencao" if perto else "suave",
        [leitura],
        dados.agora,
    )


# ── O fluxo do atendimento (Sankey) ──────────────────────────────────────────


def _rgba(cor: str, alfa: float) -> str:
    cor = cor.lstrip("#")
    r, g, b = (int(cor[i : i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alfa})"


COR_DO_TOM = {"ruim": "#b3261e", "atencao": "#c98a12", "suave": "#6b756f", "dourado": "#9b8748", "bom": "#114e2f", "outro": "#8a948e"}


def _itens_do_fluxo(motivos: Counter[str], t: Totais) -> list[tuple[str, str, int, str, int]]:
    """(etapa, motivo, conversas, cor, resultado), na ordem do desenho: os motivos de cada etapa,
    do maior para o menor, depois as que pararam e as concluídas. Resultado: 0 atendimento
    humano, 1 pararam no meio, 2 concluída na Maria."""
    itens: list[tuple[str, str, int, str, int]] = []
    for etapa in ETAPAS:
        for motivo, n in sorted(motivos.items(), key=lambda par: -par[1]):
            if n and ETAPA_DO_MOTIVO.get(motivo, "Outros motivos") == etapa:
                itens.append((etapa, motivo, n, COR_DO_TOM.get(TOM_DO_MOTIVO.get(motivo, "dourado"), "#9b8748"), 0))
    if t.pararam:
        itens.append(("No meio da conversa", PAROU, t.pararam, COR_DO_TOM["outro"], 1))
    if t.concluidas:
        itens.append(("Resposta da Maria", CONCLUIU, t.concluidas, COR_DO_TOM["bom"], 2))
    return itens


def _desenho_do_fluxo(motivos: Counter[str], t: Totais, escolha: Escolha) -> html.Div:
    """O fluxo do canvas em três colunas (01/12): onde se decidiu, o que aconteceu e o resultado.
    Cada linha é um motivo, com a altura pela quantidade; a etapa à esquerda e o resultado à
    direita cobrem as linhas que são deles. O motivo do meio é botão: filtra a tela toda."""
    itens = _itens_do_fluxo(motivos, t)
    total = sum(i[2] for i in itens)
    linhas = " ".join(f"minmax(32px, {i[2]}fr)" for i in itens)
    celulas: list[Any] = []
    # As etapas: um bloco por etapa, nas linhas dos motivos dela.
    comeco = 0
    for etapa in dict.fromkeys(i[0] for i in itens):
        n_linhas = sum(1 for i in itens if i[0] == etapa)
        soma = sum(i[2] for i in itens if i[0] == etapa)
        celulas.append(
            html.Div(
                [html.Span(etapa), " ", html.Strong(numero(soma))],
                className="fluxo-etapa",
                style={"gridColumn": "1", "gridRow": f"{comeco + 1} / span {n_linhas}"},
            )
        )
        comeco += n_linhas
    # Os motivos: a faixa que liga à etapa, o botão e a faixa que liga ao resultado.
    for linha, (_, motivo, n, cor, _resultado) in enumerate(itens, start=1):
        faixa = {"gridRow": str(linha), "background": _rgba(cor, 0.22)}
        celulas.append(html.Div(className="fluxo-faixa", style={**faixa, "gridColumn": "2"}))
        celulas.append(
            _botao(
                "motivo",
                motivo,
                [html.Span(nome_do_motivo(motivo)), " ", html.Strong(numero(n))],
                "fluxo-motivo",
                escolha.motivo == motivo,
                f"{nome_do_motivo(motivo)}: {numero(n)} conversas. Clique para ver só este motivo na tela.",
                style={"gridColumn": "3", "gridRow": str(linha), "background": _rgba(cor, 0.22), "borderLeftColor": cor}
                | ({"color": cor} if cor == COR_DO_TOM["ruim"] else {}),
            )
        )
        celulas.append(html.Div(className="fluxo-faixa", style={**faixa, "gridColumn": "4"}))
    # Os resultados: a barra e o número grande, nas linhas dos motivos de cada um.
    for resultado, (nome, cor) in enumerate((("Atendimento humano", "#9b8748"), ("Pararam no meio", "#8a948e"), ("Concluída na Maria", "#114e2f"))):
        deste = [linha for linha, i in enumerate(itens, start=1) if i[4] == resultado]
        if not deste:
            continue
        n = sum(itens[linha - 1][2] for linha in deste)
        vao = f"{deste[0]} / span {len(deste)}"
        celulas.append(html.Div(className="fluxo-barra", style={"gridColumn": "5", "gridRow": vao, "background": cor}))
        celulas.append(
            html.Div(
                [html.Span(nome, className="fluxo-resultado-nome"), html.Span(f"{numero(n)} · {_pc(n, total)}%", className="fluxo-resultado-numero")],
                className="fluxo-resultado",
                style={"gridColumn": "6", "gridRow": vao},
            )
        )
    return html.Div(
        [
            html.Div([html.Span("ONDE SE DECIDIU"), html.Span("O QUE ACONTECEU"), html.Span("RESULTADO")], className="fluxo-colunas", **aria(hidden="true")),
            html.Div(
                celulas,
                className="fluxo-grade",
                # Altura fixa: as linhas em "fr" dividem esta altura pela quantidade de cada motivo.
                style={"gridTemplateRows": linhas, "height": f"{max(380, len(itens) * 36)}px"},
                role="group",
                **aria(label="Fluxo do atendimento: clique num motivo para filtrar"),
            ),
        ],
        className="fluxo-desenho",
    )


def _fluxo_do_atendimento(dados: Leituras, escolha: Escolha, valor: MariaPorHora, recorte: Recorte) -> html.Section:
    t = _totais(valor, escolha, recorte)
    motivos = _motivos(valor, escolha, recorte)
    total = sum(motivos.values()) + t.pararam + t.concluidas
    if not total:
        corpo: Any = html.P("Nenhuma conversa terminou neste recorte.", className="texto-vazio")
    else:
        corpo = [
            html.Div(_desenho_do_fluxo(motivos, t, escolha), className="porapp-rolavel"),
            html.P("Arraste de lado para ver o fluxo inteiro.", className="so-em-tela-estreita porapp-nota"),
            html.P(
                "Motivos contados na hora em que a conversa terminou; concluídas e paradas, na hora em que começou. Clique num motivo para filtrar a tela.",
                className="porapp-nota",
            ),
        ]
    return quadro(
        "Fluxo do atendimento",
        corpo,
        [dados.horas],
        dados.agora,
        lateral=html.Span(f"{numero(total)} terminadas no recorte", className="porapp-total"),
        classe="porapp-quadro porapp-fluxo",
    )


# ── O mapa da Maria ──────────────────────────────────────────────────────────


class No(NamedTuple):
    nome: str
    estado: str  # "ok", "atencao", "erro" ou "sem"
    detalhe: str


# Onde cada parte fica no mapa (x, y numa área de 470 por 380, y de cima para baixo): a
# entrada à esquerda, a Maria no meio, o que ela consulta à direita e embaixo.
ACIMA = frozenset({"WhatsApp"})
POSICAO = {
    "WhatsApp": (85, 85),
    "Tykhe": (100, 235),
    "Maria": (225, 165),
    "Verde": (385, 50),
    "Modelo de IA": (395, 185),
    "Banco": (375, 300),
    "Email NUDECON": (215, 305),
}
FUNDO_DO_TEMA = {"claro": "#ffffff", "escuro": "#111715", "noturno": "#17130d"}


def _nos(dados: Leituras) -> list[No]:
    hoje = dados.agora.date()
    nos: list[No] = []
    zap = dados.whatsapp
    if zap.estado is Estado.INDISPONIVEL:
        nos.append(No("WhatsApp", "sem", "sem leitura"))
    else:
        envios = zap.valor or []
        ok = sum(e.vezes for e in envios if e.evento == "whatsapp_envio_ok")
        falhas = sum(e.vezes for e in envios if e.evento != "whatsapp_envio_ok")
        nos.append(
            No("WhatsApp", "atencao", f"{numero(falhas)} falhas hoje")
            if falhas
            else No("WhatsApp", "ok", f"{numero(ok)} envios hoje")
            if ok
            else No("WhatsApp", "sem", "sem uso hoje")
        )
    if dados.horas.estado is Estado.INDISPONIVEL:
        nos.append(No("Tykhe", "sem", "sem leitura"))
    else:
        hoje_n = sum(h.comecaram for h in (dados.horas.valor.fluxos if dados.horas.valor else ()) if h.hora.astimezone(FUSO).date() == hoje)
        nos.append(No("Tykhe", "ok", f"{numero(hoje_n)} conversas hoje") if hoje_n else No("Tykhe", "sem", "sem uso hoje"))
    saude = dados.saude.valor if dados.saude.estado is Estado.OK else None
    nos.append(
        No("Maria", "sem", "sem leitura")
        if saude is None
        else No("Maria", "ok" if saude.hosts_saudaveis else "erro", "no ar" if saude.hosts_saudaveis else "fora do ar")
    )
    resumo = dados.hoje.valor if dados.hoje.estado is Estado.OK else None
    if resumo is None or not resumo.consultas_verde:
        nos.append(No("Verde", "sem", "sem leitura" if dados.hoje.estado is Estado.INDISPONIVEL else "sem consulta hoje"))
    else:
        pc = _pc(resumo.aceitas_verde, resumo.consultas_verde)
        nos.append(No("Verde", "ok" if resumo.aceitas_verde / resumo.consultas_verde >= VERDE_NORMAL else "atencao", f"{pc}% aceitas"))
    if dados.erros_da_ia.estado is Estado.INDISPONIVEL:
        nos.append(No("Modelo de IA", "sem", "sem leitura"))
    else:
        falhas = sum(e.falhas for e in dados.erros_da_ia.valor or [])
        nos.append(No("Modelo de IA", "atencao" if falhas else "ok", f"{numero(falhas)} falhas hoje"))
    recursos = dados.aplicacoes.valor if dados.aplicacoes.estado is Estado.OK else None
    banco = next((r for r in recursos or [] if r.aplicacao == "maria" and r.tipo == "banco"), None)
    nos.append(No("Banco", "sem", "sem leitura") if banco is None else No("Banco", "ok" if banco.no_ar else "erro", "no ar" if banco.no_ar else "sem métrica"))
    email = next((r for r in recursos or [] if r.aplicacao == "email"), None)
    nos.append(
        No("Email NUDECON", "sem", "sem leitura")
        if email is None
        else No("Email NUDECON", "atencao" if email.erros else "ok", f"{numero(email.erros)} erros em {DIAS_DAS_APLICACOES} dias")
    )
    return nos


# Os desenhos dentro de cada círculo, os mesmos ícones do canvas (traço de 24 por 24).
ICONE_DO_NO = {
    "WhatsApp": "M7.9 20A9 9 0 1 0 4 16.1L2 22Z",
    "Tykhe": "M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7",
    "Verde": "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z",
    "Modelo de IA": "M12 3l1.9 5.8L20 10l-6.1 1.9L12 18l-1.9-6.1L4 10l6.1-1.2z",
    "Banco": "M3 5c0 1.7 4 3 9 3s9-1.3 9-3-4-3-9-3-9 1.3-9 3zM3 5v14c0 1.7 4 3 9 3s9-1.3 9-3V5M3 12c0 1.7 4 3 9 3s9-1.3 9-3",
    "Email NUDECON": "M4 4h16a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM22 6l-10 7L2 6",
}
COR_DO_ESTADO = {"ok": "#114e2f", "atencao": "#c98a12", "erro": "#b3261e", "sem": "#6b756f"}
LETRA = "Archivo, system-ui, sans-serif"
MONO = "JetBrains Mono, ui-monospace, monospace"


def svg_do_mapa(nos: list[No]) -> str:
    """O mapa como desenho vetorial (01/12): cabe inteiro em qualquer largura, como no canvas.
    O gráfico do Plotly que vinha antes travava a proporção e cortava as pontas em caixa estreita."""
    por_nome = {n.nome: n for n in nos}
    partes = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 470 380" font-family="{LETRA}">']
    for a, b in (("WhatsApp", "Tykhe"), ("Tykhe", "Maria"), ("Maria", "Verde"), ("Maria", "Modelo de IA"), ("Maria", "Banco"), ("Maria", "Email NUDECON")):
        (x0, y0), (x1, y1), para = POSICAO[a], POSICAO[b], por_nome[b]
        tracejado = ' stroke-dasharray="6 5"' if para.estado in ("atencao", "erro") else ""
        partes.append(f'<line x1="{x0}" y1="{y0}" x2="{x1}" y2="{y1}" stroke="{COR_DO_ESTADO[para.estado]}" stroke-width="2.5"{tracejado}/>')
    for n in nos:
        x, y = POSICAO[n.nome]
        nome, detalhe = escape(n.nome), escape(n.detalhe)
        if n.nome == "Maria":
            partes.append(f'<circle cx="{x}" cy="{y}" r="44" fill="#114e2f" stroke="#9b8748" stroke-width="4"/>')
            partes.append(f'<text x="{x}" y="{y + 2}" text-anchor="middle" font-size="18" font-weight="700" fill="#ffffff">Maria</text>')
            partes.append(f'<text x="{x}" y="{y + 20}" text-anchor="middle" font-size="12" font-family="{MONO}" fill="#ccc692">{detalhe}</text>')
            continue
        cor = COR_DO_ESTADO[n.estado]
        partes.append(f'<circle cx="{x}" cy="{y}" r="24" fill="#ffffff" stroke="{cor}" stroke-width="2.5"/>')
        partes.append(
            f'<path d="{ICONE_DO_NO[n.nome]}" transform="translate({x - 10.8} {y - 10.8}) scale(0.9)" fill="none" stroke="{cor}" '
            'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
        )
        # O WhatsApp escreve acima: embaixo dele passa a linha até a Tykhe.
        nome_y, detalhe_y = (y - 46, y - 32) if n.nome in ACIMA else (y + 42, y + 56)
        partes.append(f'<text x="{x}" y="{nome_y}" text-anchor="middle" font-size="13" font-weight="700" fill="#1a2b22">{nome}</text>')
        partes.append(f'<text x="{x}" y="{detalhe_y}" text-anchor="middle" font-size="11" font-family="{MONO}" fill="{cor}">{detalhe}</text>')
    partes.append("</svg>")
    return "".join(partes)


def _mapa(dados: Leituras, tema: str | None) -> html.Section:
    nos = _nos(dados)
    descricao = "Mapa das partes da Maria: " + "; ".join(f"{n.nome}, {n.detalhe}" for n in nos)
    legenda = html.Div(
        [
            html.Span([html.Span(className=f"porapp-bolinha porapp-{e}"), t])
            for e, t in (("ok", "funciona"), ("atencao", "atenção"), ("erro", "fora"), ("sem", "sem uso ou sem leitura"))
        ],
        className="porapp-legenda",
    )
    imagem = "data:image/svg+xml;base64," + base64.b64encode(svg_do_mapa(nos).encode()).decode()
    corpo = [html.Img(src=imagem, alt=descricao, className="porapp-mapa"), legenda]
    return quadro("Mapa da Maria", corpo, dados.do_mapa(), dados.agora, lateral="como cada parte está agora", classe="porapp-quadro porapp-mapa-quadro")


# ── Conversas por dia (o calendário: o filtro de dia) ────────────────────────


def _escala(fracao: float) -> int:
    """Cinco tons, do mais claro ao mais escuro."""
    return min(int(fracao * 5), 4) if fracao > 0 else 0


def _dias_do_verde_recusando(valor: MariaPorHora) -> set[date]:
    """Os dias em que o Verde recusou a credencial em mais de 10% das consultas."""
    total: Counter[date] = Counter()
    recusadas: Counter[date] = Counter()
    for c in valor.verde:
        d = c.hora.astimezone(FUSO).date()
        total[d] += c.n
        if c.chave == "recusadas":
            recusadas[d] += c.n
    return {d for d, n in total.items() if n and recusadas[d] / n > 0.1}


def _figura_do_calendario(dados: Leituras, por_dia: Counter[date], recusando: set[date], tema: str | None) -> go.Figure:
    c = graficos.cores(tema)
    dourado = c.get("dourado", c["rosa"])
    hoje = dados.agora.date()
    primeiro = hoje - timedelta(days=DIAS_DO_REGISTRO - 1)
    segunda = primeiro - timedelta(days=primeiro.weekday())
    periodo_dias = set(dados.periodo.dias)
    dias = [primeiro + timedelta(days=n) for n in range(DIAS_DO_REGISTRO)]
    maior = max((por_dia[d] for d in dias if d in periodo_dias), default=0) or 1
    fundo = FUNDO_DO_TEMA.get(tema or graficos.TEMA_PADRAO, "#ffffff")
    x, y, cores, textos, cores_do_texto, linhas, larguras, datas, dicas = [], [], [], [], [], [], [], [], []
    for d in dias:
        dentro = d in periodo_dias
        n = por_dia[d]
        nivel = _escala(n / maior)
        x.append((d - segunda).days // 7)
        y.append(d.weekday())
        cores.append(_rgba(c["bom"], (0.14, 0.32, 0.55, 0.78, 1.0)[nivel]) if dentro and n else (_rgba(c["outro"], 0.25) if dentro else fundo))
        textos.append(str(n))
        cores_do_texto.append("#ffffff" if dentro and nivel >= 2 else (c["texto"] if dentro else c["suave"]))
        escolhido = d == dados.dia
        linhas.append(dourado if escolhido else c["ruim"] if d in recusando else c["grade"] if not dentro else "rgba(0,0,0,0)")
        larguras.append(3 if escolhido else 2 if d in recusando or not dentro else 0)
        datas.append(d.isoformat())
        fora = "" if dentro else " (fora do período)"
        dicas.append(f"{d:%d/%m}, {DIAS_DA_SEMANA[d.weekday()]}: {numero(n)} conversas{fora}")
    semanas = (hoje - segunda).days // 7 + 1
    figura = go.Figure(
        go.Scatter(
            x=x,
            y=y,
            mode="markers+text",
            text=textos,
            textfont={"color": cores_do_texto, "size": 11, "family": "JetBrains Mono"},
            marker={"symbol": "square", "size": 30, "color": cores, "line": {"color": linhas, "width": larguras}},
            customdata=datas,
            hovertext=dicas,
            hovertemplate="%{hovertext}<extra></extra>",
        )
    )
    figura.update_layout(
        **{**graficos.layout_base(tema), "margin": {"l": 30, "r": 4, "t": 18, "b": 4}},
        height=7 * 34 + 26,
        xaxis={
            "range": [-0.6, semanas - 0.4],
            "tickvals": list(range(semanas)),
            "ticktext": [f"{segunda + timedelta(days=7 * s):%d/%m}" for s in range(semanas)],
            "side": "top",
            "showgrid": False,
            "zeroline": False,
            "fixedrange": True,
            "tickfont": {"family": "JetBrains Mono", "size": 10},
        },
        yaxis={
            "range": [6.6, -0.6],
            "tickvals": list(range(7)),
            "ticktext": list(SEMANA),
            "showgrid": False,
            "zeroline": False,
            "fixedrange": True,
            "tickfont": {"size": 10},
        },
    )
    return figura


def _calendario(dados: Leituras, escolha: Escolha, valor: MariaPorHora, base: dict[datetime, int], tema: str | None) -> html.Section:
    recorte = Recorte(frozenset(dados.periodo.dias), None, escolha.hora, escolha.sem)
    filtrada = {h: n for h, n in base.items() if recorte.passa(h, com_dia=False)}
    por_dia = _por_dia(filtrada)
    total = sum(n for d, n in por_dia.items() if d in set(dados.periodo.dias))
    nota = (
        f"Dia {dados.dia:%d/%m} escolhido: a tela toda mostra só ele. Clique de novo para tirar."
        if dados.dia
        else f"Clique num dia para ver a tela só dele. Os logs guardam {DIAS_DO_REGISTRO} dias."
    )
    corpo = [
        html.P(nota, className="porapp-nota"),
        filtro_de_dia.grafico(TELA, "calendario", _figura_do_calendario(dados, por_dia, _dias_do_verde_recusando(valor), tema), classe="porapp-calendario"),
        html.Div(
            [
                html.Span("menos"),
                *(html.Span(className=f"porapp-escala porapp-escala-{n}") for n in range(5)),
                html.Span("mais"),
                html.Span([html.Span(className="porapp-escala porapp-escala-fora"), "fora do período"], className="porapp-legenda-item"),
                html.Span(
                    [html.Span(className="porapp-escala porapp-escala-verde"), "dias com o Verde recusando a credencial"], className="porapp-legenda-item"
                ),
            ],
            className="porapp-legenda",
        ),
    ]
    return quadro(
        "Conversas por dia",
        corpo,
        [dados.horas],
        dados.agora,
        lateral=html.Span(f"{numero(total)} no período", className="porapp-total"),
        classe="porapp-quadro",
    )


# ── Hora a hora ──────────────────────────────────────────────────────────────


def _hora_a_hora(dados: Leituras, escolha: Escolha, base: dict[datetime, int]) -> html.Section:
    recorte = Recorte(frozenset(dados.periodo.dias), dados.dia, escolha.hora, escolha.sem)
    por_hora = [0] * 24
    dias_do_recorte: set[date] = set()
    media = [0.0] * 24
    for h, n in base.items():
        if recorte.passa(h, com_hora=False):
            por_hora[h.hour] += n
            dias_do_recorte.add(h.date())
        if h.date() in recorte.dias:
            media[h.hour] += n
    comparar = dados.dia is not None or escolha.sem is not None
    dias_no_periodo = max(len(recorte.dias), 1)
    media = [m / dias_no_periodo for m in media]
    divisor = max(len(dias_do_recorte), 1) if comparar else 1
    barras = [n / divisor for n in por_hora]
    maior = max([*barras, *(media if comparar else [])], default=0) or 1
    colunas = []
    for i, v in enumerate(barras):
        texto = f"{v:.1f}".replace(".", ",") if comparar else numero(int(v))
        filhos: list[Any] = [html.Span(className="porapp-barra", style={"height": f"{100 * v / maior:.1f}%"})]
        if comparar:
            filhos.append(html.Span(className="porapp-media", style={"bottom": f"{100 * media[i] / maior:.1f}%"}))
        colunas.append(_botao("hora", i, filhos, "porapp-coluna", escolha.hora == i, f"{i:02d}h: {texto} conversas"))
    pico = max(range(24), key=lambda i: por_hora[i])
    nota = (
        f"Hora {escolha.hora:02d}h escolhida: a tela toda mostra só essa hora. Clique de novo para tirar."
        if escolha.hora is not None
        else "Clique numa barra para ver a tela só daquela hora."
    )
    if por_hora[pico]:
        nota += f" Pico: {pico:02d}h."
    legenda = [
        html.Span([html.Span(className="porapp-legenda-barra"), "no dia" if dados.dia else "média por dia escolhido" if comparar else "conversas no período"])
    ]
    if comparar:
        legenda.append(html.Span([html.Span(className="porapp-legenda-media"), "média por dia do período"]))
    corpo = [
        html.Div(
            [
                html.Div(colunas, className="porapp-horas", role="group", **aria(label="Conversas por hora do dia; cada barra filtra a tela")),
                html.Div([html.Span(f"{i:02d}h" if i % 3 == 0 else "") for i in range(24)], className="porapp-horas-rotulos", **aria(hidden="true")),
            ],
            className="porapp-rolavel",
        ),
        html.Div(legenda, className="porapp-legenda"),
        html.P(nota, className="porapp-nota"),
    ]
    sub = _quando(dados, escolha._replace(hora=None))
    return quadro("Hora a hora", corpo, [dados.horas], dados.agora, lateral=sub, classe="porapp-quadro")


# ── Dia da semana e hora ─────────────────────────────────────────────────────


def _semana_e_hora(dados: Leituras, escolha: Escolha, base: dict[datetime, int]) -> html.Section:
    dias = [d for d in dados.periodo.dias if dados.dia is None or d == dados.dia]
    dias_set = set(dias)
    grade = [[0] * 24 for _ in range(7)]
    for h, n in base.items():
        if h.date() in dias_set:
            grade[h.weekday()][h.hour] += n
    maior = max((v for linha in grade for v in linha), default=0) or 1
    titulo = (
        f"Mês e hora · {MESES[dados.periodo.primeiro_dia.month - 1]} de {dados.periodo.primeiro_dia.year}"
        if dados.periodo.escolha is periodo.Escolha.MES
        else "Dia da semana e hora"
    )
    total = sum(map(sum, grade))
    cabeca = [
        html.Span(),
        *(html.Span(f"{i:02d}" if i % 2 == 0 else "", className="porapp-grade-hora") for i in range(24)),
        html.Span("TOTAL", className="porapp-grade-total"),
    ]
    linhas: list[Any] = []
    for w in range(7):
        linhas.append(_botao("sem", w, SEMANA[w], "porapp-grade-dia", escolha.sem == w and escolha.hora is None, f"Só {SEMANA_NO_PLURAL[w]}"))
        for i in range(24):
            v = grade[w][i]
            escolhida = escolha.sem == w and escolha.hora == i
            marcada = (escolha.sem == w and escolha.hora is None) or (escolha.hora == i and escolha.sem is None)
            linhas.append(
                _botao(
                    "celula",
                    f"{w}:{i}",
                    None,
                    f"porapp-celula porapp-escala-{_escala(v / maior) if v else 'zero'}" + (" marcada" if marcada else ""),
                    escolhida,
                    f"{SEMANA_NO_PLURAL[w]} às {i:02d}h: {numero(v)} conversas",
                )
            )
        linhas.append(html.Span(numero(sum(grade[w])), className="porapp-grade-total"))
    pico_w, pico_h = max(((w, i) for w in range(7) for i in range(24)), key=lambda par: grade[par[0]][par[1]])
    if not total:
        corpo: Any = html.P("Nenhuma conversa neste recorte.", className="texto-vazio")
    else:
        corpo = [
            html.Div(html.Div([*cabeca, *linhas], className="porapp-grade"), className="porapp-rolavel"),
            html.Div(
                [
                    html.Span("menos"),
                    *(html.Span(className=f"porapp-escala porapp-escala-{n}") for n in range(5)),
                    html.Span("mais"),
                    html.Span(f"mais movimento: {SEMANA_NO_PLURAL[pico_w]} às {pico_h:02d}h ({numero(grade[pico_w][pico_h])})", className="porapp-pico"),
                ],
                className="porapp-legenda",
            ),
        ]
    lateral = f"{numero(total)} conversas · {dias[0]:%d/%m} a {dias[-1]:%d/%m} · clique para filtrar" if dias else "clique para filtrar"
    return quadro(titulo, corpo, [dados.horas], dados.agora, lateral=lateral, classe="porapp-quadro")


# ── Os maiores motivos ───────────────────────────────────────────────────────


def _maiores_motivos(dados: Leituras, escolha: Escolha, valor: MariaPorHora, recorte: Recorte) -> html.Section:
    motivos = _motivos(valor, escolha, recorte)
    total = sum(motivos.values())
    cartoes: list[Any] = []
    for motivo, n in motivos.most_common(3):
        cheios = round(30 * n / total) if total else 0
        tom = TOM_DO_MOTIVO.get(motivo, "dourado")
        cartoes.append(
            _botao(
                "motivo",
                motivo,
                [
                    html.Span(
                        [html.Span(nome_do_motivo(motivo), className="porapp-motivo-nome"), html.Span(numero(n), className=f"porapp-motivo-n tom-{tom}")],
                        className="porapp-motivo-topo",
                    ),
                    html.Span(
                        [html.Span(className=f"porapp-bloco{' cheio fundo-' + tom if b < cheios else ''}") for b in range(30)],
                        className="porapp-blocos",
                        **aria(hidden="true"),
                    ),
                    html.Span(f"{_pc(n, total)}% das {numero(total)} que foram ao atendimento humano", className="porapp-motivo-pc"),
                ],
                "porapp-motivo",
                escolha.motivo == motivo,
                "Clique para ver só este motivo nos gráficos de dia e hora",
            )
        )
    if not cartoes:
        cartoes = [html.P("Nenhuma ida ao atendimento humano neste recorte.", className="texto-vazio")]
    return quadro(
        "Maiores motivos do atendimento humano",
        html.Div(cartoes, className="porapp-motivos"),
        [dados.horas],
        dados.agora,
        lateral=_quando(dados, escolha),
        classe="porapp-quadro",
    )


# ── As outras aplicações ─────────────────────────────────────────────────────


def _outra(dados: Leituras, chave: str) -> list[Any]:
    app = OUTRAS[chave]
    situacao = html.Section(
        [
            html.Div(
                [
                    html.Span(f"SITUAÇÃO DA {app.sigla}", className="porapp-rotulo"),
                    html.Strong("Ainda não conectada ao Visor"),
                    html.Span("Os números aparecem quando a aplicação mandar os dados declarados na ficha. Até lá, a tela mostra onde cada número vai ficar."),
                ],
                className="porapp-situacao-texto",
            ),
            html.Div([html.Span([icone("camadas"), f], className="porapp-fonte-declarada") for f in app.fontes], className="porapp-fontes-declaradas"),
        ],
        className="porapp-situacao",
        **aria(label="Situação da aplicação"),
    )
    numeros = html.Section(
        [
            html.Div(
                [
                    html.Div(
                        html.Span("[n]", className="porapp-anel-valor"),
                        className="porapp-anel porapp-anel-vazio",
                        role="img",
                        **aria(label=f"{titulo}: a ler quando conectar"),
                    ),
                    html.Div(
                        [
                            html.Span(titulo.upper(), className="porapp-medidor-titulo"),
                            html.Span(unidade, className="porapp-medidor-detalhe"),
                            html.Span(f"fonte: {fonte}", className="porapp-medidor-fonte"),
                        ],
                        className="porapp-medidor-texto",
                    ),
                ],
                className="porapp-medidor porapp-medidor-vazio",
            )
            for titulo, unidade, fonte in app.numeros
        ],
        className="porapp-medidores",
        **aria(label="Indicadores da aplicação"),
    )
    tendencia = html.Section(
        [
            html.Header([html.H2("Tendência"), html.P(app.serie, className="quadro-lateral")], className="quadro-topo"),
            html.Div(
                [html.Strong("a ler quando conectar"), html.Span("mesma área do gráfico da Maria")],
                className="porapp-tendencia-vazia",
                role="img",
                **aria(label="Gráfico ainda não lido: a ler quando conectar"),
            ),
        ],
        className="porapp-tendencia",
    )
    return [situacao, numeros, tendencia]


# ── A tela ───────────────────────────────────────────────────────────────────


def _atencao(dados: Leituras) -> int | None:
    """Quantas partes da Maria pedem atenção agora: as do mapa e a credencial."""
    if all(leitura.estado is Estado.INDISPONIVEL for leitura in dados.do_mapa()):
        return None
    pontos = sum(1 for n in _nos(dados) if n.estado in ("atencao", "erro"))
    c = dados.credencial.valor if dados.credencial.estado is Estado.OK else None
    return pontos + int(c is not None and c.valida_ate - dados.agora <= CREDENCIAL_PERTO)


def corpo(dados: Leituras, escolha: Escolha, tema: str | None = None) -> list[Any]:
    if escolha.app != "maria":
        return [_abas(escolha, None), *_outra(dados, escolha.app)]
    topo = [_abas(escolha, _atencao(dados))]
    leitura = dados.horas
    if leitura.estado is not Estado.OK or leitura.valor is None:
        aviso = (
            texto_de_falha(leitura)
            if leitura.estado is Estado.INDISPONIVEL
            else html.P("Nenhuma conversa nos logs dos últimos 30 dias.", className="texto-vazio")
        )
        return [
            *topo,
            _filtros(dados, escolha, None),
            html.Section([_medidor_da_credencial(dados)], className="porapp-medidores"),
            quadro("Conversas hora a hora", aviso, [leitura], dados.agora, classe="porapp-quadro"),
            _mapa(dados, tema),
            _calendario_vazio(dados, tema),
        ]
    valor = leitura.valor
    recorte = _recorte(dados, escolha)
    base = _base(valor, escolha)
    aviso_dos_logs: list[Any] = []
    if (dados.agora.date() - dados.periodo.primeiro_dia).days >= DIAS_DO_REGISTRO:
        aviso_dos_logs = [html.P(f"O período passa dos {DIAS_DO_REGISTRO} dias que os logs guardam: os números cobrem só esses dias.", className="texto-aviso")]
    return [
        *topo,
        _filtros(dados, escolha, valor),
        *aviso_dos_logs,
        _medidores(dados, escolha, valor, recorte, base),
        html.Div([_fluxo_do_atendimento(dados, escolha, valor, recorte), _mapa(dados, tema)], className="porapp-par porapp-par-largo"),
        html.Div([_calendario(dados, escolha, valor, base, tema), _hora_a_hora(dados, escolha, base)], className="porapp-par"),
        _semana_e_hora(dados, escolha, base),
        _maiores_motivos(dados, escolha, valor, recorte),
    ]


def _calendario_vazio(dados: Leituras, tema: str | None) -> html.Section:
    """Sem a leitura hora a hora, o calendário fica, vazio, para o filtro de dia seguir clicável."""
    vazio = MariaPorHora((), (), ())
    return _calendario(dados, Escolha(), vazio, {}, tema)


def layout(dia: str | None = None, app: str | None = None, **_: str) -> html.Div:
    agora = datetime.now(FUSO)
    escolhido = filtro_de_dia.dia_de(filtro_de_dia.ler(dia, agora))
    escolha = Escolha(app if app in ORDEM else "maria")
    dados = ler(None, None, None, escolhido)
    sigla = "MARIA" if escolha.app == "maria" else OUTRAS[escolha.app].sigla
    return html.Div(
        [
            html.P(f"{sigla} · GESTÃO · POR APLICAÇÃO", className="tela-sobretitulo", id="porapp-sobretitulo"),
            cabecalho(
                "Por aplicação",
                "O dia a dia de cada aplicação: quanto foi usada, como terminou cada atendimento, em que dias e horas, e o que pede atenção. "
                "Clique nos gráficos para filtrar a tela.",
                filtro=filtro_de_periodo(ID_DO_PERIODO, dados.agora, periodo.Escolha.TRINTA_DIAS),
            ),
            filtro_de_dia.armazem(TELA, escolhido),
            filtro_de_dia.faixa(TELA, escolhido),
            dcc.Store(id="porapp-escolha", data=escolha.guardar()),
            html.Div(corpo(dados, escolha), id="porapp-corpo", className="tela-corpo"),
            html.Div(lista_de_fontes(dados.todas(), dados.agora), id="porapp-fontes"),
        ],
        className="tela tela-larga",
    )


@callback(
    Output(f"{ID_DO_PERIODO}-texto", "children"),
    Output(f"{ID_DO_PERIODO}-caixa-da-data", "hidden"),
    Output(f"{ID_DO_PERIODO}-caixa-do-mes", "hidden"),
    Output("porapp-corpo", "children"),
    Output("porapp-fontes", "children"),
    Output("porapp-sobretitulo", "children"),
    Input("relogio", "n_intervals"),
    Input(ID_DO_PERIODO, "value"),
    Input(f"{ID_DO_PERIODO}-data", "value"),
    Input(f"{ID_DO_PERIODO}-mes", "value"),
    Input("tema", "data"),
    filtro_de_dia.entrada(TELA),
    Input("porapp-escolha", "data"),
)
def atualizar(_: int | None, escolha: str | None, data: str | None, mes: str | None, tema: str | None, guardado: Any, da_tela: Any) -> tuple[Any, ...]:
    dados = ler(escolha, data, mes, filtro_de_dia.dia_de(filtro_de_dia.filtro(guardado).quando))
    esta = Escolha.de(da_tela)
    sigla = "MARIA" if esta.app == "maria" else OUTRAS[esta.app].sigla
    return (
        periodo.descrever(dados.periodo),
        escolha != "data",
        escolha != "mes",
        corpo(dados, esta, tema),
        lista_de_fontes(dados.todas(), dados.agora),
        f"{sigla} · GESTÃO · POR APLICAÇÃO",
    )


@callback(
    Output("porapp-escolha", "data"),
    Output({"tipo": filtro_de_dia.ARMAZEM, "tela": TELA}, "data", allow_duplicate=True),
    Input({"tipo": CLIQUE, "o": ALL, "v": ALL}, "n_clicks"),
    Input({"tipo": SANKEY, "n": ALL}, "clickData"),
    State("porapp-escolha", "data"),
    prevent_initial_call=True,
)
def escolher(_cliques: list[Any], _sankey: list[Any], guardado: Any) -> tuple[Any, Any]:
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    # Um botão ou gráfico que acabou de nascer na tela redesenhada também dispara, sem clique.
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    nova, tirar_o_dia = proxima(Escolha.de(guardado), gatilho, valor)
    return nova.guardar(), (None if tirar_o_dia else dash.no_update)
