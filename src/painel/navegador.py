"""O código que roda no navegador: menu móvel, tema e relógio da barra lateral.

Fica em Python, como texto passado ao `clientside_callback`, e não num arquivo
.js em `assets/`: o painel nasceu dentro do maria-langgraph-pp, cujo teste
`test_sem_typescript` não aceita JavaScript no repositório, e um projeto Python
sem arquivo .js é mais simples de manter.
"""

from __future__ import annotations

from painel.componentes.cabecalho import TEMAS
from painel.componentes.menu import EXPANDIR, RECOLHER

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

# #92: o menu recolhido aos símbolos, como no VS Code. O estado fica em <html data-menu="recolhido|cheio">,
# que o CSS lê (de 600 px para cima; no celular vale o botão "Menu" de cima). No computador (1280 px ou
# mais), a escolha fica guardada no navegador; no tablet (600 a 1279 px), o menu começa recolhido, abre
# por cima da tela e volta a recolher ao trocar de tela ou ao tocar no fundo escuro. A conta de qual
# estado vale mora em `window.visorMenu` (NO_CABECALHO_DA_PAGINA), que roda antes da primeira pintura.
RECOLHER_MENU = """
function (_botao, _fundo, _caminho) {
  var origem = window.dash_clientside.callback_context.triggered_id;
  var menu = window.visorMenu;
  var recolhido = menu ? menu.estado(origem) : false;
  var texto = recolhido ? "EXPANDIR" : "RECOLHER";
  return [recolhido ? "false" : "true", texto, texto];
}
"""


# O dcc.Link não marca a tela aberta; a classe "atual" faz esse papel. Desde 02/12 a entrada
# "/" é marcada no item fixo "Todas as aplicações"; o botão da aplicação aberta ("trocar de
# aplicação") não entra aqui e guarda a classe dele, "menu-app", sempre.
MARCAR_TELA_ATUAL = """
function (caminho, ids) {
  // Uma aba (/fluxos/historico) acende a tela de cima (/fluxos), a não ser que tenha item próprio no
  // menu (/versoes/historico, 07/12): aí acende só ela.
  var temItem = ids.some(function (id) { return id.caminho === caminho; });
  return ids.map(function (id) {
    var dentro = !temItem && id.caminho !== "/" && (caminho || "").indexOf(id.caminho + "/") === 0;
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
  // #92: o menu recolhido. Computador: a escolha guardada; tablet: começa recolhido; celular: não se aplica.
  var raiz = document.documentElement;
  var GUARDA = "menu-recolhido";
  function largo() { return window.matchMedia("(min-width: 1280px)").matches; }
  function guardado() { try { return window.localStorage.getItem(GUARDA) === "1"; } catch (e) { return false; } }
  function aplicar(recolhido) { raiz.dataset.menu = recolhido ? "recolhido" : "cheio"; return recolhido; }
  window.visorMenu = {
    // origem: o id do que disparou (o botão, o fundo escuro ou a troca de tela).
    estado: function (origem) {
      if (origem === "menu-recolher") {
        var recolher = raiz.dataset.menu !== "recolhido";
        if (largo()) { try { window.localStorage.setItem(GUARDA, recolher ? "1" : "0"); } catch (e) {} }
        return aplicar(recolher);
      }
      if (origem === "menu-fundo") return aplicar(largo() ? raiz.dataset.menu === "recolhido" : true);
      return aplicar(largo() ? guardado() : true);
    }
  };
  aplicar(largo() ? guardado() : true);
  var eraLargo = largo();
  window.addEventListener("resize", function () {
    fecharSino(false);
    fecharTopo(null, false);
    if (largo() === eraLargo) return;
    eraLargo = largo();
    aplicar(eraLargo ? guardado() : true);
    var botao = document.getElementById("menu-recolher");
    if (botao) {
      var texto = raiz.dataset.menu === "recolhido" ? "EXPANDIR" : "RECOLHER";
      botao.setAttribute("aria-expanded", raiz.dataset.menu === "recolhido" ? "false" : "true");
      botao.setAttribute("aria-label", texto);
      botao.setAttribute("title", texto);
    }
  });
  // O calendário do período (01/12) é um <details>: fecha no X, ao clicar fora dele e com o Esc.
  function fecharCalendarios(menos) {
    document.querySelectorAll("details.periodo-calendario[open]").forEach(function (d) { if (d !== menos) d.removeAttribute("open"); });
  }
  // O sino do menu (14/12) é um <details> com as últimas novidades: fecha ao clicar fora, ao escolher uma
  // novidade ou "Ver todas", com o Esc e quando a janela muda de tamanho. Do tablet para cima, o quadro abre
  // ao lado do menu, na altura do sino; no celular, dentro do menu, embaixo do sino.
  function sino() { return document.getElementById("menu-sino"); }
  // A barra do topo (14/12): o sino e o perfil são <details>; abrir um fecha o outro, e os dois fecham ao clicar
  // fora, ao escolher um link e com o Esc.
  function fecharTopo(menos, focar) {
    var fechou = false;
    document.querySelectorAll(".topo-pop[open]").forEach(function (d) {
      if (d === menos) return;
      d.removeAttribute("open");
      fechou = true;
      if (focar) { var s = d.querySelector("summary"); if (s) s.focus(); }
    });
    return fechou;
  }
  function fecharSino(focar) {
    var s = sino();
    if (!s || !s.open) return false;
    s.removeAttribute("open");
    if (focar) { var resumo = s.querySelector("summary"); if (resumo) resumo.focus(); }
    return true;
  }
  function posicionarSino(s) {
    var painel = s.querySelector(".menu-sino-painel");
    var resumo = s.querySelector("summary");
    if (!painel || !resumo) return;
    var topo = window.matchMedia("(min-width: 600px)").matches ? Math.max(8, Math.min(resumo.getBoundingClientRect().top, window.innerHeight - 260)) : 0;
    painel.style.setProperty("--sino-topo", topo + "px");
  }
  document.addEventListener("click", function (evento) {
    var alvo = evento.target instanceof Element ? evento.target : null;
    if (alvo && alvo.closest(".topo-painel a")) fecharTopo(null, false);
    else fecharTopo(alvo ? alvo.closest(".topo-pop") : null, false);
    var s = sino();
    if (s) {
      // O clique no sino ainda não abriu o quadro (abre depois deste evento): é a hora de pôr na altura certa.
      if (!s.open && alvo && alvo.closest("#menu-sino > summary")) posicionarSino(s);
      else if (s.open && (!alvo || !s.contains(alvo) || alvo.closest(".menu-sino-painel a"))) fecharSino(false);
    }
    if (alvo && alvo.closest(".periodo-mes-fechar")) { fecharCalendarios(null); return; }
    fecharCalendarios(alvo ? alvo.closest("details.periodo-calendario") : null);
  });
  document.addEventListener("keydown", function (evento) {
    if (evento.key !== "Escape") return;
    fecharCalendarios(null);
    if (fecharTopo(null, true)) return;
    if (fecharSino(true)) return;
    var fundo = document.getElementById("menu-fundo");
    // No tablet, o menu aberto por cima da tela também fecha com o Esc (#92).
    var tabletAberto = !largo() && window.matchMedia("(min-width: 600px)").matches && raiz.dataset.menu === "cheio";
    if (fundo && (fundo.classList.contains("aberto") || tabletAberto)) fundo.click();
  });
})();
"""
).replace("LISTA_DE_TEMAS", _LISTA_DE_TEMAS)
NO_CABECALHO_DA_PAGINA = NO_CABECALHO_DA_PAGINA.replace('"EXPANDIR"', f'"{EXPANDIR}"').replace('"RECOLHER"', f'"{RECOLHER}"')
RECOLHER_MENU = RECOLHER_MENU.replace('"EXPANDIR"', f'"{EXPANDIR}"').replace('"RECOLHER"', f'"{RECOLHER}"')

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


