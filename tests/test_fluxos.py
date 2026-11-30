"""A tela Fluxos: o que a fonte real faz com as linhas por conversa, o filtro
por fluxo e por problema, e a tela com cada escolha seguindo as regras."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import dash
import pytest
from dash import html

from painel import historico_dos_fluxos as historico
from painel.componentes import filtro_de_dia
from painel.dados import fontes
from painel.dados.cache import CacheEmDisco
from painel.dados.fontes import DIAS_DO_REGISTRO, PERIODO_PADRAO_DO_HISTORICO, PERIODOS_DO_HISTORICO
from painel.dados.modelo import (
    FUSO,
    NOME_DO_DESFECHO,
    Ambiente,
    ConversasNoDia,
    Destino,
    Estado,
    FimDaConversa,
    Leitura,
    SaidaDaTriagem,
    TipoDeProblema,
    nome_do_fluxo,
    tipo_do_motivo,
)
from painel.dados.real import FonteReal
from painel.dados.simulado import PESSOA_PRESA, PLANO_DE_SAUDE, VIOLENCIA_DOMESTICA, FonteSimulada
from tests.test_regras_de_texto import _classes, _componentes, _props, _sem_hifen, _textos

AGORA = datetime(2026, 10, 28, 15, 0, tzinfo=FUSO)
Filtro = filtro_de_dia.Filtro


@pytest.fixture
def fonte(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FonteReal:
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "falso")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "falso")
    return FonteReal(CacheEmDisco(tmp_path), agora=lambda: AGORA)


# ── A fonte real ──────────────────────────────────────────────────────────


def test_cada_conversa_cai_num_fim_so(fonte: FonteReal, monkeypatch: pytest.MonkeyPatch) -> None:
    linhas = [
        {"fluxo": PESSOA_PRESA, "respostas": "11", "terminou": "1", "encaminhou": "1", "expirada": "0", "conversas": "5"},
        {"fluxo": PESSOA_PRESA, "respostas": "9", "terminou": "1", "expirada": "0", "conversas": "3"},
        {"fluxo": PESSOA_PRESA, "respostas": "3", "terminou": "0", "expirada": "0", "conversas": "7"},
        {"fluxo": PLANO_DE_SAUDE, "respostas": "1", "terminou": "0", "expirada": "1", "conversas": "1"},
    ]
    consultas: list[str] = []

    def consultar(_ambientes: Any, _inicio: datetime, _fim: datetime, consulta: str, **_: Any) -> list[dict[str, str]]:
        consultas.append(consulta)
        return linhas

    monkeypatch.setattr(fonte, "_consultar", consultar)
    leitura = fonte.conversas_por_fluxo(Ambiente.PRODUCAO)
    assert leitura.estado is Estado.OK and leitura.valor is not None
    assert [c.fim for c in leitura.valor] == [FimDaConversa.ENCAMINHOU, FimDaConversa.CONCLUIU, FimDaConversa.PAROU, FimDaConversa.EXPIROU]
    # O identificador da conversa junta os eventos, e a consulta só devolve contagens.
    assert "by chatId" in consultas[0] and "count(*) as conversas by fluxo" in consultas[0]


def test_a_conversa_conta_pela_janela_em_que_comecou(fonte: FonteReal, monkeypatch: pytest.MonkeyPatch) -> None:
    janelas: list[tuple[datetime, datetime, str]] = []

    def consultar(_ambientes: Any, inicio: datetime, fim: datetime, consulta: str, **_: Any) -> list[dict[str, str]]:
        janelas.append((inicio, fim, consulta))
        return []

    monkeypatch.setattr(fonte, "_consultar", consultar)
    hora = datetime(2026, 10, 27, 14, tzinfo=FUSO)
    fonte.conversas_por_fluxo(Ambiente.PRODUCAO, hora)
    inicio, fim, consulta = janelas[0]
    # Lê 3 horas além da hora escolhida, para ver como terminaram, mas só conta as que começaram nela.
    assert inicio == hora and fim == hora + timedelta(hours=4)
    assert f"ini >= {int(hora.timestamp() * 1000)}" in consulta and f"ini < {int((hora + timedelta(hours=1)).timestamp() * 1000)}" in consulta


def test_triagem_le_o_alvo_de_cada_saida(fonte: FonteReal, monkeypatch: pytest.MonkeyPatch) -> None:
    linhas = [
        {"evento": "orquestrador_fluxo_identificado", "flowId": PESSOA_PRESA, "n": "51"},
        {"evento": "orquestrador_redirecionado", "destino": "tykhe", "tipoCaso": "saude", "n": "15"},
        {"evento": "orquestrador_finalizado_sem_fluxo", "destino": "atendimento_humano", "n": "1"},
        {"evento": "orquestrador_pergunta_enviada", "n": "28"},
    ]
    monkeypatch.setattr(fonte, "_consultar", lambda *a, **k: linhas)
    leitura = fonte.triagem(Ambiente.RELEASE)
    assert leitura.valor is not None
    assert [(r.saida, r.alvo, r.vezes) for r in leitura.valor] == [
        (SaidaDaTriagem.IDENTIFICOU, PESSOA_PRESA, 51),
        (SaidaDaTriagem.REDIRECIONOU, "saude", 15),
        (SaidaDaTriagem.SEM_FLUXO, "atendimento_humano", 1),
        (SaidaDaTriagem.PERGUNTOU, "", 28),
    ]


def test_o_verde_que_falhou_vira_problema_pelo_motivo(fonte: FonteReal, monkeypatch: pytest.MonkeyPatch) -> None:
    linhas = [
        {"dia": "2026-10-27 00:00:00.000", "evento": "atendimento_finalizado", "fluxoId": PESSOA_PRESA, "n": "2"},
        {"dia": "2026-10-27 00:00:00.000", "evento": "whatsapp_envio_falhou", "n": "1"},
    ]
    monkeypatch.setattr(fonte, "_consultar", lambda *a, **k: linhas)
    leitura = fonte.problemas_por_dia(Ambiente.RELEASE)
    assert leitura.valor is not None
    assert {(p.problema, p.fluxo, p.vezes) for p in leitura.valor} == {("falha_infra_verde", PESSOA_PRESA, 2), ("whatsapp_envio_falhou", "", 1)}


def test_encaminhamentos_leem_destino_motivo_e_a_triagem(fonte: FonteReal, monkeypatch: pytest.MonkeyPatch) -> None:
    dia = "2026-10-27 00:00:00.000"
    linhas = [
        {
            "dia": dia,
            "evento": "atendimento_finalizado",
            "fluxoId": PESSOA_PRESA,
            "destino": "atendimento_humano",
            "motivoHandoff": "rg_nao_encontrado",
            "n": "4",
        },
        {"dia": dia, "evento": "atendimento_finalizado", "fluxoId": PESSOA_PRESA, "n": "2"},
        {"dia": dia, "evento": "atendimento_finalizado", "fluxoId": PESSOA_PRESA, "destino": "sessao_expirada", "n": "1"},
        {"dia": dia, "evento": "orquestrador_finalizado_sem_fluxo", "fluxoId": PESSOA_PRESA, "destino": "atendimento_humano", "n": "3"},
    ]
    consultas: list[str] = []

    def consultar(_ambientes: Any, _inicio: datetime, _fim: datetime, consulta: str, **_: Any) -> list[dict[str, str]]:
        consultas.append(consulta)
        return linhas

    monkeypatch.setattr(fonte, "_consultar", consultar)
    leitura = fonte.encaminhamentos_por_dia(Ambiente.RELEASE)
    assert leitura.valor is not None
    assert {(e.fluxo, e.destino, e.motivo, e.atendimentos) for e in leitura.valor} == {
        (PESSOA_PRESA, Destino.HUMANO, "rg_nao_encontrado", 4),
        (PESSOA_PRESA, Destino.IA, "", 2),
        (PESSOA_PRESA, Destino.SAIU, "", 1),
        # A triagem fica fora dos fluxos, com motivo próprio.
        ("", Destino.HUMANO, "triagem_sem_fluxo", 3),
    }
    # Só contagens: nenhuma conversa sai da consulta.
    assert "chatId" not in consultas[0]


def test_historico_conta_cada_conversa_pelo_dia_em_que_comecou(fonte: FonteReal, monkeypatch: pytest.MonkeyPatch) -> None:
    # Uma resposta como o Logs Insights devolve: o dia é o número de dias desde 01/01/1970, em Brasília.
    dia_27 = (date(2026, 10, 27) - date(1970, 1, 1)).days
    linhas = [
        {"dia": str(dia_27), "fluxo": PESSOA_PRESA, "terminou": "1", "encaminhou": "1", "expirada": "0", "conversas": "40"},
        {"dia": str(dia_27), "fluxo": PESSOA_PRESA, "terminou": "1", "encaminhou": "0", "expirada": "0", "conversas": "6"},
        {"dia": f"{dia_27 + 1}.0", "fluxo": PESSOA_PRESA, "terminou": "0", "encaminhou": "0", "expirada": "1", "conversas": "1"},
        {"dia": f"{dia_27 + 1}", "fluxo": PLANO_DE_SAUDE, "terminou": "0", "encaminhou": "0", "expirada": "0", "conversas": "3"},
        {"fluxo": PESSOA_PRESA, "conversas": "9"},
    ]
    chamadas: list[tuple[datetime, datetime, str]] = []

    def consultar(_ambientes: Any, inicio: datetime, fim: datetime, consulta: str, **_: Any) -> list[dict[str, str]]:
        chamadas.append((inicio, fim, consulta))
        return linhas

    monkeypatch.setattr(fonte, "_consultar", consultar)
    leitura = fonte.historico_dos_fluxos(Ambiente.RELEASE)
    assert leitura.estado is Estado.OK and leitura.valor is not None
    assert [(c.dia, c.fluxo, c.fim, c.conversas) for c in leitura.valor] == [
        (date(2026, 10, 27), PESSOA_PRESA, FimDaConversa.CONCLUIU, 6),
        (date(2026, 10, 27), PESSOA_PRESA, FimDaConversa.ENCAMINHOU, 40),
        (date(2026, 10, 28), PESSOA_PRESA, FimDaConversa.EXPIROU, 1),
        (date(2026, 10, 28), PLANO_DE_SAUDE, FimDaConversa.PAROU, 3),
    ]
    # Uma consulta só, nos 30 dias de logs, de 0h do primeiro dia até agora.
    assert len(chamadas) == 1
    inicio, fim, consulta = chamadas[0]
    assert inicio == datetime(2026, 9, 29, tzinfo=FUSO) and fim == AGORA
    # O chatId junta os eventos e nunca sai: a consulta termina contando por dia, fluxo e fim.
    assert "by chatId" in consulta and consulta.rstrip().split("|")[-1].strip().startswith("stats count(*) as conversas by dia, fluxo")
    assert "10800000" in consulta and "86400000" in consulta


def test_historico_sem_linhas_e_vazio(fonte: FonteReal, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fonte, "_consultar", lambda *a, **k: [])
    assert fonte.historico_dos_fluxos(Ambiente.PRODUCAO).estado is Estado.VAZIO


def test_todo_motivo_conhecido_tem_um_tipo_de_problema() -> None:
    sem_tipo = [m for m in NOME_DO_DESFECHO if m and tipo_do_motivo(m) is TipoDeProblema.SEM_MOTIVO]
    assert not sem_tipo
    assert tipo_do_motivo("falha_infra_verde") is TipoDeProblema.FALHA
    assert tipo_do_motivo("motivo_que_ainda_nao_existe") is TipoDeProblema.SEM_MOTIVO


# ── O simulado ────────────────────────────────────────────────────────────


def test_producao_nao_tem_triagem_e_o_release_tem() -> None:
    fonte = FonteSimulada()
    assert fonte.triagem(Ambiente.PRODUCAO).estado is Estado.VAZIO
    assert fonte.triagem(Ambiente.RELEASE).estado is Estado.OK
    assert {c.fluxo for c in fonte.conversas_por_fluxo(Ambiente.PRODUCAO).valor or []} == {PESSOA_PRESA}


def test_o_historico_simulado_cobre_os_30_dias_e_os_fluxos_do_ambiente() -> None:
    fonte = FonteSimulada()
    esperados = {Ambiente.PRODUCAO: {PESSOA_PRESA}, Ambiente.RELEASE: {PESSOA_PRESA, VIOLENCIA_DOMESTICA, PLANO_DE_SAUDE}}
    for ambiente in Ambiente:
        leitura = fonte.historico_dos_fluxos(ambiente)
        assert leitura.estado is Estado.OK and leitura.valor
        assert {c.fluxo for c in leitura.valor} == esperados[ambiente]
        dias = {c.dia for c in leitura.valor}
        assert max(dias) - min(dias) <= timedelta(days=DIAS_DO_REGISTRO - 1)
        assert all(c.conversas > 0 for c in leitura.valor)
    producao = fonte.historico_dos_fluxos(Ambiente.PRODUCAO).valor or []
    assert {c.fim for c in producao} == set(FimDaConversa)


# ── As contas do histórico ────────────────────────────────────────────────

HOJE = date(2026, 11, 24)


def _linha(dias_atras: int, fluxo: str, fim: FimDaConversa, conversas: int) -> ConversasNoDia:
    return ConversasNoDia(HOJE - timedelta(days=dias_atras), fluxo, fim, conversas)


def test_o_periodo_fica_entre_os_oferecidos_e_cabe_nos_logs() -> None:
    assert PERIODOS_DO_HISTORICO == (7, 15, 30)
    assert max(PERIODOS_DO_HISTORICO) <= DIAS_DO_REGISTRO
    assert historico.periodo("7") == 7 and historico.periodo(30) == 30
    assert historico.periodo(90) == historico.periodo(None) == historico.periodo("x") == PERIODO_PADRAO_DO_HISTORICO
    assert historico.cabe_o_anterior(15) and not historico.cabe_o_anterior(30)
    assert historico.dias_do_periodo(HOJE, 7) == [HOJE - timedelta(days=n) for n in range(6, -1, -1)]
    assert historico.dias_do_periodo(HOJE, 7, para_tras=1)[-1] == HOJE - timedelta(days=7)


def test_os_fluxos_de_menos_volume_vao_juntos_no_fim() -> None:
    fluxos = [f"{n:08d}-0000-0000-0000-000000000000" for n in range(7)]
    linhas = [_linha(0, f, FimDaConversa.CONCLUIU, 10 - n) for n, f in enumerate(fluxos)]
    series = historico.conversas_por_dia(linhas, historico.dias_do_periodo(HOJE, 7))
    assert [f for f, _ in series] == [*fluxos[: historico.FLUXOS_EM_DESTAQUE], historico.OUTROS]
    assert series[-1][1][-1] == (10 - 5) + (10 - 6)
    assert historico.nome(historico.OUTROS) == "Outros fluxos"


def test_os_fins_de_um_fluxo_dia_a_dia() -> None:
    linhas = [
        _linha(0, PESSOA_PRESA, FimDaConversa.CONCLUIU, 2),
        _linha(1, PESSOA_PRESA, FimDaConversa.ENCAMINHOU, 5),
        _linha(1, PLANO_DE_SAUDE, FimDaConversa.PAROU, 9),
        _linha(20, PESSOA_PRESA, FimDaConversa.EXPIROU, 1),
    ]
    fins = historico.fins_por_dia(linhas, PESSOA_PRESA, historico.dias_do_periodo(HOJE, 7))
    assert fins[FimDaConversa.CONCLUIU][-1] == 2 and fins[FimDaConversa.ENCAMINHOU][-2] == 5
    assert sum(fins[FimDaConversa.PAROU]) == 0 and sum(fins[FimDaConversa.EXPIROU]) == 0


def test_a_comparacao_com_o_periodo_anterior() -> None:
    linhas = [
        # Estes 7 dias: 10 conversas, 4 concluíram, 5 foram para o atendimento humano.
        _linha(0, PESSOA_PRESA, FimDaConversa.CONCLUIU, 4),
        _linha(3, PESSOA_PRESA, FimDaConversa.ENCAMINHOU, 5),
        _linha(6, PESSOA_PRESA, FimDaConversa.PAROU, 1),
        # Os 7 anteriores: 20 conversas, 4 concluíram, 10 foram para o atendimento humano.
        _linha(7, PESSOA_PRESA, FimDaConversa.CONCLUIU, 4),
        _linha(13, PESSOA_PRESA, FimDaConversa.ENCAMINHOU, 10),
        _linha(10, PESSOA_PRESA, FimDaConversa.EXPIROU, 6),
        # Só antes: aparece depois, com zero agora.
        _linha(8, PLANO_DE_SAUDE, FimDaConversa.CONCLUIU, 3),
        # Fora dos dois períodos: não conta.
        _linha(14, PESSOA_PRESA, FimDaConversa.CONCLUIU, 100),
    ]
    comparacao = historico.comparar(linhas, HOJE, 7)
    assert [c.fluxo for c in comparacao] == [PESSOA_PRESA, PLANO_DE_SAUDE]
    presa = comparacao[0]
    assert (presa.agora.conversas, presa.antes.conversas) == (10, 20)
    assert (presa.agora.parte(presa.agora.concluiram), presa.antes.parte(presa.antes.concluiram)) == (40, 20)
    assert (presa.agora.parte(presa.agora.humano), presa.antes.parte(presa.antes.humano)) == (50, 50)
    assert comparacao[1].agora.parte(0) is None
    assert historico.mudanca(10, 20) == "caiu" and historico.mudanca(40, 20) == "subiu" and historico.mudanca(50, 50) == "igual"
    assert historico.mudanca(None, 5) == ""
    # 30 dias: o período anterior já saiu dos logs.
    assert historico.comparar(linhas, HOJE, 30) == []


def test_fluxo_novo_aparece_pelo_codigo() -> None:
    assert nome_do_fluxo(PESSOA_PRESA) == "Pessoa presa"
    assert nome_do_fluxo("0123abcd-0000-0000-0000-000000000000") == "Fluxo 0123abcd"


# ── O filtro ──────────────────────────────────────────────────────────────


def test_o_clique_num_fluxo_e_num_problema_escolhe_a_categoria() -> None:
    agora = datetime.now(FUSO)
    grafico = {"tipo": filtro_de_dia.GRAFICO, "tela": "fluxos", "nome": "fluxos", "por": "categoria", "series": ""}
    clique = {"points": [{"x": 30, "y": "Pessoa presa", "customdata": ["parou no meio", f"fluxo:{PESSOA_PRESA}"]}]}
    escolha = filtro_de_dia.proximo(Filtro(), grafico, clique, agora)
    assert escolha is not None and escolha.fluxo == PESSOA_PRESA
    assert filtro_de_dia.proximo(escolha, grafico, clique, agora) == Filtro()
    legenda = {"tipo": filtro_de_dia.LEGENDA, "tela": "fluxos", "serie": "problema:atendimento_expirado"}
    escolha = filtro_de_dia.proximo(Filtro(), legenda, 1, agora)
    assert escolha is not None and escolha.problema == "atendimento_expirado"


ESCOLHAS = [
    Filtro(),
    Filtro(datetime.now(FUSO).date() - timedelta(days=1)),
    Filtro(datetime.now(FUSO).date() - timedelta(days=1), 14),
    Filtro(None, None, f"fluxo:{PESSOA_PRESA}"),
    Filtro(None, None, f"fluxo:{PLANO_DE_SAUDE}"),
    Filtro(None, None, "problema:whatsapp_status_entrega"),
    Filtro(None, None, "motivo:rg_nao_encontrado"),
]


def _da_tela() -> dict[str, Any]:
    return next(p for p in dash.page_registry.values() if p["name"] == "Fluxos")["layout"].__globals__


@pytest.mark.parametrize("ambiente", list(Ambiente))
@pytest.mark.parametrize("escolha", ESCOLHAS, ids=["sem", "dia", "hora", "pessoa presa", "plano de saude", "problema", "motivo"])
def test_a_tela_com_cada_escolha_segue_as_regras(ambiente: Ambiente, escolha: Filtro, cenario: str) -> None:
    from painel import lateral

    tela = _da_tela()
    for montado in (tela["blocos"](ambiente, escolha), lateral.dos_fluxos(ambiente, None, escolha)):
        textos = list(_textos(montado))
        _sem_hifen(textos)
        assert not [t for t in textos if "sem dados" in t.lower()]
        for bloco in (c for c in _componentes(montado) if {"indicador", "quadro"} & _classes(c)):
            notas = [c for c in _componentes(bloco) if "fonte-curta" in _classes(c)]
            assert notas and "lido " in "".join(_textos(notas[0]))


def test_os_quadros_seguem_o_fluxo_escolhido() -> None:
    tela = _da_tela()
    texto = " ".join(_textos(tela["blocos"](Ambiente.RELEASE, Filtro(None, None, f"fluxo:{PLANO_DE_SAUDE}"))))
    assert "Problemas com plano de saúde, nos últimos 7 dias" in texto
    # A triagem e os fluxos mais acessados aparecem; o fluxo escolhido em destaque.
    assert "Como a triagem direcionou" in texto and "Fluxos mais acessados" in texto
    # O histórico segue o fluxo escolhido na tela, quando a lista do quadro está sem escolha.
    assert "Como terminaram as conversas de Problemas com plano de saúde, dia a dia" in texto


# ── O quadro do histórico ─────────────────────────────────────────────────


def _historico(ambiente: Ambiente = Ambiente.RELEASE, dias: int = 15, fluxo: str | None = None, escolha: Filtro = Filtro()) -> tuple[Any, ...]:
    tela = _da_tela()
    leitura = FonteSimulada().historico_dos_fluxos(ambiente)
    return tuple(tela["conteudo_do_historico"](leitura, datetime.now(FUSO), None, escolha, dias, fluxo))


def test_o_historico_aparece_uma_vez_so_no_lugar_do_antigo() -> None:
    blocos = _da_tela()["blocos"](Ambiente.RELEASE, Filtro())
    titulos = [str(_props(c)["children"]) for c in _componentes(blocos) if isinstance(c, html.H2)]
    assert titulos.count("Histórico dos fluxos") == 1
    assert "Histórico, conversas por dia" not in titulos


def test_o_historico_mostra_as_tres_partes_com_fonte_e_hora() -> None:
    miolo, opcoes, placeholder = _historico()
    texto = " ".join(_textos(miolo))
    assert "Conversas por dia, em cada fluxo" in texto
    assert "Como terminaram as conversas de" in texto and "dia a dia" in texto
    assert "Comparado com os 15 dias anteriores" in texto and "atendimento humano" in texto
    assert any(palavra in texto for palavra in ("subiu", "caiu", "igual"))
    _sem_hifen(list(_textos(miolo)) + [placeholder] + [o["label"] for o in opcoes])
    assert "lido " in " ".join(_textos([c for c in _componentes(miolo) if "fonte-curta" in _classes(c)]))
    assert {o["value"] for o in opcoes} == {PESSOA_PRESA, VIOLENCIA_DOMESTICA, PLANO_DE_SAUDE}
    assert placeholder.endswith("o mais usado")


def test_o_historico_segue_o_fluxo_da_lista() -> None:
    miolo, _, _ = _historico(fluxo=VIOLENCIA_DOMESTICA)
    assert "Como terminaram as conversas de Violência doméstica, dia a dia" in " ".join(_textos(miolo))


def test_trinta_dias_diz_por_que_nao_compara() -> None:
    miolo, _, _ = _historico(dias=30)
    texto = " ".join(_textos(miolo))
    assert "Os logs da Maria guardam 30 dias" in texto and "escolha 7 ou 15 dias" in texto


def test_o_historico_vazio_e_com_falha_tem_texto_proprio() -> None:
    tela = _da_tela()
    agora = datetime.now(FUSO)
    fonte = fontes.fonte_historico_dos_fluxos(Ambiente.PRODUCAO)
    vazio: Leitura[Any] = Leitura(None, Estado.VAZIO, fonte, agora)
    miolo, opcoes, placeholder = tela["conteudo_do_historico"](vazio, agora, None, Filtro(), 7, None)
    assert "Nenhuma conversa começou nos últimos 7 dias neste ambiente." in " ".join(_textos(miolo))
    assert opcoes == [] and placeholder == "Nenhum fluxo"
    falha: Leitura[Any] = Leitura(None, Estado.INDISPONIVEL, fonte, agora, "A fonte não respondeu.")
    miolo, _, _ = tela["conteudo_do_historico"](falha, agora, None, Filtro(), 7, None)
    assert [c for c in _componentes(miolo) if "texto-aviso" in _classes(c)]
    # O quadro inteiro, montado na tela, também tem a fonte e a hora.
    quadro = tela["quadro_do_historico"](vazio, agora, None, Filtro())
    assert "lido " in " ".join(_textos([c for c in _componentes(quadro) if "fonte-curta" in _classes(c)]))


def test_a_consulta_do_historico_converte_o_horario_antes_da_conta() -> None:
    # Sem o toMillis, o Logs Insights recusa a consulta ("Type Mismatch"), conferido na AWS em 24/11.
    from painel.dados.real import CONSULTA_DO_HISTORICO

    assert "floor((toMillis(ini) - 10800000) / 86400000) as dia" in CONSULTA_DO_HISTORICO
