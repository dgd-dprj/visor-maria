"""Tela Skills da Técnica, como no canvas (Skills.dc.html, 02/12): o que a Maria sabe fazer
em produção e as instruções que a equipe e a IA de desenvolvimento seguem na construção dela.

De cima para baixo: o filtro dos gráficos, quatro cartões, os módulos que estão no ar (fluxos,
subgrafos, funções de IA e integrações), as skills de desenvolvimento e dois quadros de texto.
Os módulos vêm da árvore do repositório no ramo do ambiente (main na produção, staging no
release); as skills, da pasta .claude da develop. O uso dos fluxos é a conta das conversas da
Gestão (componentes/conversas.py), para bater com as outras telas; o do Verde, a mesma leitura
hora a hora; o do WhatsApp e do email ao NUDECON, os eventos de envio. Subgrafos e funções de IA
não gravam evento de uso: ficam com "[n]", como no desenho, até a Maria registrar.

O que se clica, só nesta tela (`Escolha`): um grupo (cartão ou nome do grupo), um tipo e uma
situação da tabela. Clicar de novo no mesmo ponto, ou no x do filtro, tira a escolha.
"""

from __future__ import annotations

from collections import Counter
from concurrent.futures import Future
from datetime import date, datetime, timedelta
from functools import partial
from typing import Any, NamedTuple

import dash
from dash import ALL, Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import periodo
from painel.componentes import abas_dos_fluxos, conversas
from painel.componentes.blocos import aria, icone, lista_de_fontes, nota_de_fonte, texto_de_falha
from painel.componentes.cabecalho import registrar_calendario
from painel.componentes.formato import MESES, numero, sem_hifen
from painel.dados import fontes, obter_fonte
from painel.dados.modelo import (
    ENVIOS_DA_INTEGRACAO,
    FUSO,
    Ambiente,
    Estado,
    FerramentaDeDesenvolvimento,
    Leitura,
    MariaPorHora,
    ModulosDaMaria,
    UsoDaIntegracaoNoDia,
)
from painel.dados.telas import ler_ja

dash.register_page(__name__, path="/skills", name="Skills", order=7, title="Skills · Visor Maria")

ID_DO_AMBIENTE = "skills-ambiente"
ID_DO_PERIODO = "skills-periodo"
registrar_calendario(ID_DO_PERIODO)
CLIQUE = "skills-clique"

# O texto do canvas, sem hífen (regra do Visor): "construí-la" vira "na construção dela", e o
# nome do repositório vai como código.
APRESENTACAO: list[str | html.Code] = [
    "O que a aplicação sabe fazer em produção, e as instruções que a equipe e a IA de desenvolvimento seguem na construção dela. Lido do repositório ",
    html.Code("maria-langgraph-pp"),
    ".",
]

# Uma skill sem mudança há mais que isto pede revisão.
DIAS_PARA_REVISAR = 60
EM_DIA, REVISAR = "em-dia", "revisar"
SITUACAO = {EM_DIA: "Em dia", REVISAR: f"Revisar: mais de {DIAS_PARA_REVISAR} dias"}
TIPOS = ("Skill", "Agente", "Comando", "Gancho")

# Os grupos, na ordem do canvas: a chave do clique, o nome, o ícone.
GRUPOS = (
    ("fluxos", "Fluxos", "skl-fluxos"),
    ("subgrafos", "Subgrafos", "skl-subgrafos"),
    ("ia", "Funções de IA", "skl-ia"),
    ("integracoes", "Integrações", "skl-integracoes"),
)
NOME_DO_GRUPO = {chave: nome for chave, nome, _ in GRUPOS}

