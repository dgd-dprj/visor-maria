"""Lido, não lido e salvo das novidades do Visor (14/12), guardados por pessoa.

Cada pessoa tem as suas marcas, e elas valem em qualquer computador:
- com o login ligado (`PAINEL_LOGIN=cognito`, a produção), num parâmetro do Parameter Store por
  pessoa, `/visor-maria/notificacoes/<resumo do e-mail>`. O nome leva um resumo (SHA-256) do e-mail,
  e não o e-mail, para a lista de parâmetros não mostrar quem usa o Visor. Quem escreve é o
  próprio painel; o Terraform só dá a permissão (infra/painel/notificacoes.tf);
- sem login (na máquina), na memória do servidor: some quando o servidor reinicia.

O que fica guardado: `lidos` (as novidades abertas) e `salvos` (as guardadas para ler depois). No
parâmetro, cada novidade vai como um código curto (o começo do SHA-256 da chave, 8 letras), e não a
chave inteira: o parâmetro padrão guarda 4 KB, e com as chaves inteiras (~25 bytes cada) as
novidades mais antigas voltariam a aparecer como não lidas depois de umas 160; com o código, cabem
umas 400. Novidade que sai da lista some das marcas na próxima gravação.

Na produção o painel roda em 2 processos (gunicorn, Dockerfile), cada um com a sua memória. Por
isso a leitura guardada na memória (30 s) só serve para o número do sino no relógio; antes de gravar
e logo depois de um clique, a leitura vai ao Parameter Store (`fresco=True`). Sem isso, o processo
que redesenha a tela podia mostrar a marca antiga, e duas marcas seguidas em processos diferentes
podiam apagar uma à outra.

Se o Parameter Store não responder, a tela continua: tudo aparece como não lido e o clique não
grava; o erro vai para o log, sem o e-mail.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
import time
from collections.abc import Callable, Iterable
from typing import NamedTuple

from painel import login

registro = logging.getLogger(__name__)

PREFIXO = "/visor-maria/notificacoes/"
PARAMETRO_DO_TELEGRAM = "/visor-maria/telegram-grupo"  # o link de entrada no grupo; "-": ainda sem link
LIMITE_DO_PARAMETRO = 4000  # o parâmetro padrão guarda até 4 KB
MAXIMO_DE_SALVOS = 50
GUARDAR_NA_MEMORIA_S = 30  # a leitura do parâmetro vale este tempo; o clique grava na hora
GUARDAR_O_LINK_S = 600
LOCAL = "local"  # quem é a pessoa sem login, na máquina


def curto(chave: str) -> str:
    """O código de uma novidade no parâmetro: o começo do SHA-256 da chave."""
    return hashlib.sha256(chave.encode()).hexdigest()[:8]


class Marcas(NamedTuple):
    lidos: tuple[str, ...] = ()
    salvos: tuple[str, ...] = ()

    def para_texto(self, compacto: bool = False) -> str:
        """`compacto`: os códigos curtos no lugar das chaves (o formato do parâmetro)."""
        if compacto:
            return json.dumps({"v": 2, "l": [curto(c) for c in self.lidos], "s": [curto(c) for c in self.salvos]}, separators=(",", ":"))
        return json.dumps({"lidos": list(self.lidos), "salvos": list(self.salvos)}, separators=(",", ":"))


def de_texto(texto: str | None, conhecidas: Iterable[str] | None = None) -> Marcas:
    """Lê os dois formatos. O compacto precisa das chaves `conhecidas` para voltar dos códigos às chaves;
    código sem chave conhecida (novidade que saiu da lista) fica de fora."""
    try:
        valor = json.loads(texto or "{}")
    except ValueError:
        return Marcas()
    if not isinstance(valor, dict):
        return Marcas()

    def lista(nome: str) -> tuple[str, ...]:
        itens = valor.get(nome)
        return tuple(dict.fromkeys(i for i in itens if isinstance(i, str) and i)) if isinstance(itens, list) else ()

    if valor.get("v") == 2:
        por_codigo = {curto(c): c for c in conhecidas or ()}
        return Marcas(
            tuple(dict.fromkeys(por_codigo[i] for i in lista("l") if i in por_codigo)),
            tuple(dict.fromkeys(por_codigo[i] for i in lista("s") if i in por_codigo)),
        )
    return Marcas(lista("lidos"), lista("salvos"))


def caber(marcas: Marcas, compacto: bool = False) -> Marcas:
    """Tira os lidos mais antigos (e, no limite, os salvos) até caber no parâmetro."""
    lidos, salvos = list(marcas.lidos), list(marcas.salvos)[-MAXIMO_DE_SALVOS:]
    while len(Marcas(tuple(lidos), tuple(salvos)).para_texto(compacto).encode()) > LIMITE_DO_PARAMETRO:
        if lidos:
            lidos.pop(0)
        elif salvos:
            salvos.pop(0)
        else:
            break
    return Marcas(tuple(lidos), tuple(salvos))


# ── Quem é a pessoa ──────────────────────────────────────────────────────────


def quem() -> str:
    """O e-mail de quem entrou (a sessão do login); sem login, "local"."""
    try:
        from flask import has_request_context, session
    except ImportError:  # pragma: no cover
        return LOCAL
    if not has_request_context():
        return LOCAL
    email = session.get("email")
    return str(email).strip().lower() if email else LOCAL


def nome_do_parametro(pessoa: str) -> str:
    return PREFIXO + hashlib.sha256(pessoa.encode()).hexdigest()[:32]


# ── Onde guarda ──────────────────────────────────────────────────────────────


def _regiao() -> str:
    return os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "sa-east-1"


def _ler_na_aws(pessoa: str) -> str | None:
    import boto3
    from botocore.exceptions import ClientError

    try:
        return str(boto3.client("ssm", region_name=_regiao()).get_parameter(Name=nome_do_parametro(pessoa))["Parameter"]["Value"])
    except ClientError as erro:
        if erro.response.get("Error", {}).get("Code") == "ParameterNotFound":
            return None  # a pessoa ainda não marcou nada
        raise


def _gravar_na_aws(pessoa: str, texto: str) -> None:
    import boto3

    boto3.client("ssm", region_name=_regiao()).put_parameter(Name=nome_do_parametro(pessoa), Value=texto, Type="String", Overwrite=True)


class Guarda:
    """As marcas de cada pessoa. Sem funções de leitura e gravação, guarda na memória.

    `conhecidas` (as chaves das novidades) liga o formato compacto no parâmetro; sem ela, as chaves vão inteiras."""

    def __init__(
        self,
        ler: Callable[[str], str | None] | None = None,
        gravar: Callable[[str, str], None] | None = None,
        relogio: Callable[[], float] = time.monotonic,
        conhecidas: Callable[[], Iterable[str]] | None = None,
    ) -> None:
        self._ler, self._gravar, self._relogio, self._conhecidas = ler, gravar, relogio, conhecidas
        self._memoria: dict[str, tuple[float, Marcas]] = {}
        self._trava = threading.Lock()

    def marcas(self, pessoa: str, fresco: bool = False) -> Marcas:
        """`fresco`: vai ao Parameter Store mesmo com a leitura guardada (antes de gravar e logo depois de um clique)."""
        with self._trava:
            guardado = self._memoria.get(pessoa)
        if self._ler is None:
            return guardado[1] if guardado else Marcas()
        if guardado and not fresco and self._relogio() - guardado[0] < GUARDAR_NA_MEMORIA_S:
            return guardado[1]
        try:
            marcas = de_texto(self._ler(pessoa), self._conhecidas() if self._conhecidas else None)
        except Exception as erro:  # noqa: BLE001  (a tela continua sem as marcas)
            registro.warning("Notificações: não li as marcas (%s)", type(erro).__name__)
            return guardado[1] if guardado else Marcas()
        with self._trava:
            self._memoria[pessoa] = (self._relogio(), marcas)
        return marcas

    def gravar(self, pessoa: str, marcas: Marcas) -> bool:
        compacto = self._conhecidas is not None
        if compacto:
            ainda = set(self._conhecidas() if self._conhecidas else ())
            marcas = Marcas(tuple(c for c in marcas.lidos if c in ainda), tuple(c for c in marcas.salvos if c in ainda))
        marcas = caber(marcas, compacto)
        if self._gravar is not None:
            try:
                self._gravar(pessoa, marcas.para_texto(compacto))
            except Exception as erro:  # noqa: BLE001
                registro.warning("Notificações: não gravei as marcas (%s)", type(erro).__name__)
                return False
        with self._trava:
            self._memoria[pessoa] = (self._relogio(), marcas)
        return True


_GUARDA: Guarda | None = None
_TRAVA_DA_GUARDA = threading.Lock()


def guarda() -> Guarda:
    global _GUARDA
    with _TRAVA_DA_GUARDA:
        if _GUARDA is None:
            _GUARDA = Guarda(_ler_na_aws, _gravar_na_aws, conhecidas=_chaves_das_novidades) if login.modo_do_login() == "cognito" else Guarda()
        return _GUARDA


def _chaves_das_novidades() -> list[str]:
    from painel.novidades import NOVIDADES

    return [n.chave for n in NOVIDADES]


# ── O que a tela faz ─────────────────────────────────────────────────────────


def marcar_lidos(g: Guarda, pessoa: str, identidades: Iterable[str], existentes: Iterable[str]) -> bool:
    """Marca como lidas e esquece as lidas que já saíram da lista. Lê fresco: a outra marca pode ter sido gravada pelo outro processo."""
    atual, ainda = g.marcas(pessoa, fresco=True), set(existentes)
    novos = [i for i in identidades if i not in atual.lidos]
    if not novos and all(i in ainda for i in atual.lidos):
        return True
    lidos = tuple(dict.fromkeys([*(i for i in atual.lidos if i in ainda), *novos]))
    return g.gravar(pessoa, atual._replace(lidos=lidos))


def marcar_nao_lido(g: Guarda, pessoa: str, identidade: str) -> bool:
    atual = g.marcas(pessoa, fresco=True)
    if identidade not in atual.lidos:
        return True
    return g.gravar(pessoa, atual._replace(lidos=tuple(i for i in atual.lidos if i != identidade)))


def alternar_salvo(g: Guarda, pessoa: str, chave: str) -> bool:
    atual = g.marcas(pessoa, fresco=True)
    salvos = tuple(c for c in atual.salvos if c != chave) if chave in atual.salvos else (*atual.salvos, chave)
    return g.gravar(pessoa, atual._replace(salvos=salvos))


# ── O link do grupo do Telegram ──────────────────────────────────────────────

_LINK: tuple[float, str | None] | None = None


def link_do_telegram(relogio: Callable[[], float] = time.monotonic) -> str | None:
    """O link de entrada no grupo: `PAINEL_TELEGRAM_GRUPO` na máquina; com login, o parâmetro.
    Fica fora do código porque o repositório é público."""
    global _LINK
    if (valor := os.environ.get("PAINEL_TELEGRAM_GRUPO", "").strip()) or login.modo_do_login() != "cognito":
        return valor if valor.startswith("https://") else None
    if _LINK is not None and relogio() - _LINK[0] < GUARDAR_O_LINK_S:
        return _LINK[1]
    link: str | None = None
    try:
        import boto3

        lido = str(boto3.client("ssm", region_name=_regiao()).get_parameter(Name=PARAMETRO_DO_TELEGRAM)["Parameter"]["Value"]).strip()
        link = lido if lido.startswith("https://") else None
    except Exception as erro:  # noqa: BLE001
        registro.warning("Notificações: não li o link do Telegram (%s)", type(erro).__name__)
    _LINK = (relogio(), link)
    return link
