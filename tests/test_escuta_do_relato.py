"""#89: a escuta do relato antes dos dados, na conversa de teste com a Maria (simulada no Visor)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from painel.componentes.administracao import QuemVe
from painel.dados import classificador
from painel.dados import conversa_com_a_maria as maria
from painel.dados import relato as escuta
from painel.pages import analise_do_tom as tom

ADMIN = QuemVe(True, "admin@exemplo.org", ("Admin",))
MARIA = Path(__file__).resolve().parents[2] / "maria-langgraph-pp" / "src" / "maria" / "orquestrador" / "conducao.py"


def _leitor(emocao: str, tom_: int = 2, risco: bool = False) -> Any:
    def classificar(itens: list[tuple[int, str]]) -> list[classificador.Leitura]:
        return [classificador.Leitura(s, emocao, None, f"{emocao} {tom_} {int(risco)}", 900, 600, 8, False, tom_, risco) for s, _ in itens]

    return classificar


@pytest.fixture
def mandados(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """O que foi à Maria do release (a fala dela é sempre a mesma pergunta)."""
    enviados: list[str] = []

    def falar(_chat: str, texto: str, _anterior: Any, postar: Any = None, rodada: int = 0) -> maria.FalaDaMaria:
        enviados.append(texto)
        return maria.fala_de(
            {
                "resposta": "Você é a vítima dessa violência?",
                "tipoResposta": "sim_nao",
                "opcoes": ["Sim", "Não"],
                "status": "em_andamento",
                "_links": {"responder": {"href": "/atendimentos/respostas"}},
            }
        )

    monkeypatch.setattr(maria, "falar", falar)
    return enviados


def _textos(componente: Any) -> list[str]:
    if isinstance(componente, str):
        return [componente]
    if isinstance(componente, (list, tuple)):
        return [t for c in componente for t in _textos(c)]
    filhos = getattr(componente, "children", None)
    return _textos(filhos) if filhos is not None else []


def test_os_textos_do_catalogo_sao_os_do_codigo_da_maria() -> None:
    if not MARIA.exists():
        pytest.skip("sem o repositório da Maria ao lado")
    # Junta as strings que o código da Maria quebra em duas linhas ("..." "...").
    codigo = re.sub(r'"\s*\n\s*"', "", MARIA.read_text(encoding="utf-8"))
    for texto in escuta.textos_do_catalogo():
        assert texto in codigo, texto
    assert escuta.TEXTO_MAIS not in codigo, "texto proposto: a tela marca como sem revisão"


def test_angustia_acolhe_convida_e_so_manda_a_maria_depois_de_ouvir(monkeypatch: pytest.MonkeyPatch, mandados: list[str]) -> None:
    monkeypatch.setattr(classificador, "classificar", _leitor("angustia"))
    estado = tom.avancar(None, "levaram meu filho preso e eu não sei o que fazer", ADMIN)
    assert not mandados, "a 1ª mensagem não vai direto à Maria"
    fala = estado["mensagens"][-1]
    assert fala["texto"] == "Pode me contar o que aconteceu?" and fala["acolhimento"]["frase"]
    estado = tom.avancar(estado, "foi ontem à noite, a polícia entrou em casa e levou ele sem explicar nada", ADMIN)
    assert not mandados
    assert estado["mensagens"][-1]["texto"] == escuta.TEXTO_MAIS and estado["mensagens"][-1]["selo"] == escuta.SELO_PROPOSTO
    assert estado["mensagens"][-1]["acolhimento"]["frase"] != fala["acolhimento"]["frase"], "o rodízio troca a frase"
    estado = tom.avancar(estado, "ele tem 19 anos e nunca teve problema com a justiça", ADMIN)
    assert mandados == [
        "levaram meu filho preso e eu não sei o que fazer foi ontem à noite, a polícia entrou em casa e levou ele sem explicar "
        "nada ele tem 19 anos e nunca teve problema com a justiça"
    ]
    assert not escuta.aberta(estado["relato"]) and estado["fala"]["texto"] == "Você é a vítima dessa violência?"
    assert [m["autor"] for m in estado["mensagens"]] == ["assistido", "maria"] * 2 + ["assistido", "envio", "maria"]
    resumo = dict(tom.resumo_da_conversa(estado["mensagens"]))
    assert resumo["Relato antes dos dados"].startswith("3 mensagens")


def test_so_isso_manda_o_que_ja_foi_contado(monkeypatch: pytest.MonkeyPatch, mandados: list[str]) -> None:
    monkeypatch.setattr(classificador, "classificar", _leitor("tristeza"))
    estado = tom.avancar(None, "o plano de saúde negou a cirurgia da minha mãe", ADMIN)
    estado = tom.avancar(estado, "ela tem 70 anos e o médico disse que é urgente", ADMIN)
    texto = " ".join(_textos(tom.conversa_com_a_maria(estado)))
    assert escuta.SO_ISSO in texto and "Escuta do relato" in texto and "texto proposto, sem revisão" in texto
    estado = tom.escolher_na_escuta(estado, "0")
    assert mandados == ["o plano de saúde negou a cirurgia da minha mãe ela tem 70 anos e o médico disse que é urgente"]
    assert estado["mensagens"][-3]["botao"] and "acolhimento" not in estado["mensagens"][-1]


def test_medo_pergunta_a_seguranca_antes_e_nao_vai_para_o_atendimento_sem_querer(monkeypatch: pytest.MonkeyPatch, mandados: list[str]) -> None:
    monkeypatch.setattr(classificador, "classificar", _leitor("medo"))
    estado = tom.avancar(None, "meu ex fica rondando a minha casa", ADMIN)
    fala = estado["mensagens"][-1]
    assert fala["texto"] == escuta.MEDO_SEGURANCA and fala["opcoes"] == ["Sim", "Não"] and "acolhimento" not in fala
    sim = tom.escolher_na_escuta(estado, "0")
    assert sim["mensagens"][-1]["texto"] == escuta.MEDO_CONTINUAR and not sim.get("fim")
    nao = tom.escolher_na_escuta(estado, "1")
    assert nao["mensagens"][-1]["texto"] == escuta.MEDO_DEPOIS and nao["fim"] == escuta.DEPOIS_DO_MEDO
    assert not mandados


def test_risco_agora_nao_espera_a_escuta(monkeypatch: pytest.MonkeyPatch, mandados: list[str]) -> None:
    chamadas: list[int] = []
    leitor = _leitor("medo", 1, risco=True)

    def classificar(itens: list[tuple[int, str]]) -> list[classificador.Leitura]:
        chamadas.append(len(itens))
        return leitor(itens)

    monkeypatch.setattr(classificador, "classificar", classificar)
    estado = tom.avancar(None, "ele está aqui na porta gritando", ADMIN)
    assert mandados == ["ele está aqui na porta gritando"] and not estado.get("relato")
    assert estado["mensagens"][-1]["acolhimento"]["risco"], "a mensagem do 190 e do 180 vem antes"
    assert chamadas == [1], "a leitura da abertura não se repete"
    assert dict(tom.resumo_da_conversa(estado["mensagens"]))["Relato antes dos dados"].startswith("sem escuta")


def test_risco_no_meio_da_escuta_manda_na_hora(monkeypatch: pytest.MonkeyPatch, mandados: list[str]) -> None:
    monkeypatch.setattr(classificador, "classificar", _leitor("angustia"))
    estado = tom.avancar(None, "estou passando por uma situação difícil em casa", ADMIN)
    monkeypatch.setattr(classificador, "classificar", _leitor("medo", 1, risco=True))
    estado = tom.avancar(estado, "ele voltou e está batendo na porta agora", ADMIN)
    assert len(mandados) == 1 and estado["mensagens"][-1]["acolhimento"]["risco"]


def test_documento_na_escuta_nao_entra(monkeypatch: pytest.MonkeyPatch, mandados: list[str]) -> None:
    monkeypatch.setattr(classificador, "classificar", _leitor("angustia"))
    estado = tom.avancar(None, "preciso de ajuda com meu filho", ADMIN)
    antes = len(estado["mensagens"])
    estado = tom.avancar(estado, "o processo é 12345678", ADMIN)
    assert estado["erro"] == maria.SEM_DOCUMENTO and len(estado["mensagens"]) == antes and not mandados
