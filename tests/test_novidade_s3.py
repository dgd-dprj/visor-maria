"""As imagens das novidades no S3 e o pacote da CI (issue #118), com um S3 falso: nada chama a AWS."""

from __future__ import annotations

import io
import json
from collections.abc import Iterator
from typing import Any

import pytest
from flask import Flask

from painel import imagens_das_novidades, novidades
from painel.dados import banco
from painel.novidades_ia import armazenamento, pacote, revisao
from painel.novidades_ia.armazenamento import S3
from tests.test_novidade_ia import BOM, TELAS, _Cliente, _gerar


class S3Falso:
    """O pedaço do cliente boto3 que o Visor usa."""

    def __init__(self) -> None:
        self.objetos: dict[str, bytes] = {}
        self.pedidos: list[dict[str, Any]] = []

    def put_object(self, *, Bucket: str, Key: str, Body: bytes, **resto: Any) -> None:
        assert Bucket == "bucket-de-teste"
        self.pedidos.append({"Key": Key, **resto})
        self.objetos[Key] = Body

    def get_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        return {"Body": io.BytesIO(self.objetos[Key])}

    def list_objects_v2(self, *, Bucket: str, Prefix: str) -> dict[str, Any]:
        return {"Contents": [{"Key": k} for k in self.objetos if k.startswith(Prefix)]}

    def delete_object(self, *, Bucket: str, Key: str) -> None:
        del self.objetos[Key]


@pytest.fixture
def s3() -> S3:
    return S3("bucket-de-teste", S3Falso())


def _fake(s3: S3) -> S3Falso:
    assert isinstance(s3.cliente, S3Falso)
    return s3.cliente


def test_imagem_vai_para_o_s3_com_nome_uuid_e_criptografia(s3: S3) -> None:
    onde = s3.guardar(b"png")
    assert onde.arquivo is None and onde.s3_chave
    assert armazenamento.chave_do_nome(onde.s3_chave.removeprefix("novidades/")) == onde.s3_chave
    assert s3.ler(onde) == b"png"
    assert _fake(s3).pedidos[0]["ServerSideEncryption"] == "AES256" and _fake(s3).pedidos[0]["ContentType"] == "image/png"


@pytest.mark.parametrize("nome", ["../segredo.png", "x.png", "12345678-1234-1234-1234-123456789012.jpg", "../../12345678-1234-1234-1234-123456789012.png"])
def test_nome_que_nao_e_uuid_nao_vira_chave(nome: str) -> None:
    assert armazenamento.chave_do_nome(nome) is None


