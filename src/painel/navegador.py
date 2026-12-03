"""O código que roda no navegador: menu móvel, tema e relógio da barra lateral.

Fica em Python, como texto passado ao `clientside_callback`, e não num arquivo
.js em `assets/`: o painel nasceu dentro do maria-langgraph-pp, cujo teste
`test_sem_typescript` não aceita JavaScript no repositório, e um projeto Python
sem arquivo .js é mais simples de manter.
"""

from __future__ import annotations

from painel.componentes.cabecalho import TEMAS

_LISTA_DE_TEMAS = "[" + ", ".join(f'"{valor}"' for valor, _, _ in TEMAS) + "]"

# Abre pelo botão; fecha pelo botão, pelo fundo escuro ou ao trocar de tela.
ALTERNAR_MENU = """
function (_botao, _fundo, _caminho, classeAtual) {
  var origem = window.dash_clientside.callback_context.triggered_id;
  var aberto = (classeAtual || "").indexOf("aberto") !== -1;
  var abrir = origem === "menu-botao" ? !aberto : false;
  return [abrir ? "menu aberto" : "menu", abrir ? "menu-fundo aberto" : "menu-fundo", abrir ? "true" : "false"];
}
"""

# O dcc.Link não marca a tela aberta; a classe "atual" faz esse papel. Desde 02/12 a entrada
# "/" é marcada no item fixo "Todas as aplicações"; o botão da aplicação aberta ("trocar de
# aplicação") não entra aqui e guarda a classe dele, "menu-app", sempre.
MARCAR_TELA_ATUAL = """
function (caminho, ids) {
  return ids.map(function (id) {
    // Uma aba (/fluxos/historico) acende a tela de cima (/fluxos).
    var dentro = id.caminho !== "/" && (caminho || "").indexOf(id.caminho + "/") === 0;
    return id.caminho === caminho || dentro ? "menu-item atual" : "menu-item";
  });
}
"""

# Gestão ou Técnica no menu. O clique num botão troca a visão; ao abrir uma tela, o
# menu mostra a visão em que ela está. A escolha fica guardada (dcc.Store "visao").
TROCAR_VISAO = """
function (_gestao, _tecnica, caminho, guardada, caminhos) {
  var origem = window.dash_clientside.callback_context.triggered_id;
  var visao = guardada === "tecnica" ? "tecnica" : "gestao";
  if (origem === "visao-gestao") visao = "gestao";
  else if (origem === "visao-tecnica") visao = "tecnica";
  else if (caminhos) {
    if ((caminhos.gestao || []).indexOf(caminho) !== -1) visao = "gestao";
    else if ((caminhos.tecnica || []).indexOf(caminho) !== -1) visao = "tecnica";
  }
  var g = visao === "gestao";
  return [
    visao,
    g ? "menu-itens" : "menu-itens escondido",
    g ? "menu-itens escondido" : "menu-itens",
    g ? "visao-opcao ativo" : "visao-opcao",
    g ? "visao-opcao" : "visao-opcao ativo",
    g ? "true" : "false",
    g ? "false" : "true",
  ];
}
"""

# Devolve o tema e, para cada botão, a classe e o aria-pressed. Quando o
# cabeçalho sobe, o Dash dá um botão como "disparado" mesmo sem clique: só vale
# como escolha o botão que tem clique de verdade.
ESCOLHER_TEMA = (
    """
function () {
  var temas = LISTA_DE_TEMAS;
  var cliques = Array.prototype.slice.call(arguments, 0, temas.length);
  var guardado = arguments[temas.length];
  var origem = window.dash_clientside.callback_context.triggered_id;
  var clicado = typeof origem === "string" && origem.indexOf("tema-") === 0 ? origem.slice(5) : null;
  var tema = clicado && cliques[temas.indexOf(clicado)] > 0 ? clicado : guardado;
  if (temas.indexOf(tema) === -1) tema = document.documentElement.dataset.tema || "claro";
  document.documentElement.dataset.tema = tema;
  var classes = temas.map(function (t) { return t === tema ? "tema-opcao ativo" : "tema-opcao"; });
  var pressionados = temas.map(function (t) { return t === tema ? "true" : "false"; });
  return [tema].concat(classes, pressionados);
}
"""
).replace("LISTA_DE_TEMAS", _LISTA_DE_TEMAS)

# Roda antes da primeira pintura: aplica o tema guardado (o mesmo localStorage
# que o dcc.Store "tema" grava, para a tela não piscar no tema errado; o padrão
# é o claro, com a paleta do layout novo de 27/11) e liga o Esc para fechar o menu móvel.
NO_CABECALHO_DA_PAGINA = (
    """
(function () {
  // Um tema só, o claro do canvas (30/11): o escolhido antes, guardado no navegador, sai.
  try { window.localStorage.removeItem("tema"); } catch (e) {}
  document.documentElement.dataset.tema = "claro";
  // O calendário do período (01/12) é um <details>: fecha no X, ao clicar fora dele e com o Esc.
  function fecharCalendarios(menos) {
    document.querySelectorAll("details.periodo-calendario[open]").forEach(function (d) { if (d !== menos) d.removeAttribute("open"); });
  }
  document.addEventListener("click", function (evento) {
    var alvo = evento.target instanceof Element ? evento.target : null;
    if (alvo && alvo.closest(".periodo-mes-fechar")) { fecharCalendarios(null); return; }
    fecharCalendarios(alvo ? alvo.closest("details.periodo-calendario") : null);
  });
  document.addEventListener("keydown", function (evento) {
    if (evento.key !== "Escape") return;
    fecharCalendarios(null);
    var fundo = document.getElementById("menu-fundo");
    if (fundo && fundo.classList.contains("aberto")) fundo.click();
  });
})();
"""
).replace("LISTA_DE_TEMAS", _LISTA_DE_TEMAS)

# O gráfico acompanha a caixa, não só a janela (30/11). Quando só a caixa muda (a grade passa
# de uma para duas colunas, o menu aparece), o gráfico guardava a largura antiga e vazava para o
# cartão do lado. Cada gráfico na tela é observado e redesenhado na largura da caixa; a mudança
# de tamanho da janela fica de reserva.
GRAFICO_ACOMPANHA_A_CAIXA = """
(function () {
  function redesenhar(grafico) {
    if (window.Plotly && grafico._fullLayout && grafico.getBoundingClientRect().width > 0) {
      window.Plotly.Plots.resize(grafico);
    }
  }
  var vistos = new WeakSet();
  var observador = "ResizeObserver" in window ? new ResizeObserver(function (entradas) {
    entradas.forEach(function (entrada) { redesenhar(entrada.target); });
  }) : null;
  function procurar() {
    if (!observador) return;
    document.querySelectorAll(".js-plotly-plot").forEach(function (grafico) {
      if (vistos.has(grafico)) return;
      vistos.add(grafico);
      observador.observe(grafico);
    });
  }
  new MutationObserver(procurar).observe(document.documentElement, { childList: true, subtree: true });
  var espera = null;
  window.addEventListener("resize", function () {
    clearTimeout(espera);
    espera = setTimeout(function () {
      document.querySelectorAll(".js-plotly-plot").forEach(redesenhar);
    }, 150);
  });
})();
"""
