"""Credenciais e prazos (canvas Credenciais.dc.html, 03/12): o prazo de cada credencial, o
clique que escolhe e tira, o gráfico do Verde, o anel, a próxima renovação e o recado sobre a
Virgínia, que saem dos dados, e o que o desenho dizia mas ainda não existe (os níveis de aviso)."""

from __future__ import annotations

import dataclasses
from datetime import date, datetime
from typing import Any

import dash
import pytest

from painel.dados.modelo import FUSO, Ambiente, Credencial, DiaDoVerde, Estado, IncidenteDeCredencial, Leitura, Renovacao, ServicoNoAr
from tests.test_regras_de_texto import _classes, _componentes, _props, _sem_hifen, _textos

AGORA = datetime(2026, 12, 3, 10, 0, tzinfo=FUSO)


def _tela() -> dict[str, Any]:
    return next(p for p in dash.page_registry.values() if p["path"] == "/credencial")["layout"].__globals__


def _credencial(valida_ate: datetime, emitida_em: datetime | None = None) -> Credencial:
    return Credencial(emitida_em, valida_ate, None, None, None)


def _servico(regiao: str, ambiente: Ambiente, pedidos: int, copias: int = 1) -> ServicoNoAr:
    return ServicoNoAr(ambiente, regiao, "maria", copias, 1, pedidos, None, None, None, 0, None)


def _dados(**lidas: Any) -> Any:
    """As leituras da tela, com `lidas` no lugar das do simulado e a hora de AGORA."""
    tela = _tela()
    dados = tela["ler"]()
    novas = dict(dados.lidas)
    for chave, valor in lidas.items():
        chave = chave.replace("_", ":", 1) if chave.startswith("credencial_") else chave
        novas[chave] = Leitura(valor, Estado.OK, dados.lidas[chave].fonte, AGORA)
    return dados._replace(agora=AGORA, lidas=novas)


PRODUCAO = _credencial(datetime(2026, 12, 18, 16, 51, tzinfo=FUSO), datetime(2026, 11, 18, 16, 54, tzinfo=FUSO))
RELEASE = _credencial(datetime(2026, 12, 16, 18, 30, tzinfo=FUSO), datetime(2026, 11, 16, 18, 33, tzinfo=FUSO))
SO_SAO_PAULO = [_servico("us-east-1", Ambiente.PRODUCAO, 0), _servico("sa-east-1", Ambiente.PRODUCAO, 689), _servico("sa-east-1", Ambiente.RELEASE, 0)]


# ── O prazo ───────────────────────────────────────────────────────────────────


def test_o_que_falta_e_o_grupo_do_filtro() -> None:
    faltam = _tela()["faltam"]
    assert faltam(datetime(2026, 12, 18, 16, 51, tzinfo=FUSO), AGORA) == ("15 dias", "30", "atencao")
    assert faltam(datetime(2026, 12, 4, 9, tzinfo=FUSO), AGORA) == ("1 dia", "30", "atencao")
    assert faltam(datetime(2027, 2, 1, tzinfo=FUSO), AGORA) == ("60 dias", "", "")
    assert faltam(datetime(2026, 12, 3, 8, tzinfo=FUSO), AGORA) == ("vencida hoje", "30", "ruim")
    assert faltam(datetime(2026, 11, 30, tzinfo=FUSO), AGORA) == ("vencida há 3 dias", "30", "ruim")


def test_a_virginia_so_entra_na_tabela_quando_esta_no_ar() -> None:
    tela = _tela()
    com = [linha.chave for linha in tela["linhas"](_dados(servicos=SO_SAO_PAULO))]
    assert com[:3] == ["vir", "sp", "rel"] and len(com) == 7
    sem = [linha.chave for linha in tela["linhas"](_dados(servicos=SO_SAO_PAULO[1:]))]
    assert "vir" not in sem and len(sem) == 6
    desligada = [_servico("us-east-1", Ambiente.PRODUCAO, 0, copias=0), *SO_SAO_PAULO[1:]]
    assert "vir" not in [linha.chave for linha in tela["linhas"](_dados(servicos=desligada))]


def test_a_linha_da_producao_sai_da_credencial() -> None:
    linha = next(x for x in _tela()["linhas"](_dados(credencial_producao=PRODUCAO)) if x.chave == "sp")
    assert (linha.vence, linha.faltam, linha.troca, linha.dia_da_troca, linha.grupo) == ("18/12, 16:51", "15 dias", "18/11, 16:54", date(2026, 11, 18), "30")


