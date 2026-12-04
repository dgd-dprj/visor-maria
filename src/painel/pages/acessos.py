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
mudanças). Clicar de novo, ou no x do filtro, tira. Trocar o mês tira a aplicação, como no desenho.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from concurrent.futures import Future
from datetime import date, datetime, timedelta
from functools import partial
from typing import Any, NamedTuple

import dash
import flask
from dash import ALL, Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import conector_ia, login
from painel.componentes.blocos import aria, icone, lista_de_fontes, nota_de_fonte, texto_de_falha
from painel.componentes.cabecalho import filtro_de_mes, registrar_calendario
from painel.componentes.formato import MESES, data_curta, data_e_hora_curta, dinheiro, hora_curta, lista, numero, sem_hifen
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
)
from painel.dados.telas import ler_ja

dash.register_page(__name__, path="/acessos", name="Acessos e mudanças", order=13, title="Acessos e mudanças · Visor Maria")

ID_DO_MES = "gov-mes"
registrar_calendario(ID_DO_MES)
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
DIAS_DAS_RECUSAS = 7
DIAS_DAS_PUBLICACOES = 7
MUDANCAS_NA_TABELA = 8
RECUSAS_NA_TABELA = 30
# O token do GitHub perto de vencer pede atenção.
DIAS_PARA_O_TOKEN = 15
SERVICO_DO_COST_EXPLORER = "AWS Cost Explorer"
# O prefixo dos títulos dos pedidos: ":rocket: release:", ":sparkles: feat:", "fix:".
PREFIXO_DO_TITULO = re.compile(r"^((:[a-z_]+:\s*)+)?([a-z]+(\([^)]*\))?!?:\s*)?", re.IGNORECASE)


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
        return atual._replace(**{v: None}) if v in Escolha._fields else Escolha()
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
    mes: date
    ve: QuemVe
    acessos: Leitura[list[AcessoNoDia]]
    com_quem: Leitura[AcessosComQuem] | None  # só para a administração
    pessoas: Leitura[int]
    publicadas: Leitura[list[MudancaNaAplicacao]]
    pedidos: Leitura[list[MudancaNaAplicacao]]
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
            self.publicadas,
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


def mes_de(texto: Any, agora: datetime) -> date:
    """O mês do calendário ("2026-11"); sem ele, ou fora do formato, o mês corrente."""
    hoje = agora.astimezone(FUSO).date()
    if isinstance(texto, str):
        try:
            escolhido = date.fromisoformat(f"{texto[:7]}-01")
        except ValueError:
            escolhido = None
        if escolhido is not None and escolhido <= hoje:
            return escolhido
    return hoje.replace(day=1)


def ler(mes: Any, ve: QuemVe) -> Leituras:
    agora = datetime.now(FUSO)
    escolhido = mes_de(mes, agora)
    fonte = obter_fonte()
    pedidos: list[Future[Any]] = [
        ler_ja(fonte.acessos),
        ler_ja(fonte.pessoas_com_acesso),
        ler_ja(fonte.mudancas_nas_aplicacoes),
        ler_ja(partial(fonte.pedidos_do_mes, escolhido)),
        ler_ja(partial(fonte.mudancas_na_conta, escolhido)),
        ler_ja(fonte.maquina_do_visor),
        ler_ja(fonte.publicacoes_do_visor),
        ler_ja(fonte.leituras_com_falha),
        ler_ja(fonte.orcamento_do_visor),
        ler_ja(fonte.custos_da_conta),
    ]
    # Quem entrou, com o email, só é lido para a administração.
    com_quem = ler_ja(fonte.acessos_com_quem).result() if ve.administracao else None
    acessos, pessoas, publicadas, do_mes, conta, maquina, publicacoes, falhas, orcamento, custos = (f.result() for f in pedidos)
    return Leituras(agora, escolhido, ve, acessos, com_quem, pessoas, publicadas, do_mes, conta, maquina, publicacoes, falhas, orcamento, custos)


def _ok[T](leitura: Leitura[T] | None) -> T | None:
    return leitura.valor if leitura is not None and leitura.estado is Estado.OK else None


def _lida[T](leitura: Leitura[T] | None) -> bool:
    """Leu (com ou sem resultado): VAZIO também é uma resposta."""
    return leitura is not None and leitura.estado is not Estado.INDISPONIVEL


# ── As contas ────────────────────────────────────────────────────────────────


def _desde(dados: Leituras, dias: int) -> date:
    return dados.hoje - timedelta(days=dias - 1)


