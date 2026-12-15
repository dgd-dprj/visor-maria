"""A tela Custos (canvas Custos.dc.html, 01/12): o Cost Explorer, o orçamento e a IA por modelo."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date, datetime
from typing import Any

import dash
import pytest
from dash.development.base_component import Component

import painel.app  # noqa: F401  (registra as telas)
from painel import aplicacoes
from painel.dados.modelo import FUSO, CustosDaConta, Estado, GastoDoServico, Leitura, UsoDoBanco
from painel.dados.simulado import FonteSimulada

HIFENS = "-‐‑‒–—−"


def _tela() -> dict[str, Any]:
    return next(p for p in dash.page_registry.values() if p["name"] == "Custos")["layout"].__globals__


def _textos(no: Any) -> Iterator[str]:
    if isinstance(no, str):
        yield no
    elif isinstance(no, (list, tuple)):
        for filho in no:
            yield from _textos(filho)
    elif isinstance(no, Component):
        if type(no).__name__ == "Code":
            return
        props = no.to_plotly_json()["props"]
        for atributo in ("aria-label", "title", "alt"):
            if isinstance(props.get(atributo), str):
                yield props[atributo]
        yield from _textos(props.get("children"))


def test_os_cliques_trocam_a_aba_a_categoria_e_o_mes() -> None:
    t = _tela()
    Escolha, proxima = t["Escolha"], t["proxima"]
    assert proxima(Escolha(), {"o": "app", "v": "maria"}) == Escolha("maria")
    assert proxima(Escolha(), {"o": "app", "v": "nao_existe"}) == Escolha()
    # A categoria: o mesmo clique tira; uma que não existe não muda nada.
    banco = proxima(Escolha(), {"o": "cat", "v": "banco"})
    assert banco.cat == "banco" and proxima(banco, {"o": "cat", "v": "banco"}).cat == "todas"
    assert proxima(Escolha(), {"o": "cat", "v": "nao_existe"}) == Escolha()
    # O mês dos 12 meses: de novo tira, e trocar de mês tira a categoria.
    clicado = proxima(banco, {"o": "mes", "v": "2026-10"})
    assert (clicado.clicado, clicado.cat) == ("2026-10", "todas")
    assert proxima(clicado, {"o": "mes", "v": "2026-10"}).clicado is None
    cheia = Escolha("todas", "2026-09", "2026-10", "rede")
    assert proxima(cheia, {"o": "tirar", "v": "cat"}).cat == "todas"
    assert proxima(cheia, {"o": "tirar", "v": "tudo"}) == Escolha("todas", "2026-09")


def test_o_mes_clicado_vale_por_cima_do_calendario_e_sem_gasto_do_mes_vale_o_ultimo_mes_lido() -> None:
    t = _tela()
    Escolha = t["Escolha"]
    agora = datetime(2026, 12, 1, 10, tzinfo=FUSO)
    custos = FonteSimulada().custos_da_conta()
    assert custos.valor is not None
    sem_dezembro = Leitura(_ate(custos.valor, date(2026, 11, 30)), Estado.OK, custos.fonte, agora)
    assert t["mes_padrao"](sem_dezembro, agora) == date(2026, 11, 1)
    assert t["mes_da_tela"](Escolha(mes="2026-09"), sem_dezembro, agora) == date(2026, 9, 1)
    assert t["mes_da_tela"](Escolha(mes="2026-09", clicado="2026-07"), sem_dezembro, agora) == date(2026, 7, 1)


def _ate(c: CustosDaConta, ate: date) -> CustosDaConta:
    return CustosDaConta(c.servicos, c.por_dia, c.bancos, ate, c.etiquetas)


def test_cada_banco_fica_com_a_maquina_dele_o_proxy_da_regiao_e_o_disco_do_tipo_dele() -> None:
    mes = date(2026, 11, 1)
    usos = (
        UsoDoBanco(mes, "sa-east-1", "SAE1-InstanceUsage:db.t3.small", 34.9),
        UsoDoBanco(mes, "sa-east-1", "SAE1-RDS:ProxyUsage", 27.52),
        UsoDoBanco(mes, "us-east-1", "InstanceUsage:db.t3.micro", 12.89),
        UsoDoBanco(mes, "us-east-1", "InstanceUsage:db.t3.small", 25.78),
        UsoDoBanco(mes, "us-east-1", "InstanceUsage:db.t4g.micro", 11.46),
        UsoDoBanco(mes, "us-east-1", "USE1-RDS:ProxyUsage", 21.51),
        UsoDoBanco(mes, "us-east-1", "RDS:GP2-Storage", 2.29),
        UsoDoBanco(mes, "us-east-1", "RDS:GP3-Storage", 4.58),
        UsoDoBanco(mes, "us-east-1", "RDS:ChargedBackupUsage", 1.5),
        UsoDoBanco(mes, "us-east-1", "USE1-SAE1-AWS-Out-Bytes", 0.08),
    )
    c = CustosDaConta((GastoDoServico(mes, "Amazon Relational Database Service", "us-east-1", 143.0),), ((mes, 1.0),), usos, date(2026, 11, 30))
    lista, fora = _tela()["custo_dos_bancos"](c, mes)
    partes = {b.nome: p for b, p in lista}
    assert partes["maria-chat-sp-pg"] == pytest.approx((34.9, 27.52, 0.0, 0.0))
    assert partes["maria-chat-prod-pg"] == pytest.approx((25.78, 21.51, 2.29, 0.75))
    assert partes["db-dashboards"] == pytest.approx((11.46, 0.0, 2.29, 0.75))
    # A máquina e o disco gp2 do banco que saiu da ficha (15/12) ficam de fora, com a transferência.
    assert fora == pytest.approx(12.89 + 2.29 + 0.08)
    assert [b.nome for b, _ in lista][0] == "maria-chat-sp-pg"  # o mais caro primeiro


@pytest.mark.parametrize("app", ["todas", *aplicacoes.ORDEM])
def test_cada_aba_monta_sem_hifen(app: str, cenario: str) -> None:
    t = _tela()
    escolha = t["Escolha"](app)
    textos = list(_textos(t["corpo"](t["ler"](escolha), escolha)))
    assert textos
    assert not [x for x in textos if any(h in x for h in HIFENS)], app
    assert not [x for x in textos if "sem dados" in x.lower()]


@pytest.mark.parametrize("cat", ["todas", "banco", "rede", "ia"])
def test_cada_categoria_e_um_mes_antigo_montam(cat: str) -> None:
    t = _tela()
    escolha = t["Escolha"](mes="2026-09", cat=cat)
    texto = " ".join(_textos(t["corpo"](t["ler"](escolha), escolha)))
    assert "SETEMBRO" in texto
    assert not any(h in texto for h in HIFENS)


def test_a_conta_inteira_mostra_os_quadros_do_desenho() -> None:
    t = _tela()
    escolha = t["Escolha"]()
    texto = " ".join(_textos(t["corpo"](t["ler"](escolha), escolha)))
    for titulo in (
        "Para onde vai o dinheiro",
        "Os 10 maiores gastos",
        "Ritmo do mês",
        "12 meses",
        "Bancos de dados",
        "Inteligência artificial",
        "ORÇAMENTO USADO",
    ):
        assert titulo in texto, titulo


def test_a_aba_de_uma_aplicacao_diz_o_que_ja_e_dela_e_o_que_falta_separar() -> None:
    t = _tela()
    maria = " ".join(_textos(t["corpo"](t["ler"](t["Escolha"]("maria")), t["Escolha"]("maria"))))
    assert "IA (Bedrock)" in maria and "Falta separar" in maria
    custos = FonteSimulada().custos_da_conta().valor
    assert custos is not None
    nomes = [n for n, *_ in t["_atribuido"](custos, custos.ate.replace(day=1), "maria")]
    assert nomes == ["Banco maria-chat-sp-pg", "Banco maria-chat-prod-pg", "IA (Bedrock)"]
    email = " ".join(_textos(t["corpo"](t["ler"](t["Escolha"]("email")), t["Escolha"]("email"))))
    assert "Nenhum recurso com o nome desta aplicação" in email and "Vazia em todos os recursos" in email


def _ids(no: Any) -> Iterator[str]:
    if isinstance(no, (list, tuple)):
        for filho in no:
            yield from _ids(filho)
    elif isinstance(no, Component):
        i = no.to_plotly_json()["props"].get("id")
        if i is not None:
            yield json.dumps(i, sort_keys=True)
        yield from _ids(no.to_plotly_json()["props"].get("children"))


@pytest.mark.parametrize("escolha", [{}, {"cat": "banco"}, {"clicado": "2026-10", "cat": "rede"}, {"app": "maria"}], ids=["nada", "categoria", "mes", "maria"])
def test_nenhum_botao_repete_o_id(escolha: dict[str, Any]) -> None:
    """A categoria se escolhe em 4 lugares (botão, bloco, lista e rosca): o Dash ignora o clique
    quando dois componentes têm o mesmo id."""
    t = _tela()
    e = t["Escolha"](**escolha)
    ids = list(_ids(t["corpo"](t["ler"](e), e)))
    assert ids and len(ids) == len(set(ids))


def test_sem_permissao_de_ler_o_orcamento_a_tela_segue_e_diz_por_que() -> None:
    """Como em produção até o terraform apply com ler_custo (01/12): o gasto lido, o orçamento não."""
    t = _tela()
    e = t["Escolha"]()
    dados = t["ler"](e)
    o = dados.orcamento
    motivo = "Falta permissão de leitura nesta fonte (pedido ao Ícaro)."
    dados = dados._replace(orcamento=Leitura(None, Estado.INDISPONIVEL, o.fonte, o.lido_em, motivo))
    texto = " ".join(_textos(t["corpo"](dados, e)))
    assert motivo in texto and "SEM LEITURA" in texto
    assert "Ritmo do mês" in texto and "12 meses" in texto and "Bancos de dados" in texto
    assert "ritmo do orçamento" not in texto  # sem orçamento lido, sem a linha dele
    assert "Não há teto de gasto cadastrado" in t["_pergunta"](dados)
