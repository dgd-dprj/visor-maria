"""Regras e cores de gráfico que valem para todas as telas.

Produção trocou de versão em 23/10, às 12:31 (Brasília): TypeScript antes,
Python depois. Toda série que cruza esse horário leva uma marca vertical nele,
porque alguns números mudam de sentido no corte (antes dele, "RG não encontrado"
inclui as recusas de credencial do incidente de 22 e 23/10).

As cores dos gráficos repetem as de painel.css: o Plotly não lê variáveis CSS,
então o gráfico é refeito quando o tema muda. Mudou uma, mude a outra.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import plotly.graph_objects as go
from dash import dcc

from painel.dados.modelo import FUSO

CORTE_DE_VERSAO = datetime(2026, 10, 23, 12, 31, tzinfo=FUSO)
TEXTO_DO_CORTE = "Versão Python a partir daqui"

CORES = {
    "escuro": {
        "texto": "#e8ece9",
        "suave": "#8b9590",
        "grade": "#1f2925",
        "bom": "#3ddc84",
        "ruim": "#ff6b5e",
        "atencao": "#f5b731",
        "outro": "#56615c",
        "azul": "#3bbfd8",
        "rosa": "#e05a8f",
    },
    # Claro, o padrão desde o layout novo (27/11): a paleta da Nicole, #ffffff, #114e2f,
    # #9b8748 e #ccc692, com as cores de estado de sempre (erro, atenção, informação).
    "claro": {
        "texto": "#1d2a24",
        "suave": "#55605a",
        "grade": "#e6e9e2",
        "bom": "#114e2f",
        "ruim": "#b3261e",
        "atencao": "#c98a12",
        "outro": "#c9cec5",
        "azul": "#2f6f8f",
        "rosa": "#9b8748",
        "dourado": "#9b8748",
    },
    "noturno": {
        "texto": "#e6d9c3",
        "suave": "#9a8f7c",
        "grade": "#2a241c",
        "bom": "#7cc48f",
        "ruim": "#e0786a",
        "atencao": "#e0b45a",
        "outro": "#5c5446",
        "azul": "#7fb3c2",
        "rosa": "#d68aa3",
    },
}
TEMA_PADRAO = "claro"


def cores(tema: str | None) -> dict[str, str]:
    return CORES.get(tema or TEMA_PADRAO, CORES[TEMA_PADRAO])


def cruza_o_corte(inicio: datetime, fim: datetime) -> bool:
    return inicio <= CORTE_DE_VERSAO <= fim


def marcar_corte_de_versao(figura: go.Figure, inicio: datetime, fim: datetime, cor: str = "#8b9590") -> go.Figure:
    if cruza_o_corte(inicio, fim):
        figura.add_vline(x=CORTE_DE_VERSAO, line_dash="dot", line_width=1, line_color=cor)
        figura.add_annotation(
            x=CORTE_DE_VERSAO,
            y=1,
            yref="paper",
            text=TEXTO_DO_CORTE,
            showarrow=False,
            xanchor="left",
            yanchor="bottom",
            font={"size": 11, "color": cor},
        )
    return figura


def responsivo(figura: go.Figure) -> dict[str, Any]:
    """O gráfico acompanha a largura da caixa e da janela (30/11: sem isto, ele guarda a largura
    de quando foi desenhado e vaza da caixa ao mudar a tela). O Dash, com `responsive`, tira a
    altura da figura: ela vai no estilo da caixa."""
    altura = figura.layout.height
    return {"responsive": True, "style": {"height": f"{altura}px", "width": "100%"} if altura else {"width": "100%"}}


def caixa(**argumentos: Any) -> dcc.Graph:
    """Um dcc.Graph que acompanha a largura da caixa (`responsivo`)."""
    return dcc.Graph(**argumentos, **responsivo(argumentos["figure"]))


def layout_base(tema: str | None) -> dict[str, object]:
    c = cores(tema)
    return {
        "paper_bgcolor": "rgba(0,0,0,0)",
        "plot_bgcolor": "rgba(0,0,0,0)",
        "font": {"family": "Archivo, system-ui, sans-serif", "color": c["suave"], "size": 12},
        "margin": {"l": 0, "r": 0, "t": 22, "b": 0},
        "showlegend": False,
        "hoverlabel": {"font": {"family": "Archivo, system-ui, sans-serif"}},
    }
