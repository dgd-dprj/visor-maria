"""Tela Conectores de IA: as 15 ferramentas (as 14 do desenho e o guia), as chamadas de cada uma, quem liga e desliga,
o programa da IA e os comandos do plugin."""

from __future__ import annotations

import importlib
import logging
from datetime import datetime, timedelta
from typing import Any

import pytest

from painel import conector_ia, ferramentas_ia, periodo
from painel.dados import fontes
from painel.dados.fontes import fonte_acessos, fonte_chamadas_da_ia
from painel.dados.modelo import FUSO, AcessoNoDia, ChamadaDaIA, ChamadasDaIA, Estado, Leitura

conectores = importlib.import_module("painel.pages.conectores")


def _tela() -> Any:
    return conectores


AGORA = datetime(2026, 12, 3, 18, 0, tzinfo=FUSO)


def _dados(acessos: list[AcessoNoDia] | None, estado: Estado = Estado.OK, escolha: str = "7dias") -> Any:
    tela = _tela()
    lida = Leitura(acessos if estado is Estado.OK else None, estado, fonte_acessos(), AGORA, None if estado is Estado.OK else "sem rede")
    chamadas = Leitura(ChamadasDaIA((), {}), Estado.OK, fonte_chamadas_da_ia(), AGORA)
    return tela.Leituras(AGORA, periodo.montar(escolha, None, AGORA), lida, chamadas, frozenset(), "https://visor.example/mcp", True)


def _componentes(no: Any) -> list[Any]:
    """Todos os componentes da árvore, em ordem."""
    if isinstance(no, (list, tuple)):
        return [c for filho in no for c in _componentes(filho)]
    if not hasattr(no, "children"):
        return []
    return [no, *_componentes(no.children)]


def test_a_tabela_tem_as_14_ferramentas_do_conector() -> None:
    assert list(_tela().NA_TELA) == list(ferramentas_ia.FERRAMENTAS)
    assert len(ferramentas_ia.FERRAMENTAS) == 15  # 14 de dados e o guia do Visor (04/12)


def test_chamadas_por_ferramenta_no_periodo() -> None:
    hoje, velho = AGORA.date(), AGORA.date() - timedelta(days=9)
    acessos = [
        AcessoNoDia(hoje, "ia_chamada", "resumo_do_dia:ok:tecnica:claude-code", 3),
        AcessoNoDia(hoje, "ia_chamada", "resumo_do_dia:recusada_papel:gestao", 2),  # antes do programa no log
        AcessoNoDia(hoje, "ia_chamada", "custos:ok:gestao:claude-ai", 1),
        AcessoNoDia(velho, "ia_chamada", "custos:ok:gestao:claude-ai", 7),  # fora dos 7 dias
        AcessoNoDia(hoje, "ia_recusada", "invalid_token", 4),
        AcessoNoDia(hoje, "tela_aberta", "/conectores", 5),
    ]
    contagem = _tela().chamadas_por_ferramenta(_dados(acessos))
    assert contagem["resumo_do_dia"] == 5
    assert contagem["custos"] == 1
    assert contagem["prazos"] == 0
    assert _tela().chamadas_por_ferramenta(_dados(None, Estado.INDISPONIVEL)) is None


@pytest.mark.parametrize(
    ("escolha", "rotulo"),
    [("7dias", "Chamadas, 7 dias"), ("15dias", "Chamadas, 15 dias"), ("hoje", "Chamadas, hoje"), ("mes", "Chamadas, dezembro")],
)
def test_o_titulo_da_coluna_segue_o_periodo(escolha: str, rotulo: str) -> None:
    assert _tela().rotulo_das_chamadas(periodo.montar(escolha, None, AGORA)) == rotulo


