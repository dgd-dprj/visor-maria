"""Tela Alertas (Notificações), como no canvas (Alertas.dc.html, 03/12): tudo o que pode vencer,
falhar ou expirar, com o impacto, a causa e como resolver.

Cada alerta sai de uma leitura do Visor, e não do texto do desenho:
- a credencial do Verde de cada ambiente (vence em 14 dias ou menos; a conferência parada há
  mais de 30 horas), as recusas (401 e 403) e as renovações;
- as rotinas do GitHub que estão falhando;
- os alarmes da conta (nenhum ligado vira um alerta; disparado, outro);
- as funções e os bancos das outras aplicações (erros em 7 dias, banco sem métrica);
- os grupos de log que guardam para sempre;
- o orçamento da conta (80% e 100%, e a previsão do mês);
- os serviços da Maria sem cópia rodando, e a Virgínia recebendo pedidos perto da renovação
  (a rotina grava a credencial nova só em São Paulo).

Por onde chega (conferido em 03/12): os alertas aparecem só aqui no Visor. Por email e no
Telegram (o tópico de avisos da equipe, #577) chegam só os avisos das próprias rotinas: a
renovação da credencial e a falha dela (#571), as publicações (#582) e o drift do Terraform
(#584). Por isso os exemplos de email e de Telegram estão "em breve", montados com os dados reais.

"Estou vendo" e "Marcar resolvido" ficam guardados só neste navegador: não identificam ninguém
e não mudam o alerta para as outras pessoas. O alerta fecha sozinho quando o dado volta ao normal.

11/12: o período (calendário de dois meses) e o horário (régua de horas), os mesmos das outras
telas, no lugar de Hoje, 30 dias e mês. Valem só para os resolvidos, pelo dia e pela hora em que
fecharam (horário de Brasília); os ativos aparecem sempre. O endereço guarda ?periodo=, ?de=&ate=,
?mes= e ?horas=14-16.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta
from functools import partial
from typing import Any, NamedTuple, cast

import dash
from dash import ALL, Input, Output, State, callback, clientside_callback, dcc, html
from dash.exceptions import PreventUpdate

from painel import periodo
from painel.aplicacoes import NOMES, ORDEM, codigo
from painel.componentes import filtro_de_dia, intervalo, regua
from painel.componentes.blocos import aria, icone, lista_de_fontes, nota_de_fonte
from painel.componentes.cabecalho import filtro_de_ambiente
from painel.componentes.conversas import escrever_faixa, faixa_de_horas
from painel.componentes.formato import MESES, dinheiro, duracao, lista, numero
from painel.dados import fontes, obter_fonte
from painel.dados.modelo import (
    FUSO,
    Alarme,
    Ambiente,
    Credencial,
    Estado,
    EstadoDoAlarme,
    GastoDaConta,
    GrupoDeLog,
    IncidenteDeCredencial,
    Leitura,
    OrcamentoDaConta,
    RecursoDaAplicacao,
    Renovacao,
    Rotina,
    ServicoNoAr,
    TipoDeAlarme,
)
from painel.dados.telas import ler_ja
from painel.renovacao import DIAS_LIMITE, prever_renovacao

dash.register_page(__name__, path="/alertas", name="Alertas", title="Alertas · Visor Maria")

ID_DO_PERIODO = "alertas-periodo"
ID_DO_AMBIENTE = "alertas-ambiente"
ID_DA_APP = "alertas-app"
CLIQUE = "alertas-clique"
MEU = "alertas-meu"
# 11/12: o período e o horário, os mesmos das outras telas; a tela abre em 30 dias, como antes.
TELA = "alertas"
PADRAO = periodo.Escolha.TRINTA_DIAS
intervalo.registrar(ID_DO_PERIODO, TELA, PADRAO, com_ligados=False)
ID_DAS_HORAS = "alertas-horas"
regua.registrar(ID_DAS_HORAS)
TIRAR, ID_DOS_FILTROS = "alertas-tirar", "alertas-filtros"

PERGUNTA = (
    "Tudo o que pode vencer, falhar ou expirar em qualquer parte da aplicação: credenciais, chaves de API, certificados, cotas, orçamento e rotinas. "
    "Cada alerta diz o impacto, a causa e como resolver. Aparece aqui no Visor; por email e pelo Telegram, por enquanto, chegam só os avisos das próprias rotinas."
)
FALTA = "cred-falta"
VIRGINIA = "us-east-1"
REGIAO = {"us-east-1": "Virgínia", "sa-east-1": "São Paulo"}
# A credencial entra nos alertas com 14 dias; com 2, sobe para urgente; vencida, crítico.
DIAS_DO_PRIMEIRO_AVISO = 14
DIAS_DE_URGENTE = 2
# A rotina roda uma vez por dia, mas o GitHub começa com até 6 horas de atraso
# (painel/renovacao.py): 30 horas sem conferência é a rotina parada, e não atraso.
HORAS_SEM_RODAR = 30
APPS = (("todas", "Todas"), *((k, NOMES[k]) for k in ORDEM))
SITUACOES = (("todos", "Todos"), ("ativos", "Ativos"), ("resolvidos", "Resolvidos"))


class Nivel(NamedTuple):
    nome: str
    cor: str  # a barra
    texto: str  # o rótulo
    fundo: str  # o selo do detalhe


NIVEIS = {
    "critico": Nivel("CRÍTICO", "#b3261e", "#8c1d18", "#fdeceb"),
    "urgente": Nivel("URGENTE", "#c2410c", "#9a3412", "#ffedd5"),
    "atencao": Nivel("ATENÇÃO", "#c98a12", "#7a4f00", "#fdf4e3"),
    "info": Nivel("INFORMATIVO", "#114e2f", "#114e2f", "#e7eee9"),
}
ORDEM_DOS_NIVEIS = tuple(NIVEIS)
NOME_DO_ALARME = {
    TipoDeAlarme.SEM_HOST_SAUDAVEL: "a Maria saiu do ar",
    TipoDeAlarme.ERROS_5XX: "erros da Maria",
    TipoDeAlarme.CPU_ALTA: "CPU alta",
    TipoDeAlarme.LATENCIA_P99: "respostas lentas",
    TipoDeAlarme.VERDE_RECUSOU: "o Verde recusou a credencial",
}
REGRA_DO_ALARME = {TipoDeAlarme.SEM_HOST_SAUDAVEL: "fora", TipoDeAlarme.VERDE_RECUSOU: "recusa"}
ROTINA_DA_CREDENCIAL = "Conferência diária da credencial"
AMBIENTE_DA_ROTINA = {"Subidas no release": Ambiente.RELEASE, "Subidas em produção": Ambiente.PRODUCAO}
IMPACTO_DA_ROTINA = {
    "Testes a cada mudança": "As mudanças ficam sem a conferência dos testes.",
    "Subidas no release": "As mudanças não chegam ao release enquanto falhar.",
    "Subidas em produção": "As mudanças não chegam à produção enquanto falhar.",
    ROTINA_DA_CREDENCIAL: "Se continuar falhando, a credencial do Verde não é renovada e vence.",
}


# ── As leituras ──────────────────────────────────────────────────────────────


class Leituras(NamedTuple):
    agora: datetime
    lidas: dict[str, Leitura[Any]]

    def todas(self) -> list[Leitura[Any]]:
        return list(self.lidas.values())

    def leitura(self, chave: str) -> Leitura[Any] | None:
        return self.lidas.get(chave)

    def valor(self, chave: str) -> Any:
        lida = self.lidas.get(chave)
        return lida.valor if lida is not None and lida.estado is Estado.OK else None

    def credencial(self, ambiente: Ambiente) -> Credencial | None:
        valor: Credencial | None = self.valor(f"credencial:{ambiente.value}")
        return valor


def ler() -> Leituras:
    fonte = obter_fonte()
    chamadas: dict[str, Callable[[], Leitura[Any]]] = {
        "credencial:producao": partial(fonte.credencial, Ambiente.PRODUCAO),
        "credencial:release": partial(fonte.credencial, Ambiente.RELEASE),
        "renovacoes": fonte.renovacoes,
        "incidentes": fonte.incidentes_de_credencial,
        "rotinas": fonte.rotinas,
        "alarmes": fonte.alarmes,
        "aplicacoes": fonte.aplicacoes_da_dgd,
        "logs": fonte.grupos_de_log,
        "orcamento": fonte.orcamento_da_conta,
        "gasto": fonte.gasto_da_conta,
        "servicos": partial(fonte.servicos_no_ar, "24h"),
    }
    futuros = {c: ler_ja(f) for c, f in chamadas.items()}
    return Leituras(datetime.now(FUSO), {c: f.result() for c, f in futuros.items()})


# ── Os alertas ───────────────────────────────────────────────────────────────


class Momento(NamedTuple):
    """Um ponto da linha do tempo do alerta."""

    quando: str
    texto: str
    nivel: str


class Alerta(NamedTuple):
    chave: str
    nivel: str
    ativo: bool
    titulo: str
    apps: tuple[str, ...]  # as chaves das aplicações; "todas" vale para todas
    ambiente: Ambiente | None
    quando: str
    onde: str
    oque: str
    impacto: str
    causa: str
    passos: tuple[str, ...]
    tempo: tuple[Momento, ...]
    inicio: datetime | None = None
    fim: datetime | None = None
    regra: str = ""  # a linha da tabela de regras (os canais)
    previsto: bool = False
    curto: str = ""  # como o cartão do resumo cita o alerta

    @property
    def nome_do_nivel(self) -> str:
        nome = NIVEIS[self.nivel].nome
        return f"{nome} · PREVISTO" if self.previsto else nome

    @property
    def situacao(self) -> str:
        return "Ativo" if self.ativo else "Resolvido"

    @property
    def app(self) -> str:
        return "Todas" if "todas" in self.apps else lista([NOMES.get(a, a) for a in self.apps])


def _dh(momento: datetime) -> str:
    return f"{momento.astimezone(FUSO):%d/%m, %H:%M}"


def _d(momento: datetime | date) -> str:
    return f"{(momento.astimezone(FUSO) if isinstance(momento, datetime) else momento):%d/%m}"


def _dias(n: int) -> str:
    return "1 dia" if n == 1 else f"{n} dias"


def _do(ambiente: Ambiente) -> str:
    return "da produção" if ambiente is Ambiente.PRODUCAO else "do release"


def _nome(ambiente: Ambiente) -> str:
    return "produção" if ambiente is Ambiente.PRODUCAO else "release"


def faixa(inicio: datetime, fim: datetime) -> str:
    """ "de 18 a 24/11", "de 28/10 a 03/11", "em 24/11"."""
    a, b = inicio.astimezone(FUSO).date(), fim.astimezone(FUSO).date()
    if a == b:
        return f"em {b:%d/%m}"
    return f"de {a.day:02d} a {b:%d/%m}" if a.month == b.month else f"de {a:%d/%m} a {b:%d/%m}"


def renova_em(c: Credencial, agora: datetime) -> str:
    """O dia em que a rotina deve renovar ("09/12", "09 ou 10/12"); vazio se já passou do prazo."""
    previsao = prever_renovacao(c.valida_ate, agora)
    if previsao.fora_do_prazo or not previsao.dias:
        return ""
    if len(previsao.dias) == 1:
        return _d(previsao.dias[0])
    a, b = previsao.dias
    return f"{a:%d} ou {b:%d/%m}" if a.month == b.month else f"{a:%d/%m} ou {b:%d/%m}"


def _ultima_renovacao(dados: Leituras, ambiente: Ambiente) -> Renovacao | None:
    return max((r for r in dados.valor("renovacoes") or [] if r.ambiente is ambiente), key=lambda r: r.momento, default=None)


def alertas_de_vencimento(dados: Leituras) -> list[Alerta]:
    saida: list[Alerta] = []
    for ambiente in Ambiente:
        c = dados.credencial(ambiente)
        if c is None:
            continue
        vale = c.valida_ate.astimezone(FUSO)
        n = (vale.date() - dados.agora.date()).days
        vencida = vale <= dados.agora
        if not vencida and n > DIAS_DO_PRIMEIRO_AVISO:
            continue
        nivel = "critico" if vencida else "urgente" if n <= DIAS_DE_URGENTE else "atencao"
        atrasada = n < DIAS_LIMITE
        renova = renova_em(c, dados.agora)
        do = _do(ambiente)
        if vencida:
            titulo, quando = f"A credencial do Verde {do} venceu", f"venceu {_dh(vale)}"
            fora = prever_renovacao(c.valida_ate, dados.agora).fora_do_prazo
            oque = f"A credencial {do} venceu em {_dh(vale)}. " + (
                "Passou dos 5 dias em que a rotina ainda renova: só uma credencial nova, emitida à mão no Verde, resolve."
                if fora
                else "A rotina ainda renova por 5 dias depois de vencida."
            )
        else:
            titulo = f"Credencial do Verde {do} vence " + ("hoje" if n == 0 else f"em {_dias(n)}")
            quando = f"vence {_d(vale)}"
            oque = f"A credencial {do} vale até {_dh(vale)}. A rotina diária renova quando faltam {DIAS_LIMITE} dias" + (
                ", e ainda não renovou." if atrasada else (f": deve renovar em {renova}." if renova else ".")
            )
        if ambiente is Ambiente.RELEASE:
            impacto = "Nenhum: o release não atende pessoas."
        elif vencida:
            impacto = "As conversas de pessoa presa vão para o atendimento humano enquanto o Verde recusar a credencial."
        else:
            impacto = "Nenhum hoje. Se vencer sem renovar, as conversas de pessoa presa vão para o atendimento humano."
        if atrasada or vencida:
            causa = f"A rotina deveria ter renovado com {DIAS_LIMITE} dias e não renovou."
            passos: tuple[str, ...] = (
                "Abrir a última execução de verificar-token-verde.yml no GitHub e ver em que etapa parou.",
                "Rodar a rotina à mão e conferir a nova data de validade.",
            )
            if ambiente is Ambiente.PRODUCAO:
                passos += ("Conferir se os serviços da produção receberam a credencial nova.",)
        else:
            causa = "Prazo normal da credencial."
            limite = vale - timedelta(days=DIAS_DE_URGENTE)
            passos = ("Nada a fazer se a rotina renovar.", f"Se não renovar até {_d(limite)}, o alerta sobe para urgente.")
        tempo: list[Momento] = []
        if (ultima := _ultima_renovacao(dados, ambiente)) is not None:
            tempo.append(Momento(_dh(ultima.momento), "Credencial renovada", "info"))
        if renova and not vencida and not atrasada:
            tempo.append(Momento(renova, "Renovação prevista pela rotina", "atencao"))
        tempo.append(Momento(_dh(vale), "Vence", nivel if vencida else "critico"))
        saida.append(
            Alerta(
                f"vence:{ambiente.value}:{vale:%Y%m%d}",
                nivel,
                True,
                titulo,
                ("maria",),
                ambiente,
                quando,
                f"{_nome(ambiente)}, São Paulo",
                oque,
                impacto,
                causa,
                passos,
                tuple(tempo),
                inicio=vale - timedelta(days=DIAS_DO_PRIMEIRO_AVISO),
                regra="vence",
                curto=f"o vencimento {do}",
            )
        )
    return saida


def _renovacao_perto(dados: Leituras, inicio: datetime, ambiente: Ambiente) -> Renovacao | None:
    """A renovação que começou junto com as recusas (de 1 hora antes a 2 horas depois)."""
    perto = [r for r in dados.valor("renovacoes") or [] if r.ambiente is ambiente and -timedelta(hours=1) <= inicio - r.momento <= timedelta(hours=2)]
    return min(perto, key=lambda r: abs(r.momento - inicio), default=None)


def alertas_de_recusa(dados: Leituras) -> list[Alerta]:
    saida: list[Alerta] = []
    incidentes: list[IncidenteDeCredencial] = dados.valor("incidentes") or []
    for inc in incidentes:
        ambiente, ativo = inc.ambiente, inc.fim is None
        fim = inc.fim or dados.agora
        renovacao = _renovacao_perto(dados, inc.inicio, ambiente)
        if ambiente is Ambiente.RELEASE:
            impacto = "Nenhum nas pessoas atendidas: o release não atende pessoas."
        elif inc.atendimentos is not None:
            impacto = f"{numero(inc.atendimentos)} conversas bateram na recusa; as de pessoa presa foram para o atendimento humano."
        else:
            impacto = "As conversas de pessoa presa foram para o atendimento humano; quantas, não foi medido."
        causa = (
            f"Começou junto com a renovação de {_dh(renovacao.momento)}: algum serviço ficou com a credencial antiga, que o Verde deixou de aceitar."
            if renovacao
            else "Nenhuma renovação perto do começo das recusas: a ver na execução da rotina e no log do serviço."
        )
        tempo = [(inc.inicio, Momento(_dh(inc.inicio), "Primeira recusa", "critico"))]
        if renovacao is not None:
            tempo.append((renovacao.momento, Momento(_dh(renovacao.momento), "Credencial renovada", "info")))
        if inc.fim is not None:
            tempo.append((inc.fim, Momento(_dh(inc.fim), "Consultas voltaram", "info")))
        saida.append(
            Alerta(
                f"recusa:{ambiente.value}:{inc.inicio.astimezone(FUSO):%Y%m%d%H%M}",
                "critico",
                ativo,
                "O Verde recusou a credencial (401 ou 403)",
                ("maria",),
                ambiente,
                f"desde {_dh(inc.inicio)}" if ativo else f"{_dh(inc.inicio)} a {_dh(fim)}",
                _nome(ambiente),
                f"As consultas {_do(ambiente)} ao Verde voltaram recusadas: {numero(inc.recusadas)} recusas em {duracao(fim - inc.inicio)}.",
                impacto,
                causa,
                (
                    f"Conferir que credencial cada serviço {_do(ambiente)} está usando.",
                    "Gravar a credencial nova onde faltar e reiniciar esse serviço.",
                    "Ajustar a rotina para não repetir.",
                ),
                tuple(m for _, m in sorted(tempo, key=lambda par: par[0])),
                inicio=inc.inicio,
                fim=inc.fim,
                regra="recusa",
                curto="a recusa do Verde",
            )
        )
    return saida


def alertas_de_renovacao(dados: Leituras) -> list[Alerta]:
    saida: list[Alerta] = []
    renovacoes: list[Renovacao] = dados.valor("renovacoes") or []
    for r in renovacoes:
        c = dados.credencial(r.ambiente)
        nova = c.valida_ate if c is not None and c.emitida_em is not None and abs(c.emitida_em - r.momento) <= timedelta(hours=1) else None
        oque = "A rotina renovou a credencial" + (" e o container novo subiu" if r.container_novo_no_ar else "") + "."
        if nova is not None:
            oque += f" Nova validade: {_d(nova)}."
        passos = ("Conferir se os serviços da produção que atendem receberam a credencial nova.",) if r.ambiente is Ambiente.PRODUCAO else ("Nada a fazer.",)
        saida.append(
            Alerta(
                f"renovou:{r.ambiente.value}:{r.momento.astimezone(FUSO):%Y%m%d%H%M}",
                "info",
                False,
                "Credencial do Verde renovada " + ("na produção" if r.ambiente is Ambiente.PRODUCAO else "no release"),
                ("maria",),
                r.ambiente,
                _dh(r.momento),
                _nome(r.ambiente),
                oque,
                "Nenhum.",
                f"A rotina renova quando faltam {DIAS_LIMITE} dias para vencer.",
                passos,
                (Momento(_dh(r.momento), "Renovada", "info"),),
                inicio=r.momento,
                fim=r.momento,
                regra="renovou",
                curto=f"a renovação {_do(r.ambiente)}",
            )
        )
    return saida


def alertas_de_rotina(dados: Leituras) -> list[Alerta]:
    saida: list[Alerta] = []
    rotinas: list[Rotina] = dados.valor("rotinas") or []
    for r in rotinas:
        if r.falhando_desde is None:
            continue
        nivel = "urgente" if r.nome == ROTINA_DA_CREDENCIAL else "atencao"
        saida.append(
            Alerta(
                f"rotina:{r.nome}",
                nivel,
                True,
                f"{r.nome}: a última execução falhou",
                ("maria",),
                AMBIENTE_DA_ROTINA.get(r.nome),
                f"desde {_dh(r.falhando_desde)}",
                "GitHub Actions",
                f"Desde {_dh(r.falhando_desde)}, as execuções terminam com erro. Desde {_d(r.desde)}, {numero(r.passaram)} passaram e {numero(r.falharam)} falharam.",
                IMPACTO_DA_ROTINA.get(r.nome, "A ver no que a rotina faz."),
                "A ver no passo que falhou, na execução do GitHub.",
                ("Abrir a última execução da rotina no GitHub e ver o passo que falhou.", "Corrigir e rodar de novo."),
                (Momento(_dh(r.falhando_desde), "Primeira execução com erro", nivel),),
                inicio=r.falhando_desde,
                regra="rotina",
                curto="a rotina",
            )
        )
    for ambiente in Ambiente:
        c = dados.credencial(ambiente)
        if c is None or c.ultima_conferencia is None:
            continue
        horas = int((dados.agora - c.ultima_conferencia).total_seconds() // 3600)
        if horas <= HORAS_SEM_RODAR:
            continue
        saida.append(
            Alerta(
                f"parada:{ambiente.value}",
                "atencao",
                True,
                f"A conferência da credencial {_do(ambiente)} não roda há {horas} horas",
                ("maria",),
                ambiente,
                f"desde {_dh(c.ultima_conferencia)}",
                "GitHub Actions",
                f"A última conferência {_do(ambiente)} foi em {_dh(c.ultima_conferencia)}. A rotina roda uma vez por dia.",
                "Sem a conferência, a credencial não é renovada; se passar do prazo, vence.",
                "A ver no GitHub: a rotina pode estar desligada ou sem conseguir começar.",
                ("Abrir verificar-token-verde.yml no GitHub e ver a última execução.", "Rodar à mão se ela não começou."),
                (Momento(_dh(c.ultima_conferencia), "Última conferência", "atencao"),),
                inicio=c.ultima_conferencia,
                regra="rotina",
                curto="a conferência parada",
            )
        )
    return saida


def alertas_de_alarme(dados: Leituras) -> list[Alerta]:
    lida = dados.leitura("alarmes")
    if lida is None:
        return []
    if lida.estado is Estado.VAZIO:
        return [
            Alerta(
                "alarmes:nenhum",
                "atencao",
                True,
                "Nenhum alarme ligado na conta da AWS",
                ("todas",),
                None,
                f"visto em {_d(lida.lido_em)}",
                "CloudWatch",
                "Os alarmes estão escritos em infra/alertas, mas não foram aplicados na conta.",
                "Uma falha como a recusa do Verde só é vista quando alguém abre o Visor.",
                "Falta o terraform apply dos alarmes.",
                ("Aplicar o Terraform de infra/alertas.", "Confirmar o email de quem recebe."),
                (Momento(_dh(lida.lido_em), "Visto na leitura dos alarmes", "atencao"),),
                curto="os alarmes",
            )
        ]
    alarmes: list[Alarme] = dados.valor("alarmes") or []
    return [
        Alerta(
            f"alarme:{a.ambiente.value}:{a.tipo.value}",
            "critico",
            True,
            f"Alarme disparado: {NOME_DO_ALARME[a.tipo]}",
            ("maria",),
            a.ambiente,
            f"desde {_dh(a.desde)}",
            f"{_nome(a.ambiente)}, CloudWatch",
            f"O alarme disparou {numero(a.disparos_na_semana)} vezes nos últimos 7 dias.",
            "A ver na tela Sistema, no ambiente do alarme.",
            "A ver no gráfico do alarme, no CloudWatch.",
            ("Abrir a tela Sistema e ver o que mudou na hora do disparo.",),
            (Momento(_dh(a.desde), "Disparou", "critico"),),
            inicio=a.desde,
            regra=REGRA_DO_ALARME.get(a.tipo, ""),
            curto="o alarme",
        )
        for a in alarmes
        if a.estado is EstadoDoAlarme.DISPARADO
    ]


def _onde_roda(nome: str) -> str:
    regiao = {n: r for _, _, n, r in fontes.RECURSOS_DAS_APLICACOES}.get(nome, "")
    return f", {REGIAO[regiao]}" if regiao in REGIAO else ""


def alertas_das_aplicacoes(dados: Leituras) -> list[Alerta]:
    saida: list[Alerta] = []
    recursos: list[RecursoDaAplicacao] = dados.valor("aplicacoes") or []
    semana = f"últimos {fontes.DIAS_DAS_APLICACOES} dias (até {_d(dados.agora)})"
    visto = (Momento(_d(dados.agora), "Visto na varredura das aplicações do Visor", "atencao"),)
    for r in recursos:
        if r.tipo == "funcao" and r.erros:
            if r.nome == "coilab-pre-authentication":
                titulo = f"Login do CoiLab falhou {numero(r.erros)} vezes em {numero(r.chamadas)}"
                oque = (
                    f"A função que confere quem pode entrar no CoiLab (e no Visor, que usa o mesmo login) teve {numero(r.erros)} erros "
                    f"em {numero(r.chamadas)} execuções na última semana."
                )
                impacto = "Quem tenta entrar pode ser barrado mesmo tendo acesso."
                passos: tuple[str, ...] = (
                    "Abrir o log da função coilab-pre-authentication e ver a mensagem de erro.",
                    "Combinar a correção com quem cuida do CoiLab.",
                )
            elif r.nome == "maria-email-nudecon":
                titulo = f"O envio ao NUDECON falhou {numero(r.erros)} vezes em {numero(r.chamadas)}"
                oque = f"A função que envia ao NUDECON os casos que a Maria encaminha teve {numero(r.erros)} erros em {numero(r.chamadas)} execuções na última semana."
                impacto = "Casos encaminhados pela Maria podem não ter chegado ao NUDECON."
                passos = ("Abrir o log da função maria-email-nudecon e ver a mensagem de erro.",)
            else:
                titulo = f"A função {r.nome} teve {numero(r.erros)} erros em {numero(r.chamadas)} chamadas"
                oque = f"A função {r.nome} teve {numero(r.erros)} erros em {numero(r.chamadas)} chamadas na última semana."
                impacto = "A ver no log da função."
                passos = (f"Abrir o log da função {r.nome} e ver a mensagem de erro.",)
            saida.append(
                Alerta(
                    f"funcao:{r.nome}",
                    "atencao",
                    True,
                    titulo,
                    (r.aplicacao,),
                    None,
                    semana,
                    f"função {r.nome}{_onde_roda(r.nome)}",
                    oque,
                    impacto,
                    "A ver no log da função.",
                    passos,
                    visto,
                    curto="a função",
                )
            )
        elif r.tipo == "banco" and not r.no_ar:
            saida.append(
                Alerta(
                    f"banco:{r.nome}",
                    "critico",
                    True,
                    f"O banco {r.nome} está sem métrica na última hora",
                    (r.aplicacao,),
                    None,
                    "na última hora",
                    f"banco {r.nome}{_onde_roda(r.nome)}",
                    "O banco não mandou nenhuma métrica na última hora: pode estar parado.",
                    f"O que usa o banco de {NOMES.get(r.aplicacao, r.aplicacao)} pode estar fora do ar.",
                    "A ver no console do RDS.",
                    ("Abrir o banco no console do RDS e ver o estado dele.",),
                    (Momento(_dh(dados.agora), "Visto sem métrica", "critico"),),
                    regra="fora",
                    curto="o banco",
                )
            )
    return saida


def alertas_de_log(dados: Leituras) -> list[Alerta]:
    grupos: list[GrupoDeLog] = [g for g in dados.valor("logs") or [] if g.dias is None]
    if not grupos:
        return []
    um = len(grupos) == 1
    apps = tuple(dict.fromkeys(g.aplicacao for g in grupos))
    return [
        Alerta(
            "logs:sem-prazo",
            "atencao",
            True,
            "1 grupo de log guarda para sempre" if um else f"{len(grupos)} grupos de log guardam para sempre",
            apps,
            None,
            "desde a criação",
            "CloudWatch Logs",
            ("O grupo " if um else "Os grupos ") + lista([g.nome for g in grupos]) + (" não tem prazo para apagar." if um else " não têm prazo para apagar."),
            "Nenhum nas pessoas; o custo cresce todo mês.",
            "A retenção não foi definida na criação.",
            ("Definir 30 ou 90 dias de retenção " + ("no grupo." if um else "nos grupos."),),
            (Momento(_d(dados.agora), "Visto no levantamento do Visor", "atencao"),),
            curto="os logs",
        )
    ]


def alertas_de_orcamento(dados: Leituras) -> list[Alerta]:
    orc: OrcamentoDaConta | None = dados.valor("orcamento")
    gasto: GastoDaConta | None = dados.valor("gasto")
    if orc is None or not orc.limite:
        return []
    mes = dados.agora.date().replace(day=1)
    do_mes = gasto if gasto is not None and gasto.mes == mes and not gasto.inteiro else None
    parte = do_mes.valor / orc.limite if do_mes is not None else 0.0
    passa = orc.previsao is not None and orc.previsao >= orc.limite
    if parte < 0.8 and not passa:
        return []
    nome_do_mes = MESES[mes.month - 1]
    if parte >= 1:
        nivel, titulo, previsto = "critico", "O gasto do mês passou do orçamento", False
    elif parte >= 0.8:
        nivel, titulo, previsto = "atencao", "O gasto do mês passou de 80% do orçamento", False
    else:
        nivel, titulo, previsto = "atencao", "A previsão do mês passa do orçamento", True
    oque = f"O orçamento da conta é de {dinheiro(orc.limite)} por mês."
    if do_mes is not None:
        oque += f" O gasto de {nome_do_mes} vai em {dinheiro(do_mes.valor)} até {_d(do_mes.ate)}."
    if orc.previsao is not None:
        oque += f" A previsão para o mês inteiro é de {dinheiro(orc.previsao)}."
    return [
        Alerta(
            f"orcamento:{mes:%Y%m}",
            nivel,
            True,
            titulo,
            ("todas",),
            None,
            f"{nome_do_mes} de {mes.year}",
            "conta da AWS",
            oque,
            "Nenhum nas pessoas atendidas; a conta passa do valor combinado.",
            "A ver na tela Custos, serviço a serviço.",
            ("Abrir a tela Custos e ver o que mais cresceu no mês.",),
            (Momento(_d(dados.agora), "Visto na leitura do orçamento", nivel),),
            regra="orcamento",
            previsto=previsto,
            curto="o orçamento",
        )
    ]


def alertas_de_servico(dados: Leituras) -> list[Alerta]:
    saida: list[Alerta] = []
    servicos: list[ServicoNoAr] = dados.valor("servicos") or []
    for s in servicos:
        if s.desejadas and s.copias == 0:
            saida.append(
                Alerta(
                    f"fora:{s.servico}",
                    "critico",
                    True,
                    f"O serviço {s.servico} está sem cópia rodando",
                    ("maria",),
                    s.ambiente,
                    "agora",
                    f"{_nome(s.ambiente)}, {REGIAO.get(s.regiao, s.regiao)}",
                    f"O serviço pede {numero(s.desejadas)} cópias e nenhuma está rodando.",
                    "Quem escreve para a Maria por este serviço fica sem resposta."
                    if s.ambiente is Ambiente.PRODUCAO
                    else "Nenhum nas pessoas atendidas: o release não atende pessoas.",
                    "A ver nos eventos do serviço no ECS.",
                    ("Abrir o serviço no ECS e ver por que as cópias não sobem.", "Ver o log da última subida na tela Sistema."),
                    (Momento(_dh(dados.agora), "Visto sem cópia rodando", "critico"),),
                    regra="fora",
                    curto="o serviço",
                )
            )
    # A Virgínia recebendo pedidos perto da renovação: a rotina grava a credencial nova só em São Paulo.
    virginia = next((s for s in servicos if s.ambiente is Ambiente.PRODUCAO and s.regiao == VIRGINIA and s.copias and s.pedidos > 0), None)
    c = dados.credencial(Ambiente.PRODUCAO)
    if virginia is not None and c is not None and (renova := renova_em(c, dados.agora)):
        if (c.valida_ate.astimezone(FUSO).date() - dados.agora.date()).days <= DIAS_DO_PRIMEIRO_AVISO:
            ultimo = max((i for i in dados.valor("incidentes") or [] if i.fim is not None), key=lambda i: i.inicio, default=None)
            como = f", como {faixa(ultimo.inicio, ultimo.fim)}" if ultimo is not None and ultimo.fim is not None else ""
            saida.append(
                Alerta(
                    "previsto:virginia",
                    "urgente",
                    True,
                    "A próxima renovação vai gravar a credencial só em São Paulo",
                    ("maria",),
                    Ambiente.PRODUCAO,
                    f"previsto para {renova}",
                    "produção, Virgínia e São Paulo",
                    "A rotina diária grava a credencial nova só no segredo de São Paulo, e o Verde deixa de aceitar a antiga. "
                    f"A Virgínia recebeu {numero(virginia.pedidos)} pedidos nas últimas 24 horas.",
                    f"Se nada mudar, as conversas de pessoa presa que chegam pela Virgínia vão para o atendimento humano{como}.",
                    "A rotina verificar-token-verde.yml conhece só São Paulo, e a Virgínia ainda atende.",
                    (
                        "Concluir a troca do tráfego para São Paulo antes da renovação.",
                        "Ou ajustar a rotina para gravar a credencial também na Virgínia.",
                        "Rodar a rotina à mão e conferir os dois segredos.",
                    ),
                    (Momento(_dh(dados.agora), "Previsto pelo Visor, pelo prazo da credencial e pelos pedidos da Virgínia", "urgente"),),
                    previsto=True,
                    curto="a renovação prevista",
                )
            )
    return saida


def todos_os_alertas(dados: Leituras) -> list[Alerta]:
    """Os ativos primeiro, do mais grave ao mais leve; depois os resolvidos, do mais novo."""
    todos = [
        *alertas_de_servico(dados),
        *alertas_de_recusa(dados),
        *alertas_de_vencimento(dados),
        *alertas_de_rotina(dados),
        *alertas_de_alarme(dados),
        *alertas_das_aplicacoes(dados),
        *alertas_de_log(dados),
        *alertas_de_orcamento(dados),
        *alertas_de_renovacao(dados),
    ]
    longe = datetime.min.replace(tzinfo=FUSO)
    ativos = sorted((a for a in todos if a.ativo), key=lambda a: ORDEM_DOS_NIVEIS.index(a.nivel))
    resolvidos = sorted((a for a in todos if not a.ativo), key=lambda a: a.fim or longe, reverse=True)
    return ativos + resolvidos


# ── Os filtros e o que se escolheu ───────────────────────────────────────────


class Filtros(NamedTuple):
    app: str
    ambiente: Ambiente
    periodo: periodo.Periodo
    faixa: tuple[int, int] | None = None  # a faixa da régua de horas; None é o dia todo


def filtros(app: str | None, ambiente: str | None, guardado: Any, horas: Any, agora: datetime) -> Filtros:
    """`guardado` é o valor do calendário (intervalo.valor); `horas`, o da régua ("14-16")."""
    try:
        amb = Ambiente(ambiente or Ambiente.PRODUCAO.value)
    except ValueError:
        amb = Ambiente.PRODUCAO
    return Filtros(app if app in dict(APPS) else "todas", amb, intervalo.montar(guardado, agora, PADRAO), faixa_de_horas(horas))


def da_tela(a: Alerta, f: Filtros) -> bool:
    """A aplicação e o ambiente valem para todo alerta; o período e o horário, só para os resolvidos."""
    if not da_aplicacao_e_ambiente(a, f):
        return False
    return a.ativo or no_periodo(a, f)


def da_aplicacao_e_ambiente(a: Alerta, f: Filtros) -> bool:
    if f.app != "todas" and f.app not in a.apps and "todas" not in a.apps:
        return False
    return a.ambiente is None or a.ambiente is f.ambiente


def no_periodo(a: Alerta, f: Filtros, com_horas: bool = True) -> bool:
    """O alerta fechou num dia do período e, com a régua, numa hora da faixa (horário de Brasília)."""
    if a.fim is None:
        return False
    fim = a.fim.astimezone(FUSO)
    if not f.periodo.primeiro_dia <= fim.date() <= f.periodo.ultimo_dia:
        return False
    return not com_horas or f.faixa is None or f.faixa[0] <= fim.hour < f.faixa[1]


def por_hora(todos: list[Alerta], f: Filtros) -> list[int]:
    """Quantos resolvidos fecharam em cada hora do dia, no período (o dia todo): as barras da régua."""
    horas = [0] * 24
    for a in todos:
        if not a.ativo and a.fim is not None and da_aplicacao_e_ambiente(a, f) and no_periodo(a, f, com_horas=False):
            horas[a.fim.astimezone(FUSO).hour] += 1
    return horas


def antes_dos_logs(p: periodo.Periodo, agora: datetime) -> bool:
    """O período começa antes dos dias que os logs guardam: as recusas do Verde mais velhas não aparecem."""
    return p.primeiro_dia < agora.astimezone(FUSO).date() - timedelta(days=fontes.DIAS_DO_REGISTRO - 1)


class Escolha(NamedTuple):
    sit: str = "todos"
    aberto: str | None = None
    exemplo: str = "vence"


def de(guardado: Any) -> Escolha:
    if not isinstance(guardado, dict):
        return Escolha()
    sit, aberto, exemplo = guardado.get("sit"), guardado.get("aberto"), guardado.get("exemplo")
    return Escolha(
        sit if sit in dict(SITUACOES) else "todos",
        aberto if isinstance(aberto, str) and aberto else None,
        exemplo if exemplo in ("vence", "falha", "normal") else "vence",
    )


def proxima(guardado: Any, gatilho: Any) -> dict[str, Any]:
    atual = de(guardado)
    if not isinstance(gatilho, dict):
        return atual._asdict()
    o, v = gatilho.get("o"), str(gatilho.get("v", ""))
    if o == "sit" and v in dict(SITUACOES):
        atual = atual._replace(sit=v, aberto=None)
    elif o == "abrir" and v:
        atual = atual._replace(aberto=v)
    elif o == "exemplo" and v in ("vence", "falha", "normal"):
        atual = atual._replace(exemplo=v)
    return atual._asdict()


def marcar(meus: Any, gatilho: Any) -> dict[str, list[str]]:
    """ "Estou vendo" e "Marcar resolvido": cada clique liga ou desliga, só neste navegador."""
    atual = (
        {k: [c for c in (meus or {}).get(k, []) if isinstance(c, str)] for k in ("vendo", "resolvidos")}
        if isinstance(meus, dict)
        else {"vendo": [], "resolvidos": []}
    )
    if not isinstance(gatilho, dict) or gatilho.get("o") not in atual or not gatilho.get("v"):
        return atual
    chave, alvo = str(gatilho["v"]), atual[str(gatilho["o"])]
    atual[str(gatilho["o"])] = [c for c in alvo if c != chave] if chave in alvo else [*alvo, chave]
    return atual


# ── Peças comuns ─────────────────────────────────────────────────────────────


def _secao(dados: Leituras, filhos: list[Any], classe: str, chaves: list[str] | None = None) -> html.Section:
    """Um quadro com a fonte e a hora das leituras no pé (escondido nas telas do desenho)."""
    leituras = [lida for c in (chaves or list(dados.lidas)) if (lida := dados.leitura(c)) is not None]
    return html.Section([*filhos, html.Footer(nota_de_fonte(leituras, dados.agora), className="quadro-pe")], className=f"quadro {classe}")


def _botao(tipo: str, o: str, v: str, filhos: Any, classe: str, **extra: Any) -> html.Button:
    return html.Button(filhos, id={"tipo": tipo, "o": o, "v": v, "k": ""}, n_clicks=0, type="button", className=classe, **extra)


def _texto(texto: str) -> list[Any]:
    """O texto com os nomes técnicos (com hífen) em código."""
    return codigo(texto)


# ── Topo ─────────────────────────────────────────────────────────────────────


def _grupo(rotulo: str, filtro: Any) -> html.Div:
    return html.Div([html.P(rotulo, className="tela-filtro-rotulo"), filtro], className="tela-filtro flx-grupo")


def filtro_de_aplicacao() -> html.Details:
    """O botão APLICAÇÃO do canvas (Filtros.dc.html): abre a lista das aplicações, no navegador."""
    return html.Details(
        [
            html.Summary([html.Span("Todas", id=f"{ID_DA_APP}-rotulo"), icone("abaixo")], className="alr-app-botao", **aria(label="Escolher aplicação")),
            html.Div(
                dcc.RadioItems(
                    id=ID_DA_APP,
                    options=cast(Any, [{"label": nome, "value": chave} for chave, nome in APPS]),
                    value="todas",
                    className="alr-app-opcoes",
                    inputClassName="filtro-ambiente-entrada",
                    labelClassName="alr-app-opcao",
                ),
                className="alr-app-lista",
            ),
        ],
        id=f"{ID_DA_APP}-caixa",
        className="alr-app",
    )


TRILHA: list[Any] = ["Notificações ", html.Span("›", **aria(hidden="true")), " Alertas"]
# O que a régua conta em cada hora: os resolvidos, pela hora em que fecharam.
NOMES_DA_REGUA = ("alerta resolvido", "alertas resolvidos")


def _topo(periodo_e_horas: Any) -> html.Div:
    return html.Div(
        [
            html.P(TRILHA, className="flx-trilha"),
            html.Div(
                [
                    _grupo("APLICAÇÃO", filtro_de_aplicacao()),
                    _grupo("AMBIENTE", filtro_de_ambiente(ID_DO_AMBIENTE)),
                    _grupo("PERÍODO E HORÁRIO", periodo_e_horas),
                ],
                className="flx-filtros",
            ),
        ],
        className="flx-topo",
    )


def _filtro(f: Filtros) -> list[Any]:
    """O filtro dos alertas, como nas outras telas: o período e o horário escolhidos, com x, e Limpar."""
    tirar: list[tuple[str, str, str]] = []
    if f.periodo.escolha is not PADRAO:
        tirar.append(("periodo", f"Período {periodo.curto(f.periodo)}", "Tirar o filtro do período"))
    if f.faixa is not None:
        tirar.append(("horas", f"Horário {regua.rotulo(f.faixa)}", "Tirar o filtro do horário"))
    chips: list[Any] = [
        html.Button(
            [texto, html.Span("×", className="flx-chip-x", **aria(hidden="true"))],
            id={"tipo": TIRAR, "v": campo},
            n_clicks=0,
            type="button",
            className="flx-chip",
            **aria(label=rotulo),
        )
        for campo, texto, rotulo in tirar
    ]
    if tirar:
        chips.append(html.Button("Limpar", id={"tipo": TIRAR, "v": "tudo"}, n_clicks=0, type="button", className="flx-limpar"))
    return [
        html.Span("FILTRO DOS ALERTAS", className="flx-filtro-rotulo"),
        html.Strong(periodo.curto(f.periodo), className="flx-filtro-periodo") if f.periodo.escolha is PADRAO else None,
        *chips,
        html.Span("Os ativos aparecem sempre; o período e o horário valem para os resolvidos, pela hora em que fecharam.", className="flx-filtro-dica"),
        html.Span(intervalo.botao_copiar(ID_DO_PERIODO), className="result-filtros-acoes"),
    ]


def _texto_do_periodo(f: Filtros) -> str:
    return f"{periodo.descrever(f.periodo)}{', ' + escrever_faixa(f.faixa) if f.faixa else ''} · {intervalo.FUSO_ESCRITO.lower()}"


# ── Resumo ───────────────────────────────────────────────────────────────────


def _cartao(titulo: str, valor: str, nota: str, tom: str = "") -> html.Div:
    return html.Div(
        [
            html.Span(titulo, className="alr-cartao-titulo"),
            html.Span(valor, className=f"alr-cartao-n alr-tom-{tom or 'bom'}"),
            html.Span(nota, className="alr-cartao-nota"),
        ],
        className="alr-cartao",
    )


def rotulo_do_periodo(p: periodo.Periodo) -> str:
    """ "em 30 dias", "hoje", "em novembro", "em 09/12" (um dia do calendário)."""
    if p.escolha is periodo.Escolha.MES:
        return f"em {MESES[p.primeiro_dia.month - 1]}"
    if p.primeiro_dia == p.ultimo_dia:
        return "hoje" if p.termina_hoje else f"em {p.ultimo_dia:%d/%m}"
    return f"em {len(p.dias)} dias"


def _contagem_dos_niveis(ativos: list[Alerta]) -> str:
    partes = []
    for nivel, um, varios in (
        ("critico", "crítico", "críticos"),
        ("urgente", "urgente", "urgentes"),
        ("atencao", "de atenção", "de atenção"),
        ("info", "informativo", "informativos"),
    ):
        do_nivel = [a for a in ativos if a.nivel == nivel]
        previstos = sum(a.previsto for a in do_nivel)
        if previstos:
            partes.append(f"{previstos} previsto" + ("s" if previstos > 1 else ""))
        if n := len(do_nivel) - previstos:
            partes.append(f"{n} {um if n == 1 else varios}")
    return lista(partes) or "nada pedindo atenção"


def _resumo(dados: Leituras, todos: list[Alerta], f: Filtros) -> html.Section:
    base = [a for a in todos if da_tela(a, f)]
    ativos = [a for a in base if a.ativo]
    resolvidos = [a for a in base if not a.ativo]
    nomes = list(dict.fromkeys(a.curto for a in resolvidos if a.curto))
    nota_resolvidos = lista(nomes[:2] + ([f"mais {len(nomes) - 2}"] if len(nomes) > 2 else [])) or "nenhum no período"
    if f.faixa is not None:
        # O horário vai na nota, e não no título, para o cartão não quebrar em duas linhas.
        nota_resolvidos = f"{escrever_faixa(f.faixa)} · {nota_resolvidos}"
    graves = [a for a in resolvidos if a.nivel != "info" and a.inicio is not None and a.fim is not None]
    if graves:
        ultimo = graves[0]
        assert ultimo.inicio is not None and ultimo.fim is not None
        tempo = _cartao(
            "Tempo até resolver",
            duracao(ultimo.fim - ultimo.inicio),
            f"{ultimo.curto} {faixa(ultimo.inicio, ultimo.fim)}",
            "ruim" if ultimo.nivel == "critico" else "atencao",
        )
    else:
        tempo = _cartao("Tempo até resolver", "nenhum", "nenhum alerta resolvido no período", "suave")
    cartoes = [
        _cartao("Ativos agora", str(len(ativos)), _contagem_dos_niveis(ativos)),
        _cartao(f"Resolvidos {rotulo_do_periodo(f.periodo)}", str(len(resolvidos)), nota_resolvidos),
        tempo,
        _cartao("Canais ligados", "1 de 3", "Visor ligado; email e Telegram só com os avisos das rotinas"),
    ]
    return _secao(dados, [html.Div(cartoes, className="alr-cartoes")], "alr-solto")


# ── Como os avisos vão funcionar ─────────────────────────────────────────────


def _chip(nome: str, tom: str) -> html.Span:
    return html.Span(nome, className=f"alr-chip alr-chip-{tom}")


CAMINHO = (
    (
        "O que é vigiado",
        "Tudo o que vence ou pode falhar: credenciais e tokens, chaves de API, certificados, domínios, cotas, orçamento, rotinas e serviço fora do ar.",
        (("credencial do Verde", "verde"), ("chaves de API", "verde"), ("certificados", "verde")),
        False,
    ),
    (
        "Quem confere",
        "Uma rotina olha os prazos todo dia, e os alarmes da AWS olham as falhas o tempo todo. Não depende de alguém estar com o Visor aberto.",
        (("rotina diária de prazos", "verde"), ("alarmes da AWS", "verde")),
        False,
    ),
    (
        "Quando avisa",
        "O que vence: 14, 6 e 2 dias antes e no dia. O que falha: na primeira recusa, em até 10 minutos. Avisa de novo quando volta ao normal.",
        (("14 · 6 · 2 dias", "ouro"), ("no dia", "ouro"), ("voltou ao normal", "verde")),
        False,
    ),
    (
        "Por onde chega",
        "Sempre aqui no Visor. Por email e no grupo do Telegram, por enquanto só os avisos das rotinas: a renovação da credencial, as publicações e as mudanças fora do Terraform. Os alertas do Visor entram em breve.",
        (("Visor · ligado", "verde"), ("email · só das rotinas", "branco"), ("Telegram · só das rotinas", "cinza")),
        True,
    ),
)


def _como_funciona() -> html.Section:
    passos = [
        html.Li(
            [
                html.Span([html.Span(str(n), className="alr-passo-n"), html.Strong(titulo)], className="alr-passo-topo"),
                html.Span(texto, className="alr-passo-texto"),
                html.Div([_chip(nome, tom) for nome, tom in chips], className="alr-chips"),
            ],
            className="alr-passo" + (" alr-passo-ouro" if destaque else ""),
        )
        for n, (titulo, texto, chips, destaque) in enumerate(CAMINHO, start=1)
    ]
    return html.Section(
        [
            html.Div(
                [
                    html.H2("Como os avisos vão funcionar"),
                    html.Span("O caminho de um aviso, do que é vigiado até chegar na equipe. Vale para todas as aplicações conectadas.", className="alr-sub"),
                ],
                className="alr-q-topo alr-q-topo-col",
            ),
            html.Ol(passos, className="alr-passos"),
            html.Div(
                [
                    html.Div(
                        [
                            html.Span("A MENSAGEM LEVA", className="alr-leva-rotulo"),
                            html.Span("A aplicação, o ambiente, o nível, o que aconteceu, o prazo, o que fazer e o link para abrir no Visor."),
                        ],
                        className="alr-leva alr-leva-sim",
                    ),
                    html.Div(
                        [
                            html.Span("A MENSAGEM NUNCA LEVA", className="alr-leva-rotulo"),
                            html.Span("O valor de uma credencial, token ou chave, nem dado de pessoa atendida ou de conversa."),
                        ],
                        className="alr-leva alr-leva-nao",
                    ),
                ],
                className="alr-levas",
            ),
        ],
        className="alr-q",
        **aria(label="Como os avisos vão funcionar"),
    )


# ── Lista e detalhe ──────────────────────────────────────────────────────────


def _canais_do_alerta(a: Alerta) -> list[Any]:
    """Os avisos que saíram: o Visor sempre; email e Telegram só onde a própria rotina avisa."""
    pela_rotina = a.regra in ("rotina", "renovou")
    return [
        html.Span("AVISOS ENVIADOS", className="alr-rotulo"),
        _chip("Visor", "verde"),
        _chip("Email · a rotina avisa", "verde") if pela_rotina else _chip("Email · em breve", "ouro"),
        _chip("Telegram · a rotina avisa", "verde") if pela_rotina else _chip("Telegram · em breve", "cinza"),
    ]


def _detalhe(a: Alerta, meus: dict[str, list[str]]) -> html.Article:
    n = NIVEIS[a.nivel]
    vendo, resolvido = a.chave in meus["vendo"], a.chave in meus["resolvidos"]
    situacao = "Resolvido" if resolvido else a.situacao
    return html.Article(
        [
            html.Div(
                [
                    html.Div(
                        [
                            html.Span(f"{a.nome_do_nivel} · {situacao}", className="alr-selo", style={"color": n.texto, "background": n.fundo}),
                            html.H2(_texto(a.titulo)),
                            html.Span([a.app, " · ", *_texto(a.onde)], className="alr-sub"),
                        ],
                        className="alr-det-titulo",
                    ),
                    html.Div(
                        [
                            _botao(
                                MEU,
                                "vendo",
                                a.chave,
                                "Você está vendo ✓" if vendo else "Estou vendo",
                                "alr-ver" + (" ligado" if vendo else ""),
                                **aria(pressed="true" if vendo else "false"),
                            ),
                            _botao(MEU, "resolvidos", a.chave, "Reabrir" if resolvido else "Marcar resolvido", "alr-resolver"),
                        ],
                        className="alr-det-botoes",
                    ),
                ],
                className="alr-det-topo",
            ),
            html.Div(
                [
                    html.Div([html.Span("O QUE ACONTECEU", className="alr-rotulo"), html.Span(_texto(a.oque))], className="alr-caixa"),
                    html.Div(
                        [html.Span("IMPACTO NAS PESSOAS ATENDIDAS", className="alr-rotulo"), html.Span(_texto(a.impacto))],
                        className="alr-caixa alr-caixa-impacto",
                    ),
                ],
                className="alr-det-grade",
            ),
            html.Div([html.Span("CAUSA", className="alr-rotulo"), html.Span(_texto(a.causa))], className="alr-bloco"),
            html.Div(
                [html.Span("COMO RESOLVER", className="alr-rotulo"), html.Ol([html.Li(_texto(p)) for p in a.passos], className="alr-passos-lista")],
                className="alr-bloco",
            ),
            html.Div(
                [
                    html.Span("LINHA DO TEMPO", className="alr-rotulo"),
                    html.Ol(
                        [
                            html.Li(
                                [
                                    html.Span(className="alr-tempo-ponto", style={"background": NIVEIS[m.nivel].cor}),
                                    html.Span(m.quando, className="alr-tempo-quando"),
                                    html.Span(m.texto),
                                ],
                                className="alr-tempo-item",
                            )
                            for m in a.tempo
                        ],
                        className="alr-tempo",
                    ),
                ],
                className="alr-bloco",
            ),
            html.Div(_canais_do_alerta(a), className="alr-canais"),
        ],
        className="alr-detalhe",
        **aria(label="Detalhe do alerta"),
    )


def _item(a: Alerta, aberto: bool) -> html.Button:
    n = NIVEIS[a.nivel]
    return _botao(
        CLIQUE,
        "abrir",
        a.chave,
        [
            html.Span(className="alr-item-barra", style={"background": n.cor}),
            html.Span(
                [
                    html.Span(
                        [html.Span(a.nome_do_nivel, className="alr-item-nivel", style={"color": n.texto}), html.Span(a.situacao, className="alr-item-sit")],
                        className="alr-item-linha",
                    ),
                    html.Strong(_texto(a.titulo)),
                    html.Span(f"{a.app} · {a.quando}", className="alr-item-quando"),
                ],
                className="alr-item-corpo",
            ),
        ],
        "alr-item" + (" aberto" if aberto else ""),
        **aria(pressed="true" if aberto else "false"),
    )


def _lista_e_detalhe(dados: Leituras, todos: list[Alerta], f: Filtros, esc: Escolha, meus: dict[str, list[str]]) -> html.Section:
    base = [a for a in todos if da_tela(a, f)]
    contas = {"todos": len(base), "ativos": sum(a.ativo for a in base), "resolvidos": sum(not a.ativo for a in base)}
    visiveis = [a for a in base if esc.sit == "todos" or (a.ativo if esc.sit == "ativos" else not a.ativo)]
    aberto = next((a for a in visiveis if a.chave == esc.aberto), visiveis[0] if visiveis else None)
    abas: list[Any] = [
        _botao(
            CLIQUE,
            "sit",
            chave,
            f"{nome} {contas[chave]}",
            "alr-aba" + (" ativa" if chave == esc.sit else ""),
            role="tab",
            **aria(selected="true" if chave == esc.sit else "false"),
        )
        for chave, nome in SITUACOES
    ]
    if f.app != "todas":
        abas.append(html.Span(f"só {NOMES[f.app]}", className="alr-so"))
    falhou = [
        c
        for c in ("incidentes", "credencial:producao", "alarmes", "aplicacoes")
        if (lida := dados.leitura(c)) is not None and lida.estado is Estado.INDISPONIVEL
    ]
    itens: list[Any] = [_item(a, a is aberto) for a in visiveis]
    if not visiveis:
        itens.append(html.P("Nenhum alerta com esse filtro.", className="alr-nenhum texto-vazio"))
    if esc.sit != "ativos" and antes_dos_logs(f.periodo, dados.agora):
        itens.append(
            html.P(
                f"As recusas do Verde vêm dos logs, que guardam só os últimos {fontes.DIAS_DO_REGISTRO} dias: antes disso, a lista não tem recusas.",
                className="alr-nenhum texto-vazio",
            )
        )
    if falhou:
        itens.append(html.P("Não deu para ler tudo agora: a lista pode estar incompleta.", className="alr-nenhum texto-aviso"))
    lado = html.Div([html.Div(abas, className="alr-abas", role="tablist", **aria(label="Situação")), *itens], className="alr-lista")
    detalhe: Any = (
        _detalhe(aberto, meus) if aberto is not None else html.Article(html.P("Escolha um alerta na lista.", className="texto-vazio"), className="alr-detalhe")
    )
    return _secao(dados, [lado, detalhe], "alr-solto alr-par")


# ── Email e Telegram ─────────────────────────────────────────────────────────


class Exemplo(NamedTuple):
    nome: str
    assunto: str
    nivel: str  # o selo
    cor: str
    oque: str
    impacto: str
    fazer: str


def exemplos(dados: Leituras) -> dict[str, Exemplo]:
    """Os três exemplos do desenho, montados com o dado real: o próximo vencimento da produção e
    a última recusa (o começo e a volta). Sem o dado, o exemplo não aparece."""
    saida: dict[str, Exemplo] = {}
    c = dados.credencial(Ambiente.PRODUCAO)
    if c is not None:
        saida["vence"] = Exemplo(
            "Vai vencer",
            f"[Atenção] Maria, produção: a credencial do Verde vence em {DIAS_DO_PRIMEIRO_AVISO} dias",
            "ATENÇÃO",
            NIVEIS["atencao"].cor,
            f"A credencial do Verde da produção vale até {_dh(c.valida_ate)}. Faltam {DIAS_DO_PRIMEIRO_AVISO} dias.",
            "nenhum hoje. Se vencer sem renovar, as conversas de pessoa presa vão para o atendimento humano.",
            "nada, se a rotina renovar perto do prazo. Confira no Visor se os serviços da produção receberam a nova.",
        )
    incidentes: list[IncidenteDeCredencial] = [i for i in dados.valor("incidentes") or [] if i.ambiente is Ambiente.PRODUCAO]
    ultimo = max(incidentes, key=lambda i: i.inicio, default=None)
    if ultimo is not None:
        saida["falha"] = Exemplo(
            "Falhou",
            "[Crítico] Maria, produção: o Verde recusou a credencial",
            "CRÍTICO",
            NIVEIS["critico"].cor,
            f"Desde {_dh(ultimo.inicio)}, as consultas da produção ao Verde voltam recusadas (401 ou 403).",
            "as conversas de pessoa presa vão para o atendimento humano.",
            "conferir que credencial cada serviço da produção usa, gravar a nova onde faltar e reiniciar o serviço.",
        )
        if ultimo.fim is not None:
            saida["normal"] = Exemplo(
                "Voltou ao normal",
                "[Resolvido] Maria, produção: o Verde voltou a aceitar a credencial",
                "RESOLVIDO",
                NIVEIS["info"].cor,
                f"As consultas ao Verde voltaram em {_dh(ultimo.fim)}. O problema durou {duracao(ultimo.fim - ultimo.inicio)}.",
                "as conversas de pessoa presa voltaram a seguir na Maria.",
                "nada. A causa e o que mudou ficam no histórico do alerta.",
            )
    return saida


def _email(dados: Leituras, esc: Escolha) -> html.Div:
    todos = exemplos(dados)
    chave = esc.exemplo if esc.exemplo in todos else next(iter(todos), "")
    topo = html.Div([html.H2("Como chega por email"), _chip("em breve", "ouro")], className="alr-q-topo")
    if not todos:
        return html.Div([topo, html.P("Sem leitura da credencial agora para montar o exemplo.", className="texto-aviso")], className="alr-q alr-meio")
    ex = todos[chave]
    botoes = [
        _botao(CLIQUE, "exemplo", k, e.nome, "alr-exemplo" + (" ativo" if k == chave else ""), **aria(pressed="true" if k == chave else "false"))
        for k, e in todos.items()
    ]
    return html.Div(
        [
            topo,
            html.Div(botoes, className="alr-exemplos", role="group", **aria(label="Escolher exemplo")),
            html.Div(
                [
                    html.Div(
                        [html.Span([html.Strong("De:"), " Visor · DGD"]), html.Span([html.Strong("Assunto:"), " ", ex.assunto])], className="alr-email-topo"
                    ),
                    html.Div(
                        [
                            html.Span(ex.nivel, className="alr-email-selo", style={"background": ex.cor}),
                            html.Span(ex.oque),
                            html.Span([html.Strong("Impacto:"), " ", ex.impacto]),
                            html.Span([html.Strong("O que fazer:"), " ", ex.fazer]),
                            dcc.Link("Abrir no Visor", href="/alertas", className="alr-email-botao"),
                        ],
                        className="alr-email-corpo",
                    ),
                ],
                className="alr-email",
            ),
        ],
        className="alr-q alr-meio",
    )


def _telegram(dados: Leituras) -> html.Div:
    mensagens: list[Any] = []
    c = dados.credencial(Ambiente.PRODUCAO)
    if c is not None:
        aviso = c.valida_ate.astimezone(FUSO) - timedelta(days=DIAS_DE_URGENTE)
        mensagens.append(
            html.Div(
                [
                    html.Strong("Visor DGD", className="alr-tg-de"),
                    html.Span([html.Span("URGENTE", className="alr-tg-nivel", style={"color": NIVEIS["urgente"].cor}), " · Maria · produção"]),
                    html.Span(f"A credencial do Verde vence em {DIAS_DE_URGENTE} dias ({_d(c.valida_ate)})."),
                    html.Span("A rotina renova sozinha; confira se os serviços da produção receberam."),
                    html.Span("Abrir no Visor", className="alr-tg-link"),
                    html.Span(_d(aviso), className="alr-tg-hora"),
                ],
                className="alr-tg-msg",
            )
        )
    incidentes: list[IncidenteDeCredencial] = [i for i in dados.valor("incidentes") or [] if i.ambiente is Ambiente.PRODUCAO]
    ultimo = max(incidentes, key=lambda i: i.inicio, default=None)
    if ultimo is not None:
        mensagens.append(
            html.Div(
                [
                    html.Span([html.Span("CRÍTICO", className="alr-tg-nivel", style={"color": NIVEIS["critico"].cor}), " · Maria · produção"]),
                    html.Span(f"O Verde recusou a credencial (401 ou 403) desde {_dh(ultimo.inicio)}."),
                    html.Span("Conversas de pessoa presa indo ao atendimento humano."),
                    html.Span("Abrir no Visor", className="alr-tg-link"),
                    html.Span(_dh(ultimo.inicio), className="alr-tg-hora"),
                ],
                className="alr-tg-msg",
            )
        )
        if ultimo.fim is not None:
            mensagens.append(
                html.Div(
                    [
                        html.Span([html.Span("RESOLVIDO", className="alr-tg-nivel", style={"color": NIVEIS["info"].cor}), " · Maria · produção"]),
                        html.Span(f"As consultas ao Verde voltaram. Durou {duracao(ultimo.fim - ultimo.inicio)}."),
                        html.Span(_dh(ultimo.fim), className="alr-tg-hora"),
                    ],
                    className="alr-tg-msg",
                )
            )
    conversa: Any = mensagens or html.P("Sem leitura da credencial agora para montar o exemplo.", className="texto-aviso")
    return html.Div(
        [
            html.Div([html.H2("Como chega no Telegram"), _chip("em breve · grupo da equipe", "cinza")], className="alr-q-topo"),
            html.Div(conversa, className="alr-tg"),
            html.Span("No Telegram só o que é urgente ou crítico, e o aviso de que voltou ao normal. O resto fica no email e no Visor.", className="alr-sub"),
        ],
        className="alr-q alr-meio",
    )


# ── Regras de alerta ─────────────────────────────────────────────────────────

# (regra, o que vigia, quando avisa, Visor, Email, Telegram). O Visor está ligado onde ele lê o
# dado; email e Telegram, só onde a própria rotina avisa (a falha da renovação e das publicações).
REGRAS = (
    ("vence", "Credencial vence", "14, 6 e 2 dias antes; no dia", True, False, False),
    ("recusa", "Credencial recusada (401 ou 403)", "na primeira recusa lida nos logs", True, False, False),
    ("chave", "Chave de API expirada ou recusada", "na primeira recusa", False, False, False),
    ("certificado", "Certificado HTTPS vence", "30 e 7 dias antes", False, False, False),
    ("dominio", "Domínio vence", "60 e 15 dias antes", False, False, False),
    ("segredo", "Segredo sem troca", "mais de 90 dias", False, False, False),
    ("rotina", "Rotina automática não rodou", f"falhou, ou mais de {HORAS_SEM_RODAR} horas sem rodar", True, True, True),
    ("fora", "Serviço fora do ar", "sem cópia rodando, ou banco sem métrica", True, False, False),
    ("cota", "Cota ou disco perto do limite", "acima de 80%", False, False, False),
    ("orcamento", "Orçamento do mês", "80% e 100%, e a previsão do mês", True, False, False),
)


def _chave_liga(ligado: bool, canal: str) -> html.Span:
    return html.Span(
        html.Span(className="alr-liga-bola"),
        className="alr-liga" + (" ligado" if ligado else ""),
        role="img",
        **aria(label=f"{canal} {'ligado' if ligado else 'desligado'}"),
    )


def _regras() -> html.Section:
    linhas = [
        html.Tr(
            [
                html.Td(oque, className="alr-regra-oque"),
                html.Td(quando),
                html.Td(_chave_liga(visor, "Visor"), className="alr-centro"),
                html.Td(_chave_liga(email, "Email"), className="alr-centro"),
                html.Td(_chave_liga(tg, "Telegram"), className="alr-centro"),
            ]
        )
        for _, oque, quando, visor, email, tg in REGRAS
    ]
    return html.Section(
        [
            html.Div([html.H2("Regras de alerta"), html.Span("valem para todas as aplicações conectadas", className="alr-sub")], className="alr-q-topo"),
            html.Div(
                html.Table(
                    [
                        html.Thead(
                            html.Tr(
                                [
                                    html.Th("O que vigia"),
                                    html.Th("Quando avisa"),
                                    html.Th("Visor", className="alr-centro"),
                                    html.Th("Email", className="alr-centro"),
                                    html.Th("Telegram", className="alr-centro"),
                                ]
                            )
                        ),
                        html.Tbody(linhas),
                    ],
                    className="alr-tabela",
                ),
                className="alr-rolagem",
            ),
            html.Span(
                "Visor ligado onde ele já lê o dado. Email e Telegram ligados só onde a própria rotina avisa; Telegram só no que é urgente ou crítico, para o grupo não virar barulho.",
                className="alr-sub",
            ),
        ],
        className="alr-q",
    )


# ── A tela ───────────────────────────────────────────────────────────────────


def _meus(guardado: Any) -> dict[str, list[str]]:
    return marcar(guardado, None)


def corpo(dados: Leituras, f: Filtros, guardado: Any, meus: Any) -> list[Any]:
    todos = todos_os_alertas(dados)
    esc = de(guardado)
    return [
        _resumo(dados, todos, f),
        _como_funciona(),
        _lista_e_detalhe(dados, todos, f, esc, _meus(meus)),
        _secao(dados, [_email(dados, esc), _telegram(dados)], "alr-solto alr-grade-2", ["credencial:producao", "incidentes"]),
        _regras(),
    ]


def layout(
    periodo: str | None = None,
    de: str | None = None,
    ate: str | None = None,
    mes: str | None = None,
    horas: str | None = None,
    **_: str,
) -> html.Div:
    """O endereço guarda o filtro, como nas outras telas: ?periodo=, ?de=&ate=, ?mes= e ?horas=14-16."""
    dados = ler()
    inicial = intervalo.da_url(dados.agora, PADRAO, periodo, de, ate, mes)
    f = filtros(None, None, inicial, horas, dados.agora)
    filtros_do_topo = html.Div(
        [
            intervalo.filtro_de_intervalo(ID_DO_PERIODO, dados.agora, inicial),
            regua.filtro_de_horas(ID_DAS_HORAS, regua.valor(f.faixa), por_hora(todos_os_alertas(dados), f), NOMES_DA_REGUA),
        ],
        className="filtros-lado",
    )
    return html.Div(
        [
            _topo(filtros_do_topo),
            html.Header([html.H1("Alertas", className="tela-nome"), html.P(PERGUNTA, className="tela-pergunta alr-pergunta")], className="flx-cabecalho"),
            dcc.Store(id="alertas-escolha", data={}),
            dcc.Store(id="alertas-meus", storage_type="local"),
            # O calendário lê e grava o dia escolhido da tela; a Alertas não tem filtro de dia, e ele fica vazio.
            filtro_de_dia.armazem(TELA, None),
            html.Section(_filtro(f), id=ID_DOS_FILTROS, className="flx-filtro", **aria(label="Filtro dos alertas")),
            html.Div(corpo(dados, f, {}, None), id="alertas-corpo", className="tela-corpo flx-corpo alr-corpo"),
            html.Div(lista_de_fontes(dados.todas(), dados.agora), id="alertas-fontes"),
        ],
        className="tela tela-larga tela-porapp flx-tela alr-tela",
    )


@callback(
    Output(f"{ID_DO_PERIODO}-texto", "children"),
    Output(ID_DOS_FILTROS, "children"),
    Output("alertas-corpo", "children"),
    Output("alertas-fontes", "children"),
    Output(f"{ID_DAS_HORAS}-miolo", "children"),
    Output(f"{ID_DAS_HORAS}-rotulo", "children"),
    Input("relogio", "n_intervals"),
    Input(ID_DA_APP, "value"),
    Input(ID_DO_AMBIENTE, "value"),
    Input(ID_DO_PERIODO, "data"),
    Input(ID_DAS_HORAS, "data"),
    Input("alertas-escolha", "data"),
    Input("alertas-meus", "data"),
)
def atualizar(_: int | None, app: str | None, ambiente: str | None, escolhido: Any, horas: Any, guardado: Any, meus: Any) -> tuple[Any, ...]:
    dados = ler()
    f = filtros(app, ambiente, escolhido, horas, dados.agora)
    return (
        _texto_do_periodo(f),
        _filtro(f),
        corpo(dados, f, guardado, meus),
        lista_de_fontes(dados.todas(), dados.agora),
        regua.miolo(ID_DAS_HORAS, f.faixa, por_hora(todos_os_alertas(dados), f), NOMES_DA_REGUA),
        regua.rotulo(f.faixa),
    )


@callback(
    Output(ID_DO_PERIODO, "data", allow_duplicate=True),
    Output(ID_DAS_HORAS, "data", allow_duplicate=True),
    Input({"tipo": TIRAR, "v": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def tirar(_cliques: list[Any]) -> tuple[Any, Any]:
    """O x de cada filtro e o Limpar: o período volta aos 30 dias, o horário ao dia todo."""
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    # Um botão que acabou de nascer na faixa redesenhada também dispara, sem clique.
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    v = gatilho.get("v")
    return (
        intervalo.valor(PADRAO) if v in ("periodo", "tudo") else dash.no_update,
        None if v in ("horas", "tudo") else dash.no_update,
    )


@callback(
    Output("alertas-escolha", "data"),
    Input({"tipo": CLIQUE, "o": ALL, "v": ALL, "k": ALL}, "n_clicks"),
    State("alertas-escolha", "data"),
    prevent_initial_call=True,
)
def escolher(_cliques: list[Any], guardado: Any) -> Any:
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    # Um botão que acabou de nascer na tela redesenhada também dispara, sem clique.
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    return proxima(guardado, gatilho)


@callback(
    Output("alertas-meus", "data"),
    Input({"tipo": MEU, "o": ALL, "v": ALL, "k": ALL}, "n_clicks"),
    State("alertas-meus", "data"),
    prevent_initial_call=True,
)
def guardar_meu(_cliques: list[Any], meus: Any) -> Any:
    gatilho = dash.ctx.triggered_id
    valor = dash.ctx.triggered[0].get("value") if dash.ctx.triggered else None
    if not isinstance(gatilho, dict) or not valor:
        raise PreventUpdate
    return marcar(meus, gatilho)


# O nome da aplicação escolhida no botão, e a lista fecha (no navegador).
clientside_callback(
    """
function (v) {
  var nomes = %s;
  document.querySelectorAll("details.alr-app[open]").forEach(function (d) { d.removeAttribute("open"); });
  return nomes[v] || "Todas";
}
"""
    % dict(APPS).__repr__().replace("'", '"'),
    Output(f"{ID_DA_APP}-rotulo", "children"),
    Input(ID_DA_APP, "value"),
)


@callback(Output("menu-alertas-n", "children"), Output("menu-alertas-n", "hidden"), Input("relogio", "n_intervals"))
def contar_no_menu(_: int | None) -> tuple[str, bool]:
    """O número no item Notificações do menu, como no canvas: os alertas ativos agora."""
    ativos = sum(a.ativo for a in todos_os_alertas(ler()))
    return str(ativos), ativos == 0
