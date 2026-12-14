"""Tela Acessos e mudanças da Técnica, como no desenho (Governanca.dc.html, 03/12): quem entrou no
Visor, quem tentou e não conseguiu, o que mudou nas aplicações e como o próprio Visor está.

De cima para baixo: o título com o selo "Só administração", quatro cartões, o filtro da tela, os 8
quadros de "Como o Visor está", quem entrou e os papéis, o que mudou no mês e as entradas recusadas.

Decisões de 04/12: o log passa a guardar quem entrou, as telas que cada pessoa abriu e o email inteiro
das entradas recusadas, numa linha separada (`visor_quem`, login.registrar_quem), que só a
administração vê. A administração é a lista nova `/visor-maria/emails-administracao`. Quem não está
nela (e todo mundo, enquanto ela não existe) vê só os cartões, "Como o Visor está", "O que mudou" e as
contagens das recusas, sem pessoa nem email.

O que mudou junta três fontes: os pedidos que entraram na main (GitHub), as mudanças de permissão,
segredo, parâmetro e login na conta (CloudTrail, nunca o valor) e as renovações das rotinas, que o
CloudTrail mostra feitas pelo papel do GitHub Actions.

O que se clica (`Escolha`): um papel (na tabela ou na lista dos papéis) e uma aplicação (na tabela das
mudanças). Clicar de novo, ou no x do filtro, tira. Trocar o período tira a aplicação, como no desenho.

11/12: o calendário de dois meses e a régua de horas no lugar do calendário do mês, os mesmos das outras
telas. A tela abre no mês corrente, como antes. O período vale para as recusas, as publicações e o que
mudou; o horário, para o que tem hora (as publicações, o que mudou e a tabela das recusas). O que é o
estado de agora (quem entrou hoje, quem tem acesso, como o Visor está, quem entrou e os papéis) não segue
o período. O endereço guarda ?periodo=, ?de=&ate=, ?mes= e ?horas=14-16.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Sequence
from concurrent.futures import Future
from datetime import date, datetime, timedelta
from functools import partial
from typing import Any, NamedTuple

import dash
import flask
from dash import ALL, Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import conector_ia, login, periodo
from painel.componentes import filtro_de_dia, intervalo, regua
from painel.componentes.blocos import aria, icone, lista_de_fontes, nota_de_fonte, texto_de_falha
from painel.componentes.conversas import escrever_faixa, faixa_de_horas
from painel.componentes.formato import MESES, data_curta, data_e_hora_curta, dinheiro, hora_curta, lista, numero
from painel.componentes.mudancas import Mudanca, mudancas_de
from painel.dados import fontes, obter_fonte
from painel.dados.modelo import (
    FUSO,
    AcessoNoDia,
    AcessosComQuem,
    CustosDaConta,
    Estado,
    Leitura,
    MaquinaDoVisor,
    MudancaNaAplicacao,
    MudancaNaConta,
    OrcamentoDoVisor,
    PublicacoesDoVisor,
    RecusaDeQuem,
)
from painel.dados.telas import ler_ja

dash.register_page(__name__, path="/acessos", name="Acessos e mudanças", order=13, title="Acessos e mudanças · Visor Maria")

# 11/12: o período e o horário, os mesmos das outras telas. A tela abre no mês corrente, como abria.
TELA = "acessos"
ID_DO_PERIODO = "gov-periodo"
PADRAO = periodo.Escolha.MES
intervalo.registrar(ID_DO_PERIODO, TELA, PADRAO, com_ligados=False)
ID_DAS_HORAS = "gov-horas"
regua.registrar(ID_DAS_HORAS)
CLIQUE = "gov-clique"

APRESENTACAO = "Quem entrou no Visor, quem tentou e não conseguiu, o que mudou nas aplicações e como o próprio Visor está · login do Visor, CloudTrail e GitHub"

ADMINISTRACAO, TECNICA, GESTAO = conector_ia.ADMINISTRACAO, "tecnica", "gestao"
# Os papéis, na ordem do desenho. O texto diz o que cada papel muda hoje no Visor (o desenho dizia mais do
# que o Visor faz: abrir em outra visão, editar a lista e conectar aplicações; nada disso depende do papel).
PAPEIS = (
    (GESTAO, "Gestão", "quem está na lista de acesso; no conector de IA, chama as ferramentas de números, custos e avisos"),
    (TECNICA, "Técnica", "está também na lista da Técnica; no conector de IA, chama as ferramentas técnicas e liga ou desliga ferramentas"),
    (ADMINISTRACAO, "Administração", "está na lista da administração; vê esta tela inteira, com quem entrou e os emails recusados"),
)
NOME_DO_PAPEL = {chave: nome for chave, nome, _ in PAPEIS}
APLICACOES = ("Maria", "Visor", "CoiLab", "Conta")

# Os motivos das recusas: o texto e a cor do desenho (fora da lista em vermelho, email sem confirmação
# em amarelo, sessão expirada em cinza).
MOTIVOS = {
    "fora_da_lista": ("fora da lista", "fora"),
    "sem_email_confirmado": ("email sem confirmação no Google", "email"),
    "sessao_expirada": ("sessão expirada", "sessao"),
}
MUDANCAS_NA_TABELA = 8
RECUSAS_NA_TABELA = 30
# O token do GitHub perto de vencer pede atenção.
DIAS_PARA_O_TOKEN = 15
SERVICO_DO_COST_EXPLORER = "AWS Cost Explorer"


# ── O que se escolheu ────────────────────────────────────────────────────────


class Escolha(NamedTuple):
    papel: str | None = None
    app: str | None = None

    @staticmethod
    def de(guardado: Any) -> Escolha:
        if not isinstance(guardado, dict):
            return Escolha()
        papel, app = guardado.get("papel"), guardado.get("app")
        return Escolha(papel if papel in NOME_DO_PAPEL else None, app if app in APLICACOES else None)

    def guardar(self) -> dict[str, Any]:
        return self._asdict()


def proxima(atual: Escolha, gatilho: Any) -> Escolha:
    """A escolha depois de um clique. O mesmo ponto de novo tira o filtro."""
    if not isinstance(gatilho, dict):
        return atual
    o, v = gatilho.get("o"), str(gatilho.get("v", ""))
    if o == "papel" and v in NOME_DO_PAPEL:
        return atual._replace(papel=None if atual.papel == v else v)
    if o == "app" and v in APLICACOES:
        return atual._replace(app=None if atual.app == v else v)
    if o == "tirar":
        if v in Escolha._fields:
            return atual._replace(**{v: None})
        # O x do período e o do horário não mexem no papel nem na aplicação (escolher cuida deles).
        return Escolha() if v == "tudo" else atual
    return atual


# ── Quem está vendo ──────────────────────────────────────────────────────────


class QuemVe(NamedTuple):
    administracao: bool
    # Os primeiros nomes da administração, para o selo; None sem a lista (antes do apply).
    nomes: tuple[str, ...] | None


def quem_ve() -> QuemVe:
    """Fora de uma requisição (testes), como na máquina sem login: administração, sem a lista."""
    email = flask.session.get("email") if flask.has_request_context() and login.login_ligado() else None
    lista_da_adm = conector_ia.lista_da_administracao() if flask.has_request_context() else None
    nomes = tuple(sorted(fontes.primeiro_nome(e) for e in lista_da_adm)) if lista_da_adm else None
    return QuemVe(conector_ia.eh_administracao(email), nomes)


# ── As leituras ──────────────────────────────────────────────────────────────


class Leituras(NamedTuple):
    agora: datetime
    p: periodo.Periodo
    faixa: tuple[int, int] | None  # o horário da régua; None é o dia todo
    ve: QuemVe
    acessos: Leitura[list[AcessoNoDia]]
    com_quem: Leitura[AcessosComQuem] | None  # só para a administração
    pessoas: Leitura[int]
    pedidos: Leitura[list[MudancaNaAplicacao]]  # os dias do período, de todos os meses que ele toca
    conta: Leitura[list[MudancaNaConta]]
    maquina: Leitura[MaquinaDoVisor]
    publicacoes: Leitura[PublicacoesDoVisor]
    falhas: Leitura[int]
    orcamento: Leitura[OrcamentoDoVisor]
    custos: Leitura[CustosDaConta]

    def todas(self) -> list[Leitura[Any]]:
        leituras: list[Leitura[Any]] = [
            self.acessos,
            self.pessoas,
            self.pedidos,
            self.conta,
            self.maquina,
            self.publicacoes,
            self.falhas,
            self.orcamento,
            self.custos,
        ]
        return leituras + ([self.com_quem] if self.com_quem is not None else [])

    @property
    def hoje(self) -> date:
        return self.agora.astimezone(FUSO).date()


def meses_do_periodo(p: periodo.Periodo) -> list[date]:
    """O dia 1 de cada mês que o período toca: as mudanças são lidas por mês, com o cache de cada um."""
    meses, mes = [], p.primeiro_dia.replace(day=1)
    while mes <= p.ultimo_dia:
        meses.append(mes)
        mes = (mes.replace(day=28) + timedelta(days=4)).replace(day=1)
    return meses


def no_periodo(quando: datetime, p: periodo.Periodo) -> bool:
    return p.primeiro_dia <= quando.astimezone(FUSO).date() <= p.ultimo_dia


def nas_horas(quando: datetime, faixa: tuple[int, int] | None) -> bool:
    """A faixa vale para todos os dias: das 14h às 16h é das 14h às 16h de cada dia, em Brasília."""
    return faixa is None or faixa[0] <= quando.astimezone(FUSO).hour < faixa[1]


def juntar[T](leituras: Sequence[Leitura[list[T]]], p: periodo.Periodo, quando: Callable[[T], datetime]) -> Leitura[list[T]]:
    """As leituras de cada mês numa só, só com os dias do período, da mais nova para a mais velha. Um mês
    que não respondeu faz a leitura toda não responder: a tela avisa, em vez de mostrar só uma parte."""
    falha = next((x for x in leituras if x.estado is Estado.INDISPONIVEL), None)
    if falha is not None:
        return falha
    valores = sorted((v for x in leituras for v in x.valor or [] if no_periodo(quando(v), p)), key=quando, reverse=True)
    # A leitura mais antiga diz a hora: "lido às" nunca promete mais novidade do que tem.
    return Leitura(valores or None, Estado.OK if valores else Estado.VAZIO, leituras[0].fonte, min(x.lido_em for x in leituras))


def ler(escolhido: Any, ve: QuemVe, horas: Any = None) -> Leituras:
    """`escolhido` é o valor do calendário (intervalo.valor); None é o padrão, o mês corrente."""
    agora = datetime.now(FUSO)
    p = intervalo.montar(escolhido, agora, PADRAO)
    meses = meses_do_periodo(p)
    fonte = obter_fonte()
    pedidos: list[Future[Any]] = [
        ler_ja(fonte.acessos),
        ler_ja(fonte.pessoas_com_acesso),
        ler_ja(fonte.maquina_do_visor),
        ler_ja(fonte.publicacoes_do_visor),
        ler_ja(fonte.leituras_com_falha),
        ler_ja(fonte.orcamento_do_visor),
        ler_ja(fonte.custos_da_conta),
    ]
    dos_pedidos = [ler_ja(partial(fonte.pedidos_do_mes, m)) for m in meses]
    da_conta = [ler_ja(partial(fonte.mudancas_na_conta, m)) for m in meses]
    # Quem entrou, com o email, só é lido para a administração.
    com_quem = ler_ja(fonte.acessos_com_quem).result() if ve.administracao else None
    acessos, pessoas, maquina, publicacoes, falhas, orcamento, custos = (f.result() for f in pedidos)
    do_periodo = juntar([f.result() for f in dos_pedidos], p, lambda m: m.quando)
    conta = juntar([f.result() for f in da_conta], p, lambda m: m.quando)
    return Leituras(agora, p, faixa_de_horas(horas), ve, acessos, com_quem, pessoas, do_periodo, conta, maquina, publicacoes, falhas, orcamento, custos)


def _ok[T](leitura: Leitura[T] | None) -> T | None:
    return leitura.valor if leitura is not None and leitura.estado is Estado.OK else None


def _lida[T](leitura: Leitura[T] | None) -> bool:
    """Leu (com ou sem resultado): VAZIO também é uma resposta."""
    return leitura is not None and leitura.estado is not Estado.INDISPONIVEL


# ── As contas ────────────────────────────────────────────────────────────────


def no_padrao(p: periodo.Periodo) -> bool:
    """O mês corrente, o período com que a tela abre (também pelo atalho Este mês)."""
    return p.escolha is PADRAO and p.primeiro_dia == p.agora.astimezone(FUSO).date().replace(day=1)


def filtrada(dados: Leituras) -> bool:
    return not no_padrao(dados.p) or dados.faixa is not None


def antes_dos_logs(dados: Leituras) -> bool:
    """O período começa antes do que o log do Visor guarda (30 dias): as recusas de antes não aparecem."""
    return dados.p.primeiro_dia < fontes.primeiro_dia_nos_logs(dados.agora)


def recusas_por_motivo(dados: Leituras) -> Counter[str] | None:
    """As recusas dos dias do período, pela linha anônima: o motivo da recusa, ou a sessão expirada. A linha
    anônima conta por dia: o horário não vale aqui."""
    if not _lida(dados.acessos):
        return None
    motivos: Counter[str] = Counter()
    for a in dados.acessos.valor or []:
        if not dados.p.primeiro_dia <= a.dia <= dados.p.ultimo_dia:
            continue
        if a.evento == "entrada_recusada":
            motivos[a.detalhe] += a.vezes
        elif a.evento == "sessao_expirada":
            motivos["sessao_expirada"] += a.vezes
    return motivos


def recusas_com_email(dados: Leituras) -> list[RecusaDeQuem]:
    """As recusas com email (administração), no período e no horário."""
    com_quem = _ok(dados.com_quem)
    return [r for r in (com_quem.recusas if com_quem else ()) if no_periodo(r.quando, dados.p) and nas_horas(r.quando, dados.faixa)]


def entraram_hoje(dados: Leituras) -> int | None:
    """Pessoas diferentes que entraram ou abriram uma tela hoje (administração, com a linha nova); sem
    ela, quantas entradas foram aceitas hoje, pela linha anônima."""
    com_quem = _ok(dados.com_quem)
    if com_quem is not None:
        return len({a.email for a in com_quem.acessos if a.ultima.astimezone(FUSO).date() == dados.hoje})
    if not _lida(dados.acessos):
        return None
    return sum(a.vezes for a in dados.acessos.valor or [] if a.dia == dados.hoje and a.evento == "entrada_aceita")


def telas_abertas_hoje(dados: Leituras) -> int | None:
    if not _lida(dados.acessos):
        return None
    return sum(a.vezes for a in dados.acessos.valor or [] if a.dia == dados.hoje and a.evento == "tela_aberta")


def publicadas_na_maria(dados: Leituras) -> list[MudancaNaAplicacao] | None:
    """Os pedidos que entraram na main da Maria no período e no horário."""
    if not _lida(dados.pedidos):
        return None
    return [m for m in dados.pedidos.valor or [] if m.aplicacao == "Maria" and nas_horas(m.quando, dados.faixa)]


def mudancas(dados: Leituras) -> list[Mudanca]:
    """As do período e do horário, das duas fontes, da mais nova para a mais velha (componentes/mudancas.py)."""
    return [m for m in mudancas_de(dados.pedidos, dados.conta) if nas_horas(m.quando, dados.faixa)]


def por_hora(dados: Leituras) -> list[int]:
    """Para as barras da régua: as mudanças e, para a administração, as recusas com email de cada hora, nos
    dias do período (o dia todo)."""
    horas = [0] * 24
    quandos = [m.quando for m in mudancas_de(dados.pedidos, dados.conta)]
    com_quem = _ok(dados.com_quem)
    quandos += [r.quando for r in (com_quem.recusas if com_quem else ()) if no_periodo(r.quando, dados.p)]
    for quando in quandos:
        horas[quando.astimezone(FUSO).hour] += 1
    return horas


def nomes_da_regua(ve: QuemVe) -> tuple[str, str]:
    return ("mudança ou recusa", "mudanças e recusas") if ve.administracao else ("mudança", "mudanças")


class Pessoa(NamedTuple):
    email: str
    papel: str
    telas: list[str]
    ultima: datetime


def _nome_da_tela(caminho: str) -> str:
    for p in dash.page_registry.values():
        if (p.get("path") or "").rstrip("/") == caminho.rstrip("/") or (caminho == "/" and p.get("path") == "/"):
            return str(p["name"])
    return caminho


def pessoas(com_quem: AcessosComQuem) -> list[Pessoa]:
    """Uma linha por pessoa: o papel da tela aberta mais recente, as telas da mais aberta para a menos,
    e a última vez que entrou ou abriu uma tela."""
    por_email: dict[str, list[Any]] = {}
    for a in com_quem.acessos:
        por_email.setdefault(a.email, []).append(a)
    saida = []
    for email, feitos in por_email.items():
        telas = sorted((a for a in feitos if a.evento == "tela_aberta"), key=lambda a: (-a.vezes, a.detalhe))
        com_papel = [a for a in feitos if a.papel]
        papel = max(com_papel, key=lambda a: a.ultima).papel if com_papel else ""
        nomes = list(dict.fromkeys(_nome_da_tela(a.detalhe) for a in telas))
        saida.append(Pessoa(email, papel, nomes, max(a.ultima for a in feitos)))
    return sorted(saida, key=lambda p: p.ultima, reverse=True)


# ── Pedaços ──────────────────────────────────────────────────────────────────


def _botao(o: str, v: str, k: str, filhos: Any, classe: str, escolhido: bool, dica: str) -> html.Button:
    return html.Button(
        filhos,
        id={"tipo": CLIQUE, "o": o, "v": v, "k": k},
        n_clicks=0,
        className=classe + (" escolhido" if escolhido else ""),
        title=dica,
        **aria(pressed="true" if escolhido else "false"),
    )


def _dica(escolhido: bool, ver: str) -> str:
    return "Clique para tirar o filtro" if escolhido else ver


def _secao(dados: Leituras, leituras: Sequence[Leitura[Any] | None], filhos: list[Any], classe: str, rotulo: str) -> html.Section:
    lidas = [leitura for leitura in leituras if leitura is not None]
    # Um quadro só de texto (os papéis, o aviso da administração) não tem leitura nem fonte.
    if not lidas:
        return html.Section(filhos, className=f"gov-quadro {classe}", **aria(label=rotulo))
    pe = html.Footer(nota_de_fonte(lidas, dados.agora), className="quadro-pe")
    return html.Section([*filhos, pe], className=f"quadro gov-quadro {classe}", **aria(label=rotulo))


def _n(valor: int | None) -> html.Span:
    if valor is None:
        return html.Span("[n]", className="gov-cartao-n gov-falta")
    return html.Span(numero(valor), className="gov-cartao-n")


# ── O filtro da tela ─────────────────────────────────────────────────────────


def _filtro(dados: Leituras, escolha: Escolha) -> html.Section:
    """11/12: como nas outras telas, o período e o horário escolhidos no alto, com x, junto com o papel e a
    aplicação; Limpar tira tudo; Copiar link manda a mesma vista."""
    tirar: list[tuple[str, str, str]] = []
    if not no_padrao(dados.p):
        tirar.append(("periodo", f"Período {periodo.curto(dados.p)}", "Tirar o filtro do período"))
    if dados.faixa is not None:
        tirar.append(("horas", f"Horário {regua.rotulo(dados.faixa)}", "Tirar o filtro do horário"))
    if escolha.papel:
        tirar.append(("papel", f"Papel: {NOME_DO_PAPEL[escolha.papel]}", "Tirar o filtro do papel"))
    if escolha.app:
        tirar.append(("app", f"Aplicação: {escolha.app}", "Tirar o filtro da aplicação"))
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
    if filtrada(dados):
        dica = "Período e horário valem para as recusas, as publicações e o que mudou; o resto é o estado de agora."
    elif tirar:
        dica = "Clique de novo no mesmo item, ou no x, para tirar."
    else:
        dica = "Escolha o período e o horário no alto, ou clique num papel ou numa aplicação."
    return html.Section(
        [
            html.Span("FILTRO DA TELA", className="flx-filtro-rotulo"),
            html.Strong(periodo.curto(dados.p), className="flx-filtro-periodo") if no_padrao(dados.p) else None,
            *chips,
            html.Span(dica, className="flx-filtro-dica"),
            html.Span(intervalo.botao_copiar(ID_DO_PERIODO), className="result-filtros-acoes"),
        ],
        className="flx-filtro",
        **aria(label="Filtro da tela"),
    )


# ── Os cartões ───────────────────────────────────────────────────────────────


def _cartoes(dados: Leituras) -> html.Section:
    recusas = recusas_por_motivo(dados)
    maria = publicadas_na_maria(dados)
    if maria is None:
        sub_maria = "na Maria"
    elif not maria:
        sub_maria = "nenhuma na Maria"
    else:
        dias = sorted(m.quando.astimezone(FUSO).date() for m in maria)
        sub_maria = f"na Maria, de {dias[0]:%d/%m} a {dias[-1]:%d/%m}" if dias[0] != dias[-1] else f"na Maria, em {dias[0]:%d/%m}"
    cartoes = [
        ("Entraram hoje", entraram_hoje(dados), None),
        ("Com acesso", _ok(dados.pessoas), None),
        # A linha anônima conta por dia: com o horário, o cartão diz que é o dia todo.
        ("Tentativas recusadas no período", None if recusas is None else sum(recusas.values()), "o dia todo" if dados.faixa else None),
        ("Publicações em produção no período", None if maria is None else len(maria), sub_maria),
    ]
    return html.Section(
        [
            html.Div(
                [html.Span(titulo, className="gov-cartao-titulo"), _n(valor), *([html.Span(sub, className="gov-cartao-sub")] if sub else [])],
                className="gov-cartao",
            )
            for titulo, valor, sub in cartoes
        ],
        className="gov-cartoes",
        **aria(label="Resumo"),
    )


# ── Como o Visor está ────────────────────────────────────────────────────────

OK, FALTA, ATENCAO = "ok", "falta", "atencao"
NOME_DA_REGIAO = {"sa-east-1": "São Paulo", "us-east-1": "Virgínia"}


def monitor(dados: Leituras) -> list[tuple[str, str, str, str]]:
    """Os 8 quadros do desenho: (nome, valor, nota, tom)."""
    quadros: list[tuple[str, str, str, str]] = []
    horario = f"liga às {fontes.HORA_DE_LIGAR}h e desliga às {fontes.HORA_DE_DESLIGAR}h, todo dia"
    maquina = _ok(dados.maquina)
    if maquina is None:
        quadros.append(("MÁQUINA", "[n]", f"a máquina do Visor · {horario}", FALTA))
    else:
        no_ar = maquina.estado == "running"
        valor = "no ar" if no_ar else {"stopped": "desligada", "stopping": "desligando", "pending": "ligando"}.get(maquina.estado, maquina.estado)
        quadros.append(("MÁQUINA", valor, f"{maquina.tipo} em {NOME_DA_REGIAO.get(maquina.regiao, maquina.regiao)} · {horario}", OK if no_ar else ATENCAO))
    publicacoes = _ok(dados.publicacoes)
    execucoes = publicacoes.execucoes if publicacoes else ()
    if not execucoes:
        quadros.append(("ÚLTIMA PUBLICAÇÃO", "[n]", "a rotina de publicação do Visor, no GitHub", FALTA))
    else:
        ultima = execucoes[0]
        como = {True: "deu certo", False: "falhou", None: "rodando agora"}[ultima.deu_certo] + (f" (#{ultima.numero})" if ultima.numero else "")
        primeira = min(e.quando for e in execucoes)
        total = f"{numero(len(execucoes))} {'publicação' if len(execucoes) == 1 else 'publicações'} desde {data_curta(primeira)}"
        quadros.append(
            ("ÚLTIMA PUBLICAÇÃO", f"{data_curta(ultima.quando)} {hora_curta(ultima.quando)}", f"{como} · {total}", ATENCAO if ultima.deu_certo is False else OK)
        )
    falhas = _ok(dados.falhas)
    nota_falhas = "leituras recusadas ou sem resposta, pelo log do Visor"
    quadros.append(
        ("LEITURAS COM FALHA, 24H", "[n]" if falhas is None else numero(falhas), nota_falhas, FALTA if falhas is None else (ATENCAO if falhas else OK))
    )
    telas = telas_abertas_hoje(dados)
    quadros.append(
        ("TELAS ABERTAS HOJE", "[n]" if telas is None else numero(telas), "pelo registro de acessos, sem identificar ninguém", FALTA if telas is None else OK)
    )
    orcamento = _ok(dados.orcamento)
    if orcamento is None:
        quadros.append(("CUSTO DO VISOR NO MÊS", "[n] de $20", "o orçamento do Visor avisa por email aos 80%", FALTA))
    else:
        perto = orcamento.gasto >= 0.8 * orcamento.limite
        valor = f"{dinheiro(orcamento.gasto).replace('US$ ', '$')} de ${orcamento.limite:.0f}"
        quadros.append(("CUSTO DO VISOR NO MÊS", valor, "o orçamento do Visor avisa por email aos 80%", ATENCAO if perto else OK))
    vence = publicacoes.token_vence if publicacoes else None
    if vence is None:
        nota = "a leitura não trouxe o vencimento: o token desta máquina não tem prazo" if publicacoes else "lê as publicações e os pedidos"
        quadros.append(("TOKEN DO GITHUB", "[n]", nota, FALTA))
    else:
        faltam = (vence - dados.hoje).days
        nota = f"{'faltam' if faltam != 1 else 'falta'} {numero(max(faltam, 0))} {'dia' if faltam == 1 else 'dias'} · lê as publicações e os pedidos"
        quadros.append(("TOKEN DO GITHUB", f"vence {vence:%d/%m/%Y}", nota, ATENCAO if faltam <= DIAS_PARA_O_TOKEN else OK))
    custos = _ok(dados.custos)
    este_mes = dados.hoje.replace(day=1)
    gasto_ce = sum(s.valor for s in custos.servicos if s.mes == este_mes and s.servico == SERVICO_DO_COST_EXPLORER) if custos else None
    nota_ce = "4 consultas por vez, a US$ 0,01 cada" + ("" if gasto_ce is None else f" · {dinheiro(gasto_ce)} neste mês")
    quadros.append(("COST EXPLORER", "a cada 6 horas", nota_ce, OK))
    if login.login_ligado():
        quadros.append(("LOGIN", "Google", "pelo Cognito; a lista de emails decide quem entra", OK))
    else:
        quadros.append(("LOGIN", "desligado", "nesta máquina o Visor abre sem login; o publicado entra pelo Google", ATENCAO))
    return quadros


def _monitor(dados: Leituras) -> html.Section:
    topo = html.Div(
        [html.H2("Como o Visor está"), html.Span("a máquina, as publicações, as leituras e o custo do próprio Visor", className="gov-sub")],
        className="gov-quadro-topo",
    )
    quadros = [
        html.Div(
            [
                html.Span([html.Span(className="gov-ponto", **aria(hidden="true")), nome], className="gov-mon-nome"),
                html.Span(valor, className="gov-mon-valor"),
                html.Span(nota, className="gov-mon-nota"),
            ],
            className=f"gov-mon gov-mon-{tom}",
        )
        for nome, valor, nota, tom in monitor(dados)
    ]
    leituras = [dados.maquina, dados.publicacoes, dados.falhas, dados.acessos, dados.orcamento, dados.custos]
    return _secao(dados, leituras, [topo, html.Div(quadros, className="gov-mons")], "gov-quadro-monitor", "Monitoramento do Visor")


# ── Quem entrou e os papéis (só a administração) ─────────────────────────────


def _papel(papel: str, email: str, escolha: Escolha) -> Any:
    if papel not in NOME_DO_PAPEL:
        return html.Span("sem papel", className="gov-falta")
    escolhido = escolha.papel == papel
    return _botao("papel", papel, email, NOME_DO_PAPEL[papel], "gov-papel", escolhido, _dica(escolhido, f"Clique para ver só o papel {NOME_DO_PAPEL[papel]}"))


def _quem_entrou(dados: Leituras, escolha: Escolha) -> html.Section:
    titulo = html.H2("Quem entrou e onde foi")
    leitura = dados.com_quem
    if leitura is not None and leitura.estado is Estado.INDISPONIVEL:
        return _secao(dados, [leitura], [titulo, texto_de_falha(leitura)], "gov-quadro-quem", "Quem entrou")
    todas = pessoas(leitura.valor) if leitura is not None and leitura.valor else []
    linhas = [p for p in todas if not escolha.papel or p.papel == escolha.papel]
    cabeca = html.Thead(html.Tr([html.Th(t) for t in ("Pessoa", "Papel", "Telas que abriu", "Última vez")]))
    corpo = html.Tbody(
        [
            html.Tr(
                [
                    html.Td(p.email, className="gov-pessoa"),
                    html.Td(_papel(p.papel, p.email, escolha)),
                    html.Td(lista(p.telas) if p.telas else "nenhuma tela", className="" if p.telas else "gov-falta"),
                    html.Td(f"{data_curta(p.ultima)} {hora_curta(p.ultima)}", className="gov-mono"),
                ]
            )
            for p in linhas
        ]
    )
    pecas: list[Any] = [titulo, html.Div(html.Table([cabeca, corpo], className="gov-tabela gov-tabela-quem"), className="gov-rolagem")]
    if not todas:
        pecas.append(html.Span("Ninguém entrou desde que o registro com quem foi começou. Ele vale a partir das próximas entradas.", className="gov-vazio"))
    elif not linhas:
        pecas.append(html.Span("Ninguém com esse papel entrou.", className="gov-vazio"))
    if filtrada(dados):
        # O log junta as vezes de cada pessoa nos 30 dias: não dá para recortar pelo período sem inventar.
        pecas.append(html.Span(f"Esta tabela não segue o período nem o horário: mostra os últimos {fontes.DIAS_DO_REGISTRO} dias.", className="gov-nota"))
    return _secao(dados, [leitura], pecas, "gov-quadro-quem", "Quem entrou")


def _papeis(dados: Leituras, escolha: Escolha) -> html.Section:
    itens = []
    for chave, nome, texto in PAPEIS:
        escolhido = escolha.papel == chave
        filhos = [html.Strong(nome), html.Span(texto, className="gov-papel-texto")]
        itens.append(html.Li(_botao("papel", chave, "lista", filhos, "gov-papel-item", escolhido, _dica(escolhido, f"Clique para ver só o papel {nome}"))))
    nota = "O papel vem de duas listas no Parameter Store, a da Técnica e a da administração; quem está só na lista de acesso é Gestão."
    return _secao(dados, [], [html.H2("Papéis"), html.Ul(itens, className="gov-papeis"), html.Span(nota, className="gov-nota")], "gov-quadro-papeis", "Papéis")


def _so_administracao(dados: Leituras) -> html.Section:
    texto = "Quem entrou, as telas que cada pessoa abriu, os papéis e os emails das entradas recusadas aparecem só para a administração."
    if dados.ve.nomes is None and login.login_ligado():
        texto += " A lista da administração ainda não existe no Parameter Store: falta o apply do Ícaro."
    return _secao(dados, [], [html.H2("Quem entrou e onde foi"), html.P(texto, className="gov-vazio")], "gov-quadro-quem", "Quem entrou")


# ── O que mudou ──────────────────────────────────────────────────────────────


def nome_do_periodo(p: periodo.Periodo, faixa: tuple[int, int] | None) -> str:
    """ "dezembro de 2026", "7 dias · 05/12 a 11/12, das 14h às 16h"."""
    texto = f"{MESES[p.primeiro_dia.month - 1]} de {p.primeiro_dia.year}" if p.escolha is periodo.Escolha.MES else periodo.curto(p)
    return texto + (f", {escrever_faixa(faixa)}" if faixa else "")


def resumo_das_mudancas(dados: Leituras) -> str:
    todas = mudancas(dados)
    quem = [q for q, _ in Counter(m.quem for m in todas).most_common()]
    total = f"{numero(len(todas))} {'mudança' if len(todas) == 1 else 'mudanças'}"
    return f"{nome_do_periodo(dados.p, dados.faixa)}: {total}" + (f", por {lista(quem)}" if quem else "") + " · nunca mostra valores de segredos"


def _mudancas(dados: Leituras, escolha: Escolha) -> list[Any]:
    todas = mudancas(dados)
    filtradas = [m for m in todas if not escolha.app or m.app == escolha.app]
    linhas = []
    for i, m in enumerate(filtradas[:MUDANCAS_NA_TABELA]):
        escolhido = escolha.app == m.app
        app = _botao("app", m.app, str(i), m.app, "gov-app", escolhido, _dica(escolhido, f"Clique para ver só {m.app}"))
        linhas.append(
            html.Tr(
                [
                    html.Td(data_e_hora_curta(m.quando), className="gov-mono gov-quando"),
                    html.Td(app),
                    html.Td(m.texto, className="gov-texto"),
                    html.Td(m.quem, className="gov-quem"),
                    html.Td(m.onde, className="gov-onde"),
                ]
            )
        )
    cabeca = html.Thead(html.Tr([html.Th(t) for t in ("Quando", "Aplicação", "O que mudou", "Quem fez", "Onde")]))
    pecas: list[Any] = [html.Div(html.Table([cabeca, html.Tbody(linhas)], className="gov-tabela gov-tabela-mudancas"), className="gov-rolagem")]
    if not filtradas:
        vazio = "Nenhuma mudança dessa aplicação no período." if todas else "Nenhuma mudança lida no período."
        pecas.append(html.Span(vazio, className="gov-vazio"))
    falhas = [leitura for leitura in (dados.pedidos, dados.conta) if leitura.estado is Estado.INDISPONIVEL]
    pecas += [texto_de_falha(leitura) for leitura in falhas]
    if len(filtradas) > MUDANCAS_NA_TABELA:
        nota = f"As {MUDANCAS_NA_TABELA} mais recentes do período, de {numero(len(filtradas))}."
    else:
        nota = "Fontes: GitHub, CloudTrail e GitHub Actions."
    limite = dados.hoje - timedelta(days=fontes.DIAS_DO_CLOUDTRAIL)
    if dados.p.primeiro_dia <= limite:
        nota += f" O CloudTrail guarda {fontes.DIAS_DO_CLOUDTRAIL} dias: o que mudou na conta antes de {limite:%d/%m} não aparece."
    pecas.append(html.Span(nota, className="gov-nota"))
    pecas.append(html.Footer(nota_de_fonte([dados.pedidos, dados.conta], dados.agora), className="quadro-pe"))
    return pecas


# ── Entradas recusadas ───────────────────────────────────────────────────────


def _motivo(motivo: str) -> html.Span:
    texto, cor = MOTIVOS.get(motivo, (motivo.replace("_", " ") or "sem motivo", "sessao"))
    return html.Span(texto, className=f"gov-motivo gov-motivo-{cor}")


def _recusadas(dados: Leituras) -> html.Section:
    contagem = recusas_por_motivo(dados)
    chips = html.Div(
        [
            html.Span(
                [texto + " ", html.Strong("[n]" if contagem is None else numero(contagem[chave]), className="" if contagem is not None else "gov-falta")],
                className="gov-contagem",
            )
            for chave, (texto, _) in MOTIVOS.items()
        ],
        className="gov-contagens",
    )
    topo = html.Div([html.H2("Entradas recusadas"), chips], className="gov-quadro-topo")
    # O log do Visor guarda 30 dias; a contagem por motivo é por dia, sem o horário.
    limites: list[Any] = []
    if antes_dos_logs(dados):
        inicio = fontes.primeiro_dia_nos_logs(dados.agora)
        limites.append(
            html.Span(f"O log do Visor guarda {fontes.DIAS_DO_REGISTRO} dias: antes de {inicio:%d/%m}, as recusas não aparecem.", className="gov-nota")
        )
    if dados.faixa is not None:
        limites.append(html.Span("A contagem por motivo é do dia todo: o log conta as recusas por dia.", className="gov-nota"))
    if not dados.ve.administracao:
        aviso = html.P("Os emails das entradas recusadas aparecem só para a administração.", className="gov-vazio")
        return _secao(dados, [dados.acessos], [topo, aviso, *limites], "gov-quadro-recusadas", "Entradas recusadas")
    leitura = dados.com_quem
    if leitura is not None and leitura.estado is Estado.INDISPONIVEL:
        return _secao(dados, [dados.acessos, leitura], [topo, texto_de_falha(leitura), *limites], "gov-quadro-recusadas", "Entradas recusadas")
    recusas = recusas_com_email(dados)
    cabeca = html.Thead(html.Tr([html.Th(t) for t in ("Email", "Dia", "Hora", "Por que foi recusada")]))
    corpo = html.Tbody(
        [
            html.Tr(
                [
                    html.Td(r.email or "sem email", className="gov-mono" + ("" if r.email else " gov-falta")),
                    html.Td(data_curta(r.quando), className="gov-mono"),
                    html.Td(hora_curta(r.quando), className="gov-mono"),
                    html.Td(_motivo(r.motivo)),
                ]
            )
            for r in recusas[:RECUSAS_NA_TABELA]
        ]
    )
    pecas: list[Any] = [topo, html.Div(html.Table([cabeca, corpo], className="gov-tabela gov-tabela-recusadas"), className="gov-rolagem")]
    if not recusas:
        pecas.append(html.Span("Nenhuma entrada recusada com email no período" + (" e no horário." if dados.faixa else "."), className="gov-vazio"))
    pecas += limites
    pecas.append(
        html.Span(
            "O email inteiro aparece só aqui, para a administração. Serve para liberar quem é da equipe ou ver tentativas de fora.",
            className="gov-nota",
        )
    )
    return _secao(dados, [dados.acessos, leitura], pecas, "gov-quadro-recusadas", "Entradas recusadas")


# ── A tela ───────────────────────────────────────────────────────────────────


def acima(dados: Leituras, escolha: Escolha) -> list[Any]:
    """Os cartões, o filtro, Como o Visor está, e quem entrou com os papéis (a ordem do desenho)."""
    par: Any
    if dados.ve.administracao:
        par = html.Div([_quem_entrou(dados, escolha), _papeis(dados, escolha)], className="gov-par")
    else:
        par = _so_administracao(dados)
    return [_cartoes(dados), _filtro(dados, escolha), _monitor(dados), par]


def _selo(ve: QuemVe) -> html.Span:
    texto = f"Só administração: {lista(list(ve.nomes))}" if ve.nomes else "Só administração"
    return html.Span([icone("cadeado"), texto], className="gov-selo")


def _topo(filtros: Any) -> html.Div:
    """A trilha e, à direita, o período e o horário, como nas outras telas."""
    seta = html.Span("›", **aria(hidden="true"))
    trilha = html.P(["Maria", " ", seta, " ", "Técnica", " ", seta, " ", "Acessos e mudanças"], className="flx-trilha")
    grupo = html.Div([html.P("PERÍODO E HORÁRIO", className="tela-filtro-rotulo"), filtros], className="tela-filtro flx-grupo")
    return html.Div([trilha, html.Div(grupo, className="flx-filtros")], className="flx-topo")


def texto_do_periodo(dados: Leituras) -> str:
    """Embaixo do botão do calendário: "dezembro de 2026, hoje até 15:40, das 14h às 16h · horário de brasília"."""
    return f"{periodo.descrever(dados.p)}{', ' + escrever_faixa(dados.faixa) if dados.faixa else ''} · {intervalo.FUSO_ESCRITO.lower()}"


def layout(
    periodo: str | None = None,
    de: str | None = None,
    ate: str | None = None,
    mes: str | None = None,
    horas: str | None = None,
    **_: str,
) -> html.Div:
    """O endereço guarda o filtro, como nas outras telas: ?periodo=, ?de=&ate=, ?mes= (também os links antigos)
    e ?horas=14-16."""
    ve = quem_ve()
    agora = datetime.now(FUSO)
    inicial = intervalo.da_url(agora, PADRAO, periodo, de, ate, mes)
    dados = ler(inicial, ve, horas)
    escolha = Escolha()
    filtros = html.Div(
        [
            intervalo.filtro_de_intervalo(ID_DO_PERIODO, agora, inicial),
            regua.filtro_de_horas(ID_DAS_HORAS, regua.valor(dados.faixa), por_hora(dados), nomes_da_regua(ve)),
        ],
        className="filtros-lado",
    )
    mudancas_topo = html.Div(
        [
            html.Div(
                [html.H2("O que mudou, em todas as aplicações"), html.Span(resumo_das_mudancas(dados), id="gov-resumo", className="gov-sub")],
                className="gov-titulo",
            ),
            html.Div(
                [
                    # A tabela inteira (MudancasHistorico.dc.html, 07/12), só para a administração.
                    *(
                        [
                            dcc.Link(
                                ["Todas as mudanças", icone("seguir")],
                                href="/acessos/mudancas",
                                className="ver-historico",
                                title="Ver todas as mudanças do mês",
                            )
                        ]
                        if ve.administracao
                        else []
                    ),
                ],
                className="gov-acoes",
            ),
        ],
        className="gov-quadro-topo gov-topo-mudancas",
    )
    return html.Div(
        [
            _topo(filtros),
            html.Header(
                [
                    html.Div(
                        [html.H1("Acessos e mudanças", className="tela-nome"), html.P(APRESENTACAO, className="tela-pergunta")], className="gov-cabecalho-texto"
                    ),
                    _selo(ve),
                ],
                className="gov-cabecalho",
            ),
            dcc.Store(id="gov-escolha", data=escolha.guardar()),
            # O calendário lê e grava o dia escolhido da tela; esta tela não tem filtro de dia, e ele fica vazio.
            filtro_de_dia.armazem(TELA, None),
            html.Div(acima(dados, escolha), id="gov-acima", className="gov-corpo"),
            html.Section(
                [mudancas_topo, html.Div(_mudancas(dados, escolha), id="gov-mudancas", className="gov-mudancas")],
                className="quadro gov-quadro gov-quadro-mudancas",
                **aria(label="O que mudou"),
            ),
            html.Div(_recusadas(dados), id="gov-abaixo", className="gov-corpo"),
            html.Div(lista_de_fontes(dados.todas(), dados.agora), id="gov-fontes"),
        ],
        className="tela tela-larga tela-porapp flx-tela gov-tela",
    )


@callback(
    Output("gov-acima", "children"),
    Output("gov-resumo", "children"),
    Output("gov-mudancas", "children"),
    Output("gov-abaixo", "children"),
    Output("gov-fontes", "children"),
    Output(f"{ID_DO_PERIODO}-texto", "children"),
    Output(f"{ID_DAS_HORAS}-miolo", "children"),
    Output(f"{ID_DAS_HORAS}-rotulo", "children"),
    Input("relogio", "n_intervals"),
    Input(ID_DO_PERIODO, "data"),
    Input(ID_DAS_HORAS, "data"),
    Input("gov-escolha", "data"),
)
def atualizar(_: int | None, escolhido: Any, horas: Any, da_tela: Any) -> tuple[Any, ...]:
    ve = quem_ve()
    dados = ler(escolhido, ve, horas)
    escolha = Escolha.de(da_tela)
    return (
        acima(dados, escolha),
        resumo_das_mudancas(dados),
        _mudancas(dados, escolha),
        _recusadas(dados),
        lista_de_fontes(dados.todas(), dados.agora),
        texto_do_periodo(dados),
        regua.miolo(ID_DAS_HORAS, dados.faixa, por_hora(dados), nomes_da_regua(ve)),
        regua.rotulo(dados.faixa),
    )


@callback(
    Output("gov-escolha", "data"),
    Output(ID_DO_PERIODO, "data", allow_duplicate=True),
    Output(ID_DAS_HORAS, "data", allow_duplicate=True),
    Input({"tipo": CLIQUE, "o": ALL, "v": ALL, "k": ALL}, "n_clicks"),
    State("gov-escolha", "data"),
    prevent_initial_call=True,
)
def escolher(_cliques: list[Any], guardado: Any) -> tuple[Any, Any, Any]:
    """Os cliques num papel ou numa aplicação, o x de cada filtro e o Limpar: o período volta ao mês
    corrente, o horário ao dia todo."""
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    # Um botão que acabou de nascer na tela redesenhada também dispara, sem clique.
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    tirar = gatilho.get("v") if gatilho.get("o") == "tirar" else None
    return (
        proxima(Escolha.de(guardado), gatilho).guardar(),
        intervalo.valor(PADRAO) if tirar in ("periodo", "tudo") else dash.no_update,
        None if tirar in ("horas", "tudo") else dash.no_update,
    )


@callback(
    Output("gov-escolha", "data", allow_duplicate=True),
    Input(ID_DO_PERIODO, "data"),
    State("gov-escolha", "data"),
    prevent_initial_call=True,
)
def trocar_o_periodo(_escolhido: Any, guardado: Any) -> Any:
    """Trocar o período tira o filtro da aplicação, como trocar o mês tirava (desenho)."""
    atual = Escolha.de(guardado)
    if atual.app is None:
        raise PreventUpdate
    return atual._replace(app=None).guardar()
