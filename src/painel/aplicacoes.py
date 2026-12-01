"""As aplicações da DGD e o estado de cada uma, pelas leituras do Visor (layout novo, 30/11).

A Visão geral (um cartão por aplicação) e a tela de cada aplicação (/gestao/<chave>) usam
as mesmas regras, daqui, para o estado de uma bater com o da outra:
- Maria: atenção se a credencial do Verde vence em até 14 dias, se menos de 90% das
  consultas ao Verde de hoje foram aceitas ou se a API não tem container saudável;
- Email NUDECON e CoiLab: atenção com qualquer erro nos 7 dias;
- Painéis: só em parte, porque só o banco aparece;
- Autoriza Maria: sem leitura, porque nada dela aparece nas métricas.
"""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from functools import partial
from typing import Any, NamedTuple

from dash import html

from painel import periodo
from painel.componentes.formato import MESES, data_curta, numero
from painel.dados import obter_fonte
from painel.dados.fontes import DIAS_DAS_APLICACOES
from painel.dados.modelo import (
    FUSO,
    Ambiente,
    ContagemPorDia,
    Credencial,
    Destino,
    EncaminhamentoNoDia,
    Estado,
    GastoDaConta,
    GrupoDeLog,
    Leitura,
    RecursoDaAplicacao,
    ResumoDoDia,
    SaudeServico,
)
from painel.dados.telas import ler_ja

ORDEM = ("maria", "email", "autoriza", "paineis", "coilab")
NOMES = {"maria": "Maria", "email": "Email NUDECON", "autoriza": "Autoriza Maria", "paineis": "Painéis Analíticos", "coilab": "CoiLab Web"}
SIGLAS = {"maria": "MARIA", "email": "EMAIL NUDECON", "autoriza": "AUTORIZA MARIA", "paineis": "PAINÉIS ANALÍTICOS", "coilab": "COILAB WEB"}
TIPOS = {
    "maria": "IA generativa · conversa com fluxos · integrações",
    "email": "envio de mensagens · integrações",
    "autoriza": "usuários e login · integrações",
    "paineis": "dados e painéis · usuários e login",
    "coilab": "usuários e login",
}
ICONES = {"maria": "conversa", "email": "carta", "autoriza": "escudo", "paineis": "resultado", "coilab": "certo"}
ESTADOS = {"ok": "funcionando", "atencao": "atenção", "parcial": "só em parte", "sem": "sem leitura"}
# O que cada aplicação faz, como a pessoa que lê a Gestão entende.
O_QUE_FAZ = {
    "maria": "Atende pelo WhatsApp quem procura notícia de uma pessoa presa, de uma vítima de violência doméstica ou de um problema com plano de saúde.",
    "email": "Envia ao NUDECON, por email, os casos que a Maria encaminha.",
    "autoriza": "Faz o login pelo GOV.BR para os sistemas da DGD.",
    "paineis": "Mostra os painéis de dados da DGD.",
    "coilab": "Organiza projetos e tarefas da equipe.",
}
# Nome de recurso da AWS ("maria-email-nudecon"): vai em código, e não como texto lido.
NOME_TECNICO = re.compile(r"([a-z0-9]+(?:[-_][a-z0-9]+)+)")


def codigo(texto: str) -> list[Any]:
    """O texto com cada nome de recurso da AWS em código."""
    return [html.Code(parte) if i % 2 else parte for i, parte in enumerate(NOME_TECNICO.split(texto)) if parte]


class Leituras(NamedTuple):
    agora: datetime
    periodo: periodo.Periodo
    por_dia: Leitura[list[ContagemPorDia]]
    destinos: Leitura[list[EncaminhamentoNoDia]]
    aplicacoes: Leitura[list[RecursoDaAplicacao]]
    saude: dict[Ambiente, Leitura[SaudeServico]]
    credencial: Leitura[Credencial]
    hoje: Leitura[ResumoDoDia]
    dia: date | None = None  # o dia escolhido no gráfico da Maria
    gasto: Leitura[GastoDaConta] | None = None  # o gasto da conta inteira (Cost Explorer)
    logs: Leitura[list[GrupoDeLog]] | None = None  # quanto cada grupo de log das aplicações guarda

    def todas(self) -> list[Leitura[Any]]:
        return [
            self.por_dia,
            self.destinos,
            self.aplicacoes,
            *self.saude.values(),
            self.credencial,
            self.hoje,
            *([self.gasto] if self.gasto else []),
            *([self.logs] if self.logs else []),
        ]


