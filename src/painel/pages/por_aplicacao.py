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
from dash import ALL, Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import periodo
from painel.aplicacoes import EM_BREVE
from painel.componentes import conversas, filtro_de_dia, intervalo, regua
from painel.componentes.blocos import aria, grafico_a_ler, icone, lista_de_fontes, nota_de_fonte, quadro, quadro_do_canvas, texto_de_falha
from painel.componentes.cabecalho import cabecalho_da_tela
from painel.componentes.conversas import anterior, faixa_de_horas, variacao
from painel.componentes.formato import DIAS_DA_SEMANA, MESES, data_curta, numero
from painel.dados import obter_fonte
from painel.dados.fontes import DIAS_DO_REGISTRO
from painel.dados.modelo import (
    FUSO,
    NOME_DO_FLUXO,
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
PADRAO = periodo.Escolha.TRINTA_DIAS
intervalo.registrar(ID_DO_PERIODO, TELA, PADRAO, com_ligados=False)
# A régua de horas (11/12): a mesma faixa que o clique numa barra do "Hora a hora" escolhe.
ID_DAS_HORAS = "porapp-horas"
regua.registrar(ID_DAS_HORAS)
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
}
ORDEM = ("maria", *OUTRAS)
# As que abrem: a em breve (aplicacoes.EM_BREVE, 15/12) fica na aba, apagada.
ABERTAS = tuple(k for k in ORDEM if k not in EM_BREVE)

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
# Os nomes curtos do fluxo do atendimento e do filtro, como no canvas (MariaGeral, 01/12).
NOME_CURTO = {
    CONCLUIU: "Concluiu",
    PAROU: "Parou de responder",
    "rg_nao_encontrado": "RG não encontrado",
    "falha_infra_verde": "Falha do Verde",
    "origem_processo_nao_suportada": "Origem não atendida",
    "dados_pessoa_nao_atendidos": "Fora do perfil",
    "rg_formato_invalido": "RG inválido",
    "nome_nao_confirmado": "Nome não confirmado",
    "sem_numero_processo": "Sem o número",
}
# Os nomes dos cartões dos maiores motivos, também do canvas.
NOME_DO_CARTAO = {
    "origem_processo_nao_suportada": "Origem do processo não atendida",
    "falha_infra_verde": "Falha do Verde",
    "rg_nao_encontrado": "RG não encontrado no Verde",
    "sem_numero_processo": "Sem o número do processo",
    "dados_pessoa_nao_atendidos": "Pessoa presa fora do perfil",
    "rg_formato_invalido": "RG em formato inválido",
    "nome_nao_confirmado": "Nome não confirmado",
}
# A cor da barra e a do número de cada tom, nos cartões dos maiores motivos.
COR_DO_CARTAO = {
    "ruim": ("#b3261e", "#b3261e"),
    "atencao": ("#c98a12", "#8a5a00"),
    "dourado": ("#9b8748", "#7a6a35"),
    "suave": ("#55605a", "#3d4741"),
}
PESSOA_PRESA = "3df874f2-675a-4c43-9ec7-480f7c702f50"
# O fluxo de plano de saúde aparece com o nome curto do canvas.
NOME_DO_BOTAO_DO_FLUXO = {"84433c84-4776-4b05-a5a0-af8012d8eced": "Plano de saúde"}


def nome_do_motivo(motivo: str) -> str:
    return NOME_CURTO.get(motivo) or nome_do_desfecho(motivo)


# ── O que se escolheu ────────────────────────────────────────────────────────


class Escolha(NamedTuple):
    """A aplicação aberta e os filtros desta tela (o dia fica no filtro de dia)."""

    app: str = "maria"
    fluxo: str | None = None
    sem: int | None = None
    motivo: str | None = None
    comparar: str | None = None  # "sim": os medidores mostram a diferença para o período anterior

    @staticmethod
    def de(guardado: Any) -> Escolha:
        if not isinstance(guardado, dict):
            return Escolha()
        app, fluxo, sem, motivo, comparar = (guardado.get(c) for c in Escolha._fields)
        return Escolha(
            app if app in ABERTAS else "maria",
            fluxo if isinstance(fluxo, str) and fluxo else None,
            sem if isinstance(sem, int) and 0 <= sem < 7 else None,
            motivo if isinstance(motivo, str) and motivo else None,
            "sim" if comparar == "sim" else None,
        )

    def guardar(self) -> dict[str, Any]:
        return self._asdict()

    @property
    def tem_filtro(self) -> bool:
        return any(v is not None for v in (self.fluxo, self.sem, self.motivo))


def _trocar[T](atual: T | None, novo: T) -> T | None:
    """Clicar de novo no mesmo ponto tira o filtro."""
    return None if atual == novo else novo


def proxima(atual: Escolha, gatilho: Any, valor: Any, faixa: tuple[int, int] | None = None) -> tuple[Escolha, bool]:
    """A escolha depois de um clique, e se o dia escolhido também sai. A hora fica na régua
    (`horas_depois`); `faixa` é a da régua agora, para o clique de novo na mesma célula tirar."""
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
        return Escolha(v) if v in ABERTAS else atual, False
    if o == "fluxo":
        return atual._replace(fluxo=None if v == "todos" else _trocar(atual.fluxo, v)), False
    if o == "sem" and v.isdigit():
        return atual._replace(sem=_trocar(atual.sem, int(v))), False
    if o == "celula":
        sem, hora = (int(p) for p in v.split(":"))
        if atual.sem == sem and faixa == (hora, hora + 1):
            return atual._replace(sem=None), False
        return atual._replace(sem=sem), False
    if o == "motivo":
        return atual._replace(motivo=_trocar(atual.motivo, v)), False
    if o == "comparar":
        return atual._replace(comparar=_trocar(atual.comparar, "sim")), False
    if o == "tirar":
        if v == "tudo":
            return Escolha(atual.app), True
        if v == "dia":
            return atual, True
        sem_ele = {
            "fluxo": atual._replace(fluxo=None),
            "sem": atual._replace(sem=None),
            "motivo": atual._replace(motivo=None),
        }
        return sem_ele.get(v, atual), False
    return atual, False


def horas_depois(atual: tuple[int, int] | None, escolha: Escolha, gatilho: Any) -> tuple[bool, tuple[int, int] | None]:
    """(muda, nova faixa) da régua depois de um clique: uma barra do "Hora a hora" escolhe aquela
    hora, e clicar de novo tira; a célula do mapa escolhe o dia da semana e a hora juntos; o x do
    horário e Limpar tiram a faixa (11/12)."""
    if not isinstance(gatilho, dict):
        return False, atual
    o, v = gatilho.get("o"), str(gatilho.get("v", ""))
    if o == "hora" and v.isdigit():
        h = int(v)
        return True, None if atual == (h, h + 1) else (h, h + 1)
    if o == "celula":
        sem, h = (int(p) for p in v.split(":"))
        return True, None if (escolha.sem == sem and atual == (h, h + 1)) else (h, h + 1)
    if o == "tirar" and v in ("horas", "tudo"):
        return True, None
    return False, atual