def test_so_a_tecnica_liga_e_desliga(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    tela = _tela()
    chaves = conector_ia.Desligadas()
    monkeypatch.setattr(conector_ia, "desligadas", lambda: chaves)
    monkeypatch.setattr(conector_ia, "papel_de", lambda _email: "gestao")
    assert tela.mudar_chave("custos", False, None) == tela.SO_A_TECNICA
    assert chaves.agora() == frozenset()
    monkeypatch.setattr(conector_ia, "papel_de", lambda _email: "tecnica")
    with caplog.at_level(logging.WARNING):
        assert tela.mudar_chave("custos", False, None) == ""
    assert chaves.agora() == {"custos"}
    assert "visor_acesso evento=ferramenta_desligada detalhe=custos" in caplog.text
    assert tela.mudar_chave("apagar_tudo", False, None) == ""  # nome de fora: nada muda


def test_sem_permissao_de_gravar_avisa_e_nada_muda(monkeypatch: pytest.MonkeyPatch) -> None:
    tela = _tela()

    def recusar(_valor: str) -> None:
        raise PermissionError("AccessDenied")

    chaves = conector_ia.Desligadas(lambda: None, recusar)
    monkeypatch.setattr(conector_ia, "desligadas", lambda: chaves)
    monkeypatch.setattr(conector_ia, "papel_de", lambda _email: "tecnica")
    assert tela.mudar_chave("custos", False, None) == tela.NAO_GRAVOU
    assert chaves.agora() == frozenset()


def test_o_programa_na_tela() -> None:
    tela = _tela()
    assert tela.nome_do_programa("claude-code") == "Claude Code"
    assert tela.nome_do_programa("claude-ai", na_lista=True) == "Claude (Anthropic)"
    assert tela.nome_do_programa("outra-ia") == "Outra ia"  # sem hífen na tela
    assert tela.nome_do_programa("") is None
    assert tela.nome_do_programa(conector_ia.SEM_PROGRAMA) is None


def test_os_comandos_do_plugin() -> None:
    tela = _tela()
    assert tela.comando("windows") == r"git clone https://github.com/dgd-dprj/visor-plugin; .\visor-plugin\install.ps1 -Ia claude"
    assert tela.comando("linux") == "git clone https://github.com/dgd-dprj/visor-plugin && ./visor-plugin/install.sh claude"


def test_so_o_claude_na_tela() -> None:
    """O login do conector só aceita a volta do Claude e do Claude Code; o Codex e o Gemini nunca foram testados (04/12)."""
    tela = _tela()
    texto = str(tela.corpo(_dados([]), tela.Escolha())).lower()
    for outra in ("gpt", "gemini", "codex", "outra ia", "outras ias", "qualquer ia"):
        assert outra not in texto, outra
    assert tela.proxima(tela.Escolha(), {"o": "ia", "v": "gpt"}) == tela.Escolha()


@pytest.mark.parametrize("onde", ["site", "aplicativo"])
def test_no_claude_o_conector_e_o_plugin_pelo_menu(onde: str) -> None:
    tela = _tela()
    endereco = "https://visor.example/mcp"
    plugin = tela._plugin(tela.Escolha(onde=onde), endereco)
    texto = str(plugin)
    for opcao in (*tela.MENU_DO_CLAUDE, *tela.JANELA_DO_MARKETPLACE):
        assert opcao in texto
    assert tela.REPO_CURTO in texto and "Sincronizar" in texto
    # O endereço do conector, com o botão Copiar, para colar em Conectores no Claude.
    copiar = {c.id["k"]: c.value for c in _componentes(plugin) if isinstance(getattr(c, "id", None), dict) and c.id.get("tipo") == tela.COPIAR}
    assert copiar["endereco-conector"] == endereco and copiar["repositorio"] == tela.REPO_CURTO
    assert ("claude.ai" in texto) is (onde == "site")
    assert "claude mcp add" not in texto


def test_no_claude_o_endereco_e_sempre_https() -> None:
    """O Claude se conecta pelos servidores da Anthropic: endereço local não serve (erro visto em 04/12)."""
    tela = _tela()
    publicado = f"{conector_ia.ENDERECO_PUBLICADO}/mcp"
    assert publicado.startswith("https://")
    assert tela.endereco_no_claude("http://127.0.0.1:8050/mcp") == publicado
    assert tela.endereco_no_claude(None) == publicado
    assert tela.endereco_no_claude("https://visor.example/mcp") == "https://visor.example/mcp"
    local = tela._plugin(tela.Escolha(), "http://127.0.0.1:8050/mcp")
    copiar = {c.id["k"]: c.value for c in _componentes(local) if isinstance(getattr(c, "id", None), dict) and c.id.get("tipo") == tela.COPIAR}
    assert copiar["endereco-conector"] == publicado
    assert tela.SO_NESTA_MAQUINA in str(local)
    assert tela.SO_NESTA_MAQUINA not in str(tela._plugin(tela.Escolha(), "https://visor.example/mcp"))
    assert "não o endereço do conector" in str(local)


def test_no_terminal_o_comando_do_conector_e_o_do_plugin() -> None:
    tela = _tela()
    plugin = str(tela._plugin(tela.Escolha(onde="terminal"), "https://visor.example/mcp"))
    assert tela.comando_do_claude_code("https://visor.example/mcp") in plugin
    assert "install.ps1 -Ia claude" in plugin and "Adicionar marketplace" not in plugin
    assert tela.proxima(tela.Escolha(), {"o": "onde", "v": "terminal"}).onde == "terminal"
    assert tela.Escolha.de({"onde": "outro"}).onde == "site"


def test_o_servidor_fica_so_com_o_quadro_verde() -> None:
    tela = _tela()
    servidor = str(tela._servidor(_dados([])._replace(endereco="https://visor.example/mcp")))
    assert "Adicionar conector personalizado" not in servidor and "claude mcp add" not in servidor


def test_a_ia_conectada_sem_data_quando_o_log_ja_perdeu_o_comeco() -> None:
    tela = _tela()
    dados = _dados([])
    antigo = ChamadasDaIA(
        (ChamadaDaIA(AGORA, "custos", "ok", "gestao", "claude-ai"),),
        {"claude-ai": AGORA - timedelta(days=40), "claude-code": AGORA - timedelta(days=1)},
        {"claude-ai": "Pessoa Antiga", "claude-code": "Pessoa Um"},
    )
    dados = dados._replace(chamadas=Leitura(antigo, Estado.OK, fonte_chamadas_da_ia(), AGORA))
    textos = str(tela._ias(dados))
    assert "[dd/mm] às [hh:mm]" in textos  # a do claude-ai: a mais antiga que sobrou no log
    assert "Pessoa Antiga" in textos  # quem fez a chamada mais antiga que sobrou
    assert f"{(AGORA - timedelta(days=1)):%d/%m} às" in textos
    assert "Pessoa Um" in textos


def test_sem_nenhuma_chamada_a_lista_de_ias_avisa() -> None:
    tela = _tela()
    nada = ChamadasDaIA((), {}, {})
    dados = _dados([])._replace(chamadas=Leitura(nada, Estado.OK, fonte_chamadas_da_ia(), AGORA))
    textos = str(tela._ias(dados))
    assert tela.SEM_CHAMADA in textos and "[nome]" not in textos


def test_so_chamadas_antigas_mostram_a_ia_com_o_papel() -> None:
    """Antes de 04/12 o log guardava só o papel: sem nenhuma chamada com pessoa, a IA aparece com ele, nunca [nome]."""
    tela = _tela()
    antigas = ChamadasDaIA(
        (
            ChamadaDaIA(AGORA - timedelta(hours=1), "custos", "ok", "tecnica", fontes.PROGRAMA_DAS_ANTIGAS),
            ChamadaDaIA(AGORA - timedelta(days=1), "resumo_do_dia", "ok", "gestao", fontes.PROGRAMA_DAS_ANTIGAS),
        ),
        {},
    )
    dados = _dados([])._replace(chamadas=Leitura(antigas, Estado.OK, fonte_chamadas_da_ia(), AGORA))
    textos = str(tela._ias(dados))
    assert "Claude (Anthropic)" in textos and "alguém da Gestão" in textos  # quem fez a mais antiga
    assert f"{(AGORA - timedelta(days=1)).astimezone(FUSO):%d/%m} às" in textos
    assert "[nome]" not in textos


def test_o_comando_do_claude_code_usa_a_porta_do_cognito() -> None:
    comando = _tela().comando_do_claude_code("https://visor.example/mcp")
    assert comando == "claude mcp add --transport http --callback-port 47821 --scope user visor https://visor.example/mcp"
    assert "porta_do_claude_code" in open("infra/painel/conector_ia.tf", encoding="utf-8").read()


def test_quem_e_ia_nas_ultimas_chamadas() -> None:
    tela = _tela()
    chamadas = ChamadasDaIA(
        (
            ChamadaDaIA(AGORA, "custos", "ok", "tecnica", "claude-code", "pessoa.um@exemplo.org", "Pessoa Um"),
            # Sem o nome (o login da IA ainda não pedia o profile): o email.
            ChamadaDaIA(AGORA - timedelta(minutes=5), "custos", "ok", "gestao", "claude-ai", "pessoa.dois@exemplo.org"),
            # Uma de antes de o log guardar quem chamou: não aparece (decisão de 04/12).
            ChamadaDaIA(AGORA - timedelta(hours=1), "resumo_do_dia", "ok", "gestao", fontes.PROGRAMA_DAS_ANTIGAS),
        ),
        {},
    )
    dados = _dados([])._replace(chamadas=Leitura(chamadas, Estado.OK, fonte_chamadas_da_ia(), AGORA))
    linhas = tela._ultimas(dados).children[1].children.children[1].children
    textos = [[str(td.children) for td in tr.children] for tr in linhas]
    assert len(textos) == 2
    assert textos[0][2] == "Pessoa Um" and textos[0][3] == "Claude Code"
    assert textos[1][2] == "pessoa.dois@exemplo.org" and textos[1][3] == "Claude"
    assert "[nome]" not in str(textos)


def test_so_chamadas_antigas_aparecem_com_o_papel_e_o_aviso() -> None:
    """Sem nenhuma chamada com pessoa, a tabela mostra as reais de antes de 04/12 com o papel, e não fica vazia."""
    tela = _tela()
    so_antiga = ChamadasDaIA((ChamadaDaIA(AGORA, "resumo_do_dia", "ok", "gestao", fontes.PROGRAMA_DAS_ANTIGAS),), {})
    dados = _dados([])._replace(chamadas=Leitura(so_antiga, Estado.OK, fonte_chamadas_da_ia(), AGORA))
    secao = tela._ultimas(dados)
    linhas = secao.children[1].children.children[1].children
    textos = [[str(td.children) for td in tr.children] for tr in linhas]
    assert len(textos) == 1
    assert textos[0][2] == "alguém da Gestão" and textos[0][3] == "Claude"
    assert tela.SO_ANTIGAS in str(secao) and tela.SEM_CHAMADA not in str(secao)


def test_sem_nenhuma_chamada_a_tabela_avisa() -> None:
    tela = _tela()
    dados = _dados([])._replace(chamadas=Leitura(ChamadasDaIA((), {}), Estado.OK, fonte_chamadas_da_ia(), AGORA))
    secao = str(tela._ultimas(dados))
    assert tela.SEM_CHAMADA in secao and tela.SO_ANTIGAS not in secao


def test_quem_sem_nome() -> None:
    tela = _tela()
    assert tela.quem_sem_nome("gestao") == "alguém da Gestão"
    assert tela.quem_sem_nome("tecnica") == "alguém da Técnica"
    assert tela.quem_sem_nome("") == "alguém da equipe"
