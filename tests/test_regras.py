"""Regras que montam texto e números a partir dos dados: renovação, linha do
tempo, frase do dia e custo."""

from __future__ import annotations

from datetime import date, datetime

from painel.dados import fontes
from painel.dados.modelo import (
    FUSO,
    Ambiente,
    Estado,
    Fonte,
    GastoDeIA,
    Leitura,
    TokensDoModelo,
    somar_gastos,
)
from painel.precos import SAO_PAULO, VIRGINIA, Parcela, custo, modelo_de_conversa, parcelas, sem_preco, total, total_da_maria
from painel.renovacao import prever_renovacao


def _h(dia: int, mes: int, hora: int, minuto: int) -> datetime:
    return datetime(2026, mes, dia, hora, minuto, tzinfo=FUSO)


# ── Renovação ─────────────────────────────────────────────────────────────


def test_a_renovacao_de_producao_caiu_no_domingo_e_nao_no_sabado() -> None:
    """O caso real: vence em 01/11, 09:28. Na sexta, 23/10, a previsão é o domingo, 25/10."""
    previsao = prever_renovacao(_h(1, 11, 9, 28), _h(23, 10, 15, 12))
    assert previsao.dias == (date(2026, 10, 25),)
    assert previsao.dias[0].weekday() == 6  # domingo


def test_limiar_dentro_da_faixa_de_atraso_da_dois_dias() -> None:
    previsao = prever_renovacao(_h(30, 11, 13, 0), _h(1, 11, 10, 0))
    assert previsao.dias == (date(2026, 11, 23), date(2026, 11, 24))


def test_limiar_depois_da_faixa_de_atraso_fica_para_o_dia_seguinte() -> None:
    previsao = prever_renovacao(_h(30, 11, 18, 0), _h(1, 11, 10, 0))
    assert previsao.dias == (date(2026, 11, 24),)


def test_vencida_ha_mais_de_cinco_dias_esta_fora_do_prazo() -> None:
    assert prever_renovacao(_h(4, 10, 11, 57), _h(23, 10, 15, 0)).fora_do_prazo


def test_ja_dentro_dos_sete_dias_renova_hoje() -> None:
    assert prever_renovacao(_h(1, 11, 9, 28), _h(27, 10, 8, 0)).dias == (date(2026, 10, 27),)


# ── Linha do tempo ────────────────────────────────────────────────────────


# ── Frase do dia ──────────────────────────────────────────────────────────


def _ok[T](valor: T, fonte: Fonte) -> Leitura[T]:
    return Leitura(valor, Estado.OK, fonte, _h(26, 10, 12, 0))


# ── Custo ─────────────────────────────────────────────────────────────────


def test_o_custo_dos_30_dias_bate_com_o_levantamento() -> None:
    """1.831.240 de entrada a US$ 1,10 e 67.004 de saída a US$ 5,50: cerca de US$ 2,38."""
    assert round(custo(VIRGINIA, fontes.MODELO_DE_CHAT, 1_831_240, 67_004) or 0, 2) == 2.38


def test_um_dia_sem_tokens_nao_custa_nada() -> None:
    assert custo(VIRGINIA, fontes.MODELO_DE_CHAT, 0, 0) == 0


def test_cada_modelo_conta_com_o_preco_da_sua_regiao() -> None:
    """O Qwen de São Paulo: US$ 0,64 lido e US$ 3,22 escrito; a busca em São Paulo, US$ 0,20,
    dez vezes a da Virgínia (tabela pública da AWS de 29/11/2026)."""
    qwen = fontes.MODELO_DO[Ambiente.PRODUCAO]
    gasto = GastoDeIA(
        date(2026, 11, 28),
        2_000_000,
        100_000,
        2_000_000,
        (
            TokensDoModelo(SAO_PAULO, qwen, 1_000_000, 100_000),
            TokensDoModelo(VIRGINIA, fontes.MODELO_DE_CHAT, 1_000_000, 0),
            TokensDoModelo(SAO_PAULO, fontes.MODELO_DE_EMBEDDING, 1_000_000, 0),
            TokensDoModelo(VIRGINIA, fontes.MODELO_DE_EMBEDDING, 1_000_000, 0),
        ),
    )
    p = parcelas(gasto)
    assert round(p[Parcela.LIDO], 4) == round(0.64 + 1.10, 4)
    assert round(p[Parcela.ESCRITO], 4) == round(0.1 * 3.22, 4)
    assert round(p[Parcela.BUSCA], 4) == round(0.20 + 0.02, 4)
    assert sem_preco(gasto) == []


def test_o_custo_da_maria_deixa_os_testes_da_equipe_de_fora() -> None:
    gasto = GastoDeIA(
        date(2026, 11, 28),
        2_000_000,
        0,
        0,
        (
            TokensDoModelo(SAO_PAULO, fontes.MODELO_DO[Ambiente.PRODUCAO], 1_000_000, 0),
            TokensDoModelo(VIRGINIA, "global.anthropic.claude-opus-5-5", 1_000_000, 0),
        ),
    )
    assert round(total(gasto), 2) == round(0.64 + 4.00, 2)
    assert round(total_da_maria(gasto), 2) == 0.64


def test_modelo_sem_preco_fica_fora_e_aparece() -> None:
    gasto = GastoDeIA(date(2026, 11, 28), 1_000, 1_000, 0, (TokensDoModelo(SAO_PAULO, "modelo.novo", 1_000, 1_000),))
    assert total(gasto) == 0
    assert sem_preco(gasto) == ["modelo.novo (sa-east-1)"]


def test_a_conversa_troca_de_modelo_no_dia_da_mudanca() -> None:
    assert modelo_de_conversa(Ambiente.PRODUCAO, date(2026, 11, 25)) == (VIRGINIA, fontes.MODELO_DE_CHAT)
    assert modelo_de_conversa(Ambiente.PRODUCAO, date(2026, 11, 26)) == (SAO_PAULO, fontes.MODELO_DO[Ambiente.PRODUCAO])
    assert modelo_de_conversa(Ambiente.RELEASE, date(2026, 11, 16))[0] == SAO_PAULO


def test_somar_os_dias_guarda_o_detalhe_por_modelo() -> None:
    um = GastoDeIA(date(2026, 11, 25), 10, 1, 0, (TokensDoModelo(VIRGINIA, fontes.MODELO_DE_CHAT, 10, 1),))
    outro = GastoDeIA(date(2026, 11, 26), 20, 2, 0, (TokensDoModelo(SAO_PAULO, fontes.MODELO_DO[Ambiente.PRODUCAO], 20, 2),))
    soma = somar_gastos(date(2026, 11, 25), [um, outro])
    assert (soma.lido, soma.escrito) == (30, 3) and len(soma.modelos) == 2
    # Um dia sem o detalhe tira o detalhe do total: a conta volta à da Virgínia, sem somar só parte.
    assert somar_gastos(date(2026, 11, 25), [um, GastoDeIA(date(2026, 11, 24), 5, 0, 0)]).modelos == ()
