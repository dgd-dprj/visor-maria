"""A tela Skills: o que a fonte real lê do GitHub e dos logs, as contas de uso de cada
módulo, o filtro por grupo, tipo e situação, e a tela seguindo o canvas."""

from __future__ import annotations

import base64
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from painel import periodo
from painel.dados.cache import CacheEmDisco
from painel.dados.modelo import (
    FUSO,
    Ambiente,
    ContagemNaHora,
    Estado,
    FerramentaDeDesenvolvimento,
    Fonte,
    HoraDoFluxo,
    Leitura,
    MariaPorHora,
    ModulosDaMaria,
    UsoDaIntegracaoNoDia,
)
from painel.dados.real import FonteReal, descricao_da_ferramenta, ferramenta_do_caminho, modulos_da_arvore
from painel.pages import skills
from tests.test_regras_de_texto import _classes, _componentes, _props, _sem_hifen, _textos

AGORA = datetime(2026, 12, 3, 15, 0, tzinfo=FUSO)
FONTE = Fonte("teste", "teste", "teste", "segundos")
PESSOA_PRESA = skills.FLUXO_DO_MODULO["pessoa_presa"]

ARVORE = [
    "src/maria/fluxos/__init__.py",
    "src/maria/fluxos/_fabrica.py",
    "src/maria/fluxos/padrao/graph.py",
    "src/maria/fluxos/pessoa_presa/graph.py",
    "src/maria/fluxos/pessoa_presa/state.py",
    "src/maria/fluxos/plano_saude/graph.py",
    "src/maria/fluxos/tipos_tykhe.py",
    "src/maria/subgrafos/__init__.py",
    "src/maria/subgrafos/cadastro_pessoa/graph.py",
    "src/maria/ia/CLAUDE.md",
    "src/maria/ia/__init__.py",
    "src/maria/ia/_estruturado.py",
    "src/maria/ia/ajuste_qwen.py",
    "src/maria/ia/classificar.py",
    "src/maria/ia/tom.py",
    "src/maria/integracoes/__init__.py",
    "src/maria/integracoes/verde.py",
    "src/maria/integracoes/cliente_http.py",
    "tests/fluxos/pessoa_presa/graph.py",
]


# ── A fonte real ──────────────────────────────────────────────────────────


def test_modulos_saem_da_arvore_do_ramo() -> None:
    modulos = modulos_da_arvore("main", ARVORE)
    assert modulos == ModulosDaMaria("main", ("padrao", "pessoa_presa", "plano_saude"), ("cadastro_pessoa",), ("classificar", "tom"), ("cliente_http", "verde"))


@pytest.mark.parametrize(
    ("caminho", "esperado"),
    [
        (".claude/skills/padroes-branch/SKILL.md", ("padroes-branch", "Skill")),
        (".claude/skills/padroes-branch/exemplos.md", None),
        (".claude/agents/code-reviewer.md", ("code-reviewer", "Agente")),
        (".claude/commands/release.md", ("release", "Comando")),
        (".claude/hooks/block-secrets.mjs", ("block-secrets", "Gancho")),
        (".claude/hooks/.gitkeep", None),
        (".claude/settings.json", None),
        ("docs/skills/x/SKILL.md", None),
    ],
)
def test_cada_arquivo_da_pasta_claude_tem_um_tipo(caminho: str, esperado: tuple[str, str] | None) -> None:
    assert ferramenta_do_caminho(caminho) == esperado


def test_descricao_vem_do_cabecalho_ou_do_comentario() -> None:
    skill = "---\nname: padroes-commits\ndescription: Convenção de mensagem de commit. Use ao criar qualquer commit.\n---\n\n# Padrões"
    assert descricao_da_ferramenta(skill) == "Convenção de mensagem de commit"
    dobrada = "---\nname: x\ndescription: >\n  abre o PR de release\n  com merge commit. Outra frase.\n---\n"
    assert descricao_da_ferramenta(dobrada) == "Abre o PR de release com merge commit"
    gancho = "#!/usr/bin/env node\n// PreToolUse (Edit|Write) — bloqueia edição em arquivo que guarda segredo. Falha aberto.\nconst x = 1;\n"
    assert descricao_da_ferramenta(gancho) == "Bloqueia edição em arquivo que guarda segredo"
    assert descricao_da_ferramenta("---\nname: sem\n---\n") == ""


