"""Tela Sistema: está estável, e por que está assim?

A tela Infra (10/11) entrou aqui em 24/11, por decisão da Nicole: as duas telas
repetiam o tempo de resposta p99, a CPU dos containers e os erros. A tela vai do
resumo ao detalhe:

1. Saúde agora: cada parte, nos dois ambientes, com o custo;
2. Tempo de resposta: metade, nove em dez e a mais lenta, e o p99 por hora;
3. Containers: CPU média e no pico, memória no pico e reinícios;
4. Erros, camada por camada: a entrada (CloudFront), o balanceador e a aplicação;
5. Banco das conversas, ao lado dos serviços de fora (7): as partes iguais nos dois ambientes;
6. O Verde: quanto demora, e se falhou ou não achou;
8. Histórico: a instabilidade em 14 dias, os trechos com problema e o hora a hora;
9. Entregas e rotinas.

O ambiente é filtro, no cabeçalho, fora da área que se refaz a cada minuto. "Saúde
agora" é a exceção, de propósito: os dois ambientes lado a lado. O gasto de IA dia a
dia fica na tela Custos da Aplicação, e as requisições por hora, na Agora.

Duas diferenças do rascunho, por falta de fonte:
- "Prazo para a Tykhe" não tem número: o contrato não define prazo
  (docs/contrato-tykhe.md), e o "10 s sugerido" do rascunho fica como pendência;
- o modelo de conversa e a busca por semelhança são da conta AWS inteira e não
  seguem o filtro de ambiente.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta
from functools import partial
from typing import Any

import dash
import plotly.graph_objects as go
from dash import Input, Output, callback, html

from painel import lateral
from painel.componentes import filtro_de_dia, graficos, infraestrutura
from painel.componentes.blocos import (
    Tom,
    Valor,
    barra_rotulada,
    celula_de_leitura,
    indicador,
    lista_de_fontes,
    ponto,
    quadro,
)
from painel.componentes.cabecalho import cabecalho, filtro_de_ambiente
from painel.componentes.filtro_de_dia import Filtro
from painel.componentes.formato import contagem, data_curta, dinheiro, lista, numero, segundos
from painel.componentes.infraestrutura import NOME_DO_ESTADO, TOM_DO_ESTADO
from painel.dados.fontes import DIAS_DA_INFRA
from painel.dados.modelo import (
    FUSO,
    LIMITE_DA_CPU,
    LIMITE_DO_CORTE_S,
    NOME_DO_AMBIENTE,
    PARTES_DA_INFRA,
    Ambiente,
    CpuELatencia,
    Credencial,
    DuracaoDoVerde,
    Estado,
    EstadoDaParte,
    HoraDaInfra,
    Leitura,
    RequisicoesPorHora,
    RespostasComErro,
    ResultadoDoVerde,
    Rotina,
    SaudeServico,
)
from painel.dados.telas import LeiturasDoSistema, dias_passados, ler_sistema, montar_ja, preparar
from painel.lateral import coluna, com_lateral
from painel.precos import Parcela, parcelas

# O endereço antigo da Infra, /infra, leva a esta tela (app.py).
dash.register_page(__name__, path="/sistema", name="Sistema", order=3, title="Sistema · Visor Maria")

TELA = "sistema"
# TIMEOUT_VERDE_S em maria-langgraph-pp/src/maria/integracoes/verde.py: 30 s por tentativa.
PRAZO_DO_VERDE_S = 30.0
NOME_DA_CHAMADA = {
    "pessoa": "Pessoa presa, por RG",
    "processo": "Número de processo",
    "apenado": "Apenado",
    "cep": "Endereço, pelo CEP",
    "encaminhamento": "Encaminhamento",
    "cadastroPessoa": "Cadastro da pessoa",
}
# Os limites dos alertas do Grafana (infra/grafana/alerts/saude-operacional.json na
# maria-langgraph-pp, lido em 29/10): CPU acima de 80% por 5 min, p99 acima de 3 s por 15 min.
LIMITE_DO_P99 = 3.0
COR_DO_AMBIENTE: dict[Ambiente, Tom] = {Ambiente.PRODUCAO: "azul", Ambiente.RELEASE: "rosa"}
CUSTO_NA_FATURA = "na fatura, a medir"


def _janela(dados: LeiturasDoSistema, padrao: str) -> str:
    """A janela padrão do quadro ("nas últimas 24 horas") ou o dia escolhido num gráfico."""
    return padrao if dados.dia is None else f"em {filtro_de_dia.rotulo(dados.dia)}"


def _no_dia(dados: LeiturasDoSistema) -> str:
    """O dia das leituras contadas por dia: "hoje", ou "em 22/11"."""
    return "hoje" if dados.dia is None else f"em {data_curta(filtro_de_dia.dia_de(dados.dia) or dados.agora.date())}"


def _ambiente(dados: LeiturasDoSistema) -> str:
    return NOME_DO_AMBIENTE[dados.ambiente].lower()


def _escolha(dados: LeiturasDoSistema) -> Filtro:
    quando = dados.dia
    return Filtro(filtro_de_dia.dia_de(quando), quando.astimezone(FUSO).hour if isinstance(quando, datetime) else None)


def _ok[T](leitura: Leitura[T]) -> T | None:
    """O valor de uma leitura que deu certo; nenhum, se faltou ou veio vazia."""
    return leitura.valor if leitura.estado is Estado.OK else None


def _destacar_a_hora(figura: go.Figure, escolha: Filtro, tema: str | None) -> go.Figure:
    """Nos gráficos de linha hora a hora: uma faixa sobre a hora escolhida."""
    escolhida = escolha.quando if isinstance(escolha.quando, datetime) else None
    if escolhida is not None:
        figura.add_vrect(x0=escolhida, x1=escolhida + timedelta(hours=1), fillcolor=graficos.cores(tema)["suave"], opacity=0.18, line_width=0)
    return figura


# ── 1. Saúde agora, cada parte nos dois ambientes ─────────────────────────


def _celula_de_agora(parte: str, leitura: Leitura[list[HoraDaInfra]], saude: Leitura[SaudeServico]) -> Any:
    def montar(horas: list[HoraDaInfra]) -> Any:
        estado, texto = infraestrutura.estado_agora(parte, horas)
        if parte == "containers" and saude.estado is Estado.OK and saude.valor is not None:
            s = saude.valor
            resto = texto.split("; ", 1)[1:]
            texto = "; ".join([f"{s.hosts_saudaveis} de {s.hosts_desejados} no ar agora", *resto])
            if s.hosts_saudaveis < 1:
                estado = EstadoDaParte.RUIM
        return ponto(NOME_DO_ESTADO[estado], TOM_DO_ESTADO[estado], texto)

    return celula_de_leitura(leitura, montar, "sem leitura nas últimas 24 horas")


def _celula[T](leitura: Leitura[T], montar: Callable[[T | None], Any]) -> Any:
    """Uma célula em que a leitura vazia quer dizer "nada aconteceu"; só a falha vira aviso."""
    if leitura.estado is Estado.INDISPONIVEL:
        return html.P("não deu para ler", className="texto-aviso", title=leitura.motivo or "")
    return montar(leitura.valor)


def _celula_da_credencial(leitura: Leitura[Credencial], agora: datetime) -> Any:
    def montar(credencial: Credencial) -> Any:
        faltam = (credencial.valida_ate.date() - agora.date()).days
        if faltam < 0:
            return ponto("vencida", "ruim", f"venceu em {data_curta(credencial.valida_ate)}")
        tom: Tom = "atencao" if faltam <= 7 else "bom"
        vence = "vence hoje" if faltam == 0 else f"vence em {contagem(faltam, 'dia', 'dias')}"
        return ponto("vence logo" if faltam <= 7 else "válida", tom, f"vale até {data_curta(credencial.valida_ate)}; {vence}")

    return celula_de_leitura(leitura, montar, "sem leitura da validade")


def _linha(nome: str, faz: str, celulas: list[Any], custo: str) -> html.Tr:
    """Uma parte: uma célula por ambiente, ou uma só nas duas colunas (a mesma nos dois, ou só a do filtro)."""
    por_ambiente = [html.Td(celulas[0], colSpan=2)] if len(celulas) == 1 else [html.Td(c) for c in celulas]
    return html.Tr(
        [
            html.Th([html.P(nome, className="etapa-nome"), html.P(faz, className="etapa-faz")], scope="row", className="com-explicacao"),
            *por_ambiente,
            html.Td(custo, className="etapa-detalhe"),
        ]
    )


def _linha_da_infra(dados: LeiturasDoSistema, parte: str, custo: str) -> html.Tr:
    nome, faz, junto = PARTES_DA_INFRA[parte]
    celulas = [_celula_de_agora(parte, dados.dos_dois[a], dados.saude[a]) for a in Ambiente]
    return _linha(nome, faz + ("; a mesma nos dois ambientes" if junto else ""), celulas, custo)


def _linhas_da_saude(dados: LeiturasDoSistema) -> list[html.Tr]:
    no_dia, ambiente = _no_dia(dados), NOME_DO_AMBIENTE[dados.ambiente]
    do_filtro = f"{ambiente}, {no_dia}: "
    gasto = _ok(dados.gasto)
    custo = parcelas(gasto) if gasto else None
    sem_gasto = "não deu para ler" if dados.gasto.estado is Estado.INDISPONIVEL else f"nada {no_dia}"

    def funcoes(erros: Any) -> Any:
        falhas = {e.funcao: e.falhas for e in erros or [] if e.falhas}
        if not falhas:
            return ponto(NOME_DO_ESTADO[EstadoDaParte.BOM], "bom", do_filtro + "nenhuma falha")
        texto = f"{contagem(sum(falhas.values()), 'falha', 'falhas')}: {lista([f'{f} ({n})' for f, n in falhas.items()])}"
        return ponto(NOME_DO_ESTADO[EstadoDaParte.ATENCAO], "atencao", do_filtro + texto)

    def busca(valor: Any) -> Any:
        tokens = valor.busca if valor else 0
        if not tokens:
            return ponto(NOME_DO_ESTADO[EstadoDaParte.SEM_USO], "neutro", f"nenhum token {no_dia}")
        return ponto("em uso", "neutro", f"{numero(tokens)} tokens {no_dia}, conta inteira; sem registro de erro próprio")

    def whatsapp(envios: Any) -> Any:
        if not envios:
            return ponto(NOME_DO_ESTADO[EstadoDaParte.SEM_USO], "neutro", do_filtro + "nenhum envio direto; quem entrega é a Tykhe")
        ok = sum(e.vezes for e in envios if e.evento == "whatsapp_envio_ok")
        falharam = sum(e.vezes for e in envios if e.evento != "whatsapp_envio_ok")
        estado = EstadoDaParte.ATENCAO if falharam else EstadoDaParte.BOM
        texto = f"{contagem(ok, 'mensagem enviada', 'mensagens enviadas')}; {contagem(falharam, 'não entregue', 'não entregues')}"
        return ponto(NOME_DO_ESTADO[estado], TOM_DO_ESTADO[estado], do_filtro + texto)

    def github(rotinas: Any) -> Any:
        quebradas = [r.nome for r in rotinas or [] if r.falhando_desde is not None]
        if quebradas:
            return ponto(NOME_DO_ESTADO[EstadoDaParte.RUIM], "ruim", f"falhando: {lista(quebradas)}")
        if not rotinas:
            return ponto(NOME_DO_ESTADO[EstadoDaParte.SEM_USO], "neutro", "nenhuma rotina rodou")
        return ponto(NOME_DO_ESTADO[EstadoDaParte.BOM], "bom", f"{contagem(len(rotinas), 'rotina', 'rotinas')}; todas passaram na última vez")

    return [
        _linha_da_infra(dados, "entrada", CUSTO_NA_FATURA),
        _linha_da_infra(dados, "tempo", CUSTO_NA_FATURA),
        _linha_da_infra(dados, "containers", CUSTO_NA_FATURA),
        _linha_da_infra(dados, "banco", CUSTO_NA_FATURA),
        _linha_da_infra(dados, "ia", dinheiro(custo[Parcela.LIDO] + custo[Parcela.ESCRITO]) + f" {no_dia}" if custo else sem_gasto),
        _linha(
            "Funções de IA da Maria",
            "classificar, extrair, reescrever, sumarizar e desambiguar; só o ambiente do filtro",
            [_celula(dados.erros_da_ia, funcoes)],
            "no modelo de IA",
        ),
        _linha(
            "Busca por semelhança",
            "acha o fluxo certo pelo texto livre (embeddings); a mesma nos dois ambientes",
            [_celula(dados.gasto, busca)],
            dinheiro(custo[Parcela.BUSCA]) + f" {no_dia}" if custo else sem_gasto,
        ),
        _linha_da_infra(dados, "verde", "sem custo por consulta"),
        _linha(
            "Credencial do Verde",
            "a chave das consultas, renovada pela conferência diária",
            [_celula_da_credencial(dados.credenciais[a], dados.agora) for a in Ambiente],
            "sem custo",
        ),
        _linha_da_infra(dados, "saida", CUSTO_NA_FATURA),
        _linha_da_infra(dados, "email", CUSTO_NA_FATURA),
        _linha("WhatsApp, envio direto", "manda a resposta à pessoa, no release; só o ambiente do filtro", [_celula(dados.envios, whatsapp)], "fora da AWS"),
        _linha(
            "GitHub",
            "testes, entregas e a conferência diária da credencial; o mesmo nos dois ambientes",
            [_celula(dados.rotinas, github)],
            "fora da AWS",
        ),
    ]


def _saude_agora(dados: LeiturasDoSistema) -> html.Section:
    tabela = html.Table(
        [
            html.Thead(html.Tr([html.Th("Parte"), *(html.Th(NOME_DO_AMBIENTE[a]) for a in Ambiente), html.Th("Custo")])),
            html.Tbody(_linhas_da_saude(dados)),
        ],
        className="tabela tabela-do-caminho",
    )
    explicacao = html.P(
        "Cada peça por onde o atendimento passa, na ordem da mensagem. O estado é o da última hora inteira e da hora que está correndo, "
        "o pior dos dois. O release é a homologação. Estável: nada fora do normal. Instável: algo saiu do normal, sem parar o atendimento. "
        "Com problema: o atendimento foi afetado. As funções de IA e o WhatsApp mostram o ambiente do filtro, no dia. O custo de servidores, "
        "balanceador, banco e rede está na fatura da AWS, que o painel ainda não lê (pendência na tela Custos da Aplicação); o modelo e a "
        "busca são da conta inteira e não seguem o filtro.",
        className="quadro-explicacao miolo",
    )
    leituras: list[Leitura[Any]] = [
        *dados.dos_dois.values(),
        *dados.saude.values(),
        *dados.credenciais.values(),
        dados.erros_da_ia,
        dados.envios,
        dados.gasto,
        dados.rotinas,
    ]
    return quadro("Saúde agora, cada parte", [explicacao, tabela], leituras, dados.agora, lateral="produção e release (homologação)")


# ── 2. Tempo de resposta ──────────────────────────────────────────────────


def _indicadores(dados: LeiturasDoSistema) -> list[html.Section]:
    tempo = dados.tempo

    def valor(campo: str) -> Any:
        def montar() -> Valor:
            assert tempo.valor is not None
            return Valor(segundos(getattr(tempo.valor, campo)), unidade="s")

        return montar

    vazio = f"Nenhuma requisição {_janela(dados, 'nas últimas 24 horas')}."
    return [
        indicador("Metade responde até", "relogio", [tempo], valor("metade_ate"), vazio, dados.agora),
        indicador("Nove em dez até", "relogio", [tempo], valor("nove_em_dez_ate"), vazio, dados.agora),
        indicador("A mais lenta", "relogio", [tempo], valor("mais_lenta"), vazio, dados.agora),
        html.Section(
            [
                html.P("Prazo para a Tykhe", className="indicador-rotulo"),
                html.P("Não combinado", className="indicador-valor indicador-valor-texto"),
                html.P("O contrato não define prazo de resposta. O rascunho sugere 10 s.", className="indicador-legenda"),
                html.P(["sem prazo em ", html.Code("docs/contrato-tykhe.md")], className="fonte-curta"),
            ],
            className="indicador reservado",
        ),
    ]


def _por_ambiente(linhas: list[CpuELatencia], campo: str, tema: str | None, escolha: Filtro, limite: float, sufixo: str, nome: str, casas: str) -> go.Figure:
    """Uma linha por ambiente, hora a hora, com a linha tracejada do limite do alerta."""
    c = graficos.cores(tema)
    figura = go.Figure()
    for ambiente in Ambiente:
        do_ambiente = [x for x in linhas if x.ambiente is ambiente]
        figura.add_scatter(
            x=[x.hora for x in do_ambiente],
            y=[getattr(x, campo) for x in do_ambiente],
            mode="lines+markers",
            line={"color": c[COR_DO_AMBIENTE[ambiente]]},
            # Pontos grandes: o clique numa hora filtra a tela.
            marker={"size": 8},
            name=NOME_DO_AMBIENTE[ambiente].lower(),
            customdata=[x.hora.isoformat() for x in do_ambiente],
            hovertemplate=f"%{{x|%Hh}}, {NOME_DO_AMBIENTE[ambiente].lower()}: {nome} %{{y:{casas}}}{sufixo}<extra></extra>",
        )
    figura.update_layout(**graficos.layout_base(tema), height=220, separators=",.")
    figura.update_xaxes(showgrid=False, fixedrange=True, tickformat="%Hh")
    figura.update_yaxes(showgrid=True, gridcolor=c["grade"], fixedrange=True, rangemode="tozero", ticksuffix=sufixo)
    valores = [v for x in linhas if (v := getattr(x, campo)) is not None]
    # O limite só entra no eixo quando os valores chegam perto dele: CPU de 0,5% contra 80% viraria uma linha reta.
    if max(valores, default=0) >= limite / 2:
        figura.add_hline(y=limite, line={"color": c["ruim"], "dash": "dash", "width": 1})
    return _destacar_a_hora(figura, escolha, tema)


def _resumo_da_cpu(linhas: list[CpuELatencia], ambiente: Ambiente) -> str:
    cpus = [x.cpu for x in linhas if x.ambiente is ambiente and x.cpu is not None]
    if not cpus:
        return f"{NOME_DO_AMBIENTE[ambiente]}: sem ponto de CPU."
    longe = " longe do" if max(cpus) < LIMITE_DA_CPU / 2 else " perto do" if max(cpus) <= LIMITE_DA_CPU else " acima do"
    return f"{NOME_DO_AMBIENTE[ambiente]}: até {segundos(max(cpus))}%,{longe} limite do alerta ({LIMITE_DA_CPU:.0f}%)."


def _resumo_do_p99(linhas: list[CpuELatencia], ambiente: Ambiente) -> str:
    lentas = [x for x in linhas if x.ambiente is ambiente and x.p99 is not None and x.p99 > LIMITE_DO_P99]
    if not lentas:
        return f"{NOME_DO_AMBIENTE[ambiente]}: sempre abaixo de {LIMITE_DO_P99:.0f} s."
    pior = max(lentas, key=lambda x: x.p99 or 0)
    assert pior.p99 is not None
    return f"{NOME_DO_AMBIENTE[ambiente]}: acima de {LIMITE_DO_P99:.0f} s em {contagem(len(lentas), 'hora', 'horas')}; o pior às {pior.hora:%H}h, {segundos(pior.p99)} s."


def _cortadas(dados: LeiturasDoSistema) -> str:
    """As respostas acima de 30 s no ambiente do filtro: quem chamou não recebeu."""
    horas = dados.horas
    if horas.estado is Estado.INDISPONIVEL:
        return "Não deu para contar as respostas acima de 30 s agora."
    total = sum(h.respostas_cortadas for h in horas.valor or [])
    janela = _janela(dados, "nas últimas 24 horas")
    if not total:
        return f"Nenhuma resposta acima de 30 s {janela}, {_ambiente(dados)}."
    return f"{contagem(total, 'resposta', 'respostas')} acima de 30 s {janela}, {_ambiente(dados)}: quem chamou não recebeu (#344)."


def _tempo_por_hora(dados: LeiturasDoSistema, tema: str | None) -> html.Section:
    """A latência p99 do balanceador, dos dois ambientes (o gráfico do Grafana), com o corte de 30 s do CloudFront."""
    leitura, escolha = dados.cpu_e_latencia, _escolha(dados)

    def corpo(linhas: list[CpuELatencia]) -> list[Any]:
        c = graficos.cores(tema)
        figura = _por_ambiente(linhas, "p99", tema, escolha, LIMITE_DO_P99, " s", "p99", ".2f")
        itens = [html.Span([html.Span(className=f"legenda-cor tom-{COR_DO_AMBIENTE[a]}"), NOME_DO_AMBIENTE[a].lower()]) for a in Ambiente]
        if any(forma.type == "line" for forma in figura.layout.shapes):
            itens.append(html.Span([html.Span(className="legenda-cor tom-ruim"), f"limite do alerta ({LIMITE_DO_P99:.0f} s)"]))
        if max((x.p99 for x in linhas if x.p99 is not None), default=0) >= LIMITE_DO_CORTE_S / 2:
            figura.add_hline(y=LIMITE_DO_CORTE_S, line={"color": c["suave"], "dash": "dot", "width": 1})
            itens.append(html.Span([html.Span(className="legenda-cor tom-neutro"), f"corte do CloudFront ({LIMITE_DO_CORTE_S:.0f} s)"]))
        explicacao = (
            "99 em cada 100 respostas saem até esse tempo (p99), pelo balanceador. A metade e nove em dez, acima, são da janela "
            "inteira, pelos registros da Maria. Acima de 30 s, o CloudFront corta a resposta."
        )
        return [
            filtro_de_dia.grafico(TELA, "latencia", figura, por="hora"),
            html.Div(itens, className="legenda"),
            html.Div(
                [html.P(explicacao, className="quadro-explicacao"), *(html.P(_resumo_do_p99(linhas, a), className="quadro-explicacao") for a in Ambiente)]
                + [html.P(_cortadas(dados), className="quadro-explicacao")],
                className="miolo",
            ),
        ]

    vazio = f"O balanceador não mandou ponto {_janela(dados, 'nas últimas 24 horas')}."
    return quadro(
        "Tempo de resposta por hora (p99)",
        celula_de_leitura(leitura, corpo, vazio),
        [leitura, dados.horas],
        dados.agora,
        lateral=f"produção e release; alerta acima de {LIMITE_DO_P99:.0f} s; clique numa hora",
    )


# ── 3. Containers ─────────────────────────────────────────────────────────

SERIES_DOS_CONTAINERS: list[tuple[str, Tom, str]] = [
    ("cpu_media", "bom", "CPU média"),
    ("cpu", "atencao", "CPU no pico"),
    ("memoria", "azul", "memória no pico"),
]


def _figura_dos_containers(medias: list[CpuELatencia], horas: list[HoraDaInfra], escolha: Filtro, tema: str | None) -> go.Figure:
    """A CPU média (AWS/ECS, Average) e os picos de CPU e memória (Maximum) de cada hora, no ambiente do filtro."""
    c = graficos.cores(tema)
    series = [
        ([x.hora for x in medias], [x.cpu for x in medias], SERIES_DOS_CONTAINERS[0]),
        ([h.hora for h in horas], [h.cpu for h in horas], SERIES_DOS_CONTAINERS[1]),
        ([h.hora for h in horas], [h.memoria for h in horas], SERIES_DOS_CONTAINERS[2]),
    ]
    figura = go.Figure()
    for x, y, (_, cor, rotulo) in series:
        figura.add_scatter(
            x=x,
            y=y,
            mode="lines+markers",
            line={"color": c[cor]},
            marker={"size": 7},
            name=rotulo,
            customdata=[t.isoformat() for t in x],
            hovertemplate=f"%{{x|%Hh}}, {rotulo}: %{{y:.1f}}%<extra></extra>",
        )
    infraestrutura.base(figura, tema, "%", altura=220)
    if max((v for _, y, _ in series for v in y if v is not None), default=0) >= LIMITE_DA_CPU / 2:
        figura.add_hline(y=LIMITE_DA_CPU, line={"color": c["ruim"], "dash": "dash", "width": 1})
    return _destacar_a_hora(figura, escolha, tema)


def _containers(dados: LeiturasDoSistema, tema: str | None) -> html.Section:
    escolha, janela, ambiente = _escolha(dados), _janela(dados, "nas últimas 24 horas"), _ambiente(dados)
    medias = [x for x in dados.cpu_e_latencia.valor or [] if x.ambiente is dados.ambiente]
    saude = dados.saude[dados.ambiente]

    def corpo(horas: list[HoraDaInfra]) -> list[Any]:
        figura = _figura_dos_containers(medias, horas, escolha, tema)
        itens = [html.Span([html.Span(className=f"legenda-cor tom-{cor}"), rotulo]) for _, cor, rotulo in SERIES_DOS_CONTAINERS]
        if any(forma.type == "line" for forma in figura.layout.shapes):
            itens.append(html.Span([html.Span(className="legenda-cor tom-ruim"), f"limite do alerta da CPU ({LIMITE_DA_CPU:.0f}%)"]))
        s = _ok(saude)
        no_ar = (
            f"{s.hosts_saudaveis} de {s.hosts_desejados} containers no ar agora."
            if s is not None
            else "Não deu para contar os containers no ar agora."
            if saude.estado is Estado.INDISPONIVEL
            else "O balanceador não contou os containers nos últimos 10 minutos."
        )
        reiniciadas = [h for h in horas if h.reinicios]
        reinicios = (
            f"{contagem(sum(h.reinicios for h in reiniciadas), 'reinício', 'reinícios')} {janela}: "
            + lista([f"{h.hora.astimezone(FUSO):%H}h" for h in reiniciadas])
            + "."
            if reiniciadas
            else f"Nenhum reinício {janela}."
        )
        media = "A CPU média, nos dois ambientes: " + " ".join(_resumo_da_cpu(dados.cpu_e_latencia.valor or [], a) for a in Ambiente)
        explicacao = "CPU e memória usadas pelo serviço, como parte do que ele reserva. A média mostra o uso de sempre; o pico, o pior minuto de cada hora."
        return [
            filtro_de_dia.grafico(TELA, "containers", figura, por="hora"),
            html.Div(itens, className="legenda"),
            html.Div([html.P(t, className="quadro-explicacao") for t in (explicacao, no_ar, reinicios, media)], className="miolo"),
        ]

    return quadro(
        "Containers (ECS)",
        celula_de_leitura(dados.horas, corpo, f"O ECS não mandou ponto {janela}."),
        [dados.horas, dados.cpu_e_latencia, saude],
        dados.agora,
        lateral=f"{ambiente}; clique numa hora",
    )


# ── 4. Erros, camada por camada ───────────────────────────────────────────

SERIES_DA_ENTRADA = [("erros_5xx", "ruim", "erros 5xx"), ("erros_4xx", "atencao", "erros 4xx")]


def _erros_na_entrada(dados: LeiturasDoSistema, tema: str | None) -> html.Section:
    escolha, janela = _escolha(dados), _janela(dados, "nas últimas 24 horas")

    def corpo(horas: list[HoraDaInfra]) -> list[Any]:
        figura = infraestrutura.barras(horas, SERIES_DA_ENTRADA, escolha, tema)
        explicacao = (
            "O CloudFront responde 5xx quando a Maria não responde em 30 s ou está fora do ar: a Tykhe recebe o erro e encaminha a "
            "pessoa ao atendimento humano. Os 4xx incluem a varredura de robôs."
        )
        return [
            filtro_de_dia.grafico(TELA, "entrada", figura, por="hora"),
            infraestrutura.legenda(SERIES_DA_ENTRADA),
            html.P(explicacao, className="quadro-explicacao miolo"),
        ]

    return quadro(
        "Erros na entrada (CloudFront)",
        celula_de_leitura(dados.horas, corpo, f"O CloudFront não mandou ponto {janela}."),
        [dados.horas],
        dados.agora,
        lateral=f"{_ambiente(dados)}; clique numa hora",
    )


def _figura_do_balanceador(horas: list[RequisicoesPorHora], escolha: Filtro, tema: str | None) -> go.Figure:
    """Os erros de servidor (5xx) do balanceador hora a hora, sem as requisições, que ficam na Agora."""
    c = graficos.cores(tema)
    topo = max(3, max((h.erros_de_servidor for h in horas), default=0) + 1)
    figura = go.Figure()
    # Uma coluna clara por hora, atrás: sem erro nenhum, ainda dá para clicar na hora.
    figura.add_bar(
        x=[h.hora for h in horas],
        y=[topo] * len(horas),
        marker={"color": c["grade"], "opacity": 0.45, "line": {"width": 0}},
        customdata=[h.hora.isoformat() for h in horas],
        hovertemplate="%{x|%Hh}<extra></extra>",
    )
    figura.add_bar(
        x=[h.hora for h in horas],
        y=[h.erros_de_servidor for h in horas],
        marker_color=c["ruim"],
        customdata=[h.hora.isoformat() for h in horas],
        hovertemplate="%{x|%Hh}: %{y} erros de servidor<extra></extra>",
    )
    figura.update_layout(barmode="overlay")
    infraestrutura.base(figura, tema)
    figura.update_yaxes(range=[0, topo])
    return filtro_de_dia.destacar_hora(figura, escolha)


def _erros_no_balanceador(dados: LeiturasDoSistema, tema: str | None) -> html.Section:
    escolha, janela = _escolha(dados), _janela(dados, "nas últimas 24 horas")

    def corpo(horas: list[RequisicoesPorHora]) -> list[Any]:
        total = sum(h.erros_de_servidor for h in horas)
        pedidos = f"{numero(sum(h.requisicoes for h in horas))} requisições {janela}, com a varredura de robôs"
        if total:
            pior = max(horas, key=lambda h: h.erros_de_servidor)
            resumo = f"{pedidos}; {contagem(total, 'erro de servidor', 'erros de servidor')}, a pior hora foi a das {pior.hora:%H}h, com {numero(pior.erros_de_servidor)}."
        else:
            resumo = f"{pedidos}; nenhum erro de servidor: o que deu errado não foi a Maria cair."
        explicacao = "O balanceador conta os 5xx que os containers devolveram. A entrada conta também o que passou de 30 s e o que nem chegou aos containers."
        return [
            filtro_de_dia.grafico(TELA, "balanceador", _figura_do_balanceador(horas, escolha, tema), por="hora"),
            html.Div([html.P(t, className="quadro-explicacao") for t in (resumo, explicacao)], className="miolo"),
        ]

    return quadro(
        "Erros no balanceador",
        celula_de_leitura(dados.pedidos, corpo, f"O balanceador não contou requisição {janela}."),
        [dados.pedidos],
        dados.agora,
        lateral=f"{_ambiente(dados)}; erros de servidor por hora",
    )


def _trio_de_erros(erros: RespostasComErro) -> html.Div:
    colunas = (
        ("4xx de gente", erros.de_gente, "neutro"),
        ("4xx de robô", erros.de_robo, "neutro"),
        ("5xx", erros.de_servidor, "ruim"),
    )
    return html.Div(
        [
            html.Div([html.P(rotulo, className="coluna-rotulo"), html.P(numero(valor), className=f"numero-grande tom-{tom if valor else 'neutro'}")])
            for rotulo, valor, tom in colunas
        ],
        className="trio",
    )


def _erros_na_aplicacao(dados: LeiturasDoSistema) -> html.Section:
    leitura = dados.erros
    explicacao = html.P(
        "Contados pelos registros da Maria. Os erros 4xx incluem varredura de robô em caminhos como /.env e phpMyAdmin. Contados juntos, "
        "parecem problema e são ruído: por isso o robô fica numa coluna própria.",
        className="quadro-explicacao",
    )
    corpo = celula_de_leitura(leitura, _trio_de_erros, f"Nenhuma resposta com erro {_janela(dados, 'nas últimas 24 horas')}.")
    return quadro(
        "Erros na aplicação",
        html.Div([corpo, explicacao], className="miolo"),
        [leitura],
        dados.agora,
        lateral=f"{_ambiente(dados)}, {_janela(dados, 'últimas 24 horas')}",
    )


# ── 5. Banco das conversas e 7. Serviços de fora ──────────────────────────

SERIES_DO_BANCO = [("banco_cpu", "azul", "CPU do banco")]
SERIES_DE_FORA = [
    ("verde_falhas", "ruim", "Verde"),
    ("ia_recusas", "rosa", "modelo de IA"),
    ("email_erros", "atencao", "email"),
    ("saida_erros", "azul", "saída (NAT)"),
]


def _conversas_no_banco(dados: LeiturasDoSistema) -> str:
    resumo, no_dia = dados.resumo, _no_dia(dados)
    if resumo.estado is Estado.INDISPONIVEL:
        return "Não deu para ler as conversas agora."
    if resumo.valor is None:
        return f"Nenhuma conversa começou {no_dia}, {_ambiente(dados)}."
    r = resumo.valor
    cortadas = contagem(r.sem_checkpoint, "conversa ficou sem checkpoint", "conversas ficaram sem checkpoint")
    return f"{NOME_DO_AMBIENTE[dados.ambiente]}, {no_dia}: {numero(r.comecaram)} conversas começaram; {cortadas} (cortadas na troca de versão)."


def _banco(dados: LeiturasDoSistema, tema: str | None) -> html.Section:
    janela = _janela(dados, "nas últimas 24 horas")

    def corpo(horas: list[HoraDaInfra]) -> list[Any]:
        ultima = next((h for h in reversed(horas) if h.banco_cpu is not None), None)
        agora = f"Às {ultima.hora.astimezone(FUSO):%H}h, a última hora com ponto: {infraestrutura.descrever('banco', ultima)}." if ultima else ""
        explicacao = "O banco guarda onde cada conversa parou, para continuar depois, e é um só para produção e release."
        return [
            filtro_de_dia.grafico(TELA, "banco", infraestrutura.linhas(horas, SERIES_DO_BANCO, tema, "%", 80.0), por="hora"),
            infraestrutura.legenda(SERIES_DO_BANCO),
            html.Div([html.P(t, className="quadro-explicacao") for t in (explicacao, agora, _conversas_no_banco(dados)) if t], className="miolo"),
        ]

    return quadro(
        "Banco das conversas (RDS)",
        celula_de_leitura(dados.horas, corpo, f"O banco não mandou ponto {janela}."),
        [dados.horas, dados.resumo],
        dados.agora,
        lateral="o mesmo nos dois ambientes; clique numa hora",
    )


def _modelo_no_dia(dados: LeiturasDoSistema) -> str:
    leitura, no_dia = dados.modelo, _no_dia(dados)
    if leitura.estado is Estado.INDISPONIVEL:
        return "Não deu para ler as chamadas ao modelo de conversa agora."
    dia = filtro_de_dia.dia_de(dados.dia) or dados.agora.date()
    modelo = next((m for m in leitura.valor or [] if m.dia == dia), None)
    if modelo is None:
        return f"Nenhuma chamada ao modelo de conversa {no_dia}."
    recusadas = modelo.erros_do_pedido + modelo.erros_do_servico + modelo.limitadas
    return (
        f"Modelo de conversa {no_dia}, na conta inteira: {contagem(modelo.chamadas, 'chamada', 'chamadas')}, {segundos(modelo.demora_media)} s "
        f"por chamada em média, {contagem(recusadas, 'recusada', 'recusadas')}."
    )


def _servicos_de_fora(dados: LeiturasDoSistema, tema: str | None) -> html.Section:
    escolha, janela = _escolha(dados), _janela(dados, "nas últimas 24 horas")

    def corpo(horas: list[HoraDaInfra]) -> list[Any]:
        explicacao = (
            "O Verde é consultado neste ambiente; o modelo de IA (Bedrock), o email ao NUDECON (Lambda) e a saída para a internet (NAT) "
            "são os mesmos nos dois. O Verde fora do ar não é a infraestrutura da Maria, mas para o atendimento do mesmo jeito."
        )
        return [
            filtro_de_dia.grafico(TELA, "de-fora", infraestrutura.barras(horas, SERIES_DE_FORA, escolha, tema), por="hora"),
            infraestrutura.legenda(SERIES_DE_FORA),
            html.Div([html.P(t, className="quadro-explicacao") for t in (explicacao, _modelo_no_dia(dados))], className="miolo"),
        ]

    return quadro(
        "Serviços de fora e a saída para a internet",
        celula_de_leitura(dados.horas, corpo, f"Nenhuma métrica {janela}."),
        [dados.horas, dados.modelo],
        dados.agora,
        lateral=f"{_ambiente(dados)}; falhas por hora",
    )


# ── 6. O Verde ────────────────────────────────────────────────────────────


def _duracao(duracoes: list[DuracaoDoVerde]) -> list[Any]:
    linhas: list[Any] = [
        barra_rotulada(
            NOME_DA_CHAMADA.get(d.chamada, d.chamada),
            f"média {segundos(d.media)} s, máximo {segundos(d.maximo)} s",
            d.media / PRAZO_DO_VERDE_S,
            "bom" if d.maximo < PRAZO_DO_VERDE_S * 0.8 else "atencao",
            marca=d.maximo / PRAZO_DO_VERDE_S,
        )
        for d in sorted(duracoes, key=lambda d: -d.consultas)
    ]
    escala = html.Div([html.Span(f"{s} s") for s in (0, 10, 20, 30)], className="barra-escala mono")
    return [html.Div(linhas, className="lista-de-barras"), escala]


def _quanto_demora(dados: LeiturasDoSistema) -> html.Section:
    leitura = dados.duracao_do_verde
    corpo = celula_de_leitura(leitura, _duracao, f"Ninguém consultou o Verde {_janela(dados, 'nos últimos 7 dias')}.")
    return quadro("Quanto o Verde demora", html.Div(corpo, className="miolo"), [leitura], dados.agora, lateral=f"prazo de {int(PRAZO_DO_VERDE_S)} s")


def _falhou_ou_nao_achou(resultado: ResultadoDoVerde) -> html.Div:
    # A credencial e as buscas que não acharam a pessoa ficam sempre juntas:
    # em 22/10, o "não achou" subiu porque a credencial foi recusada.
    colunas = (
        ("Recusou a credencial", resultado.credencial_recusada, "problema nosso", "ruim"),
        ("Erro do próprio Verde", resultado.erro_do_verde, "problema do outro lado", "neutro"),
        ("Não achou a pessoa", resultado.nao_encontrado, "não é falha", "neutro"),
    )
    return html.Div(
        [
            html.Div(
                [
                    html.P(rotulo, className=f"coluna-rotulo tom-{tom if valor else 'neutro'}"),
                    html.P(numero(valor), className=f"numero-grande tom-{tom if valor else 'neutro'}"),
                    html.P(legenda, className="indicador-legenda"),
                ]
            )
            for rotulo, valor, legenda, tom in colunas
        ]
        + [html.P(f"{numero(resultado.aceitas)} consultas aceitas no mesmo período.", className="indicador-legenda rodape-do-trio")],
        className="trio",
    )


def _verde_falhou(dados: LeiturasDoSistema) -> html.Section:
    leitura = dados.resultado_do_verde
    corpo = celula_de_leitura(leitura, _falhou_ou_nao_achou, f"Ninguém consultou o Verde {_janela(dados, 'nos últimos 7 dias')}.")
    return quadro("O Verde falhou, ou não achou?", html.Div(corpo, className="miolo"), [leitura], dados.agora, lateral=_janela(dados, "últimos 7 dias"))


# ── 8. Histórico ──────────────────────────────────────────────────────────


def _quatorze_dias(dados: LeiturasDoSistema, tema: str | None) -> html.Div:
    leitura, escolha, ambiente = dados.dias, _escolha(dados), _ambiente(dados)

    def grafico(horas: list[HoraDaInfra]) -> list[Any]:
        return [
            filtro_de_dia.grafico(TELA, "dias", infraestrutura.figura_dos_dias(horas, escolha, tema, dados.agora.date())),
            html.Div(
                [
                    html.Span([html.Span(className="legenda-cor tom-ruim"), "horas com problema"]),
                    html.Span([html.Span(className="legenda-cor tom-atencao"), "horas instáveis"]),
                ],
                className="legenda",
            ),
        ]

    vazio = f"Nenhuma métrica nos últimos {DIAS_DA_INFRA} dias."
    return html.Div(
        [
            quadro(
                f"Instabilidade por dia, {DIAS_DA_INFRA} dias",
                celula_de_leitura(leitura, grafico, vazio),
                [leitura],
                dados.agora,
                lateral=f"{ambiente}; clique num dia",
            ),
            quadro(
                "Quando a infraestrutura teve problema",
                celula_de_leitura(leitura, infraestrutura.lista_de_instabilidades, vazio),
                [leitura],
                dados.agora,
                lateral=f"{ambiente}; horas seguidas, da mais nova",
            ),
        ],
        className="grade-dupla",
    )


def _hora_a_hora(dados: LeiturasDoSistema, tema: str | None) -> html.Section:
    escolha, janela = _escolha(dados), _janela(dados, "nas últimas 24 horas")

    def corpo(horas: list[HoraDaInfra]) -> list[Any]:
        estados = (EstadoDaParte.BOM, EstadoDaParte.ATENCAO, EstadoDaParte.RUIM)
        return [
            filtro_de_dia.grafico(TELA, "hora-a-hora", infraestrutura.figura_hora_a_hora(horas, escolha, tema), por="hora"),
            html.Div(
                [html.Span([html.Span(className=f"legenda-cor tom-{TOM_DO_ESTADO[e]}"), NOME_DO_ESTADO[e]]) for e in estados]
                + [html.Span([html.Span(className="legenda-cor tom-outro"), "sem uso"])],
                className="legenda",
            ),
            html.Div([html.P("Os picos", className="rotulo-pequeno"), infraestrutura.picos(horas)], className="miolo"),
        ]

    return quadro(
        "Hora a hora, cada parte",
        celula_de_leitura(dados.horas, corpo, f"Nenhuma métrica {janela}."),
        [dados.horas],
        dados.agora,
        lateral=f"{_ambiente(dados)}, {janela}; passe o mouse para os números; clique numa hora",
    )


# ── 9. Entregas e rotinas ─────────────────────────────────────────────────


def _leitura_da_rotina(rotina: Rotina, agora: Any) -> html.Td:
    if rotina.falhando_desde is not None:
        dias = (agora.date() - rotina.falhando_desde.date()).days
        return html.Td(f"falha todo dia há {contagem(dias, 'dia', 'dias')}", className="tom-ruim")
    if rotina.ultima_falha is not None and agora - rotina.ultima_falha < timedelta(days=7):
        return html.Td(f"voltou a passar; a última falha foi em {data_curta(rotina.ultima_falha)}", className="tom-atencao")
    if rotina.canceladas:
        return html.Td(f"{contagem(rotina.canceladas, 'cancelada', 'canceladas')} pela fila, o que é normal", className="tom-suave")
    return html.Td("saudável", className="tom-suave")


def _rotinas(dados: LeiturasDoSistema) -> html.Section:
    leitura = dados.rotinas

    def tabela(rotinas: list[Rotina]) -> html.Table:
        return html.Table(
            [
                html.Thead(html.Tr([html.Th("Rotina"), html.Th("Passaram", className="numero"), html.Th("Falharam", className="numero"), html.Th("Leitura")])),
                html.Tbody(
                    [
                        html.Tr(
                            [
                                html.Td(r.nome),
                                html.Td(numero(r.passaram), className="numero"),
                                html.Td(numero(r.falharam), className=f"numero {'tom-ruim' if r.falhando_desde else ''}"),
                                _leitura_da_rotina(r, dados.agora),
                            ]
                        )
                        for r in rotinas
                    ]
                ),
            ],
            className="tabela",
        )

    corpo = celula_de_leitura(leitura, tabela, "Nenhuma rotina rodou desde 19/09.")
    return quadro("Entregas e rotinas", corpo, [leitura], dados.agora, lateral="desde 19 de setembro")


# ── Montagem ──────────────────────────────────────────────────────────────


def blocos(ambiente: Ambiente, dia: date | None = None, tema: str | None = None) -> list[Any]:
    dados = ler_sistema(ambiente, dia)
    return [
        _saude_agora(dados),
        html.Div(_indicadores(dados), className="grade-indicadores grade-quatro"),
        html.Div([_tempo_por_hora(dados, tema), _containers(dados, tema)], className="grade-dupla"),
        html.Div([_erros_na_entrada(dados, tema), _erros_no_balanceador(dados, tema), _erros_na_aplicacao(dados)], className="grade-tripla"),
        html.Div([_banco(dados, tema), _servicos_de_fora(dados, tema)], className="grade-dupla"),
        html.Div([_quanto_demora(dados), _verde_falhou(dados)], className="grade-dupla"),
        _quatorze_dias(dados, tema),
        _hora_a_hora(dados, tema),
        _rotinas(dados),
        lista_de_fontes(dados.todas(), dados.agora),
    ]


FILTRADO = "O tempo de resposta, os containers, os erros, o banco, o Verde, os serviços de fora e o hora a hora mostram esse dia; com a hora escolhida, ela fica em destaque."
DE_AGORA = "A saúde agora (menos as funções de IA, a busca e o WhatsApp, que mostram o dia), a instabilidade dos 14 dias e as rotinas continuam sendo de agora."
filtro_de_dia.registrar(TELA, FILTRADO, DE_AGORA)


def _tela(dia: date | None) -> html.Div:
    return html.Div(
        [
            cabecalho(
                "Sistema",
                "Está estável, e por que está assim?",
                [html.Span("Ambiente", className="rotulo-filtro"), filtro_de_ambiente("sistema-ambiente")],
            ),
            filtro_de_dia.armazem(TELA, dia),
            filtro_de_dia.faixa(TELA, dia),
            html.Div(blocos(Ambiente.PRODUCAO, dia), id="sistema-corpo", className="tela-corpo"),
        ],
        className="tela",
    )


# Sem prevent_initial_call: na subida, aplica o tema guardado no navegador aos gráficos.
@callback(
    Output("sistema-corpo", "children"),
    Input("relogio", "n_intervals"),
    Input("sistema-ambiente", "value"),
    Input("tema", "data"),
    filtro_de_dia.entrada(TELA),
)
def atualizar(_: int | None, ambiente: str | None, tema: str | None, dia: str | None) -> list[Any]:
    return blocos(Ambiente(ambiente or Ambiente.PRODUCAO.value), filtro_de_dia.escolhido(dia), tema)


def layout(dia: str | None = None, **_: str) -> html.Div:
    agora = datetime.now(FUSO)
    escolhido = filtro_de_dia.ler(dia, agora)
    # Os 14 dias do tempo de resposta, lidos por trás: o clique num deles já encontra a leitura.
    for passado in dias_passados(14, agora):
        for consulta in ("tempo_de_resposta", "duracao_do_verde", "resultado_do_verde", "respostas_com_erro", "requisicoes_por_hora"):
            preparar(consulta, Ambiente.PRODUCAO, passado)
        preparar("cpu_e_latencia", passado)
    lado = montar_ja(partial(lateral.do_sistema, Ambiente.PRODUCAO, None, Filtro(escolhido)))
    return com_lateral(_tela(escolhido), coluna("sistema-lateral", lado.result()))


# A coluna da direita: a cada minuto, com o tema guardado e com o filtro da tela.
@callback(
    Output("sistema-lateral", "children"),
    Input("relogio", "n_intervals"),
    Input("tema", "data"),
    Input("sistema-ambiente", "value"),
    filtro_de_dia.entrada(TELA),
)
def atualizar_a_lateral(_: int | None, tema: str | None, filtro: str | None, dia: str | None) -> list[Any]:
    return lateral.do_sistema(Ambiente(filtro or Ambiente.PRODUCAO.value), tema, filtro_de_dia.filtro(dia))
