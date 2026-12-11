"""A tela Conversas com o período e o horário, a linha do tempo do caso e o código do caso (11/12)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

import dash
import pytest

from painel import periodo
from painel.dados import conversas as dados_das_conversas
from painel.dados.conversas import (
    ConversaRecente,
    PassoDoCaso,
    cabe_na_consulta,
    codigo_do_caso,
    consulta_do_caso,
    ler_linha_do_tempo,
    passos_das_linhas,
)
from painel.dados.modelo import FUSO, Ambiente, Estado, Leitura
from painel.pages import conversas
from tests.test_regras_de_texto import _sem_hifen, _textos

FLUXO = "cabb2495-4e12-4f4a-9956-3d20649059bc"


def _linha(hora: str, evento: str, parte: str = "chat-1", **mais: str) -> dict[str, str]:
    return {"quando": f"2026-12-10 {hora}.500", "parte": parte, "evento": evento, "level": "30", **mais}


# Como os logs do release devolveram uma conversa de verdade (10/12), sem o chatId, mais um assunto, o Verde e um erro.
LINHAS = [
    _linha("20:10:30", "orquestrador_fluxo_identificado"),
    _linha("20:10:30", "atendimento_criado", fluxo=FLUXO),
    _linha("20:10:31", "pergunta_enviada", fluxo=FLUXO),
    _linha("20:11:01", "resposta_recebida", fluxo=FLUXO),
    _linha("20:11:02", "pergunta_enviada", fluxo=FLUXO),
    _linha("20:11:40", "rg_parece_cpf", fluxo=FLUXO),
    _linha("20:11:55", "verde_chamada", chamada="pessoa", resultado="nao_ok", tipoErro="nao_encontrado", duracaoMs="1430"),
    _linha("20:11:56", "verde_chamada", chamada="orgao-violencia-domestica", resultado="nao_ok", tipoErro="timeout", duracaoMs="25000"),
    {**_linha("20:11:57", "falha_qualquer"), "level": "50"},
    _linha("20:12:00", "atendimento_finalizado", destino="atendimento_humano", motivoHandoff="nao_e_vitima"),
    _linha("20:12:01", "proximo_assunto_aberto"),
    _linha("20:13:00", "pergunta_enviada", parte="chat-1-assunto-2"),
    _linha("20:13:30", "conversa_encerrada", parte="chat-1-assunto-2"),
    # O `like` acha pedaço: uma conversa que só contém o chatId não entra.
    _linha("20:14:00", "atendimento_criado", parte="outro-chat-1-assunto-2"),
    _linha("20:15:00", "sentimento_nao_classificou"),
]


def test_os_logs_viram_os_passos_do_caso() -> None:
    passos = passos_das_linhas(LINHAS, "chat-1")
    resumo = [(p.quando.strftime("%H:%M:%S"), p.tipo, p.titulo, p.detalhe, p.parte) for p in passos]
    assert resumo[0][:3] == ("17:10:30", "fluxo", "A triagem achou o fluxo"), "na hora de Brasília, com o fluxo da linha seguinte"
    assert resumo[0][3] == resumo[1][3] != ""
    assert resumo[1][1:3] == ("entrada", "Entrada no fluxo")
    assert resumo[2][1:4] == ("conversa", "Conversa", "2 perguntas da Maria e 1 resposta da pessoa")
    assert passos[2].ate is not None and passos[2].ate.strftime("%H:%M:%S") == "17:11:02"
    assert resumo[3][1] == "aviso"
    assert resumo[4][1:4] == ("verde", "Consulta ao Verde: busca da pessoa", "não achou · 1,4 s")
    assert resumo[5][1:4] == ("erro", "Consulta ao Verde: órgão de violência doméstica", "passou do prazo · 25,0 s")
    assert resumo[6][1:3] == ("erro", "Erro na Maria")
    assert resumo[7][1:4] == ("encaminhamento", "Foi para o atendimento humano", "Não é a vítima")
    assert resumo[8][1:3] == ("assunto", "Abriu outro assunto")
    assert [r[4] for r in resumo[9:]] == [2, 2], "o próximo assunto, com o número dele"
    assert resumo[-1][1:3] == ("fim", "Conversa encerrada")
    assert len(passos) == 11, "sem a outra conversa e sem o evento do tom"


def test_a_consulta_so_aceita_chat_id_que_cabe_entre_aspas() -> None:
    assert cabe_na_consulta("5521999999999@c.us") and cabe_na_consulta("chat-1")
    for ruim in ('a"b', "a b", "a/b", "a\\b", "a?b", "a#b", "", "x" * 101):
        assert not cabe_na_consulta(ruim)
        with pytest.raises(ValueError):
            consulta_do_caso(ruim)
    consulta = consulta_do_caso("chat-1")
    assert 'chatId = "chat-1" or chatId like "chat-1-assunto-"' in consulta and 'evento != "historico_lido"' in consulta


def test_a_linha_do_tempo_olha_so_a_janela_da_conversa(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dados_das_conversas, "fonte_simulada_ligada", lambda: False)
    pedidos: list[tuple[Ambiente, datetime, datetime]] = []

    def consultar(ambiente: Ambiente, inicio: datetime, fim: datetime, consulta: str) -> list[dict[str, str]]:
        pedidos.append((ambiente, inicio, fim))
        return LINHAS

    agora = datetime.now(FUSO)
    da_lista = ConversaRecente("chat-1", agora - timedelta(hours=2), agora - timedelta(hours=1), FLUXO, 9)
    lida = ler_linha_do_tempo("chat-1-assunto-2", Ambiente.PRODUCAO, da_lista, consultar)
    assert lida.estado is Estado.OK and lida.valor is not None and len(lida.valor) == 11
    ambiente, inicio, fim = pedidos[0]
    assert ambiente is Ambiente.PRODUCAO
    assert inicio == da_lista.inicio - timedelta(minutes=5) and fim == da_lista.fim + timedelta(minutes=5)
    falhou = ler_linha_do_tempo("chat-1", Ambiente.RELEASE, None, lambda *_: (_ for _ in ()).throw(RuntimeError()))
    assert falhou.estado is Estado.INDISPONIVEL and "não responderam" in (falhou.motivo or "")
    assert ler_linha_do_tempo('a"b', Ambiente.RELEASE, None, consultar).estado is Estado.INDISPONIVEL


def test_o_codigo_do_caso_e_curto_estavel_e_depende_da_chave() -> None:
    a = codigo_do_caso("chat-1", "chave")
    assert len(a) == 5 and a.isalnum() and a.isupper() or a.isdigit()
    assert codigo_do_caso("chat-1", "chave") == a == codigo_do_caso("chat-1-assunto-2", "chave"), "o mesmo para a conversa toda"
    assert codigo_do_caso("chat-1", "outra") != a and codigo_do_caso("chat-2", "chave") != a


# ── A lista com o período e o horário ────────────────────────────────────────


def _conversa(fim: datetime) -> ConversaRecente:
    return ConversaRecente(f"c{fim:%d%H}", fim - timedelta(minutes=5), fim, FLUXO, 3)


def test_a_lista_filtra_pelo_periodo_e_pelo_horario() -> None:
    agora = datetime(2026, 12, 11, 15, 0, tzinfo=FUSO)
    lista = [_conversa(datetime(2026, 12, d, h, 30, tzinfo=FUSO)) for d in (1, 9, 10, 11) for h in (9, 14)]
    sete = periodo.montar("7dias", None, agora)
    assert {c.fim.day for c in conversas.no_periodo(lista, sete)} == {9, 10, 11}
    assert [(c.fim.day, c.fim.hour) for c in conversas.no_periodo(lista, sete, (14, 16))] == [(9, 14), (10, 14), (11, 14)]
    assert conversas.no_periodo(lista, None) == lista
    assert conversas.por_hora(lista)[14] == 4 and conversas.por_hora(lista)[9] == 4 and sum(conversas.por_hora(lista)) == 8
    assert conversas.nome_do_periodo(periodo.montar("30dias", None, agora), None) == "últimos 30 dias"
    assert conversas.nome_do_periodo(sete, (14, 16)) == "7 dias · 05/12 a 11/12, das 14h às 16h"
    antigo = periodo.montar("intervalo", "2026-10-01/2026-10-05", agora)
    assert conversas.antes_dos_logs(antigo, agora) and not conversas.antes_dos_logs(sete, agora)


def test_a_lista_diz_quando_o_periodo_nao_tem_conversa() -> None:
    agora = datetime.now(FUSO)
    lida = Leitura([_conversa(agora - timedelta(days=2))], Estado.OK, dados_das_conversas.fontes.fonte_historico_de_conversas(), agora)
    hoje = periodo.montar("hoje", None, agora)
    texto = " ".join(_textos(conversas._lista(lida, "", "", agora, p=hoje)))
    assert "Nenhuma conversa no release neste período." in texto


def test_o_filtro_da_lista_mostra_e_tira_o_periodo_e_o_horario() -> None:
    agora = datetime(2026, 12, 11, 15, 0, tzinfo=FUSO)
    padrao = " ".join(_textos(conversas._filtro(periodo.montar("30dias", None, agora), None)))
    assert "FILTRO DA LISTA" in padrao and "Limpar" not in padrao
    filtrado = " ".join(_textos(conversas._filtro(periodo.montar("7dias", None, agora), (14, 16))))
    assert "Período 7 dias" in filtrado and "Horário" in filtrado and "Limpar" in filtrado


def test_o_endereco_abre_a_lista_filtrada() -> None:
    pagina = next(p for p in dash.page_registry.values() if p["name"] == "Conversas")
    texto = " ".join(_textos(pagina["layout"](periodo="7dias", horas="14-16")))
    assert "PERÍODO E HORÁRIO" in texto and "FILTRO DA LISTA" in texto
    assert "das 14h às 16h" in texto


# ── A conversa: o modo Linha do tempo e o código ─────────────────────────────


def _passos() -> Leitura[list[PassoDoCaso]]:
    agora = datetime(2026, 12, 10, 17, 30, tzinfo=FUSO)
    return Leitura(dados_das_conversas.passos_simulados(agora), Estado.OK, dados_das_conversas.fontes.fonte_linha_do_tempo(), agora)


def test_a_linha_do_tempo_mostra_cada_passo_com_hora_minuto_e_segundo() -> None:
    texto = " ".join(_textos(conversas._trilho(_passos(), "K7F2Q")))
    assert "Linha do tempo do caso K7F2Q" in texto
    assert "16:50:00" in texto and "16:50:02 a 16:59:12" in texto
    assert "Foi para o atendimento humano" in texto and "RG não encontrado" in texto
    _sem_hifen([t for t in _textos(conversas._trilho(_passos(), "K7F2Q")) if ":" not in t])
    vazio = " ".join(
        _textos(conversas._trilho(Leitura(None, Estado.VAZIO, _passos().fonte, _passos().lido_em, "Nenhum evento desta conversa nos logs."), None))
    )
    assert "Nenhum evento desta conversa nos logs." in vazio


def test_a_hora_do_passo_noutro_dia_leva_a_data() -> None:
    p = PassoDoCaso(datetime(2026, 12, 11, 0, 2, 3, tzinfo=FUSO), "fim", "Conversa encerrada")
    assert conversas.hora_do_passo(p, date(2026, 12, 10)) == "11/12 00:02:03"
    assert conversas.hora_do_passo(p, date(2026, 12, 11)) == "00:02:03"


def test_a_conversa_tem_o_modo_linha_do_tempo_e_o_codigo() -> None:
    assert ("linha", "Linha do tempo") in conversas.MODOS
    agora = datetime.now(FUSO)
    mensagens = dados_das_conversas.conversa_simulada("simulado01", agora)
    lida = Leitura(mensagens, Estado.OK, dados_das_conversas.fontes.fonte_conversa(), agora)
    texto = " ".join(_textos(conversas._conversa("simulado01", lida, conversas.LINHA, None, "K7F2Q", _passos())))
    assert "Código do caso" in texto and "K7F2Q" in texto and "Linha do tempo do caso" in texto
    baloes = " ".join(_textos(conversas._conversa("simulado01", lida, conversas.BALOES, None, "K7F2Q", None)))
    assert "Linha do tempo do caso" not in baloes, "a linha do tempo só no modo dela"


def test_a_conversa_da_producao_mostra_a_linha_do_tempo_direto() -> None:
    agora = datetime.now(FUSO)
    c = ConversaRecente("chat-1", agora - timedelta(minutes=9), agora, FLUXO, 7, ambiente=Ambiente.PRODUCAO)
    texto = " ".join(_textos(conversas._conversa_da_producao("chat-1", c, agora, "K7F2Q", _passos())))
    assert "Código do caso" in texto and "Linha do tempo do caso K7F2Q" in texto


def test_tirar_volta_o_periodo_e_o_horario(monkeypatch: pytest.MonkeyPatch) -> None:
    class Ctx:
        def __init__(self, v: str) -> None:
            self.triggered_id = {"tipo": conversas.TIRAR, "v": v}
            self.triggered = [{"value": 1}]

    resultados: dict[str, Any] = {}
    for v in ("periodo", "horas", "tudo"):
        monkeypatch.setattr(conversas.dash, "ctx", Ctx(v))
        resultados[v] = conversas.tirar([1])
    assert resultados["periodo"][0] == {"escolha": "30dias", "data": None, "mes": None} or resultados["periodo"][0]["escolha"] == "30dias"
    assert resultados["periodo"][1] is dash.no_update
    assert resultados["horas"][0] is dash.no_update and resultados["horas"][1] is None
    assert resultados["tudo"][0]["escolha"] == "30dias" and resultados["tudo"][1] is None
