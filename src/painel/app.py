"""O aplicativo Dash: moldura (menu e área da tela), tema, relógio e páginas.

Cada tela é um módulo em `pages/` (Dash Pages). O tema, o menu móvel e o relógio
da barra lateral rodam no navegador, por callbacks de cliente (navegador.py).
O relógio `relogio` dispara a atualização de todas as telas a cada minuto.
"""

from __future__ import annotations

import logging
import os
import time
from pathlib import Path
from typing import Any

import dash
from dash import ALL, Dash, Input, Output, State, callback, clientside_callback, dcc, html
from flask import g, redirect, request, session
from werkzeug.wrappers import Response

from painel import conector_ia, imagens_das_novidades, login, navegador
from painel.componentes.ajuda import passos_do_tour
from painel.componentes.menu import EM_BREVE, GUIA_DE_ESTUDO, menu, quem_mostrar, topo_da_tela
from painel.dados import fonte_simulada_ligada, obter_fonte, sem_credencial_da_aws
from painel.dados.cache import pasta_padrao
from painel.dados.telas import aquecer

PASTA = Path(__file__).parent
ATUALIZACAO_MS = 60_000
ENDERECO_DA_INFRA, ENDERECO_DO_SISTEMA = "/infra", "/sistema"

# Archivo é a fonte do painel (painel-maria-LEIA.md, confirmada em 26/10); a mono,
# JetBrains Mono, é provisória. Sem internet, o CSS cai nas fontes do sistema.
FONTES = (
    "https://fonts.googleapis.com/css2?family=Sora:wght@500;600;700;800&family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;700&display=swap"
)

# lang="pt-BR", e o script que aplica o tema e liga o Esc antes da primeira pintura.
PAGINA = (
    """<!DOCTYPE html>
<html lang="pt-BR">
<head>
{%metas%}
<title>{%title%}</title>
<link rel="icon" type="image/svg+xml" href="/assets/visor-icone.svg">
{%css%}
<script>"""
    + navegador.NO_CABECALHO_DA_PAGINA
    + navegador.GRAFICO_ACOMPANHA_A_CAIXA
    + navegador.SESSAO
    + navegador.TOUR
    + navegador.CARTAO_DO_MENU
    + """</script>
</head>
<body>
{%app_entry%}
<footer>{%config%}{%scripts%}{%renderer%}</footer>
</body>
</html>"""
)

app = Dash(
    __name__,
    use_pages=True,
    pages_folder=str(PASTA / "pages"),
    assets_folder=str(PASTA / "assets"),
    external_stylesheets=[FONTES],
    title="Visor Maria",
    # O Dash aceita None (desliga o "Updating..." no título), mas o tipo diz str.
    update_title=None,  # type: ignore[arg-type]
    index_string=PAGINA,
    meta_tags=[{"name": "viewport", "content": "width=device-width, initial-scale=1"}],
    # Os botões de tema moram no cabeçalho de cada tela, que entra e sai com a página.
    suppress_callback_exceptions=True,
)
server = app.server


# A tela Infra virou parte do Sistema em 24/11 (docs/decisoes.md): quem tem o endereço
# antigo salvo cai no Sistema, com o mesmo filtro de dia do link (?dia=...).
def infra_virou_sistema() -> Response:
    consulta = request.query_string.decode()
    return redirect(ENDERECO_DO_SISTEMA + (f"?{consulta}" if consulta else ""), code=301)


server.add_url_rule(ENDERECO_DA_INFRA, "infra_virou_sistema", infra_virou_sistema)


# Pedido de 02/12 (produção lenta ao abrir e trocar de tela): toda requisição acima de
# LENTA_S vira uma linha no log do Visor, com o endereço e o callback, nunca quem abriu.
# Como aviso: só aviso chega ao grupo de logs (login.registrar_acesso).
LENTA_S = 3.0
MARCA_DA_LENTA = "visor_lento"


def _marcar_o_comeco() -> None:
    g.comeco = time.perf_counter()


def _avisar_se_lenta(_erro: BaseException | None) -> None:
    comeco = g.get("comeco")
    if comeco is not None and (segundos := time.perf_counter() - comeco) >= LENTA_S:
        corpo = request.get_json(silent=True) if request.is_json else None
        saida = str(corpo.get("output", ""))[:120] if isinstance(corpo, dict) else ""
        logging.getLogger(__name__).warning("%s segundos=%.1f caminho=%s saida=%s", MARCA_DA_LENTA, segundos, request.path, saida)


# Antes do login (login.instalar, abaixo): a conta começa no primeiro passo do pedido.
# No fim, pelo teardown, e não pelo after_request: o pedido que termina em erro também conta.
server.before_request(_marcar_o_comeco)
server.teardown_request(_avisar_se_lenta)


