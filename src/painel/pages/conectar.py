"""Tela Conectar aplicação: como uma aplicação nova entra no Visor (canvas, Conectar).

Texto fixo, sem número medido: os níveis de conexão, os seis passos, o exemplo de
cadastro e os campos mínimos de cada evento. Abre pelo botão "Conectar aplicação" de
Todas as aplicações; não fica no menu.
"""

from __future__ import annotations

from typing import Any

import dash
from dash import dcc, html

from painel.componentes.blocos import aria
from painel.componentes.cabecalho import cabecalho

dash.register_page(__name__, path="/conectar", name="Conectar aplicação", order=-1, title="Conectar aplicação · Visor")

NIVEIS = (
    ("Está no ar", "o Visor abre o endereço a cada minuto"),
    ("Erros e tempo", "logs e métricas: erros, tempo de resposta, reinícios"),
    ("Custo", "a etiqueta Aplicacao em cada recurso"),
    ("Prazos e mudanças", "o que vence, implantações, quem mexeu"),
    ("Telas próprias", "o que só ela tem, como os Fluxos da Maria"),
)

PASSOS: tuple[tuple[str, list[Any]], ...] = (
    (
        "Cadastro",
        [
            "Nome, para que serve, equipe responsável, repositório, onde roda (AWS, Nukk ou outro) e os ambientes. Fica num arquivo ",
            html.Code("visor.yaml"),
            " no repositório da aplicação.",
        ],
    ),
    (
        "Fontes de dados",
        ["Escolher os conectores que a aplicação já tem: logs e métricas da AWS, ECS ou Lambda, custos, GitHub, a API ou o MCP da Nukk, ou só o endereço."],
    ),
    ("Eventos no padrão", ["Os logs em JSON com os campos mínimos ao lado. Nunca nome, telefone, documento ou texto de conversa: só o que se conta."]),
    ("O que vence", ["Cada credencial, chave e certificado, com o prazo e quem renova. Entra em Credenciais e prazos."]),
    ("Avisos", ["Quem recebe e por onde: Notificações, email e Telegram, com os mesmos níveis de todas."]),
    ("Telas próprias, se precisar", ["Um módulo novo dentro do Visor, só para o que é dela. As telas comuns já estão prontas."]),
)

EXEMPLO_DO_CADASTRO = """aplicacao: email-nudecon
nome: Email NUDECON
para_que: envia ao NUDECON os casos da Maria
equipe: [equipe responsável]
repositorio: dgd-dprj/maria-email-nudecon
onde_roda: aws-lambda
ambientes:
  producao: [região]
fontes:
  - logs: [grupo de logs]
  - custo: etiqueta Aplicacao=email-nudecon
vence:
  - chave de API: [sem prazo]
avisos: [quem recebe]"""

CAMPOS_DO_EVENTO = """{"aplicacao": "email-nudecon",
 "ambiente": "producao",
 "evento": "email_enviado",
 "resultado": "sucesso",
 "duracao_ms": 840,
 "motivo": null}"""

POR_DENTRO = (
    ("Conectores de fonte", "AWS, GitHub, Nukk, endereço. Um conector serve a várias aplicações."),
    ("Telas comuns", "Visão geral, Sistema, Credenciais, Custos, Acessos: leem qualquer aplicação pelo cadastro."),
    ("Módulos próprios", "Fluxos e Credencial do Verde são o módulo da Maria; outra aplicação traz o dela."),
)


def layout(**_: str) -> html.Div:
    return html.Div(
        [
            html.P(
                [dcc.Link("Todas as aplicações", href="/todas"), html.Span(" › ", **aria(hidden="true")), "Conectar aplicação"],
                className="tela-sobretitulo trilha",
            ),
            cabecalho(
                "Conectar uma aplicação nova",
                "Para o Visor servir às próximas aplicações sem refazer telas, toda aplicação entra do mesmo jeito: um arquivo de cadastro "
                "no repositório dela, as fontes de dados que ela já tem, e um padrão mínimo de eventos nos logs. As telas comuns aparecem sozinhas.",
            ),
            html.Section(
                [
                    html.Header(
                        [
                            html.H2("Níveis de conexão"),
                            html.P("cada aplicação sobe um nível por vez; o nível aparece no cartão dela", className="quadro-lateral"),
                        ],
                        className="quadro-topo",
                    ),
                    html.Ol(
                        [
                            html.Li([html.Span(str(i), className="conectar-numero"), html.Strong(nome), html.Span(texto)], className="conectar-nivel")
                            for i, (nome, texto) in enumerate(NIVEIS, start=1)
                        ],
                        className="conectar-niveis",
                    ),
                ],
                className="todas-outras",
            ),
            html.Section(
                [
                    html.Div(
                        [
                            html.H2("Os passos"),
                            html.Ol(
                                [
                                    html.Li(
                                        [html.Span(str(i), className="conectar-numero"), html.Div([html.Strong(nome), html.Span(texto)])],
                                        className="conectar-passo",
                                    )
                                    for i, (nome, texto) in enumerate(PASSOS, start=1)
                                ],
                                className="conectar-passos",
                            ),
                        ]
                    ),
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.Div([html.Strong(html.Code("visor.yaml")), html.Span("exemplo: Email NUDECON")], className="conectar-codigo-topo"),
                                    html.Pre(html.Code(EXEMPLO_DO_CADASTRO), className="conectar-codigo"),
                                ]
                            ),
                            html.Div(
                                [
                                    html.Strong("Campos mínimos de cada evento"),
                                    html.Pre(html.Code(CAMPOS_DO_EVENTO), className="conectar-codigo"),
                                    html.Span("A Maria já usa evento e resultado: é o mesmo padrão, para todas.", className="nota-do-cadastro"),
                                ]
                            ),
                        ],
                        className="conectar-exemplos",
                    ),
                ],
                className="todas-outras conectar-meio",
            ),
            html.Section(
                [
                    html.H2("Como o Visor fica por dentro"),
                    html.Div(
                        [html.Div([html.Strong(nome), html.Span(texto)], className="conectar-bloco") for nome, texto in POR_DENTRO],
                        className="conectar-blocos",
                    ),
                ],
                className="todas-outras",
            ),
        ],
        className="tela",
    )
