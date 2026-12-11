"""A régua de horas e a Desempenho com o filtro novo (etapa 3 dos filtros, 11/12)."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator
from datetime import date, datetime
from typing import Any

import dash
from dash.development.base_component import Component

import painel.app  # noqa: F401  (registra as telas)
from painel.componentes import conversas, regua
from painel.dados.modelo import FUSO, ContagemNaHora, HoraDoFluxo, MariaPorHora

FLUXO = "3df874f2-675a-4c43-9ec7-480f7c702f50"


def _hora(dia: int, h: int, n: int = 1) -> HoraDoFluxo:
    return HoraDoFluxo(datetime(2026, 12, dia, h, tzinfo=FUSO), FLUXO, n, n, 0, 0, 0)


def _tela() -> dict[str, Any]:
    return next(p for p in dash.page_registry.values() if p["name"] == "Desempenho do atendimento")["layout"].__globals__


def _textos(no: Any) -> Iterator[str]:
    if isinstance(no, str):
        yield no
    elif isinstance(no, (list, tuple)):
        for filho in no:
            yield from _textos(filho)
    elif isinstance(no, Component):
        yield from _textos(no.to_plotly_json()["props"].get("children"))


def _classes(no: Any) -> Iterator[str]:
    if isinstance(no, (list, tuple)):
        for filho in no:
            yield from _classes(filho)
    elif isinstance(no, Component):
        props = no.to_plotly_json()["props"]
        if isinstance(props.get("className"), str):
            yield props["className"]
        yield from _classes(props.get("children"))


def test_a_faixa_vem_do_texto_e_o_dia_todo_e_none() -> None:
    assert conversas.faixa_de_horas("14-16") == (14, 16)
    assert conversas.faixa_de_horas("18-24") == (18, 24)
    for invalido in ("0-24", "16-14", "5-5", "-1-3", "x", "", None, 14):
        assert conversas.faixa_de_horas(invalido) is None
    assert conversas.escrever_faixa((14, 16)) == "das 14h às 16h"
    assert regua.rotulo(None) == "Dia todo" and regua.rotulo((9, 10)) == "9h às 10h"
    assert regua.valor((14, 16)) == "14-16" and regua.valor(None) is None


def test_so_nas_horas_corta_conversas_motivos_e_verde() -> None:
    valor = MariaPorHora(
        (_hora(10, 13), _hora(10, 14), _hora(10, 15), _hora(11, 16)),
        (
            ContagemNaHora(datetime(2026, 12, 10, 14, tzinfo=FUSO), "rg_nao_encontrado", 2, FLUXO),
            ContagemNaHora(datetime(2026, 12, 10, 9, tzinfo=FUSO), "x", 1, FLUXO),
        ),
        (ContagemNaHora(datetime(2026, 12, 10, 15, tzinfo=FUSO), "aceitas", 3),),
    )
    so = conversas.so_nas_horas(valor, (14, 16))
    assert [h.hora.hour for h in so.fluxos] == [14, 15]
    assert [c.chave for c in so.motivos] == ["rg_nao_encontrado"]
    assert len(so.verde) == 1
    assert conversas.so_nas_horas(valor, None) is valor


def test_o_volume_soma_cada_hora_nos_dias_do_recorte() -> None:
    valor = MariaPorHora((_hora(10, 14, 2), _hora(11, 14, 3), _hora(11, 20, 1), _hora(1, 14, 9)), (), ())
    volume = conversas.por_hora_do_dia(valor, FLUXO, [date(2026, 12, 10), date(2026, 12, 11)])
    assert len(volume) == 24 and volume[14] == 5 and volume[20] == 1 and sum(volume) == 6
    assert sum(conversas.por_hora_do_dia(valor, "outro fluxo", [date(2026, 12, 10)])) == 0


def test_a_regua_marca_a_faixa_e_o_atalho() -> None:
    miolo = regua.miolo("r", (14, 16), [0] * 24)
    classes = list(_classes(miolo))
    assert sum("na-faixa" in c for c in classes) == 2
    assert any("ponta-inicio" in c for c in classes) and any("ponta-fim" in c for c in classes)
    assert not any("regua-atalho ativo" in c for c in classes)
    assert any("regua-atalho ativo" in c for c in _classes(regua.miolo("r", (12, 18), [1] * 24)))
    assert any("regua-atalho ativo" in c for c in _classes(regua.miolo("r", None, [1] * 24)))


def test_desempenho_comparar_e_tirar_o_periodo_e_as_horas() -> None:
    t = _tela()
    Escolha, proxima = t["Escolha"], t["proxima"]
    ligado, _ = proxima(Escolha(), {"o": "comparar", "v": "sim"})
    assert ligado.comparar == "sim"
    assert proxima(ligado, {"o": "comparar", "v": "sim"})[0].comparar is None
    assert proxima(ligado, {"o": "tirar", "v": "tudo"})[0].comparar is None
    for qual in ("periodo", "horas"):
        assert proxima(ligado, {"o": "tirar", "v": qual}) == (ligado, False)


def test_desempenho_com_horas_e_comparar_monta_a_tela(cenario: str) -> None:
    t = _tela()
    dados = t["ler"]("7dias", None, None, None, (14, 16))
    texto = " ".join(_textos(t["corpo"](dados, t["Escolha"](comparar="sim"))))
    # Sem a leitura das conversas (vazio ou falha) a tela mostra menos quadros, e nenhum filtro.
    if cenario not in ("vazio", "falha"):
        assert "Horário 14h às 16h" in texto
        assert "Período 7 dias" in texto
        assert "Comparando com" in texto
    # O endereço com ?horas= abre a tela já filtrada.
    pagina = t["layout"](periodo="7dias", horas="14-16")
    assert "14h às 16h" in " ".join(_textos(pagina))


def _nos(no: Any) -> Iterator[Component]:
    if isinstance(no, (list, tuple)):
        for filho in no:
            yield from _nos(filho)
    elif isinstance(no, Component):
        yield no
        yield from _nos(getattr(no, "children", None))


CARTAO = re.compile(r"(CONCLUÍDAS NA MARIA|ATENDIMENTO HUMANO|PARARAM NO MEIO): ([\d.]+), de ([\d.]+) conversas")


def _cartoes(t: dict[str, Any], escolha: str, data: str | None, faixa: tuple[int, int] | None) -> dict[str, int]:
    """Os números dos cartões de concluídas, atendimento humano e paradas, pelo aria-label."""
    dados = t["ler"](escolha, data, None, None, faixa)
    r: dict[str, int] = {}
    for no in _nos(t["corpo"](dados, t["Escolha"]())):
        m = CARTAO.match(no.to_plotly_json()["props"].get("aria-label") or "")
        if m:
            r[m.group(1)] = int(m.group(2).replace(".", ""))
            r["conversas"] = int(m.group(3).replace(".", ""))
    return r


def test_periodo_e_horas_sincronizados_as_partes_somam_o_todo(cenario: str) -> None:
    """Sincronia período x horas (11/12): em cada período, madrugada + manhã + tarde + noite e as 24
    horas uma a uma dão o dia todo, e as barras da régua somam as conversas do dia todo."""
    if cenario in ("vazio", "falha"):
        return
    t = _tela()
    for escolha, data in (("hoje", None), ("7dias", None), ("30dias", None), ("intervalo", "2026-11-28/2026-12-03")):
        todo = _cartoes(t, escolha, data, None)
        assert todo
        for partes in ([(0, 6), (6, 12), (12, 18), (18, 24)], [(h, h + 1) for h in range(24)]):
            soma: Counter[str] = Counter()
            for faixa in partes:
                soma.update(_cartoes(t, escolha, data, faixa))
            assert dict(soma) == todo, (escolha, partes[0])
        dados = t["ler"](escolha, data, None)
        assert sum(t["_volume"](dados, t["Escolha"]())) == todo["conversas"]


def test_cartoes_de_um_dia_com_faixa_que_hoje_ainda_nao_chegou() -> None:
    """Item 2 da sincronia (11/12): Noite às 15h olha ontem; com só hoje no recorte, diz que não chegou."""
    ultimo_dia = _tela()["ultimo_dia"]
    agora = datetime(2026, 12, 11, 15, 10, tzinfo=FUSO)
    hoje, ontem = date(2026, 12, 11), date(2026, 12, 10)
    sete = [date(2026, 12, 5 + k) for k in range(7)]
    assert ultimo_dia(sete, agora, (18, 24)) == (ontem, False)
    assert ultimo_dia(sete, agora, (14, 16)) == (hoje, False)  # já começou: hoje, mesmo pela metade
    assert ultimo_dia(sete, agora, (15, 16)) == (hoje, False)
    assert ultimo_dia(sete, agora, None) == (hoje, False)
    assert ultimo_dia([hoje], agora, (18, 24)) == (hoje, True)
    assert ultimo_dia([ontem], agora, (18, 24)) == (ontem, False)
