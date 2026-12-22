"""Criar novidade à mão (issue #123): o texto passa pelas mesmas regras da IA, entra como rascunho Manual e segue o mesmo fluxo."""

from __future__ import annotations

import base64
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
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32
CAMPOS: dict[str, Any] = {
    "tipo": "mudanca",
    "aplicacao": "Visor",
    "titulo": "Aviso de manutenção da sexta",
    "resumo": "O Visor fica fora do ar por dez minutos na sexta à noite.",
    "onde_fica": "No topo de todas as telas.",
    "passos": "Salve o que estiver fazendo | Termine antes das 22h.\nVolte depois | O Visor volta sozinho.",
    "tela": "/notificacoes",
    "rotulo_do_botao": "Ver as novidades",
    "legenda": "",
    "publico": "todos",
}


@pytest.fixture
def criada(tmp_path: Path) -> Iterator[str]:
    chave = manual.criar(CAMPOS, "p", TELAS, (manual.Print("depois", PNG),), armazenamento.Local(tmp_path / "geradas"))
    yield chave
    with banco.conectar() as c:
        c.execute("delete from visor.novidades where chave = %s", (chave,))
    novidades.esquecer()
    revisao.esquecer_a_lista()


def test_cria_rascunho_manual_com_versao_1_e_evento(criada: str) -> None:
    n = novidades.ler_uma(criada)
    assert n is not None and n.status == "rascunho" and [i.papel for i in n.imagens] == ["depois"]
    assert [e.evento for e in revisao.eventos(criada)] == ["criado_manualmente"]
    assert [(v.numero, v.origem) for v in revisao.versoes(criada)] == [(1, "manual")]
    with banco.conectar() as c:
        assert c.execute("select origem, pr_numero from visor.novidades where chave = %s", (criada,)).fetchone() == ("manual", None)
    assert criada not in {x.chave for x in novidades.ler_do_banco()}  # a equipe não vê rascunho


def test_segue_o_mesmo_fluxo_e_so_publicada_chega_a_equipe(criada: str) -> None:
    revisao.marcar_revisado(criada, "p")
    assert criada not in {x.chave for x in novidades.ler_do_banco()}
    revisao.publicar(criada, "p")
    assert criada in {x.chave for x in novidades.ler_do_banco()}
    assert [e.evento for e in revisao.eventos(criada)] == ["criado_manualmente", "revisado", "publicado"]


def test_a_fila_mostra_a_origem_manual(criada: str) -> None:
    linha = next(x for x in revisao.fila("rascunho") if x.chave == criada)
    assert linha.origem == "manual" and linha.pr_numero is None
    tela = next(p for p in dash.page_registry.values() if p["path"] == "/novidades-para-revisar")["layout"].__globals__
    assert "Manual" in str(tela["_origem"](linha))


@pytest.mark.parametrize(
    ("campo", "valor", "motivo"),
    [
        ("resumo", "Escreva para ana@exemplo.org", "email"),
        ("titulo", "Aviso do e-mail novo", "hífen"),
        ("passos", "Só um passo | descrição", "passos"),
        ("titulo", "x" * 61, "60"),
        ("tela", "/nao-existe", "tela"),
    ],
)
def test_texto_recusado_nao_e_salvo(campo: str, valor: str, motivo: str) -> None:
    with pytest.raises(manual.Recusada, match=motivo):
        manual.criar({**CAMPOS, campo: valor}, "p", TELAS)
    with banco.conectar() as c:
        assert c.execute("select count(*) from visor.novidades where origem = 'manual'").fetchone() == (0,)


@pytest.mark.parametrize(
    "prints", [(manual.Print("depois", b"nao e png"),), (manual.Print("antes", PNG),), (manual.Print("depois", PNG + b"0" * (5 * 1024 * 1024)),)]
)
def test_print_invalido_e_recusado(prints: tuple[manual.Print, ...], tmp_path: Path) -> None:
    with pytest.raises(manual.Recusada):
        manual.criar(CAMPOS, "p", TELAS, prints, armazenamento.Local(tmp_path))


def test_o_print_vai_para_o_armazenamento_com_nome_uuid(criada: str, tmp_path: Path) -> None:
    n = novidades.ler_uma(criada)
    assert n is not None
    assert armazenamento.NOME_DA_IMAGEM.match(n.imagens[0].arquivo.rsplit("/", 1)[-1])
    assert next((tmp_path / "geradas").iterdir()).read_bytes() == PNG


def _valores_da_pagina() -> tuple[Any, ...]:
    return (*(v for k, v in CAMPOS.items() if k != "publico"), [])


def _pagina() -> Any:
    return next(p for p in dash.page_registry.values() if p["path"] == "/novidades-para-revisar/nova")["layout"].__globals__


def test_a_fila_tem_o_botao_so_para_a_administracao(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = next(p for p in dash.page_registry.values() if p["path"] == "/novidades-para-revisar")["layout"].__globals__
    assert "+ Nova novidade" in str(tela["layout"]())
    monkeypatch.setitem(tela, "quem_ve", lambda: QuemVe(False, "a@b", None))
    assert "+ Nova novidade" not in str(tela["layout"]())


def test_quem_nao_e_administracao_nao_ve_o_formulario(monkeypatch: pytest.MonkeyPatch) -> None:
    pagina = _pagina()
    assert "Salvar como rascunho" in str(pagina["layout"]())
    monkeypatch.setitem(pagina, "quem_ve", lambda: QuemVe(False, "a@b", None))
    assert "Salvar como rascunho" not in str(pagina["layout"]())
    aviso, destino = pagina["salvar"](1, None, None, [], *_valores_da_pagina())
    assert "administração" in aviso and destino is dash.no_update


def test_salvar_pelo_formulario_abre_a_revisao_e_recusa_com_o_motivo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pagina = _pagina()
    monkeypatch.setattr(armazenamento, "PASTA_LOCAL", tmp_path)
    monkeypatch.setattr(armazenamento, "do_ambiente", lambda pasta=None: armazenamento.Local(tmp_path))
    valores: tuple[Any, ...] = (
        CAMPOS["tipo"],
        CAMPOS["aplicacao"],
        CAMPOS["titulo"],
        CAMPOS["resumo"],
        CAMPOS["onde_fica"],
        CAMPOS["passos"],
        CAMPOS["tela"],
        CAMPOS["rotulo_do_botao"],
        CAMPOS["legenda"],
        [],  # o checkbox Apenas administração, desmarcado
    )
    contents = "data:image/png;base64," + base64.b64encode(PNG).decode()
    aviso, destino = pagina["salvar"](1, contents, None, [], *valores)
    assert "fictícios" in aviso and destino is dash.no_update  # print sem a confirmação
    aviso, destino = pagina["salvar"](1, contents, None, ["ok"], *valores)
    try:
        assert aviso == "" and destino.endswith("/revisao")
    finally:
        with banco.conectar() as c:
            c.execute("delete from visor.novidades where origem = 'manual'")
        novidades.esquecer()
    ruim = (*valores[:3], "Escreva para ana@exemplo.org", *valores[4:])
    aviso, destino = pagina["salvar"](1, None, None, [], *ruim)
    assert aviso.startswith("Não salvei") and "email" in aviso


def test_a_previa_aparece_conforme_se_escreve() -> None:
    pagina = _pagina()
    assert "aparece conforme" in str(pagina["desenhar_previa"](*([None] * 10)))
    assert CAMPOS["titulo"] in str(pagina["desenhar_previa"](*_valores_da_pagina()))
