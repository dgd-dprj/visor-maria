"""#89: a escuta do relato antes dos dados, simulada no Visor.

Na conversa de teste, a Maria do release pulava do primeiro relato para processo, RO, CPF e a confirmação. Aqui o Visor
ouve mais antes: responde à 1ª mensagem com o acolhimento da emoção e o convite do catálogo revisado (#299), ouve a
resposta, pergunta se há mais alguma coisa e só então manda o relato inteiro, junto, para a Maria do release. Assim a
Maria (e quem recebe o atendimento humano) tem a situação e a gravidade antes de pedir dado.

As falas vêm do catálogo (`conducao.py`, copiado da Maria), menos `TEXTO_MAIS`: esse é texto proposto, sem revisão da
acessibilidade, e a tela marca isso. Risco agora não espera: vai direto para a Maria, com a mensagem do 190 e do 180.
"""

from __future__ import annotations

from typing import Any, NamedTuple

# Do catálogo revisado (maria-langgraph-pp, orquestrador/conducao.py): o convite por emoção e o caminho do medo.
CONVITE: dict[str, str] = {
    "neutra": "O que está acontecendo?",
    "confusao": "O que aconteceu?",
    "raiva": "Me conte o que aconteceu para que eu possa ajudar.",
    "tristeza": "Quer me contar o que aconteceu?",
    "angustia": "Pode me contar o que aconteceu?",
    "culpa": "Pode me contar, com calma, o que aconteceu?",
    "alivio": "Como posso ajudar você agora?",
    "alegria": "O que você gostaria de resolver agora?",
}
MEDO_SEGURANCA = "Se você não puder falar com calma ou com segurança agora, tudo bem: podemos continuar depois. Podemos conversar agora?"
MEDO_CONTINUAR = "Estou aqui para ouvir você e entender melhor a situação. Quer me contar o que aconteceu?"
MEDO_DEPOIS = (
    "Tudo bem. Estarei por aqui quando quiser conversar. Se estiver em perigo agora, ligue 180 em caso de violência doméstica ou 190 para outras emergências."
)
SIM_NAO = ("Sim", "Não")

# Proposto no Visor, sem revisão: uma pergunta só, curta, sem pedir dado.
TEXTO_MAIS = "Tem mais alguma coisa que você queira me contar sobre a situação?"
SO_ISSO = "Não, é só isso"
SELO_DO_CATALOGO = "escuta do relato, catálogo revisado, simulada no Visor"
SELO_PROPOSTO = "texto proposto, sem revisão, simulado no Visor"

TAMANHO_DO_RELATO = 1200
DEPOIS_DO_MEDO = "A pessoa preferiu conversar depois (pergunta de segurança do medo), na escuta simulada"


class Passo(NamedTuple):
    """O que o Visor faz depois de uma resposta na escuta: a fala da Maria (simulada) ou mandar o relato à Maria."""

    relato: dict[str, Any]
    fala: dict[str, Any] | None
    mandar: bool
    fim: str | None = None


def _fala(texto: str, selo: str, opcoes: tuple[str, ...] = ()) -> dict[str, Any]:
    return {"autor": "maria", "texto": texto, "opcoes": list(opcoes), "simulada": True, "selo": selo}


def abrir(primeira: str, grupo: str, risco: bool) -> Passo | None:
    """A 1ª mensagem da pessoa. Risco agora: sem escuta (None), a Maria recebe na hora. Medo: a pergunta de segurança.
    O resto: o convite da emoção (o acolhimento entra antes, pelo `_acolher` da tela)."""
    if risco:
        return None
    relato: dict[str, Any] = {"partes": [primeira]}
    if grupo == "medo":
        return Passo({**relato, "etapa": "seguranca"}, _fala(MEDO_SEGURANCA, SELO_DO_CATALOGO, SIM_NAO), mandar=False)
    return Passo({**relato, "etapa": "relato"}, _fala(CONVITE.get(grupo, CONVITE["neutra"]), SELO_DO_CATALOGO), mandar=False)


def opcoes(relato: dict[str, Any] | None) -> tuple[str, ...]:
    etapa = (relato or {}).get("etapa")
    return SIM_NAO if etapa == "seguranca" else (SO_ISSO,) if etapa == "mais" else ()


def aberta(relato: dict[str, Any] | None) -> bool:
    return bool(relato) and (relato or {}).get("etapa") in ("seguranca", "relato", "mais")


def escrever(relato: dict[str, Any], texto: str, risco: bool) -> Passo:
    """Uma resposta escrita na escuta. Na 1ª depois do convite, a Maria pergunta se há mais; na seguinte (ou com risco agora),
    o relato vai inteiro à Maria do release."""
    partes = [*relato.get("partes", []), texto]
    if risco or relato.get("etapa") == "mais":
        return Passo({**relato, "partes": partes, "etapa": "pronto"}, None, mandar=True)
    # Na pergunta de segurança, escrever em vez de clicar vale como Sim: o que a pessoa escreveu já é relato.
    return Passo({**relato, "partes": partes, "etapa": "mais"}, _fala(TEXTO_MAIS, SELO_PROPOSTO, (SO_ISSO,)), mandar=False)


def escolher(relato: dict[str, Any], indice: int) -> Passo:
    """Um botão da escuta: Sim ou Não da segurança, ou "Não, é só isso"."""
    botoes = opcoes(relato)
    if not 0 <= indice < len(botoes):
        raise ValueError(indice)
    if relato.get("etapa") == "seguranca":
        if botoes[indice] == "Sim":
            return Passo({**relato, "etapa": "relato"}, _fala(MEDO_CONTINUAR, SELO_DO_CATALOGO), mandar=False)
        return Passo({**relato, "etapa": "depois"}, _fala(MEDO_DEPOIS, SELO_DO_CATALOGO), mandar=False, fim=DEPOIS_DO_MEDO)
    return Passo({**relato, "etapa": "pronto"}, None, mandar=True)


def completo(relato: dict[str, Any]) -> str:
    """O relato que vai à Maria: as mensagens da pessoa, na ordem, juntas."""
    return " ".join(str(p).strip() for p in relato.get("partes", []) if str(p).strip())[:TAMANHO_DO_RELATO]


def textos_do_catalogo() -> tuple[str, ...]:
    """Os textos copiados da Maria (o teste confere que ainda existem lá)."""
    return (*CONVITE.values(), MEDO_SEGURANCA, MEDO_CONTINUAR, MEDO_DEPOIS)
