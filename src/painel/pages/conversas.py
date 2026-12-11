"""Tela Conversas (Técnica, 07/12): a conversa inteira de um atendimento, como a Maria gravou (#649), com
quem escreveu cada mensagem (a pessoa atendida, a Maria ou o atendimento humano), o tom que a Maria leu e, sob
pedido, o classificador de tom rodado ali mesmo, para ver como ele se comporta.

Sem desenho no canvas: segue o padrão das outras telas (pedido de 07/12). Dado sensível, então:

- **Só a administração** vê a lista e o texto (a lista `/visor-maria/emails-administracao`, a mesma da tela
  Acessos e mudanças). A tela confere de novo a cada pedido, não só ao abrir: um callback chamado por fora
  não lê nada sem estar na lista. Sem a lista (antes do apply), ninguém com login vê.
- **Cada abertura fica registrada** no log do Visor, com o email e o chatId (`visor_quem evento=conversa_aberta`),
  e cada vez que alguém roda o classificador também (`conversa_classificada`).
- **O texto não fica no Visor**: é lido na API do release a cada abertura (dados/conversas.py), fora do cache
  em disco, e não vai para o log. O classificador (dados/classificador.py) não grava nada.
- **Só o release.** A produção não grava a conversa até as decisões de LGPD da #649.

O que se escolhe fica em seis armazéns: a conversa aberta, o modo (balões ou tabela), o fluxo da lista, o que
o classificador disse (só os rótulos, nunca o texto) e, desde a #88, o ambiente (release ou produção) e quantas a
lista mostra. Um callback só (`agir`) recebe todos os cliques.

#88: a lista vai até onde os logs guardam (30 dias), de 30 em 30, no release e na produção; os próximos assuntos
(`-assunto-N`) abrem dentro da conversa de origem, numa linha só, com o chatId de cada parte. Da produção, só o
chatId, as horas e o fluxo (ela não grava o texto, #649); a abertura fica registrada como `producao:<chatId>`.

11/12: o período (calendário de dois meses) e o horário (régua de horas) filtram a lista pela última linha de cada
conversa; o endereço guarda ?periodo=, ?de=&ate=, ?mes= e ?horas=. A conversa aberta ganha o modo "Linha do tempo"
(o caso passo a passo, com hora, minuto e segundo, dos logs) e o código do caso, para citá-la sem o chatId. Na
produção, que não grava o texto, a linha do tempo aparece direto.
"""

from __future__ import annotations

import statistics
from collections import Counter
from datetime import date, datetime, timedelta
from typing import Any, NamedTuple

import dash
from dash import ALL, Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import periodo
from painel.componentes import filtro_de_dia, intervalo, regua
from painel.componentes.administracao import QuemVe, quem_ve, registrar, selo, so_administracao
from painel.componentes.blocos import aria, icone, lista_de_fontes, nota_de_fonte, texto_de_falha
from painel.componentes.conversas import escrever_faixa, faixa_de_horas
from painel.componentes.formato import data_curta, data_e_hora_curta, hora_curta, lista, numero
from painel.componentes.graficos_do_tom import graficos
from painel.dados import classificador, fontes
from painel.dados.conversas import (
    ConversaRecente,
    MensagemDaConversa,
    PassoDoCaso,
    codigo,
    conversa_da_lista,
    ler_conversa,
    ler_historico_de_conversas,
    ler_linha_do_tempo,
    origem_e_parte,
)
from painel.dados.modelo import FUSO, NOME_DO_AMBIENTE, Ambiente, Estado, Leitura, nome_do_fluxo

dash.register_page(__name__, path="/conversas", name="Conversas", order=14, title="Conversas · Visor Maria")

APRESENTACAO = (
    "A conversa inteira de cada atendimento do release: quem escreveu cada mensagem, o texto e o tom que a Maria leu; "
    "da produção, só quando e em que fluxo · gravação e logs da Maria"
)
CLIQUE, ACAO = "cnv-abrir", "cnv-acao"
ID_DO_CAMPO, ID_DO_BOTAO = "cnv-campo", "cnv-ir"
ID_DA_ESCOLHA, ID_DO_MODO, ID_DO_FILTRO, ID_DO_CLASSIFICADO = "cnv-escolhida", "cnv-modo", "cnv-filtro", "cnv-classificado"
ID_DA_LISTA, ID_DA_CONVERSA, ID_DAS_FONTES = "cnv-lista", "cnv-conversa", "cnv-fontes"
# #88: quantas a lista mostra (de 30 em 30, com "Ver mais").
ID_DE_QUANTAS = "cnv-quantas"
DE_CADA_VEZ = 30
# #88: release ou produção (10/12: só esse filtro, sem separar reais e testes). A conversa da produção fica na escolha
# com este começo (o espaço não existe em chatId nenhum: a API recusa), porque ela não abre pela API do release.
ID_DO_AMBIENTE = "cnv-ambiente"
AMBIENTES = ((str(Ambiente.RELEASE), "Release"), (str(Ambiente.PRODUCAO), "Produção"))
DA_PRODUCAO = "producao "
# 11/12: o período e o horário da lista, os mesmos das outras telas.
TELA = "conversas"
ID_DO_PERIODO = "cnv-periodo"
PADRAO = periodo.Escolha.TRINTA_DIAS
intervalo.registrar(ID_DO_PERIODO, TELA, PADRAO, com_ligados=False)
ID_DAS_HORAS = "cnv-horas"
regua.registrar(ID_DAS_HORAS)
TIRAR, ID_DOS_FILTROS = "cnv-tirar", "cnv-filtros"
SEM_TEXTO_NA_PRODUCAO = "A produção não grava o texto das conversas (decisões de LGPD da #649): aqui ficam só o chatId, as horas e o fluxo, tirados dos logs."


def escolha_de(chat_id: str, ambiente: Ambiente) -> str:
    return f"{DA_PRODUCAO}{chat_id}" if ambiente is Ambiente.PRODUCAO else chat_id


def ler_escolha(escolha: str) -> tuple[Ambiente, str]:
    if escolha.startswith(DA_PRODUCAO):
        return Ambiente.PRODUCAO, escolha[len(DA_PRODUCAO) :].strip()
    return Ambiente.RELEASE, escolha.strip()


EVENTO_DA_ABERTURA, EVENTO_DO_CLASSIFICADOR = "conversa_aberta", "conversa_classificada"
BALOES, TABELA, LINHA = "baloes", "tabela", "linha"
MODOS = ((BALOES, "Conversa"), (TABELA, "Tabela"), (LINHA, "Linha do tempo"))
TODOS = ""
SEM_FLUXO = "-"

