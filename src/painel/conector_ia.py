"""O conector de IA do Visor: um servidor MCP em `/mcp` (Conectores de IA, 03/12).

O MCP é o padrão aberto que o Claude e outras IAs usam para conectores. Aqui ele vai pelo
transporte HTTP do padrão, sem sessão: cada POST em `/mcp` é um pedido JSON-RPC (initialize,
tools/list, tools/call ou ping) e volta como JSON. As ferramentas ficam em ferramentas_ia.py.

Quem entra: o mesmo login do Visor. A IA manda o token que o Cognito deu à pessoa (conta Google,
cliente do Cognito próprio da IA); o Visor confere o token no Cognito (`/oauth2/userInfo`), confere
que ele foi dado a um cliente de IA da lista (o grupo de usuários é dividido com outras aplicações)
e que o e-mail está em `/visor-maria/emails-com-acesso`. O papel vem de `/visor-maria/emails-tecnica`:
quem está nela é Técnica; o resto, Gestão. Sem token, o Visor responde 401 e aponta os metadados
(`/.well-known/oauth-protected-resource`). Como o Cognito não publica os metadados de autorização que
as IAs procuram nem aceita registro de cliente, o Visor publica os dois: os metadados apontam o login
e o token para o Cognito, e o registro (`/mcp/registrar`) devolve sempre o cliente das IAs que o
Terraform criou, só com os endereços de volta que esse cliente já aceita.

Limite de 30 chamadas de ferramenta por minuto por pessoa, contado em cada processo do gunicorn.
Toda chamada vira uma linha no log do Visor (`visor_acesso evento=ia_chamada`), com a ferramenta,
o resultado, o papel, o programa da IA e o email e o nome de quem chamou (decisão de 04/12: a tela
Conectores de IA mostra quem chamou). O nome vem da conta Google pelo escopo profile, que o painel só
pede quando o parâmetro do conector diz que o Cognito aceita. Quem foi recusado por não estar na
lista de acesso não tem o email no log.

O programa (Claude Code, Claude no site ou outro) é o `clientInfo.name` que a IA manda no
initialize. Como o servidor não guarda sessão, o nome volta à IA dentro do `Mcp-Session-Id`, que o
padrão manda a IA repetir em todo pedido seguinte; ele só rotula o log, não dá acesso a nada.

A equipe técnica desliga uma ferramenta na tela Conectores de IA (`Desligadas`, no parâmetro
/visor-maria/ferramentas-ia-desligadas): ela some de tools/list e tools/call a recusa.

Rodando na máquina, sem login (PAINEL_LOGIN desligado), o conector abre sem token e com o papel
de PAINEL_CONECTOR_PAPEL (Técnica, sem a variável): é para testar com um cliente MCP local.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import re
import secrets
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from flask import Flask, Response, request

from painel import ferramentas_ia, login
from painel.dados import fontes
from painel.ferramentas_ia import GESTAO, NOME_DO_PAPEL, TECNICA, ArgumentoInvalido, SemLeitura

registro = logging.getLogger(__name__)

ENDERECO = "/mcp"
# O Visor publicado (README, publicar.yml): o Claude no site e no aplicativo só alcança este, com https.
ENDERECO_PUBLICADO = "https://d3turnj90gx193.cloudfront.net"
METADADOS = "/.well-known/oauth-protected-resource"
AUTORIZACAO = "/.well-known/oauth-authorization-server"
REGISTRO = "/mcp/registrar"
# O caminho dos metadados com o do recurso no fim (RFC 9728) e sem ele: os clientes procuram os dois.
# Todas ficam fora do login por sessão das telas (login.ROTAS_LIVRES): o conector confere o token dele.
ROTAS = frozenset({ENDERECO, METADADOS, METADADOS + ENDERECO, AUTORIZACAO, REGISTRO})

PARAMETRO_DO_CONECTOR = "/visor-maria/conector-ia"  # {"emissor": "https://cognito-idp...", "cliente": "...", "retornos": ["..."]}
PARAMETRO_DA_TECNICA = "/visor-maria/emails-tecnica"
# Quem é da administração (04/12, tela Acessos e mudanças): vê quem entrou e os emails recusados.
PARAMETRO_DA_ADMINISTRACAO = "/visor-maria/emails-administracao"
VARIAVEL_DO_PARAMETRO = {
    PARAMETRO_DO_CONECTOR: "PAINEL_CONECTOR_IA",
    PARAMETRO_DA_TECNICA: "PAINEL_EMAILS_TECNICA",
    PARAMETRO_DA_ADMINISTRACAO: "PAINEL_EMAILS_ADMINISTRACAO",
}
VARIAVEL_DO_PAPEL_LOCAL = "PAINEL_CONECTOR_PAPEL"
PARAMETRO_DAS_DESLIGADAS = "/visor-maria/ferramentas-ia-desligadas"  # lista JSON de nomes; "[]": todas ligadas
RELER_AS_DESLIGADAS_S = 15  # o outro processo do gunicorn vê a mudança em até 15 segundos
CABECALHO_DA_SESSAO = "Mcp-Session-Id"
SEM_PROGRAMA = fontes.SEM_PROGRAMA
# O email só entra no log com o formato de email e sem ":" nem espaço, para não quebrar os campos da linha.
EMAIL_NO_REGISTRO = re.compile(r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}")


def nome_no_registro(nome: Any) -> str:
    """O nome da conta Google, como vai para o log: sem ":" nem quebra de linha, espaços simples, até 80 letras."""
    if not isinstance(nome, str):
        return ""
    return " ".join(nome.replace(":", " ").split())[:80]


LIMITE_POR_MINUTO = 30
GUARDAR_O_TOKEN_S = 60  # o token conferido no Cognito vale este tempo sem conferir de novo
ESCOPOS = ("openid", "email")  # sem o campo "escopos" no parâmetro do conector
ESCOPOS_ACEITOS = ("openid", "email", "profile")  # profile traz o nome, para o log da chamada (04/12)
# As versões do MCP que este servidor fala; a primeira é a que ele propõe.
VERSOES = ("2025-06-18", "2025-03-26", "2024-11-05", "2025-11-25")
VERSAO_DO_SERVIDOR = "0.2.0"
# Pedido de 04/12: a IA pode responder com gráfico e diagrama, nas cores do Visor e sem inventar ponto.
INSTRUCOES = (
    "Dados do Visor Maria, da Defensoria Pública do Rio de Janeiro: só números agregados, sem texto de conversa nem dado de pessoa. "
    "Responda só com os números que as ferramentas devolvem; quando uma ferramenta diz que não tem leitura, diga isso e não estime. "
    "Cite o período e a fonte de cada número. "
    "Quando ajudar a entender, ou quando a pessoa pedir, responda também com uma tabela, um gráfico ou um diagrama: "
    "vários números para comparar (por fluxo, por ferramenta, por ambiente) em tabela, com a unidade no título de cada coluna; "
    "números por dia em gráfico de linhas ou de barras; partes de um total (como terminaram, motivos, custo por serviço) em barras "
    "horizontais; o caminho de um fluxo, de uma conversa ou da infraestrutura em diagrama (Mermaid). "
    "Use as cores do Visor: verde #114e2f, dourado #9b8748, areia #ccc692 e fundo branco. "
    "Títulos e rótulos em português, com o período e a fonte no gráfico. "
    "Desenhe só os pontos que as ferramentas devolveram: dia sem leitura fica vazio, nunca zero nem estimado. "
    "Para dúvidas sobre o próprio Visor (uma tela, um quadro, um termo, como fazer algo), chame guia_do_visor e ensine com o que "
    "ele devolve, sem inventar tela, botão ou regra. Escolha o nível pelo jeito da pergunta (simples para quem não é da área "
    "técnica; estagiario ou senior para quem mexe no código) e, na dúvida, comece pelo simples e ofereça aprofundar."
)


@dataclass(frozen=True)
class Conector:
    """O parâmetro /visor-maria/conector-ia, escrito pelo Terraform (infra/painel/conector_ia.tf)."""

    emissor: str  # https://cognito-idp.<região>.amazonaws.com/<id do grupo de usuários>
    cliente: str  # o cliente do Cognito das IAs (público, sem segredo, com PKCE)
    retornos: tuple[str, ...]  # os endereços de volta que esse cliente aceita (os do Claude)
    # Os escopos que o cliente aceita no Cognito. Sem o campo no parâmetro (antes do apply de 04/12), só
    # openid e email: anunciar "profile" antes de o Cognito aceitar quebraria o login das IAs.
    escopos: tuple[str, ...] = ("openid", "email")


@dataclass(frozen=True)
class Quem:
    """Quem chama: a chave do limite (o resumo do email), o papel, o email e o nome, que vão para o log da
    chamada (decisão de 04/12: a tela Conectores de IA mostra quem chamou). Na máquina, sem login, não há
    nenhum dos dois; o nome só vem com o escopo profile."""

    chave: str
    papel: str
    email: str = ""
    nome: str = ""


class Recusa(Exception):
    def __init__(self, status: int, erro: str, descricao: str) -> None:
        super().__init__(descricao)
        self.status, self.erro, self.descricao = status, erro, descricao


# ── Leitura dos parâmetros ───────────────────────────────────────────────────


class Leitor:
    """A configuração do conector (lida uma vez) e a lista da Técnica (relida a cada minuto)."""

    def __init__(self, ler_parametro: Callable[[str], str], relogio: Callable[[], float] | None = None) -> None:
        self._ler_parametro = ler_parametro
        self._relogio = relogio or time.monotonic
        self._trava = threading.Lock()
        self._conector: Conector | None = None
        self._tecnica: frozenset[str] = frozenset()
        self._tecnica_lida_em: float | None = None
        self._administracao: frozenset[str] = frozenset()
        self._administracao_lida_em: float | None = None

    def ler(self, nome: str) -> str:
        local = os.environ.get(VARIAVEL_DO_PARAMETRO.get(nome, ""), "")
        return local if local.strip() else self._ler_parametro(nome)

    def conector(self) -> Conector:
        with self._trava:
            if self._conector is None:
                try:
                    dados = json.loads(self.ler(PARAMETRO_DO_CONECTOR))
                    retornos = dados["retornos"]
                    if not isinstance(retornos, list):
                        raise TypeError("retornos")
                    pedidos = dados.get("escopos")
                    pedidos = {str(e) for e in pedidos} if isinstance(pedidos, list) else set()
                    escopos = tuple(e for e in ESCOPOS_ACEITOS if e in pedidos) if {"openid", "email"} <= pedidos else ESCOPOS
                    conector = Conector(
                        str(dados["emissor"]).rstrip("/"), str(dados["cliente"]).strip(), tuple(str(r) for r in retornos if str(r).strip()), escopos
                    )
                except (ValueError, KeyError, TypeError) as erro:
                    raise login.FalhaDoLogin(f"{PARAMETRO_DO_CONECTOR} fora do formato") from erro
                if not conector.emissor.startswith("https://") or not conector.cliente or not conector.retornos:
                    raise login.FalhaDoLogin(f"{PARAMETRO_DO_CONECTOR} incompleto")
                self._conector = conector
            return self._conector

    def tecnica(self) -> frozenset[str]:
        with self._trava:
            agora = self._relogio()
            if self._tecnica_lida_em is None or agora - self._tecnica_lida_em >= login.RELER_A_LISTA_A_CADA_S:
                bruto = self.ler(PARAMETRO_DA_TECNICA)
                self._tecnica = frozenset(e.strip().lower() for e in bruto.split(",") if e.strip())
                self._tecnica_lida_em = agora
            return self._tecnica

    def administracao(self) -> frozenset[str]:
        """A lista da administração, relida a cada minuto. Antes do apply ela não existe: FalhaDoLogin."""
        with self._trava:
            agora = self._relogio()
            if self._administracao_lida_em is None or agora - self._administracao_lida_em >= login.RELER_A_LISTA_A_CADA_S:
                bruto = self.ler(PARAMETRO_DA_ADMINISTRACAO)
                self._administracao = frozenset(e.strip().lower() for e in bruto.split(",") if e.strip())
                self._administracao_lida_em = agora
            return self._administracao


class FalhaAoGravar(Exception):
    """O parâmetro das ferramentas desligadas não aceitou a mudança (sem permissão, ou a AWS não respondeu)."""


def _regiao() -> str:
    return os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "sa-east-1"


def _ler_desligadas_na_aws() -> str | None:
    """O parâmetro das desligadas; None se ele ainda não existe (antes do apply: todas ligadas)."""
    import boto3

    try:
        return str(boto3.client("ssm", region_name=_regiao()).get_parameter(Name=PARAMETRO_DAS_DESLIGADAS)["Parameter"]["Value"])
    except Exception as erro:  # noqa: BLE001
        if type(erro).__name__ == "ParameterNotFound":
            return None
        raise


def _gravar_desligadas_na_aws(valor: str) -> None:
    import boto3

    boto3.client("ssm", region_name=_regiao()).put_parameter(Name=PARAMETRO_DAS_DESLIGADAS, Value=valor, Type="String", Overwrite=True)


class Desligadas:
    """As ferramentas que a equipe técnica desligou. Com login, no parâmetro da AWS, relido a cada 15
    segundos; sem login (na máquina), só na memória deste processo, sem tocar na AWS."""

    def __init__(
        self,
        ler: Callable[[], str | None] | None = None,
        gravar: Callable[[str], None] | None = None,
        relogio: Callable[[], float] | None = None,
    ) -> None:
        self._ler, self._gravar = ler, gravar
        self._relogio = relogio or time.monotonic
        self._trava = threading.Lock()
        self._nomes: frozenset[str] = frozenset()
        self._lido_em: float | None = None

    @staticmethod
    def _de(bruto: str | None) -> frozenset[str]:
        if bruto is None:
            return frozenset()
        dados = json.loads(bruto)
        if not isinstance(dados, list):
            raise ValueError("a lista das desligadas não é uma lista")
        return frozenset(str(n) for n in dados if str(n) in ferramentas_ia.FERRAMENTAS)

    def _atualizar(self, sempre: bool) -> None:
        if self._ler is None:
            return
        agora = self._relogio()
        if not sempre and self._lido_em is not None and agora - self._lido_em < RELER_AS_DESLIGADAS_S:
            return
        try:
            self._nomes = self._de(self._ler())
        except Exception as erro:  # noqa: BLE001  (fica a última lista lida; sem nenhuma, todas ligadas)
            registro.warning("Conector de IA: não li %s (%s)", PARAMETRO_DAS_DESLIGADAS, type(erro).__name__)
        self._lido_em = agora

    def agora(self) -> frozenset[str]:
        with self._trava:
            self._atualizar(sempre=False)
            return self._nomes

    def mudar(self, nome: str, ligada: bool) -> frozenset[str]:
        """Liga ou desliga `nome`, a partir da lista mais nova; devolve a lista nova."""
        if nome not in ferramentas_ia.FERRAMENTAS:
            raise ValueError(f"ferramenta desconhecida: {nome}")
        with self._trava:
            self._atualizar(sempre=True)
            novas = self._nomes - {nome} if ligada else self._nomes | {nome}
            if self._gravar is not None:
                try:
                    self._gravar(json.dumps(sorted(novas)))
                except Exception as erro:
                    raise FalhaAoGravar(type(erro).__name__) from erro
            self._nomes, self._lido_em = novas, self._relogio()
            return novas


_DESLIGADAS: Desligadas | None = None
_LEITOR: Leitor | None = None
_TRAVA_GLOBAL = threading.Lock()


def desligadas() -> Desligadas:
    """As desligadas deste processo, as mesmas para o conector e para a tela."""
    global _DESLIGADAS
    with _TRAVA_GLOBAL:
        if _DESLIGADAS is None:
            _DESLIGADAS = Desligadas(_ler_desligadas_na_aws, _gravar_desligadas_na_aws) if login.modo_do_login() == "cognito" else Desligadas()
        return _DESLIGADAS


def _leitor() -> Leitor:
    global _LEITOR
    with _TRAVA_GLOBAL:
        if _LEITOR is None:
            _LEITOR = Leitor(login.FONTES_REAIS.ler_parametro)
        return _LEITOR


_DO_LOGIN: login.Leitor | None = None


def endereco_do_conector(desta_maquina: str) -> str | None:
    """O endereço que se cola na IA: o do Visor publicado, com login; sem login, o desta máquina. None
    se a configuração do login não respondeu."""
    global _DO_LOGIN
    if login.modo_do_login() != "cognito":
        return f"{desta_maquina.rstrip('/')}{ENDERECO}"
    with _TRAVA_GLOBAL:
        if _DO_LOGIN is None:
            _DO_LOGIN = login.Leitor(login.FONTES_REAIS)
    try:
        return f"{_DO_LOGIN.configuracao().endereco}{ENDERECO}"
    except login.FalhaDoLogin:
        return None


def papel_local() -> str:
    papel = os.environ.get(VARIAVEL_DO_PAPEL_LOCAL, TECNICA).strip().lower()
    return papel if papel in (GESTAO, TECNICA) else TECNICA


def papel_de(email: str | None) -> str | None:
    """O papel de quem está na tela: pela lista da Técnica com login; sem login, o papel local. None sem e-mail."""
    if login.modo_do_login() != "cognito":
        return papel_local()
    if not email:
        return None
    try:
        return TECNICA if email.strip().lower() in _leitor().tecnica() else GESTAO
    except login.FalhaDoLogin:
        return None


ADMINISTRACAO = "administracao"


def lista_da_administracao() -> frozenset[str] | None:
    """Os emails da administração. Enquanto o parâmetro dela não existe (antes do apply do governanca.tf), a
    administração é a lista da Técnica (pedido de 07/12: "o administrador tech"); None se nenhuma das duas responde."""
    try:
        return _leitor().administracao()
    except login.FalhaDoLogin:
        pass
    try:
        return _leitor().tecnica()
    except login.FalhaDoLogin:
        return None


def eh_administracao(email: str | None) -> bool:
    """Sem login (na máquina), quem está na tela é da administração; com login, só quem está na lista."""
    if login.modo_do_login() != "cognito":
        return True
    lista = lista_da_administracao()
    return bool(email) and lista is not None and str(email).strip().lower() in lista


def papel_na_tela(email: str | None) -> str:
    """O papel que vai na linha `visor_quem` de cada tela aberta: administração, Técnica ou Gestão."""
    if eh_administracao(email):
        return ADMINISTRACAO
    return papel_de(email) or ""


def programa(nome: Any) -> str:
    """O programa da IA, como vai no log: o `clientInfo.name` só com letras, números, _ e hífen, até 40."""
    texto = re.sub(r"[^a-z0-9_-]", "", str(nome or "").strip().lower().replace(" ", "-"))[:40]
    return texto or SEM_PROGRAMA


def sessao_para(nome_do_programa: Any) -> str:
    """O Mcp-Session-Id do initialize: o programa e um sorteio, para a IA repetir em todo pedido."""
    return f"{programa(nome_do_programa)}.{secrets.token_urlsafe(12)}"


def programa_da_sessao(sessao: str | None) -> str:
    if not sessao or "." not in sessao:
        return SEM_PROGRAMA
    return programa(sessao.split(".", 1)[0])


def carga_do_token(token: str) -> dict[str, Any]:
    """O que o token diz (a parte do meio do JWT). A assinatura não é conferida aqui: quem confere o
    token é o Cognito, no userInfo, e só depois disso o Visor confia no que ele diz."""
    partes = token.split(".")
    if len(partes) != 3:
        raise ValueError("o token não é um JWT")
    meio = partes[1] + "=" * (-len(partes[1]) % 4)
    carga = json.loads(base64.urlsafe_b64decode(meio.encode("ascii")))
    if not isinstance(carga, dict):
        raise ValueError("o token não é um JWT")
    return carga


class Limite:
    """No máximo `por_minuto` chamadas em 60 segundos, por pessoa, neste processo."""

    def __init__(self, por_minuto: int = LIMITE_POR_MINUTO, relogio: Callable[[], float] | None = None) -> None:
        self.por_minuto = por_minuto
        self._relogio = relogio or time.monotonic
        self._trava = threading.Lock()
        self._chamadas: dict[str, deque[float]] = {}

    def cabe(self, chave: str) -> bool:
        with self._trava:
            agora = self._relogio()
            fila = self._chamadas.setdefault(chave, deque())
            while fila and agora - fila[0] >= 60:
                fila.popleft()
            if len(fila) >= self.por_minuto:
                return False
            fila.append(agora)
            return True


# ── JSON-RPC ─────────────────────────────────────────────────────────────────


def _resposta(id_: Any, resultado: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": id_, "result": resultado}


def _erro(id_: Any, codigo: int, mensagem: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": codigo, "message": mensagem}}


def _texto(texto: str, erro: bool, dados: dict[str, Any] | None = None) -> dict[str, Any]:
    resultado: dict[str, Any] = {"content": [{"type": "text", "text": texto}], "isError": erro}
    if dados is not None:
        resultado["structuredContent"] = dados
    return resultado


def lista_de_ferramentas(desligadas: frozenset[str] = frozenset()) -> list[dict[str, Any]]:
    return [
        {
            "name": f.nome,
            "title": f.titulo,
            "description": ferramentas_ia.descricao_completa(f),
            "inputSchema": f.esquema_dos_argumentos(),
            "annotations": {"title": f.titulo, "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        }
        for f in ferramentas_ia.FERRAMENTAS.values()
        if f.nome not in desligadas
    ]


def chamar(nome: str, argumentos: Any, quem: Quem, limite: Limite, desligadas: frozenset[str] = frozenset()) -> tuple[dict[str, Any], str]:
    """O resultado de tools/call e como terminou, para o log: ok, sem_leitura, argumento, desligada, recusada_papel, limite ou erro."""
    f = ferramentas_ia.FERRAMENTAS[nome]
    if nome in desligadas:
        return _texto(f"Recusada: a equipe técnica do Visor desligou {nome}. Não há número desta ferramenta agora; não estime.", True), "desligada"
    if not ferramentas_ia.pode(quem.papel, f):
        return (
            _texto(
                f"Recusada: {nome} é do papel {NOME_DO_PAPEL[f.papel]}, e quem pergunta tem o papel {NOME_DO_PAPEL[quem.papel]}. "
                "Peça à equipe técnica da Maria, ou use uma ferramenta da Gestão.",
                True,
            ),
            "recusada_papel",
        )
    if not limite.cabe(quem.chave):
        return _texto(f"Limite de {limite.por_minuto} chamadas por minuto atingido. Espere um minuto e tente de novo.", True), "limite"
    try:
        dados = f.executar(f.pedido(argumentos))
    except ArgumentoInvalido as erro:
        return _texto(f"Argumento inválido: {erro}", True), "argumento"
    except SemLeitura as erro:
        return _texto(f"Sem leitura agora ({erro}). Não há número para responder; não estime.", True), "sem_leitura"
    except Exception as erro:  # noqa: BLE001  (a IA recebe o aviso; o log, só o tipo do erro)
        registro.warning("Conector de IA: %s falhou com %s", nome, type(erro).__name__)
        return _texto("Erro ao ler os dados desta ferramenta. Tente de novo em alguns minutos.", True), "erro"
    return _texto(json.dumps(dados, ensure_ascii=False, indent=1), False, dados), "ok"


def responder(
    mensagem: Any, quem: Quem, limite: Limite, desligadas: frozenset[str] = frozenset(), de_qual_programa: str = SEM_PROGRAMA
) -> dict[str, Any] | None:
    """A resposta a uma mensagem JSON-RPC; None para notificação (sem `id`)."""
    if not isinstance(mensagem, dict) or mensagem.get("jsonrpc") != "2.0" or not isinstance(mensagem.get("method"), str):
        return _erro(mensagem.get("id") if isinstance(mensagem, dict) else None, -32600, "pedido JSON-RPC inválido")
    metodo, id_, parametros = mensagem["method"], mensagem.get("id"), mensagem.get("params") or {}
    if "id" not in mensagem:
        return None
    if not isinstance(parametros, dict):
        return _erro(id_, -32602, "params precisa ser um objeto")
    if metodo == "initialize":
        pedida = parametros.get("protocolVersion")
        return _resposta(
            id_,
            {
                "protocolVersion": pedida if pedida in VERSOES else VERSOES[0],
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "visor-maria", "title": "Visor Maria", "version": VERSAO_DO_SERVIDOR},
                "instructions": INSTRUCOES,
            },
        )
    if metodo == "ping":
        return _resposta(id_, {})
    if metodo == "tools/list":
        return _resposta(id_, {"tools": lista_de_ferramentas(desligadas)})
    if metodo == "tools/call":
        nome = parametros.get("name")
        if nome not in ferramentas_ia.FERRAMENTAS:
            return _erro(id_, -32602, f"ferramenta desconhecida: {nome}")
        resultado, como = chamar(str(nome), parametros.get("arguments"), quem, limite, desligadas)
        detalhe = f"{nome}:{como}:{quem.papel}:{de_qual_programa}"
        # Depois do programa, o email e o nome (o nome por último: é o único campo com espaço).
        if EMAIL_NO_REGISTRO.fullmatch(quem.email):
            detalhe += f":{quem.email}"
            if quem.nome:
                detalhe += f":{quem.nome}"
        login.registrar_acesso("ia_chamada", detalhe)
        return _resposta(id_, resultado)
    return _erro(id_, -32601, f"método não existe: {metodo}")


# ── Instalação no servidor Flask ─────────────────────────────────────────────


def _json(dados: Any, status: int = 200, cabecalhos: dict[str, str] | None = None) -> Response:
    return Response(json.dumps(dados, ensure_ascii=False), status=status, content_type="application/json; charset=utf-8", headers=cabecalhos or {})


def _resumo(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def instalar(
    servidor: Flask,
    modo: str | None = None,
    fontes: login.Fontes | None = None,
    relogio: Callable[[], float] | None = None,
    chaves: Desligadas | None = None,
) -> bool:
    """Liga `/mcp` no servidor. Com o login do Cognito, exige o token; sem login, abre para testar na máquina. Devolve se exige token."""
    modo = modo if modo is not None else login.modo_do_login()
    com_login = modo == "cognito"
    fontes = fontes or login.FONTES_REAIS
    chaves = chaves or desligadas()
    do_login = login.Leitor(fontes, relogio)
    leitor = Leitor(fontes.ler_parametro, relogio)
    limite = Limite(relogio=relogio)
    relogio_de_parede: Callable[[], float] = time.time
    conferidos: dict[str, tuple[float, Quem]] = {}
    trava = threading.Lock()

    def endereco_publico() -> str:
        return do_login.configuracao().endereco if com_login else request.host_url.rstrip("/")

    def recurso() -> str:
        return f"{endereco_publico()}{ENDERECO}"

    def metadados() -> str:
        return f"{endereco_publico()}{METADADOS}{ENDERECO}"

    def nao_autorizado(erro: str | None = None, descricao: str = "") -> Response:
        escopos = leitor.conector().escopos if com_login else ESCOPOS
        desafio = f'Bearer resource_metadata="{metadados()}", scope="{" ".join(escopos)}"'
        if erro:
            desafio += f', error="{erro}", error_description="{descricao}"'
        return _json(
            {"error": erro or "unauthorized", "error_description": descricao or "Entre com a conta Google do Visor."}, 401, {"WWW-Authenticate": desafio}
        )

    def quem_chama() -> Quem:
        if not com_login:
            return Quem("local", papel_local())
        cabecalho = request.headers.get("Authorization", "")
        if not cabecalho.lower().startswith("bearer ") or not cabecalho[7:].strip():
            raise Recusa(401, "", "")
        token = cabecalho[7:].strip()
        chave_do_token = _resumo(token)
        with trava:
            guardado = conferidos.get(chave_do_token)
        if guardado is not None and guardado[0] > relogio_de_parede():
            quem = guardado[1]
        else:
            conector = leitor.conector()
            try:
                carga = carga_do_token(token)
            except ValueError:
                raise Recusa(401, "invalid_token", "token fora do formato") from None
            expira = carga.get("exp")
            if (
                carga.get("token_use") != "access"
                or carga.get("iss") != conector.emissor
                or carga.get("client_id") != conector.cliente
                # Com o `resource` do login (RFC 8707), o Cognito põe o endereço do conector em `aud`: token de outro recurso não passa.
                or carga.get("aud", recurso()) != recurso()
                or not isinstance(expira, (int, float))
                or expira <= relogio_de_parede()
            ):
                raise Recusa(401, "invalid_token", "token de outro cliente, vencido ou que não é de acesso")
            try:
                usuario = fontes.ler_usuario(do_login.configuracao(), token)
            except login.FalhaDoLogin:
                raise Recusa(401, "invalid_token", "o Cognito não aceitou o token") from None
            email = str(usuario.get("email") or "").strip().lower()
            if not email or usuario.get("email_verified") not in (True, "true", "True"):
                raise Recusa(403, "insufficient_scope", "a conta não tem um e-mail confirmado")
            # A lista é conferida de novo a cada minuto (o token guardado vale no máximo isso): quem sai
            # dela perde o acesso em até dois minutos, sem esperar o token vencer.
            if email not in do_login.emails_com_acesso():
                raise Recusa(403, "access_denied", "a conta não está na lista de acesso do Visor")
            quem = Quem(_resumo(email), TECNICA if email in leitor.tecnica() else GESTAO, email, nome_no_registro(usuario.get("name")))
            with trava:
                agora = relogio_de_parede()
                for chave in [c for c, (ate, _) in conferidos.items() if ate <= agora]:
                    del conferidos[chave]
                conferidos[chave_do_token] = (min(float(expira), agora + GUARDAR_O_TOKEN_S), quem)
        return quem

    def origem_aceita() -> bool:
        """Contra página de outro site chamando o conector pelo navegador (o padrão MCP pede essa conferência)."""
        origem = request.headers.get("Origin")
        if not origem:
            return True
        if com_login:
            return origem.rstrip("/") == do_login.configuracao().endereco
        return origem.startswith(("http://localhost", "http://127.0.0.1"))

    @servidor.route(ENDERECO, methods=["GET", "POST", "DELETE"])
    def conector_mcp() -> Response:
        try:
            if not origem_aceita():
                return _json({"error": "origem não aceita"}, 403)
            if request.method != "POST":
                # Sem sessão e sem eventos do servidor: só POST.
                return Response(status=405, headers={"Allow": "POST"})
            try:
                quem = quem_chama()
            except Recusa as recusa:
                # Sem token é o começo normal do login da IA: não conta como recusa.
                if recusa.erro:
                    login.registrar_acesso("ia_recusada", recusa.erro)
                if recusa.status != 401:
                    return _json({"error": recusa.erro, "error_description": recusa.descricao}, recusa.status)
                return nao_autorizado(recusa.erro or None, recusa.descricao)
        except login.FalhaDoLogin as erro:
            registro.warning("Conector de IA: %s", erro)
            return _json({"error": "temporarily_unavailable", "error_description": "O login do Visor não está respondendo agora."}, 503)
        try:
            mensagem = json.loads(request.get_data(as_text=True))
        except ValueError:
            return _json(_erro(None, -32700, "o corpo não é JSON"), 400)
        if isinstance(mensagem, list):
            return _json(_erro(None, -32600, "lote de pedidos não é aceito: mande um por vez"), 400)
        resposta = responder(mensagem, quem, limite, chaves.agora(), programa_da_sessao(request.headers.get(CABECALHO_DA_SESSAO)))
        if resposta is None:
            return Response(status=202)
        if isinstance(mensagem, dict) and mensagem.get("method") == "initialize" and "result" in resposta:
            parametros = mensagem.get("params")
            cliente = parametros.get("clientInfo") if isinstance(parametros, dict) else None
            return _json(resposta, cabecalhos={CABECALHO_DA_SESSAO: sessao_para(cliente.get("name") if isinstance(cliente, dict) else None)})
        return _json(resposta)

    def com_a_configuracao(montar: Callable[[Conector, login.Configuracao], Response]) -> Response:
        if not com_login:
            return _json({"error": "sem login nesta máquina: o conector abre sem token"}, 404)
        try:
            conector, config = leitor.conector(), do_login.configuracao()
        except login.FalhaDoLogin as erro:
            registro.warning("Conector de IA: %s", erro)
            return _json({"error": "temporarily_unavailable"}, 503)
        return montar(conector, config)

    def metadados_do_recurso() -> Response:
        return com_a_configuracao(
            lambda _conector, config: _json(
                {
                    "resource": f"{config.endereco}{ENDERECO}",
                    "authorization_servers": [config.endereco],
                    "scopes_supported": list(_conector.escopos),
                    "bearer_methods_supported": ["header"],
                    "resource_name": "Visor Maria",
                }
            )
        )

    def metadados_da_autorizacao() -> Response:
        """O servidor de autorização, anunciado pelo Visor e apontando para o Cognito: o Cognito não publica
        estes metadados (RFC 8414) nem aceita registro de cliente, que as IAs procuram antes do login."""
        return com_a_configuracao(
            lambda _conector, config: _json(
                {
                    "issuer": config.endereco,
                    "authorization_endpoint": f"https://{config.dominio}/oauth2/authorize",
                    "token_endpoint": f"https://{config.dominio}/oauth2/token",
                    "revocation_endpoint": f"https://{config.dominio}/oauth2/revoke",
                    "registration_endpoint": f"{config.endereco}{REGISTRO}",
                    "response_types_supported": ["code"],
                    "grant_types_supported": ["authorization_code", "refresh_token"],
                    "code_challenge_methods_supported": ["S256"],
                    "token_endpoint_auth_methods_supported": ["none"],
                    "scopes_supported": list(_conector.escopos),
                }
            )
        )

    def registrar_cliente() -> Response:
        """O registro de cliente (RFC 7591) devolve sempre o mesmo cliente das IAs, criado no Cognito pelo
        Terraform: nada é criado aqui. Só aceita os endereços de volta que esse cliente já tem."""

        def montar(conector: Conector, _config: login.Configuracao) -> Response:
            pedido = request.get_json(silent=True)
            pedidos = pedido.get("redirect_uris") if isinstance(pedido, dict) else None
            if not isinstance(pedidos, list) or not pedidos or not all(isinstance(r, str) for r in pedidos):
                return _json({"error": "invalid_client_metadata", "error_description": "falta redirect_uris"}, 400)
            fora = [r for r in pedidos if r not in conector.retornos]
            if fora:
                login.registrar_acesso("ia_recusada", "retorno_fora_da_lista")
                return _json(
                    {
                        "error": "invalid_redirect_uri",
                        "error_description": "Endereço de volta não aceito. No Claude Code, use o plugin do Visor, que fixa a porta; aceitos: "
                        + ", ".join(conector.retornos),
                    },
                    400,
                )
            nome = pedido.get("client_name") if isinstance(pedido, dict) else None
            return _json(
                {
                    "client_id": conector.cliente,
                    "client_name": nome if isinstance(nome, str) else "IA",
                    "redirect_uris": pedidos,
                    "grant_types": ["authorization_code", "refresh_token"],
                    "response_types": ["code"],
                    "token_endpoint_auth_method": "none",
                    "scope": " ".join(conector.escopos),
                },
                201,
            )

        return com_a_configuracao(montar)

    servidor.add_url_rule(METADADOS, "metadados_do_conector", metadados_do_recurso)
    servidor.add_url_rule(METADADOS + ENDERECO, "metadados_do_conector_mcp", metadados_do_recurso)
    servidor.add_url_rule(AUTORIZACAO, "autorizacao_do_conector", metadados_da_autorizacao)
    servidor.add_url_rule(REGISTRO, "registro_do_conector", registrar_cliente, methods=["POST"])
    registro.info("Conector de IA ligado em %s (%s).", ENDERECO, "com login" if com_login else "sem login, só na máquina")
    return com_login
