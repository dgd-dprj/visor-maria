"""O filtro de período novo (etapa 1 dos filtros, Visão geral, 11/12).

Um botão diz o período ("30 dias · 12/11 a 11/12") e abre um quadro com:

- os atalhos (Hoje, Ontem, 7, 15 e 30 dias, Este mês, Mês passado);
- dois meses lado a lado (um só no celular), em que o primeiro clique marca o
  começo e o segundo, o fim; os meses vêm em português, e as setas trocam o mês;
- embaixo de cada dia, uma barrinha com o volume de conversas da Maria que
  começaram nele (o "calor"), para ver onde houve movimento antes de filtrar.
  Dia mais antigo que o registro (30 dias) fica sem barrinha e diz isso.

Embaixo do cabeçalho, os filtros ligados aparecem como etiquetas com ×, com
"Limpar tudo", e o endereço da página guarda o filtro (?de=...&ate=..., ?periodo=7dias,
?mes=2026-11, mais o ?dia= do clique no gráfico): "Copiar link" manda a mesma vista
para outra pessoa. As horas são de Brasília, e o quadro diz isso.

O valor do filtro fica num dcc.Store (`id_`): {"escolha", "data", "mes"}, os mesmos três
argumentos de `periodo.montar`; o intervalo vai em `data` como "2026-11-02/2026-11-15".
"""

from __future__ import annotations

import calendar
import math
from collections.abc import Mapping
from datetime import date, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

import dash
from dash import ALL, Input, Output, State, callback, clientside_callback, dcc, html, no_update
from dash.exceptions import PreventUpdate

from painel import periodo
from painel.componentes import filtro_de_dia
from painel.componentes.blocos import aria, icone
from painel.componentes.formato import DIAS_DA_SEMANA, MESES, numero
from painel.dados.fontes import DIAS_DO_REGISTRO
from painel.dados.modelo import FUSO
from painel.periodo import Escolha

ATALHO = "intervalo-atalho"
TIRAR = "intervalo-tirar"
# Domingo primeiro, como nos calendários do Brasil.
CABECA_DA_SEMANA = ("D", "S", "T", "Q", "Q", "S", "S")
ATALHOS = (
    ("hoje", "Hoje"),
    ("ontem", "Ontem"),
    ("7dias", "7 dias"),
    ("15dias", "15 dias"),
    ("30dias", "30 dias"),
    ("este-mes", "Este mês"),
    ("mes-passado", "Mês passado"),
)
NOMES_DAS_FAIXAS = {0: "Sem conversa", 1: "Pouco movimento", 2: "Movimento médio", 3: "Muito movimento"}
CURTOS_DAS_FAIXAS = {1: "Pouco", 2: "Médio", 3: "Muito"}
EXPLICA_AS_FAIXAS = (
    "Conversas da Maria que começaram em cada dia. As cores dividem os dias do registro em três faixas iguais: "
    "pouco, médio e muito movimento. O número embaixo do dia é quantas conversas foram."
)
FUSO_ESCRITO = "Horário de Brasília"
PRIMEIRO_CLIQUE = "Clique no último dia do período."
SEGUNDO_CLIQUE = "Clique no primeiro dia e depois no último. Um dia só: clique duas vezes nele."


# ── O valor ──────────────────────────────────────────────────────────────────


def valor(escolha: str | Escolha, data: str | None = None, mes: str | None = None) -> dict[str, Any]:
    return {"escolha": str(escolha), "data": data, "mes": mes}


def argumentos(guardado: Any, padrao: Escolha = Escolha.TRINTA_DIAS) -> tuple[str, str | None, str | None]:
    """(escolha, data, mes) para `periodo.montar` e para os `ler` das telas."""
    if not isinstance(guardado, Mapping):
        return padrao.value, None, None
    escolha = guardado.get("escolha")
    return (escolha if isinstance(escolha, str) else padrao.value), guardado.get("data"), guardado.get("mes")