class GitHubDaPasta:
    """A árvore da develop, o commit mais novo e o conteúdo de cada arquivo."""

    def __init__(self) -> None:
        self.pedidos: list[tuple[str, dict[str, Any] | None]] = []

    def json(self, caminho: str, parametros: dict[str, Any] | None = None) -> Any:
        self.pedidos.append((caminho, parametros))
        if caminho.startswith("git/trees/"):
            return {
                "tree": [
                    {"path": ".claude/settings.json", "type": "blob", "sha": "s0"},
                    {"path": ".claude/skills/padroes-branch/SKILL.md", "type": "blob", "sha": "s1"},
                    {"path": ".claude/hooks/block-secrets.mjs", "type": "blob", "sha": "s2"},
                    {"path": ".claude/skills", "type": "tree", "sha": "t1"},
                ]
            }
        if caminho == "commits":
            data = "2026-11-12T13:00:00Z" if "padroes" in parametros["path"] else "2026-09-23T13:00:00Z"  # type: ignore[index]
            return [{"commit": {"committer": {"date": data}}}]
        texto = "---\ndescription: Nome e fluxo de branch.\n---\n" if caminho == "git/blobs/s1" else "// PreToolUse — impede segredo.\n"
        return {"encoding": "base64", "content": base64.b64encode(texto.encode()).decode()}


def test_fonte_real_le_a_pasta_claude_da_develop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "falso")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "falso")
    github = GitHubDaPasta()
    fonte = FonteReal(CacheEmDisco(tmp_path), agora=lambda: AGORA, github=github)  # type: ignore[arg-type]
    leitura = fonte.ferramentas_de_desenvolvimento()
    assert leitura.estado is Estado.OK and leitura.valor is not None
    assert sorted((f.nome, f.tipo, f.descricao, f.mudou_em.date()) for f in leitura.valor) == [
        ("block-secrets", "Gancho", "Impede segredo", date(2026, 9, 23)),
        ("padroes-branch", "Skill", "Nome e fluxo de branch", date(2026, 11, 12)),
    ]
    assert ("git/trees/develop", {"recursive": "1"}) in github.pedidos
    assert all(p == {"path": p["path"], "sha": "develop", "per_page": 1} for c, p in github.pedidos if c == "commits" and p)


def test_fonte_real_conta_os_envios_por_dia(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "falso")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "falso")
    fonte = FonteReal(CacheEmDisco(tmp_path), agora=lambda: AGORA)
    consultas: list[str] = []

    def consultar(_ambientes: Any, _inicio: datetime, _fim: datetime, consulta: str, **_: Any) -> list[dict[str, str]]:
        consultas.append(consulta)
        return [{"dia": "2026-12-02 00:00:00.000", "evento": "email_nudecon_enviado", "n": "3"}]

    monkeypatch.setattr(fonte, "_consultar", consultar)
    leitura = fonte.integracoes_por_dia(Ambiente.PRODUCAO)
    assert leitura.valor == [UsoDaIntegracaoNoDia(date(2026, 12, 2), "email_nudecon_enviado", 3)]
    assert "email_nudecon_enviado" in consultas[0] and "whatsapp_envio_ok" in consultas[0] and "stats count(*)" in consultas[0]


# ── As contas ─────────────────────────────────────────────────────────────


def _dados(
    *,
    horas: MariaPorHora | None = None,
    integracoes: list[UsoDaIntegracaoNoDia] | None = None,
    ferramentas: list[FerramentaDeDesenvolvimento] | None = None,
    escolha: str = periodo.Escolha.TRINTA_DIAS,
    falha: bool = False,
) -> skills.Leituras:
    def ler[T](valor: T | None) -> Leitura[T]:
        if falha:
            return Leitura(None, Estado.INDISPONIVEL, FONTE, AGORA, "falhou")
        return Leitura(valor, Estado.OK if valor is not None else Estado.VAZIO, FONTE, AGORA)

    modulos = ModulosDaMaria(
        "main",
        ("padrao", "pessoa_presa", "plano_saude", "violencia_domestica"),
        ("cadastro_pessoa", "coletar_endereco", "identificar_assistido"),
        ("classificar", "classificar_fluxos", "tom"),
        ("cliente_http", "email_nudecon", "verde", "whatsapp"),
    )
    return skills.Leituras(
        AGORA,
        Ambiente.PRODUCAO,
        periodo.montar(escolha, None, AGORA),
        ler(modulos),
        ler(ferramentas),
        ler(horas or MariaPorHora((), (), ())),
        ler(integracoes),
    )


def _hora(dia: int, n: int) -> HoraDoFluxo:
    return HoraDoFluxo(datetime(2026, 12, dia, 10, tzinfo=FUSO), PESSOA_PRESA, n, 0, 0, 0, 0, 0, 0)


