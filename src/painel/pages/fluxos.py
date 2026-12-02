"""Tela Fluxos da Técnica, como no canvas (Fluxos.dc.html, 02/12): onde as conversas travam
e onde o atendimento funciona melhor.

De cima para baixo: o filtro dos gráficos, um cartão por fluxo, até onde as conversas chegam
(o funil), a triagem por escrita livre, a comparação dos fluxos e os problemas de cada um.
As contas das conversas são as da Gestão (componentes/conversas.py, leitura hora a hora), para
os números baterem com Resultados e Desempenho; a triagem, o tempo e os problemas vêm das
leituras de logs da Técnica, no mesmo período. Nada identifica uma conversa (regra 4).

O que se clica, só nesta tela (`Escolha`): o fluxo (cartão ou linha da comparação) e a etapa
do funil. Clicar de novo no mesmo ponto, ou no x do filtro, tira a escolha. O ambiente e o
período ficam no topo, como no desenho; o dia de outra tela chega pelo ?dia=.
"""

from __future__ import annotations

from collections import Counter
from concurrent.futures import Future
from datetime import date, datetime, timedelta
from functools import partial
from typing import Any, NamedTuple

import dash
from dash import ALL, Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import periodo
from painel.componentes import conversas, filtro_de_dia
from painel.componentes.blocos import aria, lista_de_fontes, quadro_do_canvas, texto_de_falha
from painel.componentes.cabecalho import filtro_de_ambiente, filtro_de_periodo, registrar_calendario
from painel.componentes.formato import MESES, numero
from painel.dados import obter_fonte
from painel.dados.modelo import (
    FUSO,
    NOME_DO_AMBIENTE,
    NOME_DO_FLUXO,
    NOME_DO_PROBLEMA,
    NOME_DO_TIPO_DE_CASO,
    Ambiente,
    DuracaoDasConversas,
    Estado,
    Leitura,
    MariaPorHora,
    ProblemaNoDia,
    RodadaDaTriagem,
    SaidaDaTriagem,
    nome_do_fluxo,
)
from painel.dados.telas import ler_ja

dash.register_page(__name__, path="/fluxos", name="Fluxos", order=2, title="Fluxos · Visor Maria")

TELA = "fluxos"
ID_DO_AMBIENTE = "fluxos-ambiente"
ID_DO_PERIODO = "fluxos-periodo"
registrar_calendario(ID_DO_PERIODO)
CLIQUE = "fluxos-clique"
filtro_de_dia.registrar(TELA, "Os fluxos, o funil, a triagem e a comparação passam a ser só daquele dia.", "Os problemas mostram o dia em destaque.")

# O nome curto de cada fluxo nos cartões, como no canvas.
NOME_DO_CARTAO = {"84433c84-4776-4b05-a5a0-af8012d8eced": "Plano de saúde"}
# Abaixo disto, no período, o cartão é de "Pouco uso": sem a barra, com os quatro números.
POUCO_USO = 30
# A conversa que expira é a pessoa que não voltou, não uma falha: não deixa o fluxo com "Problema ativo".
PROBLEMAS_DA_PESSOA = frozenset({"atendimento_expirado"})
# As etapas do funil, como no canvas.
ETAPAS = ("Começou a conversa", "Respondeu à 1ª pergunta", "Chegou ao fim da conversa", "Concluiu na Maria")
# Onde a conversa se decide: a passagem de uma etapa para a seguinte em que mais conversas ficam.
ONDE_DECIDE = ("na 1ª pergunta", "no meio da conversa", "no fim da conversa")
# A triagem por escrita livre: o que a Maria fez com o que a pessoa escreveu.
SAIDAS_DA_TRIAGEM = (
    (SaidaDaTriagem.IDENTIFICOU, "Entrou num fluxo da Maria"),
    (SaidaDaTriagem.REDIRECIONOU, "Voltou à Tykhe com o tipo de caso"),
    (SaidaDaTriagem.SEM_FLUXO, "Sem fluxo"),
    (SaidaDaTriagem.PERGUNTOU, "Precisou de outra pergunta"),
)


# ── O que se escolheu ────────────────────────────────────────────────────────


