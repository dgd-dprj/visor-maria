"""A barra lateral do rascunho, que no celular vira menu hambúrguer.

Acima de 900 px a barra fica fixa à esquerda. Abaixo disso some, e o botão no
topo abre a barra por cima da tela, com um fundo escuro que fecha ao toque. Abrir
e fechar roda no navegador (painel.js), sem ida ao servidor.

As nove telas estão sempre no menu (o QA entrou em 16/11; a Infra, de 10/11, virou parte do
Sistema em 24/11, e o endereço /infra leva a ele). As que ainda não foram construídas aparecem
desativadas, sem link, até a Agora ser aprovada.
"""

from __future__ import annotations

import dash
from dash import dcc, html

from painel.componentes.blocos import aria, icone
from painel.login import login_ligado

# (nome da tela registrada, rótulo curto no menu, ícone), em duas visões, como no menu do
# canvas do layout novo (27/11 a 30/11): a Gestão (como a Maria está atendendo e quanto custa)
# e a Técnica (onde a equipe acha e corrige problemas). O botão no topo do menu troca a visão.
# Uma tela do canvas que ainda não foi feita aparece como "em breve", sem link (EM_BREVE).
# Agora e Relatório do dia não estão no canvas, mas ficam até o conteúdo delas ir para as
# telas novas.
GESTAO = (
    ("Visão geral", "Visão geral", "grade"),
    ("Por aplicação", "Por aplicação", "barras"),
    ("Resultados", "Resultados", "resultado"),
    ("Desempenho do atendimento", "Desempenho do atendimento", "predio"),
    ("Atendimento", "Atendimento", "conversa"),
    ("Custos da Aplicação", "Custos", "carteira"),
    ("Relatório do dia", "Relatório do dia", "arquivo"),
)
TECNICA = (
    ("Agora", "Agora", "atividade"),
    ("Fluxos", "Fluxos", "fluxo"),
    ("Sistema", "Sistema", "servidor"),
    ("Credencial do Verde", "Credenciais e prazos", "chave"),
    ("Observatório da IA", "Observatório da IA", "ia"),
    ("Skills", "Skills", "camadas"),
    ("Conectores de IA", "Conectores de IA", "elo"),
    ("QA", "QA", "certo"),
    ("Versões e publicações", "Versões e publicações", "ramo"),
    ("Acessos e mudanças", "Acessos e mudanças", "escudo"),
)
# A tela de entrada, que o seletor de aplicação no topo do menu abre.
ENTRADA = (("Todas as aplicações", "Todas as aplicações", "grade"),)
# As telas do canvas que ainda não foram feitas no Visor: no menu, sem link.
EM_BREVE = frozenset(
    {
        "Visão geral",
        "Por aplicação",
        "Resultados",
        "Desempenho do atendimento",
        "Skills",
        "Conectores de IA",
        "Versões e publicações",
        "Acessos e mudanças",
        "Notificações",
    }
)
# As telas feitas: os testes de regra valem para cada uma.
TELAS = tuple(t for t in ENTRADA + GESTAO + TECNICA if t[0] not in EM_BREVE)
VISOES = (("gestao", "Gestão", GESTAO), ("tecnica", "Técnica", TECNICA))


def caminhos_por_visao() -> dict[str, list[str]]:
    """Os endereços de cada visão: ao abrir uma tela, o menu mostra a visão dela."""
    caminhos = {p["name"]: p["relative_path"] for p in dash.page_registry.values()}
    por_visao = {visao: [caminhos[nome] for nome, _, _ in telas if nome in caminhos] for visao, _, telas in VISOES}
    # A entrada (todas as aplicações) abre com o menu na Gestão.
    por_visao["gestao"] += [caminhos[nome] for nome, _, _ in ENTRADA if nome in caminhos]
    return por_visao