def test_uso_dos_fluxos_conta_as_conversas_do_periodo() -> None:
    horas = MariaPorHora((_hora(1, 2000), _hora(3, 503)), (), ())
    dados = _dados(horas=horas)
    assert skills.uso(dados, "fluxos", "pessoa_presa") == ("2.503 conversas", skills.BOM)
    assert skills.uso(dados, "fluxos", "plano_saude") == ("sem uso", skills.SUAVE)
    assert skills.uso(dados, "fluxos", "padrao") == ("sem uso próprio", skills.SUAVE)
    # Hoje só: a conversa de 01/12 sai.
    assert skills.uso(_dados(horas=horas, escolha=periodo.Escolha.HOJE), "fluxos", "pessoa_presa") == ("503 conversas", skills.BOM)


def test_uso_do_verde_marca_a_recusa_como_a_gestao() -> None:
    def verde(chave: str, n: int) -> ContagemNaHora:
        return ContagemNaHora(datetime(2026, 12, 3, 9, tzinfo=FUSO), chave, n)

    recusando = _dados(horas=MariaPorHora((), (), (verde("aceitas", 2), verde("recusadas", 1))))
    assert skills.uso(recusando, "integracoes", "verde") == ("67% aceitas em 30 dias", skills.ATENCAO)
    aceitando = _dados(horas=MariaPorHora((), (), (verde("aceitas", 95), verde("recusadas", 5))))
    assert skills.uso(aceitando, "integracoes", "verde") == ("95% aceitas em 30 dias", skills.BOM)
    assert skills.uso(_dados(), "integracoes", "verde") == ("sem uso em 30 dias", skills.SUAVE)


def test_uso_das_integracoes_de_envio() -> None:
    usos = [
        UsoDaIntegracaoNoDia(date(2026, 12, 2), "whatsapp_envio_ok", 4),
        UsoDaIntegracaoNoDia(date(2026, 12, 3), "whatsapp_envio_falhou", 1),
        UsoDaIntegracaoNoDia(date(2026, 12, 3), "email_nudecon_enviado", 1),
    ]
    dados = _dados(integracoes=usos)
    assert skills.uso(dados, "integracoes", "whatsapp") == ("4 envios, 1 falhou", skills.ATENCAO)
    assert skills.uso(dados, "integracoes", "email_nudecon") == ("1 envio", skills.BOM)
    assert skills.uso(_dados(), "integracoes", "whatsapp") == ("sem uso em 30 dias", skills.SUAVE)
    assert skills.uso(dados, "integracoes", "cliente_http") == ("sem uso próprio", skills.SUAVE)


def test_sem_leitura_o_uso_fica_com_n() -> None:
    dados = _dados(falha=True)
    assert skills.uso(dados, "fluxos", "pessoa_presa") == ("[n] conversas", skills.SUAVE)
    assert skills.uso(dados, "integracoes", "verde") == ("[n] aceitas", skills.SUAVE)
    assert skills.uso(dados, "integracoes", "whatsapp") == ("[n] envios", skills.SUAVE)
    # Subgrafos e funções de IA não gravam evento de uso: sempre "[n]", como no canvas.
    assert skills.uso(_dados(), "subgrafos", "cadastro_pessoa") == ("[n] usos", skills.SUAVE)
    assert skills.uso(_dados(), "ia", "tom") == ("[n] usos", skills.SUAVE)


def _ferramenta(nome: str, tipo: str, dias: int) -> FerramentaDeDesenvolvimento:
    return FerramentaDeDesenvolvimento(nome, tipo, "", AGORA - timedelta(days=dias))


def test_mais_de_60_dias_sem_mudanca_pede_revisao() -> None:
    assert skills.situacao(_ferramenta("a", "Skill", 60), AGORA) == skills.EM_DIA
    assert skills.situacao(_ferramenta("a", "Skill", 61), AGORA) == skills.REVISAR


def test_ordem_segue_o_canvas_e_as_novas_vao_no_fim_do_tipo() -> None:
    ferramentas = [
        _ferramenta("typecheck-after-edit", "Gancho", 55),
        _ferramenta("nova-skill", "Skill", 1),
        _ferramenta("block-secrets", "Gancho", 71),
        _ferramenta("padroes-commits", "Skill", 72),
        _ferramenta("padroes-branch", "Skill", 21),
        _ferramenta("release", "Comando", 71),
    ]
    assert [f.nome for f in skills.ordenar(ferramentas)] == [
        "padroes-branch",
        "padroes-commits",
        "nova-skill",
        "release",
        "block-secrets",
        "typecheck-after-edit",
    ]