def recusas_por_motivo(dados: Leituras) -> Counter[str] | None:
    """As recusas dos últimos 7 dias, pela linha anônima: o motivo da recusa, ou a sessão expirada."""
    if not _lida(dados.acessos):
        return None
    desde = _desde(dados, DIAS_DAS_RECUSAS)
    motivos: Counter[str] = Counter()
    for a in dados.acessos.valor or []:
        if a.dia >= desde and a.evento == "entrada_recusada":
            motivos[a.detalhe] += a.vezes
        elif a.dia >= desde and a.evento == "sessao_expirada":
            motivos["sessao_expirada"] += a.vezes
    return motivos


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
    if not _lida(dados.publicadas):
        return None
    desde = _desde(dados, DIAS_DAS_PUBLICACOES)
    return [m for m in dados.publicadas.valor or [] if m.aplicacao == "Maria" and m.quando.astimezone(FUSO).date() >= desde]


def aplicacao_de(texto: str) -> str:
    baixo = texto.lower()
    if "visor" in baixo:
        return "Visor"
    if "maria" in baixo:
        return "Maria"
    if "coilab" in baixo:
        return "CoiLab"
    return "Conta"


def titulo_do_pedido(titulo: str) -> str:
    """Sem o código de emoji e o tipo do começo (":rocket: release:"), e sem hífen."""
    limpo = sem_hifen(PREFIXO_DO_TITULO.sub("", titulo, count=1)).strip()
    return (limpo[:1].upper() + limpo[1:]) if limpo else sem_hifen(titulo)


def _codigo(nome: str) -> html.Code:
    return html.Code(nome)


def texto_da_conta(m: MudancaNaConta) -> list[Any]:
    """A mudança da conta em palavras, com os nomes técnicos em código. Nunca o valor."""
    r, d = _codigo(m.recurso), _codigo(m.detalhe) if m.detalhe else None
    com = [" ", d] if d is not None else []
    textos: dict[str, list[Any]] = {
        "CreateRole": ["Papel ", r, " criado"],
        "DeleteRole": ["Papel ", r, " apagado"],
        "PutRolePolicy": ["Permissão", *com, " gravada no papel ", r],
        "DeleteRolePolicy": ["Permissão", *com, " tirada do papel ", r],
        "AttachRolePolicy": ["Política", *com, " ligada ao papel ", r],
        "DetachRolePolicy": ["Política", *com, " desligada do papel ", r],
        "PutUserPolicy": ["Permissão", *com, f" dada a {m.recurso}"],
        "AttachUserPolicy": ["Política", *com, f" ligada a {m.recurso}"],
        "DetachUserPolicy": ["Política", *com, f" tirada de {m.recurso}"],
        "CreatePolicyVersion": ["Política ", r, " mudou"],
        "CreateUserPoolClient": ["Cliente do login ", r, " criado"],
        "UpdateUserPoolClient": ["Cliente do login ", r, " mudou"],
        "CreateSecret": ["Segredo ", r, " criado"],
        "PutSecretValue": ["Credencial renovada pela rotina, no segredo ", r] if m.rotina else ["Segredo ", r, " gravado"],
        "UpdateSecret": ["Segredo ", r, " mudou"],
        "PutParameter": ["Parâmetro ", r, " gravado"],
        "DeleteParameter": ["Parâmetro ", r, " apagado"],
    }
    return textos.get(m.evento, [m.evento, " em ", r])


class Mudanca(NamedTuple):
    quando: datetime
    app: str
    texto: list[Any]
    quem: str
    onde: str


def mudancas(dados: Leituras) -> list[Mudanca]:
    """As do mês, das duas fontes, da mais nova para a mais velha."""
    linhas = [
        Mudanca(p.quando, p.aplicacao, [f"{titulo_do_pedido(p.titulo)} (#{p.numero})"], fontes.NOMES_NO_GITHUB.get(p.quem, p.quem), "GitHub")
        for p in _ok(dados.pedidos) or []
    ]
    linhas += [
        Mudanca(m.quando, aplicacao_de(f"{m.recurso} {m.detalhe}"), texto_da_conta(m), m.quem, "GitHub Actions" if m.rotina else "CloudTrail")
        for m in _ok(dados.conta) or []
    ]
    return sorted(linhas, key=lambda m: m.quando, reverse=True)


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