# Login com a conta Google, só para os e-mails da lista (login.py). Ligado na imagem
# Docker (PAINEL_LOGIN=cognito); rodando na máquina, sem a variável, fica desligado.
login.instalar(server)

# O conector de IA (MCP) em /mcp: o mesmo login, pelo token que o Cognito dá à IA (conector_ia.py).
conector_ia.instalar(server)

# As imagens das novidades que estão no S3 privado, entregues a quem passou pelo login.
imagens_das_novidades.instalar(server)

# Falha na subida, e não na primeira tela, se PAINEL_FONTE pedir uma fonte que não existe.
obter_fonte()

# Enquanto a fonte for a simulada, nenhum número é medido, e toda tela diz isso
# no topo (aprovado em 26/10). A faixa some quando a fonte real for ligada.
FAIXA_DE_SIMULADO = html.P(
    [html.Strong("Dados simulados:"), " nenhum número desta tela é medido. Eles só servem para conferir o desenho."],
    className="faixa-de-simulado",
    role="note",
)

# Quem acaba de baixar o painel e roda sem credencial da AWS vê quase toda tela
# vazia (a Agora inteira); a faixa diz por quê e o que fazer, antes de cada quadro.
FAIXA_SEM_AWS = html.P(
    [
        html.Strong("Sem acesso à AWS:"),
        " esta máquina não tem credencial da AWS, então os números que vêm do CloudWatch não aparecem; só os do GitHub. "
        "Faça o login e reinicie o painel (README, em Primeira vez), ou rode com PAINEL_FONTE=simulado para ver o desenho.",
    ],
    className="faixa-de-simulado",
    role="note",
)
if sem_credencial_da_aws():
    logging.getLogger(__name__).warning("Sem credencial da AWS nesta máquina: os quadros do CloudWatch vão aparecer sem número (README, em Primeira vez).")

DADOS_DA_SESSAO: dict[str, Any] = {"data-inatividade": f"{login.inatividade_s():g}", "data-login": "1" if login.login_ligado() else "0"}

app.layout = html.Div(
    [
        dcc.Location(id="url"),
        dcc.Store(id="tela-registrada"),
        # Um tema só, o claro do canvas (30/11): o seletor saiu. O Store fica, porque os gráficos o leem.
        dcc.Store(id="tema", data="claro"),
        dcc.Interval(id="relogio", interval=ATUALIZACAO_MS),
        # Para assets/sessao.js (pedido de 04/12): o limite sem mexer, em segundos (0 desliga), e se há login.
        html.Div(id="sessao", hidden=True, **DADOS_DA_SESSAO),
        *menu(),
        html.Main(
            [
                # 14/12: a barra do topo, com o sino e o perfil (componentes/menu.py).
                topo_da_tela(),
                FAIXA_DE_SIMULADO if fonte_simulada_ligada() else None,
                FAIXA_SEM_AWS if sem_credencial_da_aws() else None,
                dash.page_container,
            ],
            id="conteudo",
            className="conteudo",
        ),
    ],
    className="moldura",
)


@callback(Output("tela-registrada", "data"), Input("url", "pathname"))
def registrar_a_tela(caminho: str | None) -> str | None:
    """Cada tela aberta, para a tela Acessos e mudanças: o endereço na linha anônima (30/11) e, com
    login, também na linha com quem abriu e o papel, que só a administração vê (04/12)."""
    if caminho and not caminho.startswith(("/login", "/auth", "/sair", "/saiu", "/_")):
        tela = caminho.rstrip("/") or "/"
        login.registrar_acesso("tela_aberta", tela)
        email = session.get("email") if login.login_ligado() else None
        if isinstance(email, str) and email:
            login.registrar_quem("tela_aberta", tela, conector_ia.papel_na_tela(email), email)
    return caminho


@callback(
    Output("topo-perfil-nome", "children"),
    Output("topo-perfil-email", "children"),
    Output("topo-perfil-email", "title"),
    Output("topo-perfil-inicial", "children"),
    Output("topo-perfil-foto", "children"),
    Input("url", "pathname"),
)
def mostrar_quem_entrou(_caminho: str | None) -> tuple[Any, ...]:
    """O perfil do topo e o menu mostram quem entrou (14/12): o nome e o sobrenome, o e-mail e a foto da conta Google,
    guardados na sessão pelo login; sem login, que não há conta."""
    ligado = login.login_ligado()
    email, nome, foto = (session.get(k) if ligado else None for k in ("email", "nome", "foto"))
    quem, endereco, circulo, circulo_grande, _ = quem_mostrar(
        email if isinstance(email, str) and email else None,
        nome if isinstance(nome, str) else "",
        foto if isinstance(foto, str) else "",
    )
    # O e-mail fica numa linha só e, se não couber, aparece inteiro ao passar o mouse (title).
    return quem, endereco, endereco, circulo, circulo_grande