# O que cada módulo faz, nas palavras do canvas e na ordem dele. Um módulo novo entra
# depois destes, com "sem descrição ainda", até ganhar uma linha aqui.
DESCRICAO_DO_MODULO: dict[str, dict[str, str]] = {
    "fluxos": {
        "pessoa_presa": "situação de quem está preso",
        "violencia_domestica": "acolhimento e encaminhamento",
        "plano_saude": "negativas do plano de saúde",
        "padrao": "base comum dos fluxos",
    },
    "subgrafos": {
        "identificar_assistido": "acha a pessoa pelo RG ou processo",
        "cadastro_pessoa": "cadastra quem não está no Verde",
        "coletar_endereco": "pede e confere o endereço",
    },
    "ia": {
        "classificar_fluxos": "triagem por escrita livre",
        "classificar_necessidades": "o que a pessoa precisa",
        "desambiguar": "pergunta de novo quando não entende",
        "extrair": "tira dados da mensagem",
        "reescrever": "linguagem simples",
        "sumarizar": "resume para o atendimento humano",
        "tom": "ajusta o tom da resposta",
        "classificar": "classificação geral",
    },
    "integracoes": {
        "verde": "consultas de RG, processo e cadastro",
        "whatsapp": "envio direto pelo WhatsApp",
        "email_nudecon": "manda o caso ao NUDECON",
        "cliente_http": "base das chamadas de fora",
    },
}
# O fluxo de cada módulo (src/maria/fluxos/__init__.py); o padrão é a base, sem conversa própria.
FLUXO_DO_MODULO = {
    "pessoa_presa": "3df874f2-675a-4c43-9ec7-480f7c702f50",
    "violencia_domestica": "cabb2495-4e12-4f4a-9956-3d20649059bc",
    "plano_saude": "84433c84-4776-4b05-a5a0-af8012d8eced",
}
# Módulos que são base dos outros: a integração base não conta no cartão, e o uso é "sem uso próprio" (o canvas usa um travessão, que o Visor não mostra).
BASES = frozenset({"padrao", "cliente_http"})
NOME_DA_INTEGRACAO = {"verde": "Verde", "whatsapp": "WhatsApp", "email_nudecon": "email NUDECON"}
NOME_DA_REGIAO = {"sa-east-1": "São Paulo", "us-east-1": "Virgínia"}

# As ferramentas da pasta .claude, nas palavras e na ordem do canvas. Uma nova entra depois
# das do mesmo tipo, com a primeira frase da descrição dela.
DESCRICAO_DA_FERRAMENTA = {
    "padroes-branch": "Nome e fluxo de branch; usada antes de criar qualquer branch",
    "padroes-pull-request": "Destino, título, template e merge de PR",
    "padroes-issues": "Estrutura e checklist obrigatório das issues",
    "padroes-commits": "Mensagem de commit em português com emoji",
    "code-reviewer": "Revisa o diff antes de abrir ou mergear: convenção, dado sensível, segredo, teste",
    "diagram-specialist": "Diagramas de fluxo e arquitetura para docs, issues e PRs",
    "release": "Abre o PR de release da develop para a main, com merge commit",
    "block-secrets": "Impede que um segredo entre num arquivo",
    "typecheck-after-edit": "Confere os tipos depois de cada edição",
}
ORDEM_DA_FERRAMENTA = {nome: i for i, nome in enumerate(DESCRICAO_DA_FERRAMENTA)}

# As cores do uso, como no canvas.
BOM, ATENCAO, SUAVE = "bom", "atencao", "suave"


# ── O que se escolheu ────────────────────────────────────────────────────────


class Escolha(NamedTuple):
    grupo: str | None = None
    tipo: str | None = None
    sit: str | None = None

    @staticmethod
    def de(guardado: Any) -> Escolha:
        if not isinstance(guardado, dict):
            return Escolha()
        grupo, tipo, sit = guardado.get("grupo"), guardado.get("tipo"), guardado.get("sit")
        return Escolha(grupo if grupo in NOME_DO_GRUPO else None, tipo if tipo in TIPOS else None, sit if sit in SITUACAO else None)

    def guardar(self) -> dict[str, Any]:
        return self._asdict()


