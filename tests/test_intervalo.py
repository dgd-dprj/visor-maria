"""O filtro de período novo da Visão geral (etapa 1 dos filtros, 11/12)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from painel import periodo
from painel.componentes import filtro_de_dia, intervalo
from painel.dados.modelo import FUSO
from painel.periodo import Escolha

AGORA = datetime(2026, 12, 11, 15, 40, tzinfo=FUSO)


def test_intervalo_vai_de_um_dia_ate_outro_e_troca_pontas_fora_de_ordem() -> None:
    p = periodo.montar("intervalo", "2026-12-08/2026-12-03", AGORA)
    assert (p.primeiro_dia, p.ultimo_dia) == (date(2026, 12, 3), date(2026, 12, 8))
    assert periodo.descrever(p) == "03/12 a 08/12, 6 dias"
    assert intervalo.rotulo(p) == "6 dias · 03/12 a 08/12"


def test_intervalo_nao_entra_no_filtro_antigo_nem_na_ferramenta_da_ia() -> None:
    from painel import ferramentas_ia

    assert Escolha.INTERVALO not in periodo.ESCOLHAS_DO_FILTRO
    assert "intervalo" not in ferramentas_ia.PERIODOS


def test_dias_levam_a_data_para_o_navegador_escolher() -> None:
    """A escolha dos dias é no navegador (SELECAO_JS): cada dia diz a data e o filtro, e o código grava no Store."""
    botoes = [b for m in intervalo.miolo("x", intervalo.valor("7dias"), None, None, {}, AGORA) for b in _botoes(m)]
    assert {b.to_plotly_json()["props"].get("data-dia") for b in botoes} >= {"2026-12-01", "2026-12-11"}
    assert all(b.to_plotly_json()["props"].get("data-filtro") == "x" for b in botoes)
    assert "set_props" in intervalo.SELECAO_JS and "Escape" in intervalo.SELECAO_JS and intervalo.PRIMEIRO_CLIQUE in intervalo.SELECAO_JS


def _botoes(no: object) -> list[Any]:
    if isinstance(no, list | tuple):
        return [b for filho in no for b in _botoes(filho)]
    achados = [no] if "intervalo-dia" in str(getattr(no, "className", "")).split() else []
    filhos = getattr(no, "children", None)
    return achados + (_botoes(filhos) if filhos is not None else [])


def test_atalhos() -> None:
    ontem = intervalo.montar(intervalo.do_atalho("ontem", AGORA), AGORA)
    assert ontem.primeiro_dia == ontem.ultimo_dia == date(2026, 12, 10)
    passado = intervalo.montar(intervalo.do_atalho("mes-passado", AGORA), AGORA)
    assert (passado.primeiro_dia, passado.ultimo_dia) == (date(2026, 11, 1), date(2026, 11, 30))
    assert intervalo.atalho_de(intervalo.valor("7dias"), AGORA) == "7dias"
    # Um intervalo igual aos últimos 7 dias acende o atalho.
    assert intervalo.atalho_de(intervalo.valor(Escolha.INTERVALO, "2026-12-05/2026-12-11"), AGORA) == "7dias"


def test_endereco_guarda_o_filtro_e_volta_dele() -> None:
    padrao = Escolha.TRINTA_DIAS
    assert intervalo.para_a_url(intervalo.valor(padrao), None, AGORA, padrao) == ""
    assert intervalo.para_a_url(intervalo.valor("7dias"), None, AGORA, padrao) == "?periodo=7dias"
    v = intervalo.valor(Escolha.INTERVALO, "2026-12-03/2026-12-08")
    busca = intervalo.para_a_url(v, date(2026, 12, 5), AGORA, padrao)
    assert busca == "?de=2026-12-03&ate=2026-12-08&dia=2026-12-05"
    assert intervalo.da_url(AGORA, padrao, None, "2026-12-03", "2026-12-08") == v
    assert intervalo.da_url(AGORA, padrao, None, None, None, "2026-11") == intervalo.valor(Escolha.MES, mes="2026-11")
    assert intervalo.da_url(AGORA, padrao, "qualquer") == intervalo.valor(padrao)
    assert intervalo.da_url(AGORA, padrao, None, "nao-e-data") == intervalo.valor(padrao)


def test_faixas_de_movimento_dividem_os_dias_em_tres_e_dizem_os_numeros() -> None:
    calor = {f"2026-12-{d:02d}": n for d, n in zip(range(1, 10), (10, 20, 30, 40, 50, 60, 70, 80, 90), strict=True)}
    assert intervalo.cortes(calor) == (30, 60)
    assert [intervalo.faixa(n, (30, 60)) for n in (0, None, 30, 31, 60, 61)] == [0, 0, 1, 2, 2, 3]
    assert intervalo.faixas(calor) == [(1, "Pouco movimento", "até 30"), (2, "Movimento médio", "31 a 60"), (3, "Muito movimento", "mais de 60")]
    assert intervalo.cortes({}) is None and intervalo.faixas({"2026-12-01": 0}) == []


def _textos(no: object) -> list[str]:
    if isinstance(no, str):
        return [no]
    if isinstance(no, list | tuple):
        return [t for filho in no for t in _textos(filho)]
    filhos = getattr(no, "children", None)
    titulo = getattr(no, "title", None)
    return ([titulo] if isinstance(titulo, str) else []) + (_textos(filhos) if filhos is not None else [])


def test_quadro_mostra_dois_meses_em_portugues_o_fuso_e_os_dias_sem_registro() -> None:
    v = intervalo.valor("7dias")
    texto = " ".join(_textos(intervalo.miolo("x", v, None, None, {"2026-12-10": 12}, AGORA)))
    assert "Novembro de 2026" in texto and "Dezembro de 2026" in texto
    assert "Horário de Brasília" in texto
    assert "quinta, 10/12/2026: 12 conversas da Maria, pouco movimento" in texto
    assert "até 12" in texto  # a legenda das faixas
    assert "sem registro detalhado" in texto  # os dias de novembro antes do registro


def test_etiquetas_dos_filtros_ligados() -> None:
    padrao = Escolha.TRINTA_DIAS
    so_padrao = " ".join(_textos(intervalo.etiquetas("x", intervalo.valor(padrao), filtro_de_dia.Filtro(), AGORA, padrao)))
    assert "Período" in so_padrao and "Limpar tudo" not in so_padrao and "Tirar" not in so_padrao
    dois = " ".join(_textos(intervalo.etiquetas("x", intervalo.valor("7dias"), filtro_de_dia.Filtro(date(2026, 12, 10), 14), AGORA, padrao)))
    assert "Tirar o filtro de período" in dois and "10/12, das 14h às 15h" in dois and "Limpar tudo" in dois
