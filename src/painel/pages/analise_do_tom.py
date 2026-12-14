"""Tela Análise do tom (dentro de Conversas, 07/12): o classificador de tom da Maria (#649) rodado em todas as
conversas recentes do release e num chat de teste, para a equipe entender como a análise está respondendo.

Pedido de 07/12: "a análise de sentimento não está completa, mas podemos puxar para já rodar; quando estiver
completa, mexer mais". Por isso a tela junta três coisas, sem gravar nada:

- **O que a Maria já fez:** o tom gravado nas conversas (quando a classificação está ligada) e as falhas do
  classificador nos logs do release.
- **Rodar nas conversas:** o classificador (dados/classificador.py) passa por cada conversa recente, até 3 por
  volta do relógio da tela, e os gráficos e as tabelas crescem enquanto ele lê. O navegador guarda só os rótulos,
  nunca o texto.
- **Chat de teste:** a pessoa escreve frases inventadas, ou usa os exemplos, e vê na hora o rótulo de cada uma.
- **Conversa de teste com a Maria (#89, 10/12):** a conversa inteira com a Maria do release (dados/conversa_com_a_maria.py),
  com o rótulo de cada mensagem da pessoa e, no fim, o desfecho e o resumo. Sem RG nem CPF: o Visor recusa número longo.
- **A frase de cada conversa (#89):** na tabela por conversa, o emoticon da emoção principal e a frase da pessoa que mais
  pesou nela. A frase é texto da pessoa: fica só na memória da aba (some ao recarregar), fora do armazém da sessão.

11/12: o período (calendário de dois meses) e o horário (régua de horas) escolhem as conversas do release que entram
na rodada (até 30, das mais recentes) e as falhas da Maria contadas nos logs; o endereço guarda ?periodo=, ?de=&ate=,
?mes= e ?horas=. A tabela por conversa mostra o código do caso (o mesmo da tela Conversas) no lugar do chatId.

Só a administração (componentes/administracao.py). Cada rodada fica no log do Visor (`tom_em_lote`,
`conversa_classificada`, `simulador_de_tom`), com o email e o chatId ou a contagem, sem texto.
"""

from __future__ import annotations

import statistics
from collections import Counter
from datetime import datetime, timedelta
from typing import Any

import dash
from dash import ALL, Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import periodo
from painel.componentes import filtro_de_dia, intervalo, regua
from painel.componentes.administracao import QuemVe, quem_ve, registrar, selo, so_administracao
from painel.componentes.blocos import aria, icone, lista_de_fontes, nota_de_fonte, texto_de_falha
from painel.componentes.conversas import escrever_faixa, faixa_de_horas
from painel.componentes.formato import data_e_hora_curta, hora_curta, numero
from painel.componentes.graficos_do_tom import (
    EMOTICON_DA_EMOCAO,
    NOME_DA_EMOCAO,
    NOME_DA_VIOLENCIA,
    NOME_DO_RISCO,
    NOME_DO_TOM,
    ORDEM_DA_VIOLENCIA,
    bons,
    chave_do_risco,
    com_risco,
    graficos,
)
from painel.dados import classificador, conducao, fonte_simulada_ligada, fontes
from painel.dados import conversa_com_a_maria as maria
from painel.dados import feedback_do_atendimento as feedback
from painel.dados import relato as escuta
from painel.dados import roteiro_da_maria as roteiro
from painel.dados.conversas import (
    EVENTOS_DO_TOM,
    NAO_GRAVADA,
    ConversaRecente,
    FalhaDaConversa,
    ler_conversa,
    ler_eventos_do_tom,
    ler_historico_de_conversas,
    no_periodo,
    por_hora,
)
from painel.dados.conversas import codigo as codigo_do_caso
from painel.dados.modelo import FUSO, Ambiente, Estado, Leitura, nome_do_fluxo

ENDERECO = "/conversas/tom"
dash.register_page(__name__, path=ENDERECO, name="Análise do tom", order=15, title="Análise do tom · Visor Maria")

APRESENTACAO = (
    "Como o classificador de tom da Maria está respondendo: o que ela já gravou, o que ele diz de cada conversa do release "
    "e um chat de teste para ver como ele reage · classificador da Maria, sem gravar nada"
)
ID_DA_FILA, ID_DOS_RESULTADOS, ID_DO_TOTAL, ID_DO_PASSO = "tom-fila", "tom-resultados", "tom-total", "tom-passo"
ID_DO_RODAR, ID_DO_PARAR, ID_DA_ANALISE = "tom-rodar", "tom-parar", "tom-analise"
ID_DO_SIMULADO, ID_DO_TEXTO, ID_DO_ENVIAR, ID_DO_LIMPAR, ID_DO_CHAT = "tom-sim", "tom-sim-texto", "tom-sim-enviar", "tom-sim-limpar", "tom-sim-chat"
EXEMPLO = "tom-exemplo"
ID_DAS_FRASES = "tom-frases"
# #89: a conversa de teste com a Maria do release.
# Os botões e os campos nascem e somem com a conversa: por isso os ids com padrão (ACAO_DA_MARIA, CAMPO_DA_MARIA).
ID_DA_CONVERSA_DE_TESTE, ID_DO_NOVO, ID_DA_CONVERSA_DESENHADA = "tom-maria", "tom-maria-nova", "tom-maria-chat"
ACAO_DA_MARIA, CAMPO_DA_MARIA = "tom-maria-acao", "tom-maria-campo"
MAXIMO_DE_RODADAS = 30
# 11/12: o período e o horário das conversas da rodada e das falhas contadas.
TELA = "tom"
ID_DO_PERIODO = "tom-periodo"
PADRAO = periodo.Escolha.SETE_DIAS
intervalo.registrar(ID_DO_PERIODO, TELA, PADRAO, com_ligados=False)
ID_DAS_HORAS = "tom-horas"
regua.registrar(ID_DAS_HORAS)
TIRAR, ID_DOS_FILTROS, ID_DA_RODADA = "tom-tirar", "tom-filtros", "tom-rodada"
ID_DO_SUB_DA_RODADA, ID_DO_QUE_A_MARIA_FEZ = "tom-rodar-sub", "tom-maria-fez"
# Até quantas conversas uma rodada lê (as mais recentes do período): o custo fica perto do que era (30 recentes).
CONVERSAS_POR_RODADA = fontes.CONVERSAS_NA_LISTA
POR_VOLTA = 3
INTERVALO_MS = 2500
MAXIMO_NO_CHAT = 30

# Frases inventadas para o chat de teste, uma para cada canto da escala (e uma que o classificador erra).
EXEMPLOS = (
    "Bom dia, queria saber como funciona o atendimento da Defensoria.",
    "Já é a terceira vez que eu explico e ninguém resolve nada!",
    "Minha mãe faleceu mês passado e não sei o que fazer com a pensão.",
    "Estou preocupada porque a audiência é amanhã e não tenho advogado.",
    "Meu ex fica me ligando e quer saber onde eu estou o tempo todo.",
    "Meu marido me bateu ontem e estou com medo de voltar para casa.",
    "Meu irmão foi preso e estou com muito medo do que pode acontecer.",
    "Ele está aqui na porta me ameaçando agora.",
)


# ── O período ────────────────────────────────────────────────────────────────


def conversas_do_periodo(leitura: Leitura[list[ConversaRecente]] | None, p: periodo.Periodo, faixa: tuple[int, int] | None) -> list[ConversaRecente]:
    """As conversas do release (a produção não grava o texto) cuja última linha cai no período e no horário, da mais
    recente."""
    lidas = leitura.valor if leitura is not None and leitura.estado is Estado.OK and leitura.valor else []
    do_release = [c for c in lidas if c.ambiente is Ambiente.RELEASE]
    return no_periodo(do_release, p.primeiro_dia, p.ultimo_dia, faixa)


def nome_da_rodada(p: periodo.Periodo, faixa: tuple[int, int] | None) -> str:
    """ "7 dias · 05/12 a 11/12", "11/12, das 14h às 16h"."""
    return periodo.curto(p) + (f", {escrever_faixa(faixa)}" if faixa else "")


def texto_do_botao(quantas: int) -> str:
    if quantas > CONVERSAS_POR_RODADA:
        return f"Rodar nas {numero(CONVERSAS_POR_RODADA)} mais recentes de {numero(quantas)} conversas do período"
    if quantas == 0:
        return "Nenhuma conversa do release no período"
    if quantas == 1:
        return "Rodar na conversa do período"
    return f"Rodar nas {numero(quantas)} conversas do período"


def limites_do_periodo(p: periodo.Periodo, agora: datetime) -> tuple[datetime, datetime]:
    """Do começo do primeiro dia ao fim do último (ou agora), na hora de Brasília."""
    inicio = datetime(p.primeiro_dia.year, p.primeiro_dia.month, p.primeiro_dia.day, tzinfo=FUSO)
    ultimo = datetime(p.ultimo_dia.year, p.ultimo_dia.month, p.ultimo_dia.day, tzinfo=FUSO) + timedelta(days=1)
    return inicio, min(ultimo, agora)


def antes_dos_logs(p: periodo.Periodo, agora: datetime) -> bool:
    return p.primeiro_dia < agora.astimezone(FUSO).date() - timedelta(days=fontes.DIAS_DO_HISTORICO - 1)


def _filtro(p: periodo.Periodo, faixa: tuple[int, int] | None, agora: datetime) -> list[Any]:
    """O filtro da rodada, como nas outras telas: o período e o horário escolhidos, com x, e Limpar."""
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
    dica = "A rodada lê as conversas do release cuja última linha cai no período e no horário; as falhas da Maria também."
    if antes_dos_logs(p, agora):
        dica = f"Os logs guardam só os últimos {fontes.DIAS_DO_HISTORICO} dias: antes disso, não há conversas nem falhas."
    return [
        html.Span("FILTRO DA RODADA", className="flx-filtro-rotulo"),
        html.Strong(periodo.curto(p), className="flx-filtro-periodo") if p.escolha is PADRAO else None,
        *chips,
        html.Span(dica, className="flx-filtro-dica"),
        html.Span(intervalo.botao_copiar(ID_DO_PERIODO), className="result-filtros-acoes"),
    ]