class Escolha(NamedTuple):
    fluxo: str | None = None
    etapa: int | None = None

    @staticmethod
    def de(guardado: Any) -> Escolha:
        if not isinstance(guardado, dict):
            return Escolha()
        fluxo, etapa = guardado.get("fluxo"), guardado.get("etapa")
        return Escolha(fluxo if isinstance(fluxo, str) and fluxo else None, etapa if isinstance(etapa, int) and 0 <= etapa < len(ETAPAS) else None)

    def guardar(self) -> dict[str, Any]:
        return self._asdict()


def proxima(atual: Escolha, gatilho: Any) -> Escolha:
    """A escolha depois de um clique. O mesmo ponto de novo tira o filtro; trocar de fluxo tira a etapa."""
    if not isinstance(gatilho, dict):
        return atual
    o, v = gatilho.get("o"), str(gatilho.get("v", ""))
    if o == "fluxo":
        return Escolha(None if atual.fluxo == v else v, None)
    if o == "etapa" and v.isdigit() and int(v) < len(ETAPAS):
        return atual._replace(etapa=None if atual.etapa == int(v) else int(v))
    if o == "tirar":
        return {"fluxo": Escolha(None, None), "etapa": atual._replace(etapa=None)}.get(v, Escolha())
    return atual


# ── As leituras ──────────────────────────────────────────────────────────────


class Leituras(NamedTuple):
    agora: datetime
    ambiente: Ambiente
    periodo: periodo.Periodo
    horas: Leitura[MariaPorHora]
    # A mesma leitura no outro ambiente: "2 conversas · 19 no release".
    do_outro: Leitura[MariaPorHora]
    triagem: Leitura[list[RodadaDaTriagem]]
    duracao: Leitura[list[DuracaoDasConversas]]
    problemas: Leitura[list[ProblemaNoDia]]
    # O dia escolhido em outra tela (?dia=), que vale no lugar do período.
    dia: date | None = None

    def todas(self) -> list[Leitura[Any]]:
        return [self.horas, self.do_outro, self.triagem, self.duracao, self.problemas]

    @property
    def outro(self) -> Ambiente:
        return Ambiente.RELEASE if self.ambiente is Ambiente.PRODUCAO else Ambiente.PRODUCAO

    @property
    def dias(self) -> list[date]:
        """Os dias do período que os logs ainda guardam, ou o dia escolhido."""
        if self.dia:
            return [self.dia]
        guardados = set(conversas.trinta(self.agora))
        return [d for d in self.periodo.dias if d in guardados]


def ler(ambiente: str | None, escolha: str | None, data: str | None, mes: str | None, dia: date | None = None) -> Leituras:
    agora = datetime.now(FUSO)
    qual = Ambiente(ambiente) if ambiente in {a.value for a in Ambiente} else Ambiente.PRODUCAO
    outro = Ambiente.RELEASE if qual is Ambiente.PRODUCAO else Ambiente.PRODUCAO
    p = periodo.montar(escolha or periodo.Escolha.TRINTA_DIAS, data, agora, mes)
    guardados = set(conversas.trinta(agora))
    no_registro = [d for d in p.dias if d in guardados] or [agora.date()]
    entre = None if dia else (no_registro[0], no_registro[-1])
    fonte = obter_fonte()
    pedidos: list[Future[Any]] = [
        ler_ja(partial(fonte.maria_por_hora, qual)),
        ler_ja(partial(fonte.maria_por_hora, outro)),
        ler_ja(partial(fonte.triagem, qual, dia, entre)),
        ler_ja(partial(fonte.duracao_das_conversas, qual, dia, entre)),
        ler_ja(partial(fonte.problemas_por_dia, qual)),
    ]
    horas, do_outro, triagem, duracao, problemas = (f.result() for f in pedidos)
    return Leituras(agora, qual, p, horas, do_outro, triagem, duracao, problemas, dia)


# ── As contas ────────────────────────────────────────────────────────────────


def _vazio() -> MariaPorHora:
    return MariaPorHora((), (), ())


def _horas(leitura: Leitura[MariaPorHora]) -> MariaPorHora:
    return leitura.valor if leitura.estado is Estado.OK and leitura.valor is not None else _vazio()


