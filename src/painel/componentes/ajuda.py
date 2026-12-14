"""A ajuda desta tela (14/12, pedido da Nicole): o botão "?" da barra do topo abre a ficha do guia da tela aberta.

O conteúdo é o mesmo do Guia do Visor (painel/guia): para que a tela serve, como usar (as tarefas, passo a passo) e o
que mostra cada quadro. Nada de IA nem de dado: só o texto do guia, achado pelo endereço da tela (`achar_tela`).
"""

from __future__ import annotations

from typing import Any

from dash import html

from painel.guia import achar_tela

QUANTAS_TAREFAS = 3  # as primeiras; o resto fica no Guia do Visor


def ajuda_da_tela(caminho: str | None, guia_completo: str) -> list[Any]:
    """A ficha da tela no endereço `caminho`, ou um aviso com o link do guia quando a tela não tem ficha."""
    tela = achar_tela(caminho or "/")
    if tela is None and (caminho or "").strip("/").count("/") >= 1:
        # Uma página de dentro sem ficha própria (/notificacoes/todas) usa a ficha da tela de cima.
        tela = achar_tela("/" + (caminho or "").split("?")[0].strip("/").rsplit("/", 1)[0])
    link = html.A("Abrir o Guia do Visor", href=guia_completo, target="_blank", rel="noopener noreferrer", className="topo-ajuda-guia")
    if tela is None:
        return [
            html.P("Ajuda", className="topo-ajuda-sobre"),
            html.P("Esta tela ainda não tem ficha no guia.", className="topo-ajuda-frase"),
            link,
        ]
    partes: list[Any] = [
        html.P("AJUDA DESTA TELA", className="topo-ajuda-sobre"),
        html.H2(tela.nome, className="topo-ajuda-nome"),
        html.P(tela.em_uma_frase, className="topo-ajuda-frase"),
    ]
    if tela.quando_usar:
        partes += [html.H3("Quando usar", className="topo-ajuda-titulo"), html.P(tela.quando_usar, className="topo-ajuda-texto")]
    if tela.tarefas:
        partes.append(html.H3("Como usar", className="topo-ajuda-titulo"))
        for tarefa in tela.tarefas[:QUANTAS_TAREFAS]:
            partes.append(
                html.Details(
                    [html.Summary(tarefa.titulo, className="topo-ajuda-tarefa"), html.Ol([html.Li(p) for p in tarefa.passos], className="topo-ajuda-passos")],
                    className="topo-ajuda-item",
                )
            )
    if tela.quadros:
        partes.append(html.H3("O que tem na tela", className="topo-ajuda-titulo"))
        partes.append(
            html.Ul(
                [html.Li([html.Strong(q.nome), html.Span(f": {q.mostra}")]) for q in tela.quadros],
                className="topo-ajuda-quadros",
            )
        )
    partes.append(link)
    return partes
