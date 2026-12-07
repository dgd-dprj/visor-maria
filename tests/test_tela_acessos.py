"""A tela Acessos e mudanças (04/12): o que cada papel vê, as contas, o texto das mudanças e o login que grava quem foi."""

from __future__ import annotations

import logging
import urllib.parse
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from flask import Flask

from painel import login
from painel.componentes import mudancas as mudancas_comum
from painel.dados import fontes, obter_fonte
from painel.dados.modelo import FUSO, MudancaNaConta
from painel.pages import acessos
from painel.pages.acessos import Escolha, QuemVe
from tests.test_login import Falsos, _entrar

AGORA = datetime(2026, 12, 4, 15, 0, tzinfo=FUSO)


def _textos(componente: Any) -> list[str]:
    if isinstance(componente, str):
        return [componente]
    if isinstance(componente, (list, tuple)):
        return [t for c in componente for t in _textos(c)]
    filhos = getattr(componente, "children", None)
    return _textos(filhos) if filhos is not None else []


def _tudo(dados: acessos.Leituras, escolha: Escolha = Escolha()) -> str:
    return " ".join(_textos([acessos.acima(dados, escolha), acessos._mudancas(dados, escolha), acessos._recusadas(dados)]))


# ── O que cada papel vê ──────────────────────────────────────────────────────


def test_a_administracao_ve_as_pessoas_e_os_emails_recusados() -> None:
    dados = acessos.ler(None, QuemVe(True, ("Nicole", "Ícaro")))
    texto = _tudo(dados)
    assert "pessoa.dois@exemplo.org" in texto and "alguem.de.fora@exemplo.com" in texto
    assert "Quem entrou e onde foi" in texto and "Papéis" in texto


def test_quem_nao_e_da_administracao_nao_ve_pessoa_nem_email() -> None:
    dados = acessos.ler(None, QuemVe(False, None))
    assert dados.com_quem is None, "nem lê quem entrou"
    texto = _tudo(dados)
    assert "@" not in texto
    assert "só para a administração" in texto
    # As contagens anônimas e as mudanças continuam.
    assert "Como o Visor está" in texto and "fora da lista" in texto


def test_o_selo_diz_os_nomes_da_lista() -> None:
    assert "Só administração: Nicole e Ícaro" in _textos(acessos._selo(QuemVe(True, ("Nicole", "Ícaro"))))
    assert _textos(acessos._selo(QuemVe(False, None))) == ["Só administração"]


# ── O filtro ─────────────────────────────────────────────────────────────────


def test_clicar_de_novo_tira_e_o_x_tira_so_o_seu() -> None:
    e = acessos.proxima(Escolha(), {"o": "papel", "v": "tecnica"})
    assert e == Escolha("tecnica", None)
    e = acessos.proxima(e, {"o": "app", "v": "Visor"})
    assert acessos.proxima(e, {"o": "papel", "v": "tecnica"}) == Escolha(None, "Visor")
    assert acessos.proxima(e, {"o": "tirar", "v": "app"}) == Escolha("tecnica", None)
    assert acessos.proxima(e, {"o": "tirar", "v": "tudo"}) == Escolha()
    assert acessos.proxima(e, {"o": "app", "v": "Outra"}) == e


def test_o_filtro_da_aplicacao_recorta_as_mudancas() -> None:
    dados = acessos.ler(None, QuemVe(True, None))
    so_visor = " ".join(_textos(acessos._mudancas(dados, Escolha(None, "Visor"))))
    assert "Tela Acessos e mudanças" in so_visor and "Painel do Telegram" not in so_visor


def test_o_filtro_do_papel_recorta_quem_entrou() -> None:
    dados = acessos.ler(None, QuemVe(True, None))
    gestao = " ".join(_textos(acessos._quem_entrou(dados, Escolha("gestao", None))))
    assert "pessoa.tres@exemplo.org" in gestao and "pessoa.dois@exemplo.org" not in gestao