def _fluxos(valor: MariaPorHora) -> list[str]:
    """Os fluxos conhecidos, na ordem do canvas, e depois os novos que apareceram nos logs."""
    vistos = {h.fluxo for h in valor.fluxos if h.fluxo}
    return [*NOME_DO_FLUXO, *sorted(vistos - set(NOME_DO_FLUXO))]


def _total(valor: MariaPorHora, fluxo: str | None, dias: list[date]) -> conversas.Dia:
    return conversas.somar(conversas.por_dia(valor, fluxo), dias)


def _funil(t: conversas.Dia) -> list[int]:
    return [t.comecaram, t.comecaram - t.sem_resposta, t.terminaram, t.concluidas]


def _maior_queda(v: list[int]) -> int:
    """A etapa (1 a 3) que vem depois da maior perda: é ali que o fluxo trava."""
    return max(range(1, len(v)), key=lambda i: (v[i - 1] - v[i], -i))


def _nome_do_motivo(chave: str) -> str:
    nome = conversas.MOTIVOS_DO_DESENHO[chave][0] if chave in conversas.MOTIVOS_DO_DESENHO else chave.replace("_", " ")
    return nome[:1].lower() + nome[1:]


def _problema_principal(valor: MariaPorHora, fluxo: str, dias: list[date]) -> str | None:
    motivos = conversas.somar_motivos(conversas.motivos_por_dia(valor, fluxo), dias)
    return _nome_do_motivo(motivos.most_common(1)[0][0]) if motivos else None


def _onde_mais_param(t: conversas.Dia) -> str:
    partes = (
        (t.sem_resposta, "antes da 1ª resposta"),
        (t.pararam_ate2, "na 1ª ou 2ª resposta"),
        (t.pararam_ate4, "na 3ª ou 4ª resposta"),
        (t.pararam_mais, "depois da 4ª resposta"),
    )
    n, onde = max(partes, key=lambda p: p[0])
    return onde if n else "ninguém parou"


def _com_problema_ativo(dados: Leituras, fluxo: str) -> bool:
    """Um problema que não é da pessoa, no fluxo, no último dia do período ou no anterior."""
    if not dados.dias:
        return False
    ultimos = {dados.dias[-1], dados.dias[-1] - timedelta(days=1)}
    return any(p.fluxo == fluxo and p.dia in ultimos and p.problema not in PROBLEMAS_DA_PESSOA and p.vezes for p in dados.problemas.valor or [])


def _rotulo_do_periodo(dados: Leituras) -> str:
    """O período em palavras: "últimos 30 dias", "hoje", "novembro de 2026", "01/12"."""
    p = dados.periodo
    if dados.dia:
        return f"{dados.dia:%d/%m}"
    if p.escolha in (periodo.Escolha.SETE_DIAS, periodo.Escolha.QUINZE_DIAS, periodo.Escolha.TRINTA_DIAS):
        return f"últimos {len(p.dias)} dias"
    if p.escolha is periodo.Escolha.MES:
        return f"{MESES[p.primeiro_dia.month - 1]} de {p.primeiro_dia.year}"
    return "hoje" if p.termina_hoje else f"{p.ultimo_dia:%d/%m}"


def _faixa(dias: list[date]) -> str:
    if not dias:
        return "nenhum dia"
    return f"{dias[0]:%d/%m}" if len(dias) == 1 else f"{dias[0]:%d/%m} a {dias[-1]:%d/%m}"


def _no_ambiente(ambiente: Ambiente) -> str:
    return f"na {NOME_DO_AMBIENTE[ambiente].lower()}" if ambiente is Ambiente.PRODUCAO else f"no {NOME_DO_AMBIENTE[ambiente].lower()}"


def _tempo(minutos: float) -> str:
    if minutos < 1:
        return "menos de 1 min"
    if minutos < 60:
        return f"{round(minutos)} min"
    horas, resto = divmod(round(minutos), 60)
    return f"{horas} h {resto} min" if resto else f"{horas} h"


def _tempo_medio(dados: Leituras, fluxo: str) -> str:
    linhas = [d for d in dados.duracao.valor or [] if d.fluxo == fluxo]
    total = sum(d.conversas for d in linhas)
    return _tempo(sum(d.minutos for d in linhas) / total) if total else "sem registro"