def proxima(atual: Escolha, gatilho: Any) -> Escolha:
    """A escolha depois de um clique. O mesmo ponto de novo tira o filtro."""
    if not isinstance(gatilho, dict):
        return atual
    o, v = gatilho.get("o"), str(gatilho.get("v", ""))
    if o == "grupo" and v in NOME_DO_GRUPO:
        return atual._replace(grupo=None if atual.grupo == v else v)
    if o == "tipo" and v in TIPOS:
        return atual._replace(tipo=None if atual.tipo == v else v)
    if o == "sit" and v in SITUACAO:
        return atual._replace(sit=None if atual.sit == v else v)
    if o == "tirar":
        return atual._replace(**{v: None}) if v in Escolha._fields else Escolha()
    return atual


# ── As leituras ──────────────────────────────────────────────────────────────


class Leituras(NamedTuple):
    agora: datetime
    ambiente: Ambiente
    periodo: periodo.Periodo
    modulos: Leitura[ModulosDaMaria]
    ferramentas: Leitura[list[FerramentaDeDesenvolvimento]]
    horas: Leitura[MariaPorHora]
    integracoes: Leitura[list[UsoDaIntegracaoNoDia]]

    def todas(self) -> list[Leitura[Any]]:
        return [self.modulos, self.ferramentas, self.horas, self.integracoes]

    @property
    def dias(self) -> list[date]:
        """Os dias do período que os logs ainda guardam."""
        guardados = set(conversas.trinta(self.agora))
        return [d for d in self.periodo.dias if d in guardados]


def ler(ambiente: str | None, escolha: str | None, data: str | None, mes: str | None) -> Leituras:
    agora = datetime.now(FUSO)
    qual = Ambiente(ambiente) if ambiente in {a.value for a in Ambiente} else Ambiente.PRODUCAO
    p = periodo.montar(escolha or periodo.Escolha.TRINTA_DIAS, data, agora, mes)
    fonte = obter_fonte()
    pedidos: list[Future[Any]] = [
        ler_ja(partial(fonte.modulos_da_maria, qual)),
        ler_ja(fonte.ferramentas_de_desenvolvimento),
        ler_ja(partial(fonte.maria_por_hora, qual)),
        ler_ja(partial(fonte.integracoes_por_dia, qual)),
    ]
    modulos, ferramentas, horas, integracoes = (f.result() for f in pedidos)
    return Leituras(agora, qual, p, modulos, ferramentas, horas, integracoes)


# ── As contas ────────────────────────────────────────────────────────────────


def _ok[T](leitura: Leitura[T]) -> T | None:
    return leitura.valor if leitura.estado is Estado.OK else None


def _quando(dados: Leituras) -> str:
    """O período em palavras, depois do número: "em 30 dias", "hoje", "em novembro de 2026", "em 01/12"."""
    p = dados.periodo
    if p.escolha in (periodo.Escolha.SETE_DIAS, periodo.Escolha.QUINZE_DIAS, periodo.Escolha.TRINTA_DIAS):
        return f"em {len(p.dias)} dias"
    if p.escolha is periodo.Escolha.MES:
        return f"em {MESES[p.primeiro_dia.month - 1]} de {p.primeiro_dia.year}"
    return "hoje" if p.termina_hoje else f"em {p.ultimo_dia:%d/%m}"


def _de_quando(dados: Leituras) -> str:
    """O período no subtítulo: "dos últimos 30 dias", "de hoje", "de novembro de 2026", "de 01/12"."""
    p = dados.periodo
    if p.escolha in (periodo.Escolha.SETE_DIAS, periodo.Escolha.QUINZE_DIAS, periodo.Escolha.TRINTA_DIAS):
        return f"dos últimos {len(p.dias)} dias"
    if p.escolha is periodo.Escolha.MES:
        return f"de {MESES[p.primeiro_dia.month - 1]} de {p.primeiro_dia.year}"
    return "de hoje" if p.termina_hoje else f"de {p.ultimo_dia:%d/%m}"


