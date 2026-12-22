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
PUBLICOS = {"todos": "Para todos", "administracao": "Apenas administração"}
MESES = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro")


class Imagem(NamedTuple):
    """Uma imagem da novidade: um print (antes, depois, passo) ou a capa."""

    papel: str  # capa, antes, depois ou passo
    ordem: int
    arquivo: str  # em assets/novidades/ (as antigas e, em teste local, as geradas); vazio quando a imagem está no S3
    alt: str
    legenda: str = ""
    s3_chave: str = ""  # a imagem no S3 (as geradas, em produção): o Visor a serve por /imagens-das-novidades/

    @property
    def nome_no_s3(self) -> str:
        return self.s3_chave.rsplit("/", 1)[-1]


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
    status: str = "publicado"
    corpo: dict[str, Any] = {}  # o conteúdo estruturado (capa, antes_depois, passos...); vazio nas antigas
    imagens: tuple[Imagem, ...] = ()
    publico: str = "todos"  # uma chave de PUBLICOS: quem lê a novidade

    @property
    def so_administracao(self) -> bool:
        return self.publico == "administracao"

    @property
    def nome_do_publico(self) -> str:
        return PUBLICOS.get(self.publico, PUBLICOS["todos"])

    @property
    def nome_do_tipo(self) -> str:
        return TIPOS[self.tipo]

    @property
    def a_revisar(self) -> bool:
        """Rascunho ou revisada: ainda não saiu para a equipe."""
        return self.status in ("rascunho", "revisado")

    @property
    def tag_da_revisao(self) -> str:
        """A tag que a administração vê na lista: Revisar (rascunho) ou Publicar (revisada); vazia nas publicadas."""
        return {"rascunho": "Revisar", "revisado": "Publicar"}.get(self.status, "")

    @property
    def nome_da_aplicacao(self) -> str:
        """A aplicação de que a novidade fala: Maria, todas as aplicações ou o próprio Visor."""
        return self.aplicacao or VISOR

    @property
    def mes(self) -> str:
        return f"{MESES[self.quando.month - 1].capitalize()} de {self.quando.year}"


_COLUNAS = """n.id::text, n.chave, n.tipo, n.titulo, n.resumo, n.aplicacao, n.corpo,
       (coalesce(n.publicado_em, n.criado_em) at time zone 'America/Sao_Paulo')::date, n.status, n.publico"""
_IMAGENS = """select n.chave, i.papel, i.ordem, coalesce(i.arquivo, ''), i.alt, coalesce(i.legenda, ''), coalesce(i.s3_chave, '')
from visor.novidade_imagens i join visor.novidades n on n.id = i.novidade_id
where {onde} order by i.papel, i.ordem"""

_SQL = f"select {_COLUNAS} from visor.novidades n where n.status = 'publicado' order by n.publicado_em desc, n.chave"
_SQL_PARA_REVISAR = f"select {_COLUNAS} from visor.novidades n where n.status in ('rascunho', 'revisado') order by n.criado_em desc, n.chave"
_SQL_DA_CHAVE = f"select {_COLUNAS} from visor.novidades n where n.chave = %s"


# As novidades mudam pouco: um minuto de cache poupa uma ida ao banco a cada clique.
VALIDADE_EM_SEGUNDOS = 60.0
# Banco fora: não tenta de novo a cada clique (cada tentativa pode levar até 5 s); espera este tempo.
ESPERA_DEPOIS_DE_FALHAR_EM_SEGUNDOS = 15.0
_guardadas: tuple[float, tuple[Novidade, ...]] | None = None
_falhou_em: float | None = None


def _da_linha(linha: tuple[Any, ...], imagens: tuple[Imagem, ...]) -> Novidade:
    id_, chave, tipo, titulo, resumo, aplicacao, corpo, quando, status, publico = linha
    passos = tuple(p["titulo"] for p in corpo.get("passos", []))
    capa = next((i for i in imagens if i.papel == "capa"), None)
    return Novidade(
        chave, quando, tipo, titulo, resumo, corpo.get("onde_fica", ""), passos, corpo.get("tela", "/"),
        capa.arquivo if capa else "", capa.alt if capa else "", aplicacao, id_, status, corpo, imagens, publico,
    )  # fmt: skip


def _imagens_por_chave(conexao: Any, onde: str, parametros: tuple[Any, ...] = ()) -> dict[str, list[Imagem]]:
    por_chave: dict[str, list[Imagem]] = {}
    for chave, papel, ordem, arquivo, alt, legenda, s3_chave in conexao.execute(_IMAGENS.format(onde=onde), parametros):
        por_chave.setdefault(chave, []).append(Imagem(papel, ordem, arquivo, alt, legenda, s3_chave))
    return por_chave


def ler_do_banco() -> tuple[Novidade, ...]:
    """As novidades publicadas, a mais nova primeiro. Levanta `BancoIndisponivel` se o banco não responde."""
    with banco.conectar() as conexao:
        imagens = _imagens_por_chave(conexao, "n.status = 'publicado'")
        return tuple(_da_linha(linha, tuple(imagens.get(linha[1], ()))) for linha in conexao.execute(_SQL))


def ler_para_revisar() -> tuple[Novidade, ...]:
    """Os rascunhos a revisar e as revisadas a publicar (só a administração os vê), a mais nova primeiro."""
    with banco.conectar() as conexao:
        imagens = _imagens_por_chave(conexao, "n.status in ('rascunho', 'revisado')")
        return tuple(_da_linha(linha, tuple(imagens.get(linha[1], ()))) for linha in conexao.execute(_SQL_PARA_REVISAR))


def ler_uma(chave: str) -> Novidade | None:
    """Uma novidade em qualquer status (a tela de revisão abre rascunhos). Sem cache."""
    with banco.conectar() as conexao:
        linha = conexao.execute(_SQL_DA_CHAVE, (chave,)).fetchone()
        if linha is None:
            return None
        imagens = _imagens_por_chave(conexao, "n.chave = %s", (chave,))
        return _da_linha(linha, tuple(imagens.get(chave, ())))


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