def dia_escolhido(atual: date | None, clicado: str) -> dict[str, Any] | None:
    """O filtro de dia depois de um clique no calendário: o dia clicado, ou nenhum se era ele."""
    dia = filtro_de_dia.ler(clicado, datetime.now(FUSO))
    if dia is None or dia == atual:
        return None
    return filtro_de_dia.Filtro(dia).guardar()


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
    horas_do_dia: tuple[int, int] | None = None  # a faixa da régua; None é o dia todo

    def todas(self) -> list[Leitura[Any]]:
        return [self.horas, self.credencial, self.saude, self.hoje, self.aplicacoes, self.erros_da_ia, self.whatsapp]

    def do_mapa(self) -> list[Leitura[Any]]:
        return [self.saude, self.hoje, self.aplicacoes, self.erros_da_ia, self.whatsapp, self.horas]


def ler(escolha: str | None, data: str | None, mes: str | None, dia: date | None = None, horas_do_dia: tuple[int, int] | None = None) -> Leituras:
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
        horas_do_dia,
    )


# ── O recorte: o período, o dia e os filtros da tela ─────────────────────────


class Recorte(NamedTuple):
    dias: frozenset[date]
    dia: date | None
    faixa: tuple[int, int] | None
    sem: int | None

    def passa(self, momento: datetime, *, com_hora: bool = True, com_dia: bool = True) -> bool:
        d = momento.astimezone(FUSO).date()
        if d not in self.dias or (com_dia and self.dia is not None and d != self.dia):
            return False
        if self.sem is not None and d.weekday() != self.sem:
            return False
        return not (com_hora and self.faixa is not None and not self.faixa[0] <= momento.astimezone(FUSO).hour < self.faixa[1])


class Totais(NamedTuple):
    comecaram: int
    terminaram: int
    humano: int
    pararam: int

    @property
    def concluidas(self) -> int:
        return max(self.terminaram - self.humano, 0)


def _recorte(dados: Leituras, escolha: Escolha) -> Recorte:
    return Recorte(frozenset(dados.periodo.dias), dados.dia, dados.horas_do_dia, escolha.sem)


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
    texto = f"{dados.dia:%d/%m}" if dados.dia else periodo.curto(dados.periodo).split(" · ")[0]
    if escolha.sem is not None:
        texto += f", só {SEMANA_NO_PLURAL[escolha.sem]}"
    if dados.horas_do_dia is not None:
        texto += f", {conversas.escrever_faixa(dados.horas_do_dia)}"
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


def _figura(escolha: Escolha) -> Any:
    """O rosto da Maria (ou o ícone da aplicação) ao lado do nome."""
    if escolha.app == "maria":
        return html.Img(src="/assets/maria-rosto.webp", alt="", className="porapp-rosto")
    return html.Span(icone(OUTRAS[escolha.app].icone), className="tela-nome-icone")


def _selo_da_aplicacao(escolha: Escolha) -> Any:
    """Sem o selo de atenção ao lado do nome da Maria (pedido de 01/12, como na tela de cada aplicação); as outras
    seguem com "a ler quando conectar"."""
    if escolha.app == "maria":
        return None
    return html.Span([html.Span(className="porapp-selo-ponto"), "a ler quando conectar"], className="porapp-selo porapp-selo-falta")


def _trilha_da_aplicacao(escolha: Escolha) -> str:
    sigla = "MARIA" if escolha.app == "maria" else OUTRAS[escolha.app].sigla
    return f"{sigla} · GESTÃO · POR APLICAÇÃO"


def _aba_em_breve(conteudo: list[Any], classe: str) -> html.Span:
    """A aba de uma aplicação em breve (aplicacoes.EM_BREVE): apagada e sem clique."""
    return html.Span([*conteudo, html.Small("em breve")], className=f"{classe} desativado", title="Em breve", **aria(disabled="true"))


def _abas(escolha: Escolha) -> html.Section:
    abas: list[Any] = []
    for chave in ORDEM:
        nome = "Maria" if chave == "maria" else OUTRAS[chave].nome
        nome_do_icone = "conversa" if chave == "maria" else OUTRAS[chave].icone
        dica = "dados reais" if chave == "maria" else "a ler quando conectar"
        if chave in EM_BREVE:
            abas.append(_aba_em_breve([icone(nome_do_icone), nome], "porapp-aba"))
            continue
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
    return html.Section(
        [
            html.Div(abas, className="porapp-abas", role="group", **aria(label="Escolher aplicação")),
            html.Div(
                [html.Span("TIPOS", className="porapp-rotulo"), *(html.Span(t, className="porapp-tipo") for t in tipos)],
                className="porapp-tipos",
            ),
        ],
        className="porapp-aplicacao",
        **aria(label="Aplicação"),
    )


def _dias_do_recorte(dados: Leituras) -> list[date]:
    """Os dias que os medidores contam e que a comparação usa: o dia escolhido, ou os dias do
    período que os logs ainda guardam."""
    if dados.dia:
        return [dados.dia]
    guardados = set(conversas.trinta(dados.agora))
    return [d for d in dados.periodo.dias if d in guardados]


def _botao_comparar(dados: Leituras, escolha: Escolha) -> html.Button:
    """ "Comparar com o período anterior", como na Resultados e na Desempenho."""
    antes = anterior(_dias_do_recorte(dados), dados.agora)
    if antes is None:
        return html.Button(
            "Comparar com o período anterior",
            type="button",
            disabled=True,
            className="result-comparar",
            title=f"Só para períodos de até {DIAS_DO_REGISTRO // 2} dias: o registro guarda {DIAS_DO_REGISTRO}, e o período anterior precisa caber nele.",
        )
    rotulo = f"{antes[0]:%d/%m}" if len(antes) == 1 else f"{antes[0]:%d/%m} a {antes[-1]:%d/%m}"
    if escolha.comparar:
        return _botao("comparar", "sim", [f"Comparando com {rotulo}", icone("fechar")], "result-comparar", True, "Tirar a comparação")
    return _botao("comparar", "sim", "Comparar com o período anterior", "result-comparar", False, f"Mostrar nos medidores a diferença para {rotulo}")