def _modulos(modulos: ModulosDaMaria, grupo: str) -> list[str]:
    """Os módulos do grupo: os do canvas na ordem dele, e depois os novos."""
    lidos = {"fluxos": modulos.fluxos, "subgrafos": modulos.subgrafos, "ia": modulos.funcoes_de_ia, "integracoes": modulos.integracoes}[grupo]
    conhecidos = [m for m in DESCRICAO_DO_MODULO[grupo] if m in lidos]
    return conhecidos + sorted(set(lidos) - set(conhecidos))


def conversas_do_fluxo(dados: Leituras, modulo: str) -> int | None:
    """As conversas que começaram no fluxo, no período; None sem a leitura ou sem o fluxo do módulo."""
    horas = _ok(dados.horas)
    if horas is None or modulo not in FLUXO_DO_MODULO:
        return None
    return conversas.somar(conversas.por_dia(horas, FLUXO_DO_MODULO[modulo]), dados.dias).comecaram


def envios(dados: Leituras, integracao: str) -> tuple[int, int] | None:
    """Os envios que chegaram e os que falharam, no período; None sem a leitura."""
    if dados.integracoes.estado is Estado.INDISPONIVEL:
        return None
    chegou, falhou = ENVIOS_DA_INTEGRACAO[integracao]
    dias = set(dados.dias)
    vezes: Counter[str] = Counter()
    for u in dados.integracoes.valor or []:
        if u.dia in dias:
            vezes[u.evento] += u.vezes
    return sum(vezes[e] for e in chegou), sum(vezes[e] for e in falhou)


def consultas_ao_verde(dados: Leituras) -> Counter[str] | None:
    horas = _ok(dados.horas)
    if horas is None:
        return None
    return conversas.somar_motivos(conversas.verde_por_dia(horas), dados.dias)


def _plural(n: int, um: str, varios: str) -> str:
    return f"{numero(n)} {um if n == 1 else varios}"


def uso(dados: Leituras, grupo: str, modulo: str) -> tuple[str, str]:
    """O uso de um módulo no período, e a cor."""
    if modulo in BASES:
        return "sem uso próprio", SUAVE
    if grupo == "fluxos":
        n = conversas_do_fluxo(dados, modulo)
        if n is None:
            return "[n] conversas", SUAVE
        return (_plural(n, "conversa", "conversas"), BOM) if n else ("sem uso", SUAVE)
    if grupo == "integracoes" and modulo == "verde":
        verde = consultas_ao_verde(dados)
        if verde is None:
            return "[n] aceitas", SUAVE
        total = sum(verde.values())
        if not total:
            return f"sem uso {_quando(dados)}", SUAVE
        # A mesma régua da Gestão: mais de 10% recusadas marca o dia do Verde.
        tom = ATENCAO if verde["recusadas"] / total > conversas.RECUSA_QUE_MARCA else BOM
        return f"{conversas.parte(verde['aceitas'], total)} aceitas {_quando(dados)}", tom
    if grupo == "integracoes" and modulo in ENVIOS_DA_INTEGRACAO:
        lido = envios(dados, modulo)
        if lido is None:
            return "[n] envios", SUAVE
        chegaram, falharam = lido
        if not chegaram and not falharam:
            return f"sem uso {_quando(dados)}", SUAVE
        texto = _plural(chegaram, "envio", "envios")
        return (f"{texto}, {numero(falharam)} {'falhou' if falharam == 1 else 'falharam'}", ATENCAO) if falharam else (texto, BOM)
    return "[n] usos", SUAVE


def situacao(ferramenta: FerramentaDeDesenvolvimento, agora: datetime) -> str:
    return REVISAR if agora - ferramenta.mudou_em > timedelta(days=DIAS_PARA_REVISAR) else EM_DIA


