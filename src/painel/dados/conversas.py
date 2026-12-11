"""As conversas da tela Conversas: a lista das recentes do release e a conversa inteira de um atendimento,
como a Maria gravou (#649), lida na API do release (#653).

É a única parte do Visor que identifica uma conversa (a exceção à regra 4, docs/decisoes.md, 07/12), e por
isso fica fora da `FonteDeDados` e do modelo (dados/modelo.py, que nenhum tipo com chatId ou texto pode
usar): o cache das leituras grava em disco (dados/cache.py), e aqui nada vai para o disco.

- A lista (chatId, primeira e última linha, fluxo) vem dos logs do release e fica só na memória do
  processo, por 1 minuto, para a tela aberta não varrer os logs a cada volta.
- O texto é lido na API a cada abertura, vai para a tela e não fica guardado em lugar nenhum do Visor. Em
  memória, por alguns minutos, fica só o endereço e a chave da API (segredo `visor-maria/api-do-release`).

Quem chama é a tela Conversas, só para a administração (pages/conversas.py confere a cada pedido). Nada do
texto vai para o log: o log do Visor guarda quem abriu e qual chatId (login.registrar_quem), e o log da
Maria guarda a leitura (`historico_lido`, com a contagem).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any, NamedTuple

from painel.dados import fonte_simulada_ligada, fontes
from painel.dados.classificador import EMOCOES_ANTIGAS, EMOCOES_V4, VIOLENCIAS, sem_acento
from painel.dados.modelo import FUSO, NOME_DO_DESFECHO, Ambiente, Estado, Leitura, nome_do_fluxo

registro = logging.getLogger(__name__)


class ConversaRecente(NamedTuple):
    """Uma conversa do release que passou pelos logs: o chatId, a primeira e a última linha, o fluxo da
    última linha e quantas linhas deixou. Sem texto."""

    chat_id: str
    inicio: datetime
    fim: datetime
    fluxo: str
    linhas: int
    # #88: os chatIds dos próximos assuntos desta conversa (`<chatId>-assunto-N`, multi-fluxo da Maria), em ordem.
    partes: tuple[str, ...] = ()
    # #88: de onde a conversa veio. Só o release grava o texto (#649); a produção espera as decisões de LGPD.
    ambiente: Ambiente = Ambiente.RELEASE


class MensagemDaConversa(NamedTuple):
    """Uma mensagem gravada pela Maria (#649), como a API devolve (#653): quem escreveu (assistido, maria ou
    humano), o turno, a hora, o texto (None quando não há: sem chave, expirado ou nunca gravado) e o rótulo
    que a Maria leu (None sem rótulo). No prompt v4 (#75): a emoção, o `tom` (o humor, de 1 muito negativo a 5
    muito positivo) e o `risco` agora. O v3 traz só o `tom`; o v1 e o v2 trazem a emoção antiga e a `violencia`."""

    seq: int
    turno: int
    autor: str
    fluxo: str
    quando: datetime
    texto: str | None
    emocao: str | None = None
    violencia: str | None = None
    tom: int | None = None
    risco: bool | None = None
    # #88: o chatId da parte da conversa (a de origem ou um `-assunto-N`) de onde a mensagem veio.
    chat: str = ""


AUTORES = ("assistido", "maria", "humano")
# #88: a Tykhe manda o botão "Sim"/"Não" como true/false, e a Maria grava assim.
RESPOSTAS_DE_BOTAO = {"true": "Sim", "false": "Não"}
# #88: o próximo assunto do multi-fluxo da Maria (#450) ganha o chatId `<chatId>-assunto-N`.
_PARTE = re.compile(r"^(?P<origem>.+)-assunto-(?P<n>\d+)$")
# Sempre tenta estes assuntos, além dos que a lista conhece: o chatId do assunto pode não ter passado pelos logs.
ASSUNTOS_SEMPRE_TENTADOS = (2, 3)


def origem_e_parte(chat_id: str) -> tuple[str, int]:
    """("abc", 1) para "abc"; ("abc", 2) para "abc-assunto-2"."""
    achado = _PARTE.match(chat_id)
    return (achado["origem"], int(achado["n"])) if achado else (chat_id, 1)


# Como a API do release aceita (Swagger da #653): até 100 caracteres, sem /, ?, # nem espaço.
TAMANHO_MAXIMO_DO_CHAT_ID = 100
PROIBIDOS_NO_CHAT_ID = frozenset("/?# ")
RELER_O_SEGREDO_S = 300.0
PRAZO_DA_API_S = 15.0

SEM_SEGREDO = (
    f"O Visor ainda não tem o endereço e a chave da API do release (segredo {fontes.SEGREDO_DA_API_DO_RELEASE}). "
    "Falta criar o segredo ou dar ao Visor a permissão de lê-lo (infra/painel/conversas.tf)."
)
NAO_GRAVADA = "Esta conversa não tem mensagens gravadas. A Maria grava as conversas do release desde 04/12; as anteriores não aparecem."


class Acesso(NamedTuple):
    endereco: str
    chave: str


class FalhaDaConversa(Exception):
    """A conversa não veio: o texto diz o porquê, sem nada da conversa."""


class NaoGravada(FalhaDaConversa):
    """A API respondeu 404: a conversa não tem mensagens gravadas (anterior a 04/12). Não é falha."""


def _ler_o_segredo_na_aws() -> str:
    import boto3

    cliente = boto3.client("secretsmanager", region_name=fontes.REGIAO_DA_API_DO_RELEASE)
    return str(cliente.get_secret_value(SecretId=fontes.SEGREDO_DA_API_DO_RELEASE)["SecretString"])


def acesso_de(bruto: str) -> Acesso:
    """O JSON do segredo: {"endereco": "https://...", "chave": "..."}."""
    try:
        dados = json.loads(bruto)
        endereco, chave = str(dados["endereco"]).strip().rstrip("/"), str(dados["chave"]).strip()
    except (ValueError, KeyError, TypeError) as erro:
        raise FalhaDaConversa(f"O segredo {fontes.SEGREDO_DA_API_DO_RELEASE} está fora do formato (endereco e chave).") from erro
    if not endereco.startswith("https://") or not chave:
        raise FalhaDaConversa(f"O segredo {fontes.SEGREDO_DA_API_DO_RELEASE} está incompleto (endereco com https e chave).")
    return Acesso(endereco, chave)


def _quando(texto: str) -> datetime:
    """A hora da API (ISO, em UTC quando vem sem fuso), na hora de Brasília."""
    momento = datetime.fromisoformat(texto.replace("Z", "+00:00"))
    return (momento if momento.tzinfo else momento.replace(tzinfo=UTC)).astimezone(FUSO)


def tom_de(valor: Any) -> int | None:
    """O número do tom (1 a 5) do rótulo; fora disso (ausente, texto, 0, 6), None."""
    if isinstance(valor, bool):
        return None
    try:
        tom = int(valor)
    except (TypeError, ValueError):
        return None
    return tom if 1 <= tom <= 5 and str(valor).strip() == str(tom) else None


def emocao_de(valor: Any) -> str | None:
    """A emoção do rótulo, se for uma das conhecidas (v4 ou dos prompts antigos); outra coisa, None."""
    if not isinstance(valor, str):
        return None
    emocao = sem_acento(valor.strip())
    return emocao if emocao in EMOCOES_V4 or emocao in EMOCOES_ANTIGAS else None


def violencia_de(valor: Any) -> str | None:
    """A violência dos prompts v1 e v2, se for uma das três; outra coisa, None."""
    return valor if isinstance(valor, str) and valor in VIOLENCIAS else None


def risco_de(valor: Any) -> bool | None:
    """O risco do v4: só verdadeiro ou falso conta; ausente ou outra coisa, None."""
    return valor if isinstance(valor, bool) else None


def mensagens_de(resposta: dict[str, Any]) -> list[MensagemDaConversa]:
    """As mensagens da resposta de `GET /conversas/:chatId`, em ordem de `seq`. O rótulo mostrado é o da
    versão de prompt mais nova (o último da lista)."""
    mensagens = []
    chat = str(resposta.get("chatId") or "")
    for m in resposta.get("mensagens") or []:
        rotulos = [r for r in (m.get("rotulos") or []) if isinstance(r, dict)]
        rotulo = rotulos[-1] if rotulos else {}
        texto = m.get("texto") if m.get("textoDisponivel", m.get("texto") is not None) else None
        autor = str(m.get("autor") or "")
        if autor == "assistido" and isinstance(texto, str) and texto.strip().lower() in RESPOSTAS_DE_BOTAO:
            texto = RESPOSTAS_DE_BOTAO[texto.strip().lower()]
        mensagens.append(
            MensagemDaConversa(
                int(m.get("seq") or 0),
                int(m.get("turno") or 0),
                autor if autor in AUTORES else "maria",
                str(m.get("fluxoId") or ""),
                _quando(str(m["criadoEm"])),
                None if texto is None else str(texto),
                emocao_de(rotulo.get("emocao")),
                violencia_de(rotulo.get("violencia")),
                tom_de(rotulo.get("tom")),
                risco_de(rotulo.get("risco")),
                chat,
            )
        )
    return sorted(mensagens, key=lambda m: (m.seq, m.turno))


class LeitorDeConversas:
    """Lê uma conversa na API do release. `pedir` recebe o endereço completo e a chave e devolve
    (status, corpo); nos testes, entra um falso."""

    def __init__(
        self,
        ler_segredo: Callable[[], str] = _ler_o_segredo_na_aws,
        pedir: Callable[[str, str], tuple[int, bytes]] | None = None,
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ler_segredo = ler_segredo
        self._pedir = pedir or _pedir_na_api
        self._relogio = relogio
        self._trava = threading.Lock()
        self._acesso: tuple[float, Acesso] | None = None

    def acesso(self) -> Acesso:
        """O endereço e a chave da API do release (#89: a conversa de teste com a Maria usa o mesmo segredo)."""
        return self._acesso_agora()

    def _acesso_agora(self) -> Acesso:
        with self._trava:
            if self._acesso is None or self._relogio() - self._acesso[0] >= RELER_O_SEGREDO_S:
                try:
                    bruto = self._ler_segredo()
                except FalhaDaConversa:
                    raise
                except Exception as erro:  # noqa: BLE001  (sem o segredo ou sem permissão: o motivo é o mesmo para a tela)
                    registro.warning("Conversas: não li o segredo da API do release (%s)", type(erro).__name__)
                    raise FalhaDaConversa(SEM_SEGREDO) from erro
                self._acesso = (self._relogio(), acesso_de(bruto))
            return self._acesso[1]

    def ler(self, chat_id: str) -> list[MensagemDaConversa]:
        chat_id = chat_id.strip()
        if not chat_id or len(chat_id) > TAMANHO_MAXIMO_DO_CHAT_ID or PROIBIDOS_NO_CHAT_ID & set(chat_id):
            raise FalhaDaConversa("Esse chatId não é válido.")
        acesso = self._acesso_agora()
        endereco = f"{acesso.endereco}/conversas/{urllib.parse.quote(chat_id, safe='')}"
        try:
            status, corpo = self._pedir(endereco, acesso.chave)
        except (OSError, TimeoutError) as erro:
            registro.warning("Conversas: a API do release não respondeu (%s)", type(erro).__name__)
            raise FalhaDaConversa("A API do release não respondeu. Tente de novo em alguns minutos.") from erro
        if status == 404:
            raise NaoGravada(NAO_GRAVADA)
        if status == 401:
            with self._trava:
                self._acesso = None
            raise FalhaDaConversa(f"A API do release recusou a chave do segredo {fontes.SEGREDO_DA_API_DO_RELEASE}.")
        if status != 200:
            registro.warning("Conversas: a API do release respondeu %s", status)
            raise FalhaDaConversa(f"A API do release respondeu {status}. Tente de novo em alguns minutos.")
        try:
            return [m._replace(chat=m.chat or chat_id) for m in mensagens_de(json.loads(corpo))]
        except (ValueError, KeyError, TypeError) as erro:
            registro.warning("Conversas: resposta da API fora do formato (%s)", type(erro).__name__)
            raise FalhaDaConversa("A resposta da API do release veio num formato que o Visor não conhece.") from erro


def _pedir_na_api(endereco: str, chave: str) -> tuple[int, bytes]:
    pedido = urllib.request.Request(endereco, headers={"Authorization": f"Bearer {chave}", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(pedido, timeout=PRAZO_DA_API_S) as resposta:
            return int(resposta.status), resposta.read()
    except urllib.error.HTTPError as erro:
        return int(erro.code), b""


# ── A conversa simulada ──────────────────────────────────────────────────────

# Texto inventado, para conferir o desenho sem dado de ninguém.
_SIMULADA: tuple[tuple[str, str, str | None, int | None, bool | None], ...] = (
    ("maria", "Olá! Sou a Maria, da Defensoria Pública. Sobre o que você quer falar?", None, None, None),
    ("assistido", "Meu irmão foi preso ontem e ninguém da família sabe para onde levaram ele.", "angustia", 2, False),
    ("maria", "Entendi. Vou te ajudar a saber onde ele está. Você tem o RG dele?", None, None, None),
    ("assistido", "Tenho sim, mas estou com muito medo do que pode acontecer.", "medo", 1, False),
    ("maria", "Obrigada por me contar. Me envie o RG dele, só os números.", None, None, None),
    ("assistido", "[número]", None, None, None),
    ("maria", "Não achei o processo pelo RG. Vou passar a conversa para o atendimento humano.", None, None, None),
    ("humano", "Oi, aqui é da Defensoria. Já estou vendo o caso do seu irmão.", None, None, None),
)


def conversa_simulada(chat_id: str, agora: datetime) -> list[MensagemDaConversa]:
    inicio = agora - timedelta(minutes=40)
    mensagens = []
    for i, (autor, texto, emocao, tom, risco) in enumerate(_SIMULADA):
        turno = (i + 1) // 2
        sem_texto = i == 5
        mensagens.append(
            MensagemDaConversa(
                i + 1,
                turno,
                autor,
                "3df874f2-675a-4c43-9ec7-480f7c702f50",
                inicio + timedelta(minutes=3 * i),
                None if sem_texto else texto,
                emocao,
                None,
                tom,
                risco,
            )
        )
    return mensagens


# ── Para a tela ──────────────────────────────────────────────────────────────

_LEITOR: LeitorDeConversas | None = None
_TRAVA = threading.Lock()


def _leitor() -> LeitorDeConversas:
    global _LEITOR
    with _TRAVA:
        if _LEITOR is None:
            _LEITOR = LeitorDeConversas()
        return _LEITOR


GUARDAR_A_LISTA_S = 60.0
ESPERA_DA_LISTA_S = 30.0
# #88: a leitura do histórico (`historico_lido`, quando alguém abre a conversa no Visor) não é atividade da conversa:
# sem este filtro, abrir uma conversa de ontem a trazia para "Hoje", com a duração até a abertura.
_SO_A_CONVERSA = 'filter ispresent(chatId) and (not ispresent(evento) or evento != "historico_lido")'
_POR_CHAT = "stats count(*) as linhas, min(@timestamp) as inicio, max(@timestamp) as fim, latest(fluxoId) as fluxo by chatId | sort fim desc"
CONSULTA_DA_LISTA = f"{_SO_A_CONVERSA} | {_POR_CHAT} | limit {fontes.CONVERSAS_NA_LISTA}"
CONSULTA_DO_HISTORICO = f"{_SO_A_CONVERSA} | {_POR_CHAT} | limit {fontes.CONVERSAS_NO_HISTORICO}"


def _instante(texto: str) -> datetime:
    """A hora do Logs Insights ("2026-12-04 20:03:53.725", em UTC), na hora de Brasília."""
    return datetime.strptime(texto[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC).astimezone(FUSO)


def conversas_das_linhas(linhas: list[dict[str, str]]) -> list[ConversaRecente]:
    conversas = [
        ConversaRecente(linha["chatId"], _instante(linha["inicio"]), _instante(linha["fim"]), linha.get("fluxo") or "", int(float(linha.get("linhas") or 0)))
        for linha in linhas
        if linha.get("chatId") and linha.get("inicio") and linha.get("fim")
    ]
    return sorted(conversas, key=lambda c: c.fim, reverse=True)


def juntar_assuntos(conversas: list[ConversaRecente]) -> list[ConversaRecente]:
    """#88: os `<chatId>-assunto-N` entram na conversa de origem (uma linha só na lista), com o início mais cedo, a
    última atividade de todas as partes e as linhas somadas. Sem a origem na lista, o primeiro assunto faz as vezes."""
    grupos: dict[str, list[ConversaRecente]] = {}
    for c in conversas:
        grupos.setdefault(origem_e_parte(c.chat_id)[0], []).append(c)
    juntas = []
    for origem, partes in grupos.items():
        partes.sort(key=lambda c: origem_e_parte(c.chat_id)[1])
        ultima = max(partes, key=lambda c: c.fim)
        juntas.append(
            ConversaRecente(
                origem,
                min(c.inicio for c in partes),
                ultima.fim,
                ultima.fluxo or next((c.fluxo for c in partes if c.fluxo), ""),
                sum(c.linhas for c in partes),
                tuple(c.chat_id for c in partes if c.chat_id != origem),
            )
        )
    return sorted(juntas, key=lambda c: c.fim, reverse=True)


def _consultar_os_logs_do_release(inicio: datetime, fim: datetime, consulta: str = CONSULTA_DA_LISTA) -> list[dict[str, str]]:
    return _consultar_os_logs(Ambiente.RELEASE, inicio, fim, consulta)


# #88: onde cada ambiente grava as linhas com chatId. A produção roda em São Paulo desde 17/11.
GRUPO_DAS_CONVERSAS = {Ambiente.RELEASE: fontes.GRUPO_RELEASE, Ambiente.PRODUCAO: fontes.GRUPO_PRODUCAO_SP}


def _consultar_os_logs(ambiente: Ambiente, inicio: datetime, fim: datetime, consulta: str) -> list[dict[str, str]]:
    import boto3

    logs = boto3.client("logs", region_name=fontes.REGIAO[ambiente])
    qid = logs.start_query(
        logGroupNames=[GRUPO_DAS_CONVERSAS[ambiente]], startTime=int(inicio.timestamp()), endTime=int(fim.timestamp()), queryString=consulta
    )["queryId"]
    prazo, espera = time.monotonic() + ESPERA_DA_LISTA_S, 0.5
    while time.monotonic() < prazo:
        resposta = logs.get_query_results(queryId=qid)
        if resposta["status"] == "Complete":
            return [{c["field"]: c["value"] for c in linha if c["field"] != "@ptr"} for linha in resposta["results"]]
        if resposta["status"] in ("Failed", "Cancelled", "Timeout"):
            raise RuntimeError("consulta falhou")
        time.sleep(espera)
        espera = min(espera * 1.5, 3.0)
    raise TimeoutError("consulta passou do prazo")


def conversas_simuladas(agora: datetime) -> list[ConversaRecente]:
    # Conversas inventadas: o chatId diz que é simulado, e o texto também é inventado.
    fluxos = ("3df874f2-675a-4c43-9ec7-480f7c702f50", "cabb2495-4e12-4f4a-9956-3d20649059bc", "", "84433c84-4776-4b05-a5a0-af8012d8eced")
    return [
        ConversaRecente(
            f"simulado{i + 1:02d}",
            agora - timedelta(hours=3 * i + 1, minutes=7),
            agora - timedelta(hours=3 * i, minutes=40),
            fluxos[i % len(fluxos)],
            6 + (i * 5) % 11,
            ambiente=Ambiente.PRODUCAO if i % 3 == 2 else Ambiente.RELEASE,
        )
        for i in range(8)
    ]


_LISTA_GUARDADA: tuple[float, Leitura[list[ConversaRecente]]] | None = None


def ler_conversas_recentes(consultar: Callable[[datetime, datetime], list[dict[str, str]]] | None = None) -> Leitura[list[ConversaRecente]]:
    """As conversas recentes do release, só em memória, por 1 minuto. A falha não fica guardada."""
    global _LISTA_GUARDADA
    agora = datetime.now(FUSO)
    fonte = fontes.fonte_conversas_recentes()
    if fonte_simulada_ligada():
        return Leitura(conversas_simuladas(agora), Estado.OK, fonte, agora)
    with _TRAVA:
        if consultar is None and _LISTA_GUARDADA is not None and time.monotonic() - _LISTA_GUARDADA[0] < GUARDAR_A_LISTA_S:
            return _LISTA_GUARDADA[1]
    try:
        linhas = (consultar or _consultar_os_logs_do_release)(agora - timedelta(days=fontes.DIAS_DAS_CONVERSAS), agora)
    except Exception as erro:  # noqa: BLE001  (sem permissão, sem credencial ou sem resposta: a tela diz e segue)
        registro.warning("Conversas: não li a lista do release (%s)", type(erro).__name__)
        return Leitura(None, Estado.INDISPONIVEL, fonte, agora, "Os logs do release não responderam agora. Tente de novo em alguns minutos.")
    conversas = conversas_das_linhas(linhas)
    leitura = Leitura(conversas or None, Estado.OK if conversas else Estado.VAZIO, fonte, agora)
    with _TRAVA:
        _LISTA_GUARDADA = (time.monotonic(), leitura)
    return leitura


_HISTORICO_GUARDADO: tuple[float, Leitura[list[ConversaRecente]]] | None = None


def ler_historico_de_conversas(
    consultar: Callable[[Ambiente, datetime, datetime, str], list[dict[str, str]]] | None = None,
) -> Leitura[list[ConversaRecente]]:
    """#88: a lista da tela Conversas: tudo o que os logs do release e da produção guardam (30 dias), com os próximos
    assuntos dentro da conversa de origem e o ambiente de cada uma. Da produção vêm só o chatId, as horas e o fluxo: ela
    não grava o texto (#649). Só em memória, por 1 minuto. A falha não fica guardada; se só um ambiente falha, a lista
    vem com o outro e o motivo diz qual faltou."""
    global _HISTORICO_GUARDADO
    agora = datetime.now(FUSO)
    fonte = fontes.fonte_historico_de_conversas()
    if fonte_simulada_ligada():
        return Leitura(conversas_simuladas(agora), Estado.OK, fonte, agora)
    with _TRAVA:
        if consultar is None and _HISTORICO_GUARDADO is not None and time.monotonic() - _HISTORICO_GUARDADO[0] < GUARDAR_A_LISTA_S:
            return _HISTORICO_GUARDADO[1]
    chamar = consultar or _consultar_os_logs
    conversas: list[ConversaRecente] = []
    faltaram: list[Ambiente] = []
    for ambiente in (Ambiente.RELEASE, Ambiente.PRODUCAO):
        try:
            linhas = chamar(ambiente, agora - timedelta(days=fontes.DIAS_DO_HISTORICO), agora, CONSULTA_DO_HISTORICO)
        except Exception as erro:  # noqa: BLE001  (sem permissão, sem credencial ou sem resposta: a tela diz e segue)
            registro.warning("Conversas: não li o histórico de %s (%s)", ambiente, type(erro).__name__)
            faltaram.append(ambiente)
            continue
        conversas += [c._replace(ambiente=ambiente) for c in juntar_assuntos(conversas_das_linhas(linhas))]
    if len(faltaram) == 2:
        return Leitura(None, Estado.INDISPONIVEL, fonte, agora, "Os logs do release e da produção não responderam agora. Tente de novo em alguns minutos.")
    conversas.sort(key=lambda c: c.fim, reverse=True)
    motivo = (
        f"Os logs {'da produção' if faltaram[0] is Ambiente.PRODUCAO else 'do release'} não responderam agora: a lista está sem eles." if faltaram else None
    )
    leitura = Leitura(conversas or None, Estado.OK if conversas else Estado.VAZIO, fonte, agora, motivo)
    if not faltaram:
        with _TRAVA:
            _HISTORICO_GUARDADO = (time.monotonic(), leitura)
    return leitura


def no_periodo(conversas: list[ConversaRecente], primeiro: date | None, ultimo: date | None, faixa: tuple[int, int] | None = None) -> list[ConversaRecente]:
    """11/12: as conversas cuja última linha cai entre os dois dias (inclusive) e, com a régua, nas horas dela."""
    escolhidas = []
    for c in conversas:
        fim = c.fim.astimezone(FUSO)
        if primeiro is not None and ultimo is not None and not primeiro <= fim.date() <= ultimo:
            continue
        if faixa is not None and not faixa[0] <= fim.hour < faixa[1]:
            continue
        escolhidas.append(c)
    return escolhidas


def por_hora(conversas: list[ConversaRecente]) -> list[int]:
    """Quantas conversas terminaram em cada hora do dia, para as barras da régua."""
    horas = [0] * 24
    for c in conversas:
        horas[c.fim.astimezone(FUSO).hour] += 1
    return horas


def conversa_da_lista(chat_id: str, ambiente: Ambiente) -> ConversaRecente | None:
    """#88: a linha da lista guardada (chatId, horas, fluxo), para a conversa da produção, que não tem texto."""
    guardado = _HISTORICO_GUARDADO[1].valor if _HISTORICO_GUARDADO is not None else None
    origem = origem_e_parte(chat_id)[0]
    return next((c for c in guardado or [] if c.chat_id == origem and c.ambiente is ambiente), None)


def _partes_conhecidas(origem: str) -> list[str]:
    """Os `-assunto-N` desta conversa que a lista guardada conhece, mais os que sempre se tenta."""
    guardado = _HISTORICO_GUARDADO[1].valor if _HISTORICO_GUARDADO is not None else None
    conhecidas = next((c.partes for c in guardado or [] if c.chat_id == origem and c.ambiente is Ambiente.RELEASE), ())
    tentadas = [f"{origem}-assunto-{n}" for n in ASSUNTOS_SEMPRE_TENTADOS]
    return sorted(set(conhecidas) | set(tentadas), key=lambda c: origem_e_parte(c)[1])


def juntar_partes(por_parte: list[list[MensagemDaConversa]]) -> list[MensagemDaConversa]:
    """#88: a conversa de origem e os próximos assuntos numa linha só, pela hora, com `seq` renumerado (1, 2, 3...)
    para o classificador e a tela continuarem com uma chave única por mensagem. A ordem dentro de uma parte fica."""
    juntas = [(m.quando, indice, m.seq, m) for indice, parte in enumerate(por_parte) for m in parte]
    juntas.sort(key=lambda t: (t[0], t[1], t[2]))
    return [m._replace(seq=n) for n, (_, _, _, m) in enumerate(juntas, start=1)]


# O que o classificador da Maria deixou nos logs do release (sentimento.py, #649): só as falhas viram linha
# (sentimento_nao_classificou e sentimento_saida_invalida); o rótulo bom vai para o banco, e a tela o lê pela API.
CONSULTA_DO_TOM = "filter evento like /^sentimento_/ | stats count(*) as n by evento"
EVENTOS_DO_TOM = {"sentimento_nao_classificou": "não classificou (falha ou prazo)", "sentimento_saida_invalida": "saída fora do formato"}
_EVENTOS_GUARDADOS: dict[tuple[Any, ...], tuple[float, Leitura[dict[str, int]]]] = {}


def ler_eventos_do_tom(
    consultar: Callable[[datetime, datetime, str], list[dict[str, str]]] | None = None,
    inicio: datetime | None = None,
    fim: datetime | None = None,
    faixa: tuple[int, int] | None = None,
) -> Leitura[dict[str, int]]:
    """As falhas do classificador da Maria nos logs do release, por evento: nos últimos dias ou, desde 11/12, entre
    `inicio` e `fim` e só nas horas da `faixa` (hora de Brasília). 5 minutos na memória."""
    agora = datetime.now(FUSO)
    fonte = fontes.fonte_eventos_do_tom()
    if fonte_simulada_ligada():
        return Leitura({"sentimento_nao_classificou": 0, "sentimento_saida_invalida": 0}, Estado.OK, fonte, agora)
    inicio = inicio or agora - timedelta(days=fontes.DIAS_DAS_CONVERSAS)
    fim = min(fim or agora, agora)
    chave = (inicio.isoformat(timespec="minutes"), fim.isoformat(timespec="minutes") if fim < agora - timedelta(minutes=5) else "agora", faixa)
    with _TRAVA:
        guardado = _EVENTOS_GUARDADOS.get(chave)
        if consultar is None and guardado is not None and time.monotonic() - guardado[0] < 300:
            return guardado[1]
    consulta = f"filter evento like /^sentimento_/{fontes.filtro_da_faixa_no_logs(faixa)} | stats count(*) as n by evento"
    try:
        chamar = consultar or _consultar_os_logs_do_release
        linhas = chamar(inicio, max(fim, inicio), consulta)
    except Exception as erro:  # noqa: BLE001
        registro.warning("Análise do tom: não li os eventos do classificador (%s)", type(erro).__name__)
        return Leitura(None, Estado.INDISPONIVEL, fonte, agora, "Os logs do release não responderam agora.")
    contagem = {evento: 0 for evento in EVENTOS_DO_TOM}
    for linha in linhas:
        if linha.get("evento") in contagem:
            contagem[linha["evento"]] = int(float(linha.get("n") or 0))
    leitura = Leitura(contagem, Estado.OK, fonte, agora)
    with _TRAVA:
        _EVENTOS_GUARDADOS[chave] = (time.monotonic(), leitura)
    return leitura


def ler_conversa(chat_id: str) -> Leitura[list[MensagemDaConversa]]:
    """A conversa, como `Leitura` (para a nota de fonte da tela), lida na hora e nunca guardada.

    #88: a conversa inteira, numa linha só: a de origem e os próximos assuntos (`-assunto-N`). Abrir um assunto abre a
    conversa toda. A primeira pergunta de um próximo assunto fica gravada na conversa de origem (a Maria grava com o
    chatId do pedido), e o assunto só ganha mensagens quando a pessoa responde nele: por isso ele abria vazio."""
    agora = datetime.now(FUSO)
    fonte = fontes.fonte_conversa()
    if fonte_simulada_ligada():
        return Leitura(conversa_simulada(chat_id, agora), Estado.OK, fonte, agora)
    origem = origem_e_parte(chat_id.strip())[0]
    leitor = _leitor()
    por_parte: list[list[MensagemDaConversa]] = []
    for parte in [origem, *_partes_conhecidas(origem)]:
        try:
            por_parte.append(leitor.ler(parte))
        except NaoGravada:
            continue
        except FalhaDaConversa as erro:
            if parte == origem:
                return Leitura(None, Estado.INDISPONIVEL, fonte, agora, str(erro))
            registro.warning("Conversas: não li uma parte da conversa (%s)", type(erro).__name__)
    mensagens = juntar_partes(por_parte)
    if not mensagens:
        return Leitura(None, Estado.VAZIO, fonte, agora, NAO_GRAVADA)
    return Leitura(mensagens, Estado.OK, fonte, agora)


# ── A linha do tempo do caso (11/12) ─────────────────────────────────────────
#
# O que aconteceu na conversa, com hora, minuto e segundo, tirado dos logs da Maria (sem texto): a entrada, o
# fluxo, as consultas ao Verde, os erros, o encaminhamento e o fim. Serve também para a produção, que não grava o
# texto. Fica só na memória, por 1 minuto, como a lista.


class PassoDoCaso(NamedTuple):
    """Um passo da linha do tempo: quando, o tipo (entrada, fluxo, conversa, verde, aviso, erro, encaminhamento,
    fim, assunto ou outro), o título e o detalhe. Na conversa, `ate` é a última linha do trecho, e `vezes` diz
    quantas perguntas e respostas ele junta. `parte` é o assunto (1, 2, 3...)."""

    quando: datetime
    tipo: str
    titulo: str
    detalhe: str = ""
    ate: datetime | None = None
    parte: int = 1


# Até 100 caracteres, sem aspas, barra invertida, espaço, /, ? nem #: o chatId entra entre aspas na consulta.
_CABE_NA_CONSULTA = re.compile(r'[^"\\\s/?#]{1,100}')
PASSOS_NO_MAXIMO = 500
CAMPOS_DO_CASO = "@timestamp as quando, chatId as parte, evento, fluxoId as fluxo, chamada, resultado, tipoErro, duracaoMs, destino, motivoHandoff, level"
# A conversa em si (pergunta e resposta): vira um trecho só, para a linha do tempo não repetir cada mensagem.
EVENTOS_DA_CONVERSA = frozenset({"pergunta_enviada", "resposta_recebida", "orquestrador_pergunta_enviada", "assuntos_em_aberto_listados"})
NOME_DA_CHAMADA = {
    "pessoa": "busca da pessoa",
    "processo": "processo",
    "cep": "CEP",
    "plantao-vigente": "plantão do dia",
    "orgao-violencia-domestica": "órgão de violência doméstica",
    "encaminhamento": "encaminhamento ao órgão",
}
NOME_DO_RESULTADO = {"nao_encontrado": "não achou", "timeout": "passou do prazo", "auth_ou_infra": "falhou (acesso ou rede)"}
# Os eventos de um passo só, com o tipo e o título.
PASSOS_SIMPLES = {
    "orquestrador_redirecionado": ("fluxo", "Mudou de fluxo"),
    "proximo_assunto_redirecionado": ("fluxo", "Mudou de fluxo"),
    "orquestrador_finalizado_sem_fluxo": ("fim", "Terminou sem achar um fluxo"),
    "processo_consulta_segundo_plano": ("verde", "Consulta do processo em segundo plano"),
    "cpf_digito_invalido": ("aviso", "CPF com dígito errado: a Maria pediu de novo"),
    "rg_parece_cpf": ("aviso", "O RG parecia um CPF: a Maria pediu de novo"),
    "atendimento_expirado": ("fim", "Expirou: a pessoa não voltou"),
    "conversa_encerrada": ("fim", "Conversa encerrada"),
    "proximo_assunto_aberto": ("assunto", "Abriu outro assunto"),
    "ttl_confirmacao_solicitada": ("conversa", "A Maria perguntou se a pessoa ainda estava ali"),
    "atendimento_sem_checkpoint": ("erro", "A Maria perdeu onde a conversa estava"),
}


def cabe_na_consulta(chat_id: str) -> bool:
    return bool(_CABE_NA_CONSULTA.fullmatch(chat_id))


def consulta_do_caso(origem: str) -> str:
    """As linhas da conversa e dos próximos assuntos (`-assunto-N`), com evento ou erro, fora a leitura do Visor.
    O `like` acha o pedaço em qualquer lugar: o que não é desta conversa sai depois, em `passos_das_linhas`."""
    if not cabe_na_consulta(origem):
        raise ValueError("chatId fora do que cabe na consulta")
    return (
        f'filter chatId = "{origem}" or chatId like "{origem}-assunto-"'
        ' | filter (ispresent(evento) and evento != "historico_lido") or level >= 50'
        f" | fields {CAMPOS_DO_CASO} | sort @timestamp asc | limit {PASSOS_NO_MAXIMO}"
    )


def _fluxo_ou_vazio(fluxo: str) -> str:
    return nome_do_fluxo(fluxo) if fluxo else ""


def _segundos(ms: str | None) -> str:
    try:
        valor = float(ms or "")
    except ValueError:
        return ""
    return f"{valor / 1000:.1f} s".replace(".", ",")


def _passo_da_linha(linha: dict[str, str], seguinte: dict[str, str] | None, quando: datetime, parte: int) -> PassoDoCaso | None:
    evento = linha.get("evento") or ""
    fluxo = linha.get("fluxo") or (seguinte or {}).get("fluxo") or ""
    nivel = float(linha.get("level") or 0)
    if evento == "atendimento_criado":
        return PassoDoCaso(quando, "entrada", "Entrada no fluxo", _fluxo_ou_vazio(fluxo), parte=parte)
    if evento == "orquestrador_fluxo_identificado":
        return PassoDoCaso(quando, "fluxo", "A triagem achou o fluxo", _fluxo_ou_vazio(fluxo), parte=parte)
    if evento == "verde_chamada":
        chamada = linha.get("chamada") or ""
        nome = NOME_DA_CHAMADA.get(chamada, chamada.replace("-", " ") or "sem nome")
        ok = linha.get("resultado") == "sucesso"
        erro = linha.get("tipoErro") or ""
        como = "deu certo" if ok else NOME_DO_RESULTADO.get(erro, f"não deu certo ({erro.replace('_', ' ')})" if erro else "não deu certo")
        tempo = _segundos(linha.get("duracaoMs"))
        tipo = "verde" if ok or erro == "nao_encontrado" else "erro"
        return PassoDoCaso(quando, tipo, f"Consulta ao Verde: {nome}", f"{como} · {tempo}" if tempo else como, parte=parte)
    if evento == "atendimento_finalizado":
        destino, motivo = linha.get("destino") or "", linha.get("motivoHandoff") or ""
        if destino == "atendimento_humano" or motivo:
            return PassoDoCaso(quando, "encaminhamento", "Foi para o atendimento humano", NOME_DO_DESFECHO.get(motivo, motivo.replace("_", " ")), parte=parte)
        if destino == "agendamento":
            return PassoDoCaso(quando, "fim", "Terminou no agendamento", parte=parte)
        return PassoDoCaso(quando, "fim", "Terminou na Maria", destino.replace("_", " "), parte=parte)
    if evento in PASSOS_SIMPLES:
        tipo, titulo = PASSOS_SIMPLES[evento]
        detalhe = _fluxo_ou_vazio(linha.get("fluxo") or "") if tipo == "fluxo" else ""
        return PassoDoCaso(quando, tipo, titulo, detalhe, parte=parte)
    if nivel >= 50:
        return PassoDoCaso(quando, "erro", "Erro na Maria", evento.replace("_", " "), parte=parte)
    if evento.startswith("sentimento_") or not evento:
        return None
    return PassoDoCaso(quando, "outro", evento.replace("_", " ").capitalize(), parte=parte)


def passos_das_linhas(linhas: list[dict[str, str]], origem: str) -> list[PassoDoCaso]:
    """As linhas dos logs, na ordem, viram passos. Perguntas e respostas seguidas viram um trecho só ("3 perguntas
    e 2 respostas"), com a hora do começo e a do fim. Linha de outra conversa (o `like` acha pedaço) fica de fora."""
    da_conversa = []
    for linha in linhas:
        o, n = origem_e_parte(linha.get("parte") or "")
        if o == origem and linha.get("quando"):
            da_conversa.append((linha, n))
    passos: list[PassoDoCaso] = []
    trecho: list[tuple[datetime, str, int]] = []

    def fechar_o_trecho() -> None:
        if not trecho:
            return
        perguntas = sum(e != "resposta_recebida" for _, e, _ in trecho)
        respostas = len(trecho) - perguntas
        partes = [f"{perguntas} pergunta{'s' if perguntas != 1 else ''} da Maria"] if perguntas else []
        partes += [f"{respostas} resposta{'s' if respostas != 1 else ''} da pessoa"] if respostas else []
        passos.append(PassoDoCaso(trecho[0][0], "conversa", "Conversa", " e ".join(partes), trecho[-1][0] if len(trecho) > 1 else None, trecho[0][2]))
        trecho.clear()

    for i, (linha, parte) in enumerate(da_conversa):
        quando = _instante(linha["quando"])
        evento = linha.get("evento") or ""
        if evento in EVENTOS_DA_CONVERSA and float(linha.get("level") or 0) < 50:
            if trecho and trecho[-1][2] != parte:
                fechar_o_trecho()
            trecho.append((quando, evento, parte))
            continue
        fechar_o_trecho()
        seguinte = da_conversa[i + 1][0] if i + 1 < len(da_conversa) else None
        passo = _passo_da_linha(linha, seguinte, quando, parte)
        if passo is not None:
            passos.append(passo)
    fechar_o_trecho()
    return passos


def passos_simulados(agora: datetime) -> list[PassoDoCaso]:
    # Inventados, para conferir o desenho sem dado de ninguém.
    inicio = (agora - timedelta(minutes=40)).replace(microsecond=0)
    fluxo = nome_do_fluxo("3df874f2-675a-4c43-9ec7-480f7c702f50")
    return [
        PassoDoCaso(inicio, "fluxo", "A triagem achou o fluxo", fluxo),
        PassoDoCaso(inicio + timedelta(seconds=1), "entrada", "Entrada no fluxo", fluxo),
        PassoDoCaso(
            inicio + timedelta(seconds=2), "conversa", "Conversa", "3 perguntas da Maria e 2 respostas da pessoa", inicio + timedelta(minutes=9, seconds=12)
        ),
        PassoDoCaso(inicio + timedelta(minutes=9, seconds=40), "aviso", "O RG parecia um CPF: a Maria pediu de novo"),
        PassoDoCaso(inicio + timedelta(minutes=12, seconds=5), "verde", "Consulta ao Verde: busca da pessoa", "não achou · 1,4 s"),
        PassoDoCaso(inicio + timedelta(minutes=12, seconds=7), "encaminhamento", "Foi para o atendimento humano", "RG não encontrado"),
    ]


GUARDAR_O_CASO_S = 60.0
_CASOS_GUARDADOS: dict[tuple[Ambiente, str], tuple[float, Leitura[list[PassoDoCaso]]]] = {}


def ler_linha_do_tempo(
    chat_id: str,
    ambiente: Ambiente,
    conversa: ConversaRecente | None = None,
    consultar: Callable[[Ambiente, datetime, datetime, str], list[dict[str, str]]] | None = None,
) -> Leitura[list[PassoDoCaso]]:
    """A linha do tempo da conversa (com os próximos assuntos), dos logs do ambiente. Com a linha da lista, a
    consulta olha só a janela da conversa (com 5 minutos de folga); sem ela, os 30 dias. Só em memória, 1 minuto."""
    agora = datetime.now(FUSO)
    fonte = fontes.fonte_linha_do_tempo()
    origem = origem_e_parte(chat_id.strip())[0]
    if fonte_simulada_ligada():
        return Leitura(passos_simulados(agora), Estado.OK, fonte, agora)
    if not cabe_na_consulta(origem):
        return Leitura(None, Estado.INDISPONIVEL, fonte, agora, "Esse chatId não cabe na consulta dos logs.")
    chave = (ambiente, origem)
    with _TRAVA:
        guardado = _CASOS_GUARDADOS.get(chave)
        if consultar is None and guardado is not None and time.monotonic() - guardado[0] < GUARDAR_O_CASO_S:
            return guardado[1]
    folga = timedelta(minutes=5)
    inicio, fim = (conversa.inicio - folga, min(conversa.fim + folga, agora)) if conversa else (agora - timedelta(days=fontes.DIAS_DO_HISTORICO), agora)
    try:
        linhas = (consultar or _consultar_os_logs)(ambiente, inicio, fim, consulta_do_caso(origem))
    except Exception as erro:  # noqa: BLE001  (sem permissão, sem credencial ou sem resposta: a tela diz e segue)
        registro.warning("Conversas: não li a linha do tempo (%s)", type(erro).__name__)
        return Leitura(None, Estado.INDISPONIVEL, fonte, agora, "Os logs não responderam agora. Tente de novo em alguns minutos.")
    passos = passos_das_linhas(linhas, origem)
    leitura = Leitura(passos or None, Estado.OK if passos else Estado.VAZIO, fonte, agora, None if passos else "Nenhum evento desta conversa nos logs.")
    with _TRAVA:
        _CASOS_GUARDADOS[chave] = (time.monotonic(), leitura)
    return leitura


# ── O código do caso (11/12) ─────────────────────────────────────────────────
#
# Um código curto para citar a conversa sem o chatId (numa reunião, numa issue): 5 letras e números, sempre o mesmo
# para a mesma conversa. Sai de um HMAC com a chave do segredo da API do release, então não dá para voltar ao chatId
# nem para gerar o código de um telefone sem a chave.


def codigo_do_caso(chat_id: str, chave: str) -> str:
    origem = origem_e_parte(chat_id.strip())[0]
    resumo = hmac.new(chave.encode(), origem.encode(), hashlib.sha256).digest()
    return base64.b32encode(resumo).decode()[:5]


def codigo(chat_id: str) -> str | None:
    """O código do caso, ou None sem o segredo (antes de criar, ou sem permissão)."""
    if fonte_simulada_ligada():
        return codigo_do_caso(chat_id, "simulado")
    try:
        return codigo_do_caso(chat_id, _leitor().acesso().chave)
    except FalhaDaConversa:
        return None