def ler(escolha: str | None, data: str | None, mes: str | None, dia: date | None = None) -> Leituras:
    agora = datetime.now(FUSO)
    fonte = obter_fonte()
    por_dia = ler_ja(lambda: fonte.atendimentos_por_dia(Ambiente.PRODUCAO))
    destinos = ler_ja(lambda: fonte.encaminhamentos_por_dia(Ambiente.PRODUCAO))
    aplicacoes = ler_ja(fonte.aplicacoes_da_dgd)
    saude = {a: ler_ja(partial(fonte.saude_servico, a)) for a in Ambiente}
    credencial = ler_ja(lambda: fonte.credencial(Ambiente.PRODUCAO))
    hoje = ler_ja(lambda: fonte.resumo_do_dia(Ambiente.PRODUCAO))
    gasto = ler_ja(fonte.gasto_da_conta)
    logs = ler_ja(fonte.grupos_de_log)
    return Leituras(
        agora,
        periodo.montar(escolha or periodo.Escolha.TRINTA_DIAS, data, agora, mes),
        por_dia.result(),
        destinos.result(),
        aplicacoes.result(),
        {a: f.result() for a, f in saude.items()},
        credencial.result(),
        hoje.result(),
        dia,
        gasto.result(),
        logs.result(),
    )


class Cartao(NamedTuple):
    chave: str
    estado: str  # "ok", "atencao", "parcial" ou "sem"
    numeros: list[tuple[str, str, str]]  # (valor, rótulo, tom)
    checagens: list[tuple[str, str, str]]  # (situação "ok", "atencao", "erro" ou "sem", nome, detalhe)
    frase: str
    leituras: list[Leitura[Any]]
    extra: Any = None  # o gráfico da Maria, na Visão geral


def recursos_de(dados: Leituras, aplicacao: str) -> list[RecursoDaAplicacao] | None:
    if dados.aplicacoes.estado is not Estado.OK or dados.aplicacoes.valor is None:
        return None
    return [r for r in dados.aplicacoes.valor if r.aplicacao == aplicacao]


def dias(dados: Leituras) -> set[date]:
    """Os dias dos números da Maria: o escolhido no gráfico, ou os do período."""
    return {dados.dia} if dados.dia else set(dados.periodo.dias)


def rotulo(dados: Leituras) -> str:
    """O período dos números da Maria, curto como no canvas: "de 02/11 a 01/12", "em 01/12",
    "em novembro de 2026" (sem a hora, 01/12)."""
    if dados.dia:
        return f"em {data_curta(datetime.combine(dados.dia, time(12), tzinfo=FUSO))}"
    p = dados.periodo
    if p.escolha is periodo.Escolha.MES:
        return f"em {MESES[p.primeiro_dia.month - 1]} de {p.primeiro_dia.year}"
    if p.primeiro_dia == p.ultimo_dia:
        return f"em {p.ultimo_dia:%d/%m}"
    return f"de {p.primeiro_dia:%d/%m} a {p.ultimo_dia:%d/%m}"


class NumerosDaMaria(NamedTuple):
    conversas: int  # que começaram no período
    concluidas: int  # terminaram na Maria
    humano: int  # foram ao atendimento humano
    pararam: int  # começaram e não terminaram


def numeros_da_maria(dados: Leituras) -> NumerosDaMaria | None:
    """Os números da Maria no período, como no canvas: as partes contam sobre as conversas que
    começaram. None se faltar a leitura das conversas ou dos destinos."""
    if dados.por_dia.estado is not Estado.OK or dados.por_dia.valor is None or dados.destinos.estado is not Estado.OK or dados.destinos.valor is None:
        return None
    os_dias = dias(dados)
    do_periodo = [d for d in dados.por_dia.valor if d.dia in os_dias]
    conversas = sum(d.comecaram for d in do_periodo)
    pararam = max(conversas - sum(d.terminaram for d in do_periodo), 0)
    por_destino = {d: sum(e.atendimentos for e in dados.destinos.valor if e.dia in os_dias and e.destino is d) for d in Destino}
    return NumerosDaMaria(conversas, por_destino[Destino.IA], por_destino[Destino.HUMANO], pararam)


def parte(n: int, total: int) -> str:
    return f"{round(100 * n / total)}%" if total else "nenhuma"