def ordenar(ferramentas: list[FerramentaDeDesenvolvimento]) -> list[FerramentaDeDesenvolvimento]:
    """Por tipo; dentro do tipo, as do canvas na ordem dele, e depois as novas, da mais recente."""

    def chave(f: FerramentaDeDesenvolvimento) -> tuple[int, int, float, str]:
        tipo = TIPOS.index(f.tipo) if f.tipo in TIPOS else len(TIPOS)
        return tipo, ORDEM_DA_FERRAMENTA.get(f.nome, len(ORDEM_DA_FERRAMENTA)), -f.mudou_em.timestamp(), f.nome

    return sorted(ferramentas, key=chave)


# ── O filtro dos gráficos ────────────────────────────────────────────────────


def _filtro(escolha: Escolha) -> html.Section:
    tirar: list[tuple[str, str, str]] = []
    if escolha.grupo:
        tirar.append(("grupo", f"Em produção: {NOME_DO_GRUPO[escolha.grupo]}", "Tirar o filtro do grupo"))
    if escolha.tipo:
        tirar.append(("tipo", f"Tipo: {escolha.tipo}", "Tirar o filtro do tipo"))
    if escolha.sit:
        tirar.append(("sit", "Em dia" if escolha.sit == EM_DIA else "Precisam de revisão", "Tirar o filtro da situação"))
    chips: list[Any] = [
        html.Button(
            [texto, html.Span("×", className="flx-chip-x", **aria(hidden="true"))],
            id={"tipo": CLIQUE, "o": "tirar", "v": campo, "k": ""},
            n_clicks=0,
            className="flx-chip",
            **aria(label=rotulo),
        )
        for campo, texto, rotulo in tirar
    ]
    if tirar:
        chips.append(html.Button("Limpar", id={"tipo": CLIQUE, "o": "tirar", "v": "tudo", "k": ""}, n_clicks=0, className="flx-limpar"))
    dica = "Clique de novo no mesmo item, ou no x, para tirar." if tirar else "Clique num quadro, num grupo, num tipo ou numa situação para filtrar a tela."
    return html.Section(
        [html.Span("FILTRO DOS GRÁFICOS", className="flx-filtro-rotulo"), *chips, html.Span(dica, className="flx-filtro-dica")],
        className="flx-filtro",
        **aria(label="Filtro dos gráficos"),
    )


def _botao(o: str, v: str, k: str, filhos: Any, classe: str, escolhido: bool, dica: str) -> html.Button:
    return html.Button(
        filhos,
        id={"tipo": CLIQUE, "o": o, "v": v, "k": k},
        n_clicks=0,
        className=classe + (" escolhido" if escolhido else ""),
        title=dica,
        **aria(pressed="true" if escolhido else "false"),
    )


def _dica(escolhido: bool, ver: str) -> str:
    return "Clique para tirar o filtro" if escolhido else ver


# ── Os cartões ───────────────────────────────────────────────────────────────


def _numero(valor: int | None) -> html.Span:
    if valor is None:
        return html.Span("[n]", className="skl-cartao-n skl-falta")
    return html.Span(numero(valor), className="skl-cartao-n")


def _junto(nomes: list[str]) -> str:
    return nomes[0] if len(nomes) == 1 else f"{', '.join(nomes[:-1])} e {nomes[-1]}"


