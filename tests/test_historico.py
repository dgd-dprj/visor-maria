"""Fluxos › Histórico (canvas Historico.dc.html, 02/12): as regras de texto com cada escolha, os
cliques que escolhem e tiram, as semanas contadas do fim, e os números do desenho saindo dos dados."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

import dash
import pytest

from painel.componentes import abas_dos_fluxos
from painel.dados.modelo import FUSO, Ambiente, ContagemNaHora, Estado, HoraDoFluxo, Leitura, MariaPorHora
from painel.dados.simulado import PESSOA_PRESA, PLANO_DE_SAUDE, FonteSimulada
from tests.test_regras_de_texto import _classes, _componentes, _props, _sem_hifen, _textos


def _tela() -> dict[str, Any]:
    return next(p for p in dash.page_registry.values() if p["path"] == abas_dos_fluxos.HISTORICO)["layout"].__globals__


HOJE = datetime.now(FUSO).date()
ESCOLHAS = [
    {},
    {"fluxo": PESSOA_PRESA},
    {"fluxo": PLANO_DE_SAUDE},
    {"dia": (HOJE - timedelta(days=3)).isoformat()},
    {"semana": f"{(HOJE - timedelta(days=6)).isoformat()}:{HOJE.isoformat()}", "fluxo": PESSOA_PRESA},
]


@pytest.mark.parametrize("ambiente", list(Ambiente))
@pytest.mark.parametrize("periodo", ["hoje", "7dias", "30dias", "mes"])
@pytest.mark.parametrize("escolha", ESCOLHAS, ids=["sem", "pessoa presa", "plano de saude", "dia", "semana e fluxo"])
def test_a_tela_com_cada_escolha_segue_as_regras(ambiente: Ambiente, periodo: str, escolha: dict[str, Any], cenario: str) -> None:
    tela = _tela()
    montado = tela["corpo"](tela["ler"](ambiente.value, periodo, None, None), tela["Escolha"].de(escolha))
    textos = list(_textos(montado))
    _sem_hifen(textos)
    assert not [t for t in textos if "sem dados" in t.lower()]
    quadros = [c for c in _componentes(montado) if "quadro" in _classes(c)]
    assert len(quadros) == 4
    for bloco in quadros:
        notas = [c for c in _componentes(bloco) if "fonte-curta" in _classes(c)]
        assert notas and "lido " in "".join(_textos(notas[0]))
    ids = [str(sorted(_props(c)["id"].items())) for c in _componentes(montado) if isinstance(_props(c).get("id"), dict)]
    assert len(ids) == len(set(ids))


def test_a_tela_inteira_e_o_pe_com_as_fontes(cenario: str) -> None:
    layout = next(p for p in dash.page_registry.values() if p["path"] == abas_dos_fluxos.HISTORICO)["layout"]()
    textos = list(_textos(layout))
    _sem_hifen(textos)
    texto = " ".join(textos)
    assert "Histórico" in texto and "De onde vem cada número" in texto
    assert "tela-larga" in str(_props(layout).get("className"))


def test_os_blocos_do_desenho_aparecem_na_ordem() -> None:
    tela = _tela()
    texto = " ".join(_textos(tela["corpo"](tela["ler"]("producao", "30dias", None, None), tela["Escolha"]())))
    ordem = [
        "FILTRO DOS GRÁFICOS",
        "Conversas em 30 dias",
        "Concluídas na Maria",
        "Atendimento humano",
        "Dias sem concluir nenhuma",
        "Conversas por dia, e como terminaram",
        "Parte concluída na Maria, dia a dia",
        "Por fluxo",
        "Semana a semana",
    ]
    assert [texto.index(t) for t in ordem] == sorted(texto.index(t) for t in ordem)
    assert "Clique num dia, numa semana ou num fluxo para filtrar a tela toda." in texto


def test_o_clique_escolhe_e_o_mesmo_clique_tira() -> None:
    tela = _tela()
    Escolha, proxima, clique = tela["Escolha"], tela["proxima"], tela["CLIQUE"]

    def em(o: str, v: str) -> dict[str, Any]:
        return {"tipo": clique, "o": o, "v": v, "k": "barra"}

    dia, semana = "2026-11-19", "2026-11-19:2026-11-25"
    escolha = proxima(Escolha(), em("dia", dia))
    assert escolha == Escolha(dia=dia)
    assert proxima(escolha, em("dia", dia)) == Escolha()
    # A semana tira o dia, e o dia tira a semana.
    escolha = proxima(escolha, em("semana", semana))
    assert escolha == Escolha(semana=semana)
    assert proxima(escolha, em("dia", dia)) == Escolha(dia=dia)
    escolha = proxima(escolha, em("fluxo", PESSOA_PRESA))
    assert escolha == Escolha(semana=semana, fluxo=PESSOA_PRESA)
    assert proxima(escolha, em("tirar", "semana")) == Escolha(fluxo=PESSOA_PRESA)
    assert proxima(escolha, em("tirar", "tudo")) == Escolha()
    assert Escolha.de({"dia": "", "fluxo": 3}) == Escolha()


def test_as_semanas_sao_contadas_do_ultimo_dia_para_tras() -> None:
    semanas = _tela()["semanas"]
    dias = [date(2026, 10, 27) + timedelta(days=n) for n in range(30)]
    partes = semanas(dias)
    assert [len(s) for s in partes] == [7, 7, 7, 7, 2]
    assert partes[0][-1] == date(2026, 11, 25) and partes[0][0] == date(2026, 11, 19)
    assert partes[-1] == [date(2026, 10, 27), date(2026, 10, 28)]


def test_eixo_faixas_e_trechos() -> None:
    tela = _tela()
    topo = tela["topo_das_barras"]
    assert [topo(n) for n in (0, 3, 7, 19, 30, 95, 191, 380, 999)] == [4, 4, 8, 20, 40, 100, 200, 400, 1000]
    assert tela["topo_da_linha"](0.15) == 0.4 and tela["topo_da_linha"](0.55) == 0.6
    assert tela["faixa_curta"]([date(2026, 11, 19), date(2026, 11, 23)]) == "19 a 23/11"
    assert tela["faixa_curta"]([date(2026, 10, 30), date(2026, 11, 2)]) == "30/10 a 02/11"
    blocos = tela["blocos"]([date(2026, 11, 19), date(2026, 11, 20), date(2026, 11, 25)])
    assert [len(b) for b in blocos] == [2, 1]


# ── Os números do desenho saem dos dados ─────────────────────────────────────


def _hora(d: date, concluidas: int, humano: int, pararam: int, fluxo: str = PESSOA_PRESA) -> HoraDoFluxo:
    comecaram = concluidas + humano + pararam
    return HoraDoFluxo(datetime(d.year, d.month, d.day, 10, tzinfo=FUSO), fluxo, comecaram, concluidas + humano, humano, 0, pararam)


def _dados_com_incidente() -> Any:
    """Dez dias: 10% concluídas, e os dias 6 a 8 (contando de 0) com o Verde recusando e nada concluído."""
    tela = _tela()
    agora = datetime.now(FUSO)
    dias = [agora.date() - timedelta(days=n) for n in range(9, -1, -1)]
    fluxos, verde = [], []
    for i, d in enumerate(dias):
        incidente = 6 <= i <= 8
        fluxos.append(_hora(d, 0 if incidente else 10, 80, 10))
        hora = datetime(d.year, d.month, d.day, 10, tzinfo=FUSO)
        verde += [ContagemNaHora(hora, "aceitas", 2 if incidente else 50), ContagemNaHora(hora, "recusadas", 40 if incidente else 0)]
    valor = MariaPorHora(tuple(fluxos), (), tuple(verde))
    leitura = FonteSimulada().maria_por_hora(Ambiente.PRODUCAO)
    horas = Leitura(valor, Estado.OK, leitura.fonte, agora)
    p = tela["periodo"].montar(tela["periodo"].Escolha.TRINTA_DIAS, None, agora, None)
    return tela["Leituras"](agora, Ambiente.PRODUCAO, p, horas), dias


def test_o_incidente_e_os_dias_sem_concluir_saem_dos_dados() -> None:
    tela = _tela()
    dados, dias = _dados_com_incidente()
    r = tela["recortar"](dados, tela["Escolha"]())
    assert r.incidente == dias[6:9]
    texto = " ".join(_textos(tela["corpo"](dados, tela["Escolha"]())))
    assert "Verde recusando a credencial" in texto
    assert "Antes do incidente, a Maria concluía cerca de 10% das conversas." in texto
    assert f"De {tela['faixa_curta'](dias[6:9])}, nenhuma." in texto
    # Os três dias sem concluir, num trecho só, com a nota do 401.
    assert f"{dias[6]:%d/%m} a {dias[8]:%d/%m} · o 401 do Verde foi de {dias[6]:%d/%m} a {dias[8]:%d/%m}" in texto
    # 7 dias de 100 conversas e 3 de 90.
    assert "970" in texto


def test_o_dia_escolhido_recorta_os_cartoes_e_a_tabela_marca_a_semana() -> None:
    tela = _tela()
    dados, dias = _dados_com_incidente()
    montado = tela["corpo"](dados, tela["Escolha"](dia=dias[2].isoformat()))
    texto = " ".join(_textos(montado))
    assert f"Conversas em {dias[2]:%d/%m}" in texto and f"no dia {dias[2]:%d/%m}" in texto and f"Dia {dias[2]:%d/%m}" in texto
    marcadas = [c for c in _componentes(montado) if {"hist-semana", "contem"} <= _classes(c)]
    assert len(marcadas) == 1
    escolhidas = [c for c in _componentes(montado) if {"hist-dia", "escolhido"} <= _classes(c)]
    assert len(escolhidas) == 1


# ── O calendário novo e a régua de horas (11/12) ─────────────────────────────


def test_tirar_o_periodo_ou_as_horas_nao_mexe_na_escolha() -> None:
    tela = _tela()
    Escolha, proxima, clique = tela["Escolha"], tela["proxima"], tela["CLIQUE"]
    cheia = Escolha(dia="2026-11-19", fluxo=PESSOA_PRESA)
    for campo in ("periodo", "horas"):
        assert proxima(cheia, {"tipo": clique, "o": "tirar", "v": campo, "k": ""}) == cheia
    assert proxima(cheia, {"tipo": clique, "o": "tirar", "v": "tudo", "k": ""}) == Escolha()


@pytest.mark.parametrize("faixa", [None, (14, 16), (18, 24)], ids=["dia todo", "14-16", "noite"])
@pytest.mark.parametrize("periodo", ["hoje", "7dias", "30dias"])
def test_a_tela_com_horas_segue_as_regras(faixa: tuple[int, int] | None, periodo: str, cenario: str) -> None:
    tela = _tela()
    for escolha in ESCOLHAS:
        montado = tela["corpo"](tela["ler"]("producao", periodo, None, None, faixa), tela["Escolha"].de(escolha))
        textos = list(_textos(montado))
        _sem_hifen(textos)
        assert not [t for t in textos if "sem dados" in t.lower()]
        texto = " ".join(textos)
        assert ("Horário" in texto) is (faixa is not None)


def test_as_partes_do_dia_somam_o_dia_todo() -> None:
    """Madrugada, manhã, tarde e noite somam os cartões e as semanas do dia todo."""
    tela = _tela()

    def contas(faixa: tuple[int, int] | None) -> list[tuple[int, int, int]]:
        r = tela["recortar"](tela["ler"]("producao", "30dias", None, None, faixa), tela["Escolha"]())
        return [tuple(r.contas(s)) for s in tela["semanas"](r.dias)]

    todo = contas(None)
    assert any(sum(t) for t in todo)
    partes = [contas(f) for f in ((0, 6), (6, 12), (12, 18), (18, 24))]
    somadas = [tuple(sum(p[i][k] for p in partes) for k in range(3)) for i in range(len(todo))]
    assert somadas == todo


def test_a_faixa_do_verde_olha_o_dia_todo() -> None:
    tela = _tela()
    dados, dias = _dados_com_incidente()
    # O Verde e as conversas do teste são às 10h: das 14h às 16h não há conversa, mas a faixa fica.
    nas_horas = dados._replace(horas_do_dia=(14, 16))
    r = tela["recortar"](nas_horas, tela["Escolha"]())
    assert r.incidente == dias[6:9]
    assert r.contas(r.dias).total == 0
    texto = " ".join(_textos(tela["corpo"](nas_horas, tela["Escolha"]())))
    assert "A faixa do Verde olha o dia todo." in texto and "das 14h às 16h" in texto


def test_o_aviso_dos_logs_so_quando_o_periodo_passa_dos_30_dias() -> None:
    tela = _tela()
    hoje = datetime.now(FUSO).date()
    aviso = "O período passa dos 30 dias que os logs guardam"
    longe = f"{(hoje - timedelta(days=40)).isoformat()}/{hoje.isoformat()}"
    assert aviso in " ".join(_textos(tela["corpo"](tela["ler"]("producao", "intervalo", longe, None), tela["Escolha"]())))
    assert aviso not in " ".join(_textos(tela["corpo"](tela["ler"]("producao", "30dias", None, None), tela["Escolha"]())))
    # Todo fora dos logs: os quadros já dizem, sem o aviso.
    fora = f"{(hoje - timedelta(days=60)).isoformat()}/{(hoje - timedelta(days=50)).isoformat()}"
    texto = " ".join(_textos(tela["corpo"](tela["ler"]("producao", "intervalo", fora, None), tela["Escolha"]())))
    assert aviso not in texto and "O período fica fora dos dias que os logs guardam." in texto


def test_o_endereco_abre_a_tela_filtrada(cenario: str) -> None:
    layout = next(p for p in dash.page_registry.values() if p["path"] == abas_dos_fluxos.HISTORICO)["layout"]
    texto = " ".join(_textos(layout(periodo="7dias", horas="14-16")))
    assert "Horário 14h às 16h" in texto and "Período 7 dias" in texto and "PERÍODO E HORÁRIO" in texto
    padrao = " ".join(_textos(layout()))
    assert "Horário 14h" not in padrao and "Período 7 dias" not in padrao and "Dia todo" in padrao
