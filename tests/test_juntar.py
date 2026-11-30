"""A produção grava em duas regiões desde 26/11: a mesma consulta, rodada em cada uma,
vira uma resposta só, como se tivesse rodado nos dois grupos juntos."""

from __future__ import annotations

from painel.dados.juntar import juntar_regioes

POR_DIA = (
    'filter evento = "atendimento_criado" | fields fromMillis(@timestamp - 10800000) as tl'
    " | stats count(*) as conversas, sum(fim) as terminaram, max(ms) as maior, min(ms) as menor by datefloor(tl, 1d) as dia"
    " | sort dia asc"
)


def test_o_mesmo_dia_nas_duas_regioes_soma_as_contagens() -> None:
    virginia = [{"dia": "2026-11-26", "conversas": "70", "terminaram": "61", "maior": "900", "menor": "5"}]
    sao_paulo = [
        {"dia": "2026-11-26", "conversas": "60", "terminaram": "50", "maior": "1200", "menor": "8"},
        {"dia": "2026-11-27", "conversas": "110", "terminaram": "100", "maior": "700", "menor": "3"},
    ]
    linhas = juntar_regioes(POR_DIA, [virginia, sao_paulo], 1000)
    assert linhas == [
        {"dia": "2026-11-26", "conversas": "130", "terminaram": "111", "maior": "1200", "menor": "5"},
        {"dia": "2026-11-27", "conversas": "110", "terminaram": "100", "maior": "700", "menor": "3"},
    ]


def test_sem_by_vira_uma_linha_so() -> None:
    consulta = 'filter evento = "verde_chamada" | stats count(*) as n, sum(ok) as aceitas'
    assert juntar_regioes(consulta, [[{"n": "10", "aceitas": "7"}], [{"n": "5", "aceitas": "5"}]], 1000) == [{"n": "15", "aceitas": "12"}]


def test_o_sort_e_o_limit_sao_refeitos_depois_de_juntar() -> None:
    consulta = "stats count(*) as n by motivoHandoff | sort n desc | limit 2"
    virginia = [{"motivoHandoff": "a", "n": "5"}, {"motivoHandoff": "b", "n": "1"}]
    sao_paulo = [{"motivoHandoff": "b", "n": "9"}, {"motivoHandoff": "c", "n": "3"}]
    assert juntar_regioes(consulta, [virginia, sao_paulo], 1000) == [{"motivoHandoff": "b", "n": "10"}, {"motivoHandoff": "a", "n": "5"}]


def test_a_barra_dentro_de_um_filtro_nao_quebra_a_consulta() -> None:
    # O "|" dentro da expressão regular não é um comando novo.
    consulta = "filter msg like /^(atendimentos|webhook)/ | stats count(*) as n by codigo | sort codigo asc"
    assert juntar_regioes(consulta, [[{"codigo": "500", "n": "2"}], [{"codigo": "500", "n": "3"}, {"codigo": "404", "n": "1"}]], 1000) == [
        {"codigo": "404", "n": "1"},
        {"codigo": "500", "n": "5"},
    ]


def test_a_media_e_ponderada_pela_contagem() -> None:
    consulta = "stats count(*) as n, avg(ms) as media by dia"
    linhas = juntar_regioes(consulta, [[{"dia": "26", "n": "1", "media": "100"}], [{"dia": "26", "n": "3", "media": "200"}]], 1000)
    assert linhas == [{"dia": "26", "n": "4", "media": "175"}]


def test_sem_stats_as_linhas_vao_juntas() -> None:
    consulta = "fields @timestamp, evento | sort @timestamp desc | limit 2"
    virginia = [{"@timestamp": "2026-11-26 10:00", "evento": "a"}]
    sao_paulo = [{"@timestamp": "2026-11-30 09:00", "evento": "b"}, {"@timestamp": "2026-11-29 09:00", "evento": "c"}]
    assert [linha["evento"] for linha in juntar_regioes(consulta, [virginia, sao_paulo], 1000)] == ["b", "c"]


def test_uma_regiao_sem_resposta_nao_muda_a_outra() -> None:
    assert juntar_regioes(POR_DIA, [[], [{"dia": "2026-11-30", "conversas": "27", "terminaram": "20", "maior": "1", "menor": "1"}]], 1000) == [
        {"dia": "2026-11-30", "conversas": "27", "terminaram": "20", "maior": "1", "menor": "1"}
    ]
