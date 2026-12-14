"""Sistema (canvas Sistema.dc.html, 03/12): as janelas do período, os pedaços dos gráficos, o
clique que escolhe e tira, as nove abas com as regras de texto, e o que vem dos dados no lugar do
texto fixo do desenho (quem recebe o WhatsApp, as permissões que faltam)."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any

import dash
import pytest

from painel.dados import fontes
from painel.dados.modelo import FUSO, Ambiente, ChamadasAoVerde, ErroDoVerde, Estado, HoraDaInfra, Leitura, ServicoNoAr
from tests.test_regras_de_texto import _classes, _componentes, _props, _sem_hifen, _textos

ABAS = ["geral", "ambientes", "servidores", "banco", "fora", "versoes", "erros", "seguranca", "cotas"]
_HOJE = datetime.now(FUSO).date()
JANELAS = [
    "1h",
    "24h",
    "7dias",
    "14dias",
    (_HOJE.replace(day=1) - timedelta(days=1)).strftime("%Y-%m"),
    # O calendário e a régua (11/12): hoje, ontem e hoje, 7 dias, 7 dias à tarde e hoje das 14h às 16h.
    fontes.janela_de_dias(_HOJE, _HOJE),
    fontes.janela_de_dias(_HOJE - timedelta(days=1), _HOJE),
    fontes.janela_de_dias(_HOJE - timedelta(days=6), _HOJE),
    fontes.janela_de_dias(_HOJE - timedelta(days=6), _HOJE, (12, 18)),
    fontes.janela_de_dias(_HOJE - timedelta(days=1), _HOJE - timedelta(days=1), (14, 16)),
]


def _tela() -> dict[str, Any]:
    return next(p for p in dash.page_registry.values() if p["path"] == "/sistema")["layout"].__globals__


# ── As janelas ────────────────────────────────────────────────────────────────


def test_cada_janela_tem_o_comeco_e_o_passo_certos() -> None:
    agora = datetime(2026, 12, 3, 10, 37, tzinfo=FUSO)
    inicio, fim, passo = fontes.limites_da_janela("1h", agora)
    assert (inicio, fim, passo) == (datetime(2026, 12, 3, 9, 40, tzinfo=FUSO), agora, timedelta(minutes=5))
    assert fontes.limites_da_janela("24h", agora)[0] == datetime(2026, 12, 2, 11, tzinfo=FUSO)
    assert fontes.limites_da_janela("7dias", agora)[0] == datetime(2026, 11, 27, tzinfo=FUSO)
    assert fontes.limites_da_janela("14dias", agora)[0] == datetime(2026, 11, 20, tzinfo=FUSO)
    # O mês passado inteiro; o mês corrente, até agora.
    assert fontes.limites_da_janela("2026-11", agora)[:2] == (datetime(2026, 11, 1, tzinfo=FUSO), datetime(2026, 12, 1, tzinfo=FUSO))
    assert fontes.limites_da_janela("2026-12", agora)[1] == agora
    # Janela desconhecida vira 24 horas.
    assert fontes.limites_da_janela("ontem", agora) == fontes.limites_da_janela("24h", agora)


def test_o_calendario_e_a_regua_viram_janela() -> None:
    janela_de = _tela()["janela_de"]
    agora = datetime(2026, 12, 11, 15, 20, tzinfo=FUSO)
    assert janela_de(None, None, agora) == "2026-12-11/2026-12-11"
    assert janela_de({"escolha": "7dias"}, "14-16", agora) == "2026-12-05/2026-12-11@14-16"
    assert janela_de({"escolha": "intervalo", "data": "2026-12-01/2026-12-03"}, "0-24", agora) == "2026-12-01/2026-12-03"
    # Antes dos 30 dias dos logs, fica de fora.
    assert janela_de({"escolha": "intervalo", "data": "2026-10-01/2026-12-11"}, None, agora) == "2026-11-12/2026-12-11"


def test_a_janela_de_dias_tem_o_comeco_o_fim_e_o_passo_certos() -> None:
    agora = datetime(2026, 12, 11, 15, 20, tzinfo=FUSO)
    # Hoje, hora a hora, até agora.
    assert fontes.limites_da_janela("2026-12-11/2026-12-11", agora) == (datetime(2026, 12, 11, tzinfo=FUSO), agora, timedelta(hours=1))
    # Um dia com até 3 horas na régua: só a faixa, de 5 em 5 minutos.
    assert fontes.limites_da_janela("2026-12-10/2026-12-10@14-16", agora) == (
        datetime(2026, 12, 10, 14, tzinfo=FUSO),
        datetime(2026, 12, 10, 16, tzinfo=FUSO),
        timedelta(minutes=5),
    )
    # A faixa de hoje que ainda não chegou não passa do começo.
    inicio, fim, _ = fontes.limites_da_janela("2026-12-11/2026-12-11@18-20", agora)
    assert inicio == fim == datetime(2026, 12, 11, 18, tzinfo=FUSO)
    # Vários dias com a faixa: os dias inteiros, hora a hora; a leitura filtra a faixa.
    assert fontes.limites_da_janela("2026-12-05/2026-12-07@14-16", agora)[::2] == (datetime(2026, 12, 5, tzinfo=FUSO), timedelta(hours=1))
    assert fontes.faixa_a_filtrar("2026-12-05/2026-12-07@14-16") == (14, 16)
    assert fontes.faixa_a_filtrar("2026-12-10/2026-12-10@14-16") is None
    assert fontes.faixa_a_filtrar("2026-12-10/2026-12-10@6-12") == (6, 12)
    for ruim in ("2026-12-07/2026-12-05", "2026-12-05/x", "2026-12-05/2026-12-07@16-14", "2026-12-05/2026-12-07@a-b"):
        assert fontes.dias_da_janela(ruim) is None
    assert fontes.dias_da_janela("2026-12-05/2026-12-07@0-24") == fontes.JanelaDeDias(datetime(2026, 12, 5).date(), datetime(2026, 12, 7).date(), None)


def test_a_faixa_no_logs_insights() -> None:
    assert fontes.filtro_da_faixa_no_logs(None) == ""
    filtro = fontes.filtro_da_faixa_no_logs((14, 16))
    # Conferido na AWS em 11/12: as quatro faixas de 6 horas somam o dia todo (417 consultas ao Verde).
    assert "(toMillis(@timestamp) - 10800000) % 86400000" in filtro and ">= 50400000" in filtro and "< 57600000" in filtro


def test_a_janela_de_dias_fecha_no_fim_do_ultimo_dia() -> None:
    from painel.dados.consultas import _janela_fechada

    assert _janela_fechada(Ambiente.PRODUCAO, "2026-12-05/2026-12-07@14-16") == datetime(2026, 12, 8, tzinfo=FUSO)
    assert _janela_fechada(Ambiente.PRODUCAO, "24h") is None


def test_o_nome_dos_pedacos_e_da_janela() -> None:
    tela = _tela()
    hoje = datetime(2026, 12, 11, tzinfo=FUSO).date()
    pedaco = tela["Pedaco"](datetime(2026, 12, 10, 18, tzinfo=FUSO), 0, 0, None, None, None, None, 0)
    assert tela["nome_do_pedaco"](pedaco, "2026-12-10/2026-12-11", hoje) == "18h de ontem"
    assert tela["nome_do_pedaco"](pedaco, "2026-12-09/2026-12-10", hoje) == "18h"
    assert tela["nome_do_pedaco"](pedaco._replace(inicio=datetime(2026, 12, 9, 18, tzinfo=FUSO)), "2026-12-09/2026-12-10", hoje) == "18h de 09/12"
    assert tela["nome_do_pedaco"](pedaco, "2026-12-05/2026-12-11", hoje) == "10/12"
    assert tela["nome_do_pedaco"](pedaco._replace(inicio=datetime(2026, 12, 10, 14, 25, tzinfo=FUSO)), "2026-12-10/2026-12-10@14-16", hoje) == "14:25"
    assert tela["por_dia"]("2026-12-09/2026-12-10") is False and tela["por_dia"]("2026-12-09/2026-12-11") is True


# ── Os pedaços e o clique ─────────────────────────────────────────────────────


def _hora(hora: datetime, **campos: Any) -> HoraDaInfra:
    base: dict[str, Any] = {
        "pedidos": 0,
        "erros_5xx": 0,
        "erros_4xx": 0,
        "p99": None,
        "saudaveis": 1.0,
        "desejados": 1.0,
        "cpu": None,
        "memoria": None,
        "reinicios": 0,
        "banco_cpu": None,
        "banco_conexoes": None,
        "banco_memoria_livre": None,
        "saida_erros": 0,
        "ia_recusas": 0,
        "email_erros": 0,
        "verde_falhas": 0,
        "respostas_cortadas": 0,
    }
    return HoraDaInfra(hora=hora, **{**base, **campos})


def test_em_dias_os_pedacos_somam_os_pedidos_e_pegam_o_pior() -> None:
    tela = _tela()
    dia = datetime(2026, 12, 2, tzinfo=FUSO)
    horas = [
        _hora(dia + timedelta(hours=9), pedidos_balanceador=10, p99=2.0, cpu=3.0, minutos_fora=0),
        _hora(dia + timedelta(hours=10), pedidos_balanceador=5, erros_balanceador=1, p99=9.5, cpu=62.0, reinicios=1, minutos_fora=2),
        _hora(dia + timedelta(days=1), pedidos_balanceador=7, p99=None, cpu=None),
    ]
    por_hora = tela["pedacos"](horas, "24h")
    assert len(por_hora) == 3 and por_hora[1].pedidos == 5
    ontem, hoje = tela["pedacos"](horas, "7dias")
    assert (ontem.pedidos, ontem.erros, ontem.p99, ontem.cpu, ontem.fora, ontem.reinicios) == (15, 1, 9.5, 62.0, 2, 1)
    # Sem a métrica de minuto (mais de 15 dias), os minutos fora ficam sem leitura, e não zero.
    assert hoje.fora is None and hoje.p99 is None


def test_o_mesmo_pedaco_de_novo_tira_o_filtro_e_outra_janela_esquece() -> None:
    proxima = _tela()["proxima"]
    pedaco = {"tipo": "sistema-clique", "o": "pedaco", "v": "2026-12-03T10:00:00-03:00", "k": "sis-zona-pedidos"}
    escolha = proxima({}, pedaco, "24h")
    assert escolha == {"janela": "24h", "pedaco": "2026-12-03T10:00:00-03:00", "marcos": None}
    assert proxima(escolha, pedaco, "24h")["pedaco"] is None
    assert proxima(escolha, {"o": "tirar", "v": "pedaco"}, "24h")["pedaco"] is None
    # Os marcos só mudam pelo botão deles; Limpar não os tira.
    com_marcos = proxima(escolha, {"o": "marcos", "v": "sim"}, "24h")
    assert com_marcos == {**escolha, "marcos": "sim"}
    assert proxima(com_marcos, {"o": "tirar", "v": "tudo"}, "24h") == {"janela": "24h", "pedaco": None, "marcos": "sim"}
    assert proxima(com_marcos, {"o": "marcos", "v": "sim"}, "24h")["marcos"] is None
    # Trocou o período: o pedaço guardado é de outra janela.
    assert proxima(escolha, pedaco, "1h")["pedaco"] == pedaco["v"]
    lista = _tela()["pedacos"]([_hora(datetime(2026, 12, 3, 10, tzinfo=FUSO))], "24h")
    assert _tela()["escolhido"](escolha, "1h", lista) is None
    assert _tela()["escolhido"](escolha, "24h", lista) == 0


# ── As abas ───────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("aba", ABAS)
@pytest.mark.parametrize("janela", JANELAS)
def test_cada_aba_em_cada_janela_segue_as_regras(aba: str, janela: str, cenario: str) -> None:
    tela = _tela()
    dados = tela["ler"](Ambiente.PRODUCAO.value, janela, aba)
    montado = tela["corpo"](dados, {})
    textos = list(_textos(montado))
    _sem_hifen(textos)
    texto = " ".join(textos).lower()
    assert "sem dados" not in texto and "já liberado" not in texto
    # A aba certa marcada, e a linha do tempo em todas.
    marcadas = [c for c in _componentes(montado) if "sis-aba" in _classes(c) and "ativa" in _classes(c)]
    assert len(marcadas) == 1 and _props(marcadas[0])["id"]["aba"] == aba
    assert "Linha do tempo do sistema" in textos
    for bloco in (c for c in _componentes(montado) if "quadro" in _classes(c)):
        notas = [c for c in _componentes(bloco) if "fonte-curta" in _classes(c)]
        assert notas and "lido " in "".join(_textos(notas[0]))
    ids = [str(sorted(_props(c)["id"].items())) for c in _componentes(montado) if isinstance(_props(c).get("id"), dict)]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("janela", ["1h", "24h", "14dias"])
def test_o_pedaco_escolhido_filtra_a_visao_geral(janela: str) -> None:
    tela = _tela()
    dados = tela["ler"](Ambiente.PRODUCAO.value, janela, "geral")
    lista = tela["pedacos"](dados.horas, janela)
    escolha = {"janela": janela, "pedaco": lista[-2].inicio.isoformat()}
    textos = list(_textos(tela["corpo"](dados, escolha)))
    _sem_hifen(textos)
    nome = tela["nome_do_pedaco"](lista[-2], janela, dados.agora.date())
    assert any(t.startswith(("Dia ", "Hora ")) and nome in t for t in textos)
    assert "É a situação de agora: não muda com o pedaço escolhido." in textos
    assert f"Pedidos {tela['quando'](lista[-2], janela, dados.agora.date())}" in textos


def _com(dados: Any, **lidas: Any) -> Any:
    novas = dict(dados.lidas)
    for chave, valor in lidas.items():
        novas[chave] = Leitura(valor, Estado.OK, dados.lidas[chave].fonte, dados.agora)
    return dados._replace(lidas=novas)


def _servico(regiao: str, ambiente: Ambiente, pedidos: int) -> ServicoNoAr:
    servico = "maria-langgraph-pp/api" if regiao == "us-east-1" else f"maria-langgraph-pp-sp/api-{'prod' if ambiente is Ambiente.PRODUCAO else 'release'}-sp"
    return ServicoNoAr(ambiente, regiao, servico, 1, 1, pedidos, 0.6, 1.0, 22.0, 0, None)


def test_quem_recebe_o_whatsapp_sai_dos_pedidos() -> None:
    tela = _tela()
    dados = tela["ler"](Ambiente.PRODUCAO.value, "24h", "ambientes")
    servicos = [_servico("us-east-1", Ambiente.PRODUCAO, 0), _servico("sa-east-1", Ambiente.PRODUCAO, 689), _servico("sa-east-1", Ambiente.RELEASE, 0)]
    texto = " ".join(_textos(tela["corpo"](_com(dados, servicos=servicos), {})))
    assert "São Paulo recebe o WhatsApp; Virgínia está sem tráfego." in texto
    assert texto.count("Recebe o WhatsApp") == 1 and "Testes da equipe" in texto
    invertido = [_servico("us-east-1", Ambiente.PRODUCAO, 40), _servico("sa-east-1", Ambiente.PRODUCAO, 0), servicos[2]]
    assert "Virgínia recebe o WhatsApp; São Paulo está sem tráfego." in " ".join(_textos(tela["corpo"](_com(dados, servicos=invertido), {})))
    # Sem subida nos 30 dias de logs, a data fica marcada como não lida.
    assert "[data e hora]" in texto


def test_os_erros_do_verde_vem_por_codigo() -> None:
    tela = _tela()
    dados = tela["ler"](Ambiente.PRODUCAO.value, "24h", "erros")
    verde = ChamadasAoVerde(287, (ErroDoVerde("503", 81), ErroDoVerde("", 36)))
    textos = list(_textos(tela["corpo"](_com(dados, verde=verde), {})))
    assert ["Verde respondeu 503", "81"] == textos[textos.index("Verde respondeu 503") : textos.index("Verde respondeu 503") + 2]
    assert "O Verde não respondeu" in textos
    fora = tela["corpo"](_com(tela["ler"](Ambiente.PRODUCAO.value, "24h", "fora"), verde=verde), {})
    assert "287" in list(_textos(fora)) and "117" in list(_textos(fora))


def test_o_que_o_visor_nao_le_diz_que_falta_a_permissao() -> None:
    tela = _tela()
    for aba, permissoes in (
        ("banco", ["rds:DescribeDBSnapshots, falta a permissão"]),
        ("seguranca", ["ecr:DescribeImageScanFindings", "inspector2:ListFindings, falta a permissão", "securityhub:DescribeHub, falta a permissão"]),
        ("cotas", ["servicequotas:ListServiceQuotas e GetServiceQuota, falta a permissão"]),
    ):
        textos = list(_textos(tela["corpo"](tela["ler"](Ambiente.PRODUCAO.value, "24h", aba), {})))
        for permissao in permissoes:
            assert permissao in textos, (aba, permissao)


def test_a_tela_inteira_e_o_pe_com_as_fontes(cenario: str) -> None:
    layout = next(p for p in dash.page_registry.values() if p["path"] == "/sistema")["layout"]()
    textos = list(_textos(layout))
    _sem_hifen(textos)
    texto = " ".join(textos)
    assert "Sistema" in texto and "De onde vem cada número" in texto
    # O calendário e a régua no lugar de 1 h, 24 h, 7 e 14 dias (11/12).
    ids = {_props(c).get("id") for c in _componentes(layout) if isinstance(_props(c).get("id"), str)}
    assert {"sistema-periodo", "sistema-horas"} <= ids
    assert "PERÍODO E HORÁRIO" in texto


def test_o_endereco_abre_a_tela_filtrada() -> None:
    layout = next(p for p in dash.page_registry.values() if p["path"] == "/sistema")["layout"]
    texto = " ".join(_textos(layout(periodo="7dias", horas="14-16")))
    assert "Período 7 dias" in texto and "Horário 14h às 16h" in texto


def test_os_marcos_caem_no_pedaco_certo_e_so_com_o_botao(cenario: str) -> None:
    tela = _tela()
    hoje = datetime.now(FUSO).date()
    janela = fontes.janela_de_dias(hoje - timedelta(days=1), hoje)
    dados = tela["ler"](Ambiente.PRODUCAO.value, janela, "geral")
    lista = tela["pedacos"](dados.horas, janela)
    sem = list(_textos(tela["corpo"](dados, {})))
    assert "Nenhum marco neste período." not in sem
    com = tela["corpo"](dados, {"marcos": "sim"})
    textos = list(_textos(com))
    _sem_hifen(textos)
    marcos = tela["marcos_no_grafico"](dados, lista)
    if lista:
        assert ("Nenhum marco neste período." in textos) == (not marcos)
    slot = tela["_slot"](len(lista))
    for m in marcos:
        i = int((m.x - tela["X0"]) // slot)
        assert lista[i].inicio <= m.acontecimento.momento.astimezone(FUSO) < lista[i].inicio + timedelta(hours=1)
    assert [m.numero for m in marcos] == list(range(1, len(marcos) + 1))


def test_o_grafico_da_cpu_tem_a_versao_larga_com_as_mesmas_letras() -> None:
    """11/12: o gráfico de CPU ocupa o quadro inteiro; o desenho largo estica as posições, não as letras."""
    tela = _tela()
    dados = tela["ler"](Ambiente.PRODUCAO.value, "24h", "geral")
    lista = tela["pedacos"](dados.horas, dados.janela)
    hoje = dados.agora.date()
    estreito = tela["desenho_da_cpu"](lista, dados.janela, hoje, None)
    largo = tela["desenho_da_cpu"](lista, dados.janela, hoje, None, None, tela["ESTICADAS"][2])
    assert 'viewBox="0 0 730 200"' in estreito
    assert 'viewBox="0 0 1314 200"' in largo
    assert 'font-size="12"' in largo and 'font-size="11"' in largo
    marco = tela["Marco"](100.0, 1, "#114e2f", None)
    assert 'x1="180.0"' in tela["desenho_da_cpu"](lista, dados.janela, hoje, None, [marco], 1.8)
    grafico = tela["grafico_da_cpu"](lista, dados.janela, hoje, None)
    classes = set().union(*(_classes(c) for c in _componentes(grafico)))
    assert {"sis-grafico-larga-0", "sis-grafico-larga-1", "sis-grafico-larga-2"} <= classes


def test_a_celula_de_cpu_sem_leitura_nao_tem_lista_dentro_de_lista() -> None:
    """11/12: um serviço sem CPU punha uma lista dentro da célula, e o Dash dava erro ao trocar de aba."""
    tela = _tela()
    dados = tela["ler"](Ambiente.PRODUCAO.value, "24h", "servidores")
    sem_cpu = [replace(s, cpu_media=None, cpu_pico=None, memoria_pico=None) for s in dados.servicos]
    for c in _componentes(tela["aba_servidores"](_com(dados, servicos=sem_cpu), [])):
        filhos = _props(c).get("children")
        if isinstance(filhos, list):
            assert not any(isinstance(f, (list, tuple)) for f in filhos), type(c).__name__
