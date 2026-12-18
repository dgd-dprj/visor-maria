"""Gera o rascunho da novidade de um PR de feature (issue #118), de ponta a ponta, na máquina de quem roda.

    VISOR_BANCO_URL=... uv run python scripts/gerar_novidade.py --pr 116 --telas /notificacoes
    VISOR_BUCKET_IMAGENS=... uv run python scripts/gerar_novidade.py --pr 116 --destino pacote   (a CI: telas pelo diff)

1. Lê o PR no GitHub (`gh`): título, descrição, commit do merge. O "antes" é o commit-base (pai do merge); o "depois", o merge.
   `--antes REF` e `--depois REF` trocam; `--sem-antes` é para tela nova.
2. Sobe o Visor nos dois commits (pastas temporárias do git), com `PAINEL_FONTE=simulado`, e tira os prints (`print_da_tela.js`).
3. Manda ao Bedrock (sa-east-1) o PR, o trecho do código das telas e os prints; confere o JSON e varre dado pessoal.
4. Grava como `rascunho`. Nada é publicado: uma pessoa revisa em /notificacoes/<chave>/revisao.

Só com dados fictícios: os prints saem do modo simulado. Só PR de feature (label `feat` ou branch `feat/...`), a não ser com `--forcar`.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))


def sh(*comando: str, cwd: Path = RAIZ) -> str:
    return subprocess.run(comando, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def subir(pasta: Path, porta: int) -> subprocess.Popen[bytes]:
    ambiente = {
        **os.environ,
        "PYTHONPATH": str(pasta / "src"),
        "PAINEL_FONTE": "simulado",
        "PAINEL_LOGIN": "desligado",
        "PAINEL_CACHE": tempfile.mkdtemp(prefix="novidade-ia-"),
    }
    codigo = f"from painel.app import app\napp.run(host='127.0.0.1', port={porta})\n"
    processo = subprocess.Popen([sys.executable, "-c", codigo], cwd=pasta, env=ambiente, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{porta}/", timeout=2)
            return processo
        except OSError:
            time.sleep(1)
    processo.terminate()
    raise SystemExit(f"o Visor de {pasta} não subiu")


# O print, com o Playwright do Node (o repositório não tem arquivo .js: o código fica aqui). CHROME aponta o navegador, se não for o do
# Playwright; NODE_PATH, onde está o pacote `playwright`. O Visor tem de estar com PAINEL_FONTE=simulado: o print só pode ter dado inventado.
CODIGO_DO_PRINT = """
const { chromium } = require('playwright');
(async () => {
  const [url, saida] = process.argv.slice(1);
  const navegador = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
  const pagina = await navegador.newPage({ viewport: { width: 1400, height: 900 }, deviceScaleFactor: 1 });
  await pagina.goto(url, { waitUntil: 'networkidle' });
  await pagina.waitForTimeout(2500);
  await pagina.screenshot({ path: saida });
  await navegador.close();
})();
"""


def tirar_print(url: str, destino: Path) -> bytes:
    subprocess.run(["node", "-e", CODIGO_DO_PRINT, url, str(destino)], check=True, cwd=RAIZ)
    return destino.read_bytes()


def enderecos_da_pagina(codigo: str) -> list[str]:
    """Os `path=` (sem variável na rota) das chamadas a `register_page` do arquivo; `path=NOME` vale pela constante do módulo."""
    arvore = ast.parse(codigo)
    constantes = {
        alvo.id: n.value.value
        for n in arvore.body
        if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)
        for alvo in n.targets
        if isinstance(alvo, ast.Name)
    }
    achados: list[str] = []
    for chamada in ast.walk(arvore):
        if not (isinstance(chamada, ast.Call) and getattr(chamada.func, "attr", getattr(chamada.func, "id", "")) == "register_page"):
            continue
        for palavra in chamada.keywords:
            valor = palavra.value
            if palavra.arg == "path":
                texto = valor.value if isinstance(valor, ast.Constant) else constantes.get(getattr(valor, "id", ""))
                if isinstance(texto, str) and texto.startswith("/") and "*" not in texto:
                    achados.append(texto)
    return achados


def telas_do_pr(base: str, depois: str) -> tuple[tuple[str, ...], bool]:
    """Os endereços das telas que o PR mexeu (`path=` em src/painel/pages/*.py) e se todas são novas (sem print do antes)."""
    achadas: list[str] = []
    novas = True
    for linha in sh("git", "diff", "--name-status", base, depois, "--", "src/painel/pages").splitlines():
        status, _, arquivo = linha.partition("\t")
        if not arquivo.endswith(".py") or status.startswith("D"):
            continue
        enderecos = enderecos_da_pagina(sh("git", "show", f"{depois}:{arquivo}"))
        if enderecos:
            achadas.extend(e for e in enderecos if e not in achadas)
            novas = novas and status.startswith("A")
    return tuple(achadas), bool(achadas) and novas


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pr", type=int, required=True)
    ap.add_argument("--telas", help="endereços das telas (separados por vírgula); o primeiro leva os prints. Sem ele, saem do que o PR mexeu em pages/")
    ap.add_argument(
        "--destino",
        choices=("banco", "pacote"),
        default="banco",
        help="banco: grava direto (precisa de VISOR_BANCO_URL); pacote: guarda no S3 de VISOR_BUCKET_IMAGENS, que o Visor importa (é o que a CI faz)",
    )
    ap.add_argument("--antes", help="commit do antes (padrão: o pai do merge)")
    ap.add_argument("--depois", help="commit do depois (padrão: o merge)")
    ap.add_argument("--sem-antes", action="store_true", help="tela nova: só o print do depois")
    ap.add_argument("--forcar", action="store_true", help="gera mesmo se o PR não for de feature")
    args = ap.parse_args()

    pr = json.loads(sh("gh", "pr", "view", str(args.pr), "--json", "title,body,url,labels,headRefName,mergeCommit,state"))
    eh_feature = pr["headRefName"].startswith("feat/") or any(rotulo["name"] in ("feat", "enhancement", "feature") for rotulo in pr["labels"])
    if not eh_feature and not args.forcar:
        print(f"PR #{args.pr} não é de feature ({pr['headRefName']}): nada a gerar.")
        return 0
    depois = args.depois or (pr["mergeCommit"] or {}).get("oid")
    if not depois:
        raise SystemExit("o PR não foi mergeado: passe --depois")
    base = args.antes or sh("git", "rev-parse", f"{depois}^1")
    if args.telas:
        telas = tuple(t.strip() for t in args.telas.split(",") if t.strip())
        tela_nova = args.sem_antes
    else:
        telas, tela_nova = telas_do_pr(base, depois)
        if not telas:
            print(f"PR #{args.pr} não mexeu em nenhuma tela de src/painel/pages: nada a gerar.")
            return 0
    antes = None if tela_nova else base

    from painel.dados import banco
    from painel.novidades_ia import armazenamento, gerador, gravar, pacote

    if args.destino == "banco":
        banco.endereco()  # falha cedo, antes dos prints
    elif not armazenamento.bucket():
        raise SystemExit(f"--destino pacote pede {armazenamento.VARIAVEL_DO_BUCKET}")
    prints = Path(tempfile.mkdtemp(prefix="prints-"))
    pastas: list[Path] = []
    servidores: list[subprocess.Popen[bytes]] = []
    imagens: dict[str, bytes | None] = {"antes": None, "depois": b""}
    try:
        for papel, commit in (("antes", antes), ("depois", depois)):
            if commit is None:
                continue
            pasta = Path(tempfile.mkdtemp(prefix=f"visor-{papel}-")) / "visor"
            sh("git", "worktree", "add", "--detach", str(pasta), commit)
            pastas.append(pasta)
            porta = porta_livre()
            servidores.append(subir(pasta, porta))
            imagens[papel] = tirar_print(f"http://127.0.0.1:{porta}{telas[0]}", prints / f"{papel}.png")
        trecho = sh("git", "diff", "--unified=2", antes or f"{depois}^1", depois, "--", "src/painel/pages", "src/painel/componentes")
        rascunho = gerador.gerar(pr["title"], pr["body"] or "", trecho, telas, imagens["antes"], imagens["depois"] or b"")
        print(
            f"Modelo {rascunho.modelo} em {rascunho.regiao}: {rascunho.tokens_entrada} tokens de entrada, {rascunho.tokens_saida} de saída, {rascunho.tentativas} tentativa(s)."
        )
        if rascunho.problemas:
            print("Rascunho BLOQUEADO, nada gravado:", *rascunho.problemas, sep="\n  - ")
            return 1
        dados = {
            "pr_numero": args.pr,
            "pr_url": pr["url"],
            "commit_sha": depois,
            "antes": imagens["antes"],
            "depois": imagens["depois"] or b"",
            "entrada": {"titulo_do_pr": pr["title"], "descricao_do_pr": pr["body"] or "", "trecho": trecho, "telas": list(telas)},
        }
        if args.destino == "pacote":
            chave = pacote.enviar(armazenamento.S3(armazenamento.bucket()), rascunho, **dados)
            print(f"Pacote enviado: {chave}. O Visor importa na próxima vez que a fila abrir.")
            return 0
        id_, novo = gravar.gravar(rascunho, **dados)
        print(("Rascunho criado: " if novo else "Este PR já tinha rascunho: ") + id_)
        return 0
    finally:
        for s in servidores:
            s.terminate()
        for p in pastas:
            subprocess.run(["git", "worktree", "remove", "--force", str(p)], cwd=RAIZ, check=False, capture_output=True)
            shutil.rmtree(p.parent, ignore_errors=True)
        shutil.rmtree(prints, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
