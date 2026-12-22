"""Quem vê a novidade (issue #138): para todos ou só a administração."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import dash
import pytest

from painel import novidades
from painel.componentes.administracao import QuemVe
from painel.dados import banco
from painel.novidades_ia import armazenamento, manual, revisao

TELAS = ("/notificacoes", "/custos")
CAMPOS: dict[str, Any] = {
    "tipo": "mudanca", "aplicacao": "Visor", "titulo": "Aviso só para a administração", "resumo": "Um aviso que a equipe não precisa ler.",
    "onde_fica": "Na fila de revisão.", "passos": "Abra a fila | Clique no menu.\nLeia | Veja o aviso.", "tela": "/notificacoes",
    "rotulo_do_botao": "Ver", "legenda": "", "publico": "administracao",
}  # fmt: skip


def _notificacoes() -> Any:
    return next(p for p in dash.page_registry.values() if p["path"] == "/notificacoes")["layout"].__globals__


@pytest.fixture
def so_adm(tmp_path: Path) -> Iterator[str]:
    chave = manual.criar(CAMPOS, "p", TELAS, (), armazenamento.Local(tmp_path))
    revisao.marcar_revisado(chave, "p")
    revisao.publicar(chave, "p")
    yield chave
    with banco.conectar() as c:
        c.execute("delete from visor.novidades where chave = %s", (chave,))
    novidades.esquecer()
    revisao.esquecer_a_lista()


def test_a_novidade_vem_para_todos_por_padrao_e_a_manual_guarda_o_publico(so_adm: str) -> None:
    n = novidades.ler_uma(so_adm)
    assert n is not None and n.publico == "administracao" and n.so_administracao and n.nome_do_publico == "Administração"
    assert all(x.publico == "todos" for x in novidades.todas() if x.chave != so_adm)


def test_publico_invalido_e_recusado(tmp_path: Path) -> None:
    with pytest.raises(manual.Recusada, match="público"):
        manual.criar({**CAMPOS, "publico": "ninguem"}, "p", TELAS, (), armazenamento.Local(tmp_path))


def test_a_administracao_ve_e_a_equipe_nao(so_adm: str, monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _notificacoes()
    assert so_adm in {n.chave for n in tela["_todas"]()}
    monkeypatch.setitem(tela, "quem_ve", lambda: QuemVe(False, "a@b", None))
    assert so_adm not in {n.chave for n in tela["_todas"]()}
    assert "Novidade não encontrada" in str(tela["layout_da_novidade"](so_adm))  # nem pelo endereço


def test_a_lista_marca_e_agrupa_por_publico(so_adm: str) -> None:
    tela = _notificacoes()
    n = next(x for x in tela["_todas"]() if x.chave == so_adm)
    assert "Administração" in str(tela["_tag_do_publico"](n))
    assert tela["nome_do_grupo"](n, "publico") == "Administração"
    assert tela["_tag_do_publico"](next(x for x in tela["_todas"]() if not x.so_administracao)) is None


def test_o_sino_nao_traz_a_tag_de_administracao(so_adm: str) -> None:
    from painel.notificacoes import Marcas

    tela = _notificacoes()
    texto = str(tela["lista_do_sino"](Marcas()))
    assert "nov-tag-adm" not in texto and "Aviso só para a administração" in texto


def test_mudar_o_publico_na_revisao(tmp_path: Path) -> None:
    chave = manual.criar({**CAMPOS, "publico": "todos"}, "p", TELAS, (), armazenamento.Local(tmp_path))
    try:
        revisao.mudar_publico(chave, "administracao", "p")
        n = novidades.ler_uma(chave)
        assert n is not None and n.publico == "administracao" and n.status == "rascunho"  # não pede nova revisão
        revisao.mudar_publico(chave, "administracao", "p")  # igual: nada acontece
        assert [e.evento for e in revisao.eventos(chave)] == ["criado_manualmente", "editado"]
        revisao.mudar_publico(chave, "todos", "p")
        n = novidades.ler_uma(chave)
        assert n is not None and n.publico == "todos"
        with pytest.raises(revisao.Recusado, match="público"):
            revisao.mudar_publico(chave, "x", "p")
        with pytest.raises(revisao.Recusado, match="não encontrada"):
            revisao.mudar_publico("nao-existe", "todos", "p")
    finally:
        with banco.conectar() as c:
            c.execute("delete from visor.novidades where chave = %s", (chave,))
        novidades.esquecer()


def test_o_checkbox_da_revisao_marca_e_desmarca(tmp_path: Path) -> None:
    from painel.novidades_ia import tela_de_revisao

    chave = manual.criar({**CAMPOS, "publico": "todos"}, "p", TELAS, (), armazenamento.Local(tmp_path))
    try:
        n = novidades.ler_uma(chave)
        assert n is not None
        painel = str(tela_de_revisao.painel_de_revisao(n))
        assert "Administração (a equipe não vê esta novidade)" in painel and "value=['adm']" not in painel
        revisao.mudar_publico(chave, "administracao", "p")
        n = novidades.ler_uma(chave)
        assert n is not None and "value=['adm']" in str(tela_de_revisao.painel_de_revisao(n))
    finally:
        with banco.conectar() as c:
            c.execute("delete from visor.novidades where chave = %s", (chave,))
        novidades.esquecer()
