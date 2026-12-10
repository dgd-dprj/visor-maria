"""#89: o acolhimento pelo sentimento, na conversa de teste com a Maria.

As frases são as do catálogo revisado da condução do relato vago (#299): escritas pela equipe, revisadas pela acessibilidade
(Débora, 16/11/2026), com as decisões D1 a D9 da Nicole (08/12/2026). Elas estão copiadas de
`maria-langgraph-pp/src/maria/orquestrador/conducao.py` (develop de 2026-12-10), com o mesmo id, a mesma escolha e o mesmo
rodízio; o teste `test_conducao` confere que cada texto ainda existe lá.

Na Maria, essas frases só entram na abertura de um relato vago. Aqui o Visor mostra como ficaria cada resposta da Maria com
o acolhimento da emoção lida na mensagem da pessoa: a IA só rotula, e o código escolhe a frase (regra 1 do catálogo).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import NamedTuple


class Frase(NamedTuple):
    id: str
    texto: str


def _f(id_: str, texto: str) -> Frase:
    return Frase(id_, texto)


ACOLHIMENTO: Mapping[str, tuple[Frase, ...]] = {
    "neutra": (),
    "confusao": (
        _f("ac-conf-1", "Não se preocupe! Vou ajudar você a entender."),
        _f("ac-conf-2", "Entendo que pode parecer confuso. Vamos organizar juntos, passo a passo."),
        _f("ac-conf-3", "Entendo que pode parecer confuso. Vamos esclarecer juntos, aos poucos."),
    ),
    "raiva": (
        _f("ac-rai-1", "Vamos encontrar uma solução juntos!"),
        _f("ac-rai-2", "Entendo a sua frustração."),
        _f("ac-rai-3", "Entendo o quanto essa situação é incômoda."),
    ),
    "tristeza": (
        _f("ac-tri-1", "Lamento que esteja passando por isso."),
        _f("ac-tri-2", "Lamento que esteja passando por essa situação. Estou aqui para ajudar você."),
    ),
    "angustia": (
        _f("ac-ang-1", "Lamento que você esteja passando por essa situação. Estou aqui para ajudar."),
        _f("ac-ang-2", "Sei que esse momento pesa muito, mas você deu um passo importante ao buscar ajuda. Vamos resolver isso juntos."),
        _f("ac-ang-3", "Estou aqui para ajudar você a encontrar uma saída."),
    ),
    "culpa": (
        _f("ac-cul-1", "Você não precisa se culpar pelo que aconteceu. Estou aqui para ouvir você."),
        _f("ac-cul-2", "Pedir ajuda é um passo importante. Você não precisa passar por isso sem apoio."),
    ),
    # D3: a frase do sigilo fica fora até a Defensoria confirmar.
    "medo": (
        _f("ac-med-2", "A Defensoria está aqui para ajudar você. Vamos entender sua situação e orientar sobre os próximos passos."),
        _f("ac-med-3", "Você fez bem em procurar ajuda. A Defensoria está aqui para ajudar você!"),
    ),
    "alivio": (
        _f("ac-ali-1", "Que bom que você está melhor!"),
        _f("ac-ali-2", "Pode contar comigo sempre que precisar."),
    ),
    "alegria": (_f("ac-ale-1", "Que bom saber disso!"),),
}

# D6: sem "vou te passar com prioridade".
RISCO = _f("risco-1", "Você está em um lugar seguro? Se estiver em risco, ligue 190 agora. Em caso de violência doméstica, ligue 180.")

# Humor 1 com emoção leve: o acolhimento vem obrigatório e é o da angústia.
_LEVES = frozenset({"neutra", "confusao", "alivio", "alegria"})


def grupo_da_emocao(emocao: str | None, humor: int | None) -> str:
    """A família de frases: emoção fora das nove conta como neutra; humor 1 com emoção leve vira angústia."""
    grupo = emocao if emocao is not None and emocao in ACOLHIMENTO else "neutra"
    return "angustia" if humor == 1 and grupo in _LEVES else grupo


def proxima(frases: tuple[Frase, ...], ultima: str | None) -> Frase | None:
    """O rodízio: a frase seguinte à última usada do mesmo grupo; a 1ª quando não há última."""
    if not frases:
        return None
    ids = [f.id for f in frases]
    if ultima not in ids:
        return frases[0]
    return frases[(ids.index(ultima) + 1) % len(frases)]


class Acolhimento(NamedTuple):
    """O que o Visor põe antes da fala da Maria: a frase de risco (se houver) e a de acolhimento da emoção."""

    risco: Frase | None
    frase: Frase | None
    grupo: str


def escolher(emocao: str | None, humor: int | None, risco: bool | None, ultimas: Mapping[str, str] | None = None) -> Acolhimento:
    grupo = grupo_da_emocao(emocao, humor)
    frase = proxima(ACOLHIMENTO[grupo], (ultimas or {}).get(grupo))
    return Acolhimento(RISCO if risco else None, frase, grupo)


def guardar(ultimas: Mapping[str, str] | None, escolhido: Acolhimento) -> dict[str, str]:
    novas = dict(ultimas or {})
    if escolhido.frase is not None:
        novas[escolhido.grupo] = escolhido.frase.id
    return novas
