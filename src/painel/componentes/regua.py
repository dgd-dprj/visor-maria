"""A régua de horas (etapa 3 dos filtros, Desempenho, 11/12).

Um botão diz a faixa ("Dia todo", "14h às 16h") e abre um quadro com:

- os atalhos (Dia todo, Madrugada, Manhã, Tarde, Noite);
- as 24 horas lado a lado, cada uma com uma barra clara do volume de conversas
  que começaram nela (só a altura, sem número, como pediu a equipe no calendário);
- clicar numa hora escolhe só ela, e arrastar escolhe várias seguidas.

A faixa vale para todos os dias do período: "das 14h às 16h" é das 14h às 16h de cada
dia. O valor fica num dcc.Store (`id_`): "14-16" (a hora do fim fora) ou None, o dia todo.
O endereço da página guarda a faixa (?horas=14-16). As horas são de Brasília.

A escolha é toda no navegador (REGUA_JS), como os dias no calendário: o servidor só
relê os dados quando a faixa muda. Quem desenha o quadro é a tela (`miolo`), porque o
volume depende do período e do fluxo que ela mostra.
"""

from __future__ import annotations

from typing import Any

from dash import Input, Output, State, clientside_callback, dcc, html

from painel.componentes.blocos import aria, icone
from painel.componentes.conversas import faixa_de_horas
from painel.componentes.formato import numero

ATALHOS = (
    ("Dia todo", 0, 24),
    ("Madrugada", 0, 6),
    ("Manhã", 6, 12),
    ("Tarde", 12, 18),
    ("Noite", 18, 24),
)
MARCAS = (0, 6, 12, 18, 24)
DICA = "Clique numa hora, ou arraste para escolher várias."
FUSO_ESCRITO = "Horário de Brasília"


def valor(faixa: tuple[int, int] | None) -> str | None:
    return None if faixa is None else f"{faixa[0]}-{faixa[1]}"


def rotulo(faixa: tuple[int, int] | None) -> str:
    """O texto do botão."""
    return "Dia todo" if faixa is None else f"{faixa[0]}h às {faixa[1]}h"


def _dados(**pares: Any) -> dict[str, Any]:
    return {f"data-{nome}": str(v) for nome, v in pares.items()}


def miolo(id_: str, faixa: tuple[int, int] | None, volume: list[int], nomes: tuple[str, str] = ("conversa", "conversas")) -> list[Any]:
    """O quadro aberto: os atalhos e as 24 horas com o volume de cada uma. `nomes` diz o que o
    volume conta (um, vários), para o texto ao passar o mouse; o padrão são as conversas."""
    de, ate = faixa or (0, 24)
    maior = max(volume, default=0)
    horas = []
    for h in range(24):
        n = volume[h] if h < len(volume) else 0
        classes = ["regua-hora"]
        if faixa is not None and de <= h < ate:
            classes.append("na-faixa")
            if h == de:
                classes.append("ponta-inicio")
            if h == ate - 1:
                classes.append("ponta-fim")
        nome = f"Das {h}h às {h + 1}h · {numero(n)} {nomes[0] if n == 1 else nomes[1]}"
        horas.append(
            html.Button(
                html.Span(className="regua-volume", style={"height": f"{max(6, round(100 * n / maior)) if maior and n else 0}%"}),
                type="button",
                className=" ".join(classes),
                title=nome,
                **_dados(hora=h, regua=id_),
                **aria(label=nome, pressed="true" if "na-faixa" in classes else "false"),
            )
        )
    return [
        html.Div(
            [
                html.Button(
                    texto,
                    type="button",
                    className="regua-atalho" + (" ativo" if (a, b) == (de, ate) else ""),
                    **_dados(de=a, ate=b, regua=id_),
                    **aria(pressed="true" if (a, b) == (de, ate) else "false"),
                )
                for texto, a, b in ATALHOS
            ],
            className="regua-atalhos",
            role="group",
            **aria(label="Atalhos de horário"),
        ),
        html.Div(
            [
                html.Div(horas, className="regua-horas", role="group", **aria(label="Horas do dia")),
                html.Div([html.Span(f"{m}h", className="regua-marca", style={"left": f"{100 * m / 24:.4f}%"}) for m in MARCAS], className="regua-marcas"),
            ],
            className="regua-trilho",
        ),
        html.Div(
            [
                html.P(DICA, className="regua-dica", **aria(live="polite")),
                html.P([icone("relogio"), FUSO_ESCRITO], className="intervalo-fuso"),
            ],
            className="intervalo-pe regua-pe",
        ),
    ]


def filtro_de_horas(id_: str, inicial: str | None, volume: list[int], nomes: tuple[str, str] = ("conversa", "conversas")) -> html.Div:
    """O botão da faixa de horas e o quadro que ele abre. A tela chama `registrar(id_)` uma vez
    e redesenha `{id_}-miolo` e `{id_}-rotulo` quando o período, o fluxo ou a faixa mudam."""
    faixa = faixa_de_horas(inicial)
    return html.Div(
        [
            dcc.Store(id=id_, data=valor(faixa)),
            html.Span(id=f"{id_}-feito", hidden=True),
            html.Details(
                [
                    html.Summary(
                        [icone("relogio"), html.Span(rotulo(faixa), id=f"{id_}-rotulo"), icone("abaixo")],
                        className="intervalo-botao regua-botao",
                        title="Escolher o horário",
                    ),
                    html.Div(
                        html.Div(miolo(id_, faixa, volume, nomes), id=f"{id_}-miolo", className="regua-miolo"),
                        className="intervalo-painel regua-painel",
                        role="dialog",
                        **aria(label="Escolher o horário"),
                    ),
                ],
                id=f"{id_}-caixa",
                className="regua-caixa",
                **_dados(regua=id_),
            ),
        ],
        className="filtro-regua",
        role="group",
        **aria(label="Horário"),
    )