# Quem escreveu, como a tela chama, e a classe de cada balão.
AUTORES = {
    "assistido": ("Pessoa atendida", "cnv-assistido"),
    "maria": ("Maria", "cnv-maria"),
    "humano": ("Atendimento humano", "cnv-humano"),
}
# O tom (#649): a emoção sempre que houver rótulo; o risco (v4, #75) só quando é "agora"; a violência (v1, v2) só
# quando não é "nenhuma".
EMOCOES = {
    "medo": "medo",
    "culpa": "culpa",
    "tristeza": "tristeza",
    "angustia": "angústia",
    "raiva": "raiva",
    "confusao": "confusão",
    "neutra": "neutra",
    "alivio": "alívio",
    "alegria": "alegria",
    "normal": "tom normal",
    "triste": "triste",
    "ansioso": "ansiedade",
    "irritado": "irritação",
    "vulneravel": "vulnerável",
}
RISCOS = {True: "risco agora", False: "sem risco agora"}
VIOLENCIAS = {"possivel": "possível violência", "relata": "relata violência"}
# O número do tom (o humor no v4), desde o prompt v2 (#662, #664): 1 muito negativo a 5 muito positivo, 3 neutro.
TONS = {1: "muito negativo", 2: "negativo", 3: "neutro", 4: "positivo", 5: "muito positivo"}
DE_QUEM = {"assistido": "da pessoa atendida", "maria": "da Maria", "humano": "do atendimento humano"}
VIOLENCIAS_TODAS = {"nenhuma": "sem violência", **VIOLENCIAS}
# O que se sabe do acerto, sempre com mensagens inventadas: o teste das 9 emoções de 19/11 (desenho da condução, #299
# da Maria) e a validação do Ícaro do prompt antigo (#649).
VALIDACAO = (
    "Ainda sem medida com conversas reais. Com relatos inventados (19/11), o Qwen acertou 10 de 12 emoções e marcou risco "
    "demais (5 de 13, só 1 com perigo de verdade); por isso o risco do v4 ficou mais estreito, e esse ajuste ainda vai ser "
    "medido. Cada mensagem vai sozinha: na validação do Ícaro, com a conversa junta, o acerto da emoção caiu para 67%."
)


# ── Quem está vendo ──────────────────────────────────────────────────────────


def _ok[T](leitura: Leitura[T] | None) -> T | None:
    return leitura.valor if leitura is not None and leitura.estado is Estado.OK else None


def _duracao(inicio: datetime, fim: datetime) -> str:
    minutos = round((fim - inicio).total_seconds() / 60)
    if minutos < 1:
        return "menos de 1 min"
    if minutos < 60:
        return f"{minutos} min"
    return f"{minutos // 60} h {minutos % 60:02d} min"


def _fluxo(fluxo: str) -> str:
    return nome_do_fluxo(fluxo) if fluxo else "Antes do fluxo"


# ── A lista ──────────────────────────────────────────────────────────────────


def nome_do_dia(dia: date, hoje: date) -> str:
    if dia == hoje:
        return "Hoje"
    if dia == hoje - timedelta(days=1):
        return "Ontem"
    return data_curta(datetime(dia.year, dia.month, dia.day, tzinfo=FUSO))


def por_dia(conversas: list[ConversaRecente], hoje: date) -> list[tuple[str, list[ConversaRecente]]]:
    """As conversas juntas pelo dia da última linha, do mais recente, na ordem em que vieram."""
    grupos: dict[str, list[ConversaRecente]] = {}
    for c in conversas:
        grupos.setdefault(nome_do_dia(c.fim.astimezone(FUSO).date(), hoje), []).append(c)
    return list(grupos.items())


def _chip(texto: str, acao: str, valor: str, escolhido: bool, dica: str) -> html.Button:
    return html.Button(
        texto,
        id={"tipo": ACAO, "acao": acao, "v": valor},
        n_clicks=0,
        className="cnv-chip" + (" cnv-chip-escolhido" if escolhido else ""),
        title=dica,
        **aria(pressed="true" if escolhido else "false"),
    )


def no_periodo(conversas: list[ConversaRecente], p: periodo.Periodo | None, faixa: tuple[int, int] | None = None) -> list[ConversaRecente]:
    """11/12: as conversas cuja última linha cai nos dias do período e, com a régua, nas horas dela."""
    if p is None and faixa is None:
        return conversas
    escolhidas = []
    for c in conversas:
        fim = c.fim.astimezone(FUSO)
        if p is not None and not p.primeiro_dia <= fim.date() <= p.ultimo_dia:
            continue
        if faixa is not None and not faixa[0] <= fim.hour < faixa[1]:
            continue
        escolhidas.append(c)
    return escolhidas


def por_hora(conversas: list[ConversaRecente]) -> list[int]:
    """Quantas conversas terminaram em cada hora do dia, para as barras da régua."""
    horas = [0] * 24
    for c in conversas:
        horas[c.fim.astimezone(FUSO).hour] += 1
    return horas


def nome_do_periodo(p: periodo.Periodo | None, faixa: tuple[int, int] | None) -> str:
    """O subtítulo da lista: "últimos 30 dias", "05/12 a 11/12, das 14h às 16h"."""
    texto = f"últimos {fontes.DIAS_DO_HISTORICO} dias" if p is None or p.escolha is PADRAO else periodo.curto(p)
    return texto + (f", {escrever_faixa(faixa)}" if faixa else "")


def antes_dos_logs(p: periodo.Periodo | None, agora: datetime) -> bool:
    return p is not None and p.primeiro_dia < agora.astimezone(FUSO).date() - timedelta(days=fontes.DIAS_DO_HISTORICO - 1)


def do_ambiente(conversas: list[ConversaRecente], ambiente: str) -> list[ConversaRecente]:
    """#88: só as do release (padrão) ou só as da produção."""
    return [c for c in conversas if str(c.ambiente) == ambiente]


