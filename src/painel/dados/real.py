"""A fonte real: CloudWatch (logs e métricas) e GitHub, só leitura e só agregado.

Cada consulta devolve contagens, somas e horários. Nenhuma traz `chatId`, IP,
telefone ou texto digitado: quando um identificador entra numa consulta, é só
para contar (`count_distinct`) ou para ligar duas linhas da mesma requisição, e
nunca sai dela. A exceção são as ocorrências de problema (`ocorrencias`): o
`chatId` volta da consulta para saber o que aconteceu com a conversa depois, e
fica na função, fora do que ela devolve e do cache. Nada lê o banco (#309) nem o segredo da credencial do Verde: a
validade vem do log da conferência diária.

Credenciais: as da máquina ou da tarefa, pela cadeia padrão do boto3 (na máquina
da Nicole, o perfil padrão). O GitHub usa `GITHUB_TOKEN` ou, sem ele, o login do
`gh` da máquina.

Os dias são os de Brasília (UTC menos 3 horas, sem horário de verão desde 2019).
"""

from __future__ import annotations

import base64
import json
import logging
import os
import re
import subprocess
import threading
import time as relogio
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import (
    BotoCoreError,
    ClientError,
    CredentialRetrievalError,
    LoginError,
    NoCredentialsError,
    PartialCredentialsError,
    SSOError,
    TokenRetrievalError,
)

from painel.dados import fontes
from painel.dados.cache import CacheEmDisco
from painel.dados.juntar import juntar_regioes
from painel.dados.modelo import (
    AMBIENTE_DA_ORIGEM,
    ENVIOS_DA_INTEGRACAO,
    FUSO,
    PREFIXO_DOS_ALARMES,
    QA,
    AcessoDeQuem,
    AcessoNoDia,
    AcessosComQuem,
    Alarme,
    AlertaDeCodigo,
    Ambiente,
    Assunto,
    ChamadaDaIA,
    ChamadasAoVerde,
    ChamadasDaIA,
    ContagemNaHora,
    ContagemPorDia,
    ContagemPorHora,
    ConversasDoFluxo,
    ConversasNoDia,
    CpuELatencia,
    Credencial,
    CustosDaConta,
    DefeitoDoQA,
    Desfecho,
    DesfechoDoFluxo,
    DiaDoModelo,
    DiaDoVerde,
    DuracaoDasConversas,
    DuracaoDoVerde,
    EncaminhamentoNoDia,
    EnvioDoWhatsapp,
    ErroDaIA,
    ErroDoVerde,
    Estado,
    EstadoDoAlarme,
    FerramentaDeDesenvolvimento,
    FimDaConversa,
    Fonte,
    GastoDaConta,
    GastoDeIA,
    GastoDoAssunto,
    GastoDoServico,
    GrupoDeLog,
    HoraDaInfra,
    HoraDoFluxo,
    HorarioDaConferencia,
    IncidenteDeCredencial,
    Leitura,
    MaquinaDoVisor,
    MariaPorHora,
    ModulosDaMaria,
    MudancaNaAplicacao,
    MudancaNaConta,
    MudancaNaIA,
    Ocorrencia,
    OcorrenciasDoPeriodo,
    OrcamentoDaConta,
    OrcamentoDoVisor,
    Origem,
    OrigemNaoAtendida,
    PedidoAberto,
    ProblemaNoDia,
    Publicacao,
    PublicacaoDoVisor,
    PublicacaoNoMes,
    PublicacoesDoVisor,
    RecursoDaAplicacao,
    RecursosDoServico,
    RecusaDeQuem,
    Renovacao,
    RequisicoesPorHora,
    RespostasComErro,
    ResultadoDoVerde,
    ResumoDoDia,
    ResumoDoOrquestrador,
    ResumoDoPeriodo,
    RodadaDaTriagem,
    RodadaDoQA,
    Rotina,
    SaidaDaTriagem,
    SaudeServico,
    ServicoNoAr,
    SistemaNoDia,
    TempoDeResposta,
    TokensDoDia,
    TokensDoModelo,
    TokensRegistrados,
    TomDaIA,
    TomNaProducao,
    TrechoDeNaoEncontrado,
    UsoDaIA,
    UsoDaIntegracaoNoDia,
    UsoDoBanco,
    ValidadeConferida,
    VersaoNoAmbiente,
    Versoes,
    alarme_do_nome,
    destino_do_log,
    somar_gastos,
)
from painel.tom import TITULO_DAS_NOTAS, ler_comentario_do_tom, ler_notas

registro = logging.getLogger(__name__)

REPOSITORIO = "dgd-dprj/maria-langgraph-pp"
INICIO_DAS_ROTINAS = date(2026, 9, 19)
# Produção passou a rodar a versão Python em 23/10, às 12:31; o incidente da
# credencial de produção foi de 22/10, 13:27, até 23/10, 12:34 (levantamento de 23/10).
CORTE_DE_VERSAO = datetime(2026, 10, 23, 12, 31, tzinfo=FUSO)
INICIO_DO_TYPESCRIPT = datetime(2026, 10, 16, tzinfo=FUSO)
INICIO_DO_INCIDENTE = datetime(2026, 10, 22, 13, 27, tzinfo=FUSO)
# Códigos de fluxo da Maria (src/maria/fluxos/__init__.py, develop em 26/10).
ASSUNTO_DO_FLUXO = {
    "3df874f2-675a-4c43-9ec7-480f7c702f50": Assunto.PESSOA_PRESA,
    "cabb2495-4e12-4f4a-9956-3d20649059bc": Assunto.VIOLENCIA_DOMESTICA,
}
EVENTOS_DO_ORQUESTRADOR = (
    "orquestrador_fluxo_identificado",
    "orquestrador_redirecionado",
    "orquestrador_finalizado_sem_fluxo",
    "orquestrador_pergunta_enviada",
)
# Um bloco de recusas só vira incidente a partir de 3 recusas: uma recusa solta
# (credencial trocando no meio de uma consulta) não é incidente.
RECUSAS_PARA_INCIDENTE = 3
ESPERA_DA_CONSULTA = 60.0
ROTINAS = {
    "ci.yml": "Testes a cada mudança",
    "deploy-release.yml": "Subidas no release",
    "deploy-prod.yml": "Subidas em produção",
    "verificar-token-verde.yml": "Conferência diária da credencial",
}
# Os eventos que são problema por si (o encerramento por falha do Verde e o aviso de entrega
# com falha entram à parte, na consulta).
PROBLEMAS_POR_EVENTO = (
    "atendimento_expirado",
    "atendimento_sem_checkpoint",
    "orquestrador_inconsistencia",
    "whatsapp_envio_falhou",
    "whatsapp_envio_erro",
    "whatsapp_bridge_erro",
)
FUNCOES_DE_IA = ("classificar", "desambiguar", "extrair", "reescrever", "sumarizar")

# O histórico dos fluxos (tela Fluxos), numa consulta só: cada conversa é juntada
# pelo chatId e contada no dia em que começou, pelo fluxo e por como terminou. O
# `min(@timestamp)` continua sendo um horário: sem o `toMillis`, a conta dá "Type
# Mismatch" no Logs Insights (conferido na AWS em 24/11). Em milissegundos, menos 3 horas
# (Brasília, sem horário de verão), dividido por um dia, dá o número do dia desde
# 01/01/1970. Linha sem humano no stats vem sem o campo `encaminhou`: vale zero.
CONSULTA_DO_HISTORICO = (
    'filter evento in ["atendimento_criado", "atendimento_finalizado", "atendimento_expirado"]'
    ' | stats sum(evento = "atendimento_criado") as criou, min(@timestamp) as ini, earliest(fluxoId) as fluxo,'
    ' sum(evento = "atendimento_finalizado") as fim, sum(evento = "atendimento_finalizado" and destino = "atendimento_humano") as humano,'
    ' sum(evento = "atendimento_expirado") as expirou by chatId'
    " | filter criou > 0"
    " | fields floor((toMillis(ini) - 10800000) / 86400000) as dia"
    " | stats count(*) as conversas by dia, fluxo, fim > 0 as terminou, humano > 0 as encaminhou, expirou > 0 as expirada"
)
SUBIDAS_DO = {Ambiente.PRODUCAO: "deploy-prod.yml", Ambiente.RELEASE: "deploy-release.yml"}
# Resultados do comando de renovação em que o token foi trocado (o segundo, com o redeploy que falhou).
RENOVOU = {"renovada", "redeploy_falhou"}
NOME_NA_CONFERENCIA = {Ambiente.PRODUCAO: "prod", Ambiente.RELEASE: "release"}


# Sem credencial na máquina, ou com o login vencido: é o caso de quem acabou de
# baixar o painel, e a tela diz o que fazer em vez de "a fonte não respondeu".
SEM_CREDENCIAL_DA_AWS = "Esta máquina não tem credencial da AWS, ou o login venceu. Faça o login e reinicie o painel (README, em Primeira vez)."
ERROS_DE_CREDENCIAL = (NoCredentialsError, PartialCredentialsError, CredentialRetrievalError, TokenRetrievalError, SSOError, LoginError)
CODIGOS_DE_CREDENCIAL = ("ExpiredToken", "ExpiredTokenException", "UnrecognizedClientException", "InvalidClientTokenId", "InvalidSignatureException")


class FalhaDeLeitura(Exception):
    """A fonte respondeu, mas não com o que a consulta precisa. A mensagem vai à tela."""


# ── Tempo ─────────────────────────────────────────────────────────────────


def inicio_do_dia(dia: date) -> datetime:
    return datetime.combine(dia, time(), tzinfo=FUSO)


def no_dia(dia: date, agora: datetime) -> tuple[datetime, datetime]:
    """O dia escolhido na tela, de 0h a 24h em Brasília, ou até agora se for hoje. Com
    a hora escolhida, `dia` é o começo dela (um `datetime`), e a janela é essa hora."""
    if isinstance(dia, datetime):
        return dia, min(dia + timedelta(hours=1), agora)
    return inicio_do_dia(dia), min(inicio_do_dia(dia + timedelta(days=1)), agora)


def o_dia(dia: date) -> date:
    """O dia de um `dia` que pode ser o começo de uma hora."""
    return dia.astimezone(FUSO).date() if isinstance(dia, datetime) else dia


