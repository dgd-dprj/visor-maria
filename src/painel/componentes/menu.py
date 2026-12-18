"""A barra lateral do rascunho, que no celular vira menu hambúrguer.

Acima de 900 px a barra fica fixa à esquerda. Abaixo disso some, e o botão no
topo abre a barra por cima da tela, com um fundo escuro que fecha ao toque. Abrir
e fechar roda no navegador (painel.js), sem ida ao servidor.

As nove telas estão sempre no menu (o QA entrou em 16/11; a Infra, de 10/11, virou parte do
Sistema em 24/11, e o endereço /infra leva a ele). As que ainda não foram construídas aparecem
desativadas, sem link, até a Agora ser aprovada.
"""

from __future__ import annotations

import re
from typing import Any

import dash
from dash import dcc, html

from painel.componentes.blocos import aria, icone
from painel.dados.fontes import primeiro_nome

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
    # A tela Custos nova (30/11); a antiga, "Custos da Aplicação", vira o detalhe da Maria, aberto pela aba dela.
    ("Custos", "Custos", "carteira"),
    ("Relatório do dia", "Relatório do dia", "arquivo"),
)
# Desde 02/12, a Técnica começa em Fluxos, como no canvas: a "Agora" saiu do menu, porque o
# que ela mostrava é a tela de entrada (Todas as aplicações).
TECNICA = (
    ("Fluxos", "Fluxos", "fluxo"),
    ("Sistema", "Sistema", "servidor"),
    ("Credencial do Verde", "Credenciais e prazos", "chave"),
    ("Observatório da IA", "Observatório da IA", "ia"),
    ("Skills", "Skills", "camadas"),
    ("Conectores de IA", "Conectores de IA", "elo"),
    ("QA", "QA", "certo"),
    ("Versões e publicações", "Versões e publicações", "ramo"),
    # 07/12: o histórico ganhou item próprio (pedido da Nicole); o desenho só o abria pelo botão Histórico completo.
    ("Histórico de publicações", "Histórico de publicações", "calendario"),
    ("Acessos e mudanças", "Acessos e mudanças", "escudo"),
    # 07/12, sem desenho no canvas: a conversa inteira de cada atendimento do release, só para a administração.
    ("Conversas", "Conversas", "conversa"),
)
# A tela de entrada, que o seletor de aplicação no topo do menu abre. Desde 01/12, a marca
# VISOR (e "Visor Maria", no topo do celular) também volta para ela, de qualquer tela.
ENTRADA = (("Todas as aplicações", "Todas as aplicações", "grade"),)
VOLTAR_A_ENTRADA = "Voltar à tela de entrada: todas as aplicações"
# As telas do canvas que ainda não foram feitas no Visor: no menu, sem link.
EM_BREVE = frozenset(
    {
        # Pedido de 30/11: as duas ficam no menu, mas como "em breve", até virarem telas do canvas.
        "Atendimento",
        "Relatório do dia",
        # 07/12: o QA volta a "em breve" até ganhar o desenho no canvas (pedido da Nicole).
        "QA",
        # Conectores de IA saiu daqui em 03/12, com a tela do canvas (pages/conectores.py), e Acessos e
        # mudanças em 04/12 (pages/acessos.py).
    }
)
# Notificações: as novidades do Visor. Desde 14/12 abrem pelo sino da barra do topo (topo_da_tela), e não pelo
# menu lateral; ficam aqui para os testes de regra valerem para a tela.
NOTIFICACOES = (("Notificações", "Notificações", "sino"),)
# As telas feitas: os testes de regra valem para cada uma.
TELAS = tuple(t for t in ENTRADA + GESTAO + TECNICA + NOTIFICACOES if t[0] not in EM_BREVE)
VISOES = (("gestao", "Gestão", GESTAO), ("tecnica", "Técnica", TECNICA))
# #92: o símbolo de cada visão, para a chave Gestão/Técnica caber no menu recolhido (só os símbolos).
ICONE_DA_VISAO = {"gestao": "pasta", "tecnica": "ferramenta"}
RECOLHER = "Recolher menu"
# O símbolo do Visor (#92, proposta B escolhida em 11/12): em palha, para o fundo verde do menu; e no quadrado
# verde, para o fundo claro do topo do celular e para o ícone da aba do navegador.
SIMBOLO = "/assets/visor-simbolo.svg"
SIMBOLO_EM_FUNDO = "/assets/visor-icone.svg"
EXPANDIR = "Expandir menu"
SEM_LOGIN = "Sem login nesta máquina"