def _cartoes(dados: Leituras, escolha: Escolha) -> html.Section:
    modulos = _ok(dados.modulos)
    ferramentas = _ok(dados.ferramentas)
    # Como no canvas: o cartão dos fluxos conta os 4 módulos (com o padrão); o das integrações, só
    # as 3 de fora (sem o cliente_http, que é a base delas).
    fluxos = _modulos(modulos, "fluxos") if modulos else None
    integracoes = [m for m in _modulos(modulos, "integracoes") if m not in BASES] if modulos else None
    if fluxos is None:
        sub_fluxos = "[n] usados"
    else:
        usados = sum(1 for m in fluxos if conversas_do_fluxo(dados, m))
        sub_fluxos = f"{'[n]' if dados.horas.estado is Estado.INDISPONIVEL else numero(usados)} {'usado' if usados == 1 else 'usados'} {abas_dos_fluxos.no_ambiente(dados.ambiente)} {_quando(dados)}"
    modelo = fontes.MODELO_DO[dados.ambiente].split(".")[0].capitalize()
    regiao = NOME_DA_REGIAO.get(fontes.REGIAO[dados.ambiente], fontes.REGIAO[dados.ambiente])
    sub_integracoes = _junto([NOME_DA_INTEGRACAO.get(m, m) for m in integracoes]) if integracoes else "nenhuma lida"
    if ferramentas is None:
        sub_dev, tom_dev = "[n] sem revisão", SUAVE
    else:
        velhas = sum(1 for f in ferramentas if situacao(f, dados.agora) == REVISAR)
        sub_dev = f"{numero(velhas)} sem revisão há mais de {DIAS_PARA_REVISAR} dias"
        tom_dev = ATENCAO if velhas else SUAVE
    cartoes = []
    for chave, titulo, valor, sub, tom in (
        ("fluxos", "Fluxos de atendimento", None if fluxos is None else len(fluxos), sub_fluxos, SUAVE),
        ("ia", "Funções de IA", len(modulos.funcoes_de_ia) if modulos else None, f"modelo {modelo}, em {regiao}", SUAVE),
        ("integracoes", "Integrações", None if integracoes is None else len(integracoes), sub_integracoes, SUAVE),
    ):
        escolhido = escolha.grupo == chave
        filhos = [html.Span(titulo, className="skl-cartao-titulo"), _numero(valor), html.Span(sub, className=f"skl-cartao-sub tom-skl-{tom}")]
        cartoes.append(_botao("grupo", chave, "cartao", filhos, "skl-cartao", escolhido, _dica(escolhido, f"Clique para ver só {NOME_DO_GRUPO[chave]}")))
    escolhido = escolha.sit == REVISAR
    filhos = [
        html.Span("Skills de desenvolvimento", className="skl-cartao-titulo"),
        _numero(None if ferramentas is None else len(ferramentas)),
        html.Span(sub_dev, className=f"skl-cartao-sub tom-skl-{tom_dev}"),
    ]
    cartoes.append(_botao("sit", REVISAR, "cartao", filhos, "skl-cartao", escolhido, _dica(escolhido, "Clique para ver as que precisam de revisão")))
    return html.Section(cartoes, className="skl-cartoes", **aria(label="Resumo"))


def _secao(dados: Leituras, leituras: list[Leitura[Any]], filhos: list[Any], classe: str, rotulo: str) -> html.Section:
    """Um quadro da tela, com a fonte e a hora da leitura no pé (escondido nas telas do desenho)."""
    return html.Section([*filhos, html.Footer(nota_de_fonte(leituras, dados.agora), className="quadro-pe")], className=f"quadro {classe}", **aria(label=rotulo))


# ── O que a Maria sabe fazer ─────────────────────────────────────────────────


def _item(dados: Leituras, grupo: str, modulo: str) -> html.Li:
    texto, tom = uso(dados, grupo, modulo)
    descricao = DESCRICAO_DO_MODULO[grupo].get(modulo)
    return html.Li(
        [
            html.Div([html.Code(modulo), html.Span(texto, className=f"skl-uso tom-skl-{tom}")], className="skl-item-topo"),
            html.Span(descricao or "sem descrição ainda", className="skl-item-desc" + ("" if descricao else " skl-falta")),
        ],
        className="skl-item",
    )


