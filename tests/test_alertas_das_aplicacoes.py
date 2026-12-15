"""Os alertas das aplicações (painel/alertas.py): cada alerta sai de uma leitura do Visor. Até
14/12 eram a tela Alertas; desde então as Notificações falam só das novidades do Visor, e o cálculo
ficou para o conector de IA (alertas_ativos, alarmes_da_infra e avisos_enviados)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

import pytest

from painel import alertas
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

AGORA = datetime(2026, 12, 3, 10, 0, tzinfo=FUSO)


def _tela() -> dict[str, Any]:
    return vars(alertas)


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
        RecursoDaAplicacao("visor", "funcao", "coilab-pre-authentication", 9, 6),
        RecursoDaAplicacao("paineis", "banco", "db-dashboards", no_ar=False),
    ]
    logs = [
        GrupoDeLog("/aws/lambda/maria-email-nudecon", "us-east-1", "email", None),
        GrupoDeLog("/aws/rds/proxy/maria-chat-sp-proxy", "sa-east-1", "maria", None),
    ]
    dados = _dados(**{**HOJE, "aplicacoes": recursos, "logs": logs})
    login = _de(dados, "funcao:")
    assert [(a.titulo, a.app) for a in login] == [("Login do Visor falhou 6 vezes em 9", "Visor")]
    assert login[0].passos[-1] == "Combinar a correção com quem cuida do login."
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


def test_as_regras_tem_visor_e_telegram() -> None:
    """14/12: sem a coluna do email; o conector de IA lê o nome de cada regra."""
    assert all(len(r) == 5 for r in alertas.REGRAS)
    assert [r[0] for r in alertas.REGRAS if r[3]] == ["vence", "recusa", "rotina", "fora", "orcamento"]
