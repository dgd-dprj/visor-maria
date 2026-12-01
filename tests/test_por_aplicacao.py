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
    escolha, _ = proxima(Escolha(), _clique("hora", 14), 1)
    assert escolha.hora == 14
    assert proxima(escolha, _clique("hora", 14), 1)[0].hora is None
    escolha, _ = proxima(Escolha(), _clique("celula", "1:10"), 1)
    assert (escolha.sem, escolha.hora) == (1, 10)
    assert proxima(escolha, _clique("celula", "1:10"), 1)[0] == Escolha()
    escolha, _ = proxima(Escolha(), _clique("motivo", "rg_nao_encontrado"), 1)
    assert escolha.motivo == "rg_nao_encontrado"
    assert proxima(escolha, _clique("tirar", "motivo"), 1)[0].motivo is None


def test_limpar_tira_tudo_e_o_dia_e_trocar_de_aplicacao_recomeca() -> None:
    t = _tela()
    Escolha, proxima = t["Escolha"], t["proxima"]
    cheia = Escolha("maria", "pessoa_presa", 9, 2, "parou")
    assert proxima(cheia, _clique("tirar", "tudo"), 1) == (Escolha("maria"), True)
    assert proxima(cheia, _clique("tirar", "dia"), 1) == (cheia, True)
    assert proxima(cheia, _clique("app", "email"), 1)[0] == Escolha("email")
    assert proxima(cheia, _clique("app", "nao_existe"), 1)[0] == cheia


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


ESCOLHAS = [
    {},
    {"hora": 10},
    {"sem": 1},
    {"sem": 1, "hora": 10},
    {"motivo": "rg_nao_encontrado"},
    {"motivo": "concluiu"},
    {"motivo": "parou"},
    {"fluxo": "3df874f2-675a-4c43-9ec7-480f7c702f50"},
]


@pytest.mark.parametrize("escolha", ESCOLHAS, ids=lambda e: ",".join(e) or "nada")
def test_cada_recorte_monta_a_tela_sem_hifen(escolha: dict[str, Any], cenario: str) -> None:
    t = _tela()
    dados = t["ler"]("30dias", None, None, (datetime.now(FUSO) - timedelta(days=1)).date())
    textos = list(_textos(t["corpo"](dados, t["Escolha"](**escolha))))
    assert textos
    assert not [x for x in textos if any(h in x for h in "-‐‑‒–—−")]
    assert not [x for x in textos if "sem dados" in x.lower()]


@pytest.mark.parametrize("app", ["email", "autoriza", "paineis", "coilab"])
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
