"""Tela Credenciais e prazos (Técnica), como no canvas (Credenciais.dc.html, 03/12): tudo o que
vence, de todas as aplicações, sem nunca mostrar o valor; só o nome, o prazo e quem renova.

Da Maria, o Visor lê a credencial do Verde de cada ambiente pela conferência diária
(verificar-token-verde.yml), as renovações, as recusas (401 e 403) e as consultas da produção ao
Verde por dia, nos logs. Desde a #509 a rotina renova só São Paulo (produção e release): a
produção da Virgínia, quando está no ar, aparece sem prazo, porque o Visor não lê o segredo
dela. As outras aplicações ficam como no desenho, marcadas em cinza onde não há leitura.

O que vem dos dados, e não do texto do desenho (03/12): a próxima renovação (painel/renovacao.py),
o recado sobre a Virgínia (pelos pedidos do CloudFront de cada serviço), a faixa do gráfico (os
incidentes de recusa), o calendário e o histórico. Por onde avisa: o e-mail sai da própria
rotina (#571) e o Telegram, do tópico de avisos da equipe (#577). De 03/12 a 14/12 as
Notificações do Visor também mostravam esses níveis; desde 14/12 falam só das novidades do Visor.

Clicar num dia do gráfico, numa credencial da tabela ou num marcador do calendário filtra a
tela; clicar de novo, ou no x, tira. Passar o mouse num dia mostra os números dele, sem ida ao
servidor.
"""

from __future__ import annotations

import base64
import math
from collections.abc import Callable
from datetime import date, datetime, timedelta
from functools import partial
from typing import Any, NamedTuple

import dash
from dash import ALL, Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel.componentes.blocos import aria, lista_de_fontes, nota_de_fonte
from painel.componentes.formato import numero
from painel.dados import obter_fonte
from painel.dados.modelo import FUSO, Ambiente, Credencial, DiaDoVerde, Estado, IncidenteDeCredencial, Leitura, Renovacao, ServicoNoAr
from painel.dados.telas import ler_ja
from painel.renovacao import HORA_DO_AGENDAMENTO, prever_renovacao

dash.register_page(__name__, path="/credencial", name="Credencial do Verde", order=1, title="Credenciais e prazos · Visor Maria")

CLIQUE = "credenciais-clique"
PERGUNTA = "Tudo o que vence, de todas as aplicações: credenciais, chaves, certificados e domínios. Nunca mostra o valor, só o nome, o prazo e quem renova."
VIRGINIA = "us-east-1"
DIAS_DO_CALENDARIO = 60
DIAS_DO_HISTORICO = 60
FALTA = "cred-falta"
VERDE, VERMELHO, CINZA, OURO = "#114e2f", "#b3261e", "#c9cec5", "#c98a12"
# Os três filtros da tabela.
FILTROS = (("todas", "Todas"), ("30", "Vencem em 30 dias"), ("sem", "Sem prazo"))
NOME = {
    "vir": "Produção Virgínia",
    "sp": "Produção São Paulo",
    "rel": "Release",
    "prod": "Produção",
    "email": "Email NUDECON",
    "autoriza": "Autoriza Maria",
    "visor": "Login do Visor",
    "cert": "Certificados e domínios",
}


# ── As leituras ──────────────────────────────────────────────────────────────


class Leituras(NamedTuple):
    agora: datetime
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

    def credencial(self, ambiente: Ambiente) -> Credencial | None:
        valor: Credencial | None = self.valor(f"credencial:{ambiente.value}")
        return valor

    @property
    def dias(self) -> list[DiaDoVerde]:
        return sorted(self.valor("verde") or [], key=lambda d: d.dia)

    @property
    def renovacoes(self) -> list[Renovacao]:
        return list(self.valor("renovacoes") or [])

    @property
    def incidentes(self) -> list[IncidenteDeCredencial]:
        return list(self.valor("incidentes") or [])

    @property
    def servicos(self) -> list[ServicoNoAr]:
        return list(self.valor("servicos") or [])


def ler() -> Leituras:
    fonte = obter_fonte()
    chamadas: dict[str, Callable[[], Leitura[Any]]] = {
        "credencial:producao": partial(fonte.credencial, Ambiente.PRODUCAO),
        "credencial:release": partial(fonte.credencial, Ambiente.RELEASE),
        "renovacoes": fonte.renovacoes,
        "incidentes": fonte.incidentes_de_credencial,
        "verde": partial(fonte.verde_do_mes, Ambiente.PRODUCAO, None),
        "servicos": partial(fonte.servicos_no_ar, "24h"),
    }
    futuros = {c: ler_ja(f) for c, f in chamadas.items()}
    return Leituras(datetime.now(FUSO), {c: f.result() for c, f in futuros.items()})


def virginia_no_ar(dados: Leituras) -> ServicoNoAr | None:
    """A produção da Virgínia, se o serviço dela ainda roda (cópias diferentes de zero)."""
    return next((s for s in dados.servicos if s.ambiente is Ambiente.PRODUCAO and s.regiao == VIRGINIA and s.copias != 0), None)


# ── As credenciais ───────────────────────────────────────────────────────────