def _lista(
    leitura: Leitura[list[ConversaRecente]],
    escolhida: str,
    filtro: str,
    agora: datetime,
    ambiente: str = str(Ambiente.RELEASE),
    quantas: int = DE_CADA_VEZ,
    p: periodo.Periodo | None = None,
    faixa: tuple[int, int] | None = None,
) -> list[Any]:
    lidas = no_periodo(_ok(leitura) or [], p, faixa)
    filtrada = p is not None and p.escolha is not PADRAO or faixa is not None
    ambiente = ambiente if ambiente in dict(AMBIENTES) else str(Ambiente.RELEASE)
    todas = do_ambiente(lidas, ambiente)
    conversas = [c for c in todas if not filtro or (c.fluxo or SEM_FLUXO) == filtro]
    mostradas = conversas[: max(quantas, DE_CADA_VEZ)]
    campo = html.Div(
        [
            html.Label("Abrir pelo chatId", htmlFor=ID_DO_CAMPO, className="tela-filtro-rotulo"),
            html.Div(
                [
                    dcc.Input(id=ID_DO_CAMPO, type="text", placeholder="Cole o chatId", debounce=False, className="cnv-campo", autoComplete="off"),
                    html.Button("Abrir", id=ID_DO_BOTAO, n_clicks=0, className="cnv-botao"),
                ],
                className="cnv-campo-linha",
            ),
        ],
        className="cnv-abrir",
    )
    pecas: list[Any] = [
        html.Div(
            [html.H2("Conversas"), html.Span(nome_do_periodo(p, faixa), className="cnv-sub")],
            className="cnv-quadro-topo",
        ),
        campo,
    ]
    if antes_dos_logs(p, agora):
        pecas.append(html.P(f"Os logs guardam só os últimos {fontes.DIAS_DO_HISTORICO} dias: antes disso, a lista não tem conversas.", className="cnv-vazio"))
    if leitura.estado is not Estado.INDISPONIVEL and lidas:
        contagem = Counter(str(c.ambiente) for c in lidas)
        pecas.append(
            html.Div(
                [
                    _chip(
                        f"{nome} {numero(contagem[chave])}",
                        "ambiente",
                        chave,
                        ambiente == chave,
                        "Conversas do release, com o texto" if chave == str(Ambiente.RELEASE) else "Conversas da produção: só chatId, horas e fluxo",
                    )
                    for chave, nome in AMBIENTES
                ],
                className="cnv-chips cnv-ambientes",
                **aria(label="Ambiente"),
            )
        )
        if leitura.motivo:
            pecas.append(html.P(leitura.motivo, className="cnv-vazio"))
    escolhida_ambiente, escolhida_chat = ler_escolha(escolhida)
    escolhida_origem = origem_e_parte(escolhida_chat)[0] if escolhida_chat else ""
    no_ambiente = "na produção" if ambiente == str(Ambiente.PRODUCAO) else "no release"
    if leitura.estado is Estado.INDISPONIVEL:
        pecas.append(texto_de_falha(leitura))
    elif not todas:
        quando = "neste período" if filtrada else f"nos últimos {fontes.DIAS_DO_HISTORICO} dias"
        pecas.append(html.P(f"Nenhuma conversa {no_ambiente} {quando}.", className="cnv-vazio"))
    else:
        if ambiente == str(Ambiente.PRODUCAO):
            pecas.append(html.P(SEM_TEXTO_NA_PRODUCAO, className="cnv-vazio"))
        fluxos = Counter(c.fluxo or SEM_FLUXO for c in todas)
        chips = [_chip(f"Todos {numero(len(todas))}", "filtro", TODOS, not filtro, "Ver as conversas de todos os fluxos")]
        chips += [
            _chip(f"{_fluxo('' if f == SEM_FLUXO else f)} {numero(n)}", "filtro", f, filtro == f, "Clique para ver só este fluxo; de novo, todos")
            for f, n in fluxos.most_common()
        ]
        pecas.append(html.Div(chips, className="cnv-chips", **aria(label="Fluxo")))
        grupos = []
        for dia, doDia in por_dia(mostradas, agora.astimezone(FUSO).date()):
            itens = [_item(c, c.chat_id == escolhida_origem and c.ambiente is escolhida_ambiente) for c in doDia]
            grupos.append(html.Li([html.H3(f"{dia} · {numero(len(doDia))}", className="cnv-dia"), html.Ul(itens, className="cnv-itens-do-dia")]))
        pecas.append(html.Ul(grupos, className="cnv-itens"))
        faltam = len(conversas) - len(mostradas)
        if faltam > 0:
            pecas.append(
                html.Button(
                    f"Ver mais {numero(min(faltam, DE_CADA_VEZ))} (faltam {numero(faltam)})",
                    id={"tipo": ACAO, "acao": "mais", "v": ""},
                    n_clicks=0,
                    className="cnv-botao cnv-mais",
                )
            )
        pecas.append(
            html.Span(
                f"{numero(len(mostradas))} de {numero(len(conversas))}, da mais recente. Os próximos assuntos da mesma conversa abrem junto com ela."
                + (" Conversas de antes de 04/12, quando a gravação começou, abrem sem mensagens." if ambiente == str(Ambiente.RELEASE) else ""),
                className="cnv-nota",
            )
        )
    pecas.append(html.Footer(nota_de_fonte([leitura], agora), className="quadro-pe"))
    return pecas


def _item(c: ConversaRecente, escolhido: bool) -> html.Li:
    return html.Li(
        html.Button(
            [
                html.Span(
                    [html.Span(hora_curta(c.fim), className="cnv-item-quando"), html.Span(_duracao(c.inicio, c.fim), className="cnv-item-duracao")],
                    className="cnv-item-linha",
                ),
                html.Span(
                    [
                        html.Span(_fluxo(c.fluxo), className="cnv-item-fluxo"),
                        html.Span(NOME_DO_AMBIENTE[c.ambiente], className=f"cnv-ambiente cnv-ambiente-{c.ambiente}"),
                    ],
                    className="cnv-item-linha",
                ),
                html.Span(c.chat_id, className="cnv-item-chat"),
                *([html.Span(f"+ {numero(len(c.partes))} assunto{'s' if len(c.partes) > 1 else ''} a mais", className="cnv-item-partes")] if c.partes else []),
            ],
            id={"tipo": CLIQUE, "chat": escolha_de(c.chat_id, c.ambiente)},
            n_clicks=0,
            className="cnv-item" + (" cnv-item-escolhido" if escolhido else ""),
            title=f"Abrir a conversa {c.chat_id}",
            **aria(pressed="true" if escolhido else "false"),
        )
    )


def _filtro(p: periodo.Periodo, faixa: tuple[int, int] | None) -> list[Any]:
    """11/12: o filtro da lista, como nas outras telas: o período e o horário escolhidos, com x, e Limpar."""
    tirar: list[tuple[str, str, str]] = []
    if p.escolha is not PADRAO:
        tirar.append(("periodo", f"Período {periodo.curto(p)}", "Tirar o filtro do período"))
    if faixa is not None:
        tirar.append(("horas", f"Horário {regua.rotulo(faixa)}", "Tirar o filtro do horário"))
    chips: list[Any] = [
        html.Button(
            [texto, html.Span("×", className="flx-chip-x", **aria(hidden="true"))],
            id={"tipo": TIRAR, "v": campo},
            n_clicks=0,
            className="flx-chip",
            **aria(label=rotulo),
        )
        for campo, texto, rotulo in tirar
    ]
    if tirar:
        chips.append(html.Button("Limpar", id={"tipo": TIRAR, "v": "tudo"}, n_clicks=0, className="flx-limpar"))
    dica = (
        "A lista mostra as conversas cuja última linha cai no período e no horário." if tirar else "Escolha o período e o horário no alto para filtrar a lista."
    )
    return [
        html.Span("FILTRO DA LISTA", className="flx-filtro-rotulo"),
        html.Strong(periodo.curto(p), className="flx-filtro-periodo") if p.escolha is PADRAO else None,
        *chips,
        html.Span(dica, className="flx-filtro-dica"),
        html.Span(intervalo.botao_copiar(ID_DO_PERIODO), className="result-filtros-acoes"),
    ]


def _trilha() -> list[Any]:
    seta = html.Span("›", **aria(hidden="true"))
    return ["Maria", " ", seta, " ", "Técnica", " ", seta, " ", "Conversas"]


def _topo(filtros: Any | None) -> html.Div:
    pecas: list[Any] = [html.P(_trilha(), className="flx-trilha")]
    if filtros is not None:
        pecas.append(
            html.Div(
                html.Div([html.P("PERÍODO E HORÁRIO", className="tela-filtro-rotulo"), filtros], className="tela-filtro flx-grupo"),
                className="flx-filtros",
            )
        )
    return html.Div(pecas, className="flx-topo")


# ── A conversa ───────────────────────────────────────────────────────────────


class Rodada(NamedTuple):
    turno: int
    fluxo: str
    mensagens: list[MensagemDaConversa]
    # #88: o chatId da parte (a de origem ou um `-assunto-N`) desta rodada.
    chat: str = ""


def rodadas(mensagens: list[MensagemDaConversa]) -> list[Rodada]:
    """As mensagens juntas por turno da mesma parte da conversa, na ordem; o fluxo é o da primeira mensagem do turno.
    #88: o turno recomeça em cada `-assunto-N`, então a parte entra na chave."""
    juntas: list[Rodada] = []
    for m in mensagens:
        if juntas and juntas[-1].turno == m.turno and juntas[-1].chat == m.chat:
            juntas[-1].mensagens.append(m)
        else:
            juntas.append(Rodada(m.turno, m.fluxo, [m], m.chat))
    return juntas


def partes_da_conversa(mensagens: list[MensagemDaConversa]) -> list[str]:
    """#88: os chatIds das partes, na ordem em que aparecem."""
    return list(dict.fromkeys(m.chat for m in mensagens if m.chat))


def nome_da_parte(chat: str) -> str:
    n = origem_e_parte(chat)[1]
    return "Assunto 1" if n == 1 else f"Assunto {n}"


