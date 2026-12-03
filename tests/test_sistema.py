"""Sistema (canvas Sistema.dc.html, 03/12): as janelas do período, os pedaços dos gráficos, o
clique que escolhe e tira, as nove abas com as regras de texto, e o que vem dos dados no lugar do
texto fixo do desenho (quem recebe o WhatsApp, as permissões que faltam)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import dash
import pytest

from painel.dados import fontes
from painel.dados.modelo import FUSO, Ambiente, ChamadasAoVerde, ErroDoVerde, Estado, HoraDaInfra, Leitura, ServicoNoAr
from tests.test_regras_de_texto import _classes, _componentes, _props, _sem_hifen, _textos

ABAS = ["geral", "ambientes", "servidores", "banco", "fora", "versoes", "erros", "seguranca", "cotas"]
JANELAS = ["1h", "24h", "7dias", "14dias", (datetime.now(FUSO).date().replace(day=1) - timedelta(days=1)).strftime("%Y-%m")]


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


def test_o_filtro_vira_janela() -> None:
    janela_de = _tela()["janela_de"]
    assert janela_de("1h", None) == "1h"
    assert janela_de("mes", "2026-11") == "2026-11"
    assert janela_de("mes", None) == "24h"
    assert janela_de("hoje", None) == "24h"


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
    assert escolha == {"janela": "24h", "pedaco": "2026-12-03T10:00:00-03:00"}
    assert proxima(escolha, pedaco, "24h")["pedaco"] is None
    assert proxima(escolha, {"o": "tirar", "v": ""}, "24h")["pedaco"] is None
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
    assert [o["value"] for o in next(_props(c)["options"] for c in _componentes(layout) if _props(c).get("id") == "sistema-periodo")] == [
        "1h",
        "24h",
        "7dias",
        "14dias",
    ]