class Linha(NamedTuple):
    """Uma credencial da tabela. `grupo`: "30" (vence em 30 dias ou já venceu), "sem" (prazo
    não conhecido) ou "" (vence depois de 30 dias). `tom` pinta o "Faltam"."""

    chave: str
    app: str
    cred: str
    onde: Any
    vence: Any
    faltam: Any
    quem: Any
    troca: Any
    dia_da_troca: date | None
    grupo: str
    tom: str = ""


def _falta(texto: str = "[n]") -> html.Span:
    return html.Span(texto, className=FALTA)


def _ou_falta(texto: str) -> Any:
    """Os textos entre colchetes do desenho são o que ainda não tem leitura: em cinza."""
    return _falta(texto) if texto.startswith("[") else texto


def _codigo(texto: str) -> html.Code:
    """Um nome técnico com hífen: vai como código, fora da regra do hífen."""
    return html.Code(texto, className="sis-codigo")


def _dias(n: int) -> str:
    return "1 dia" if n == 1 else f"{n} dias"


def faltam(valida_ate: datetime, agora: datetime) -> tuple[str, str, str]:
    """O texto do "Faltam", o grupo do filtro e o tom."""
    valida_ate = valida_ate.astimezone(FUSO)
    if valida_ate <= agora:
        atraso = (agora.date() - valida_ate.date()).days
        return ("vencida hoje" if atraso == 0 else f"vencida há {_dias(atraso)}"), "30", "ruim"
    n = (valida_ate.date() - agora.date()).days
    if n > 30:
        return _dias(n), "", ""
    return ("vence hoje" if n == 0 else _dias(n)), "30", "atencao"


def _da_maria(dados: Leituras, ambiente: Ambiente, chave: str, onde: str) -> Linha:
    c = dados.credencial(ambiente)
    if c is None:
        return Linha(chave, "Maria", "Credencial do Verde", onde, _falta("[data]"), "", "rotina diária", _falta("[data]"), None, "sem")
    texto, grupo, tom = faltam(c.valida_ate, dados.agora)
    emitida = c.emitida_em.astimezone(FUSO) if c.emitida_em is not None else None
    return Linha(
        chave,
        "Maria",
        "Credencial do Verde",
        onde,
        f"{c.valida_ate.astimezone(FUSO):%d/%m, %H:%M}",
        texto,
        "rotina diária",
        f"{emitida:%d/%m, %H:%M}" if emitida else _falta("[data]"),
        emitida.date() if emitida else None,
        grupo,
        tom,
    )


# As credenciais das outras aplicações, como no desenho: o Visor ainda não lê nenhuma delas.
OUTRAS = (
    ("email", "Email NUDECON", "Chave de API", "Lambda", "[sem prazo]", "manual", "[data]"),
    ("autoriza", "Autoriza Maria", "Cliente do GOV.BR", "[onde roda]", "[data]", "[quem]", "[data]"),
    # 15/12 (pedido da Nicole): sem o nome técnico do grupo de usuários na tela, que ainda leva o nome antigo.
    ("visor", "Visor", "Login Google (Cognito)", "Cognito · Virgínia", "sem vencimento", "", "[data]"),
    ("cert", "Todas", "Certificados e domínios", "[a conectar]", "[data]", "[quem]", ""),
)


def linhas(dados: Leituras) -> list[Linha]:
    todas: list[Linha] = []
    if virginia_no_ar(dados) is not None:
        # A rotina não renova a Virgínia (a matriz dela é só de São Paulo): o prazo não é lido.
        todas.append(Linha("vir", "Maria", "Credencial do Verde", "Produção · Virgínia", _falta("[data]"), "", "manual", _falta("[data]"), None, "sem"))
    todas.append(_da_maria(dados, Ambiente.PRODUCAO, "sp", "Produção · São Paulo"))
    todas.append(_da_maria(dados, Ambiente.RELEASE, "rel", "Release · São Paulo"))
    for chave, app, cred, onde, vence, quem, troca in OUTRAS:
        lugar = _codigo(onde) if "-" in onde else _ou_falta(onde)
        todas.append(Linha(chave, app, cred, lugar, _ou_falta(vence), "", _ou_falta(quem), _ou_falta(troca), None, "sem"))
    return todas


def bate(cred: str | None, chave: str) -> bool:
    """A credencial `chave` passa pelo filtro `cred` ("prod" vale para as duas produções)."""
    return not cred or cred == chave or (cred == "prod" and chave in ("vir", "sp"))


# ── O que se escolheu ────────────────────────────────────────────────────────


class Escolha(NamedTuple):
    filtro: str = "todas"
    cred: str | None = None
    dia: str | None = None

    @property
    def data(self) -> date | None:
        try:
            return date.fromisoformat(self.dia) if self.dia else None
        except ValueError:
            return None


def de(guardado: Any) -> Escolha:
    if not isinstance(guardado, dict):
        return Escolha()
    filtro = guardado.get("filtro")
    cred = guardado.get("cred")
    dia = guardado.get("dia")
    return Escolha(
        filtro if filtro in dict(FILTROS) else "todas",
        cred if cred in NOME else None,
        dia if isinstance(dia, str) and dia else None,
    )