def montar(guardado: Any, agora: datetime, padrao: Escolha = Escolha.TRINTA_DIAS) -> periodo.Periodo:
    escolha, data, mes = argumentos(guardado, padrao)
    return periodo.montar(escolha, data, agora, mes)


def do_atalho(atalho: str, agora: datetime) -> dict[str, Any] | None:
    hoje = agora.astimezone(FUSO).date()
    if atalho in ("hoje", "7dias", "15dias", "30dias"):
        return valor(atalho)
    if atalho == "ontem":
        ontem = (hoje - timedelta(days=1)).isoformat()
        return valor(Escolha.INTERVALO, f"{ontem}{periodo.SEPARADOR}{ontem}")
    if atalho == "este-mes":
        return valor(Escolha.MES, mes=f"{hoje:%Y-%m}")
    if atalho == "mes-passado":
        return valor(Escolha.MES, mes=f"{hoje.replace(day=1) - timedelta(days=1):%Y-%m}")
    return None


def atalho_de(guardado: Any, agora: datetime) -> str | None:
    """Qual atalho dá este valor, para acendê-lo no quadro."""
    p = montar(guardado, agora)
    for chave, _ in ATALHOS:
        outro = do_atalho(chave, agora)
        if outro is not None and _mesmo(montar(outro, agora), p):
            return chave
    return None


def _mesmo(a: periodo.Periodo, b: periodo.Periodo) -> bool:
    return (a.primeiro_dia, a.ultimo_dia) == (b.primeiro_dia, b.ultimo_dia)


def intervalo(de: date, ate: date) -> dict[str, Any]:
    inicio, fim = sorted((de, ate))
    return valor(Escolha.INTERVALO, f"{inicio.isoformat()}{periodo.SEPARADOR}{fim.isoformat()}")


# ── O endereço da página ─────────────────────────────────────────────────────


def da_url(
    agora: datetime, padrao: Escolha, periodo_: str | None = None, de: str | None = None, ate: str | None = None, mes: str | None = None
) -> dict[str, Any]:
    """O valor que o endereço pede (?periodo=7dias, ?de=...&ate=..., ?mes=2026-11). Sem nada, o padrão."""
    if de:
        try:
            return intervalo(date.fromisoformat(de), date.fromisoformat(ate or de))
        except ValueError:
            return valor(padrao)
    if mes:
        return valor(Escolha.MES, mes=mes[:7])
    if periodo_ in ("hoje", "7dias", "15dias", "30dias"):
        return valor(periodo_)
    return valor(padrao)


def para_a_url(guardado: Any, dia: date | None, agora: datetime, padrao: Escolha) -> str:
    """A parte do endereço depois do "?": vazia no padrão sem dia escolhido."""
    escolha, data, mes = argumentos(guardado, padrao)
    partes: dict[str, str] = {}
    p = periodo.montar(escolha, data, agora, mes)
    if escolha == Escolha.INTERVALO:
        partes = {"de": p.primeiro_dia.isoformat(), "ate": p.ultimo_dia.isoformat()}
    elif escolha == Escolha.MES:
        partes = {"mes": f"{p.primeiro_dia:%Y-%m}"}
    elif escolha != padrao.value:
        partes = {"periodo": escolha}
    if dia is not None:
        partes["dia"] = dia.isoformat()
    return "?" + urlencode(partes) if partes else ""


# ── O desenho ────────────────────────────────────────────────────────────────


def rotulo(p: periodo.Periodo) -> str:
    """O texto do botão: "30 dias · 12/11 a 11/12", "Hoje · 11/12", "novembro de 2026"."""
    faixa = f"{p.ultimo_dia:%d/%m}" if p.primeiro_dia == p.ultimo_dia else f"{p.primeiro_dia:%d/%m} a {p.ultimo_dia:%d/%m}"
    if p.escolha is Escolha.MES:
        return f"{MESES[p.primeiro_dia.month - 1]} de {p.primeiro_dia.year}"
    if p.escolha is Escolha.HOJE:
        return f"Hoje · {faixa}"
    return f"{len(p.dias)} {'dia' if len(p.dias) == 1 else 'dias'} · {faixa}"


