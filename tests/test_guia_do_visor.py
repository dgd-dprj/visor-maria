"""O guia do Visor (04/12): toda tela do menu tem o seu, o texto segue as regras das telas, e a
ferramenta guia_do_visor devolve só até o nível pedido."""

from __future__ import annotations

import dataclasses
from typing import Any

import dash
import pytest

from painel import conector_ia, ferramentas_ia, guia
from painel.componentes.menu import TELAS as TELAS_DO_MENU
from painel.guia.modelo import Quadro, Tela

HIFENS = "-‐‑‒–—−"
# Os campos técnicos podem citar nomes com hífen (maria-langgraph-pp, verificar-token-verde.yml).
TECNICOS = {"de_onde", "por_dentro", "codigo", "tecnico", "chave"}


def _textos_simples(obj: Any) -> list[tuple[str, str]]:
    """(campo, texto) de todos os campos simples de uma tela, quadro, tarefa, pergunta ou termo."""
    saida: list[tuple[str, str]] = []
    for campo in dataclasses.fields(obj):
        if campo.name in TECNICOS:
            continue
        valor = getattr(obj, campo.name)
        valores = valor if isinstance(valor, tuple) else (valor,)
        for v in valores:
            if isinstance(v, str):
                saida.append((campo.name, v))
            elif dataclasses.is_dataclass(v):
                saida += _textos_simples(v)
    return saida


def _caminhos() -> dict[str, str]:
    return {p["name"]: p.get("path_template") or p["relative_path"] for p in dash.page_registry.values()}


def test_toda_tela_do_menu_tem_guia() -> None:
    caminhos = _caminhos()
    com_guia = {t.chave for t in guia.TELAS}
    faltam = [nome for nome, _, _ in TELAS_DO_MENU if caminhos.get(nome) not in com_guia]
    assert not faltam, f"tela sem guia: {faltam}"
    assert "/fluxos/historico" in com_guia or any(t.chave.endswith("historico") for t in guia.TELAS)


def test_cada_guia_aponta_para_uma_tela_que_existe() -> None:
    caminhos = set(_caminhos().values()) | {"/gestao"}
    for t in guia.TELAS:
        assert t.chave in caminhos or t.chave.rstrip("/") in {c.split("/<")[0] for c in caminhos}, t.chave
    assert len({t.chave for t in guia.TELAS}) == len(guia.TELAS), "tela com dois guias"


@pytest.mark.parametrize("tela", guia.TELAS, ids=lambda t: t.nome)
def test_o_guia_de_cada_tela_esta_completo_e_segue_as_regras(tela: Tela) -> None:
    assert tela.quadros, "sem quadros"
    assert len(tela.tarefas) >= 2 and len(tela.perguntas) >= 3, "poucas tarefas ou perguntas"
    assert len(tela.em_uma_frase.split()) <= 30, "em_uma_frase longa"
    for campo, texto in _textos_simples(tela):
        assert texto.strip(), f"{campo} vazio"
        assert not any(h in texto for h in HIFENS), f"hífen em {campo}: {texto!r}"
        baixo = texto.lower()
        assert "e-mail" not in baixo and "para pessoa" not in baixo, f"{campo}: {texto!r}"
    faltam = [k for k in tela.termos if k not in guia.TERMOS]
    assert not faltam, f"termos sem definição: {faltam}"


def test_os_termos_seguem_as_regras() -> None:
    for chave, termo in guia.TERMOS.items():
        assert chave == guia.normal(chave).replace(" ", "_"), chave
        for campo, texto in _textos_simples(termo):
            assert not any(h in texto for h in HIFENS), f"hífen em {chave}.{campo}: {texto!r}"


def test_como_navegar_e_perguntas_gerais() -> None:
    assert len(guia.COMO_NAVEGAR) >= 4 and len(guia.GERAL) >= 4
    for item in (*guia.COMO_NAVEGAR, *guia.GERAL):
        for campo, texto in _textos_simples(item):
            assert not any(h in texto for h in HIFENS), f"hífen em {campo}: {texto!r}"