def _instante(texto: str) -> datetime:
    """ "2026-10-25 15:25:19.991", em UTC, como o Logs Insights devolve. Dentro de um
    `stats`, `earliest(@timestamp)` e `max(@timestamp)` vêm em milissegundos ("1794255319653")."""
    if texto.isdigit():
        return datetime.fromtimestamp(int(texto) / 1000, tz=UTC).astimezone(FUSO)
    return datetime.strptime(texto[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC).astimezone(FUSO)


def _hora_no_fuso(texto: str) -> datetime:
    """A hora de um `datefloor` sobre o instante menos 3 horas ("2026-11-20 14:00:00.000"):
    o texto já é a hora de Brasília, só que escrito como UTC."""
    return datetime.strptime(texto[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=FUSO)


# A tela Por aplicação (30/11): 30 dias hora a hora são 720 horas, por fluxo ou por motivo.
LIMITE_POR_HORA = 10000
# Cada conversa conta na hora em que começou: terminou (com ou sem motivo de atendimento
# humano), ou ainda não terminou, sem ter respondido nada ou depois de responder alguma pergunta.
# Só contagens: o chatId agrupa, e nunca sai da consulta.
CONVERSAS_POR_HORA = (
    'filter evento in ["atendimento_criado", "resposta_recebida", "atendimento_finalizado"]'
    ' | fields (evento = "atendimento_finalizado") as fin, (evento = "atendimento_criado") as cri, (evento = "resposta_recebida") as resp,'
    ' (evento = "atendimento_finalizado" and ispresent(motivoHandoff)) as enc'
    " | stats sum(fin) as f, sum(cri) as c, sum(resp) as r, sum(enc) as e, min(@timestamp) as t by fluxoId, chatId"
    " | filter c > 0"
    " | fields fromMillis(t - 10800000) as tl, (f > 0) as fim, (f > 0 and e > 0) as hum, (f = 0 and r = 0) as sem, (f = 0 and r > 0) as par,"
    " (f = 0 and r >= 1 and r <= 2) as par2, (f = 0 and r >= 3 and r <= 4) as par4"
    " | stats count(*) as comecaram, sum(fim) as terminaram, sum(hum) as humano, sum(sem) as sem_resposta, sum(par) as pararam,"
    " sum(par2) as pararam_ate2, sum(par4) as pararam_ate4 by datefloor(tl, 1h) as hora, fluxoId"
)
# Os motivos do atendimento humano na hora em que a conversa começou (11/12), como o atendimento
# humano de CONVERSAS_POR_HORA: a mesma conversa (chatId) com o mesmo filtro (f > 0 e e > 0), e o
# motivo do último encaminhamento. Antes contava na hora em que terminou, e com a régua de horas os
# motivos e o cartão de atendimento humano não batiam (noite +9%, meia-noite -18%). Conferido na
# AWS em 11/12: a soma dá o atendimento humano, hora a hora, e toda conversa sai com motivo.
MOTIVOS_POR_HORA = (
    'filter evento in ["atendimento_criado", "resposta_recebida", "atendimento_finalizado"]'
    ' | fields (evento = "atendimento_criado") as cri, (evento = "atendimento_finalizado") as fin,'
    ' (evento = "atendimento_finalizado" and ispresent(motivoHandoff)) as enc'
    " | stats sum(cri) as c, sum(fin) as f, sum(enc) as e, min(@timestamp) as t, latest(motivoHandoff) as motivo by fluxoId, chatId"
    " | filter c > 0 and f > 0 and e > 0"
    " | fields fromMillis(t - 10800000) as tl"
    " | stats count(*) as n by datefloor(tl, 1h) as hora, fluxoId, motivo"
)
VERDE_POR_HORA = (
    'filter evento = "verde_chamada"'
    ' | stats sum(resultado = "sucesso") as aceitas, sum(status = 401 or status = 403) as recusadas, count(*) as total'
    " by datefloor(fromMillis(toMillis(@timestamp) - 10800000), 1h) as hora"
)


def _inteiro(linha: dict[str, str], campo: str) -> int:
    valor = linha.get(campo)
    return int(float(valor)) if valor not in (None, "") else 0


def _real(linha: dict[str, str], campo: str) -> float:
    valor = linha.get(campo)
    return float(valor) if valor not in (None, "") else 0.0


# ── GitHub ────────────────────────────────────────────────────────────────


class _SemAutorizacaoNoDesvio(urllib.request.HTTPRedirectHandler):
    """O log de uma execução mora noutro endereço (armazenamento do GitHub), que
    recusa o cabeçalho de autorização da API: ele não segue no desvio."""

    def redirect_request(self, req: urllib.request.Request, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> urllib.request.Request | None:
        novo = super().redirect_request(req, fp, code, msg, headers, newurl)
        if novo is not None:
            novo.remove_header("Authorization")
        return novo


class GitHub:
    def __init__(self, repositorio: str = REPOSITORIO) -> None:
        self._repositorio = repositorio
        self._token: str | None = None
        self.token_vence: str | None = None
        self._trava_da_chave = threading.Lock()
        self._abrir = urllib.request.build_opener(_SemAutorizacaoNoDesvio)
        # No máximo 3 pedidos ao mesmo tempo: mais que isso dispara o limite secundário do GitHub.
        self._vagas = threading.BoundedSemaphore(3)

    def _chave(self) -> str:
        # Com trava: duas leituras ao mesmo tempo não podem ver a chave pela metade (vazia).
        with self._trava_da_chave:
            if not self._token:
                token = os.environ.get("GITHUB_TOKEN") or ""
                if not token:
                    try:
                        token = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=True, timeout=10).stdout.strip()
                    except (OSError, subprocess.SubprocessError):
                        token = ""
                if not token:
                    raise FalhaDeLeitura("Sem acesso ao GitHub: falta o GITHUB_TOKEN, e o gh desta máquina não tem login.")
                self._token = token
            return self._token

    def _pedir(self, caminho: str, parametros: dict[str, Any] | None = None) -> bytes:
        endereco = f"https://api.github.com/repos/{self._repositorio}/{caminho}"
        if parametros:
            endereco += "?" + urllib.parse.urlencode(parametros)
        _conferir_o_limite_do_github()
        for tentativa in range(3):
            pedido = urllib.request.Request(endereco, headers={"Authorization": f"Bearer {self._chave()}", "Accept": "application/vnd.github+json"})
            try:
                with self._vagas, self._abrir.open(pedido, timeout=30) as resposta:
                    # O token de acesso fino diz quando vence em toda resposta (tela Acessos e mudanças).
                    self.token_vence = resposta.headers.get("github-authentication-token-expiration") or self.token_vence
                    return resposta.read()  # type: ignore[no-any-return]
            except urllib.error.HTTPError as erro:
                if erro.code not in (403, 429):
                    registro.warning("GitHub respondeu %s em %s", erro.code, caminho.split("?")[0])
                    raise
                # 04/12: o limite da hora acabou (o GitHub conta 5.000 pedidos por conta, somando todos os
                # tokens dela). Esperar e tentar de novo segurava cada tela por até um minuto: a leitura
                # desiste na hora, e as próximas nem pedem até a cota voltar.
                if erro.headers.get("x-ratelimit-remaining") == "0":
                    _marcar_o_limite_do_github(erro.headers.get("x-ratelimit-reset"))
                    registro.warning("GitHub sem cota em %s, até %s", caminho.split("?")[0], erro.headers.get("x-ratelimit-reset"))
                    _conferir_o_limite_do_github()
                # Sem sinal de limite (nem cota zerada, nem Retry-After), o 403 é falta de permissão: sobe na hora.
                if erro.code == 403 and not erro.headers.get("Retry-After"):
                    registro.warning("GitHub respondeu %s em %s", erro.code, caminho.split("?")[0])
                    raise
                espera = float(erro.headers.get("Retry-After") or 2 ** (tentativa + 1))
                # O limite secundário (muitos pedidos juntos) pede alguns segundos: só espera se for pouco.
                if tentativa == 2 or espera > ESPERA_MAXIMA_DO_GITHUB_S:
                    registro.warning("GitHub respondeu %s em %s", erro.code, caminho.split("?")[0])
                    raise FalhaDeLeitura("O GitHub pediu para o Visor esperar antes de ler de novo. A leitura volta sozinha em alguns minutos.") from erro
                relogio.sleep(espera)
        raise AssertionError("inalcançável")

    def json(self, caminho: str, parametros: dict[str, Any] | None = None) -> Any:
        import json

        return json.loads(self._pedir(caminho, parametros))

    def texto(self, caminho: str) -> str:
        return self._pedir(caminho).decode("utf-8", "replace")

    def execucoes(self, rotina: str, desde: date) -> list[dict[str, Any]]:
        """As execuções de uma rotina desde o dia, da mais nova para a mais velha.

        A primeira página diz quantas são; as outras vão juntas (cada página de
        100 leva uns 3 segundos). O GitHub entrega no máximo 1000 por filtro."""

        def pagina(numero: int) -> Any:
            return self.json(f"actions/workflows/{rotina}/runs", {"per_page": 100, "page": numero, "created": f">={desde.isoformat()}"})

        primeira = pagina(1)
        todas: list[dict[str, Any]] = primeira.get("workflow_runs", [])
        paginas = min(-(-primeira.get("total_count", 0) // 100), 10)
        if paginas > 1 and todas:
            with ThreadPoolExecutor(max_workers=3) as grupo:
                for parte in grupo.map(pagina, range(2, paginas + 1)):
                    todas += parte.get("workflow_runs", [])
        return todas


# ── A fonte ───────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class _LinhasDaConferencia:
    """O que o log de um job da conferência diária disse, para um ambiente."""

    concluido_em: datetime | None
    passou: bool
    valida_ate: datetime | None
    renovada_em: datetime | None
    container_novo_no_ar: bool


LINHA_DE_STATUS = re.compile(r"^(\S+)Z \[(prod|release)\] status atual: .*expiraEm=(\S+)")
LINHA_DE_RENOVACAO = re.compile(r"^(\S+)Z \[(prod|release)\] token renovado, gravado no Secrets Manager")
LINHA_DO_CONTAINER = re.compile(r"^(\S+)Z \[(prod|release)\] container novo no ar")


# O limite da hora do GitHub, quando acaba, vale para todos os repositórios e todas as leituras: guardado
# aqui, para nenhuma leitura pedir de novo antes de a cota voltar (o horário vem no x-ratelimit-reset).
_GITHUB_SEM_COTA_ATE: float = 0.0
ESPERA_MAXIMA_DO_GITHUB_S = 5.0


def _marcar_o_limite_do_github(volta: str | None) -> None:
    global _GITHUB_SEM_COTA_ATE
    try:
        _GITHUB_SEM_COTA_ATE = float(volta) if volta else relogio.time() + 300
    except ValueError:
        _GITHUB_SEM_COTA_ATE = relogio.time() + 300


def _conferir_o_limite_do_github() -> None:
    if relogio.time() < _GITHUB_SEM_COTA_ATE:
        volta = datetime.fromtimestamp(_GITHUB_SEM_COTA_ATE, FUSO)
        raise FalhaDeLeitura(f"O GitHub limitou os pedidos desta hora. A leitura volta sozinha às {volta:%H:%M}.")


def _hora_do_github(texto: str) -> datetime:
    return datetime.strptime(texto[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC).astimezone(FUSO)


# ── Acessos e mudanças: o mês e o CloudTrail ──────────────────────────────


METADADOS_DA_INSTANCIA = "http://169.254.169.254/latest"


def _maquina_pelos_metadados() -> MaquinaDoVisor | None:
    """O tipo e a região da instância onde o Visor roda, pelo IMDSv2 (o contêiner alcança: hop limit 2 em
    infra/painel/ec2.tf). None fora de uma instância: a resposta não chega em 1 segundo."""
    try:
        pedido = urllib.request.Request(f"{METADADOS_DA_INSTANCIA}/api/token", method="PUT", headers={"X-aws-ec2-metadata-token-ttl-seconds": "60"})
        with urllib.request.urlopen(pedido, timeout=1) as resposta:  # noqa: S310  (endereço fixo dos metadados)
            token = resposta.read().decode("ascii")

        def ler(caminho: str) -> str:
            pedido = urllib.request.Request(f"{METADADOS_DA_INSTANCIA}/meta-data/{caminho}", headers={"X-aws-ec2-metadata-token": token})
            with urllib.request.urlopen(pedido, timeout=1) as resposta:  # noqa: S310
                return str(resposta.read().decode("ascii")).strip()

        return MaquinaDoVisor("running", ler("instance-type"), ler("placement/region"))
    except (OSError, ValueError):
        return None


def _limites_do_mes(mes: date) -> tuple[datetime, datetime]:
    """De 0h do dia 1 a 0h do dia 1 do mês seguinte, em Brasília."""
    primeiro = mes.replace(day=1)
    seguinte = (primeiro.replace(day=28) + timedelta(days=4)).replace(day=1)
    return datetime.combine(primeiro, time(), tzinfo=FUSO), datetime.combine(seguinte, time(), tzinfo=FUSO)


# O fim do ARN de um segredo: um hífen e seis letras sorteadas pela AWS.
_FIM_DO_SEGREDO = re.compile(r"-[A-Za-z0-9]{6}$")


def _nome_do_recurso(texto: str) -> str:
    """O nome curto: "arn:aws:secretsmanager:...:secret:maria/app-AbCdEf" vira "maria/app";
    "arn:aws:iam::...:policy/x" vira "x"."""
    if ":secret:" in texto:
        return _FIM_DO_SEGREDO.sub("", texto.split(":secret:", 1)[1])
    if texto.startswith("arn:"):
        return texto.rsplit("/", 1)[-1].rsplit(":", 1)[-1]
    return texto


def _quem_no_cloudtrail(identidade: dict[str, Any]) -> tuple[str, bool]:
    """O primeiro nome de quem fez, ou o nome da rotina; e se foi uma rotina do GitHub Actions.
    Nunca o email: o usuário do IAM da equipe tem o email como nome."""
    tipo = identidade.get("type")
    if tipo == "IAMUser":
        return fontes.primeiro_nome(str(identidade.get("userName", ""))), False
    if tipo == "AssumedRole":
        papel = str(identidade.get("sessionContext", {}).get("sessionIssuer", {}).get("userName", ""))
        if "github-actions" in papel:
            return "rotina automática", True
        if papel.startswith("AWSReservedSSO"):
            return fontes.primeiro_nome(str(identidade.get("principalId", ""))), False
        if papel.startswith("visor-maria-painel"):
            return "Visor", False
        return papel or "papel da AWS", False
    if tipo == "Root":
        return "conta raiz", False
    return str(identidade.get("invokedBy") or tipo or "AWS"), False


def _mudanca_do_cloudtrail(evento: dict[str, Any]) -> MudancaNaConta | None:
    detalhes = json.loads(evento.get("CloudTrailEvent") or "{}")
    if detalhes.get("errorCode"):
        return None
    pedido = detalhes.get("requestParameters") or {}
    quem, rotina = _quem_no_cloudtrail(detalhes.get("userIdentity") or {})
    if pedido.get("userName"):
        # A política dada a uma pessoa: o nome do usuário do IAM é o email, e vira o primeiro nome.
        recurso = fontes.primeiro_nome(str(pedido["userName"]))
    else:
        bruto = (
            pedido.get("roleName")
            or pedido.get("secretId")
            or pedido.get("name")
            or pedido.get("clientName")
            or pedido.get("clientId")
            or pedido.get("policyArn")
            or ""
        )
        recurso = _nome_do_recurso(str(bruto))
    detalhe = str(pedido.get("policyName") or "") or (
        _nome_do_recurso(str(pedido["policyArn"])) if pedido.get("policyArn") and recurso != _nome_do_recurso(str(pedido["policyArn"])) else ""
    )
    quando = evento["EventTime"]
    quando = quando.astimezone(FUSO) if isinstance(quando, datetime) else _hora_do_github(str(quando))
    return MudancaNaConta(quando, str(evento.get("EventName") or detalhes.get("eventName", "")), recurso, detalhe, quem, rotina)


# ── QA: o que cada rodada imprime ─────────────────────────────────────────

# O log do GitHub começa cada linha com a hora ("2026-11-16T18:10:45.1234567Z ").
_HORA_DA_LINHA = re.compile(r"^\S+Z ")
# scripts/qa/fluxos_ponta_a_ponta.py (maria-langgraph-pp #502): o resumo de cada grupo e a linha de cada cenário que falhou.
CENARIOS_OK = re.compile(r"\*\*(\d+) de (\d+) cenários? OK\.\*\*")
CENARIO_QUE_FALHOU = re.compile(r"^\| (.+?) \| \*\*FALHOU\*\* \| (.*?) \|\s*$")
# migracao-specs/qa/qa_staging.py: "**20 de 20 OK.** Custo de IA: US$ 0.0052." e "- ❌ conferência (detalhe)".
RESUMO_DA_STAGING = re.compile(r"\*\*(\d+) de (\d+) OK\.\*\*\s*Custo de IA: ~?US\$ (\d+(?:[.,]\d+)?)")
CONFERENCIA_QUE_FALHOU = re.compile(r"^- ❌ (.+?)(?: \((.*)\))?\s*$")
# O comentário de 16/11 (PR #496) trouxe duas rodadas numa tabela: "| 1ª (09:50) | **11 de 18** | US$ 0,0105 |".
RODADA_NA_TABELA = re.compile(r"^\| (\d+)ª \((\d{2}):(\d{2})\) \| \*\*(\d+) de (\d+)\*\* \| ~?US\$ (\d+(?:[.,]\d+)?) \|")
COMMIT_NO_RESUMO = re.compile(r"commit `?([0-9a-f]{7,40})`?")
MOTIVO_NA_TABELA = re.compile(r"\*\*O que falhou[^*]*\*\*\s*(.+)")
# O detalhe vai à tela como veio do roteiro (dados inventados), cortado para caber na linha.
TAMANHO_DO_DETALHE = 300


def _dinheiro_do_texto(texto: str) -> float:
    return float(texto.replace(",", "."))


def ler_log_do_ponta_a_ponta(texto: str) -> tuple[int, int, list[tuple[str, str]]]:
    """Do log do job `ponta_a_ponta`: quantos cenários passaram, de quantos, e os que falharam."""
    passaram = total = 0
    falhas: list[tuple[str, str]] = []
    for bruta in texto.splitlines():
        linha = _HORA_DA_LINHA.sub("", bruta, count=1).strip()
        if achou := CENARIOS_OK.search(linha):
            passaram, total = passaram + int(achou.group(1)), total + int(achou.group(2))
        elif achou := CENARIO_QUE_FALHOU.match(linha):
            falhas.append((achou.group(1).strip(), achou.group(2).strip()[:TAMANHO_DO_DETALHE]))
    return passaram, total, falhas


def ler_comentario_da_staging(corpo: str, publicado: datetime, pr: int) -> tuple[list[RodadaDoQA], list[DefeitoDoQA]]:
    """As rodadas e os defeitos de um comentário "QA da staging" num PR para a staging.

    Entende o resumo do roteiro e a tabela de rodadas do comentário de 16/11. Um
    comentário que não traz nenhum dos dois não vira rodada."""
    commit = achou.group(1)[:7] if (achou := COMMIT_NO_RESUMO.search(corpo)) else ""
    linhas = corpo.splitlines()
    rodadas: list[RodadaDoQA] = []
    defeitos: list[DefeitoDoQA] = []
    if achou := RESUMO_DA_STAGING.search(corpo):
        rodada = RodadaDoQA(publicado, "staging", pr, commit, int(achou.group(1)), int(achou.group(2)), _dinheiro_do_texto(achou.group(3)))
        rodadas.append(rodada)
        for linha in linhas:
            if falhou := CONFERENCIA_QUE_FALHOU.match(linha.strip()):
                defeitos.append(DefeitoDoQA(publicado, "staging", falhou.group(1), (falhou.group(2) or "")[:TAMANHO_DO_DETALHE], pr, commit))
        return rodadas, defeitos
    motivo = next((m.group(1) for linha in linhas if (m := MOTIVO_NA_TABELA.match(linha.strip()))), "")
    for linha in linhas:
        if not (achou := RODADA_NA_TABELA.match(linha.strip())):
            continue
        quando = publicado.replace(hour=int(achou.group(2)), minute=int(achou.group(3)), second=0, microsecond=0)
        passaram, total = int(achou.group(4)), int(achou.group(5))
        rodadas.append(RodadaDoQA(quando, "staging", pr, commit, passaram, total, _dinheiro_do_texto(achou.group(6))))
        if passaram < total:
            cenario = f"{achou.group(1)}ª rodada: {contagem_de(total - passaram)} de {total} falharam"
            defeitos.append(DefeitoDoQA(quando, "staging", cenario, motivo[:TAMANHO_DO_DETALHE], pr, commit))
    return rodadas, defeitos


def contagem_de(quantas: int) -> str:
    return f"{quantas} conferência" if quantas == 1 else f"{quantas} conferências"


def marcar_resolvidos(rodadas: list[RodadaDoQA], defeitos: list[DefeitoDoQA]) -> list[DefeitoDoQA]:
    """Um defeito fica resolvido na primeira rodada seguinte que passou inteira: do
    mesmo PR, no ponta a ponta; qualquer uma, no QA da staging (ela testa a branch toda)."""

    def resolvido_em(defeito: DefeitoDoQA) -> datetime | None:
        seguintes = sorted(
            (r for r in rodadas if r.tipo == defeito.tipo and r.quando > defeito.quando and r.passou and (defeito.tipo == "staging" or r.pr == defeito.pr)),
            key=lambda r: r.quando,
        )
        return seguintes[0].quando if seguintes else None

    return [replace(d, resolvido_em=resolvido_em(d)) for d in defeitos]


# A etiqueta de custo que separa o gasto por aplicação (tela Custos, 01/12).
ETIQUETA_DA_APLICACAO = "Aplicacao"


# ── Skills: a árvore do repositório e a pasta .claude (03/12) ────────────

# Arquivos de src/maria/ia que não são uma função de IA: o ajuste do Qwen, que as funções usam.
NAO_SAO_FUNCOES_DE_IA = frozenset({"ajuste_qwen"})
TAMANHO_DA_DESCRICAO = 240


def modulos_da_arvore(ramo: str, caminhos: Iterable[str]) -> ModulosDaMaria:
    """Os módulos de src/maria pelos caminhos da árvore: fluxo e subgrafo são pastas com um
    graph.py; função de IA e integração são arquivos .py, menos os começados por "_"."""
    pastas: dict[str, set[str]] = {"fluxos": set(), "subgrafos": set()}
    arquivos: dict[str, set[str]] = {"ia": set(), "integracoes": set()}
    for caminho in caminhos:
        partes = caminho.split("/")
        if partes[:2] != ["src", "maria"]:
            continue
        if len(partes) == 5 and partes[2] in pastas and partes[4] == "graph.py":
            pastas[partes[2]].add(partes[3])
        elif len(partes) == 4 and partes[2] in arquivos and partes[3].endswith(".py"):
            nome = partes[3].removesuffix(".py")
            if not nome.startswith("_") and nome not in NAO_SAO_FUNCOES_DE_IA:
                arquivos[partes[2]].add(nome)
    return ModulosDaMaria(
        ramo, tuple(sorted(pastas["fluxos"])), tuple(sorted(pastas["subgrafos"])), tuple(sorted(arquivos["ia"])), tuple(sorted(arquivos["integracoes"]))
    )


def ferramenta_do_caminho(caminho: str) -> tuple[str, str] | None:
    """O nome e o tipo de um arquivo da pasta .claude; None para o que não é ferramenta
    (settings.json, um arquivo de apoio dentro da pasta de uma skill)."""
    if not caminho.startswith(".claude/"):
        return None
    partes = caminho.removeprefix(".claude/").split("/")
    if len(partes) == 3 and partes[0] == "skills" and partes[2] == "SKILL.md":
        return partes[1], "Skill"
    if len(partes) != 2 or partes[1].startswith("."):
        return None
    nome = partes[1].rsplit(".", 1)[0]
    if partes[0] == "agents" and partes[1].endswith(".md"):
        return nome, "Agente"
    if partes[0] == "commands" and partes[1].endswith(".md"):
        return nome, "Comando"
    if partes[0] == "hooks":
        return nome, "Gancho"
    return None


def _primeira_frase(texto: str) -> str:
    texto = " ".join(texto.split())
    frase = re.split(r"(?<=\.)\s", texto, maxsplit=1)[0].rstrip(".")
    return (frase[:1].upper() + frase[1:])[:TAMANHO_DA_DESCRICAO]


def descricao_da_ferramenta(texto: str) -> str:
    """A descrição de uma ferramenta, na primeira frase: o campo description do cabeçalho
    (skill, agente, comando) ou o comentário do topo do arquivo (gancho), sem o evento que
    o dispara ("PreToolUse (Edit|Write) — bloqueia..." vira "Bloqueia...")."""
    linhas = texto.splitlines()
    if linhas and linhas[0].strip() == "---":
        for i, linha in enumerate(linhas[1:], start=1):
            if linha.strip() == "---":
                break
            if linha.startswith("description:"):
                valor = linha.removeprefix("description:").strip()
                if valor in {"", ">", "|", ">-", "|-"}:
                    seguintes = []
                    for outra in linhas[i + 1 :]:
                        if not outra.startswith((" ", "\t")):
                            break
                        seguintes.append(outra.strip())
                    valor = " ".join(seguintes)
                return _primeira_frase(valor.strip("\"'"))
        return ""
    comentario: list[str] = []
    for linha in linhas:
        limpa = linha.strip()
        if limpa.startswith("#!"):
            continue
        if limpa.startswith(("//", "#")):
            comentario.append(limpa.lstrip("/#").strip())
        elif comentario or limpa:
            break
    junto = " ".join(comentario)
    return _primeira_frase(junto.split(" — ", 1)[1] if " — " in junto else junto)


class FonteReal:
    nome = "real"

    def __init__(self, cache: CacheEmDisco, agora: Callable[[], datetime] | None = None, github: GitHub | None = None) -> None:
        self._agora = agora or (lambda: datetime.now(FUSO))
        self._cache = cache
        self._github = github or GitHub()
        # "adaptive" e 5 tentativas (02/12): em produção, a leitura da infraestrutura hora a hora
        # foi recusada por ThrottlingException com 3 tentativas; o modo adaptativo espera e
        # reduz o ritmo quando a AWS pede, em vez de desistir.
        configuracao = Config(retries={"max_attempts": 5, "mode": "adaptive"}, max_pool_connections=20)
        # Um cliente por região: cada ambiente lê os logs e as métricas onde roda (fontes.REGIAO).
        regioes = {*fontes.REGIAO.values(), fontes.REGIAO_GLOBAL, fontes.REGIAO_DOS_ALARMES}
        sessoes = {r: boto3.Session(region_name=r) for r in regioes}
        self._logs_em = {r: s.client("logs", config=configuracao) for r, s in sessoes.items()}
        self._metricas_em = {r: s.client("cloudwatch", config=configuracao) for r, s in sessoes.items()}
        # Os alarmes, o CloudFront, a Lambda e o Bedrock da produção, cobrado na tela financeira.
        self._metricas = self._metricas_em[fontes.REGIAO_GLOBAL]
        self._trava = threading.Lock()
        self._trava_das_conferencias = threading.Lock()
        self._conferencias_lidas: tuple[float, dict[Ambiente, list[_LinhasDaConferencia]]] | None = None
        self._dimensoes: dict[Ambiente, list[dict[str, str]]] = {}
        self._bedrock: tuple[float, dict[date, GastoDeIA]] | None = None
        # O gasto de IA por hora de Brasília (Custos, régua do quadro de IA, 11/12): 1 minuto na memória, por mês.
        self._bedrock_por_hora: dict[date, tuple[float, dict[int, GastoDeIA]]] = {}
        # QA: uma execução do CI que terminou não muda; o que ela disse fica guardado pelo id.
        self._ponta_a_ponta_lido: dict[int, tuple[RodadaDoQA, list[DefeitoDoQA]] | None] = {}
        self._trava_do_qa = threading.Lock()

    # ── Leitura com estado ────────────────────────────────────────────────

    def _ler[T](self, fonte: Fonte, gerar: Callable[[datetime], T | None]) -> Leitura[T]:
        momento = self._agora()
        try:
            valor = gerar(momento)
        except FalhaDeLeitura as erro:
            return Leitura(None, Estado.INDISPONIVEL, fonte, momento, str(erro))
        except ClientError as erro:
            codigo = erro.response.get("Error", {}).get("Code", "")
            registro.warning("leitura recusada: %s (%s)", fonte.nome, codigo)
            negado = "AccessDenied" in codigo or "Unauthorized" in codigo
            motivo = "Falta permissão de leitura nesta fonte (pedido ao Ícaro)." if negado else "A AWS recusou a consulta agora."
            if codigo in CODIGOS_DE_CREDENCIAL:
                motivo = SEM_CREDENCIAL_DA_AWS
            return Leitura(None, Estado.INDISPONIVEL, fonte, momento, motivo)
        except ERROS_DE_CREDENCIAL as erro:
            registro.warning("leitura sem credencial da AWS: %s (%s)", fonte.nome, type(erro).__name__)
            return Leitura(None, Estado.INDISPONIVEL, fonte, momento, SEM_CREDENCIAL_DA_AWS)
        except (BotoCoreError, OSError, TimeoutError) as erro:
            registro.warning("leitura falhou: %s (%s)", fonte.nome, type(erro).__name__)
            return Leitura(None, Estado.INDISPONIVEL, fonte, momento, "A fonte não respondeu.")
        except Exception:
            # Resposta num formato que o painel não esperava: o quadro avisa, a tela segue.
            registro.exception("leitura com resposta inesperada: %s", fonte.nome)
            return Leitura(None, Estado.INDISPONIVEL, fonte, momento, "A resposta da fonte veio num formato que o painel não conhece.")
        if valor is None:
            return Leitura(None, Estado.VAZIO, fonte, momento)
        return Leitura(valor, Estado.OK, fonte, momento)

    # ── Logs Insights ─────────────────────────────────────────────────────

    def _consultar(self, ambientes: Iterable[Ambiente], inicio: datetime, fim: datetime, consulta: str, limite: int = 1000) -> list[dict[str, str]]:
        """A consulta nos grupos dos ambientes. A produção grava em duas regiões desde 26/11, e o
        Logs Insights não junta regiões numa consulta: roda uma por região, ao mesmo tempo, e junta
        as linhas (somando as contagens, dados/juntar.py)."""
        por_regiao: dict[str, list[str]] = {}
        for ambiente in ambientes:
            for regiao, grupo in fontes.GRUPOS_DE_LOGS[ambiente]:
                por_regiao.setdefault(regiao, []).append(grupo)
        if len(por_regiao) == 1:
            regiao, grupos = next(iter(por_regiao.items()))
            return self._consultar_em(regiao, grupos, inicio, fim, consulta, limite)
        with ThreadPoolExecutor(max_workers=len(por_regiao)) as rodando:
            partes = list(rodando.map(lambda item: self._consultar_em(item[0], item[1], inicio, fim, consulta, limite), por_regiao.items()))
        return juntar_regioes(consulta, partes, limite)

    def _consultar_em(self, regiao: str, grupos: list[str], inicio: datetime, fim: datetime, consulta: str, limite: int = 1000) -> list[dict[str, str]]:
        """A consulta ao Logs Insights em grupos de uma região, pelo nome do grupo (para quem não é um `Ambiente`)."""
        logs = self._logs_em[regiao]
        inicio = max(inicio, self._agora() - timedelta(days=fontes.DIAS_DO_REGISTRO))
        if fim <= inicio:
            return []
        try:
            qid = logs.start_query(logGroupNames=grupos, startTime=int(inicio.timestamp()), endTime=int(fim.timestamp()), queryString=consulta, limit=limite)[
                "queryId"
            ]
        except ClientError as erro:
            # Um grupo criado depois do fim pedido (o de São Paulo, no fim de novembro) faz a AWS
            # recusar a consulta inteira: ele fica de fora, e os outros grupos respondem (30/11).
            if erro.response.get("Error", {}).get("Code") != "MalformedQueryException" or "creation time" not in erro.response["Error"].get("Message", ""):
                raise
            if len(grupos) == 1:
                return []
            partes = [self._consultar_em(regiao, [grupo], inicio, fim, consulta, limite) for grupo in grupos]
            return juntar_regioes(consulta, partes, limite)
        prazo = relogio.monotonic() + ESPERA_DA_CONSULTA
        espera = 0.5
        while relogio.monotonic() < prazo:
            resposta = logs.get_query_results(queryId=qid)
            if resposta["status"] == "Complete":
                return [{c["field"]: c["value"] for c in linha if c["field"] != "@ptr"} for linha in resposta["results"]]
            if resposta["status"] in ("Failed", "Cancelled", "Timeout"):
                raise FalhaDeLeitura("A consulta aos logs falhou.")
            relogio.sleep(espera)
            espera = min(espera * 1.5, 3.0)
        try:
            logs.stop_query(queryId=qid)
        except ClientError:
            pass
        raise FalhaDeLeitura("A consulta aos logs passou de 60 segundos.")

    def _uma(self, ambientes: Iterable[Ambiente], inicio: datetime, fim: datetime, consulta: str) -> dict[str, str]:
        linhas = self._consultar(ambientes, inicio, fim, consulta)
        return linhas[0] if linhas else {}

    # ── Métricas ──────────────────────────────────────────────────────────

    def _serie(
        self,
        namespace: str,
        metrica: str,
        dimensoes: list[dict[str, str]],
        estatistica: str,
        periodo: int,
        inicio: datetime,
        fim: datetime,
        regiao: str = fontes.REGIAO_GLOBAL,
    ) -> list[tuple[datetime, float]]:
        resposta = self._metricas_em[regiao].get_metric_data(
            MetricDataQueries=[
                {
                    "Id": "m",
                    "MetricStat": {"Metric": {"Namespace": namespace, "MetricName": metrica, "Dimensions": dimensoes}, "Period": periodo, "Stat": estatistica},
                }
            ],
            StartTime=inicio,
            EndTime=fim,
            ScanBy="TimestampAscending",
        )
        resultado = resposta["MetricDataResults"][0]
        return [(t.astimezone(FUSO), float(v)) for t, v in zip(resultado["Timestamps"], resultado["Values"], strict=True)]

    def _dimensoes_do_balanceador(self, ambiente: Ambiente) -> list[dict[str, str]]:
        """TargetGroup e LoadBalancer pela lista de métricas: a descrição do
        balanceador é negada a esta credencial (levantamento de 26/10)."""
        with self._trava:
            if ambiente not in self._dimensoes:
                prefixo = f"targetgroup/{fontes.TARGET_GROUP[ambiente]}/"
                cliente = self._metricas_em[fontes.REGIAO[ambiente]]
                metricas = cliente.list_metrics(Namespace="AWS/ApplicationELB", MetricName="HealthyHostCount")["Metrics"]
                for m in metricas:
                    nomes = {d["Name"]: d["Value"] for d in m["Dimensions"]}
                    if nomes.get("TargetGroup", "").startswith(prefixo) and "LoadBalancer" in nomes and len(nomes) == 2:
                        self._dimensoes[ambiente] = [
                            {"Name": "TargetGroup", "Value": nomes["TargetGroup"]},
                            {"Name": "LoadBalancer", "Value": nomes["LoadBalancer"]},
                        ]
                        break
                else:
                    raise FalhaDeLeitura("O balanceador deste ambiente não aparece nas métricas.")
            return self._dimensoes[ambiente]

    def _servico(self, ambiente: Ambiente) -> list[dict[str, str]]:
        return [{"Name": "ClusterName", "Value": fontes.CLUSTER[ambiente]}, {"Name": "ServiceName", "Value": fontes.SERVICO_ECS[ambiente]}]

    def _ultimo(self, serie: list[tuple[datetime, float]]) -> float | None:
        return serie[-1][1] if serie else None

    # ── Agora ─────────────────────────────────────────────────────────────

    def saude_servico(self, ambiente: Ambiente) -> Leitura[SaudeServico]:
        def gerar(agora: datetime) -> SaudeServico:
            saudaveis = self._ultimo(
                self._serie(
                    "AWS/ApplicationELB",
                    "HealthyHostCount",
                    self._dimensoes_do_balanceador(ambiente),
                    "Minimum",
                    60,
                    agora - timedelta(minutes=10),
                    agora,
                    fontes.REGIAO[ambiente],
                )
            )
            if saudaveis is None:
                raise FalhaDeLeitura("O balanceador não mandou a contagem nos últimos 10 minutos.")
            desejados = self._ultimo(
                self._serie(
                    "ECS/ContainerInsights",
                    "DesiredTaskCount",
                    self._servico(ambiente),
                    "Maximum",
                    60,
                    agora - timedelta(minutes=10),
                    agora,
                    fontes.REGIAO[ambiente],
                )
            )
            return SaudeServico(int(saudaveis), int(desejados) if desejados is not None else 1)

        return self._ler(fontes.fonte_saude_servico(ambiente), gerar)

    def implantacoes_em_curso(self, ambiente: Ambiente) -> Leitura[int]:
        def gerar(agora: datetime) -> int:
            valor = self._ultimo(
                self._serie(
                    "ECS/ContainerInsights",
                    "DeploymentCount",
                    self._servico(ambiente),
                    "Maximum",
                    60,
                    agora - timedelta(minutes=10),
                    agora,
                    fontes.REGIAO[ambiente],
                )
            )
            if valor is None:
                raise FalhaDeLeitura("O ECS não mandou a contagem de implantações nos últimos 10 minutos.")
            return int(valor)

        return self._ler(fontes.fonte_implantacoes(ambiente), gerar)

    def ultimo_reinicio(self, ambiente: Ambiente) -> Leitura[datetime]:
        def gerar(agora: datetime) -> datetime | None:
            linha = self._uma(
                [ambiente], agora - timedelta(days=30), agora, "filter @message like /Application startup complete/ | stats max(@timestamp) as ultima"
            )
            return _instante(linha["ultima"]) if linha.get("ultima") else None

        return self._ler(fontes.fonte_ultimo_reinicio(ambiente), gerar)

    def resumo_do_dia(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[ResumoDoDia]:
        def gerar(agora: datetime) -> ResumoDoDia:
            linha = self._uma(
                [ambiente],
                *no_dia(dia or agora.date(), agora),
                'filter evento in ["atendimento_criado", "atendimento_finalizado", "verde_chamada", "pergunta_enviada", "atendimento_sem_checkpoint"]'
                ' | stats sum(evento = "atendimento_criado") as comecaram, sum(evento = "atendimento_finalizado") as terminaram,'
                ' sum(evento = "verde_chamada") as consultas, sum(evento = "verde_chamada" and resultado = "sucesso") as aceitas,'
                ' sum(evento = "pergunta_enviada") as perguntas, sum(evento = "atendimento_sem_checkpoint") as sem_checkpoint',
            )
            campos = ("comecaram", "terminaram", "consultas", "aceitas", "perguntas", "sem_checkpoint")
            return ResumoDoDia(*(_inteiro(linha, c) for c in campos))

        return self._ler(fontes.fonte_resumo_do_dia(ambiente, dia), gerar)

    # ── GitHub: conferência diária, rotinas, renovações ───────────────────

    def _linhas_da_conferencia(self, job: dict[str, Any], ambiente: Ambiente) -> _LinhasDaConferencia:
        """O que um job terminado disse. Job terminado não muda: fica guardado sem prazo."""
        chave = f"real:conferencia:{job['id']}"
        guardado = self._cache.ler(chave, self._agora())
        if isinstance(guardado, _LinhasDaConferencia):
            return guardado
        valida_ate = renovada_em = None
        container = False
        nome = NOME_NA_CONFERENCIA[ambiente]
        guardar = job.get("status") == "completed"
        try:
            texto = self._github.texto(f"actions/jobs/{job['id']}/logs")
        except urllib.error.HTTPError as erro:
            # O GitHub apaga o log com o tempo (410) ou não o tem (404): a execução
            # conta, sem as linhas. Outro erro do cliente sobe e vira "não deu para ler".
            if erro.code not in (404, 410) and erro.code < 500:
                raise
            # Erro do GitHub (5xx, 02/12: um 503 num log antigo derrubou a credencial inteira,
            # depois de 80 s): este job fica sem as linhas agora, sem guardar, e volta na próxima varredura.
            guardar = guardar and erro.code < 500
            texto = ""
        except (urllib.error.URLError, TimeoutError):
            guardar = False
            texto = ""
        # Só três linhas interessam; o resto do log nunca sai desta função.
        for linha in texto.splitlines():
            if (achou := LINHA_DE_STATUS.match(linha)) and achou.group(2) == nome:
                # "expiraEm=None": o token não dizia a validade naquele dia.
                try:
                    valida_ate = datetime.fromisoformat(achou.group(3)).astimezone(FUSO)
                except ValueError:
                    valida_ate = None
            elif (achou := LINHA_DE_RENOVACAO.match(linha)) and achou.group(2) == nome:
                renovada_em = _hora_do_github(achou.group(1))
            elif (achou := LINHA_DO_CONTAINER.match(linha)) and achou.group(2) == nome:
                container = True
        concluido = _hora_do_github(job["completed_at"]) if job.get("completed_at") else None
        resultado = _LinhasDaConferencia(concluido, job.get("conclusion") == "success", valida_ate, renovada_em, container)
        if guardar:
            self._cache.gravar(chave, resultado, None)
        return resultado

    def _conferencias(self, ambiente: Ambiente) -> list[_LinhasDaConferencia]:
        """As conferências diárias desde 19/09 para um ambiente, da mais nova para a mais velha.

        A credencial dos dois ambientes e as renovações saem da mesma varredura,
        feita uma vez a cada 5 minutos: quem chega durante a varredura espera por
        ela, em vez de repetir os pedidos ao GitHub."""
        with self._trava_das_conferencias:
            if self._conferencias_lidas is None or relogio.monotonic() - self._conferencias_lidas[0] > 300:
                self._conferencias_lidas = (relogio.monotonic(), self._varrer_conferencias())
            return self._conferencias_lidas[1][ambiente]

    def _varrer_conferencias(self) -> dict[Ambiente, list[_LinhasDaConferencia]]:
        execucoes = [e for e in self._github.execucoes("verificar-token-verde.yml", INICIO_DAS_ROTINAS) if e.get("status") == "completed"]

        def jobs(execucao: dict[str, Any]) -> list[dict[str, Any]]:
            # Execução terminada não muda: a lista de jobs fica guardada sem prazo.
            chave = f"real:jobs:{execucao['id']}"
            guardados = self._cache.ler(chave, self._agora())
            if isinstance(guardados, list):
                return guardados
            lista: list[dict[str, Any]] = self._github.json(f"actions/runs/{execucao['id']}/jobs").get("jobs", [])
            self._cache.gravar(chave, lista, None)
            return lista

        with ThreadPoolExecutor(max_workers=3) as grupo:
            todos = list(grupo.map(jobs, execucoes))
            resultado: dict[Ambiente, list[_LinhasDaConferencia]] = {}
            for ambiente in Ambiente:
                nome = NOME_NA_CONFERENCIA[ambiente]
                do_ambiente = [next((j for j in lista if f"({nome}," in j.get("name", "")), None) for lista in todos]
                resultado[ambiente] = list(grupo.map(lambda job, a=ambiente: self._linhas_da_conferencia(job, a), [j for j in do_ambiente if j]))
        return resultado

    def _do_renovador(self, ambiente: Ambiente, agora: datetime) -> list[tuple[datetime, str, datetime | None]]:
        """O que o comando de renovação do Visor registrou (momento, resultado, validade), do mais velho ao mais novo.

        O grupo só existe depois que o Terraform de `infra/renovador` for aplicado, e o papel da tarefa do painel
        precisa poder lê-lo. Enquanto isso, a tela segue só com o workflow: falha aqui não derruba a Credencial."""
        consulta = (
            f'filter evento = "renovacao_verde" and ambiente = "{fontes.AMBIENTE_NO_RENOVADOR[ambiente]}" '
            "| fields @timestamp as quando, resultado, validaAte | sort @timestamp asc"
        )
        try:
            linhas = self._consultar_em(
                fontes.REGIAO_DO_RENOVADOR, [fontes.GRUPO_DO_RENOVADOR], agora - timedelta(days=fontes.DIAS_DO_REGISTRO), agora, consulta
            )
        except (ClientError, FalhaDeLeitura):
            return []
        registros = []
        for linha in linhas:
            try:
                valida = datetime.fromisoformat(linha["validaAte"]).astimezone(FUSO) if linha.get("validaAte") else None
                registros.append((_instante(linha["quando"]), linha.get("resultado", ""), valida))
            except (KeyError, ValueError):
                continue
        return registros

    def credencial(self, ambiente: Ambiente) -> Leitura[Credencial]:
        def gerar(agora: datetime) -> Credencial:
            conferencias = self._conferencias(ambiente)
            do_renovador = self._do_renovador(ambiente, agora)
            # A validade mais recente entre as duas fontes: a conferência do workflow (até 1 dia de atraso) e o comando do Visor.
            validades = sorted(
                [(c.concluido_em, c.valida_ate) for c in conferencias if c.concluido_em is not None and c.valida_ate is not None]
                + [(quando, valida) for quando, _, valida in do_renovador if valida is not None],
                key=lambda v: v[0],
            )
            if not validades:
                raise FalhaDeLeitura("Nenhuma conferência diária desde 19/09 imprimiu a validade deste ambiente.")
            valida_ate = validades[-1][1]
            emitidas = [c.renovada_em for c in conferencias if c.renovada_em is not None] + [
                quando for quando, resultado, _ in do_renovador if resultado in RENOVOU
            ]
            emitida = max(emitidas) if emitidas else None
            linha = self._uma(
                [ambiente], agora - timedelta(days=30), agora, 'filter evento = "verde_chamada" and resultado = "sucesso" | stats max(@timestamp) as ultima'
            )
            ultima = conferencias[0] if conferencias else None
            conferidas = tuple(ValidadeConferida(quando, valida) for quando, valida in validades)
            return Credencial(
                emitida_em=emitida,
                valida_ate=valida_ate,
                ultima_aceita=_instante(linha["ultima"]) if linha.get("ultima") else None,
                ultima_conferencia=ultima.concluido_em if ultima else None,
                conferencia_passou=ultima.passou if ultima else None,
                conferidas=conferidas,
            )

        return self._ler(fontes.fonte_credencial(ambiente), gerar)

    def rotinas(self) -> Leitura[list[Rotina]]:
        def gerar(_: datetime) -> list[Rotina]:
            # As quatro rotinas vão juntas: em fila, a tela esperava a soma delas.
            with ThreadPoolExecutor(max_workers=len(ROTINAS)) as grupo:
                todas = list(grupo.map(lambda arquivo: self._github.execucoes(arquivo, INICIO_DAS_ROTINAS), ROTINAS))
            resultado = []
            for (_arquivo, nome), da_rotina in zip(ROTINAS.items(), todas, strict=True):
                execucoes = [e for e in da_rotina if e.get("status") == "completed"]
                passaram = sum(e.get("conclusion") == "success" for e in execucoes)
                falharam = sum(e.get("conclusion") == "failure" for e in execucoes)
                canceladas = sum(e.get("conclusion") == "cancelled" for e in execucoes)
                falhas = [e for e in execucoes if e.get("conclusion") == "failure"]
                falhando_desde = None
                # Da mais nova para trás: enquanto falha, recua o começo da sequência.
                for e in execucoes:
                    if e.get("conclusion") == "failure":
                        falhando_desde = _hora_do_github(e["created_at"])
                    elif e.get("conclusion") == "success":
                        break
                ultima_falha = _hora_do_github(falhas[0]["created_at"]) if falhas else None
                resultado.append(Rotina(nome, INICIO_DAS_ROTINAS, passaram, falharam, falhando_desde, canceladas=canceladas, ultima_falha=ultima_falha))
            return resultado

        return self._ler(fontes.fonte_rotinas(), gerar)

    def renovacoes(self) -> Leitura[list[Renovacao]]:
        def gerar(_: datetime) -> list[Renovacao]:
            renovacoes = [
                Renovacao(ambiente, c.renovada_em, c.container_novo_no_ar)
                for ambiente in Ambiente
                for c in self._conferencias(ambiente)
                if c.renovada_em is not None
            ]
            for ambiente in Ambiente:
                renovacoes += [
                    Renovacao(ambiente, quando, resultado == "renovada")
                    for quando, resultado, _ in self._do_renovador(ambiente, self._agora())
                    if resultado in RENOVOU
                ]
            return sorted(renovacoes, key=lambda r: r.momento)

        return self._ler(fontes.fonte_renovacoes(), gerar)

    # ── GitHub: QA ────────────────────────────────────────────────────────

    def _rodada_do_ponta_a_ponta(self, execucao: dict[str, Any], pr_da_branch: dict[str, int]) -> tuple[RodadaDoQA, list[DefeitoDoQA]] | None:
        """A rodada do job `ponta_a_ponta` de uma execução do CI; None se ela não tem o job (antes de 16/11).

        O GitHub só liga a execução ao PR enquanto ele está aberto (`pull_requests`):
        depois do merge, o PR vem pela branch (`pr_da_branch`)."""
        with self._trava_do_qa:
            if execucao["id"] in self._ponta_a_ponta_lido:
                return self._ponta_a_ponta_lido[execucao["id"]]
        # Uma execução que terminou não muda: o resultado fica no cache em disco, dividido pelos processos, e a
        # tela não relê os jobs de todas as execuções desde 13/11 a cada vez que o processo sobe (07/12).
        chave = f"qa-ponta-a-ponta:{execucao['id']}"
        guardado = self._cache.ler_mesmo_vencida(chave)
        if guardado is not None:
            with self._trava_do_qa:
                self._ponta_a_ponta_lido[execucao["id"]] = guardado[0]
            return guardado[0]  # type: ignore[no-any-return]
        try:
            jobs: list[dict[str, Any]] = self._github.json(f"actions/runs/{execucao['id']}/jobs").get("jobs", [])
            job = next((j for j in jobs if j.get("name") == "ponta_a_ponta" and j.get("conclusion") in ("success", "failure")), None)
            log = None
            if job is not None:
                try:
                    log = self._github.texto(f"actions/jobs/{job['id']}/logs")
                except urllib.error.HTTPError as erro:
                    # O GitHub apaga o log com o tempo (410) ou não o tem (404): a rodada fica pelo resultado do job.
                    if erro.code not in (404, 410):
                        raise
        except (urllib.error.HTTPError, FalhaDeLeitura, OSError) as erro:
            # 07/12: um 502 do GitHub numa execução derrubava a tela QA inteira. Agora essa execução fica de fora
            # desta leitura, sem ir para o cache, e volta na próxima.
            registro.warning("QA: não li a execução %s do CI (%s); fica para a próxima leitura", execucao["id"], type(erro).__name__)
            return None
        resultado: tuple[RodadaDoQA, list[DefeitoDoQA]] | None = None
        if job is not None:
            passaram, total, falhas = ler_log_do_ponta_a_ponta(log) if log is not None else (0, 0, [])
            quando = _hora_do_github(job.get("completed_at") or execucao["created_at"])
            prs = execucao.get("pull_requests") or []
            pr = prs[0]["number"] if prs else pr_da_branch.get(str(execucao.get("head_branch")))
            commit = str(execucao.get("head_sha", ""))[:7]
            if job["conclusion"] == "failure" and not falhas:
                falhas = [("A Maria não chegou aos cenários", "o job falhou antes do roteiro (subida do Docker ou da Maria); ver o log do job")]
            rodada = RodadaDoQA(quando, "ponta_a_ponta", pr, commit, passaram, total, 0.0)
            resultado = (rodada, [DefeitoDoQA(quando, "ponta_a_ponta", nome, detalhe, pr, commit) for nome, detalhe in falhas])
        with self._trava_do_qa:
            self._ponta_a_ponta_lido[execucao["id"]] = resultado
        self._cache.gravar(chave, resultado, None)
        return resultado

    def _rodadas_da_staging(self, prs: list[dict[str, Any]]) -> tuple[list[RodadaDoQA], list[DefeitoDoQA]]:
        desde = datetime.combine(fontes.INICIO_DO_QA, time(), tzinfo=FUSO)
        recentes = [p for p in prs if (p.get("base") or {}).get("ref") == "staging" and _hora_do_github(p["created_at"]) >= desde - timedelta(days=1)]

        def do_pr(pr: dict[str, Any]) -> tuple[list[RodadaDoQA], list[DefeitoDoQA]]:
            rodadas: list[RodadaDoQA] = []
            defeitos: list[DefeitoDoQA] = []
            comentarios: list[dict[str, Any]] = self._github.json(f"issues/{pr['number']}/comments", {"per_page": 100})
            for comentario in comentarios:
                corpo = comentario.get("body") or ""
                if "QA da staging" not in corpo:
                    continue
                r, d = ler_comentario_da_staging(corpo, _hora_do_github(comentario["created_at"]), pr["number"])
                rodadas += r
                defeitos += d
            return rodadas, defeitos

        rodadas: list[RodadaDoQA] = []
        defeitos: list[DefeitoDoQA] = []
        with ThreadPoolExecutor(max_workers=3) as grupo:
            for r, d in grupo.map(do_pr, recentes):
                rodadas += r
                defeitos += d
        return rodadas, defeitos

    def qa(self) -> Leitura[QA]:
        def gerar(_: datetime) -> QA | None:
            execucoes = [e for e in self._github.execucoes("ci.yml", fontes.INICIO_DO_QA) if e.get("status") == "completed"]
            # Os 100 PRs mais novos: dão o PR de cada branch e os PRs para a staging, numa leitura só.
            prs: list[dict[str, Any]] = self._github.json("pulls", {"state": "all", "per_page": 100, "sort": "created", "direction": "desc"})
            pr_da_branch: dict[str, int] = {}
            for p in prs:  # do mais novo para o mais velho: a branch fica com o PR mais novo dela
                pr_da_branch.setdefault(p["head"]["ref"], p["number"])
            with ThreadPoolExecutor(max_workers=3) as grupo:
                do_ci = [r for r in grupo.map(lambda e: self._rodada_do_ponta_a_ponta(e, pr_da_branch), execucoes) if r is not None]
            da_staging = self._rodadas_da_staging(prs)
            rodadas = sorted([r for r, _ in do_ci] + da_staging[0], key=lambda r: r.quando, reverse=True)
            if not rodadas:
                return None
            defeitos = marcar_resolvidos(rodadas, [d for _, ds in do_ci for d in ds] + da_staging[1])
            return QA(tuple(rodadas), tuple(sorted(defeitos, key=lambda d: d.quando, reverse=True)))

        return self._ler(fontes.fonte_qa(), gerar)

    def alertas_de_codigo(self) -> Leitura[list[AlertaDeCodigo]]:
        def gerar(_: datetime) -> list[AlertaDeCodigo]:
            try:
                alertas: list[dict[str, Any]] = self._github.json("code-scanning/alerts", {"state": "open", "per_page": 100})
            except urllib.error.HTTPError as erro:
                if erro.code in (403, 404):
                    raise FalhaDeLeitura("O login do GitHub desta máquina não lê os alertas do CodeQL (precisa da permissão security_events).") from erro
                raise
            resultado = []
            for alerta in alertas:
                regra = alerta.get("rule") or {}
                onde = (alerta.get("most_recent_instance") or {}).get("location") or {}
                resultado.append(
                    AlertaDeCodigo(
                        regra=regra.get("description") or regra.get("id") or "regra sem nome",
                        gravidade=regra.get("security_severity_level") or regra.get("severity") or "sem gravidade",
                        arquivo=onde.get("path", ""),
                        linha=int(onde.get("start_line") or 0),
                        desde=_hora_do_github(alerta["created_at"]),
                    )
                )
            return resultado

        return self._ler(fontes.fonte_alertas_de_codigo(), gerar)

    def tom_da_ia(self) -> Leitura[TomDaIA]:
        def gerar(_: datetime) -> TomDaIA | None:
            comentarios: list[dict[str, Any]] = self._github.json(f"issues/{fontes.ISSUE_DO_TOM}/comments", {"per_page": 100})
            do_tom = [c for c in comentarios if fontes.MARCA_DO_TOM in (c.get("body") or "")]
            if not do_tom:
                return None
            tom = ler_comentario_do_tom(do_tom[-1]["body"])
            issues: list[dict[str, Any]] = self._github.json("issues", {"state": "all", "per_page": 100, "sort": "created", "direction": "desc"})
            notas = [
                nota
                for issue in issues
                if str(issue.get("title", "")).startswith(TITULO_DAS_NOTAS) and "pull_request" not in issue
                for nota in ler_notas(issue.get("body") or "", (issue.get("user") or {}).get("login", ""), _hora_do_github(issue["created_at"]))
            ]
            return replace(tom, notas=tuple(notas))

        return self._ler(fontes.fonte_tom_da_ia(), gerar)

    def tom_na_producao(self) -> Leitura[list[TomNaProducao]]:
        consulta = (
            'filter evento = "desambiguacao_tom" | stats count(*) as perguntas, sum(temAcolhimento) as acolhimento,'
            " sum(ateLimiteDePalavras) as curtas, sum(terminaEmPergunta) as termina, sum(ofereceAlternativas) as alternativas,"
            " sum(semTermoTecnico) as sem_tecnico, sum(comEmoji) as com_emoji, sum(emojiTirado) as emoji_tirado,"
            " sum(temaSensivel) as sensiveis, avg(palavras) as media_de_palavras by modelo"
        )

        def de_um_lugar(lugar: tuple[str, str, str], inicio: datetime, fim: datetime) -> list[TomNaProducao]:
            onde, regiao, grupo = lugar
            try:
                linhas = self._consultar_em(regiao, [grupo], inicio, fim, consulta)
            except ClientError as erro:
                # O grupo da produção em São Paulo pode ainda não existir: o lugar fica de fora, sem derrubar os outros.
                if "ResourceNotFound" in erro.response.get("Error", {}).get("Code", ""):
                    return []
                raise
            return [
                TomNaProducao(
                    onde,
                    linha.get("modelo", ""),
                    _inteiro(linha, "perguntas"),
                    _inteiro(linha, "acolhimento"),
                    _inteiro(linha, "curtas"),
                    _inteiro(linha, "termina"),
                    _inteiro(linha, "alternativas"),
                    _inteiro(linha, "sem_tecnico"),
                    _inteiro(linha, "com_emoji"),
                    _inteiro(linha, "emoji_tirado"),
                    _inteiro(linha, "sensiveis"),
                    round(_real(linha, "media_de_palavras"), 1),
                )
                for linha in linhas
                if _inteiro(linha, "perguntas")
            ]

        def gerar(agora: datetime) -> list[TomNaProducao] | None:
            inicio = agora - timedelta(days=fontes.DIAS_DO_REGISTRO)
            with ThreadPoolExecutor(max_workers=len(fontes.ONDE_O_TOM_E_LIDO)) as grupo:
                por_lugar = list(grupo.map(lambda lugar: de_um_lugar(lugar, inicio, agora), fontes.ONDE_O_TOM_E_LIDO))
            todos = [t for lugar in por_lugar for t in lugar]
            return todos or None

        return self._ler(fontes.fonte_tom_na_producao(), gerar)

    # ── Verde ─────────────────────────────────────────────────────────────

    def _verde_por_dia(self, ambiente: Ambiente, agora: datetime, quantos: int) -> list[DiaDoVerde]:
        hoje = agora.date()
        return self._verde_entre(ambiente, hoje - timedelta(days=quantos - 1), hoje, agora)

    def _verde_entre(self, ambiente: Ambiente, primeiro: date, ultimo: date, agora: datetime) -> list[DiaDoVerde]:
        dias = [primeiro + timedelta(days=n) for n in range((ultimo - primeiro).days + 1)]
        linhas = self._consultar(
            [ambiente],
            inicio_do_dia(dias[0]),
            min(inicio_do_dia(dias[-1] + timedelta(days=1)), agora),
            'filter evento = "verde_chamada" | stats sum(resultado = "sucesso") as aceitas, sum(status = 401 or status = 403) as recusadas,'
            # O resto, aberto: processo que não existe (400, 404, 422) e consulta que não voltou (sem status).
            ' sum(tipoErro = "nao_encontrado") as nao_achou, sum(resultado = "erro") as sem_resposta,'
            " count(*) as total by datefloor(fromMillis(toMillis(@timestamp) - 10800000), 1d) as dia",
        )
        por_dia = {date.fromisoformat(linha["dia"][:10]): linha for linha in linhas if linha.get("dia")}
        resultado = []
        for dia in dias:
            linha = por_dia.get(dia, {})
            aceitas, recusadas, total = _inteiro(linha, "aceitas"), _inteiro(linha, "recusadas"), _inteiro(linha, "total")
            outras = max(total - aceitas - recusadas, 0)
            resultado.append(DiaDoVerde(dia, aceitas, recusadas, outras, _inteiro(linha, "nao_achou"), _inteiro(linha, "sem_resposta")))
        return resultado

    def verde_por_dia(self, ambiente: Ambiente) -> Leitura[list[DiaDoVerde]]:
        return self._ler(fontes.fonte_verde_por_dia(ambiente), lambda agora: self._verde_por_dia(ambiente, agora, fontes.DIAS_DO_GRAFICO_DO_VERDE))

    def _resultado_do_verde(self, ambientes: list[Ambiente], inicio: datetime, fim: datetime) -> ResultadoDoVerde:
        # RG sem pessoa: o Verde responde 200 com dados vazios, e a consulta sai
        # como sucesso (src/maria/integracoes/verde.py:267). A busca que não achou
        # a pessoa só aparece no encerramento, com o motivo rg_nao_encontrado.
        linha = self._uma(
            ambientes,
            inicio,
            fim,
            'filter evento in ["verde_chamada", "atendimento_finalizado"]'
            ' | stats sum(evento = "verde_chamada" and resultado = "sucesso") as aceitas,'
            ' sum(evento = "verde_chamada" and (status = 401 or status = 403)) as recusadas,'
            ' sum(evento = "verde_chamada" and (tipoErro = "auth_ou_infra" or tipoErro = "timeout")) as infra,'
            ' sum(motivoHandoff = "rg_nao_encontrado") as nao_achou',
        )
        recusadas = _inteiro(linha, "recusadas")
        # As recusas da credencial também saem como auth_ou_infra: o erro do Verde é o resto. A demora (prazo
        # estourado) sai como timeout desde a maria-langgraph-pp #344; antes saía como auth_ou_infra.
        return ResultadoDoVerde(_inteiro(linha, "aceitas"), recusadas, max(_inteiro(linha, "infra") - recusadas, 0), _inteiro(linha, "nao_achou"))

    def resultado_do_verde(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[ResultadoDoVerde]:
        def gerar(agora: datetime) -> ResultadoDoVerde:
            inicio, fim = no_dia(dia, agora) if dia else (agora - timedelta(days=7), agora)
            return self._resultado_do_verde([ambiente], inicio, fim)

        return self._ler(fontes.fonte_resultado_do_verde(ambiente, dia), gerar)

    def duracao_do_verde(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[list[DuracaoDoVerde]]:
        def gerar(agora: datetime) -> list[DuracaoDoVerde] | None:
            linhas = self._consultar(
                [ambiente],
                *(no_dia(dia, agora) if dia else (agora - timedelta(days=7), agora)),
                'filter evento = "verde_chamada" and ispresent(duracaoMs) | stats count(*) as n, avg(duracaoMs) as media, max(duracaoMs) as maximo by chamada | sort n desc',
            )
            duracoes = [
                DuracaoDoVerde(linha.get("chamada", "?"), _inteiro(linha, "n"), _real(linha, "media") / 1000, _real(linha, "maximo") / 1000) for linha in linhas
            ]
            return duracoes or None

        return self._ler(fontes.fonte_duracao_do_verde(ambiente, dia), gerar)

    def incidentes_de_credencial(self) -> Leitura[list[IncidenteDeCredencial]]:
        def gerar(agora: datetime) -> list[IncidenteDeCredencial]:
            # Os dois ambientes vão juntos: em fila, a tela esperava a soma deles.
            with ThreadPoolExecutor(max_workers=len(Ambiente)) as grupo:
                por_ambiente = list(grupo.map(lambda ambiente: self._incidentes(ambiente, agora), Ambiente))
            return sorted((i for lista in por_ambiente for i in lista), key=lambda i: i.inicio)

        return self._ler(fontes.fonte_incidentes(), gerar)

    def _incidentes(self, ambiente: Ambiente, agora: datetime) -> list[IncidenteDeCredencial]:
        """Blocos de recusa: horas com recusa, até a primeira hora com consulta aceita."""
        linhas = self._consultar(
            [ambiente],
            agora - timedelta(days=30),
            agora,
            'filter evento = "verde_chamada" | stats sum(status = 401 or status = 403) as recusadas, sum(resultado = "sucesso") as aceitas by bin(1h) as hora',
            limite=10000,
        )
        horas = sorted((_instante(linha["hora"]), _inteiro(linha, "recusadas"), _inteiro(linha, "aceitas")) for linha in linhas if linha.get("hora"))
        blocos: list[tuple[datetime, datetime]] = []
        inicio = ultima_recusa = None
        for hora, recusadas, aceitas in horas:
            if recusadas and inicio is None:
                inicio = hora
            if recusadas:
                ultima_recusa = hora
            if inicio is not None and ultima_recusa is not None and aceitas and not recusadas:
                blocos.append((inicio, ultima_recusa))
                inicio = ultima_recusa = None
        if inicio is not None and ultima_recusa is not None:
            blocos.append((inicio, ultima_recusa))

        def detalhar(bloco: tuple[datetime, datetime]) -> IncidenteDeCredencial | None:
            comeco, fim_das_recusas = bloco
            # Os horários exatos, já que as horas acima são cheias, e as conversas que
            # bateram na recusa: o chatId só é contado, e não sai da consulta.
            exato = self._uma(
                [ambiente],
                comeco,
                fim_das_recusas + timedelta(hours=1),
                'filter evento = "verde_chamada" and (status = 401 or status = 403)'
                " | stats min(@timestamp) as ini, max(@timestamp) as fim, count(*) as n, count_distinct(chatId) as conversas",
            )
            if _inteiro(exato, "n") < RECUSAS_PARA_INCIDENTE or not exato.get("ini"):
                return None
            ultima = _instante(exato["fim"])
            volta = self._uma([ambiente], ultima, agora, 'filter evento = "verde_chamada" and resultado = "sucesso" | stats min(@timestamp) as volta')
            return IncidenteDeCredencial(
                ambiente, _instante(exato["ini"]), _instante(volta["volta"]) if volta.get("volta") else None, _inteiro(exato, "n"), _inteiro(exato, "conversas")
            )

        if not blocos:
            return []
        # Cada bloco tem as suas duas consultas, em fila; os blocos vão juntos.
        with ThreadPoolExecutor(max_workers=min(len(blocos), 4)) as grupo:
            return [i for i in grupo.map(detalhar, blocos) if i is not None]

    # ── Sistema ───────────────────────────────────────────────────────────

    def tempo_de_resposta(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[TempoDeResposta]:
        def gerar(agora: datetime) -> TempoDeResposta | None:
            # Só as rotas de atendimento: a checagem de saúde e a varredura de robôs
            # respondem em 1 milissegundo e esconderiam a demora de quem conversa.
            linha = self._uma(
                [ambiente],
                *(no_dia(dia, agora) if dia else (agora - timedelta(hours=24), agora)),
                'filter msg in ["incoming request", "request completed"]'
                " | stats earliest(req.url) as caminho, max(responseTime) as ms by reqId, hostname, pid"
                " | filter caminho like /^\\/atendimentos/ and ispresent(ms)"
                " | stats count(*) as n, pct(ms, 50) as metade, pct(ms, 90) as nove, max(ms) as maxima",
            )
            if not _inteiro(linha, "n"):
                return None
            return TempoDeResposta(_inteiro(linha, "n"), _real(linha, "metade") / 1000, _real(linha, "nove") / 1000, _real(linha, "maxima") / 1000)

        return self._ler(fontes.fonte_tempo_de_resposta(ambiente, dia), gerar)

    def respostas_com_erro(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[RespostasComErro]:
        def gerar(agora: datetime) -> RespostasComErro:
            # Liga a linha de entrada (caminho) à de saída (código) pela mesma requisição.
            # O identificador e o endereço de quem pediu nunca saem da consulta.
            linhas = self._consultar(
                [ambiente],
                *(no_dia(dia, agora) if dia else (agora - timedelta(hours=24), agora)),
                'filter msg in ["incoming request", "request completed"]'
                " | stats earliest(req.url) as caminho, max(res.statusCode) as codigo by reqId, hostname, pid"
                " | filter codigo >= 400"
                " | stats count(*) as n by codigo >= 500 as do_servidor, caminho like /^\\/(atendimentos|webhook)/ as da_api",
            )
            de_gente = de_robo = de_servidor = 0
            for linha in linhas:
                n = _inteiro(linha, "n")
                if linha.get("do_servidor") == "1":
                    de_servidor += n
                elif linha.get("da_api") == "1":
                    de_gente += n
                else:
                    de_robo += n
            return RespostasComErro(de_gente, de_robo, de_servidor)

        return self._ler(fontes.fonte_respostas_com_erro(ambiente, dia), gerar)

    # ── Inteligência artificial (Bedrock) ─────────────────────────────────

    def _modelos_do_bedrock(self, regiao: str) -> list[str]:
        """Os modelos com métrica de tokens numa região (a métrica lista as 2 últimas semanas),
        mais os que o histórico do custo precisa mesmo sem uso recente."""
        listados = {
            d["Value"]
            for pagina in self._metricas_em[regiao].get_paginator("list_metrics").paginate(Namespace="AWS/Bedrock", MetricName="InputTokenCount")
            for m in pagina["Metrics"]
            for d in m["Dimensions"]
            if d["Name"] == "ModelId"
        }
        return sorted(listados | {m for r, m in fontes.MODELOS_SEMPRE_LIDOS if r == regiao})

    def _bedrock_por_dia(self) -> dict[date, GastoDeIA]:
        """Tokens por dia de Brasília, nos últimos 400 dias, de cada modelo da conta nas duas
        regiões (30/11: a produção conversa com o Qwen em São Paulo desde 26/11).

        A métrica guarda o dado de 1 hora por 455 dias. Uma chamada por região traz o ano
        inteiro, e o resultado vale 1 minuto na memória: as dezenas de dias que a tela
        financeira pede saem dela, e não de uma chamada cada."""
        with self._trava:
            if self._bedrock is not None and relogio.monotonic() - self._bedrock[0] < 60:
                return self._bedrock[1]
        agora = self._agora()
        inicio = inicio_do_dia(agora.date() - timedelta(days=400))
        por_dia: dict[date, dict[tuple[str, str], list[int]]] = {}
        for regiao in fontes.REGIOES_DO_BEDROCK:
            modelos = self._modelos_do_bedrock(regiao)
            consultas = [
                {
                    "Id": f"m{i}_{lado}",
                    "MetricStat": {
                        "Metric": {"Namespace": "AWS/Bedrock", "MetricName": metrica, "Dimensions": [{"Name": "ModelId", "Value": modelo}]},
                        "Period": 86400,
                        "Stat": "Sum",
                    },
                }
                for i, modelo in enumerate(modelos)
                for lado, metrica in (("e", "InputTokenCount"), ("s", "OutputTokenCount"))
            ]
            paginas = self._metricas_em[regiao].get_paginator("get_metric_data").paginate(MetricDataQueries=consultas, StartTime=inicio, EndTime=agora)
            for pagina in paginas:
                for serie in pagina["MetricDataResults"]:
                    indice, lado = serie["Id"][1:].split("_")
                    chave = (regiao, modelos[int(indice)])
                    for instante, valor in zip(serie["Timestamps"], serie["Values"], strict=True):
                        tokens = por_dia.setdefault(instante.astimezone(FUSO).date(), {}).setdefault(chave, [0, 0])
                        tokens[0 if lado == "e" else 1] += int(valor)
        dias = {}
        for dia, modelos_do_dia in por_dia.items():
            lista = tuple(TokensDoModelo(r, m, e, s) for (r, m), (e, s) in sorted(modelos_do_dia.items()))
            busca = sum(t.entrada for t in lista if "embed" in t.modelo)
            conversa = [t for t in lista if "embed" not in t.modelo]
            dias[dia] = GastoDeIA(dia, sum(t.entrada for t in conversa), sum(t.saida for t in conversa), busca, lista)
        with self._trava:
            self._bedrock = (relogio.monotonic(), dias)
        return dias

    def _chamadas_de_conversa(self, inicio: datetime, agora: datetime) -> dict[date, int]:
        """Chamadas por dia aos modelos de conversa da produção, somadas das duas regiões."""
        chamadas: dict[date, int] = {}
        for regiao, modelo in fontes.MODELOS_DE_CONVERSA:
            dimensoes = [{"Name": "ModelId", "Value": modelo}]
            for t, v in self._serie("AWS/Bedrock", "Invocations", dimensoes, "Sum", 86400, inicio, agora, regiao):
                dia = t.astimezone(FUSO).date()
                chamadas[dia] = chamadas.get(dia, 0) + int(v)
        return chamadas

    def tokens_por_dia(self) -> Leitura[list[TokensDoDia]]:
        def gerar(agora: datetime) -> list[TokensDoDia]:
            hoje = agora.date()
            inicio = inicio_do_dia(hoje - timedelta(days=fontes.DIAS_DO_CUSTO - 1))
            chamadas = self._chamadas_de_conversa(inicio, agora)
            gastos = self._bedrock_por_dia()
            dias = [hoje - timedelta(days=n) for n in range(fontes.DIAS_DO_CUSTO - 1, -1, -1)]
            vazio = GastoDeIA(hoje, 0, 0, 0)
            return [TokensDoDia(d, gastos.get(d, vazio).lido, gastos.get(d, vazio).escrito, chamadas.get(d, 0)) for d in dias]

        return self._ler(fontes.fonte_tokens_por_dia(), gerar)

    def gasto_do_dia(self, dia: date) -> Leitura[GastoDeIA]:
        # Dia sem ponto na métrica é dia sem gasto: a AWS não grava zero.
        return self._ler(fontes.fonte_gasto_de_ia(), lambda _: self._bedrock_por_dia().get(dia, GastoDeIA(dia, 0, 0, 0)))

    def gasto_da_ia_por_hora(self, mes: date) -> Leitura[dict[int, GastoDeIA]]:
        """Os tokens do mês somados por hora de Brasília (0 a 23), de todos os dias. A métrica guarda o dado
        de 1 hora por 455 dias: uma chamada por região, com até 744 pontos por série."""

        def gerar(agora: datetime) -> dict[int, GastoDeIA]:
            primeiro = mes.replace(day=1)
            with self._trava:
                guardado = self._bedrock_por_hora.get(primeiro)
                if guardado is not None and relogio.monotonic() - guardado[0] < 60:
                    return guardado[1]
            inicio = inicio_do_dia(primeiro)
            seguinte = date(primeiro.year + primeiro.month // 12, primeiro.month % 12 + 1, 1)
            fim = min(inicio_do_dia(seguinte), agora)
            por_hora: dict[int, dict[tuple[str, str], list[int]]] = {}
            for regiao in fontes.REGIOES_DO_BEDROCK:
                modelos = self._modelos_do_bedrock(regiao)
                consultas = [
                    {
                        "Id": f"m{i}_{lado}",
                        "MetricStat": {
                            "Metric": {"Namespace": "AWS/Bedrock", "MetricName": metrica, "Dimensions": [{"Name": "ModelId", "Value": modelo}]},
                            "Period": 3600,
                            "Stat": "Sum",
                        },
                    }
                    for i, modelo in enumerate(modelos)
                    for lado, metrica in (("e", "InputTokenCount"), ("s", "OutputTokenCount"))
                ]
                if not consultas or fim <= inicio:
                    continue
                paginas = self._metricas_em[regiao].get_paginator("get_metric_data").paginate(MetricDataQueries=consultas, StartTime=inicio, EndTime=fim)
                for pagina in paginas:
                    for serie in pagina["MetricDataResults"]:
                        indice, lado = serie["Id"][1:].split("_")
                        chave = (regiao, modelos[int(indice)])
                        for instante, valor in zip(serie["Timestamps"], serie["Values"], strict=True):
                            tokens = por_hora.setdefault(instante.astimezone(FUSO).hour, {}).setdefault(chave, [0, 0])
                            tokens[0 if lado == "e" else 1] += int(valor)
            horas = {}
            for hora, modelos_da_hora in por_hora.items():
                lista = tuple(TokensDoModelo(r, m, e, s) for (r, m), (e, s) in sorted(modelos_da_hora.items()))
                busca = sum(t.entrada for t in lista if "embed" in t.modelo)
                conversa = [t for t in lista if "embed" not in t.modelo]
                horas[hora] = GastoDeIA(primeiro, sum(t.entrada for t in conversa), sum(t.saida for t in conversa), busca, lista)
            with self._trava:
                self._bedrock_por_hora[primeiro] = (relogio.monotonic(), horas)
            return horas

        return self._ler(fontes.fonte_gasto_de_ia(), gerar)

    def gasto_do_mes(self, mes: date) -> Leitura[GastoDeIA]:
        def gerar(_: datetime) -> GastoDeIA:
            primeiro = mes.replace(day=1)
            return somar_gastos(primeiro, (g for d, g in self._bedrock_por_dia().items() if (d.year, d.month) == (primeiro.year, primeiro.month)))

        return self._ler(fontes.fonte_gasto_de_ia(), gerar)

    def gasto_por_assunto(self, ambiente: Ambiente, dia: date) -> Leitura[list[GastoDoAssunto]]:
        def gerar(agora: datetime) -> list[GastoDoAssunto]:
            fim = min(inicio_do_dia(dia + timedelta(days=1)), agora)
            eventos = ", ".join(f'"{e}"' for e in ("atendimento_finalizado", *EVENTOS_DO_ORQUESTRADOR))
            linhas = self._consultar(
                [ambiente],
                inicio_do_dia(dia),
                fim,
                f"filter evento in [{eventos}]"
                " | stats count(*) as n, sum(tokensGastos.input) as lido, sum(tokensGastos.output) as escrito,"
                " sum(tokensGastosTotal) as so_total by evento, fluxoId",
            )
            total: dict[Assunto, list[int]] = {}
            for linha in linhas:
                if linha.get("evento") == "atendimento_finalizado":
                    assunto = ASSUNTO_DO_FLUXO.get(linha.get("fluxoId", ""), Assunto.OUTROS)
                    soma = total.setdefault(assunto, [0, 0, 0, 0])
                    soma[0] += _inteiro(linha, "n")
                    soma[1] += _inteiro(linha, "lido")
                    soma[2] += _inteiro(linha, "escrito")
                else:
                    soma = total.setdefault(Assunto.TRIAGEM, [0, 0, 0, 0])
                    # Triagem que terminou: identificou, redirecionou ou não entendeu.
                    if linha.get("evento") != "orquestrador_pergunta_enviada":
                        soma[0] += _inteiro(linha, "n")
                    soma[3] += _inteiro(linha, "so_total")
            return [GastoDoAssunto(a, *total[a]) for a in Assunto if a in total]

        return self._ler(fontes.fonte_gasto_por_assunto(ambiente), gerar)

    def tokens_registrados(self, ambiente: Ambiente) -> Leitura[list[TokensRegistrados]]:
        def gerar(agora: datetime) -> list[TokensRegistrados] | None:
            primeiro = agora.date() - timedelta(days=fontes.DIAS_DO_REGISTRO - 1)
            eventos = ", ".join(f'"{e}"' for e in EVENTOS_DO_ORQUESTRADOR)
            linhas = self._consultar(
                [ambiente],
                inicio_do_dia(primeiro),
                agora,
                f'filter (evento = "atendimento_finalizado" and ispresent(tokensGastos.input)) or (evento in [{eventos}] and ispresent(tokensGastosTotal))'
                " | stats sum(tokensGastos.input) as lido, sum(tokensGastos.output) as escrito, sum(tokensGastosTotal) as so_total"
                " by datefloor(fromMillis(toMillis(@timestamp) - 10800000), 1d) as dia",
            )
            dias = [
                TokensRegistrados(date.fromisoformat(linha["dia"][:10]), _inteiro(linha, "lido"), _inteiro(linha, "escrito"), _inteiro(linha, "so_total"))
                for linha in linhas
                if linha.get("dia")
            ]
            return sorted(dias, key=lambda d: d.dia) or None

        return self._ler(fontes.fonte_tokens_registrados(ambiente), gerar)

    # ── Atendimento ───────────────────────────────────────────────────────

    def _janela(self, origem: Origem, agora: datetime, dia: date | None = None) -> tuple[datetime, datetime]:
        """O trecho da origem; com o dia escolhido, só a parte do trecho naquele dia."""
        if origem is Origem.PRODUCAO_TS:
            inicio, fim = INICIO_DO_TYPESCRIPT, CORTE_DE_VERSAO
        elif origem is Origem.PRODUCAO_PY:
            inicio, fim = CORTE_DE_VERSAO, agora
        else:
            inicio, fim = agora - timedelta(days=7), agora
        if dia is None:
            return inicio, fim
        comeco, final = no_dia(dia, agora)
        return max(inicio, comeco), min(fim, final)

    def resumo_do_periodo(self, origem: Origem, dia: date | None = None) -> Leitura[ResumoDoPeriodo]:
        def gerar(agora: datetime) -> ResumoDoPeriodo:
            inicio, fim = self._janela(origem, agora, dia)
            inicio = max(inicio, agora - timedelta(days=fontes.DIAS_DO_REGISTRO))
            fim = max(fim, inicio)
            linha = self._uma(
                [AMBIENTE_DA_ORIGEM[origem]],
                inicio,
                fim,
                'filter evento in ["atendimento_criado", "atendimento_finalizado", "pergunta_enviada", "ttl_confirmacao_solicitada"]'
                ' | stats sum(evento = "atendimento_criado") as comecaram, sum(evento = "atendimento_finalizado") as terminaram,'
                ' sum(evento = "pergunta_enviada") as perguntas, sum(evento = "ttl_confirmacao_solicitada") as paradas',
            )
            return ResumoDoPeriodo(inicio, fim, *(_inteiro(linha, c) for c in ("comecaram", "terminaram", "perguntas", "paradas")))

        return self._ler(fontes.fonte_resumo_do_periodo(origem, dia), gerar)

    def nao_encontrado(self, origem: Origem, dia: date | None = None) -> Leitura[list[TrechoDeNaoEncontrado]]:
        def gerar(agora: datetime) -> list[TrechoDeNaoEncontrado]:
            if origem is Origem.PRODUCAO_TS:
                trechos = [
                    ("Antes do incidente, 16 a 22/10", INICIO_DO_TYPESCRIPT, INICIO_DO_INCIDENTE),
                    ("Durante o incidente, 22 e 23/10", INICIO_DO_INCIDENTE, CORTE_DE_VERSAO),
                ]
            elif origem is Origem.PRODUCAO_PY:
                trechos = [("Desde a troca de versão", CORTE_DE_VERSAO, agora)]
            else:
                trechos = [("Últimos 7 dias", agora - timedelta(days=7), agora)]
            if dia is not None:
                # Só a parte de cada trecho que cai no dia escolhido.
                comeco, final = no_dia(dia, agora)
                quando = f"{dia:%d/%m}, das {dia.hour}h às {dia.hour + 1}h" if isinstance(dia, datetime) else f"{dia:%d/%m}"
                trechos = [(f"{rotulo}, em {quando}", max(i, comeco), min(f, final)) for rotulo, i, f in trechos if min(f, final) > max(i, comeco)]
            ambiente = AMBIENTE_DA_ORIGEM[origem]
            resultado = []
            for rotulo, inicio, fim in trechos:
                linha = self._uma(
                    [ambiente],
                    inicio,
                    fim,
                    'filter evento = "atendimento_finalizado" | stats count(*) as encerramentos, sum(motivoHandoff = "rg_nao_encontrado") as nao_encontrado',
                )
                credencial = self._resultado_do_verde([ambiente], inicio, fim)
                resultado.append(TrechoDeNaoEncontrado(rotulo, _inteiro(linha, "encerramentos"), _inteiro(linha, "nao_encontrado"), credencial))
            return resultado

        return self._ler(fontes.fonte_nao_encontrado(origem), gerar)

    def orquestrador(self, origem: Origem, dia: date | None = None) -> Leitura[ResumoDoOrquestrador]:
        def gerar(agora: datetime) -> ResumoDoOrquestrador | None:
            inicio, fim = self._janela(origem, agora, dia)
            if origem is not Origem.RELEASE and dia is None:
                inicio = max(inicio, agora - timedelta(days=7))
            eventos = ", ".join(f'"{e}"' for e in EVENTOS_DO_ORQUESTRADOR)
            linhas = self._consultar([AMBIENTE_DA_ORIGEM[origem]], inicio, fim, f"filter evento in [{eventos}] | stats count(*) as n by evento")
            n = {linha.get("evento"): _inteiro(linha, "n") for linha in linhas}
            resumo = ResumoDoOrquestrador(*(n.get(e, 0) for e in EVENTOS_DO_ORQUESTRADOR))
            return resumo if any((resumo.identificou, resumo.era_da_tykhe, resumo.nao_entendeu, resumo.perguntou_de_novo)) else None

        return self._ler(fontes.fonte_orquestrador(), gerar)

    # ── Relatório do dia ──────────────────────────────────────────────────

    def sistema_no_dia(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[SistemaNoDia]:
        def gerar(agora: datetime) -> SistemaNoDia:
            inicio, fim = no_dia(dia or agora.date(), agora)
            dimensoes = self._dimensoes_do_balanceador(ambiente)
            minutos = self._serie("AWS/ApplicationELB", "HealthyHostCount", dimensoes, "Minimum", 60, inicio, fim)
            # A soma num período só: o dia inteiro, ou a hora escolhida.
            periodo = 3600 if isinstance(dia, datetime) else 86400
            erros = self._serie("AWS/ApplicationELB", "HTTPCode_Target_5XX_Count", dimensoes, "Sum", periodo, inicio, fim)
            subidas = self._consultar(
                [ambiente], inicio, fim, "filter @message like /Application startup complete/ | fields @timestamp | sort @timestamp asc | limit 50"
            )
            reinicios = [_instante(linha["@timestamp"]) for linha in subidas if linha.get("@timestamp")]

            def do_dia(rotina: str) -> list[dict[str, Any]]:
                # O GitHub filtra "a partir do dia"; a janela escolhida pode ter execuções depois dela.
                return [e for e in self._github.execucoes(rotina, inicio.date()) if inicio <= _hora_do_github(e["created_at"]) < fim]

            execucoes = do_dia(SUBIDAS_DO[ambiente])
            testes = do_dia("ci.yml")
            return SistemaNoDia(
                minutos_fora_do_ar=sum(1 for _, v in minutos if v < 1),
                reinicios=reinicios,
                erros_de_servidor=int(sum(v for _, v in erros)),
                subidas=sum(e.get("conclusion") == "success" for e in execucoes),
                testes_com_falha=sum(e.get("conclusion") == "failure" for e in testes),
            )

        return self._ler(fontes.fonte_sistema_no_dia(ambiente, dia), gerar)

    # ── Coluna da direita das telas ───────────────────────────────────────

    def atendimentos_por_hora(self, ambiente: Ambiente, dia: date) -> Leitura[list[ContagemPorHora]]:
        def gerar(agora: datetime) -> list[ContagemPorHora]:
            inicio = inicio_do_dia(o_dia(dia))
            fim = min(inicio + timedelta(days=1), agora)
            linhas = self._consultar(
                [ambiente],
                inicio,
                fim,
                'filter evento in ["atendimento_criado", "atendimento_finalizado"]'
                ' | stats sum(evento = "atendimento_criado") as comecaram, sum(evento = "atendimento_finalizado") as terminaram by bin(1h) as hora',
            )
            por_hora = {_instante(linha["hora"]): linha for linha in linhas if linha.get("hora")}
            horas = []
            hora = inicio
            while hora < fim:
                linha = por_hora.get(hora, {})
                horas.append(ContagemPorHora(hora, _inteiro(linha, "comecaram"), _inteiro(linha, "terminaram")))
                hora += timedelta(hours=1)
            return horas

        return self._ler(fontes.fonte_atendimentos_por_hora(ambiente), gerar)

    def atendimentos_por_dia(self, ambiente: Ambiente) -> Leitura[list[ContagemPorDia]]:
        def gerar(agora: datetime) -> list[ContagemPorDia]:
            hoje = agora.date()
            dias = [hoje - timedelta(days=n) for n in range(fontes.DIAS_DO_REGISTRO - 1, -1, -1)]
            linhas = self._consultar(
                [ambiente],
                inicio_do_dia(dias[0]),
                agora,
                'filter evento in ["atendimento_criado", "atendimento_finalizado"]'
                ' | stats sum(evento = "atendimento_criado") as comecaram, sum(evento = "atendimento_finalizado") as terminaram'
                " by datefloor(fromMillis(toMillis(@timestamp) - 10800000), 1d) as dia",
            )
            por_dia = {date.fromisoformat(linha["dia"][:10]): linha for linha in linhas if linha.get("dia")}
            return [ContagemPorDia(d, _inteiro(por_dia.get(d, {}), "comecaram"), _inteiro(por_dia.get(d, {}), "terminaram")) for d in dias]

        return self._ler(fontes.fonte_atendimentos_por_dia(ambiente), gerar)

    def _desfechos(self, ambiente: Ambiente, inicio: datetime, fim: datetime) -> list[Desfecho]:
        linhas = self._consultar([ambiente], inicio, fim, 'filter evento = "atendimento_finalizado" | stats count(*) as n by motivoHandoff | sort n desc')
        return [Desfecho(linha.get("motivoHandoff", ""), _inteiro(linha, "n")) for linha in linhas]

    def desfechos(self, origem: Origem, dia: date | None = None) -> Leitura[list[Desfecho]]:
        def gerar(agora: datetime) -> list[Desfecho] | None:
            inicio, fim = self._janela(origem, agora, dia)
            return self._desfechos(AMBIENTE_DA_ORIGEM[origem], inicio, fim) or None

        return self._ler(fontes.fonte_desfechos(AMBIENTE_DA_ORIGEM[origem]), gerar)

    def desfechos_do_dia(self, ambiente: Ambiente, dia: date) -> Leitura[list[Desfecho]]:
        def gerar(agora: datetime) -> list[Desfecho]:
            return self._desfechos(ambiente, *no_dia(dia, agora))

        return self._ler(fontes.fonte_desfechos(ambiente), gerar)

    def origem_nao_atendida(self, origem: Origem, dia: date | None = None) -> Leitura[OrigemNaoAtendida]:
        def gerar(agora: datetime) -> OrigemNaoAtendida | None:
            inicio, fim = self._janela(origem, agora, dia)
            # Agrupa por conversa só para contar: o identificador nunca sai da consulta.
            linha = self._uma(
                [AMBIENTE_DA_ORIGEM[origem]],
                inicio,
                fim,
                'filter (evento = "verde_chamada" and chamada = "processo") or evento = "atendimento_finalizado"'
                ' | stats sum(evento = "verde_chamada" and resultado = "sucesso") as achou,'
                ' sum(evento = "verde_chamada" and tipoErro = "nao_encontrado") as nao_achou,'
                ' sum(evento = "verde_chamada" and resultado != "sucesso" and tipoErro != "nao_encontrado") as falhou,'
                ' sum(motivoHandoff = "origem_processo_nao_suportada") as origem, sum(evento = "atendimento_finalizado") as terminou by chatId'
                " | stats sum(terminou) as finalizados, sum(origem > 0) as total, sum(origem > 0 and achou > 0) as outra_origem,"
                " sum(origem > 0 and achou = 0 and nao_achou > 0) as nao_encontrado,"
                " sum(origem > 0 and achou = 0 and nao_achou = 0 and falhou > 0) as consulta_falhou",
            )
            if not _inteiro(linha, "finalizados"):
                return None
            campos = ("finalizados", "total", "outra_origem", "nao_encontrado", "consulta_falhou")
            return OrigemNaoAtendida(*(_inteiro(linha, c) for c in campos))

        return self._ler(fontes.fonte_origem_nao_atendida(AMBIENTE_DA_ORIGEM[origem]), gerar)

    def requisicoes_por_hora(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[list[RequisicoesPorHora]]:
        # Com a hora escolhida, o gráfico ainda mostra o dia inteiro, com a hora em destaque.
        dia = o_dia(dia) if dia is not None else None

        def gerar(agora: datetime) -> list[RequisicoesPorHora]:
            dimensoes = self._dimensoes_do_balanceador(ambiente)
            if dia is None:
                inicio, fim = agora.replace(minute=0, second=0, microsecond=0) - timedelta(hours=23), agora
            else:
                inicio, fim = no_dia(dia, agora)
            regiao = fontes.REGIAO[ambiente]
            pedidos = dict(self._serie("AWS/ApplicationELB", "RequestCount", dimensoes, "Sum", 3600, inicio, fim, regiao))
            erros = dict(self._serie("AWS/ApplicationELB", "HTTPCode_Target_5XX_Count", dimensoes, "Sum", 3600, inicio, fim, regiao))
            horas = [h for h in (inicio + timedelta(hours=n) for n in range(24)) if h < fim]
            return [RequisicoesPorHora(h, int(pedidos.get(h, 0)), int(erros.get(h, 0))) for h in horas]

        return self._ler(fontes.fonte_requisicoes_por_hora(ambiente, dia), gerar)

    def recursos_do_servico(self, ambiente: Ambiente) -> Leitura[RecursosDoServico]:
        def gerar(agora: datetime) -> RecursosDoServico:
            servico = self._servico(ambiente)
            series = {
                nome: self._serie("ECS/ContainerInsights", nome, servico, "Average", 300, agora - timedelta(hours=24), agora, fontes.REGIAO[ambiente])
                for nome in ("CpuUtilized", "CpuReserved", "MemoryUtilized", "MemoryReserved")
            }
            if not all(series.values()):
                raise FalhaDeLeitura("O ECS não mandou CPU e memória nas últimas 24 horas.")

            def fracao(usado: str, reservado: str) -> tuple[float, float]:
                reserva = series[reservado][-1][1] or 1.0
                return series[usado][-1][1] / reserva, max(v for _, v in series[usado]) / reserva

            cpu, memoria = fracao("CpuUtilized", "CpuReserved"), fracao("MemoryUtilized", "MemoryReserved")
            return RecursosDoServico(cpu[0], cpu[1], memoria[0], memoria[1])

        return self._ler(fontes.fonte_recursos_do_servico(ambiente), gerar)

    def aplicacoes_da_dgd(self) -> Leitura[list[RecursoDaAplicacao]]:
        """As outras aplicações da DGD pelas métricas: chamadas e erros das funções em 7 dias,
        e se o banco mandou métrica na última hora (banco parado não manda)."""

        def gerar(agora: datetime) -> list[RecursoDaAplicacao]:
            inicio = agora - timedelta(days=fontes.DIAS_DAS_APLICACOES)
            recursos = []
            for aplicacao, tipo, nome, regiao in fontes.RECURSOS_DAS_APLICACOES:
                if tipo == "funcao":
                    dimensoes = [{"Name": "FunctionName", "Value": nome}]
                    chamadas = sum(v for _, v in self._serie("AWS/Lambda", "Invocations", dimensoes, "Sum", 86400, inicio, agora, regiao))
                    erros = sum(v for _, v in self._serie("AWS/Lambda", "Errors", dimensoes, "Sum", 86400, inicio, agora, regiao))
                    recursos.append(RecursoDaAplicacao(aplicacao, tipo, nome, chamadas=int(chamadas), erros=int(erros)))
                else:
                    dimensoes = [{"Name": "DBInstanceIdentifier", "Value": nome}]
                    serie = self._serie("AWS/RDS", "CPUUtilization", dimensoes, "Average", 300, agora - timedelta(hours=1), agora, regiao)
                    recursos.append(RecursoDaAplicacao(aplicacao, tipo, nome, no_ar=bool(serie)))
            return recursos

        return self._ler(fontes.fonte_aplicacoes_da_dgd(), gerar)

    def maria_por_hora(self, ambiente: Ambiente) -> Leitura[MariaPorHora]:
        """Os 30 dias da Maria hora a hora (tela Por aplicação), em três consultas ao mesmo tempo:
        as conversas e os motivos pela hora em que a conversa começou, e o Verde pela hora em que aconteceu."""

        def gerar(agora: datetime) -> MariaPorHora | None:
            inicio = inicio_do_dia(fontes.primeiro_dia_nos_logs(agora))
            with ThreadPoolExecutor(max_workers=3) as rodando:
                fluxos, motivos, verde = rodando.map(
                    lambda consulta: self._consultar([ambiente], inicio, agora, consulta, LIMITE_POR_HORA),
                    (CONVERSAS_POR_HORA, MOTIVOS_POR_HORA, VERDE_POR_HORA),
                )
            horas = tuple(
                HoraDoFluxo(
                    _hora_no_fuso(linha["hora"]),
                    linha.get("fluxoId", ""),
                    _inteiro(linha, "comecaram"),
                    _inteiro(linha, "terminaram"),
                    _inteiro(linha, "humano"),
                    _inteiro(linha, "sem_resposta"),
                    _inteiro(linha, "pararam"),
                    _inteiro(linha, "pararam_ate2"),
                    _inteiro(linha, "pararam_ate4"),
                )
                for linha in fluxos
                if linha.get("hora")
            )
            if not horas:
                return None
            por_motivo = tuple(
                ContagemNaHora(_hora_no_fuso(linha["hora"]), linha.get("motivo", ""), _inteiro(linha, "n"), linha.get("fluxoId", ""))
                for linha in motivos
                if linha.get("hora")
            )
            do_verde: list[ContagemNaHora] = []
            for linha in verde:
                if not linha.get("hora"):
                    continue
                hora, aceitas, recusadas = _hora_no_fuso(linha["hora"]), _inteiro(linha, "aceitas"), _inteiro(linha, "recusadas")
                outras = _inteiro(linha, "total") - aceitas - recusadas
                do_verde += [ContagemNaHora(hora, chave, n) for chave, n in (("aceitas", aceitas), ("recusadas", recusadas), ("outras", outras)) if n > 0]
            return MariaPorHora(
                tuple(sorted(horas, key=lambda h: (h.hora, h.fluxo))),
                tuple(sorted(por_motivo, key=lambda c: (c.hora, c.chave))),
                tuple(sorted(do_verde, key=lambda c: (c.hora, c.chave))),
            )

        return self._ler(fontes.fonte_maria_por_hora(ambiente), gerar)

    def alarmes(self) -> Leitura[list[Alarme]]:
        """Os alarmes de infra/alertas. Vazio enquanto o Terraform deles não for aplicado."""

        cliente = self._metricas_em[fontes.REGIAO_DOS_ALARMES]

        def gerar(agora: datetime) -> list[Alarme] | None:
            descritos = [
                a
                for pagina in cliente.get_paginator("describe_alarms").paginate(AlarmNamePrefix=PREFIXO_DOS_ALARMES, AlarmTypes=["MetricAlarm"])
                for a in pagina["MetricAlarms"]
            ]
            alarmes = []
            for descrito in descritos:
                chave = alarme_do_nome(descrito["AlarmName"])
                if chave is None:
                    continue
                # O histórico é pedido por alarme: sem o nome, a AWS devolve o de todos os
                # alarmes da conta, e os do ajuste automático do ECS mudam o dia todo.
                # Paginado: cada disparo são dois itens (ida e volta), e a p99 já passa de 30
                # disparos por semana.
                historico = [
                    item
                    for pagina in cliente.get_paginator("describe_alarm_history").paginate(
                        AlarmName=descrito["AlarmName"], HistoryItemType="StateUpdate", StartDate=agora - timedelta(days=7), EndDate=agora
                    )
                    for item in pagina["AlarmHistoryItems"]
                ]
                disparos = sum(1 for item in historico if json.loads(item["HistoryData"])["newState"]["stateValue"] == EstadoDoAlarme.DISPARADO)
                ambiente, tipo = chave
                # StateTransitionedTimestamp é a última troca de estado; o StateUpdatedTimestamp
                # também muda com falha de avaliação, sem o estado mudar.
                desde = (descrito.get("StateTransitionedTimestamp") or descrito["StateUpdatedTimestamp"]).astimezone(FUSO)
                alarmes.append(Alarme(tipo, ambiente, EstadoDoAlarme(descrito["StateValue"]), desde, disparos))
            return alarmes or None

        return self._ler(fontes.fonte_alarmes(), gerar)

    def cpu_e_latencia(self, dia: date | None = None) -> Leitura[list[CpuELatencia]]:
        """Os dois gráficos do Grafana (observabilidade.json): CPU do ECS e p99 do balanceador."""

        def gerar(agora: datetime) -> list[CpuELatencia] | None:
            if dia is None:
                inicio, fim = agora.replace(minute=0, second=0, microsecond=0) - timedelta(hours=23), agora
            else:
                inicio, fim = no_dia(o_dia(dia), agora)
            horas = [h for h in (inicio + timedelta(hours=n) for n in range(24)) if h < fim]
            linhas = []
            for ambiente in Ambiente:
                regiao = fontes.REGIAO[ambiente]
                cpu = dict(self._serie("AWS/ECS", "CPUUtilization", self._servico(ambiente), "Average", 3600, inicio, fim, regiao))
                balanceador = self._dimensoes_do_balanceador(ambiente)
                p99 = dict(self._serie("AWS/ApplicationELB", "TargetResponseTime", balanceador, "p99", 3600, inicio, fim, regiao))
                linhas += [CpuELatencia(h, ambiente, cpu.get(h), p99.get(h)) for h in horas]
            return linhas if any(x.cpu is not None or x.p99 is not None for x in linhas) else None

        return self._ler(fontes.fonte_cpu_e_latencia(dia), gerar)

    def horarios_da_conferencia(self, mes: date | None = None) -> Leitura[list[HorarioDaConferencia]]:
        def gerar(agora: datetime) -> list[HorarioDaConferencia]:
            desde = agora.date() - timedelta(days=30) if mes is None else mes.replace(day=1)
            execucoes = self._github.execucoes("verificar-token-verde.yml", desde)
            agendadas = [
                e
                for e in execucoes
                if e.get("event") == "schedule"
                and e.get("status") == "completed"
                # No mês escolhido, só as dele: o GitHub filtra só o começo.
                and (mes is None or _hora_do_github(e.get("run_started_at") or e["created_at"]).date() <= fontes.ultimo_dia_do_mes(mes))
            ]
            horarios = [
                HorarioDaConferencia(
                    _hora_do_github(e.get("run_started_at") or e["created_at"]).date(),
                    _hora_do_github(e.get("run_started_at") or e["created_at"]),
                    e.get("conclusion") == "success",
                )
                for e in agendadas
            ]
            return sorted(horarios, key=lambda h: h.comecou)

        return self._ler(fontes.fonte_horarios_da_conferencia(mes), gerar)

    def verde_do_mes(self, ambiente: Ambiente, mes: date | None = None) -> Leitura[list[DiaDoVerde]]:
        def gerar(agora: datetime) -> list[DiaDoVerde] | None:
            if mes is None:
                return self._verde_por_dia(ambiente, agora, 30)
            # Os logs guardam 30 dias: do mês escolhido, só os dias que ainda estão neles.
            primeiro = max(mes.replace(day=1), fontes.primeiro_dia_nos_logs(agora))
            ultimo = min(fontes.ultimo_dia_do_mes(mes), agora.date())
            return self._verde_entre(ambiente, primeiro, ultimo, agora) if primeiro <= ultimo else None

        return self._ler(fontes.fonte_verde_do_mes(ambiente, mes), gerar)

    # ── Observatório da IA ────────────────────────────────────────────────

    def erros_da_ia(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[list[ErroDaIA]]:
        def gerar(agora: datetime) -> list[ErroDaIA]:
            linhas = self._consultar(
                [ambiente],
                *(no_dia(dia, agora) if dia else (agora - timedelta(days=30), agora)),
                "filter level >= 50 and msg like /^\\[(classificar|desambiguar|extrair|reescrever|sumarizar)\\] falha/"
                " | parse msg /^\\[(?<funcao>[a-z]+)\\]/ | stats count(*) as n by funcao",
            )
            n = {linha.get("funcao"): _inteiro(linha, "n") for linha in linhas}
            return [ErroDaIA(f, n.get(f, 0)) for f in FUNCOES_DE_IA]

        return self._ler(fontes.fonte_erros_da_ia(ambiente, dia), gerar)

    def uso_da_ia(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[UsoDaIA]:
        def gerar(agora: datetime) -> UsoDaIA | None:
            linha = self._uma(
                [ambiente],
                *(no_dia(dia, agora) if dia else (agora - timedelta(days=7), agora)),
                'filter evento = "pergunta_enviada" | stats count(*) as perguntas, sum(viaIA = 1) as ia',
            )
            if not _inteiro(linha, "perguntas"):
                return None
            return UsoDaIA(_inteiro(linha, "perguntas"), _inteiro(linha, "ia"))

        return self._ler(fontes.fonte_uso_da_ia(ambiente, dia), gerar)

    def saude_do_modelo(self) -> Leitura[list[DiaDoModelo]]:
        def gerar(agora: datetime) -> list[DiaDoModelo]:
            dias = [agora.date() - timedelta(days=n) for n in range(13, -1, -1)]
            consultas = {
                "chamadas": ("Invocations", "Sum"),
                "pedido": ("InvocationClientErrors", "Sum"),
                "servico": ("InvocationServerErrors", "Sum"),
                "limitadas": ("InvocationThrottles", "Sum"),
                "demora": ("InvocationLatency", "Average"),
                "escritos": ("OutputTokenCount", "Sum"),
            }
            # O modelo de conversa da Virgínia (até 26/11) e o de São Paulo, somados por dia; a
            # demora é a média das duas regiões, pesada pelas chamadas de cada uma.
            somas: dict[str, dict[date, float]] = {nome: {} for nome in consultas}
            for regiao, modelo in fontes.MODELOS_DE_CONVERSA:
                dimensoes = [{"Name": "ModelId", "Value": modelo}]
                resposta = self._metricas_em[regiao].get_metric_data(
                    MetricDataQueries=[
                        {
                            "Id": nome,
                            "MetricStat": {
                                "Metric": {"Namespace": "AWS/Bedrock", "MetricName": metrica, "Dimensions": dimensoes},
                                "Period": 86400,
                                "Stat": estatistica,
                            },
                        }
                        for nome, (metrica, estatistica) in consultas.items()
                    ],
                    StartTime=inicio_do_dia(dias[0]),
                    EndTime=agora,
                )
                da_regiao = {
                    serie["Id"]: {t.astimezone(FUSO).date(): float(v) for t, v in zip(serie["Timestamps"], serie["Values"], strict=True)}
                    for serie in resposta["MetricDataResults"]
                }
                for nome, por_dia in da_regiao.items():
                    for dia, valor in por_dia.items():
                        peso = da_regiao.get("chamadas", {}).get(dia, 0.0) if nome == "demora" else 1.0
                        somas[nome][dia] = somas[nome].get(dia, 0.0) + valor * peso

            def v(nome: str, dia: date) -> float:
                return somas.get(nome, {}).get(dia, 0.0)

            return [
                DiaDoModelo(
                    dia,
                    int(v("chamadas", dia)),
                    int(v("pedido", dia)),
                    int(v("servico", dia)),
                    int(v("limitadas", dia)),
                    v("demora", dia) / v("chamadas", dia) / 1000 if v("chamadas", dia) else 0.0,
                    v("escritos", dia) / v("chamadas", dia) if v("chamadas", dia) else 0.0,
                )
                for dia in dias
            ]

        return self._ler(fontes.fonte_saude_do_modelo(), gerar)

    def acessos(self) -> Leitura[list[AcessoNoDia]]:
        """Os acessos contados no log do próprio Visor (login.registrar_acesso): só evento e
        detalhe, nunca quem foi."""

        def gerar(agora: datetime) -> list[AcessoNoDia] | None:
            inicio = inicio_do_dia(fontes.primeiro_dia_nos_logs(agora))
            linhas = self._consultar_em(
                fontes.REGIAO_DO_PAINEL,
                [fontes.GRUPO_DO_PAINEL],
                inicio,
                agora,
                'filter @message like /visor_acesso evento=/ | parse @message "visor_acesso evento=* detalhe=*" as evento, detalhe'
                " | stats count(*) as n by datefloor(fromMillis(toMillis(@timestamp) - 10800000), 1d) as dia, evento, detalhe",
                LIMITE_POR_HORA,
            )
            acessos = [
                AcessoNoDia(date.fromisoformat(linha["dia"][:10]), linha.get("evento", "").strip(), linha.get("detalhe", "").strip(), _inteiro(linha, "n"))
                for linha in linhas
                if linha.get("dia") and linha.get("evento")
            ]
            return sorted(acessos, key=lambda a: (a.dia, a.evento, a.detalhe)) or None

        return self._ler(fontes.fonte_acessos(), gerar)

    def chamadas_da_ia(self) -> Leitura[ChamadasDaIA]:
        """As chamadas do conector de IA no log do Visor: as mais novas e a primeira de cada programa.
        O detalhe é ferramenta:como:papel:programa:email:nome. As de antes de 03/12 não têm o programa (vieram
        do Claude, fontes.PROGRAMA_DAS_ANTIGAS), as de antes de 04/12 não têm o email, e o nome só vem quando
        o login da IA pede o escopo profile. O nome é o último campo, o único com espaço."""

        def gerar(agora: datetime) -> ChamadasDaIA | None:
            inicio = inicio_do_dia(fontes.primeiro_dia_nos_logs(agora))
            # As mais novas, com e sem quem chamou: a tela mostra as sem pessoa só enquanto não há nenhuma com pessoa (04/12).
            # A primeira de cada programa, só com quem chamou (o email, desde 04/12).
            todas = "filter @message like /visor_acesso evento=ia_chamada detalhe=/"
            com_quem = r"filter @message like /visor_acesso evento=ia_chamada detalhe=[^:\s]+:[^:\s]+:[^:\s]+:[^:\s]+:[^:\s]+@/"
            consultas = [
                f'{todas} | parse @message "detalhe=*" as detalhe | sort @timestamp desc | limit {fontes.CHAMADAS_DA_IA_NA_TELA} | display @timestamp, detalhe',
                com_quem + r" | parse @message /detalhe=[^:\s]+:[^:\s]+:[^:\s]+:(?<programa>[^:\s]+):(?<email>[^:\s]+)(:(?<nome>[^:]+))?/"
                " | stats min(@timestamp) as primeira, earliest(email) as email_de_quem, earliest(nome) as nome_de_quem by programa",
            ]
            ultimas, primeiras = (self._consultar_em(fontes.REGIAO_DO_PAINEL, [fontes.GRUPO_DO_PAINEL], inicio, agora, c, LIMITE_POR_HORA) for c in consultas)
            chamadas = []
            for linha in ultimas:
                partes = linha.get("detalhe", "").strip().split(":", 5)
                if not linha.get("@timestamp") or len(partes) < 3:
                    continue
                ferramenta, como, papel = partes[:3]
                programa = partes[3] if len(partes) > 3 and partes[3] else fontes.PROGRAMA_DAS_ANTIGAS
                email = partes[4] if len(partes) > 4 else ""
                nome = partes[5].strip() if len(partes) > 5 else ""
                chamadas.append(ChamadaDaIA(_instante(linha["@timestamp"]), ferramenta, como, papel, programa, email, nome))
            primeira_de: dict[str, datetime] = {}
            quem_conectou: dict[str, str] = {}
            for linha in primeiras:
                if not linha.get("primeira"):
                    continue
                programa = linha.get("programa", "").strip() or fontes.PROGRAMA_DAS_ANTIGAS
                primeira_de[programa] = _instante(linha["primeira"])
                quem_conectou[programa] = linha.get("nome_de_quem", "").strip() or linha.get("email_de_quem", "").strip()
            if not chamadas and not primeira_de:
                return None
            return ChamadasDaIA(tuple(sorted(chamadas, key=lambda c: c.quando, reverse=True)), primeira_de, quem_conectou)

        return self._ler(fontes.fonte_chamadas_da_ia(), gerar)

    def mudancas_nas_aplicacoes(self) -> Leitura[list[MudancaNaAplicacao]]:
        def gerar(agora: datetime) -> list[MudancaNaAplicacao] | None:
            mudancas = []
            for aplicacao, repositorio in fontes.REPOSITORIOS.items():
                github = self._github if repositorio == REPOSITORIO else GitHub(repositorio)
                fechados = github.json("pulls", {"state": "closed", "base": "main", "sort": "updated", "direction": "desc", "per_page": 50})
                for p in fechados:
                    if p.get("merged_at") and _hora_do_github(p["merged_at"]) >= agora - timedelta(days=fontes.DIAS_DO_REGISTRO):
                        mudancas.append(MudancaNaAplicacao(aplicacao, p["number"], p["title"][:160], _hora_do_github(p["merged_at"]), p["user"]["login"]))
            return sorted(mudancas, key=lambda m: m.quando, reverse=True) or None

        return self._ler(fontes.fonte_mudancas_nas_aplicacoes(), gerar)

    # ── Acessos e mudanças (04/12) ─────────────────────────────────────────

    def acessos_com_quem(self) -> Leitura[AcessosComQuem]:
        """As linhas `visor_quem` do log do Visor (login.registrar_quem): quantas vezes cada pessoa entrou
        e abriu cada tela, e a última vez; e as entradas recusadas, uma a uma, com o email. Só a tela da
        administração chama esta leitura."""

        def gerar(agora: datetime) -> AcessosComQuem | None:
            inicio = inicio_do_dia(fontes.primeiro_dia_nos_logs(agora))
            formato = f'parse @message "{fontes.MARCA_DE_QUEM} evento=* detalhe=* papel=* email=*" as evento, detalhe, papel, email'
            marca = f"filter @message like /{fontes.MARCA_DE_QUEM} evento="
            consultas = [
                f"{marca}(entrada_aceita|tela_aberta) / | {formato} | stats count(*) as n, max(@timestamp) as ultima by email, papel, evento, detalhe",
                f"{marca}(entrada_recusada|sessao_expirada) / | {formato} | sort @timestamp desc | limit 200 | display @timestamp, evento, detalhe, email",
            ]
            feitos, recusados = (self._consultar_em(fontes.REGIAO_DO_PAINEL, [fontes.GRUPO_DO_PAINEL], inicio, agora, c, LIMITE_POR_HORA) for c in consultas)
            acessos = tuple(
                AcessoDeQuem(
                    linha.get("email", "").strip(),
                    linha.get("papel", "").strip(),
                    linha.get("evento", "").strip(),
                    linha.get("detalhe", "").strip(),
                    _inteiro(linha, "n"),
                    _instante(linha["ultima"]),
                )
                for linha in feitos
                if linha.get("ultima") and linha.get("email", "").strip()
            )
            recusas = tuple(
                RecusaDeQuem(
                    _instante(linha["@timestamp"]),
                    "sessao_expirada" if linha.get("evento", "").strip() == "sessao_expirada" else linha.get("detalhe", "").strip(),
                    linha.get("email", "").strip(),
                )
                for linha in recusados
                if linha.get("@timestamp")
            )
            if not acessos and not recusas:
                return None
            return AcessosComQuem(acessos, recusas)

        return self._ler(fontes.fonte_acessos_com_quem(), gerar)

    def pessoas_com_acesso(self) -> Leitura[int]:
        """Só quantos emails a lista de acesso tem: os emails não saem desta leitura."""

        def gerar(_agora: datetime) -> int | None:
            bruto = os.environ.get("PAINEL_EMAILS_COM_ACESSO", "")
            if not bruto.strip():
                ssm = boto3.Session(region_name=fontes.REGIAO_DO_PAINEL).client("ssm")
                bruto = ssm.get_parameter(Name="/visor-maria/emails-com-acesso")["Parameter"]["Value"]
            return len({e.strip().lower() for e in str(bruto).split(",") if e.strip()})

        return self._ler(fontes.fonte_pessoas_com_acesso(), gerar)

    def pedidos_do_mes(self, mes: date) -> Leitura[list[MudancaNaAplicacao]]:
        """Os pedidos que entraram na main no mês, nos repositórios das aplicações. A lista do GitHub vem
        pela última atualização, da mais nova: quem entrou no mês foi atualizado nele ou depois, então
        a leitura para na primeira página que já começa antes do mês."""

        def gerar(_agora: datetime) -> list[MudancaNaAplicacao] | None:
            inicio, fim = _limites_do_mes(mes)
            mudancas = []
            for aplicacao, repositorio in fontes.REPOSITORIOS.items():
                github = self._github if repositorio == REPOSITORIO else GitHub(repositorio)
                for pagina in range(1, 6):
                    fechados = github.json(
                        "pulls", {"state": "closed", "base": "main", "sort": "updated", "direction": "desc", "per_page": 100, "page": pagina}
                    )
                    for p in fechados:
                        if p.get("merged_at") and inicio <= _hora_do_github(p["merged_at"]) < fim:
                            mudancas.append(MudancaNaAplicacao(aplicacao, p["number"], p["title"][:160], _hora_do_github(p["merged_at"]), p["user"]["login"]))
                    if len(fechados) < 100 or _hora_do_github(fechados[-1]["updated_at"]) < inicio:
                        break
            return sorted(mudancas, key=lambda m: m.quando, reverse=True) or None

        return self._ler(fontes.fonte_pedidos_do_mes(), gerar)

    def mudancas_na_conta(self, mes: date) -> Leitura[list[MudancaNaConta]]:
        """As chamadas que mudam permissão, segredo, parâmetro ou login (fontes.MUDANCAS_NO_CLOUDTRAIL), no
        mês, pelo CloudTrail. Só as que deram certo. Guarda o nome do que mudou e quem fez, nunca o valor."""

        def gerar(agora: datetime) -> list[MudancaNaConta] | None:
            inicio, fim = _limites_do_mes(mes)
            inicio = max(inicio, agora - timedelta(days=fontes.DIAS_DO_CLOUDTRAIL) + timedelta(minutes=5))
            fim = min(fim, agora)
            if fim <= inicio:
                return None
            configuracao = Config(retries={"max_attempts": 8, "mode": "adaptive"})

            def da_regiao(regiao: str) -> list[MudancaNaConta]:
                trilha = boto3.Session(region_name=regiao).client("cloudtrail", config=configuracao)
                achadas = []
                for nome in fontes.MUDANCAS_NO_CLOUDTRAIL[regiao]:
                    pedido: dict[str, Any] = {
                        "LookupAttributes": [{"AttributeKey": "EventName", "AttributeValue": nome}],
                        "StartTime": inicio,
                        "EndTime": fim,
                        "MaxResults": 50,
                    }
                    for _ in range(20):
                        resposta = trilha.lookup_events(**pedido)
                        achadas += [m for e in resposta.get("Events", []) if (m := _mudanca_do_cloudtrail(e)) is not None]
                        if not resposta.get("NextToken"):
                            break
                        pedido["NextToken"] = resposta["NextToken"]
                return achadas

            with ThreadPoolExecutor(max_workers=len(fontes.MUDANCAS_NO_CLOUDTRAIL)) as grupo:
                todas = [m for parte in grupo.map(da_regiao, fontes.MUDANCAS_NO_CLOUDTRAIL) for m in parte]
            return sorted(todas, key=lambda m: m.quando, reverse=True) or None

        return self._ler(fontes.fonte_mudancas_na_conta(), gerar)

    def maquina_do_visor(self) -> Leitura[MaquinaDoVisor]:
        """Na própria máquina do Visor, pelos metadados da instância (IMDSv2), que não pedem permissão: se a
        tela respondeu, a máquina está no ar. Fora dela (na máquina de quem desenvolve), pelo EC2."""

        def gerar(_agora: datetime) -> MaquinaDoVisor | None:
            propria = _maquina_pelos_metadados()
            if propria is not None:
                return propria
            ec2 = boto3.Session(region_name=fontes.REGIAO_DO_PAINEL).client("ec2")
            resposta = ec2.describe_instances(Filters=[{"Name": "tag:Name", "Values": [fontes.NOME_DA_MAQUINA]}])
            maquinas = [i for r in resposta.get("Reservations", []) for i in r.get("Instances", []) if i.get("State", {}).get("Name") != "terminated"]
            if not maquinas:
                return None
            maquina = maquinas[0]
            return MaquinaDoVisor(maquina["State"]["Name"], maquina.get("InstanceType", ""), fontes.REGIAO_DO_PAINEL)

        return self._ler(fontes.fonte_maquina_do_visor(), gerar)

    def publicacoes_do_visor(self) -> Leitura[PublicacoesDoVisor]:
        def gerar(agora: datetime) -> PublicacoesDoVisor | None:
            github = GitHub(fontes.REPOSITORIOS["Visor"])
            desde = agora.astimezone(FUSO).date() - timedelta(days=fontes.DIAS_DO_REGISTRO)
            execucoes = []
            for e in github.execucoes(fontes.ROTINA_DE_PUBLICACAO, desde):
                if not e.get("created_at"):
                    continue
                conclusao = e.get("conclusion")
                deu_certo = None if e.get("status") != "completed" else conclusao == "success"
                titulo = str((e.get("head_commit") or {}).get("message") or "").splitlines()[:1]
                numero = re.search(r"\(#(\d+)\)", titulo[0]) if titulo else None
                execucoes.append(PublicacaoDoVisor(_hora_do_github(e["created_at"]), deu_certo, int(numero.group(1)) if numero else None))
            vence = None
            if github.token_vence:
                try:
                    vence = date.fromisoformat(github.token_vence.strip()[:10])
                except ValueError:
                    vence = None
            if not execucoes and vence is None:
                return None
            return PublicacoesDoVisor(tuple(sorted(execucoes, key=lambda p: p.quando, reverse=True)), vence)

        return self._ler(fontes.fonte_publicacoes_do_visor(), gerar)

    def leituras_com_falha(self) -> Leitura[int]:
        def gerar(agora: datetime) -> int | None:
            linhas = self._consultar_em(
                fontes.REGIAO_DO_PAINEL,
                [fontes.GRUPO_DO_PAINEL],
                agora - timedelta(hours=24),
                agora,
                "filter @message like /leitura (recusada|falhou|sem credencial da AWS|com resposta inesperada):/ | stats count(*) as n",
            )
            return sum(_inteiro(linha, "n") for linha in linhas)

        return self._ler(fontes.fonte_leituras_com_falha(), gerar)

    def orcamento_do_visor(self) -> Leitura[OrcamentoDoVisor]:
        def gerar(_agora: datetime) -> OrcamentoDoVisor | None:
            sessao = boto3.Session(region_name=fontes.REGIAO_GLOBAL)
            conta = sessao.client("sts").get_caller_identity()["Account"]
            orcamento = sessao.client("budgets").describe_budget(AccountId=conta, BudgetName=fontes.ORCAMENTO_DO_VISOR)["Budget"]
            limite = float(orcamento["BudgetLimit"]["Amount"])
            gasto = float(orcamento.get("CalculatedSpend", {}).get("ActualSpend", {}).get("Amount", 0.0))
            return OrcamentoDoVisor(orcamento["BudgetName"], limite, gasto)

        return self._ler(fontes.fonte_orcamento_do_visor(), gerar)

    def grupos_de_log(self) -> Leitura[list[GrupoDeLog]]:
        def gerar(_agora: datetime) -> list[GrupoDeLog] | None:
            grupos = []
            for regiao, cliente in self._logs_em.items():
                for nome, aplicacao in fontes.GRUPOS_DE_LOG:
                    for g in cliente.describe_log_groups(logGroupNamePrefix=nome).get("logGroups", []):
                        if g.get("logGroupName") == nome:
                            grupos.append(GrupoDeLog(nome, regiao, aplicacao, g.get("retentionInDays")))
            return grupos or None

        return self._ler(fontes.fonte_grupos_de_log(), gerar)

    def gasto_da_conta(self) -> Leitura[GastoDaConta]:
        """O mês corrente, pelo Cost Explorer; no começo do mês, quando ele ainda não mostra
        gasto (chega com cerca de 1 dia de atraso), o mês anterior inteiro."""

        def gerar(agora: datetime) -> GastoDaConta | None:
            hoje = agora.astimezone(FUSO).date()
            este = hoje.replace(day=1)
            anterior = (este - timedelta(days=1)).replace(day=1)
            ce = boto3.Session(region_name=fontes.REGIAO_GLOBAL).client("ce")
            resposta = ce.get_cost_and_usage(
                TimePeriod={"Start": anterior.isoformat(), "End": (hoje + timedelta(days=1)).isoformat()},
                Granularity="MONTHLY",
                Metrics=["UnblendedCost"],
            )
            meses = {date.fromisoformat(m["TimePeriod"]["Start"]): float(m["Total"]["UnblendedCost"]["Amount"]) for m in resposta.get("ResultsByTime", [])}
            if meses.get(este, 0.0) >= 0.01:
                return GastoDaConta(este, meses[este], hoje - timedelta(days=1), False)
            if meses.get(anterior, 0.0) >= 0.01:
                return GastoDaConta(anterior, meses[anterior], este - timedelta(days=1), True)
            return None

        return self._ler(fontes.fonte_gasto_da_conta(), gerar)

    def _custo_explorer(self, **pedido: Any) -> list[dict[str, Any]]:
        """Todas as páginas de um pedido ao Cost Explorer (cada pedido custa US$ 0,01)."""
        ce = boto3.Session(region_name=fontes.REGIAO_GLOBAL).client("ce")
        resultados: list[dict[str, Any]] = []
        token: str | None = None
        while True:
            resposta = ce.get_cost_and_usage(**pedido, **({"NextPageToken": token} if token else {}))
            resultados += resposta.get("ResultsByTime", [])
            token = resposta.get("NextPageToken")
            if not token:
                return resultados

    def custos_da_conta(self) -> Leitura[CustosDaConta]:
        """Os 13 meses da conta (o corrente e os 12 de antes, o alcance do calendário da tela), em
        quatro pedidos: por serviço e região, dia a dia, o RDS por região e tipo de uso (para
        separar o custo de cada banco) e pela etiqueta Aplicacao (o que já tem dono)."""

        def gerar(agora: datetime) -> CustosDaConta | None:
            hoje = agora.astimezone(FUSO).date()
            ano, mes = hoje.year, hoje.month - 12
            while mes <= 0:
                mes += 12
                ano -= 1
            periodo = {"Start": date(ano, mes, 1).isoformat(), "End": (hoje + timedelta(days=1)).isoformat()}
            custo = ["UnblendedCost"]

            def valor(g: dict[str, Any]) -> float:
                return float(g["Metrics"]["UnblendedCost"]["Amount"])

            mensal = self._custo_explorer(
                TimePeriod=periodo,
                Granularity="MONTHLY",
                Metrics=custo,
                GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}, {"Type": "DIMENSION", "Key": "REGION"}],
            )
            servicos = tuple(
                GastoDoServico(date.fromisoformat(r["TimePeriod"]["Start"]), g["Keys"][0], g["Keys"][1], valor(g))
                for r in mensal
                for g in r.get("Groups", [])
                if valor(g) >= 0.005
            )
            diario = self._custo_explorer(TimePeriod=periodo, Granularity="DAILY", Metrics=custo)
            por_dia = tuple((date.fromisoformat(r["TimePeriod"]["Start"]), float(r["Total"]["UnblendedCost"]["Amount"])) for r in diario)
            rds = self._custo_explorer(
                TimePeriod=periodo,
                Granularity="MONTHLY",
                Metrics=custo,
                Filter={"Dimensions": {"Key": "SERVICE", "Values": ["Amazon Relational Database Service"]}},
                GroupBy=[{"Type": "DIMENSION", "Key": "REGION"}, {"Type": "DIMENSION", "Key": "USAGE_TYPE"}],
            )
            bancos = tuple(
                UsoDoBanco(date.fromisoformat(r["TimePeriod"]["Start"]), g["Keys"][0], g["Keys"][1], valor(g))
                for r in rds
                for g in r.get("Groups", [])
                if valor(g) >= 0.005
            )
            por_etiqueta = self._custo_explorer(
                TimePeriod=periodo, Granularity="MONTHLY", Metrics=custo, GroupBy=[{"Type": "TAG", "Key": ETIQUETA_DA_APLICACAO}]
            )
            etiquetas = tuple(
                (date.fromisoformat(r["TimePeriod"]["Start"]), g["Keys"][0].partition("$")[2], valor(g))
                for r in por_etiqueta
                for g in r.get("Groups", [])
                if valor(g) >= 0.005
            )
            com_gasto = [d for d, v in por_dia if v >= 0.01]
            if not servicos or not com_gasto:
                return None
            return CustosDaConta(servicos, por_dia, bancos, max(com_gasto), etiquetas)

        return self._ler(fontes.fonte_custos_da_conta(), gerar)

    def orcamento_da_conta(self) -> Leitura[OrcamentoDaConta]:
        """O orçamento mensal da conta inteira (o que não tem filtro de custo; havendo mais de
        um, o maior) e a previsão do Cost Explorer para o resto do mês."""

        def gerar(agora: datetime) -> OrcamentoDaConta | None:
            hoje = agora.astimezone(FUSO).date()
            conta = boto3.Session(region_name=fontes.REGIAO_GLOBAL).client("sts").get_caller_identity()["Account"]
            budgets = boto3.Session(region_name=fontes.REGIAO_GLOBAL).client("budgets")
            todos = budgets.describe_budgets(AccountId=conta).get("Budgets", [])
            da_conta = [b for b in todos if b.get("BudgetType") == "COST" and b.get("TimeUnit") == "MONTHLY" and not b.get("CostFilters")]
            if not da_conta:
                return None
            escolhido = max(da_conta, key=lambda b: float(b["BudgetLimit"]["Amount"]))
            proximo = (hoje.replace(day=28) + timedelta(days=4)).replace(day=1)
            restante: float | None = None
            if hoje + timedelta(days=1) < proximo:
                try:
                    ce = boto3.Session(region_name=fontes.REGIAO_GLOBAL).client("ce")
                    previsto = ce.get_cost_forecast(
                        TimePeriod={"Start": (hoje + timedelta(days=1)).isoformat(), "End": proximo.isoformat()},
                        Metric="UNBLENDED_COST",
                        Granularity="MONTHLY",
                    )
                    restante = float(previsto["Total"]["Amount"])
                except Exception as erro:  # sem permissão ou poucos dados: o orçamento segue sem previsão
                    registro.info("previsão do Cost Explorer indisponível: %s", erro)
            return OrcamentoDaConta(escolhido["BudgetName"], float(escolhido["BudgetLimit"]["Amount"]), restante)

        return self._ler(fontes.fonte_orcamento_da_conta(), gerar)

    def versoes(self) -> Leitura[Versoes]:
        """Os 3 ramos da Maria (GitLab Flow: develop, staging e main), o que espera para subir,
        as publicações em produção (pedidos que entraram na main) e os pedidos abertos. Os
        merges na staging e na main são merges de verdade (30/11), então a comparação dos
        ramos conta o que falta subir."""

        def gerar(agora: datetime) -> Versoes:
            ambientes = []
            for nome, ramo in (("Desenvolvimento", "develop"), ("QA (homologação)", "staging"), ("Produção", "main")):
                commit = self._github.json(f"branches/{ramo}")["commit"]
                dados = commit["commit"]
                quem = (commit.get("author") or {}).get("login") or dados["author"]["name"]
                mensagem = dados["message"].split("\n")[0][:160]
                # O pedido que trouxe a versão: "Merge pull request #651 from ..." (os merges são de verdade, 30/11).
                achado = re.search(r"#(\d+)", mensagem)
                pedido = int(achado.group(1)) if achado else None
                titulo = str(self._github.json(f"pulls/{pedido}").get("title") or "")[:160] if pedido else ""
                ambientes.append(
                    VersaoNoAmbiente(
                        nome,
                        ramo,
                        commit["sha"][:7],
                        _hora_do_github(dados["committer"]["date"]),
                        mensagem,
                        quem,
                        pedido,
                        titulo,
                        self._situacao_da_rotina(fontes.ROTINA_DO_RAMO[ramo], commit["sha"]),
                    )
                )
            para_qa = int(self._github.json("compare/staging...develop")["ahead_by"])
            para_producao = int(self._github.json("compare/main...staging")["ahead_by"])
            fechados = self._github.json("pulls", {"state": "closed", "base": "main", "sort": "updated", "direction": "desc", "per_page": 50})
            publicacoes = sorted(
                (
                    Publicacao(p["number"], p["title"][:160], _hora_do_github(p["merged_at"]), p["user"]["login"])
                    for p in fechados
                    if p.get("merged_at") and _hora_do_github(p["merged_at"]) >= agora - timedelta(days=fontes.DIAS_DO_REGISTRO)
                ),
                key=lambda p: p.quando,
                reverse=True,
            )
            abertos = self._github.json("pulls", {"state": "open", "sort": "created", "direction": "asc", "per_page": 50})
            pedidos = tuple(PedidoAberto(p["number"], p["title"][:160], _hora_do_github(p["created_at"]), p["base"]["ref"]) for p in abertos)
            return Versoes(tuple(ambientes), para_qa, para_producao, tuple(publicacoes), pedidos)

        return self._ler(fontes.fonte_versoes(), gerar)

    def _situacao_da_rotina(self, rotina: str, sha: str) -> str:
        """A última execução da rotina naquele commit: "ok", "falhou", "rodando", ou "" sem execução."""
        execucoes = self._github.json(f"actions/workflows/{rotina}/runs", {"head_sha": sha, "per_page": 5}).get("workflow_runs", [])
        if not execucoes:
            return ""
        ultima = max(execucoes, key=lambda e: e.get("created_at") or "")
        if ultima.get("status") != "completed":
            return "rodando"
        return "ok" if ultima.get("conclusion") == "success" else "falhou"

    def publicacoes_da_maria(self, mes: date) -> Leitura[list[PublicacaoNoMes]]:
        """Os pedidos que entraram na main da Maria no mês e, para cada um, o deploy da produção do commit
        do merge (deploy-prod.yml). A lista de pedidos vem pela última atualização, e a leitura para na
        página que já começa antes do mês."""

        def gerar(_agora: datetime) -> list[PublicacaoNoMes] | None:
            inicio, fim = _limites_do_mes(mes)
            pedidos: list[dict[str, Any]] = []
            for pagina in range(1, 6):
                fechados = self._github.json(
                    "pulls", {"state": "closed", "base": "main", "sort": "updated", "direction": "desc", "per_page": 100, "page": pagina}
                )
                pedidos += [p for p in fechados if p.get("merged_at") and inicio <= _hora_do_github(p["merged_at"]) < fim]
                if len(fechados) < 100 or _hora_do_github(fechados[-1]["updated_at"]) < inicio:
                    break
            if not pedidos:
                return None
            deploys: dict[str, bool | None] = {}
            for e in sorted(self._github.execucoes(fontes.ROTINA_DO_RAMO["main"], inicio.date()), key=lambda e: e.get("created_at") or ""):
                deploys[str(e.get("head_sha"))] = None if e.get("status") != "completed" else e.get("conclusion") == "success"
            return sorted(
                (
                    PublicacaoNoMes(
                        p["number"], p["title"][:160], _hora_do_github(p["merged_at"]), p["user"]["login"], deploys.get(str(p.get("merge_commit_sha")))
                    )
                    for p in pedidos
                ),
                key=lambda p: p.quando,
                reverse=True,
            )

        return self._ler(fontes.fonte_publicacoes_da_maria(), gerar)

    def mudancas_na_ia(self) -> Leitura[list[MudancaNaIA]]:
        def gerar(_: datetime) -> list[MudancaNaIA] | None:
            commits = self._github.json("commits", {"path": "src/maria/ia", "sha": "develop", "per_page": 30})
            mudancas = [
                MudancaNaIA(_hora_do_github(c["commit"]["committer"]["date"]), c["commit"]["message"].split("\n")[0][:160], c["sha"][:7]) for c in commits
            ]
            return mudancas or None

        return self._ler(fontes.fonte_mudancas_na_ia(), gerar)

    # ── Skills (03/12) ────────────────────────────────────────────────────

    def _arvore(self, ramo: str) -> list[dict[str, Any]]:
        """Os arquivos do ramo inteiro, numa leitura só."""
        arvore = self._github.json(f"git/trees/{ramo}", {"recursive": "1"})
        return [item for item in arvore.get("tree", []) if item.get("type") == "blob"]

    def modulos_da_maria(self, ambiente: Ambiente) -> Leitura[ModulosDaMaria]:
        ramo = fontes.RAMO_DO[ambiente]

        def gerar(_: datetime) -> ModulosDaMaria | None:
            modulos = modulos_da_arvore(ramo, (item["path"] for item in self._arvore(ramo)))
            return modulos if any((modulos.fluxos, modulos.subgrafos, modulos.funcoes_de_ia, modulos.integracoes)) else None

        return self._ler(fontes.fonte_modulos_da_maria(ambiente), gerar)

    def ferramentas_de_desenvolvimento(self) -> Leitura[list[FerramentaDeDesenvolvimento]]:
        ramo = fontes.RAMO_DAS_FERRAMENTAS

        def uma(item: dict[str, Any], nome: str, tipo: str) -> FerramentaDeDesenvolvimento:
            ultimo = self._github.json("commits", {"path": item["path"], "sha": ramo, "per_page": 1})
            blob = self._github.json(f"git/blobs/{item['sha']}")
            texto = base64.b64decode(blob.get("content", "")).decode("utf-8", "replace") if blob.get("encoding") == "base64" else ""
            return FerramentaDeDesenvolvimento(nome, tipo, descricao_da_ferramenta(texto), _hora_do_github(ultimo[0]["commit"]["committer"]["date"]))

        def gerar(_: datetime) -> list[FerramentaDeDesenvolvimento] | None:
            achadas = [(item, achou) for item in self._arvore(ramo) if (achou := ferramenta_do_caminho(item["path"]))]
            with ThreadPoolExecutor(max_workers=3) as grupo:
                return list(grupo.map(lambda par: uma(par[0], *par[1]), achadas)) or None

        return self._ler(fontes.fonte_ferramentas_de_desenvolvimento(), gerar)

    def integracoes_por_dia(self, ambiente: Ambiente) -> Leitura[list[UsoDaIntegracaoNoDia]]:
        def gerar(agora: datetime) -> list[UsoDaIntegracaoNoDia] | None:
            primeiro = agora.date() - timedelta(days=fontes.DIAS_DO_REGISTRO - 1)
            eventos = ", ".join(f'"{e}"' for chegou, falhou in ENVIOS_DA_INTEGRACAO.values() for e in sorted(chegou | falhou))
            linhas = self._consultar(
                [ambiente],
                inicio_do_dia(primeiro),
                agora,
                f"filter evento in [{eventos}] | stats count(*) as n by datefloor(fromMillis(toMillis(@timestamp) - 10800000), 1d) as dia, evento",
            )
            usos = [
                UsoDaIntegracaoNoDia(date.fromisoformat(linha["dia"][:10]), linha.get("evento", ""), _inteiro(linha, "n"))
                for linha in linhas
                if linha.get("dia")
            ]
            return sorted(usos, key=lambda u: (u.dia, u.evento)) or None

        return self._ler(fontes.fonte_integracoes_por_dia(ambiente), gerar)

    # ── Fluxos ────────────────────────────────────────────────────────────
    # As consultas por conversa juntam os eventos pelo chatId só para contar:
    # o identificador nunca sai da consulta.

    def _janela_dos_fluxos(self, dia: date | None, agora: datetime, entre: tuple[date, date] | None = None) -> tuple[datetime, datetime]:
        """O dia (ou a hora) escolhido; sem ele, o trecho de dias `entre` (o período da tela
        Fluxos, de 0h do primeiro dia ao fim do último, ou até agora); sem os dois, os 7 dias."""
        if dia:
            return no_dia(dia, agora)
        if entre is not None:
            return inicio_do_dia(entre[0]), min(inicio_do_dia(entre[1] + timedelta(days=1)), agora)
        return agora - timedelta(days=fontes.DIAS_DOS_FLUXOS), agora

    def _por_conversa(
        self, ambiente: Ambiente, dia: date | None, agora: datetime, eventos: str, somas: str, depois: str, entre: tuple[date, date] | None = None
    ) -> list[dict[str, str]]:
        """Junta os eventos de cada conversa que começou na janela e devolve o que
        `depois` conta. Lê até 3 horas além do fim da janela, para uma conversa que
        começou nela e terminou logo depois não parecer parada."""
        inicio, fim = self._janela_dos_fluxos(dia, agora, entre)
        return self._consultar(
            [ambiente],
            inicio,
            min(fim + timedelta(hours=3), agora),
            f"filter evento in [{eventos}]"
            f' | stats sum(evento = "atendimento_criado") as criou, min(@timestamp) as ini, earliest(fluxoId) as fluxo, {somas} by chatId'
            f" | filter criou > 0 and ini >= {int(inicio.timestamp() * 1000)} and ini < {int(fim.timestamp() * 1000)}"
            f" | {depois}",
            limite=10000,
        )

    def conversas_por_fluxo(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[list[ConversasDoFluxo]]:
        def gerar(agora: datetime) -> list[ConversasDoFluxo] | None:
            linhas = self._por_conversa(
                ambiente,
                dia,
                agora,
                '"atendimento_criado", "atendimento_finalizado", "atendimento_expirado", "resposta_recebida"',
                'sum(evento = "atendimento_finalizado") as fim, sum(evento = "atendimento_finalizado" and destino = "atendimento_humano") as humano,'
                ' sum(evento = "atendimento_expirado") as expirou, sum(evento = "resposta_recebida") as respostas',
                "stats count(*) as conversas by fluxo, respostas, fim > 0 as terminou, humano > 0 as encaminhou, expirou > 0 as expirada",
            )
            resultado = []
            for linha in linhas:
                if _inteiro(linha, "encaminhou"):
                    fim_da_conversa = FimDaConversa.ENCAMINHOU
                elif _inteiro(linha, "terminou"):
                    fim_da_conversa = FimDaConversa.CONCLUIU
                elif _inteiro(linha, "expirada"):
                    fim_da_conversa = FimDaConversa.EXPIROU
                else:
                    fim_da_conversa = FimDaConversa.PAROU
                resultado.append(ConversasDoFluxo(linha.get("fluxo", ""), _inteiro(linha, "respostas"), fim_da_conversa, _inteiro(linha, "conversas")))
            return resultado or None

        return self._ler(fontes.fonte_conversas_por_fluxo(ambiente, dia), gerar)

    def duracao_das_conversas(self, ambiente: Ambiente, dia: date | None = None, entre: tuple[date, date] | None = None) -> Leitura[list[DuracaoDasConversas]]:
        def gerar(agora: datetime) -> list[DuracaoDasConversas] | None:
            linhas = self._por_conversa(
                ambiente,
                dia,
                agora,
                '"atendimento_criado", "atendimento_finalizado"',
                'sum(evento = "atendimento_finalizado") as fim, max(@timestamp) as ultimo',
                "filter fim > 0 | fields (ultimo - ini) / 60000 as minutos"
                " | stats count(*) as conversas, sum(minutos) as soma by fluxo, minutos < 2 as ate2, minutos < 5 as ate5, minutos < 15 as ate15, minutos < 60 as ate60",
                entre,
            )
            resultado = []
            for linha in linhas:
                faixa = next((f for f in ("ate2", "ate5", "ate15", "ate60") if _inteiro(linha, f)), "mais")
                try:
                    soma = float(linha.get("soma") or 0)
                except ValueError:
                    soma = 0.0
                resultado.append(DuracaoDasConversas(linha.get("fluxo", ""), faixa, _inteiro(linha, "conversas"), soma))
            return resultado or None

        return self._ler(fontes.fonte_duracao_das_conversas(ambiente, dia, entre), gerar)

    def desfechos_por_fluxo(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[list[DesfechoDoFluxo]]:
        def gerar(agora: datetime) -> list[DesfechoDoFluxo] | None:
            linhas = self._consultar(
                [ambiente],
                *self._janela_dos_fluxos(dia, agora),
                'filter evento = "atendimento_finalizado" | stats count(*) as n by fluxoId, motivoHandoff, destino',
            )
            desfechos = [
                DesfechoDoFluxo(linha.get("fluxoId", ""), linha.get("motivoHandoff", ""), linha.get("destino", ""), _inteiro(linha, "n")) for linha in linhas
            ]
            return desfechos or None

        return self._ler(fontes.fonte_desfechos_por_fluxo(ambiente, dia), gerar)

    def triagem(self, ambiente: Ambiente, dia: date | None = None, entre: tuple[date, date] | None = None) -> Leitura[list[RodadaDaTriagem]]:
        def gerar(agora: datetime) -> list[RodadaDaTriagem] | None:
            saidas = {
                "orquestrador_fluxo_identificado": SaidaDaTriagem.IDENTIFICOU,
                "orquestrador_redirecionado": SaidaDaTriagem.REDIRECIONOU,
                "orquestrador_finalizado_sem_fluxo": SaidaDaTriagem.SEM_FLUXO,
                "orquestrador_pergunta_enviada": SaidaDaTriagem.PERGUNTOU,
                "orquestrador_inconsistencia": SaidaDaTriagem.INCONSISTENCIA,
            }
            eventos = ", ".join(f'"{e}"' for e in saidas)
            linhas = self._consultar(
                [ambiente],
                *self._janela_dos_fluxos(dia, agora, entre),
                f"filter evento in [{eventos}] | stats count(*) as n by evento, flowId, tipoCaso, destino",
            )
            rodadas = []
            for linha in linhas:
                saida = saidas.get(linha.get("evento", ""))
                if saida is None:
                    continue
                # O alvo: o fluxo identificado, ou o tipo de caso devolvido à Tykhe, ou o destino.
                alvo = linha.get("flowId") or linha.get("tipoCaso") or linha.get("destino") or ""
                rodadas.append(RodadaDaTriagem(saida, alvo, _inteiro(linha, "n")))
            return rodadas or None

        return self._ler(fontes.fonte_triagem(ambiente, dia, entre), gerar)

    def historico_dos_fluxos(self, ambiente: Ambiente) -> Leitura[list[ConversasNoDia]]:
        """Uma consulta só para o histórico inteiro: junta os eventos de cada conversa
        pelo chatId (que não sai da consulta) e conta as conversas por dia em que
        começaram, fluxo e fim. O dia sai do começo da conversa em milissegundos,
        menos 3 horas (Brasília), dividido pelos milissegundos de um dia."""

        def gerar(agora: datetime) -> list[ConversasNoDia] | None:
            primeiro = agora.date() - timedelta(days=fontes.DIAS_DO_REGISTRO - 1)
            linhas = self._consultar([ambiente], inicio_do_dia(primeiro), agora, CONSULTA_DO_HISTORICO, limite=10000)
            resultado = []
            for linha in linhas:
                if linha.get("dia") in (None, ""):
                    continue
                if _inteiro(linha, "encaminhou"):
                    fim_da_conversa = FimDaConversa.ENCAMINHOU
                elif _inteiro(linha, "terminou"):
                    fim_da_conversa = FimDaConversa.CONCLUIU
                elif _inteiro(linha, "expirada"):
                    fim_da_conversa = FimDaConversa.EXPIROU
                else:
                    fim_da_conversa = FimDaConversa.PAROU
                dia = date(1970, 1, 1) + timedelta(days=_inteiro(linha, "dia"))
                resultado.append(ConversasNoDia(dia, linha.get("fluxo", ""), fim_da_conversa, _inteiro(linha, "conversas")))
            return sorted(resultado, key=lambda c: (c.dia, c.fluxo, c.fim)) or None

        return self._ler(fontes.fonte_historico_dos_fluxos(ambiente), gerar)

    def problemas_por_dia(self, ambiente: Ambiente) -> Leitura[list[ProblemaNoDia]]:
        def gerar(agora: datetime) -> list[ProblemaNoDia] | None:
            primeiro = agora.date() - timedelta(days=fontes.DIAS_DO_REGISTRO - 1)
            eventos = ", ".join(f'"{e}"' for e in PROBLEMAS_POR_EVENTO)
            linhas = self._consultar(
                [ambiente],
                inicio_do_dia(primeiro),
                agora,
                f'filter (evento = "atendimento_finalizado" and motivoHandoff = "falha_infra_verde") or evento in [{eventos}]'
                ' or (evento = "whatsapp_status_entrega" and status = "failed")'
                " | stats count(*) as n by datefloor(fromMillis(toMillis(@timestamp) - 10800000), 1d) as dia, evento, fluxoId",
            )
            problemas = [
                ProblemaNoDia(
                    date.fromisoformat(linha["dia"][:10]),
                    "falha_infra_verde" if linha.get("evento") == "atendimento_finalizado" else linha.get("evento", ""),
                    linha.get("fluxoId", ""),
                    _inteiro(linha, "n"),
                )
                for linha in linhas
                if linha.get("dia")
            ]
            return sorted(problemas, key=lambda p: (p.dia, p.problema)) or None

        return self._ler(fontes.fonte_problemas_por_dia(ambiente), gerar)

    def encaminhamentos_por_dia(self, ambiente: Ambiente) -> Leitura[list[EncaminhamentoNoDia]]:
        # A triagem que manda direto para pessoa, antes de um fluxo, entra com um motivo próprio.
        da_triagem = {"orquestrador_finalizado_sem_fluxo": "triagem_sem_fluxo", "orquestrador_inconsistencia": "triagem_inconsistente"}

        def gerar(agora: datetime) -> list[EncaminhamentoNoDia] | None:
            primeiro = agora.date() - timedelta(days=fontes.DIAS_DO_REGISTRO - 1)
            eventos = ", ".join(f'"{e}"' for e in da_triagem)
            linhas = self._consultar(
                [ambiente],
                inicio_do_dia(primeiro),
                agora,
                f'filter evento = "atendimento_finalizado" or (evento in [{eventos}] and destino = "atendimento_humano")'
                " | stats count(*) as n by datefloor(fromMillis(toMillis(@timestamp) - 10800000), 1d) as dia, evento, fluxoId, destino, motivoHandoff",
            )
            resultado = []
            for linha in linhas:
                if not linha.get("dia"):
                    continue
                evento = linha.get("evento", "")
                motivo = da_triagem.get(evento) or linha.get("motivoHandoff", "")
                resultado.append(
                    EncaminhamentoNoDia(
                        date.fromisoformat(linha["dia"][:10]),
                        "" if evento in da_triagem else linha.get("fluxoId", ""),
                        destino_do_log(linha.get("destino", "")),
                        motivo,
                        _inteiro(linha, "n"),
                    )
                )
            return sorted(resultado, key=lambda e: (e.dia, e.fluxo, e.motivo)) or None

        return self._ler(fontes.fonte_encaminhamentos(ambiente), gerar)

    def envios_do_whatsapp(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[list[EnvioDoWhatsapp]]:
        def gerar(agora: datetime) -> list[EnvioDoWhatsapp] | None:
            eventos = ", ".join(f'"{e}"' for e in ("whatsapp_envio_ok", "whatsapp_envio_falhou", "whatsapp_envio_erro", "whatsapp_bridge_erro"))
            linhas = self._consultar(
                [ambiente],
                *self._janela_dos_fluxos(dia, agora),
                f'filter evento in [{eventos}] or (evento = "whatsapp_status_entrega" and status = "failed")'
                " | stats count(*) as n by evento, status, erroCodigo",
            )
            envios = [
                # O aviso de entrega tem o código do WhatsApp; o envio recusado, o status HTTP.
                EnvioDoWhatsapp(
                    linha.get("evento", ""),
                    linha.get("erroCodigo") or ("" if linha.get("evento") == "whatsapp_status_entrega" else linha.get("status", "")),
                    _inteiro(linha, "n"),
                )
                for linha in linhas
            ]
            return envios or None

        return self._ler(fontes.fonte_envios_do_whatsapp(ambiente, dia), gerar)

    # ── Atendimento: problemas e defeitos ─────────────────────────────────
    # Uma linha por ocorrência (regra 4 revista em 10/11: nunca identificar a
    # conversa). O `chatId` volta das consultas só para saber o que aconteceu com
    # a conversa depois; fica nesta função e não entra no que ela devolve.

    def ocorrencias(self, origem: Origem, dia: date | None = None) -> Leitura[OcorrenciasDoPeriodo]:
        def gerar(agora: datetime) -> OcorrenciasDoPeriodo | None:
            inicio, fim = self._janela(origem, agora, dia)
            inicio = max(inicio, agora - timedelta(days=fontes.DIAS_DO_REGISTRO))
            if fim <= inicio:
                return None
            ambiente = AMBIENTE_DA_ORIGEM[origem]
            com_eventos = ", ".join(f'"{e}"' for e in EVENTOS_COM_PEDIDO)
            # As duas consultas rodam juntas: em fila, a leitura fria levava cerca de 9 s (medido em 10/11).
            pedidos_ = _JUNTAS.submit(
                self._consultar,
                [ambiente],
                inicio,
                fim,
                f'filter msg in ["incoming request", "request completed"] or ispresent(err.type) or evento in [{com_eventos}]'
                " | stats earliest(@timestamp) as ini, max(@timestamp) as fim, earliest(req.url) as caminho, earliest(req.method) as metodo,"
                " max(res.statusCode) as codigo, max(responseTime) as ms, earliest(err.type) as tipo_erro, earliest(err.code) as codigo_erro,"
                " earliest(chatId) as conversa, earliest(fluxoId) as fluxo by reqId, hostname, pid"
                f" | filter caminho like /{ROTAS_DA_API}/ and (codigo >= 400 or ms >= {CORTE_DO_CLOUDFRONT_MS})"
                f" | sort ini desc | limit {LIMITE_DE_OCORRENCIAS}",
                limite=LIMITE_DE_OCORRENCIAS,
            )
            problemas = ", ".join(f'"{e}"' for e in EVENTOS_DE_PROBLEMA)
            funcoes = "|".join(FUNCOES_COM_FALHA)
            eventos = self._consultar(
                [ambiente],
                inicio,
                fim,
                f'filter (evento = "verde_chamada" and resultado != "sucesso" and (not ispresent(tipoErro) or tipoErro != "nao_encontrado"))'
                f" or evento in [{problemas}]"
                ' or (evento = "whatsapp_status_entrega" and status = "failed")'
                f" or (level >= 50 and msg like /^\\[({funcoes})\\] falha/)"
                # O `funcao` do parse vem no resultado sem estar no fields (repetido ali, a consulta é recusada).
                " | parse msg /^\\[(?<funcao>[a-z-]+)\\]/"
                " | fields @timestamp, evento, chamada, resultado, status, tipoErro, duracaoMs, tentativa, err.type as tipo_erro, motivo,"
                " erroCodigo, fluxoId, chatId, no, reqId"
                f" | sort @timestamp desc | limit {LIMITE_DE_OCORRENCIAS}",
                limite=LIMITE_DE_OCORRENCIAS,
            )
            pedidos = pedidos_.result()
            brutas = [o for o in (_do_pedido(linha) for linha in pedidos) if o is not None]
            brutas += [o for o in (_do_evento(linha) for linha in eventos) if o is not None]
            if not brutas:
                return None
            conversas = {conversa for _, conversa, _ in brutas if conversa}
            depois = self._depois_das_conversas(ambiente, inicio, agora, sorted(conversas))
            resultado = [_com_o_depois(o, conversa, depois.get(conversa), referencia, agora) for o, conversa, referencia in brutas]
            resultado.sort(key=lambda o: o.hora, reverse=True)
            cortada = len(pedidos) >= LIMITE_DE_OCORRENCIAS or len(eventos) >= LIMITE_DE_OCORRENCIAS
            return OcorrenciasDoPeriodo(inicio, fim, resultado, len(conversas), cortada)

        return self._ler(fontes.fonte_ocorrencias(origem, dia), gerar)

    def _depois_das_conversas(self, ambiente: Ambiente, inicio: datetime, agora: datetime, conversas: list[str]) -> dict[str, _Depois]:
        """O fim, a expiração e a última resposta de cada conversa, da janela até agora.
        Em lotes: a consulta do Logs Insights tem até 10 mil caracteres."""
        resultado: dict[str, _Depois] = {}
        for n in range(0, len(conversas), CONVERSAS_POR_CONSULTA):
            lote = ", ".join(json.dumps(c) for c in conversas[n : n + CONVERSAS_POR_CONSULTA])
            linhas = self._consultar(
                [ambiente],
                inicio,
                agora,
                f'filter evento in ["atendimento_finalizado", "atendimento_expirado", "resposta_recebida"] and chatId in [{lote}]'
                " | stats max(@timestamp) as ultima, latest(motivoHandoff) as motivo by chatId, evento",
                limite=10000,
            )
            for linha in linhas:
                conversa, quando = linha.get("chatId", ""), linha.get("ultima")
                if not conversa or not quando:
                    continue
                atual = resultado.setdefault(conversa, _Depois())
                evento = linha.get("evento")
                if evento == "atendimento_finalizado":
                    atual.terminou, atual.motivo = _instante(quando), linha.get("motivo", "")
                elif evento == "atendimento_expirado":
                    atual.expirou = _instante(quando)
                else:
                    atual.ultima_resposta = _instante(quando)
        return resultado

    # ── Infra ─────────────────────────────────────────────────────────────

    def _varias_series(
        self, pedidos: dict[str, tuple[str, str, list[dict[str, str]], str]], periodo: int, inicio: datetime, fim: datetime, regiao: str
    ) -> dict[str, dict[datetime, float]]:
        """Várias métricas da mesma região numa chamada só: id -> (namespace, métrica, dimensões, estatística)."""
        consultas = [
            {"Id": id_, "MetricStat": {"Metric": {"Namespace": ns, "MetricName": m, "Dimensions": d}, "Period": periodo, "Stat": stat}}
            for id_, (ns, m, d, stat) in pedidos.items()
        ]
        resultado: dict[str, dict[datetime, float]] = {id_: {} for id_ in pedidos}
        argumentos: dict[str, Any] = {"MetricDataQueries": consultas, "StartTime": inicio, "EndTime": fim, "ScanBy": "TimestampAscending"}
        while True:
            resposta = self._metricas_em[regiao].get_metric_data(**argumentos)
            for serie in resposta["MetricDataResults"]:
                resultado[serie["Id"]].update({t.astimezone(FUSO): float(v) for t, v in zip(serie["Timestamps"], serie["Values"], strict=True)})
            if not resposta.get("NextToken"):
                return resultado
            argumentos["NextToken"] = resposta["NextToken"]

    def _horas_da_infra(
        self, ambiente: Ambiente, inicio: datetime, fim: datetime, passo: timedelta = timedelta(hours=1), com_minutos: bool = False
    ) -> list[HoraDaInfra]:
        """A infraestrutura de `inicio` a `fim`, em pedaços de `passo` (uma hora, ou 5 minutos na
        última hora da tela Sistema). `inicio` cai no começo de um pedaço. `com_minutos` conta os
        minutos sem container saudável (só a tela Sistema pede: é uma consulta a mais)."""

        def d(**pares: str) -> list[dict[str, str]]:
            return [{"Name": k, "Value": v} for k, v in pares.items()]

        segundos = int(passo.total_seconds())
        entrada = d(DistributionId=fontes.DISTRIBUICAO[ambiente], Region="Global")
        servico, balanceador = self._servico(ambiente), self._dimensoes_do_balanceador(ambiente)
        banco, modelo = d(DBInstanceIdentifier=fontes.BANCO[ambiente]), d(ModelId=fontes.MODELO_DO[ambiente])
        saida, email = d(NatGatewayId=fontes.SAIDA_NAT[ambiente]), d(FunctionName=fontes.FUNCAO_DO_EMAIL)
        # O CloudFront e a Lambda mandam as métricas para a Virgínia; o resto fica na região do ambiente.
        globais = self._varias_series(
            {
                "pedidos": ("AWS/CloudFront", "Requests", entrada, "Sum"),
                "taxa5": ("AWS/CloudFront", "5xxErrorRate", entrada, "Average"),
                "taxa4": ("AWS/CloudFront", "4xxErrorRate", entrada, "Average"),
                "email_erros": ("AWS/Lambda", "Errors", email, "Sum"),
                "email_limitadas": ("AWS/Lambda", "Throttles", email, "Sum"),
                "email_chamadas": ("AWS/Lambda", "Invocations", email, "Sum"),
            },
            segundos,
            inicio,
            fim,
            fontes.REGIAO_GLOBAL,
        )
        regionais = self._varias_series(
            {
                "p99": ("AWS/ApplicationELB", "TargetResponseTime", balanceador, "p99"),
                "saudaveis": ("AWS/ApplicationELB", "HealthyHostCount", balanceador, "Minimum"),
                "pedidos_alb": ("AWS/ApplicationELB", "RequestCount", balanceador, "Sum"),
                "erros_alb": ("AWS/ApplicationELB", "HTTPCode_Target_5XX_Count", balanceador, "Sum"),
                "desejados": ("ECS/ContainerInsights", "DesiredTaskCount", servico, "Maximum"),
                "cpu": ("AWS/ECS", "CPUUtilization", servico, "Maximum"),
                "memoria": ("AWS/ECS", "MemoryUtilization", servico, "Maximum"),
                "cpu_media": ("AWS/ECS", "CPUUtilization", servico, "Average"),
                "memoria_media": ("AWS/ECS", "MemoryUtilization", servico, "Average"),
                "banco_cpu": ("AWS/RDS", "CPUUtilization", banco, "Maximum"),
                "banco_conexoes": ("AWS/RDS", "DatabaseConnections", banco, "Maximum"),
                "banco_memoria": ("AWS/RDS", "FreeableMemory", banco, "Minimum"),
                "nat_portas": ("AWS/NATGateway", "ErrorPortAllocation", saida, "Sum"),
                "nat_perdidos": ("AWS/NATGateway", "PacketsDropCount", saida, "Sum"),
                "ia_pedido": ("AWS/Bedrock", "InvocationClientErrors", modelo, "Sum"),
                "ia_servico": ("AWS/Bedrock", "InvocationServerErrors", modelo, "Sum"),
                "ia_limitadas": ("AWS/Bedrock", "InvocationThrottles", modelo, "Sum"),
                "ia_chamadas": ("AWS/Bedrock", "Invocations", modelo, "Sum"),
            },
            segundos,
            inicio,
            fim,
            fontes.REGIAO[ambiente],
        )
        series = {**regionais, **globais}
        # Os minutos sem container saudável, pela métrica de 1 minuto, que a AWS guarda 15 dias.
        guarda_do_minuto = self._agora() - timedelta(days=fontes.DIAS_DA_METRICA_DE_MINUTO)
        minutos: dict[datetime, float] = {}
        if com_minutos and fim > guarda_do_minuto:
            minutos = self._varias_series(
                {"m": ("AWS/ApplicationELB", "HealthyHostCount", balanceador, "Minimum")}, 60, max(inicio, guarda_do_minuto), fim, fontes.REGIAO[ambiente]
            )["m"]
        rotulo = "1h" if segundos == 3600 else f"{segundos // 60}m"
        linhas = self._consultar(
            [ambiente],
            inicio,
            fim,
            'filter (evento = "verde_chamada" and resultado != "sucesso" and (not ispresent(tipoErro) or tipoErro != "nao_encontrado"))'
            f' or (msg = "request completed" and responseTime >= {CORTE_DO_CLOUDFRONT_MS}) or @message like /Application startup complete/'
            ' | stats sum(evento = "verde_chamada") as verde, sum(msg = "request completed") as cortadas,'
            f' sum(strcontains(@message, "Application startup complete")) as subidas by bin({rotulo}) as hora',
        )
        dos_logs = {_instante(linha["hora"]): linha for linha in linhas if linha.get("hora")}
        horas = [h for h in (inicio + passo * n for n in range(int((fim - inicio) / passo) + 1)) if h < fim]

        def v(nome: str, hora: datetime) -> float | None:
            return series.get(nome, {}).get(hora)

        def n(nome: str, hora: datetime) -> int:
            return round(series.get(nome, {}).get(hora) or 0)

        def fora(h: datetime) -> int | None:
            if not com_minutos or h < guarda_do_minuto:
                return None
            return sum(1 for t, valor in minutos.items() if h <= t < h + passo and valor < 1)

        resultado = []
        for h in horas:
            pedidos = n("pedidos", h)
            logs = dos_logs.get(h, {})
            resultado.append(
                HoraDaInfra(
                    hora=h,
                    pedidos=pedidos,
                    erros_5xx=round(pedidos * (v("taxa5", h) or 0) / 100),
                    erros_4xx=round(pedidos * (v("taxa4", h) or 0) / 100),
                    p99=v("p99", h),
                    saudaveis=v("saudaveis", h),
                    desejados=v("desejados", h),
                    cpu=v("cpu", h),
                    memoria=v("memoria", h),
                    reinicios=_inteiro(logs, "subidas"),
                    banco_cpu=v("banco_cpu", h),
                    banco_conexoes=v("banco_conexoes", h),
                    banco_memoria_livre=v("banco_memoria", h),
                    saida_erros=n("nat_portas", h) + n("nat_perdidos", h),
                    ia_recusas=n("ia_pedido", h) + n("ia_servico", h) + n("ia_limitadas", h),
                    email_erros=n("email_erros", h) + n("email_limitadas", h),
                    verde_falhas=_inteiro(logs, "verde"),
                    respostas_cortadas=_inteiro(logs, "cortadas"),
                    pedidos_balanceador=n("pedidos_alb", h),
                    erros_balanceador=n("erros_alb", h),
                    cpu_media=v("cpu_media", h),
                    memoria_media=v("memoria_media", h),
                    ia_chamadas=n("ia_chamadas", h),
                    email_chamadas=n("email_chamadas", h),
                    minutos_fora=fora(h),
                )
            )
        return resultado

    def infra_por_hora(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[list[HoraDaInfra]]:
        # Com a hora escolhida, o gráfico mostra o dia inteiro, com a hora em destaque.
        no_dia_escolhido = o_dia(dia) if dia is not None else None

        def gerar(agora: datetime) -> list[HoraDaInfra] | None:
            if no_dia_escolhido is None:
                inicio, fim = agora.replace(minute=0, second=0, microsecond=0) - timedelta(hours=23), agora
            else:
                inicio, fim = no_dia(no_dia_escolhido, agora)
            return self._horas_da_infra(ambiente, inicio, fim) or None

        return self._ler(fontes.fonte_infra_por_hora(ambiente, dia), gerar)

    def infra_por_dia(self, ambiente: Ambiente) -> Leitura[list[HoraDaInfra]]:
        def gerar(agora: datetime) -> list[HoraDaInfra] | None:
            inicio = inicio_do_dia(agora.date() - timedelta(days=fontes.DIAS_DA_INFRA - 1))
            return self._horas_da_infra(ambiente, inicio, agora) or None

        return self._ler(fontes.fonte_infra_por_dia(ambiente), gerar)

    def infra_da_janela(self, ambiente: Ambiente, janela: str) -> Leitura[list[HoraDaInfra]]:
        def gerar(agora: datetime) -> list[HoraDaInfra] | None:
            inicio, fim, passo = fontes.limites_da_janela(janela, agora)
            faixa = fontes.faixa_a_filtrar(janela)
            horas = self._horas_da_infra(ambiente, inicio, fim, passo, com_minutos=True)
            return [h for h in horas if fontes.na_faixa(h.hora, faixa)] or None

        return self._ler(fontes.fonte_infra_da_janela(ambiente, janela), gerar)

    def servicos_no_ar(self, janela: str) -> Leitura[list[ServicoNoAr]]:
        """Os três serviços da Maria no ECS: cópias agora, CPU e memória, pedidos do CloudFront na
        janela, subidas na janela e a subida mais recente (nos 30 dias de logs)."""

        def um(item: tuple[Ambiente, str, str, str, str, str], agora: datetime) -> ServicoNoAr:
            ambiente, regiao, cluster, servico, grupo, distribuicao = item
            inicio, fim, _ = fontes.limites_da_janela(janela, agora)
            dimensoes = [{"Name": "ClusterName", "Value": cluster}, {"Name": "ServiceName", "Value": servico}]
            # Hora a hora (de 5 em 5 minutos na última hora): a AWS só guarda pontos de hora depois de 63 dias.
            segundos = int(fontes.passo_da_janela(janela).total_seconds())
            faixa = fontes.faixa_a_filtrar(janela)
            # As cópias de agora: o último ponto de 1 minuto dos últimos 10 minutos.
            copias = self._varias_series(
                {
                    "rodando": ("ECS/ContainerInsights", "RunningTaskCount", dimensoes, "Minimum"),
                    "desejadas": ("ECS/ContainerInsights", "DesiredTaskCount", dimensoes, "Maximum"),
                },
                60,
                agora - timedelta(minutes=10),
                agora,
                regiao,
            )
            uso = self._varias_series(
                {
                    "cpu_media": ("AWS/ECS", "CPUUtilization", dimensoes, "Average"),
                    "cpu_pico": ("AWS/ECS", "CPUUtilization", dimensoes, "Maximum"),
                    "memoria_pico": ("AWS/ECS", "MemoryUtilization", dimensoes, "Maximum"),
                },
                segundos,
                inicio,
                fim,
                regiao,
            )
            entrada = [{"Name": "DistributionId", "Value": distribuicao}, {"Name": "Region", "Value": "Global"}]
            pedidos = self._varias_series({"p": ("AWS/CloudFront", "Requests", entrada, "Sum")}, segundos, inicio, fim, fontes.REGIAO_GLOBAL)["p"]
            if faixa is not None:
                # A régua de horas em vários dias: só os pontos das horas escolhidas.
                uso = {k: {m: v for m, v in serie.items() if fontes.na_faixa(m, faixa)} for k, serie in uso.items()}
                pedidos = {m: v for m, v in pedidos.items() if fontes.na_faixa(m, faixa)}
            subida = "filter @message like /Application startup complete/ | stats max(@timestamp) as ultima, count(*) as vezes"
            linha = self._consultar_em(regiao, [grupo], agora - timedelta(days=fontes.DIAS_DO_REGISTRO), agora, subida)
            ultima = linha[0].get("ultima") if linha else None
            subida_na_faixa = "filter @message like /Application startup complete/" + fontes.filtro_da_faixa_no_logs(faixa) + " | stats count(*) as vezes"
            na_janela = self._consultar_em(regiao, [grupo], inicio, fim, subida_na_faixa)

            def ultimo(serie: dict[datetime, float]) -> int | None:
                return round(serie[max(serie)]) if serie else None

            def media(serie: dict[datetime, float]) -> float | None:
                return sum(serie.values()) / len(serie) if serie else None

            def pico(serie: dict[datetime, float]) -> float | None:
                return max(serie.values()) if serie else None

            return ServicoNoAr(
                ambiente=ambiente,
                regiao=regiao,
                servico=f"{cluster}/{servico}",
                copias=ultimo(copias["rodando"]),
                desejadas=ultimo(copias["desejadas"]),
                pedidos=round(sum(pedidos.values())),
                cpu_media=media(uso["cpu_media"]),
                cpu_pico=pico(uso["cpu_pico"]),
                memoria_pico=pico(uso["memoria_pico"]),
                reinicios=_inteiro(na_janela[0], "vezes") if na_janela else 0,
                subiu_em=_instante(ultima) if ultima else None,
            )

        def gerar(agora: datetime) -> list[ServicoNoAr] | None:
            with ThreadPoolExecutor(max_workers=len(fontes.SERVICOS_DA_MARIA)) as rodando:
                return list(rodando.map(lambda item: um(item, agora), fontes.SERVICOS_DA_MARIA)) or None

        return self._ler(fontes.fonte_servicos_no_ar(janela), gerar)

    def chamadas_ao_verde(self, ambiente: Ambiente, janela: str) -> Leitura[ChamadasAoVerde]:
        def gerar(agora: datetime) -> ChamadasAoVerde | None:
            inicio, fim, _ = fontes.limites_da_janela(janela, agora)
            faixa = fontes.faixa_a_filtrar(janela)
            consulta = 'filter evento = "verde_chamada"' + fontes.filtro_da_faixa_no_logs(faixa) + " | stats count(*) as n by resultado, status, tipoErro"
            linhas = self._consultar([ambiente], inicio, fim, consulta, limite=10_000)
            if not linhas:
                return None
            por_status: dict[str, int] = {}
            for linha in linhas:
                if linha.get("resultado") != "sucesso" and linha.get("tipoErro") != "nao_encontrado":
                    status = linha.get("status", "")
                    por_status[status] = por_status.get(status, 0) + _inteiro(linha, "n")
            erros = sorted((ErroDoVerde(s, n) for s, n in por_status.items() if n), key=lambda e: -e.vezes)
            return ChamadasAoVerde(sum(_inteiro(linha, "n") for linha in linhas), tuple(erros))

        return self._ler(fontes.fonte_chamadas_ao_verde(ambiente, janela), gerar)


# ── Problemas e defeitos: da linha de log à ocorrência ────────────────────

# A CloudFront espera a origem por 30 s (o padrão da AWS; o cloudfront.tf da Maria não muda).
CORTE_DO_CLOUDFRONT_MS = 30_000
# As rotas da Maria: "/webhooks", "/.env" e afins são varredura de robô (levantamento de 10/11).
ROTAS_DA_API = "^\\/(atendimentos|webhook\\/|fluxos)"
LIMITE_DE_OCORRENCIAS = 2000
CONVERSAS_POR_CONSULTA = 150
# Os eventos que trazem o reqId junto com a conversa: ligam a requisição a ela.
EVENTOS_COM_PEDIDO = (
    "atendimento_criado",
    "resposta_recebida",
    "pergunta_enviada",
    "atendimento_finalizado",
    *EVENTOS_DO_ORQUESTRADOR,
    "orquestrador_inconsistencia",
)
EVENTOS_DE_PROBLEMA = (
    "email_nudecon_falha",
    "atendimento_sem_checkpoint",
    "orquestrador_inconsistencia",
    "whatsapp_envio_falhou",
    "whatsapp_envio_erro",
    "whatsapp_bridge_erro",
)
# As linhas de erro "[função] falha ..." das funções de IA e do fluxo de plano de saúde.
FUNCOES_COM_FALHA = (*FUNCOES_DE_IA, "plano-saude")
TENTATIVAS_DO_VERDE = 3
DEPOIS_RECENTE = timedelta(minutes=30)
# As consultas de uma mesma leitura que podem rodar juntas (as ocorrências: os pedidos e os eventos).
_JUNTAS = ThreadPoolExecutor(max_workers=4, thread_name_prefix="junta")


@dataclass
class _Depois:
    terminou: datetime | None = None
    motivo: str = ""
    expirou: datetime | None = None
    ultima_resposta: datetime | None = None


def _etapa_da_rota(metodo: str, caminho: str) -> tuple[str, str]:
    """ "GET /atendimentos/:chatId" e a conversa do caminho: o `chatId` sai do texto
    que a tela mostra, e volta só para saber o que aconteceu depois."""
    partes = caminho.split("?", 1)[0].strip("/").split("/")
    conversa = ""
    if len(partes) >= 2 and partes[0] == "atendimentos" and partes[1] not in ("respostas", "orquestrador"):
        conversa, partes[1] = urllib.parse.unquote(partes[1]), ":chatId"
    return f"{metodo} /{'/'.join(partes)}".strip(), conversa


def _segundos(valor: str | None) -> float | None:
    return float(valor) / 1000 if valor not in (None, "") else None


def _do_pedido(linha: dict[str, str]) -> tuple[Ocorrencia, str, datetime] | None:
    """Uma requisição com erro ou lenta: a ocorrência, a conversa e a hora de referência (o fim)."""
    if not linha.get("ini"):
        return None
    etapa, da_rota = _etapa_da_rota(linha.get("metodo", ""), linha.get("caminho", ""))
    codigo, ms = _inteiro(linha, "codigo"), _real(linha, "ms")
    if codigo >= 500:
        tipo, texto = "erro_da_maria", f"{codigo} {linha.get('tipo_erro', '')}".strip()
    elif ms >= CORTE_DO_CLOUDFRONT_MS:
        tipo, texto = "resposta_cortada", f"{codigo} depois de {round(ms / 1000)} s"
    else:
        tipo, texto = "recusa", f"{codigo} {linha.get('codigo_erro', '')}".strip()
    ocorrencia = Ocorrencia(
        hora=_instante(linha["ini"]),
        tipo=tipo,
        etapa=etapa,
        codigo=texto,
        demora=ms / 1000 if ms else None,
        fluxo=linha.get("fluxo", ""),
        depois="sem_conversa",
        pedido=linha.get("reqId", ""),
    )
    return ocorrencia, linha.get("conversa") or da_rota, _instante(linha.get("fim") or linha["ini"])


def _do_evento(linha: dict[str, str]) -> tuple[Ocorrencia, str, datetime] | None:
    """Uma linha de problema (o Verde, o e-mail, a IA, o WhatsApp): a ocorrência, a conversa e a hora."""
    if not linha.get("@timestamp"):
        return None
    evento, funcao = linha.get("evento", ""), linha.get("funcao", "")
    tentativa = linha.get("tentativa", "")
    if evento == "verde_chamada":
        tipo, etapa = "verde", f"Verde: {linha.get('chamada', '')}"
        if linha.get("resultado") == "erro":
            codigo = linha.get("tipo_erro") or "sem resposta"
        else:
            codigo = f"{linha.get('status', '')} {linha.get('tipoErro', '')}".strip() or "recusou"
        tentativa = f"{tentativa} de {TENTATIVAS_DO_VERDE}" if tentativa else ""
    elif evento == "email_nudecon_falha":
        tipo, etapa = "email", "Email ao NUDECON"
        codigo = " ".join(x for x in (linha.get("status", ""), linha.get("motivo", ""), linha.get("tipoErro", "")) if x) or "falhou"
    elif evento == "atendimento_sem_checkpoint":
        tipo, etapa, codigo = "conversa_cortada", "Banco das conversas", "sem checkpoint"
    elif evento == "orquestrador_inconsistencia":
        tipo, etapa, codigo = "triagem", "Triagem por escrita livre", "fluxo fora do catálogo"
    elif evento.startswith("whatsapp_"):
        tipo, etapa = "whatsapp", "WhatsApp"
        codigo = linha.get("erroCodigo") or linha.get("status") or evento.removeprefix("whatsapp_").replace("_", " ")
    elif funcao == "plano-saude":
        tipo, etapa, codigo = "fluxo", f"Plano de saúde: {linha.get('no', '')}".rstrip(": "), linha.get("tipoErro") or "falha"
    elif funcao in FUNCOES_DE_IA:
        tipo, etapa, codigo = "ia", f"IA: {funcao}", linha.get("tipo_erro") or "falha"
    else:
        return None
    hora = _instante(linha["@timestamp"])
    ocorrencia = Ocorrencia(
        hora=hora,
        tipo=tipo,
        etapa=etapa,
        codigo=codigo,
        demora=_segundos(linha.get("duracaoMs")),
        fluxo=linha.get("fluxoId", ""),
        depois="sem_conversa",
        tentativa=tentativa,
        pedido=linha.get("reqId", ""),
    )
    return ocorrencia, linha.get("chatId", ""), hora


def _com_o_depois(ocorrencia: Ocorrencia, conversa: str, depois: _Depois | None, referencia: datetime, agora: datetime) -> Ocorrencia:
    """O que aconteceu com a conversa depois da ocorrência: encerrou (com o motivo),
    expirou, seguiu (a pessoa respondeu de novo), parou, ou já estava encerrada."""
    if not conversa:
        return replace(ocorrencia, depois="sem_conversa")
    depois = depois or _Depois()
    if depois.terminou is not None:
        # O encerramento grava-se um instante antes da linha "request completed" do mesmo pedido.
        if depois.terminou >= referencia - timedelta(seconds=1):
            return replace(ocorrencia, depois="encerrou", motivo=depois.motivo)
        return replace(ocorrencia, depois="ja_encerrada", motivo=depois.motivo)
    if depois.expirou is not None and depois.expirou >= referencia:
        return replace(ocorrencia, depois="expirou")
    if depois.ultima_resposta is not None and depois.ultima_resposta > referencia:
        return replace(ocorrencia, depois="seguiu")
    return replace(ocorrencia, depois="recente" if agora - referencia < DEPOIS_RECENTE else "parou")