def caminhos_por_visao() -> dict[str, list[str]]:
    """Os endereços de cada visão: ao abrir uma tela, o menu mostra a visão dela."""
    caminhos = {p["name"]: p["relative_path"] for p in dash.page_registry.values()}
    por_visao = {visao: [caminhos[nome] for nome, _, _ in telas if nome in caminhos] for visao, _, telas in VISOES}
    # As abas de uma tela (/fluxos/historico, 02/12) ficam na visão da tela de cima.
    for lista in por_visao.values():
        lista += [c for c in caminhos.values() if c not in lista and any(c.startswith(f"{cima}/") for cima in lista if cima != "/")]
    # A entrada (todas as aplicações) abre com o menu na Gestão. As Notificações (14/12) não são de
    # nenhuma visão: abrir o sino deixa o menu na visão em que a pessoa estava.
    por_visao["gestao"] += [caminhos[nome] for nome, _, _ in ENTRADA if nome in caminhos]
    return por_visao


def _itens(telas: tuple[tuple[str, str, str], ...] = TELAS) -> list[dcc.Link | html.Span]:
    caminhos = {p["name"]: p["relative_path"] for p in dash.page_registry.values()}
    itens: list[dcc.Link | html.Span] = []
    for nome, rotulo, nome_do_icone in telas:
        if nome in caminhos and nome not in EM_BREVE:
            # O id carrega o caminho: o callback de cliente `marcarTelaAtual` destaca a tela aberta.
            # #92: o nome fica num elemento próprio (o menu recolhido o esconde só da vista) e no title.
            itens.append(
                dcc.Link(
                    [icone(nome_do_icone), html.Span(rotulo, className="menu-item-rotulo")],
                    href=caminhos[nome],
                    className="menu-item",
                    id={"tipo": "menu-link", "caminho": caminhos[nome]},
                    title=rotulo,
                )
            )
        else:
            itens.append(_em_breve(rotulo, nome_do_icone))
    return itens


def _em_breve(rotulo: str, nome_do_icone: str) -> html.Span:
    """Item sem link, com a etiqueta "em breve" à direita, como no canvas."""
    return html.Span(
        [icone(nome_do_icone), html.Span(rotulo, className="menu-item-rotulo"), html.Small("em breve", className="menu-em-breve")],
        className="menu-item menu-item-desativado",
        title=f"{rotulo}: tela ainda não feita",
        **aria(disabled="true"),
    )


# #78 (09/12, pedido da Nicole): o guia do Visor publicado, sempre na versão mais nova. Abre em outra aba. Até 14/12
# o botão se chamava "Guia de estudo" (pedido da Nicole).
# Desde 09/12 sai pelo CloudFront de páginas, num endereço sem o número da conta e com nomes fictícios. O endereço
# antigo, no bucket de documentação, só mostra o aviso de retirada.
GUIA_DE_ESTUDO = "https://d29v3dwrs3ucgh.cloudfront.net/paginas/guia-visor/index.html"


def guia() -> html.Div:
    """O item do Guia do Visor, no pé do menu."""
    return html.Div(
        html.A(
            [icone("livro"), html.Span("Guia do Visor", className="menu-item-rotulo"), html.Span(" (abre em outra aba)", className="visualmente-oculto")],
            href=GUIA_DE_ESTUDO,
            target="_blank",
            rel="noopener noreferrer",
            className="menu-item",
            title="Abrir o Guia do Visor em outra aba",
        ),
        className="menu-notificacoes menu-guia",
    )


def _quadro_de_notificacoes(prefixo: str) -> html.Div:
    """As últimas novidades e "Ver todas", no sino da barra do topo."""
    return html.Div(
        [
            html.Div(
                [
                    # O título leva à tela Notificações (as últimas); "Ver todas", à página Todas as novidades.
                    dcc.Link(
                        [html.Span(icone("sino"), className="menu-sino-icone"), html.Strong("Notificações")],
                        href="/notificacoes",
                        className="menu-sino-tela",
                        title="Abrir a tela Notificações",
                    ),
                    html.Span(id=f"{prefixo}-resumo", className="menu-sino-resumo"),
                ],
                className="menu-sino-topo",
            ),
            html.Div(id=f"{prefixo}-lista", className="menu-sino-lista"),
            dcc.Link(["Ver todas", icone("seta-direita")], href="/notificacoes/todas", className="menu-sino-todas"),
        ],
        className="topo-painel menu-sino-painel",
        role="dialog",
        **aria(label="Últimas notificações"),
    )


PARTICULAS_DO_NOME = frozenset({"da", "das", "de", "do", "dos", "e"})