def proxima(guardado: Any, gatilho: Any) -> dict[str, Any]:
    atual = de(guardado)
    if not isinstance(gatilho, dict):
        return atual._asdict()
    o, v = gatilho.get("o"), str(gatilho.get("v", ""))
    if o == "aba" and v in dict(FILTROS):
        atual = atual._replace(filtro=v)
    elif o == "cred" and v in NOME:
        atual = atual._replace(cred=None if atual.cred == v else v)
    elif o == "dia":
        atual = atual._replace(dia=None if atual.dia == v else v)
    elif o == "tirar":
        atual = atual._replace(dia=None) if v == "dia" else atual._replace(cred=None) if v == "cred" else atual._replace(dia=None, cred=None)
    return atual._asdict()


# ── Peças comuns ─────────────────────────────────────────────────────────────


def _secao(dados: Leituras, chaves: list[str], filhos: list[Any], classe: str) -> html.Section:
    """Um quadro da tela, com a fonte e a hora da leitura no pé (escondido nas telas do desenho)."""
    leituras = [lida for c in chaves if (lida := dados.leitura(c)) is not None]
    return html.Section([*filhos, html.Footer(nota_de_fonte(leituras, dados.agora), className="quadro-pe")], className=f"quadro {classe}")


def _topo(titulo: str, sub: str | None = None) -> html.Div:
    return html.Div([html.H2(titulo), html.Span(sub, className="cred-sub") if sub else None], className="cred-quadro-topo")


def _aviso(leitura: Leitura[Any] | None) -> html.P:
    motivo = leitura.motivo if leitura is not None and leitura.motivo else "A fonte não respondeu."
    return html.P(["Não deu para ler agora. ", motivo], className="texto-aviso")


def _imagem(svg: str) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def _botao(o: str, v: str, k: str, filhos: Any, classe: str, **extra: Any) -> html.Button:
    return html.Button(filhos, id={"tipo": CLIQUE, "o": o, "v": v, "k": k}, n_clicks=0, type="button", className=classe, **extra)


def _faixa_de_datas(inicio: date, fim: date) -> str:
    """ "de 18 a 24/11", "de 28/10 a 03/11"."""
    if inicio == fim:
        return f"em {inicio:%d/%m}"
    if inicio.month == fim.month:
        return f"de {inicio.day:02d} a {fim:%d/%m}"
    return f"de {inicio:%d/%m} a {fim:%d/%m}"


# ── Filtro dos gráficos ──────────────────────────────────────────────────────


def _filtro(esc: Escolha) -> html.Section:
    chips: list[Any] = []
    if esc.data is not None:
        chips.append(_chip(f"Dia {esc.data:%d/%m}", "dia", "Tirar o filtro do dia"))
    if esc.cred:
        chips.append(_chip(NOME[esc.cred], "cred", "Tirar o filtro da credencial"))
    if chips:
        chips.append(_botao("tirar", "tudo", "limpar", "Limpar", "flx-limpar"))
    dica = (
        "Clique de novo no mesmo ponto, ou no x, para tirar."
        if chips
        else "Clique num dia do gráfico, numa credencial da tabela ou num marcador do calendário para filtrar a tela."
    )
    return html.Section(
        [html.Span("FILTRO DOS GRÁFICOS", className="flx-filtro-rotulo"), *chips, html.Span(dica, className="flx-filtro-dica")],
        className="flx-filtro",
        **aria(label="Filtro dos gráficos"),
    )


def _chip(nome: str, v: str, rotulo: str) -> html.Button:
    return _botao("tirar", v, "chip", [nome, html.Span("×", className="flx-chip-x", **aria(hidden="true"))], "flx-chip", **aria(label=rotulo))


# ── Os quatro números ────────────────────────────────────────────────────────


def _resumo(dados: Leituras, todas: list[Linha], esc: Escolha) -> html.Section:
    vistas = [linha for linha in todas if bate(esc.cred, linha.chave)]
    abertos = [i for i in dados.incidentes if i.fim is None and bate(esc.cred, "rel" if i.ambiente is Ambiente.RELEASE else "sp")]
    vencidas = sum(1 for linha in vistas if linha.tom == "ruim") + len(abertos)
    em_30 = sum(1 for linha in vistas if linha.grupo == "30")
    automaticas = sum(1 for linha in vistas if linha.quem == "rotina diária")

    def cartao(titulo: str, valor: Any, classe: str) -> html.Div:
        return html.Div([html.Span(titulo, className="cred-cartao-titulo"), html.Span(valor, className="cred-cartao-n")], className=f"cred-cartao {classe}")

    return html.Section(
        [
            cartao("Vencidas ou recusadas", str(vencidas), "cred-cartao-ruim"),
            cartao("Vencem em 30 dias", str(em_30), "cred-cartao-atencao"),
            cartao("Renovação automática", str(automaticas), ""),
            cartao("Sem prazo conhecido", _falta(), ""),
        ],
        className="cred-cartoes",
        **aria(label="Resumo dos prazos"),
    )


# ── O Verde aceitou a credencial? ────────────────────────────────────────────


class Partes(NamedTuple):
    aceitas: int
    recusadas: int
    erro: int

    @property
    def total(self) -> int:
        return self.aceitas + self.recusadas + self.erro


def partes(d: DiaDoVerde) -> Partes:
    """A busca que não achou a pessoa passou pela credencial: conta como aceita. O erro é o
    Verde que respondeu com erro dele ou não respondeu."""
    return Partes(d.aceitas + d.nao_achou, d.recusadas, max(d.outras - d.nao_achou, 0))