def fluxos_percorridos(mensagens: list[MensagemDaConversa]) -> list[str]:
    caminho: list[str] = []
    for m in mensagens:
        nome = _fluxo(m.fluxo)
        if not caminho or caminho[-1] != nome:
            caminho.append(nome)
    return caminho


def fichas(mensagens: list[MensagemDaConversa], chat_id: str = "", codigo_do_caso: str | None = None) -> list[tuple[str, str]]:
    """Os números do alto da conversa: (rótulo, valor). #88: o chatId (o identificador da conversa), o ambiente e, com
    mais de um assunto, os chatIds de cada parte."""
    por_autor = Counter(m.autor for m in mensagens)
    inicio, fim = mensagens[0].quando, mensagens[-1].quando
    quem = [f"{numero(por_autor[a])} {DE_QUEM[a]}" for a in AUTORES if por_autor[a]]
    sem_texto = sum(m.texto is None for m in mensagens)
    partes = partes_da_conversa(mensagens)
    origem = origem_e_parte(chat_id or (partes[0] if partes else ""))[0]
    identificacao = [("chatId", origem)] if origem else []
    if codigo_do_caso:
        identificacao.append(("Código do caso", codigo_do_caso))
    identificacao.append(("Ambiente", NOME_DO_AMBIENTE[Ambiente.RELEASE]))
    if len(partes) > 1:
        identificacao.append(("Assuntos", lista([f"{nome_da_parte(p)}: {p}" for p in partes])))
    return [
        *identificacao,
        ("Começou", data_e_hora_curta(inicio)),
        ("Durou", _duracao(inicio, fim)),
        ("Rodadas", numero(len(rodadas(mensagens)))),
        ("Mensagens", f"{numero(len(mensagens))}: {lista(quem)}" + (f", {numero(sem_texto)} sem texto" if sem_texto else "")),
        ("Fluxos", " → ".join(fluxos_percorridos(mensagens))),
    ]


def _fichas(pares: list[tuple[str, str]], classe: str) -> html.Div:
    return html.Div(
        [
            html.Div([html.Span(rotulo, className="cnv-ficha-rotulo"), html.Strong(valor, className="cnv-ficha-valor")], className="cnv-ficha")
            for rotulo, valor in pares
        ],
        className=classe,
    )


def violencia_relatada(mensagens: list[MensagemDaConversa], lidas: dict[int, classificador.Leitura] | None = None) -> bool:
    return any(m.violencia == "relata" for m in mensagens) or any(c.violencia == "relata" for c in (lidas or {}).values())


# Os rótulos só vêm com CLASSIFICAR_TOM ligado na gravação (Swagger da #653); em 07/12 ele está desligado no release.
SEM_TOM = (
    "Sem tom gravado nesta conversa: a Maria só lê o tom quando a classificação está ligada (CLASSIFICAR_TOM), e no release "
    "ela ainda está desligada. Use Rodar o classificador para ver o que ele diria."
)


def sem_tom(mensagens: list[MensagemDaConversa]) -> bool:
    """Nenhuma mensagem da pessoa atendida tem rótulo."""
    return not any(m.emocao or m.violencia or m.tom or m.risco is not None for m in mensagens if m.autor == "assistido")


def nome_do_tom(tom: int) -> str:
    """Ex.: "tom 2 de 5 · negativo"."""
    return f"tom {tom} de 5 · {TONS[tom]}"


def _tons(emocao: str | None, violencia: str | None, classe: str = "", tom: int | None = None, risco: bool | None = None) -> list[Any]:
    chips = []
    if emocao:
        chips.append(html.Span(EMOCOES.get(emocao, emocao), className=f"cnv-tom cnv-tom-{emocao} {classe}"))
    if tom in TONS:
        chips.append(
            html.Span(nome_do_tom(tom), className=f"cnv-tom cnv-tom-nivel cnv-tom-nivel-{tom} {classe}", title="Tom de 1 (muito negativo) a 5 (muito positivo)")
        )
    if risco:
        chips.append(html.Span(RISCOS[True], className=f"cnv-tom cnv-risco-agora {classe}"))
    if violencia in VIOLENCIAS:
        chips.append(html.Span(VIOLENCIAS[violencia], className=f"cnv-tom cnv-violencia-{violencia} {classe}"))
    return chips


def _gravado(m: MensagemDaConversa) -> list[Any]:
    chips = _tons(m.emocao, m.violencia, tom=m.tom, risco=m.risco)
    return [html.Div([html.Span("Gravado", className="cnv-tom-origem"), *chips], className="cnv-tons")] if chips else []


def _do_classificador(lida: classificador.Leitura | None) -> list[Any]:
    if lida is None:
        return []
    if lida.falhou or lida.emocao is None:
        texto = "não respondeu" if lida.falhou else f"saída fora do formato: {lida.saida or 'vazia'}"
        return [html.Div([html.Span("Classificador", className="cnv-tom-origem"), html.Span(texto, className="cnv-tom cnv-cls-falha")], className="cnv-tons")]
    chips = _tons(lida.emocao, lida.violencia, "cnv-cls", lida.tom, lida.risco)
    if lida.risco is False:
        chips.append(html.Span(RISCOS[False], className="cnv-tom cnv-cls"))
    if lida.violencia == "nenhuma":
        chips.append(html.Span("sem violência", className="cnv-tom cnv-cls"))
    detalhe = html.Span(f"{lida.saida} · {numero(lida.ms)} ms", className="cnv-cls-detalhe")
    return [html.Div([html.Span("Classificador", className="cnv-tom-origem"), *chips, detalhe], className="cnv-tons")]


def _texto(m: MensagemDaConversa) -> Any:
    return m.texto if m.texto is not None else html.Span("texto indisponível (expirado ou não gravado)", className="cnv-sem-texto")


def _balao(m: MensagemDaConversa, lida: classificador.Leitura | None) -> html.Li:
    nome, classe = AUTORES.get(m.autor, AUTORES["maria"])
    return html.Li(
        [
            html.Div([html.Strong(nome), html.Span(hora_curta(m.quando), className="cnv-hora")], className="cnv-balao-topo"),
            html.P(_texto(m), className="cnv-texto"),
            *_gravado(m),
            *_do_classificador(lida),
        ],
        className=f"cnv-balao {classe}",
    )


def _baloes(mensagens: list[MensagemDaConversa], lidas: dict[int, classificador.Leitura]) -> html.Ol:
    itens: list[Any] = []
    fluxo_anterior: str | None = None
    chat_anterior: str | None = None
    varias_partes = len(partes_da_conversa(mensagens)) > 1
    for r in rodadas(mensagens):
        if varias_partes and r.chat != chat_anterior:
            # #88: onde começa cada assunto, com o chatId dele, para identificar a parte.
            itens.append(
                html.Li(
                    [html.Strong(nome_da_parte(r.chat)), html.Span(r.chat, className="cnv-mono")],
                    className="cnv-parte",
                )
            )
        chat_anterior = r.chat
        quando = r.mensagens[0].quando
        marcas = [f"Rodada {numero(r.turno)}", hora_curta(quando)]
        if r.fluxo != fluxo_anterior:
            marcas.append(_fluxo(r.fluxo))
        fluxo_anterior = r.fluxo
        itens.append(html.Li(html.Span(" · ".join(marcas)), className="cnv-rodada", **aria(hidden="true")))
        itens += [_balao(m, lidas.get(m.seq)) for m in r.mensagens]
    return html.Ol(itens, className="cnv-baloes", **aria(label="Mensagens, da primeira à última, por rodada"))


