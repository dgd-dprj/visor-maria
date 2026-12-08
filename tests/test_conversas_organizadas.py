"""A tela Conversas organizada (07/12): rodadas, dias da lista, tabela, fechar e o classificador de tom sob pedido."""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Any

import pytest

from painel.componentes.administracao import QuemVe
from painel.dados import classificador, fontes
from painel.dados.conversas import ConversaRecente, MensagemDaConversa
from painel.dados.modelo import FUSO, Estado, Leitura
from painel.pages import conversas

AGORA = datetime(2026, 12, 7, 11, 0, tzinfo=FUSO)
PRESA = "3df874f2-675a-4c43-9ec7-480f7c702f50"


def _textos(componente: Any) -> list[str]:
    if isinstance(componente, str):
        return [componente]
    if isinstance(componente, (list, tuple)):
        return [t for c in componente for t in _textos(c)]
    filhos = getattr(componente, "children", None)
    return _textos(filhos) if filhos is not None else []


def _m(seq: int, turno: int, autor: str, texto: str | None = "oi", fluxo: str = PRESA, minutos: int = 0, emocao: str | None = None) -> MensagemDaConversa:
    return MensagemDaConversa(seq, turno, autor, fluxo, AGORA + timedelta(minutes=minutos), texto, emocao)


CONVERSA = [
    _m(1, 0, "maria", fluxo=""),
    _m(2, 1, "assistido", "Meu irmão foi preso", fluxo="", minutos=1),
    _m(3, 1, "maria", minutos=1),
    _m(4, 2, "assistido", "Estou com medo", minutos=5),
    _m(5, 2, "maria", minutos=5),
]


# ── O classificador ──────────────────────────────────────────────────────────


def test_o_classificador_le_os_tres_itens_como_na_maria() -> None:
    assert classificador.interpretar("medo 2 0") == ("medo", 2, False)
    assert classificador.interpretar("<think>talvez raiva 2 0</think>\n\nangustia 1 1") == ("angustia", 1, True)
    assert classificador.interpretar("V12") is None, "a resposta do prompt v2 não serve mais"
    assert classificador.interpretar("não sei") is None


def test_o_classificador_tira_email_e_numeros_antes_do_modelo() -> None:
    mandados: list[str] = []

    def chamar(texto: str) -> tuple[str, int, int]:
        mandados.append(texto)
        return "neutra 3 0", 300, 6

    classificador.classificar([(1, "Meu CPF é 123.456.789-00 e o email ana@exemplo.org")], chamar)
    assert mandados == ["Meu CPF é [número] e o email [e-mail]"]


def test_o_classificador_devolve_rotulo_saida_e_tokens_na_ordem() -> None:
    respostas = {"um": ("medo 1 1", 230, 4), "dois": ("bla", 220, 5)}

    def chamar(texto: str) -> tuple[str, int, int]:
        if texto == "tres":
            raise TimeoutError
        return respostas[texto]

    lidas = classificador.classificar([(2, "um"), (4, "dois"), (6, "tres")], chamar)
    assert [lida.seq for lida in lidas] == [2, 4, 6]
    assert (lidas[0].emocao, lidas[0].tom, lidas[0].risco, lidas[0].violencia, lidas[0].saida, lidas[0].tokens_entrada) == (
        "medo",
        1,
        True,
        None,
        "medo 1 1",
        230,
    )
    assert lidas[1].emocao is None and lidas[1].saida == "bla", "saída fora do formato fica sem rótulo"
    assert lidas[2].falhou


def test_o_classificador_para_no_maximo_de_mensagens() -> None:
    lidas = classificador.classificar([(i, "x") for i in range(classificador.MAXIMO_DE_MENSAGENS + 5)], lambda _: ("N30", 1, 1))
    assert len(lidas) == classificador.MAXIMO_DE_MENSAGENS