def _botao(o: str, v: Any, filhos: Any, classe: str, escolhido: bool, dica: str, k: str = "") -> html.Button:
    return html.Button(
        filhos,
        id={"tipo": CLIQUE, "o": o, "v": str(v), "k": k},
        n_clicks=0,
        className=classe + (" escolhido" if escolhido else ""),
        title=dica,
        **aria(pressed="true" if escolhido else "false"),
    )


# ── O filtro dos gráficos ────────────────────────────────────────────────────


def _filtro(escolha: Escolha) -> html.Section:
    tirar: list[tuple[str, str, str]] = []
    if escolha.fluxo:
        tirar.append(("fluxo", f"Fluxo {_nome_do_cartao(escolha.fluxo)}", "Tirar o filtro do fluxo"))
    if escolha.etapa is not None:
        tirar.append(("etapa", f"Etapa {ETAPAS[escolha.etapa].lower()}", "Tirar o filtro da etapa"))
    chips: list[Any] = [
        html.Button(
            [texto, html.Span("×", className="flx-chip-x", **aria(hidden="true"))],
            id={"tipo": CLIQUE, "o": "tirar", "v": campo, "k": ""},
            n_clicks=0,
            className="flx-chip",
            **aria(label=rotulo),
        )
        for campo, texto, rotulo in tirar
    ]
    if tirar:
        chips.append(html.Button("Limpar", id={"tipo": CLIQUE, "o": "tirar", "v": "tudo", "k": ""}, n_clicks=0, className="flx-limpar"))
    dica = "Clique de novo no mesmo ponto, ou no x, para tirar." if tirar else "Clique num fluxo ou numa etapa do funil para filtrar a tela."
    return html.Section(
        [html.Span("FILTRO DOS GRÁFICOS", className="flx-filtro-rotulo"), *chips, html.Span(dica, className="flx-filtro-dica")],
        className="flx-filtro",
        **aria(label="Filtro dos gráficos"),
    )


# ── Os cartões dos fluxos ────────────────────────────────────────────────────


def _nome_do_cartao(fluxo: str) -> str:
    return NOME_DO_CARTAO.get(fluxo, nome_do_fluxo(fluxo))


def _selo(texto: str, tom: str) -> html.Span:
    return html.Span(texto, className=f"flx-selo flx-selo-{tom}")


def _numeros(pares: list[tuple[str, Any, str]], colunas: int) -> html.Dl:
    return html.Dl(
        [html.Div([html.Dt(rotulo), html.Dd(valor, className=f"tom-{tom}" if tom else None)]) for rotulo, valor, tom in pares],
        className=f"flx-numeros flx-numeros-{colunas}",
    )