def _tabela(mensagens: list[MensagemDaConversa], lidas: dict[int, classificador.Leitura]) -> html.Div:
    varias_partes = len(partes_da_conversa(mensagens)) > 1
    titulos = ("Rodada", "Hora", "Quem", "Fluxo", "Mensagem", "Tom gravado", "Classificador")
    cabeca = html.Thead(html.Tr([html.Th(t) for t in (("Assunto", *titulos) if varias_partes else titulos)]))
    linhas = []
    for m in mensagens:
        lida = lidas.get(m.seq)
        nome, classe = AUTORES.get(m.autor, AUTORES["maria"])
        if lida is None:
            cls: Any = "" if m.autor != "assistido" else html.Span("não rodou", className="cnv-sem-texto")
        elif lida.falhou or lida.emocao is None:
            cls = html.Span("não respondeu" if lida.falhou else lida.saida or "fora do formato", className="cnv-sem-texto")
        else:
            cls = [*_tons(lida.emocao, lida.violencia, "cnv-cls", lida.tom, lida.risco), html.Span(lida.saida, className="cnv-cls-detalhe")]
        assunto = [html.Td(nome_da_parte(m.chat), title=m.chat)] if varias_partes else []
        linhas.append(
            html.Tr(
                [
                    *assunto,
                    html.Td(numero(m.turno), className="cnv-mono"),
                    html.Td(hora_curta(m.quando), className="cnv-mono"),
                    html.Td(html.Span(nome, className=f"cnv-legenda {classe}")),
                    html.Td(_fluxo(m.fluxo)),
                    html.Td(_texto(m), className="cnv-tabela-texto"),
                    html.Td(_tons(m.emocao, m.violencia, tom=m.tom, risco=m.risco) or ""),
                    html.Td(cls),
                ]
            )
        )
    return html.Div(html.Table([cabeca, html.Tbody(linhas)], className="cnv-tabela"), className="cnv-rolagem")


class Resumo(NamedTuple):
    lidas: int
    falhas: int
    emocoes: Counter[str]
    violencias: Counter[str]
    iguais: int
    comparadas: int
    tokens_entrada: int
    tokens_saida: int
    ms_medio: int
    tons: Counter[int]
    riscos: Counter[bool]


def mesmo_rotulo(lida: classificador.Leitura, gravada: MensagemDaConversa) -> bool:
    """Mesma emoção e mesma violência; o tom e o risco só contam quando os dois têm (o v1 vem sem o tom, e só o v4
    tem o risco)."""
    tom_igual = lida.tom is None or gravada.tom is None or lida.tom == gravada.tom
    risco_igual = lida.risco is None or gravada.risco is None or lida.risco == gravada.risco
    violencia_igual = (lida.violencia or "nenhuma") == (gravada.violencia or "nenhuma")
    return lida.emocao == gravada.emocao and violencia_igual and tom_igual and risco_igual


def resumo_do_classificador(mensagens: list[MensagemDaConversa], lidas: dict[int, classificador.Leitura]) -> Resumo:
    boas = [c for c in lidas.values() if not c.falhou and c.emocao]
    por_seq = {m.seq: m for m in mensagens}
    comparadas = [(c, por_seq[c.seq]) for c in boas if c.seq in por_seq and por_seq[c.seq].emocao]
    return Resumo(
        len(boas),
        len(lidas) - len(boas),
        Counter(str(c.emocao) for c in boas),
        Counter(str(c.violencia) for c in boas if c.violencia),
        sum(mesmo_rotulo(c, m) for c, m in comparadas),
        len(comparadas),
        sum(c.tokens_entrada for c in lidas.values()),
        sum(c.tokens_saida for c in lidas.values()),
        round(statistics.mean(c.ms for c in lidas.values())) if lidas else 0,
        Counter(c.tom for c in boas if c.tom in TONS),
        Counter(c.risco for c in boas if c.risco is not None),
    )


def _painel_do_classificador(mensagens: list[MensagemDaConversa], lidas: dict[int, classificador.Leitura]) -> html.Section:
    da_pessoa = [m for m in mensagens if m.autor == "assistido" and m.texto is not None]
    topo = html.Div(
        [
            html.Div(
                [
                    html.H3("Classificador de tom"),
                    html.Span(f"{classificador.MODELO} · prompt {classificador.VERSAO_PROMPT} · São Paulo", className="cnv-sub cnv-mono"),
                ],
                className="cnv-titulo",
            ),
            html.Button(
                [icone("ia"), "Rodar de novo" if lidas else "Rodar o classificador"],
                id={"tipo": ACAO, "acao": "classificar", "v": ""},
                n_clicks=0,
                className="cnv-botao cnv-botao-cls",
                disabled=not da_pessoa,
                title=f"Classifica as {numero(len(da_pessoa))} mensagens da pessoa atendida, uma por vez, como a Maria faz na gravação",
            ),
        ],
        className="cnv-quadro-topo",
    )
    escala = html.Ul(
        [
            html.Li(
                [
                    html.Strong("Emoção principal: "),
                    "medo, culpa, tristeza, angústia, raiva, confusão, neutra (inclui só pedir ajuda), alívio ou alegria.",
                ]
            ),
            html.Li([html.Strong("Tom de 1 a 5 (o humor): "), "1 muito mal, 2 mal, 3 neutro, 4 bem, 5 muito bem."]),
            html.Li(
                [
                    html.Strong("Risco agora: "),
                    "só com ameaça ou agressão agora, ou prisão nas últimas horas. Desespero ou pedido de ajuda sem ameaça agora, "
                    "prisão sem dizer que foi nas últimas horas e urgências sem violência (despejo, luz cortada, pensão) não contam.",
                ]
            ),
            html.Li("Cada mensagem vai sozinha, sem o resto da conversa, sem email e sem números longos."),
        ],
        className="cnv-escala",
    )
    pecas: list[Any] = [topo, escala]
    if not lidas:
        pecas.append(
            html.P(
                f"Ainda não rodou nesta conversa. Rodar lê as {numero(len(da_pessoa))} mensagens da pessoa atendida (algumas centenas de tokens e "
                "cerca de 1 segundo cada, menos de US$ 0,001 por mensagem) e mostra o rótulo embaixo de cada uma. Nada é gravado.",
                className="cnv-vazio",
            )
        )
    else:
        r = resumo_do_classificador(mensagens, lidas)
        numeros = [
            ("Lidas", numero(r.lidas) + (f" ({numero(r.falhas)} sem resposta)" if r.falhas else "")),
            ("Emoção", lista([f"{EMOCOES.get(e, e)} {numero(n)}" for e, n in r.emocoes.most_common()]) or "nenhuma"),
            ("Tom", lista([f"{TONS[t]} {numero(r.tons[t])}" for t in sorted(r.tons)]) or "sem número (prompt antigo)"),
            (
                ("Risco agora", lista([f"{RISCOS[v]} {numero(r.riscos[v])}" for v in (True, False) if r.riscos[v]]))
                if r.riscos
                else ("Violência", lista([f"{VIOLENCIAS_TODAS.get(v, v)} {numero(n)}" for v, n in r.violencias.most_common()]) or "nenhuma")
            ),
            ("Igual ao gravado", f"{numero(r.iguais)} de {numero(r.comparadas)}" if r.comparadas else "sem tom gravado para comparar"),
            ("Tokens", f"{numero(r.tokens_entrada)} de entrada, {numero(r.tokens_saida)} de saída · {numero(r.ms_medio)} ms em média"),
        ]
        pecas.append(_fichas(numeros, "cnv-fichas cnv-fichas-cls"))
        pecas += graficos([lidas[s]._asdict() for s in sorted(lidas)], "", com_linha=True)
    pecas.append(html.Span(VALIDACAO + " Nomes não são tirados antes de ir ao modelo.", className="cnv-nota"))
    return html.Section(pecas, className="cnv-classificador", **aria(label="Classificador de tom"))


