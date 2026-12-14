"""A tela Fluxos: o que a fonte real faz com as linhas por conversa, o filtro
por fluxo e por problema, e a tela com cada escolha seguindo as regras."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import dash
import pytest

from painel import historico_dos_fluxos as historico
from painel.componentes import filtro_de_dia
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


# ── A tela (canvas Fluxos, 02/12) ─────────────────────────────────────────


def _tela() -> dict[str, Any]:
    return next(p for p in dash.page_registry.values() if p["name"] == "Fluxos")["layout"].__globals__


ESCOLHAS = [{}, {"fluxo": PESSOA_PRESA}, {"fluxo": PLANO_DE_SAUDE}, {"etapa": 2}, {"fluxo": VIOLENCIA_DOMESTICA, "etapa": 0}]


@pytest.mark.parametrize("ambiente", list(Ambiente))
@pytest.mark.parametrize("periodo", ["hoje", "7dias", "30dias", "mes"])
@pytest.mark.parametrize("escolha", ESCOLHAS, ids=["sem", "pessoa presa", "plano de saude", "etapa", "violencia e etapa"])
def test_a_tela_com_cada_escolha_segue_as_regras(ambiente: Ambiente, periodo: str, escolha: dict[str, Any], cenario: str) -> None:
    tela = _tela()
    dados = tela["ler"](ambiente.value, periodo, None, None)
    montado = tela["corpo"](dados, tela["Escolha"].de(escolha))
    textos = list(_textos(montado))
    _sem_hifen(textos)
    assert not [t for t in textos if "sem dados" in t.lower()]
    for bloco in (c for c in _componentes(montado) if "quadro" in _classes(c)):
        notas = [c for c in _componentes(bloco) if "fonte-curta" in _classes(c)]
        assert notas and "lido " in "".join(_textos(notas[0]))


def test_os_blocos_do_desenho_aparecem_na_ordem() -> None:
    tela = _tela()
    texto = " ".join(_textos(tela["corpo"](tela["ler"]("release", "30dias", None, None), tela["Escolha"]())))
    ordem = [
        "FILTRO DOS GRÁFICOS",
        "Pessoa presa",
        "Violência doméstica",
        "Plano de saúde",
        "Até onde as conversas chegam",
        "Triagem por escrita livre",
        "Comparar os fluxos",
        "Problemas por fluxo, 30 dias",
    ]
    assert [texto.index(t) for t in ordem] == sorted(texto.index(t) for t in ordem)
    for etapa in tela["ETAPAS"]:
        assert etapa in texto
    for _, nome in tela["SAIDAS_DA_TRIAGEM"]:
        assert nome in texto


def test_o_clique_escolhe_e_o_mesmo_clique_tira() -> None:
    tela = _tela()
    Escolha, proxima, clique = tela["Escolha"], tela["proxima"], tela["CLIQUE"]

    def em(o: str, v: Any) -> dict[str, Any]:
        return {"tipo": clique, "o": o, "v": str(v), "k": ""}

    escolha = proxima(Escolha(), em("fluxo", PESSOA_PRESA))
    assert escolha == Escolha(PESSOA_PRESA, None)
    escolha = proxima(escolha, em("etapa", 2))
    assert escolha == Escolha(PESSOA_PRESA, 2)
    assert proxima(escolha, em("etapa", 2)) == Escolha(PESSOA_PRESA, None)
    # Outro fluxo tira a etapa; o mesmo fluxo tira o filtro.
    assert proxima(escolha, em("fluxo", PLANO_DE_SAUDE)) == Escolha(PLANO_DE_SAUDE, None)
    assert proxima(escolha, em("fluxo", PESSOA_PRESA)) == Escolha()
    assert proxima(escolha, em("tirar", "etapa")) == Escolha(PESSOA_PRESA, None)
    assert proxima(escolha, em("tirar", "tudo")) == Escolha()
    assert proxima(escolha, em("etapa", 9)) == escolha
    assert Escolha.de({"fluxo": "", "etapa": 7}) == Escolha()


def test_o_cartao_muda_com_o_uso_do_fluxo() -> None:
    tela = _tela()
    texto = " ".join(_textos(tela["corpo"](tela["ler"]("producao", "30dias", None, None), tela["Escolha"]())))
    # Na produção simulada, Pessoa presa tem muitas conversas; Plano de saúde, nenhuma.
    assert "Decide mais" in texto and "Sem conversas" in texto
    assert "ou o fluxo não está ligado, ou ninguém chegou até ele" in texto


def test_os_ids_dos_cliques_nao_se_repetem() -> None:
    tela = _tela()
    montado = tela["corpo"](tela["ler"]("release", "30dias", None, None), tela["Escolha"]())
    ids = [str(sorted(_props(c)["id"].items())) for c in _componentes(montado) if isinstance(_props(c).get("id"), dict)]
    assert ids and len(ids) == len(set(ids))


def test_a_triagem_e_a_duracao_seguem_o_periodo() -> None:
    fonte = FonteSimulada()
    hoje = datetime.now(FUSO).date()
    trinta = (hoje - timedelta(days=29), hoje)
    assert f"de {trinta[0]:%d/%m/%Y} a {hoje:%d/%m/%Y}" in fonte.triagem(Ambiente.RELEASE, None, trinta).fonte.nome
    sete = sum(r.vezes for r in fonte.triagem(Ambiente.RELEASE).valor or [])
    assert sum(r.vezes for r in fonte.triagem(Ambiente.RELEASE, None, trinta).valor or []) > sete
    duracao = fonte.duracao_das_conversas(Ambiente.PRODUCAO, None, trinta).valor or []
    assert duracao and all(d.minutos > 0 for d in duracao)


def test_o_tempo_medio_em_palavras() -> None:
    tempo = _tela()["_tempo"]
    assert (tempo(0.4), tempo(23.4), tempo(60), tempo(75)) == ("menos de 1 min", "23 min", "1 h", "1 h 15 min")


def test_a_janela_do_periodo_na_consulta_real(fonte: FonteReal, monkeypatch: pytest.MonkeyPatch) -> None:
    janelas: list[tuple[datetime, datetime]] = []

    def consultar(_ambientes: Any, inicio: datetime, fim: datetime, _consulta: str, **_: Any) -> list[dict[str, str]]:
        janelas.append((inicio, fim))
        return [{"fluxo": PESSOA_PRESA, "conversas": "4", "soma": "30.5", "ate2": "0", "ate5": "0", "ate15": "1", "ate60": "1"}]

    monkeypatch.setattr(fonte, "_consultar", consultar)
    leitura = fonte.duracao_das_conversas(Ambiente.PRODUCAO, None, (date(2026, 10, 20), date(2026, 10, 28)))
    assert janelas[0][0] == datetime(2026, 10, 20, tzinfo=FUSO)
    # O último dia é hoje: a janela vai até agora.
    assert janelas[0][1] >= AGORA
    assert leitura.valor and leitura.valor[0].minutos == 30.5 and leitura.valor[0].faixa == "ate15"


def test_a_consulta_do_historico_converte_o_horario_antes_da_conta() -> None:
    # Sem o toMillis, o Logs Insights recusa a consulta ("Type Mismatch"), conferido na AWS em 24/11.
    from painel.dados.real import CONSULTA_DO_HISTORICO

    assert "floor((toMillis(ini) - 10800000) / 86400000) as dia" in CONSULTA_DO_HISTORICO


# ── O calendário novo, a régua de horas e o mapa dia × hora (11/12) ───────


def test_tirar_o_periodo_as_horas_ou_o_dia_nao_mexe_na_escolha_e_limpar_mantem_o_mapa() -> None:
    tela = _tela()
    Escolha, proxima, clique = tela["Escolha"], tela["proxima"], tela["CLIQUE"]

    def em(o: str, v: Any) -> dict[str, Any]:
        return {"tipo": clique, "o": o, "v": str(v), "k": ""}

    cheia = Escolha(PESSOA_PRESA, 2, "sim")
    for campo in ("periodo", "horas", "dia"):
        assert proxima(cheia, em("tirar", campo)) == cheia
    assert proxima(cheia, em("tirar", "tudo")) == Escolha(mapa="sim")
    assert proxima(cheia, em("tirar", "fluxo")) == Escolha(mapa="sim")
    assert proxima(cheia, em("fluxo", PLANO_DE_SAUDE)) == Escolha(PLANO_DE_SAUDE, None, "sim")
    assert proxima(Escolha(), em("mapa", "sim")).mapa == "sim"
    assert proxima(cheia, em("mapa", "sim")).mapa is None
    assert Escolha.de(cheia.guardar()) == cheia
    assert Escolha.de({"mapa": "talvez"}) == Escolha()


def test_o_quadrado_do_mapa_escolhe_o_dia_e_a_hora_e_o_mesmo_tira() -> None:
    no_mapa = _tela()["no_mapa"]
    dia = date(2026, 12, 9)
    assert no_mapa(None, None, "2026-12-09:14") == (dia, (14, 15))
    assert no_mapa(dia, (14, 15), "2026-12-09:14") == (None, None)
    # Outro quadrado, ou o mesmo dia com outra faixa: escolhe o novo.
    assert no_mapa(dia, (14, 15), "2026-12-09:15") == (dia, (15, 16))
    assert no_mapa(dia, (12, 18), "2026-12-09:14") == (dia, (14, 15))
    for ruim in ("", "2026-12-09", "2026-12-09:24", "x:1"):
        assert no_mapa(None, None, ruim) is None


@pytest.mark.parametrize("faixa", [None, (14, 16), (18, 24)], ids=["dia todo", "14-16", "noite"])
def test_a_tela_com_horas_e_mapa_segue_as_regras(faixa: tuple[int, int] | None, cenario: str) -> None:
    tela = _tela()
    ontem = (datetime.now(FUSO) - timedelta(days=1)).date()
    for dia in (None, ontem):
        dados = tela["ler"]("producao", "7dias", None, None, dia, faixa)
        montado = tela["corpo"](dados, tela["Escolha"](mapa="sim"))
        textos = list(_textos(montado))
        _sem_hifen(textos)
        assert not [t for t in textos if "sem dados" in t.lower()]
        if cenario == "normal":
            assert "Quando as conversas começam" in " ".join(textos)
            celulas = [c for c in _componentes(montado) if isinstance(_props(c).get("id"), dict) and _props(c)["id"].get("o") == "celula"]
            assert len(celulas) == 24 * len(dados.dias_do_periodo)


def test_as_horas_recortam_os_cartoes_e_o_funil() -> None:
    """As partes da régua somam o todo: madrugada, manhã, tarde e noite dão o dia todo."""
    tela = _tela()
    if tela["ler"]("producao", "7dias", None, None).horas.estado is not Estado.OK:
        pytest.skip("sem a leitura hora a hora")

    def funil(faixa: tuple[int, int] | None) -> list[int]:
        dados = tela["ler"]("producao", "7dias", None, None, None, faixa)
        return tela["_funil"](tela["_total"](tela["_nas_horas"](dados, dados.horas), None, dados.dias))

    todo = funil(None)
    partes = [funil(f) for f in ((0, 6), (6, 12), (12, 18), (18, 24))]
    assert [sum(p[i] for p in partes) for i in range(4)] == todo


def test_o_endereco_abre_a_tela_filtrada() -> None:
    layout = next(p for p in dash.page_registry.values() if p["name"] == "Fluxos")["layout"]
    texto = " ".join(_textos(layout(periodo="7dias", horas="14-16")))
    assert "Horário 14h às 16h" in texto and "Período 7 dias" in texto
