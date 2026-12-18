"""O pacote que a CI deixa no S3 e o Visor importa para o banco (issue #118).

O banco do Visor fica em rede privada: o runner do GitHub não chega nele. Então a CI só fala com o S3: guarda as imagens
(`novidades/<uuid>.png`) e um JSON por PR em `pendentes/pr-<número>.json`. O Visor, que alcança o banco, importa os pendentes
quando alguém abre a fila ou o menu (no máximo uma vez por minuto) e passa cada JSON para `processados/`. Importar duas vezes o mesmo
PR não duplica (`unique (aplicacao, pr_numero)`).

O JSON é conferido de novo na importação (esquema e varredura de dado pessoal): quem escrever no bucket não publica texto sem passar
pelas mesmas regras, e mesmo assim só chega como rascunho, que uma pessoa revisa.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from painel.novidades_ia import armazenamento, esquema, gravar, varredura
from painel.novidades_ia.armazenamento import S3, Guardada
from painel.novidades_ia.gerador import Rascunho

registro = logging.getLogger(__name__)

VALIDADE_EM_SEGUNDOS = 60.0
_ultima: float | None = None


def chave_do_pendente(pr_numero: int) -> str:
    return f"{armazenamento.PREFIXO_DOS_PENDENTES}pr-{pr_numero}.json"


def enviar(
    s3: S3,
    rascunho: Rascunho,
    *,
    pr_numero: int,
    pr_url: str,
    commit_sha: str,
    antes: bytes | None,
    depois: bytes,
    issue_numero: int | None = None,
    entrada: dict[str, Any] | None = None,
) -> str:
    """O lado da CI: guarda as imagens e o JSON do rascunho no S3. Devolve a chave do JSON."""
    if rascunho.problemas:
        raise ValueError("rascunho com problemas não é enviado: " + "; ".join(rascunho.problemas))
    pacote = {
        "versao": 1,
        "rascunho": rascunho._asdict(),
        "pr_numero": pr_numero,
        "pr_url": pr_url,
        "commit_sha": commit_sha,
        "issue_numero": issue_numero,
        "entrada": entrada,
        "antes": s3.guardar(antes).s3_chave if antes else None,
        "depois": s3.guardar(depois).s3_chave,
    }
    chave = chave_do_pendente(pr_numero)
    s3.colocar(chave, json.dumps(pacote, ensure_ascii=False).encode())
    return chave


def _conferir(rascunho: Rascunho) -> None:
    c = rascunho.conteudo
    _, problemas = esquema.validar(c, (str(c.get("tela")),))  # a tela é a que a CI informou ao modelo
    problemas = [*problemas, *varredura.varrer(c, ignorar=("tela",))]
    if problemas:
        raise ValueError("; ".join(problemas))


def importar(s3: S3) -> int:
    """O lado do Visor: grava no banco os pacotes pendentes. Devolve quantos rascunhos novos entraram."""
    novos = 0
    for chave in s3.listar(armazenamento.PREFIXO_DOS_PENDENTES):
        if not chave.endswith(".json"):
            continue
        try:
            p = json.loads(s3.ler_chave(chave))
            r = p["rascunho"]
            rascunho = Rascunho(**{**r, "problemas": []})
            _conferir(rascunho)
            _, novo = gravar.gravar_guardadas(
                rascunho,
                pr_numero=int(p["pr_numero"]),
                pr_url=str(p["pr_url"]),
                commit_sha=str(p["commit_sha"]),
                antes=Guardada(s3_chave=p["antes"]) if p.get("antes") else None,
                depois=Guardada(s3_chave=p["depois"]),
                issue_numero=p.get("issue_numero"),
                entrada=p.get("entrada"),
            )
        except Exception:  # um pacote ruim não trava os outros: fica em pendentes/ para alguém olhar no log
            registro.exception("pacote de novidade não importado: %s", chave)
            continue
        novos += int(novo)
        s3.colocar(armazenamento.PREFIXO_DOS_PROCESSADOS + chave.removeprefix(armazenamento.PREFIXO_DOS_PENDENTES), s3.ler_chave(chave))
        s3.apagar(chave)
    return novos


def importar_se_preciso(agora: float | None = None, s3: S3 | None = None) -> int:
    """Importa se há bucket configurado e faz mais de um minuto da última vez. Nunca levanta erro: a fila abre mesmo sem o S3."""
    global _ultima
    if s3 is None and not armazenamento.bucket():
        return 0
    momento = time.monotonic() if agora is None else agora
    if _ultima is not None and momento - _ultima < VALIDADE_EM_SEGUNDOS:
        return 0
    _ultima = momento
    try:
        return importar(s3 or S3(armazenamento.bucket()))
    except Exception:
        registro.exception("importação dos pacotes de novidade falhou")
        return 0
