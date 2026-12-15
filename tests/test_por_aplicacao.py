"""A tela Por aplicação (layout novo, etapa 2): os cliques, o recorte e as abas das outras aplicações."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Any

import dash
import pytest
from dash.development.base_component import Component

import painel.app  # noqa: F401  (registra as telas)
from painel.componentes import filtro_de_dia
from painel.dados.modelo import FUSO

TEXTOS_LIDOS = ("aria-label", "title")


def _tela() -> dict[str, Any]:
    return next(p for p in dash.page_registry.values() if p["name"] == "Por aplicação")["layout"].__globals__


def _textos(no: Any) -> Iterator[str]:
    if isinstance(no, str):
        yield no
    elif isinstance(no, (list, tuple)):
        for filho in no:
            yield from _textos(filho)
    elif isinstance(no, Component):
        props = no.to_plotly_json()["props"]
        if type(no).__name__ == "Code":
            return
        for atributo in TEXTOS_LIDOS:
            if isinstance(props.get(atributo), str):
                yield props[atributo]
        yield from _textos(props.get("children"))


def _clique(o: str, v: Any) -> dict[str, Any]:
    return {"tipo": "porapp-clique", "o": o, "v": str(v)}


def test_o_mesmo_clique_tira_o_filtro() -> None:
    t = _tela()
    Escolha, proxima = t["Escolha"], t["proxima"]
    escolha, _ = proxima(Escolha(), _clique("sem", 1), 1)
    assert escolha.sem == 1
    assert proxima(escolha, _clique("sem", 1), 1)[0].sem is None
    escolha, _ = proxima(Escolha(), _clique("motivo", "rg_nao_encontrado"), 1)
    assert escolha.motivo == "rg_nao_encontrado"
    assert proxima(escolha, _clique("tirar", "motivo"), 1)[0].motivo is None
    escolha, _ = proxima(Escolha(), _clique("comparar", "sim"), 1)
    assert escolha.comparar == "sim"
    assert proxima(escolha, _clique("comparar", "sim"), 1)[0].comparar is None


def test_a_hora_fica_na_regua() -> None:
    """Desde 11/12 a hora não é mais da escolha: a barra do "Hora a hora" e a célula do mapa
    mexem na régua, e o mesmo clique tira."""
    t = _tela()
    Escolha, proxima, horas_depois = t["Escolha"], t["proxima"], t["horas_depois"]
    assert horas_depois(None, Escolha(), _clique("hora", 14)) == (True, (14, 15))
    assert horas_depois((14, 15), Escolha(), _clique("hora", 14)) == (True, None)
    assert horas_depois((6, 12), Escolha(), _clique("hora", 14)) == (True, (14, 15))
    # A célula escolhe o dia da semana e a hora juntos; clicar de novo tira os dois.
    escolha, _ = proxima(Escolha(), _clique("celula", "1:10"), 1, None)
    assert escolha.sem == 1
    assert horas_depois(None, Escolha(), _clique("celula", "1:10")) == (True, (10, 11))
    assert proxima(escolha, _clique("celula", "1:10"), 1, (10, 11))[0] == Escolha()
    assert horas_depois((10, 11), escolha, _clique("celula", "1:10")) == (True, None)
    # O x do horário e Limpar tiram a faixa; os outros cliques não mexem nela.
    assert horas_depois((6, 12), Escolha(), _clique("tirar", "horas")) == (True, None)
    assert horas_depois((6, 12), Escolha(), _clique("tirar", "tudo")) == (True, None)
    assert horas_depois((6, 12), Escolha(), _clique("motivo", "parou")) == (False, (6, 12))
    assert horas_depois((6, 12), Escolha(), None) == (False, (6, 12))


def test_limpar_tira_tudo_e_o_dia_e_trocar_de_aplicacao_recomeca() -> None:
    t = _tela()
    Escolha, proxima = t["Escolha"], t["proxima"]
    cheia = Escolha("maria", "pessoa_presa", 2, "parou", "sim")
    assert proxima(cheia, _clique("tirar", "tudo"), 1) == (Escolha("maria"), True)
    assert proxima(cheia, _clique("tirar", "dia"), 1) == (cheia, True)
    assert proxima(cheia, _clique("app", "autoriza"), 1)[0] == Escolha("autoriza")
    # 15/12: a aplicação em breve (Email NUDECON) não abre pelo clique nem pelo que ficou guardado.
    assert proxima(cheia, _clique("app", "email"), 1)[0] == cheia
    assert Escolha.de({"app": "email"}) == Escolha("maria")
    assert proxima(cheia, _clique("app", "nao_existe"), 1)[0] == cheia
    assert Escolha.de(cheia.guardar()) == cheia
    assert Escolha.de({"app": "maria", "hora": 9, "sem": 9, "comparar": "x"}) == Escolha("maria")


def test_o_clique_no_sankey_escolhe_o_motivo_pelo_codigo_ou_pelo_nome() -> None:
    t = _tela()
    Escolha, proxima = t["Escolha"], t["proxima"]
    sankey = {"tipo": "porapp-sankey", "n": "fluxo"}
    pelo_codigo = proxima(Escolha(), sankey, {"points": [{"customdata": "falha_infra_verde"}]})[0]
    assert pelo_codigo.motivo == "falha_infra_verde"
    pelo_nome = proxima(Escolha(), sankey, {"points": [{"label": "RG não encontrado · 294"}]})[0]
    assert pelo_nome.motivo == "rg_nao_encontrado"
    # Uma etapa ou um resultado não é motivo: nada muda.
    assert proxima(Escolha(), sankey, {"points": [{"customdata": "", "label": "Consulta ao Verde · 920"}]})[0] == Escolha()


def test_o_calendario_escolhe_o_dia_e_o_mesmo_clique_tira() -> None:
    """O calendário do canvas é de botões (01/12): cada dia do período escolhe o dia da tela toda."""
    ontem = (datetime.now(FUSO) - timedelta(days=1)).date()
    dia_escolhido = _tela()["dia_escolhido"]
    assert dia_escolhido(None, ontem.isoformat()) == filtro_de_dia.Filtro(ontem).guardar()
    assert dia_escolhido(ontem, ontem.isoformat()) is None
    assert dia_escolhido(None, "2020-01-01") is None  # fora dos 30 dias dos logs
    layout = next(p for p in dash.page_registry.values() if p["name"] == "Por aplicação")["layout"]()
    ids = [c.to_plotly_json()["props"].get("id") for c in _componentes(layout)]
    dias = [i for i in ids if isinstance(i, dict) and i.get("o") == "dia"]
    assert dias, "o calendário não tem botões de dia"


def _componentes(no: Any) -> Iterator[Component]:
    if isinstance(no, (list, tuple)):
        for filho in no:
            yield from _componentes(filho)
    elif isinstance(no, Component):
        yield no
        yield from _componentes(getattr(no, "children", None))


ESCOLHAS: list[tuple[dict[str, Any], tuple[int, int] | None]] = [
    ({}, None),
    ({}, (10, 11)),
    ({}, (18, 24)),
    ({"sem": 1}, None),
    ({"sem": 1}, (10, 11)),
    ({"motivo": "rg_nao_encontrado"}, None),
    ({"motivo": "concluiu"}, (6, 12)),
    ({"motivo": "parou"}, None),
    ({"fluxo": "3df874f2-675a-4c43-9ec7-480f7c702f50"}, None),
    ({"comparar": "sim"}, None),
    ({"comparar": "sim"}, (12, 18)),
]


@pytest.mark.parametrize(
    ("escolha", "faixa"), ESCOLHAS, ids=lambda e: (",".join(e) or "nada") if isinstance(e, dict) else (f"{e[0]}-{e[1]}h" if e else "dia_todo")
)
def test_cada_recorte_monta_a_tela_sem_hifen(escolha: dict[str, Any], faixa: tuple[int, int] | None, cenario: str) -> None:
    t = _tela()
    dados = t["ler"]("30dias", None, None, (datetime.now(FUSO) - timedelta(days=1)).date(), faixa)
    textos = list(_textos(t["corpo"](dados, t["Escolha"](**escolha))))
    assert textos
    assert not [x for x in textos if any(h in x for h in "-‐‑‒–—−")]
    assert not [x for x in textos if "sem dados" in x.lower()]


def test_o_recorte_respeita_a_faixa_da_regua() -> None:
    t = _tela()
    Recorte = t["Recorte"]
    hoje = datetime.now(FUSO).replace(minute=30, second=0, microsecond=0)
    dias = frozenset({hoje.date()})
    assert Recorte(dias, None, (14, 16), None).passa(hoje.replace(hour=14))
    assert Recorte(dias, None, (14, 16), None).passa(hoje.replace(hour=15))
    assert not Recorte(dias, None, (14, 16), None).passa(hoje.replace(hour=16))
    assert Recorte(dias, None, (14, 16), None).passa(hoje.replace(hour=16), com_hora=False)
    assert Recorte(dias, None, None, None).passa(hoje.replace(hour=3))


@pytest.mark.parametrize("app", ["email", "autoriza", "paineis"])
def test_a_outra_aplicacao_mostra_o_lugar_dos_numeros_sem_inventar(app: str) -> None:
    t = _tela()
    dados = t["ler"]("30dias", None, None)
    textos = " ".join(_textos(t["corpo"](dados, t["Escolha"](app))))
    assert "Ainda não conectada ao Visor" in textos
    assert textos.count("[n]") == 4 + 3  # os 4 números e os 3 rótulos do eixo do gráfico vazio
    assert "a ler quando conectar" in textos


def test_a_visao_geral_abre_a_aba_de_cada_aplicacao() -> None:
    geral = next(p for p in dash.page_registry.values() if p["name"] == "Visão geral")["layout"].__globals__
    assert all(geral["_existe"](caminho) for caminho in geral["TELA_DA_APLICACAO"].values())
