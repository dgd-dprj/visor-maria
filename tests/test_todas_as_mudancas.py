"""A tela Todas as mudanças (MudancasHistorico.dc.html, 07/12): os meses, os filtros e quem vê. 11/12: o período
(calendário de dois meses) e o horário (régua de horas) no lugar do mês."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any

import dash
import pytest

from painel import periodo
from painel.componentes import regua
from painel.componentes.administracao import QuemVe
from painel.componentes.formato import MESES
from painel.dados import fontes
from painel.dados.modelo import FUSO, Estado, Leitura, MudancaNaAplicacao, MudancaNaConta
from painel.pages import todas_as_mudancas as tm
from painel.pages.todas_as_mudancas import Escolha

ADM = QuemVe(True, "", None)
AGORA = datetime(2026, 12, 11, 17, 0, tzinfo=FUSO)


def _textos(componente: Any) -> list[str]:
    if isinstance(componente, str):
        return [componente]
    if isinstance(componente, (list, tuple)):
        return [t for c in componente for t in _textos(c)]
    filhos = getattr(componente, "children", None)
    return _textos(filhos) if filhos is not None else []


def _titulos(componente: Any) -> list[str]:
    if isinstance(componente, (list, tuple)):
        return [t for c in componente for t in _titulos(c)]
    proprio = [componente.title] if isinstance(getattr(componente, "title", None), str) else []
    filhos = getattr(componente, "children", None)
    return proprio + (_titulos(filhos) if filhos is not None else [])


def _leituras(escolha: str, data: str | None = None, faixa: tuple[int, int] | None = None, mes: str | None = None) -> tm.Leituras:
    """Novembro e dezembro de 2026, com mudanças em horas conhecidas (hora de Brasília)."""
    p = periodo.montar(escolha, data, AGORA, mes)

    def pedidos(valor: list[MudancaNaAplicacao]) -> Leitura[Any]:
        return Leitura(valor, Estado.OK, fontes.fonte_pedidos_do_mes(), AGORA)

    def conta(valor: list[MudancaNaConta]) -> Leitura[Any]:
        return Leitura(valor, Estado.OK, fontes.fonte_mudancas_na_conta(), AGORA)

    nov, dez = date(2026, 11, 1), date(2026, 12, 1)
    return tm.Leituras(
        AGORA,
        p,
        faixa,
        ADM,
        (nov, dez),
        {
            nov: pedidos([MudancaNaAplicacao("Maria", 600, "Fluxo novo", datetime(2026, 11, 30, 15, 10, tzinfo=FUSO), "pivetadev")]),
            dez: pedidos(
                [
                    MudancaNaAplicacao("Visor", 64, "Tela nova", datetime(2026, 12, 10, 14, 30, tzinfo=FUSO), "pivetadev"),
                    MudancaNaAplicacao("Maria", 628, "Resumo diário", datetime(2026, 12, 2, 9, 0, tzinfo=FUSO), "icaroeduardo-lab"),
                ]
            ),
        },
        {
            nov: conta([]),
            dez: conta([MudancaNaConta(datetime(2026, 12, 11, 8, 15, tzinfo=FUSO), "PutSecretValue", "visor-maria/github-token", "", "Nicole", False)]),
        },
    )


def test_os_cartoes_sao_o_mes_anterior_e_o_corrente() -> None:
    assert tm.meses_dos_cartoes(datetime(2026, 12, 7, 11, 0, tzinfo=FUSO)) == (date(2026, 11, 1), date(2026, 12, 1))
    assert tm.meses_dos_cartoes(datetime(2027, 1, 3, 11, 0, tzinfo=FUSO)) == (date(2026, 12, 1), date(2027, 1, 1))


def test_o_periodo_le_os_meses_que_toca() -> None:
    assert tm.meses_do_periodo(periodo.montar("7dias", None, AGORA)) == (date(2026, 12, 1),)
    assert tm.meses_do_periodo(periodo.montar("30dias", None, AGORA)) == (date(2026, 11, 1), date(2026, 12, 1))
    longo = periodo.montar("intervalo", "2026-10-20/2027-01-05", datetime(2027, 1, 10, 12, 0, tzinfo=FUSO))
    assert tm.meses_do_periodo(longo) == (date(2026, 10, 1), date(2026, 11, 1), date(2026, 12, 1), date(2027, 1, 1))


def test_a_tela_abre_no_mes_corrente_como_antes() -> None:
    dados = tm.ler(None, ADM)
    hoje = dados.agora.astimezone(FUSO).date()
    assert dados.p.escolha is periodo.Escolha.MES and dados.p.primeiro_dia == hoje.replace(day=1) and dados.p.ultimo_dia == hoje
    assert tm.no_padrao(dados.p)
    passado = periodo.montar("mes", None, AGORA, "2026-11")
    assert not tm.no_padrao(passado), "o mês passado é um filtro, com x"


def test_o_periodo_fica_com_os_dias_dele_mesmo_entre_dois_meses() -> None:
    trinta = _leituras("30dias")
    assert [m.quando.day for m in tm.filtradas(trinta, Escolha())] == [11, 10, 2, 30]
    sete = _leituras("7dias")
    assert [m.quando.day for m in tm.filtradas(sete, Escolha())] == [11, 10]
    novembro = _leituras("mes", mes="2026-11")
    assert [m.app for m in tm.filtradas(novembro, Escolha())] == ["Maria"]


def test_o_horario_filtra_pela_hora_de_cada_mudanca() -> None:
    tarde = _leituras("30dias", faixa=(12, 18))
    assert [(m.quando.day, m.quando.hour) for m in tm.filtradas(tarde, Escolha())] == [(10, 14), (30, 15)]
    manha = _leituras("30dias", faixa=(8, 9))
    assert [m.quem for m in tm.filtradas(manha, Escolha())] == ["Nicole"]
    assert tm.filtradas(_leituras("30dias", faixa=(0, 6)), Escolha()) == []
    texto = " ".join(_textos(tm.corpo(_leituras("30dias", faixa=(0, 6)), Escolha())))
    assert "Nenhuma mudança com esse filtro." in texto


def test_a_regua_conta_as_mudancas_de_cada_hora() -> None:
    dados = _leituras("30dias")
    horas = tm.por_hora(dados.do_periodo())
    assert sum(horas) == 4 and horas[14] == 1 and horas[15] == 1 and horas[9] == 1 and horas[8] == 1
    titulos = _titulos(regua.miolo(tm.ID_DAS_HORAS, None, horas, tm.UNIDADE))
    assert "Das 14h às 15h · 1 mudança" in titulos and "Das 3h às 4h · 0 mudanças" in titulos
    assert "Das 14h às 15h · 0 conversas" in _titulos(regua.miolo("outra", None, [0] * 24)), "as outras telas seguem contando conversas"


def test_a_tabela_tem_o_periodo_e_os_filtros_de_aplicacao_e_quem_fez() -> None:
    dados = tm.ler(None, ADM)
    todas = tm.filtradas(dados, Escolha())
    assert todas, "a fonte simulada tem mudanças no mês"
    app = todas[0].app
    assert all(m.app == app for m in tm.filtradas(dados, Escolha(app=app)))
    quem = todas[0].quem
    assert all(m.quem == quem for m in tm.filtradas(dados, Escolha(quem=quem)))
    assert tm.filtradas(dados, Escolha(quem="ninguém")) == []
    texto = " ".join(_textos(tm.corpo(dados, Escolha(quem="ninguém"))))
    assert "Nenhuma mudança com esse filtro." in texto
    assert "APLICAÇÃO" in texto and "QUEM FEZ" in texto and "Nunca mostra valores de segredos" in texto
    assert {"Maria", "Visor"} <= set(tm.aplicacoes(dados))


def test_o_periodo_antes_do_cloudtrail_avisa() -> None:
    assert tm.antes_do_cloudtrail(_leituras("30dias")) is None
    antigo = _leituras("intervalo", "2026-08-01/2026-08-31")
    assert tm.antes_do_cloudtrail(antigo) == date(2026, 9, 12)
    texto = " ".join(_textos(tm.corpo(antigo, Escolha())))
    assert "O CloudTrail guarda 90 dias: o que mudou na conta antes de 12/09 não aparece." in texto


def test_o_filtro_da_tabela_mostra_e_tira_o_periodo_e_o_horario() -> None:
    padrao = " ".join(_textos(tm._filtro(periodo.montar("mes", None, AGORA), None)))
    assert "FILTRO DA TABELA" in padrao and "dezembro de 2026" in padrao and "Limpar" not in padrao and "Período" not in padrao
    filtrado = " ".join(_textos(tm._filtro(periodo.montar("7dias", None, AGORA), (14, 16))))
    assert "Período 7 dias · 05/12 a 11/12" in filtrado and "Horário 14h às 16h" in filtrado and "Limpar" in filtrado
    assert "Copiar link" in filtrado


def test_tirar_volta_ao_mes_corrente_e_ao_dia_todo(monkeypatch: pytest.MonkeyPatch) -> None:
    class Ctx:
        def __init__(self, v: str) -> None:
            self.triggered_id = {"tipo": tm.TIRAR, "v": v}
            self.triggered = [{"value": 1}]

    resultados: dict[str, Any] = {}
    for v in ("periodo", "horas", "tudo"):
        monkeypatch.setattr(dash, "ctx", Ctx(v))
        resultados[v] = tm.tirar([1])
    assert resultados["periodo"][0]["escolha"] == "mes" and resultados["periodo"][0]["mes"] is None
    assert resultados["periodo"][1] is dash.no_update
    assert resultados["horas"][0] is dash.no_update and resultados["horas"][1] is None
    assert resultados["tudo"][0]["escolha"] == "mes" and resultados["tudo"][1] is None


def test_o_cartao_do_mes_escolhe_aquele_mes_no_calendario(monkeypatch: pytest.MonkeyPatch) -> None:
    class Ctx:
        triggered_id = {"tipo": tm.CLIQUE_DO_MES, "v": "2026-11"}
        triggered = [{"value": 1}]

    monkeypatch.setattr(dash, "ctx", Ctx())
    assert tm.escolher_o_mes([1]) == {"escolha": "mes", "data": None, "mes": "2026-11"}


def test_o_endereco_abre_a_tela_filtrada_e_o_link_antigo_do_mes_continua() -> None:
    pagina = next(p for p in dash.page_registry.values() if p["name"] == "Todas as mudanças")
    texto = " ".join(_textos(pagina["layout"](periodo="7dias", horas="14-16")))
    assert "PERÍODO E HORÁRIO" in texto and "FILTRO DA TABELA" in texto and "Horário 14h às 16h" in texto and "Período 7 dias" in texto
    hoje = datetime.now(FUSO).date()
    mes_passado = (hoje.replace(day=1) - timedelta(days=1)).replace(day=1)
    antigo = " ".join(_textos(pagina["layout"](mes=f"{mes_passado:%Y-%m}")))
    assert f"Período {MESES[mes_passado.month - 1]} de {mes_passado.year}" in antigo


def test_quem_nao_e_da_administracao_nao_le_nem_ve() -> None:
    dados = tm.ler(None, QuemVe(False, "x@exemplo.org", None))
    assert not dados.pedidos and not dados.conta, "nem lê"
    texto = " ".join(_textos(tm.corpo(dados, Escolha())))
    assert "só para a administração" in texto


def test_sem_a_administracao_os_filtros_ficam_escondidos_e_vazios(monkeypatch: pytest.MonkeyPatch) -> None:
    """Os callbacks precisam do calendário e da régua na página; quem não é da administração não os vê."""
    monkeypatch.setattr(tm, "quem_ve", lambda: QuemVe(False, "x@exemplo.org", None))
    tela = tm.layout(periodo="7dias")
    topo, filtro = tela.children[0], next(c for c in tela.children if getattr(c, "id", None) == tm.ID_DOS_FILTROS)
    filtros_do_topo = topo.children[2].children[1]  # o cabeçalho padrão: Voltar, trilha, <header> com o título e os filtros
    assert filtros_do_topo.className == "tela-filtros" and filtros_do_topo.hidden is True
    assert filtro.style == tm.ESCONDIDO and filtro.children == []
    assert "só para a administração" in " ".join(_textos(tela))


def test_a_tela_abre(layout_da_tela: Callable[[str], Any]) -> None:
    texto = " ".join(_textos(layout_da_tela("Todas as mudanças")))
    assert "Todas as mudanças" in texto and "Só administração" in texto and "Acessos e mudanças" in texto
    assert "PERÍODO E HORÁRIO" in texto and "FILTRO DA TABELA" in texto
