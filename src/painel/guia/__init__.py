"""O guia do Visor: como usar cada tela, para a IA ensinar quem pergunta (pedido de 04/12).

A ferramenta `guia_do_visor` do conector de IA (ferramentas_ia.py) lê daqui. Sem tela, devolve o
mapa do Visor (onde fica cada tela e para que serve) e como navegar; com uma tela, a explicação dela
até o nível pedido (modelo.NIVEIS); com um termo, o glossário. O conteúdo de cada tela fica num
módulo por parte do menu (telas_*.py), no formato de modelo.py, e um teste confere que toda tela
do menu tem o seu guia.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from painel.guia import telas_entrada, telas_gestao_a, telas_gestao_b, telas_tecnica_a, telas_tecnica_b, telas_tecnica_c
from painel.guia.modelo import NIVEIS, Pergunta, Quadro, Tarefa, Tela, Termo

__all__ = [
    "COMO_EXPLICAR",
    "COMO_NAVEGAR",
    "GERAL",
    "NIVEIS",
    "O_QUE_E_CADA_NIVEL",
    "TELAS",
    "TERMOS",
    "achar_tela",
    "achar_termos",
    "mapa",
    "nomes_das_telas",
    "normal",
    "tela_no_nivel",
    "termo_no_nivel",
]

MODULOS = (telas_entrada, telas_gestao_a, telas_gestao_b, telas_tecnica_a, telas_tecnica_b, telas_tecnica_c)
TELAS: tuple[Tela, ...] = tuple(t for m in MODULOS for t in m.TELAS)
COMO_NAVEGAR: tuple[Tarefa, ...] = telas_entrada.COMO_NAVEGAR
GERAL: tuple[Pergunta, ...] = telas_entrada.GERAL


def _juntar_termos() -> dict[str, Termo]:
    """Os termos de todas as partes; a mesma chave em duas partes fica com a primeira (a ordem do menu)."""
    termos: dict[str, Termo] = {}
    for m in MODULOS:
        for chave, termo in m.TERMOS.items():
            termos.setdefault(chave, termo)
    return termos


TERMOS = _juntar_termos()

# Como a IA deve montar a explicação; vai em toda resposta do guia, além das instruções do servidor.
COMO_EXPLICAR = (
    "Explique para aprender, sem cansar: comece pela resposta em uma frase; depois, partes curtas com título "
    "(o que é, como ler, passo a passo, cuidados); passos numerados; parágrafos de até três linhas; cada termo técnico "
    "explicado na primeira vez que aparece. No nível simples, nada de sigla nem nome de código. Se ajudar, chame a "
    "ferramenta de dados da tela para dar um exemplo com o número de agora. No fim, ofereça aprofundar, mudar o nível "
    "ou seguir para a próxima tela."
)
O_QUE_E_CADA_NIVEL = {
    "simples": "para quem não é da área técnica: o que é, como ler, passo a passo",
    "estagiario": "o simples, mais de onde vem cada número e os termos técnicos explicados",
    "senior": "tudo, mais como cada conta é feita, em que código e com que limite",
}


def normal(texto: str) -> str:
    """Para comparar nomes: sem acento, minúsculo, só letras e números separados por um espaço."""
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", sem_acento.lower()).strip()


def achar_tela(pedida: str) -> Tela | None:
    """A tela pelo endereço, pelo nome ou por um apelido; sem acento e sem diferença de maiúscula. Um pedaço do
    nome também vale, quando só uma tela tem esse pedaço."""
    endereco = pedida.strip().split("?")[0].rstrip("/") or "/"
    if endereco.startswith("/gestao/"):
        endereco = "/gestao"  # /gestao/maria, /gestao/coilab: a mesma tela, uma por aplicação
    for t in TELAS:
        if endereco == t.chave:
            return t
    alvo = normal(pedida)
    if not alvo:
        return None
    nomes = {t.chave: [normal(t.chave), normal(t.nome), *(normal(a) for a in t.apelidos)] for t in TELAS}
    for t in TELAS:
        if alvo in nomes[t.chave]:
            return t
    # Por palavras inteiras: "ia" não acha "dia", e "relatorio do dia" não acha o Observatório da IA.
    palavras = set(alvo.split())

    def parece(n: str) -> bool:
        de_n = set(n.split())
        return bool(de_n) and (de_n <= palavras or palavras <= de_n)

    parecidas = [t for t in TELAS if any(parece(n) for n in nomes[t.chave])]
    return parecidas[0] if len(parecidas) == 1 else None


def achar_termos(pedido: str) -> list[tuple[str, Termo]]:
    alvo = normal(pedido)
    if not alvo:
        return []
    exatos = [(k, t) for k, t in TERMOS.items() if alvo in (normal(k), normal(t.nome))]
    return exatos or [(k, t) for k, t in TERMOS.items() if alvo in normal(k) or alvo in normal(t.nome)]


def _ate(nivel: str, minimo: str) -> bool:
    return NIVEIS.index(nivel) >= NIVEIS.index(minimo)


def termo_no_nivel(chave: str, t: Termo, nivel: str) -> dict[str, Any]:
    saida = {"termo": t.nome, "o_que_e": t.simples}
    if _ate(nivel, "estagiario") and t.tecnico:
        saida["por_dentro"] = t.tecnico
    return saida


def _quadro(q: Quadro, nivel: str) -> dict[str, Any]:
    saida = {"nome": q.nome, "mostra": q.mostra, "como_ler": q.como_ler}
    if _ate(nivel, "estagiario") and q.de_onde:
        saida["de_onde_vem"] = q.de_onde
    if _ate(nivel, "senior") and q.por_dentro:
        saida["por_dentro"] = q.por_dentro
    return saida


def tela_no_nivel(t: Tela, nivel: str) -> dict[str, Any]:
    saida: dict[str, Any] = {
        "tela": t.nome,
        "endereco": t.chave,
        "onde_fica": t.onde_fica,
        "em_uma_frase": t.em_uma_frase,
        "para_quem": t.para_quem,
        "quando_usar": t.quando_usar,
        "quadros": [_quadro(q, nivel) for q in t.quadros],
        "passo_a_passo": [{"para": tarefa.titulo, "passos": list(tarefa.passos)} for tarefa in t.tarefas],
        "perguntas_comuns": [{"pergunta": p.pergunta, "resposta": p.resposta} for p in t.perguntas],
        "cuidados": list(t.cuidados),
        "termos": [termo_no_nivel(k, TERMOS[k], nivel) for k in t.termos if k in TERMOS],
    }
    if _ate(nivel, "senior") and t.codigo:
        saida["codigo"] = t.codigo
    return saida


def mapa() -> dict[str, Any]:
    """Todas as telas, na ordem do menu, com onde fica e para que serve, e o uso comum a todas."""
    return {
        "telas": [{"tela": t.nome, "endereco": t.chave, "onde_fica": t.onde_fica, "para_que_serve": t.em_uma_frase} for t in TELAS],
        "como_navegar": [{"para": tarefa.titulo, "passos": list(tarefa.passos)} for tarefa in COMO_NAVEGAR],
        "perguntas_gerais": [{"pergunta": p.pergunta, "resposta": p.resposta} for p in GERAL],
    }


def nomes_das_telas() -> list[str]:
    return [t.nome for t in TELAS]
