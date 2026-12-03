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
o resultado e o papel, nunca quem chamou (decisão de 30/11).

Rodando na máquina, sem login (PAINEL_LOGIN desligado), o conector abre sem token e com o papel
de PAINEL_CONECTOR_PAPEL (Técnica, sem a variável): é para testar com um cliente MCP local.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from flask import Flask, Response, request

from painel import ferramentas_ia, login
from painel.ferramentas_ia import GESTAO, NOME_DO_PAPEL, TECNICA, ArgumentoInvalido, SemLeitura

registro = logging.getLogger(__name__)

ENDERECO = "/mcp"
METADADOS = "/.well-known/oauth-protected-resource"
AUTORIZACAO = "/.well-known/oauth-authorization-server"
REGISTRO = "/mcp/registrar"
# O caminho dos metadados com o do recurso no fim (RFC 9728) e sem ele: os clientes procuram os dois.
# Todas ficam fora do login por sessão das telas (login.ROTAS_LIVRES): o conector confere o token dele.
ROTAS = frozenset({ENDERECO, METADADOS, METADADOS + ENDERECO, AUTORIZACAO, REGISTRO})

PARAMETRO_DO_CONECTOR = "/visor-maria/conector-ia"  # {"emissor": "https://cognito-idp...", "cliente": "...", "retornos": ["..."]}
PARAMETRO_DA_TECNICA = "/visor-maria/emails-tecnica"
VARIAVEL_DO_PARAMETRO = {PARAMETRO_DO_CONECTOR: "PAINEL_CONECTOR_IA", PARAMETRO_DA_TECNICA: "PAINEL_EMAILS_TECNICA"}
VARIAVEL_DO_PAPEL_LOCAL = "PAINEL_CONECTOR_PAPEL"

LIMITE_POR_MINUTO = 30
GUARDAR_O_TOKEN_S = 60  # o token conferido no Cognito vale este tempo sem conferir de novo
ESCOPOS = ("openid", "email")
# As versões do MCP que este servidor fala; a primeira é a que ele propõe.
VERSOES = ("2025-06-18", "2025-03-26", "2024-11-05", "2025-11-25")
VERSAO_DO_SERVIDOR = "0.1.0"
INSTRUCOES = (
    "Dados do Visor Maria, da Defensoria Pública do Rio de Janeiro: só números agregados, sem texto de conversa nem dado de pessoa. "
    "Responda só com os números que as ferramentas devolvem; quando uma ferramenta diz que não tem leitura, diga isso e não estime. "
    "Cite o período e a fonte de cada número."
)


@dataclass(frozen=True)
class Conector:
    """O parâmetro /visor-maria/conector-ia, escrito pelo Terraform (infra/painel/conector_ia.tf)."""

    emissor: str  # https://cognito-idp.<região>.amazonaws.com/<id do grupo de usuários>
    cliente: str  # o cliente do Cognito das IAs (público, sem segredo, com PKCE)
    retornos: tuple[str, ...]  # os endereços de volta que esse cliente aceita (os do Claude)


@dataclass(frozen=True)
class Quem:
    """Quem chama: a chave do limite (o resumo do e-mail, nunca o e-mail) e o papel."""

    chave: str
    papel: str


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
                    conector = Conector(str(dados["emissor"]).rstrip("/"), str(dados["cliente"]).strip(), tuple(str(r) for r in retornos if str(r).strip()))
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


def lista_de_ferramentas() -> list[dict[str, Any]]:
    return [
        {
            "name": f.nome,
            "title": f.titulo,
            "description": ferramentas_ia.descricao_completa(f),
            "inputSchema": ferramentas_ia.esquema(f.periodo_padrao),
            "annotations": {"title": f.titulo, "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        }
        for f in ferramentas_ia.FERRAMENTAS.values()
    ]


def chamar(nome: str, argumentos: Any, quem: Quem, limite: Limite) -> tuple[dict[str, Any], str]:
    """O resultado de tools/call e como terminou, para o log: ok, sem_leitura, argumento, recusada_papel, limite ou erro."""
    f = ferramentas_ia.FERRAMENTAS[nome]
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
        pedido = ferramentas_ia.pedido(argumentos, f.periodo_padrao)
        dados = f.executar(pedido)
    except ArgumentoInvalido as erro:
        return _texto(f"Argumento inválido: {erro}", True), "argumento"
    except SemLeitura as erro:
        return _texto(f"Sem leitura agora ({erro}). Não há número para responder; não estime.", True), "sem_leitura"
    except Exception as erro:  # noqa: BLE001  (a IA recebe o aviso; o log, só o tipo do erro)
        registro.warning("Conector de IA: %s falhou com %s", nome, type(erro).__name__)
        return _texto("Erro ao ler os dados desta ferramenta. Tente de novo em alguns minutos.", True), "erro"
    return _texto(json.dumps(dados, ensure_ascii=False, indent=1), False, dados), "ok"


def responder(mensagem: Any, quem: Quem, limite: Limite) -> dict[str, Any] | None:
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
        return _resposta(id_, {"tools": lista_de_ferramentas()})
    if metodo == "tools/call":
        nome = parametros.get("name")
        if nome not in ferramentas_ia.FERRAMENTAS:
            return _erro(id_, -32602, f"ferramenta desconhecida: {nome}")
        resultado, como = chamar(str(nome), parametros.get("arguments"), quem, limite)
        login.registrar_acesso("ia_chamada", f"{nome}:{como}:{quem.papel}")
        return _resposta(id_, resultado)
    return _erro(id_, -32601, f"método não existe: {metodo}")


# ── Instalação no servidor Flask ─────────────────────────────────────────────


def _json(dados: Any, status: int = 200, cabecalhos: dict[str, str] | None = None) -> Response:
    return Response(json.dumps(dados, ensure_ascii=False), status=status, content_type="application/json; charset=utf-8", headers=cabecalhos or {})


def _resumo(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def instalar(servidor: Flask, modo: str | None = None, fontes: login.Fontes | None = None, relogio: Callable[[], float] | None = None) -> bool:
    """Liga `/mcp` no servidor. Com o login do Cognito, exige o token; sem login, abre para testar na máquina. Devolve se exige token."""
    modo = modo if modo is not None else login.modo_do_login()
    com_login = modo == "cognito"
    fontes = fontes or login.FONTES_REAIS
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
        desafio = f'Bearer resource_metadata="{metadados()}", scope="{" ".join(ESCOPOS)}"'
        if erro:
            desafio += f', error="{erro}", error_description="{descricao}"'
        return _json(
            {"error": erro or "unauthorized", "error_description": descricao or "Entre com a conta Google do Visor."}, 401, {"WWW-Authenticate": desafio}
        )

    def quem_chama() -> Quem:
        if not com_login:
            papel = os.environ.get(VARIAVEL_DO_PAPEL_LOCAL, TECNICA).strip().lower()
            return Quem("local", papel if papel in (GESTAO, TECNICA) else TECNICA)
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
            quem = Quem(_resumo(email), TECNICA if email in leitor.tecnica() else GESTAO)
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
        resposta = responder(mensagem, quem, limite)
        if resposta is None:
            return Response(status=202)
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
                    "scopes_supported": list(ESCOPOS),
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
                    "scopes_supported": list(ESCOPOS),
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
                    "scope": " ".join(ESCOPOS),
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
