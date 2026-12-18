"""O topo das telas Fluxos da Técnica, igual nas abas (Fluxos.dc.html e Historico.dc.html):
a trilha, o ambiente e o período, o título e as abas.

As abas que ainda não foram feitas aparecem "em breve", sem link. A aba aberta não é link
(o dcc.Link não aceita aria-current), como a tela atual no menu.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from dash import dcc, html

from painel import periodo
from painel.componentes.blocos import aria
from painel.componentes.cabecalho import cabecalho_da_tela, filtro_de_ambiente, filtro_de_periodo
from painel.dados.modelo import NOME_DO_AMBIENTE, Ambiente, nome_do_fluxo

# O nome curto de cada fluxo nos cartões e nas listas, como no canvas.
NOME_CURTO = {"84433c84-4776-4b05-a5a0-af8012d8eced": "Plano de saúde"}


def nome_curto(fluxo: str) -> str:
    return NOME_CURTO.get(fluxo, nome_do_fluxo(fluxo))


def no_ambiente(ambiente: Ambiente) -> str:
    """ "na produção", "no release"."""
    return f"na {NOME_DO_AMBIENTE[ambiente].lower()}" if ambiente is Ambiente.PRODUCAO else f"no {NOME_DO_AMBIENTE[ambiente].lower()}"


RESUMO = "/fluxos"
HISTORICO = "/fluxos/historico"
ABAS = (
    ("Resumo dos fluxos", RESUMO),
    ("Onde param", None),
    ("Triagem", None),
    ("Problemas", None),
    ("Histórico", HISTORICO),
    ("Versões dos fluxos", "/versoes"),
)


def abas(atual: str) -> html.Nav:
    itens: list[Any] = []
    for nome, href in ABAS:
        if href == atual:
            itens.append(html.Span(nome, className="flx-aba flx-aba-atual", **aria(current="page")))
        elif href:
            itens.append(dcc.Link(nome, href=href, className="flx-aba"))
        else:
            itens.append(
                html.Span([nome, html.Small("em breve", className="flx-em-breve")], className="flx-aba flx-aba-desligada", title="Tela ainda não feita")
            )
    return html.Nav(itens, className="flx-abas", **aria(label="Abas da tela Fluxos"))


def cabecalho_da_tela_de_fluxos(
    titulo: str,
    descricao: Any,
    trilha: list[str],
    tela: str,
    id_do_ambiente: str | None,
    id_do_periodo: str,
    agora: datetime,
    padrao: periodo.Escolha = periodo.Escolha.TRINTA_DIAS,
    periodo_e_horas: Any = None,
    classe: str = "",
    icone_do_titulo: Any = None,
) -> html.Div:
    """O cabeçalho padrão (#112) das telas da família Fluxos: o `topo` e o `cabecalho` de antes num só, com o Voltar, a
    trilha, o ícone do menu, o título, a descrição e, à direita, o ambiente e o período (ou o período com as horas)."""
    if periodo_e_horas is not None:
        filtros = [("PERÍODO E HORÁRIO", periodo_e_horas)]
    else:
        filtros = [("PERÍODO", filtro_de_periodo(id_do_periodo, agora, padrao))]
    if id_do_ambiente is not None:
        filtros.insert(0, ("AMBIENTE", filtro_de_ambiente(id_do_ambiente)))
    return cabecalho_da_tela(titulo, descricao, trilha=" · ".join(trilha).upper(), tela=tela, icone_do_titulo=icone_do_titulo, filtros=filtros, classe=classe)