# ── Os callbacks (todos no navegador) ────────────────────────────────────────

# Arrastar: o botão do mouse (ou o dedo) desce numa hora, passa pelas outras e sobe; a faixa
# vai da primeira à última. Clique simples é uma hora só. Pelo teclado (Enter ou espaço numa
# hora, sem arrastar), também uma hora só. Esc ou clique fora fecham o quadro.
REGUA_JS = """
function (id) {
  if (window.visorRegua) return window.dash_clientside.no_update;
  window.visorRegua = true;
  var arrasto = null;
  function gravar(caixa, de, ate) {
    if (!caixa) return;
    var v = (de <= 0 && ate >= 24) ? null : de + "-" + ate;
    window.dash_clientside.set_props(caixa.dataset.regua, { data: v });
  }
  function previa(caixa, a, b) {
    var de = Math.min(a, b), ate = Math.max(a, b), ligada = a !== null;
    caixa.querySelectorAll(".regua-hora[data-hora]").forEach(function (el) {
      var h = +el.dataset.hora, dentro = ligada && h >= de && h <= ate;
      el.classList.toggle("previa", dentro);
      el.classList.toggle("previa-inicio", dentro && h === de);
      el.classList.toggle("previa-fim", dentro && h === ate);
    });
    caixa.classList.toggle("arrastando", ligada);
    var dica = caixa.querySelector(".regua-dica");
    if (dica) dica.textContent = ligada ? "Das " + de + "h às " + (ate + 1) + "h" : "DICA";
  }
  document.addEventListener("pointerdown", function (ev) {
    var el = ev.target.closest && ev.target.closest(".regua-hora[data-hora]");
    if (!el || ev.button > 0) return;
    ev.preventDefault();
    var h = +el.dataset.hora;
    arrasto = { caixa: el.closest(".regua-caixa"), a: h, b: h };
    previa(arrasto.caixa, h, h);
  });
  document.addEventListener("pointermove", function (ev) {
    if (!arrasto) return;
    var alvo = document.elementFromPoint(ev.clientX, ev.clientY);
    var el = alvo && alvo.closest(".regua-hora[data-hora]");
    if (!el || !arrasto.caixa.contains(el)) return;
    var h = +el.dataset.hora;
    if (h === arrasto.b) return;
    arrasto.b = h;
    previa(arrasto.caixa, arrasto.a, h);
  });
  document.addEventListener("pointerup", function () {
    if (!arrasto) return;
    var x = arrasto;
    arrasto = null;
    gravar(x.caixa, Math.min(x.a, x.b), Math.max(x.a, x.b) + 1);
  });
  document.addEventListener("pointercancel", function () {
    if (arrasto) { previa(arrasto.caixa, null, null); arrasto = null; }
  });
  document.addEventListener("click", function (ev) {
    var el = ev.target.closest(".regua-hora[data-hora]");
    if (el) { if (ev.detail === 0) { var h = +el.dataset.hora; gravar(el.closest(".regua-caixa"), h, h + 1); } return; }
    var at = ev.target.closest(".regua-atalho[data-de]");
    if (at) { gravar(at.closest(".regua-caixa"), +at.dataset.de, +at.dataset.ate); return; }
    document.querySelectorAll(".regua-caixa[open]").forEach(function (c) { if (!c.contains(ev.target)) c.removeAttribute("open"); });
  });
  document.addEventListener("keydown", function (ev) {
    if (ev.key !== "Escape") return;
    document.querySelectorAll(".regua-caixa[open]").forEach(function (c) {
      c.removeAttribute("open");
      var b = c.querySelector("summary");
      if (b) b.focus();
    });
  });
  return window.dash_clientside.no_update;
}
""".replace("DICA", DICA)
# Fecha o quadro quando a faixa muda.
FECHAR_JS = """
function (valor, id) {
  var caixa = document.getElementById(id + "-caixa");
  if (caixa) { caixa.removeAttribute("open"); caixa.classList.remove("arrastando"); }
  return window.dash_clientside.no_update;
}
"""
# Põe a faixa no endereço (?horas=14-16), sem mexer no resto dele.
ENDERECO_JS = """
function (valor) {
  var u = new URLSearchParams(window.location.search);
  if (valor) u.set("horas", valor); else u.delete("horas");
  var q = u.toString(), novo = window.location.pathname + (q ? "?" + q : "");
  if (novo !== window.location.pathname + window.location.search) window.history.replaceState(null, "", novo);
  return window.dash_clientside.no_update;
}
"""


def registrar(id_: str) -> None:
    """Liga a régua `id_` (chamar uma vez, no módulo da tela)."""
    clientside_callback(REGUA_JS, Output(f"{id_}-feito", "dir"), Input(id_, "id"))
    clientside_callback(FECHAR_JS, Output(f"{id_}-feito", "title"), Input(id_, "data"), State(id_, "id"), prevent_initial_call=True)
    clientside_callback(ENDERECO_JS, Output(f"{id_}-feito", "className"), Input(id_, "data"), prevent_initial_call=True)
