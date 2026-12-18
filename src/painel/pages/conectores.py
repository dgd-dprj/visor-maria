"""Tela Conectores de IA (Técnica), como no canvas (ConectoresIA.dc.html, 03/12): o servidor MCP do
Visor, as ferramentas que a IA pode chamar, os padrões da equipe para IA, o plugin do Visor, as
regras de segurança, as IAs conectadas e as últimas chamadas.

O que vem dos dados: o endereço do conector (o do Visor publicado; na máquina, o dela), as
ferramentas (ferramentas_ia.py, 15), quais estão desligadas (conector_ia.Desligadas), as chamadas
de cada uma no período e as últimas chamadas (o log do Visor, `ia_chamada`), e as IAs conectadas (a
primeira chamada de cada programa que o log ainda guarda). O resto é o texto do desenho.

Decisões: a coluna IA mostra o programa (Claude Code, Claude), porque o Visor não sabe o modelo; as
chamadas de antes de o log guardar o programa aparecem como Claude, porque só o Claude entrava. Só a
Técnica liga e desliga uma ferramenta; a mudança vale na hora para todas as IAs e vai para o log
(03/12). "Quem" e "conectada por" mostram o nome de quem chamou, ou o email quando o login da IA
ainda não trazia o nome; o log guarda os dois desde 04/12. As chamadas de antes, sem pessoa, só
aparecem enquanto não há nenhuma com pessoa, com o papel ("alguém da Gestão"), para a lista não
ficar vazia com chamada real (04/12). O quadro do plugin ensina, para o Claude no site, no
aplicativo e no Claude Code (terminal), os dois caminhos: só o conector (com o endereço para copiar)
e o plugin inteiro (pelo marketplace ou pelo terminal), com os menus do Claude como aparecem
(pedidos de 04/12). Só o Claude aparece: o login do conector só aceita a volta do Claude e do Claude
Code, e o Codex e o Gemini nunca foram testados (04/12).

O que se clica, só nesta tela: o papel da tabela, onde instalar e o sistema do plugin (servidor), a
chave de cada ferramenta (servidor, grava o parâmetro) e os botões Copiar (no navegador).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, NamedTuple

import dash
import flask
from dash import ALL, Input, Output, State, callback, clientside_callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import conector_ia, ferramentas_ia, login, periodo
from painel.componentes import abas_dos_fluxos
from painel.componentes.blocos import aria, icone, lista_de_fontes, nota_de_fonte
from painel.componentes.cabecalho import registrar_calendario
from painel.componentes.formato import MESES, numero, sem_hifen
from painel.dados import fontes, obter_fonte
from painel.dados.modelo import FUSO, AcessoNoDia, ChamadaDaIA, ChamadasDaIA, Estado, Leitura
from painel.dados.telas import ler_ja

dash.register_page(__name__, path="/conectores", name="Conectores de IA", order=8, title="Conectores de IA · Visor Maria")

ID_DO_PERIODO = "cia-periodo"
registrar_calendario(ID_DO_PERIODO)
CLIQUE = "cia-clique"
CHAVE = "cia-chave"
COPIAR = "cia-copiar"

APRESENTACAO = (
    "Ligue o Claude aos dados do Visor, decida quais ferramentas ele pode chamar e use os mesmos padrões da equipe "
    "em qualquer máquina. A IA só lê números agregados, com o mesmo login e o mesmo papel de quem pergunta."
)

# O que cada ferramenta devolve, nas palavras e na ordem do canvas.
NA_TELA = {
    "resumo_do_dia": "conversas, resolvidas, atendimento humano e tempo de resposta",
    "resultados_dos_fluxos": "procura e resultado de cada fluxo",
    "motivos_do_atendimento_humano": "quantas foram e por qual motivo",
    "custos": "gasto do mês, previsão e por serviço",
    "historico_dos_fluxos": "conversas por dia e como terminaram",
    "credencial_do_verde": "validade, última consulta aceita, recusas",
    "o_que_esta_no_ar": "ambientes, versões, segredos (só datas)",
    "alertas_ativos": "o que está disparado e desde quando",
    "erros_da_ia": "falhas e tempo de resposta do modelo, por dia",
    "publicacoes": "o que subiu em cada ambiente, quando e por qual pedido",
    "mudancas_e_acessos": "o que mudou e quem entrou no Visor (sem email)",
    "alarmes_da_infra": "alarmes da AWS e o histórico de cada um",
    "avisos_enviados": "os avisos do Telegram e do email, por tipo",
    "prazos": "credenciais, tokens e segredos que vencem ou venceram",
    "guia_do_visor": "como usar cada tela, em três níveis: simples, estagiário e sênior",
}
PAPEIS = (("todas", "Todas"), (ferramentas_ia.GESTAO, "Gestão"), (ferramentas_ia.TECNICA, "Técnica"))

# O programa da IA (o clientInfo.name do initialize), como aparece: (na tabela, na lista, por onde).
PROGRAMAS = {
    "claude-code": ("Claude Code", "Claude Code", "pelo plugin do Visor ou pelo MCP, no terminal"),
    "claude-ai": ("Claude", "Claude (Anthropic)", "pelo conector personalizado, no Claude"),
    # As chamadas de antes de 03/12, sem o programa no log: Claude Code ou o Claude no site.
    fontes.PROGRAMA_DAS_ANTIGAS: ("Claude", "Claude (Anthropic)", "pelo Claude Code ou pelo conector no Claude"),
}
# Como cada chamada terminou (conector_ia.chamar): o texto e o tom.
RESULTADOS = {
    "ok": ("respondida", "bom"),
    "sem_leitura": ("sem leitura", "atencao"),
    "argumento": ("argumento inválido", "atencao"),
    "recusada_papel": ("recusada: papel de gestão", "ruim"),
    "desligada": ("recusada: ferramenta desligada", "ruim"),
    "limite": ("recusada: limite por minuto", "ruim"),
    "erro": ("erro ao ler", "ruim"),
}

# Os padrões que a equipe já usa na Maria (pasta .claude do repositório e documentos na raiz), como no canvas.
PADROES = (
    (
        "Skills",
        (
            ("padroes-branch", "como nomear e abrir cada branch"),
            ("padroes-commits", "como escrever cada commit"),
            ("padroes-issues", "como abrir uma issue completa"),
            ("padroes-pull-request", "como descrever e abrir cada pedido"),
        ),
    ),
    ("Agentes", (("code-reviewer", "revisa o código antes do pedido"), ("diagram-specialist", "desenha os diagramas da documentação"))),
    ("Comandos", (("/release", "prepara a promoção para a produção"),)),
    (
        "Proteções automáticas",
        (("block-secrets", "impede que um segredo vá para o código"), ("typecheck-after-edit", "confere os tipos depois de cada edição")),
    ),
    (
        "Documentos e modelos",
        (
            ("CLAUDE.md", "as regras da aplicação que a IA lê primeiro"),
            ("CONTRIBUTING.md", "como contribuir com o código"),
            ("bug.yml", "o modelo de issue para relatar um defeito"),
        ),
    ),
)
PLUGIN = (
    ("Memória", "as decisões e o contexto da equipe, para a IA não perguntar de novo o que já foi decidido"),
    ("Design", "a paleta, as fontes, os componentes e as telas do canvas do Visor"),
    ("Estrutura", "como montar uma tela: cabeçalho, filtros, quadros, regras de texto e testes de tamanho"),
    ("Padrões de código", "as skills de branch, commit, issue e pedido, e as proteções automáticas"),
    ("Conexão", "o servidor MCP do Visor, para a IA ler os números com o login de quem usa"),
)
REPO = "https://github.com/dgd-dprj/visor-plugin"
PORTA_DO_CLAUDE_CODE = 47821  # var.porta_do_claude_code em infra/painel/conector_ia.tf
SISTEMAS = (("windows", "Windows"), ("mac", "Mac"), ("linux", "Linux"))
DIRETO = "claude plugin marketplace add dgd-dprj/visor-plugin\nclaude plugin install visor@visor-marketplace"
# O menu Adicionar da aba Conectores do Claude, como aparece (04/12); a opção certa fica marcada.
MENU_DO_CLAUDE = (
    "Fazer upload de plugin",
    "Adicionar conector personalizado",
    "Criar um plugin",
    "Criar com o Claude",
    "Adicionar marketplace",
)
OPCAO_DO_CONECTOR = "Adicionar conector personalizado"
OPCAO_DO_MARKETPLACE = "Adicionar marketplace"
# A janela Adicionar marketplace do Claude, como aparece (04/12).
JANELA_DO_MARKETPLACE = ("Explorar fontes da Anthropic", "Adicionar de um repositório")
OPCAO_DO_REPOSITORIO = "Adicionar de um repositório"
REPO_CURTO = "dgd-dprj/visor-plugin"
# Onde instalar o plugin: o Claude no site e no aplicativo têm o mesmo menu; o Claude Code é pelo terminal.
ONDE_INSTALAR = (("site", "Claude no site"), ("aplicativo", "Claude no aplicativo"), ("terminal", "Claude Code (terminal)"))
SKILLS_DO_PLUGIN = ("memoria-da-equipe", "visor-design", "padroes-branch", "padroes-commits", "padroes-issues", "padroes-pull-request")
TUDO_DO_PLUGIN = (
    *(("SKILL", s) for s in SKILLS_DO_PLUGIN),
    ("AGENTE", "code-reviewer"),
    ("AGENTE", "diagram-specialist"),
    ("COMANDO", "/visor:release"),
    ("PROTEÇÃO", "block-secrets"),
    ("PROTEÇÃO", "typecheck-after-edit"),
)
REGRAS = (
    "Só números agregados. Nenhuma ferramenta devolve texto de conversa, telefone, nome ou documento.",
    "O papel de quem pergunta vale para a IA: gestão não chama ferramentas técnicas.",
    "Toda chamada fica registrada: qual IA, quem, quando e qual ferramenta.",
    f"Limite de {conector_ia.LIMITE_POR_MINUTO} chamadas por minuto por pessoa.",
)

SO_A_TECNICA = "Só a equipe técnica liga e desliga as ferramentas."
SO_NESTA_MAQUINA = (
    "Este é o endereço do Visor publicado. O desta máquina (no quadro do servidor) não serve no Claude, "
    "que se conecta pelos servidores da Anthropic e só aceita https."
)
SEM_CHAMADA = f"Nenhuma chamada da IA nos últimos {fontes.DIAS_DO_REGISTRO} dias."
# Só chamadas de antes de 04/12, quando o log guardava o papel e não a pessoa: aparecem com o papel.
SO_ANTIGAS = (
    "Ainda não há chamada com o nome de quem chamou: estas são de antes de 04/12, quando o registro guardava só o papel. "
    "A próxima chamada já aparece com o nome."
)
NAO_GRAVOU = "Não deu para gravar a mudança agora, e nada mudou. Se continuar, falta a permissão do Visor no Terraform."


# ── O que se escolheu ────────────────────────────────────────────────────────


class Escolha(NamedTuple):
    papel: str = "todas"
    so: str = "windows"
    onde: str = "site"

    @staticmethod
    def de(guardado: Any) -> Escolha:
        if not isinstance(guardado, dict):
            return Escolha()
        papel, so, onde = guardado.get("papel"), guardado.get("so"), guardado.get("onde")
        return Escolha(
            papel if papel in dict(PAPEIS) else "todas",
            so if so in dict(SISTEMAS) else "windows",
            onde if onde in dict(ONDE_INSTALAR) else "site",
        )


def proxima(atual: Escolha, gatilho: Any) -> Escolha:
    if not isinstance(gatilho, dict):
        return atual
    o, v = gatilho.get("o"), str(gatilho.get("v", ""))
    if o == "papel" and v in dict(PAPEIS):
        return atual._replace(papel=v)
    if o == "so" and v in dict(SISTEMAS):
        return atual._replace(so=v)
    if o == "onde" and v in dict(ONDE_INSTALAR):
        return atual._replace(onde=v)
    return atual


# ── As leituras ──────────────────────────────────────────────────────────────


class Leituras(NamedTuple):
    agora: datetime
    periodo: periodo.Periodo
    acessos: Leitura[list[AcessoNoDia]]
    chamadas: Leitura[ChamadasDaIA]
    desligadas: frozenset[str]
    endereco: str | None
    com_login: bool

    def todas(self) -> list[Leitura[Any]]:
        return [self.acessos, self.chamadas]


def ler(escolha: str | None, data: str | None, mes: str | None) -> Leituras:
    agora = datetime.now(FUSO)
    p = periodo.montar(escolha or periodo.Escolha.SETE_DIAS, data, agora, mes)
    fonte = obter_fonte()
    acessos, chamadas = ler_ja(fonte.acessos), ler_ja(fonte.chamadas_da_ia)
    endereco = conector_ia.endereco_do_conector(flask.request.host_url if flask.has_request_context() else "http://127.0.0.1:8050")
    return Leituras(
        agora,
        p,
        acessos.result(),
        chamadas.result(),
        conector_ia.desligadas().agora(),
        endereco,
        login.modo_do_login() == "cognito",
    )


# ── As contas ────────────────────────────────────────────────────────────────


def _dias_guardados(dados: Leituras) -> list[date]:
    primeiro = fontes.primeiro_dia_nos_logs(dados.agora)
    return [d for d in dados.periodo.dias if d >= primeiro]


def chamadas_por_ferramenta(dados: Leituras) -> dict[str, int] | None:
    """As chamadas de cada ferramenta no período; None sem a leitura do log, ou com o período todo fora dele."""
    dias = set(_dias_guardados(dados))
    if dados.acessos.estado is Estado.INDISPONIVEL or not dias:
        return None
    contagem = dict.fromkeys(ferramentas_ia.FERRAMENTAS, 0)
    for a in dados.acessos.valor or []:
        nome = a.detalhe.split(":", 1)[0]
        if a.evento == "ia_chamada" and a.dia in dias and nome in contagem:
            contagem[nome] += a.vezes
    return contagem


def rotulo_das_chamadas(p: periodo.Periodo) -> str:
    """O título da coluna: "Chamadas, 7 dias", "Chamadas, hoje", "Chamadas, novembro", "Chamadas, 01/12"."""
    if p.escolha in (periodo.Escolha.SETE_DIAS, periodo.Escolha.QUINZE_DIAS, periodo.Escolha.TRINTA_DIAS):
        return f"Chamadas, {len(p.dias)} dias"
    if p.escolha is periodo.Escolha.MES:
        return f"Chamadas, {MESES[p.primeiro_dia.month - 1]}"
    return "Chamadas, hoje" if p.termina_hoje else f"Chamadas, {p.ultimo_dia:%d/%m}"


def nome_do_programa(programa: str, *, na_lista: bool = False) -> str | None:
    """Como o programa aparece; None quando não se sabe (chamada antiga, ou a IA não disse o nome)."""
    if not programa or programa == conector_ia.SEM_PROGRAMA:
        return None
    if programa in PROGRAMAS:
        return PROGRAMAS[programa][1 if na_lista else 0]
    texto = sem_hifen(programa).strip()
    return texto[:1].upper() + texto[1:] if texto else None


# ── Peças comuns ─────────────────────────────────────────────────────────────


def _falta(texto: str) -> html.Span:
    return html.Span(texto, className="cia-falta")


def _secao(dados: Leituras, leituras: list[Leitura[Any]], filhos: list[Any], classe: str, rotulo: str) -> html.Section:
    """Um quadro da tela, com a fonte e a hora da leitura no pé (escondido nas telas do desenho)."""
    pe = [html.Footer(nota_de_fonte(leituras, dados.agora), className="quadro-pe")] if leituras else []
    return html.Section([*filhos, *pe], className=f"quadro {classe}", **aria(label=rotulo))


def _botao(o: str, v: str, filhos: Any, classe: str, escolhido: bool) -> html.Button:
    return html.Button(
        filhos,
        id={"tipo": CLIQUE, "o": o, "v": v},
        n_clicks=0,
        className=classe + (" escolhido" if escolhido else ""),
        **aria(pressed="true" if escolhido else "false"),
    )


def _copiar(chave: str, texto: str, classe: str, rotulo: str) -> html.Button:
    return html.Button("Copiar", id={"tipo": COPIAR, "k": chave}, value=texto, n_clicks=0, className=classe, **aria(label=rotulo))


# ── O servidor e como conectar ───────────────────────────────────────────────


def _no_claude_code(endereco: str | None) -> html.Div:
    """Só o conector, direto no Claude Code, no quadro do plugin: o comando com o endereço e o login pelo /mcp."""
    pecas: list[Any] = [html.Span("SÓ O CONECTOR: JÁ FUNCIONA HOJE", className="cia-rotulo cia-rotulo-claro")]
    if endereco:
        pecas += [
            html.Span(
                "Cole no terminal. Depois, no Claude Code, digite /mcp, escolha visor e entre com a conta Google.",
                className="cia-onde",
            ),
            _comando("claude-code", comando_do_claude_code(endereco), "cia-copiar-ouro", "Copiar o comando do Claude Code"),
        ]
    else:
        pecas.append(html.Code(_falta("[comando com o endereço do Visor]"), className="cia-comando"))
    return html.Div(pecas, className="cia-bloco cia-so-o-conector")


def _figura_do_menu(opcoes: tuple[str, ...], certa: str, rotulo: str) -> html.Ul:
    """A figura de um menu do Claude, como aparece lá, com a opção certa marcada. Não se clica: só mostra onde ir."""
    return html.Ul(
        [
            html.Li(
                [o, html.Span("← esta", className="cia-menu-seta")] if o == certa else o,
                className="cia-menu-item" + (" cia-menu-certo" if o == certa else ""),
            )
            for o in opcoes
        ],
        className="cia-menu",
        **aria(label=rotulo),
    )


def _passos(passos: tuple[list[Any], ...], classe: str = "") -> html.Ol:
    return html.Ol(
        [html.Li([html.Span(str(i), className="cia-passo-n"), html.Div(t)], className="cia-passo") for i, t in enumerate(passos, 1)],
        className=f"cia-passos {classe}".strip(),
    )


def _servidor(dados: Leituras) -> html.Section:
    selos = [html.Span("Ligado", className="cia-selo cia-selo-ligado") if dados.endereco else _falta("[situação]")]
    selos.append(html.Span("Login Google" if dados.com_login else "Sem login nesta máquina", className="cia-selo cia-selo-login"))
    if dados.endereco:
        endereco: list[Any] = [html.Code(dados.endereco, className="cia-endereco"), _copiar("endereco", dados.endereco, "cia-copiar-claro", "Copiar endereço")]
    else:
        endereco = [html.Code(_falta("[endereço do Visor]/mcp"), className="cia-endereco")]
    escuro = html.Div(
        [
            html.Div(
                [
                    html.Div(
                        [
                            html.Span(icone("elo"), className="cia-servidor-icone"),
                            html.Div(
                                [
                                    html.Strong("Servidor MCP do Visor"),
                                    html.Span("o padrão aberto que o Claude usa para conectores"),
                                ],
                                className="cia-servidor-nome",
                            ),
                        ],
                        className="cia-servidor-titulo",
                    ),
                    html.Div(selos, className="cia-selos"),
                ],
                className="cia-servidor-topo",
            ),
            html.Dl(
                [
                    html.Dt("Endereço"),
                    html.Dd(endereco, className="cia-dd-endereco"),
                    html.Dt("Como entra"),
                    html.Dd("o mesmo login do Visor, pela conta Google e a lista de emails"),
                    html.Dt("O que pode"),
                    html.Dd("só ler; nenhuma ferramenta muda, apaga ou publica nada"),
                ],
                className="cia-servidor-dados",
            ),
        ],
        className="cia-servidor",
    )
    return html.Section([escuro], className="cia-par", **aria(label="Servidor MCP"))


def _abrir_o_claude(onde: str, aba: str) -> list[Any]:
    """O primeiro passo no Claude: o site e o aplicativo têm a mesma página Personalizar."""
    if onde == "site":
        return ["Entre em ", html.Strong("claude.ai"), ", abra ", html.Strong("Personalizar"), " e clique na aba ", html.Strong(aba), "."]
    return ["Abra o aplicativo do Claude no computador, vá em ", html.Strong("Personalizar"), " e clique na aba ", html.Strong(aba), "."]


def endereco_no_claude(endereco: str | None) -> str:
    """O endereço que se cola no Claude do site ou do aplicativo: o deste Visor, se for https; senão (o Visor na
    máquina, ou sem a configuração do login), o do Visor publicado, o único que o Claude alcança."""
    if endereco and endereco.startswith("https://"):
        return endereco
    return f"{conector_ia.ENDERECO_PUBLICADO}{conector_ia.ENDERECO}"


def _conector_no_claude(onde: str, endereco: str | None) -> html.Div:
    """Só o conector, no Claude do site ou do aplicativo: Adicionar conector personalizado, com o endereço do Visor."""
    no_claude = endereco_no_claude(endereco)
    url: list[Any] = [_comando("endereco-conector", no_claude, "cia-copiar-ouro", "Copiar o endereço do conector")]
    if no_claude != endereco:
        # O Visor rodando na máquina: o Claude no site e no aplicativo só aceita https e não alcança a máquina.
        url.append(html.Span(SO_NESTA_MAQUINA, className="cia-aviso-escuro"))
    passos: tuple[list[Any], ...] = (
        _abrir_o_claude(onde, "Conectores"),
        [
            "Clique em ",
            html.Strong("Adicionar"),
            " e escolha ",
            html.Strong(OPCAO_DO_CONECTOR),
            ":",
            _figura_do_menu(MENU_DO_CLAUDE, OPCAO_DO_CONECTOR, "O menu Adicionar, no Claude"),
        ],
        ["Em ", html.Strong("URL do servidor"), ", cole este endereço. Se pedir um nome, escreva ", html.Strong("Visor Maria"), ".", *url],
        [
            "Clique em ",
            html.Strong("Adicionar"),
            ". Depois, no Visor Maria, clique em ",
            html.Strong("Conectar"),
            " e entre com a conta Google que está na lista do Visor.",
        ],
        [
            "Numa conversa, clique no botão +, vá em Conectores e ligue a chave do Visor Maria. Pergunte, por exemplo: quantas conversas "
            "teve hoje? Ou peça uma tabela, um gráfico ou um diagrama: faça um gráfico das conversas dos últimos 7 dias. Na primeira vez, "
            "clique em Permitir sempre."
        ],
    )
    return html.Div(
        [
            html.Span("SÓ O CONECTOR: JÁ FUNCIONA HOJE", className="cia-rotulo cia-rotulo-claro"),
            _passos(passos, "cia-passos-escuro"),
            html.Span(
                "Num plano de equipe, quem administra a organização adiciona o conector uma vez; depois, cada pessoa só clica em Conectar.",
                className="cia-nota-escura",
            ),
        ],
        className="cia-bloco cia-so-o-conector",
    )


# ── As ferramentas ───────────────────────────────────────────────────────────


def _quebra_no_sublinhado(nome: str) -> list[Any]:
    """O nome da ferramenta, que numa tela estreita só quebra depois de um sublinhado, nunca no meio da palavra."""
    partes = nome.split("_")
    pecas: list[Any] = []
    for i, parte in enumerate(partes):
        pecas.append(parte if i == len(partes) - 1 else parte + "_")
        if i < len(partes) - 1:
            pecas.append(html.Wbr())
    return pecas


def _linha(dados: Leituras, nome: str, contagem: dict[str, int] | None) -> html.Tr:
    f = ferramentas_ia.FERRAMENTAS[nome]
    ligada = nome not in dados.desligadas
    papel = ferramentas_ia.NOME_DO_PAPEL[f.papel]
    return html.Tr(
        [
            html.Td(html.Code(_quebra_no_sublinhado(nome))),
            html.Td(NA_TELA.get(nome, f.descricao), className="cia-desc"),
            html.Td(html.Span(papel, className=f"cia-papel cia-papel-{f.papel}")),
            html.Td(_falta("[n]") if contagem is None else numero(contagem[nome]), className="cia-num"),
            html.Td(
                html.Button(
                    html.Span(className="cia-chave-bola"),
                    id={"tipo": CHAVE, "f": nome, "liga": "nao" if ligada else "sim"},
                    n_clicks=0,
                    className="cia-chave" + (" ligada" if ligada else ""),
                    **aria(pressed="true" if ligada else "false", label=("Desligar " if ligada else "Ligar ") + nome),
                ),
                className="cia-centro",
            ),
        ],
        className="" if ligada else "cia-desligada",
    )


def _ferramentas(dados: Leituras, escolha: Escolha, aviso: str) -> html.Section:
    ordem = [n for n in NA_TELA if n in ferramentas_ia.FERRAMENTAS] + [n for n in ferramentas_ia.FERRAMENTAS if n not in NA_TELA]
    ligadas = sum(1 for n in ordem if n not in dados.desligadas)
    visiveis = [n for n in ordem if escolha.papel == "todas" or ferramentas_ia.FERRAMENTAS[n].papel == escolha.papel]
    contagem = chamadas_por_ferramenta(dados)
    topo = html.Div(
        [
            html.Div(
                [
                    html.H2("Ferramentas que a IA pode chamar"),
                    html.Span(f"{ligadas} de {len(ordem)} ligadas · a equipe técnica liga e desliga cada uma", className="cia-sub"),
                ]
            ),
            html.Div(
                [_botao("papel", k, nome, "cia-chip", k == escolha.papel) for k, nome in PAPEIS], className="cia-chips", role="group", **aria(label="Papel")
            ),
        ],
        className="cia-quadro-topo",
    )
    cabeca = html.Thead(
        html.Tr(
            [
                html.Th("Ferramenta"),
                html.Th("O que devolve"),
                html.Th("Papel mínimo"),
                html.Th(rotulo_das_chamadas(dados.periodo), className="cia-num"),
                html.Th("Ligada", className="cia-centro"),
            ]
        )
    )
    tabela = html.Div(
        html.Table([cabeca, html.Tbody([_linha(dados, n, contagem) for n in visiveis])], className="cia-tabela cia-tabela-ferramentas"), className="cia-rolagem"
    )
    pecas: list[Any] = [topo, tabela]
    if aviso:
        pecas.append(html.P(aviso, className="cia-aviso", role="status"))
    pecas.append(
        html.Span(
            "Desligar uma ferramenta vale na hora para todas as IAs conectadas. Ligar e desligar fica registrado em Acessos e mudanças.",
            className="cia-nota",
        )
    )
    return _secao(dados, [dados.acessos], pecas, "cia-quadro", "Ferramentas")


# ── Padrões da equipe e plugin ───────────────────────────────────────────────


def _padroes() -> html.Section:
    grupos = [
        html.Div(
            [
                html.Div([html.Span(grupo, className="cia-grupo-nome"), html.Span(str(len(itens)), className="cia-grupo-n")], className="cia-grupo-topo"),
                html.Ul([html.Li([html.Code(nome), html.Span(texto)], className="cia-grupo-item") for nome, texto in itens], className="cia-grupo-itens"),
            ],
            className="cia-grupo",
        )
        for grupo, itens in PADROES
    ]
    return html.Section(
        [
            html.Div(
                [
                    html.Div(
                        [
                            html.H2("Padrões da equipe para IA"),
                            html.Span("o que o Claude segue quando mexe no código: igual para todo mundo, em qualquer máquina", className="cia-sub"),
                        ]
                    ),
                    html.Code("maria-langgraph-pp/.claude", className="cia-pasta"),
                ],
                className="cia-quadro-topo cia-topo-base",
            ),
            html.Div(grupos, className="cia-grupos"),
            html.Div(
                [
                    html.Div(
                        [
                            html.Span("PARA USAR NA SUA MÁQUINA", className="cia-rotulo cia-rotulo-ouro"),
                            html.Ol(
                                [
                                    html.Li("Baixe o repositório da aplicação (git clone)."),
                                    html.Li("Abra o Claude Code na pasta: ele lê a pasta .claude sozinho."),
                                    html.Li("Para usar as mesmas skills em outro projeto, instale o plugin do Visor (abaixo)."),
                                ],
                                className="cia-usar-passos",
                            ),
                        ],
                        className="cia-usar",
                    ),
                    html.Div(
                        [
                            html.Span("FALTA NAS OUTRAS APLICAÇÕES", className="cia-rotulo cia-rotulo-atencao"),
                            html.Span("Só a Maria tem esses padrões hoje. O Visor e as outras aplicações recebem os mesmos pelo plugin."),
                        ],
                        className="cia-falta-nas-outras",
                    ),
                ],
                className="cia-padroes-pe",
            ),
        ],
        className="cia-quadro",
        **aria(label="Padrões da equipe"),
    )


def comando_do_claude_code(endereco: str) -> str:
    """O conector direto no Claude Code, para todos os projetos. A porta da volta do login é fixa: o Cognito só aceita
    a que o Terraform cadastrou (infra/painel/conector_ia.tf, a mesma do plugin do Visor)."""
    return f"claude mcp add --transport http --callback-port {PORTA_DO_CLAUDE_CODE} --scope user visor {endereco}"


def comando(so: str) -> str:
    if so == "windows":
        return f"git clone {REPO}; .\\visor-plugin\\install.ps1 -Ia claude"
    return f"git clone {REPO} && ./visor-plugin/install.sh claude"


def _comando(chave: str, texto: str, classe_do_botao: str, rotulo: str) -> html.Div:
    return html.Div([html.Code(texto, className="cia-comando"), _copiar(chave, texto, classe_do_botao, rotulo)], className="cia-comando-linha")


def _plugin_no_claude(onde: str, endereco: str | None) -> list[Any]:
    """O plugin no Claude do site ou do aplicativo: os dois têm o mesmo menu Adicionar e a mesma janela do marketplace."""
    passos: tuple[list[Any], ...] = (
        _abrir_o_claude(onde, "Todos"),
        [
            "Clique em ",
            html.Strong("Adicionar"),
            " e escolha ",
            html.Strong(OPCAO_DO_MARKETPLACE),
            ":",
            _figura_do_menu(MENU_DO_CLAUDE, OPCAO_DO_MARKETPLACE, "O menu Adicionar, no Claude"),
        ],
        [
            "Na janela, escolha ",
            html.Strong(OPCAO_DO_REPOSITORIO),
            ":",
            _figura_do_menu(JANELA_DO_MARKETPLACE, OPCAO_DO_REPOSITORIO, "A janela Adicionar marketplace, no Claude"),
        ],
        [
            "Em URL, cole o repositório do plugin (não o endereço do conector) e clique em ",
            html.Strong("Sincronizar"),
            ":",
            _comando("repositorio", REPO_CURTO, "cia-copiar-ouro", "Copiar o repositório do plugin"),
        ],
        ["Na lista do marketplace ", html.Code("visor-marketplace", className="cia-nome-tecnico"), ", abra o plugin ", html.Strong("visor"), " e instale."],
        ["Se o Visor Maria não aparecer nos Conectores, adicione só o conector, pelos passos acima."],
    )
    return [
        _conector_no_claude(onde, endereco),
        html.Div(
            [
                html.Span("O PLUGIN INTEIRO: CONECTOR E PADRÕES DA EQUIPE", className="cia-rotulo cia-rotulo-claro"),
                _passos(passos, "cia-passos-escuro"),
                html.Span(
                    "Os passos do plugin valem depois que o repositório for publicado no GitHub. No site e no aplicativo, o menu é o mesmo.",
                    className="cia-nota-escura",
                ),
            ],
            className="cia-bloco",
        ),
    ]


def _plugin(escolha: Escolha, endereco: str | None) -> html.Section:
    so, onde = escolha.so, escolha.onde
    terminal = "no PowerShell" if so == "windows" else "no Terminal"
    nota = "Antes, uma vez: gh auth login (o repositório é privado). Rodar de novo atualiza, sem duplicar."
    escolher_onde = html.Div(
        html.Div(
            [html.Span("ONDE", className="cia-grupo-rotulo"), *(_botao("onde", k, nome, "cia-opcao", k == onde) for k, nome in ONDE_INSTALAR)],
            className="cia-opcoes",
            role="group",
            **aria(label="Onde instalar"),
        ),
        className="cia-escolhas",
    )
    if onde != "terminal":
        return _secao_do_plugin([html.Span("INSTALAR", className="cia-rotulo cia-rotulo-claro"), escolher_onde, *_plugin_no_claude(onde, endereco)])
    instalar: list[Any] = [
        html.Span("INSTALAR", className="cia-rotulo cia-rotulo-claro"),
        escolher_onde,
        _no_claude_code(endereco),
        html.Span("O PLUGIN INTEIRO: CONECTOR E PADRÕES DA EQUIPE", className="cia-rotulo cia-rotulo-claro cia-plugin-inteiro"),
        html.Div(
            [
                html.Div(
                    [html.Span("SISTEMA", className="cia-grupo-rotulo"), *(_botao("so", k, nome, "cia-opcao", k == so) for k, nome in SISTEMAS)],
                    className="cia-opcoes",
                    role="group",
                    **aria(label="Qual sistema"),
                ),
            ],
            className="cia-escolhas",
        ),
        html.Div(
            [
                html.Span(f"Cole {terminal}: baixa o plugin e instala no Claude Code.", className="cia-onde"),
                _comando("comando", comando(so), "cia-copiar-ouro", "Copiar o comando"),
                html.Span(nota, className="cia-nota-escura"),
            ],
            className="cia-bloco",
        ),
    ]
    instalar.append(
        html.Div(
            [
                html.Span("Ou direto no Claude Code, igual nos três sistemas:", className="cia-onde"),
                _comando("direto", DIRETO, "cia-copiar-claro", "Copiar o comando direto"),
            ],
            className="cia-bloco",
        )
    )
    instalar.append(
        html.Div(
            [
                html.Span("O QUE VEM NO CLAUDE CODE: TUDO", className="cia-rotulo cia-rotulo-claro"),
                html.Div(
                    [html.Span([html.Span(tipo, className="cia-vem-tipo"), html.Code(nome)], className="cia-vem") for tipo, nome in TUDO_DO_PLUGIN],
                    className="cia-vem-lista",
                ),
            ],
            className="cia-bloco",
        )
    )
    return _secao_do_plugin(instalar)


def _secao_do_plugin(instalar: list[Any]) -> html.Section:
    return html.Section(
        [
            html.Div(
                [
                    html.Div(
                        [
                            html.Span("PLUGIN DO VISOR", className="cia-rotulo cia-rotulo-claro"),
                            html.H2("O jeito da equipe, no Claude"),
                            html.Span(
                                "Um pacote só, que leva para o Claude (no site, no aplicativo ou no Claude Code) a memória da equipe, o design do Visor, a estrutura das telas e "
                                "os padrões de código. Quem instala começa a trabalhar do mesmo jeito que o resto da equipe.",
                                className="cia-plugin-texto",
                            ),
                        ],
                        className="cia-plugin-titulo",
                    ),
                    html.Span("PRONTO · FALTA PUBLICAR O REPOSITÓRIO", className="cia-plugin-selo"),
                ],
                className="cia-plugin-topo",
            ),
            html.Div(
                [html.Div([html.Strong(nome), html.Span(texto)], className="cia-plugin-cartao") for nome, texto in PLUGIN], className="cia-plugin-cartoes"
            ),
            html.Div(instalar, className="cia-instalar"),
        ],
        className="cia-plugin",
        **aria(label="Plugin do Visor"),
    )


# ── Regras, IAs conectadas e últimas chamadas ────────────────────────────────


def _ias(dados: Leituras) -> list[Any]:
    def linha(nome: Any, onde: str, quando: Any, pessoa: str = "") -> html.Li:
        return html.Li(
            [
                html.Span([html.Strong(nome), html.Span(onde, className="cia-ia-onde")], className="cia-ia-nome"),
                html.Span(["conectada por ", pessoa or _falta("[nome]"), html.Br(), quando], className="cia-ia-quando"),
            ],
            className="cia-ia",
        )

    if dados.chamadas.estado is Estado.INDISPONIVEL:
        return [linha(_falta("[nome da IA]"), "pelo MCP", _falta("[dd/mm] às [hh:mm]"))]
    quem_conectou = dict(dados.chamadas.valor.quem_conectou) if dados.chamadas.valor else {}
    # As IAs com quem fez a primeira chamada. Sem nenhuma, as das chamadas antigas, com o papel de quem chamou (04/12).
    primeiras = {p: q for p, q in ((dados.chamadas.valor.primeira_de if dados.chamadas.valor else {}) or {}).items() if quem_conectou.get(p)}
    if not primeiras:
        antigas, sao_antigas = chamadas_na_tela(dados.chamadas.valor)
        if not sao_antigas:
            return [html.Li(SEM_CHAMADA, className="cia-vazio")]
        for c in sorted(antigas, key=lambda c: c.quando):
            if c.programa not in primeiras:
                primeiras[c.programa] = c.quando
                quem_conectou[c.programa] = quem_sem_nome(c.papel)
    guardado_desde = fontes.primeiro_dia_nos_logs(dados.agora)
    itens = []
    for programa, primeira in sorted(primeiras.items(), key=lambda item: item[1]):
        nome = nome_do_programa(programa, na_lista=True)
        onde = PROGRAMAS[programa][2] if programa in PROGRAMAS else "pelo MCP"
        quando = primeira.astimezone(FUSO)
        # A primeira chamada no primeiro dia que o log guarda pode ser só a mais antiga que sobrou: sem a data.
        texto_quando: Any = _falta("[dd/mm] às [hh:mm]") if quando.date() <= guardado_desde else f"{quando:%d/%m} às {quando:%H:%M}"
        itens.append(linha(nome if nome else _falta("[nome da IA]"), onde, texto_quando, quem_conectou[programa]))
    return itens


def quem_sem_nome(papel: str) -> str:
    """Quem chamou antes de 04/12, quando o registro guardava só o papel: "alguém da Gestão"."""
    nome = ferramentas_ia.NOME_DO_PAPEL.get(papel)
    return f"alguém da {nome}" if nome else "alguém da equipe"


def chamadas_na_tela(chamadas: ChamadasDaIA | None) -> tuple[list[ChamadaDaIA], bool]:
    """As últimas chamadas que a tela mostra, e se são as antigas, sem nome. Com alguma chamada com quem chamou, só
    elas; sem nenhuma, as antigas com o papel de quem chamou, para a lista não ficar vazia com chamada real (04/12)."""
    todas = list(chamadas.ultimas) if chamadas else []
    com_quem = [c for c in todas if c.nome or c.email]
    return (com_quem, False) if com_quem else (todas, bool(todas))


def _regras_e_ias(dados: Leituras) -> html.Section:
    regras = html.Div(
        [
            html.H2("Regras de segurança"),
            html.Ul(
                [html.Li([html.Span("✓", className="cia-certo", **aria(hidden="true")), html.Span(r)], className="cia-regra") for r in REGRAS],
                className="cia-regras",
            ),
        ],
        className="cia-cartao",
    )
    ias = html.Div([html.H2("IAs conectadas"), html.Ul(_ias(dados), className="cia-ias")], className="cia-cartao")
    return html.Section([regras, ias], className="cia-dupla")


def _ultimas(dados: Leituras) -> html.Section:
    topo = html.Div(
        [html.H2("Últimas chamadas"), html.Span("o registro aparece também em Acessos e mudanças", className="cia-sub")],
        className="cia-quadro-topo cia-topo-base",
    )
    cabeca = html.Thead(html.Tr([html.Th(t) for t in ("Data", "Hora", "Quem", "IA", "Ferramenta", "Resultado")]))
    sao_antigas = False
    if dados.chamadas.estado is Estado.INDISPONIVEL:
        corpo = [
            html.Tr(
                [
                    html.Td(_falta("[dd/mm]"), className="cia-mono"),
                    html.Td(_falta("[hh:mm]"), className="cia-mono"),
                    html.Td(_falta("[nome]")),
                    html.Td(_falta("[IA]")),
                    html.Td(_falta("[ferramenta]")),
                    html.Td(_falta("[resultado]")),
                ]
            )
        ]
    else:
        corpo = []
        linhas, sao_antigas = chamadas_na_tela(dados.chamadas.valor)
        for c in linhas:
            quando = c.quando.astimezone(FUSO)
            texto, tom = RESULTADOS.get(c.como, (sem_hifen(c.como.replace("_", " ")), "atencao"))
            if c.como == "recusada_papel":
                texto = f"recusada: papel de {ferramentas_ia.NOME_DO_PAPEL.get(c.papel, 'gestão').lower()}"
            nome = nome_do_programa(c.programa)
            corpo.append(
                html.Tr(
                    [
                        html.Td(f"{quando:%d/%m}", className="cia-mono"),
                        html.Td(f"{quando:%H:%M}", className="cia-mono"),
                        html.Td(c.nome or c.email or quem_sem_nome(c.papel), className="cia-quem"),
                        html.Td(nome if nome else _falta("[IA]"), className="cia-ia-col"),
                        html.Td(html.Code(c.ferramenta)),
                        html.Td(texto, className=f"cia-resultado tom-cia-{tom}"),
                    ]
                )
            )
    pecas: list[Any] = [topo, html.Div(html.Table([cabeca, html.Tbody(corpo)], className="cia-tabela cia-tabela-chamadas"), className="cia-rolagem")]
    if dados.chamadas.estado is not Estado.INDISPONIVEL and not corpo:
        pecas.append(html.P(SEM_CHAMADA, className="cia-vazio"))
    elif dados.chamadas.estado is not Estado.INDISPONIVEL and sao_antigas:
        pecas.append(html.P(SO_ANTIGAS, className="cia-nota"))
    return _secao(dados, [dados.chamadas], pecas, "cia-quadro", "Últimas chamadas")


# ── A tela ───────────────────────────────────────────────────────────────────


def corpo(dados: Leituras, escolha: Escolha, aviso: str = "") -> list[Any]:
    return [_servidor(dados), _ferramentas(dados, escolha, aviso), _padroes(), _plugin(escolha, dados.endereco), _regras_e_ias(dados), _ultimas(dados)]


def layout(**_: str) -> html.Div:
    dados = ler(None, None, None)
    return html.Div(
        [
            abas_dos_fluxos.cabecalho_da_tela_de_fluxos(
                "Conectores de IA",
                APRESENTACAO,
                ["Maria", "Técnica", "Conectores de IA"],
                "Conectores de IA",
                None,
                ID_DO_PERIODO,
                dados.agora,
                periodo.Escolha.SETE_DIAS,
            ),
            dcc.Store(id="cia-escolha", data=Escolha()._asdict()),
            dcc.Store(id="cia-aviso", data={"texto": "", "vez": 0}),
            html.Div(corpo(dados, Escolha()), id="cia-corpo", className="tela-corpo flx-corpo cia-corpo"),
            html.Div(lista_de_fontes(dados.todas(), dados.agora), id="cia-fontes"),
        ],
        className="tela tela-larga tela-porapp flx-tela cia-tela",
    )


@callback(
    Output(f"{ID_DO_PERIODO}-texto", "children"),
    Output(f"{ID_DO_PERIODO}-caixa-da-data", "hidden"),
    Output(f"{ID_DO_PERIODO}-caixa-do-mes", "hidden"),
    Output("cia-corpo", "children"),
    Output("cia-fontes", "children"),
    Input("relogio", "n_intervals"),
    Input(ID_DO_PERIODO, "value"),
    Input(f"{ID_DO_PERIODO}-data", "value"),
    Input(f"{ID_DO_PERIODO}-mes", "value"),
    Input("cia-escolha", "data"),
    Input("cia-aviso", "data"),
)
def atualizar(_: int | None, escolha: str | None, data: str | None, mes: str | None, da_tela: Any, aviso: Any) -> tuple[Any, ...]:
    dados = ler(escolha, data, mes)
    texto = aviso.get("texto", "") if isinstance(aviso, dict) and dash.ctx.triggered_id == "cia-aviso" else ""
    return (
        periodo.descrever(dados.periodo),
        escolha != "data",
        escolha != "mes",
        corpo(dados, Escolha.de(da_tela), texto),
        lista_de_fontes(dados.todas(), dados.agora),
    )


def _clicou() -> dict[str, Any]:
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    # Um botão que acabou de nascer na tela redesenhada também dispara, sem clique.
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    return dict(gatilho)


@callback(Output("cia-escolha", "data"), Input({"tipo": CLIQUE, "o": ALL, "v": ALL}, "n_clicks"), State("cia-escolha", "data"), prevent_initial_call=True)
def escolher(_cliques: list[Any], guardado: Any) -> Any:
    return proxima(Escolha.de(guardado), _clicou())._asdict()


def mudar_chave(nome: str, ligar: bool, email: str | None) -> str:
    """Liga ou desliga uma ferramenta, se quem clicou é da Técnica. Devolve o aviso da tela ("" quando deu certo)."""
    if nome not in ferramentas_ia.FERRAMENTAS:
        return ""
    if conector_ia.papel_de(email) != ferramentas_ia.TECNICA:
        return SO_A_TECNICA
    try:
        conector_ia.desligadas().mudar(nome, ligada=ligar)
    except conector_ia.FalhaAoGravar:
        return NAO_GRAVOU
    login.registrar_acesso("ferramenta_ligada" if ligar else "ferramenta_desligada", nome)
    return ""


@callback(Output("cia-aviso", "data"), Input({"tipo": CHAVE, "f": ALL, "liga": ALL}, "n_clicks"), State("cia-aviso", "data"), prevent_initial_call=True)
def alternar(_cliques: list[Any], antes: Any) -> Any:
    gatilho = _clicou()
    email = flask.session.get("email") if flask.has_request_context() else None
    texto = mudar_chave(str(gatilho.get("f", "")), gatilho.get("liga") == "sim", email if isinstance(email, str) else None)
    vez = antes.get("vez", 0) + 1 if isinstance(antes, dict) else 1
    return {"texto": texto, "vez": vez}


# Copiar: no navegador, sem ida ao servidor. O botão clicado vira "Copiado ✓"; os outros voltam a "Copiar".
clientside_callback(
    """
    function (cliques, textos) {
        const ctx = window.dash_clientside.callback_context;
        const nada = textos.map(() => window.dash_clientside.no_update);
        if (!ctx.triggered.length || !ctx.triggered[0].value) { return nada; }
        const qual = JSON.parse(ctx.triggered[0].prop_id.split('.')[0]).k;
        const ids = ctx.inputs_list[0].map((i) => i.id.k);
        const i = ids.indexOf(qual);
        const texto = textos[i];
        // Sem a área de transferência (navegador recusou ou página sem https), copia pelo jeito antigo.
        const reserva = () => {
            const caixa = document.createElement('textarea');
            caixa.value = texto;
            caixa.style.position = 'fixed';
            caixa.style.opacity = '0';
            document.body.appendChild(caixa);
            caixa.select();
            try { document.execCommand('copy'); } catch (e) {}
            caixa.remove();
        };
        if (navigator.clipboard && window.isSecureContext) {
            navigator.clipboard.writeText(texto).catch(reserva);
        } else {
            reserva();
        }
        return ids.map((k) => (k === qual ? 'Copiado ✓' : 'Copiar'));
    }
    """,
    Output({"tipo": COPIAR, "k": ALL}, "children"),
    Input({"tipo": COPIAR, "k": ALL}, "n_clicks"),
    State({"tipo": COPIAR, "k": ALL}, "value"),
    prevent_initial_call=True,
)