def recusas_no_grafico(dias: list[DiaDoVerde], incidentes: list[IncidenteDeCredencial], agora: datetime) -> list[tuple[date, date]]:
    """Os incidentes de recusa da produção que caem nos dias do gráfico, cortados neles."""
    if not dias:
        return []
    primeiro, ultimo = dias[0].dia, dias[-1].dia
    faixas = []
    for i in incidentes:
        if i.ambiente is not Ambiente.PRODUCAO:
            continue
        inicio, fim = i.inicio.astimezone(FUSO).date(), (i.fim or agora).astimezone(FUSO).date()
        if fim < primeiro or inicio > ultimo:
            continue
        faixas.append((max(inicio, primeiro), min(fim, ultimo)))
    return faixas


def _posicao(dias: list[DiaDoVerde], alvo: date) -> int:
    return min(range(len(dias)), key=lambda i: abs((dias[i].dia - alvo).days))


def _dica(d: DiaDoVerde, n: int, i: int, sel: bool, no_401: bool) -> html.Span:
    p = partes(d)
    x = (i + 0.5) / n * 100
    lado = "cred-dica-direita" if x > 70 else "cred-dica-esquerda" if x < 25 else ""

    def linha(nome: str, valor: int, cor: str) -> html.Span:
        parte = f" · {round(valor / p.total * 100)}%" if p.total else ""
        return html.Span(
            [
                html.Span(className="cred-dica-cor", style={"background": cor}),
                html.Span(nome, className="cred-dica-nome"),
                html.Strong(f"{numero(valor)}{parte}"),
            ],
            className="cred-dica-linha",
        )

    if no_401:
        nota, cor = "dias do 401: a credencial foi recusada", VERMELHO
    elif sel:
        nota, cor = "dia escolhido · clique para tirar", "#7a6a35"
    else:
        nota, cor = "clique para filtrar a tela por este dia", "#7a6a35"
    return html.Span(
        [
            html.Span([f"{d.dia:%d/%m}", html.Span(f"{numero(p.total)} consultas", className="cred-dica-total")], className="cred-dica-data"),
            linha("Aceitas", p.aceitas, VERDE),
            linha("Não aceitas", p.recusadas, VERMELHO),
            linha("Erro ou sem resposta", p.erro, CINZA),
            html.Span(nota, className="cred-dica-nota", style={"color": cor}),
        ],
        className=f"cred-dica {lado}".strip(),
        **aria(hidden="true"),
    )


def _grafico(dados: Leituras, esc: Escolha) -> html.Section:
    dias = dados.dias
    if dados.falhou("verde"):
        corpo: list[Any] = [_aviso(dados.leitura("verde"))]
        sub = "consultas da produção por dia · logs"
    elif not dias:
        corpo = [html.P("Ninguém consultou o Verde nos 30 dias de logs.", className="texto-vazio")]
        sub = "consultas da produção por dia · logs"
    else:
        sub = f"consultas da produção por dia · logs, {_faixa_de_datas(dias[0].dia, dias[-1].dia)}"
        corpo = _barras(dados, dias, esc)
    return _secao(dados, ["verde", "incidentes"], [_topo("O Verde aceitou a credencial?", sub), *corpo], "cred-quadro cred-quadro-largo")


def _barras(dados: Leituras, dias: list[DiaDoVerde], esc: Escolha) -> list[Any]:
    n = len(dias)
    maior = max((partes(d).total for d in dias), default=0) or 1
    escala = 186 / maior
    faixas = recusas_no_grafico(dias, dados.incidentes, dados.agora)
    no_401 = {d.dia for d in dias for a, b in faixas if a <= d.dia <= b}
    passo = 1 if n <= 12 else math.ceil(n / 10)
    pecas: list[Any] = []
    for a, b in faixas:
        i0, i1 = _posicao(dias, a), _posicao(dias, b)
        esquerda, largura = i0 / n * 100, (i1 - i0 + 1) / n * 100
        pecas.append(html.Div(className="cred-faixa", style={"left": f"{esquerda:.1f}%", "width": f"{largura:.1f}%"}))
        pecas.append(html.Span("credencial recusada", className="cred-faixa-rotulo", style={"left": f"{esquerda:.1f}%"}))
    for i, d in enumerate(dias):
        p, sel = partes(d), esc.dia == d.dia.isoformat()
        mostra = sel or (n - 1 - i) % passo == 0
        pecas.append(
            _botao(
                "dia",
                d.dia.isoformat(),
                "barra",
                [
                    html.Span(className="cred-barra-a", style={"height": f"{round(p.aceitas * escala)}px"}),
                    html.Span(className="cred-barra-r", style={"height": f"{round(p.recusadas * escala)}px"}),
                    html.Span(className="cred-barra-e", style={"height": f"{round(p.erro * escala)}px"}),
                    html.Span(
                        f"{d.dia:%d/%m}" if mostra else "",
                        className="cred-barra-data" + (" cred-barra-data-inicio" if i == 0 else " cred-barra-data-fim" if i == n - 1 else ""),
                    ),
                    _dica(d, n, i, sel, d.dia in no_401),
                ],
                "cred-barra" + (" escolhida" if sel else ""),
                **aria(
                    pressed="true" if sel else "false",
                    label=f"{d.dia:%d/%m}: {p.aceitas} aceitas, {p.recusadas} não aceitas, {p.erro} com erro",
                ),
            )
        )
    ultima = faixas[-1] if faixas else None
    nao_aceitas = f"não aceitas ({_faixa_de_datas(*ultima)}, o 401)" if ultima else "não aceitas (401 ou 403)"
    return [
        html.Div(html.Div(pecas, className="cred-barras", role="group", **aria(label="Consultas da produção ao Verde por dia")), className="cred-rolavel"),
        html.Div(
            [
                html.Span([html.Span(className="sis-cor", style={"background": VERDE}), "aceitas"], className="sis-legenda-item"),
                html.Span([html.Span(className="sis-cor", style={"background": VERMELHO}), nao_aceitas], className="sis-legenda-item"),
                html.Span([html.Span(className="sis-cor", style={"background": CINZA}), "erro ou sem resposta"], className="sis-legenda-item"),
            ],
            className="sis-legenda cred-legenda",
        ),
        html.Span("Passe o mouse num dia para ver os números; clique para filtrar a tela por ele.", className="cred-nota"),
    ]


