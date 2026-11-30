"""As peças da infraestrutura hora a hora, usadas na tela Sistema.

Vieram da tela Infra (10/11), que se juntou ao Sistema em 24/11: o estado de cada
parte numa hora, o texto que descreve essa hora, os trechos com problema, os 14
dias, o mapa hora a hora com os picos e os gráficos de barras e de linhas. O
estado de cada hora sai dos limites de `dados/modelo.py` (`estado_da_parte`),
escritos em docs/decisoes.md.
"""

from __future__ import annotations

from collections import Counter
from datetime import date, datetime, time, timedelta
from typing import Any

import plotly.graph_objects as go
from dash import html

from painel.componentes import filtro_de_dia, graficos
from painel.componentes.blocos import Tom
from painel.componentes.filtro_de_dia import Filtro
from painel.componentes.formato import contagem, dia_da_semana_e_data, numero, segundos
from painel.dados.fontes import DIAS_DA_INFRA
from painel.dados.modelo import FUSO, PARTES_DA_INFRA, EstadoDaParte, HoraDaInfra, estado_da_parte

TOM_DO_ESTADO: dict[EstadoDaParte, Tom] = {
    EstadoDaParte.BOM: "bom",
    EstadoDaParte.ATENCAO: "atencao",
    EstadoDaParte.RUIM: "ruim",
    EstadoDaParte.SEM_USO: "neutro",
}
NOME_DO_ESTADO = {
    EstadoDaParte.BOM: "estável",
    EstadoDaParte.ATENCAO: "instável",
    EstadoDaParte.RUIM: "com problema",
    EstadoDaParte.SEM_USO: "sem uso",
}
ORDEM_DO_ESTADO = {EstadoDaParte.SEM_USO: 0, EstadoDaParte.BOM: 1, EstadoDaParte.ATENCAO: 2, EstadoDaParte.RUIM: 3}


def pior(*estados: EstadoDaParte) -> EstadoDaParte:
    return max(estados, key=lambda e: ORDEM_DO_ESTADO[e])


def decimal(valor: float, casas: int = 0) -> str:
    return f"{valor:.{casas}f}".replace(".", ",")


def descrever(parte: str, h: HoraDaInfra) -> str:
    """Os números da parte naquela hora, como a pessoa lê."""
    if parte == "entrada":
        if not h.pedidos:
            return "nenhum pedido"
        return f"{contagem(h.pedidos, 'pedido', 'pedidos')}; {contagem(h.erros_5xx, 'erro 5xx', 'erros 5xx')} e {numero(h.erros_4xx)} 4xx"
    if parte == "tempo":
        if h.p99 is None:
            return "nenhum pedido medido"
        cortadas = f"; {contagem(h.respostas_cortadas, 'resposta', 'respostas')} acima de 30 s" if h.respostas_cortadas else ""
        return f"99 em cada 100 em até {segundos(h.p99)} s (p99){cortadas}"
    if parte == "containers":
        if h.saudaveis is None:
            return "o balanceador não mandou a contagem"
        texto = f"{decimal(h.saudaveis)} de {decimal(h.desejados or 1)} no ar"
        if h.cpu is not None:
            texto += f"; CPU até {decimal(h.cpu)}%"
        if h.memoria is not None:
            texto += f", memória até {decimal(h.memoria)}%"
        if h.reinicios:
            texto += f"; {contagem(h.reinicios, 'reinício', 'reinícios')}"
        return texto
    if parte == "banco":
        if h.banco_cpu is None:
            return "o banco não mandou ponto"
        texto = f"CPU até {decimal(h.banco_cpu)}%"
        if h.banco_conexoes is not None:
            texto += f"; {decimal(h.banco_conexoes)} conexões"
        if h.banco_memoria_livre is not None:
            texto += f"; {decimal(h.banco_memoria_livre / 1e9, 2)} GB de memória livre"
        return texto
    if parte == "saida":
        return contagem(h.saida_erros, "erro de porta ou pacote perdido", "erros de porta ou pacotes perdidos")
    if parte == "verde":
        return contagem(h.verde_falhas, "consulta com falha", "consultas com falha")
    if parte == "ia":
        return contagem(h.ia_recusas, "chamada recusada ou limitada", "chamadas recusadas ou limitadas") + ", conta inteira"
    if parte == "email":
        return contagem(h.email_erros, "erro da função", "erros da função")
    return ""