@pytest.mark.parametrize(
    ("pedida", "nome"),
    [
        ("fluxos", "Fluxos"),
        ("/fluxos", "Fluxos"),
        ("Credenciais e prazos", "Credenciais e prazos"),
        ("CUSTOS", "Custos"),
        ("infra", "Sistema"),
        ("/", "Todas as aplicações"),
        ("/gestao/maria", "Página da aplicação"),
        ("/fluxos?dia=2026-12-01", "Fluxos"),
        ("Notificações", "Notificações"),
        ("/alertas", "Notificações"),
    ],
)
def test_achar_a_tela_pelo_nome_endereco_ou_apelido(pedida: str, nome: str) -> None:
    achada = guia.achar_tela(pedida)
    assert achada is not None and achada.nome == nome


def test_tela_que_nao_existe() -> None:
    assert guia.achar_tela("tela que não existe") is None
    # "ia" (o Observatório) não acha por pedaço de palavra: "dia" não é "ia".
    assert guia.achar_tela("Relatório do dia") is None
    observatorio = guia.achar_tela("/ia")
    assert observatorio is not None and observatorio.nome == "Observatório da IA"
    with pytest.raises(ferramentas_ia.ArgumentoInvalido, match="Fluxos"):
        ferramentas_ia.guia_do_visor(ferramentas_ia.PedidoDoGuia("tela que não existe", "simples", None))


def _quadros(nivel: str) -> list[dict[str, Any]]:
    saida = ferramentas_ia.guia_do_visor(ferramentas_ia.PedidoDoGuia("Sistema", nivel, None))
    quadros: list[dict[str, Any]] = saida["quadros"]
    return quadros


def test_cada_nivel_devolve_so_ate_ele() -> None:
    simples, estagiario, senior = (_quadros(n) for n in guia.NIVEIS)
    assert not any("de_onde_vem" in q or "por_dentro" in q for q in simples)
    assert any("de_onde_vem" in q for q in estagiario) and not any("por_dentro" in q for q in estagiario)
    assert any("por_dentro" in q for q in senior)
    sistema = guia.achar_tela("Sistema")
    assert sistema is not None
    assert "codigo" not in guia.tela_no_nivel(sistema, "estagiario")
    assert sistema.codigo == "" or "codigo" in guia.tela_no_nivel(sistema, "senior")


def test_sem_tela_vem_o_mapa_e_com_termo_o_glossario() -> None:
    mapa = ferramentas_ia.guia_do_visor(ferramentas_ia.PedidoDoGuia(None, "simples", None))
    assert len(mapa["telas"]) == len(guia.TELAS) and mapa["como_navegar"] and mapa["perguntas_gerais"]
    assert mapa["como_explicar"] == guia.COMO_EXPLICAR
    termo = ferramentas_ia.guia_do_visor(ferramentas_ia.PedidoDoGuia(None, "simples", "atendimento humano"))
    assert termo["glossario"][0]["o_que_e"] and "por_dentro" not in termo["glossario"][0]
    desconhecido = ferramentas_ia.guia_do_visor(ferramentas_ia.PedidoDoGuia(None, "simples", "palavra inexistente"))
    assert "não está no glossário" in desconhecido["glossario"]


@pytest.mark.parametrize(
    ("argumentos", "erro"),
    [({"nivel": "doutor"}, "nivel"), ({"tela": 3}, "texto"), ({"periodo": "hoje"}, "desconhecido"), ([], "objeto")],
)
def test_argumentos_do_guia(argumentos: Any, erro: str) -> None:
    with pytest.raises(ferramentas_ia.ArgumentoInvalido, match=erro):
        ferramentas_ia.pedido_do_guia(argumentos, "hoje")


def test_o_conector_lista_o_guia_com_os_argumentos_dele_e_a_gestao_chama() -> None:
    lista = {f["name"]: f for f in conector_ia.lista_de_ferramentas()}
    esquema = lista["guia_do_visor"]["inputSchema"]
    assert set(esquema["properties"]) == {"tela", "nivel", "termo"}
    assert "periodo" in lista["resumo_do_dia"]["inputSchema"]["properties"]
    assert "Só lê o texto do guia" in lista["guia_do_visor"]["description"]
    gestao = conector_ia.Quem("gestao@example.org", ferramentas_ia.GESTAO)
    resultado, como = conector_ia.chamar("guia_do_visor", {"tela": "Custos", "nivel": "simples"}, gestao, conector_ia.Limite())
    assert como == "ok" and not resultado["isError"]
    assert "Custos" in resultado["content"][0]["text"]


def test_quadro_tem_os_campos_do_modelo() -> None:
    assert {f.name for f in dataclasses.fields(Quadro)} == {"nome", "mostra", "como_ler", "de_onde", "por_dentro"}
