"""As novidades do Visor: o que as Notificações mostram.

Desde 18/12 (issue #118) elas vivem no banco do Visor (schema `visor`, tabela `novidades`), e não mais neste arquivo.
Só as de status `publicado` aparecem; rascunho, revisado e rejeitado ficam fora da lista da equipe.

Só o que muda no próprio Visor: tela nova, botão novo, mudança no jeito de usar. Os alertas das
aplicações (credencial, banco, alarmes) não entram: chegam pelo grupo da equipe no Telegram, e o
Visor já os mostra nas telas de cada assunto.

Cada novidade tem:
- `chave` única e fixa (é o que fica marcado como lido e salvo, e o endereço /notificacoes/<chave>);
- foto: as antigas em assets/novidades/<chave>.webp, tiradas com os dados simulados (`PAINEL_FONTE=simulado`),
  nunca com conversa ou dado de pessoa atendida: o repositório é público. As novas ficam no S3;
- a data é a do dia em que a mudança entrou na produção (`publicado_em`); a mais nova primeiro.

Para o banco, veja `painel/dados/banco.py` e `painel/migracoes/`.
"""

from __future__ import annotations

import time
from datetime import date
from typing import Any, NamedTuple

from painel.dados import banco

TIPOS = {"tela": "Tela nova", "botao": "Botão novo", "mudanca": "Mudança"}
VISOR, MARIA, TODAS_AS_APLICACOES = "Visor", "Maria", "Todas as aplicações"
MESES = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro")


class Novidade(NamedTuple):
    chave: str
    quando: date
    tipo: str  # uma chave de TIPOS
    titulo: str
    resumo: str  # uma frase: o que mudou e para que serve
    onde: str  # como chegar
    passos: tuple[str, ...]  # como usar
    tela: str  # o endereço do botão "Ir para" (com o nome da tela); /notificacoes não ganha botão
    foto: str = ""  # o arquivo em assets/novidades/; vazio: sem foto
    descricao_da_foto: str = ""  # o texto alternativo
    aplicacao: str = VISOR  # Visor, Maria ou Todas as aplicações
    id: str = ""  # o uuid da linha no banco

    @property
    def nome_do_tipo(self) -> str:
        return TIPOS[self.tipo]

    @property
    def nome_da_aplicacao(self) -> str:
        """A aplicação de que a novidade fala: Maria, todas as aplicações ou o próprio Visor."""
        return self.aplicacao or VISOR

    @property
    def mes(self) -> str:
        return f"{MESES[self.quando.month - 1].capitalize()} de {self.quando.year}"


_SQL = """
select n.id::text, n.chave, n.tipo, n.titulo, n.resumo, n.aplicacao, n.corpo,
       (n.publicado_em at time zone 'America/Sao_Paulo')::date,
       c.arquivo, c.alt
from visor.novidades n
left join lateral (
    select arquivo, alt from visor.novidade_imagens i
    where i.novidade_id = n.id and i.papel = 'capa' and i.arquivo is not null
    order by i.ordem limit 1
) c on true
where n.status = 'publicado'
order by n.publicado_em desc, n.chave
"""

# As novidades mudam pouco: um minuto de cache poupa uma ida ao banco a cada clique.
VALIDADE_EM_SEGUNDOS = 60.0
# Banco fora: não tenta de novo a cada clique (cada tentativa pode levar até 5 s); espera este tempo.
ESPERA_DEPOIS_DE_FALHAR_EM_SEGUNDOS = 15.0
_guardadas: tuple[float, tuple[Novidade, ...]] | None = None
_falhou_em: float | None = None


def _da_linha(linha: tuple[Any, ...]) -> Novidade:
    id_, chave, tipo, titulo, resumo, aplicacao, corpo, quando, arquivo, alt = linha
    passos = tuple(p["titulo"] for p in corpo.get("passos", []))
    return Novidade(chave, quando, tipo, titulo, resumo, corpo.get("onde_fica", ""), passos, corpo.get("tela", "/"), arquivo or "", alt or "", aplicacao, id_)


def ler_do_banco() -> tuple[Novidade, ...]:
    """As novidades publicadas, a mais nova primeiro. Levanta `BancoIndisponivel` se o banco não responde."""
    with banco.conectar() as conexao:
        return tuple(_da_linha(linha) for linha in conexao.execute(_SQL))


def todas() -> tuple[Novidade, ...]:
    """As novidades publicadas (com cache curto). Se o banco falha, devolve as últimas lidas; sem nenhuma, levanta o erro."""
    global _guardadas, _falhou_em
    agora = time.monotonic()
    if _guardadas and agora - _guardadas[0] < VALIDADE_EM_SEGUNDOS:
        return _guardadas[1]
    if _falhou_em is not None and agora - _falhou_em < ESPERA_DEPOIS_DE_FALHAR_EM_SEGUNDOS:
        if _guardadas:
            return _guardadas[1]
        raise banco.BancoIndisponivel("o banco falhou há pouco; nova tentativa em instantes")
    try:
        lidas = ler_do_banco()
    except banco.BancoIndisponivel:
        _falhou_em = agora
        if _guardadas:
            return _guardadas[1]
        raise
    _guardadas, _falhou_em = (agora, lidas), None
    return lidas


def esquecer() -> None:
    """Joga fora o cache: a próxima leitura vai ao banco (depois de publicar, e nos testes)."""
    global _guardadas, _falhou_em
    _guardadas = _falhou_em = None