def estado_agora(parte: str, horas: list[HoraDaInfra]) -> tuple[EstadoDaParte, str]:
    """O estado de agora: a hora corrente acabou de começar, então vale o pior entre ela e a anterior."""
    ultimas = horas[-2:]
    estado = pior(*(estado_da_parte(parte, h) for h in ultimas))
    texto = descrever(parte, ultimas[-1]) if parte != "tempo" or ultimas[-1].p99 is not None else descrever(parte, ultimas[0])
    return estado, texto


# ── Os 14 dias ────────────────────────────────────────────────────────────


def pior_da_hora(h: HoraDaInfra) -> EstadoDaParte:
    return pior(*(estado_da_parte(p, h) for p in PARTES_DA_INFRA))


def figura_dos_dias(horas: list[HoraDaInfra], escolha: Filtro, tema: str | None, hoje: date) -> go.Figure:
    c = graficos.cores(tema)
    dias = [hoje - timedelta(days=n) for n in range(DIAS_DA_INFRA - 1, -1, -1)]
    ruins, instaveis = Counter[date](), Counter[date]()
    partes_do_dia: dict[date, Counter[str]] = {d: Counter() for d in dias}
    for h in horas:
        dia = h.hora.astimezone(FUSO).date()
        estado = pior_da_hora(h)
        if estado is EstadoDaParte.RUIM:
            ruins[dia] += 1
        elif estado is EstadoDaParte.ATENCAO:
            instaveis[dia] += 1
        for p in PARTES_DA_INFRA:
            if estado_da_parte(p, h) in (EstadoDaParte.RUIM, EstadoDaParte.ATENCAO) and dia in partes_do_dia:
                partes_do_dia[dia][PARTES_DA_INFRA[p][0]] += 1
    meio_dia = [datetime.combine(d, time(12), tzinfo=FUSO) for d in dias]
    quem = [", ".join(f"{nome} ({n} h)" for nome, n in partes_do_dia[d].most_common(3)) or "nada" for d in dias]
    figura = go.Figure()
    for contados, cor, rotulo in ((ruins, "ruim", "horas com problema"), (instaveis, "atencao", "horas instáveis")):
        figura.add_bar(
            x=meio_dia,
            y=[contados[d] for d in dias],
            name=rotulo,
            marker_color=c[cor],
            customdata=quem,
            hovertemplate=f"%{{x|%d/%m}}: %{{y}} {rotulo}<br>%{{customdata}}<extra></extra>",
        )
    figura.update_layout(**graficos.layout_base(tema), barmode="stack", barcornerradius=2, height=210)
    figura.update_xaxes(showgrid=False, fixedrange=True, tickformat="%d/%m")
    figura.update_yaxes(showgrid=True, gridcolor=c["grade"], fixedrange=True, rangemode="tozero", ticksuffix=" h")
    return filtro_de_dia.destacar(figura, escolha, tema)


def _tamanho(parte: str, h: HoraDaInfra) -> int:
    """O número que pesa em cada parte, para o resumo do trecho."""
    return {
        "entrada": h.erros_5xx,
        "tempo": h.respostas_cortadas or 1,
        "containers": 1,
        "banco": 1,
        "saida": h.saida_erros,
        "verde": h.verde_falhas,
        "ia": h.ia_recusas,
        "email": h.email_erros,
    }.get(parte, 1)


def instabilidades(horas: list[HoraDaInfra]) -> list[tuple[datetime, datetime, Counter[str]]]:
    """Os trechos de horas seguidas com alguma parte com problema, do mais novo ao mais velho."""
    trechos: list[tuple[datetime, datetime, Counter[str]]] = []
    for h in sorted(horas, key=lambda x: x.hora):
        ruins = [p for p in PARTES_DA_INFRA if estado_da_parte(p, h) is EstadoDaParte.RUIM]
        if not ruins:
            continue
        quanto = Counter[str]()
        for p in ruins:
            quanto[p] += _tamanho(p, h)
        if trechos and trechos[-1][1] == h.hora:
            inicio, _, junto = trechos[-1]
            trechos[-1] = (inicio, h.hora + timedelta(hours=1), junto + quanto)
        else:
            trechos.append((h.hora, h.hora + timedelta(hours=1), quanto))
    return list(reversed(trechos))