# ── As contas e os textos ────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("texto", "mes"),
    [(None, date(2026, 12, 1)), ("2026-11", date(2026, 11, 1)), ("2027-05", date(2026, 12, 1)), ("lixo", date(2026, 12, 1))],
)
def test_o_mes_do_calendario(texto: str | None, mes: date) -> None:
    assert acessos.mes_de(texto, AGORA) == mes


@pytest.mark.parametrize(
    ("recurso", "app"),
    [("visor-maria-painel", "Visor"), ("maria-langgraph-pp-prod/app", "Maria"), ("coilab-web", "CoiLab"), ("AmazonBedrockS3Policy", "Conta")],
)
def test_a_aplicacao_pelo_nome_do_recurso(recurso: str, app: str) -> None:
    assert mudancas_comum.aplicacao_de(recurso) == app


def test_o_titulo_do_pedido_sai_sem_emoji_nem_tipo() -> None:
    assert mudancas_comum.titulo_do_pedido(":rocket: release: Promove staging para main") == "Promove staging para main"
    assert mudancas_comum.titulo_do_pedido("fix(login): sessão de 8 horas") == "Sessão de 8 horas"
    assert mudancas_comum.titulo_do_pedido("Tela Custos no layout novo") == "Tela Custos no layout novo"


def test_a_mudanca_da_conta_nunca_mostra_valor_e_diz_a_rotina() -> None:
    gravado = MudancaNaConta(AGORA, "PutSecretValue", "maria-langgraph-pp-prod/app", "", "Ícaro", False)
    assert " ".join(_textos(mudancas_comum.texto_da_conta(gravado))) == "Segredo  maria-langgraph-pp-prod/app  gravado"
    rotina = MudancaNaConta(AGORA, "PutSecretValue", "maria-langgraph-pp-prod/app", "", "rotina automática", True)
    assert "renovada pela rotina" in " ".join(_textos(mudancas_comum.texto_da_conta(rotina)))
    permissao = MudancaNaConta(AGORA, "PutRolePolicy", "visor-maria-painel", "conector-de-ia", "Ícaro", False)
    assert _textos(mudancas_comum.texto_da_conta(permissao)) == ["Permissão", " ", "conector-de-ia", " gravada no papel ", "visor-maria-painel"]


@pytest.mark.parametrize(
    ("identidade", "nome"),
    [("icaro.eduardo@exemplo.org", "Ícaro"), ("AROAEXEMPLO:nicole.x@exemplo.org", "Nicole"), ("fulana_silva", "Fulana"), ("", "alguém")],
)
def test_o_primeiro_nome_nunca_e_o_email(identidade: str, nome: str) -> None:
    assert fontes.primeiro_nome(identidade) == nome


def test_os_quadros_de_como_o_visor_esta() -> None:
    dados = acessos.ler(None, QuemVe(False, None))
    nomes = [nome for nome, *_ in acessos.monitor(dados)]
    assert nomes == [
        "MÁQUINA",
        "ÚLTIMA PUBLICAÇÃO",
        "LEITURAS COM FALHA, 24H",
        "TELAS ABERTAS HOJE",
        "CUSTO DO VISOR NO MÊS",
        "TOKEN DO GITHUB",
        "COST EXPLORER",
        "LOGIN",
    ]
    custo = next(q for q in acessos.monitor(dados) if q[0] == "CUSTO DO VISOR NO MÊS")
    assert custo[1] == "$6,42 de $20"


def test_as_recusas_somam_os_motivos_dos_7_dias() -> None:
    dados = acessos.ler(None, QuemVe(False, None))
    motivos = acessos.recusas_por_motivo(dados)
    assert motivos is not None
    esperado = sum(a.vezes for a in obter_fonte().acessos().valor or [] if a.evento == "entrada_recusada" and a.dia >= dados.hoje - timedelta(days=6))
    assert sum(motivos.values()) == esperado


# ── O login grava quem foi, numa linha separada ──────────────────────────────


def test_registrar_quem_so_grava_email_valido_e_campos_limpos(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger="painel.login"):
        login.registrar_quem("tela_aberta", "/custos x=1", "gestao", "Pessoa@Exemplo.org")
        login.registrar_quem("entrada_recusada", "fora_da_lista", "", "nao é email")
    linhas = [r.getMessage() for r in caplog.records]
    assert linhas[0] == "visor_quem evento=tela_aberta detalhe=/custosx1 papel=gestao email=pessoa@exemplo.org"
    assert linhas[1].endswith("email=")