def _producao(dados: Leituras, escolha: Escolha) -> html.Section:
    onde = "em produção" if dados.ambiente is Ambiente.PRODUCAO else "no release"
    topo = html.Div(
        [html.H2(f"O que a Maria sabe fazer {onde}"), html.Span(f"uso e falhas {_de_quando(dados)}", className="skl-sub")],
        className="skl-quadro-topo",
    )
    modulos = _ok(dados.modulos)
    if modulos is None:
        corpo: Any = (
            texto_de_falha(dados.modulos) if dados.modulos.estado is Estado.INDISPONIVEL else html.P("Nenhum módulo lido no ramo.", className="texto-vazio")
        )
        return _secao(dados, [dados.modulos], [topo, corpo], "skl-quadro", "Habilidades em produção")
    grupos = []
    for chave, nome, nome_do_icone in GRUPOS:
        if escolha.grupo and escolha.grupo != chave:
            continue
        escolhido = escolha.grupo == chave
        grupos.append(
            html.Div(
                [
                    html.Div(
                        [
                            html.Span(icone(nome_do_icone), className="skl-grupo-icone"),
                            _botao("grupo", chave, "grupo", nome, "skl-grupo-nome", escolhido, _dica(escolhido, f"Clique para ver só {nome}")),
                        ],
                        className="skl-grupo-topo",
                    ),
                    html.Ul([_item(dados, chave, m) for m in _modulos(modulos, chave)], className="skl-itens"),
                ],
                className="skl-grupo" + (" escolhido" if escolhido else ""),
            )
        )
    leituras = [dados.modulos, dados.horas, dados.integracoes]
    return _secao(dados, leituras, [topo, html.Div(grupos, className="skl-grupos")], "skl-quadro", "Habilidades em produção")


# ── As skills de desenvolvimento ─────────────────────────────────────────────


def _linha(ferramenta: FerramentaDeDesenvolvimento, escolha: Escolha, agora: datetime) -> html.Tr:
    sit = situacao(ferramenta, agora)
    tipo_escolhido, sit_escolhida = escolha.tipo == ferramenta.tipo, escolha.sit == sit
    return html.Tr(
        [
            html.Td(html.Code(ferramenta.nome)),
            html.Td(
                _botao(
                    "tipo",
                    ferramenta.tipo,
                    ferramenta.nome,
                    ferramenta.tipo,
                    "skl-tipo",
                    tipo_escolhido,
                    _dica(tipo_escolhido, f"Clique para ver só {ferramenta.tipo}"),
                )
            ),
            html.Td(DESCRICAO_DA_FERRAMENTA.get(ferramenta.nome) or sem_hifen(ferramenta.descricao) or "sem descrição", className="skl-para-que"),
            html.Td(f"{ferramenta.mudou_em:%d/%m/%Y}", className="skl-data"),
            html.Td(
                _botao(
                    "sit",
                    sit,
                    ferramenta.nome,
                    SITUACAO[sit],
                    f"skl-sit skl-sit-{sit}",
                    sit_escolhida,
                    _dica(sit_escolhida, f"Clique para ver só {SITUACAO[sit].lower()}"),
                )
            ),
        ]
    )


def _desenvolvimento(dados: Leituras, escolha: Escolha) -> html.Section:
    topo = html.Div(
        [html.H2("Skills de desenvolvimento"), html.Span("pasta .claude do repositório · usadas pelo Claude Code da equipe", className="skl-sub")],
        className="skl-quadro-topo",
    )
    if dados.ferramentas.estado is Estado.INDISPONIVEL:
        return _secao(dados, [dados.ferramentas], [topo, texto_de_falha(dados.ferramentas)], "skl-quadro skl-quadro-dev", "Skills de desenvolvimento")
    ferramentas = [
        f
        for f in ordenar(dados.ferramentas.valor or [])
        if (not escolha.tipo or f.tipo == escolha.tipo) and (not escolha.sit or situacao(f, dados.agora) == escolha.sit)
    ]
    cabeca = html.Thead(html.Tr([html.Th(t) for t in ("Nome", "Tipo", "Para quê", "Última mudança", "Situação")]))
    tabela = html.Div(html.Table([cabeca, html.Tbody([_linha(f, escolha, dados.agora) for f in ferramentas])], className="skl-tabela"), className="skl-rolagem")
    pecas: list[Any] = [topo, tabela]
    if not ferramentas:
        vazio = "Nenhuma skill de desenvolvimento com esse filtro." if dados.ferramentas.valor else "Nenhuma skill de desenvolvimento na pasta .claude."
        pecas.append(html.Span(vazio, className="skl-vazio"))
    return _secao(dados, [dados.ferramentas], pecas, "skl-quadro skl-quadro-dev", "Skills de desenvolvimento")