UNIDADE_DO_TRECHO = {
    "entrada": ("erro 5xx", "erros 5xx"),
    "tempo": ("resposta acima de 30 s", "respostas acima de 30 s"),
    "containers": ("hora sem container no ar", "horas sem container no ar"),
    "banco": ("hora com CPU alta", "horas com CPU alta"),
    "saida": ("erro de saída", "erros de saída"),
    "verde": ("falha", "falhas"),
    "ia": ("recusa", "recusas"),
    "email": ("erro", "erros"),
}


def lista_de_instabilidades(horas: list[HoraDaInfra]) -> Any:
    trechos = instabilidades(horas)
    if not trechos:
        return html.P(f"Nenhuma hora com problema nos últimos {DIAS_DA_INFRA} dias.", className="texto-vazio miolo")
    itens = []
    for inicio, fim, quanto in trechos[:12]:
        local, final = inicio.astimezone(FUSO), fim.astimezone(FUSO)
        quando = f"{dia_da_semana_e_data(local.date())}, das {local.hour}h às {final.hour if final.date() == local.date() else 24}h"
        partes = [f"{PARTES_DA_INFRA[p][0]}, {contagem(n, *UNIDADE_DO_TRECHO[p])}" for p, n in quanto.most_common()]
        itens.append(html.Li([html.Strong(quando + ": "), "; ".join(partes)]))
    resto = len(trechos) - 12
    return html.Div(
        [
            html.Ul(itens, className="lista-simples"),
            html.P(f"E mais {contagem(resto, 'trecho', 'trechos')} antes.", className="tom-suave") if resto > 0 else None,
        ],
        className="miolo",
    )


# ── Hora a hora ───────────────────────────────────────────────────────────


def figura_hora_a_hora(horas: list[HoraDaInfra], escolha: Filtro, tema: str | None) -> go.Figure:
    """Uma linha por parte, um quadrado por hora, na cor do estado."""
    c = graficos.cores(tema)
    partes = list(PARTES_DA_INFRA)
    x = [h.hora for h in horas]
    z = [[ORDEM_DO_ESTADO[estado_da_parte(p, h)] for h in horas] for p in partes]
    texto = [[f"{PARTES_DA_INFRA[p][0]}, {h.hora:%Hh}: {NOME_DO_ESTADO[estado_da_parte(p, h)]}<br>{descrever(p, h)}" for h in horas] for p in partes]
    escala = [
        [0.0, c["grade"]],
        [1 / 6, c["grade"]],
        [1 / 6, c["bom"]],
        [0.5, c["bom"]],
        [0.5, c["atencao"]],
        [5 / 6, c["atencao"]],
        [5 / 6, c["ruim"]],
        [1.0, c["ruim"]],
    ]
    figura = go.Figure(
        go.Heatmap(
            x=x,
            y=[PARTES_DA_INFRA[p][0] for p in partes],
            z=z,
            zmin=0,
            zmax=3,
            colorscale=escala,
            showscale=False,
            xgap=2,
            ygap=2,
            text=texto,
            hovertemplate="%{text}<extra></extra>",
        )
    )
    figura.update_layout(**graficos.layout_base(tema), height=40 * len(partes) + 40)
    figura.update_xaxes(showgrid=False, fixedrange=True, tickformat="%Hh")
    figura.update_yaxes(fixedrange=True, autorange="reversed", automargin=True)
    escolhida = escolha.quando if isinstance(escolha.quando, datetime) else None
    if escolhida is not None:
        figura.add_vrect(
            x0=escolhida - timedelta(minutes=30), x1=escolhida + timedelta(minutes=30), line={"color": c["texto"], "width": 1}, fillcolor="rgba(0,0,0,0)"
        )
    return figura


