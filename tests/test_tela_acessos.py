"""A tela Acessos e mudanças (04/12): o que cada papel vê, as contas, o texto das mudanças e o login que grava quem foi."""

from __future__ import annotations

import logging
import urllib.parse
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from flask import Flask

from painel import login, periodo
from painel.componentes import intervalo, regua
from painel.componentes import mudancas as mudancas_comum
from painel.dados import fontes, obter_fonte
from painel.dados.modelo import FUSO, Estado, Leitura, MudancaNaConta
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
    ("texto", "primeiro", "ultimo"),
    [
        (None, date(2026, 12, 1), date(2026, 12, 4)),
        ("2026-11", date(2026, 11, 1), date(2026, 11, 30)),
        ("2027-05", date(2026, 12, 1), date(2026, 12, 4)),
        ("lixo", date(2026, 12, 1), date(2026, 12, 4)),
    ],
)
def test_o_link_antigo_com_mes_ainda_abre(texto: str | None, primeiro: date, ultimo: date) -> None:
    """11/12: o calendário novo abre no mês corrente, como antes, e o ?mes= dos links antigos continua valendo."""
    p = intervalo.montar(intervalo.da_url(AGORA, acessos.PADRAO, mes=texto), AGORA, acessos.PADRAO)
    assert (p.primeiro_dia, p.ultimo_dia) == (primeiro, ultimo)


def test_o_padrao_fica_fora_do_endereco() -> None:
    assert intervalo.para_a_url(intervalo.valor(acessos.PADRAO), None, AGORA, acessos.PADRAO) == ""
    assert intervalo.para_a_url(intervalo.valor(acessos.PADRAO, mes="2026-11"), None, AGORA, acessos.PADRAO) == "?mes=2026-11"
    assert intervalo.para_a_url(intervalo.valor("7dias"), None, AGORA, acessos.PADRAO) == "?periodo=7dias"
    # As telas que abrem em 30 dias continuam pondo o mês no endereço.
    assert intervalo.para_a_url(intervalo.valor(periodo.Escolha.MES), None, AGORA, periodo.Escolha.TRINTA_DIAS) == "?mes=2026-12"


# ── O período e o horário (11/12) ────────────────────────────────────────────


def _periodo(de: date, ate: date) -> periodo.Periodo:
    return intervalo.montar(intervalo.intervalo(de, ate), AGORA, acessos.PADRAO)


def test_o_periodo_le_cada_mes_que_toca() -> None:
    assert acessos.meses_do_periodo(_periodo(date(2026, 11, 20), date(2026, 12, 3))) == [date(2026, 11, 1), date(2026, 12, 1)]
    assert acessos.meses_do_periodo(_periodo(date(2026, 12, 2), date(2026, 12, 3))) == [date(2026, 12, 1)]


def test_juntar_fica_so_com_os_dias_e_avisa_a_falha() -> None:
    p = _periodo(date(2026, 11, 29), date(2026, 12, 2))
    fonte = fontes.fonte_mudancas_na_conta()

    def conta(*dias: int, mes: int = 12) -> Leitura[list[MudancaNaConta]]:
        valor = [MudancaNaConta(datetime(2026, mes, d, 10, tzinfo=FUSO), "PutParameter", "x", "", "Ícaro", False) for d in dias]
        return Leitura(valor, Estado.OK, fonte, AGORA)

    junta = acessos.juntar([conta(28, 29, 30, mes=11), conta(1, 2, 3)], p, lambda m: m.quando)
    assert junta.estado is Estado.OK and [m.quando.day for m in junta.valor or []] == [2, 1, 30, 29]
    falha = Leitura[list[MudancaNaConta]](None, Estado.INDISPONIVEL, fonte, AGORA, "A fonte não respondeu.")
    assert acessos.juntar([conta(1), falha], p, lambda m: m.quando) is falha
    assert acessos.juntar([conta(3)], p, lambda m: m.quando).estado is Estado.VAZIO


def test_o_horario_recorta_as_mudancas_as_publicacoes_e_as_recusas() -> None:
    dados = acessos.ler(None, QuemVe(True, None))
    todas = acessos.mudancas(dados)
    assert todas, "o simulado tem mudanças no mês"
    hora = todas[0].quando.astimezone(FUSO).hour
    faixa = dados._replace(faixa=(hora, hora + 1))
    recortadas = acessos.mudancas(faixa)
    assert recortadas and all(m.quando.astimezone(FUSO).hour == hora for m in recortadas)
    assert all(m.quando.astimezone(FUSO).hour == hora for m in acessos.publicadas_na_maria(faixa) or [])
    assert all(r.quando.astimezone(FUSO).hour == hora for r in acessos.recusas_com_email(faixa))
    # A régua conta o dia todo, para mostrar onde há movimento.
    assert sum(acessos.por_hora(faixa)) == sum(acessos.por_hora(dados)) >= len(todas)


def test_o_estado_de_agora_nao_segue_o_periodo_e_diz_isso() -> None:
    dados = acessos.ler(intervalo.valor("7dias"), QuemVe(True, None), "14-16")
    texto = " ".join(_textos(acessos.acima(dados, Escolha())))
    assert "não segue o período" in texto
    assert "Período 7 dias" in texto and "Horário 14h às 16h" in texto and "Limpar" in texto
    assert "o resto é o estado de agora" in texto
    # No padrão, o mês aparece sem x, e a nota some.
    padrao = " ".join(_textos(acessos.acima(acessos.ler(None, QuemVe(True, None)), Escolha())))
    assert "não segue o período" not in padrao and "Limpar" not in padrao


def test_periodo_antes_do_log_avisa_nas_recusas() -> None:
    hoje = datetime.now(FUSO).date()
    antigo = intervalo.intervalo(hoje - timedelta(days=60), hoje - timedelta(days=40))
    texto = " ".join(_textos(acessos._recusadas(acessos.ler(antigo, QuemVe(True, None)))))
    assert f"O log do Visor guarda {fontes.DIAS_DO_REGISTRO} dias" in texto
    assert "Nenhuma entrada recusada com email no período." in texto


def test_tirar_o_periodo_ou_o_horario_nao_mexe_no_papel() -> None:
    e = Escolha("tecnica", "Visor")
    assert acessos.proxima(e, {"o": "tirar", "v": "periodo"}) == e
    assert acessos.proxima(e, {"o": "tirar", "v": "horas"}) == e


def test_a_regua_conta_mudancas_e_nao_conversas() -> None:
    miolo = regua.miolo(acessos.ID_DAS_HORAS, None, [1] + [0] * 23, acessos.nomes_da_regua(QuemVe(False, None)))
    titulos = [h.title for h in miolo[1].children[0].children]
    assert titulos[0] == "Das 0h às 1h · 1 mudança" and titulos[1] == "Das 1h às 2h · 0 mudanças"


def test_a_tela_abre_pelo_endereco_com_periodo_e_horario() -> None:
    tela = acessos.layout(periodo="7dias", horas="14-16")
    texto = " ".join(_textos(tela))
    assert "PERÍODO E HORÁRIO" in texto and "14h às 16h" in texto and "Período 7 dias" in texto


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


def test_as_recusas_somam_os_motivos_dos_dias_do_periodo() -> None:
    dados = acessos.ler(intervalo.valor("7dias"), QuemVe(False, None))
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
