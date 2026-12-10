"""Os rótulos do prompt v4 (visor-maria #75, maria-langgraph-pp #691): a emoção (9 opções), o humor de 1 a 5
(gravado como `tom`) e o risco agora, lidos da API, rodados no classificador e mostrados nas telas Conversas e
Análise do tom, sem quebrar os rótulos v1, v2 e v3."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pytest

from painel.componentes import graficos_do_tom
from painel.dados import classificador, fontes
from painel.dados.conversas import MensagemDaConversa, conversa_simulada, emocao_de, mensagens_de, risco_de
from painel.dados.modelo import FUSO, Estado, Leitura
from painel.pages import analise_do_tom, conversas

AGORA = datetime(2026, 12, 8, 15, 0, tzinfo=FUSO)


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
            {"seq": 1, "turno": 1, "autor": "assistido", "fluxoId": "", "criadoEm": "2026-12-08T15:00:00Z", "texto": "oi", "rotulos": list(rotulos)},
        ]
    }


def _lida(seq: int, emocao: str, tom: int, risco: bool) -> dict[str, Any]:
    return classificador.Leitura(seq, emocao, None, f"{emocao} {tom} {int(risco)}", 900, 300, 6, tom=tom, risco=risco)._asdict()


# ── O classificador ──────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("saida", "esperado"),
    [
        ("medo 2 0", ("medo", 2, False)),
        ("Angústia 1 0", ("angustia", 1, False)),
        ("preocupação 2 0", ("angustia", 2, False)),
        ("neutro 3 0", ("neutra", 3, False)),
        ("confusão, 3, 0", ("confusao", 3, False)),
        ("ALÍVIO 4 0\n", ("alivio", 4, False)),
        ("<think>raiva 2 0?</think>medo 1 1", ("medo", 1, True)),
        ("neutra 3 0 ... alegria 5 0", ("alegria", 5, False)),
    ],
)
def test_le_emocao_humor_e_risco(saida: str, esperado: tuple[str, int, bool]) -> None:
    assert classificador.interpretar(saida) == esperado


@pytest.mark.parametrize("saida", ["", "medo", "medo 6 0", "medo 2 2", "vulneravel 2 0", "V12", "2", "medos 2 0"])
def test_descarta_saida_fora_do_formato(saida: str) -> None:
    assert classificador.interpretar(saida) is None


def test_o_prompt_e_igual_ao_da_maria() -> None:
    assert classificador.MODELO == "qwen.qwen3-32b-v1:0"
    for emocao in classificador.EMOCOES_V4:
        assert emocao in classificador.PROMPT
    assert "1 SOMENTE com perigo imediato que exige polícia ou emergência agora" in classificador.PROMPT
    assert "(despejo, luz cortada, pensão, dívida, remédio). Exemplos sem risco:" in classificador.PROMPT  # v5 (#694)
    assert classificador.PROMPT.endswith("/no_think")


def test_o_simulado_responde_no_formato_v4() -> None:
    for texto in ("Ele está aqui na porta me ameaçando agora.", "Estou com medo", "Preciso de ajuda.", "Obrigada!"):
        saida, _, _ = classificador._simulado(texto)
        assert classificador.interpretar(saida) is not None
    assert classificador.interpretar(classificador._simulado("Ele está na porta")[0]) == ("medo", 1, True)


# ── A leitura da API ─────────────────────────────────────────────────────────


def test_a_api_v4_traz_emocao_tom_e_risco() -> None:
    [m] = mensagens_de(_resposta({"tom": 2, "emocao": "medo", "risco": False}))
    assert (m.emocao, m.tom, m.risco, m.violencia) == ("medo", 2, False, None)


def test_rotulos_antigos_continuam_abrindo() -> None:
    [v3] = mensagens_de(_resposta({"tom": 3}))
    assert (v3.emocao, v3.tom, v3.risco) == (None, 3, None)
    [v2] = mensagens_de(_resposta({"emocao": "ansioso", "violencia": "possivel", "tom": 2}))
    assert (v2.emocao, v2.violencia, v2.tom, v2.risco) == ("ansioso", "possivel", 2, None)


@pytest.mark.parametrize(("valor", "esperado"), [("medo", "medo"), ("Angústia", "angustia"), ("triste", "triste"), ("feliz", None), (3, None), (None, None)])
def test_so_vale_emocao_conhecida(valor: Any, esperado: str | None) -> None:
    assert emocao_de(valor) == esperado


@pytest.mark.parametrize(("valor", "esperado"), [(True, True), (False, False), (1, None), ("true", None), (None, None)])
def test_so_vale_risco_booleano(valor: Any, esperado: bool | None) -> None:
    assert risco_de(valor) is esperado


def test_a_conversa_simulada_e_v4() -> None:
    da_pessoa = [m for m in conversa_simulada("x", AGORA) if m.autor == "assistido" and m.emocao]
    assert da_pessoa and all(m.emocao in classificador.EMOCOES_V4 and m.risco is not None and m.violencia is None for m in da_pessoa)


# ── Os gráficos ──────────────────────────────────────────────────────────────


def test_com_v4_o_risco_toma_o_lugar_da_violencia() -> None:
    itens = [_lida(1, "medo", 1, True), _lida(2, "angustia", 2, False), _lida(3, "neutra", 3, False)]
    assert graficos_do_tom.contagem_de_risco(itens) == [("sem_risco", 2), ("risco", 1)]
    texto = " ".join(_textos(graficos_do_tom.graficos(itens, "", com_linha=True)))
    assert "Risco agora" in texto and "Violência" not in texto and "Sem risco agora" in texto
    figura = graficos_do_tom.linha_do_tom(itens).children.figure
    cores = graficos_do_tom.cor_do_risco()
    assert list(figura.data[0].marker.color) == [cores["risco"], cores["sem_risco"], cores["sem_risco"]]
    assert "Risco agora" in figura.data[0].hovertext[0]


def test_so_com_rotulos_antigos_fica_a_violencia() -> None:
    antigos = [classificador.Leitura(1, "ansioso", "relata", "A21", 1, 1, 1, tom=2)._asdict()]
    texto = " ".join(_textos(graficos_do_tom.graficos(antigos, "")))
    assert "Violência" in texto and "Risco agora" not in texto


def test_so_o_numero_do_tom_nao_some() -> None:
    v3 = [{"seq": 1, "emocao": None, "violencia": None, "tom": 2, "falhou": False}, {"seq": 2, "emocao": None, "violencia": None, "tom": 4, "falhou": False}]
    assert len(graficos_do_tom.bons(v3)) == 2
    texto = " ".join(_textos(graficos_do_tom.graficos(v3, "vazio", com_linha=True)))
    assert graficos_do_tom.SO_O_NUMERO in texto and "O tom ao longo da conversa" in texto and "vazio" not in texto


def test_os_nomes_das_emocoes_tem_acento() -> None:
    assert graficos_do_tom.NOME_DA_EMOCAO["angustia"] == "Angústia" and graficos_do_tom.NOME_DA_EMOCAO["confusao"] == "Confusão"
    assert conversas.EMOCOES["alivio"] == "alívio"


# ── As telas ─────────────────────────────────────────────────────────────────


def test_a_conversa_mostra_o_risco_agora() -> None:
    mensagens = [MensagemDaConversa(1, 1, "assistido", "", AGORA, "Ele está na porta", "medo", None, 1, True)]
    leitura = Leitura(mensagens, Estado.OK, fontes.fonte_conversa(), AGORA)
    for modo in (conversas.BALOES, conversas.TABELA):
        texto = " ".join(_textos(conversas._conversa("chat-1", leitura, modo, {})))
        assert "medo" in texto and "risco agora" in texto and "tom 1 de 5 · muito negativo" in texto


def test_o_resumo_do_classificador_conta_o_risco() -> None:
    mensagens = [MensagemDaConversa(2, 1, "assistido", "", AGORA, "a", "medo", None, 1, True)]
    lidas = {2: classificador.Leitura(2, "medo", None, "medo 1 1", 1, 1, 1, tom=1, risco=True)}
    r = conversas.resumo_do_classificador(mensagens, lidas)
    assert r.riscos == {True: 1} and (r.iguais, r.comparadas) == (1, 1)
    leitura = Leitura(mensagens, Estado.OK, fontes.fonte_conversa(), AGORA)
    texto = " ".join(_textos(conversas._conversa("chat-1", leitura, conversas.BALOES, lidas)))
    assert "Risco agora" in texto


def test_o_risco_diferente_nao_e_igual_ao_gravado() -> None:
    gravada = MensagemDaConversa(2, 1, "assistido", "", AGORA, "a", "medo", None, 2, False)
    assert not conversas.mesmo_rotulo(classificador.Leitura(2, "medo", None, "medo 2 1", 1, 1, 1, tom=2, risco=True), gravada)
    item = {**_lida(2, "medo", 2, True), "gravada_emocao": "medo", "gravada_tom": 2, "gravada_risco": False}
    assert not analise_do_tom.igual_ao_gravado(item)
    assert analise_do_tom.igual_ao_gravado({**item, "gravada_risco": True})
    so_numero = {**_lida(2, "medo", 2, True), "gravada_emocao": None, "gravada_tom": 2, "gravada_risco": None}
    assert analise_do_tom.tem_gravado(so_numero) and analise_do_tom.igual_ao_gravado(so_numero), "o v3 grava só o número: compara só o tom"


def test_a_analise_do_lote_no_v4() -> None:
    resultados = [
        {"chat": "a", "fluxo": "", "fim": AGORA.isoformat(), "mensagens": 4, "erro": None, "itens": [_lida(2, "medo", 1, True), _lida(4, "medo", 2, False)]},
        {"chat": "b", "fluxo": "", "fim": AGORA.isoformat(), "mensagens": 2, "erro": None, "itens": [_lida(2, "neutra", 3, False)]},
    ]
    [linha] = analise_do_tom.por_fluxo(resultados)
    assert (linha["muito_mal"], linha["com_risco"], linha["mais_comum"]) == (1, 1, "medo")
    texto = " ".join(_textos(analise_do_tom.analise(resultados, [], 2, AGORA)))
    assert "Com risco agora" in texto and "Muito mal (tom 1)" in texto and "medo 1 1 → medo 2 0" in texto
    assert "Pior violência" not in texto and "Vulneráveis" not in texto


def test_o_chat_de_teste_mostra_o_risco() -> None:
    texto = " ".join(_textos(analise_do_tom.chat_de_teste([{**_lida(0, "medo", 1, True), "texto": "Ele está na porta", "hora": "15:00"}])))
    assert "Medo" in texto and "Risco agora" in texto


# ── O layout do desenho (08/12) ──────────────────────────────────────────────


def _classes(componente: Any) -> list[str]:
    if isinstance(componente, (list, tuple)):
        return [c for item in componente for c in _classes(item)]
    proprias = (getattr(componente, "className", None) or "").split()
    filhos = getattr(componente, "children", None)
    return proprias + (_classes(filhos) if filhos is not None and not isinstance(filhos, str) else [])


def test_as_barras_compactas_sao_html_com_nome_trilho_e_valor() -> None:
    barras = graficos_do_tom.grafico_de_barras([("medo", 3), ("culpa", 0), ("raiva", 1)], graficos_do_tom.NOME_DA_EMOCAO, {}, "Emoção nas mensagens")
    assert getattr(barras, "role", None) == "img" and getattr(barras, "className", None) == "tom-bc"
    linhas = barras.children
    assert [linha.children[0].children for linha in linhas] == ["Medo", "Culpa", "Raiva"]
    assert [linha.children[2].children for linha in linhas] == ["3 (75%)", "0", "1 (25%)"]
    cheios = [linha.children[1].children.style for linha in linhas]
    assert [c["width"] for c in cheios] == ["75%", "0%", "25%"] and cheios[0]["background"] == graficos_do_tom.VERDE
    assert not any(c.endswith("Graph") for c in _classes(barras)), "sem Plotly nas barras"


def test_as_barras_do_risco_tem_as_cores_de_estado() -> None:
    barras = graficos_do_tom.grafico_de_barras([("sem_risco", 2), ("risco", 2)], graficos_do_tom.NOME_DO_RISCO, graficos_do_tom.cor_do_risco(), "Risco")
    assert [linha.children[1].children.style["background"] for linha in barras.children] == [graficos_do_tom.SEM, graficos_do_tom.PIOR]
    sem_nada = graficos_do_tom.grafico_de_barras([("sem_risco", 0), ("risco", 0)], graficos_do_tom.NOME_DO_RISCO, {}, "Risco")
    assert [linha.children[2].children for linha in sem_nada.children] == ["0", "0"]


def test_por_conversa_tem_etiqueta_e_por_fluxo_destaca_o_risco() -> None:
    resultados = [
        {"chat": "a", "fluxo": "", "fim": AGORA.isoformat(), "mensagens": 2, "erro": None, "itens": [_lida(2, "medo", 1, True)]},
        {"chat": "b", "fluxo": "", "fim": AGORA.isoformat(), "mensagens": 2, "erro": None, "itens": [_lida(2, "neutra", 3, False)]},
    ]
    pecas = analise_do_tom.analise(resultados, [], 2, AGORA)
    texto, classes = " ".join(_textos(pecas)), _classes(pecas)
    assert "risco agora" in texto and "sem risco agora" in texto
    assert "tom-etiqueta" in classes and "cnv-risco-agora" in classes and "tom-alerta" in classes


def test_o_rodape_avisa_dados_ficticios_so_no_simulado(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PAINEL_FONTE", "simulado")
    assert analise_do_tom.rodape().endswith("dados e conversas fictícios para apresentação")
    monkeypatch.setenv("PAINEL_FONTE", "real")
    assert analise_do_tom.rodape().startswith("Fontes: logs do release") and "fictícios" not in analise_do_tom.rodape()


def test_o_chat_de_teste_tem_o_rotulo_da_mensagem() -> None:
    texto = " ".join(_textos(analise_do_tom._simulador()))
    assert "Mensagem de teste" in texto and f"prompt {classificador.VERSAO_PROMPT}" in texto


def test_v6_le_mais_de_uma_emocao_da_mais_forte_para_a_mais_fraca() -> None:
    assert classificador.interpretar_v6("angustia+medo 1 0") == ("angustia", 1, False, ("medo",))
    assert classificador.interpretar_v6("Angústia + Medo + tristeza 1 1") == ("angustia", 1, True, ("medo", "tristeza"))
    # Sinônimo vira uma das nove, repetida sai, e no máximo três.
    assert classificador.interpretar_v6("medo+preocupação+angustia+raiva+culpa 2 0") == ("medo", 2, False, ("angustia", "raiva"))
    # A saída de uma emoção só (v4 e v5, a da Maria) continua lida, sem outras.
    assert classificador.interpretar_v6("medo 2 0") == ("medo", 2, False, ())
    assert classificador.interpretar("angustia+medo 1 0") == ("angustia", 1, False)
    assert "ex.: angustia+medo 1 0" in classificador.PROMPT


def test_v6_a_leitura_traz_as_outras_e_os_graficos_contam_todas() -> None:
    from painel.componentes.graficos_do_tom import contagem_de_emocoes

    lida = classificador.classificar([(0, "x")], chamar=lambda _t: ("angustia+medo 1 0", 300, 5))[0]
    assert (lida.emocao, lida.outras, lida.saida) == ("angustia", ("medo",), "angustia+medo 1 0")
    conta = dict(contagem_de_emocoes([lida._asdict()]))
    assert conta["angustia"] == 1 and conta["medo"] == 1