def picos(horas: list[HoraDaInfra]) -> html.Ul:
    """A pior hora de cada parte na janela, com os números dela."""
    medida: dict[str, Any] = {
        "entrada": lambda h: h.erros_5xx,
        "tempo": lambda h: h.p99 or 0,
        "containers": lambda h: (-(h.saudaveis or 0), h.cpu or 0),
        "banco": lambda h: h.banco_cpu or 0,
        "saida": lambda h: h.saida_erros,
        "verde": lambda h: h.verde_falhas,
        "ia": lambda h: h.ia_recusas,
        "email": lambda h: h.email_erros,
    }
    itens = []
    for parte, (nome, _, _) in PARTES_DA_INFRA.items():
        hora = max(horas, key=lambda h: (ORDEM_DO_ESTADO[estado_da_parte(parte, h)], medida[parte](h)))
        estado = estado_da_parte(parte, hora)
        if estado in (EstadoDaParte.BOM, EstadoDaParte.SEM_USO):
            texto = "sem pico: estável a janela toda" if estado is EstadoDaParte.BOM else "sem uso na janela"
            itens.append(
                html.Li([html.Span(className="ponto tom-bom" if estado is EstadoDaParte.BOM else "ponto tom-neutro"), html.Strong(nome + ": "), texto])
            )
            continue
        local = hora.hora.astimezone(FUSO)
        itens.append(
            html.Li(
                [
                    html.Span(className=f"ponto tom-{TOM_DO_ESTADO[estado]}"),
                    html.Strong(nome + ": "),
                    f"pico às {local.hour}h de {local:%d/%m}, {descrever(parte, hora)}",
                ]
            )
        )
    return html.Ul(itens, className="lista-de-picos")


# ── Os gráficos de cada parte ─────────────────────────────────────────────


def base(figura: go.Figure, tema: str | None, sufixo: str = "", altura: int = 200) -> go.Figure:
    c = graficos.cores(tema)
    figura.update_layout(**graficos.layout_base(tema), height=altura, separators=",.")
    figura.update_xaxes(showgrid=False, fixedrange=True, tickformat="%Hh")
    figura.update_yaxes(showgrid=True, gridcolor=c["grade"], fixedrange=True, rangemode="tozero", ticksuffix=sufixo)
    return figura


def barras(horas: list[HoraDaInfra], series: list[tuple[str, str, str]], escolha: Filtro, tema: str | None) -> go.Figure:
    """Barras empilhadas por hora: (campo, cor, rótulo)."""
    c = graficos.cores(tema)
    figura = go.Figure()
    for campo, cor, rotulo in series:
        figura.add_bar(
            x=[h.hora for h in horas],
            y=[getattr(h, campo) for h in horas],
            name=rotulo,
            marker_color=c[cor],
            customdata=[h.hora.isoformat() for h in horas],
            hovertemplate=f"%{{x|%Hh}}: %{{y}} {rotulo}<extra></extra>",
        )
    figura.update_layout(barmode="stack", barcornerradius=2)
    return filtro_de_dia.destacar_hora(base(figura, tema), escolha)


def linhas(horas: list[HoraDaInfra], series: list[tuple[str, str, str]], tema: str | None, sufixo: str, limite: float | None = None) -> go.Figure:
    """Uma linha por campo, hora a hora: (campo, cor, rótulo). O limite entra quando os valores chegam perto dele."""
    c = graficos.cores(tema)
    figura = go.Figure()
    for campo, cor, rotulo in series:
        figura.add_scatter(
            x=[h.hora for h in horas],
            y=[getattr(h, campo) for h in horas],
            mode="lines+markers",
            line={"color": c[cor]},
            marker={"size": 7},
            name=rotulo,
            customdata=[h.hora.isoformat() for h in horas],
            hovertemplate=f"%{{x|%Hh}}, {rotulo}: %{{y:.1f}}{sufixo}<extra></extra>",
        )
    base(figura, tema, sufixo)
    if limite is not None and max((getattr(h, s[0]) or 0 for h in horas for s in series), default=0) >= limite / 2:
        figura.add_hline(y=limite, line={"color": c["ruim"], "dash": "dash", "width": 1})
    return figura


def legenda(series: list[tuple[str, str, str]], extra: str | None = None) -> html.Div:
    itens = [html.Span([html.Span(className=f"legenda-cor tom-{cor}"), rotulo]) for _, cor, rotulo in series]
    if extra:
        itens.append(html.Span([html.Span(className="legenda-cor tom-ruim"), extra]))
    return html.Div(itens, className="legenda")
