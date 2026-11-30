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

# (nome da tela registrada, rótulo curto no menu, ícone), em duas visões, como no layout
# novo de 27/11: a Gestão (como a Maria está atendendo e quanto custa) e a Técnica (onde a
# equipe acha e corrige problemas). O botão no topo do menu troca a visão.
GESTAO = (
    ("Relatório do dia", "Relatório do dia", "arquivo"),
    ("Atendimento", "Atendimento", "conversa"),
    ("Custos da Aplicação", "Custos da Aplicação", "carteira"),
)
TECNICA = (
    ("Agora", "Agora", "atividade"),
    ("Credencial do Verde", "Credencial", "chave"),
    ("Fluxos", "Fluxos", "fluxo"),
    ("Sistema", "Sistema", "servidor"),
    ("Observatório da IA", "Observatório da IA", "ia"),
    ("QA", "QA", "certo"),
)
TELAS = GESTAO + TECNICA
VISOES = (("gestao", "Gestão", GESTAO), ("tecnica", "Técnica", TECNICA))


def caminhos_por_visao() -> dict[str, list[str]]:
    """Os endereços de cada visão: ao abrir uma tela, o menu mostra a visão dela."""
    caminhos = {p["name"]: p["relative_path"] for p in dash.page_registry.values()}
    return {visao: [caminhos[nome] for nome, _, _ in telas if nome in caminhos] for visao, _, telas in VISOES}


def _itens(telas: tuple[tuple[str, str, str], ...] = TELAS) -> list[dcc.Link | html.Span]:
    caminhos = {p["name"]: p["relative_path"] for p in dash.page_registry.values()}
    itens: list[dcc.Link | html.Span] = []
    for nome, rotulo, nome_do_icone in telas:
        if nome in caminhos:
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
                    [html.P("Defensoria Pública RJ", className="menu-instituicao"), html.P("Visor Maria", className="menu-marca")],
                    className="menu-topo",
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
                        html.P(html.A("Sair", href="/sair"), className="relogio-texto") if login_ligado() else None,
                    ],
                    className="menu-relogio",
                ),
            ],
            id="menu",
            className="menu",
            **aria(label="Telas do painel"),
        ),
    ]
