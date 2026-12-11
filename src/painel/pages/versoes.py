"""Tela Versões e publicações da Técnica, como no desenho (Publicacoes.dc.html, 04/12).

De cima para baixo: o filtro dos gráficos (só com um dia escolhido), quatro cartões, onde está cada
versão (develop, staging e main em fila, com o que espera entre elas), as publicações em produção
do mês (um gráfico de colunas, dia a dia, e a lista), os pedidos abertos, como as branches funcionam
e as aplicações que ganham a mesma tela quando o repositório for ligado. Tudo pelo GitHub.

Pedidos da Nicole em 04/12 que ficam por cima do desenho: o pé de cada quadro escreve, com setas e
sem link, de onde vêm os dados (GitHub → repositório → o que foi lido); a última publicação diz o
projeto, sem a hora nem o número do pedido. "Histórico completo" abre a tela do histórico
(pages/historico_publicacoes.py, desenho de 04/12).

O que se clica (`Escolha`): um dia do gráfico mostra só as publicações dele. Clicar de novo, ou no
x do filtro, volta ao período. Trocar o período tira o dia.

11/12: o calendário de dois meses e a régua de horas, os mesmos das outras telas, no lugar do mês. A tela
abre no mês corrente, como antes. O período e o horário valem para as publicações em produção (o gráfico,
a lista e o resumo, pela hora do merge em Brasília); o erro em produção segue os dias do período, o dia
inteiro. Os cartões, onde está cada versão e os pedidos abertos mostram o agora e não mudam com o filtro.
O endereço guarda ?periodo=, ?de=&ate=, ?mes= (os links antigos continuam abrindo o mês) e ?horas=14-16.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from concurrent.futures import Future
from datetime import date, datetime, timedelta
from functools import partial
from typing import Any, NamedTuple

import dash
from dash import ALL, Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import periodo
from painel.componentes import filtro_de_dia, intervalo, regua
from painel.componentes.blocos import aria, icone, lista_de_fontes, nota_de_fonte
from painel.componentes.conversas import escrever_faixa, faixa_de_horas
from painel.componentes.formato import MESES, data_curta, hora_curta, numero, sem_hifen
from painel.dados import obter_fonte
from painel.dados.fontes import DIAS_DO_REGISTRO, NOMES_NO_GITHUB, REPOSITORIOS
from painel.dados.modelo import (
    FUSO,
    Ambiente,
    Estado,
    IncidenteDeCredencial,
    Leitura,
    PedidoAberto,
    PublicacaoNoMes,
    VersaoNoAmbiente,
    Versoes,
    juntar,
)
from painel.dados.telas import ler_ja

dash.register_page(__name__, path="/versoes", name="Versões e publicações", order=20, title="Versões e publicações · Visor")

CLIQUE = "ver-clique"
# 11/12: o período e o horário das publicações, os mesmos das outras telas. Abre no mês corrente, como antes.
TELA = "versoes"
ID_DO_PERIODO = "ver-periodo"
PADRAO = periodo.Escolha.MES
intervalo.registrar(ID_DO_PERIODO, TELA, PADRAO, com_ligados=False)
ID_DAS_HORAS = "ver-horas"
regua.registrar(ID_DAS_HORAS)
TIRAR, ID_DOS_FILTROS = "ver-tirar", "ver-filtros"
PUBLICACAO = ("publicação", "publicações")
REPOSITORIO = REPOSITORIOS["Maria"]

# Um pedido aberto há mais que isto fica em alerta (o desenho: "acima de 14 dias").
PARADO = timedelta(days=14)
# As publicações que a lista mostra, sem dia escolhido.
NA_LISTA = 5
# O código de emoji do GitHub no começo do título (":rocket:", ":sparkles: feat:").
GITMOJI = re.compile(r"^(:[a-z_]+:\s*)+")

# O texto do desenho, como está: o dourado da caixa escura e os três passos.
BRANCHES = (
    (
        "1",
        "develop",
        "Desenvolvimento",
        "Cada mudança entra aqui por um pedido (PR), depois que os testes e a revisão de segurança passam. É onde as mudanças se juntam.",
        "quem fez a mudança abre o pedido; qualquer pessoa da equipe revisa",
    ),
    (
        "2",
        "staging",
        "QA, a homologação",
        "Um pedido leva a develop para cá e sobe o ambiente de release. Lá a equipe testa como a pessoa atendida vai usar, "
        "e o teste de ponta a ponta precisa passar.",
        "a promoção é feita por pedido, depois do teste",
    ),
    (
        "3",
        "main",
        "Produção",
        "Um último pedido leva a staging para a main, e a versão vai para o ar para as pessoas atendidas. "
        "Cada publicação avisa no Telegram se deu certo ou falhou.",
        "o merge na main é do Ícaro",
    ),
)
OUTRAS = ("Email NUDECON", "Autoriza Maria", "Painéis Analíticos", "CoiLab Web", "Visor", "Painel do defensor", "Guias")
# O selo de cada ramo, pela rotina dele: os testes na develop, o deploy na staging e na main.
SELOS = {
    "develop": {"ok": "testes ok", "falhou": "testes falharam", "rodando": "testes rodando"},
    "staging": {"ok": "no ar", "falhou": "deploy falhou", "rodando": "publicando"},
    "main": {"ok": "no ar", "falhou": "deploy falhou", "rodando": "publicando"},
}


def limpar(titulo: str) -> str:
    """O título como se lê: sem o código de emoji e sem hífen (regra de texto)."""
    return sem_hifen(GITMOJI.sub("", titulo)).strip()


def _de(*passos: str) -> list[Any]:
    """O caminho escrito no pé do quadro, depois de GitHub: o repositório e o que foi lido (pedido de 04/12)."""
    return [html.Code(REPOSITORIO), *passos]


def _nome(login: str) -> str:
    return NOMES_NO_GITHUB.get(login, login)


# ── O que se escolheu ────────────────────────────────────────────────────────


class Escolha(NamedTuple):
    dia: str | None = None  # "2026-11-30"

    @staticmethod
    def de(guardado: Any) -> Escolha:
        dia = guardado.get("dia") if isinstance(guardado, dict) else None
        try:
            return Escolha(date.fromisoformat(dia).isoformat()) if isinstance(dia, str) else Escolha()
        except ValueError:
            return Escolha()

    @property
    def data(self) -> date | None:
        return date.fromisoformat(self.dia) if self.dia else None


def proxima(atual: Escolha, gatilho: Any) -> Escolha:
    """O mesmo dia de novo, ou o x do filtro, volta ao período."""
    if not isinstance(gatilho, dict):
        return atual
    if gatilho.get("o") == "dia":
        v = str(gatilho.get("v", ""))
        return Escolha() if atual.dia == v else Escolha.de({"dia": v})
    if gatilho.get("o") == "tirar":
        return Escolha()
    return atual


# ── As leituras ──────────────────────────────────────────────────────────────


class Leituras(NamedTuple):
    agora: datetime
    # 11/12: o período do calendário (no padrão, o mês corrente) e a faixa de horas da régua.
    janela: periodo.Periodo
    versoes: Leitura[Versoes]
    # As publicações dos dias do período, a qualquer hora; a régua recorta depois (`nas_horas`).
    do_periodo: Leitura[list[PublicacaoNoMes]]
    # As publicações dos 30 dias do cartão: o mês corrente e o anterior.
    recentes: tuple[Leitura[list[PublicacaoNoMes]], ...]
    incidentes: Leitura[list[IncidenteDeCredencial]]
    faixa: tuple[int, int] | None = None
    # Os meses lidos para o período, para a lista de fontes.
    meses: tuple[Leitura[list[PublicacaoNoMes]], ...] = ()

    def todas(self) -> list[Leitura[Any]]:
        return [self.versoes, *(self.meses or (self.do_periodo,)), *self.recentes, self.incidentes]

    @property
    def hoje(self) -> date:
        return self.agora.astimezone(FUSO).date()

    @property
    def publicadas(self) -> list[PublicacaoNoMes]:
        """As publicações do período nas horas da régua, da mais nova à mais antiga."""
        return nas_horas(self.do_periodo.valor or [], self.faixa)


def meses_do_periodo(p: periodo.Periodo) -> list[date]:
    """O dia 1 de cada mês que o período toca: a fonte do GitHub lê por mês."""
    meses, mes = [], p.primeiro_dia.replace(day=1)
    while mes <= p.ultimo_dia:
        meses.append(mes)
        mes = (mes.replace(day=28) + timedelta(days=4)).replace(day=1)
    return meses


def no_periodo(publicacoes: list[PublicacaoNoMes], p: periodo.Periodo) -> list[PublicacaoNoMes]:
    vistas = {x.numero: x for x in publicacoes if p.primeiro_dia <= x.quando.astimezone(FUSO).date() <= p.ultimo_dia}
    return sorted(vistas.values(), key=lambda x: x.quando, reverse=True)


def nas_horas(publicacoes: list[PublicacaoNoMes], faixa: tuple[int, int] | None) -> list[PublicacaoNoMes]:
    """Só as que entraram na main nas horas da régua (Brasília), em qualquer dia do período."""
    if faixa is None:
        return publicacoes
    return [x for x in publicacoes if faixa[0] <= x.quando.astimezone(FUSO).hour < faixa[1]]


def por_hora(publicacoes: list[PublicacaoNoMes]) -> list[int]:
    """Quantas publicações entraram em cada hora do dia, para as barras da régua."""
    horas = [0] * 24
    for x in publicacoes:
        horas[x.quando.astimezone(FUSO).hour] += 1
    return horas


def ler(escolhido: Any = None, horas: Any = None) -> Leituras:
    """`escolhido` é o valor do calendário (intervalo.valor); sem ele, o mês corrente."""
    agora = datetime.now(FUSO)
    p = intervalo.montar(escolhido, agora, PADRAO)
    este = agora.astimezone(FUSO).date().replace(day=1)
    anterior = (este - timedelta(days=1)).replace(day=1)
    meses = meses_do_periodo(p)
    fonte = obter_fonte()
    # Um mês só é lido uma vez, ainda que sirva ao período e ao cartão dos 30 dias.
    por_mes: dict[date, Future[Any]] = {m: ler_ja(partial(fonte.publicacoes_da_maria, m)) for m in dict.fromkeys([*meses, este, anterior])}
    versoes, incidentes = ler_ja(fonte.versoes), ler_ja(fonte.incidentes_de_credencial)
    lidos = tuple(por_mes[m].result() for m in meses)
    do_periodo = juntar(lidos, lambda listas: no_periodo([x for lista in listas for x in lista], p))
    recentes = (por_mes[este].result(), por_mes[anterior].result())
    return Leituras(agora, p, versoes.result(), do_periodo, recentes, incidentes.result(), faixa_de_horas(horas), lidos)


def _ok[T](leitura: Leitura[T]) -> T | None:
    return leitura.valor if leitura.estado is Estado.OK else None


def _lida(leitura: Leitura[Any]) -> bool:
    return leitura.estado is not Estado.INDISPONIVEL


# ── As contas ────────────────────────────────────────────────────────────────


def publicacoes_em_30_dias(dados: Leituras) -> list[PublicacaoNoMes] | None:
    """As publicações dos últimos 30 dias, pelos dois meses lidos; None se algum não foi lido."""
    if not all(_lida(r) for r in dados.recentes):
        return None
    desde = dados.agora - timedelta(days=DIAS_DO_REGISTRO)
    vistas: dict[int, PublicacaoNoMes] = {}
    for leitura in dados.recentes:
        for p in leitura.valor or []:
            if p.quando >= desde:
                vistas[p.numero] = p
    return sorted(vistas.values(), key=lambda p: p.quando, reverse=True)


def dias_com_incidente(dados: Leituras) -> set[date]:
    """Os dias do período com erro em produção: a credencial do Verde recusada (401 ou 403) na produção."""
    dias: set[date] = set()
    for i in _ok(dados.incidentes) or []:
        if i.ambiente is not Ambiente.PRODUCAO:
            continue
        d, fim = i.inicio.astimezone(FUSO).date(), (i.fim or dados.agora).astimezone(FUSO).date()
        while d <= fim:
            if dados.janela.primeiro_dia <= d <= dados.janela.ultimo_dia:
                dias.add(d)
            d += timedelta(days=1)
    return dias


def incidentes_do_periodo(dados: Leituras) -> list[IncidenteDeCredencial]:
    dias = dias_com_incidente(dados)
    return [
        i
        for i in _ok(dados.incidentes) or []
        if i.ambiente is Ambiente.PRODUCAO and any(i.inicio.astimezone(FUSO).date() <= d <= (i.fim or dados.agora).astimezone(FUSO).date() for d in dias)
    ]


def no_padrao(p: periodo.Periodo) -> bool:
    """O mês corrente, que é como a tela abre."""
    return p.escolha is PADRAO and p.primeiro_dia == p.agora.astimezone(FUSO).date().replace(day=1)


def nome_do_periodo(p: periodo.Periodo, faixa: tuple[int, int] | None = None) -> str:
    """ "dezembro de 2026", "7 dias · 05/12 a 11/12, das 14h às 16h"."""
    nome = f"{MESES[p.primeiro_dia.month - 1]} de {p.primeiro_dia.year}" if p.escolha is periodo.Escolha.MES else periodo.curto(p)
    return nome + (f", {escrever_faixa(faixa)}" if faixa else "")


def antes_dos_logs(p: periodo.Periodo, agora: datetime) -> bool:
    """O erro em produção vem dos logs, que guardam só os últimos dias (DIAS_DO_REGISTRO)."""
    return p.primeiro_dia < agora.astimezone(FUSO).date() - timedelta(days=DIAS_DO_REGISTRO - 1)


def resumo(dados: Leituras) -> str:
    nome = nome_do_periodo(dados.janela, dados.faixa)
    if not _lida(dados.do_periodo):
        return f"{nome}: [n] publicações"
    lista = dados.publicadas
    if not lista:
        return f"{nome}: nenhuma publicação"
    falhas = sum(1 for p in lista if p.deu_certo is False)
    total = f"{numero(len(lista))} {'publicação' if len(lista) == 1 else 'publicações'}"
    return f"{nome}: {total}, " + (f"{numero(falhas)} com falha" if falhas else "nenhuma falhou")


# ── Pedaços ──────────────────────────────────────────────────────────────────


def _pe(leituras: Sequence[Leitura[Any]], agora: datetime, *caminho: str) -> html.Footer:
    """O pé de um quadro, com o caminho de onde os dados vêm escrito com setas (pedido de 04/12)."""
    return html.Footer(nota_de_fonte(leituras, agora, _de(*caminho)), className="ver-pe")


def _chip(texto: str, id_: dict[str, str], rotulo: str) -> html.Button:
    return html.Button([texto, html.Span("×", className="flx-chip-x", **aria(hidden="true"))], id=id_, n_clicks=0, className="flx-chip", **aria(label=rotulo))


def filtro(p: periodo.Periodo, faixa: tuple[int, int] | None, escolha: Escolha) -> list[Any]:
    """11/12: o filtro das publicações, como nas outras telas: o período, o horário e o dia escolhidos, com x, e Limpar."""
    chips: list[Any] = []
    if not no_padrao(p):
        chips.append(_chip(f"Período {periodo.curto(p)}", {"tipo": TIRAR, "v": "periodo"}, "Tirar o filtro do período"))
    if faixa is not None:
        chips.append(_chip(f"Horário {regua.rotulo(faixa)}", {"tipo": TIRAR, "v": "horas"}, "Tirar o filtro do horário"))
    if escolha.data is not None:
        chips.append(_chip(f"Dia {escolha.data:%d/%m}", {"tipo": CLIQUE, "o": "tirar", "v": "dia"}, "Tirar o filtro do dia"))
    if chips:
        chips.append(html.Button("Limpar", id={"tipo": TIRAR, "v": "tudo"}, n_clicks=0, className="flx-limpar"))
    dica = "Vale para as publicações em produção; os cartões, as versões e os pedidos abertos mostram o agora."
    if faixa is not None:
        dica += " O erro em produção marca o dia inteiro."
    return [
        html.Span("FILTRO DAS PUBLICAÇÕES", className="flx-filtro-rotulo"),
        html.Strong(periodo.curto(p), className="flx-filtro-periodo") if no_padrao(p) else None,
        *chips,
        html.Span(dica, className="flx-filtro-dica"),
        html.Span(intervalo.botao_copiar(ID_DO_PERIODO), className="result-filtros-acoes"),
    ]


# ── Os cartões ───────────────────────────────────────────────────────────────

VERDE, DOURADO, AZUL, VERMELHO = "verde", "dourado", "azul", "vermelho"


def _cartao(nome: str, valor: str, sub: Any, cor: str, tom_sub: str, pe: html.Footer) -> html.Div:
    return html.Div(
        [
            html.Span(nome, className="ver-kpi-nome"),
            html.Span(valor, className="ver-kpi-valor" + (" ver-falta" if valor == "[n]" else "")),
            html.Span(sub, className=f"ver-kpi-sub ver-tom-{tom_sub}"),
            pe,
        ],
        className=f"ver-kpi ver-borda-{cor}",
    )


def _cartoes(dados: Leituras) -> html.Section:
    v = _ok(dados.versoes)
    recentes = publicacoes_em_30_dias(dados)
    ultima = recentes[0] if recentes else None
    resultado = {True: "deu certo", False: "falhou", None: ""}[ultima.deu_certo] if ultima else ""
    # Pedido de 04/12: o projeto no lugar da hora e do número do pedido.
    projeto: list[Any] = ["Maria (", html.Code(REPOSITORIO), ")"] + ([f" · {resultado}"] if resultado else [])
    cartoes = [
        _cartao(
            "Última publicação em produção",
            data_curta(ultima.quando) if ultima else ("[n]" if recentes is None else "nenhuma"),
            projeto if ultima else ["Maria (", html.Code(REPOSITORIO), f"), nos últimos {DIAS_DO_REGISTRO} dias"],
            VERMELHO if ultima and ultima.deu_certo is False else VERDE,
            VERMELHO if ultima and ultima.deu_certo is False else VERDE,
            _pe([dados.recentes[0]], dados.agora, "pedidos que entraram na main e o deploy da produção"),
        )
    ]
    if v is None:
        cartoes += [
            _cartao(n, "[n]", "sem a leitura do GitHub agora", VERDE, "suave", _pe([dados.versoes], dados.agora, c))
            for n, c in (
                ("Esperando para ir à QA", "comparação da staging com a develop"),
                ("Esperando para ir à produção", "comparação da main com a staging"),
            )
        ]
    else:
        for nome, n, iguais, onde, caminho in (
            ("Esperando para ir à QA", v.para_qa, "develop e staging estão iguais", "na develop", "comparação da staging com a develop"),
            ("Esperando para ir à produção", v.para_producao, "staging e main estão iguais", "na QA", "comparação da main com a staging"),
        ):
            sub = iguais if not n else f"{'mudança' if n == 1 else 'mudanças'} {onde}"
            cartoes.append(_cartao(nome, numero(n), sub, DOURADO if n else VERDE, DOURADO if n else VERDE, _pe([dados.versoes], dados.agora, caminho)))
    if recentes is None:
        valor, sub, tom = "[n]", "sem a leitura do GitHub agora", "suave"
    else:
        falhas = sum(1 for p in recentes if p.deu_certo is False)
        valor, sub, tom = numero(len(recentes)), ("nenhuma falhou" if not falhas else f"{numero(falhas)} com falha"), (VERMELHO if falhas else "suave")
    cartoes.append(
        _cartao(f"Publicações em {DIAS_DO_REGISTRO} dias", valor, sub, AZUL, tom, _pe(list(dados.recentes), dados.agora, "pedidos que entraram na main"))
    )
    return html.Section(cartoes, className="ver-kpis", **aria(label="Indicadores das versões"))


# ── Onde está cada versão ────────────────────────────────────────────────────


def _selo(ambiente: VersaoNoAmbiente) -> html.Span:
    texto = SELOS.get(ambiente.ramo, {}).get(ambiente.situacao)
    if texto is None:
        return html.Span("[n]", className="ver-selo ver-selo-falta", title="Sem a execução da rotina deste commit")
    return html.Span(texto, className=f"ver-selo ver-selo-{ambiente.situacao}")


def _quando(ambiente: VersaoNoAmbiente) -> str:
    momento = f"{data_curta(ambiente.quando)}, {hora_curta(ambiente.quando)}"
    if ambiente.ramo == "develop":
        return f"última mudança {momento}"
    verbo = "promovida" if ambiente.ramo == "staging" else "publicada"
    pedido = f" (#{ambiente.pedido})" if ambiente.pedido else ""
    return f"{verbo} {momento} · {_nome(ambiente.quem)}{pedido}"


def _o_que(ambiente: VersaoNoAmbiente, v: Versoes) -> str:
    if ambiente.ramo == "staging" and not v.para_qa:
        return "Igual à develop"
    if ambiente.ramo == "main" and not v.para_producao:
        return "Igual à QA"
    return limpar(ambiente.titulo or ambiente.mensagem)


def _seta(n: int) -> html.Div:
    texto = "nada esperando" if not n else f"{numero(n)} {'mudança esperando' if n == 1 else 'mudanças esperando'}"
    return html.Div(
        [
            html.Span(numero(n), className="ver-seta-n"),
            html.Span(className="ver-seta-linha", **aria(hidden="true")),
            html.Span(texto, className="ver-seta-texto"),
        ],
        className="ver-seta" + (" ver-seta-espera" if n else ""),
    )


def _trilha(dados: Leituras) -> html.Section:
    titulo = html.H2("Onde está cada versão")
    v = _ok(dados.versoes)
    pe = _pe([dados.versoes], dados.agora, "último commit de cada ramo e a rotina dele")
    if v is None:
        return html.Section([titulo, html.P("Sem a leitura do GitHub agora.", className="ver-vazio"), pe], className="quadro ver-quadro")
    esperando = {"staging": v.para_qa, "main": v.para_producao}
    pecas: list[Any] = []
    for ambiente in v.ambientes:
        if ambiente.ramo in esperando:
            pecas.append(_seta(esperando[ambiente.ramo]))
        pecas.append(
            html.Div(
                [
                    html.Div(
                        [
                            html.Span(
                                [html.Span(ambiente.nome, className="ver-amb-nome"), html.Span(f"{ambiente.ramo} · {ambiente.sha}", className="ver-amb-ramo")],
                                className="ver-amb-titulo",
                            ),
                            _selo(ambiente),
                        ],
                        className="ver-amb-topo",
                    ),
                    html.Div(
                        [html.Span(_quando(ambiente), className="ver-amb-quando"), html.Span(_o_que(ambiente, v), className="ver-amb-oque")],
                        className="ver-amb-texto",
                    ),
                ],
                className="ver-amb" + (" ver-amb-producao" if ambiente.ramo == "main" else ""),
            )
        )
    return html.Section([titulo, html.Div(pecas, className="ver-trilha"), pe], className="quadro ver-quadro", **aria(label="Onde está cada versão"))


# ── Publicações em produção ──────────────────────────────────────────────────


def _colunas(dados: Leituras, escolha: Escolha) -> html.Div:
    """Uma coluna por dia do período (no padrão, os dias do mês corrente até hoje)."""
    lista = dados.publicadas
    dias = dados.janela.dias
    n_dias = len(dias)
    por_dia: dict[date, list[PublicacaoNoMes]] = {}
    for p in lista:
        por_dia.setdefault(p.quando.astimezone(FUSO).date(), []).append(p)
    maior = max([1, *(len(x) for x in por_dia.values())])
    incidente = dias_com_incidente(dados)
    colunas, rotulos = [], []
    for dia in dias:
        d = dia
        do_dia = por_dia.get(dia, [])
        falhas = sum(1 for p in do_dia if p.deu_certo is False)
        ok = len(do_dia) - falhas
        escolhido = escolha.data == dia
        h_ok, h_falha = ok / maior * 85, falhas / maior * 85
        partes = (
            f"{len(do_dia)} {'publicação' if len(do_dia) == 1 else 'publicações'}"
            + (f", {falhas} {'falhou' if falhas == 1 else 'falharam'}" if falhas else ", todas deram certo")
            if do_dia
            else "nenhuma publicação"
        )
        rotulo = f"{dia:%d/%m}: {partes}" + ("; erro em produção" if d in incidente else "")
        colunas.append(
            html.Button(
                [
                    html.Span(className="ver-col-falha", style={"bottom": f"{h_ok:.1f}%", "height": f"{h_falha:.1f}%"}),
                    html.Span(className="ver-col-ok" + (" ver-col-ok-base" if falhas else ""), style={"height": f"{h_ok:.1f}%"}),
                    html.Span(str(len(do_dia)) if do_dia else "", className="ver-col-n", style={"bottom": f"calc({h_ok + h_falha:.1f}% + 3px)"}),
                ],
                id={"tipo": CLIQUE, "o": "dia", "v": dia.isoformat()},
                n_clicks=0,
                disabled=not do_dia,
                title=rotulo,
                className="ver-col" + (" escolhido" if escolhido else "") + (" ver-col-incidente" if d in incidente else ""),
                **aria(label=rotulo, pressed="true" if escolhido else "false"),
            )
        )
        marco = d.day == 1 or d.day % 5 == 0
        rotulos.append(
            html.Span(
                # Com mais de um mês de colunas, só os marcos têm número, para não encavalar.
                f"{d.day:02d}" if n_dias <= 31 or marco else "",
                className="ver-col-dia"
                + (" ver-col-dia-incidente" if d in incidente else (" ver-col-dia-com" if do_dia else ""))
                # No celular, só os marcos: 1, 5, 10, 15, 20, 25 e 30.
                + (" ver-col-dia-marco" if marco else ""),
            )
        )
    estilo = {"gridTemplateColumns": f"repeat({n_dias}, minmax(0, 1fr))"}
    falhas_no_periodo = sum(1 for p in lista if p.deu_certo is False)
    descricao = f"Publicações em produção por dia, {nome_do_periodo(dados.janela, dados.faixa)}: {len(lista)} no período, {falhas_no_periodo} falharam"
    return html.Div(
        [html.Div(colunas, className="ver-colunas", style=estilo), html.Div(rotulos, className="ver-dias", style=estilo, **aria(hidden="true"))],
        className="ver-grafico",
        role="group",
        **aria(label=descricao),
    )


def _incidente(dados: Leituras) -> html.Div | None:
    incidentes = incidentes_do_periodo(dados)
    if not incidentes:
        return None
    textos = []
    for i in incidentes:
        fim = i.fim.astimezone(FUSO).date() if i.fim else None
        quando = f"de {i.inicio:%d/%m} a {fim:%d/%m}" if fim and fim != i.inicio.astimezone(FUSO).date() else f"em {i.inicio:%d/%m}"
        if i.fim is None:
            quando = f"desde {i.inicio:%d/%m}, ainda aberto"
        conversas = f", e {numero(i.atendimentos)} {'conversa bateu' if i.atendimentos == 1 else 'conversas bateram'} na recusa" if i.atendimentos else ""
        textos.append(
            html.Span(
                [
                    html.Strong(f"Erro em produção {quando}:"),
                    f" o Verde recusou a credencial (401 ou 403) {numero(i.recusadas)} {'vez' if i.recusadas == 1 else 'vezes'}{conversas}.",
                ],
                className="ver-incidente-texto",
            )
        )
    return html.Div(
        [html.Span(className="ver-incidente-ponto", **aria(hidden="true")), html.Div(textos, className="ver-incidente-textos")], className="ver-incidente"
    )


def _resultado(p: PublicacaoNoMes) -> html.Span:
    texto, classe = {True: ("deu certo", "ok"), False: ("falhou", "falhou"), None: ("sem o deploy lido", "falta")}[p.deu_certo]
    return html.Span(texto, className=f"ver-res ver-res-{classe}")


def publicacoes(dados: Leituras, escolha: Escolha) -> list[Any]:
    """O corpo do quadro: a legenda, o gráfico, o erro em produção, a lista e a nota."""
    if dados.do_periodo.estado is Estado.INDISPONIVEL:
        return [
            html.P(["Não deu para ler o GitHub agora. ", dados.do_periodo.motivo or ""], className="ver-vazio"),
            _pe([dados.do_periodo], dados.agora, "pedidos que entraram na main e o deploy da produção"),
        ]
    lista = dados.publicadas
    legenda = html.Div(
        [
            html.Span([html.Span(className="ver-leg ver-leg-ok"), "deu certo"]),
            html.Span([html.Span(className="ver-leg ver-leg-falhou"), "falhou"]),
            html.Span([html.Span(className="ver-leg ver-leg-incidente"), "erro em produção"]),
        ],
        className="ver-legenda",
    )
    dia = escolha.data if escolha.data and dados.janela.primeiro_dia <= escolha.data <= dados.janela.ultimo_dia else None
    mostrar = [p for p in lista if p.quando.astimezone(FUSO).date() == dia] if dia else lista[:NA_LISTA]
    itens = [
        html.Div(
            [
                html.Span(
                    [html.Span(data_curta(p.quando), className="ver-pub-data"), html.Span(hora_curta(p.quando), className="ver-pub-hora")],
                    className="ver-pub-quando",
                ),
                html.Span([html.Span(limpar(p.titulo), className="ver-pub-oque"), _resultado(p)], className="ver-pub-meio"),
                html.Span([html.Span(f"#{p.numero}", className="ver-pub-pr"), html.Span(_nome(p.quem), className="ver-pub-quem")], className="ver-pub-lado"),
            ],
            className="ver-pub",
        )
        for p in mostrar
    ]
    if dia:
        nota = f"Só o dia {dia:%d/%m}. Clique de novo no dia para ver o período."
    elif len(lista) > NA_LISTA:
        nota = f"As {NA_LISTA} mais recentes do período. As outras {numero(len(lista) - NA_LISTA)} estão no histórico completo."
    elif lista:
        nota = "Clique num dia do gráfico para ver só ele."
    else:
        nota = "Nenhuma publicação em produção neste período" + (" e horário." if dados.faixa else ".")
    limite = (
        html.P(
            f"O erro em produção vem dos logs, que guardam só os últimos {DIAS_DO_REGISTRO} dias: antes disso, o gráfico não o marca.",
            className="ver-nota",
        )
        if antes_dos_logs(dados.janela, dados.agora)
        else None
    )
    return [
        legenda,
        _colunas(dados, escolha),
        limite,
        _incidente(dados),
        html.Div([*itens, html.Span(nota, className="ver-nota")], className="ver-pubs"),
        _pe([dados.do_periodo], dados.agora, "pedidos que entraram na main e o deploy da produção"),
    ]


# ── A coluna da direita ──────────────────────────────────────────────────────


def _aberto(p: PedidoAberto, agora: datetime) -> html.Div:
    dias = (agora - p.aberto_em).days
    alerta = agora - p.aberto_em > PARADO
    return html.Div(
        [
            html.Span(
                [html.Span(numero(dias), className="ver-aberto-n"), html.Span("dia" if dias == 1 else "dias", className="ver-aberto-d")],
                className="ver-aberto-idade",
            ),
            html.Span(
                [
                    html.Span(limpar(p.titulo), className="ver-aberto-titulo"),
                    html.Span(f"#{p.numero} · aberto em {p.aberto_em:%d/%m}", className="ver-aberto-pr"),
                ],
                className="ver-aberto-texto",
            ),
        ],
        className="ver-aberto" + (" ver-aberto-alerta" if alerta else ""),
    )


def direita(dados: Leituras) -> list[Any]:
    v = _ok(dados.versoes)
    abertos = [p for p in v.abertos if p.ramo == "develop"] if v else []
    if v is None:
        corpo: list[Any] = [html.P("Sem a leitura do GitHub agora.", className="ver-vazio")]
    elif not abertos:
        corpo = [html.P(["Nenhum pedido aberto para a develop agora em ", html.Code(REPOSITORIO), "."], className="ver-vazio")]
    else:
        corpo = [_aberto(p, dados.agora) for p in sorted(abertos, key=lambda p: p.aberto_em)]
    pedidos = html.Section(
        [
            html.H2("Abertos, ainda fora da develop"),
            *corpo,
            html.Span(f"acima de {PARADO.days} dias fica em alerta", className="ver-nota"),
            _pe([dados.versoes], dados.agora, "pedidos abertos para a develop"),
        ],
        className="quadro ver-quadro ver-abertos",
        **aria(label="Pedidos abertos"),
    )
    passos = [
        html.Li(
            [
                html.Span([html.Span(n, className="ver-passo-n"), html.Span(className="ver-passo-linha") if n != "3" else None], className="ver-passo-marca"),
                html.Span(
                    [
                        html.Span([html.Code(ramo), html.Span(nome, className="ver-passo-nome")], className="ver-passo-topo"),
                        html.Span(texto, className="ver-passo-texto"),
                        html.Span(quem, className="ver-passo-quem"),
                    ],
                    className="ver-passo-corpo",
                ),
            ],
            className="ver-passo",
        )
        for n, ramo, nome, texto, quem in BRANCHES
    ]
    branches = html.Section(
        [
            html.Div(
                [
                    html.Span("COMO AS BRANCHES FUNCIONAM", className="ver-escuro-rotulo"),
                    html.Span(
                        "Toda mudança passa pelas três, nesta ordem, sempre por pedido (PR). Ninguém escreve direto na staging nem na main.",
                        className="ver-escuro-sub",
                    ),
                ],
                className="ver-escuro-topo",
            ),
            html.Ol(passos, className="ver-passos"),
        ],
        className="ver-escuro",
        **aria(label="Como as branches funcionam"),
    )
    return [pedidos, branches]


# ── A tela ───────────────────────────────────────────────────────────────────


def acima(dados: Leituras) -> list[Any]:
    """Os cartões e onde está cada versão: o agora, que não muda com o filtro."""
    return [_cartoes(dados), _trilha(dados)]


def _lido_em(dados: Leituras) -> str:
    return f"lido em {data_curta(dados.versoes.lido_em)}"


def _topo(filtros: Any) -> html.Div:
    seta = html.Span("›", **aria(hidden="true"))
    trilha: list[Any] = ["Maria", " ", seta, " ", "Técnica", " ", seta, " ", "Versões e publicações"]
    return html.Div(
        [
            html.P(trilha, className="flx-trilha"),
            html.Div(
                html.Div([html.P("PERÍODO E HORÁRIO", className="tela-filtro-rotulo"), filtros], className="tela-filtro flx-grupo"),
                className="flx-filtros",
            ),
        ],
        className="flx-topo",
    )


def layout(
    periodo: str | None = None,
    de: str | None = None,
    ate: str | None = None,
    mes: str | None = None,
    horas: str | None = None,
    **_: str,
) -> html.Div:
    """O endereço guarda o filtro, como nas outras telas: ?periodo=, ?de=&ate=, ?mes= (o link antigo do mês) e ?horas=14-16."""
    agora = datetime.now(FUSO)
    inicial = intervalo.da_url(agora, PADRAO, periodo, de, ate, mes)
    dados = ler(inicial, horas)
    escolha = Escolha()
    filtros = html.Div(
        [
            intervalo.filtro_de_intervalo(ID_DO_PERIODO, agora, inicial),
            regua.filtro_de_horas(ID_DAS_HORAS, regua.valor(dados.faixa), por_hora(dados.do_periodo.valor or []), PUBLICACAO),
        ],
        className="filtros-lado",
    )
    topo_das_publicacoes = html.Div(
        [
            html.Div([html.H2("Publicações em produção"), html.Span(resumo(dados), id="ver-resumo", className="ver-sub")], className="ver-titulo"),
            html.Div(
                [
                    dcc.Link(
                        ["Histórico completo", icone("seguir")],
                        href="/versoes/historico",
                        className="ver-historico",
                        title="Ver o histórico completo das publicações",
                    ),
                ],
                className="ver-acoes",
            ),
        ],
        className="ver-quadro-topo",
    )
    return html.Div(
        [
            _topo(filtros),
            html.Header(
                [
                    html.Div(
                        [
                            html.H1("Versões e publicações", className="tela-nome"),
                            html.P(
                                "O que está em cada ambiente, o que espera para subir e como foi cada publicação · lido do GitHub", className="tela-pergunta"
                            ),
                        ],
                        className="ver-cabecalho-texto",
                    ),
                    html.Span(_lido_em(dados), id="ver-lido", className="ver-lido"),
                ],
                className="ver-cabecalho",
            ),
            dcc.Store(id="ver-escolha", data=escolha._asdict()),
            # O calendário lê e grava o dia escolhido da tela; aqui o dia é o do gráfico (ver-escolha), e este fica vazio.
            filtro_de_dia.armazem(TELA, None),
            html.Section(filtro(dados.janela, dados.faixa, escolha), id=ID_DOS_FILTROS, className="flx-filtro", **aria(label="Filtro das publicações")),
            html.Div(acima(dados), id="ver-acima", className="ver-corpo"),
            html.Div(
                [
                    html.Section(
                        [topo_das_publicacoes, html.Div(publicacoes(dados, escolha), id="ver-publicacoes", className="ver-publicacoes")],
                        className="quadro ver-quadro ver-quadro-publicacoes",
                        **aria(label="Publicações em produção"),
                    ),
                    html.Div(direita(dados), id="ver-direita", className="ver-direita"),
                ],
                className="ver-par",
            ),
            html.Section(
                [
                    html.Span("Mesma tela, quando o repositório for ligado:", className="ver-outras-rotulo"),
                    *(html.Span(o, className="ver-outra") for o in OUTRAS),
                ],
                className="ver-outras",
            ),
            html.Div(lista_de_fontes(dados.todas(), dados.agora), id="ver-fontes"),
        ],
        className="tela tela-larga flx-tela ver-tela",
    )


@callback(
    Output("ver-acima", "children"),
    Output("ver-lido", "children"),
    Output("ver-resumo", "children"),
    Output("ver-publicacoes", "children"),
    Output("ver-direita", "children"),
    Output("ver-fontes", "children"),
    Output(ID_DOS_FILTROS, "children"),
    Output(f"{ID_DO_PERIODO}-texto", "children"),
    Output(f"{ID_DAS_HORAS}-miolo", "children"),
    Output(f"{ID_DAS_HORAS}-rotulo", "children"),
    Input("relogio", "n_intervals"),
    Input(ID_DO_PERIODO, "data"),
    Input(ID_DAS_HORAS, "data"),
    Input("ver-escolha", "data"),
)
def atualizar(_: int | None, escolhido: Any, horas: Any, guardado: Any) -> tuple[Any, ...]:
    dados = ler(escolhido, horas)
    escolha = Escolha.de(guardado)
    faixa = dados.faixa
    return (
        acima(dados),
        _lido_em(dados),
        resumo(dados),
        publicacoes(dados, escolha),
        direita(dados),
        lista_de_fontes(dados.todas(), dados.agora),
        filtro(dados.janela, faixa, escolha),
        f"{periodo.descrever(dados.janela)}{', ' + escrever_faixa(faixa) if faixa else ''} · {intervalo.FUSO_ESCRITO.lower()}",
        regua.miolo(ID_DAS_HORAS, faixa, por_hora(dados.do_periodo.valor or []), PUBLICACAO),
        regua.rotulo(faixa),
    )


@callback(
    Output("ver-escolha", "data"),
    Input({"tipo": CLIQUE, "o": ALL, "v": ALL}, "n_clicks"),
    Input(ID_DO_PERIODO, "data"),
    State("ver-escolha", "data"),
    prevent_initial_call=True,
)
def escolher(_cliques: list[Any], _periodo: Any, guardado: Any) -> Any:
    gatilho = dash.ctx.triggered_id
    atual = Escolha.de(guardado)
    # Trocar o período tira o dia, como trocar o mês tirava no desenho.
    if gatilho == ID_DO_PERIODO:
        if atual.dia is None:
            raise PreventUpdate
        return Escolha()._asdict()
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    # Um botão que acabou de nascer na tela redesenhada também dispara, sem clique.
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    return proxima(atual, gatilho)._asdict()


@callback(
    Output(ID_DO_PERIODO, "data", allow_duplicate=True),
    Output(ID_DAS_HORAS, "data", allow_duplicate=True),
    Output("ver-escolha", "data", allow_duplicate=True),
    Input({"tipo": TIRAR, "v": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def tirar(_cliques: list[Any]) -> tuple[Any, Any, Any]:
    """O x de cada filtro e o Limpar: o período volta ao mês corrente, o horário ao dia todo, e o Limpar tira o dia."""
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    v = gatilho.get("v")
    return (
        intervalo.valor(PADRAO) if v in ("periodo", "tudo") else dash.no_update,
        None if v in ("horas", "tudo") else dash.no_update,
        Escolha()._asdict() if v == "tudo" else dash.no_update,
    )