def _lidas_de(guardado: Any, chat_id: str) -> dict[int, classificador.Leitura]:
    """O que o classificador disse desta conversa, guardado no navegador (só rótulos, nunca texto)."""
    if not isinstance(guardado, dict) or guardado.get("chat") != chat_id:
        return {}
    lidas = {}
    for item in guardado.get("itens") or []:
        try:
            lida = classificador.Leitura(**item)
        except TypeError:
            continue
        lidas[lida.seq] = lida
    return lidas


def _modos(modo: str) -> html.Div:
    return html.Div(
        [
            html.Button(
                nome,
                id={"tipo": ACAO, "acao": "modo", "v": chave},
                n_clicks=0,
                className="cnv-modo" + (" cnv-modo-escolhido" if chave == modo else ""),
                **aria(pressed="true" if chave == modo else "false"),
            )
            for chave, nome in MODOS
        ],
        className="cnv-modos",
        role="group",
        **aria(label="Como ver a conversa"),
    )


def hora_do_passo(p: PassoDoCaso, primeiro_dia: date) -> str:
    """ "14:02:10", "14:02:10 a 14:05:33"; noutro dia que o primeiro, com a data na frente."""
    quando = p.quando.astimezone(FUSO)
    texto = f"{quando:%H:%M:%S}" + (f" a {p.ate.astimezone(FUSO):%H:%M:%S}" if p.ate is not None else "")
    return f"{quando:%d/%m} {texto}" if quando.date() != primeiro_dia else texto


def _trilho(leitura: Leitura[list[PassoDoCaso]] | None, codigo_do_caso: str | None) -> html.Section:
    """11/12: a linha do tempo do caso: cada passo com hora, minuto e segundo, dos logs da Maria (sem texto)."""
    passos = _ok(leitura) or []
    sub = "hora, minuto e segundo · horário de Brasília"
    if passos:
        sub = f"{data_curta(passos[0].quando)} · {sub}"
    topo = html.Div(
        [
            html.Div(
                [html.H3("Linha do tempo do caso" + (f" {codigo_do_caso}" if codigo_do_caso else "")), html.Span(sub, className="cnv-sub")],
                className="cnv-titulo",
            )
        ],
        className="cnv-quadro-topo",
    )
    pecas: list[Any] = [topo]
    if leitura is None or not passos:
        if leitura is not None and leitura.estado is Estado.INDISPONIVEL:
            pecas.append(texto_de_falha(leitura))
        else:
            pecas.append(html.P((leitura.motivo if leitura is not None else None) or "Nenhum evento desta conversa nos logs.", className="cnv-vazio"))
    else:
        primeiro_dia = passos[0].quando.astimezone(FUSO).date()
        varias_partes = len({p.parte for p in passos}) > 1
        itens: list[Any] = []
        parte_anterior: int | None = None
        for p in passos:
            if varias_partes and p.parte != parte_anterior:
                itens.append(html.Li(html.Strong(f"Assunto {p.parte}"), className="cnv-trilho-parte"))
            parte_anterior = p.parte
            itens.append(
                html.Li(
                    [
                        html.Span(hora_do_passo(p, primeiro_dia), className="cnv-trilho-hora cnv-mono"),
                        html.Span(className="cnv-trilho-ponto", **aria(hidden="true")),
                        html.Span(
                            [html.Strong(p.titulo), *([html.Span(p.detalhe, className="cnv-trilho-detalhe")] if p.detalhe else [])],
                            className="cnv-trilho-texto",
                        ),
                    ],
                    className=f"cnv-trilho-passo cnv-trilho-{p.tipo}",
                )
            )
        pecas.append(html.Ol(itens, className="cnv-trilho", **aria(label="Linha do tempo do caso, do primeiro passo ao último")))
        pecas.append(
            html.Span(
                "Tirada dos logs da Maria, sem texto: perguntas e respostas seguidas aparecem juntas. "
                "O código do caso serve para citar esta conversa sem o chatId; é sempre o mesmo para a mesma conversa.",
                className="cnv-nota",
            )
        )
    if leitura is not None:
        pecas.append(html.Footer(nota_de_fonte([leitura], leitura.lido_em), className="quadro-pe"))
    return html.Section(pecas, className="cnv-caso", **aria(label="Linha do tempo do caso"))


def _conversa(
    chat_id: str,
    leitura: Leitura[list[MensagemDaConversa]] | None,
    modo: str = BALOES,
    lidas: dict[int, classificador.Leitura] | None = None,
    codigo_do_caso: str | None = None,
    passos: Leitura[list[PassoDoCaso]] | None = None,
) -> list[Any]:
    lidas = lidas or {}
    acoes: list[Any] = [html.Span(chat_id or "nenhuma aberta", className="cnv-sub cnv-mono")]
    if chat_id:
        acoes.append(
            html.Button(
                [icone("fechar"), "Fechar conversa"],
                id={"tipo": ACAO, "acao": "fechar", "v": ""},
                n_clicks=0,
                className="cnv-fechar",
                title="Fechar esta conversa e voltar à lista",
            )
        )
    topo = html.Div([html.H2("Conversa"), html.Div(acoes, className="cnv-acoes")], className="cnv-quadro-topo")
    legenda = html.Div(
        [html.Span(nome, className=f"cnv-legenda {classe}") for nome, classe in AUTORES.values()],
        className="cnv-legendas",
        **aria(label="Quem escreveu"),
    )
    if leitura is None:
        return [topo, legenda, html.P("Escolha uma conversa na lista, ou cole um chatId.", className="cnv-vazio")]
    pecas: list[Any] = [topo]
    mensagens = _ok(leitura)
    if not mensagens:
        pecas.append(legenda)
        pecas.append(texto_de_falha(leitura) if leitura.estado is Estado.INDISPONIVEL else html.P(leitura.motivo or "", className="cnv-vazio"))
    else:
        pecas.append(_fichas(fichas(mensagens, chat_id, codigo_do_caso), "cnv-fichas"))
        if violencia_relatada(mensagens, lidas):
            pecas.append(html.P("Relato de violência nesta conversa: confira as mensagens marcadas em vermelho.", className="cnv-alerta", role="note"))
        if sem_tom(mensagens):
            pecas.append(html.P(SEM_TOM, className="cnv-vazio"))
        pecas.append(_painel_do_classificador(mensagens, lidas))
        pecas.append(html.Div([legenda, _modos(modo)], className="cnv-barra"))
        if modo == LINHA:
            pecas.append(_trilho(passos, codigo_do_caso))
        else:
            pecas.append(_tabela(mensagens, lidas) if modo == TABELA else _baloes(mensagens, lidas))
    pecas.append(
        html.Span(
            "Cada abertura fica registrada com o seu email. O texto é lido na hora e não fica guardado no Visor. "
            "O tom só orienta: a Maria não muda o que diz por causa dele. "
            "A mensagem do atendimento humano aparece quando a Maria passar a gravá-la.",
            className="cnv-nota",
        )
    )
    pecas.append(html.Footer(nota_de_fonte([leitura], leitura.lido_em), className="quadro-pe"))
    return pecas


