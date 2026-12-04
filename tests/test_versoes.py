"""A tela Versões e publicações, como no desenho de 04/12 (Publicacoes.dc.html), com os pedidos da Nicole."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime
from typing import Any

from dash.development.base_component import Component

import painel.app  # noqa: F401  (registra as telas)
from painel.dados.modelo import FUSO, Estado, VersaoNoAmbiente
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
    return [versoes.acima(dados, escolha), versoes.publicacoes(dados, escolha), versoes.direita(dados)]


def test_o_titulo_perde_o_emoji_e_o_hifen() -> None:
    assert versoes.limpar(":rocket: release: staging → main (produção), versão de 13/11") == "release: staging → main (produção), versão de 13/11"
    assert "-" not in versoes.limpar(":sparkles: feat: multi-formato")


def test_a_tela_nao_tem_hifen_nem_sem_dados(cenario: str) -> None:
    dados = versoes.ler()
    for escolha in (Escolha(), Escolha(dados.hoje.replace(day=1).isoformat())):
        textos = list(_textos(_tudo(dados, escolha)))
        assert not [x for x in textos if any(h in x for h in HIFENS)]
        assert not [x for x in textos if "sem dados" in x.lower()]


def test_clicar_num_dia_mostra_so_ele_e_de_novo_volta_ao_mes() -> None:
    dados = versoes.ler()
    lista = dados.do_mes.valor or []
    assert lista, "o simulado tem publicações no mês"
    dia = lista[-1].quando.astimezone(FUSO).date()
    escolha = versoes.proxima(Escolha(), {"o": "dia", "v": dia.isoformat()})
    assert escolha.data == dia
    so_o_dia = " ".join(_textos(versoes.publicacoes(dados, escolha)))
    assert f"Só o dia {dia:%d/%m}" in so_o_dia
    assert sum(1 for p in lista if p.quando.astimezone(FUSO).date() == dia) == so_o_dia.count("#")
    assert versoes.proxima(escolha, {"o": "dia", "v": dia.isoformat()}) == Escolha()
    assert versoes.proxima(escolha, {"o": "tirar", "v": "dia"}) == Escolha()
    assert "FILTRO DOS GRÁFICOS" in " ".join(_textos(versoes.acima(dados, escolha)))
    assert "FILTRO DOS GRÁFICOS" not in " ".join(_textos(versoes.acima(dados, Escolha())))


def test_o_mes_mostra_as_5_mais_recentes() -> None:
    dados = versoes.ler()
    lista = dados.do_mes.valor or []
    texto = " ".join(_textos(versoes.publicacoes(dados, Escolha())))
    if len(lista) > versoes.NA_LISTA:
        assert f"As {versoes.NA_LISTA} mais recentes do mês. As outras {len(lista) - versoes.NA_LISTA} estão no histórico completo." in texto
    assert texto.count("#") == min(len(lista), versoes.NA_LISTA)


def test_a_ultima_publicacao_diz_o_projeto_sem_hora_nem_numero() -> None:
    """Pedido de 04/12: "Aqui tem que dizer qual projeto está em produção" e "tira" a hora e o número."""
    dados = versoes.ler()
    cartao = versoes._cartoes(dados).children[0]
    sub = next(c for c in cartao.children if "ver-kpi-sub" in c.className)
    texto = " ".join(_textos(sub, com_codigo=True))
    assert "Maria (" in texto and "dgd-dprj/maria-langgraph-pp" in texto
    assert "às" not in texto and not any(f"#{p.numero}" in texto for p in dados.do_mes.valor or [])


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


def test_o_mes_do_calendario() -> None:
    assert versoes.mes_de(None, AGORA) == date(2026, 12, 1)
    assert versoes.mes_de("2026-09", AGORA) == date(2026, 9, 1)
    assert versoes.mes_de("2027-01", AGORA) == date(2026, 12, 1)


def test_sem_a_leitura_o_quadro_avisa() -> None:
    dados = versoes.ler()
    falha = dados._replace(do_mes=dados.do_mes.__class__(None, Estado.INDISPONIVEL, dados.do_mes.fonte, dados.agora, "A fonte não respondeu."))
    texto = " ".join(_textos(versoes.publicacoes(falha, Escolha())))
    assert "Não deu para ler o GitHub agora" in texto
    assert "[n] publicações" in versoes.resumo_do_mes(falha)