# ── O clique ──────────────────────────────────────────────────────────────────


def test_o_mesmo_ponto_de_novo_tira_o_filtro() -> None:
    proxima = _tela()["proxima"]
    escolha = proxima({}, {"o": "dia", "v": "2026-11-20"})
    assert escolha == {"filtro": "todas", "cred": None, "dia": "2026-11-20"}
    escolha = proxima(escolha, {"o": "cred", "v": "rel"})
    assert escolha["cred"] == "rel" and escolha["dia"] == "2026-11-20"
    assert proxima(escolha, {"o": "cred", "v": "rel"})["cred"] is None
    assert proxima(escolha, {"o": "dia", "v": "2026-11-20"})["dia"] is None
    assert proxima(escolha, {"o": "tirar", "v": "dia"}) == {"filtro": "todas", "cred": "rel", "dia": None}
    assert proxima(escolha, {"o": "tirar", "v": "tudo"}) == {"filtro": "todas", "cred": None, "dia": None}
    assert proxima(escolha, {"o": "aba", "v": "sem"})["filtro"] == "sem"
    # Valor estranho guardado não derruba a tela.
    assert proxima({"filtro": "x", "cred": "y"}, {"o": "cred", "v": "nada"}) == {"filtro": "todas", "cred": None, "dia": None}


def test_prod_vale_para_as_duas_producoes() -> None:
    bate = _tela()["bate"]
    assert bate(None, "email") and bate("prod", "vir") and bate("prod", "sp")
    assert not bate("prod", "rel") and not bate("sp", "vir")


# ── O gráfico ─────────────────────────────────────────────────────────────────


def test_a_busca_sem_pessoa_conta_como_aceita() -> None:
    partes = _tela()["partes"](DiaDoVerde(date(2026, 12, 1), 205, 3, 47, nao_achou=14, sem_resposta=33))
    assert (partes.aceitas, partes.recusadas, partes.erro, partes.total) == (219, 3, 33, 255)


def test_a_faixa_vermelha_sai_dos_incidentes_da_producao() -> None:
    recusas = _tela()["recusas_no_grafico"]
    dias = [DiaDoVerde(date(2026, 11, d), 1, 0, 0) for d in range(16, 27)]
    incidentes = [
        IncidenteDeCredencial(Ambiente.PRODUCAO, datetime(2026, 11, 18, 16, 54, tzinfo=FUSO), datetime(2026, 11, 24, 18, 37, tzinfo=FUSO), 2562, 496),
        IncidenteDeCredencial(Ambiente.RELEASE, datetime(2026, 11, 20, tzinfo=FUSO), None, 9, None),
        IncidenteDeCredencial(Ambiente.PRODUCAO, datetime(2026, 10, 1, tzinfo=FUSO), datetime(2026, 10, 2, tzinfo=FUSO), 9, None),
    ]
    assert recusas(dias, incidentes, AGORA) == [(date(2026, 11, 18), date(2026, 11, 24))]
    # Incidente aberto vai até o último dia do gráfico.
    aberto = [dataclasses.replace(incidentes[0], fim=None)]
    assert recusas(dias, aberto, AGORA) == [(date(2026, 11, 18), date(2026, 11, 26))]


# ── O que vem dos dados no lugar do texto do desenho ─────────────────────────


def test_a_proxima_renovacao_e_a_que_vem_primeiro() -> None:
    proxima = _tela()["proxima_renovacao"]
    # Produção: 18/12, 16:51 menos 7 dias cai depois do atraso do GitHub, então 12/12; release: 10/12.
    assert proxima(_dados(credencial_producao=PRODUCAO, credencial_release=RELEASE)) == "Próxima renovação: 10/12, às 9h · Maria, release"
    longe = _credencial(datetime(2027, 1, 20, tzinfo=FUSO))
    assert proxima(_dados(credencial_producao=PRODUCAO, credencial_release=longe)) == "Próxima renovação: 12/12, às 9h · Maria, produção"


def test_o_recado_sobre_a_virginia_segue_o_trafego() -> None:
    sobre = _tela()["sobre_a_virginia"]
    assert "segue no ar, sem tráfego" in sobre(_dados(servicos=SO_SAO_PAULO))
    atende = [_servico("us-east-1", Ambiente.PRODUCAO, 40), *SO_SAO_PAULO[1:]]
    assert "a Virgínia, que atende o WhatsApp, precisa receber também" in sobre(_dados(servicos=atende))
    assert "onde rodam a produção e o release" in sobre(_dados(servicos=SO_SAO_PAULO[1:]))