def test_sem_bucket_a_imagem_fica_na_pasta(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(armazenamento.VARIAVEL_DO_BUCKET, raising=False)
    guarda = armazenamento.do_ambiente(tmp_path / "geradas")
    onde = guarda.guardar(b"png")
    assert onde.arquivo and onde.arquivo.startswith("geradas/") and onde.s3_chave is None
    assert armazenamento.ler_imagem(onde.arquivo, None, pasta=tmp_path) == b"png"


@pytest.fixture
def pacote_enviado(s3: S3) -> Iterator[str]:
    r = _gerar(_Cliente([json.dumps(BOM)]))
    entrada = {"titulo_do_pr": "Título do PR", "descricao_do_pr": "Descrição", "trecho": "diff", "telas": list(TELAS)}
    chave = pacote.enviar(s3, r, pr_numero=9101, pr_url="https://github.com/x/y/pull/9101", commit_sha="abc", antes=b"a", depois=b"d", entrada=entrada)
    assert chave == "pendentes/pr-9101.json"
    yield chave
    with banco.conectar() as c:
        c.execute("delete from visor.novidades where pr_numero = 9101")
    novidades.esquecer()


def test_a_ci_nao_precisa_do_banco_e_o_visor_importa_o_pacote(s3: S3, pacote_enviado: str) -> None:
    assert [k for k in _fake(s3).objetos if k.startswith("novidades/")].__len__() == 2
    assert pacote.importar(s3) == 1
    assert pacote_enviado not in _fake(s3).objetos and "processados/pr-9101.json" in _fake(s3).objetos
    nov = novidades.ler_uma("tela-de-teste-da-novidade")
    assert nov is not None and nov.status == "rascunho"
    assert {i.papel for i in nov.imagens} == {"antes", "depois"} and all(i.s3_chave and not i.arquivo for i in nov.imagens)
    assert nov.imagens[0].nome_no_s3.endswith(".png")
    with banco.conectar() as c:
        linha = c.execute(
            "select entrada ->> 'titulo_do_pr', (select count(*) from visor.novidade_versoes where novidade_id = n.id) from visor.novidades n where pr_numero = 9101"
        ).fetchone()
    assert linha == ("Título do PR", 1)


def test_importar_de_novo_o_mesmo_pr_nao_duplica(s3: S3, pacote_enviado: str) -> None:
    assert pacote.importar(s3) == 1
    _fake(s3).objetos[pacote_enviado] = _fake(s3).objetos.pop("processados/pr-9101.json")
    assert pacote.importar(s3) == 0
    with banco.conectar() as c:
        assert c.execute("select count(*) from visor.novidades where pr_numero = 9101").fetchone() == (1,)


def test_pacote_com_dado_pessoal_nao_entra_e_nao_trava_os_outros(s3: S3, pacote_enviado: str) -> None:
    ruim = json.loads(_fake(s3).objetos[pacote_enviado])
    ruim["rascunho"]["conteudo"]["resumo"] = "Escreva para ana@exemplo.org"
    _fake(s3).objetos["pendentes/pr-9100.json"] = json.dumps(ruim).encode()
    _fake(s3).objetos["pendentes/pr-9099.json"] = b"nao e json"
    assert pacote.importar(s3) == 1  # só o bom
    assert "pendentes/pr-9100.json" in _fake(s3).objetos and "pendentes/pr-9099.json" in _fake(s3).objetos


def test_o_visor_so_importa_uma_vez_por_minuto_e_so_com_bucket(s3: S3, pacote_enviado: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(armazenamento.VARIAVEL_DO_BUCKET, raising=False)
    assert pacote.importar_se_preciso() == 0  # sem bucket e sem S3 injetado: nada a fazer
    monkeypatch.setattr(pacote, "_ultima", None)
    assert pacote.importar_se_preciso(agora=1000.0, s3=s3) == 1
    assert pacote.importar_se_preciso(agora=1010.0, s3=s3) == 0  # dentro do minuto
    assert pacote.importar_se_preciso(agora=1100.0, s3=s3) == 0  # já não há pendente


def test_importar_se_preciso_nao_levanta_erro_se_o_s3_falha(monkeypatch: pytest.MonkeyPatch) -> None:
    class Quebrado:
        def list_objects_v2(self, **_: Any) -> Any:
            raise RuntimeError("sem permissão")

    monkeypatch.setattr(pacote, "_ultima", None)
    assert pacote.importar_se_preciso(agora=5000.0, s3=S3("bucket-de-teste", Quebrado())) == 0


def test_a_ci_nao_envia_rascunho_com_problema(s3: S3) -> None:
    r = _gerar(_Cliente([json.dumps({**BOM, "resumo": "Escreva para ana@exemplo.org"})]))
    with pytest.raises(ValueError, match="não é enviado"):
        pacote.enviar(s3, r, pr_numero=9102, pr_url="", commit_sha="x", antes=None, depois=b"d")
    assert not _fake(s3).objetos


def test_pedir_outra_le_as_imagens_do_s3(s3: S3, pacote_enviado: str, monkeypatch: pytest.MonkeyPatch) -> None:
    pacote.importar(s3)
    monkeypatch.setenv(armazenamento.VARIAVEL_DO_BUCKET, "bucket-de-teste")
    monkeypatch.setattr(armazenamento, "S3", lambda bucket, cliente=None: S3(bucket, s3.cliente))
    cliente = _Cliente([json.dumps({**BOM, "titulo": "Tela de teste da novidade", "resumo": "Uma tela reúne tudo o que a equipe consultava."})])
    assert revisao.regerar("tela-de-teste-da-novidade", "mais curto", "p", cliente=cliente) == 2
    anexos = [c for c in cliente.pedidos[0]["messages"][0]["content"] if "image" in c]
    assert [a["image"]["source"]["bytes"] for a in anexos] == [b"a", b"d"]


def test_a_rota_entrega_so_imagem_conhecida_do_banco(s3: S3, pacote_enviado: str) -> None:
    pacote.importar(s3)
    nov = novidades.ler_uma("tela-de-teste-da-novidade")
    assert nov is not None
    app = Flask(__name__)
    imagens_das_novidades.instalar(app, guarda=s3)
    cliente = app.test_client()
    nome = nov.imagens[0].nome_no_s3
    resposta = cliente.get(f"/imagens-das-novidades/{nome}")
    assert resposta.status_code == 200 and resposta.mimetype == "image/png" and resposta.data in (b"a", b"d")
    assert resposta.headers["Cache-Control"].startswith("private")
    # um uuid que o banco não conhece, um nome que não é uuid e o objeto que sumiu do bucket
    assert cliente.get("/imagens-das-novidades/12345678-1234-1234-1234-123456789012.png").status_code == 404
    assert cliente.get("/imagens-das-novidades/segredo.png").status_code == 404
    del _fake(s3).objetos[nov.imagens[0].s3_chave]
    assert cliente.get(f"/imagens-das-novidades/{nome}").status_code == 404


def test_o_anuncio_usa_a_rota_para_imagem_do_s3(s3: S3, pacote_enviado: str) -> None:
    pacote.importar(s3)
    nov = novidades.ler_uma("tela-de-teste-da-novidade")
    assert nov is not None
    from painel.componentes.anuncio import anuncio

    texto = str(anuncio(nov))
    assert "/imagens-das-novidades/" in texto and "assets/novidades/None" not in texto