def _filtro(escolha: Escolha) -> html.Section:
    tirar: list[tuple[str, str, str]] = []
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
    dica = "Clique de novo no mesmo item, ou no x, para tirar." if tirar else "Clique num papel ou numa aplicação para filtrar a tela."
    return html.Section(
        [html.Span("FILTRO DA TELA", className="flx-filtro-rotulo"), *chips, html.Span(dica, className="flx-filtro-dica")],
        className="flx-filtro",
        **aria(label="Filtro dos gráficos"),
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
        (f"Tentativas recusadas, {DIAS_DAS_RECUSAS} dias", None if recusas is None else sum(recusas.values()), None),
        (f"Publicações em produção, {DIAS_DAS_PUBLICACOES} dias", None if maria is None else len(maria), sub_maria),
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


def resumo_das_mudancas(dados: Leituras) -> str:
    todas = mudancas(dados)
    quem = [q for q, _ in Counter(m.quem for m in todas).most_common()]
    nome_do_mes = f"{MESES[dados.mes.month - 1]} de {dados.mes.year}"
    total = f"{numero(len(todas))} {'mudança' if len(todas) == 1 else 'mudanças'}"
    return f"{nome_do_mes}: {total}" + (f", por {lista(quem)}" if quem else "") + " · nunca mostra valores de segredos"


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
        vazio = "Nenhuma mudança dessa aplicação no mês." if todas else "Nenhuma mudança lida no mês."
        pecas.append(html.Span(vazio, className="gov-vazio"))
    falhas = [leitura for leitura in (dados.pedidos, dados.conta) if leitura.estado is Estado.INDISPONIVEL]
    pecas += [texto_de_falha(leitura) for leitura in falhas]
    if len(filtradas) > MUDANCAS_NA_TABELA:
        nota = f"As {MUDANCAS_NA_TABELA} mais recentes do mês, de {numero(len(filtradas))}."
    else:
        nota = "Fontes: GitHub, CloudTrail e GitHub Actions."
    limite = dados.hoje - timedelta(days=fontes.DIAS_DO_CLOUDTRAIL)
    if dados.mes <= limite:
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
    if not dados.ve.administracao:
        aviso = html.P("Os emails das entradas recusadas aparecem só para a administração.", className="gov-vazio")
        return _secao(dados, [dados.acessos], [topo, aviso], "gov-quadro-recusadas", "Entradas recusadas")
    leitura = dados.com_quem
    if leitura is not None and leitura.estado is Estado.INDISPONIVEL:
        return _secao(dados, [dados.acessos, leitura], [topo, texto_de_falha(leitura)], "gov-quadro-recusadas", "Entradas recusadas")
    desde = _desde(dados, DIAS_DAS_RECUSAS)
    recusas = [r for r in (leitura.valor.recusas if leitura is not None and leitura.valor else ()) if r.quando.astimezone(FUSO).date() >= desde]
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
        pecas.append(html.Span(f"Nenhuma entrada recusada com email nos últimos {DIAS_DAS_RECUSAS} dias.", className="gov-vazio"))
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
    return [_cartoes(dados), _filtro(escolha), _monitor(dados), par]


def _selo(ve: QuemVe) -> html.Span:
    texto = f"Só administração: {lista(list(ve.nomes))}" if ve.nomes else "Só administração"
    return html.Span([icone("cadeado"), texto], className="gov-selo")


def layout(**_: str) -> html.Div:
    ve = quem_ve()
    dados = ler(None, ve)
    escolha = Escolha()
    partes: list[Any] = [
        "Maria",
        " ",
        html.Span("›", **aria(hidden="true")),
        " ",
        "Técnica",
        " ",
        html.Span("›", **aria(hidden="true")),
        " ",
        "Acessos e mudanças",
    ]
    mudancas_topo = html.Div(
        [
            html.Div(
                [html.H2("O que mudou, em todas as aplicações"), html.Span(resumo_das_mudancas(dados), id="gov-resumo", className="gov-sub")],
                className="gov-titulo",
            ),
            html.Div([html.P("MÊS", className="tela-filtro-rotulo"), filtro_de_mes(ID_DO_MES, dados.agora, dados.mes)], className="gov-mes"),
        ],
        className="gov-quadro-topo gov-topo-mudancas",
    )
    return html.Div(
        [
            html.Div(html.P(partes, className="flx-trilha"), className="flx-topo"),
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
    Input("relogio", "n_intervals"),
    Input(f"{ID_DO_MES}-mes", "value"),
    Input("gov-escolha", "data"),
)
def atualizar(_: int | None, mes: str | None, da_tela: Any) -> tuple[Any, ...]:
    dados = ler(mes, quem_ve())
    escolha = Escolha.de(da_tela)
    return acima(dados, escolha), resumo_das_mudancas(dados), _mudancas(dados, escolha), _recusadas(dados), lista_de_fontes(dados.todas(), dados.agora)


@callback(
    Output("gov-escolha", "data"),
    Input({"tipo": CLIQUE, "o": ALL, "v": ALL, "k": ALL}, "n_clicks"),
    Input(f"{ID_DO_MES}-mes", "value"),
    State("gov-escolha", "data"),
    prevent_initial_call=True,
)
def escolher(_cliques: list[Any], _mes: Any, guardado: Any) -> Any:
    gatilho = dash.ctx.triggered_id
    atual = Escolha.de(guardado)
    # Trocar o mês tira o filtro da aplicação, como no desenho.
    if gatilho == f"{ID_DO_MES}-mes":
        if atual.app is None:
            raise PreventUpdate
        return atual._replace(app=None).guardar()
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    # Um botão que acabou de nascer na tela redesenhada também dispara, sem clique.
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    return proxima(atual, gatilho).guardar()