def test_clique_de_novo_tira_o_filtro() -> None:
    e = skills.proxima(skills.Escolha(), {"o": "grupo", "v": "ia"})
    assert e == skills.Escolha(grupo="ia")
    e = skills.proxima(e, {"o": "tipo", "v": "Gancho"})
    e = skills.proxima(e, {"o": "sit", "v": skills.REVISAR})
    assert e == skills.Escolha("ia", "Gancho", skills.REVISAR)
    assert skills.proxima(e, {"o": "grupo", "v": "ia"}) == skills.Escolha(None, "Gancho", skills.REVISAR)
    assert skills.proxima(e, {"o": "tirar", "v": "tipo"}) == skills.Escolha("ia", None, skills.REVISAR)
    assert skills.proxima(e, {"o": "tirar", "v": "tudo"}) == skills.Escolha()
    assert skills.proxima(e, {"o": "grupo", "v": "outro"}) == e
    assert skills.Escolha.de({"grupo": "x", "tipo": "Skill", "sit": "velha"}) == skills.Escolha(None, "Skill", None)


# ── A tela ────────────────────────────────────────────────────────────────


FERRAMENTAS = [
    _ferramenta("padroes-branch", "Skill", 21),
    _ferramenta("padroes-commits", "Skill", 72),
    _ferramenta("code-reviewer", "Agente", 44),
    _ferramenta("block-secrets", "Gancho", 71),
]


def _texto(pecas: Any) -> str:
    return " ".join(_textos(pecas))


def test_tela_tem_as_partes_do_canvas() -> None:
    corpo = skills.corpo(_dados(ferramentas=FERRAMENTAS), skills.Escolha())
    texto = _texto(corpo)
    for parte in (
        "FILTRO DOS GRÁFICOS",
        "Clique num quadro, num grupo, num tipo ou numa situação para filtrar a tela.",
        "Fluxos de atendimento",
        "Funções de IA",
        "modelo Qwen, em São Paulo",
        "Verde, WhatsApp e email NUDECON",
        "2 sem revisão há mais de 60 dias",
        "O que a Maria sabe fazer em produção",
        "uso e falhas dos últimos 30 dias",
        "Skills de desenvolvimento",
        "Revisar: mais de 60 dias",
        "POR QUE ISSO IMPORTA",
        "Para outras aplicações",
    ):
        assert parte in texto, parte
    grupos = [c for c in _componentes(corpo) if "skl-grupo" in _classes(c)]
    assert len(grupos) == 4
    linhas = [c for c in _componentes(corpo) if type(c).__name__ == "Tr"]
    assert len(linhas) == 1 + len(FERRAMENTAS)
    _sem_hifen(list(_textos(corpo)))


def test_cartao_conta_os_fluxos_e_integracoes_sem_a_base() -> None:
    numeros = [_texto(c) for c in _componentes(skills.corpo(_dados(), skills.Escolha())) if "skl-cartao-n" in _classes(c)]
    # Como no canvas: os 4 fluxos (com o padrão), 3 funções de IA, 4 integrações menos o cliente_http.
    assert numeros[:3] == ["4", "3", "3"]


def test_filtros_da_tela() -> None:
    dados = _dados(ferramentas=FERRAMENTAS)
    so_ia = skills.corpo(dados, skills.Escolha(grupo="ia"))
    assert [c for c in _componentes(so_ia) if "skl-grupo" in _classes(c)].__len__() == 1
    assert "Em produção: Funções de IA" in _texto(so_ia)
    so_ganchos = skills.corpo(dados, skills.Escolha(tipo="Gancho"))
    linhas = [c for c in _componentes(so_ganchos) if type(c).__name__ == "Tr"]
    assert len(linhas) == 2 and linhas[1].children[0].children.children == "block-secrets"
    nada = skills.corpo(dados, skills.Escolha(tipo="Comando"))
    assert "Nenhuma skill de desenvolvimento com esse filtro." in _texto(nada)
    revisar = skills.corpo(dados, skills.Escolha(sit=skills.REVISAR))
    assert "Precisam de revisão" in _texto(revisar)
    cartao = next(c for c in _componentes(revisar) if "skl-cartao" in _classes(c) and _props(c)["id"]["o"] == "sit")
    assert "escolhido" in _classes(cartao)


def test_sem_leitura_a_tela_avisa_e_nao_inventa() -> None:
    corpo = skills.corpo(_dados(falha=True), skills.Escolha())
    texto = _texto(corpo)
    assert "Não deu para ler agora." in texto
    numeros = [_texto(c) for c in _componentes(corpo) if "skl-cartao-n" in _classes(c)]
    assert numeros == ["[n]"] * 4
