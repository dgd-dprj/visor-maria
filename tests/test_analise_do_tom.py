"""A tela Análise do tom (07/12): as contas do lote, os gráficos, o que não vai ao navegador e o chat de teste."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

import pytest

from painel.componentes import graficos_do_tom
from painel.componentes.administracao import QuemVe
from painel.dados import classificador, fontes
from painel.dados import conversas as dados_das_conversas
from painel.dados.conversas import NAO_GRAVADA, MensagemDaConversa
from painel.dados.modelo import FUSO, Estado, Leitura
from painel.pages import analise_do_tom as tom

AGORA = datetime(2026, 12, 7, 11, 0, tzinfo=FUSO)
PRESA = "3df874f2-675a-4c43-9ec7-480f7c702f50"


def _textos(componente: Any) -> list[str]:
    if isinstance(componente, str):
        return [componente]
    if isinstance(componente, (list, tuple)):
        return [t for c in componente for t in _textos(c)]
    filhos = getattr(componente, "children", None)
    return _textos(filhos) if filhos is not None else []


def _item(
    seq: int, emocao: str | None, violencia: str | None = "nenhuma", saida: str = "N0", falhou: bool = False, gravada: str | None = None
) -> dict[str, Any]:
    return {
        "seq": seq,
        "emocao": emocao,
        "violencia": violencia,
        "saida": saida,
        "ms": 1000,
        "tokens_entrada": 224,
        "tokens_saida": 3,
        "falhou": falhou,
        "gravada_emocao": gravada,
        "gravada_violencia": "nenhuma" if gravada else None,
    }


RESULTADOS: list[dict[str, Any]] = [
    {
        "chat": "a",
        "fluxo": PRESA,
        "fim": AGORA.isoformat(),
        "mensagens": 6,
        "erro": None,
        "itens": [_item(2, "ansioso", saida="A0"), _item(4, "vulneravel", "relata", "V2")],
    },
    {
        "chat": "b",
        "fluxo": PRESA,
        "fim": AGORA.isoformat(),
        "mensagens": 4,
        "erro": None,
        "itens": [_item(2, "normal", gravada="normal"), _item(4, None, None, "bla")],
    },
    {"chat": "c", "fluxo": "", "fim": AGORA.isoformat(), "mensagens": 2, "erro": None, "itens": [_item(2, None, None, "", falhou=True)]},
    {"chat": "d", "fluxo": "", "fim": AGORA.isoformat(), "mensagens": 0, "erro": "nao_gravada", "itens": []},
]


def test_os_totais_do_lote() -> None:
    t = tom.totais(RESULTADOS)
    assert (t["conversas"], t["com_mensagens"], t["nao_gravadas"]) == (4, 3, 1)
    assert (t["mensagens"], t["classificadas"], t["fora_do_formato"], t["sem_resposta"]) == (5, 3, 1, 1)
    assert (t["gravadas"], t["iguais"]) == (1, 1)
    assert t["tokens"] == 5 * 227


def test_as_contagens_dos_graficos_seguem_a_escala() -> None:
    itens = [i for r in RESULTADOS for i in r["itens"]]
    v4 = [(chave, 0) for chave, _ in graficos_do_tom.EMOCOES_V4]
    assert graficos_do_tom.contagem_de_emocoes(itens) == [*v4, ("normal", 1), ("ansioso", 1), ("vulneravel", 1)], "as antigas só quando aparecem"
    assert graficos_do_tom.contagem_de_violencia(itens) == [("nenhuma", 2), ("possivel", 0), ("relata", 1)]


def test_por_fluxo_e_por_conversa() -> None:
    linhas = {linha["fluxo"]: linha for linha in tom.por_fluxo(RESULTADOS)}
    assert linhas[PRESA]["conversas"] == 2 and linhas[PRESA]["com_relato"] == 1 and linhas[PRESA]["vulneraveis"] == 1
    assert [tom.codigo(i) for i in RESULTADOS[1]["itens"]] == ["N0", "?"]
    assert tom.codigo(RESULTADOS[2]["itens"][0]) == "x"
    texto = " ".join(_textos(tom.analise(RESULTADOS, [], 4, AGORA)))
    assert "A0 → V2" in texto and "sem mensagens gravadas" in texto
    assert "Emoção nas mensagens" in texto and "Violência" in texto and "Por fluxo" in texto


def test_o_progresso_aparece_enquanto_le() -> None:
    texto = " ".join(_textos(tom.analise(RESULTADOS[:1], [["e", "", ""]], 5, AGORA)))
    assert "Lendo 1 de 5 conversas" in texto


def test_ler_uma_conversa_manda_ao_navegador_so_os_rotulos(monkeypatch: pytest.MonkeyPatch) -> None:
    mensagens = [
        MensagemDaConversa(1, 0, "maria", PRESA, AGORA, "Olá"),
        MensagemDaConversa(2, 1, "assistido", PRESA, AGORA, "Texto secreto da pessoa", "triste", "nenhuma"),
        MensagemDaConversa(3, 1, "maria", PRESA, AGORA, "Entendi"),
    ]
    monkeypatch.setattr(tom, "ler_conversa", lambda _: Leitura(mensagens, Estado.OK, fontes.fonte_conversa(), AGORA))
    mandados: list[list[tuple[int, str]]] = []

    def classificar(itens: list[tuple[int, str]]) -> list[classificador.Leitura]:
        mandados.append(itens)
        return [classificador.Leitura(s, "triste", "nenhuma", "T0", 900, 224, 3) for s, _ in itens]

    monkeypatch.setattr(classificador, "classificar", classificar)
    resultado = tom.ler_uma("chat-1", "", AGORA.isoformat())
    assert mandados == [[(2, "Texto secreto da pessoa")]], "só a pessoa atendida vai ao classificador"
    # #89: a frase da emoção principal vem junto, mas só ela, e o lote a tira antes do armazém da sessão.
    assert (resultado["emocao_principal"], resultado["frase"]) == ("triste", "Texto secreto da pessoa")
    assert "Texto secreto" not in str({k: v for k, v in resultado.items() if k != "frase"})
    assert resultado["itens"][0]["gravada_emocao"] == "triste" and resultado["fluxo"] == PRESA
    monkeypatch.setattr(tom, "ler_uma", lambda *_: resultado)
    monkeypatch.setattr(tom, "quem_ve", lambda: QuemVe(True, "admin@exemplo.org", ("Admin",)))
    _, resultados, _, frases = tom.ler_a_proxima(1, [["chat-1", "", ""]], [], {})
    assert "Texto secreto" not in str(resultados) and frases == {"chat-1": "Texto secreto da pessoa"}


def test_conversa_sem_gravacao_entra_como_tal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tom, "ler_conversa", lambda _: Leitura(None, Estado.VAZIO, fontes.fonte_conversa(), AGORA, NAO_GRAVADA))
    assert tom.ler_uma("chat-1", "", "")["erro"] == "nao_gravada"


def test_o_chat_de_teste_mostra_o_rotulo_de_cada_frase() -> None:
    mensagens = [
        {**classificador.Leitura(0, "vulneravel", "relata", "V2", 900, 224, 3)._asdict(), "texto": "Meu irmão foi preso", "hora": "11:00"},
        {**classificador.Leitura(1, None, None, "", 900, 0, 0, falhou=True)._asdict(), "texto": "oi", "hora": "11:01"},
    ]
    texto = " ".join(_textos(tom.chat_de_teste(mensagens)))
    assert "Vulnerável" in texto and "Relata violência" in texto and "V2 · 900 ms" in texto
    assert "não respondeu" in texto


def test_os_exemplos_sao_inventados_e_sem_hifen() -> None:
    assert len(tom.EXEMPLOS) >= 5
    assert not any("-" in e or "—" in e for e in tom.EXEMPLOS)


def test_eventos_do_tom_contam_as_falhas_da_maria(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PAINEL_FONTE", "real")
    leitura = dados_das_conversas.ler_eventos_do_tom(lambda _i, _f, _c: [{"evento": "sentimento_saida_invalida", "n": "3"}, {"evento": "outro", "n": "9"}])
    assert leitura.estado is Estado.OK and leitura.valor == {"sentimento_nao_classificou": 0, "sentimento_saida_invalida": 3}


def test_a_tela_abre_com_o_chat_de_teste(layout_da_tela: Callable[[str], Any]) -> None:
    texto = " ".join(_textos(layout_da_tela("Análise do tom")))
    assert "O que a Maria já fez" in texto and "Rodar nas 6 conversas do período" in texto and "Chat de teste" in texto


def test_o_lote_registra_quem_rodou(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    monkeypatch.setattr(tom, "ler_uma", lambda chat, fluxo, fim: {"chat": chat, "fluxo": fluxo, "fim": fim, "mensagens": 0, "erro": None, "itens": []})
    monkeypatch.setattr(tom, "quem_ve", lambda: QuemVe(True, "admin@exemplo.org", None))
    fila = [["a", "", ""], ["b", "", ""], ["c", "", ""], ["d", "", ""]]
    with caplog.at_level(logging.WARNING):
        resto, resultados, parado, _frases = tom.ler_a_proxima(1, fila, [])
    assert resto == [["d", "", ""]] and [r["chat"] for r in resultados] == ["a", "b", "c"] and not parado
    assert caplog.text.count("evento=conversa_classificada") == 3


def test_a_lista_de_hoje_vem_antes(monkeypatch: pytest.MonkeyPatch) -> None:
    # A fila do lote segue a ordem da lista: a conversa mais recente primeiro.
    recentes = dados_das_conversas.conversas_simuladas(AGORA)
    assert recentes[0].fim > recentes[-1].fim and recentes[0].fim > AGORA - timedelta(hours=1)