def _cartao(dados: Leituras, escolha: Escolha, valor: MariaPorHora, do_outro: MariaPorHora, fluxo: str) -> html.Button:
    dias = dados.dias
    t = _total(valor, fluxo, dias)
    no_outro = _total(do_outro, fluxo, dias).comecaram
    nome = _nome_do_cartao(fluxo)
    outro = f"{numero(no_outro)} {_no_ambiente(dados.outro)}"
    escolhido = escolha.fluxo == fluxo
    dica = "Clique para tirar o filtro" if escolhido else "Clique para ver a tela só deste fluxo"
    pc = partial(conversas.parte, total=t.comecaram)
    if not t.comecaram:
        filhos = [
            html.Div([html.H2(nome), _selo("Sem conversas", "neutro")], className="flx-cartao-topo"),
            html.Div([html.Span("0", className="flx-cartao-n"), html.Span(f"{_no_ambiente(dados.ambiente)} · {outro}")], className="flx-cartao-total"),
            html.P(
                f"{_no_ambiente(dados.ambiente).capitalize()}, ou o fluxo não está ligado, ou ninguém chegou até ele. A aba Versões dos fluxos mostra se ele foi publicado.",
                className="flx-cartao-texto",
            ),
        ]
    elif t.comecaram < POUCO_USO:
        filhos = [
            html.Div([html.H2(nome), _selo("Pouco uso", "neutro")], className="flx-cartao-topo"),
            html.Div([html.Span(numero(t.comecaram), className="flx-cartao-n"), html.Span(f"conversas · {outro}")], className="flx-cartao-total"),
            _numeros(
                [
                    ("Resolvidas pela Maria", pc(t.concluidas), "bom"),
                    ("Atendimento humano", pc(t.humano), "dourado"),
                    ("Onde mais param", _onde_mais_param(t), ""),
                    ("Problema principal", _problema_principal(valor, fluxo, dias) or "nenhum registrado", ""),
                ],
                2,
            ),
        ]
    else:
        larguras = [conversas.pc(n, t.comecaram) for n in (t.concluidas, t.humano)]
        larguras.append(max(0, 100 - sum(larguras)))
        problema = _problema_principal(valor, fluxo, dias)
        ativo = _com_problema_ativo(dados, fluxo)
        filhos = [
            html.Div([html.H2(nome), _selo("Problema ativo", "ruim") if ativo else _selo("Funcionando", "bom")], className="flx-cartao-topo"),
            html.Div([html.Span(numero(t.comecaram), className="flx-cartao-n"), html.Span(f"conversas · {_faixa(dias)}")], className="flx-cartao-total"),
            html.Span(
                [html.Span(className=f"flx-barra-{tom}", style={"width": f"{w}%"}) for w, tom in zip(larguras, ("bom", "dourado", "cinza"), strict=True)],
                className="flx-barra",
                role="img",
                **aria(label=f"{pc(t.concluidas)} concluídas na Maria, {pc(t.humano)} atendimento humano, {pc(t.pararam)} pararam no meio"),
            ),
            _numeros([("Concluídas", pc(t.concluidas), "bom"), ("Atend. humano", pc(t.humano), "dourado"), ("Pararam", pc(t.pararam), "suave")], 3),
            html.Span(
                [
                    "Decide mais ",
                    html.Strong(ONDE_DECIDE[_maior_queda(_funil(t)) - 1], className="tom-bom"),
                    " · problema principal: ",
                    html.Strong(problema, className="tom-ruim") if problema else "nenhum registrado",
                ],
                className="flx-cartao-pe",
            ),
        ]
    return _botao("fluxo", fluxo, filhos, "flx-cartao", escolhido, dica, "cartao")


def _cartoes(dados: Leituras, escolha: Escolha) -> html.Section:
    if dados.horas.estado is Estado.INDISPONIVEL:
        return html.Section(texto_de_falha(dados.horas), className="flx-cartoes", **aria(label="Cada fluxo"))
    valor, do_outro = _horas(dados.horas), _horas(dados.do_outro)
    return html.Section([_cartao(dados, escolha, valor, do_outro, f) for f in _fluxos(valor)], className="flx-cartoes", **aria(label="Cada fluxo"))


# ── O funil e a triagem ──────────────────────────────────────────────────────


def _quadro_do_funil(dados: Leituras, escolha: Escolha) -> html.Section:
    sub = html.Span(
        f"{_nome_do_cartao(escolha.fluxo) if escolha.fluxo else 'Todos os fluxos'} · {_faixa(dados.dias)} · logs {'de produção' if dados.ambiente is Ambiente.PRODUCAO else 'do release'}",
        className="flx-sub",
    )
    if dados.horas.estado is Estado.INDISPONIVEL:
        return quadro_do_canvas("Até onde as conversas chegam", None, sub, texto_de_falha(dados.horas), [dados.horas], dados.agora, "flx-quadro flx-funil")
    v = _funil(_total(_horas(dados.horas), escolha.fluxo, dados.dias))
    maior = _maior_queda(v)
    linhas = []
    for i, nome in enumerate(ETAPAS):
        queda = bool(v[0]) and i == maior and v[i - 1] > v[i]
        ficaram = v[i - 1] - v[i] if i else 0
        dica = f"{nome}: {numero(v[i])}" + (f" · {numero(ficaram)} {'ficou' if ficaram == 1 else 'ficaram'} na etapa anterior" if i else "")
        largura = max(1 if v[i] else 0, conversas.pc(v[i], v[0])) if v[0] else 0
        linhas.append(
            _botao(
                "etapa",
                i,
                [
                    html.Span(nome),
                    html.Span(
                        html.Span(className="flx-etapa-cheio" + (" flx-etapa-queda" if queda else ""), style={"width": f"{largura}%"}),
                        className="flx-etapa-trilho",
                    ),
                    html.Strong(numero(v[i])),
                ],
                "flx-etapa",
                escolha.etapa == i,
                dica,
            )
        )
    e = escolha.etapa
    if not v[0]:
        nota, tom = f"Nenhuma conversa deste fluxo {_no_ambiente(dados.ambiente)} no período.", "suave"
    elif e is not None and e > 0:
        ficaram = v[e - 1] - v[e]
        nota = f'{ETAPAS[e]}: {numero(v[e])} de {numero(v[0])} ({conversas.pc(v[e], v[0])}%). {numero(ficaram)} {"ficou" if ficaram == 1 else "ficaram"} em "{ETAPAS[e - 1].lower()}".'
        tom = "texto"
    elif e == 0:
        nota, tom = f"{numero(v[0])} conversas começaram neste período.", "texto"
    else:
        nota, tom = "Em amarelo, a maior queda entre duas etapas: é ali que o fluxo trava. Clique numa etapa para ver o detalhe.", "suave"
    corpo = [
        html.Div(linhas, className="flx-etapas", role="group", **aria(label="Etapas; clique numa para destacar")),
        html.P(nota, className=f"flx-nota tom-{tom}"),
    ]
    return quadro_do_canvas("Até onde as conversas chegam", None, sub, corpo, [dados.horas], dados.agora, "flx-quadro flx-funil")