def _conversa_da_producao(
    chat_id: str, c: ConversaRecente | None, agora: datetime, codigo_do_caso: str | None = None, passos: Leitura[list[PassoDoCaso]] | None = None
) -> list[Any]:
    """#88: a conversa da produção, sem texto: o que a lista sabe dela (chatId, horas, fluxo e assuntos)."""
    topo = html.Div(
        [
            html.H2("Conversa"),
            html.Div(
                [
                    html.Span(chat_id, className="cnv-sub cnv-mono"),
                    html.Button(
                        [icone("fechar"), "Fechar conversa"],
                        id={"tipo": ACAO, "acao": "fechar", "v": ""},
                        n_clicks=0,
                        className="cnv-fechar",
                        title="Fechar esta conversa e voltar à lista",
                    ),
                ],
                className="cnv-acoes",
            ),
        ],
        className="cnv-quadro-topo",
    )
    pecas: list[Any] = [topo]
    if c is None:
        pecas.append(html.P("Esta conversa da produção não está mais na lista dos últimos 30 dias.", className="cnv-vazio"))
    else:
        pares = [
            ("chatId", c.chat_id),
            *([("Código do caso", codigo_do_caso)] if codigo_do_caso else []),
            ("Ambiente", NOME_DO_AMBIENTE[Ambiente.PRODUCAO]),
            ("Começou", data_e_hora_curta(c.inicio)),
            ("Última linha", data_e_hora_curta(c.fim)),
            ("Durou", _duracao(c.inicio, c.fim)),
            ("Fluxo", _fluxo(c.fluxo)),
            ("Linhas no log", numero(c.linhas)),
        ]
        if c.partes:
            pares.append(("Assuntos", lista([f"{nome_da_parte(p)}: {p}" for p in (c.chat_id, *c.partes)])))
        pecas.append(_fichas(pares, "cnv-fichas"))
    pecas.append(html.P(SEM_TEXTO_NA_PRODUCAO, className="cnv-vazio"))
    if passos is not None:
        pecas.append(_trilho(passos, codigo_do_caso))
    pecas.append(html.Span("Cada abertura fica registrada com o seu email.", className="cnv-nota"))
    pecas.append(html.Footer(nota_de_fonte([Leitura(c, Estado.OK, fontes.fonte_historico_de_conversas(), agora)], agora), className="quadro-pe"))
    return pecas


def abrir(chat_id: str, ve: QuemVe, no_log: bool = True) -> Leitura[list[MensagemDaConversa]]:
    """Lê a conversa e, ao abrir (não ao trocar de modo), registra quem abriu. Só para a administração."""
    if not ve.administracao:
        raise PermissionError("só a administração abre conversas")
    if no_log:
        registrar(EVENTO_DA_ABERTURA, chat_id, ve)
    return ler_conversa(chat_id)


def rodar_o_classificador(chat_id: str, ve: QuemVe) -> dict[str, Any]:
    """Roda o classificador nas mensagens da pessoa atendida e devolve só os rótulos, para o navegador."""
    if not ve.administracao:
        raise PermissionError("só a administração roda o classificador")
    mensagens = _ok(ler_conversa(chat_id)) or []
    da_pessoa = [(m.seq, texto) for m in mensagens if m.autor == "assistido" and (texto := m.texto)]
    registrar(EVENTO_DO_CLASSIFICADOR, chat_id, ve)
    lidas = classificador.classificar(da_pessoa)
    return {"chat": chat_id, "itens": [lida._asdict() for lida in lidas]}


# ── A tela ───────────────────────────────────────────────────────────────────


def _so_administracao(ve: QuemVe) -> html.Section:
    return so_administracao(ve, "Conversas")


ANALISE_DO_TOM = "/conversas/tom"


def _acoes_do_cabecalho(ve: QuemVe) -> html.Div:
    pecas: list[Any] = [selo(ve)]
    if ve.administracao:
        pecas.insert(
            0,
            dcc.Link(
                [icone("ia"), "Análise do tom"],
                href=ANALISE_DO_TOM,
                className="cnv-ir-para",
                title="Rodar o classificador em todas as conversas e no chat de teste",
            ),
        )
    return html.Div(pecas, className="cnv-cabecalho-acoes")


def corpo(
    ve: QuemVe,
    escolhida: str,
    leitura_da_lista: Leitura[list[ConversaRecente]] | None,
    agora: datetime,
    p: periodo.Periodo | None = None,
    faixa: tuple[int, int] | None = None,
) -> list[Any]:
    if not ve.administracao or leitura_da_lista is None:
        return [_so_administracao(ve)]
    return [
        html.Div(
            [
                html.Section(
                    _lista(leitura_da_lista, escolhida, TODOS, agora, p=p, faixa=faixa),
                    id=ID_DA_LISTA,
                    className="quadro cnv-quadro cnv-quadro-lista",
                    **aria(label="Conversas"),
                ),
                html.Section(_conversa("", None), id=ID_DA_CONVERSA, className="cnv-quadro cnv-quadro-conversa", **aria(label="Conversa")),
            ],
            className="cnv-par",
        )
    ]


def _volume(leitura: Leitura[list[ConversaRecente]] | None, p: periodo.Periodo, ambiente: str = str(Ambiente.RELEASE)) -> list[int]:
    return por_hora(do_ambiente(no_periodo(_ok(leitura) or [] if leitura is not None else [], p), ambiente))


def layout(
    periodo: str | None = None,
    de: str | None = None,
    ate: str | None = None,
    mes: str | None = None,
    horas: str | None = None,
    **_: str,
) -> html.Div:
    """O endereço guarda o filtro da lista, como nas outras telas: ?periodo=, ?de=&ate=, ?mes= e ?horas=14-16."""
    ve = quem_ve()
    agora = datetime.now(FUSO)
    leitura = ler_historico_de_conversas() if ve.administracao else None
    inicial = intervalo.da_url(agora, PADRAO, periodo, de, ate, mes)
    p = intervalo.montar(inicial, agora, PADRAO)
    faixa = faixa_de_horas(horas)
    filtros = None
    if ve.administracao:
        filtros = html.Div(
            [intervalo.filtro_de_intervalo(ID_DO_PERIODO, agora, inicial), regua.filtro_de_horas(ID_DAS_HORAS, regua.valor(faixa), _volume(leitura, p))],
            className="filtros-lado",
        )
    return html.Div(
        [
            _topo(filtros),
            html.Header(
                [
                    html.Div([html.H1("Conversas", className="tela-nome"), html.P(APRESENTACAO, className="tela-pergunta")], className="gov-cabecalho-texto"),
                    _acoes_do_cabecalho(ve),
                ],
                className="gov-cabecalho",
            ),
            dcc.Store(id=ID_DA_ESCOLHA, data=""),
            dcc.Store(id=ID_DO_MODO, data=BALOES),
            dcc.Store(id=ID_DO_FILTRO, data=TODOS),
            dcc.Store(id=ID_DO_CLASSIFICADO, data={}),
            dcc.Store(id=ID_DO_AMBIENTE, data=str(Ambiente.RELEASE)),
            dcc.Store(id=ID_DE_QUANTAS, data=DE_CADA_VEZ),
            # O calendário lê e grava o dia escolhido da tela; a Conversas não tem filtro de dia, e ele fica vazio.
            filtro_de_dia.armazem(TELA, None),
            html.Section(_filtro(p, faixa) if ve.administracao else [], id=ID_DOS_FILTROS, className="flx-filtro", **aria(label="Filtro da lista"))
            if ve.administracao
            else None,
            html.Div(corpo(ve, "", leitura, agora, p, faixa), className="cnv-corpo"),
            html.Div(lista_de_fontes([leitura] if leitura is not None else [], agora), id=ID_DAS_FONTES),
        ],
        className="tela tela-larga tela-porapp flx-tela gov-tela cnv-tela",
    )


