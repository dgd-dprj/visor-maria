"""#89: a continuação simulada do fluxo de violência doméstica, do pedido de documento ao desfecho."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from painel.dados import roteiro_da_maria as r

MARIA = Path(__file__).resolve().parents[2] / "maria-langgraph-pp" / "src" / "maria"


def _clicar(roteiro: dict[str, Any], *opcoes: str) -> tuple[dict[str, Any], list[dict[str, Any]], r.Escolha]:
    mensagens: list[dict[str, Any]] = []
    escolha = None
    for opcao in opcoes:
        indice = r.passo(roteiro).opcoes.index(opcao)
        escolha = r.escolher(roteiro, indice)
        roteiro = escolha.roteiro
        mensagens += escolha.mensagens
    assert escolha is not None
    return roteiro, mensagens, escolha


def _falas(mensagens: list[dict[str, Any]]) -> list[str]:
    return [m["texto"] for m in mensagens if m["autor"] == "maria"]


def test_pode_seguir_no_processo_e_no_cpf_mas_nao_no_rg() -> None:
    assert r.pode_seguir(r.TEXTO_CPF)
    assert r.pode_seguir("Qual o número do processo? Informe apenas os números.")
    assert not r.pode_seguir("Qual o RG da pessoa presa?")


def test_do_processo_segue_para_o_ro() -> None:
    inicio, novas = r.iniciar("Qual o número do processo? Informe apenas os números.", [])
    assert inicio["passo"] == "ro"
    assert [m["autor"] for m in novas] == ["assistido", "verde", "maria"]
    assert novas[-1]["texto"] == r.TEXTO_TEM_RO
    assert novas[0]["botao"] is True


def test_caminho_feliz_com_ro_vira_encaminhamento_urgente() -> None:
    inicio, _ = r.iniciar("Qual o número do processo?", [])
    _, mensagens, fim = _clicar(inicio, "Sim", r.PASSOS["cpf"].opcoes[0], "Acha a pessoa", "Sim", r.VERDE_ORGAO[0])
    assert fim.status == "concluido"
    assert fim.motivo == "encaminhamento urgente"
    falas = _falas(mensagens)
    assert falas[0] == r.TEXTO_CPF
    assert falas[1] == r.texto_confirma(r.NOME_INVENTADO)
    assert falas[-1].startswith("Como você já tem Boletim de Ocorrência")
    assert fim.roteiro["passo"] is None


def test_sem_ro_o_encaminhamento_e_padrao() -> None:
    _, _, fim = _clicar({"passo": "ro", "tentativas": 0}, "Não", r.PASSOS["cpf"].opcoes[0], "Acha a pessoa", "Sim", r.VERDE_ORGAO[0])
    assert fim.motivo == "encaminhamento padrão"
    assert fim.mensagens[-1]["texto"].startswith("Vou encaminhar seu caso para")


def test_o_ro_ja_respondido_vem_da_conversa_real() -> None:
    conversa = [{"autor": "maria", "texto": r.TEXTO_TEM_RO}, {"autor": "assistido", "texto": "Sim"}, {"autor": "maria", "texto": r.TEXTO_CPF}]
    inicio, novas = r.iniciar(r.TEXTO_CPF, conversa)
    assert inicio == {"passo": "cpf", "tentativas": 0, "ro": True}
    assert novas == []


@pytest.mark.parametrize(
    ("opcoes", "motivo"),
    [
        (("Não",), "assistido_nao_confirmado"),
        (("Sim", "Não acha órgão"), "sem_orgao_disponivel"),
        (("Sim", "Plantão sem órgão para a vítima, em dia útil"), "sem_orgao_disponivel"),
        (("Sim", "Falha ao registrar o encaminhamento"), "falha_encaminhamento"),
    ],
)
def test_desvios_depois_de_achar_a_pessoa_vao_ao_atendimento_humano(opcoes: tuple[str, ...], motivo: str) -> None:
    _, _, fim = _clicar({"passo": "verde_cpf", "tentativas": 0}, "Acha a pessoa", *opcoes)
    assert (fim.status, fim.motivo) == ("handoff_humano", motivo)


def test_verde_fora_do_ar_vai_direto_ao_humano() -> None:
    _, mensagens, fim = _clicar({"passo": "verde_cpf", "tentativas": 0}, "O Verde não responde")
    assert (fim.status, fim.motivo) == ("handoff_humano", "falha_infra_verde")
    assert _falas(mensagens) == [r.MENSAGEM_HANDOFF]


def test_tres_cpfs_nao_achados_levam_ao_cadastro_e_ao_encaminhamento() -> None:
    cpf = r.PASSOS["cpf"].opcoes[0]
    _, mensagens, fim = _clicar(
        {"passo": "cpf", "tentativas": 0, "ro": False},
        cpf, "Não acha a pessoa", "Sim",
        cpf, "CPF com a conta errada",
        cpf, "Não acha a pessoa",
        r.PASSOS["nome"].opcoes[0], r.PASSOS["data"].opcoes[0], r.PASSOS["cep"].opcoes[0], r.PASSOS["numero"].opcoes[0], "Não",
        "Cadastra a pessoa", "Sim", r.VERDE_ORGAO[0],
    )  # fmt: skip
    falas = _falas(mensagens)
    assert r.texto_tentar_novamente(1) in falas
    assert r.TEXTO_CPF_INVALIDO in falas
    assert falas.index(r.TEXTO_NOME) < falas.index(r.TEXTO_DATA_NASCIMENTO) < falas.index(r.TEXTO_CEP) < falas.index(r.TEXTO_NUMERO)
    assert r.texto_confirma(r.NOME_DO_CADASTRO) in falas
    assert fim.status == "concluido"


def test_nao_querer_tentar_de_novo_leva_ao_cadastro_e_a_falha_dele() -> None:
    _, mensagens, fim = _clicar(
        {"passo": "verde_cpf", "tentativas": 0},
        "Não acha a pessoa", "Não",
        r.PASSOS["nome"].opcoes[0], r.PASSOS["data"].opcoes[0], r.PASSOS["cep"].opcoes[0], r.PASSOS["numero"].opcoes[0],
        "Responder com um complemento inventado", "O cadastro falha",
    )  # fmt: skip
    assert (fim.status, fim.motivo) == ("handoff_humano", "falha_cadastro")
    assert _falas(mensagens)[-1] == r.MENSAGEM_FALHA_CADASTRO


def test_nenhum_dado_da_pessoa_e_escrito() -> None:
    """As respostas da pessoa na parte simulada são botões e dizem "inventado": nenhum número sai do Visor."""
    _, mensagens, _ = _clicar({"passo": "cpf", "tentativas": 0}, r.PASSOS["cpf"].opcoes[0], "Acha a pessoa", "Sim", r.VERDE_ORGAO[0])
    for m in mensagens:
        if m["autor"] == "assistido":
            assert m["botao"] is True
            assert not any(c.isdigit() for c in m["texto"])


def test_opcao_fora_da_lista() -> None:
    with pytest.raises(ValueError):
        r.escolher({"passo": "ro"}, 5)


@pytest.mark.skipif(not MARIA.exists(), reason="o código da Maria não está ao lado")
def test_as_falas_sao_as_do_codigo_da_maria() -> None:
    """Se a Maria mudar uma fala, este teste avisa que o roteiro precisa mudar também."""
    codigo = "\n".join(p.read_text(encoding="utf-8") for p in MARIA.rglob("*.py") if "violencia" in str(p) or "subgrafos" in str(p))
    for fala in (
        r.TEXTO_EH_VITIMA, r.TEXTO_TEM_PROCESSO, r.TEXTO_NUMERO_PROCESSO, r.MENSAGEM_NAO_VITIMA, r.MENSAGEM_CPF_NAO_ENCONTRADO,
        "Não encontrei esse número de processo (tentativa ",
        r.TEXTO_TEM_RO, r.TEXTO_CPF, r.TEXTO_CPF_INVALIDO, r.TEXTO_NOME, r.TEXTO_DATA_NASCIMENTO, r.TEXTO_CEP, r.TEXTO_NUMERO,
        r.MENSAGEM_HANDOFF, r.MENSAGEM_SEM_ORGAO_DIA_UTIL, "Vou passar seu atendimento pra equipe confirmar manualmente.",
        "Por favor, ligue 129 pra Central de Relacionamento com o Cidadão.",
        "Não consegui localizar nem cadastrar seus dados no sistema.",
        "(tentativa {_js.texto_template(tentativa)} de 3). Quer tentar de novo?", " — sem necessidade de agendamento.",
    ):  # fmt: skip
        assert fala in codigo, fala
