"""O número do tom de 1 a 5 (maria-langgraph-pp #662 e #664, 07/12): lido do rótulo gravado, mostrado na tela
Conversas e devolvido pelo classificador do Visor no prompt v2."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import pytest

from painel.componentes import graficos_do_tom
from painel.dados import classificador, fontes
from painel.dados.conversas import MensagemDaConversa, conversa_simulada, mensagens_de, tom_de
from painel.dados.modelo import FUSO, Estado, Leitura
from painel.pages import analise_do_tom, conversas

AGORA = datetime(2026, 12, 7, 15, 0, tzinfo=FUSO)


def _textos(componente: Any) -> list[str]:
    if isinstance(componente, str):
        return [componente]
    if isinstance(componente, (list, tuple)):
        return [t for c in componente for t in _textos(c)]
    filhos = getattr(componente, "children", None)
    return _textos(filhos) if filhos is not None else []


def _resposta(*rotulos: dict[str, Any]) -> dict[str, Any]:
    return {
        "mensagens": [
            {"seq": 1, "turno": 1, "autor": "assistido", "fluxoId": "", "criadoEm": "2026-12-07T15:00:00Z", "texto": "oi", "rotulos": list(rotulos)},
        ]
    }


# ── O rótulo gravado ─────────────────────────────────────────────────────────


def test_o_tom_vem_do_ultimo_rotulo() -> None:
    v1 = {"emocao": "triste", "violencia": "nenhuma", "versaoPrompt": "v1"}
    v2 = {"emocao": "ansioso", "violencia": "possivel", "tom": 2, "versaoPrompt": "v2"}
    [m] = mensagens_de(_resposta(v1, v2))
    assert (m.emocao, m.tom, m.violencia) == ("ansioso", 2, "possivel")
    [antigo] = mensagens_de(_resposta(v1))
    assert antigo.tom is None, "rótulo do prompt v1 vem sem o número"


@pytest.mark.parametrize(("valor", "esperado"), [(1, 1), (5, 5), ("3", 3), (0, None), (6, None), (2.5, None), ("alto", None), (None, None), (True, None)])
def test_so_vale_tom_de_1_a_5(valor: Any, esperado: int | None) -> None:
    assert tom_de(valor) == esperado


def test_o_balao_e_a_tabela_mostram_o_numero_do_tom() -> None:
    mensagens = [
        MensagemDaConversa(1, 1, "assistido", "", AGORA, "Estou com medo", "vulneravel", "possivel", 1),
        MensagemDaConversa(2, 1, "maria", "", AGORA + timedelta(minutes=1), "Entendi"),
    ]
    leitura = Leitura(mensagens, Estado.OK, fontes.fonte_conversa(), AGORA)
    baloes = " ".join(_textos(conversas._conversa("chat-1", leitura, conversas.BALOES, {})))
    assert "tom 1 de 5 · muito negativo" in baloes
    tabela = " ".join(_textos(conversas._conversa("chat-1", leitura, conversas.TABELA, {})))
    assert "tom 1 de 5 · muito negativo" in tabela


def test_so_o_numero_ja_conta_como_tom_gravado() -> None:
    m = MensagemDaConversa(1, 1, "assistido", "", AGORA, "oi", tom=3)
    assert not conversas.sem_tom([m])


def test_a_conversa_simulada_tem_o_numero_do_tom() -> None:
    tons = [m.tom for m in conversa_simulada("x", AGORA) if m.autor == "assistido" and m.emocao]
    assert tons and all(t in conversas.TONS for t in tons)


# ── O classificador do Visor ─────────────────────────────────────────────────


def test_o_prompt_do_visor_e_o_v5_da_maria() -> None:
    # v6 (10/12): só no Visor, em teste local; a Maria continua no v5. Os exemplos do v5 ficam.
    assert classificador.VERSAO_PROMPT == "v6"
    assert "três itens" in classificador.PROMPT and "humor de 1 a 5" in classificador.PROMPT and "3º o risco:" in classificador.PROMPT
    # maria-langgraph-pp #694: prisão sem dizer quando não é risco; prisão nas últimas horas é.
    assert '"meu irmão foi preso e estou com muito medo" -> medo 2 0' in classificador.PROMPT
    assert '"levaram meu marido preso hoje de manhã" -> angustia 1 1' in classificador.PROMPT


def test_a_leitura_guardada_antes_do_v2_continua_abrindo() -> None:
    antiga = {"seq": 2, "emocao": "triste", "violencia": "nenhuma", "saida": "T0", "ms": 1, "tokens_entrada": 1, "tokens_saida": 1, "falhou": False}
    assert conversas._lidas_de({"chat": "c", "itens": [antiga]}, "c")[2].tom is None


def test_o_resumo_conta_o_tom_e_compara_com_o_gravado() -> None:
    mensagens = [
        MensagemDaConversa(2, 1, "assistido", "", AGORA, "a", "ansioso", "nenhuma", 2),
        MensagemDaConversa(4, 2, "assistido", "", AGORA, "b", "ansioso", "nenhuma", 2),
        MensagemDaConversa(6, 3, "assistido", "", AGORA, "c", "triste", "nenhuma"),
    ]
    lidas = {
        2: classificador.Leitura(2, "ansioso", "nenhuma", "A20", 1, 1, 1, tom=2),
        4: classificador.Leitura(4, "ansioso", "nenhuma", "A30", 1, 1, 1, tom=3),
        6: classificador.Leitura(6, "triste", "nenhuma", "T20", 1, 1, 1, tom=2),
    }
    r = conversas.resumo_do_classificador(mensagens, lidas)
    assert r.tons == {2: 2, 3: 1}
    assert (r.iguais, r.comparadas) == (2, 3), "tom diferente não é igual; gravado sem número compara só emoção e violência"
    leitura = Leitura(mensagens, Estado.OK, fontes.fonte_conversa(), AGORA)
    texto = " ".join(_textos(conversas._conversa("chat-1", leitura, conversas.BALOES, lidas)))
    assert "negativo 2 e neutro 1" in texto


# ── Os gráficos e a Análise do tom ───────────────────────────────────────────


def _item(tom: int | None, emocao: str = "ansioso") -> dict[str, Any]:
    return classificador.Leitura(1, emocao, "nenhuma", "A20", 1, 1, 1, tom=tom)._asdict()


def test_a_linha_usa_a_escala_de_1_a_5_quando_todas_tem_numero() -> None:
    assert graficos_do_tom.com_numero_do_tom([_item(2), _item(4)])
    assert not graficos_do_tom.com_numero_do_tom([_item(2), _item(None)]), "com rótulo antigo no meio, a linha vai pela emoção"
    figura = graficos_do_tom.linha_do_tom([_item(1), _item(4)]).children.figure
    assert list(figura.data[0].y) == [1, 4]
    assert figura.layout.yaxis.ticktext[0] == "1 muito negativo"


def test_a_analise_do_lote_tem_o_tom_medio_e_compara_o_numero() -> None:
    assert analise_do_tom.tom_medio([_item(1), _item(2), _item(None)]) == 1.5
    assert analise_do_tom.tom_medio([_item(None)]) is None
    gravado = {**_item(2), "gravada_emocao": "ansioso", "gravada_violencia": "nenhuma", "gravada_tom": 2}
    assert analise_do_tom.igual_ao_gravado(gravado)
    assert not analise_do_tom.igual_ao_gravado({**gravado, "gravada_tom": 4})
    assert analise_do_tom.igual_ao_gravado({**gravado, "gravada_tom": None})


def test_o_chat_de_teste_mostra_o_numero_do_tom() -> None:
    texto = " ".join(_textos(analise_do_tom.chat_de_teste([{**_item(5, "normal"), "texto": "Obrigada!", "hora": "15:00"}])))
    assert "tom 5 muito positivo" in texto