def test_rodar_o_classificador_e_so_da_administracao_e_fica_registrado(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    lida = Leitura(CONVERSA, Estado.OK, fontes.fonte_conversa(), AGORA)
    monkeypatch.setattr(conversas, "ler_conversa", lambda _: lida)
    monkeypatch.setattr(classificador, "classificar", lambda itens: [classificador.Leitura(s, "triste", "nenhuma", "T0", 900, 224, 3) for s, _ in itens])
    with pytest.raises(PermissionError):
        conversas.rodar_o_classificador("chat-1", QuemVe(False, "x@exemplo.org", None))
    with caplog.at_level(logging.WARNING):
        guardado = conversas.rodar_o_classificador("chat-1", QuemVe(True, "admin@exemplo.org", None))
    assert "evento=conversa_classificada detalhe=chat-1" in caplog.text
    assert "Meu irmão" not in caplog.text and "Meu irmão" not in str(guardado), "o navegador recebe só rótulos"
    assert [i["seq"] for i in guardado["itens"]] == [2, 4], "só as mensagens da pessoa atendida"


def test_o_rotulo_do_classificador_aparece_e_o_resumo_conta() -> None:
    lidas = {
        2: classificador.Leitura(2, "ansioso", "nenhuma", "A0", 800, 224, 3),
        4: classificador.Leitura(4, "vulneravel", "relata", "V2", 1000, 226, 3),
    }
    leitura = Leitura(CONVERSA, Estado.OK, fontes.fonte_conversa(), AGORA)
    texto = " ".join(_textos(conversas._conversa("chat-1", leitura, conversas.BALOES, lidas)))
    assert "V2 · 1.000 ms" in texto and "relata violência" in texto
    assert "Relato de violência nesta conversa" in texto
    assert "ansiedade 1 e vulnerável 1" in texto
    assert "450 de entrada, 6 de saída" in texto


def test_guardado_de_outra_conversa_nao_vale() -> None:
    guardado = {"chat": "outra", "itens": [classificador.Leitura(2, "triste", "nenhuma", "T0", 1, 1, 1)._asdict()]}
    assert conversas._lidas_de(guardado, "chat-1") == {}
    assert set(conversas._lidas_de({**guardado, "chat": "chat-1"}, "chat-1")) == {2}


# ── O histórico organizado ───────────────────────────────────────────────────


def test_as_mensagens_ficam_por_rodada_e_o_caminho_dos_fluxos() -> None:
    assert [(r.turno, len(r.mensagens)) for r in conversas.rodadas(CONVERSA)] == [(0, 1), (1, 2), (2, 2)]
    assert conversas.fluxos_percorridos(CONVERSA) == ["Antes do fluxo", "Pessoa presa"]
    fichas = dict(conversas.fichas(CONVERSA))
    assert fichas["Durou"] == "5 min" and fichas["Rodadas"] == "3"
    assert fichas["Fluxos"] == "Antes do fluxo → Pessoa presa"


def test_a_tabela_tem_uma_linha_por_mensagem() -> None:
    leitura = Leitura(CONVERSA, Estado.OK, fontes.fonte_conversa(), AGORA)
    texto = " ".join(_textos(conversas._conversa("chat-1", leitura, conversas.TABELA, {})))
    assert "Tom gravado" in texto and "Classificador" in texto
    assert texto.count("não rodou") == 3, "as duas mensagens da pessoa, na tabela, e o aviso do classificador"


def test_a_lista_fica_por_dia_e_filtra_por_fluxo() -> None:
    def c(chat: str, dias: int, fluxo: str = PRESA) -> ConversaRecente:
        fim = AGORA - timedelta(days=dias)
        return ConversaRecente(chat, fim - timedelta(minutes=9), fim, fluxo, 5)

    lista = [c("a", 0), c("b", 0, ""), c("c", 1), c("d", 3)]
    grupos = conversas.por_dia(lista, AGORA.date())
    assert [(dia, [x.chat_id for x in itens]) for dia, itens in grupos] == [("Hoje", ["a", "b"]), ("Ontem", ["c"]), ("04/12", ["d"])]
    leitura = Leitura(lista, Estado.OK, fontes.fonte_conversas_recentes(), AGORA)
    so_presa = " ".join(_textos(conversas._lista(leitura, "", PRESA, AGORA)))
    assert "Antes do fluxo" not in so_presa.replace("Antes do fluxo 1", "")
    assert "9 min" in so_presa


def test_nome_do_dia() -> None:
    hoje = date(2026, 12, 7)
    assert conversas.nome_do_dia(hoje, hoje) == "Hoje"
    assert conversas.nome_do_dia(date(2026, 12, 6), hoje) == "Ontem"
    assert conversas.nome_do_dia(date(2026, 12, 1), hoje) == "01/12"


def test_a_conversa_real_com_o_classificador_tem_graficos_e_a_linha_do_tom() -> None:
    lidas = {
        2: classificador.Leitura(2, "ansioso", "nenhuma", "A0", 800, 224, 3),
        4: classificador.Leitura(4, "vulneravel", "relata", "V2", 1000, 226, 3),
    }
    leitura = Leitura(CONVERSA, Estado.OK, fontes.fonte_conversa(), AGORA)
    texto = " ".join(_textos(conversas._conversa("chat-1", leitura, conversas.BALOES, lidas)))
    assert "Emoção nas mensagens" in texto and "O tom ao longo da conversa" in texto
    assert "Relata violência" in texto, "a legenda dos pontos diz o nome de cada cor"
    sem_rodar = " ".join(_textos(conversas._conversa("chat-1", leitura, conversas.BALOES, {})))
    assert "Emoção nas mensagens" not in sem_rodar


def test_a_linha_do_tom_so_aparece_com_duas_mensagens_ou_mais() -> None:
    from painel.componentes import graficos_do_tom

    um = [classificador.Leitura(2, "triste", "nenhuma", "T0", 1, 1, 1)._asdict()]
    dois = [*um, classificador.Leitura(4, "normal", "nenhuma", "N0", 1, 1, 1)._asdict()]
    assert "O tom ao longo da conversa" not in " ".join(_textos(graficos_do_tom.graficos(um, "", com_linha=True)))
    assert "O tom ao longo da conversa" in " ".join(_textos(graficos_do_tom.graficos(dois, "", com_linha=True)))
