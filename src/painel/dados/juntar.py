"""Junta o resultado de uma consulta do Logs Insights feita em mais de uma região.

A produção da Maria grava os logs em duas regiões desde 26/11 (Virgínia e São Paulo,
#509 da Maria), e o Logs Insights não junta grupos de regiões diferentes numa consulta.
O leitor roda a mesma consulta em cada região, e aqui as linhas viram uma só resposta,
como se a consulta tivesse rodado nos dois grupos juntos.

Como juntar depende do último `stats` da consulta:

- as linhas com a mesma chave (o `by`) viram uma;
- `count`, `sum` e `count_distinct` somam (as conversas de uma região não estão na outra);
- `min` e `earliest` ficam com o menor; `max` e `latest`, com o maior;
- `avg`, `pct` e os outros não somam: fica a média ponderada pelo primeiro `count` da
  mesma linha, ou o maior valor quando não há contagem. É aproximado só nas chaves que
  aparecem nas duas regiões (26 e 27/11).

Sem `stats`, as linhas das duas regiões vão juntas. O `sort` e o `limit` que vêm depois
do último `stats` são refeitos sobre o resultado junto.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

Linha = dict[str, str]

_COMANDO = re.compile(r"\|\s*(?=(?:stats|sort|limit|filter|fields|display|dedup|parse|unmask)\b)")
_FUNCAO = re.compile(r"^\s*([a-z_]+)\s*\(", re.IGNORECASE)
_COMO = re.compile(r"\s+as\s+(\w+)\s*$", re.IGNORECASE)
_SOMA = {"count", "sum", "count_distinct"}
_MENOR = {"min", "earliest"}
_MAIOR = {"max", "latest"}


def _no_topo(texto: str, separador: str) -> list[str]:
    """Divide pelo separador fora de parênteses e de aspas."""
    partes: list[str] = []
    atual: list[str] = []
    nivel, aspas = 0, ""
    i = 0
    while i < len(texto):
        c = texto[i]
        if aspas:
            if c == aspas:
                aspas = ""
        elif c in "\"'":
            aspas = c
        elif c == "(":
            nivel += 1
        elif c == ")":
            nivel -= 1
        elif nivel == 0 and texto.startswith(separador, i):
            partes.append("".join(atual))
            atual = []
            i += len(separador)
            continue
        atual.append(c)
        i += 1
    partes.append("".join(atual))
    return partes


def _nome(expressao: str) -> str:
    """O nome da coluna: o `as` da expressão, ou ela mesma."""
    achado = _COMO.search(expressao)
    return achado.group(1) if achado else expressao.strip()


def _comandos(consulta: str) -> list[str]:
    return [parte.strip() for parte in _COMANDO.split(consulta) if parte.strip()]


def _ultimo_stats(comandos: list[str]) -> tuple[dict[str, str], list[str]] | None:
    """As colunas do último `stats`, com a função de cada uma, e as chaves do `by`."""
    for comando in reversed(comandos):
        if not comando.lower().startswith("stats "):
            continue
        corpo = comando[len("stats ") :]
        partes = re.split(r"\s+by\s+", corpo, maxsplit=1, flags=re.IGNORECASE)
        # o "by" que conta é o que fica fora de parênteses
        if len(partes) == 2 and partes[0].count("(") != partes[0].count(")"):
            partes = [corpo]
        colunas: dict[str, str] = {}
        for expressao in _no_topo(partes[0], ","):
            funcao = _FUNCAO.match(expressao)
            colunas[_nome(expressao)] = funcao.group(1).lower() if funcao else ""
        chaves = [_nome(e) for e in _no_topo(partes[1], ",")] if len(partes) == 2 else []
        return colunas, chaves
    return None


def _numero(texto: str | None) -> float | None:
    try:
        return float(texto) if texto not in (None, "") else None
    except ValueError:
        return None


def _texto(valor: float) -> str:
    return str(int(valor)) if valor == int(valor) else repr(valor)


def _juntar_coluna(funcao: str, valores: list[str], pesos: list[float]) -> str:
    numeros = [_numero(v) for v in valores]
    if any(n is None for n in numeros):
        # Texto (o earliest de um campo de texto, uma data): fica o menor ou o maior.
        presentes = [v for v in valores if v not in (None, "")]
        if not presentes:
            return ""
        return max(presentes) if funcao in _MAIOR else min(presentes)
    certos = [n for n in numeros if n is not None]
    if funcao in _SOMA:
        return _texto(sum(certos))
    if funcao in _MENOR:
        return _texto(min(certos))
    if funcao in _MAIOR:
        return _texto(max(certos))
    if pesos and sum(pesos) > 0 and len(pesos) == len(certos):
        return _texto(sum(n * p for n, p in zip(certos, pesos, strict=True)) / sum(pesos))
    return _texto(max(certos))


def _ordenar(linhas: list[Linha], comandos: list[str]) -> list[Linha]:
    """Refaz o `sort` e o `limit` que vêm depois do último `stats`."""
    depois: list[str] = []
    for comando in reversed(comandos):
        if comando.lower().startswith("stats "):
            break
        depois.insert(0, comando)
    for comando in depois:
        palavras = comando.split()
        if palavras[0].lower() == "sort" and len(palavras) >= 2:
            campo = palavras[1].rstrip(",")
            decrescente = len(palavras) >= 3 and palavras[2].lower() == "desc"

            def chave(linha: Linha, campo: str = campo) -> tuple[int, float, str]:
                n = _numero(linha.get(campo))
                return (0, n, "") if n is not None else (1, 0.0, linha.get(campo, ""))

            linhas = sorted(linhas, key=chave, reverse=decrescente)
        elif palavras[0].lower() == "limit" and len(palavras) >= 2 and palavras[1].isdigit():
            linhas = linhas[: int(palavras[1])]
    return linhas


def juntar_regioes(consulta: str, partes: Iterable[list[Linha]], limite: int) -> list[Linha]:
    """As linhas de cada região, juntas como se fosse uma consulta só."""
    partes = list(partes)
    comandos = _comandos(consulta)
    stats = _ultimo_stats(comandos)
    if stats is None:
        todas = [linha for parte in partes for linha in parte]
        return _ordenar(todas, comandos)[:limite]
    colunas, chaves = stats
    contagem = next((nome for nome, funcao in colunas.items() if funcao == "count"), None)
    grupos: dict[tuple[str, ...], list[Linha]] = {}
    for parte in partes:
        for linha in parte:
            grupos.setdefault(tuple(linha.get(c, "") for c in chaves), []).append(linha)
    juntas: list[Linha] = []
    for mesmas in grupos.values():
        if len(mesmas) == 1:
            juntas.append(dict(mesmas[0]))
            continue
        nova: Linha = {c: mesmas[0].get(c, "") for c in chaves}
        pesos = [_numero(m.get(contagem)) or 0.0 for m in mesmas] if contagem else []
        for campo in {c for m in mesmas for c in m} - set(chaves):
            presentes = [m for m in mesmas if campo in m]
            nova[campo] = _juntar_coluna(colunas.get(campo, ""), [m[campo] for m in presentes], pesos if len(presentes) == len(mesmas) else [])
        juntas.append(nova)
    return _ordenar(juntas, comandos)[:limite]