def nome_sem_caixa_alta(nome: str) -> str:
    """Conta Google com o nome todo em maiúsculas (ou todo em minúsculas) vira "Nicole Pereira Pessoa", com "da", "de",
    "dos" e "e" em minúscula. Nome já escrito com maiúsculas e minúsculas fica como está."""
    if not (nome.isupper() or nome.islower()):
        return nome
    palavras = nome.lower().split()
    return " ".join(p if i and p in PARTICULAS_DO_NOME else p[:1].upper() + p[1:] for i, p in enumerate(palavras))


def nome_de_quem_entrou(email: str, nome: str = "") -> str:
    """O nome e o sobrenome: o da conta Google; sem ele, os do e-mail de trabalho ("nicole.silva@" vira "Nicole Silva").
    Sem nome no e-mail, o próprio e-mail."""
    if nome:
        return nome_sem_caixa_alta(nome)
    partes = [p for p in re.split(r"[._+-]", email.split("@")[0]) if p and not p.isdigit()]
    if len(partes) < 2:
        return email
    return " ".join([primeiro_nome(email), *(p.capitalize() for p in partes[1:3])])


def _circulo(foto: str, inicial: str, classe: str) -> Any:
    if foto:
        # A foto vem do Google (login.foto_da_conta); sem referrer, como o Google pede para as fotos de perfil.
        return html.Img(src=foto, alt="", referrerPolicy="no-referrer", className=classe)
    return inicial or icone("pessoa")


def quem_mostrar(email: str | None, nome: str = "", foto: str = "") -> tuple[str, str, Any, Any, str]:
    """O que o topo e o menu mostram de quem entrou (14/12, pedido da Nicole): o nome e o sobrenome, o e-mail e a foto
    da conta Google. Devolve o nome, o e-mail, o círculo do topo, o círculo do quadro do perfil e o texto embaixo de
    Maria no menu (este último não é mais usado: o bloco da Maria saiu do menu em 14/12). Sem login, o perfil diz que
    não há conta."""
    if not email:
        return SEM_LOGIN, "", icone("pessoa"), icone("pessoa"), ""
    quem = nome_de_quem_entrou(email, nome)
    inicial = quem[0].upper()
    return quem, email, _circulo(foto, inicial, "topo-foto"), _circulo(foto, inicial, "topo-foto topo-foto-grande"), quem


def topo_da_tela() -> html.Header:
    """A barra do topo, como na MarIA (14/12): à direita, o sino (as últimas novidades) e o perfil (o e-mail de
    quem entrou e Sair). Quem entrou vem do login, pelo callback `mostrar_quem_entrou` (app.py); o número e a lista
    do sino, de `contar_no_menu` (pages/notificacoes.py). No celular, fica no canto da faixa de cima."""
    return html.Header(
        [
            # A ajuda desta tela: desde 15/12, um tour guiado pela tela aberta (componentes/ajuda.py monta os passos,
            # no Store abaixo, pelo callback `preparar_a_ajuda` em app.py; navegador.TOUR mostra).
            html.Button(
                html.Span("?", className="topo-ajuda-icone"),
                id="topo-ajuda",
                n_clicks=0,
                className="topo-botao",
                title="Ajuda desta tela",
                **aria(label="Ajuda desta tela: um tour pela tela aberta"),
            ),
            dcc.Store(id="topo-ajuda-passos"),
            html.Details(
                [
                    html.Summary(
                        [icone("sino"), html.Span(id="topo-sino-n", className="topo-sino-n", hidden=True)],
                        className="topo-botao",
                        title="Notificações",
                        **aria(label="Notificações"),
                    ),
                    _quadro_de_notificacoes("topo-sino"),
                ],
                id="topo-sino",
                className="topo-pop",
            ),
            html.Details(
                [
                    html.Summary(
                        html.Span(icone("pessoa"), id="topo-perfil-inicial", className="topo-avatar"),
                        className="topo-botao",
                        title="Perfil",
                        **aria(label="Perfil"),
                    ),
                    html.Div(
                        [
                            # A foto, o nome e o sobrenome e, embaixo, o e-mail (14/12).
                            html.Div(
                                [
                                    html.Span(icone("pessoa"), id="topo-perfil-foto", className="topo-avatar topo-avatar-grande"),
                                    html.Div(
                                        [
                                            html.P(SEM_LOGIN, id="topo-perfil-nome", className="topo-perfil-nome"),
                                            html.P("", id="topo-perfil-email", className="topo-perfil-email"),
                                        ],
                                        className="topo-perfil-texto",
                                    ),
                                ],
                                className="topo-perfil-quem",
                            ),
                            # Link comum (e não dcc.Link): sair recarrega a página inteira.
                            html.A([icone("sair"), "Sair"], href="/sair", className="topo-perfil-sair", title="Sair da conta Google"),
                        ],
                        className="topo-painel topo-perfil-painel",
                        role="dialog",
                        **aria(label="Perfil"),
                    ),
                ],
                id="topo-perfil",
                className="topo-pop",
            ),
        ],
        id="topo-barra",
        className="topo-barra",
    )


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
            dcc.Link(
                [html.Img(src=SIMBOLO_EM_FUNDO, alt="", className="topo-simbolo"), "Visor Maria"],
                href="/",
                className="topo-marca",
                title=VOLTAR_A_ENTRADA,
            ),
        ],
        className="topo-movel",
    )