def _cliente(falsos: Falsos, tmp_path: Path) -> Any:
    app = Flask(__name__)

    @app.route("/")
    def inicio() -> str:
        return "tela"

    @app.route("/_dash-update-component", methods=["POST"])
    def callback() -> str:
        return "{}"

    login.instalar(app, modo="cognito", fontes=falsos.fontes(), pasta_da_chave=tmp_path)
    return app.test_client()


def test_entrar_e_ser_recusado_gravam_o_email(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    falsos = Falsos()
    cliente = _cliente(falsos, tmp_path)
    with caplog.at_level(logging.WARNING, logger="painel.login"):
        _entrar(cliente)
        falsos.usuario = {"email": "de.fora@exemplo.com", "email_verified": "true"}
        _entrar(_cliente(falsos, tmp_path / "outro"))
    linhas = [r.getMessage() for r in caplog.records if r.getMessage().startswith("visor_quem")]
    assert "visor_quem evento=entrada_aceita detalhe= papel= email=pessoa.um@gmail.com" in linhas
    assert "visor_quem evento=entrada_recusada detalhe=fora_da_lista papel= email=de.fora@exemplo.com" in linhas
    # A linha anônima continua igual.
    assert "visor_acesso evento=entrada_aceita detalhe=" in [r.getMessage() for r in caplog.records]


def test_o_login_vence_8_horas_depois_da_entrada(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    agora = [1_000_000.0]
    monkeypatch.setattr("painel.login.time.time", lambda: agora[0])
    cliente = _cliente(Falsos(), tmp_path)
    _entrar(cliente)
    agora[0] += login.DURACAO_DO_LOGIN.total_seconds() - 60
    assert cliente.get("/").status_code == 200
    agora[0] += 120
    with caplog.at_level(logging.WARNING, logger="painel.login"):
        resposta = cliente.get("/")
    assert resposta.status_code == 302 and resposta.headers["Location"].startswith("/login?")
    assert urllib.parse.parse_qs(urllib.parse.urlparse(resposta.headers["Location"]).query)["volta"] == ["/"]
    mensagens = [r.getMessage() for r in caplog.records]
    assert "visor_acesso evento=sessao_expirada detalhe=" in mensagens
    assert "visor_quem evento=sessao_expirada detalhe= papel= email=pessoa.um@gmail.com" in mensagens
    # Depois de vencer, a sessão foi limpa: o callback do Dash recebe 401.
    assert cliente.post("/_dash-update-component").status_code == 401


def test_a_maquina_pelos_metadados_da_instancia(monkeypatch: pytest.MonkeyPatch) -> None:
    """Na máquina do Visor, sem permissão do EC2: o IMDSv2 diz o tipo e a região (04/12)."""
    import io

    from painel.dados import real

    respostas = {"/api/token": b"token", "/meta-data/instance-type": b"t3.micro", "/meta-data/placement/region": b"sa-east-1"}
    pedidos: list[tuple[str, str | None]] = []

    def falso(pedido: urllib.request.Request, timeout: float) -> io.BytesIO:
        caminho = pedido.full_url.removeprefix(real.METADADOS_DA_INSTANCIA)
        pedidos.append((caminho, pedido.get_header("X-aws-ec2-metadata-token")))
        return io.BytesIO(respostas[caminho])

    monkeypatch.setattr(urllib.request, "urlopen", falso)
    maquina = real._maquina_pelos_metadados()
    assert maquina is not None and (maquina.estado, maquina.tipo, maquina.regiao) == ("running", "t3.micro", "sa-east-1")
    assert pedidos[1:] == [("/meta-data/instance-type", "token"), ("/meta-data/placement/region", "token")]

    def fora(_pedido: urllib.request.Request, timeout: float) -> io.BytesIO:
        raise OSError("sem instância")

    monkeypatch.setattr(urllib.request, "urlopen", fora)
    assert real._maquina_pelos_metadados() is None