def _itens(telas: tuple[tuple[str, str, str], ...] = TELAS) -> list[dcc.Link | html.Span]:
    caminhos = {p["name"]: p["relative_path"] for p in dash.page_registry.values()}
    itens: list[dcc.Link | html.Span] = []
    for nome, rotulo, nome_do_icone in telas:
        if nome in caminhos and nome not in EM_BREVE:
            # O id carrega o caminho: o callback de cliente `marcarTelaAtual` destaca a tela aberta.
            itens.append(
                dcc.Link(
                    [icone(nome_do_icone), rotulo],
                    href=caminhos[nome],
                    className="menu-item",
                    id={"tipo": "menu-link", "caminho": caminhos[nome]},
                )
            )
        else:
            itens.append(
                html.Span(
                    [icone(nome_do_icone), html.Span([rotulo, html.Small("em breve")])],
                    className="menu-item menu-item-desativado",
                    **aria(disabled="true"),
                )
            )
    return itens


def topo_movel() -> html.Div:
    return html.Div(
        [
            html.Button(
                [icone("menu"), "Menu"],
                id="menu-botao",
                className="menu-botao",
                n_clicks=0,
                **aria(controls="menu", expanded="false", label="Abrir o menu"),
            ),
            html.Span("Visor Maria", className="topo-marca"),
        ],
        className="topo-movel",
    )


def menu() -> list[html.Div | html.Nav]:
    return [
        topo_movel(),
        html.Div(id="menu-fundo", className="menu-fundo", n_clicks=0),
        html.Nav(
            [
                html.Div(
                    [html.P("VISOR", className="menu-marca"), html.P("Aplicações da DGD · Defensoria RJ", className="menu-instituicao")],
                    className="menu-topo",
                ),
                # Notificações: a tela de alertas do canvas ainda não foi feita.
                html.Span(
                    [icone("sino"), html.Span(["Notificações", html.Small("em breve")])],
                    className="menu-item menu-item-desativado",
                    **aria(disabled="true"),
                ),
                # A aplicação aberta; o clique leva a todas as aplicações da DGD.
                dcc.Link(
                    [
                        html.Img(src="/assets/maria-rosto.webp", alt="", className="menu-app-rosto"),
                        html.Span([html.Span("Maria"), html.Small("trocar de aplicação")], className="menu-app-nome"),
                        icone("trocar"),
                    ],
                    href="/todas",
                    className="menu-app",
                    id={"tipo": "menu-link", "caminho": "/todas"},
                    title="Trocar de aplicação. Aberta: Maria",
                ),
                html.Div(
                    [html.Button(rotulo, id=f"visao-{visao}", n_clicks=0, className="visao-opcao", **aria(pressed="false")) for visao, rotulo, _ in VISOES],
                    className="visao-troca",
                    role="group",
                    **aria(label="Visão"),
                ),
                dcc.Store(id="visao", storage_type="local"),
                dcc.Store(id="visao-caminhos", data=caminhos_por_visao()),
                *(
                    html.Div(
                        [html.P(rotulo.upper(), className="menu-titulo"), *_itens(telas)],
                        id=f"menu-{visao}",
                        className="menu-itens",
                    )
                    for visao, rotulo, telas in VISOES
                ),
                html.Div(
                    [
                        html.P([html.Span(className="ponto tom-bom"), "ao vivo"], className="ao-vivo"),
                        html.P(id="relogio-texto", className="relogio-texto"),
                        html.P("atualiza a cada minuto", className="relogio-texto"),
                        # Link comum (e não dcc.Link): sair recarrega a página inteira.
                    ],
                    className="menu-relogio",
                ),
                # Link comum (e não dcc.Link): sair recarrega a página inteira.
                html.Div(
                    [
                        html.Span("G", className="menu-conta-inicial", **aria(hidden="true")),
                        html.Span("Entrou com o Google", className="menu-conta-texto"),
                        html.A(icone("sair"), href="/sair", className="menu-sair", **aria(label="Sair")),
                    ],
                    className="menu-conta",
                )
                if login_ligado()
                else None,
            ],
            id="menu",
            className="menu",
            **aria(label="Telas do painel"),
        ),
    ]