def _quadro_da_triagem(dados: Leituras) -> html.Section:
    sub = "Quando a pessoa escreve o que precisa, para onde a Maria manda"
    if dados.triagem.estado is Estado.INDISPONIVEL:
        corpo: Any = texto_de_falha(dados.triagem)
    else:
        por_saida: Counter[SaidaDaTriagem] = Counter()
        for r in dados.triagem.valor or []:
            por_saida[r.saida] += r.vezes
        corpo = [
            html.Ul([html.Li([html.Span(nome), html.Strong(numero(por_saida[saida]))]) for saida, nome in SAIDAS_DA_TRIAGEM], className="flx-triagem"),
            html.P(
                ["tipos de caso: ", *[p for i, chave in enumerate(NOME_DO_TIPO_DE_CASO) for p in ((", " if i else ""), html.Code(chave))]],
                className="flx-tipos",
            ),
        ]
    return quadro_do_canvas("Triagem por escrita livre", sub, None, corpo, [dados.triagem], dados.agora, "flx-quadro flx-triagem-quadro")


# ── A comparação e os problemas ──────────────────────────────────────────────


def _quadro_da_comparacao(dados: Leituras, escolha: Escolha) -> html.Section:
    direita = html.Span("clique numa linha para filtrar a tela", className="flx-sub")
    leituras = [dados.horas, dados.duracao]
    if dados.horas.estado is Estado.INDISPONIVEL:
        return quadro_do_canvas("Comparar os fluxos", None, direita, texto_de_falha(dados.horas), leituras, dados.agora, "flx-quadro")
    valor = _horas(dados.horas)
    cabeca = html.Thead(
        html.Tr([html.Th(t) for t in ("Fluxo", "Conversas", "Resolvidas", "Atendimento humano", "Pararam no meio", "Tempo médio", "Versão no ar")])
    )
    linhas = []
    for fluxo in _fluxos(valor):
        t = _total(valor, fluxo, dados.dias)
        pc = partial(conversas.parte, total=t.comecaram)
        if t.comecaram:
            partes = [html.Td(p) for p in (pc(t.concluidas), pc(t.humano), pc(t.pararam), _tempo_medio(dados, fluxo))]
        else:
            partes = [html.Td("Nenhuma conversa no período", colSpan=4, className="flx-nenhuma")]
        escolhido = escolha.fluxo == fluxo
        linhas.append(
            html.Tr(
                [html.Td(_nome_do_cartao(fluxo)), html.Td(numero(t.comecaram)), *partes, html.Td("[versão]")],
                id={"tipo": CLIQUE, "o": "fluxo", "v": fluxo, "k": "linha"},
                n_clicks=0,
                className="flx-linha" + (" escolhido" if escolhido else ""),
                title="Clique para tirar o filtro" if escolhido else "Clique para ver a tela só deste fluxo",
            )
        )
    tabela = html.Div(html.Table([cabeca, html.Tbody(linhas)], className="flx-tabela"), className="flx-rolagem")
    return quadro_do_canvas("Comparar os fluxos", None, direita, tabela, leituras, dados.agora, "flx-quadro")


