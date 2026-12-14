"""Login do Visor: conta Google, pelo Amazon Cognito, só para os e-mails da lista.

Ligado com `PAINEL_LOGIN=cognito` (o padrão da imagem Docker). Rodando na máquina, sem
a variável, o painel abre sem login, como antes.

O caminho: `/login` mostra a tela com o botão "Entrar com o Google"; o botão (`/login/google`) manda ao
Cognito, que manda direto ao Google (`identity_provider=Google`);
o Google volta ao Cognito, e o Cognito a `/auth/callback` com um código. O painel troca o
código por um token (PKCE, sem segredo de cliente no painel), pergunta o e-mail ao Cognito
(`/oauth2/userInfo`; desde 14/12 também o nome e a foto da conta Google, para o perfil do topo e o
menu) e só abre se o e-mail estiver em `/visor-maria/emails-com-acesso`, no
Parameter Store. A lista é lida de novo a cada minuto e conferida em toda requisição: tirar
um e-mail dela fecha o painel para aquela pessoa em até um minuto, sem esperar o login vencer.

Fechado por padrão: se a configuração ou a lista não puderem ser lidas, o painel responde 503
e não abre.

O login vale 8 horas contadas da entrada (`DURACAO_DO_LOGIN`), e não da última tela aberta: depois
disso a pessoa entra de novo. Desde 04/12, o e-mail vai ao log só na linha `visor_quem` (entrada
aceita ou recusada, sessão expirada e tela aberta), que só a tela Acessos e mudanças lê, para a
administração. A linha `visor_acesso` continua sem identificar ninguém.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import threading
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from html import escape
from pathlib import Path

from flask import Flask, Response, redirect, request, session
from werkzeug.wrappers import Response as Resposta

from painel.dados.cache import pasta_padrao

registro = logging.getLogger(__name__)
# Os acessos ao Visor, para a tela Acessos e mudanças (decisão de 30/11): só a contagem,
# nunca o nome nem o e-mail de quem entrou ou foi recusado.
MARCA_DO_ACESSO = "visor_acesso"


def registrar_acesso(evento: str, detalhe: str = "") -> None:
    """Uma linha no log do Visor: `visor_acesso evento=entrada_aceita detalhe=`. Sem identificar ninguém.
    Como aviso, e não informação: o Visor não configura o nível do log, e só aviso chega ao grupo dele."""
    registro.warning("%s evento=%s detalhe=%s", MARCA_DO_ACESSO, evento, detalhe)


# Decisão de 04/12 (tela Acessos e mudanças, "como no desenho"): uma segunda linha, separada, com quem foi,
# que só a administração vê. A linha `visor_acesso` continua igual e anônima, para as contagens das outras telas.
MARCA_DE_QUEM = "visor_quem"
# O email só entra no log com o formato de email e sem espaço, para não quebrar os campos da linha.
_EMAIL_NO_REGISTRO = re.compile(r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}")
_CAMPO_NO_REGISTRO = re.compile(r"[^A-Za-z0-9_/.:-]")


def registrar_quem(evento: str, detalhe: str, papel: str, email: str) -> None:
    """`visor_quem evento=tela_aberta detalhe=/custos papel=gestao email=pessoa@exemplo.org`."""
    email = email.strip().lower()
    email = email if _EMAIL_NO_REGISTRO.fullmatch(email) else ""
    detalhe, papel = _CAMPO_NO_REGISTRO.sub("", detalhe)[:120], _CAMPO_NO_REGISTRO.sub("", papel)[:20]
    registro.warning("%s evento=%s detalhe=%s papel=%s email=%s", MARCA_DE_QUEM, evento, detalhe, papel, email)


# Pedido de 04/12: quem deixa o Visor aberto sem mexer sai da conta depois deste tempo, em vez de
# voltar horas depois a uma tela que não responde porque o login acabou. Quem conta é o navegador
# (assets/sessao.js): mouse, teclado, rolagem e toque. A atualização automática das telas não conta.
INATIVIDADE = timedelta(minutes=30)
COOKIE_DA_SAIDA = "visor_saida"
SAIDA_POR_INATIVIDADE = "inatividade"


def inatividade_s() -> float:
    """O limite sem mexer, em segundos; 0 desliga. Com login, 30 minutos. PAINEL_INATIVIDADE_MIN troca o
    tempo (e liga a conta também sem login, para testar na máquina)."""
    escolhido = os.environ.get("PAINEL_INATIVIDADE_MIN", "").strip()
    if escolhido:
        try:
            return max(float(escolhido), 0.0) * 60
        except ValueError:
            pass
    return INATIVIDADE.total_seconds() if login_ligado() else 0.0


PARAMETRO_DA_CONFIGURACAO = "/visor-maria/login"
PARAMETRO_DOS_EMAILS = "/visor-maria/emails-com-acesso"
RELER_A_LISTA_A_CADA_S = 60
DURACAO_DO_LOGIN = timedelta(hours=8)
PRAZO_DAS_CHAMADAS_S = 10

ROTAS_LIVRES = frozenset(
    {
        "/login",
        "/login/google",
        "/auth/callback",
        "/sair",
        "/saiu",
        # O conector de IA (conector_ia.py) não usa o cookie da sessão: ele confere o token da IA a cada pedido.
        "/mcp",
        "/.well-known/oauth-protected-resource",
        "/.well-known/oauth-protected-resource/mcp",
        "/.well-known/oauth-authorization-server",
        "/mcp/registrar",
    }
)
# Só o que o painel usa: o e-mail. Precisam estar liberados no cliente do Cognito.
# Só "openid" (14/12): o Cognito devolve no userInfo todos os atributos que o cliente pode ler (o e-mail, o nome e a
# foto que o Google entrega; documentação "The user attributes endpoint"). Com "openid email" vinha só o e-mail, e o
# cliente visor-maria não permite "profile". O campo "escopos" de /visor-maria/login troca, se precisar.
ESCOPOS = "openid"
ESCOPOS_ACEITOS = ("openid", "email", "profile", "phone")
# Arquivos do próprio Dash e o CSS do painel: código público, sem dado nenhum.
PREFIXOS_LIVRES = ("/assets/", "/_dash-component-suites/", "/_favicon.ico")


class FalhaDoLogin(Exception):
    """A configuração, a lista ou o Cognito não responderam como esperado."""


def escopos_do_parametro(valor: object) -> str:
    """Os escopos do campo "escopos" de /visor-maria/login (lista ou texto). Fica o padrão se faltar, se vier algo que
    o Visor não conhece ou se faltar "openid": um escopo errado barraria todo mundo no login."""
    itens = valor.split() if isinstance(valor, str) else valor if isinstance(valor, list) else []
    escolhidos = [str(i) for i in itens]
    if not escolhidos or "openid" not in escolhidos or any(i not in ESCOPOS_ACEITOS for i in escolhidos):
        return ESCOPOS
    return " ".join(dict.fromkeys(escolhidos))


def nome_da_conta(nome: object) -> str:
    """O nome da conta Google (atributo name), limpo: espaços simples, sem quebra de linha, até 80 letras."""
    return " ".join(nome.split())[:80] if isinstance(nome, str) else ""


def foto_da_conta(foto: object) -> str:
    """A foto da conta Google (atributo picture): só um endereço https do próprio Google; o resto fica de fora."""
    if not isinstance(foto, str) or len(foto) > 2000:
        return ""
    partes = urllib.parse.urlparse(foto.strip())
    servidor = (partes.hostname or "").lower()
    google = servidor == "googleusercontent.com" or servidor.endswith(".googleusercontent.com")
    return foto.strip() if partes.scheme == "https" and google else ""


@dataclass(frozen=True)
class Configuracao:
    dominio: str  # visor-maria-xxx.auth.sa-east-1.amazoncognito.com
    cliente: str  # id do cliente do Cognito (público, sem segredo)
    endereco: str  # https://xxxx.cloudfront.net, sem barra no fim
    escopos: str = ESCOPOS  # o que o login pede ao Cognito

    @property
    def retorno(self) -> str:
        return f"{self.endereco}/auth/callback"


@dataclass(frozen=True)
class Fontes:
    """O que o login lê de fora. Os testes trocam por funções falsas."""

    ler_parametro: Callable[[str], str]
    trocar_codigo: Callable[[Configuracao, str, str], str]  # (configuração, código, verificador) -> access_token
    ler_usuario: Callable[[Configuracao, str], dict[str, object]]  # (configuração, access_token) -> userInfo


def modo_do_login() -> str:
    return os.environ.get("PAINEL_LOGIN", "desligado").strip().lower()


# ── Fontes reais: Parameter Store e os endpoints do Cognito ─────────────────


# Para testar na máquina, antes de os parâmetros existirem: o mesmo conteúdo em variáveis de ambiente.
# Na imagem Docker elas não existem, e o painel lê o Parameter Store.
VARIAVEL_DO_PARAMETRO = {PARAMETRO_DA_CONFIGURACAO: "PAINEL_LOGIN_CONFIGURACAO", PARAMETRO_DOS_EMAILS: "PAINEL_EMAILS_COM_ACESSO"}


def _ler_parametro_na_aws(nome: str) -> str:
    local = os.environ.get(VARIAVEL_DO_PARAMETRO.get(nome, ""), "")
    if local.strip():
        return local
    import boto3  # só no login ligado: a máquina sem login não precisa do SSM

    regiao = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "sa-east-1"
    try:
        valor = boto3.client("ssm", region_name=regiao).get_parameter(Name=nome)["Parameter"]["Value"]
    except Exception as erro:  # noqa: BLE001  (qualquer falha fecha o painel)
        raise FalhaDoLogin(f"não consegui ler o parâmetro {nome}: {type(erro).__name__}") from erro
    return str(valor)


def _json_de(pedido: urllib.request.Request) -> dict[str, object]:
    try:
        with urllib.request.urlopen(pedido, timeout=PRAZO_DAS_CHAMADAS_S) as resposta:  # noqa: S310  (só https do Cognito)
            dados = json.loads(resposta.read().decode("utf-8"))
    except Exception as erro:  # noqa: BLE001
        raise FalhaDoLogin(f"o Cognito não respondeu: {type(erro).__name__}") from erro
    if not isinstance(dados, dict):
        raise FalhaDoLogin("resposta do Cognito fora do formato")
    return dados


def _trocar_codigo_no_cognito(config: Configuracao, codigo: str, verificador: str) -> str:
    corpo = urllib.parse.urlencode(
        {
            "grant_type": "authorization_code",
            "client_id": config.cliente,
            "code": codigo,
            "redirect_uri": config.retorno,
            "code_verifier": verificador,
        }
    ).encode("ascii")
    pedido = urllib.request.Request(
        f"https://{config.dominio}/oauth2/token",
        data=corpo,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    token = _json_de(pedido).get("access_token")
    if not isinstance(token, str) or not token:
        raise FalhaDoLogin("o Cognito não devolveu o token")
    return token


def _ler_usuario_no_cognito(config: Configuracao, token: str) -> dict[str, object]:
    pedido = urllib.request.Request(f"https://{config.dominio}/oauth2/userInfo", headers={"Authorization": f"Bearer {token}"})
    return _json_de(pedido)


FONTES_REAIS = Fontes(_ler_parametro_na_aws, _trocar_codigo_no_cognito, _ler_usuario_no_cognito)


# ── Configuração e lista, com a lista relida a cada minuto ──────────────────


class Leitor:
    def __init__(self, fontes: Fontes, relogio: Callable[[], float] | None = None) -> None:
        self.fontes = fontes
        self._relogio = relogio or (lambda: time.monotonic())
        self._trava = threading.Lock()
        self._config: Configuracao | None = None
        self._emails: frozenset[str] = frozenset()
        self._emails_lidos_em: float | None = None

    def configuracao(self) -> Configuracao:
        with self._trava:
            if self._config is None:
                bruto = self.fontes.ler_parametro(PARAMETRO_DA_CONFIGURACAO)
                try:
                    dados = json.loads(bruto)
                    config = Configuracao(
                        dominio=str(dados["dominio"]),
                        cliente=str(dados["cliente"]),
                        endereco=str(dados["endereco"]).rstrip("/"),
                        escopos=escopos_do_parametro(dados.get("escopos")),
                    )
                except (ValueError, KeyError, TypeError) as erro:
                    raise FalhaDoLogin(f"{PARAMETRO_DA_CONFIGURACAO} fora do formato") from erro
                # https sempre; http só no teste na própria máquina (o Cognito também só aceita http em localhost).
                endereco_ok = config.endereco.startswith(("https://", "http://localhost:", "http://127.0.0.1:"))
                if not (config.dominio and config.cliente and endereco_ok):
                    raise FalhaDoLogin(f"{PARAMETRO_DA_CONFIGURACAO} incompleto")
                self._config = config
            return self._config

    def emails_com_acesso(self) -> frozenset[str]:
        with self._trava:
            agora = self._relogio()
            if self._emails_lidos_em is None or agora - self._emails_lidos_em >= RELER_A_LISTA_A_CADA_S:
                bruto = self.fontes.ler_parametro(PARAMETRO_DOS_EMAILS)
                self._emails = frozenset(e.strip().lower() for e in bruto.split(",") if e.strip())
                self._emails_lidos_em = agora
            return self._emails


# ── Chave da sessão ─────────────────────────────────────────────────────────


def chave_da_sessao(pasta: Path | None = None) -> bytes:
    """A mesma para os workers do gunicorn: vem do ambiente ou de um arquivo criado por quem chegar primeiro.

    O arquivo fica no cache do contêiner, que some a cada reinício (a instância desliga à noite): todo mundo
    entra de novo no dia seguinte, o que é de propósito.
    """
    do_ambiente = os.environ.get("PAINEL_CHAVE_DA_SESSAO")
    if do_ambiente:
        return do_ambiente.encode("utf-8")
    pasta = pasta or pasta_padrao()
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / "chave-da-sessao"
    try:
        descritor = os.open(arquivo, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        for _ in range(50):  # o outro worker pode estar no meio da escrita
            conteudo = arquivo.read_bytes()
            if len(conteudo) >= 32:
                return conteudo
            time.sleep(0.02)
        raise FalhaDoLogin("a chave da sessão ficou vazia") from None
    with os.fdopen(descritor, "wb") as saida:
        saida.write(secrets.token_hex(32).encode("ascii"))
    return arquivo.read_bytes()


# ── As páginas de aviso (fora do Dash, simples de propósito) ────────────────


# Identidade da Defensoria (o verde, o dourado, a logo oficial e as fontes do portal de 2025: League Spartan nos
# títulos, DM Sans no texto), enquanto o visual novo do Visor não fica pronto: só esta moldura muda quando ele chegar.
LOGO_DA_DEFENSORIA = "https://sistemas.rj.def.br/publico/sarova.ashx/Portal/sarova/imagem-dpge/public/imagens/brand-20240202-101353.png"
# O rosto da Maria, na moldura redonda da parte verde. Fica em assets/ (servido sem login, como o CSS): recortado e
# reduzido da arte original (18 MB) para 960x960 em WebP, com os ombros encostados embaixo do círculo.
IMAGEM_DA_MARIA = "/assets/maria-rosto.webp"

_ESTILO = """
:root{--verde:#114e2f;--verde-claro:#1d6a43;--verde-escuro:#0b3520;--dourado:#9b8748;--palha:#ccc692;--fundo:#f4f5f0;--texto:#1d2a24;--apagado:#55605a;--borda:#e3e6de}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;background:var(--fundo);color:var(--texto);font-family:"DM Sans","Segoe UI",system-ui,sans-serif;line-height:1.5}
.tela{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);min-height:100vh}
.marca{position:relative;overflow:hidden;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:44px;padding:48px;background:radial-gradient(80% 65% at 50% 42%,var(--verde-claro) 0%,var(--verde) 55%,var(--verde-escuro) 100%);border-right:4px solid var(--dourado)}
.retrato{position:relative;width:min(56%,340px);aspect-ratio:1}
.retrato::before,.retrato::after{content:"";position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);aspect-ratio:1;border-radius:50%;pointer-events:none;animation:pulsar 6s ease-in-out infinite}
.retrato::before{width:124%;border:1px solid rgba(204,198,146,.5);background:radial-gradient(circle,rgba(204,198,146,.20) 0%,rgba(204,198,146,0) 70%)}
.retrato::after{width:152%;border:1px solid rgba(204,198,146,.18);animation-delay:-3s}
.boas-vindas{position:relative;z-index:1;display:flex;flex-direction:column;align-items:center;gap:12px;max-width:440px;margin-top:52px;text-align:center;color:#fff;animation:entrar .9s cubic-bezier(.2,.7,.2,1) .3s both}
.boas-vindas-titulo{position:relative;z-index:1;margin:0 0 56px;font-family:"League Spartan","DM Sans",sans-serif;font-size:38px;font-weight:700;line-height:1.1;letter-spacing:.06em;text-transform:uppercase;color:var(--palha);text-align:center;text-shadow:0 2px 12px rgba(0,0,0,.35);animation:entrar .9s cubic-bezier(.2,.7,.2,1) .1s both}
.boas-vindas-texto{margin:0;font-size:16px;line-height:1.55;color:#eef2ea;text-wrap:pretty;text-shadow:0 1px 2px rgba(0,0,0,.55),0 0 14px rgba(11,53,32,.9)}
.boas-vindas-texto strong{color:var(--palha);font-weight:600}
.moldura{position:relative;z-index:1;width:100%;aspect-ratio:1;border-radius:50%;overflow:hidden;border:6px solid var(--dourado);background:radial-gradient(circle at 50% 38%,#fbf8ec 0%,#ece6cb 100%);box-shadow:0 0 0 12px rgba(204,198,146,.14),0 34px 60px -24px rgba(0,0,0,.5);animation:entrar .9s cubic-bezier(.2,.7,.2,1) both,flutuar 6s ease-in-out .9s infinite}
.maria{display:block;width:100%;height:100%;object-fit:cover}
@keyframes entrar{from{opacity:0;transform:translateY(18px) scale(.94)}to{opacity:1;transform:none}}
@keyframes flutuar{0%,100%{transform:translateY(0)}50%{transform:translateY(-10px)}}
@keyframes pulsar{0%,100%{transform:translate(-50%,-50%) scale(1);opacity:.6}50%{transform:translate(-50%,-50%) scale(1.05);opacity:1}}
.area{display:flex;flex-direction:column;align-items:center;justify-content:center;padding:48px 24px;gap:20px;background:radial-gradient(70% 60% at 85% 10%,rgba(155,135,72,.10),transparent 70%),var(--fundo)}
.cartao{width:100%;max-width:440px;background:#fff;border:1px solid var(--borda);border-radius:18px;padding:40px 36px;display:flex;flex-direction:column;gap:14px;box-shadow:0 1px 2px rgba(16,40,28,.05),0 30px 60px -30px rgba(16,40,28,.30);animation:entrar .8s cubic-bezier(.2,.7,.2,1) .15s both}
.topo{padding-bottom:18px;border-bottom:1px solid var(--borda)}
.logo{display:block;width:210px;max-width:100%;height:auto}
h1{margin:6px 0 0;font-family:"League Spartan","DM Sans",sans-serif;font-size:28px;font-weight:700;line-height:1.1;letter-spacing:.03em;text-transform:uppercase;color:var(--verde)}
.cartao p{margin:0;color:var(--apagado);font-size:15px}
.cartao p strong{color:var(--texto)}
.acoes{display:flex;flex-direction:column;gap:12px;margin-top:14px}
.botao{display:flex;align-items:center;justify-content:center;gap:12px;min-height:52px;padding:12px 20px;border-radius:12px;background:var(--verde);color:#fff;font-weight:600;font-size:16px;text-decoration:none;border:1px solid var(--verde);transition:background .15s,box-shadow .15s,transform .15s}
.botao:hover{background:var(--verde-escuro);box-shadow:0 8px 20px -10px rgba(16,40,28,.45);transform:translateY(-1px)}
.botao:focus-visible,.secundaria:focus-visible{outline:3px solid var(--dourado);outline-offset:3px}
.botao-google{background:#fff;color:var(--texto);border-color:#c9cec5}
.botao-google:hover{background:#fafbf8;border-color:var(--verde)}
.secundaria{align-self:center;color:var(--verde);font-size:14px}
.cartao .nota{margin:4px 0 0;font-size:13px;color:var(--apagado);text-align:center}
@media (prefers-reduced-motion:reduce){.botao{transition:none}.botao:hover{transform:none}.moldura,.cartao,.boas-vindas,.boas-vindas-titulo,.retrato::before,.retrato::after{animation:none}}
@media (max-width:760px){.tela{grid-template-columns:1fr;grid-template-rows:auto 1fr}.marca{gap:18px;padding:28px 20px 30px;border-right:0;border-bottom:4px solid var(--dourado)}.retrato{width:140px}.moldura{border-width:4px;box-shadow:0 0 0 8px rgba(204,198,146,.14),0 20px 40px -20px rgba(0,0,0,.5)}.topo{padding-bottom:16px}.logo{width:180px}.boas-vindas{gap:8px;margin-top:22px}.boas-vindas-titulo{font-size:24px;margin-bottom:22px}.boas-vindas-texto{font-size:14.5px}.area{justify-content:flex-start;padding:28px 16px}.cartao{padding:28px 22px;border-radius:16px}h1{font-size:24px}}
"""

_G_DO_GOOGLE = (
    '<svg width="20" height="20" viewBox="0 0 48 48" aria-hidden="true">'
    '<path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/>'
    '<path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/>'
    '<path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"/>'
    '<path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/>'
    "</svg>"
)


def _pagina(
    titulo: str,
    texto: str,
    acao: tuple[str, str] | None,
    status: int,
    *,
    google: bool = False,
    secundaria: tuple[str, str] | None = None,
    nota: str = "Acesso só para a equipe da Maria.",
) -> Response:
    """As telas fora do Dash: entrar, sem acesso, saiu, expirou e indisponível. `texto` já vem escapado."""
    botao = ""
    if acao:
        classe = "botao botao-google" if google else "botao"
        botao = f'<a class="{classe}" href="{escape(acao[0])}">{_G_DO_GOOGLE if google else ""}{escape(acao[1])}</a>'
    link = f'<a class="secundaria" href="{escape(secundaria[0])}">{escape(secundaria[1])}</a>' if secundaria else ""
    corpo = (
        '<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{escape(titulo)} · Visor Maria</title>"
        # O ícone da aba (#92): o símbolo do Visor, o mesmo do painel. /assets/ é livre do login.
        '<link rel="icon" type="image/svg+xml" href="/assets/visor-icone.svg">'
        '<link rel="preconnect" href="https://fonts.googleapis.com">'
        '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600&family=League+Spartan:wght@600;700&display=swap">'
        f"<style>{_ESTILO}</style></head><body>"
        '<main class="tela">'
        '<section class="marca">'
        '<p class="boas-vindas-titulo">Boas-vindas</p>'
        '<div class="retrato">'
        f'<div class="moldura"><img class="maria" src="{IMAGEM_DA_MARIA}" alt="Maria, a assistente da Defensoria" width="960" height="960"></div>'
        "</div>"
        '<div class="boas-vindas">'
        '<p class="boas-vindas-texto"><strong>O painel onde a equipe acompanha a Maria:</strong> como estão os atendimentos e os fluxos, '
        "quanto ela gasta e se tudo está funcionando.</p>"
        "</div>"
        "</section>"
        '<section class="area"><div class="cartao">'
        f'<div class="topo"><img class="logo" src="{LOGO_DA_DEFENSORIA}" alt="Defensoria Pública do Estado do Rio de Janeiro" width="220" height="47"></div>'
        f"<h1>{escape(titulo)}</h1><p>{texto}</p>"
        f'<div class="acoes">{botao}{link}</div>'
        f'<p class="nota">{escape(nota)}</p></div></section>'
        "</main></body></html>"
    )
    return Response(corpo, status=status, mimetype="text/html")


def _indisponivel() -> Response:
    return _pagina("Login indisponível", "O login do Visor não está respondendo agora. Tente de novo em alguns minutos.", ("/login", "Tentar de novo"), 503)


def _sem_acesso(email: str) -> Response:
    return _pagina(
        "Sem acesso",
        f"A conta <strong>{escape(email)}</strong> não está na lista de quem pode abrir o Visor. Peça à equipe da Maria para incluir o seu e-mail.",
        None,
        403,
        secundaria=("/sair", "Sair e entrar com outra conta"),
    )


def _caminho_seguro(caminho: str | None) -> str:
    # Só caminhos do próprio painel: nada de "//outro-site" nem endereço completo.
    if caminho and caminho.startswith("/") and not caminho.startswith("//") and "\\" not in caminho:
        return caminho
    return "/"


def _desafio(verificador: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verificador.encode("ascii")).digest()).rstrip(b"=").decode("ascii")


# ── Instalação no servidor Flask do Dash ────────────────────────────────────


def instalar(servidor: Flask, modo: str | None = None, fontes: Fontes | None = None, pasta_da_chave: Path | None = None) -> bool:
    """Liga o login no servidor, se o modo pedir. Devolve se ligou."""
    modo = modo if modo is not None else modo_do_login()
    if modo in ("", "desligado"):
        # Sem login (rodando na máquina), o Sair do perfil, na barra do topo, ainda aparece (pedido de 01/12; o do
        # pé do menu saiu em 14/12): ele abre esta página, que diz que não há conta de onde sair.
        @servidor.route("/sair")
        def sair_sem_login() -> Response:
            if request.args.get("motivo") == SAIDA_POR_INATIVIDADE:
                return _pagina(
                    "O Visor ficou sem uso",
                    "Ficou mais tempo sem mexer do que o limite. Aqui o Visor roda sem login, então basta voltar.",
                    ("/", "Voltar ao Visor"),
                    200,
                )
            return _pagina(
                "Sem login nesta máquina",
                "Aqui o Visor roda sem login, então não há conta de onde sair. No Visor publicado, este botão sai da conta Google.",
                ("/", "Voltar ao Visor"),
                200,
            )

        return False
    if modo != "cognito":
        raise ValueError(f"PAINEL_LOGIN={modo!r}: use 'cognito' ou 'desligado'")

    leitor = Leitor(fontes or FONTES_REAIS)
    servidor.secret_key = chave_da_sessao(pasta_da_chave)
    servidor.config.update(
        SESSION_COOKIE_NAME="visor_sessao",
        SESSION_COOKIE_SECURE=True,  # o navegador fala HTTPS com o CloudFront
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",  # a volta do Cognito é um GET de outro site
        PERMANENT_SESSION_LIFETIME=DURACAO_DO_LOGIN,
    )

    @servidor.before_request
    def exigir_login() -> Resposta | None:
        caminho = request.path
        if caminho in ROTAS_LIVRES or caminho.startswith(PREFIXOS_LIVRES):
            return None
        email = session.get("email")
        if not isinstance(email, str):
            if request.method == "GET" and not caminho.startswith("/_dash"):
                volta = caminho + (f"?{request.query_string.decode('utf-8', 'replace')}" if request.query_string else "")
                return redirect("/login?" + urllib.parse.urlencode({"volta": volta}))
            return Response("Faça o login de novo: recarregue a página.", status=401, mimetype="text/plain")
        entrou_em = session.get("entrou_em")
        if not isinstance(entrou_em, (int, float)):
            # Sessão de antes desta regra: a conta começa agora.
            session["entrou_em"] = time.time()
        elif time.time() - entrou_em > DURACAO_DO_LOGIN.total_seconds():
            registrar_acesso("sessao_expirada")
            registrar_quem("sessao_expirada", "", "", email)
            session.clear()
            if request.method == "GET" and not caminho.startswith("/_dash"):
                volta = caminho + (f"?{request.query_string.decode('utf-8', 'replace')}" if request.query_string else "")
                return redirect("/login?" + urllib.parse.urlencode({"volta": volta}))
            return Response("O login venceu: recarregue a página para entrar de novo.", status=401, mimetype="text/plain")
        try:
            lista = leitor.emails_com_acesso()
        except FalhaDoLogin as erro:
            registro.warning("Login: %s", erro)
            return _indisponivel()
        if email not in lista:
            session.clear()
            return _sem_acesso(email)
        return None

    @servidor.route("/login")
    def tela_de_login() -> Resposta:
        volta = _caminho_seguro(request.args.get("volta"))
        return _pagina(
            "Entrar no Visor",
            "Use a sua conta Google. Só entra quem está na lista de acesso da equipe da Maria.",
            ("/login/google?" + urllib.parse.urlencode({"volta": volta}), "Entrar com o Google"),
            200,
            google=True,
        )

    @servidor.route("/login/google")
    def entrar() -> Resposta:
        # O botão de login: abre a autorização no provedor OIDC do grupo de usuários (Cognito), que segue para o Google.
        try:
            config = leitor.configuracao()
        except FalhaDoLogin as erro:
            registro.warning("Login: %s", erro)
            return _indisponivel()
        estado = secrets.token_urlsafe(32)
        verificador = secrets.token_urlsafe(64)
        session["pendente"] = {"estado": estado, "verificador": verificador, "volta": _caminho_seguro(request.args.get("volta"))}
        parametros = {
            "response_type": "code",
            "client_id": config.cliente,
            "redirect_uri": config.retorno,
            "scope": config.escopos,
            "state": estado,
            "code_challenge": _desafio(verificador),
            "code_challenge_method": "S256",
            # Vai direto ao Google, sem a tela do Cognito. PAINEL_LOGIN_PROVEDOR=COGNITO só para testar com e-mail e senha.
            "identity_provider": os.environ.get("PAINEL_LOGIN_PROVEDOR") or "Google",
        }
        return redirect(f"https://{config.dominio}/oauth2/authorize?" + urllib.parse.urlencode(parametros))

    @servidor.route("/auth/callback")
    def voltar_do_google() -> Resposta:
        pendente = session.pop("pendente", None)
        estado = request.args.get("state", "")
        if not isinstance(pendente, dict) or not hmac.compare_digest(str(pendente.get("estado", "")), estado):
            return _pagina("O login expirou", "Comece de novo.", ("/login/google", "Entrar com o Google"), 400, google=True)
        codigo = request.args.get("code")
        if request.args.get("error") or not codigo:
            return _pagina("Login não concluído", "O Google não confirmou a conta.", ("/login", "Tentar de novo"), 400)
        try:
            config = leitor.configuracao()
            token = leitor.fontes.trocar_codigo(config, codigo, str(pendente["verificador"]))
            usuario = leitor.fontes.ler_usuario(config, token)
            lista = leitor.emails_com_acesso()
        except FalhaDoLogin as erro:
            registro.warning("Login: %s", erro)
            return _indisponivel()
        email = str(usuario.get("email") or "").strip().lower()
        verificado = usuario.get("email_verified") in (True, "true", "True")
        if not email or not verificado:
            registrar_acesso("entrada_recusada", "sem_email_confirmado")
            registrar_quem("entrada_recusada", "sem_email_confirmado", "", email)
            return _pagina("Login não concluído", "A conta do Google não tem um e-mail confirmado.", ("/sair", "Entrar com outra conta"), 403)
        if email not in lista:
            registrar_acesso("entrada_recusada", "fora_da_lista")
            registrar_quem("entrada_recusada", "fora_da_lista", "", email)
            return _sem_acesso(email)
        registrar_acesso("entrada_aceita")
        registrar_quem("entrada_aceita", "", "", email)
        session.clear()
        session.permanent = True
        session["email"] = email
        # 14/12: o nome e a foto da conta Google, para o perfil do topo e o menu (só na sessão, nunca no log).
        session["nome"] = nome_da_conta(usuario.get("name"))
        session["foto"] = foto_da_conta(usuario.get("picture"))
        session["entrou_em"] = time.time()
        return redirect(_caminho_seguro(str(pendente.get("volta", "/"))))

    @servidor.route("/sair")
    def sair() -> Resposta:
        por_inatividade = request.args.get("motivo") == SAIDA_POR_INATIVIDADE
        email = session.get("email")
        if por_inatividade and isinstance(email, str):
            registrar_acesso("saida_por_inatividade")
            registrar_quem("saida_por_inatividade", "", "", email)
        session.clear()
        try:
            config = leitor.configuracao()
            # Sai também do Cognito; senão o próximo /login entra direto, sem perguntar a conta.
            resposta = redirect(
                f"https://{config.dominio}/logout?" + urllib.parse.urlencode({"client_id": config.cliente, "logout_uri": f"{config.endereco}/saiu"})
            )
        except FalhaDoLogin:
            resposta = redirect("/saiu")
        if por_inatividade:
            # O Cognito só volta ao endereço exato de saída, sem parâmetro: o motivo vai num cookie curto.
            resposta.set_cookie(COOKIE_DA_SAIDA, SAIDA_POR_INATIVIDADE, max_age=600, secure=True, httponly=True, samesite="Lax")
        return resposta

    @servidor.route("/saiu")
    def saiu() -> Response:
        if request.cookies.get(COOKIE_DA_SAIDA) == SAIDA_POR_INATIVIDADE:
            minutos = round(inatividade_s() / 60)
            resposta = _pagina(
                "Você saiu por inatividade",
                f"O Visor ficou {minutos} minutos sem uso e saiu da sua conta, para a tela não parar de responder depois. "
                "Para voltar, entre de novo com a sua conta Google.",
                ("/login/google", "Entrar com o Google"),
                200,
                google=True,
            )
            resposta.delete_cookie(COOKIE_DA_SAIDA, secure=True, httponly=True, samesite="Lax")
            return resposta
        return _pagina("Você saiu do Visor", "Para voltar, entre de novo com a sua conta Google.", ("/login/google", "Entrar com o Google"), 200, google=True)

    registro.info("Login do Visor ligado (Cognito com Google).")
    return True


def login_ligado() -> bool:
    return modo_do_login() == "cognito"