def _filtros(dados: Leituras, escolha: Escolha, valor: MariaPorHora | None) -> html.Section:
    por_fluxo: Counter[str] = Counter()
    dias = set(dados.periodo.dias)
    for h in valor.fluxos if valor else ():
        if h.hora.astimezone(FUSO).date() in dias:
            por_fluxo[h.fluxo] += h.comecaram
    botoes = [
        _botao("fluxo", "todos", ["Todos os fluxos ", html.Span(numero(sum(por_fluxo.values())), className="porapp-n")], "porapp-chip", escolha.fluxo is None)
    ]
    # Os fluxos da Maria na ordem do canvas, também os sem conversa no período; um fluxo novo entra no fim.
    fluxos = [*NOME_DO_FLUXO, *(f for f in sorted(por_fluxo, key=lambda f: -por_fluxo[f]) if f not in NOME_DO_FLUXO)]
    botoes += [
        _botao(
            "fluxo",
            fluxo,
            [NOME_DO_BOTAO_DO_FLUXO.get(fluxo, nome_do_fluxo(fluxo)), " ", html.Span(numero(por_fluxo[fluxo]), className="porapp-n")],
            "porapp-chip",
            escolha.fluxo == fluxo,
        )
        for fluxo in fluxos
    ]
    tirar: list[tuple[str, str]] = []
    if dados.periodo.escolha is not PADRAO:
        tirar.append(("periodo", f"Período {periodo.curto(dados.periodo)}"))
    if dados.horas_do_dia is not None:
        tirar.append(("horas", f"Horário {regua.rotulo(dados.horas_do_dia)}"))
    if escolha.motivo:
        tirar.append(("motivo", f"Só: {nome_do_motivo(escolha.motivo)}"))
    if dados.dia:
        tirar.append(("dia", f"Dia {dados.dia:%d/%m}"))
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
        dica = f"Os gráficos de dia, hora e mês e hora mostram só: {nome_do_motivo(escolha.motivo)}. {dica}"
    return html.Section(
        [
            html.Div([html.Span("FLUXO", className="porapp-rotulo"), *botoes], className="porapp-linha"),
            html.Div(
                [
                    html.Span("FILTROS ATIVOS", className="porapp-rotulo"),
                    html.Strong(periodo.curto(dados.periodo)) if dados.periodo.escolha is PADRAO else None,
                    *chips,
                    html.Span(dica, className="porapp-dica"),
                    html.Span([_botao_comparar(dados, escolha), intervalo.botao_copiar(ID_DO_PERIODO)], className="result-filtros-acoes"),
                ],
                className="porapp-linha",
            ),
        ],
        className="porapp-filtros",
        **aria(label="Filtros dos gráficos"),
    )


# ── Os quatro medidores ──────────────────────────────────────────────────────