def cartao_da_maria(dados: Leituras, extra: Any = None) -> Cartao:
    o_rotulo = rotulo(dados)
    leituras: list[Leitura[Any]] = [dados.por_dia, dados.destinos, *dados.saude.values(), dados.credencial, dados.hoje, dados.aplicacoes]
    n = numeros_da_maria(dados)
    numeros: list[tuple[str, str, str]] = (
        [
            (numero(n.conversas), f"conversas {o_rotulo}", "bom"),
            (parte(n.concluidas, n.conversas), "concluídas na Maria", "bom"),
            (parte(n.humano, n.conversas), "atendimento humano", "dourado"),
        ]
        if n is not None
        else [("sem leitura", "conversas", "neutro"), ("sem leitura", "concluídas na Maria", "neutro"), ("sem leitura", "atendimento humano", "neutro")]
    )

    checagens: list[tuple[str, str, str]] = []
    problemas: list[str] = []
    saudes = {a: s.valor for a, s in dados.saude.items() if s.estado is Estado.OK and s.valor is not None}
    if saudes:
        partes = [f"{'produção' if a is Ambiente.PRODUCAO else 'release'} {s.hosts_saudaveis} de {s.hosts_desejados}" for a, s in saudes.items()]
        caida = any(s.hosts_saudaveis < 1 for s in saudes.values())
        checagens.append(("erro" if caida else "ok", "API no ar em São Paulo:", "; ".join(partes)))
        if caida:
            problemas.append("a API está sem container saudável")
    else:
        checagens.append(("sem", "API no ar:", "não deu para ler o balanceador"))
    banco = next(iter(recursos_de(dados, "maria") or []), None)
    if banco is not None:
        checagens.append(("ok" if banco.no_ar else "erro", "Banco das conversas:", f"{banco.nome}, {'no ar' if banco.no_ar else 'sem métrica na última hora'}"))
    verde: list[str] = []
    if dados.hoje.estado is Estado.OK and dados.hoje.valor is not None and dados.hoje.valor.consultas_verde:
        aceitas = round(100 * dados.hoje.valor.aceitas_verde / dados.hoje.valor.consultas_verde)
        verde.append(f"{aceitas}% das consultas aceitas hoje")
        if aceitas < 90:
            problemas.append(f"só {aceitas}% das consultas ao Verde foram aceitas hoje")
    if dados.credencial.estado is Estado.OK and dados.credencial.valor is not None:
        vence = dados.credencial.valor.valida_ate
        verde.append(f"a credencial vale até {data_curta(vence)}")
        if vence - dados.agora <= timedelta(days=14):
            problemas.append(f"a credencial do Verde vence em {data_curta(vence)}")
    checagens.append(("atencao" if problemas else "ok", "Verde:", "; ".join(verde) or "sem leitura"))
    frase = "No ar em São Paulo. Atenção: " + "; ".join(problemas) + "." if problemas else "No ar em São Paulo, sem nada pedindo atenção agora."
    return Cartao("maria", "atencao" if problemas else "ok", numeros, checagens, frase, leituras, extra)


def _funcao(recursos: list[RecursoDaAplicacao], nome: str) -> RecursoDaAplicacao | None:
    return next((r for r in recursos if r.nome == nome), None)


def grupos_sem_prazo(dados: Leituras) -> list[GrupoDeLog]:
    """Os grupos de log das aplicações que guardam para sempre."""
    if dados.logs is None or dados.logs.estado is not Estado.OK or dados.logs.valor is None:
        return []
    return [g for g in dados.logs.valor if g.dias is None]


def _checagem_do_log(dados: Leituras, aplicacao: str) -> list[tuple[str, str, str]]:
    """Quanto o log da aplicação guarda, como no canvas (01/12): sem prazo, o custo cresce todo mês."""
    if dados.logs is None or dados.logs.estado is not Estado.OK or dados.logs.valor is None:
        return []
    da_app = [g for g in dados.logs.valor if g.aplicacao == aplicacao]
    if not da_app:
        return []
    if any(g.dias is None for g in da_app):
        return [("atencao", "Log da função:", "guarda para sempre; o custo cresce todo mês")]
    return [("ok", "Log da função:", f"guarda {min(g.dias or 0 for g in da_app)} dias")]


def cartao_do_email(dados: Leituras) -> Cartao:
    funcao = _funcao(recursos_de(dados, "email") or [], "maria-email-nudecon")
    if funcao is None:
        return Cartao(
            "email",
            "sem",
            [("sem leitura", "envios em 7 dias", "neutro")],
            [("sem", "Função:", "não deu para ler as métricas")],
            "Sem leitura agora.",
            [dados.aplicacoes],
        )
    estado = "atencao" if funcao.erros else "ok"
    return Cartao(
        "email",
        estado,
        [
            (numero(funcao.chamadas), f"envios em {DIAS_DAS_APLICACOES} dias", "bom"),
            (numero(funcao.erros), f"erros em {DIAS_DAS_APLICACOES} dias", "ruim" if funcao.erros else "bom"),
            ("sem leitura", "entregues", "neutro"),
        ],
        [
            ("atencao" if funcao.erros else "ok", f"Função {funcao.nome}:", f"{numero(funcao.chamadas)} execuções, {numero(funcao.erros)} com erro"),
            ("sem", "Entrega e devolução:", "a ler quando conectar o SES"),
            *_checagem_do_log(dados, "email"),
        ],
        f"{numero(funcao.chamadas)} envios ao NUDECON em {DIAS_DAS_APLICACOES} dias, "
        + (f"{numero(funcao.erros)} com erro." if funcao.erros else "nenhum erro."),
        [dados.aplicacoes],
    )