# A sessão do Visor no navegador (pedido de 04/12).
# 1. Quem deixa o Visor aberto sem mexer sai da conta depois do limite (login.INATIVIDADE, 30 minutos), em
#    vez de voltar horas depois a uma tela que não responde porque o login acabou. Conta como uso mexer o
#    mouse, clicar, teclar, rolar e tocar; a atualização automática das telas não conta.
# 2. Se a sessão acabou no servidor (o login de 8 horas venceu, ou a máquina reiniciou de manhã), o Dash
#    recebe 401 ao atualizar a tela: em vez de a tela parar, ela volta ao login, na mesma tela.
# O limite e se há login vêm do servidor, no <div id="sessao"> do layout (app.py).
SESSAO = """(function () {
  "use strict";
  var ultimoUso = Date.now();
  var saindo = false;

  function config(nome) {
    var el = document.getElementById("sessao");
    return el ? el.getAttribute("data-" + nome) : null;
  }

  function limiteMs() {
    var s = parseFloat(config("inatividade") || "0");
    return isFinite(s) && s > 0 ? s * 1000 : 0;
  }

  function ir(endereco) {
    if (saindo) return;
    saindo = true;
    window.location.assign(endereco);
  }

  function marcarUso() {
    ultimoUso = Date.now();
  }

  function conferir() {
    var limite = limiteMs();
    if (limite && Date.now() - ultimoUso >= limite) ir("/sair?motivo=inatividade");
  }

  ["mousemove", "mousedown", "keydown", "wheel", "scroll", "touchstart", "pointerdown"].forEach(function (evento) {
    window.addEventListener(evento, marcarUso, { passive: true, capture: true });
  });
  // Numa aba em segundo plano o navegador atrasa os relógios: confere também ao voltar para a aba.
  document.addEventListener("visibilitychange", function () {
    if (!document.hidden) conferir();
  });
  window.setInterval(conferir, 15000);

  var buscar = window.fetch;
  if (typeof buscar === "function") {
    window.fetch = function () {
      return buscar.apply(this, arguments).then(function (resposta) {
        var url = resposta && resposta.url ? resposta.url : "";
        if (resposta && resposta.status === 401 && config("login") === "1" && url.indexOf("/_dash-") !== -1) {
          ir("/login?volta=" + encodeURIComponent(window.location.pathname + window.location.search));
        }
        return resposta;
      });
    };
  }
})();
"""
