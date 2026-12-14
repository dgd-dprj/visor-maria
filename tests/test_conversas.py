"""A tela Conversas (07/12): quem vê, o registro de quem abriu, a leitura da API do release fora do cache e os balões."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from datetime import datetime
from typing import Any

import pytest

from painel.componentes.administracao import QuemVe
from painel.dados import conversas as dados_das_conversas
from painel.dados import fontes, obter_fonte
from painel.dados.consultas import CONSULTAS
from painel.dados.conversas import NAO_GRAVADA, SEM_SEGREDO, ConversaRecente, FalhaDaConversa, LeitorDeConversas, MensagemDaConversa, mensagens_de
from painel.dados.modelo import FUSO, Ambiente, Estado, Leitura
from painel.pages import conversas

SEGREDO = json.dumps({"endereco": "https://release.exemplo.org/", "chave": "chave-de-teste"})
RESPOSTA: dict[str, Any] = {
    "chatId": "chat-1",
    "mensagens": [
        {
            "id": 2,
            "seq": 2,
            "turno": 1,
            "autor": "assistido",
            "fluxoId": "f",
            "criadoEm": "2026-12-04T20:00:05+00:00",
            "texto": "Preciso de ajuda.",
            "textoDisponivel": True,
            "rotulos": [{"emocao": "triste", "violencia": "nenhuma"}, {"emocao": "vulneravel", "violencia": "relata"}],
        },
        {
            "id": 1,
            "seq": 1,
            "turno": 0,
            "autor": "maria",
            "fluxoId": "f",
            "criadoEm": "2026-12-04T20:00:00",
            "texto": "Olá!",
            "textoDisponivel": True,
            "rotulos": [],
        },
        {
            "id": 3,
            "seq": 3,
            "turno": 1,
            "autor": "maria",
            "fluxoId": "f",
            "criadoEm": "2026-12-04T20:00:09Z",
            "texto": None,
            "textoDisponivel": False,
            "rotulos": [],
        },
    ],
}


def _textos(componente: Any) -> list[str]:
    if isinstance(componente, str):
        return [componente]
    if isinstance(componente, (list, tuple)):
        return [t for c in componente for t in _textos(c)]
    filhos = getattr(componente, "children", None)
    return _textos(filhos) if filhos is not None else []


def _leitor(status: int = 200, corpo: Any = RESPOSTA, segredo: Callable[[], str] | None = None) -> tuple[LeitorDeConversas, list[tuple[str, str]]]:
    pedidos: list[tuple[str, str]] = []

    def pedir(endereco: str, chave: str) -> tuple[int, bytes]:
        pedidos.append((endereco, chave))
        return status, json.dumps(corpo).encode()

    return LeitorDeConversas(segredo or (lambda: SEGREDO), pedir), pedidos


# ── A leitura na API do release ──────────────────────────────────────────────


def test_le_a_conversa_em_ordem_com_o_rotulo_mais_novo() -> None:
    leitor, pedidos = _leitor()
    mensagens = leitor.ler("chat1ç:x")
    assert [m.seq for m in mensagens] == [1, 2, 3]
    assert [m.autor for m in mensagens] == ["maria", "assistido", "maria"]
    assert (mensagens[1].emocao, mensagens[1].violencia) == ("vulneravel", "relata")
    assert mensagens[2].texto is None, "texto indisponível fica sem texto"
    # A hora sem fuso é UTC; a tela mostra a de Brasília.
    assert mensagens[0].quando == datetime(2026, 12, 4, 17, 0, tzinfo=FUSO)
    # O chatId vai codificado no caminho, e a chave vai no cabeçalho, não no endereço.
    assert pedidos == [("https://release.exemplo.org/conversas/chat1%C3%A7%3Ax", "chave-de-teste")]


def test_conversa_sem_gravacao_diz_que_nao_foi_gravada() -> None:
    leitor, _ = _leitor(status=404, corpo={"erro": "conversa não encontrada"})
    with pytest.raises(FalhaDaConversa, match="não tem mensagens gravadas"):
        leitor.ler("chat-1")


def test_conversa_sem_gravacao_e_vazia_e_nao_falha(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PAINEL_FONTE", "real")
    leitor, _ = _leitor(status=404, corpo={"erro": "conversa não encontrada"})
    monkeypatch.setattr(dados_das_conversas, "_leitor", lambda: leitor)
    leitura = dados_das_conversas.ler_conversa("chat-1")
    assert leitura.estado is Estado.VAZIO and leitura.motivo == NAO_GRAVADA


def test_sem_o_segredo_diz_o_que_falta() -> None:
    def sem_segredo() -> str:
        raise RuntimeError("ResourceNotFoundException")

    leitor, pedidos = _leitor(segredo=sem_segredo)
    with pytest.raises(FalhaDaConversa) as erro:
        leitor.ler("chat-1")
    assert str(erro.value) == SEM_SEGREDO and not pedidos


@pytest.mark.parametrize("bruto", ["não é json", json.dumps({"endereco": "http://sem-https", "chave": "x"}), json.dumps({"endereco": "https://a"})])
def test_segredo_fora_do_formato(bruto: str) -> None:
    leitor, _ = _leitor(segredo=lambda: bruto)
    with pytest.raises(FalhaDaConversa, match="segredo"):
        leitor.ler("chat-1")


def test_chave_recusada_relê_o_segredo_na_proxima() -> None:
    lidas: list[int] = []

    def segredo() -> str:
        lidas.append(1)
        return SEGREDO

    leitor, _ = _leitor(status=401, segredo=segredo)
    for _ in range(2):
        with pytest.raises(FalhaDaConversa, match="recusou a chave"):
            leitor.ler("chat-1")
    assert len(lidas) == 2


@pytest.mark.parametrize("chat_id", ["", "   ", "x" * 101, "a/b", "a b", "a?b", "a#b"])
def test_chat_id_invalido_nem_chama_a_api(chat_id: str) -> None:
    leitor, pedidos = _leitor()
    with pytest.raises(FalhaDaConversa, match="não é válido"):
        leitor.ler(chat_id)
    assert not pedidos


def test_nada_das_conversas_passa_pelo_cache_em_disco() -> None:
    # A exceção à regra 4 fica toda em dados/conversas.py: nem a lista nem o texto são consultas da fonte com cache.
    assert not [nome for nome in CONSULTAS if "conversa" in nome and nome != "conversas_por_fluxo" and nome != "duracao_das_conversas"]
    assert not hasattr(obter_fonte(), "conversas_recentes") or "conversas_recentes" not in CONSULTAS


def test_a_lista_vem_dos_logs_sem_texto(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PAINEL_FONTE", "real")
    pedidas: list[tuple[datetime, datetime]] = []

    def consultar(inicio: datetime, fim: datetime) -> list[dict[str, str]]:
        pedidas.append((inicio, fim))
        return [
            {"chatId": "a", "inicio": "2026-12-04 19:00:00.000", "fim": "2026-12-04 19:10:00.000", "fluxo": "f", "linhas": "4"},
            {"chatId": "b", "inicio": "2026-12-04 20:00:00.000", "fim": "2026-12-04 20:03:53.725", "linhas": "9"},
            {"chatId": "", "inicio": "2026-12-04 20:00:00.000", "fim": "2026-12-04 20:00:00.000"},
        ]

    leitura = dados_das_conversas.ler_conversas_recentes(consultar)
    assert leitura.estado is Estado.OK and leitura.valor is not None
    assert [c.chat_id for c in leitura.valor] == ["b", "a"], "a mais recente primeiro, e sem chatId fica de fora"
    assert leitura.valor[0].fim == datetime(2026, 12, 4, 17, 3, 53, tzinfo=FUSO) and leitura.valor[0].fluxo == ""
    inicio, fim = pedidas[0]
    assert (fim - inicio).days == fontes.DIAS_DAS_CONVERSAS


def test_a_lista_sem_resposta_diz_e_nao_quebra(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PAINEL_FONTE", "real")

    def falha(_inicio: datetime, _fim: datetime) -> list[dict[str, str]]:
        raise TimeoutError

    leitura = dados_das_conversas.ler_conversas_recentes(falha)
    assert leitura.estado is Estado.INDISPONIVEL and "logs do release" in (leitura.motivo or "")


def test_fonte_simulada_nao_le_a_api(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dados_das_conversas, "_leitor", lambda: pytest.fail("a fonte simulada não chama a API"))
    leitura = dados_das_conversas.ler_conversa("simulado01")
    assert leitura.estado is Estado.OK and leitura.valor
    assert {m.autor for m in leitura.valor} == {"assistido", "maria", "humano"}


# ── Quem vê e o registro ─────────────────────────────────────────────────────


def test_quem_nao_e_da_administracao_ve_so_o_aviso() -> None:
    texto = " ".join(_textos(conversas.corpo(QuemVe(False, "pessoa@exemplo.org", None), "", None, datetime.now(FUSO))))
    assert "só para a administração" in texto
    assert "simulado0" not in texto


def test_quem_nao_e_da_administracao_nao_abre_nem_registra(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    monkeypatch.setattr(conversas, "ler_conversa", lambda _: pytest.fail("não lê a conversa"))
    with caplog.at_level(logging.WARNING), pytest.raises(PermissionError):
        conversas.abrir("chat-1", QuemVe(False, "pessoa@exemplo.org", None))
    assert "conversa_aberta" not in caplog.text


def test_a_abertura_fica_registrada_com_o_email_e_sem_o_texto(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    agora = datetime.now(FUSO)
    lida = Leitura(
        [MensagemDaConversa(1, 0, "assistido", "f", agora, "Texto que não pode ir para o log", "triste", "nenhuma")], Estado.OK, fontes.fonte_conversa(), agora
    )
    monkeypatch.setattr(conversas, "ler_conversa", lambda _: lida)
    with caplog.at_level(logging.WARNING):
        conversas.abrir("chat-1", QuemVe(True, "Admin@Exemplo.org", ("Admin",)))
    assert "visor_quem evento=conversa_aberta detalhe=chat-1 papel=administracao email=admin@exemplo.org" in caplog.text
    assert "Texto que não pode" not in caplog.text


# ── Os balões ────────────────────────────────────────────────────────────────


def test_os_baloes_dizem_quem_escreveu_o_tom_e_a_violencia() -> None:
    mensagens = mensagens_de(RESPOSTA)
    agora = datetime.now(FUSO)
    texto = " ".join(_textos(conversas._conversa("chat-1", Leitura(mensagens, Estado.OK, fontes.fonte_conversa(), agora))))
    assert "Pessoa atendida" in texto and "Maria" in texto
    assert "vulnerável" in texto and "relata violência" in texto
    assert "Relato de violência nesta conversa" in texto
    assert "texto indisponível" in texto
    assert "3: 1 da pessoa atendida e 2 da Maria, 1 sem texto" in texto and "Fechar conversa" in texto


def test_conversa_sem_rotulo_diz_que_o_tom_esta_desligado() -> None:
    sem_rotulo = {"mensagens": [{**m, "rotulos": []} for m in RESPOSTA["mensagens"]]}
    agora = datetime.now(FUSO)
    texto = " ".join(_textos(conversas._conversa("chat-1", Leitura(mensagens_de(sem_rotulo), Estado.OK, fontes.fonte_conversa(), agora))))
    assert "Sem tom gravado nesta conversa" in texto
    com_rotulo = " ".join(_textos(conversas._conversa("chat-1", Leitura(mensagens_de(RESPOSTA), Estado.OK, fontes.fonte_conversa(), agora))))
    assert "Sem tom gravado nesta conversa" not in com_rotulo


def test_conversa_nao_gravada_mostra_o_motivo() -> None:
    agora = datetime.now(FUSO)
    texto = " ".join(_textos(conversas._conversa("chat-1", Leitura(None, Estado.INDISPONIVEL, fontes.fonte_conversa(), agora, NAO_GRAVADA))))
    assert "não tem mensagens gravadas" in texto


def test_a_tela_abre_com_a_lista_simulada(layout_da_tela: Callable[[str], Any]) -> None:
    texto = " ".join(_textos(layout_da_tela("Conversas")))
    assert f"últimos {fontes.DIAS_DO_HISTORICO} dias" in texto and "Escolha uma conversa na lista" in texto
    assert "Só administração" in texto
    assert "Release 6" in texto and "Produção 2" in texto, "o filtro de ambiente, com a contagem"
    assert "simulado01" in texto and "simulado03" not in texto, "abre no release, com o chatId inteiro"


# ── #88: o histórico inteiro, os assuntos juntos e o chatId de cada parte ─────


def _linha(chat: str, inicio: str, fim: str, linhas: int = 3, fluxo: str = "f") -> dict[str, str]:
    return {"chatId": chat, "inicio": f"2026-12-04 {inicio}:00.000", "fim": f"2026-12-04 {fim}:00.000", "fluxo": fluxo, "linhas": str(linhas)}


def test_o_historico_junta_os_assuntos_na_conversa_de_origem(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PAINEL_FONTE", "real")
    pedidas: list[tuple[Ambiente, datetime, datetime, str]] = []

    def consultar(ambiente: Ambiente, inicio: datetime, fim: datetime, consulta: str) -> list[dict[str, str]]:
        pedidas.append((ambiente, inicio, fim, consulta))
        if ambiente is Ambiente.PRODUCAO:
            return [_linha("prod-1", "20:00", "20:30")]
        return [
            _linha("abc", "19:00", "19:05", 4),
            _linha("abc-assunto-2", "19:06", "19:20", 5, "g"),
            _linha("qa-1", "18:00", "18:01"),
            _linha("sozinha-assunto-3", "17:00", "17:02"),
        ]

    leitura = dados_das_conversas.ler_historico_de_conversas(consultar)
    assert leitura.valor is not None and leitura.motivo is None
    assert leitura.valor[0].chat_id == "prod-1", "release e produção juntos, da mais recente"
    por_chat = {c.chat_id: c for c in leitura.valor}
    assert set(por_chat) == {"abc", "qa-1", "sozinha", "prod-1"}
    assert por_chat["prod-1"].ambiente is Ambiente.PRODUCAO and por_chat["abc"].ambiente is Ambiente.RELEASE
    abc = por_chat["abc"]
    assert (abc.linhas, abc.partes, abc.fluxo) == (9, ("abc-assunto-2",), "g"), "linhas somadas e o fluxo da última parte"
    assert abc.inicio.hour == 16 and abc.fim.minute == 20
    assert {p[0] for p in pedidas} == {Ambiente.RELEASE, Ambiente.PRODUCAO}
    _, inicio, fim, consulta = pedidas[0]
    assert (fim - inicio).days == fontes.DIAS_DO_HISTORICO
    assert "historico_lido" in consulta and f"limit {fontes.CONVERSAS_NO_HISTORICO}" in consulta
    assert dados_das_conversas.conversa_da_lista("prod-1", Ambiente.PRODUCAO) == por_chat["prod-1"]
    assert dados_das_conversas.conversa_da_lista("prod-1", Ambiente.RELEASE) is None


def test_um_ambiente_sem_resposta_nao_some_com_o_outro(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PAINEL_FONTE", "real")

    def consultar(ambiente: Ambiente, _inicio: datetime, _fim: datetime, _consulta: str) -> list[dict[str, str]]:
        if ambiente is Ambiente.PRODUCAO:
            raise TimeoutError
        return [_linha("abc", "19:00", "19:05")]

    leitura = dados_das_conversas.ler_historico_de_conversas(consultar)
    assert leitura.estado is Estado.OK and leitura.valor is not None and [c.chat_id for c in leitura.valor] == ["abc"]
    assert "produção" in (leitura.motivo or "")

    def nenhum(_a: Ambiente, _i: datetime, _f: datetime, _c: str) -> list[dict[str, str]]:
        raise TimeoutError

    assert dados_das_conversas.ler_historico_de_conversas(nenhum).estado is Estado.INDISPONIVEL


def test_a_leitura_do_visor_nao_conta_como_atividade() -> None:
    assert 'evento != "historico_lido"' in dados_das_conversas.CONSULTA_DA_LISTA
    assert 'evento != "historico_lido"' in dados_das_conversas.CONSULTA_DO_HISTORICO


@pytest.mark.parametrize(("chat", "esperado"), [("abc", ("abc", 1)), ("abc-assunto-2", ("abc", 2)), ("a-assunto-x", ("a-assunto-x", 1))])
def test_origem_e_parte(chat: str, esperado: tuple[str, int]) -> None:
    assert dados_das_conversas.origem_e_parte(chat) == esperado


def _resposta(chat: str, mensagens: list[tuple[int, int, str, str, str]]) -> dict[str, Any]:
    return {
        "chatId": chat,
        "mensagens": [
            {"seq": s, "turno": t, "autor": a, "fluxoId": "f", "criadoEm": f"2026-12-04T{h}:00+00:00", "texto": x, "textoDisponivel": True}
            for s, t, a, h, x in mensagens
        ],
    }


def test_a_conversa_abre_inteira_com_os_assuntos_e_o_chat_de_cada_mensagem(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PAINEL_FONTE", "real")
    respostas = {
        "abc": _resposta("abc", [(1, 0, "maria", "19:00", "Olá"), (2, 1, "assistido", "19:01", "true"), (3, 1, "maria", "19:02", "Agora o assunto 2: ...")]),
        "abc-assunto-2": _resposta("abc-assunto-2", [(1, 1, "assistido", "19:03", "false"), (2, 1, "maria", "19:04", "Certo")]),
    }
    pedidos: list[str] = []

    def pedir(endereco: str, _chave: str) -> tuple[int, bytes]:
        chat = endereco.rsplit("/", 1)[1]
        pedidos.append(chat)
        return (200, json.dumps(respostas[chat]).encode()) if chat in respostas else (404, b"")

    monkeypatch.setattr(dados_das_conversas, "_leitor", lambda: LeitorDeConversas(lambda: SEGREDO, pedir))
    # Abrir pelo assunto abre a conversa toda.
    leitura = dados_das_conversas.ler_conversa("abc-assunto-2")
    assert leitura.estado is Estado.OK and leitura.valor is not None
    assert pedidos[0] == "abc" and "abc-assunto-2" in pedidos and "abc-assunto-3" in pedidos
    assert [m.seq for m in leitura.valor] == [1, 2, 3, 4, 5], "seq renumerado, uma chave por mensagem"
    assert [m.chat for m in leitura.valor] == ["abc", "abc", "abc", "abc-assunto-2", "abc-assunto-2"]
    assert leitura.valor[1].texto == "Sim" and leitura.valor[3].texto == "Não", "o botão true/false vira Sim/Não"
    # Na tela: o turno recomeça no assunto, então a rodada é por parte; o começo de cada assunto mostra o chatId.
    assert [(r.chat, r.turno) for r in conversas.rodadas(leitura.valor)] == [("abc", 0), ("abc", 1), ("abc-assunto-2", 1)]
    texto = " ".join(_textos(conversas._conversa("abc", leitura)))
    assert "Assunto 2" in texto and "abc-assunto-2" in texto
    fichas = dict(conversas.fichas(leitura.valor, "abc-assunto-2"))
    assert fichas["chatId"] == "abc" and fichas["Ambiente"] == "Release" and "Assunto 2: abc-assunto-2" in fichas["Assuntos"]


def test_parte_que_falha_nao_derruba_a_conversa(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PAINEL_FONTE", "real")

    def pedir(endereco: str, _chave: str) -> tuple[int, bytes]:
        chat = endereco.rsplit("/", 1)[1]
        if chat == "abc":
            return 200, json.dumps(_resposta("abc", [(1, 0, "maria", "19:00", "Olá")])).encode()
        return 500, b""

    monkeypatch.setattr(dados_das_conversas, "_leitor", lambda: LeitorDeConversas(lambda: SEGREDO, pedir))
    leitura = dados_das_conversas.ler_conversa("abc")
    assert leitura.estado is Estado.OK and leitura.valor is not None and len(leitura.valor) == 1


def test_a_lista_separa_release_e_producao_e_mostra_de_30_em_30() -> None:
    agora = datetime(2026, 12, 4, 20, 0, tzinfo=FUSO)
    release = [ConversaRecente(f"rel{i:03d}", agora, agora, "f", 3) for i in range(45)]
    producao = [ConversaRecente("prod-1", agora, agora, "f", 3, ambiente=Ambiente.PRODUCAO)]
    leitura = Leitura(release + producao, Estado.OK, fontes.fonte_historico_de_conversas(), agora)
    texto = " ".join(_textos(conversas._lista(leitura, "", "", agora)))
    assert "Release 45" in texto and "Produção 1" in texto
    assert "rel029" in texto and "rel030" not in texto and "prod-1" not in texto
    assert "Ver mais 15 (faltam 15)" in texto and "30 de 45" in texto
    mais = " ".join(_textos(conversas._lista(leitura, "", "", agora, "release", 60)))
    assert "rel044" in mais and "Ver mais" not in mais
    so_producao = " ".join(_textos(conversas._lista(leitura, "", "", agora, "producao")))
    assert "prod-1" in so_producao and "rel000" not in so_producao and "não grava o texto" in so_producao


def test_a_escolha_guarda_o_ambiente() -> None:
    assert conversas.ler_escolha(conversas.escolha_de("abc", Ambiente.PRODUCAO)) == (Ambiente.PRODUCAO, "abc")
    assert conversas.ler_escolha(conversas.escolha_de("abc", Ambiente.RELEASE)) == (Ambiente.RELEASE, "abc")


def test_a_conversa_da_producao_mostra_so_horas_e_fluxo() -> None:
    agora = datetime(2026, 12, 4, 20, 0, tzinfo=FUSO)
    c = ConversaRecente("prod-1", agora, agora, "", 7, ("prod-1-assunto-2",), Ambiente.PRODUCAO)
    texto = " ".join(_textos(conversas._conversa_da_producao("prod-1", c, agora)))
    assert "prod-1" in texto and "Produção" in texto and "Antes do fluxo" in texto and "Assunto 2: prod-1-assunto-2" in texto
    assert "não grava o texto" in texto and "Rodar o classificador" not in texto
