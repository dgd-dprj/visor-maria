"""Alertas (canvas Alertas.dc.html, 03/12): cada alerta sai de uma leitura do Visor, os filtros
de aplicação, ambiente e período, o clique que escolhe, o que fica só neste navegador e o que
o desenho dizia e saiu (14/12: os exemplos de email e de Telegram). Lido, não lido e salvo, por
pessoa, em tests/test_notificacoes.py."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

import dash
import pytest
from dash.exceptions import PreventUpdate

from painel.componentes import intervalo
from painel.componentes.formato import MESES
from painel.dados.modelo import (
    FUSO,
    Ambiente,
    Credencial,
    Estado,
    GastoDaConta,
    GrupoDeLog,
    IncidenteDeCredencial,
    Leitura,
    OrcamentoDaConta,
    RecursoDaAplicacao,
    Renovacao,
    Rotina,
    ServicoNoAr,
)
from tests.test_regras_de_texto import _classes, _componentes, _props, _sem_hifen, _textos

AGORA = datetime(2026, 12, 3, 10, 0, tzinfo=FUSO)


def _tela() -> dict[str, Any]:
    return next(p for p in dash.page_registry.values() if p["path"] == "/alertas")["layout"].__globals__


def _credencial(valida_ate: datetime, emitida_em: datetime | None = None, conferida: datetime | None = None) -> Credencial:
    return Credencial(emitida_em, valida_ate, None, conferida, None)


def _servico(regiao: str, ambiente: Ambiente, pedidos: int, copias: int = 1) -> ServicoNoAr:
    return ServicoNoAr(ambiente, regiao, "maria", copias, 1, pedidos, None, None, None, 0, None)


def _dados(vazias: tuple[str, ...] = (), **lidas: Any) -> Any:
    """As leituras da tela, com `lidas` no lugar das do simulado, `vazias` sem nada e a hora de AGORA."""
    tela = _tela()
    dados = tela["ler"]()
    novas = dict(dados.lidas)
    for chave, valor in lidas.items():
        chave = chave.replace("_", ":", 1) if chave.startswith("credencial_") else chave
        novas[chave] = Leitura(valor, Estado.OK, dados.lidas[chave].fonte, AGORA)
    for chave in vazias:
        novas[chave] = Leitura(None, Estado.VAZIO, dados.lidas[chave].fonte, AGORA)
    return dados._replace(agora=AGORA, lidas=novas)


PRODUCAO = _credencial(datetime(2026, 12, 18, 16, 51, tzinfo=FUSO), datetime(2026, 11, 18, 16, 54, tzinfo=FUSO), datetime(2026, 12, 2, 12, 30, tzinfo=FUSO))
RELEASE = _credencial(datetime(2026, 12, 16, 18, 30, tzinfo=FUSO), datetime(2026, 11, 16, 18, 33, tzinfo=FUSO), datetime(2026, 12, 2, 12, 31, tzinfo=FUSO))
RECUSA = IncidenteDeCredencial(Ambiente.PRODUCAO, datetime(2026, 11, 18, 16, 51, tzinfo=FUSO), datetime(2026, 11, 24, 19, 0, tzinfo=FUSO), 2562, 396)
RENOVACOES = [
    Renovacao(Ambiente.PRODUCAO, datetime(2026, 11, 18, 16, 54, tzinfo=FUSO), True),
    Renovacao(Ambiente.RELEASE, datetime(2026, 11, 16, 18, 33, tzinfo=FUSO), True),
]
SO_SAO_PAULO = [_servico("us-east-1", Ambiente.PRODUCAO, 0), _servico("sa-east-1", Ambiente.PRODUCAO, 689), _servico("sa-east-1", Ambiente.RELEASE, 0)]
HOJE: dict[str, Any] = {
    "credencial_producao": PRODUCAO,
    "credencial_release": RELEASE,
    "incidentes": [RECUSA],
    "renovacoes": RENOVACOES,
    "servicos": SO_SAO_PAULO,
    "rotinas": [],
    "aplicacoes": [],
    "logs": [],
    "orcamento": OrcamentoDaConta("Alerta 600 dollars", 600.0, 110.0),
    "gasto": GastoDaConta(date(2026, 12, 1), 12.5, date(2026, 12, 2), False),
}


def _de(dados: Any, prefixo: str) -> list[Any]:
    return [a for a in _tela()["todos_os_alertas"](dados) if a.chave.startswith(prefixo)]


# ── Cada alerta sai de uma leitura ────────────────────────────────────────────


def test_a_credencial_entra_com_14_dias_e_sobe_de_nivel() -> None:
    tela = _tela()
    alertas = tela["alertas_de_vencimento"](_dados(**HOJE))
    # Produção com 15 dias fica de fora; o release, com 13, entra em atenção.
    assert [(a.chave, a.nivel, a.titulo) for a in alertas] == [("vence:release:20261216", "atencao", "Credencial do Verde do release vence em 13 dias")]
    release = alertas[0]
    assert release.passos[1] == "Se não renovar até 14/12, o alerta sobe para urgente."
    assert [m.texto for m in release.tempo] == ["Credencial renovada", "Renovação prevista pela rotina", "Vence"]
    perto = _credencial(datetime(2026, 12, 5, 9, tzinfo=FUSO))
    assert tela["alertas_de_vencimento"](_dados(**{**HOJE, "credencial_producao": perto}))[0].nivel == "urgente"
    vencida = _credencial(datetime(2026, 12, 2, 9, tzinfo=FUSO))
    alerta = tela["alertas_de_vencimento"](_dados(**{**HOJE, "credencial_producao": vencida}))[0]
    assert (alerta.nivel, alerta.titulo) == ("critico", "A credencial do Verde da produção venceu")


def test_a_recusa_acha_a_renovacao_que_comecou_junto() -> None:
    recusa = _de(_dados(**HOJE), "recusa:")[0]
    assert (recusa.nivel, recusa.ativo, recusa.quando) == ("critico", False, "18/11, 16:51 a 24/11, 19:00")
    assert recusa.causa.startswith("Começou junto com a renovação de 18/11, 16:54")
    assert [m.texto for m in recusa.tempo] == ["Primeira recusa", "Credencial renovada", "Consultas voltaram"]
    assert recusa.oque == "As consultas da produção ao Verde voltaram recusadas: 2.562 recusas em 6 dias."
    aberta = IncidenteDeCredencial(Ambiente.PRODUCAO, datetime(2026, 12, 3, 8, tzinfo=FUSO), None, 40, None)
    assert _de(_dados(**{**HOJE, "incidentes": [aberta]}), "recusa:")[0].ativo


def test_sem_alarme_na_conta_vira_alerta_para_todas() -> None:
    alerta = _de(_dados(vazias=("alarmes",), **HOJE), "alarmes:")[0]
    assert (alerta.titulo, alerta.apps, alerta.nivel) == ("Nenhum alarme ligado na conta da AWS", ("todas",), "atencao")


def test_as_outras_aplicacoes_e_os_logs() -> None:
    recursos = [
        RecursoDaAplicacao("coilab", "funcao", "coilab-pre-authentication", 9, 6),
        RecursoDaAplicacao("coilab", "funcao", "coilab-api-prod-api", 120, 0),
        RecursoDaAplicacao("paineis", "banco", "db-dashboards", no_ar=False),
    ]
    logs = [
        GrupoDeLog("/aws/lambda/maria-email-nudecon", "us-east-1", "email", None),
        GrupoDeLog("/aws/rds/proxy/maria-chat-sp-proxy", "sa-east-1", "maria", None),
    ]
    dados = _dados(**{**HOJE, "aplicacoes": recursos, "logs": logs})
    login = _de(dados, "funcao:")
    assert [a.titulo for a in login] == ["Login do CoiLab falhou 6 vezes em 9"]
    assert _de(dados, "banco:")[0].nivel == "critico"
    log = _de(dados, "logs:")[0]
    assert (log.titulo, log.apps, log.app) == ("2 grupos de log guardam para sempre", ("email", "maria"), "Email NUDECON e Maria")


@pytest.mark.parametrize(
    ("gasto", "previsao", "esperado"),
    [
        (12.5, 110.0, None),
        (500.0, 700.0, ("atencao", "O gasto do mês passou de 80% do orçamento", False)),
        (650.0, 700.0, ("critico", "O gasto do mês passou do orçamento", False)),
        (300.0, 640.0, ("atencao", "A previsão do mês passa do orçamento", True)),
    ],
)
def test_o_orcamento_avisa_com_80_e_100_por_cento(gasto: float, previsao: float, esperado: tuple[str, str, bool] | None) -> None:
    lidas = {
        **HOJE,
        "orcamento": OrcamentoDaConta("Alerta 600 dollars", 600.0, previsao),
        "gasto": GastoDaConta(date(2026, 12, 1), gasto, date(2026, 12, 2), False),
    }
    alertas = _de(_dados(**lidas), "orcamento:")
    assert [(a.nivel, a.titulo, a.previsto) for a in alertas] == ([esperado] if esperado else [])


def test_a_rotina_falhando_e_a_conferencia_parada() -> None:
    falhando = Rotina("Conferência diária da credencial", date(2026, 9, 19), 60, 3, datetime(2026, 12, 2, 12, 30, tzinfo=FUSO))
    parada = _credencial(RELEASE.valida_ate, RELEASE.emitida_em, datetime(2026, 12, 1, 12, 0, tzinfo=FUSO))
    dados = _dados(**{**HOJE, "rotinas": [falhando], "credencial_release": parada})
    assert [a.nivel for a in _de(dados, "rotina:")] == ["urgente"]
    assert [a.titulo for a in _de(dados, "parada:")] == ["A conferência da credencial do release não roda há 46 horas"]
    # 30 horas é o atraso do GitHub somado ao dia; menos que isso não é rotina parada.
    assert not _de(_dados(**HOJE), "parada:")


def test_a_virginia_so_vira_alerta_quando_recebe_pedidos() -> None:
    assert not _de(_dados(**HOJE), "previsto:")
    atendendo = [_servico("us-east-1", Ambiente.PRODUCAO, 120), *SO_SAO_PAULO[1:]]
    perto = _credencial(datetime(2026, 12, 12, 16, 51, tzinfo=FUSO), PRODUCAO.emitida_em)
    alerta = _de(_dados(**{**HOJE, "servicos": atendendo, "credencial_producao": perto}), "previsto:")[0]
    assert (alerta.nome_do_nivel, alerta.quando) == ("URGENTE · PREVISTO", "previsto para 06/12")
    assert alerta.impacto.endswith("como de 18 a 24/11.")


def test_os_ativos_vem_primeiro_do_mais_grave() -> None:
    dados = _dados(vazias=("alarmes",), **HOJE)
    todos = _tela()["todos_os_alertas"](dados)
    ativos = [a for a in todos if a.ativo]
    assert todos[: len(ativos)] == ativos
    assert [a.chave.split(":")[0] for a in todos] == ["vence", "alarmes", "recusa", "renovou", "renovou"]


# ── Os filtros ────────────────────────────────────────────────────────────────


def test_ambiente_aplicacao_e_periodo() -> None:
    tela = _tela()
    dados = _dados(vazias=("alarmes",), **HOJE)
    todos = tela["todos_os_alertas"](dados)

    def chaves(app: str | None, amb: str | None, escolha: str | None, mes: str | None = None) -> list[str]:
        f = tela["filtros"](app, amb, intervalo.valor(escolha, mes=mes) if escolha else None, None, AGORA)
        return [a.chave.split(":")[0] + ":" + a.chave.split(":")[1] for a in todos if tela["da_tela"](a, f)]

    # Produção, 30 dias: o release fica de fora; a recusa e a renovação de 18/11 entram.
    assert chaves(None, None, None) == ["alarmes:nenhum", "recusa:producao", "renovou:producao"]
    assert chaves(None, "release", None) == ["vence:release", "alarmes:nenhum", "renovou:release"]
    # Em 7 dias, os resolvidos de novembro saem; os ativos ficam.
    assert chaves(None, None, "7dias") == ["alarmes:nenhum"]
    assert chaves(None, None, "mes", "2026-11") == ["alarmes:nenhum", "recusa:producao", "renovou:producao"]
    # O alerta da conta vale para toda aplicação; o da Maria, só para ela.
    assert chaves("coilab", None, None) == ["alarmes:nenhum"]


def test_o_clique_escolhe_e_o_navegador_guarda() -> None:
    tela = _tela()
    proxima, marcar = tela["proxima"], tela["marcar"]
    assert proxima({}, {"o": "sit", "v": "ativos"}) == {"sit": "ativos", "aberto": None}
    assert proxima({"sit": "ativos", "aberto": "x"}, {"o": "abrir", "v": "y"})["aberto"] == "y"
    assert proxima({}, {"o": "sit", "v": "salvas"})["sit"] == "salvas"
    assert proxima({}, {"o": "sit", "v": "outra"})["sit"] == ""
    ligado = marcar(None, {"o": "vendo", "v": "recusa:producao:202611181651"})
    assert ligado == {"vendo": ["recusa:producao:202611181651"], "resolvidos": []}
    assert marcar(ligado, {"o": "vendo", "v": "recusa:producao:202611181651"})["vendo"] == []
    assert marcar(ligado, {"o": "outra", "v": "x"}) == ligado


# ── Os canais (14/12: sem email; o Telegram só com o link) ──────────────────


def test_os_canais_dizem_o_que_existe_hoje() -> None:
    tela = _tela()
    regras = {r[0]: r[3:] for r in tela["REGRAS"]}
    assert [k for k, (visor, _) in regras.items() if visor] == ["vence", "recusa", "rotina", "fora", "orcamento"]
    assert all(len(r) == 5 for r in tela["REGRAS"])
    texto = " ".join(_textos(tela["_regras"]()))
    assert "Telegram" in texto and "Email" not in texto
    textos = list(_textos(tela["_resumo"](_dados(**HOJE), [], tela["filtros"](None, None, None, None, AGORA), tela["Marcas"]())))
    assert textos[textos.index("Para você ler") + 1 : textos.index("Para você ler") + 3] == ["0", "tudo lido"]


def test_o_telegram_so_diz_para_que_serve_e_o_link(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()
    monkeypatch.delenv("PAINEL_TELEGRAM_GRUPO", raising=False)
    sem_link = " ".join(_textos(tela["_telegram"]()))
    assert "Grupo da equipe no Telegram" in sem_link and "Peça o link de entrada" in sem_link
    monkeypatch.setenv("PAINEL_TELEGRAM_GRUPO", "https://t.me/+exemplo")
    com_link = tela["_telegram"]()
    links = [c for c in _componentes(com_link) if _props(c).get("href") == "https://t.me/+exemplo"]
    assert links and "Entrar no grupo do Telegram" in " ".join(_textos(links[0]))
    # Link que não é https não aparece.
    monkeypatch.setenv("PAINEL_TELEGRAM_GRUPO", "javascript:alert(1)")
    assert not [c for c in _componentes(tela["_telegram"]()) if _props(c).get("href")]


def test_a_tela_nao_tem_mais_email_nem_avisos_enviados() -> None:
    tela = _tela()
    dados = _dados(vazias=("alarmes",), **HOJE)
    texto = " ".join(_textos(tela["corpo"](dados, tela["filtros"](None, None, None, None, AGORA), {}, None)))
    assert "AVISOS ENVIADOS" not in texto and "Como chega por email" not in texto and "em breve" not in texto


# ── A tela inteira ────────────────────────────────────────────────────────────

ESCOLHAS = [
    ({}, None, None, None),
    ({"sit": "ativos"}, "maria", "release", None),
    ({"sit": "resolvidos", "exemplo": "falha"}, None, None, "hoje"),
    ({"aberto": "nao-existe", "exemplo": "normal"}, "coilab", None, "mes"),
]


@pytest.mark.parametrize(("escolha", "app", "amb", "periodo"), ESCOLHAS)
def test_cada_escolha_segue_as_regras(escolha: dict[str, Any], app: str | None, amb: str | None, periodo: str | None, cenario: str) -> None:
    tela = _tela()
    dados = tela["ler"]()
    montado = tela["corpo"](
        dados, tela["filtros"](app, amb, intervalo.valor(periodo) if periodo else None, None, dados.agora), escolha, {"vendo": [], "resolvidos": []}
    )
    textos = list(_textos(montado))
    _sem_hifen(textos)
    assert "sem dados" not in " ".join(textos).lower()
    for bloco in (c for c in _componentes(montado) if "quadro" in _classes(c)):
        notas = [c for c in _componentes(bloco) if "fonte-curta" in _classes(c)]
        assert notas and "lido " in "".join(_textos(notas[0]))
    ids = [str(sorted(_props(c)["id"].items())) for c in _componentes(montado) if isinstance(_props(c).get("id"), dict)]
    assert len(ids) == len(set(ids))


def test_a_tela_com_os_dados_de_hoje() -> None:
    tela = _tela()
    dados = _dados(vazias=("alarmes",), **HOJE)
    textos = list(_textos(tela["corpo"](dados, tela["filtros"](None, None, None, None, AGORA), {}, None)))
    assert ["Ativos agora", "1", "1 de atenção"] == textos[textos.index("Ativos agora") : textos.index("Ativos agora") + 3]
    assert ["Resolvidos em 30 dias", "2", "a recusa do Verde e a renovação da produção"] == textos[
        textos.index("Resolvidos em 30 dias") : textos.index("Resolvidos em 30 dias") + 3
    ]
    assert ["Tempo até resolver", "6 dias", "a recusa do Verde de 18 a 24/11"] == textos[
        textos.index("Tempo até resolver") : textos.index("Tempo até resolver") + 3
    ]
    assert "Não lidas 3" in textos and "Ativos 1" in textos and "Resolvidos 2" in textos and "Salvas 0" in textos
    # O primeiro da lista abre no detalhe.
    assert "ATENÇÃO · Ativo" in textos and "Nenhum alarme ligado na conta da AWS" in textos
    # Marcado neste navegador, o detalhe diz resolvido e o botão vira reabrir.
    marcado = list(
        _textos(tela["corpo"](dados, tela["filtros"](None, None, None, None, AGORA), {}, {"vendo": ["alarmes:nenhum"], "resolvidos": ["alarmes:nenhum"]}))
    )
    assert "ATENÇÃO · Resolvido" in marcado and "Reabrir" in marcado and "Você está vendo ✓" in marcado


def test_o_menu_abre_os_alertas() -> None:
    from painel.app import app

    links = [c for c in _componentes(app.layout) if _props(c).get("href") == "/alertas"]
    assert links and "Notificações" in " ".join(_textos(links[0]))


def test_o_layout_tem_o_titulo_do_desenho(cenario: str) -> None:
    layout = next(p for p in dash.page_registry.values() if p["path"] == "/alertas")["layout"]()
    texto = " ".join(_textos(layout))
    assert "Alertas" in texto and "De onde vem cada número" in texto and "Notificações" in texto


# ── O calendário novo e a régua de horas (11/12) ─────────────────────────────


def _f(escolha: str | None = None, horas: str | None = None, mes: str | None = None, app: str | None = None) -> Any:
    return _tela()["filtros"](app, None, intervalo.valor(escolha, mes=mes) if escolha else None, horas, AGORA)


def test_o_horario_vale_so_para_os_resolvidos_pela_hora_em_que_fecharam() -> None:
    tela = _tela()
    dados = _dados(vazias=("alarmes",), **HOJE)
    todos = tela["todos_os_alertas"](dados)

    def chaves(horas: str | None) -> list[str]:
        return [a.chave.split(":")[0] for a in todos if tela["da_tela"](a, _f(None, horas))]

    # A recusa fechou em 24/11 às 19h; a renovação da produção, em 18/11 às 16h54. O alerta ativo fica sempre.
    assert chaves(None) == ["alarmes", "recusa", "renovou"]
    assert chaves("18-24") == ["alarmes", "recusa"]
    assert chaves("12-18") == ["alarmes", "renovou"]
    assert chaves("0-6") == ["alarmes"]
    # Texto que não é faixa vale o dia todo.
    assert chaves("tarde") == chaves(None)
    volume = tela["por_hora"](todos, _f(None, "0-6"))
    assert len(volume) == 24 and volume[19] == 1 and volume[16] == 1 and sum(volume) == 2


def test_o_cartao_dos_resolvidos_diz_o_periodo_e_o_horario() -> None:
    tela = _tela()
    rotulo, periodo_ = tela["rotulo_do_periodo"], tela["periodo"]
    assert rotulo(periodo_.montar("30dias", None, AGORA)) == "em 30 dias"
    assert rotulo(periodo_.montar("hoje", None, AGORA)) == "hoje"
    assert rotulo(periodo_.montar("intervalo", "2026-11-24/2026-11-24", AGORA)) == "em 24/11"
    assert rotulo(periodo_.montar("mes", None, AGORA, "2026-11")) == "em novembro"
    # O horário vai na nota do cartão, para o título caber numa linha.
    textos = list(_textos(tela["corpo"](_dados(vazias=("alarmes",), **HOJE), _f(None, "18-24"), {}, None)))
    inicio = textos.index("Resolvidos em 30 dias")
    assert textos[inicio + 1 : inicio + 3] == ["1", "das 18h às 24h · a recusa do Verde"]


def test_o_filtro_dos_alertas_mostra_e_tira_o_periodo_e_o_horario() -> None:
    filtro = _tela()["_filtro"]
    padrao = list(_textos(filtro(_f())))
    assert "FILTRO DOS ALERTAS" in padrao and "04/11 a 03/12" in padrao and "Limpar" not in padrao
    assert not [t for t in padrao if t.startswith(("Período", "Horário"))]
    filtrado = " ".join(_textos(filtro(_f("7dias", "14-16"))))
    assert "Período 7 dias · 27/11 a 03/12" in filtrado and "Horário 14h às 16h" in filtrado and "Limpar" in filtrado
    assert "Os ativos aparecem sempre" in filtrado
    _sem_hifen(list(_textos(filtro(_f("7dias", "14-16")))))


def test_o_periodo_antes_dos_logs_avisa_que_faltam_as_recusas() -> None:
    tela = _tela()
    dados = _dados(vazias=("alarmes",), **HOJE)
    aviso = "As recusas do Verde vêm dos logs, que guardam só os últimos 30 dias: antes disso, a lista não tem recusas."
    assert aviso not in list(_textos(tela["corpo"](dados, _f(), {}, None)))
    assert aviso in list(_textos(tela["corpo"](dados, _f("mes", mes="2026-11"), {}, None)))


def test_o_endereco_abre_a_tela_filtrada() -> None:
    layout = next(p for p in dash.page_registry.values() if p["path"] == "/alertas")["layout"]
    texto = " ".join(_textos(layout(periodo="7dias", horas="14-16")))
    assert "Período 7 dias" in texto and "Horário 14h às 16h" in texto and "PERÍODO E HORÁRIO" in texto
    # O link antigo com ?mes= continua abrindo o mês.
    hoje = datetime.now(FUSO).date()
    mes = hoje.replace(day=1) - timedelta(days=1)
    assert f"Período {MESES[mes.month - 1]} de {mes.year}" in " ".join(_textos(layout(mes=f"{mes:%Y-%m}")))
    # Sem nada no endereço, 30 dias, o dia todo, sem Limpar.
    sem_nada = list(_textos(layout()))
    assert "Limpar" not in sem_nada and "Dia todo" in sem_nada


def test_tirar_volta_o_periodo_e_o_horario(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()

    class Ctx:
        def __init__(self, v: str, valor: int = 1) -> None:
            self.triggered_id = {"tipo": tela["TIRAR"], "v": v}
            self.triggered = [{"value": valor}]

    resultados: dict[str, Any] = {}
    for v in ("periodo", "horas", "tudo"):
        monkeypatch.setattr(tela["dash"], "ctx", Ctx(v))
        resultados[v] = tela["tirar"]([1])
    assert resultados["periodo"] == (intervalo.valor("30dias"), dash.no_update)
    assert resultados["horas"] == (dash.no_update, None)
    assert resultados["tudo"] == (intervalo.valor("30dias"), None)
    # O botão que acabou de nascer (sem clique) não tira nada.
    monkeypatch.setattr(tela["dash"], "ctx", Ctx("tudo", 0))
    with pytest.raises(PreventUpdate):
        tela["tirar"]([0])