# ── O anel do prazo ──────────────────────────────────────────────────────────


def _previsao(c: Credencial, agora: datetime) -> str:
    previsao = prever_renovacao(c.valida_ate, agora)
    if previsao.fora_do_prazo:
        return "fora do prazo de renovação: só uma credencial nova resolve"
    return "renovação automática em " + " ou ".join(f"{d:%d/%m}" for d in previsao.dias)


def _anel(dados: Leituras, esc: Escolha) -> html.Section:
    cred = esc.cred
    c: Credencial | None = None
    if cred == "rel":
        c, base = dados.credencial(Ambiente.RELEASE), "Release"
    elif cred in (None, "prod", "sp"):
        c, base = dados.credencial(Ambiente.PRODUCAO), "Produção São Paulo" if cred == "sp" else "Produção"
    else:
        base = NOME[cred]
    volta = 351.9
    if c is None:
        n, unid, parte, cor = "[n]", "sem prazo" if cred not in (None, "prod", "sp", "rel") else "dias restantes", 0.0, CINZA
        titulo = base if cred not in (None, "prod", "sp", "rel") else f"{base} · vale até [data]"
        nota = "prazo ainda não conhecido"
        rotulo = f"{base}: prazo desconhecido"
    else:
        valida = c.valida_ate.astimezone(FUSO)
        restam = (valida.date() - dados.agora.date()).days
        if valida <= dados.agora:
            n, unid, parte, cor = "0", "vencida", 1.0, VERMELHO
            titulo = f"{base} · venceu em {valida:%d/%m}"
        else:
            n, unid, parte, cor = str(restam), "dias restantes", min(restam / 30, 1.0), VERDE
            titulo = f"{base} · vale até {valida:%d/%m}"
        nota = _previsao(c, dados.agora)
        rotulo = f"{titulo}: {n} de 30 dias restantes"
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 140 140">'
        '<circle cx="70" cy="70" r="56" fill="none" stroke="#eef0ea" stroke-width="14"/>'
        f'<circle cx="70" cy="70" r="56" fill="none" stroke="{cor}" stroke-width="14" stroke-linecap="round" '
        f'stroke-dasharray="{volta * parte:.1f} {volta}" transform="rotate(-90 70 70)"/>'
        f'<text x="70" y="74" text-anchor="middle" font-family="Inter, system-ui, sans-serif" font-size="32" font-weight="800" '
        f'fill="{VERDE if c is not None else "#8a928c"}">{n}</text>'
        f'<text x="70" y="94" text-anchor="middle" font-family="Inter, system-ui, sans-serif" font-size="11" fill="#55605a">{unid}</text>'
        "</svg>"
    )
    chaves = ["credencial:release"] if cred == "rel" else ["credencial:producao"]
    return _secao(
        dados,
        chaves,
        [
            html.Img(src=_imagem(svg), alt=rotulo, className="cred-anel"),
            html.Strong(titulo, className="cred-anel-titulo"),
            html.Span(nota, className="cred-anel-nota"),
        ],
        "cred-quadro cred-quadro-anel",
    )


# ── A próxima renovação ──────────────────────────────────────────────────────


def proxima_renovacao(dados: Leituras) -> str | None:
    """ "Próxima renovação: 10/12, às 9h · Maria, release", pela regra da rotina."""
    previstas: list[tuple[tuple[date, ...], str]] = []
    for ambiente, nome in ((Ambiente.PRODUCAO, "produção"), (Ambiente.RELEASE, "release")):
        c = dados.credencial(ambiente)
        if c is None:
            continue
        previsao = prever_renovacao(c.valida_ate, dados.agora)
        if previsao.dias and not previsao.fora_do_prazo:
            previstas.append((previsao.dias, nome))
    if not previstas:
        return None
    dias, nome = min(previstas, key=lambda p: p[0][0])
    quando = " ou ".join(f"{d:%d/%m}" for d in dias)
    return f"Próxima renovação: {quando}, às {HORA_DO_AGENDAMENTO.hour}h · Maria, {nome}"