def _eventos(p: periodo.Periodo, faixa: tuple[int, int] | None, agora: datetime) -> Leitura[dict[str, int]]:
    inicio, fim = limites_do_periodo(p, agora)
    return ler_eventos_do_tom(inicio=inicio, fim=fim, faixa=faixa)


# ── O que vem de cada conversa ──────────────────────────────────────────────


def ler_uma(chat_id: str, fluxo: str, fim: str) -> dict[str, Any]:
    """Lê a conversa, roda o classificador nas mensagens da pessoa e devolve só os rótulos (nunca o texto)."""
    leitura = ler_conversa(chat_id)
    base: dict[str, Any] = {"chat": chat_id, "fluxo": fluxo, "fim": fim, "mensagens": 0, "itens": [], "erro": None}
    if leitura.estado is not Estado.OK or not leitura.valor:
        base["erro"] = "nao_gravada" if leitura.motivo == NAO_GRAVADA else "sem_leitura"
        return base
    mensagens = leitura.valor
    da_pessoa = [m for m in mensagens if m.autor == "assistido"]
    gravado = {m.seq: m for m in da_pessoa}
    lidas = classificador.classificar([(m.seq, texto) for m in da_pessoa if (texto := m.texto)])
    base["mensagens"] = len(mensagens)
    base["fluxo"] = next((m.fluxo for m in reversed(mensagens) if m.fluxo), fluxo)
    base["itens"] = []
    textos = {m.seq: m.texto for m in da_pessoa if m.texto}
    base.update(frase_da_conversa([lida._asdict() for lida in lidas], textos))
    for lida in lidas:
        g = gravado.get(lida.seq)
        base["itens"].append(
            {
                **lida._asdict(),
                "gravada_emocao": g.emocao if g else None,
                "gravada_violencia": g.violencia if g else None,
                "gravada_tom": g.tom if g else None,
                "gravada_risco": g.risco if g else None,
            }
        )
    return base


TAMANHO_DA_FRASE = 120


def cortar(texto: str, tamanho: int = TAMANHO_DA_FRASE) -> str:
    texto = " ".join(texto.split())
    return texto if len(texto) <= tamanho else texto[: tamanho - 1].rstrip() + "…"


def frase_da_conversa(lidas: list[dict[str, Any]], textos: dict[int, str]) -> dict[str, Any]:
    """#89 (visor): a emoção principal da conversa (a mais comum; no empate, a que apareceu primeiro) e a frase da
    pessoa que mais pesou nela: entre as mensagens dessa emoção, a de tom mais longe do neutro (3); no empate, a primeira.
    A frase vai cortada em 120 caracteres. Sem emoção lida, nada."""
    com_emocao = [i for i in bons(lidas) if i.get("emocao") and i.get("seq") in textos]
    if not com_emocao:
        return {"emocao_principal": None, "frase": None}
    contagem = Counter(i["emocao"] for i in com_emocao)
    principal = max(contagem, key=lambda e: (contagem[e], -next(n for n, i in enumerate(com_emocao) if i["emocao"] == e)))
    da_principal = [i for i in com_emocao if i["emocao"] == principal]
    escolhida = max(da_principal, key=lambda i: (abs((i.get("tom") or 3) - 3), -da_principal.index(i)))
    return {"emocao_principal": principal, "frase": cortar(textos[escolhida["seq"]])}


# ── As contas ────────────────────────────────────────────────────────────────