def _medidor(
    titulo: str,
    valor: str,
    unidade: str,
    fracao: float,
    tom: str,
    detalhe: str,
    nota: str,
    tom_da_nota: str,
    leituras: list[Leitura[Any]],
    agora: datetime,
    compara: Any = None,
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
                    compara,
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
    verde = _verde(valor, recorte)
    total_verde = sum(verde.values())
    # Comparar com o período anterior (desligado por padrão): os mesmos filtros, nos dias logo antes.
    antes = anterior(_dias_do_recorte(dados), dados.agora) if escolha.comparar else None
    rotulo_antes = "" if not antes else f"{antes[0]:%d/%m}" if len(antes) == 1 else f"{antes[0]:%d/%m} a {antes[-1]:%d/%m}"
    recorte_antes = Recorte(frozenset(antes), None, recorte.faixa, recorte.sem) if antes else None
    t_antes = _totais(valor, escolha, recorte_antes) if recorte_antes else None
    verde_antes = _verde(valor, recorte_antes) if recorte_antes else None

    def compara(texto_tom: tuple[str, str] | None) -> html.Span | None:
        if texto_tom is None:
            return None
        texto, tom_ = texto_tom
        return html.Span(
            [html.Strong(texto, className=f"tom-{tom_}"), html.Span(f"vs {rotulo_antes}", className="desemp-compara-quando")],
            className="result-compara desemp-compara",
        )

    compara_conversas = compara(variacao(t.comecaram, t_antes.comecaram, False, None)) if t_antes and (t.comecaram or t_antes.comecaram) else None
    compara_concluidas = (
        compara(variacao(_pc(t.concluidas, t.comecaram), _pc(t_antes.concluidas, t_antes.comecaram), True, True))
        if t_antes and (t.comecaram or t_antes.comecaram)
        else None
    )
    total_antes = sum(verde_antes.values()) if verde_antes else 0
    compara_verde = (
        compara(variacao(_pc(verde["aceitas"], total_verde), _pc(verde_antes["aceitas"], total_antes), True, True))
        if verde_antes is not None and (total_verde or total_antes)
        else None
    )
    de_conversas = _medidor(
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
        compara_conversas,
    )
    aceitas = verde["aceitas"] / total_verde if total_verde else 0.0
    verde_ok = aceitas >= VERDE_NORMAL
    consultas = _medidor(
        "VERDE ACEITOU",
        f"{_pc(verde['aceitas'], total_verde)}%" if total_verde else "nenhuma",
        f"{numero(verde['aceitas'])} de {numero(total_verde)}" if total_verde else "consulta",
        aceitas,
        "bom" if verde_ok or not total_verde else "atencao",
        f"{numero(verde['recusadas'] + verde['outras'])} recusadas ou com erro",
        "dentro do normal" if verde_ok or not total_verde else "atenção",
        "bom" if verde_ok or not total_verde else "atencao",
        leitura,
        dados.agora,
        compara_verde,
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
        compara_concluidas,
    )
    return html.Section([de_conversas, consultas, concluidas, _medidor_da_credencial(dados)], className="porapp-medidores", **aria(label="Indicadores"))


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


COR_DO_TOM = {"ruim": "#b3261e", "atencao": "#c98a12", "suave": "#55605a", "dourado": "#9b8748", "bom": "#114e2f", "outro": "#a3aba5"}
RESULTADOS = (("Atendimento humano", "#9b8748"), ("Pararam no meio", "#a3aba5"), ("Concluída na Maria", "#114e2f"))
# As medidas do desenho do canvas: área de 900 por 340, as colunas em 0, 300 e 640.
LARGURA, ALTURA, TOPO, BASE, VAO = 900, 340, 24, 316, 6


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


def _fita(x1: float, a1: float, b1: float, x2: float, a2: float, b2: float) -> str:
    m = (x1 + x2) / 2
    return f"M{x1},{a1:.1f} C{m},{a1:.1f} {m},{a2:.1f} {x2},{a2:.1f} L{x2},{b2:.1f} C{m},{b2:.1f} {m},{b1:.1f} {x1},{b1:.1f} Z"


def _rotulo(x: float, y: float, nome: str, n: str, cor: str, grande: bool = False) -> html.Div:
    return html.Div(
        [nome, html.Span(n, className="fluxo-rotulo-n", style={"color": "#55605a" if grande else cor})],
        className="fluxo-rotulo" + (" fluxo-rotulo-grande" if grande else ""),
        style={"left": f"{x / LARGURA * 100:.2f}%", "top": f"{y:.1f}px", "color": cor},
    )


def _desenho_do_fluxo(motivos: Counter[str], t: Totais, escolha: Escolha) -> html.Div:
    """O fluxo do canvas (MariaGeral, 01/12): onde se decidiu, o que aconteceu e o resultado,
    ligados por fitas com a largura da quantidade. As fitas e os blocos são um desenho; os nomes
    ficam por cima, e cada motivo do meio tem um botão transparente que filtra a tela toda."""
    itens = _itens_do_fluxo(motivos, t)
    total = sum(i[2] for i in itens)
    k = (BASE - TOPO - VAO * max(len(itens) - 1, 0)) / total
    por_resultado = [sum(i[2] for i in itens if i[4] == r) for r in range(3)]
    k_r = (BASE - TOPO - VAO * (sum(1 for v in por_resultado if v) - 1)) / total
    y_do_resultado, y = [], float(TOPO)
    for v in por_resultado:
        y_do_resultado.append(y)
        if v:
            y += v * k_r + VAO
    usado = [0.0, 0.0, 0.0]
    fitas: list[str] = []
    blocos: list[str] = []
    rotulos: list[Any] = []
    alvos: list[Any] = []

    def bloco(x: float, y: float, h: float, cor: str, traco: bool = False) -> None:
        borda = ' stroke="#9b8748" stroke-width="3"' if traco else ""
        blocos.append(f'<rect x="{x}" y="{y:.1f}" width="10" height="{max(2.0, h):.1f}" rx="3" fill="{cor}"{borda}/>')

    y_etapa = y_motivo = float(TOPO)
    for etapa in dict.fromkeys(i[0] for i in itens):
        deste = [i for i in itens if i[0] == etapa]
        soma = sum(i[2] for i in deste)
        altura = soma * k + VAO * (len(deste) - 1)
        bloco(0, y_etapa, altura, "#9b8748")
        if altura >= 12:
            rotulos.append(_rotulo(18, y_etapa + altura / 2, etapa, numero(soma), "#1d2a24"))
        y_da_fita = y_etapa
        for _, motivo, n, cor, resultado in deste:
            h = n * k
            fitas.append(f'<path d="{_fita(10, y_da_fita, y_da_fita + h, 300, y_motivo, y_motivo + h)}" fill="{cor}" fill-opacity="0.28"/>')
            bloco(300, y_motivo, h, cor, escolha.motivo == motivo)
            nome = nome_do_motivo(motivo)
            escolhido = escolha.motivo == motivo
            alvos.append(
                _botao(
                    "motivo",
                    motivo,
                    None,
                    "fluxo-alvo",
                    escolhido,
                    f"{nome}: {numero(n)}" + (" · clique para tirar o filtro" if escolhido else " · clique para ver só isto nos gráficos de dia e hora"),
                    style={"top": f"{y_motivo - VAO / 2:.1f}px", "height": f"{max(2.0, h) + VAO:.1f}px"},
                    **aria(label=f"{nome}: {numero(n)} conversas"),
                )
            )
            if h >= 12:
                rotulos.append(_rotulo(318, y_motivo + h / 2, nome, numero(n), "#55605a" if cor == COR_DO_TOM["outro"] else cor))
            h_r = n * k_r
            y_r = y_do_resultado[resultado] + usado[resultado]
            usado[resultado] += h_r
            fitas.append(f'<path d="{_fita(310, y_motivo, y_motivo + h, 640, y_r, y_r + h_r)}" fill="{cor}" fill-opacity="0.28"/>')
            y_da_fita += h + VAO
            y_motivo += h + VAO
        y_etapa += altura + VAO
    # Os rótulos do resultado têm duas linhas: um embaixo do outro, nunca encostados, mesmo
    # quando os blocos são finos (pararam e concluídas costumam ser pequenos).
    centros: list[tuple[int, float]] = []
    for r, (_, cor) in enumerate(RESULTADOS):
        v = por_resultado[r]
        if not v:
            continue
        h = v * k_r
        bloco(640, y_do_resultado[r], h, cor)
        centro = y_do_resultado[r] + h / 2
        if centros:
            centro = max(centro, centros[-1][1] + 52)
        centros.append((r, centro))
    excesso = centros[-1][1] + 22 - ALTURA if centros else 0
    for r, centro in centros:
        v = por_resultado[r]
        y = max(centro - max(excesso, 0), TOPO + 18)
        rotulos.append(_rotulo(658, y, RESULTADOS[r][0], f"{numero(v)} · {_pc(v, total)}%", "#114e2f", grande=True))
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {LARGURA} {ALTURA}" preserveAspectRatio="none">' + "".join(fitas) + "".join(blocos) + "</svg>"
    resumo = ", ".join(f"{nome.lower()} {numero(por_resultado[r])}" for r, (nome, _) in enumerate(RESULTADOS))
    return html.Div(
        [
            html.Span("ONDE SE DECIDIU", className="fluxo-coluna", style={"left": "0"}),
            html.Span("O QUE ACONTECEU", className="fluxo-coluna", style={"left": "33.3%"}),
            html.Span("RESULTADO", className="fluxo-coluna", style={"left": "71.1%"}),
            html.Img(
                src="data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode(), alt=f"Fluxo do atendimento: {resumo}", className="fluxo-fitas"
            ),
            *alvos,
            *rotulos,
        ],
        className="fluxo-desenho",
        role="group",
        **aria(label="Fluxo do atendimento: clique num motivo do meio para filtrar"),
    )


def _fluxo_do_atendimento(dados: Leituras, escolha: Escolha, valor: MariaPorHora, recorte: Recorte) -> html.Section:
    t = _totais(valor, escolha, recorte)
    motivos = _motivos(valor, escolha, recorte)
    total = sum(motivos.values()) + t.pararam + t.concluidas
    so_pessoa_presa = escolha.fluxo is not None and escolha.fluxo != PESSOA_PRESA
    if not total:
        corpo: Any = html.Div(
            "Nenhuma conversa deste fluxo no período." if escolha.fluxo else "Nenhuma conversa terminou neste recorte.", className="porapp-vazio"
        )
    else:
        nota = "Motivos contados na hora em que a conversa terminou; concluídas e paradas, na hora em que começou."
        if so_pessoa_presa and not motivos:
            nota = "Os motivos só existem para Pessoa presa; aqui aparecem só concluídas e paradas. " + nota
        corpo = [
            html.Div(_desenho_do_fluxo(motivos, t, escolha), className="porapp-rolavel"),
            html.P("Arraste de lado para ver o fluxo até o resultado.", className="so-em-tela-estreita porapp-nota"),
            html.P(nota, className="porapp-nota"),
        ]
    return quadro_do_canvas(
        "Fluxo do atendimento",
        "onde cada conversa terminou · clique no meio para filtrar",
        html.Span(f"{numero(total)} terminadas no recorte" if total else "0 conversas", className="porapp-total"),
        corpo,
        [dados.horas],
        dados.agora,
        "porapp-fluxo",
    )


# ── O mapa da Maria ──────────────────────────────────────────────────────────


class No(NamedTuple):
    nome: str
    estado: str  # "ok", "atencao", "erro" ou "sem"
    detalhe: str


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
        nos.append(No("Tykhe", "ok", "funciona") if hoje_n else No("Tykhe", "sem", "sem uso hoje"))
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
        nos.append(No("Modelo de IA", "atencao" if falhas else "ok", f"{numero(falhas)} {'falha' if falhas == 1 else 'falhas'}"))
    recursos = dados.aplicacoes.valor if dados.aplicacoes.estado is Estado.OK else None
    banco = next((r for r in recursos or [] if r.aplicacao == "maria" and r.tipo == "banco"), None)
    nos.append(No("Banco", "sem", "sem leitura") if banco is None else No("Banco", "ok" if banco.no_ar else "erro", "no ar" if banco.no_ar else "sem métrica"))
    email = next((r for r in recursos or [] if r.aplicacao == "email"), None)
    nos.append(
        No("Email NUDECON", "sem", "sem leitura")
        if email is None
        else No("Email NUDECON", "atencao" if email.erros else "ok", f"{numero(email.erros)} {'erro' if email.erros == 1 else 'erros'}")
    )
    return nos


# Onde cada parte fica no mapa, como no canvas (MariaGeral, 01/12): numa área de 470 por 380,
# a entrada à esquerda (WhatsApp e Tykhe), a Maria no meio, o que ela consulta à direita e embaixo.
POSICAO = {
    "WhatsApp": (57, 168),
    "Tykhe": (152, 168),
    "Maria": (262, 168),
    "Verde": (408, 58),
    "Modelo de IA": (418, 178),
    "Banco": (404, 292),
    "Email NUDECON": (262, 292),
}

# Os desenhos dentro de cada círculo, os mesmos ícones do canvas (traço de 24 por 24).
ICONE_DO_NO = {
    "WhatsApp": "M7.9 20A9 9 0 1 0 4 16.1L2 22Z",
    "Tykhe": "M5 3h4a2 2 0 0 1 2 2v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2zM7 11v4a2 2 0 0 0 2 2h4M15 13h4a2 2 0 0 1 2 2v4a2 2 0 0 1-2 2h-4a2 2 0 0 1-2-2v-4a2 2 0 0 1 2-2z",
    "Verde": "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z",
    "Modelo de IA": "M12 3l1.9 5.8L20 11l-6.1 2.2L12 19l-1.9-5.8L4 11l6.1-2.2Z",
    "Banco": "M12 3c4.4 0 8 1.3 8 3s-3.6 3-8 3-8-1.3-8-3 3.6-3 8-3zM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3",
    "Email NUDECON": "M4 4h16a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM22 7l-10 6L2 7",
}
# Por estado: a cor do traço, o fundo do círculo, a cor do ícone e do texto embaixo.
VISUAL_DO_ESTADO = {
    "ok": ("#114e2f", "#ffffff", "#114e2f", "#114e2f"),
    "atencao": ("#c98a12", "#fdf4e3", "#8a5a00", "#8a5a00"),
    "erro": ("#b3261e", "#fdeceb", "#8c1d18", "#b3261e"),
    "sem": ("#a3aba5", "#ffffff", "#55605a", "#55605a"),
}
LETRA = "Inter, system-ui, sans-serif"
TITULO = "Sora, Inter, system-ui, sans-serif"
MONO = "JetBrains Mono, ui-monospace, monospace"


def svg_do_mapa(nos: list[No]) -> str:
    """O mapa como desenho vetorial, com as medidas do canvas: cabe inteiro em qualquer largura.
    A ligação a uma parte em atenção ou fora é tracejada e anda, como no desenho."""
    por_nome = {n.nome: n for n in nos}
    # Uma margem dos dois lados: a letra do desenho em imagem é a do sistema, um pouco mais larga.
    partes = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-14 0 498 380" font-family="{LETRA}">']
    # A ligação do WhatsApp à Tykhe tem a cor do WhatsApp; as da Maria, a da parte ligada.
    for a, b, de in (
        ("WhatsApp", "Tykhe", "WhatsApp"),
        ("Tykhe", "Maria", "Tykhe"),
        ("Maria", "Verde", "Verde"),
        ("Maria", "Modelo de IA", "Modelo de IA"),
        ("Maria", "Banco", "Banco"),
        ("Maria", "Email NUDECON", "Email NUDECON"),
    ):
        (x0, y0), (x1, y1), estado = POSICAO[a], POSICAO[b], por_nome[de].estado
        cor = VISUAL_DO_ESTADO[estado][0]
        if estado in ("atencao", "erro"):
            partes.append(
                f'<line x1="{x0}" y1="{y0}" x2="{x1}" y2="{y1}" stroke="{cor}" stroke-width="3" stroke-dasharray="7 6">'
                '<animate attributeName="stroke-dashoffset" from="26" to="0" dur="1.2s" repeatCount="indefinite"/></line>'
            )
        else:
            partes.append(f'<line x1="{x0}" y1="{y0}" x2="{x1}" y2="{y1}" stroke="{cor}" stroke-width="2.5"/>')
    for n in nos:
        x, y = POSICAO[n.nome]
        nome, detalhe = escape(n.nome), escape(n.detalhe)
        if n.nome == "Maria":
            cor_do_detalhe = {"ok": "#9be3b4", "erro": "#f4b4ae"}.get(n.estado, "#ccc692")
            partes.append(f'<circle cx="{x}" cy="{y}" r="56" fill="none" stroke="#9b8748" stroke-opacity="0.25" stroke-width="1.5"/>')
            partes.append(f'<circle cx="{x}" cy="{y}" r="46" fill="#114e2f" stroke="#9b8748" stroke-width="4"/>')
            partes.append(f'<text x="{x}" y="{y - 2}" text-anchor="middle" font-family="{TITULO}" font-size="19" font-weight="700" fill="#ffffff">Maria</text>')
            partes.append(
                f'<text x="{x}" y="{y + 18}" text-anchor="middle" font-family="{MONO}" font-size="14" font-weight="700" fill="{cor_do_detalhe}">{detalhe}</text>'
            )
            continue
        traco, fundo, cor_do_icone, cor_do_texto = VISUAL_DO_ESTADO[n.estado]
        destaque = n.estado in ("atencao", "erro")
        raio = 30 if destaque else 28 if n.nome == "Tykhe" else 26
        partes.append(f'<circle cx="{x}" cy="{y}" r="{raio}" fill="{fundo}" stroke="{traco}" stroke-width="{3.5 if destaque else 3}"/>')
        partes.append(
            f'<path d="{ICONE_DO_NO[n.nome]}" transform="translate({x - 12} {y - 12})" fill="none" stroke="{cor_do_icone}" '
            'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
        )
        abaixo = 48 if n.nome == "Tykhe" else 46
        partes.append(f'<text x="{x}" y="{y + abaixo}" text-anchor="middle" font-size="15" font-weight="700" fill="#1d2a24">{nome}</text>')
        peso = ' font-weight="700"' if destaque else ""
        partes.append(
            f'<text x="{x}" y="{y + abaixo + 17}" text-anchor="middle" font-family="{MONO}" font-size="14"{peso} fill="{cor_do_texto}">{detalhe}</text>'
        )
    partes.append("</svg>")
    return "".join(partes)


def _mapa(dados: Leituras, tema: str | None) -> html.Section:
    nos = _nos(dados)
    descricao = "Mapa das partes da Maria: " + "; ".join(f"{n.nome}, {n.detalhe}" for n in nos)
    # A legenda do canvas; "fora" só aparece quando alguma parte está fora.
    estados = [("ok", "funciona"), ("atencao", "atenção"), *([("erro", "fora")] if any(n.estado == "erro" for n in nos) else []), ("sem", "sem uso hoje")]
    legenda = html.Div([html.Span([html.Span(className=f"porapp-bolinha porapp-{e}"), t]) for e, t in estados], className="porapp-legenda")
    imagem = "data:image/svg+xml;base64," + base64.b64encode(svg_do_mapa(nos).encode()).decode()
    corpo = [html.Div(html.Img(src=imagem, alt=descricao, className="porapp-mapa"), className="porapp-rolavel"), legenda]
    return quadro_do_canvas(
        "Mapa da Maria",
        "como cada parte da Maria está agora",
        html.Span("agora", className="porapp-mono"),
        corpo,
        dados.do_mapa(),
        dados.agora,
        "porapp-mapa-quadro",
    )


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


# Os cinco tons do calendário e do mapa de hora, do canvas (MariaGeral).
TONS = ("#d7e5dc", "#a4c6b1", "#5e9978", "#1f6a43", "#114e2f")


def _grade_do_calendario(dados: Leituras, por_dia: Counter[date], recusando: set[date]) -> html.Div:
    """O calendário do canvas (01/12): uma coluna por semana (de segunda a domingo), um botão por
    dia, que ocupa a coluna inteira. Clicar escolhe o dia para a tela toda; clicar de novo tira.
    Os dias fora do período ficam tracejados e não clicam; antes dos logs e depois de hoje, vazio."""
    hoje = dados.agora.date()
    primeiro = hoje - timedelta(days=DIAS_DO_REGISTRO - 1)
    segunda = primeiro - timedelta(days=primeiro.weekday())
    semanas = (hoje - segunda).days // 7 + 1
    no_periodo = set(dados.periodo.dias)
    maior = max((por_dia[d] for d in no_periodo), default=0) or 1
    celulas: list[Any] = [html.Span()]
    celulas += [html.Span(f"{segunda + timedelta(days=7 * s):%d/%m}", className="porapp-cal-semana") for s in range(semanas)]
    for w in range(7):
        celulas.append(html.Span(SEMANA[w], className="porapp-cal-dia"))
        for s in range(semanas):
            d = segunda + timedelta(days=7 * s + w)
            if d < primeiro or d > hoje:
                celulas.append(html.Span())
                continue
            n = por_dia[d]
            dica = f"{d:%d/%m}, {DIAS_DA_SEMANA[d.weekday()]}: {numero(n)} conversas"
            classes = "porapp-cal" + (" porapp-cal-401" if d in recusando else "")
            if d not in no_periodo:
                celulas.append(html.Span(numero(n), className=classes + " porapp-cal-fora", title=dica + " (fora do período)"))
                continue
            nivel = _escala(n / maior)
            celulas.append(
                _botao(
                    "dia",
                    d.isoformat(),
                    numero(n),
                    classes + (" porapp-cal-claro" if nivel < 2 else ""),
                    d == dados.dia,
                    dica + (" · clique para tirar" if d == dados.dia else " · clique para ver a tela só deste dia"),
                    style={"background": TONS[nivel]},
                )
            )
    return html.Div(
        celulas,
        className="porapp-cal-grade",
        style={"gridTemplateColumns": f"28px repeat({semanas}, minmax(0, 1fr))"},
        role="group",
        **aria(label="Conversas por dia; cada dia filtra a tela"),
    )


def _calendario(dados: Leituras, escolha: Escolha, valor: MariaPorHora, base: dict[datetime, int]) -> html.Section:
    recorte = Recorte(frozenset(dados.periodo.dias), None, dados.horas_do_dia, escolha.sem)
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
        _grade_do_calendario(dados, por_dia, _dias_do_verde_recusando(valor)),
        html.Div(
            [
                html.Span("menos"),
                *(html.Span(className="porapp-escala", style={"background": t}) for t in TONS),
                html.Span("mais"),
                html.Span([html.Span(className="porapp-escala porapp-escala-fora"), "fora do período"], className="porapp-legenda-item"),
                html.Span(
                    [html.Span(className="porapp-escala porapp-escala-verde"), "dias do 401 do Verde"], className="porapp-legenda-item porapp-legenda-fim"
                ),
            ],
            className="porapp-legenda",
        ),
    ]
    return quadro_do_canvas("Conversas por dia", None, html.Span(f"{numero(total)} no período", className="porapp-mono"), corpo, [dados.horas], dados.agora)


