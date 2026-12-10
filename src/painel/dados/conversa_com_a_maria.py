"""A conversa de teste com a Maria do release (#89): a administração escreve como uma pessoa atendida, e a Maria
responde de verdade, pela API do release, como responde à Tykhe.

- Começa pelo orquestrador (`POST /atendimentos/orquestrador`, com `mensagem`) e segue o link `responder` de cada
  resposta (`{chatId, resposta}`), como o roteiro de QA da staging. Sem o link, a conversa acabou.
- O chatId começa com `teste-visor-`, para a conversa ser reconhecida como teste nos logs e na gravação do release.
- **Sem RG nem CPF**: o Verde de homologação tem cópia de dados reais, e o QA nunca procura documento lá. Mensagem com
  7 dígitos ou mais seguidos (com ou sem ponto, traço, barra ou espaço) é recusada antes de sair do Visor.
- O endereço e a chave vêm do segredo da tela Conversas (`visor-maria/api-do-release`). O texto não vai para o log.
"""

from __future__ import annotations

import json
import logging
import re
import secrets
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any, NamedTuple

from painel.dados import fonte_simulada_ligada
from painel.dados.conversas import Acesso, FalhaDaConversa, _leitor

registro = logging.getLogger(__name__)

PREFIXO_DO_CHAT = "teste-visor-"
PRAZO_S = 40.0
TAMANHO_MAXIMO = 600
_DOCUMENTO = re.compile(r"(?:\d[.\-/ ]?){6}\d")
SEM_DOCUMENTO = (
    "Esta mensagem tem um número longo, que parece RG, CPF ou processo. No teste não se usa documento: o Verde de homologação "
    "tem cópia de dados reais. Escreva sem o número; os fluxos que pedem documento param aqui."
)
# Como a Tykhe responde aos botões de Sim e Não.
SIM_NAO = {"Sim": "true", "Não": "false"}
DESFECHOS = {
    "concluido": "Concluído pela Maria",
    "handoff_humano": "Vai para o atendimento humano",
    "redirecionado": "Vai para a Tykhe",
}


class FalaDaMaria(NamedTuple):
    """O que a Maria respondeu numa rodada."""

    texto: str
    tipo: str
    opcoes: tuple[str, ...]
    status: str
    responder: str | None
    tipo_caso: str | None
    motivo: str | None


def tem_documento(texto: str) -> bool:
    return bool(_DOCUMENTO.search(texto))


def novo_chat() -> str:
    return f"{PREFIXO_DO_CHAT}{secrets.token_hex(6)}"


def fala_de(corpo: dict[str, Any]) -> FalaDaMaria:
    links = corpo.get("_links")
    responder_link = links.get("responder") if isinstance(links, dict) else None
    responder = responder_link.get("href") if isinstance(responder_link, dict) else None
    opcoes = corpo.get("opcoes")
    return FalaDaMaria(
        str(corpo.get("resposta") or corpo.get("mensagemFinal") or ""),
        str(corpo.get("tipoResposta") or "texto"),
        tuple(str(o) for o in opcoes) if isinstance(opcoes, list) else (),
        str(corpo.get("status") or ""),
        str(responder) if isinstance(responder, str) and responder.startswith("/atendimentos") else None,
        str(corpo["tipoCaso"]) if corpo.get("tipoCaso") else None,
        str(corpo["motivoHandoff"]) if corpo.get("motivoHandoff") else None,
    )


def valor_da_resposta(texto: str, fala: FalaDaMaria | None) -> str:
    """No Sim/Não, a Tykhe manda true/false; o resto vai como foi escrito ou clicado."""
    if fala is not None and fala.tipo == "sim_nao" and texto in SIM_NAO:
        return SIM_NAO[texto]
    return texto


