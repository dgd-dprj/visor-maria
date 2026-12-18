"""A ajuda desta tela: o botão "?" da barra do topo faz um tour guiado pela tela aberta (15/12, pedido da Nicole).

Até 15/12 o "?" abria um quadro com a ficha inteira do guia, em texto corrido: muito para ler de uma vez. Agora a tela
escurece e cada quadro fica em destaque, um por vez, com um balão curto ao lado (o que o quadro mostra e como ler),
Voltar, Próximo e Sair. O navegador acha o quadro pelo título que aparece na tela (navegador.TOUR).

O texto é o do Guia do Visor (painel/guia), achado pelo endereço da tela (`achar_tela`). Nada de IA nem de dado.
"""

from __future__ import annotations

import re
from typing import Any

from painel.guia import achar_tela
from painel.guia.modelo import Tela

QUANTAS_TAREFAS = 3  # as primeiras no último passo; o resto fica no Guia do Visor
SEM_FICHA = "Esta tela ainda não tem ficha no guia."


def _tela(caminho: str | None) -> Tela | None:
    endereco = (caminho or "/").split("?")[0]
    tela = achar_tela(endereco)
    if tela is None and endereco.strip("/").count("/") >= 1:
        # Uma página de dentro sem ficha própria (uma página de dentro) usa a ficha da tela de cima.
        tela = achar_tela("/" + endereco.strip("/").rsplit("/", 1)[0])
    return tela


def _primeira_frase(texto: str) -> str:
    """Só a primeira frase: o balão é curto, e o resto fica no guia."""
    partes = re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ])", texto.strip(), maxsplit=1)
    return partes[0] if partes else ""


def passos_do_tour(caminho: str | None, guia_completo: str) -> list[dict[str, Any]]:
    """Os passos do tour da tela no endereço `caminho`.

    Cada passo: `titulo`, `texto` e, quando há, `alvo` (o nome do quadro, para o navegador achar na tela), `detalhe`
    (como ler), `itens` (as tarefas do último passo) e `link` (o Guia do Visor)."""
    tela = _tela(caminho)
    if tela is None:
        return [{"titulo": "Ajuda", "texto": SEM_FICHA, "link": guia_completo}]
    passos: list[dict[str, Any]] = [{"titulo": tela.nome, "texto": tela.em_uma_frase, "detalhe": _primeira_frase(tela.quando_usar)}]
    passos += [{"titulo": q.nome, "texto": q.mostra, "detalhe": _primeira_frase(q.como_ler), "alvo": q.nome} for q in tela.quadros]
    passos.append(
        {
            "titulo": "Para fazer",
            "texto": "O passo a passo de cada uma está no Guia do Visor.",
            "itens": [t.titulo for t in tela.tarefas[:QUANTAS_TAREFAS]],
            "link": guia_completo,
        }
    )
    return passos