# ── Hora a hora ──────────────────────────────────────────────────────────────


def _hora_a_hora(dados: Leituras, escolha: Escolha, base: dict[datetime, int]) -> html.Section:
    faixa = dados.horas_do_dia
    recorte = Recorte(frozenset(dados.periodo.dias), dados.dia, faixa, escolha.sem)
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
    alturas: list[float] = barras + media if comparar else barras
    maior = max(alturas, default=0.0) or 1.0
    colunas = []
    for i, v in enumerate(barras):
        texto = f"{v:.1f}".replace(".", ",") if comparar else numero(int(v))
        filhos: list[Any] = [html.Span(className="porapp-barra", style={"height": f"{100 * v / maior:.1f}%"})]
        if comparar:
            filhos.append(html.Span(className="porapp-media", style={"bottom": f"{100 * media[i] / maior:.1f}%"}))
        na_faixa = faixa is not None and faixa[0] <= i < faixa[1]
        colunas.append(_botao("hora", i, filhos, "porapp-coluna", na_faixa, f"{i:02d}h: {texto} conversas"))
    pico = max(range(24), key=lambda i: por_hora[i])
    if faixa is None:
        nota = "Clique numa barra para ver a tela só daquela hora, ou escolha várias horas no botão do horário, no alto."
    elif faixa[1] - faixa[0] == 1:
        nota = f"Horário {regua.rotulo(faixa)} escolhido: a tela toda mostra só ele. Clique de novo na barra, ou no x, para tirar."
    else:
        nota = f"Horário {regua.rotulo(faixa)} escolhido: a tela toda mostra só ele. Clique numa barra para ficar só com aquela hora, ou no x para tirar."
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
        html.P(nota, className="porapp-nota"),
    ]
    sub = _quando(dados._replace(horas_do_dia=None), escolha)
    return quadro_do_canvas("Hora a hora", sub, html.Div(legenda, className="porapp-legenda"), corpo, [dados.horas], dados.agora)