def test_a_renovacao_seguida_de_recusa_e_marcada_como_incidente() -> None:
    historico = _tela()["historico"]
    renovacoes = [
        Renovacao(Ambiente.RELEASE, datetime(2026, 11, 16, 18, 33, tzinfo=FUSO), True),
        Renovacao(Ambiente.PRODUCAO, datetime(2026, 11, 18, 16, 54, tzinfo=FUSO), True),
        Renovacao(Ambiente.PRODUCAO, datetime(2026, 9, 1, tzinfo=FUSO), False),
    ]
    incidentes = [IncidenteDeCredencial(Ambiente.PRODUCAO, datetime(2026, 11, 18, 16, 54, tzinfo=FUSO), datetime(2026, 11, 24, 18, 37, tzinfo=FUSO), 2562, 496)]
    eventos = historico(_dados(renovacoes=renovacoes, incidentes=incidentes))
    assert [(e.quando.date(), e.onde, e.incidente) for e in eventos] == [
        (date(2026, 11, 24), "Produção", False),
        (date(2026, 11, 18), "Produção", True),
        (date(2026, 11, 16), "Release", False),
    ]
    assert eventos[0].texto == "O 401 parou: 2.562 consultas recusadas desde 18/11"
    assert eventos[1].texto == "Renovada, com o container novo no ar; a credencial foi recusada até 24/11"


def test_os_avisos_dizem_o_que_existe_hoje() -> None:
    tela = _tela()
    textos = list(_textos(tela["_avisos"]()))
    # Só o informativo existe na rotina; as Notificações do Visor ainda são "em breve".
    assert textos.count(" · ainda não avisa") == 4
    assert textos[textos.index("Notificações do Visor") + 1] == "em breve"
    assert textos[textos.index("Email da equipe") + 1] == "ligado"
    assert textos[textos.index("Grupo no Telegram") + 1] == "ligado"


# ── A tela inteira ────────────────────────────────────────────────────────────

ESCOLHAS = [
    {},
    {"filtro": "30"},
    {"filtro": "sem", "cred": "email"},
    {"cred": "prod"},
    {"cred": "rel", "dia": "2026-11-16"},
    {"cred": "vir"},
    {"dia": "2026-11-18"},
]


@pytest.mark.parametrize("escolha", ESCOLHAS)
def test_cada_escolha_segue_as_regras(escolha: dict[str, Any], cenario: str) -> None:
    tela = _tela()
    montado = tela["corpo"](tela["ler"](), escolha)
    textos = list(_textos(montado))
    _sem_hifen(textos)
    texto = " ".join(textos).lower()
    assert "sem dados" not in texto
    for bloco in (c for c in _componentes(montado) if "quadro" in _classes(c)):
        notas = [c for c in _componentes(bloco) if "fonte-curta" in _classes(c)]
        assert notas and "lido " in "".join(_textos(notas[0]))
    ids = [str(sorted(_props(c)["id"].items())) for c in _componentes(montado) if isinstance(_props(c).get("id"), dict)]
    assert len(ids) == len(set(ids))


def test_a_tela_com_os_dados_de_hoje() -> None:
    tela = _tela()
    dados = _dados(credencial_producao=PRODUCAO, credencial_release=RELEASE, servicos=SO_SAO_PAULO)
    textos = list(_textos(tela["corpo"](dados, {})))
    assert "Próxima renovação: 10/12, às 9h · Maria, release" in textos
    assert "Produção · vale até 18/12" in textos and "renovação automática em 12/12" in textos
    assert ["Vencem em 30 dias", "2"] == textos[textos.index("Vencem em 30 dias") : textos.index("Vencem em 30 dias") + 2]
    assert "Todas 7" in textos and "Vencem em 30 dias 2" in textos and "Sem prazo 5" in textos
    # Filtrado pelo release, o anel mostra o release.
    assert "Release · vale até 16/12" in list(_textos(tela["corpo"](dados, {"cred": "rel"})))


def test_o_layout_tem_o_titulo_do_desenho(cenario: str) -> None:
    layout = next(p for p in dash.page_registry.values() if p["path"] == "/credencial")["layout"]()
    texto = " ".join(_textos(layout))
    assert "Credenciais e prazos" in texto and "De onde vem cada número" in texto
