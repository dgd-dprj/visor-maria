"""Os alertas das aplicações, calculados a partir das leituras do Visor.

Até 14/12 eram a tela Alertas (o item Notificações do menu). Naquele dia a Nicole decidiu que as
Notificações falam só das novidades do próprio Visor (pages/notificacoes.py): os alertas das
aplicações (credencial, banco, alarmes) chegam pelo grupo da equipe no Telegram, e o Visor já os
mostra nas telas de cada assunto. O cálculo ficou aqui porque o conector de IA (ferramentas_ia.py)
responde com ele: alertas_ativos, alarmes_da_infra e avisos_enviados.

Cada alerta sai de uma leitura do Visor:
- a credencial do Verde de cada ambiente (vence em 14 dias ou menos; a conferência parada há
  mais de 30 horas), as recusas (401 e 403) e as renovações;
- as rotinas do GitHub que estão falhando;
- os alarmes da conta (nenhum ligado vira um alerta; disparado, outro);
- as funções e os bancos das outras aplicações (erros em 7 dias, banco sem métrica);
- os grupos de log que guardam para sempre;
- o orçamento da conta (80% e 100%, e a previsão do mês);
- os serviços da Maria sem cópia rodando, e a Virgínia recebendo pedidos perto da renovação
  (a rotina grava a credencial nova só em São Paulo).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta
from functools import partial
from typing import Any, NamedTuple

from painel.aplicacoes import NOMES, ORDEM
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
SITUACOES = (("naolidas", "Não lidas"), ("ativos", "Ativos"), ("resolvidos", "Resolvidos"), ("salvas", "Salvas"))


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


# (regra, o que vigia, quando avisa, Visor, Telegram). O Visor está ligado onde ele lê o dado; o
# Telegram, onde a Maria ou a rotina já avisam o grupo (14/12: saiu a coluna do email, que não
# tem ninguém assinando).
REGRAS = (
    ("vence", "Credencial vence", "14, 6 e 2 dias antes; no dia", True, False),
    ("recusa", "Credencial recusada (401 ou 403)", "na primeira recusa lida nos logs", True, True),
    ("chave", "Chave de API expirada ou recusada", "na primeira recusa", False, False),
    ("certificado", "Certificado HTTPS vence", "30 e 7 dias antes", False, False),
    ("dominio", "Domínio vence", "60 e 15 dias antes", False, False),
    ("segredo", "Segredo sem troca", "mais de 90 dias", False, False),
    ("rotina", "Rotina automática não rodou", f"falhou, ou mais de {HORAS_SEM_RODAR} horas sem rodar", True, True),
    ("fora", "Serviço fora do ar", "sem cópia rodando, ou banco sem métrica", True, True),
    ("cota", "Cota ou disco perto do limite", "acima de 80%", False, True),
    ("orcamento", "Orçamento do mês", "80% e 100%, e a previsão do mês", True, False),
)