def sobre_a_virginia(dados: Leituras) -> str | None:
    """O recado do desenho sobre a Virgínia, conforme ela receba ou não o WhatsApp agora."""
    if dados.falhou("servicos"):
        return None
    virginia = virginia_no_ar(dados)
    if virginia is None:
        return "A rotina grava a credencial nova em São Paulo, onde rodam a produção e o release."
    if virginia.pedidos:
        return "A rotina grava a credencial nova só em São Paulo; a Virgínia, que atende o WhatsApp, precisa receber também."
    return "A rotina grava a credencial nova só em São Paulo. A Virgínia segue no ar, sem tráfego: se voltar a atender o WhatsApp, precisa receber a nova."


def _proxima(dados: Leituras) -> html.Section:
    titulo = proxima_renovacao(dados)
    recado = sobre_a_virginia(dados)
    return html.Section(
        [
            html.Strong(titulo or ["Próxima renovação: ", _falta("[data]")], className="cred-aviso-titulo"),
            html.Span(recado, className="cred-aviso-texto") if recado else None,
        ],
        className="cred-aviso",
    )


# ── Todas as credenciais ─────────────────────────────────────────────────────


def _tabela(dados: Leituras, todas: list[Linha], esc: Escolha) -> html.Section:
    filtros = []
    for chave, nome in FILTROS:
        n = len(todas) if chave == "todas" else sum(1 for linha in todas if linha.grupo == chave)
        sel = chave == esc.filtro
        filtros.append(_botao("aba", chave, "filtro", f"{nome} {n}", "cred-filtro" + (" ativo" if sel else ""), **aria(pressed="true" if sel else "false")))
    visiveis = [
        linha
        for linha in todas
        if (esc.filtro == "todas" or linha.grupo == esc.filtro) and bate(esc.cred, linha.chave) and (esc.data is None or linha.dia_da_troca == esc.data)
    ]
    corpo = []
    for linha in visiveis:
        sel = bate(esc.cred, linha.chave) and esc.cred is not None
        corpo.append(
            html.Tr(
                [
                    html.Td(linha.app),
                    html.Td(linha.cred),
                    html.Td(linha.onde),
                    html.Td(linha.vence),
                    html.Td(linha.faltam, className=f"cred-faltam-{linha.tom}" if linha.tom else ""),
                    html.Td(linha.quem),
                    html.Td(linha.troca),
                ],
                id={"tipo": CLIQUE, "o": "cred", "v": linha.chave, "k": "linha"},
                n_clicks=0,
                className="cred-linha" + (" escolhida" if sel else ""),
                title="Clique para tirar o filtro" if sel else "Clique para ver só esta credencial",
            )
        )
    tabela = html.Div(
        html.Table(
            [
                html.Thead(html.Tr([html.Th(t) for t in ("Aplicação", "Credencial", "Onde", "Vence em", "Faltam", "Quem renova", "Última troca")])),
                html.Tbody(corpo),
            ],
            className="cred-tabela",
        ),
        className="cred-rolavel",
    )
    vazio = None
    if not visiveis:
        vazio = html.Span(
            f"Nenhuma credencial foi trocada em {esc.data:%d/%m}." if esc.data else "Nenhuma credencial com esse filtro.",
            className="cred-nota cred-nota-maior",
        )
    return _secao(
        dados,
        ["credencial:producao", "credencial:release", "servicos"],
        [
            html.Div(
                [html.H2("Todas as credenciais"), html.Div(filtros, role="group", className="cred-filtros", **aria(label="Filtrar"))],
                className="cred-tabela-topo",
            ),
            tabela,
            vazio,
        ],
        "cred-quadro cred-quadro-tabela",
    )


# ── Quando e por onde avisa ──────────────────────────────────────────────────

# Os níveis do desenho (os mesmos de painel/alertas.py, que o conector de IA usa); a rotina (scripts/avisar_token_verde.py) avisa por email e Telegram quando renovou ou
# quando a execução falhou. `False` marcaria um nível que ainda não avisa.
NIVEIS = (
    ("INFORMATIVO", "#114e2f", "renovou, com o novo vencimento", True),
    ("ATENÇÃO", "#7a4f00", "6 dias ou menos: deveria ter renovado", True),
    ("URGENTE", "#7a4f00", "2 dias ou menos", True),
    ("CRÍTICO", "#8c1d18", "vencida, ou o serviço recusou (401 ou 403)", True),
    ("ATENÇÃO", "#7a4f00", "a rotina não rodou há mais de 30 horas", True),
)
# Por onde avisa, conferido em 03/12: o e-mail sai da rotina (segredos EMAIL_AVISO_*), o
# Telegram, do tópico maria-langgraph-pp-avisos-sp. Desde 14/12 as Notificações do Visor falam só
# das novidades do Visor (pages/notificacoes.py) e saíram desta lista.
CANAIS = (
    ("Email da equipe", "ligado", "#114e2f"),
    ("Grupo no Telegram", "ligado", "#114e2f"),
)