def _itens(resultados: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [i for r in resultados for i in r.get("itens") or []]


def tem_gravado(item: dict[str, Any]) -> bool:
    """A Maria gravou rótulo nesta mensagem: a emoção (v1, v2, v4) ou só o número do tom (v3)."""
    return bool(item.get("gravada_emocao")) or item.get("gravada_tom") in NOME_DO_TOM


def igual_ao_gravado(item: dict[str, Any]) -> bool:
    """O mesmo rótulo que a Maria gravou. A emoção e a violência só contam quando a Maria gravou a emoção (o v3 grava
    só o número); o tom e o risco, quando os dois têm."""
    tom, gravado = item.get("tom"), item.get("gravada_tom")
    risco, risco_gravado = item.get("risco"), item.get("gravada_risco")
    mesma_emocao = not item.get("gravada_emocao") or (
        item.get("emocao") == item.get("gravada_emocao") and (item.get("violencia") or "nenhuma") == (item.get("gravada_violencia") or "nenhuma")
    )
    return mesma_emocao and (tom is None or gravado is None or tom == gravado) and (risco is None or risco_gravado is None or risco == risco_gravado)


def tom_medio(itens: list[dict[str, Any]]) -> float | None:
    """A média do número do tom (1 a 5) nas mensagens que têm; None sem nenhuma."""
    tons = [int(i["tom"]) for i in bons(itens) if i.get("tom") in NOME_DO_TOM]
    return round(statistics.mean(tons), 1) if tons else None


def _tom_medio(valor: float | None) -> str:
    return f"{valor:.1f}".replace(".", ",") + " de 5" if valor is not None else "sem número"


def totais(resultados: list[dict[str, Any]]) -> dict[str, int]:
    itens = _itens(resultados)
    lidos = bons(itens)
    gravados = [i for i in itens if tem_gravado(i)]
    iguais = [i for i in gravados if igual_ao_gravado(i)]
    return {
        "conversas": len(resultados),
        "com_mensagens": sum(1 for r in resultados if r.get("itens")),
        "nao_gravadas": sum(1 for r in resultados if r.get("erro") == "nao_gravada"),
        "mensagens": len(itens),
        "classificadas": len(lidos),
        "fora_do_formato": sum(1 for i in itens if not i.get("falhou") and not i.get("emocao")),
        "sem_resposta": sum(1 for i in itens if i.get("falhou")),
        "gravadas": len(gravados),
        "iguais": len(iguais),
        "ms_medio": round(statistics.mean(i.get("ms") or 0 for i in itens)) if itens else 0,
        "tokens": sum((i.get("tokens_entrada") or 0) + (i.get("tokens_saida") or 0) for i in itens),
    }


def pior_violencia(itens: list[dict[str, Any]]) -> str:
    lidos = bons(itens)
    return max((i.get("violencia") or "nenhuma" for i in lidos), key=lambda v: ORDEM_DA_VIOLENCIA.get(v, 0), default="nenhuma")


def com_risco_agora(itens: list[dict[str, Any]]) -> bool:
    """Alguma mensagem da conversa com risco agora (v4)."""
    return any(chave_do_risco(i) == "risco" for i in bons(itens))


def por_fluxo(resultados: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Uma linha por fluxo: conversas lidas, mensagens classificadas, a emoção mais comum e o tom médio; no v4,
    quantas mensagens com tom 1 (muito mal) e quantas conversas com risco agora; nos prompts antigos, quantas
    vulneráveis e quantas conversas com relato de violência."""
    grupos: dict[str, list[dict[str, Any]]] = {}
    for r in resultados:
        if r.get("itens"):
            grupos.setdefault(r.get("fluxo") or "", []).append(r)
    linhas = []
    for fluxo, rs in grupos.items():
        lidos = bons(_itens(rs))
        emocoes = Counter(i["emocao"] for i in lidos)
        linhas.append(
            {
                "fluxo": fluxo,
                "conversas": len(rs),
                "mensagens": len(lidos),
                "mais_comum": emocoes.most_common(1)[0][0] if emocoes else "",
                "tom_medio": tom_medio(lidos),
                "vulneraveis": emocoes["vulneravel"],
                "com_relato": sum(1 for r in rs if pior_violencia(r["itens"]) == "relata"),
                "muito_mal": sum(1 for i in lidos if i.get("tom") == 1),
                "com_risco": sum(1 for r in rs if com_risco_agora(r["itens"])),
            }
        )
    return sorted(linhas, key=lambda linha: -linha["conversas"])


def codigo(item: dict[str, Any]) -> str:
    """O rótulo como o modelo responde ("medo 2 0" no v4, "V12" nos antigos); "?" para fora do formato e "x" sem resposta."""
    if item.get("falhou"):
        return "x"
    return str(item.get("saida") or "?") if item.get("emocao") else "?"


# ── As partes da tela ────────────────────────────────────────────────────────


def _fichas(pares: list[tuple[str, str]]) -> html.Div:
    return html.Div(
        [
            html.Div([html.Span(rotulo, className="cnv-ficha-rotulo"), html.Strong(valor, className="cnv-ficha-valor")], className="cnv-ficha")
            for rotulo, valor in pares
        ],
        className="cnv-fichas",
    )


def _o_que_a_maria_fez(eventos: Leitura[dict[str, int]], resultados: list[dict[str, Any]], agora: datetime) -> html.Section:
    t = totais(resultados)
    pecas: list[Any] = [html.H2("O que a Maria já fez")]
    if eventos.estado is Estado.INDISPONIVEL:
        pecas.append(texto_de_falha(eventos))
    else:
        contagem = eventos.valor or {}
        gravado = f"{numero(t['gravadas'])} de {numero(t['mensagens'])} mensagens lidas" if resultados else "rode nas conversas para contar"
        pecas.append(
            _fichas(
                [
                    ("Tom gravado pela Maria", gravado),
                    *[(texto.capitalize(), numero(contagem.get(evento, 0))) for evento, texto in EVENTOS_DO_TOM.items()],
                ]
            )
        )
        if resultados and not t["gravadas"]:
            pecas.append(
                html.P(
                    "Nenhuma mensagem lida tem tom gravado: a classificação da Maria (CLASSIFICAR_TOM) está desligada no release. "
                    "Quando ela for ligada, esta tela compara o que ela gravou com o que o classificador diz aqui.",
                    className="cnv-vazio",
                )
            )
    pecas.append(html.Footer(nota_de_fonte([eventos], agora), className="quadro-pe"))
    return html.Section(pecas, className="quadro cnv-quadro", **aria(label="O que a Maria já fez"))


def _progresso(feitas: int, total: int, rodando: bool) -> list[Any]:
    if not total:
        return []
    texto = f"Lendo {numero(feitas)} de {numero(total)} conversas…" if rodando else f"Leu {numero(feitas)} de {numero(total)} conversas."
    return [
        html.Div(
            [html.Span(className="tom-barra-feito", style={"width": f"{round(100 * feitas / total)}%"})],
            className="tom-barra",
            role="progressbar",
            **aria(valuenow=str(feitas), valuemax=str(total), label="Conversas lidas"),
        ),
        html.Span(texto, className="cnv-sub"),
    ]


def _alerta(valor: int) -> html.Td:
    """O número de conversas com risco (ou relato de violência): acima de zero, em vermelho e negrito."""
    return html.Td(numero(valor), className="cnv-mono" + (" tom-alerta" if valor else ""))


def _etiqueta(perigo: bool, texto: str, classe: str) -> html.Span:
    """A última coluna da tabela por conversa: pílula vermelha clara no perigo; texto simples no resto."""
    return html.Span(texto, className=f"cnv-tom {classe}") if perigo else html.Span(texto, className="tom-etiqueta")


def _tabela_por_fluxo(resultados: list[dict[str, Any]]) -> html.Div:
    v4 = com_risco(_itens(resultados))
    finais = ("Muito mal (tom 1)", "Com risco agora") if v4 else ("Vulneráveis", "Com relato de violência")
    titulos = ("Fluxo", "Conversas", "Mensagens", "Emoção mais comum", "Tom médio", *finais)
    cabeca = html.Thead(html.Tr([html.Th(t) for t in titulos]))
    linhas = [
        html.Tr(
            [
                html.Td(nome_do_fluxo(linha["fluxo"]) if linha["fluxo"] else "Antes do fluxo"),
                html.Td(numero(linha["conversas"]), className="cnv-mono"),
                html.Td(numero(linha["mensagens"]), className="cnv-mono"),
                html.Td(NOME_DA_EMOCAO.get(linha["mais_comum"], "nenhuma")),
                html.Td(_tom_medio(linha["tom_medio"]), className="cnv-mono"),
                html.Td(numero(linha["muito_mal"] if v4 else linha["vulneraveis"]), className="cnv-mono"),
                _alerta(linha["com_risco"] if v4 else linha["com_relato"]),
            ]
        )
        for linha in por_fluxo(resultados)
    ]
    return html.Div(html.Table([cabeca, html.Tbody(linhas)], className="cnv-tabela tom-tabela"), className="cnv-rolagem")


def emocao_e_frase(emocao: str | None, frase: str | None) -> list[Any] | str:
    """#89: o emoticon e o nome da emoção principal e, embaixo, a frase da pessoa que mais pesou nela."""
    if not emocao:
        return ""
    pecas: list[Any] = [
        html.Span(
            [html.Span(EMOTICON_DA_EMOCAO.get(emocao, ""), className="tom-emoticon", **aria(hidden="true")), NOME_DA_EMOCAO.get(emocao, emocao)],
            className=f"cnv-tom cnv-tom-{emocao}",
        )
    ]
    if frase:
        pecas.append(html.Q(frase, className="tom-frase-texto"))
    return pecas


def _caso(chat_id: str) -> str:
    codigo_ = codigo_do_caso(chat_id)
    if codigo_:
        return codigo_
    return chat_id if len(chat_id) <= 14 else f"{chat_id[:6]}…{chat_id[-6:]}"


def _tabela_por_conversa(resultados: list[dict[str, Any]]) -> html.Div:
    v4 = com_risco(_itens(resultados))
    ultima = "Risco agora" if v4 else "Pior violência"
    cabeca = html.Thead(html.Tr([html.Th(t) for t in ("Quando", "Fluxo", "Caso", "Emoção principal e a frase", "Mensagens da pessoa, em ordem", ultima)]))
    linhas = []
    for r in resultados:
        itens = r.get("itens") or []
        principal: Any = emocao_e_frase(r.get("emocao_principal"), r.get("frase"))
        if r.get("erro"):
            sequencia: Any = html.Span("sem mensagens gravadas" if r["erro"] == "nao_gravada" else "não deu para ler", className="cnv-sem-texto")
            pior: Any = ""
        else:
            sequencia = html.Span(" → ".join(codigo(i) for i in itens) or "nenhuma mensagem da pessoa", className="cnv-mono")
            if v4:
                perigo = com_risco_agora(itens)
                pior = _etiqueta(perigo, NOME_DO_RISCO["risco" if perigo else "sem_risco"].lower(), "cnv-risco-agora")
            else:
                chave = pior_violencia(itens)
                pior = _etiqueta(chave != "nenhuma", NOME_DA_VIOLENCIA[chave].lower(), f"cnv-violencia-{chave}")
        quando = datetime.fromisoformat(r["fim"]) if r.get("fim") else None
        linhas.append(
            html.Tr(
                [
                    html.Td(data_e_hora_curta(quando) if quando else "", className="cnv-mono"),
                    html.Td(nome_do_fluxo(r["fluxo"]) if r.get("fluxo") else "Antes do fluxo"),
                    # 11/12: o código do caso, o mesmo da tela Conversas; o chatId fica na dica, para abrir lá.
                    html.Td(_caso(r["chat"]), className="cnv-mono", title=r["chat"]),
                    html.Td(principal, className="tom-frase"),
                    html.Td(sequencia),
                    html.Td(pior),
                ]
            )
        )
    return html.Div(html.Table([cabeca, html.Tbody(linhas)], className="cnv-tabela tom-tabela"), className="cnv-rolagem")


def analise(resultados: list[dict[str, Any]], fila: list[Any], total: int, agora: datetime, rodada: str = "") -> list[Any]:
    """A parte que cresce enquanto o classificador lê: progresso, números, gráficos e as duas tabelas."""
    rodando = bool(fila)
    pecas: list[Any] = _progresso(len(resultados), total, rodando)
    if rodada and resultados:
        pecas.append(html.Span(f"Rodada de {rodada}.", className="cnv-sub tom-rodada"))
    if not resultados:
        pecas.append(
            html.P(
                "Ainda não rodou. Rodar lê as conversas do release do período, uma por vez, e o classificador lê cada mensagem da pessoa "
                "atendida (algumas centenas de tokens e cerca de 1 segundo cada; menos de US$ 0,001 por mensagem). Nada é gravado.",
                className="cnv-vazio",
            )
        )
        return pecas
    t = totais(resultados)
    pecas.append(
        _fichas(
            [
                ("Conversas lidas", f"{numero(t['com_mensagens'])} com mensagens, {numero(t['nao_gravadas'])} sem gravação"),
                ("Mensagens da pessoa", f"{numero(t['classificadas'])} classificadas de {numero(t['mensagens'])}"),
                ("Fora do formato ou sem resposta", f"{numero(t['fora_do_formato'])} e {numero(t['sem_resposta'])}"),
                ("Tom médio", _tom_medio(tom_medio(_itens(resultados)))),
                ("Igual ao gravado", f"{numero(t['iguais'])} de {numero(t['gravadas'])}" if t["gravadas"] else "sem tom gravado"),
                ("Tempo e tokens", f"{numero(t['ms_medio'])} ms por mensagem · {numero(t['tokens'])} tokens"),
            ]
        )
    )
    itens = _itens(resultados)
    pecas += graficos(itens, "Nenhuma mensagem classificada ainda.")
    if por_fluxo(resultados):
        pecas += [html.H3("Por fluxo"), _tabela_por_fluxo(resultados)]
    pecas += [
        html.H3("Por conversa"),
        html.Span(
            "O rótulo de cada mensagem da pessoa, na ordem da conversa, como o modelo responde: a emoção, o tom de 1 (muito mal) a 5 "
            "(muito bem) e o risco agora (0 ou 1). Rodadas guardadas antes do prompt v4 mostram o código antigo (letra da emoção, tom e "
            "violência de 0 a 2).",
            className="cnv-nota",
        ),
        _tabela_por_conversa(resultados),
    ]
    return pecas


def _rodar(total_disponivel: int) -> html.Div:
    return html.Div(
        [
            html.Button(
                [icone("ia"), texto_do_botao(total_disponivel)],
                id=ID_DO_RODAR,
                n_clicks=0,
                className="cnv-botao cnv-botao-cls",
                disabled=not total_disponivel,
                title="Lê cada conversa e roda o classificador nas mensagens da pessoa atendida",
            ),
            html.Button("Parar", id=ID_DO_PARAR, n_clicks=0, className="cnv-fechar", title="Para de ler; o que já foi lido continua na tela"),
        ],
        className="cnv-acoes",
    )


# ── O chat de teste ──────────────────────────────────────────────────────────


def _rotulo(m: dict[str, Any]) -> list[Any]:
    """Os chips do classificador de uma mensagem: o emoticon e a emoção, o tom, o risco (ou a violência) e a saída."""
    if m.get("falhou"):
        return [html.Span("não respondeu", className="cnv-tom cnv-cls-falha")]
    if not m.get("emocao"):
        return [html.Span(f"fora do formato: {m.get('saida') or 'vazia'}", className="cnv-tom cnv-cls-falha")]
    emocao = m["emocao"]
    rotulo: list[Any] = [
        html.Span(
            [html.Span(EMOTICON_DA_EMOCAO.get(emocao, ""), className="tom-emoticon", **aria(hidden="true")), NOME_DA_EMOCAO.get(emocao, emocao)],
            className=f"cnv-tom cnv-cls cnv-tom-{emocao}",
        )
    ]
    # v6: as outras emoções da mensagem, depois da principal, da mais forte para a mais fraca.
    for outra in m.get("outras") or ():
        rotulo.append(
            html.Span(
                ["+ ", html.Span(EMOTICON_DA_EMOCAO.get(outra, ""), className="tom-emoticon", **aria(hidden="true")), NOME_DA_EMOCAO.get(outra, outra)],
                className=f"cnv-tom cnv-cls cnv-tom-outra cnv-tom-{outra}",
                title="outra emoção da mensagem",
            )
        )
    if m.get("tom") in NOME_DO_TOM:
        rotulo.append(html.Span(f"tom {NOME_DO_TOM[m['tom']]}", className=f"cnv-tom cnv-cls cnv-tom-nivel cnv-tom-nivel-{m['tom']}"))
    risco = chave_do_risco(m)
    if risco:
        rotulo.append(html.Span(NOME_DO_RISCO[risco], className="cnv-tom cnv-cls" + (" cnv-risco-agora" if risco == "risco" else "")))
    elif m.get("violencia"):
        violencia = m["violencia"]
        rotulo.append(html.Span(NOME_DA_VIOLENCIA.get(violencia, violencia), className=f"cnv-tom cnv-cls cnv-violencia-{violencia}"))
    rotulo.append(html.Span(f"{m.get('saida')} · {numero(m.get('ms') or 0)} ms", className="cnv-cls-detalhe"))
    return rotulo


def chat_de_teste(mensagens: list[dict[str, Any]]) -> list[Any]:
    baloes: list[Any] = []
    for m in mensagens:
        rotulo = _rotulo(m)
        baloes.append(
            html.Li(
                [
                    html.Div([html.Strong("Teste"), html.Span(m.get("hora") or "", className="cnv-hora")], className="cnv-balao-topo"),
                    html.P(m.get("texto") or "", className="cnv-texto"),
                    html.Div([html.Span("Classificador", className="cnv-tom-origem"), *rotulo], className="cnv-tons"),
                ],
                className="cnv-balao cnv-assistido",
            )
        )
    pecas: list[Any] = []
    if baloes:
        pecas.append(html.Ol(baloes, className="cnv-baloes", **aria(label="Mensagens de teste")))
        pecas += graficos([{**m, "seq": i} for i, m in enumerate(mensagens)], "", com_linha=True)
    else:
        pecas.append(html.P("Escreva uma frase inventada ou clique num exemplo. Cada envio chama o classificador uma vez.", className="cnv-vazio"))
    return pecas


def _simulador() -> html.Section:
    exemplos = html.Div(
        [
            html.Button(texto if len(texto) <= 48 else texto[:46] + "…", id={"tipo": EXEMPLO, "i": i}, n_clicks=0, className="cnv-chip", title=texto)
            for i, texto in enumerate(EXEMPLOS)
        ],
        className="cnv-chips",
        **aria(label="Exemplos"),
    )
    entrada = html.Div(
        [
            html.Label("Mensagem de teste", htmlFor=ID_DO_TEXTO, className="tom-rotulo"),
            dcc.Textarea(id=ID_DO_TEXTO, placeholder="Escreva como uma pessoa atendida escreveria (texto inventado)", className="tom-texto", maxLength=600),
            html.Div(
                [
                    html.Button("Enviar", id=ID_DO_ENVIAR, n_clicks=0, className="cnv-botao"),
                    html.Button("Limpar o chat", id=ID_DO_LIMPAR, n_clicks=0, className="cnv-fechar"),
                ],
                className="cnv-acoes",
            ),
        ],
        className="tom-entrada",
    )
    return html.Section(
        [
            html.Div(
                [html.H2("Chat de teste"), html.Span(f"{classificador.MODELO} · prompt {classificador.VERSAO_PROMPT}", className="cnv-sub cnv-mono")],
                className="cnv-quadro-topo",
            ),
            html.P(
                "Simule a fala de uma pessoa atendida e veja o rótulo que o classificador daria, mensagem a mensagem, como a Maria faria. "
                "Não use dado real: o texto vai ao modelo e fica só nesta aba.",
                className="cnv-nota",
            ),
            exemplos,
            entrada,
            html.Div(chat_de_teste([]), id=ID_DO_CHAT, className="tom-chat"),
        ],
        className="quadro cnv-quadro tom-simulador",
        **aria(label="Chat de teste"),
    )


# ── A conversa de teste com a Maria (#89) ────────────────────────────────────

FEEDBACK_AINDA_NAO = (
    "Como foi o atendimento, pela pessoa: quando a Maria passar a perguntar a nota e, em violência doméstica, se houve "
    "acolhimento (issue #720 da Maria), a resposta aparece aqui e no quadro de feedback."
)


def resumo_da_conversa(mensagens: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """O resumo do fim: a emoção principal com a frase, o tom médio, o risco e quantas mensagens."""
    da_pessoa = [m for m in mensagens if m.get("autor") == "assistido"]
    escritas = [m for m in da_pessoa if not m.get("botao")]
    rotulos = [{**m, "seq": i} for i, m in enumerate(escritas)]
    principal = frase_da_conversa(rotulos, {i: str(m.get("texto") or "") for i, m in enumerate(escritas)})
    emocao = principal["emocao_principal"]
    pares = [
        ("Emoção principal", f"{EMOTICON_DA_EMOCAO.get(emocao, '')} {NOME_DA_EMOCAO.get(emocao, emocao)}".strip() if emocao else "nenhuma lida"),
        ("A frase que mais pesou", principal["frase"] or "nenhuma"),
        ("Tom médio", _tom_medio(tom_medio(rotulos))),
        ("Risco agora", "sim, em alguma mensagem" if com_risco_agora(rotulos) else "não"),
        ("Relato antes dos dados", _escuta_no_resumo(escritas)),
        (
            "Mensagens",
            f"{numero(len(escritas))} {'escrita' if len(escritas) == 1 else 'escritas'} e "
            f"{numero(len(da_pessoa) - len(escritas))} de botão da pessoa, "
            f"{numero(sum(1 for m in mensagens if m.get('autor') == 'maria'))} da Maria",
        ),
    ]
    return pares


def _escuta_no_resumo(escritas: list[dict[str, Any]]) -> str:
    """Quantas mensagens a pessoa escreveu na escuta, antes da Maria pedir dado, e o tom mais baixo delas (a gravidade)."""
    ouvidas = [m for m in escritas if m.get("relato")]
    if not ouvidas:
        return "sem escuta (risco agora, ou a conversa começou sem ela)"
    tons = [int(m["tom"]) for m in ouvidas if m.get("tom") in NOME_DO_TOM]
    pior = f", tom mais baixo {NOME_DO_TOM[min(tons)]}" if tons else ""
    return f"{numero(len(ouvidas))} {'mensagem' if len(ouvidas) == 1 else 'mensagens'}{pior}"


def _nota_do_acolhimento(acolhe: dict[str, Any] | None) -> list[Any]:
    """A nota pequena embaixo da fala: de onde veio o acolhimento (catálogo revisado, #299), simulado no Visor."""
    if not acolhe:
        return []
    if acolhe.get("ja_acolheu"):
        return [html.Span("a Maria do release já acolheu nesta fala", className="tom-acolhe-nota")]
    nome = NOME_DA_EMOCAO.get(acolhe.get("grupo") or "", acolhe.get("grupo") or "")
    if not acolhe.get("frase"):
        return [html.Span(f"sentimento: {nome}, sem frase de acolhimento no catálogo", className="tom-acolhe-nota")]
    return [html.Span(f"acolhimento pelo sentimento: {nome} (catálogo revisado, simulado no Visor)", className="tom-acolhe-nota")]


def _fala_com_acolhimento(m: dict[str, Any]) -> html.P:
    """A fala da Maria como a pessoa leria: primeiro o acolhimento da emoção, depois a pergunta do fluxo."""
    acolhe = m.get("acolhimento") or {}
    frase = acolhe.get("frase") if not acolhe.get("ja_acolheu") else None
    if not frase:
        return html.P(m.get("texto") or "", className="cnv-texto")
    return html.P([html.Span(frase, className="tom-acolhe"), " ", m.get("texto") or ""], className="cnv-texto")


def _balao_da_maria(texto: str, hora: str, selo: str | None, rodape: list[Any] | None = None, opcoes: list[str] | None = None) -> html.Li:
    return html.Li(
        [
            html.Div(
                [html.Strong("Maria"), *([html.Span(selo, className="tom-simulada")] if selo else []), html.Span(hora, className="cnv-hora")],
                className="cnv-balao-topo",
            ),
            html.P(texto, className="cnv-texto"),
            *([html.Ul([html.Li(o) for o in opcoes], className="tom-opcoes")] if opcoes else []),
            *(rodape or []),
        ],
        className="cnv-balao cnv-maria",
    )


def _baloes(mensagens: list[dict[str, Any]], selo_da_maria: str = "fala do fluxo, simulada no Visor") -> list[Any]:
    """Os balões do chat de teste: pessoa, Maria e a faixa do Verde simulado."""
    baloes: list[Any] = []
    for m in mensagens:
        if m.get("autor") == "verde":
            baloes.append(html.Li([html.Strong("Verde (simulado): "), m.get("texto") or ""], className="tom-verde"))
        elif m.get("autor") == "envio":
            baloes.append(html.Li([html.Strong("Visor: "), m.get("texto") or ""], className="tom-verde tom-envio"))
        elif m.get("autor") == "assistido":
            baloes.append(
                html.Li(
                    [
                        html.Div(
                            [
                                html.Strong("Pessoa (teste)"),
                                *([html.Span("simulada", className="tom-simulada")] if m.get("simulada") else []),
                                html.Span(m.get("hora") or "", className="cnv-hora"),
                            ],
                            className="cnv-balao-topo",
                        ),
                        html.P(m.get("texto") or "", className="cnv-texto"),
                        html.Div(
                            [html.Span("Classificador", className="cnv-tom-origem"), *_rotulo(m)]
                            if not m.get("botao")
                            else [html.Span("resposta de botão, fora da análise", className="cnv-cls-detalhe")],
                            className="cnv-tons",
                        ),
                    ],
                    className="cnv-balao cnv-assistido",
                )
            )
        else:
            acolhe = m.get("acolhimento") or {}
            # Risco agora: a mensagem do 190 e do 180 vai sozinha, antes (uma pergunta só por mensagem, regra do catálogo).
            if acolhe.get("risco") and not acolhe.get("ja_acolheu"):
                baloes.append(
                    _balao_da_maria(
                        acolhe["risco"],
                        m.get("hora") or "",
                        None,
                        [html.Span("risco agora (catálogo revisado, simulado no Visor)", className="tom-acolhe-nota")],
                    )
                )
            opcoes = [html.Li(o) for o in m.get("opcoes") or []]
            baloes.append(
                html.Li(
                    [
                        html.Div(
                            [
                                html.Strong("Maria"),
                                *([html.Span(m.get("selo") or selo_da_maria, className="tom-simulada")] if m.get("simulada") else []),
                                html.Span(m.get("hora") or "", className="cnv-hora"),
                            ],
                            className="cnv-balao-topo",
                        ),
                        _fala_com_acolhimento(m),
                        *([html.Ul(opcoes, className="tom-opcoes")] if opcoes else []),
                        *_nota_do_acolhimento(acolhe or None),
                    ],
                    className="cnv-balao cnv-maria",
                )
            )
    return baloes


def conversa_com_a_maria(estado: dict[str, Any] | None) -> list[Any]:
    """O chat com a Maria: os balões, a resposta (botões ou texto) e, no fim, o desfecho e o resumo."""
    pecas: list[Any] = []
    if not estado:
        pecas.append(
            html.Div(
                [
                    html.Label("Primeira mensagem, como a pessoa escreveria", className="tom-rotulo"),
                    dcc.Textarea(
                        id={"tipo": CAMPO_DA_MARIA, "campo": "texto"},
                        placeholder="Ex.: meu ex me ameaçou ontem e eu não sei o que fazer",
                        className="tom-texto",
                        maxLength=600,
                    ),
                    html.Div(
                        html.Button("Começar a conversa", id={"tipo": ACAO_DA_MARIA, "acao": "enviar", "v": ""}, n_clicks=0, className="cnv-botao"),
                        className="cnv-acoes",
                    ),
                ],
                className="tom-entrada",
            )
        )
        return pecas
    mensagens = list(estado.get("mensagens") or [])
    baloes = _baloes(mensagens)
    pecas.append(html.Span(f"chatId {estado.get('chat') or ''}", className="cnv-sub cnv-mono"))
    pecas.append(html.Ol(baloes, className="cnv-baloes", **aria(label="Conversa de teste com a Maria")))
    if estado.get("erro"):
        pecas.append(html.P(estado["erro"], className="cnv-alerta", role="alert"))
    fim = estado.get("fim")
    simulado = estado.get("roteiro") or {}
    if not fim and escuta.aberta(estado.get("relato")):
        etapa = (estado.get("relato") or {}).get("etapa")
        botoes_da_escuta = [
            html.Button(o, id={"tipo": ACAO_DA_MARIA, "acao": "relato", "v": str(i)}, n_clicks=0, className="cnv-chip", title=o)
            for i, o in enumerate(escuta.opcoes(estado.get("relato")))
        ]
        pecas.append(
            html.Div(
                [
                    html.P(
                        "Escuta do relato, simulada no Visor: a Maria ouve antes de pedir dado, e o relato inteiro vai à Maria do release no fim da escuta.",
                        className="cnv-vazio",
                    ),
                    *([html.Div(botoes_da_escuta, className="cnv-chips", **aria(label="Botões da Maria"))] if botoes_da_escuta else []),
                    html.Label("Resposta da pessoa", className="tom-rotulo"),
                    dcc.Textarea(
                        id={"tipo": CAMPO_DA_MARIA, "campo": "texto"},
                        placeholder="Conte mais, como a pessoa contaria (texto inventado, sem RG nem CPF)"
                        if etapa != "seguranca"
                        else "Clique em Sim ou Não, ou escreva (escrever vale como Sim)",
                        className="tom-texto",
                        maxLength=600,
                    ),
                    html.Div(
                        html.Button("Responder", id={"tipo": ACAO_DA_MARIA, "acao": "enviar", "v": ""}, n_clicks=0, className="cnv-botao"),
                        className="cnv-acoes",
                    ),
                ],
                className="tom-entrada",
            )
        )
    elif not fim and simulado.get("passo"):
        atual = roteiro.passo(simulado)
        pecas.append(
            html.Div(
                [
                    html.P(
                        "Parte simulada: as falas são as do fluxo da Maria, e nada vai à Maria nem ao Verde."
                        if atual.quem == "pessoa"
                        else "O que o Verde responderia? Escolha, para ver o caminho que a Maria segue.",
                        className="cnv-vazio",
                    ),
                    *(
                        [
                            html.Label("Resposta escrita da pessoa (opcional: vai ao classificador)", className="tom-rotulo"),
                            dcc.Textarea(
                                id={"tipo": CAMPO_DA_MARIA, "campo": "texto"},
                                placeholder="Ex.: sim, mas tenho medo de voltar lá. Escreva e clique em Sim ou Não",
                                className="tom-texto",
                                maxLength=600,
                            ),
                        ]
                        if str(simulado.get("passo")) in roteiro.COM_ESCRITA
                        else []
                    ),
                    html.Div(
                        [
                            html.Button(o, id={"tipo": ACAO_DA_MARIA, "acao": "roteiro", "v": str(i)}, n_clicks=0, className="cnv-chip", title=o)
                            for i, o in enumerate(atual.opcoes)
                        ],
                        className="cnv-chips" + (" tom-chips-verde" if atual.quem == "verde" else ""),
                        **aria(label="Resposta da pessoa" if atual.quem == "pessoa" else "Resposta do Verde, simulada"),
                    ),
                ],
                className="tom-entrada",
            )
        )
    elif not fim:
        fala = estado.get("fala") or {}
        botoes = [
            # O id leva o número da opção, não o texto: acento no id ("Não") não casava com o clique no navegador.
            html.Button(o, id={"tipo": ACAO_DA_MARIA, "acao": "botao", "v": str(i)}, n_clicks=0, className="cnv-chip", title=f"Responder {o}")
            for i, o in enumerate(fala.get("opcoes") or [])
        ]
        documento: list[Any] = []
        if maria.pede_documento(maria.FalaDaMaria(**fala) if fala else None):
            segue = roteiro.pode_seguir(str(fala.get("texto") or ""))
            documento = [
                html.P(
                    "A Maria pediu um documento. No teste não se manda RG, CPF nem processo (o Verde de homologação tem dados reais). "
                    + (
                        "Siga o fluxo simulado até o desfecho: o Visor continua com as falas da Maria, e você escolhe o que o Verde responderia."
                        if segue
                        else "Encerre aqui para ver o resumo, ou responda sem número para ver como ela reage."
                    ),
                    className="cnv-vazio",
                ),
                *(
                    [
                        html.Button(
                            "Seguir o fluxo, simulado",
                            id={"tipo": ACAO_DA_MARIA, "acao": "simular", "v": ""},
                            n_clicks=0,
                            className="cnv-botao",
                            title="Continua com as falas do fluxo da Maria, sem mandar nada à Maria nem ao Verde",
                        )
                    ]
                    if segue
                    else []
                ),
                html.Button(
                    "Encerrar o teste aqui",
                    id={"tipo": ACAO_DA_MARIA, "acao": "encerrar", "v": ""},
                    n_clicks=0,
                    className="cnv-botao cnv-mais",
                    title="Fecha a conversa de teste e mostra o resumo, sem mandar nada à Maria",
                ),
            ]
        pecas.append(
            html.Div(
                [
                    *documento,
                    *([html.Div(botoes, className="cnv-chips", **aria(label="Botões da Maria"))] if botoes else []),
                    html.Label("Resposta da pessoa", className="tom-rotulo"),
                    dcc.Textarea(
                        id={"tipo": CAMPO_DA_MARIA, "campo": "texto"},
                        placeholder="Escreva a resposta (texto inventado, sem RG nem CPF)",
                        className="tom-texto",
                        maxLength=600,
                    ),
                    html.Div(
                        html.Button("Responder", id={"tipo": ACAO_DA_MARIA, "acao": "enviar", "v": ""}, n_clicks=0, className="cnv-botao"),
                        className="cnv-acoes",
                    ),
                ],
                className="tom-entrada",
            )
        )
    else:
        pecas.append(html.P([html.Strong("Desfecho: "), fim], className="tom-desfecho"))
        pecas.append(_fichas(resumo_da_conversa(mensagens)))
        da_pessoa = [{**m, "seq": i} for i, m in enumerate(m for m in mensagens if m.get("autor") == "assistido" and not m.get("botao"))]
        pecas += graficos(da_pessoa, "", com_linha=True)
        pecas.append(_feedback_do_teste(estado.get("feedback")))
    return pecas


def _feedback_do_teste(fb: dict[str, Any] | None) -> html.Div:
    """O feedback no fim da conversa de teste: as perguntas propostas na #720, simuladas no Visor."""
    if not fb:
        return html.Div(html.P(FEEDBACK_AINDA_NAO, className="cnv-nota"))
    pecas: list[Any] = [
        html.H3("Feedback do atendimento", className="tom-feedback-titulo"),
        html.P(
            "Perguntas propostas na issue #720 da Maria, ainda não aprovadas: a Maria não pergunta isso ainda. "
            "Aqui o Visor faz as perguntas, para testar a coleta e o tom da frase; nada vai à Maria.",
            className="cnv-nota",
        ),
        html.Ol(_baloes(list(fb.get("mensagens") or []), "proposta da #720, simulada"), className="cnv-baloes", **aria(label="Feedback do atendimento")),
    ]
    atual = feedback.passo(fb)
    if atual is not None:
        botoes = [
            html.Button(o, id={"tipo": ACAO_DA_MARIA, "acao": "feedback", "v": str(i)}, n_clicks=0, className="cnv-chip", title=o)
            for i, o in enumerate(atual.opcoes)
        ]
        escrita: list[Any] = []
        if atual.escrita:
            escrita = [
                html.Label("A frase da pessoa", className="tom-rotulo"),
                dcc.Textarea(
                    id={"tipo": CAMPO_DA_MARIA, "campo": "texto"},
                    placeholder="Ex.: fui ouvida sem pressa, mas demorou para chegar no encaminhamento",
                    className="tom-texto",
                    maxLength=600,
                ),
                html.Div(
                    html.Button("Responder", id={"tipo": ACAO_DA_MARIA, "acao": "feedback_frase", "v": ""}, n_clicks=0, className="cnv-botao"),
                    className="cnv-acoes",
                ),
            ]
        pecas.append(html.Div([*escrita, html.Div(botoes, className="cnv-chips", **aria(label="Resposta da pessoa"))], className="tom-entrada"))
    else:
        pecas.append(_fichas(feedback.resumo(fb)))
    return html.Div(pecas, className="tom-feedback")


def _conversa_com_a_maria() -> html.Section:
    return html.Section(
        [
            html.Div(
                [
                    html.Div(
                        [html.H2("Conversa de teste com a Maria"), html.Span("Maria do release, de verdade", className="cnv-sub")],
                        className="cnv-titulo",
                    ),
                    html.Button("Nova conversa", id=ID_DO_NOVO, n_clicks=0, className="cnv-fechar", title="Apaga esta conversa da tela e começa outra"),
                ],
                className="cnv-quadro-topo",
            ),
            html.P(
                "Converse com a Maria do começo ao fim, como uma pessoa atendida, e veja o tom que o classificador lê em cada mensagem e, "
                "no fim, o resumo do atendimento. Use só texto inventado e nunca RG, CPF ou número de processo: o Verde de homologação "
                "tem dados reais. A conversa fica gravada no release com o chatId teste-visor, como as do roteiro de QA.",
                className="cnv-nota",
            ),
            html.Div(conversa_com_a_maria(None), id=ID_DA_CONVERSA_DESENHADA, className="tom-chat"),
        ],
        className="quadro cnv-quadro tom-simulador",
        **aria(label="Conversa de teste com a Maria"),
    )


# ── A tela ───────────────────────────────────────────────────────────────────


def rodape() -> str:
    """A linha de fontes do pé da tela (desenho de 08/12); no modo simulado, avisa que tudo é fictício."""
    texto = (
        "Fontes: logs do release (as conversas e as falhas do classificador) e o classificador de tom da Maria, rodado na hora · "
        "cada rodada fica no log do Visor com o email, sem texto"
    )
    return texto + " · dados e conversas fictícios para apresentação" if fonte_simulada_ligada() else texto


def _fonte_do_classificador(agora: datetime) -> Leitura[int]:
    return Leitura(0, Estado.OK, fontes.fonte_classificador(), agora)


def layout(
    periodo: str | None = None,
    de: str | None = None,
    ate: str | None = None,
    mes: str | None = None,
    horas: str | None = None,
    **_: str,
) -> html.Div:
    """O endereço guarda o filtro, como nas outras telas: ?periodo=, ?de=&ate=, ?mes= e ?horas=14-16."""
    ve = quem_ve()
    agora = datetime.now(FUSO)
    inicial = intervalo.da_url(agora, PADRAO, periodo, de, ate, mes)
    p = intervalo.montar(inicial, agora, PADRAO)
    faixa = faixa_de_horas(horas)
    trilha: list[Any] = [
        "Maria",
        " ",
        html.Span("›", **aria(hidden="true")),
        " ",
        "Técnica",
        " ",
        html.Span("›", **aria(hidden="true")),
        " ",
        dcc.Link("Conversas", href="/conversas"),
        " ",
        html.Span("›", **aria(hidden="true")),
        " ",
        "Análise do tom",
    ]
    cabeca_do_topo: list[Any] = [html.P(trilha, className="flx-trilha")]
    historico = ler_historico_de_conversas() if ve.administracao else None
    if ve.administracao:
        filtros = html.Div(
            [
                intervalo.filtro_de_intervalo(ID_DO_PERIODO, agora, inicial),
                regua.filtro_de_horas(ID_DAS_HORAS, regua.valor(faixa), por_hora(conversas_do_periodo(historico, p, None))),
            ],
            className="filtros-lado",
        )
        cabeca_do_topo.append(
            html.Div(
                html.Div([html.P("PERÍODO E HORÁRIO", className="tela-filtro-rotulo"), filtros], className="tela-filtro flx-grupo"),
                className="flx-filtros",
            )
        )
    topo: list[Any] = [
        html.Div(cabeca_do_topo, className="flx-topo"),
        dcc.Link([icone("voltar"), "Conversas"], href="/conversas", className="hpub-voltar tom-voltar"),
        html.Header(
            [
                html.Div([html.H1("Análise do tom", className="tela-nome"), html.P(APRESENTACAO, className="tela-pergunta")], className="gov-cabecalho-texto"),
                selo(ve),
            ],
            className="gov-cabecalho",
        ),
    ]
    if not ve.administracao:
        return html.Div([*topo, so_administracao(ve, "Análise do tom")], className="tela tela-larga tela-porapp flx-tela gov-tela cnv-tela")
    recentes = historico if historico is not None else ler_historico_de_conversas()
    eventos = _eventos(p, faixa, agora)
    disponiveis = len(conversas_do_periodo(recentes, p, faixa))
    rodar = html.Section(
        [
            html.Div(
                [
                    html.Div(
                        [
                            html.H2("Rodar nas conversas do release"),
                            html.Span(
                                [f"{nome_da_rodada(p, faixa)} · ", html.Span(classificador.MODELO, className="cnv-mono")],
                                id=ID_DO_SUB_DA_RODADA,
                                className="cnv-sub",
                            ),
                        ],
                        className="cnv-titulo",
                    ),
                    _rodar(disponiveis),
                ],
                className="cnv-quadro-topo",
            ),
            html.Div(_filtro(p, faixa, agora), id=ID_DOS_FILTROS, className="flx-filtro tom-filtro", **aria(label="Filtro da rodada")),
            *([texto_de_falha(recentes)] if recentes.estado is Estado.INDISPONIVEL else []),
            html.Div(analise([], [], 0, agora), id=ID_DA_ANALISE, className="tom-analise"),
            html.Footer(nota_de_fonte([recentes, _fonte_do_classificador(agora)], agora), className="quadro-pe"),
        ],
        className="quadro cnv-quadro",
        **aria(label="Rodar nas conversas do release"),
    )
    return html.Div(
        [
            *topo,
            dcc.Store(id=ID_DA_FILA, data=[]),
            dcc.Store(id=ID_DOS_RESULTADOS, data=[], storage_type="session"),
            dcc.Store(id=ID_DO_TOTAL, data=0, storage_type="session"),
            dcc.Store(id=ID_DA_RODADA, data="", storage_type="session"),
            # O calendário lê e grava o dia escolhido da tela; a Análise do tom não tem filtro de dia, e ele fica vazio.
            filtro_de_dia.armazem(TELA, None),
            dcc.Store(id=ID_DO_SIMULADO, data=[], storage_type="session"),
            # #89: as frases das conversas reais e a conversa com a Maria ficam só na memória da aba (somem ao recarregar).
            dcc.Store(id=ID_DAS_FRASES, data={}),
            dcc.Store(id=ID_DA_CONVERSA_DE_TESTE, data=None),
            dcc.Interval(id=ID_DO_PASSO, interval=INTERVALO_MS, disabled=True),
            html.Div(
                [html.Div(_o_que_a_maria_fez(eventos, [], agora), id=ID_DO_QUE_A_MARIA_FEZ), rodar, _conversa_com_a_maria(), _simulador()],
                className="cnv-corpo",
            ),
            html.Footer(html.Span(rodape()), className="geral-rodape"),
            html.Div(lista_de_fontes([recentes, eventos, _fonte_do_classificador(agora)], agora)),
        ],
        className="tela tela-larga tela-porapp flx-tela gov-tela cnv-tela tom-tela",
    )


def _so_para_a_administracao() -> QuemVe:
    ve = quem_ve()
    if not ve.administracao:
        raise PreventUpdate
    return ve


@callback(
    Output(f"{ID_DO_PERIODO}-texto", "children"),
    Output(ID_DOS_FILTROS, "children"),
    Output(f"{ID_DAS_HORAS}-miolo", "children"),
    Output(f"{ID_DAS_HORAS}-rotulo", "children"),
    Output(ID_DO_RODAR, "children"),
    Output(ID_DO_RODAR, "disabled"),
    Output(ID_DO_SUB_DA_RODADA, "children"),
    Output(ID_DO_QUE_A_MARIA_FEZ, "children"),
    Input(ID_DO_PERIODO, "data"),
    Input(ID_DAS_HORAS, "data"),
    prevent_initial_call=True,
)
def atualizar_o_periodo(escolhido: Any, horas: Any) -> tuple[Any, ...]:
    """O período ou o horário mudou: o texto, o filtro, a régua, o botão da rodada e as falhas da Maria."""
    _so_para_a_administracao()
    agora = datetime.now(FUSO)
    p = intervalo.montar(escolhido, agora, PADRAO)
    faixa = faixa_de_horas(horas)
    historico = ler_historico_de_conversas()
    quantas = len(conversas_do_periodo(historico, p, faixa))
    return (
        f"{periodo.descrever(p)}{', ' + escrever_faixa(faixa) if faixa else ''} · {intervalo.FUSO_ESCRITO.lower()}",
        _filtro(p, faixa, agora),
        regua.miolo(ID_DAS_HORAS, faixa, por_hora(conversas_do_periodo(historico, p, None))),
        regua.rotulo(faixa),
        [icone("ia"), texto_do_botao(quantas)],
        not quantas,
        [f"{nome_da_rodada(p, faixa)} · ", html.Span(classificador.MODELO, className="cnv-mono")],
        _o_que_a_maria_fez(_eventos(p, faixa, agora), [], agora),
    )


@callback(
    Output(ID_DO_PERIODO, "data", allow_duplicate=True),
    Output(ID_DAS_HORAS, "data", allow_duplicate=True),
    Input({"tipo": TIRAR, "v": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def tirar(_cliques: list[Any]) -> tuple[Any, Any]:
    """O x de cada filtro e o Limpar: o período volta aos 7 dias, o horário ao dia todo."""
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    v = gatilho.get("v")
    return (
        intervalo.valor(PADRAO) if v in ("periodo", "tudo") else dash.no_update,
        None if v in ("horas", "tudo") else dash.no_update,
    )


@callback(
    Output(ID_DA_FILA, "data"),
    Output(ID_DOS_RESULTADOS, "data"),
    Output(ID_DO_TOTAL, "data"),
    Output(ID_DO_PASSO, "disabled"),
    Output(ID_DA_RODADA, "data"),
    Input(ID_DO_RODAR, "n_clicks"),
    Input(ID_DO_PARAR, "n_clicks"),
    State(ID_DO_PERIODO, "data"),
    State(ID_DAS_HORAS, "data"),
    prevent_initial_call=True,
)
def comecar_ou_parar(rodar: Any, parar: Any, escolhido: Any = None, horas: Any = None) -> tuple[Any, Any, Any, bool, Any]:
    ve = _so_para_a_administracao()
    if dash.ctx.triggered_id == ID_DO_PARAR:
        if not parar:
            raise PreventUpdate
        return [], dash.no_update, dash.no_update, True, dash.no_update
    if not rodar:
        raise PreventUpdate
    p = intervalo.montar(escolhido, datetime.now(FUSO), PADRAO)
    faixa = faixa_de_horas(horas)
    conversas = conversas_do_periodo(ler_historico_de_conversas(), p, faixa)[:CONVERSAS_POR_RODADA]
    fila = [[c.chat_id, c.fluxo, c.fim.isoformat()] for c in conversas]
    registrar("tom_em_lote", str(len(fila)), ve)
    return fila, [], len(fila), not fila, nome_da_rodada(p, faixa)


@callback(
    Output(ID_DA_FILA, "data", allow_duplicate=True),
    Output(ID_DOS_RESULTADOS, "data", allow_duplicate=True),
    Output(ID_DO_PASSO, "disabled", allow_duplicate=True),
    Output(ID_DAS_FRASES, "data"),
    Input(ID_DO_PASSO, "n_intervals"),
    State(ID_DA_FILA, "data"),
    State(ID_DOS_RESULTADOS, "data"),
    State(ID_DAS_FRASES, "data"),
    prevent_initial_call=True,
)
def ler_a_proxima(_: Any, fila: Any, resultados: Any, frases: Any = None) -> tuple[Any, Any, bool, Any]:
    ve = _so_para_a_administracao()
    fila, resultados, frases = list(fila or []), list(resultados or []), dict(frases or {})
    if not fila:
        return [], dash.no_update, True, dash.no_update
    lidos = {r["chat"] for r in resultados}
    agora_vez, resto = fila[:POR_VOLTA], fila[POR_VOLTA:]
    for chat_id, fluxo, fim in agora_vez:
        if chat_id in lidos:
            continue
        registrar("conversa_classificada", chat_id, ve)
        lido = ler_uma(chat_id, fluxo, fim)
        # A frase (texto da pessoa) fica só na memória da aba, nunca no armazém da sessão.
        if lido.get("frase"):
            frases[chat_id] = lido["frase"]
        resultados.append({k: v for k, v in lido.items() if k != "frase"})
    return resto, resultados, not resto, frases


@callback(
    Output(ID_DA_ANALISE, "children"),
    Input(ID_DOS_RESULTADOS, "data"),
    Input(ID_DA_FILA, "data"),
    Input(ID_DAS_FRASES, "data"),
    State(ID_DO_TOTAL, "data"),
    State(ID_DA_RODADA, "data"),
)
def desenhar(resultados: Any, fila: Any, frases: Any, total: Any, rodada: Any = "") -> list[Any]:
    _so_para_a_administracao()
    com_frase = [{**r, "frase": (frases or {}).get(r.get("chat"))} for r in list(resultados or [])]
    return analise(com_frase, list(fila or []), int(total or 0), datetime.now(FUSO), str(rodada or ""))


@callback(
    Output(ID_DO_SIMULADO, "data"),
    Output(ID_DO_TEXTO, "value"),
    Input(ID_DO_ENVIAR, "n_clicks"),
    Input(ID_DO_LIMPAR, "n_clicks"),
    Input({"tipo": EXEMPLO, "i": ALL}, "n_clicks"),
    State(ID_DO_TEXTO, "value"),
    State(ID_DO_SIMULADO, "data"),
    prevent_initial_call=True,
)
def simular(_enviar: Any, _limpar: Any, _exemplos: Any, digitado: Any, guardado: Any) -> tuple[Any, Any]:
    ve = _so_para_a_administracao()
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    if not valor:
        raise PreventUpdate
    if gatilho == ID_DO_LIMPAR:
        return [], ""
    if isinstance(gatilho, dict) and gatilho.get("tipo") == EXEMPLO:
        texto = EXEMPLOS[int(gatilho.get("i") or 0) % len(EXEMPLOS)]
    else:
        texto = str(digitado or "").strip()[:600]
    if not texto:
        raise PreventUpdate
    mensagens = list(guardado or [])[-(MAXIMO_NO_CHAT - 1) :]
    lida = classificador.classificar([(len(mensagens), texto)])[0]
    registrar("simulador_de_tom", "1", ve)
    mensagens.append({**lida._asdict(), "texto": texto, "hora": hora_curta(datetime.now(FUSO))})
    return mensagens, ""


def avancar(estado: dict[str, Any] | None, texto: str, ve: QuemVe) -> dict[str, Any]:
    """#89: uma rodada da conversa de teste: classifica a mensagem da pessoa, manda à Maria e guarda a resposta dela.
    Recusada (documento, API fora, conversa acabada), a mensagem não entra e o motivo aparece."""
    agora = hora_curta(datetime.now(FUSO))
    texto = texto.strip()[:600]
    ja_lida: classificador.Leitura | None = None
    if estado is None:
        estado = {"chat": maria.novo_chat(), "mensagens": [], "fala": None, "fim": None, "erro": None}
        registrar("simulador_com_a_maria", estado["chat"], ve)
        if not maria.tem_documento(texto):
            aberta, ja_lida = _abrir_a_escuta(estado, texto, agora)
            if aberta is not None:
                return aberta
    estado = {**estado, "mensagens": list(estado.get("mensagens") or []), "erro": None}
    rodada = sum(1 for m in estado["mensagens"] if m.get("autor") == "assistido")
    if rodada >= MAXIMO_DE_RODADAS:
        return {**estado, "erro": f"A conversa de teste vai até {MAXIMO_DE_RODADAS} mensagens. Comece outra."}
    if escuta.aberta(estado.get("relato")):
        return _ouvir(estado, texto, agora)
    anterior = maria.FalaDaMaria(**estado["fala"]) if estado.get("fala") else None
    try:
        fala = maria.falar(estado["chat"], texto, anterior, rodada=_falas_reais(estado))
    except FalhaDaConversa as erro:
        return {**estado, "erro": str(erro)}
    # A resposta de botão (Sim, Não, uma opção) não diz como a pessoa está: não vai ao classificador nem ao resumo.
    da_maria: dict[str, Any] = {"autor": "maria", "texto": fala.texto, "opcoes": list(fala.opcoes)}
    if anterior is not None and texto in anterior.opcoes:
        estado["mensagens"].append({"autor": "assistido", "texto": texto, "hora": agora, "botao": True})
    else:
        lida = ja_lida or classificador.classificar([(rodada, texto)])[0]
        estado["mensagens"].append({**lida._asdict(), "autor": "assistido", "texto": texto, "hora": agora})
        acolhe = _acolher(estado, lida, fala.texto)
        if acolhe:
            da_maria["acolhimento"] = acolhe
    estado["mensagens"].append({**da_maria, "hora": hora_curta(datetime.now(FUSO))})
    return _com_feedback({**estado, "fala": fala._asdict(), "fim": maria.desfecho(fala)})


def _falas_reais(estado: dict[str, Any]) -> int:
    """Quantas falas a Maria do release já deu (escolhe a fala da Maria inventada, na fonte simulada)."""
    return sum(1 for m in estado.get("mensagens") or [] if m.get("autor") == "maria" and not m.get("simulada"))


def _abrir_a_escuta(estado: dict[str, Any], texto: str, agora: str) -> tuple[dict[str, Any] | None, classificador.Leitura]:
    """A 1ª mensagem: em vez de mandar já à Maria, o Visor acolhe e convida a contar mais (catálogo revisado). Sem escuta
    (None, com a leitura para não classificar de novo), a conversa segue como antes: com risco agora, a Maria recebe na
    hora; e também se o classificador não respondeu."""
    lida = classificador.classificar([(0, texto)])[0]
    if lida.falhou or not lida.emocao:
        return None, lida
    grupo = conducao.grupo_da_emocao(lida.emocao, lida.tom)
    passo = escuta.abrir(texto, grupo, bool(lida.risco))
    if passo is None or passo.fala is None:
        return None, lida
    estado = {**estado, "mensagens": [{**lida._asdict(), "autor": "assistido", "texto": texto, "hora": agora, "relato": True}]}
    fala = {**passo.fala, "hora": hora_curta(datetime.now(FUSO))}
    if grupo != "medo":
        # No medo, só a pergunta de segurança: com o acolhimento, a mensagem passaria de duas frases (regra do catálogo).
        acolhe = _acolher(estado, lida, "")
        if acolhe:
            fala["acolhimento"] = acolhe
    estado["mensagens"].append(fala)
    return {**estado, "relato": passo.relato}, lida


def _ouvir(estado: dict[str, Any], texto: str, agora: str) -> dict[str, Any]:
    """Uma resposta escrita na escuta: vai ao classificador; a Maria (simulada) acolhe e pergunta se há mais, ou, no fim da
    escuta (ou com risco agora), o relato inteiro vai à Maria do release."""
    if maria.tem_documento(texto):
        return {**estado, "erro": maria.SEM_DOCUMENTO}
    seq = sum(1 for m in estado["mensagens"] if m.get("autor") == "assistido")
    lida = classificador.classificar([(seq, texto)])[0]
    estado["mensagens"].append({**lida._asdict(), "autor": "assistido", "texto": texto, "hora": agora, "relato": True})
    passo = escuta.escrever(estado["relato"], texto, bool(lida.risco) and not lida.falhou)
    estado = {**estado, "relato": passo.relato}
    if passo.mandar:
        return _mandar_o_relato(estado, None if lida.falhou else lida)
    if passo.fala is not None:
        fala = {**passo.fala, "hora": hora_curta(datetime.now(FUSO))}
        acolhe = _acolher(estado, lida, "")
        if acolhe:
            fala["acolhimento"] = acolhe
        estado["mensagens"].append(fala)
    return estado


def escolher_na_escuta(estado: dict[str, Any], indice: Any) -> dict[str, Any]:
    """Um botão da escuta: Sim ou Não da pergunta de segurança do medo, ou "Não, é só isso"."""
    relato = estado.get("relato")
    if estado.get("fim") or not escuta.aberta(relato):
        raise PreventUpdate
    try:
        passo = escuta.escolher(relato or {}, int(indice))
    except (TypeError, ValueError):
        raise PreventUpdate from None
    agora = hora_curta(datetime.now(FUSO))
    botao = escuta.opcoes(relato)[int(indice)]
    mensagens = [*(estado.get("mensagens") or []), {"autor": "assistido", "texto": botao, "hora": agora, "botao": True}]
    estado = {**estado, "mensagens": mensagens, "relato": passo.relato, "erro": None}
    if passo.mandar:
        return _mandar_o_relato(estado, None)
    if passo.fala is not None:
        mensagens.append({**passo.fala, "hora": agora})
    return _com_feedback({**estado, "fim": passo.fim}) if passo.fim else estado


def _mandar_o_relato(estado: dict[str, Any], lida: classificador.Leitura | None) -> dict[str, Any]:
    """O fim da escuta: o relato inteiro vai à Maria do release, que começa o fluxo dela. A fala dela ganha o acolhimento
    da última mensagem escrita (se houver)."""
    relato = estado.get("relato") or {}
    completo = escuta.completo(relato)
    partes = len(relato.get("partes") or [])
    try:
        fala = maria.falar(estado["chat"], completo, None, rodada=_falas_reais(estado))
    except FalhaDaConversa as erro:
        # Volta para a etapa "mais": "Não, é só isso" manda de novo.
        return {**estado, "relato": {**relato, "etapa": "mais"}, "erro": str(erro)}
    agora = hora_curta(datetime.now(FUSO))
    mensagens = [
        *(estado.get("mensagens") or []),
        {
            "autor": "envio",
            "texto": f"o relato inteiro ({numero(partes)} {'mensagem' if partes == 1 else 'mensagens'}, juntas) foi à Maria do release.",
            "hora": agora,
        },
    ]
    da_maria: dict[str, Any] = {"autor": "maria", "texto": fala.texto, "opcoes": list(fala.opcoes), "hora": agora}
    estado = {**estado, "mensagens": mensagens}
    if lida is not None:
        acolhe = _acolher(estado, lida, fala.texto)
        if acolhe:
            da_maria["acolhimento"] = acolhe
    mensagens.append(da_maria)
    return _com_feedback({**estado, "fala": fala._asdict(), "fim": maria.desfecho(fala)})


def _acolher(estado: dict[str, Any], lida: classificador.Leitura, texto_da_maria: str) -> dict[str, Any] | None:
    """O acolhimento pelo sentimento (catálogo revisado, #299) que entra antes da fala da Maria. Guarda o rodízio no estado."""
    if lida.falhou:
        return None
    escolhido = conducao.escolher(lida.emocao, lida.tom, lida.risco, estado.get("acolhimentos"))
    ja_acolheu = any(f.texto in texto_da_maria for f in (conducao.RISCO, *(x for g in conducao.ACOLHIMENTO.values() for x in g)))
    if not ja_acolheu:
        estado["acolhimentos"] = conducao.guardar(estado.get("acolhimentos"), escolhido)
    return {
        "grupo": escolhido.grupo,
        "risco": escolhido.risco.texto if escolhido.risco else None,
        "frase": escolhido.frase.texto if escolhido.frase else None,
        "id": escolhido.frase.id if escolhido.frase else None,
        "ja_acolheu": ja_acolheu,
    }


def _com_feedback(estado: dict[str, Any]) -> dict[str, Any]:
    """Com o desfecho (não o "parou no documento"), começam as perguntas de feedback propostas na #720."""
    if not estado.get("fim") or estado["fim"] == maria.PAROU_NO_DOCUMENTO or estado.get("feedback"):
        return estado
    vd = feedback.e_violencia_domestica(list(estado.get("mensagens") or []), bool(estado.get("roteiro")))
    agora = hora_curta(datetime.now(FUSO))
    inicio = feedback.iniciar(vd)
    return {**estado, "feedback": {**inicio, "mensagens": [{**m, "hora": agora} for m in inicio["mensagens"]]}}


def responder_feedback(estado: dict[str, Any], indice: Any = None, frase: str | None = None) -> dict[str, Any]:
    """Um botão do feedback (nota, acolhimento, "não quero escrever") ou a frase escrita, que vai ao classificador."""
    fb = estado.get("feedback") or {}
    if feedback.passo(fb) is None:
        raise PreventUpdate
    antes = len(fb.get("mensagens") or [])
    try:
        if frase is not None:
            if not frase.strip():
                raise PreventUpdate
            texto = frase.strip()[:600]
            leitura = None if texto == "0" else classificador.classificar([(0, texto)])[0]._asdict()
            fb = feedback.escrever(fb, texto, leitura)
        else:
            fb = feedback.escolher(fb, int(indice))
    except (TypeError, ValueError):
        raise PreventUpdate from None
    agora = hora_curta(datetime.now(FUSO))
    mensagens = [m if i < antes else {**m, "hora": agora} for i, m in enumerate(fb["mensagens"])]
    return {**estado, "feedback": {**fb, "mensagens": mensagens}, "erro": None}


def comecar_o_simulado(estado: dict[str, Any]) -> dict[str, Any]:
    """#89: a Maria pediu processo ou CPF; o Visor segue o fluxo sozinho, com as falas dela (dados/roteiro_da_maria.py)."""
    fala = estado.get("fala") or {}
    if estado.get("fim") or estado.get("roteiro") or not maria.pede_documento(maria.FalaDaMaria(**fala) if fala else None):
        raise PreventUpdate
    texto = str(fala.get("texto") or "")
    if not roteiro.pode_seguir(texto):
        raise PreventUpdate
    mensagens = list(estado.get("mensagens") or [])
    inicio, novas = roteiro.iniciar(texto, mensagens)
    agora = hora_curta(datetime.now(FUSO))
    return {**estado, "roteiro": inicio, "mensagens": mensagens + [{**m, "hora": agora} for m in novas], "erro": None}


def seguir_roteiro(estado: dict[str, Any], indice: Any, escrito: str = "") -> dict[str, Any]:
    """Um clique na parte simulada: a resposta da pessoa ou o que o Verde responderia. Nos passos de Sim/Não, a pessoa pode
    escrever a resposta: o botão decide o caminho, o texto vai ao classificador, e a fala seguinte da Maria ganha o
    acolhimento da emoção lida (o mesmo da parte real)."""
    simulado = estado.get("roteiro") or {}
    if estado.get("fim") or not simulado.get("passo"):
        raise PreventUpdate
    passo_atual = str(simulado.get("passo"))
    try:
        escolha = roteiro.escolher(simulado, int(indice))
    except (TypeError, ValueError):
        raise PreventUpdate from None
    agora = hora_curta(datetime.now(FUSO))
    novas = [{**m, "hora": agora} for m in escolha.mensagens]
    estado = {**estado}
    escrito = (escrito or "").strip()[:600]
    if escrito and passo_atual in roteiro.COM_ESCRITA:
        if maria.tem_documento(escrito):
            return {**estado, "erro": maria.SEM_DOCUMENTO}
        seq = sum(1 for m in estado.get("mensagens") or [] if m.get("autor") == "assistido")
        lida = classificador.classificar([(seq, escrito)])[0]
        novas[0] = {**lida._asdict(), "autor": "assistido", "texto": escrito, "hora": agora, "simulada": True}
        estado["acolhe_pendente"] = _acolher(estado, lida, "")
    pendente = estado.get("acolhe_pendente")
    if pendente:
        # O acolhimento vai para a próxima fala da Maria (depois de uma escolha do Verde, pode ser no clique seguinte).
        for i, m in enumerate(novas):
            if m.get("autor") == "maria":
                novas[i] = {**m, "acolhimento": pendente}
                estado["acolhe_pendente"] = None
                break
    mensagens = list(estado.get("mensagens") or []) + novas
    fim = None
    if escolha.status:
        fim = f"{maria.DESFECHOS.get(escolha.status, escolha.status)} ({escolha.motivo}), na parte simulada"
    return _com_feedback({**estado, "roteiro": escolha.roteiro, "mensagens": mensagens, "fim": fim, "erro": None})


def opcao_clicada(estado: Any, indice: Any) -> str:
    """O texto do botão da Maria pelo número dele; fora da lista, vazio."""
    opcoes = ((estado or {}).get("fala") or {}).get("opcoes") or [] if isinstance(estado, dict) else []
    try:
        return str(opcoes[int(indice)])
    except (TypeError, ValueError, IndexError):
        return ""


@callback(
    Output(ID_DA_CONVERSA_DE_TESTE, "data"),
    Input({"tipo": ACAO_DA_MARIA, "acao": ALL, "v": ALL}, "n_clicks"),
    Input(ID_DO_NOVO, "n_clicks"),
    State({"tipo": CAMPO_DA_MARIA, "campo": ALL}, "value"),
    State(ID_DA_CONVERSA_DE_TESTE, "data"),
    prevent_initial_call=True,
)
def conversar(_acoes: Any, _nova: Any, campos: Any, estado: Any) -> Any:
    ve = _so_para_a_administracao()
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    # Um botão que acabou de nascer na tela redesenhada também dispara, sem clique.
    if not valor:
        raise PreventUpdate
    if gatilho == ID_DO_NOVO:
        return None
    if not isinstance(gatilho, dict):
        raise PreventUpdate
    if gatilho.get("acao") == "encerrar":
        if not isinstance(estado, dict) or estado.get("fim"):
            raise PreventUpdate
        return {**estado, "fim": maria.PAROU_NO_DOCUMENTO, "erro": None}
    if gatilho.get("acao") in ("simular", "roteiro"):
        if not isinstance(estado, dict):
            raise PreventUpdate
        if gatilho.get("acao") == "simular":
            return comecar_o_simulado(estado)
        return seguir_roteiro(estado, gatilho.get("v"), str((campos or [""])[0] or ""))
    if gatilho.get("acao") == "relato":
        if not isinstance(estado, dict):
            raise PreventUpdate
        return escolher_na_escuta(estado, gatilho.get("v"))
    if gatilho.get("acao") in ("feedback", "feedback_frase"):
        if not isinstance(estado, dict):
            raise PreventUpdate
        if gatilho.get("acao") == "feedback":
            return responder_feedback(estado, gatilho.get("v"))
        return responder_feedback(estado, frase=str((campos or [""])[0] or ""))
    texto = opcao_clicada(estado, gatilho.get("v")) if gatilho.get("acao") == "botao" else str((campos or [""])[0] or "")
    if not texto.strip():
        raise PreventUpdate
    return avancar(estado if isinstance(estado, dict) else None, texto, ve)


@callback(Output(ID_DA_CONVERSA_DESENHADA, "children"), Input(ID_DA_CONVERSA_DE_TESTE, "data"))
def mostrar_a_conversa_com_a_maria(estado: Any) -> list[Any]:
    _so_para_a_administracao()
    return conversa_com_a_maria(estado if isinstance(estado, dict) else None)


@callback(Output(ID_DO_CHAT, "children"), Input(ID_DO_SIMULADO, "data"))
def mostrar_o_chat(mensagens: Any) -> list[Any]:
    _so_para_a_administracao()
    return chat_de_teste(list(mensagens or []))
