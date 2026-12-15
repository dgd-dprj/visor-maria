"""O conector de IA (MCP em /mcp): protocolo, login pelo token, papéis, limite, registro e privacidade."""

from __future__ import annotations

import base64
import json
import logging
import re
import time
from pathlib import Path
from typing import Any

import pytest
from flask import Flask
from flask.testing import FlaskClient

from painel import conector_ia, ferramentas_ia, login

DESENHO = {
    "resumo_do_dia": "gestao",
    "resultados_dos_fluxos": "gestao",
    "motivos_do_atendimento_humano": "gestao",
    "custos": "gestao",
    "historico_dos_fluxos": "tecnica",
    "credencial_do_verde": "tecnica",
    "o_que_esta_no_ar": "tecnica",
    "alertas_ativos": "tecnica",
    "erros_da_ia": "tecnica",
    "publicacoes": "tecnica",
    "mudancas_e_acessos": "tecnica",
    "alarmes_da_infra": "tecnica",
    "avisos_enviados": "tecnica",
    "prazos": "tecnica",
}
# As 14 do desenho e o guia do Visor (04/12), que tem argumentos próprios e é da Gestão.
TODAS = {**DESENHO, "guia_do_visor": "gestao"}


def _rpc(cliente: FlaskClient, metodo: str, params: dict[str, Any] | None = None, id_: int | None = 1, **extra: Any) -> Any:
    corpo: dict[str, Any] = {"jsonrpc": "2.0", "method": metodo}
    if id_ is not None:
        corpo["id"] = id_
    if params is not None:
        corpo["params"] = params
    return cliente.post("/mcp", json=corpo, **extra)


def _chamar(cliente: FlaskClient, nome: str, argumentos: dict[str, Any] | None = None, **extra: Any) -> dict[str, Any]:
    resposta = _rpc(cliente, "tools/call", {"name": nome, "arguments": argumentos or {}}, **extra)
    assert resposta.status_code == 200, resposta.get_data(as_text=True)
    corpo = resposta.get_json()
    assert "result" in corpo, corpo
    resultado: dict[str, Any] = corpo["result"]
    return resultado


@pytest.fixture
def local(monkeypatch: pytest.MonkeyPatch) -> FlaskClient:
    """O conector como roda na máquina: sem login, papel Técnica."""
    monkeypatch.delenv(conector_ia.VARIAVEL_DO_PAPEL_LOCAL, raising=False)
    servidor = Flask("teste")
    servidor.config["chaves"] = conector_ia.Desligadas()
    assert conector_ia.instalar(servidor, modo="desligado", chaves=servidor.config["chaves"]) is False
    return servidor.test_client()


# ── O protocolo ──────────────────────────────────────────────────────────────


