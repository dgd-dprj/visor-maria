"""#89: a conversa de teste com a Maria do release e a frase de cada conversa na Análise do tom."""

from __future__ import annotations

import logging
from typing import Any

import pytest
from dash.exceptions import PreventUpdate

from painel.componentes.administracao import QuemVe
from painel.dados import classificador
from painel.dados import conversa_com_a_maria as maria
from painel.dados.conversas import FalhaDaConversa
from painel.pages import analise_do_tom as tom

ADMIN = QuemVe(True, "admin@exemplo.org", ("Admin",))


def _textos(componente: Any) -> list[str]:
    if isinstance(componente, str):
        return [componente]
    if isinstance(componente, (list, tuple)):
        return [t for c in componente for t in _textos(c)]
    filhos = getattr(componente, "children", None)
    return _textos(filhos) if filhos is not None else []


@pytest.mark.parametrize(
    ("texto", "tem"),
    [("123.456.789-09", True), ("12345678", True), ("RG 12 345 678", True), ("tenho 2 filhos de 10 e 12 anos", False), ("liguei 3 vezes", False)],
)
def test_numero_longo_parece_documento(texto: str, tem: bool) -> None:
    assert maria.tem_documento(texto) is tem


def test_documento_nem_sai_do_visor() -> None:
    chamadas: list[str] = []

    def postar(rota: str, _corpo: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        chamadas.append(rota)
        return 200, {}

    with pytest.raises(FalhaDaConversa, match="não se usa documento"):
        maria.falar("teste-visor-x", "meu CPF é 123.456.789-09", None, postar)
    assert not chamadas


def test_comeca_pelo_orquestrador_e_segue_o_link_responder() -> None:
    chamadas: list[tuple[str, dict[str, Any]]] = []
    respostas: list[dict[str, Any]] = [
        {
            "resposta": "Você é a vítima?",
            "tipoResposta": "sim_nao",
            "opcoes": ["Sim", "Não"],
            "status": "em_andamento",
            "_links": {"responder": {"href": "/atendimentos/respostas"}},
        },
        {"resposta": "Vou passar para o atendimento humano.", "status": "handoff_humano", "motivoHandoff": "nao_e_vitima"},
    ]

    def postar(rota: str, corpo: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        chamadas.append((rota, corpo))
        return 200, respostas[len(chamadas) - 1]

    primeira = maria.falar("teste-visor-x", "meu ex me ameaçou", None, postar)
    assert chamadas[0] == ("/atendimentos/orquestrador", {"chatId": "teste-visor-x", "idUsuario": "teste-visor-x", "mensagem": "meu ex me ameaçou"})
    assert primeira.opcoes == ("Sim", "Não") and maria.desfecho(primeira) is None
    segunda = maria.falar("teste-visor-x", "Não", primeira, postar)
    assert chamadas[1] == ("/atendimentos/respostas", {"chatId": "teste-visor-x", "resposta": "false"}), "Sim/Não vai como a Tykhe manda"
    assert maria.desfecho(segunda) == "Vai para o atendimento humano (nao_e_vitima)"
    with pytest.raises(FalhaDaConversa, match="já acabou"):
        maria.falar("teste-visor-x", "oi", segunda, postar)


def test_api_com_erro_diz_o_status() -> None:
    with pytest.raises(FalhaDaConversa, match="respondeu 400: resposta não pode ser vazia"):
        maria.falar("teste-visor-x", "oi", None, lambda _r, _c: (400, {"erro": "resposta não pode ser vazia"}))


def test_link_fora_da_api_nao_e_seguido() -> None:
    fala = maria.fala_de({"resposta": "x", "_links": {"responder": {"href": "https://outro.exemplo.org/x"}}})
    assert fala.responder is None


def _classificar(itens: list[tuple[int, str]]) -> list[classificador.Leitura]:
    return [classificador.Leitura(s, "medo", None, "medo 2 1", 900, 224, 3, False, 2, True) for s, _ in itens]


def test_a_conversa_simulada_vai_ao_fim_com_o_resumo(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    monkeypatch.setattr(classificador, "classificar", _classificar)
    with caplog.at_level(logging.WARNING):
        estado = tom.avancar(None, "Meu marido me bateu ontem e estou com medo", ADMIN)
    assert estado["chat"].startswith("teste-visor-") and estado["fim"] is None
    assert f"evento=simulador_com_a_maria detalhe={estado['chat']}" in caplog.text and "bateu" not in caplog.text
    estado = tom.avancar(estado, "Sim", ADMIN)
    estado = tom.avancar(estado, "Não", ADMIN)
    assert maria.pede_documento(maria.FalaDaMaria(**estado["fala"])) and estado["fim"] is None
    estado = tom.avancar(estado, "não estou com o documento agora", ADMIN)
    assert estado["fim"] == "Vai para o atendimento humano (simulado)"
    assert [m["autor"] for m in estado["mensagens"]] == ["assistido", "maria"] * 4
    # As respostas de botão (Sim, Não) ficam fora do classificador e do resumo.
    assert [bool(m.get("botao")) for m in estado["mensagens"] if m["autor"] == "assistido"] == [False, True, True, False]
    resumo = dict(tom.resumo_da_conversa(estado["mensagens"]))
    assert resumo["A frase que mais pesou"].startswith("Meu marido") and "Medo" in resumo["Emoção principal"]
    texto = " ".join(_textos(tom.conversa_com_a_maria(estado)))
    assert "Desfecho: " in texto and "Medo" in texto and "Meu marido me bateu ontem" in texto and "#720" in texto
    assert "sim, em alguma mensagem" in texto


def test_o_botao_vai_pelo_numero_sem_acento_no_id(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(classificador, "classificar", _classificar)
    estado = tom.avancar(None, "oi, preciso de ajuda", ADMIN)
    ids = [b.id for b in _botoes(tom.conversa_com_a_maria(estado))]
    assert [i["v"] for i in ids] == ["0", "1"], "o id leva o número, não o texto com acento"
    assert tom.opcao_clicada(estado, "1") == "Não" and tom.opcao_clicada(estado, "9") == "" and tom.opcao_clicada(None, "0") == ""


def _botoes(componente: Any) -> list[Any]:
    if isinstance(componente, (list, tuple)):
        return [b for c in componente for b in _botoes(c)]
    achados = [componente] if isinstance(getattr(componente, "id", None), dict) and componente.id.get("acao") == "botao" else []
    filhos = getattr(componente, "children", None)
    return achados + (_botoes(filhos) if filhos is not None else [])


@pytest.mark.parametrize(
    ("texto", "tipo", "pede"),
    [
        ("Qual o seu CPF? Informe apenas os números.", "texto", True),
        ("Me envie o RG dele, só os números.", "texto", True),
        ("Qual o número do processo?", "texto", True),
        ("Existe algum processo relacionado ao seu caso?", "sim_nao", False),
        ("Você está em segurança agora?", "texto", False),
    ],
)
def test_reconhece_o_pedido_de_documento(texto: str, tipo: str, pede: bool) -> None:
    fala = maria.FalaDaMaria(texto, tipo, (), "em_andamento", "/atendimentos/respostas", None, None)
    assert maria.pede_documento(fala) is pede


def test_encerrar_no_pedido_de_documento_mostra_o_resumo() -> None:
    fala = maria.FalaDaMaria("Qual o seu CPF? Informe apenas os números.", "texto", (), "em_andamento", "/atendimentos/respostas", None, None)
    estado = {
        "chat": "teste-visor-x",
        "mensagens": [
            {"autor": "assistido", "texto": "estou com medo", "emocao": "medo", "tom": 2, "saida": "medo 2 1"},
            {"autor": "maria", "texto": fala.texto},
        ],
        "fala": fala._asdict(),
        "fim": None,
        "erro": None,
    }
    texto = " ".join(_textos(tom.conversa_com_a_maria(estado)))
    assert "Encerrar o teste aqui" in texto and "A Maria pediu um documento" in texto
    fim = " ".join(_textos(tom.conversa_com_a_maria({**estado, "fim": maria.PAROU_NO_DOCUMENTO})))
    assert "Parou no pedido de documento" in fim and "estou com medo" in fim and "Encerrar o teste aqui" not in fim


def _estado_no_cpf() -> dict[str, Any]:
    fala = maria.FalaDaMaria("Qual o seu CPF? Informe apenas os números.", "texto", (), "em_andamento", "/atendimentos/respostas", None, None)
    return {
        "chat": "teste-visor-x",
        "mensagens": [
            {"autor": "assistido", "texto": "estou com medo", "emocao": "medo", "tom": 2, "saida": "medo 2 1"},
            {"autor": "maria", "texto": "Você já registrou o Boletim de Ocorrência (RO) na delegacia?", "opcoes": ["Sim", "Não"]},
            {"autor": "assistido", "texto": "Sim", "botao": True},
            {"autor": "maria", "texto": fala.texto},
        ],
        "fala": fala._asdict(),
        "fim": None,
        "erro": None,
    }


def _acoes(componente: Any, acao: str) -> list[Any]:
    if isinstance(componente, (list, tuple)):
        return [b for c in componente for b in _acoes(c, acao)]
    achados = [componente] if isinstance(getattr(componente, "id", None), dict) and componente.id.get("acao") == acao else []
    filhos = getattr(componente, "children", None)
    return achados + (_acoes(filhos, acao) if filhos is not None else [])


def test_no_cpf_o_visor_segue_o_fluxo_simulado_ate_o_encaminhamento() -> None:
    estado = _estado_no_cpf()
    assert len(_acoes(tom.conversa_com_a_maria(estado), "simular")) == 1
    estado = tom.comecar_o_simulado(estado)
    with pytest.raises(PreventUpdate):
        tom.comecar_o_simulado(estado)  # só uma vez
    for _ in range(4):  # CPF inventado, Acha a pessoa, Sim (confirma), Acha o órgão
        tela = tom.conversa_com_a_maria(estado)
        botoes = _acoes(tela, "roteiro")
        assert botoes and not _acoes(tela, "enviar"), "na parte simulada não há campo de texto"
        estado = tom.seguir_roteiro(estado, botoes[0].id["v"])
    assert estado["fim"] == "Concluído pela Maria (encaminhamento urgente), na parte simulada"
    texto = " ".join(_textos(tom.conversa_com_a_maria(estado)))
    assert "fala do fluxo, simulada no Visor" in texto and "Verde (simulado)" in texto and "com urgência" in texto
    resumo = dict(tom.resumo_da_conversa(estado["mensagens"]))
    assert resumo["Mensagens"] == "1 escrita e 3 de botão da pessoa, 4 da Maria"
    with pytest.raises(PreventUpdate):
        tom.seguir_roteiro(estado, "0")


def test_no_rg_nao_ha_fluxo_simulado() -> None:
    estado = _estado_no_cpf()
    fala = {**estado["fala"], "texto": "Me envie o RG dele, só os números."}
    tela = tom.conversa_com_a_maria({**estado, "fala": fala})
    assert not _acoes(tela, "simular") and _acoes(tela, "encerrar")


def test_documento_na_conversa_nao_entra_e_explica(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(classificador, "classificar", _classificar)
    estado = tom.avancar(None, "oi, preciso de ajuda", ADMIN)
    depois = tom.avancar(estado, "meu RG é 12.345.678-9", ADMIN)
    assert len(depois["mensagens"]) == 2 and "não se usa documento" in depois["erro"]


def test_a_frase_e_a_de_tom_mais_longe_do_neutro_na_emocao_principal() -> None:
    lidas = [
        {"seq": 1, "emocao": "medo", "tom": 3},
        {"seq": 2, "emocao": "raiva", "tom": 1},
        {"seq": 3, "emocao": "medo", "tom": 1},
        {"seq": 4, "emocao": "medo", "tom": 2},
    ]
    textos = {1: "um", 2: "dois", 3: "três " + "x" * 200, 4: "quatro"}
    r = tom.frase_da_conversa(lidas, textos)
    assert r["emocao_principal"] == "medo" and r["frase"].startswith("três") and len(r["frase"]) == tom.TAMANHO_DA_FRASE
    assert tom.frase_da_conversa([], {}) == {"emocao_principal": None, "frase": None}


def test_a_tabela_por_conversa_mostra_o_emoticon_e_a_frase() -> None:
    resultados = [
        {
            "chat": "c1",
            "fluxo": "",
            "fim": "",
            "mensagens": 2,
            "erro": None,
            "itens": [{"seq": 1, "emocao": "medo", "saida": "medo 2 0"}],
            "emocao_principal": "medo",
            "frase": "estou com medo",
        }
    ]
    texto = " ".join(_textos(tom._tabela_por_conversa(resultados)))
    assert "😨" in texto and "Medo" in texto and "estou com medo" in texto