@callback(
    Output(ID_DA_ESCOLHA, "data"),
    Output(ID_DO_MODO, "data"),
    Output(ID_DO_FILTRO, "data"),
    Output(ID_DO_CLASSIFICADO, "data"),
    Output(ID_DO_AMBIENTE, "data"),
    Output(ID_DE_QUANTAS, "data"),
    Input({"tipo": CLIQUE, "chat": ALL}, "n_clicks"),
    Input({"tipo": ACAO, "acao": ALL, "v": ALL}, "n_clicks"),
    Input(ID_DO_BOTAO, "n_clicks"),
    Input(ID_DO_CAMPO, "n_submit"),
    State(ID_DO_CAMPO, "value"),
    State(ID_DA_ESCOLHA, "data"),
    State(ID_DO_FILTRO, "data"),
    State(ID_DE_QUANTAS, "data"),
    prevent_initial_call=True,
)
def agir(
    _cliques: Any, _acoes: Any, _botao: Any, _enter: Any, digitado: Any, aberta: Any, filtro: Any, quantas: Any = DE_CADA_VEZ
) -> tuple[Any, Any, Any, Any, Any, Any]:
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    # Um botão que acabou de nascer na tela redesenhada também dispara, sem clique.
    if not valor:
        raise PreventUpdate
    nada = dash.no_update
    if isinstance(gatilho, dict) and gatilho.get("tipo") == CLIQUE:
        return str(gatilho.get("chat") or ""), nada, nada, {}, nada, nada
    if isinstance(gatilho, dict) and gatilho.get("tipo") == ACAO:
        acao, v = gatilho.get("acao"), str(gatilho.get("v") or "")
        if acao == "fechar":
            return "", nada, nada, {}, nada, nada
        if acao == "modo" and v in dict(MODOS):
            return nada, v, nada, nada, nada, nada
        if acao == "filtro":
            return nada, nada, TODOS if v == (filtro or TODOS) else v, nada, nada, DE_CADA_VEZ
        if acao == "ambiente" and v in dict(AMBIENTES):
            # Trocar de ambiente limpa o filtro de fluxo: os fluxos de um não são os do outro.
            return nada, nada, TODOS, nada, v, DE_CADA_VEZ
        if acao == "mais":
            atual = quantas if isinstance(quantas, int) and quantas > 0 else DE_CADA_VEZ
            return nada, nada, nada, nada, nada, atual + DE_CADA_VEZ
        if acao == "classificar" and aberta and ler_escolha(str(aberta))[0] is Ambiente.RELEASE:
            ve = quem_ve()
            if not ve.administracao:
                raise PreventUpdate
            return nada, nada, nada, rodar_o_classificador(str(aberta), ve), nada, nada
        raise PreventUpdate
    texto = str(digitado or "").strip()
    if not texto:
        raise PreventUpdate
    return texto, nada, nada, {}, nada, nada


@callback(
    Output(ID_DA_CONVERSA, "children"),
    Input(ID_DA_ESCOLHA, "data"),
    Input(ID_DO_MODO, "data"),
    Input(ID_DO_CLASSIFICADO, "data"),
    prevent_initial_call=True,
)
def mostrar(chat_id: Any, modo: Any, classificado: Any) -> list[Any]:
    ve = quem_ve()
    if not ve.administracao:
        return [_so_administracao(ve)]
    ambiente, chat_id = ler_escolha(str(chat_id or ""))
    if not chat_id:
        return _conversa("", None)
    abriu = dash.ctx.triggered_id == ID_DA_ESCOLHA
    if ambiente is Ambiente.PRODUCAO:
        if abriu:
            registrar(EVENTO_DA_ABERTURA, f"producao:{chat_id}", ve)
        da_lista = conversa_da_lista(chat_id, Ambiente.PRODUCAO)
        do_caso = ler_linha_do_tempo(chat_id, Ambiente.PRODUCAO, da_lista)
        return _conversa_da_producao(chat_id, da_lista, datetime.now(FUSO), codigo(chat_id), do_caso)
    # Registra só quando a conversa é aberta, não quando se troca o modo ou se roda o classificador.
    leitura = abrir(chat_id, ve, no_log=abriu)
    modo = modo if modo in dict(MODOS) else BALOES
    # A linha do tempo só é lida no modo dela: são os logs, uma consulta a mais.
    passos = ler_linha_do_tempo(chat_id, Ambiente.RELEASE, conversa_da_lista(chat_id, Ambiente.RELEASE)) if modo == LINHA else None
    return _conversa(chat_id, leitura, modo, _lidas_de(classificado, chat_id), codigo(chat_id), passos)


@callback(
    Output(ID_DA_LISTA, "children"),
    Output(ID_DAS_FONTES, "children"),
    Output(f"{ID_DO_PERIODO}-texto", "children"),
    Output(ID_DOS_FILTROS, "children"),
    Output(f"{ID_DAS_HORAS}-miolo", "children"),
    Output(f"{ID_DAS_HORAS}-rotulo", "children"),
    Input("relogio", "n_intervals"),
    Input(ID_DA_ESCOLHA, "data"),
    Input(ID_DO_FILTRO, "data"),
    Input(ID_DO_AMBIENTE, "data"),
    Input(ID_DE_QUANTAS, "data"),
    Input(ID_DO_PERIODO, "data"),
    Input(ID_DAS_HORAS, "data"),
    prevent_initial_call=True,
)
def atualizar_a_lista(
    _: Any,
    escolhida: Any,
    filtro: Any,
    ambiente: Any = str(Ambiente.RELEASE),
    quantas: Any = DE_CADA_VEZ,
    escolhido: Any = None,
    horas: Any = None,
) -> tuple[Any, ...]:
    ve = quem_ve()
    if not ve.administracao:
        raise PreventUpdate
    agora = datetime.now(FUSO)
    leitura = ler_historico_de_conversas()
    ambiente = ambiente if ambiente in dict(AMBIENTES) else str(Ambiente.RELEASE)
    quantas = quantas if isinstance(quantas, int) and quantas > 0 else DE_CADA_VEZ
    p = intervalo.montar(escolhido, agora, PADRAO)
    faixa = faixa_de_horas(horas)
    return (
        _lista(leitura, str(escolhida or ""), str(filtro or ""), agora, ambiente, quantas, p, faixa),
        lista_de_fontes([leitura], agora),
        f"{periodo.descrever(p)}{', ' + escrever_faixa(faixa) if faixa else ''} · {intervalo.FUSO_ESCRITO.lower()}",
        _filtro(p, faixa),
        regua.miolo(ID_DAS_HORAS, faixa, _volume(leitura, p, ambiente)),
        regua.rotulo(faixa),
    )


@callback(
    Output(ID_DO_PERIODO, "data", allow_duplicate=True),
    Output(ID_DAS_HORAS, "data", allow_duplicate=True),
    Output(ID_DE_QUANTAS, "data", allow_duplicate=True),
    Input({"tipo": TIRAR, "v": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def tirar(_cliques: list[Any]) -> tuple[Any, Any, Any]:
    """O x de cada filtro e o Limpar: o período volta aos 30 dias, o horário ao dia todo."""
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    v = gatilho.get("v")
    return (
        intervalo.valor(PADRAO) if v in ("periodo", "tudo") else dash.no_update,
        None if v in ("horas", "tudo") else dash.no_update,
        DE_CADA_VEZ,
    )