def _situacao(ultimo: date, hoje: date) -> html.Span:
    if ultimo >= hoje - timedelta(days=1):
        return html.Span("aberto", className="flx-situacao flx-situacao-aberto")
    return html.Span(f"resolvido em {ultimo + timedelta(days=1):%d/%m}", className="flx-situacao flx-situacao-resolvido")


def _quadro_dos_problemas(dados: Leituras, escolha: Escolha) -> html.Section:
    rotulo = _rotulo_do_periodo(dados).removeprefix("últimos ")
    direita = html.Span(
        ["Ver o histórico dos fluxos", html.Small("em breve", className="flx-em-breve")], className="flx-link-desligado", title="Tela ainda não feita"
    )
    titulo = f"Problemas por fluxo, {rotulo}"
    if dados.problemas.estado is Estado.INDISPONIVEL:
        return quadro_do_canvas(titulo, None, direita, texto_de_falha(dados.problemas), [dados.problemas], dados.agora, "flx-quadro")
    dias, hoje = set(dados.dias), dados.agora.date()
    vezes: Counter[tuple[str, str]] = Counter()
    por_dia: dict[tuple[str, str], Counter[date]] = {}
    ultimo: dict[tuple[str, str], date] = {}
    for p in dados.problemas.valor or []:
        if p.dia not in dias or not p.vezes or (escolha.fluxo and p.fluxo != escolha.fluxo):
            continue
        chave = (p.problema, p.fluxo)
        vezes[chave] += p.vezes
        por_dia.setdefault(chave, Counter())[p.dia] += p.vezes
        ultimo[chave] = max(ultimo.get(chave, p.dia), p.dia)
    if not vezes:
        quem = _nome_do_cartao(escolha.fluxo) if escolha.fluxo else "os fluxos"
        vazio = html.P(f"Nenhum problema registrado para {quem} em {_faixa(dados.dias)}.", className="texto-vazio")
        return quadro_do_canvas(titulo, None, direita, vazio, [dados.problemas], dados.agora, "flx-quadro")
    linhas = [
        html.Tr(
            [
                html.Td(NOME_DO_PROBLEMA.get(problema, problema.replace("_", " "))),
                html.Td(_nome_do_cartao(fluxo) if fluxo else "Fora de um fluxo"),
                html.Td(numero(n)),
                html.Td(f"{por_dia[(problema, fluxo)].most_common(1)[0][0]:%d/%m}"),
                html.Td(_situacao(ultimo[(problema, fluxo)], hoje)),
            ]
        )
        for (problema, fluxo), n in vezes.most_common()
    ]
    cabeca = html.Thead(html.Tr([html.Th(t) for t in ("Problema", "Fluxo", "Vezes", "Pior dia", "Situação")]))
    tabela = html.Div(html.Table([cabeca, html.Tbody(linhas)], className="flx-tabela flx-tabela-problemas"), className="flx-rolagem")
    return quadro_do_canvas(titulo, None, direita, tabela, [dados.problemas], dados.agora, "flx-quadro")


# ── A tela ───────────────────────────────────────────────────────────────────


def corpo(dados: Leituras, escolha: Escolha) -> list[Any]:
    return [
        _filtro(escolha),
        _cartoes(dados, escolha),
        html.Div([_quadro_do_funil(dados, escolha), _quadro_da_triagem(dados)], className="flx-par"),
        _quadro_da_comparacao(dados, escolha),
        _quadro_dos_problemas(dados, escolha),
    ]


def _pergunta(dados: Leituras) -> str:
    return f"Onde as conversas travam e onde o atendimento funciona melhor · {_rotulo_do_periodo(dados)}, logs do CloudWatch"


# As abas do canvas: as que ainda não foram feitas aparecem "em breve", sem link.
ABAS = (("Resumo dos fluxos", "/fluxos"), ("Onde param", None), ("Triagem", None), ("Problemas", None), ("Histórico", None), ("Versões dos fluxos", "/versoes"))