def _postar(acesso: Acesso, rota: str, corpo: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    pedido = urllib.request.Request(
        acesso.endereco + rota,
        data=json.dumps(corpo).encode(),
        method="POST",
        headers={"Authorization": f"Bearer {acesso.chave}", "Content-Type": "application/json", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(pedido, timeout=PRAZO_S) as resposta:
            status, bruto = int(resposta.status), resposta.read()
    except urllib.error.HTTPError as erro:
        status, bruto = int(erro.code), erro.read()
    try:
        dados = json.loads(bruto or b"{}")
    except ValueError:
        dados = {}
    return status, dados if isinstance(dados, dict) else {}


Postar = Callable[[str, dict[str, Any]], tuple[int, dict[str, Any]]]


def _postar_no_release() -> Postar:
    acesso = _leitor().acesso()
    return lambda rota, corpo: _postar(acesso, rota, corpo)


# Na fonte simulada, uma Maria inventada, para conferir o desenho sem chamar a API.
_SIMULADA = (
    {
        "resposta": "Entendi. Para te ajudar, preciso confirmar: você é a vítima dessa violência?",
        "tipoResposta": "sim_nao",
        "opcoes": ["Sim", "Não"],
        "status": "em_andamento",
        "_links": {"responder": {"href": "/atendimentos/respostas"}},
    },
    {
        "resposta": "Obrigada por confiar em mim. Você está em segurança agora?",
        "tipoResposta": "sim_nao",
        "opcoes": ["Sim", "Não"],
        "status": "em_andamento",
        "_links": {"responder": {"href": "/atendimentos/respostas"}},
    },
    {
        "resposta": "Qual o seu CPF? Informe apenas os números.",
        "tipoResposta": "texto",
        "status": "em_andamento",
        "_links": {"responder": {"href": "/atendimentos/respostas"}},
    },
    {"resposta": "Vou passar a conversa para o atendimento humano da Defensoria.", "status": "handoff_humano", "motivoHandoff": "simulado"},
)


def _postar_simulado(rodada: int) -> Postar:
    return lambda _rota, _corpo: (200, _SIMULADA[min(rodada, len(_SIMULADA) - 1)])


def falar(chat_id: str, texto: str, anterior: FalaDaMaria | None, postar: Postar | None = None, rodada: int = 0) -> FalaDaMaria:
    """Manda a mensagem (sem `anterior`, abre pelo orquestrador) e devolve a fala da Maria. `rodada` (0, 1, 2...) só
    escolhe a fala da Maria inventada, na fonte simulada."""
    if tem_documento(texto):
        raise FalhaDaConversa(SEM_DOCUMENTO)
    if anterior is not None and anterior.responder is None:
        raise FalhaDaConversa("Esta conversa já acabou. Comece outra.")
    try:
        chamar = postar or (_postar_simulado(rodada) if fonte_simulada_ligada() else _postar_no_release())
        if anterior is None:
            status, corpo = chamar("/atendimentos/orquestrador", {"chatId": chat_id, "idUsuario": chat_id, "mensagem": texto})
        else:
            status, corpo = chamar(str(anterior.responder), {"chatId": chat_id, "resposta": valor_da_resposta(texto, anterior)})
    except FalhaDaConversa:
        raise
    except (OSError, TimeoutError) as erro:
        registro.warning("Conversa com a Maria: a API do release não respondeu (%s)", type(erro).__name__)
        raise FalhaDaConversa("A API do release não respondeu. Tente de novo em alguns minutos.") from erro
    if status != 200:
        registro.warning("Conversa com a Maria: a API do release respondeu %s", status)
        motivo = corpo.get("erro") if isinstance(corpo.get("erro"), str) else None
        raise FalhaDaConversa(f"A API do release respondeu {status}" + (f": {motivo}" if motivo else "") + ".")
    return fala_de(corpo)


_PEDE_DOCUMENTO = re.compile(r"\b(CPF|RG)\b|n[uú]mero do processo", re.IGNORECASE)
PAROU_NO_DOCUMENTO = "Parou no pedido de documento (o teste não consulta o Verde)"


def pede_documento(fala: FalaDaMaria | None) -> bool:
    """A Maria pediu RG, CPF ou número de processo: daqui o teste não segue, e a tela oferece encerrar."""
    return fala is not None and fala.responder is not None and fala.tipo != "sim_nao" and bool(_PEDE_DOCUMENTO.search(fala.texto))


def desfecho(fala: FalaDaMaria) -> str | None:
    """O desfecho, quando a conversa acabou; None enquanto a Maria espera resposta."""
    if fala.responder is not None:
        return None
    nome = DESFECHOS.get(fala.status, fala.status or "Terminou")
    detalhe = fala.tipo_caso or fala.motivo
    return f"{nome} ({detalhe})" if detalhe else nome