def menu() -> list[html.Div | html.Nav]:
    return [
        topo_movel(),
        html.Div(id="menu-fundo", className="menu-fundo", n_clicks=0),
        html.Nav(
            [
                # #92: a marca e, ao lado, o botão que recolhe o menu aos símbolos (como no VS Code).
                html.Div(
                    [
                        dcc.Link(
                            [
                                # A marca escolhida em 11/12 (proposta B, "Mira"): os cantos de um visor e o pulso de um monitor.
                                html.Img(src=SIMBOLO, alt="", className="menu-simbolo"),
                                html.Div(
                                    [html.P("VISOR", className="menu-marca"), html.P("Aplicações da DGD", className="menu-instituicao")],
                                    className="menu-marca-texto",
                                ),
                            ],
                            href="/",
                            className="menu-topo menu-topo-link",
                            title=VOLTAR_A_ENTRADA,
                        ),
                        html.Button(
                            icone("painel-lateral"),
                            id="menu-recolher",
                            className="menu-recolher",
                            n_clicks=0,
                            title=RECOLHER,
                            **aria(controls="menu", expanded="true", label=RECOLHER),
                        ),
                    ],
                    className="menu-cabeca",
                ),
                # Pedido de 02/12: a tela de entrada com item fixo no menu, fora do canvas, para
                # voltar a ela de qualquer tela. Fica destacada quando aberta.
                html.Div(
                    [
                        dcc.Link(
                            [icone("inicio"), html.Span("Todas as aplicações", className="menu-item-rotulo")],
                            href="/",
                            className="menu-item",
                            id={"tipo": "menu-link", "caminho": "/"},
                            title=VOLTAR_A_ENTRADA,
                        ),
                        # 18/12 (pedido do Icaro): as Novidades voltam ao menu, com o número das não lidas; o sino do
                        # topo continua. O número é escrito por contar_no_sino (pages/notificacoes.py), junto com o do sino.
                        dcc.Link(
                            [
                                icone("sino"),
                                html.Span("Novidades", className="menu-item-rotulo"),
                                html.Span(id="menu-novidades-n", className="menu-alertas-n", hidden=True),
                            ],
                            href="/notificacoes",
                            className="menu-item",
                            id={"tipo": "menu-link", "caminho": "/notificacoes"},
                            title="Novidades do Visor",
                        ),
                    ],
                    className="menu-notificacoes menu-entrada",
                ),
                # 14/12: as Notificações saíram daqui; o sino fica na barra do topo (topo_da_tela).
                # 14/12 (Nicole): o bloco da Maria (a foto, o nome da pessoa e as setas de trocar de aplicação) saiu; a
                # pessoa fica no perfil da barra do topo, e "Todas as aplicações", logo acima, leva às aplicações.
                html.Div(
                    [
                        html.Button(
                            [icone(ICONE_DA_VISAO[visao]), html.Span(rotulo, className="visao-rotulo")],
                            id=f"visao-{visao}",
                            n_clicks=0,
                            className="visao-opcao",
                            title=rotulo,
                            **aria(pressed="false"),
                        )
                        for visao, rotulo, _ in VISOES
                    ],
                    className="visao-troca",
                    role="group",
                    **aria(label="Visão"),
                ),
                dcc.Store(id="visao", storage_type="local"),
                dcc.Store(id="notificacoes-versao", data=0),  # 14/12: muda a cada marca nas Notificações
                dcc.Store(id="visao-caminhos", data=caminhos_por_visao()),
                *(
                    html.Div(
                        [html.P(rotulo.upper(), className="menu-titulo"), *_itens(telas)],
                        id=f"menu-{visao}",
                        className="menu-itens",
                    )
                    for visao, rotulo, telas in VISOES
                ),
                # O relógio "ao vivo" saiu (30/11): o canvas não tem; as telas seguem se
                # atualizando a cada minuto pelo dcc.Interval "relogio".
                # 14/12: a conta (com que conta entrou e Sair) saiu do pé do menu; fica no perfil da barra do topo.
                guia(),
            ],
            id="menu",
            className="menu",
            **aria(label="Telas do painel"),
        ),
    ]