def test_initialize_devolve_a_versao_pedida_ou_a_do_servidor(local: FlaskClient) -> None:
    pedida = _rpc(local, "initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}).get_json()
    assert pedida["result"]["protocolVersion"] == "2025-03-26"
    assert pedida["result"]["capabilities"] == {"tools": {"listChanged": False}}
    assert pedida["result"]["serverInfo"]["name"] == "visor-maria"
    estranha = _rpc(local, "initialize", {"protocolVersion": "1999-01-01"}).get_json()
    assert estranha["result"]["protocolVersion"] == conector_ia.VERSOES[0]


def test_as_instrucoes_pedem_tabela_grafico_e_diagrama_sem_inventar(local: FlaskClient) -> None:
    """Pedido de 04/12: a IA pode responder com tabela, gráfico e diagrama, nas cores do Visor, sem ponto inventado."""
    instrucoes = _rpc(local, "initialize", {"protocolVersion": "2025-06-18"}).get_json()["result"]["instructions"]
    for trecho in ("tabela", "gráfico", "diagrama", "Mermaid", "#114e2f", "#9b8748", "#ccc692", "nunca zero nem estimado", "não estime"):
        assert trecho in instrucoes, trecho


def test_notificacao_volta_202_sem_corpo(local: FlaskClient) -> None:
    resposta = _rpc(local, "notifications/initialized", id_=None)
    assert resposta.status_code == 202
    assert resposta.get_data() == b""


def test_ping_metodo_desconhecido_e_pedidos_tortos(local: FlaskClient) -> None:
    assert _rpc(local, "ping").get_json()["result"] == {}
    assert _rpc(local, "resources/list").get_json()["error"]["code"] == -32601
    assert _rpc(local, "tools/call", {"name": "apagar_tudo"}).get_json()["error"]["code"] == -32602
    assert local.post("/mcp", data="{não é json", content_type="application/json").status_code == 400
    lote = local.post("/mcp", json=[{"jsonrpc": "2.0", "id": 1, "method": "ping"}])
    assert lote.status_code == 400
    assert local.post("/mcp", json={"jsonrpc": "1.0", "id": 1, "method": "ping"}).get_json()["error"]["code"] == -32600


def test_so_post(local: FlaskClient) -> None:
    for metodo in (local.get, local.delete):
        resposta = metodo("/mcp")
        assert resposta.status_code == 405
        assert resposta.headers["Allow"] == "POST"


def test_origem_de_outro_site_e_recusada(local: FlaskClient) -> None:
    assert _rpc(local, "ping", headers={"Origin": "https://site-estranho.example"}).status_code == 403
    assert _rpc(local, "ping", headers={"Origin": "http://localhost:8050"}).status_code == 200


def test_as_14_ferramentas_do_desenho_so_leem(local: FlaskClient) -> None:
    ferramentas = _rpc(local, "tools/list").get_json()["result"]["tools"]
    assert {f["name"]: ferramentas_ia.FERRAMENTAS[f["name"]].papel for f in ferramentas} == TODAS
    for f in ferramentas:
        assert f["annotations"]["readOnlyHint"] is True
        assert f["annotations"]["destructiveHint"] is False
        argumentos = {"tela", "nivel", "termo"} if f["name"] == "guia_do_visor" else {"aplicacao", "ambiente", "periodo", "dia", "mes"}
        assert set(f["inputSchema"]["properties"]) == argumentos
        assert ("Papel mínimo: Técnica" in f["description"]) == (TODAS[f["name"]] == "tecnica")


# ── As ferramentas, nos três cenários da fonte simulada ──────────────────────

# Nada que identifique uma pessoa ou uma conversa: CPF, telefone, identificador de conversa ou e-mail.
PROIBIDO = re.compile(r"\d{3}\.?\d{3}\.?\d{3}-?\d{2}|\+?55\s?\(?\d{2}\)?\s?9?\d{4}-?\d{4}|chat_?id|telefone|cpf|@[a-z0-9-]+\.[a-z]", re.IGNORECASE)


@pytest.mark.parametrize("nome", list(DESENHO))
def test_cada_ferramenta_responde_sem_dado_de_pessoa(local: FlaskClient, cenario: str, nome: str) -> None:
    resultado = _chamar(local, nome, {"periodo": "30dias"} if nome != "custos" else {})
    texto = resultado["content"][0]["text"]
    assert not PROIBIDO.search(texto), texto
    if cenario == "falha":
        # A fonte não responde: a ferramenta diz isso e não devolve número nenhum.
        if resultado["isError"]:
            assert texto.startswith("Sem leitura agora"), texto
            assert "structuredContent" not in resultado
        return
    assert resultado["isError"] is False, texto
    dados = resultado["structuredContent"]
    assert json.loads(texto) == dados
    assert dados["aplicacao"] == "Maria"
    assert dados["fontes"] and all(f["de_onde"] for f in dados["fontes"])


def test_argumento_errado_vira_erro_da_ferramenta(local: FlaskClient) -> None:
    for argumentos, trecho in (
        ({"aplicacao": "email"}, "só a Maria"),
        ({"ambiente": "teste"}, "producao ou release"),
        ({"periodo": "ano"}, "periodo"),
        ({"periodo": "data"}, "precisa de 'dia'"),
        ({"periodo": "data", "dia": "03/12/2026"}, "AAAA-MM-DD"),
        ({"chat_id": "x"}, "desconhecido"),
    ):
        resultado = _chamar(local, "resumo_do_dia", argumentos)
        assert resultado["isError"] is True
        assert trecho in resultado["content"][0]["text"], resultado


def test_periodo_alem_dos_30_dias_nao_inventa(local: FlaskClient) -> None:
    from datetime import date, timedelta

    velho = (date.today() - timedelta(days=60)).isoformat()
    dados = _chamar(local, "resumo_do_dia", {"periodo": "data", "dia": velho})["structuredContent"]
    assert dados["conversas"] == 0
    assert "30 dias" in dados["observacao"]


# ── Papéis, limite e registro ────────────────────────────────────────────────


def test_o_programa_volta_na_sessao_e_vai_para_o_registro(local: FlaskClient, caplog: pytest.LogCaptureFixture) -> None:
    inicio = _rpc(local, "initialize", {"protocolVersion": "2025-06-18", "clientInfo": {"name": "claude-code", "version": "2.1"}})
    sessao = inicio.headers[conector_ia.CABECALHO_DA_SESSAO]
    assert sessao.startswith("claude-code.")
    with caplog.at_level(logging.WARNING):
        _chamar(local, "resumo_do_dia", headers={conector_ia.CABECALHO_DA_SESSAO: sessao})
        _chamar(local, "resumo_do_dia")
    assert "detalhe=resumo_do_dia:ok:tecnica:claude-code" in caplog.text
    assert "detalhe=resumo_do_dia:ok:tecnica:desconhecido" in caplog.text


@pytest.mark.parametrize(
    ("nome", "programa"),
    [("Claude Code", "claude-code"), ("claude-ai", "claude-ai"), ("a:b x=1\n", "ab-x1"), (None, "desconhecido"), ("", "desconhecido"), ("x" * 99, "x" * 40)],
)
def test_o_programa_so_tem_letras_numeros_e_hifen(nome: Any, programa: str) -> None:
    assert conector_ia.programa(nome) == programa
    assert conector_ia.programa_da_sessao(conector_ia.sessao_para(nome)) == programa


def test_ferramenta_desligada_some_da_lista_e_e_recusada(local: FlaskClient, caplog: pytest.LogCaptureFixture) -> None:
    chaves: conector_ia.Desligadas = local.application.config["chaves"]
    chaves.mudar("custos", ligada=False)
    nomes = {f["name"] for f in _rpc(local, "tools/list").get_json()["result"]["tools"]}
    assert "custos" not in nomes and len(nomes) == len(TODAS) - 1
    with caplog.at_level(logging.WARNING):
        recusada = _chamar(local, "custos")
    assert recusada["isError"] is True and "desligou" in recusada["content"][0]["text"]
    assert "detalhe=custos:desligada:tecnica" in caplog.text
    chaves.mudar("custos", ligada=True)
    assert len(_rpc(local, "tools/list").get_json()["result"]["tools"]) == len(TODAS)


class Parametro:
    """O parâmetro das desligadas, falso: o que foi gravado e se a AWS responde."""

    def __init__(self, valor: str | None = None) -> None:
        self.valor, self.leituras, self.falha_ao_ler, self.falha_ao_gravar = valor, 0, False, False

    def ler(self) -> str | None:
        self.leituras += 1
        if self.falha_ao_ler:
            raise RuntimeError("sem rede")
        return self.valor

    def gravar(self, valor: str) -> None:
        if self.falha_ao_gravar:
            raise PermissionError("AccessDenied")
        self.valor = valor


def test_desligadas_no_parametro() -> None:
    relogio = [0.0]
    parametro = Parametro()
    chaves = conector_ia.Desligadas(parametro.ler, parametro.gravar, lambda: relogio[0])
    assert chaves.agora() == frozenset()  # sem o parâmetro (antes do apply): todas ligadas
    chaves.mudar("prazos", ligada=False)
    assert json.loads(parametro.valor or "") == ["prazos"]
    # O outro processo do gunicorn muda o parâmetro: este vê em até 15 segundos.
    parametro.valor = json.dumps(["prazos", "custos", "apagar_tudo"])
    assert chaves.agora() == {"prazos"}
    relogio[0] += conector_ia.RELER_AS_DESLIGADAS_S
    assert chaves.agora() == {"prazos", "custos"}  # nome desconhecido não entra
    # Sem leitura, fica a última lista.
    parametro.falha_ao_ler = True
    relogio[0] += conector_ia.RELER_AS_DESLIGADAS_S
    assert chaves.agora() == {"prazos", "custos"}
    parametro.falha_ao_ler = False
    # Sem permissão de gravar (antes do apply): a mudança não vale.
    parametro.falha_ao_gravar = True
    with pytest.raises(conector_ia.FalhaAoGravar):
        chaves.mudar("custos", ligada=True)
    assert chaves.agora() == {"prazos", "custos"}
    with pytest.raises(ValueError):
        chaves.mudar("apagar_tudo", ligada=False)


def test_o_papel_da_tela_sem_login(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PAINEL_LOGIN", raising=False)
    monkeypatch.setenv(conector_ia.VARIAVEL_DO_PAPEL_LOCAL, "gestao")
    assert conector_ia.papel_de(None) == "gestao"
    monkeypatch.delenv(conector_ia.VARIAVEL_DO_PAPEL_LOCAL)
    assert conector_ia.papel_de(None) == "tecnica"


def test_limite_de_30_por_minuto() -> None:
    relogio = [1000.0]
    limite = conector_ia.Limite(relogio=lambda: relogio[0])
    assert all(limite.cabe("a") for _ in range(30))
    assert not limite.cabe("a")
    assert limite.cabe("b")  # por pessoa
    relogio[0] += 60
    assert limite.cabe("a")


def test_limite_chega_a_ia_como_erro_da_ferramenta(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    limite = conector_ia.Limite(por_minuto=1)
    quem = conector_ia.Quem("x", "tecnica")
    assert conector_ia.chamar("o_que_esta_no_ar", {}, quem, limite)[1] in ("ok", "sem_leitura")
    resultado, como = conector_ia.chamar("o_que_esta_no_ar", {}, quem, limite)
    assert como == "limite"
    assert resultado["isError"] is True


# ── Com o login do Cognito ───────────────────────────────────────────────────

EMISSOR = "https://cognito-idp.us-east-1.amazonaws.com/us-east-1_TESTE"
ENDERECO = "https://visor.example"
RETORNOS = ["https://claude.ai/api/mcp/auth_callback", "http://localhost:47821/callback"]


def _token(**carga: Any) -> str:
    base = {"token_use": "access", "iss": EMISSOR, "client_id": "cliente-ia", "exp": time.time() + 3600, "sub": "s"}
    base.update(carga)

    def parte(d: dict[str, Any]) -> str:
        return base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()

    return f"{parte({'alg': 'RS256'})}.{parte(base)}.assinatura"


class Cognito:
    """As fontes falsas: parâmetros e um userInfo que aceita só os tokens conhecidos."""

    def __init__(self) -> None:
        self.parametros = {
            login.PARAMETRO_DA_CONFIGURACAO: json.dumps({"dominio": "auth.example", "cliente": "cliente-visor", "endereco": ENDERECO}),
            login.PARAMETRO_DOS_EMAILS: "gestora@example.org, tecnica@example.org",
            conector_ia.PARAMETRO_DO_CONECTOR: json.dumps({"emissor": EMISSOR, "cliente": "cliente-ia", "retornos": RETORNOS}),
            conector_ia.PARAMETRO_DA_TECNICA: "tecnica@example.org",
        }
        self.usuarios: dict[str, dict[str, object]] = {}
        self.consultas = 0

    def ler_parametro(self, nome: str) -> str:
        if nome not in self.parametros:
            raise login.FalhaDoLogin(f"sem {nome}")
        return self.parametros[nome]

    def ler_usuario(self, _config: login.Configuracao, token: str) -> dict[str, object]:
        self.consultas += 1
        if token not in self.usuarios:
            raise login.FalhaDoLogin("o Cognito recusou")
        return self.usuarios[token]

    def fontes(self) -> login.Fontes:
        return login.Fontes(self.ler_parametro, lambda *_: "", self.ler_usuario)

    def token_de(self, email: str, nome: str | None = None, **carga: Any) -> str:
        token = _token(sub=email, **carga)
        self.usuarios[token] = {"email": email, "email_verified": "true", **({"name": nome} if nome is not None else {})}
        return token


@pytest.fixture
def cognito(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[FlaskClient, Cognito]:
    for variavel in conector_ia.VARIAVEL_DO_PARAMETRO.values():
        monkeypatch.delenv(variavel, raising=False)
    falso = Cognito()
    servidor = Flask("teste")
    # Com o login das telas ligado junto: o /mcp não pode cair no pedido de sessão dele.
    assert login.instalar(servidor, modo="cognito", fontes=falso.fontes(), pasta_da_chave=tmp_path)
    assert conector_ia.instalar(servidor, modo="cognito", fontes=falso.fontes(), chaves=conector_ia.Desligadas()) is True
    return servidor.test_client(), falso


def _bearer(token: str) -> dict[str, Any]:
    return {"headers": {"Authorization": f"Bearer {token}"}}


def test_sem_token_aponta_os_metadados(cognito: tuple[FlaskClient, Cognito]) -> None:
    cliente, _ = cognito
    resposta = _rpc(cliente, "initialize", {})
    assert resposta.status_code == 401
    desafio = resposta.headers["WWW-Authenticate"]
    assert f'resource_metadata="{ENDERECO}/.well-known/oauth-protected-resource/mcp"' in desafio
    # Sem "escopos" no parâmetro (antes do apply de 04/12): só openid e email, como o Cognito aceitava.
    assert 'scope="openid email"' in desafio
    for caminho in ("/.well-known/oauth-protected-resource/mcp", "/.well-known/oauth-protected-resource"):
        metadados = cliente.get(caminho).get_json()
        assert metadados["resource"] == f"{ENDERECO}/mcp"
        assert metadados["authorization_servers"] == [ENDERECO]
        assert metadados["scopes_supported"] == ["openid", "email"]


@pytest.mark.parametrize(
    ("no_parametro", "anunciados"),
    [
        (["email", "openid", "profile"], "openid email profile"),
        (["openid", "email"], "openid email"),
        (["profile"], "openid email"),  # sem openid e email: o parâmetro está errado, fica o de antes
        (["openid", "email", "phone", "aws.cognito.signin.user.admin"], "openid email"),  # só os que o Visor conhece
    ],
)
def test_os_escopos_vem_do_parametro(tmp_path: Path, no_parametro: list[str], anunciados: str) -> None:
    falso = Cognito()
    falso.parametros[conector_ia.PARAMETRO_DO_CONECTOR] = json.dumps(
        {"emissor": EMISSOR, "cliente": "cliente-ia", "retornos": RETORNOS, "escopos": no_parametro}
    )
    servidor = Flask("teste")
    conector_ia.instalar(servidor, modo="cognito", fontes=falso.fontes(), chaves=conector_ia.Desligadas())
    cliente = servidor.test_client()
    assert f'scope="{anunciados}"' in _rpc(cliente, "initialize", {}).headers["WWW-Authenticate"]
    assert cliente.get("/.well-known/oauth-authorization-server").get_json()["scopes_supported"] == anunciados.split()
    registro = cliente.post("/mcp/registrar", json={"redirect_uris": RETORNOS[:1]}).get_json()
    assert registro["scope"] == anunciados


@pytest.mark.parametrize(
    "carga",
    [{"client_id": "cliente-de-outro-app"}, {"iss": "https://outro-emissor"}, {"token_use": "id"}, {"exp": 10}, {"aud": "https://outro.example/mcp"}],
    ids=["outro cliente", "outro emissor", "token de identidade", "vencido", "outro recurso"],
)
def test_token_que_nao_e_da_ia_nao_entra(cognito: tuple[FlaskClient, Cognito], carga: dict[str, Any]) -> None:
    cliente, falso = cognito
    resposta = _rpc(cliente, "tools/list", **_bearer(falso.token_de("tecnica@example.org", **carga)))
    assert resposta.status_code == 401
    assert 'error="invalid_token"' in resposta.headers["WWW-Authenticate"]
    assert falso.consultas == 0  # recusado antes de perguntar ao Cognito


def test_token_que_o_cognito_recusa_nao_entra(cognito: tuple[FlaskClient, Cognito]) -> None:
    cliente, _ = cognito
    resposta = _rpc(cliente, "tools/list", **_bearer(_token()))
    assert resposta.status_code == 401
    assert _rpc(cliente, "tools/list", **_bearer("nada-de-jwt")).status_code == 401


def test_fora_da_lista_nao_entra(cognito: tuple[FlaskClient, Cognito], caplog: pytest.LogCaptureFixture) -> None:
    cliente, falso = cognito
    with caplog.at_level(logging.WARNING):
        resposta = _rpc(cliente, "tools/list", **_bearer(falso.token_de("alguem@example.org")))
    assert resposta.status_code == 403
    assert "alguem@example.org" not in caplog.text
    assert "evento=ia_recusada detalhe=access_denied" in caplog.text


def test_o_papel_vem_da_lista_da_tecnica(cognito: tuple[FlaskClient, Cognito], caplog: pytest.LogCaptureFixture) -> None:
    cliente, falso = cognito
    gestora, tecnica = falso.token_de("gestora@example.org"), falso.token_de("tecnica@example.org", nome="Pessoa: Técnica\n Um")
    with caplog.at_level(logging.WARNING):
        assert _chamar(cliente, "alertas_ativos", **_bearer(gestora))["isError"] is True
        assert _chamar(cliente, "resumo_do_dia", **_bearer(gestora))["isError"] is False
        assert _chamar(cliente, "alertas_ativos", **_bearer(tecnica))["isError"] is False
    # Desde 04/12 o registro diz quem chamou, para a tela Conectores de IA mostrar o email.
    assert "alertas_ativos:recusada_papel:gestao:desconhecido:gestora@example.org" in caplog.text
    # O nome vai por último, sem ":" nem quebra de linha (o escopo profile traz o nome da conta Google).
    assert "alertas_ativos:ok:tecnica:desconhecido:tecnica@example.org:Pessoa Técnica Um\n" in caplog.text


def test_email_estranho_nao_entra_no_registro(caplog: pytest.LogCaptureFixture) -> None:
    quem = conector_ia.Quem("chave", ferramentas_ia.TECNICA, "a:b@example.org")
    pedido = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "custos", "arguments": {}}}
    with caplog.at_level(logging.WARNING):
        conector_ia.responder(pedido, quem, conector_ia.Limite(), frozenset({"custos"}), "claude-code")
    assert "detalhe=custos:desligada:tecnica:claude-code\n" in caplog.text + "\n"
    assert "a:b@example.org" not in caplog.text  # com ":" quebraria os campos da linha


def test_token_com_a_audiencia_do_visor_entra(cognito: tuple[FlaskClient, Cognito]) -> None:
    cliente, falso = cognito
    token = falso.token_de("gestora@example.org", aud=f"{ENDERECO}/mcp")
    assert _rpc(cliente, "ping", **_bearer(token)).status_code == 200


def test_token_conferido_fica_guardado_um_minuto(cognito: tuple[FlaskClient, Cognito]) -> None:
    cliente, falso = cognito
    token = falso.token_de("gestora@example.org")
    for _ in range(3):
        assert _rpc(cliente, "ping", **_bearer(token)).status_code == 200
    assert falso.consultas == 1


def test_sem_a_configuracao_do_conector_fecha(cognito: tuple[FlaskClient, Cognito]) -> None:
    cliente, falso = cognito
    del falso.parametros[conector_ia.PARAMETRO_DO_CONECTOR]
    assert _rpc(cliente, "ping", **_bearer(falso.token_de("gestora@example.org"))).status_code == 503
    assert cliente.get("/.well-known/oauth-protected-resource").status_code == 503


def test_origem_do_proprio_visor_passa(cognito: tuple[FlaskClient, Cognito]) -> None:
    cliente, falso = cognito
    token = falso.token_de("gestora@example.org")
    assert _rpc(cliente, "ping", headers={"Authorization": f"Bearer {token}", "Origin": ENDERECO}).status_code == 200
    assert _rpc(cliente, "ping", headers={"Authorization": f"Bearer {token}", "Origin": "https://outro.example"}).status_code == 403


def test_metadados_da_autorizacao_apontam_o_cognito(cognito: tuple[FlaskClient, Cognito]) -> None:
    cliente, _ = cognito
    dados = cliente.get("/.well-known/oauth-authorization-server").get_json()
    assert dados["issuer"] == ENDERECO
    assert dados["authorization_endpoint"] == "https://auth.example/oauth2/authorize"
    assert dados["token_endpoint"] == "https://auth.example/oauth2/token"
    assert dados["registration_endpoint"] == f"{ENDERECO}/mcp/registrar"
    assert dados["code_challenge_methods_supported"] == ["S256"]
    assert dados["token_endpoint_auth_methods_supported"] == ["none"]


def test_registro_devolve_o_cliente_das_ias(cognito: tuple[FlaskClient, Cognito]) -> None:
    cliente, _ = cognito
    for retorno in RETORNOS:
        resposta = cliente.post("/mcp/registrar", json={"client_name": "Claude", "redirect_uris": [retorno]})
        assert resposta.status_code == 201
        assert resposta.get_json()["client_id"] == "cliente-ia"
        assert resposta.get_json()["token_endpoint_auth_method"] == "none"
    # A porta sorteada do Claude Code sem o plugin não está no cliente do Cognito: a resposta diz o que fazer.
    sorteada = cliente.post("/mcp/registrar", json={"redirect_uris": ["http://localhost:51234/callback"]})
    assert sorteada.status_code == 400
    assert "plugin" in sorteada.get_json()["error_description"]
    assert cliente.post("/mcp/registrar", json={}).status_code == 400


def test_as_rotas_do_conector_nao_pedem_a_sessao_das_telas() -> None:
    assert conector_ia.ROTAS <= login.ROTAS_LIVRES


def test_sem_login_nao_ha_metadados(local: FlaskClient) -> None:
    assert local.get("/.well-known/oauth-protected-resource").status_code == 404
    assert local.get("/.well-known/oauth-authorization-server").status_code == 404


def test_carga_do_token() -> None:
    assert conector_ia.carga_do_token(_token(client_id="abc"))["client_id"] == "abc"
    with pytest.raises(ValueError):
        conector_ia.carga_do_token("a.b")


def test_os_numeros_batem_entre_si(local: FlaskClient) -> None:
    resumo = _chamar(local, "resumo_do_dia", {"periodo": "7dias"})["structuredContent"]
    assert resumo["concluidas_na_maria"] + resumo["atendimento_humano"] + resumo["pararam_sem_terminar"] <= resumo["conversas"]
    motivos = _chamar(local, "motivos_do_atendimento_humano", {"periodo": "7dias"})["structuredContent"]
    assert motivos["atendimento_humano"] == resumo["atendimento_humano"]
    historico = _chamar(local, "historico_dos_fluxos", {"periodo": "7dias"})["structuredContent"]
    assert len(historico["dias"]) == 7
    assert sum(d["conversas"] for d in historico["dias"]) == resumo["conversas"]


def test_gestao_nao_chama_ferramenta_da_tecnica(local: FlaskClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    monkeypatch.setenv(conector_ia.VARIAVEL_DO_PAPEL_LOCAL, "gestao")
    with caplog.at_level(logging.WARNING):
        recusada = _chamar(local, "historico_dos_fluxos")
        aceita = _chamar(local, "resumo_do_dia")
    assert recusada["isError"] is True
    assert "papel Técnica" in recusada["content"][0]["text"]
    assert aceita["isError"] is False
    assert "visor_acesso evento=ia_chamada detalhe=historico_dos_fluxos:recusada_papel:gestao" in caplog.text
    assert "visor_acesso evento=ia_chamada detalhe=resumo_do_dia:ok:gestao" in caplog.text