def _dados(**pares: str) -> dict[str, Any]:
    """Atributos data-* (o navegador lê data-dia e data-filtro), como ria."""
    return {f"data-{nome}": valor for nome, valor in pares.items()}


def _mes_seguinte(mes: date, n: int = 1) -> date:
    total = mes.year * 12 + mes.month - 1 + n
    return date(total // 12, total % 12 + 1, 1)


def cortes(calor: Mapping[str, int]) -> tuple[int, int] | None:
    """Os limites das três faixas de movimento: os dias com conversa, em ordem, divididos em
    três partes iguais (como as faixas de preço de um calendário de passagens). None sem dado."""
    valores = sorted(v for v in calor.values() if v > 0)
    if not valores:
        return None
    return valores[math.ceil(len(valores) / 3) - 1], valores[math.ceil(len(valores) * 2 / 3) - 1]


def faixa(n: int | None, limites: tuple[int, int] | None) -> int:
    """0 sem conversa (ou sem dado), 1 pouco, 2 médio, 3 muito movimento."""
    if not n or limites is None:
        return 0
    return 1 if n <= limites[0] else 2 if n <= limites[1] else 3


def faixas(calor: Mapping[str, int]) -> list[tuple[int, str, str]]:
    """A legenda: (faixa, nome, quantas conversas), só as faixas que têm algum dia."""
    limites = cortes(calor)
    if limites is None:
        return []
    baixo, alto = limites
    usadas = {faixa(v, limites) for v in calor.values()}
    textos = {1: f"até {numero(baixo)}", 2: f"{numero(baixo + 1)} a {numero(alto)}", 3: f"mais de {numero(alto)}"}
    if baixo + 1 == alto:
        textos[2] = numero(alto)
    return [(n, NOMES_DAS_FAIXAS[n], textos[n]) for n in (1, 2, 3) if n in usadas]


def _dia(
    d: date, hoje: date, p: periodo.Periodo | None, pendente: date | None, calor: Mapping[str, int], limites: tuple[int, int] | None, filtro: str
) -> html.Button:
    nome = f"{DIAS_DA_SEMANA[d.weekday()]}, {d:%d/%m/%Y}" + (" (hoje)" if d == hoje else "")
    fora = d > hoje or d < hoje - timedelta(days=periodo.DIAS_PARA_TRAS)
    sem_registro = d < hoje - timedelta(days=DIAS_DO_REGISTRO - 1)
    n = calor.get(d.isoformat())
    classes = ["intervalo-dia"]
    if p is not None and p.primeiro_dia <= d <= p.ultimo_dia:
        classes.append("no-periodo")
        if d == p.primeiro_dia:
            classes.append("ponta-inicio")
        if d == p.ultimo_dia:
            classes.append("ponta-fim")
    if pendente == d:
        classes.append("pendente")
    if d == hoje:
        classes.append("hoje")
    conta: str | None = None
    if sem_registro and not fora:
        classes.append("sem-registro")
        dica = f"{nome}: sem registro detalhado (o registro guarda {DIAS_DO_REGISTRO} dias)"
    elif fora:
        dica = nome
    else:
        qual = faixa(n, limites)
        classes.append(f"faixa-{qual}")
        conta = numero(n or 0)
        movimento = f", {NOMES_DAS_FAIXAS[qual].lower()}" if qual else ""
        dica = f"{nome}: {conta} {'conversa' if n == 1 else 'conversas'} da Maria{movimento}"
    return html.Button(
        [html.Span(str(d.day), className="intervalo-dia-numero"), html.Span(conta or "", className="intervalo-dia-conta", **aria(hidden="true"))],
        type="button",
        disabled=fora,
        **_dados(dia=d.isoformat(), filtro=filtro),
        className=" ".join(classes),
        title=dica,
        **aria(label=dica, pressed="true" if "no-periodo" in classes else "false"),
    )


def mes(
    primeiro: date,
    hoje: date,
    p: periodo.Periodo | None,
    pendente: date | None,
    calor: Mapping[str, int],
    limites: tuple[int, int] | None,
    filtro: str,
    classe: str = "",
) -> html.Div:
    """Um mês em grade, domingo primeiro."""
    vazios = (primeiro.weekday() + 1) % 7
    dias = calendar.monthrange(primeiro.year, primeiro.month)[1]
    celulas: list[Any] = [html.Span(className="intervalo-vazio") for _ in range(vazios)]
    celulas += [_dia(primeiro.replace(day=n), hoje, p, pendente, calor, limites, filtro) for n in range(1, dias + 1)]
    return html.Div(
        [
            html.Strong(f"{MESES[primeiro.month - 1].capitalize()} de {primeiro.year}", className="intervalo-mes-nome"),
            html.Div([html.Span(c) for c in CABECA_DA_SEMANA], className="intervalo-semana", **aria(hidden="true")),
            html.Div(celulas, className="intervalo-dias"),
        ],
        className=f"intervalo-mes {classe}".strip(),
    )


def miolo(id_: str, guardado: Any, visivel: str | None, pendente: str | None, calor: Mapping[str, int] | None, agora: datetime) -> list[Any]:
    """O quadro aberto: os atalhos à esquerda, os dois meses e a legenda."""
    hoje = agora.astimezone(FUSO).date()
    p = montar(guardado, agora)
    try:
        direita = date.fromisoformat(f"{visivel}-01") if visivel else p.ultimo_dia.replace(day=1)
    except ValueError:
        direita = p.ultimo_dia.replace(day=1)
    direita = min(direita, hoje.replace(day=1))
    esquerda = _mes_seguinte(direita, -1)
    primeiro_mes = (hoje - timedelta(days=periodo.DIAS_PARA_TRAS)).replace(day=1)
    calor = {k: int(v) for k, v in (calor or {}).items() if isinstance(v, int | float)}
    do_registro = {k: v for k, v in calor.items() if k >= (hoje - timedelta(days=DIAS_DO_REGISTRO - 1)).isoformat()}
    limites = cortes(do_registro)
    try:
        marcado = date.fromisoformat(pendente) if pendente else None
    except ValueError:
        marcado = None
    aceso = atalho_de(guardado, agora)
    return [
        html.Div(
            [
                html.Button(
                    texto,
                    id={"tipo": ATALHO, "filtro": id_, "valor": chave},
                    n_clicks=0,
                    type="button",
                    className="intervalo-atalho" + (" ativo" if chave == aceso else ""),
                    **aria(pressed="true" if chave == aceso else "false"),
                )
                for chave, texto in ATALHOS
            ],
            className="intervalo-atalhos",
            role="group",
            **aria(label="Atalhos"),
        ),
        html.Div(
            [
                html.Div(
                    [
                        html.Span("Conversas da Maria por dia", className="intervalo-topo-texto"),
                        *(
                            html.Span(
                                [html.Strong(CURTOS_DAS_FAIXAS[n]), texto],
                                className=f"intervalo-faixa faixa-{n}",
                                title=f"{nome_da_faixa}: {texto} conversas",
                            )
                            for n, nome_da_faixa, texto in faixas(do_registro)
                        ),
                        html.Span(icone("info"), className="intervalo-info", title=EXPLICA_AS_FAIXAS, tabIndex="0", **aria(label=EXPLICA_AS_FAIXAS)),
                    ],
                    className="intervalo-topo",
                ),
                html.Div(
                    [
                        html.Button(
                            icone("seta-esquerda"),
                            id=f"{id_}-antes",
                            n_clicks=0,
                            type="button",
                            disabled=esquerda <= primeiro_mes,
                            className="intervalo-seta",
                            title="Mês anterior",
                            **aria(label="Mês anterior"),
                        ),
                        mes(esquerda, hoje, p, marcado, calor, limites, id_, "intervalo-mes-esquerda"),
                        mes(direita, hoje, p, marcado, calor, limites, id_),
                        html.Button(
                            icone("seta-direita"),
                            id=f"{id_}-depois",
                            n_clicks=0,
                            type="button",
                            disabled=direita >= hoje.replace(day=1),
                            className="intervalo-seta",
                            title="Mês seguinte",
                            **aria(label="Mês seguinte"),
                        ),
                    ],
                    className="intervalo-meses",
                ),
                html.Div(
                    [
                        html.P(PRIMEIRO_CLIQUE if marcado else SEGUNDO_CLIQUE, className="intervalo-dica", **aria(live="polite")),
                        html.P([icone("relogio"), FUSO_ESCRITO], className="intervalo-fuso"),
                    ],
                    className="intervalo-pe",
                ),
            ],
            className="intervalo-direita",
        ),
    ]


def filtro_de_intervalo(id_: str, agora: datetime, inicial: dict[str, Any], calor: Mapping[str, int] | None = None) -> html.Div:
    """O botão do período e o quadro que ele abre. A tela chama `registrar(id_, tela)` uma vez
    e escreve o "calor" (conversas por dia) em `{id_}-calor` quando relê os dados."""
    p = montar(inicial, agora)
    return html.Div(
        [
            dcc.Store(id=id_, data=inicial),
            dcc.Store(id=f"{id_}-pendente", data=None),
            dcc.Store(id=f"{id_}-visivel", data=f"{p.ultimo_dia:%Y-%m}"),
            dcc.Store(id=f"{id_}-calor", data=dict(calor or {})),
            dcc.Store(id=f"{id_}-endereco", data=None),
            html.Span(id=f"{id_}-feito", hidden=True),
            html.Details(
                [
                    html.Summary(
                        [icone("calendario"), html.Span(rotulo(p), id=f"{id_}-rotulo"), icone("abaixo")],
                        className="intervalo-botao",
                        title="Escolher o período",
                    ),
                    html.Div(
                        html.Div(miolo(id_, inicial, None, None, calor, agora), id=f"{id_}-miolo", className="intervalo-miolo"),
                        className="intervalo-painel",
                        role="dialog",
                        **aria(label="Escolher o período"),
                    ),
                ],
                id=f"{id_}-caixa",
                className="intervalo-caixa",
                **_dados(filtro=id_),
            ),
            html.P(id=f"{id_}-texto", className="periodo-texto", **aria(live="polite")),
        ],
        className="filtro-periodo filtro-intervalo",
        role="group",
        **aria(label="Período"),
    )


# ── Os filtros ligados ───────────────────────────────────────────────────────


def _etiqueta(id_: str, qual: str, nome: str, texto: str) -> html.Span:
    return html.Span(
        [
            html.Span(nome, className="ligado-nome"),
            html.Span(texto, className="ligado-valor"),
            html.Button(
                icone("fechar"),
                id={"tipo": TIRAR, "filtro": id_, "qual": qual},
                n_clicks=0,
                type="button",
                className="ligado-tirar",
                title=f"Tirar o filtro de {nome.lower()}",
                **aria(label=f"Tirar o filtro de {nome.lower()}"),
            ),
        ],
        className="ligado",
    )


def etiquetas(id_: str, guardado: Any, dia: filtro_de_dia.Filtro, agora: datetime, padrao: Escolha) -> list[Any]:
    """Os filtros ligados, cada um com ×; "Limpar tudo" quando há mais de um. O período padrão
    aparece sem ×, para a pessoa saber o que está vendo."""
    p = montar(guardado, agora, padrao)
    no_padrao = argumentos(guardado, padrao)[0] == padrao.value
    itens: list[Any] = [html.Span("Filtros ligados", className="ligados-titulo")]
    if no_padrao:
        itens.append(
            html.Span([html.Span("Período", className="ligado-nome"), html.Span(rotulo(p), className="ligado-valor")], className="ligado ligado-padrao")
        )
    else:
        itens.append(_etiqueta(id_, "periodo", "Período", rotulo(p)))
    if dia.dia is not None:
        texto = f"{dia.dia:%d/%m}" + (f", das {dia.hora}h às {dia.hora + 1}h" if dia.hora is not None else "")
        itens.append(_etiqueta(id_, "dia", "Dia", texto))
    if dia.serie is not None:
        itens.append(_etiqueta(id_, "serie", "Categoria", filtro_de_dia.nome_da_serie(dia.serie)))
    ligados = (0 if no_padrao else 1) + (dia.dia is not None) + (dia.serie is not None)
    if ligados > 1:
        itens.append(html.Button("Limpar tudo", id={"tipo": TIRAR, "filtro": id_, "qual": "tudo"}, n_clicks=0, type="button", className="ligados-limpar"))
    return itens


def ligados(id_: str, guardado: Any, dia: filtro_de_dia.Filtro, agora: datetime, padrao: Escolha = Escolha.TRINTA_DIAS) -> html.Div:
    """A linha dos filtros ligados, com "Copiar link" à direita."""
    return html.Div(
        [
            html.Div(etiquetas(id_, guardado, dia, agora, padrao), id=f"{id_}-ligados", className="ligados-lista"),
            html.Button(
                [icone("link"), html.Span("Copiar link", id=f"{id_}-copiar-texto")],
                id=f"{id_}-copiar",
                n_clicks=0,
                type="button",
                className="ligados-copiar",
                title="Copiar o endereço desta vista, com os filtros",
            ),
        ],
        className="ligados",
        role="region",
        **aria(label="Filtros ligados"),
    )


# ── Os callbacks ─────────────────────────────────────────────────────────────

# A escolha dos dias, toda no navegador (11/12): o primeiro clique marca o começo na hora,
# passar o mouse mostra o intervalo que vai ficar, o segundo clique grava o período no
# dcc.Store (`set_props`), e só então o servidor relê os dados. Esc desfaz o primeiro
# clique (ou fecha o quadro), e clicar fora fecha. Instalado uma vez por página.
SELECAO_JS = """
function (id) {
  if (window.visorIntervalo) return window.dash_clientside.no_update;
  window.visorIntervalo = true;
  var PRIMEIRO = "PRIMEIRO_CLIQUE", SEGUNDO = "SEGUNDO_CLIQUE";
  function gravar(id, valor) { window.dash_clientside.set_props(id, { data: valor }); }
  function dias(caixa) { return caixa.querySelectorAll(".intervalo-dia[data-dia]"); }
  function dica(caixa, texto) { var p = caixa.querySelector(".intervalo-dica"); if (p) p.textContent = texto; }
  function previa(caixa, a, b) {
    var de = a < b ? a : b, ate = a < b ? b : a;
    dias(caixa).forEach(function (d) {
      var x = d.dataset.dia, dentro = !!a && x >= de && x <= ate;
      d.classList.toggle("previa", dentro);
      d.classList.toggle("previa-inicio", dentro && x === de);
      d.classList.toggle("previa-fim", dentro && x === ate);
      d.classList.toggle("pendente", !!a && x === a);
    });
  }
  function cancelar(caixa) {
    if (!caixa.dataset.pendente) return false;
    delete caixa.dataset.pendente;
    caixa.classList.remove("selecionando");
    previa(caixa, null, null);
    dica(caixa, SEGUNDO);
    gravar(caixa.dataset.filtro + "-pendente", null);
    return true;
  }
  function fechar(caixa) { cancelar(caixa); caixa.removeAttribute("open"); }
  document.addEventListener("click", function (ev) {
    var dia = ev.target.closest(".intervalo-dia[data-dia]");
    if (dia && !dia.disabled) {
      var caixa = dia.closest(".intervalo-caixa"), x = dia.dataset.dia, a = caixa.dataset.pendente;
      if (!a) {
        caixa.dataset.pendente = x;
        caixa.classList.add("selecionando");
        previa(caixa, x, x);
        dica(caixa, PRIMEIRO);
        gravar(caixa.dataset.filtro + "-pendente", x);
        return;
      }
      var de = a < x ? a : x, ate = a < x ? x : a;
      delete caixa.dataset.pendente;
      previa(caixa, de, ate);
      dica(caixa, "");
      gravar(caixa.dataset.filtro + "-pendente", null);
      gravar(caixa.dataset.filtro, { escolha: "intervalo", data: de + "/" + ate, mes: null });
      return;
    }
    if (ev.target.closest(".intervalo-atalho")) { var c = ev.target.closest(".intervalo-caixa"); if (c) cancelar(c); return; }
    document.querySelectorAll(".intervalo-caixa[open]").forEach(function (caixa) { if (!caixa.contains(ev.target)) fechar(caixa); });
  });
  document.addEventListener("mouseover", function (ev) {
    var dia = ev.target.closest(".intervalo-dia[data-dia]");
    if (!dia || dia.disabled) return;
    var caixa = dia.closest(".intervalo-caixa");
    if (caixa && caixa.dataset.pendente) previa(caixa, caixa.dataset.pendente, dia.dataset.dia);
  });
  document.addEventListener("focusin", function (ev) {
    var dia = ev.target.closest && ev.target.closest(".intervalo-dia[data-dia]");
    if (!dia) return;
    var caixa = dia.closest(".intervalo-caixa");
    if (caixa && caixa.dataset.pendente) previa(caixa, caixa.dataset.pendente, dia.dataset.dia);
  });
  document.addEventListener("keydown", function (ev) {
    if (ev.key !== "Escape") return;
    document.querySelectorAll(".intervalo-caixa[open]").forEach(function (caixa) {
      if (!cancelar(caixa)) { caixa.removeAttribute("open"); var b = caixa.querySelector("summary"); if (b) b.focus(); }
    });
  });
  return window.dash_clientside.no_update;
}
""".replace("PRIMEIRO_CLIQUE", PRIMEIRO_CLIQUE).replace("SEGUNDO_CLIQUE", SEGUNDO_CLIQUE)
# Fecha o quadro quando o período muda (o <details> abre e fecha no navegador).
FECHAR_JS = """
function (valor, id) {
  var caixa = document.getElementById(id + "-caixa");
  if (caixa) { caixa.removeAttribute("open"); caixa.classList.remove("selecionando"); delete caixa.dataset.pendente; }
  return window.dash_clientside.no_update;
}
"""
# Põe o filtro no endereço sem recarregar a página.
ENDERECO_JS = """
function (busca) {
  if (busca === null || busca === undefined) return window.dash_clientside.no_update;
  var novo = window.location.pathname + busca;
  if (novo !== window.location.pathname + window.location.search) window.history.replaceState(null, "", novo);
  return window.dash_clientside.no_update;
}
"""
COPIAR_JS = """
function (n, id) {
  if (!n) return window.dash_clientside.no_update;
  var feito = function () {
    var t = document.getElementById(id + "-copiar-texto");
    if (t) { t.textContent = "Link copiado"; setTimeout(function () { t.textContent = "Copiar link"; }, 2000); }
  };
  if (navigator.clipboard) navigator.clipboard.writeText(window.location.href).then(feito, feito); else feito();
  return window.dash_clientside.no_update;
}
"""


def registrar(id_: str, tela: str, padrao: Escolha = Escolha.TRINTA_DIAS) -> None:
    """Liga o filtro `id_` da tela `tela` (chamar uma vez, no módulo da tela)."""
    armazem = {"tipo": filtro_de_dia.ARMAZEM, "tela": tela}

    @callback(
        Output(id_, "data"),
        Output(f"{id_}-pendente", "data"),
        Output(armazem, "data", allow_duplicate=True),
        Input({"tipo": ATALHO, "filtro": id_, "valor": ALL}, "n_clicks"),
        Input({"tipo": TIRAR, "filtro": id_, "qual": ALL}, "n_clicks"),
        State(armazem, "data"),
        prevent_initial_call=True,
    )
    def escolher(_atalhos: list[Any], _tirar: list[Any], guardado: Any) -> tuple[Any, ...]:
        gatilho = dash.ctx.triggered_id
        if not isinstance(gatilho, Mapping) or not (dash.ctx.triggered and dash.ctx.triggered[0].get("value")):
            # Um botão que acabou de entrar na tela (n_clicks 0).
            raise PreventUpdate
        agora = datetime.now(FUSO)
        if gatilho["tipo"] == ATALHO:
            novo = do_atalho(gatilho["valor"], agora)
            if novo is None:
                raise PreventUpdate
            return novo, None, no_update
        qual = gatilho["qual"]
        f = filtro_de_dia.filtro(guardado)
        if qual == "periodo":
            return valor(padrao), None, no_update
        if qual == "dia":
            return no_update, no_update, filtro_de_dia.Filtro(None, None, f.serie).guardar()
        if qual == "serie":
            return no_update, no_update, filtro_de_dia.Filtro(f.dia, f.hora, None).guardar()
        return valor(padrao), None, None

    @callback(
        Output(f"{id_}-visivel", "data"),
        Input(f"{id_}-antes", "n_clicks"),
        Input(f"{id_}-depois", "n_clicks"),
        Input(id_, "data"),
        State(f"{id_}-visivel", "data"),
        prevent_initial_call=True,
    )
    def navegar(_antes: int | None, _depois: int | None, guardado: Any, visivel: str | None) -> str:
        gatilho = dash.ctx.triggered_id
        agora = datetime.now(FUSO)
        try:
            atual = date.fromisoformat(f"{visivel}-01")
        except (TypeError, ValueError):
            atual = agora.date().replace(day=1)
        if gatilho == id_:
            # O período mudou: se o fim dele não está à vista, os meses vão até ele.
            fim = montar(guardado, agora, padrao).ultimo_dia.replace(day=1)
            if fim in (atual, _mes_seguinte(atual, -1)):
                raise PreventUpdate
            return f"{fim:%Y-%m}"
        if not (dash.ctx.triggered and dash.ctx.triggered[0].get("value")):
            raise PreventUpdate
        return f"{_mes_seguinte(atual, -1 if gatilho == f'{id_}-antes' else 1):%Y-%m}"

    @callback(
        Output(f"{id_}-miolo", "children"),
        Output(f"{id_}-rotulo", "children"),
        Input(id_, "data"),
        Input(f"{id_}-visivel", "data"),
        Input(f"{id_}-calor", "data"),
        State(f"{id_}-pendente", "data"),
    )
    def desenhar(guardado: Any, visivel: str | None, calor: Any, pendente: str | None) -> tuple[Any, str]:
        agora = datetime.now(FUSO)
        return miolo(id_, guardado, visivel, pendente, calor if isinstance(calor, Mapping) else None, agora), rotulo(montar(guardado, agora, padrao))

    @callback(
        Output(f"{id_}-ligados", "children"),
        Output(f"{id_}-endereco", "data"),
        Input(id_, "data"),
        Input(armazem, "data"),
    )
    def mostrar(guardado: Any, guardado_do_dia: Any) -> tuple[list[Any], str]:
        agora = datetime.now(FUSO)
        f = filtro_de_dia.filtro(guardado_do_dia)
        return etiquetas(id_, guardado, f, agora, padrao), para_a_url(guardado, f.dia, agora, padrao)

    # Os três só mexem no navegador; a saída é uma etiqueta vazia (`-feito`), que nunca muda.
    clientside_callback(SELECAO_JS, Output(f"{id_}-feito", "dir"), Input(id_, "id"))
    clientside_callback(FECHAR_JS, Output(f"{id_}-feito", "title"), Input(id_, "data"), State(id_, "id"), prevent_initial_call=True)
    clientside_callback(ENDERECO_JS, Output(f"{id_}-feito", "className"), Input(f"{id_}-endereco", "data"), prevent_initial_call=True)
    clientside_callback(COPIAR_JS, Output(f"{id_}-feito", "lang"), Input(f"{id_}-copiar", "n_clicks"), State(id_, "id"), prevent_initial_call=True)


def calor_de(contagens: Any) -> dict[str, int]:
    """As conversas que começaram em cada dia, para as barrinhas do calendário."""
    return {c.dia.isoformat(): int(c.comecaram) for c in (contagens or [])}