def _rodape() -> html.Section:
    return html.Section(
        [
            html.Div(
                [
                    html.Span("POR QUE ISSO IMPORTA", className="skl-escuro-rotulo"),
                    html.P(
                        "Mostra, num lugar só, o que cada aplicação sabe fazer e as regras que a IA de desenvolvimento segue. "
                        "Quando uma skill muda, a mudança aparece em Acessos e mudanças."
                    ),
                ],
                className="skl-escuro",
            ),
            html.Div(
                [
                    html.H2("Para outras aplicações"),
                    html.P(
                        "O Visor lê a pasta .claude e a lista de módulos declarada no visor.yaml de cada repositório. "
                        "Aplicação sem skills mostra só as habilidades de produção."
                    ),
                ],
                className="skl-claro",
            ),
        ],
        className="skl-rodape",
    )


# ── A tela ───────────────────────────────────────────────────────────────────


def corpo(dados: Leituras, escolha: Escolha) -> list[Any]:
    return [_filtro(escolha), _cartoes(dados, escolha), _producao(dados, escolha), _desenvolvimento(dados, escolha), _rodape()]


def layout(**_: str) -> html.Div:
    dados = ler(None, None, None, None)
    return html.Div(
        [
            abas_dos_fluxos.topo(["Maria", "Técnica", "Skills"], ID_DO_AMBIENTE, ID_DO_PERIODO, dados.agora),
            html.Header([html.H1("Skills", className="tela-nome"), html.P(APRESENTACAO, className="tela-pergunta")], className="flx-cabecalho skl-cabecalho"),
            dcc.Store(id="skl-escolha", data=Escolha().guardar()),
            html.Div(corpo(dados, Escolha()), id="skl-corpo", className="tela-corpo flx-corpo skl-corpo"),
            html.Div(lista_de_fontes(dados.todas(), dados.agora), id="skl-fontes"),
        ],
        className="tela tela-larga tela-porapp flx-tela skl-tela",
    )


@callback(
    Output(f"{ID_DO_PERIODO}-texto", "children"),
    Output(f"{ID_DO_PERIODO}-caixa-da-data", "hidden"),
    Output(f"{ID_DO_PERIODO}-caixa-do-mes", "hidden"),
    Output("skl-corpo", "children"),
    Output("skl-fontes", "children"),
    Input("relogio", "n_intervals"),
    Input(ID_DO_AMBIENTE, "value"),
    Input(ID_DO_PERIODO, "value"),
    Input(f"{ID_DO_PERIODO}-data", "value"),
    Input(f"{ID_DO_PERIODO}-mes", "value"),
    Input("skl-escolha", "data"),
)
def atualizar(_: int | None, ambiente: str | None, escolha: str | None, data: str | None, mes: str | None, da_tela: Any) -> tuple[Any, ...]:
    dados = ler(ambiente, escolha, data, mes)
    return (
        periodo.descrever(dados.periodo),
        escolha != "data",
        escolha != "mes",
        corpo(dados, Escolha.de(da_tela)),
        lista_de_fontes(dados.todas(), dados.agora),
    )


@callback(
    Output("skl-escolha", "data"),
    Input({"tipo": CLIQUE, "o": ALL, "v": ALL, "k": ALL}, "n_clicks"),
    State("skl-escolha", "data"),
    prevent_initial_call=True,
)
def escolher(_cliques: list[Any], guardado: Any) -> Any:
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    # Um botão que acabou de nascer na tela redesenhada também dispara, sem clique.
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    return proxima(Escolha.de(guardado), gatilho).guardar()