def _avisos() -> html.Section:
    quando = html.Div(
        [
            html.H2("Quando avisa", className="cred-h2"),
            html.Ul(
                [
                    html.Li(
                        [
                            html.Span(nivel, className="cred-nivel", style={"color": cor}),
                            html.Span([texto, None if existe else html.Span(" · ainda não avisa", className=FALTA)], className="cred-nivel-texto"),
                        ]
                    )
                    for nivel, cor, texto, existe in NIVEIS
                ],
                className="cred-niveis",
            ),
        ],
        className="cred-caixa",
    )
    por_onde = html.Div(
        [
            html.H2("Por onde avisa", className="cred-h2"),
            html.Ul([html.Li([html.Span(canal), html.Strong(estado, style={"color": cor})]) for canal, estado, cor in CANAIS], className="cred-canais"),
            html.Span("A mensagem leva só o ambiente, o resultado, o novo vencimento e o link da execução.", className="cred-nota"),
        ],
        className="cred-caixa",
    )
    return html.Section([quando, por_onde], className="cred-grade-2")


# ── Calendário dos próximos 60 dias ──────────────────────────────────────────


class Marca(NamedTuple):
    dia: datetime
    cred: str
    cor: str
    texto: list[Any]
    lugar: str  # "baixo", "cima" ou "direita"
    chave: str


def marcas(dados: Leituras) -> list[Marca]:
    """A renovação prevista da produção, o vencimento do release e o da produção."""
    hoje = dados.agora
    fim = hoje + timedelta(days=DIAS_DO_CALENDARIO)
    lista: list[Marca] = []
    producao, release = dados.credencial(Ambiente.PRODUCAO), dados.credencial(Ambiente.RELEASE)
    if producao is not None:
        previsao = prever_renovacao(producao.valida_ate, hoje)
        if previsao.dias and not previsao.fora_do_prazo:
            dia = datetime.combine(previsao.dias[0], HORA_DO_AGENDAMENTO, tzinfo=FUSO)
            quando = " ou ".join(f"{d:%d/%m}" for d in previsao.dias)
            texto = [html.Strong(f"{quando}, {HORA_DO_AGENDAMENTO.hour}h"), html.Br(), "renovação automática"]
            lista.append(Marca(dia, "prod", VERDE, texto, "baixo", "renovar"))
    if release is not None and release.valida_ate > hoje:
        lista.append(
            Marca(
                release.valida_ate.astimezone(FUSO), "rel", OURO, [html.Strong(f"{release.valida_ate.astimezone(FUSO):%d/%m}"), " release"], "cima", "release"
            )
        )
    if producao is not None and producao.valida_ate > hoje:
        valida = producao.valida_ate.astimezone(FUSO)
        lista.append(Marca(valida, "prod", VERMELHO, [html.Strong(f"{valida:%d/%m, %H:%M}"), " produção vence (São Paulo)"], "direita", "vence"))
    return [m for m in lista if hoje <= m.dia <= fim]


def _calendario(dados: Leituras, esc: Escolha) -> html.Section:
    hoje = dados.agora
    fim = hoje + timedelta(days=DIAS_DO_CALENDARIO)
    lista = marcas(dados)

    def x(d: datetime) -> float:
        return (d - hoje).total_seconds() / (fim - hoje).total_seconds() * 100

    vencimentos = [x(m.dia) for m in lista if m.chave in ("release", "vence")]
    pecas: list[Any] = [
        html.Div(className="cred-cal-trilho"),
        html.Div(className="cred-cal-cheio", style={"width": f"{max(vencimentos, default=0):.1f}%"}),
        html.Div([html.Span("Hoje", className="cred-cal-hoje"), html.Span(f"{hoje:%d/%m}", className="cred-sub")], className="cred-cal-inicio"),
        html.Div(f"{fim:%d/%m}", className="cred-cal-fim cred-sub"),
    ]
    for m in lista:
        sel = esc.cred == m.cred
        dica = "Clique para tirar o filtro" if sel else f"Clique para ver só {NOME[m.cred]}"
        pos = x(m.dia)
        pecas.append(
            _botao(
                "cred",
                m.cred,
                f"cal-{m.chave}-ponto",
                None,
                "cred-cal-ponto" + (" escolhido" if sel else ""),
                style={"left": f"{pos:.1f}%", "background": m.cor, "boxShadow": f"0 0 0 1px {m.cor}"},
                title=dica,
                **aria(label=dica),
            )
        )
        lugar = {"baixo": f"clamp(75px, {pos:.1f}%, calc(100% - 75px))", "cima": f"clamp(110px, {pos:.1f}%, calc(100% - 60px))", "direita": f"{pos:.1f}%"}[
            m.lugar
        ]
        pecas.append(
            _botao(
                "cred",
                m.cred,
                f"cal-{m.chave}-texto",
                m.texto,
                f"cred-cal-texto cred-cal-{m.lugar}" + (" escolhido" if sel else ""),
                style={"left": lugar},
                title=dica,
            )
        )
    return _secao(
        dados,
        ["credencial:producao", "credencial:release"],
        [
            _topo("Calendário dos próximos 60 dias", f"de {hoje:%d/%m} a {fim:%d/%m}"),
            html.Div(html.Div(pecas, className="cred-cal"), className="cred-rolavel"),
        ],
        "cred-quadro",
    )


# ── Histórico de renovações ──────────────────────────────────────────────────


class Evento(NamedTuple):
    quando: datetime
    onde: str
    texto: str
    incidente: bool