def _abas() -> html.Nav:
    itens: list[Any] = []
    for nome, href in ABAS:
        if href == "/fluxos":
            # A aba aberta não é link (o dcc.Link não aceita aria-current), como a tela atual no menu.
            itens.append(html.Span(nome, className="flx-aba flx-aba-atual", **aria(current="page")))
        elif href:
            itens.append(dcc.Link(nome, href=href, className="flx-aba"))
        else:
            itens.append(
                html.Span([nome, html.Small("em breve", className="flx-em-breve")], className="flx-aba flx-aba-desligada", title="Tela ainda não feita")
            )
    return html.Nav(itens, className="flx-abas", **aria(label="Abas da tela Fluxos"))


def _grupo(rotulo: str, filtro: Any) -> html.Div:
    return html.Div([html.P(rotulo, className="tela-filtro-rotulo"), filtro], className="tela-filtro flx-grupo")


def layout(dia: str | None = None, **_: str) -> html.Div:
    agora = datetime.now(FUSO)
    escolhido = filtro_de_dia.dia_de(filtro_de_dia.ler(dia, agora))
    dados = ler(None, None, None, None, escolhido)
    return html.Div(
        [
            html.Div(
                [
                    html.P(
                        ["Maria ", html.Span("›", **aria(hidden="true")), " Técnica ", html.Span("›", **aria(hidden="true")), " Fluxos"], className="flx-trilha"
                    ),
                    html.Div(
                        [
                            _grupo("AMBIENTE", filtro_de_ambiente(ID_DO_AMBIENTE)),
                            _grupo("PERÍODO", filtro_de_periodo(ID_DO_PERIODO, agora, periodo.Escolha.TRINTA_DIAS)),
                        ],
                        className="flx-filtros",
                    ),
                ],
                className="flx-topo",
            ),
            html.Header(
                [html.H1("Fluxos", className="tela-nome"), html.P(_pergunta(dados), id="flx-pergunta", className="tela-pergunta")], className="flx-cabecalho"
            ),
            _abas(),
            filtro_de_dia.armazem(TELA, escolhido),
            filtro_de_dia.faixa(TELA, escolhido),
            dcc.Store(id="flx-escolha", data=Escolha().guardar()),
            html.Div(corpo(dados, Escolha()), id="flx-corpo", className="tela-corpo flx-corpo"),
            html.Div(lista_de_fontes(dados.todas(), dados.agora), id="flx-fontes"),
        ],
        className="tela tela-larga tela-porapp flx-tela",
    )


@callback(
    Output(f"{ID_DO_PERIODO}-texto", "children"),
    Output(f"{ID_DO_PERIODO}-caixa-da-data", "hidden"),
    Output(f"{ID_DO_PERIODO}-caixa-do-mes", "hidden"),
    Output("flx-corpo", "children"),
    Output("flx-fontes", "children"),
    Output("flx-pergunta", "children"),
    Input("relogio", "n_intervals"),
    Input(ID_DO_AMBIENTE, "value"),
    Input(ID_DO_PERIODO, "value"),
    Input(f"{ID_DO_PERIODO}-data", "value"),
    Input(f"{ID_DO_PERIODO}-mes", "value"),
    filtro_de_dia.entrada(TELA),
    Input("flx-escolha", "data"),
)
def atualizar(_: int | None, ambiente: str | None, escolha: str | None, data: str | None, mes: str | None, guardado: Any, da_tela: Any) -> tuple[Any, ...]:
    dados = ler(ambiente, escolha, data, mes, filtro_de_dia.dia_de(filtro_de_dia.filtro(guardado).quando))
    return (
        periodo.descrever(dados.periodo),
        escolha != "data",
        escolha != "mes",
        corpo(dados, Escolha.de(da_tela)),
        lista_de_fontes(dados.todas(), dados.agora),
        _pergunta(dados),
    )


@callback(
    Output("flx-escolha", "data"),
    Input({"tipo": CLIQUE, "o": ALL, "v": ALL, "k": ALL}, "n_clicks"),
    State("flx-escolha", "data"),
    prevent_initial_call=True,
)
def escolher(_cliques: list[Any], guardado: Any) -> Any:
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    # Um botão que acabou de nascer na tela redesenhada também dispara, sem clique.
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    return proxima(Escolha.de(guardado), gatilho).guardar()
