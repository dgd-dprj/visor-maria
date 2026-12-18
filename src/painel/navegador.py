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
  document.addEventListener("click", function (evento) {
    var alvo = evento.target instanceof Element ? evento.target : null;
    if (alvo && alvo.closest(".topo-painel a")) fecharTopo(null, false);
    else fecharTopo(alvo ? alvo.closest(".topo-pop") : null, false);
    if (alvo && alvo.closest(".periodo-mes-fechar")) { fecharCalendarios(null); return; }
    fecharCalendarios(alvo ? alvo.closest("details.periodo-calendario") : null);
  });
  document.addEventListener("keydown", function (evento) {
    if (evento.key !== "Escape") return;
    fecharCalendarios(null);
    if (fecharTopo(null, true)) return;
    var fundo = document.getElementById("menu-fundo");
    // No tablet, o menu aberto por cima da tela também fecha com o Esc (#92).
    var tabletAberto = !largo() && window.matchMedia("(min-width: 600px)").matches && raiz.dataset.menu === "cheio";
    if (fundo && (fundo.classList.contains("aberto") || tabletAberto)) fundo.click();
  });
  // Ctrl+B recolhe e abre o menu, como no VS Code: no computador e no tablet, o botão de recolher; no celular,
  // o botão "Menu" de cima (que abre e fecha o menu por cima da tela).
  document.addEventListener("keydown", function (evento) {
    if (!evento.ctrlKey || evento.altKey || evento.shiftKey || evento.metaKey || (evento.key || "").toLowerCase() !== "b") return;
    var alvo = evento.target instanceof Element ? evento.target : null;
    if (alvo && alvo.closest("[contenteditable='true']")) return;
    var botao = document.getElementById("menu-recolher");
    // O menu é position: fixed, então offsetParent é null mesmo aparecendo: vale a caixa de desenho.
    var visivel = botao && botao.getClientRects().length > 0;
    var alternar = visivel ? botao : document.getElementById("menu-botao");
    if (!alternar) return;
    evento.preventDefault();
    alternar.click();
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

# O tour da ajuda desta tela (15/12, pedido da Nicole): o "?" escurece a tela e destaca um quadro por vez, com um balão
# curto (componentes/ajuda.py monta os passos). O quadro é achado pelo título que aparece na tela; quadro que não está à
# vista é pulado. Setas e Esc funcionam; no celular, o balão fica embaixo, na largura toda.
TOUR = """(function () {
  "use strict";
  var t = null;

  function normal(s) { return (s || "").replace(/\\s+/g, " ").trim().toLowerCase(); }
  function visivel(el) {
    var r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== "hidden";
  }
  function acharAlvo(nome) {
    if (!nome) { return null; }
    var raiz = document.getElementById("conteudo") || document.body;
    var alvo = normal(nome), achado = null, i, el, txt;
    var els = raiz.querySelectorAll("h1, h2, h3, h4, legend, dt, th, summary, strong, label, button, p, span, small, figcaption");
    for (i = 0; i < els.length && !achado; i++) {
      el = els[i];
      if (el.children.length <= 3 && normal(el.textContent) === alvo && visivel(el)) { achado = el; }
    }
    for (i = 0; i < els.length && !achado; i++) {
      el = els[i];
      txt = normal(el.textContent);
      if (el.children.length <= 3 && txt.length >= 4 && txt.length <= 120 && (txt.indexOf(alvo) === 0 || alvo.indexOf(txt) === 0) && visivel(el)) { achado = el; }
    }
    if (!achado) { return null; }
    var caixa = achado.closest(".quadro, .indicador, .cartao, article, section, fieldset, table, nav");
    if (caixa && caixa !== raiz && caixa.getBoundingClientRect().height <= window.innerHeight * 0.85) { return caixa; }
    return achado.parentElement && achado.parentElement !== raiz ? achado.parentElement : achado;
  }
  function criar(tag, classe, texto) {
    var el = document.createElement(tag);
    if (classe) { el.className = classe; }
    if (texto) { el.textContent = texto; }
    return el;
  }
  function fechar() {
    if (!t) { return; }
    t.fundo.remove(); t.foco.remove(); t.balao.remove();
    window.removeEventListener("resize", t.posicionar); window.removeEventListener("scroll", t.posicionar, true);
    document.removeEventListener("keydown", t.teclas, true);
    var botao = document.getElementById("topo-ajuda");
    t = null;
    if (botao) { botao.focus(); }
  }
  function posicionar() {
    if (!t) { return; }
    var b = t.balao, celular = window.innerWidth < 600, m = 12;
    // Sem quadro em destaque (abertura e fim), a tela inteira escurece.
    t.fundo.classList.toggle("tour-fundo-escuro", !t.alvo);
    if (!t.alvo) {
      t.foco.style.display = "none";
      b.style.left = celular ? m + "px" : Math.max(m, (window.innerWidth - b.offsetWidth) / 2) + "px";
      b.style.top = celular ? "auto" : Math.max(m, (window.innerHeight - b.offsetHeight) / 2) + "px";
      b.style.bottom = celular ? m + "px" : "auto";
      return;
    }
    var r = t.alvo.getBoundingClientRect(), f = 6;
    t.foco.style.display = "block";
    t.foco.style.left = (r.left - f) + "px"; t.foco.style.top = (r.top - f) + "px";
    t.foco.style.width = (r.width + 2 * f) + "px"; t.foco.style.height = (r.height + 2 * f) + "px";
    if (celular) { b.style.left = m + "px"; b.style.top = "auto"; b.style.bottom = m + "px"; return; }
    var bw = b.offsetWidth, bh = b.offsetHeight, x, y;
    b.style.bottom = "auto";
    if (r.right + 16 + bw <= window.innerWidth - m) { x = r.right + 16; y = r.top; }
    else if (r.left - 16 - bw >= m) { x = r.left - 16 - bw; y = r.top; }
    else if (r.bottom + 16 + bh <= window.innerHeight - m) { x = r.left; y = r.bottom + 16; }
    else { x = r.left; y = r.top - 16 - bh; }
    b.style.left = Math.min(Math.max(m, x), window.innerWidth - bw - m) + "px";
    b.style.top = Math.min(Math.max(m, y), window.innerHeight - bh - m) + "px";
  }
  function mostrar(n) {
    if (!t) { return; }
    t.n = n;
    var p = t.passos[n], b = t.balao;
    t.alvo = acharAlvo(p.alvo);
    b.innerHTML = "";
    var topo = criar("div", "tour-topo");
    topo.appendChild(criar("span", "tour-contador", (n + 1) + " de " + t.passos.length));
    var sair = criar("button", "tour-sair", "\\u00d7");
    sair.type = "button"; sair.title = "Sair do tour"; sair.setAttribute("aria-label", "Sair do tour");
    sair.addEventListener("click", fechar);
    topo.appendChild(sair);
    b.appendChild(topo);
    b.appendChild(criar("h2", "tour-titulo", p.titulo));
    if (p.texto) { b.appendChild(criar("p", "tour-texto", p.texto)); }
    if (p.detalhe) { b.appendChild(criar("p", "tour-detalhe", p.detalhe)); }
    if (p.itens && p.itens.length) {
      var lista = criar("ul", "tour-itens");
      p.itens.forEach(function (i) { lista.appendChild(criar("li", "", i)); });
      b.appendChild(lista);
    }
    if (p.link) {
      var a = criar("a", "tour-guia", "Abrir o Guia do Visor");
      a.href = p.link; a.target = "_blank"; a.rel = "noopener noreferrer";
      b.appendChild(a);
    }
    var pe = criar("div", "tour-pe");
    var voltar = criar("button", "tour-voltar", "Voltar");
    voltar.type = "button"; voltar.disabled = n === 0;
    voltar.addEventListener("click", function () { mostrar(n - 1); });
    var ultimo = n === t.passos.length - 1;
    var proximo = criar("button", "tour-proximo", ultimo ? "Concluir" : "Próximo");
    proximo.type = "button";
    proximo.addEventListener("click", function () { if (ultimo) { fechar(); } else { mostrar(n + 1); } });
    pe.appendChild(voltar); pe.appendChild(proximo);
    b.appendChild(pe);
    if (t.alvo) {
      if (window.innerWidth < 600) {
        // No celular, o quadro sobe para logo abaixo da barra fixa do topo; o balão fica embaixo.
        var barra = document.querySelector(".topo-movel");
        var folga = (barra ? barra.getBoundingClientRect().height : 64) + 16;
        window.scrollBy({ top: t.alvo.getBoundingClientRect().top - folga, behavior: "smooth" });
      } else {
        t.alvo.scrollIntoView({ block: "center", behavior: "smooth" });
      }
      setTimeout(posicionar, 380);
    }
    posicionar();
    proximo.focus({ preventScroll: true });
  }
  function abrir(passos) {
    fechar();
    if (!passos || !passos.length) { return; }
    // Quadro que não está à vista agora (aba fechada, sem dado) é pulado; abertura e fim ficam sempre.
    var vistos = passos.filter(function (p) { return !p.alvo || acharAlvo(p.alvo); });
    t = { passos: vistos, n: 0, alvo: null };
    t.fundo = criar("div", "tour-fundo");
    t.fundo.addEventListener("click", fechar);
    t.foco = criar("div", "tour-foco");
    t.balao = criar("div", "tour-balao");
    t.balao.setAttribute("role", "dialog"); t.balao.setAttribute("aria-live", "polite");
    t.balao.setAttribute("aria-label", "Ajuda desta tela");
    document.body.appendChild(t.fundo); document.body.appendChild(t.foco); document.body.appendChild(t.balao);
    t.posicionar = posicionar;
    t.teclas = function (e) {
      if (!t) { return; }
      if (e.key === "Escape") { e.preventDefault(); fechar(); }
      else if (e.key === "ArrowRight" && t.n < t.passos.length - 1) { e.preventDefault(); mostrar(t.n + 1); }
      else if (e.key === "ArrowLeft" && t.n > 0) { e.preventDefault(); mostrar(t.n - 1); }
    };
    window.addEventListener("resize", posicionar); window.addEventListener("scroll", posicionar, true);
    document.addEventListener("keydown", t.teclas, true);
    mostrar(0);
  }
  window.visorTour = { abrir: abrir, fechar: fechar };
  // Trocar de tela fecha o tour.
  window.addEventListener("popstate", fechar);
})();
"""

# Hover card no estilo do shadcn/ui (18/12): com o menu recolhido, passar o mouse (ou o foco do teclado) num símbolo
# mostra o nome que ficou oculto. O menu rola e corta o que passa da borda, então o cartão é um elemento fixo no
# <body>, e não um filho do item. O nome já é lido pelo leitor de tela (fica só fora da vista), por isso o cartão é aria-hidden.
CARTAO_DO_MENU = """(function () {
  "use strict";
  var ALVOS = ".menu-item, .visao-opcao, .menu-recolher";
  var ABRE = 150, FECHA = 100;
  var cartao = null, atual = null, esperaAbrir = null, esperaFechar = null;

  function recolhido() {
    var menu = document.getElementById("menu");
    return !!menu && menu.getBoundingClientRect().width < 120;
  }
  function nomeDe(alvo) {
    var r = alvo.querySelector(".menu-item-rotulo, .visao-rotulo");
    var texto = r ? r.textContent : (alvo.getAttribute("aria-label") || alvo.getAttribute("data-titulo-cartao") || alvo.getAttribute("title") || "");
    return (texto || "").replace(/\\s+/g, " ").trim();
  }
  function fechar() {
    clearTimeout(esperaAbrir);
    clearTimeout(esperaFechar);
    if (cartao) { cartao.setAttribute("data-estado", "fechado"); cartao.hidden = true; }
    if (atual) {
      var guardado = atual.getAttribute("data-titulo-cartao");
      if (guardado !== null) { atual.setAttribute("title", guardado); atual.removeAttribute("data-titulo-cartao"); }
    }
    atual = null;
  }
  function abrir(alvo) {
    // O botão de recolher/expandir mostra o cartão nos dois estados ("Recolher menu" / "Expandir menu").
    if (!recolhido() && !alvo.classList.contains("menu-recolher")) { return; }
    var nome = nomeDe(alvo);
    if (!nome) { return; }
    if (atual && atual !== alvo) { fechar(); }
    atual = alvo;
    // O title do navegador mostraria o mesmo nome por cima do cartão: sai enquanto o cartão está aberto.
    if (alvo.hasAttribute("title")) { alvo.setAttribute("data-titulo-cartao", alvo.getAttribute("title")); alvo.removeAttribute("title"); }
    if (!cartao) {
      cartao = document.createElement("div");
      cartao.className = "cartao-menu";
      cartao.setAttribute("aria-hidden", "true");
      document.body.appendChild(cartao);
    }
    cartao.textContent = nome;
    cartao.hidden = false;
    var r = alvo.getBoundingClientRect();
    cartao.style.left = Math.round(r.right + 10) + "px";
    cartao.style.top = Math.round(r.top + r.height / 2) + "px";
    cartao.setAttribute("data-estado", "aberto");
  }
  function entrou(e) {
    var alvo = e.target.closest ? e.target.closest(ALVOS) : null;
    if (!alvo || !alvo.closest("#menu")) { return; }
    clearTimeout(esperaFechar);
    if (atual === alvo) { return; }
    clearTimeout(esperaAbrir);
    esperaAbrir = setTimeout(function () { abrir(alvo); }, atual ? 0 : ABRE);
  }
  function saiu(e) {
    var alvo = e.target.closest ? e.target.closest(ALVOS) : null;
    if (!alvo || !alvo.closest("#menu")) { return; }
    if (e.relatedTarget && alvo.contains(e.relatedTarget)) { return; }
    clearTimeout(esperaAbrir);
    esperaFechar = setTimeout(fechar, FECHA);
  }
  document.addEventListener("mouseover", entrou);
  document.addEventListener("mouseout", saiu);
  document.addEventListener("focusin", entrou);
  document.addEventListener("focusout", saiu);
  document.addEventListener("click", fechar, true);
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") { fechar(); } });
  window.addEventListener("scroll", fechar, true);
  window.addEventListener("resize", fechar);
})();
"""


# O clique no "?" abre o tour com os passos da tela aberta; o título do botão não muda.
ABRIR_TOUR = """function (n, passos) {
  if (n && window.visorTour) { window.visorTour.abrir(passos); }
  return window.dash_clientside.no_update;
}"""