# ── Dia da semana e hora ─────────────────────────────────────────────────────


def _semana_e_hora(dados: Leituras, escolha: Escolha, base: dict[datetime, int]) -> html.Section:
    """Como no canvas: o mês do filtro (ou o mês de hoje), dia da semana por hora, só nos dias
    do período (e no dia escolhido) que caem nele."""
    hoje = dados.agora.date()
    horas = dados.horas_do_dia
    mes = dados.periodo.primeiro_dia if dados.periodo.escolha is periodo.Escolha.MES else hoje
    nome_do_mes = f"{MESES[mes.month - 1]} de {mes.year}"
    primeiro_do_registro = hoje - timedelta(days=DIAS_DO_REGISTRO - 1)
    do_mes = [primeiro_do_registro + timedelta(days=n) for n in range(DIAS_DO_REGISTRO)]
    do_mes = [d for d in do_mes if (d.year, d.month) == (mes.year, mes.month)]
    no_periodo = set(dados.periodo.dias)
    dias = [d for d in do_mes if d in no_periodo and (dados.dia is None or d == dados.dia)]
    dias_set = set(dias)
    grade = [[0] * 24 for _ in range(7)]
    for h, n in base.items():
        if h.date() in dias_set:
            grade[h.weekday()][h.hour] += n
    maior = max((v for linha in grade for v in linha), default=0) or 1
    titulo = f"Mês e hora · {nome_do_mes}"
    if dados.dia is not None and dias:
        titulo += f" · dia {dados.dia:%d/%m} ({SEMANA[dados.dia.weekday()]})"
    elif dias and dias != do_mes:
        titulo += f" · {dias[0]:%d/%m} a {dias[-1]:%d/%m}"
    total = sum(map(sum, grade))
    cabeca = [
        html.Span(),
        *(html.Span(f"{i:02d}" if i % 2 == 0 else "", className="porapp-grade-hora") for i in range(24)),
        html.Span("TOTAL", className="porapp-grade-total"),
    ]
    linhas: list[Any] = []
    for w in range(7):
        linhas.append(_botao("sem", w, SEMANA[w], "porapp-grade-dia", escolha.sem == w and horas is None, f"Só {SEMANA_NO_PLURAL[w]}"))
        for i in range(24):
            v = grade[w][i]
            na_faixa = horas is not None and horas[0] <= i < horas[1]
            escolhida = escolha.sem == w and horas == (i, i + 1)
            marcada = not escolhida and ((escolha.sem == w and (horas is None or na_faixa)) or (na_faixa and escolha.sem is None))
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
    if not dias:
        vazio = (
            f"O dia ou período escolhido não cai em {nome_do_mes}."
            if do_mes
            else f"Sem registros de {nome_do_mes}: os logs guardam só {DIAS_DO_REGISTRO} dias."
        )
        corpo: Any = html.Div(vazio, className="porapp-vazio")
    else:
        corpo = [
            html.Div(html.Div([*cabeca, *linhas], className="porapp-grade"), className="porapp-rolavel"),
            html.P("Arraste de lado para ver todas as horas.", className="so-em-tela-estreita porapp-nota"),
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
    faixa = "" if not dias else f"{dias[0]:%d/%m}" if len(dias) == 1 else f"{dias[0]:%d/%m} a {dias[-1]:%d/%m}"
    direita = html.Span(f"{numero(total)} conversas · {faixa}" if dias else "", className="porapp-mono")
    return quadro_do_canvas(titulo, "conversas por dia da semana e hora · clique para filtrar", direita, corpo, [dados.horas], dados.agora)


# ── Os maiores motivos ───────────────────────────────────────────────────────


def _maiores_motivos(dados: Leituras, escolha: Escolha, valor: MariaPorHora, recorte: Recorte) -> html.Section:
    motivos = _motivos(valor, escolha, recorte)
    total = sum(motivos.values())
    cartoes: list[Any] = []
    for motivo, n in motivos.most_common(3):
        cheios = round(30 * n / total) if total else 0
        barra, cor = COR_DO_CARTAO[TOM_DO_MOTIVO.get(motivo, "dourado")]
        cartoes.append(
            _botao(
                "motivo",
                motivo,
                [
                    html.Span(
                        [
                            html.Span(NOME_DO_CARTAO.get(motivo, nome_do_motivo(motivo)), className="porapp-motivo-nome"),
                            html.Span(numero(n), className="porapp-motivo-n", style={"color": cor}),
                        ],
                        className="porapp-motivo-topo",
                    ),
                    html.Span(
                        [html.Span(className="porapp-bloco", style={"background": barra} if b < cheios else None) for b in range(30)],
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
        # Como no canvas: um cartão vazio diz por que não há motivo.
        nome = "Motivos só existem para Pessoa presa" if escolha.fluxo and escolha.fluxo != PESSOA_PRESA else "Nenhuma ida ao atendimento humano no recorte"
        cartoes = [
            html.Div(
                [
                    html.Span([html.Span(nome, className="porapp-motivo-nome"), html.Span("0", className="porapp-motivo-n")], className="porapp-motivo-topo"),
                    html.Span([html.Span(className="porapp-bloco") for _ in range(30)], className="porapp-blocos", **aria(hidden="true")),
                    html.Span(_quando(dados, escolha), className="porapp-motivo-pc"),
                ],
                className="porapp-motivo porapp-motivo-vazio",
            )
        ]
    # A fonte fica no pé da tela, como nos outros quadros desta tela (escondida pelo desenho).
    return html.Section(
        [*cartoes, nota_de_fonte([dados.horas], dados.agora)], className="porapp-motivos", **aria(label="Maiores motivos do atendimento humano")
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
            grafico_a_ler(),
        ],
        className="porapp-tendencia",
    )
    return [situacao, numeros, tendencia]


# ── A tela ───────────────────────────────────────────────────────────────────


def corpo(dados: Leituras, escolha: Escolha, tema: str | None = None) -> list[Any]:
    if escolha.app != "maria":
        return [_abas(escolha), *_outra(dados, escolha.app)]
    topo = [_abas(escolha)]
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
        html.Div([_calendario(dados, escolha, valor, base), _hora_a_hora(dados, escolha, base)], className="porapp-par"),
        _semana_e_hora(dados, escolha, base),
        _maiores_motivos(dados, escolha, valor, recorte),
    ]


def _calendario_vazio(dados: Leituras, tema: str | None) -> html.Section:
    """Sem a leitura hora a hora, o calendário fica, vazio, para o filtro de dia seguir clicável."""
    vazio = MariaPorHora((), (), ())
    return _calendario(dados, Escolha(), vazio, {})


def _volume(dados: Leituras, escolha: Escolha) -> list[int]:
    """O que a régua mostra em cada hora: o mesmo que as barras do "Hora a hora", sem a faixa."""
    valor = dados.horas.valor if dados.horas.estado is Estado.OK else None
    if valor is None:
        return [0] * 24
    recorte = Recorte(frozenset(dados.periodo.dias), dados.dia, None, escolha.sem)
    volume = [0] * 24
    for h, n in _base(valor, escolha).items():
        if recorte.passa(h, com_hora=False):
            volume[h.astimezone(FUSO).hour] += n
    return volume


def layout(
    dia: str | None = None,
    app: str | None = None,
    periodo: str | None = None,
    de: str | None = None,
    ate: str | None = None,
    mes: str | None = None,
    horas: str | None = None,
    **_: str,
) -> html.Div:
    """O endereço guarda o filtro, como nas outras telas da Gestão: ?periodo=, ?de=&ate=, ?mes=,
    ?dia=, ?horas=14-16 e ?app=."""
    agora = datetime.now(FUSO)
    escolhido = filtro_de_dia.dia_de(filtro_de_dia.ler(dia, agora))
    escolha = Escolha(app if app in ABERTAS else "maria")
    inicial = intervalo.da_url(agora, PADRAO, periodo, de, ate, mes)
    faixa = faixa_de_horas(horas)
    dados = ler(*intervalo.argumentos(inicial, PADRAO), escolhido, faixa)
    filtro = html.Div(
        [
            intervalo.filtro_de_intervalo(ID_DO_PERIODO, dados.agora, inicial),
            regua.filtro_de_horas(ID_DAS_HORAS, regua.valor(faixa), _volume(dados, escolha)),
        ],
        className="filtros-lado",
    )
    return html.Div(
        [
            # O cabeçalho padrão (#112): Voltar, trilha, rosto ou ícone, título, descrição e o período. A trilha, a figura
            # e o selo mudam com a aplicação escolhida (o callback `atualizar`).
            cabecalho_da_tela(
                "Visão geral",
                "O dia a dia de cada aplicação: quanto foi usada, como terminou cada atendimento, em que dias e horas, e o que pede atenção. "
                "Clique nos gráficos para filtrar a tela.",
                trilha=html.P(_trilha_da_aplicacao(escolha), id="porapp-trilha", className="tela-sobretitulo"),
                tela="Por aplicação",
                icone_do_titulo=html.Span(_figura(escolha), id="porapp-figura", className="tela-figura"),
                selo=html.Span(_selo_da_aplicacao(escolha), id="porapp-selo-slot", className="tela-figura"),
                filtros=[("PERÍODO E HORÁRIO", filtro)],
            ),
            filtro_de_dia.armazem(TELA, escolhido),
            filtro_de_dia.faixa(TELA, escolhido),
            dcc.Store(id="porapp-escolha", data=escolha.guardar()),
            html.Div(corpo(dados, escolha), id="porapp-corpo", className="tela-corpo"),
            html.Div(lista_de_fontes(dados.todas(), dados.agora), id="porapp-fontes"),
        ],
        className="tela tela-larga tela-porapp",
    )


def _texto(dados: Leituras) -> str:
    horas = f" · {conversas.escrever_faixa(dados.horas_do_dia)}" if dados.horas_do_dia is not None else ""
    return f"{periodo.descrever(dados.periodo)}{horas} · {intervalo.FUSO_ESCRITO.lower()}"


@callback(
    Output(f"{ID_DO_PERIODO}-texto", "children"),
    Output("porapp-corpo", "children"),
    Output("porapp-fontes", "children"),
    Output("porapp-trilha", "children"),
    Output("porapp-figura", "children"),
    Output("porapp-selo-slot", "children"),
    Output(f"{ID_DAS_HORAS}-miolo", "children"),
    Output(f"{ID_DAS_HORAS}-rotulo", "children"),
    Input("relogio", "n_intervals"),
    Input(ID_DO_PERIODO, "data"),
    Input(ID_DAS_HORAS, "data"),
    Input("tema", "data"),
    filtro_de_dia.entrada(TELA),
    Input("porapp-escolha", "data"),
)
def atualizar(_: int | None, escolhido: Any, horas: Any, tema: str | None, guardado: Any, da_tela: Any) -> tuple[Any, ...]:
    faixa = faixa_de_horas(horas)
    dados = ler(*intervalo.argumentos(escolhido, PADRAO), filtro_de_dia.dia_de(filtro_de_dia.filtro(guardado).quando), faixa)
    esta = Escolha.de(da_tela)
    return (
        _texto(dados),
        corpo(dados, esta, tema),
        lista_de_fontes(dados.todas(), dados.agora),
        _trilha_da_aplicacao(esta),
        _figura(esta),
        _selo_da_aplicacao(esta),
        regua.miolo(ID_DAS_HORAS, faixa, _volume(dados, esta)),
        regua.rotulo(faixa),
    )


@callback(
    Output("porapp-escolha", "data"),
    Output({"tipo": filtro_de_dia.ARMAZEM, "tela": TELA}, "data", allow_duplicate=True),
    Output(ID_DO_PERIODO, "data", allow_duplicate=True),
    Output(ID_DAS_HORAS, "data", allow_duplicate=True),
    Input({"tipo": CLIQUE, "o": ALL, "v": ALL}, "n_clicks"),
    Input({"tipo": SANKEY, "n": ALL}, "clickData"),
    State("porapp-escolha", "data"),
    State({"tipo": filtro_de_dia.ARMAZEM, "tela": TELA}, "data"),
    State(ID_DAS_HORAS, "data"),
    prevent_initial_call=True,
)
def escolher(_cliques: list[Any], _sankey: list[Any], guardado: Any, filtro_guardado: Any, horas: Any) -> tuple[Any, Any, Any, Any]:
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    # Um botão ou gráfico que acabou de nascer na tela redesenhada também dispara, sem clique.
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    if gatilho.get("o") == "dia":
        # O dia do calendário é o filtro de dia de todas as telas; clicar no mesmo dia tira.
        return dash.no_update, dia_escolhido(filtro_de_dia.filtro(filtro_guardado).dia, str(gatilho.get("v", ""))), dash.no_update, dash.no_update
    atual = Escolha.de(guardado)
    faixa = faixa_de_horas(horas)
    nova, tirar_o_dia = proxima(atual, gatilho, valor, faixa)
    muda, nova_faixa = horas_depois(faixa, atual, gatilho)
    tirar = gatilho.get("v") if gatilho.get("o") == "tirar" else None
    return (
        nova.guardar(),
        (None if tirar_o_dia else dash.no_update),
        (intervalo.valor(PADRAO) if tirar in ("periodo", "tudo") else dash.no_update),
        (regua.valor(nova_faixa) if muda else dash.no_update),
    )