@callback(Output("topo-ajuda-passos", "data"), Input("url", "pathname"))
def preparar_a_ajuda(caminho: str | None) -> list[dict[str, Any]]:
    """Os passos do tour do "?" (15/12): a ficha do guia da tela aberta, trocada a cada tela."""
    return passos_do_tour(caminho, GUIA_DE_ESTUDO)


# O "?" abre o tour (navegador.TOUR); o servidor não entra.
clientside_callback(
    navegador.ABRIR_TOUR, Output("topo-ajuda", "title"), Input("topo-ajuda", "n_clicks"), State("topo-ajuda-passos", "data"), prevent_initial_call=True
)


clientside_callback(
    navegador.ALTERNAR_MENU,
    Output("menu", "className"),
    Output("menu-fundo", "className"),
    Output("menu-botao", "aria-expanded"),
    Input("menu-botao", "n_clicks"),
    Input("menu-fundo", "n_clicks"),
    Input("url", "pathname"),
    State("menu", "className"),
)

# #92: recolher o menu aos símbolos (o estado vai para <html data-menu>, que o CSS lê).
clientside_callback(
    navegador.RECOLHER_MENU,
    Output("menu-recolher", "aria-expanded"),
    Output("menu-recolher", "title"),
    Output("menu-recolher", "aria-label"),
    Input("menu-recolher", "n_clicks"),
    Input("menu-fundo", "n_clicks"),
    Input("url", "pathname"),
)

clientside_callback(
    navegador.TROCAR_VISAO,
    Output("visao", "data"),
    Output("menu-gestao", "className"),
    Output("menu-tecnica", "className"),
    Output("visao-gestao", "className"),
    Output("visao-tecnica", "className"),
    Output("visao-gestao", "aria-pressed"),
    Output("visao-tecnica", "aria-pressed"),
    Input("visao-gestao", "n_clicks"),
    Input("visao-tecnica", "n_clicks"),
    Input("url", "pathname"),
    State("visao", "data"),
    State("visao-caminhos", "data"),
)

clientside_callback(
    navegador.MARCAR_TELA_ATUAL,
    Output({"tipo": "menu-link", "caminho": ALL}, "className"),
    Input("url", "pathname"),
    State({"tipo": "menu-link", "caminho": ALL}, "id"),
)


# Ao abrir o painel, e ao trocar de tela, as outras telas são montadas por trás
# (dados/telas.py, `aquecer`): o primeiro clique em cada uma não espera consulta.
def paginas_para_aquecer() -> list[dict[str, Any]]:
    """As telas que o aquecimento monta, a entrada primeiro. As "em breve" do menu ficam de fora (07/12): a QA lê
    os jobs de todas as execuções do CI desde 13/11, e montá-la na subida ocupava as vagas do GitHub enquanto a
    primeira pessoa esperava a tela dela (99 s logo depois da publicação de 07/12, às 11:24)."""
    paginas = [p for p in dash.page_registry.values() if callable(p.get("layout")) and p.get("name") not in EM_BREVE]
    return sorted(paginas, key=lambda p: p["path"] != "/")


@callback(Input("url", "pathname"))
def aquecer_as_outras_telas(caminho: str | None) -> None:
    aquecer(pagina["layout"] for pagina in paginas_para_aquecer() if pagina["path"] != caminho)


ARQUIVO_DO_AQUECIMENTO = "aquecimento-na-subida"


def aquecer_na_subida(pasta: Path | None = None) -> bool:
    """Monta as telas por trás assim que o servidor sobe, a entrada primeiro; True se este processo ficou com a tarefa.

    02/12: o cache fica no contêiner e começa vazio a cada publicação e a cada manhã (a instância
    liga às 8h). A primeira abertura da entrada esperava 80 s pela varredura da credencial no
    GitHub. Só um dos processos do gunicorn aquece: o primeiro que criar o arquivo na pasta do cache."""
    marca = (pasta or pasta_padrao()) / ARQUIVO_DO_AQUECIMENTO
    try:
        marca.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.close(os.open(marca, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except FileExistsError:
        return False
    return aquecer(pagina["layout"] for pagina in paginas_para_aquecer())


# Só na imagem Docker (PAINEL_AQUECER_NA_SUBIDA=1): na máquina e nos testes, o painel sobe sem consultar.
if os.environ.get("PAINEL_AQUECER_NA_SUBIDA") == "1":
    aquecer_na_subida()


if __name__ == "__main__":
    # PAINEL_DEPURACAO=1 liga o recarregamento e a barra de depuração do Dash.
    app.run(host="127.0.0.1", port=8050, debug=os.environ.get("PAINEL_DEPURACAO") == "1")
