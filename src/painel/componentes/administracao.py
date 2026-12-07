"""Quem está vendo uma tela só da administração (Conversas e Análise do tom, 07/12): a lista
`/visor-maria/emails-administracao`, conferida a cada pedido. Fora de uma requisição (testes) e na máquina sem
login, quem está na tela é da administração."""

from __future__ import annotations

from typing import NamedTuple

import flask
from dash import html

from painel import conector_ia, login
from painel.componentes.blocos import aria, icone
from painel.componentes.formato import lista
from painel.dados import fontes


class QuemVe(NamedTuple):
    administracao: bool
    email: str
    # Os primeiros nomes da administração, para o selo; None sem a lista (antes do apply).
    nomes: tuple[str, ...] | None


def quem_ve() -> QuemVe:
    email = str(flask.session.get("email") or "") if flask.has_request_context() and login.login_ligado() else ""
    lista_da_adm = conector_ia.lista_da_administracao() if flask.has_request_context() and login.login_ligado() else None
    nomes = tuple(sorted(fontes.primeiro_nome(e) for e in lista_da_adm)) if lista_da_adm else None
    return QuemVe(conector_ia.eh_administracao(email or None), email, nomes)


def registrar(evento: str, detalhe: str, ve: QuemVe) -> None:
    """A linha `visor_quem` de quem fez algo nestas telas: o email e o detalhe (o chatId ou uma contagem)."""
    login.registrar_quem(evento, detalhe, conector_ia.ADMINISTRACAO, ve.email)


def so_administracao(ve: QuemVe, titulo: str) -> html.Section:
    texto = "Esta tela aparece só para a administração: o texto das conversas é dado sensível, inclusive de vítimas de violência."
    if ve.nomes is None and login.login_ligado():
        texto += " A lista da administração ainda não existe no Parameter Store (infra/painel/governanca.tf)."
    return html.Section([html.H2(titulo), html.P(texto, className="cnv-vazio")], className="cnv-quadro", **aria(label=titulo))


def selo(ve: QuemVe) -> html.Span:
    texto = f"Só administração: {lista(list(ve.nomes))}" if ve.nomes else "Só administração"
    return html.Span([icone("cadeado"), texto], className="gov-selo")