def historico(dados: Leituras) -> list[Evento]:
    """As renovações dos últimos 60 dias e o fim de cada recusa, do mais novo para o mais velho.
    Uma renovação seguida de recusa (até 2 horas depois, no mesmo ambiente) é marcada."""
    desde = dados.agora - timedelta(days=DIAS_DO_HISTORICO)
    eventos: list[Evento] = []
    for r in dados.renovacoes:
        if r.momento < desde:
            continue
        nome = "Produção" if r.ambiente is Ambiente.PRODUCAO else "Release"
        texto = "Renovada" + (", com o container novo no ar" if r.container_novo_no_ar else "")
        seguida = next(
            (i for i in dados.incidentes if i.ambiente is r.ambiente and r.momento - timedelta(hours=1) <= i.inicio <= r.momento + timedelta(hours=2)),
            None,
        )
        if seguida is not None:
            ate = f"até {seguida.fim.astimezone(FUSO):%d/%m}" if seguida.fim else "e segue recusada"
            texto += f"; a credencial foi recusada {ate}"
        eventos.append(Evento(r.momento.astimezone(FUSO), nome, texto, seguida is not None))
    for i in dados.incidentes:
        if i.fim is None or i.fim < desde:
            continue
        nome = "Produção" if i.ambiente is Ambiente.PRODUCAO else "Release"
        texto = f"O 401 parou: {numero(i.recusadas)} consultas recusadas desde {i.inicio.astimezone(FUSO):%d/%m}"
        eventos.append(Evento(i.fim.astimezone(FUSO), nome, texto, False))
    return sorted(eventos, key=lambda e: e.quando, reverse=True)


def _historico(dados: Leituras, esc: Escolha) -> html.Section:
    eventos = historico(dados)
    vistos = [
        e
        for e in eventos
        if (esc.data is None or e.quando.date() == esc.data)
        and (not esc.cred or (esc.cred in ("prod", "sp") and e.onde == "Produção") or (esc.cred == "rel" and e.onde == "Release"))
    ]
    itens: list[Any] = [
        html.Li(
            [
                html.Span(f"{e.quando:%d/%m, %H:%M}", className="cred-hist-quando"),
                html.Strong(e.onde, className="cred-hist-onde"),
                html.Span([e.texto, html.Span("incidente", className="cred-selo-incidente") if e.incidente else None], className="cred-hist-texto"),
            ]
        )
        for e in vistos[:8]
    ]
    if dados.falhou("renovacoes"):
        itens = [html.Li(_aviso(dados.leitura("renovacoes")))]
    elif not itens:
        if esc.data is not None:
            vazio = f"Nenhuma renovação em {esc.data:%d/%m}."
        elif esc.cred:
            vazio = f"Nenhuma renovação registrada para {NOME[esc.cred]}."
        else:
            vazio = "Nenhuma renovação nos últimos 60 dias."
        itens = [html.Li(vazio, className="cred-hist-vazio")]
    return _secao(
        dados, ["renovacoes", "incidentes"], [html.H2("Histórico de renovações", className="cred-h2"), html.Ol(itens, className="cred-hist")], "cred-quadro"
    )


# ── Montagem ─────────────────────────────────────────────────────────────────


def corpo(dados: Leituras, guardado: Any) -> list[Any]:
    esc = de(guardado)
    todas = linhas(dados)
    return [
        _filtro(esc),
        _resumo(dados, todas, esc),
        html.Section([_grafico(dados, esc), _anel(dados, esc)], className="cred-par"),
        _proxima(dados),
        _tabela(dados, todas, esc),
        _avisos(),
        _calendario(dados, esc),
        _historico(dados, esc),
    ]


TRILHA: list[Any] = ["Maria", " ", html.Span("›", **aria(hidden="true")), " Técnica ", html.Span("›", **aria(hidden="true")), " Credenciais e prazos"]


def layout(**_: str) -> html.Div:
    dados = ler()
    return html.Div(
        [
            html.Div(html.P(TRILHA, className="flx-trilha"), className="flx-topo"),
            html.Header([html.H1("Credenciais e prazos", className="tela-nome"), html.P(PERGUNTA, className="tela-pergunta")], className="flx-cabecalho"),
            dcc.Store(id="credenciais-escolha", data={}),
            html.Div(corpo(dados, {}), id="credenciais-corpo", className="tela-corpo flx-corpo cred-corpo"),
            html.Div(lista_de_fontes(dados.todas(), dados.agora), id="credenciais-fontes"),
        ],
        className="tela tela-larga tela-porapp flx-tela cred-tela",
    )


@callback(
    Output("credenciais-corpo", "children"),
    Output("credenciais-fontes", "children"),
    Input("relogio", "n_intervals"),
    Input("credenciais-escolha", "data"),
    prevent_initial_call=True,
)
def atualizar(_: int | None, guardado: Any) -> tuple[Any, ...]:
    dados = ler()
    return corpo(dados, guardado), lista_de_fontes(dados.todas(), dados.agora)


@callback(
    Output("credenciais-escolha", "data"),
    Input({"tipo": CLIQUE, "o": ALL, "v": ALL, "k": ALL}, "n_clicks"),
    State("credenciais-escolha", "data"),
    prevent_initial_call=True,
)
def escolher(_cliques: list[Any], guardado: Any) -> Any:
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    # Um botão que acabou de nascer na tela redesenhada também dispara, sem clique.
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    return proxima(guardado, gatilho)
