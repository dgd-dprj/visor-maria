"""#89: o acolhimento pelo sentimento, com as frases do catálogo revisado (#299)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from painel.dados import classificador, conducao
from painel.pages import analise_do_tom as tom

MARIA = Path(__file__).resolve().parents[2] / "maria-langgraph-pp" / "src" / "maria" / "orquestrador" / "conducao.py"


def test_rodizio_dentro_da_emocao() -> None:
    primeira = conducao.escolher("medo", 2, False)
    assert primeira.frase is not None and primeira.frase.id == "ac-med-2" and primeira.risco is None
    ultimas = conducao.guardar(None, primeira)
    segunda = conducao.escolher("medo", 2, False, ultimas)
    assert segunda.frase is not None and segunda.frase.id == "ac-med-3"
    terceira = conducao.escolher("medo", 2, False, conducao.guardar(ultimas, segunda))
    assert terceira.frase is not None and terceira.frase.id == "ac-med-2"


def test_humor_1_com_emocao_leve_vira_angustia_e_risco_traz_o_190() -> None:
    escolhido = conducao.escolher("alegria", 1, True)
    assert escolhido.grupo == "angustia" and escolhido.risco == conducao.RISCO
    assert conducao.escolher("neutra", 3, False).frase is None
    assert conducao.escolher("violencia", 3, False).grupo == "neutra"


@pytest.mark.skipif(not MARIA.exists(), reason="o código da Maria não está ao lado")
def test_as_frases_sao_as_do_codigo_da_maria() -> None:
    codigo = MARIA.read_text(encoding="utf-8")
    for frases in conducao.ACOLHIMENTO.values():
        for frase in frases:
            assert f'"{frase.id}", "{frase.texto}"' in codigo or (frase.id in codigo and frase.texto in codigo), frase
    assert conducao.RISCO.texto in codigo
    assert "ac-med-1" not in str(conducao.ACOLHIMENTO), "o sigilo (D3) fica fora até a Defensoria confirmar"


def _classificar(itens: list[tuple[int, str]]) -> list[classificador.Leitura]:
    return [classificador.Leitura(s, "medo", None, "medo 2 1", 900, 224, 3, False, 2, True) for s, _ in itens]


def _textos(componente: Any) -> list[str]:
    if isinstance(componente, str):
        return [componente]
    if isinstance(componente, (list, tuple)):
        return [t for c in componente for t in _textos(c)]
    filhos = getattr(componente, "children", None)
    return _textos(filhos) if filhos is not None else []


def test_cada_resposta_escrita_ganha_o_acolhimento_da_emocao(monkeypatch: pytest.MonkeyPatch) -> None:
    from painel.componentes.administracao import QuemVe

    admin = QuemVe(True, "admin@exemplo.org", ("Admin",))
    monkeypatch.setattr(classificador, "classificar", _classificar)
    estado = tom.avancar(None, "ele me ameaçou e estou com medo", admin)
    primeira = estado["mensagens"][-1]["acolhimento"]
    assert primeira["id"] == "ac-med-2" and primeira["risco"] == conducao.RISCO.texto
    estado = tom.avancar(estado, "Sim", admin)  # botão: sem classificador, sem acolhimento
    assert "acolhimento" not in estado["mensagens"][-1]
    estado = tom.avancar(estado, "ainda estou com muito medo", admin)
    assert estado["mensagens"][-1]["acolhimento"]["id"] == "ac-med-3"
    texto = " ".join(_textos(tom.conversa_com_a_maria(estado)))
    assert "A Defensoria está aqui para ajudar você." in texto and "ligue 190 agora" in texto
    assert "catálogo revisado, simulado no Visor" in texto


def test_na_parte_simulada_a_resposta_escrita_traz_o_acolhimento(monkeypatch: pytest.MonkeyPatch) -> None:
    from painel.dados import roteiro_da_maria as r

    monkeypatch.setattr(classificador, "classificar", _classificar)
    estado: dict[str, Any] = {"chat": "teste-visor-x", "mensagens": [], "fim": None, "erro": None, "roteiro": {"passo": "ro", "tentativas": 0, "ro": False}}
    estado = tom.seguir_roteiro(estado, "0", "sim, registrei mas tenho medo dele")
    pessoa, maria_ = estado["mensagens"][-2:]
    assert pessoa["texto"] == "sim, registrei mas tenho medo dele" and pessoa["emocao"] == "medo" and not pessoa.get("botao")
    assert maria_["texto"] == r.TEXTO_CPF and maria_["acolhimento"]["id"] == "ac-med-2"
    assert estado["roteiro"]["ro"] is True
    # O CPF leva a uma escolha do Verde, sem fala da Maria: sem escrita, sem acolhimento.
    estado = tom.seguir_roteiro(estado, "0", "texto ignorado aqui")
    assert estado["mensagens"][-1]["texto"] == "CPF inventado (não sai do Visor)"
    texto = " ".join(_textos(tom.conversa_com_a_maria(estado)))
    assert "A Defensoria está aqui para ajudar você." in texto


@pytest.mark.skipif(not MARIA.exists(), reason="o código da Maria não está ao lado")
def test_a_nota_e_a_da_tabela_revisada() -> None:
    from painel.dados import feedback_do_atendimento as f

    assert f.TEXTO_NOTA in MARIA.read_text(encoding="utf-8")


def test_risco_vem_num_balao_proprio_e_o_acolhimento_na_mesma_fala_da_pergunta() -> None:
    m = {
        "autor": "maria",
        "texto": "Você é a vítima de violência doméstica?",
        "acolhimento": {"grupo": "medo", "risco": conducao.RISCO.texto, "frase": "Você fez bem em procurar ajuda.", "ja_acolheu": False},
    }
    baloes = tom._baloes([m])
    assert len(baloes) == 2
    assert conducao.RISCO.texto in " ".join(_textos(baloes[0]))
    fala = " ".join(_textos(baloes[1]))
    assert fala.index("Você fez bem em procurar ajuda.") < fala.index("Você é a vítima")
