"""O texto de uma novidade nas duas formas (issue #118): o JSON do esquema (o que o modelo devolve e a pessoa edita) e o corpo gravado."""

from __future__ import annotations

from typing import Any

CAMPOS_DE_TEXTO = ("selo", "titulo", "titulo_chamativo", "subtitulo", "resumo", "onde_fica", "rotulo_do_botao", "legenda_antes_depois")


def fazer_corpo(c: dict[str, Any], com_antes: bool) -> dict[str, Any]:
    """O `corpo` que a página da novidade lê, a partir do texto."""
    return {
        "versao_esquema": 1,
        "onde_fica": c["onde_fica"],
        "passos": c["passos"],
        "tela": c["tela"],
        "capa": {
            "selo": c["selo"],
            "titulo_chamativo": c["titulo_chamativo"],
            "subtitulo": c["subtitulo"],
            "cta": {"rotulo": c["rotulo_do_botao"], "destino": c["tela"]},
        },
        "antes_depois": {"legenda": c.get("legenda_antes_depois", "")} if com_antes else None,
    }


def passos_em_texto(passos: list[dict[str, str]]) -> str:
    """Um passo por linha: `Título | descrição` (é o que a pessoa edita)."""
    return "\n".join(f"{p['titulo']} | {p['descricao']}" for p in passos)


def passos_do_texto(texto: str) -> list[dict[str, str]]:
    achados = []
    for linha in texto.splitlines():
        if not linha.strip():
            continue
        titulo, _, descricao = linha.partition("|")
        achados.append({"titulo": titulo.strip(), "descricao": descricao.strip()})
    return achados
