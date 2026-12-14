"""A tela Versões e publicações, como no desenho de 04/12 (Publicacoes.dc.html), com os pedidos da Nicole.
11/12: o calendário de dois meses e a régua de horas no lugar do mês."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime, timedelta
from typing import Any

from dash.development.base_component import Component

import painel.app  # noqa: F401  (registra as telas)
from painel import periodo
from painel.componentes import intervalo, regua
from painel.dados.modelo import FUSO, Estado, PublicacaoNoMes, VersaoNoAmbiente
from painel.pages import versoes
from painel.pages.versoes import Escolha

HIFENS = "-‐‑‒–—−"
AGORA = datetime(2026, 12, 4, 15, 0, tzinfo=FUSO)


def _textos(no: Any, com_codigo: bool = False) -> Iterator[str]:
    if isinstance(no, str):
        yield no
    elif isinstance(no, (list, tuple)):
        for filho in no:
            yield from _textos(filho, com_codigo)
    elif isinstance(no, Component):
        if type(no).__name__ == "Code" and not com_codigo:
            return
        props = no.to_plotly_json()["props"]
        for atributo in ("aria-label", "title"):
            if isinstance(props.get(atributo), str):
                yield props[atributo]
        yield from _textos(props.get("children"), com_codigo)


def _tudo(dados: versoes.Leituras, escolha: Escolha = Escolha()) -> list[Any]:
    return [
        versoes.filtro(dados.janela, dados.faixa, escolha),
        versoes.acima(dados),
        versoes.publicacoes(dados, escolha),
        versoes.direita(dados),
    ]


def test_o_titulo_perde_o_emoji_e_o_hifen() -> None:
    assert versoes.limpar(":rocket: release: staging → main (produção), versão de 13/11") == "release: staging → main (produção), versão de 13/11"
    assert "-" not in versoes.limpar(":sparkles: feat: multi-formato")


def test_a_tela_nao_tem_hifen_nem_sem_dados(cenario: str) -> None:
    for dados in (versoes.ler(), versoes.ler(intervalo.valor("30dias"), "14-16"), versoes.ler(intervalo.do_atalho("mes-passado", datetime.now(FUSO)))):
        for escolha in (Escolha(), Escolha(dados.janela.ultimo_dia.isoformat())):
            textos = list(_textos([*_tudo(dados, escolha), versoes.resumo(dados)]))
            assert not [x for x in textos if any(h in x for h in HIFENS)]
            assert not [x for x in textos if "sem dados" in x.lower()]


def test_clicar_num_dia_mostra_so_ele_e_de_novo_volta_ao_periodo() -> None:
    dados = versoes.ler()
    lista = dados.publicadas
    assert lista, "o simulado tem publicações no mês"
    dia = lista[-1].quando.astimezone(FUSO).date()
    escolha = versoes.proxima(Escolha(), {"o": "dia", "v": dia.isoformat()})
    assert escolha.data == dia
    so_o_dia = " ".join(_textos(versoes.publicacoes(dados, escolha)))
    assert f"Só o dia {dia:%d/%m}" in so_o_dia
    assert sum(1 for p in lista if p.quando.astimezone(FUSO).date() == dia) == so_o_dia.count("#")
    assert versoes.proxima(escolha, {"o": "dia", "v": dia.isoformat()}) == Escolha()
    assert versoes.proxima(escolha, {"o": "tirar", "v": "dia"}) == Escolha()
    assert f"Dia {dia:%d/%m}" in " ".join(_textos(versoes.filtro(dados.janela, None, escolha)))
    assert "Dia " not in " ".join(_textos(versoes.filtro(dados.janela, None, Escolha())))


def test_o_periodo_mostra_as_5_mais_recentes() -> None:
    dados = versoes.ler(intervalo.valor("30dias"))
    lista = dados.publicadas
    texto = " ".join(_textos(versoes.publicacoes(dados, Escolha())))
    if len(lista) > versoes.NA_LISTA:
        assert f"As {versoes.NA_LISTA} mais recentes do período. As outras {len(lista) - versoes.NA_LISTA} estão no histórico completo." in texto
    assert texto.count("#") == min(len(lista), versoes.NA_LISTA)


def test_a_ultima_publicacao_diz_o_projeto_sem_hora_nem_numero() -> None:
    """Pedido de 04/12: "Aqui tem que dizer qual projeto está em produção" e "tira" a hora e o número."""
    dados = versoes.ler()
    cartao = versoes._cartoes(dados).children[0]
    sub = next(c for c in cartao.children if "ver-kpi-sub" in c.className)
    texto = " ".join(_textos(sub, com_codigo=True))
    assert "Maria (" in texto and "dgd-dprj/maria-langgraph-pp" in texto
    assert "às" not in texto and not any(f"#{p.numero}" in texto for p in dados.do_periodo.valor or [])


def test_o_pe_de_cada_quadro_escreve_de_onde_vem_com_setas() -> None:
    dados = versoes.ler()
    pes = [" ".join(_textos(c, com_codigo=True)) for c in _componentes(_tudo(dados)) if "ver-pe" in str(getattr(c, "className", ""))]
    assert pes and all("GitHub" in p and "→" in p and "dgd-dprj/maria-langgraph-pp" in p and "lido " in p for p in pes)
    # Escrito, não link (pedido de 04/12).
    assert not [c for c in _componentes(_tudo(dados)) if type(c).__name__ == "A"]


def _componentes(no: Any) -> Iterator[Any]:
    if isinstance(no, (list, tuple)):
        for filho in no:
            yield from _componentes(filho)
    elif isinstance(no, Component):
        yield no
        yield from _componentes(getattr(no, "children", None))


def test_o_selo_e_o_quando_de_cada_ramo() -> None:
    base = VersaoNoAmbiente("Produção", "main", "abc1234", AGORA, "Merge pull request #628 from dgd-dprj/staging", "icaroeduardo-lab", 628, "x", "ok")
    assert versoes._quando(base) == "publicada 04/12, 15:00 · Ícaro (#628)"
    assert _textos(versoes._selo(base)).__next__() == "no ar"
    falhou = VersaoNoAmbiente("QA (homologação)", "staging", "abc1234", AGORA, "m", "pivetadev", 651, "x", "falhou")
    assert next(_textos(versoes._selo(falhou))) == "deploy falhou"
    sem = VersaoNoAmbiente("Desenvolvimento", "develop", "abc1234", AGORA, "m", "pivetadev")
    assert versoes._selo(sem).children == "[n]"
    assert versoes._quando(sem) == "última mudança 04/12, 15:00"


def test_abre_no_mes_corrente_e_o_link_antigo_do_mes_continua_abrindo() -> None:
    padrao = intervalo.montar(intervalo.da_url(AGORA, versoes.PADRAO), AGORA, versoes.PADRAO)
    assert (padrao.escolha, padrao.primeiro_dia, padrao.ultimo_dia) == (periodo.Escolha.MES, date(2026, 12, 1), date(2026, 12, 4))
    assert versoes.no_padrao(padrao)
    antigo = intervalo.montar(intervalo.da_url(AGORA, versoes.PADRAO, mes="2026-09"), AGORA, versoes.PADRAO)
    assert (antigo.primeiro_dia, antigo.ultimo_dia) == (date(2026, 9, 1), date(2026, 9, 30))
    assert not versoes.no_padrao(antigo)
    # O endereço fica limpo no padrão e guarda o mês escolhido.
    assert intervalo.para_a_url(intervalo.valor(versoes.PADRAO), None, AGORA, versoes.PADRAO) == ""
    assert intervalo.para_a_url(intervalo.valor(periodo.Escolha.MES, mes="2026-09"), None, AGORA, versoes.PADRAO) == "?mes=2026-09"
    assert intervalo.para_a_url(intervalo.valor("7dias"), None, AGORA, versoes.PADRAO) == "?periodo=7dias"


def test_os_meses_que_o_periodo_toca() -> None:
    p = intervalo.montar(intervalo.valor("30dias"), AGORA, versoes.PADRAO)
    assert versoes.meses_do_periodo(p) == [date(2026, 11, 1), date(2026, 12, 1)]
    hoje = intervalo.montar(intervalo.valor("hoje"), AGORA, versoes.PADRAO)
    assert versoes.meses_do_periodo(hoje) == [date(2026, 12, 1)]


def _pub(n: int, dia: int, hora: int) -> PublicacaoNoMes:
    return PublicacaoNoMes(n, f"Publicação {n}", datetime(2026, 12, dia, hora, 5, tzinfo=FUSO), "pessoadois", True)


def test_periodo_e_horario_recortam_as_publicacoes() -> None:
    lista = [_pub(1, 4, 15), _pub(2, 3, 9), _pub(3, 2, 14), _pub(4, 1, 16)]
    p = intervalo.montar(intervalo.intervalo(date(2026, 12, 2), date(2026, 12, 4)), AGORA, versoes.PADRAO)
    no_periodo = versoes.no_periodo(lista, p)
    assert [x.numero for x in no_periodo] == [1, 2, 3]
    assert [x.numero for x in versoes.nas_horas(no_periodo, (14, 16))] == [1, 3]
    assert versoes.nas_horas(no_periodo, None) == no_periodo
    horas = versoes.por_hora(no_periodo)
    assert (horas[9], horas[14], horas[15], sum(horas)) == (1, 1, 1, 3)


def test_o_horario_vale_para_o_grafico_a_lista_e_o_resumo() -> None:
    dados = versoes.ler(intervalo.valor("30dias"), "14-16")
    assert dados.faixa == (14, 16)
    assert all(14 <= x.quando.astimezone(FUSO).hour < 16 for x in dados.publicadas)
    assert len(dados.publicadas) <= len(dados.do_periodo.valor or [])
    assert "das 14h às 16h" in versoes.resumo(dados)
    texto = " ".join(_textos(versoes.publicacoes(dados, Escolha())))
    assert texto.count("#") == min(len(dados.publicadas), versoes.NA_LISTA)
    # Uma coluna por dia do período.
    grafico = next(c for c in _componentes(versoes.publicacoes(dados, Escolha())) if getattr(c, "className", "") == "ver-colunas")
    assert len(grafico.children) == len(dados.janela.dias) == 30


def test_o_filtro_mostra_o_padrao_em_negrito_e_cada_escolha_com_x() -> None:
    padrao = intervalo.montar(intervalo.valor(versoes.PADRAO), AGORA, versoes.PADRAO)
    pecas = list(_componentes(versoes.filtro(padrao, None, Escolha())))
    assert any(type(c).__name__ == "Strong" and "dezembro de 2026" in c.children for c in pecas)
    assert not [c for c in pecas if "flx-chip" in str(getattr(c, "className", "")) or getattr(c, "children", None) == "Limpar"]
    sete = intervalo.montar(intervalo.valor("7dias"), AGORA, versoes.PADRAO)
    texto = " ".join(_textos(versoes.filtro(sete, (14, 16), Escolha("2026-12-03"))))
    assert "Período 7 dias · 28/11 a 04/12" in texto and "Horário 14h às 16h" in texto and "Dia 03/12" in texto and "Limpar" in texto
    assert "O erro em produção marca o dia inteiro." in texto
    ids = [c.id for c in _componentes(versoes.filtro(sete, (14, 16), Escolha("2026-12-03"))) if isinstance(getattr(c, "id", None), dict)]
    assert {"tipo": versoes.TIRAR, "v": "periodo"} in ids and {"tipo": versoes.TIRAR, "v": "horas"} in ids and {"tipo": versoes.TIRAR, "v": "tudo"} in ids


def test_o_periodo_antes_dos_logs_avisa_do_erro_em_producao() -> None:
    agora = datetime.now(FUSO)
    velho = (agora - timedelta(days=60)).date()
    dados = versoes.ler(intervalo.intervalo(velho, velho + timedelta(days=6)))
    assert versoes.antes_dos_logs(dados.janela, dados.agora)
    assert "guardam só os últimos 30 dias" in " ".join(_textos(versoes.publicacoes(dados, Escolha())))
    assert not versoes.antes_dos_logs(versoes.ler(intervalo.valor("7dias")).janela, agora)


def test_a_regua_conta_publicacoes() -> None:
    texto = " ".join(_textos(regua.miolo(versoes.ID_DAS_HORAS, None, [0] * 14 + [1, 2] + [0] * 8, versoes.PUBLICACAO)))
    assert "Das 14h às 15h · 1 publicação" in texto and "Das 15h às 16h · 2 publicações" in texto
    assert "conversa" not in texto


def test_o_endereco_abre_com_o_filtro() -> None:
    tela = versoes.layout(periodo="7dias", horas="14-16")
    pecas = list(_componentes(tela))
    periodo_guardado = next(c for c in pecas if getattr(c, "id", None) == versoes.ID_DO_PERIODO)
    horas_guardadas = next(c for c in pecas if getattr(c, "id", None) == versoes.ID_DAS_HORAS)
    assert periodo_guardado.data["escolha"] == "7dias" and horas_guardadas.data == "14-16"
    texto = " ".join(_textos(tela))
    assert "PERÍODO E HORÁRIO" in texto and "Horário 14h às 16h" in texto and "Período 7 dias" in texto
    antigo = next(c for c in _componentes(versoes.layout(mes="2026-11")) if getattr(c, "id", None) == versoes.ID_DO_PERIODO)
    assert antigo.data == {"escolha": "mes", "data": None, "mes": "2026-11"}


def test_sem_a_leitura_o_quadro_avisa() -> None:
    dados = versoes.ler()
    falha = dados._replace(do_periodo=dados.do_periodo.__class__(None, Estado.INDISPONIVEL, dados.do_periodo.fonte, dados.agora, "A fonte não respondeu."))
    texto = " ".join(_textos(versoes.publicacoes(falha, Escolha())))
    assert "Não deu para ler o GitHub agora" in texto
    assert "[n] publicações" in versoes.resumo(falha)