def cartao_do_coilab(dados: Leituras) -> Cartao:
    recursos = recursos_de(dados, "coilab")
    if recursos is None:
        return Cartao(
            "coilab", "sem", [("sem leitura", "chamadas à API", "neutro")], [("sem", "Métricas:", "não deu para ler")], "Sem leitura agora.", [dados.aplicacoes]
        )
    api, login = _funcao(recursos, "coilab-api-prod-api"), _funcao(recursos, "coilab-pre-authentication")
    banco = next((r for r in recursos if r.tipo == "banco"), None)
    checagens: list[tuple[str, str, str]] = []
    numeros: list[tuple[str, str, str]] = []
    if api:
        numeros += [
            (numero(api.chamadas), f"chamadas à API em {DIAS_DAS_APLICACOES} dias", "bom"),
            (numero(api.erros), "erros da API", "ruim" if api.erros else "bom"),
        ]
        checagens.append(("atencao" if api.erros else "ok", f"API {api.nome}:", f"{numero(api.chamadas)} chamadas, {numero(api.erros)} com erro"))
    if login:
        numeros.append((f"{numero(login.erros)} de {numero(login.chamadas)}", "logins com erro", "ruim" if login.erros else "bom"))
        checagens.append(
            (
                "erro" if login.erros else "ok",
                f"Login ({login.nome}):",
                f"{numero(login.erros)} erros em {numero(login.chamadas)} tentativas",
            )
        )
    if banco:
        checagens.append(("ok" if banco.no_ar else "erro", f"Banco {banco.nome}:", "no ar" if banco.no_ar else "sem métrica na última hora"))
    com_erro = any(r.erros for r in recursos) or (banco is not None and not banco.no_ar)
    partes = []
    if api:
        partes.append("API sem erro" if not api.erros else f"a API teve {numero(api.erros)} erros")
    if login and login.erros:
        partes.append(f"o login falhou {numero(login.erros)} vezes em {numero(login.chamadas)}")
    frase = ("; ".join(partes) + ".")[:1].upper() + ("; ".join(partes) + ".")[1:] if partes else "Sem uso nos últimos 7 dias."
    return Cartao("coilab", "atencao" if com_erro else "ok", numeros, checagens, frase, [dados.aplicacoes])


def cartao_dos_paineis(dados: Leituras) -> Cartao:
    banco = next(iter(recursos_de(dados, "paineis") or []), None)
    checagens: list[tuple[str, str, str]] = [
        ("sem", "Site dos painéis:", "se roda num servidor EC2, o acesso atual não deixa ver"),
        ("sem", "Cargas:", "a ler quando conectar o BigQuery"),
    ]
    if banco:
        checagens.insert(0, ("ok" if banco.no_ar else "erro", f"Banco {banco.nome}:", "no ar" if banco.no_ar else "sem métrica na última hora"))
    frase = (
        ("Só o banco aparece, e está no ar." if banco.no_ar else "Só o banco aparece, e está sem métrica na última hora.") if banco else "Sem leitura agora."
    )
    numeros = [("sem leitura", "painéis atualizados", "neutro"), ("sem leitura", "atraso da carga", "neutro"), ("sem leitura", "acessos", "neutro")]
    return Cartao("paineis", "parcial" if banco and banco.no_ar else "sem", numeros, checagens, frase, [dados.aplicacoes])


def cartao_da_autoriza(dados: Leituras) -> Cartao:
    return Cartao(
        "autoriza",
        "sem",
        [("sem leitura", "logins concluídos", "neutro"), ("sem leitura", "falhas no login", "neutro"), ("sem leitura", "tempo do GOV.BR", "neutro")],
        [
            ("sem", "Recursos:", "nada com este nome nas métricas de funções, serviços ou bancos"),
            ("sem", "Servidor:", "se roda num servidor EC2, o acesso atual não deixa ver"),
            ("sem", "Cliente do GOV.BR:", "prazo da credencial desconhecido"),
        ],
        "Nenhum recurso visível com o acesso atual.",
        [dados.aplicacoes],
    )


def cartoes(dados: Leituras, extra_da_maria: Any = None) -> list[Cartao]:
    return [cartao_da_maria(dados, extra_da_maria), cartao_do_email(dados), cartao_da_autoriza(dados), cartao_dos_paineis(dados), cartao_do_coilab(dados)]
