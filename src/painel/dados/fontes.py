"""O que cada tela pergunta à camada de dados, e de onde cada resposta vem.

`FonteDeDados` é o contrato. O simulado e a fonte real (CloudWatch e GitHub,
ainda por fazer) implementam o mesmo contrato e devolvem as mesmas `Fonte`s,
para a tela não saber qual dos dois está ligado.

Os nomes técnicos seguem o levantamento de 23/10: produção e release se separam
pelo grupo de logs, pelo serviço do ECS e pelo target group. Nada aqui lê o
banco: a #309 bloqueia o banco como fonte. Nada lê o segredo da credencial.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import NamedTuple, Protocol

from painel.dados.modelo import (
    AMBIENTE_DA_ORIGEM,
    FUSO,
    QA,
    AcessoNoDia,
    AcessosComQuem,
    Alarme,
    AlertaDeCodigo,
    Ambiente,
    ChamadasAoVerde,
    ChamadasDaIA,
    ContagemPorDia,
    ContagemPorHora,
    ConversasDoFluxo,
    ConversasNoDia,
    CpuELatencia,
    Credencial,
    CustosDaConta,
    Desfecho,
    DesfechoDoFluxo,
    DiaDoModelo,
    DiaDoVerde,
    DuracaoDasConversas,
    DuracaoDoVerde,
    EncaminhamentoNoDia,
    EnvioDoWhatsapp,
    ErroDaIA,
    FerramentaDeDesenvolvimento,
    Fonte,
    GastoDaConta,
    GastoDeIA,
    GastoDoAssunto,
    GrupoDeLog,
    HoraDaInfra,
    HorarioDaConferencia,
    IncidenteDeCredencial,
    Leitura,
    MaquinaDoVisor,
    MariaPorHora,
    ModulosDaMaria,
    MudancaNaAplicacao,
    MudancaNaConta,
    MudancaNaIA,
    OcorrenciasDoPeriodo,
    OrcamentoDaConta,
    OrcamentoDoVisor,
    Origem,
    OrigemNaoAtendida,
    ProblemaNoDia,
    PublicacaoNoMes,
    PublicacoesDoVisor,
    RecursoDaAplicacao,
    RecursosDoServico,
    Renovacao,
    RequisicoesPorHora,
    RespostasComErro,
    ResultadoDoVerde,
    ResumoDoDia,
    ResumoDoOrquestrador,
    ResumoDoPeriodo,
    RodadaDaTriagem,
    Rotina,
    SaudeServico,
    ServicoNoAr,
    SistemaNoDia,
    TempoDeResposta,
    TokensDoDia,
    TokensRegistrados,
    TomDaIA,
    TomNaProducao,
    TrechoDeNaoEncontrado,
    UsoDaIA,
    UsoDaIntegracaoNoDia,
    Versoes,
)

# O release passou para São Paulo em 16/11, com os nomes terminados em -sp, e o da
# Virgínia foi desligado (maria-langgraph-pp, docs/infra-sa-east-1.md, #463 e #500).
# A produção roda nas duas regiões desde 26/11 e, desde 27/11, quase só em São Paulo
# (#509 da Maria): os logs de produção são lidos das duas e somados (GRUPOS_DE_LOGS).
# As métricas de servidor (CPU, memória, pedidos, banco, NAT, IA) da produção são lidas em
# São Paulo desde 30/11 (maria-langgraph-pp, infra/terraform-sp/prod.tf): o serviço
# api-prod-sp, no mesmo cluster, balanceador, banco, proxy e NAT do release. Os dias antes
# de 26/11 dessas métricas ficaram na Virgínia e não aparecem nos gráficos de servidor.
REGIAO = {Ambiente.PRODUCAO: "sa-east-1", Ambiente.RELEASE: "sa-east-1"}
# O CloudFront e a Lambda do e-mail mandam as métricas só para a Virgínia, nos dois ambientes.
REGIAO_GLOBAL = "us-east-1"
# Os alarmes de infra/alertas ficam onde a Maria roda, em São Paulo (30/11).
REGIAO_DOS_ALARMES = "sa-east-1"
GRUPO_PRODUCAO_VIRGINIA = "/ecs/maria-langgraph-pp/api"
GRUPO_PRODUCAO_SP = "/ecs/maria-langgraph-pp-prod-sp/api"
GRUPO_RELEASE = "/ecs/maria-langgraph-pp-release-sp/api"
# Onde cada ambiente grava os logs: (região, grupo). O Logs Insights não junta grupos de
# regiões diferentes numa consulta; o leitor consulta cada região e junta (dados/juntar.py).
GRUPOS_DE_LOGS: dict[Ambiente, tuple[tuple[str, str], ...]] = {
    Ambiente.PRODUCAO: (("us-east-1", GRUPO_PRODUCAO_VIRGINIA), ("sa-east-1", GRUPO_PRODUCAO_SP)),
    Ambiente.RELEASE: (("sa-east-1", GRUPO_RELEASE),),
}
# O nome que a tela mostra na fonte de cada número.
GRUPO_DE_LOGS = {
    Ambiente.PRODUCAO: f"{GRUPO_PRODUCAO_VIRGINIA} e {GRUPO_PRODUCAO_SP}",
    Ambiente.RELEASE: GRUPO_RELEASE,
}
CLUSTER = {Ambiente.PRODUCAO: "maria-langgraph-pp-sp", Ambiente.RELEASE: "maria-langgraph-pp-sp"}
SERVICO_ECS = {Ambiente.PRODUCAO: "api-prod-sp", Ambiente.RELEASE: "api-release-sp"}
TARGET_GROUP = {
    Ambiente.PRODUCAO: "maria-langgraph-pp-prod-sp",
    Ambiente.RELEASE: "maria-langgraph-pp-release-sp",
}
LOGS_DO = {Ambiente.PRODUCAO: "logs de produção", Ambiente.RELEASE: "logs do release"}
# Na tela financeira, para quem lê de finanças: o mesmo grupo de logs, sem a palavra técnica.
REGISTRO_DO = {Ambiente.PRODUCAO: "registro da aplicação em produção", Ambiente.RELEASE: "registro da aplicação no release"}
# A infraestrutura de cada ambiente (levantamento de 10/11, pelas métricas): a
# distribuição do CloudFront de produção teve 4.107 pedidos em 7 dias, e a do release, 286.
# A do release em São Paulo é a de cloudfront.tf (api_https_url_release_sp), em uso desde 16/11.
# A produção em São Paulo (30/11): a distribuição "producao em Sao Paulo (Tykhe)"; o banco,
# o proxy e a saída NAT são os mesmos do release (bancos diferentes na mesma instância).
DISTRIBUICAO = {Ambiente.PRODUCAO: "E15UCXS2V6UD8I", Ambiente.RELEASE: "E1ZY4LVRDV8EK3"}
BANCO = {Ambiente.PRODUCAO: "maria-chat-sp-pg", Ambiente.RELEASE: "maria-chat-sp-pg"}
PROXY_DO_BANCO = {Ambiente.PRODUCAO: "maria-chat-sp-proxy", Ambiente.RELEASE: "maria-chat-sp-proxy"}
SAIDA_NAT = {Ambiente.PRODUCAO: "nat-02426cb2130abd20b", Ambiente.RELEASE: "nat-02426cb2130abd20b"}
# Uma função só, na Virgínia, para os dois ambientes.
FUNCAO_DO_EMAIL = "maria-email-nudecon"
# O modelo de conversa da produção na Virgínia, até 26/11.
MODELO_DE_CHAT = "us.anthropic.claude-haiku-4-5-20251001-v1:0"
# Em São Paulo, o release e a produção usam o Qwen, para a inferência ficar no Brasil
# (terraform-sp, bedrock_model_id, o mesmo padrão nos dois). Nenhum modelo da Anthropic
# aparece nas métricas do Bedrock de São Paulo (30/11). O custo cobra cada modelo com o
# preço da sua região (painel/precos.py).
MODELO_DO = {Ambiente.PRODUCAO: "qwen.qwen3-vl-235b-a22b", Ambiente.RELEASE: "qwen.qwen3-vl-235b-a22b"}
MODELO_DE_EMBEDDING = "amazon.titan-embed-text-v2:0"
# O Bedrock nas duas regiões da conta (30/11): o custo lê todos os modelos que a métrica
# lista em cada uma, mais estes, que a métrica deixa de listar 2 semanas depois do último
# uso e que o histórico do custo precisa. Os de conversa somam nas telas de saúde do modelo.
REGIOES_DO_BEDROCK = ("us-east-1", "sa-east-1")
MODELOS_DE_CONVERSA = (("us-east-1", MODELO_DE_CHAT), ("sa-east-1", MODELO_DO[Ambiente.PRODUCAO]))
MODELOS_SEMPRE_LIDOS = (*MODELOS_DE_CONVERSA, ("us-east-1", MODELO_DE_EMBEDDING), ("sa-east-1", MODELO_DE_EMBEDDING))

# O Logs Insights cobra pelo que varre, e as telas ficam abertas o dia todo:
# as janelas são as menores que respondem à pergunta (levantamento, seção 5).
DIAS_DO_GRAFICO_DO_VERDE = 8
DIAS_DO_CUSTO = 30
# Os logs da aplicação guardam 30 dias (retention_in_days nos .tf de produção e do
# release, develop em 26/10): antes disso, só as métricas.
DIAS_DO_REGISTRO = 30


def primeiro_dia_nos_logs(agora: datetime) -> date:
    """O dia mais antigo que os logs ainda guardam inteiro: a retenção é de 30 dias."""
    return (agora - timedelta(days=DIAS_DO_REGISTRO)).date() + timedelta(days=1)


def ultimo_dia_do_mes(mes: date) -> date:
    return (mes.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)


def _quando(padrao: str, dia: date | None) -> str:
    """A janela no nome da fonte: a padrão ("nas últimas 24 horas"), o dia escolhido
    na tela, ou a hora escolhida (o `dia` é então o começo dela, um `datetime`)."""
    if dia is None:
        return padrao
    if isinstance(dia, datetime):
        return f"em {dia:%d/%m/%Y}, das {dia.hour}h às {dia.hour + 1}h"
    return f"em {dia:%d/%m/%Y}"


def _quando_ou_entre(padrao: str, dia: date | None, entre: tuple[date, date] | None) -> str:
    """Como `_quando`, e com um trecho de dias (o período da tela Fluxos, 02/12): "de 03/11 a 02/12"."""
    if dia is None and entre is not None:
        inicio, fim = entre
        return f"em {fim:%d/%m/%Y}" if inicio == fim else f"de {inicio:%d/%m/%Y} a {fim:%d/%m/%Y}"
    return _quando(padrao, dia)


def _logs(ambiente: Ambiente, nome: str, eventos: str) -> Fonte:
    return Fonte(curto=LOGS_DO[ambiente], nome=f"Logs da aplicação, {nome}", identificador=f"{GRUPO_DE_LOGS[ambiente]}, {eventos}", atraso="segundos")


def fonte_maria_por_hora(ambiente: Ambiente) -> Fonte:
    return _logs(
        ambiente,
        f"conversas hora a hora nos últimos {DIAS_DO_REGISTRO} dias, por fluxo, com como terminaram, os motivos do atendimento humano e o Verde",
        "eventos atendimento_criado, resposta_recebida, atendimento_finalizado (fluxoId, chatId, motivoHandoff) e verde_chamada (resultado, status)",
    )


def fonte_saude_servico(ambiente: Ambiente) -> Fonte:
    return Fonte(
        curto="balanceador",
        nome="Métrica do balanceador, containers saudáveis",
        identificador=f"AWS/ApplicationELB HealthyHostCount, {TARGET_GROUP[ambiente]}",
        atraso="cerca de 1 minuto",
    )


def fonte_implantacoes(ambiente: Ambiente) -> Fonte:
    return Fonte(
        curto="ECS",
        nome="Métrica do ECS, implantações em curso",
        identificador=f"ECS/ContainerInsights DeploymentCount, serviço {SERVICO_ECS[ambiente]}",
        atraso="cerca de 1 minuto",
    )


def fonte_ultimo_reinicio(ambiente: Ambiente) -> Fonte:
    return _logs(ambiente, "última subida do container", 'linha "Application startup complete."')


def fonte_resumo_do_dia(ambiente: Ambiente, dia: date | None = None) -> Fonte:
    return _logs(
        ambiente,
        _quando("desde 0h", dia),
        "eventos atendimento_criado, atendimento_finalizado, pergunta_enviada, verde_chamada e atendimento_sem_checkpoint",
    )


# O comando de renovação (painel/renovador.py, issue #14) grava uma linha JSON por ambiente e por dia, sem token.
GRUPO_DO_RENOVADOR = "/ecs/visor-maria/renovador"
REGIAO_DO_RENOVADOR = "sa-east-1"
AMBIENTE_NO_RENOVADOR = {Ambiente.PRODUCAO: "prod", Ambiente.RELEASE: "release"}


def fonte_credencial(ambiente: Ambiente) -> Fonte:
    # A validade vem do log da conferência diária ("status atual ... expiraEm"),
    # e não do segredo: o painel nunca lê a credencial.
    return Fonte(
        curto=f"GitHub e {LOGS_DO[ambiente]}",
        nome="Validade pelo log da conferência diária da credencial e pelo log da renovação do Visor; última consulta aceita pelos logs",
        identificador=(
            f'verificar-token-verde.yml, linha "status atual"; {GRUPO_DO_RENOVADOR}, evento renovacao_verde; {GRUPO_DE_LOGS[ambiente]}, evento verde_chamada'
        ),
        atraso="até 1 dia na validade, segundos na última consulta",
    )


def fonte_rotinas() -> Fonte:
    return Fonte(
        curto="GitHub",
        nome="Execuções das rotinas automáticas desde 19/09",
        identificador="GitHub Actions, dgd-dprj/maria-langgraph-pp",
        atraso="minutos",
    )


def fonte_renovacoes() -> Fonte:
    return Fonte(
        curto="GitHub",
        nome="Renovações feitas pela conferência diária da credencial e pelo comando do Visor",
        identificador=f'verificar-token-verde.yml, linhas "token renovado" e "container novo no ar"; {GRUPO_DO_RENOVADOR}, evento renovacao_verde',
        atraso="minutos",
    )


def fonte_verde_por_dia(ambiente: Ambiente) -> Fonte:
    return _logs(
        ambiente,
        f"consultas ao Verde por dia, últimos {DIAS_DO_GRAFICO_DO_VERDE} dias",
        "evento verde_chamada, campos resultado e status",
    )


def fonte_incidentes() -> Fonte:
    return Fonte(
        curto="logs de produção e logs do release",
        nome="Blocos de recusa da credencial (status 401 ou 403) nos 30 dias de logs, com as conversas que bateram na recusa",
        identificador=f"{GRUPO_DE_LOGS[Ambiente.PRODUCAO]} e {GRUPO_DE_LOGS[Ambiente.RELEASE]}, evento verde_chamada",
        atraso="segundos",
    )


def fonte_tempo_de_resposta(ambiente: Ambiente, dia: date | None = None) -> Fonte:
    return _logs(
        ambiente,
        f"tempo de resposta das rotas de atendimento {_quando('nas últimas 24 horas', dia)}",
        'linhas "incoming request" (req.url) e "request completed" (responseTime), ligadas pelo reqId',
    )


def fonte_duracao_do_verde(ambiente: Ambiente, dia: date | None = None) -> Fonte:
    return _logs(ambiente, f"duração das consultas ao Verde {_quando('nos últimos 7 dias', dia)}", "evento verde_chamada, campos chamada e duracaoMs")


def fonte_resultado_do_verde(ambiente: Ambiente, dia: date | None = None) -> Fonte:
    return _logs(
        ambiente, f"resultado das consultas ao Verde {_quando('nos últimos 7 dias', dia)}", "evento verde_chamada, campos resultado, status e tipoErro"
    )


def fonte_respostas_com_erro(ambiente: Ambiente, dia: date | None = None) -> Fonte:
    return _logs(
        ambiente,
        f"respostas 4xx e 5xx {_quando('nas últimas 24 horas', dia)}",
        'linhas "incoming request" (req.url) e "request completed" (res.statusCode), ligadas pelo reqId',
    )


def fonte_tokens_por_dia() -> Fonte:
    return Fonte(
        curto="Bedrock da conta inteira",
        nome="Tokens contados pelo Bedrock, por dia, para a conta AWS inteira (não separa ambiente nem projeto)",
        identificador=(
            "AWS/Bedrock InputTokenCount e OutputTokenCount de todos os modelos, na Virgínia e em São Paulo; "
            f"Invocations de {' e '.join(f'{m} ({r})' for r, m in MODELOS_DE_CONVERSA)}"
        ),
        atraso="cerca de 1 minuto",
    )


def fonte_gasto_de_ia() -> Fonte:
    return Fonte(
        curto="medição da AWS para a conta inteira",
        nome=(
            "Texto lido e escrito pela inteligência artificial e busca por semelhança, contados pela AWS dia a dia para a conta "
            "inteira (não separa ambiente nem projeto), vezes o preço de tabela"
        ),
        identificador=(
            "AWS/Bedrock InputTokenCount e OutputTokenCount, por ModelId, de todos os modelos que a métrica lista na Virgínia (us-east-1) "
            "e em São Paulo (sa-east-1), períodos de 1 dia em Brasília; preço de cada modelo da tabela pública da AWS (painel/precos.py)"
        ),
        atraso="cerca de 1 minuto",
    )


def fonte_gasto_por_assunto(ambiente: Ambiente) -> Fonte:
    return Fonte(
        curto=REGISTRO_DO[ambiente],
        nome=f"Atendimentos que terminaram e triagens, por assunto, com os tokens que a aplicação registrou ({REGISTRO_DO[ambiente]})",
        identificador=f"{GRUPO_DE_LOGS[ambiente]}, eventos atendimento_finalizado (fluxoId, tokensGastos) e orquestrador_* (tokensGastosTotal)",
        atraso="segundos",
    )


def fonte_resumo_do_periodo(origem: Origem, dia: date | None = None) -> Fonte:
    return _logs(
        AMBIENTE_DA_ORIGEM[origem],
        f"atendimentos {_quando('no período', dia)}",
        "eventos atendimento_criado, atendimento_finalizado, pergunta_enviada e ttl_confirmacao_solicitada",
    )


def fonte_nao_encontrado(origem: Origem) -> Fonte:
    return _logs(
        AMBIENTE_DA_ORIGEM[origem],
        'encerramentos por "RG não encontrado" e a credencial no mesmo período',
        "eventos atendimento_finalizado (motivoHandoff) e verde_chamada",
    )


def fonte_orquestrador() -> Fonte:
    return _logs(
        Ambiente.RELEASE,
        "conversas por escrita livre",
        "eventos orquestrador_fluxo_identificado, orquestrador_redirecionado, orquestrador_finalizado_sem_fluxo e orquestrador_pergunta_enviada",
    )


def fonte_sistema_no_dia(ambiente: Ambiente, dia: date | None = None) -> Fonte:
    return Fonte(
        curto=f"balanceador, {LOGS_DO[ambiente]} e GitHub",
        nome=f"O sistema {_quando('desde 0h', dia)}: tempo fora do ar, reinícios, erros de servidor, subidas e testes",
        identificador=(
            f"AWS/ApplicationELB HealthyHostCount e HTTPCode_Target_5XX_Count, {TARGET_GROUP[ambiente]}; "
            f'{GRUPO_DE_LOGS[ambiente]}, linha "Application startup complete."; GitHub Actions'
        ),
        atraso="cerca de 1 minuto",
    )


def fonte_atendimentos_por_hora(ambiente: Ambiente) -> Fonte:
    return _logs(ambiente, "atendimentos por hora num dia", "eventos atendimento_criado e atendimento_finalizado")


def fonte_atendimentos_por_dia(ambiente: Ambiente) -> Fonte:
    return _logs(ambiente, f"atendimentos por dia, últimos {DIAS_DO_REGISTRO} dias", "eventos atendimento_criado e atendimento_finalizado")


def fonte_desfechos(ambiente: Ambiente) -> Fonte:
    return _logs(ambiente, "como os atendimentos terminaram", "evento atendimento_finalizado, campo motivoHandoff")


def fonte_origem_nao_atendida(ambiente: Ambiente) -> Fonte:
    return _logs(
        ambiente,
        '"origem do processo não atendida", aberta pela consulta ao processo na mesma conversa',
        'eventos atendimento_finalizado (motivoHandoff) e verde_chamada (chamada "processo", resultado, tipoErro), contados por conversa',
    )


def fonte_requisicoes_por_hora(ambiente: Ambiente, dia: date | None = None) -> Fonte:
    return Fonte(
        curto="balanceador",
        nome=f"Requisições e erros de servidor por hora, {_quando('nas últimas 24 horas', dia)} (inclui a varredura de robôs)",
        identificador=f"AWS/ApplicationELB RequestCount e HTTPCode_Target_5XX_Count, {TARGET_GROUP[ambiente]}",
        atraso="cerca de 1 minuto",
    )


def fonte_recursos_do_servico(ambiente: Ambiente) -> Fonte:
    return Fonte(
        curto="ECS",
        nome="CPU e memória usadas pelo serviço, como parte do que a tarefa reserva",
        identificador=f"ECS/ContainerInsights CpuUtilized, CpuReserved, MemoryUtilized e MemoryReserved, serviço {SERVICO_ECS[ambiente]}",
        atraso="cerca de 1 minuto",
    )


# As peças das outras aplicações da DGD que as métricas da conta mostram (varredura de
# 27/11, conferida em 30/11 pelo ListMetrics): (aplicação, tipo, nome, região). O Visor
# só lê as métricas delas; a Autoriza Maria não aparece em nenhuma.
RECURSOS_DAS_APLICACOES: tuple[tuple[str, str, str, str], ...] = (
    ("email", "funcao", "maria-email-nudecon", "us-east-1"),
    ("coilab", "funcao", "coilab-api-prod-api", "us-east-1"),
    ("coilab", "funcao", "coilab-pre-authentication", "us-east-1"),
    ("coilab", "banco", "coilab-db", "us-east-1"),
    ("paineis", "banco", "db-dashboards", "us-east-1"),
    ("maria", "banco", BANCO[Ambiente.PRODUCAO], REGIAO[Ambiente.PRODUCAO]),
)
DIAS_DAS_APLICACOES = 7


def fonte_aplicacoes_da_dgd() -> Fonte:
    return Fonte(
        curto="métricas da conta",
        nome=f"Chamadas e erros das funções nos últimos {DIAS_DAS_APLICACOES} dias e se cada banco está no ar, das outras aplicações da DGD",
        identificador="AWS/Lambda Invocations e Errors; AWS/RDS CPUUtilization; "
        + ", ".join(nome for _, _, nome, _ in RECURSOS_DAS_APLICACOES)
        + "; regiões us-east-1 e sa-east-1",
        atraso="cerca de 1 minuto",
    )


def fonte_alarmes() -> Fonte:
    return Fonte(
        curto="alarmes",
        nome="Os alarmes que avisam a equipe (infra/alertas): o estado de agora e os disparos dos últimos 7 dias",
        identificador="CloudWatch Alarms com o prefixo visor-maria-, DescribeAlarms e DescribeAlarmHistory",
        atraso="cerca de 1 minuto",
    )


def fonte_cpu_e_latencia(dia: date | None = None) -> Fonte:
    return Fonte(
        curto="ECS e balanceador",
        nome=f"CPU do serviço e latência p99 do balanceador por hora, {_quando('nas últimas 24 horas', dia)}, produção e release",
        identificador=(
            f"AWS/ECS CPUUtilization (média), serviços {SERVICO_ECS[Ambiente.PRODUCAO]} e {SERVICO_ECS[Ambiente.RELEASE]}; "
            f"AWS/ApplicationELB TargetResponseTime (p99), {TARGET_GROUP[Ambiente.PRODUCAO]} e {TARGET_GROUP[Ambiente.RELEASE]}"
        ),
        atraso="cerca de 1 minuto",
    )


def _no_mes(mes: date | None) -> str:
    """ "nos últimos 30 dias", ou "em 10/2026", o mês escolhido no gráfico."""
    return "nos últimos 30 dias" if mes is None else f"em {mes:%m/%Y}"


def fonte_horarios_da_conferencia(mes: date | None = None) -> Fonte:
    return Fonte(
        curto="GitHub",
        nome=f"Hora em que cada conferência diária começou, {_no_mes(mes)}",
        identificador="GitHub Actions, verificar-token-verde.yml (agendada para 0 12 * * *, 9h em Brasília)",
        atraso="minutos",
    )


def fonte_verde_do_mes(ambiente: Ambiente, mes: date | None = None) -> Fonte:
    return _logs(ambiente, f"consultas ao Verde por dia, {_no_mes(mes)}", "evento verde_chamada, campos resultado e status")


def fonte_erros_da_ia(ambiente: Ambiente, dia: date | None = None) -> Fonte:
    return _logs(
        ambiente,
        f"falhas das funções de inteligência artificial {_quando('nos últimos 30 dias', dia)}",
        'linhas de erro "[classificar] falha", "[desambiguar] falha", "[extrair] falha", "[reescrever] falha" e "[sumarizar] falha"',
    )


def fonte_uso_da_ia(ambiente: Ambiente, dia: date | None = None) -> Fonte:
    return _logs(ambiente, f"perguntas escritas pela inteligência artificial {_quando('nos últimos 7 dias', dia)}", "evento pergunta_enviada, campo viaIA")


def fonte_saude_do_modelo() -> Fonte:
    return Fonte(
        curto="medição da AWS para a conta inteira",
        nome="Chamadas, erros, limitação e demora do modelo de conversa, por dia, nos últimos 14 dias (conta inteira)",
        identificador=(
            "AWS/Bedrock Invocations, InvocationClientErrors, InvocationServerErrors, InvocationThrottles, InvocationLatency e "
            f"OutputTokenCount, somados de {' e '.join(f'{m} ({r})' for r, m in MODELOS_DE_CONVERSA)}"
        ),
        atraso="cerca de 1 minuto",
    )


# O log do próprio Visor, em São Paulo (infra/painel/ec2.tf).
GRUPO_DO_PAINEL = "/visor-maria/painel"
REGIAO_DO_PAINEL = "sa-east-1"
# Os repositórios das aplicações que já publicam por pedido de mudança na main.
REPOSITORIOS = {"Maria": "dgd-dprj/maria-langgraph-pp", "Visor": "dgd-dprj/visor-maria"}


def fonte_acessos() -> Fonte:
    return Fonte(
        curto="log do Visor",
        nome=f"Entradas no Visor (aceitas e recusadas) e telas abertas, por dia, nos últimos {DIAS_DO_REGISTRO} dias; só a contagem, sem identificar ninguém",
        identificador=f"{GRUPO_DO_PAINEL} ({REGIAO_DO_PAINEL}), linhas visor_acesso (evento e detalhe)",
        atraso="segundos",
    )


CHAMADAS_DA_IA_NA_TELA = 20
# O programa de uma chamada que não disse qual é.
SEM_PROGRAMA = "desconhecido"
# As chamadas de antes de o log guardar o programa (03/12) vieram do Claude: o login do conector só
# aceitava as voltas do claude.ai e do Claude Code. Sem dizer qual dos dois.
PROGRAMA_DAS_ANTIGAS = "claude"


def fonte_chamadas_da_ia() -> Fonte:
    return Fonte(
        curto="log do Visor",
        nome=f"As {CHAMADAS_DA_IA_NA_TELA} chamadas mais novas do conector de IA e a primeira de cada programa com quem chamou, nos últimos {DIAS_DO_REGISTRO} dias (o log guarda quem chamou desde 04/12)",
        identificador=f"{GRUPO_DO_PAINEL} ({REGIAO_DO_PAINEL}), linhas visor_acesso evento=ia_chamada",
        atraso="segundos",
    )


def fonte_mudancas_nas_aplicacoes() -> Fonte:
    return Fonte(
        curto="GitHub",
        nome=f"Pedidos de mudança que entraram na produção de cada aplicação, nos últimos {DIAS_DO_REGISTRO} dias",
        identificador="GitHub, " + " e ".join(REPOSITORIOS.values()) + ": pedidos fechados na main",
        atraso="minutos",
    )


# ── Acessos e mudanças (04/12) ───────────────────────────────────────────────

# A linha do log com quem foi (login.registrar_quem), só para a administração.
MARCA_DE_QUEM = "visor_quem"
# Os primeiros nomes da equipe, com acento, pelo começo do email ou pelo login do GitHub.
# Quem não está aqui aparece pelo começo do email, com a primeira letra maiúscula.
NOMES_DA_EQUIPE = {"icaro": "Ícaro", "nicole": "Nicole", "marcelle": "Marcelle"}
NOMES_NO_GITHUB = {"icaroeduardo-lab": "Ícaro", "pivetadev": "Nicole"}
# A máquina do Visor (infra/painel/ec2.tf e escala.tf): o nome dela e o horário em que liga e desliga.
NOME_DA_MAQUINA = "visor-maria"
HORA_DE_LIGAR, HORA_DE_DESLIGAR = 8, 21
# O orçamento do próprio Visor (infra/painel/orcamento.tf).
ORCAMENTO_DO_VISOR = "visor-maria"
ROTINA_DE_PUBLICACAO = "publicar.yml"
# O CloudTrail guarda 90 dias de eventos de gestão, sem custo.
DIAS_DO_CLOUDTRAIL = 90
# As chamadas que mudam permissão, segredo, parâmetro ou login, por região. As do IAM e do Cognito
# ficam na Virgínia (o IAM é global; o grupo de usuários coilab-users mora lá).
MUDANCAS_NO_CLOUDTRAIL = {
    REGIAO_GLOBAL: (
        "CreateRole",
        "DeleteRole",
        "PutRolePolicy",
        "DeleteRolePolicy",
        "AttachRolePolicy",
        "DetachRolePolicy",
        "PutUserPolicy",
        "AttachUserPolicy",
        "DetachUserPolicy",
        "CreatePolicyVersion",
        "CreateUserPoolClient",
        "UpdateUserPoolClient",
        "CreateSecret",
        "PutSecretValue",
        "UpdateSecret",
    ),
    REGIAO_DO_PAINEL: ("CreateSecret", "PutSecretValue", "UpdateSecret", "PutParameter", "DeleteParameter"),
}


def primeiro_nome(identidade: str) -> str:
    """O primeiro nome: "icaro.eduardo@..." vira "Ícaro", e "nicole_x" vira "Nicole". Nunca devolve o email."""
    local = identidade.strip().split("@")[0].split(":")[-1]
    primeiro = local.replace("_", ".").replace("-", ".").split(".")[0].lower()
    return NOMES_DA_EQUIPE.get(primeiro, primeiro.capitalize()) if primeiro else "alguém"


def fonte_acessos_com_quem() -> Fonte:
    return Fonte(
        curto="log do Visor",
        nome=f"Quem entrou no Visor, as telas que abriu e as entradas recusadas, com o email, nos últimos {DIAS_DO_REGISTRO} dias (só para a administração)",
        identificador=f"{GRUPO_DO_PAINEL} ({REGIAO_DO_PAINEL}), linhas {MARCA_DE_QUEM} (evento, detalhe, papel e email)",
        atraso="segundos",
    )


def fonte_pessoas_com_acesso() -> Fonte:
    return Fonte(
        curto="lista de acesso",
        nome="Quantos emails estão na lista de quem pode entrar no Visor",
        identificador="Parameter Store, /visor-maria/emails-com-acesso (só a contagem sai da leitura)",
        atraso="na hora",
    )


def fonte_pedidos_do_mes() -> Fonte:
    return Fonte(
        curto="GitHub",
        nome="Pedidos de mudança que entraram na produção de cada aplicação, no mês escolhido",
        identificador="GitHub, " + " e ".join(REPOSITORIOS.values()) + ": pedidos fechados na main",
        atraso="minutos",
    )


def fonte_mudancas_na_conta() -> Fonte:
    return Fonte(
        curto="CloudTrail",
        nome=f"Mudanças de permissão, segredo, parâmetro e login na conta da AWS, no mês escolhido (o CloudTrail guarda {DIAS_DO_CLOUDTRAIL} dias); nunca o valor",
        identificador=f"CloudTrail LookupEvents em {REGIAO_GLOBAL} e {REGIAO_DO_PAINEL}: "
        + ", ".join(sorted({n for ns in MUDANCAS_NO_CLOUDTRAIL.values() for n in ns})),
        atraso="até 15 minutos",
    )


def fonte_maquina_do_visor() -> Fonte:
    return Fonte(
        curto="EC2",
        nome="A máquina do Visor: se está no ar, o tipo e a região",
        identificador=f"metadados da própria instância (IMDSv2: instance-type e placement/region); fora dela, EC2 DescribeInstances em {REGIAO_DO_PAINEL}, instância {NOME_DA_MAQUINA}",
        atraso="na hora",
    )


def fonte_publicacoes_do_visor() -> Fonte:
    return Fonte(
        curto="GitHub",
        nome=f"As publicações do Visor nos últimos {DIAS_DO_REGISTRO} dias e o vencimento do token do GitHub que o Visor usa",
        identificador=f"GitHub, {REPOSITORIOS['Visor']}: execuções de {ROTINA_DE_PUBLICACAO}; cabeçalho github-authentication-token-expiration",
        atraso="minutos",
    )


def fonte_leituras_com_falha() -> Fonte:
    return Fonte(
        curto="log do Visor",
        nome="Leituras do Visor recusadas ou sem resposta nas últimas 24 horas",
        identificador=f'{GRUPO_DO_PAINEL} ({REGIAO_DO_PAINEL}), linhas "leitura recusada", "leitura falhou", "leitura sem credencial" e "leitura com resposta inesperada"',
        atraso="segundos",
    )


def fonte_orcamento_do_visor() -> Fonte:
    return Fonte(
        curto="orçamento da AWS",
        nome="O orçamento do Visor e o gasto dele no mês",
        identificador=f"AWS Budgets (budgets:ViewBudget), orçamento {ORCAMENTO_DO_VISOR}",
        atraso="cerca de 1 dia",
    )


# Os grupos de log das aplicações que o Visor confere: (nome, aplicação). Um grupo sem prazo
# guarda para sempre, e o custo dele cresce todo mês.
GRUPOS_DE_LOG = (
    # Os da própria Maria, onde ela grava (tela Sistema, aba Erros e logs, 03/12).
    (GRUPO_PRODUCAO_VIRGINIA, "maria"),
    (GRUPO_PRODUCAO_SP, "maria"),
    (GRUPO_RELEASE, "maria"),
    ("/aws/lambda/maria-email-nudecon", "email"),
    ("/aws/rds/proxy/maria-chat-prod-proxy", "maria"),
    ("/aws/rds/proxy/maria-chat-sp-proxy", "maria"),
)


def fonte_grupos_de_log() -> Fonte:
    return Fonte(
        curto="CloudWatch Logs",
        nome="Quanto tempo cada grupo de log das aplicações guarda o que recebe",
        identificador="CloudWatch Logs (logs:DescribeLogGroups), retentionInDays, em Virgínia e São Paulo",
        atraso="segundos",
    )


def fonte_gasto_da_conta() -> Fonte:
    return Fonte(
        curto="Cost Explorer da AWS",
        nome="O gasto da conta inteira da AWS no mês, todas as aplicações juntas, como a fatura vai cobrar (estimado até o mês fechar)",
        identificador="Cost Explorer (ce:GetCostAndUsage), UnblendedCost, por mês",
        atraso="cerca de 1 dia",
    )


def fonte_custos_da_conta() -> Fonte:
    return Fonte(
        curto="Cost Explorer da AWS",
        nome="O gasto da conta inteira da AWS nos últimos 13 meses, por serviço, por região e dia a dia, e o dos bancos por tipo de uso",
        identificador="Cost Explorer (ce:GetCostAndUsage), UnblendedCost: mensal por SERVICE e REGION, diário, RDS por REGION e USAGE_TYPE, e mensal pela etiqueta Aplicacao",
        atraso="cerca de 1 dia",
    )


def fonte_orcamento_da_conta() -> Fonte:
    return Fonte(
        curto="orçamento da AWS",
        nome="O orçamento mensal da conta e a previsão do gasto do mês",
        identificador="AWS Budgets (budgets:ViewBudget) e Cost Explorer (ce:GetCostForecast)",
        atraso="cerca de 1 dia",
    )


# A rotina que diz a situação de cada ramo da Maria (tela Versões e publicações, desenho de 04/12): os
# testes na develop, o deploy do release na staging e o deploy da produção na main.
ROTINA_DO_RAMO = {"develop": "ci.yml", "staging": "deploy-release.yml", "main": "deploy-prod.yml"}


def fonte_publicacoes_da_maria() -> Fonte:
    return Fonte(
        curto="GitHub",
        nome="As publicações da Maria em produção no mês escolhido e se o deploy de cada uma deu certo",
        identificador=f"GitHub, dgd-dprj/maria-langgraph-pp: pedidos fechados na main no mês e execuções de {ROTINA_DO_RAMO['main']} pelo commit do merge",
        atraso="minutos",
    )


# A tela Conversas (07/12, #649 e #653 da Maria): a conversa inteira, como a Maria gravou. Só o release grava e
# devolve o texto (LER_HISTORICO); a produção espera as decisões de LGPD da #649. O endereço e a chave da API do
# release ficam neste segredo, como JSON {"endereco": "https://...", "chave": "..."}, preenchido fora do git.
SEGREDO_DA_API_DO_RELEASE = "visor-maria/api-do-release"
REGIAO_DA_API_DO_RELEASE = "sa-east-1"
DIAS_DAS_CONVERSAS = 7
CONVERSAS_NA_LISTA = 30


def fonte_conversas_recentes() -> Fonte:
    return Fonte(
        curto="logs do release",
        nome=f"As conversas do release nos últimos {DIAS_DAS_CONVERSAS} dias: o chatId, a primeira e a última linha e o fluxo",
        identificador=f"{GRUPO_RELEASE}, linhas com chatId, agrupadas por chatId (as {CONVERSAS_NA_LISTA} mais recentes)",
        atraso="segundos",
    )


# #88: a lista da tela Conversas vai até onde os logs guardam (30 dias), no release e na produção, de 30 em 30.
# Em 10/12, a produção teve cerca de 1.200 conversas em 30 dias.
DIAS_DO_HISTORICO = 30
CONVERSAS_NO_HISTORICO = 5000


def fonte_historico_de_conversas() -> Fonte:
    return Fonte(
        curto="logs do release e da produção",
        nome=(
            f"As conversas do release e da produção nos últimos {DIAS_DO_HISTORICO} dias (tudo o que os logs guardam): o chatId, "
            "a primeira e a última linha e o fluxo. Só o release tem o texto"
        ),
        identificador=(
            f"{GRUPO_RELEASE} e {GRUPO_PRODUCAO_SP}, linhas com chatId fora a leitura do Visor (historico_lido), agrupadas por chatId, "
            f"com os próximos assuntos (-assunto-N) dentro da conversa de origem (até {CONVERSAS_NO_HISTORICO} por ambiente)"
        ),
        atraso="segundos",
    )


def fonte_eventos_do_tom() -> Fonte:
    return Fonte(
        curto="logs do release",
        nome=f"As falhas do classificador de tom da Maria no release, nos últimos {DIAS_DAS_CONVERSAS} dias",
        identificador=f"{GRUPO_RELEASE}, eventos sentimento_nao_classificou e sentimento_saida_invalida",
        atraso="segundos",
    )


def fonte_classificador() -> Fonte:
    return Fonte(
        curto="Bedrock em São Paulo",
        nome="O classificador de tom da Maria rodado pelo Visor, sob pedido: o rótulo de cada mensagem, os tokens e o tempo",
        identificador="Bedrock Converse, qwen.qwen3-32b-v1:0, sa-east-1, prompt v4 de src/maria/ia/sentimento.py (#649, #691); nada é gravado",
        atraso="na hora",
    )


def fonte_linha_do_tempo() -> Fonte:
    return Fonte(
        curto="logs da Maria",
        nome="A linha do tempo da conversa: entrada, fluxo, consultas ao Verde, erros, encaminhamento e fim, com hora, minuto e segundo",
        identificador=(
            f"{GRUPO_RELEASE} ou {GRUPO_PRODUCAO_SP}, linhas da conversa e dos próximos assuntos (-assunto-N) com evento ou erro "
            "(level 50 ou mais), fora a leitura do Visor; perguntas e respostas seguidas juntas num trecho; sem texto"
        ),
        atraso="segundos",
    )


def fonte_conversa() -> Fonte:
    return Fonte(
        curto="API do release",
        nome="A conversa inteira, como a Maria gravou: quem escreveu cada mensagem, o texto e o tom que a Maria leu",
        identificador=f"GET /conversas/:chatId do release (LER_HISTORICO), com a chave do segredo {SEGREDO_DA_API_DO_RELEASE}; lida na hora, nunca guardada",
        atraso="na hora",
    )


def fonte_versoes() -> Fonte:
    return Fonte(
        curto="GitHub",
        nome="Onde está cada versão da Maria, o que espera para subir, as publicações em produção e os pedidos abertos",
        identificador=(
            "GitHub, dgd-dprj/maria-langgraph-pp: ramos develop, staging e main, o pedido de cada um e a situação de "
            f"{', '.join(ROTINA_DO_RAMO.values())}; comparação staging...develop e main...staging; "
            "pedidos de mudança fechados na main (30 dias) e abertos"
        ),
        atraso="minutos",
    )


def fonte_mudancas_na_ia() -> Fonte:
    return Fonte(
        curto="GitHub",
        nome="Mudanças no módulo de inteligência artificial da Maria, na branch develop",
        identificador="GitHub, dgd-dprj/maria-langgraph-pp, commits em src/maria/ia",
        atraso="minutos",
    )


# A tela Skills (03/12): o ramo de cada ambiente e a pasta das ferramentas da equipe.
RAMO_DO = {Ambiente.PRODUCAO: "main", Ambiente.RELEASE: "staging"}
RAMO_DAS_FERRAMENTAS = "develop"


def fonte_modulos_da_maria(ambiente: Ambiente) -> Fonte:
    return Fonte(
        curto="GitHub",
        nome=f"Os fluxos, subgrafos, funções de IA e integrações da Maria no ramo {RAMO_DO[ambiente]}",
        identificador=f"GitHub, dgd-dprj/maria-langgraph-pp, árvore do ramo {RAMO_DO[ambiente]}: src/maria/fluxos, subgrafos, ia e integracoes",
        atraso="minutos",
    )


def fonte_ferramentas_de_desenvolvimento() -> Fonte:
    return Fonte(
        curto="GitHub",
        nome="As skills, agentes, comandos e ganchos da pasta .claude da Maria, com a descrição e a última mudança de cada um",
        identificador=(
            f"GitHub, dgd-dprj/maria-langgraph-pp, ramo {RAMO_DAS_FERRAMENTAS}: .claude/skills/*/SKILL.md, .claude/agents, "
            ".claude/commands e .claude/hooks; o commit mais novo de cada arquivo"
        ),
        atraso="minutos",
    )


def fonte_integracoes_por_dia(ambiente: Ambiente) -> Fonte:
    return _logs(
        ambiente,
        f"envios pelo WhatsApp e emails ao NUDECON, por dia, últimos {DIAS_DO_REGISTRO} dias",
        "eventos whatsapp_envio_ok, whatsapp_envio_falhou, whatsapp_envio_erro, whatsapp_bridge_erro, email_nudecon_enviado e email_nudecon_falha, só contados",
    )


def fonte_tokens_registrados(ambiente: Ambiente) -> Fonte:
    return Fonte(
        curto=REGISTRO_DO[ambiente],
        nome=f"Tokens que as conversas da Maria registraram, por dia, nos últimos {DIAS_DO_REGISTRO} dias ({REGISTRO_DO[ambiente]})",
        identificador=(
            f"{GRUPO_DE_LOGS[ambiente]}, evento atendimento_finalizado (tokensGastos) e eventos orquestrador_fluxo_identificado, "
            "orquestrador_redirecionado, orquestrador_finalizado_sem_fluxo e orquestrador_pergunta_enviada (tokensGastosTotal)"
        ),
        atraso="segundos",
    )


# ── Fluxos ────────────────────────────────────────────────────────────────
# As janelas da tela Fluxos: os detalhes em 7 dias (ou no dia escolhido), o
# histórico e os problemas em 30, dia a dia.
DIAS_DOS_FLUXOS = 7


def fonte_conversas_por_fluxo(ambiente: Ambiente, dia: date | None = None) -> Fonte:
    return _logs(
        ambiente,
        f"conversas por fluxo, por respostas e por como terminaram, {_quando(f'nos últimos {DIAS_DOS_FLUXOS} dias', dia)}",
        "eventos atendimento_criado, atendimento_finalizado (destino), atendimento_expirado e resposta_recebida, juntados por conversa (chatId) e só contados",
    )


def fonte_desfechos_por_fluxo(ambiente: Ambiente, dia: date | None = None) -> Fonte:
    return _logs(
        ambiente,
        f"como cada fluxo terminou {_quando(f'nos últimos {DIAS_DOS_FLUXOS} dias', dia)}",
        "evento atendimento_finalizado, campos fluxoId, motivoHandoff e destino",
    )


def fonte_triagem(ambiente: Ambiente, dia: date | None = None, entre: tuple[date, date] | None = None) -> Fonte:
    return _logs(
        ambiente,
        f"como a triagem por escrita livre direcionou {_quando_ou_entre(f'nos últimos {DIAS_DOS_FLUXOS} dias', dia, entre)}",
        "eventos orquestrador_fluxo_identificado (flowId), orquestrador_redirecionado e orquestrador_finalizado_sem_fluxo (tipoCaso, destino), "
        "orquestrador_pergunta_enviada e orquestrador_inconsistencia",
    )


# O histórico dos fluxos: o período escolhido na tela, entre estes, até onde os
# logs guardam (DIAS_DO_REGISTRO). A comparação com o período anterior precisa do
# dobro: com 30 dias de logs, só 7 e 15 dias têm com o que comparar.
PERIODOS_DO_HISTORICO = tuple(p for p in (7, 15, 30, 90) if p <= DIAS_DO_REGISTRO)
PERIODO_PADRAO_DO_HISTORICO = 15


def fonte_historico_dos_fluxos(ambiente: Ambiente) -> Fonte:
    return _logs(
        ambiente,
        f"conversas por dia em que começaram, por fluxo e por como terminaram, últimos {DIAS_DO_REGISTRO} dias",
        "eventos atendimento_criado, atendimento_finalizado (destino) e atendimento_expirado, juntados por conversa (chatId) e só contados",
    )


def fonte_problemas_por_dia(ambiente: Ambiente) -> Fonte:
    return _logs(
        ambiente,
        f"problemas no caminho das conversas, por dia, últimos {DIAS_DO_REGISTRO} dias",
        "evento atendimento_finalizado com motivoHandoff falha_infra_verde; eventos atendimento_expirado, atendimento_sem_checkpoint, "
        "orquestrador_inconsistencia, whatsapp_envio_falhou, whatsapp_envio_erro, whatsapp_bridge_erro e whatsapp_status_entrega com status failed",
    )


def fonte_encaminhamentos(ambiente: Ambiente) -> Fonte:
    return _logs(
        ambiente,
        f"atendimentos que terminaram, por dia, destino e motivo, últimos {DIAS_DO_REGISTRO} dias",
        "evento atendimento_finalizado (fluxoId, destino, motivoHandoff); eventos orquestrador_finalizado_sem_fluxo e "
        "orquestrador_inconsistencia, só os que mandam para pessoa (campo destino)",
    )


def fonte_duracao_das_conversas(ambiente: Ambiente, dia: date | None = None, entre: tuple[date, date] | None = None) -> Fonte:
    return _logs(
        ambiente,
        f"quanto as conversas que terminaram levaram, do começo ao fim, {_quando_ou_entre(f'nos últimos {DIAS_DOS_FLUXOS} dias', dia, entre)}",
        "eventos atendimento_criado e atendimento_finalizado, juntados por conversa (chatId) e só contados",
    )


def fonte_envios_do_whatsapp(ambiente: Ambiente, dia: date | None = None) -> Fonte:
    return _logs(
        ambiente,
        f"envios ao WhatsApp e avisos de entrega {_quando(f'nos últimos {DIAS_DOS_FLUXOS} dias', dia)}",
        "eventos whatsapp_envio_ok, whatsapp_envio_falhou (status), whatsapp_envio_erro, whatsapp_bridge_erro e whatsapp_status_entrega (status, erroCodigo)",
    )


def fonte_ocorrencias(origem: Origem, dia: date | None = None) -> Fonte:
    return _logs(
        AMBIENTE_DA_ORIGEM[origem],
        f"cada problema, com a hora, a etapa e o código, {_quando('no trecho da origem', dia)}",
        'linhas "incoming request", "request completed" e de erro (err.type), ligadas pelo reqId; eventos verde_chamada (sem sucesso), '
        "email_nudecon_falha, atendimento_sem_checkpoint, orquestrador_inconsistencia e whatsapp_*; linhas de erro das funções de IA; "
        "e, para o que aconteceu depois, atendimento_finalizado, atendimento_expirado e resposta_recebida da mesma conversa (chatId, que não sai da fonte)",
    )


DIAS_DA_INFRA = 14


def _fonte_infra(ambiente: Ambiente, quando: str) -> Fonte:
    return Fonte(
        curto=f"CloudFront, balanceador, ECS, RDS, NAT, Bedrock, Lambda e {LOGS_DO[ambiente]}",
        nome=f"A infraestrutura hora a hora, {quando}",
        identificador=(
            f"AWS/CloudFront Requests, 5xxErrorRate e 4xxErrorRate, {DISTRIBUICAO[ambiente]}; "
            f"AWS/ApplicationELB TargetResponseTime (p99) e HealthyHostCount, {TARGET_GROUP[ambiente]}; "
            f"AWS/ECS CPUUtilization e MemoryUtilization e ECS/ContainerInsights DesiredTaskCount, serviço {SERVICO_ECS[ambiente]}; "
            f"AWS/RDS CPUUtilization, DatabaseConnections e FreeableMemory, {BANCO[ambiente]}; "
            f"AWS/NATGateway ErrorPortAllocation e PacketsDropCount, {SAIDA_NAT[ambiente]}; "
            f"AWS/Bedrock InvocationClientErrors, InvocationServerErrors e InvocationThrottles, {MODELO_DO[ambiente]}; "
            f"AWS/Lambda Errors e Throttles, {FUNCAO_DO_EMAIL}; região {REGIAO[ambiente]}; "
            f'{GRUPO_DE_LOGS[ambiente]}, evento verde_chamada (sem sucesso), linhas "request completed" acima de 30 s e "Application startup complete."'
        ),
        atraso="cerca de 1 minuto",
    )


def fonte_infra_por_hora(ambiente: Ambiente, dia: date | None = None) -> Fonte:
    return _fonte_infra(ambiente, _quando("nas últimas 24 horas", dia))


def fonte_infra_por_dia(ambiente: Ambiente) -> Fonte:
    return _fonte_infra(ambiente, f"juntada por dia, nos últimos {DIAS_DA_INFRA} dias")


# ── Tela Sistema do layout novo (Sistema.dc.html, 03/12) ──────────────────
# O período da tela: a última hora (de 5 em 5 minutos), as últimas 24 horas, os 7 ou 14 dias até
# hoje e um mês inteiro ("2026-11"), hora a hora. A métrica de 1 minuto fica só 15 dias na AWS.
JANELAS_DO_SISTEMA = ("1h", "24h", "7dias", "14dias")
DIAS_DA_METRICA_DE_MINUTO = 15


def mes_da_janela(janela: str) -> date | None:
    """O mês de uma janela "2026-11"; None nas outras."""
    try:
        return date.fromisoformat(f"{janela}-01")
    except ValueError:
        return None


# Desde 11/12 a tela Sistema usa o calendário de dois meses e a régua de horas: a janela é um
# trecho de dias, "2026-12-05/2026-12-11", com a faixa de horas opcional, "...@14-16". Um dia só
# com até 3 horas na régua vem de 5 em 5 minutos (o lugar da antiga "última hora").
HORAS_DE_CINCO_MINUTOS = 3


class JanelaDeDias(NamedTuple):
    primeiro: date
    ultimo: date
    faixa: tuple[int, int] | None

    @property
    def de_cinco_minutos(self) -> bool:
        return self.primeiro == self.ultimo and self.faixa is not None and self.faixa[1] - self.faixa[0] <= HORAS_DE_CINCO_MINUTOS


def janela_de_dias(primeiro: date, ultimo: date, faixa: tuple[int, int] | None = None) -> str:
    """ "2026-12-05/2026-12-11", ou "2026-12-11/2026-12-11@14-16" com a faixa de horas."""
    texto = f"{primeiro.isoformat()}/{ultimo.isoformat()}"
    return texto + (f"@{faixa[0]}-{faixa[1]}" if faixa is not None else "")


def dias_da_janela(janela: str) -> JanelaDeDias | None:
    """A janela de dias (com a faixa, se houver); None nas janelas antigas ("1h", "24h", o mês)."""
    dias, _, horas = janela.partition("@")
    try:
        de, ate = (date.fromisoformat(d) for d in dias.split("/"))
    except ValueError:
        return None
    if ate < de:
        return None
    faixa: tuple[int, int] | None = None
    if horas:
        try:
            a, b = (int(h) for h in horas.split("-"))
        except ValueError:
            return None
        if not 0 <= a < b <= 24:
            return None
        faixa = None if (a, b) == (0, 24) else (a, b)
    return JanelaDeDias(de, ate, faixa)


def faixa_a_filtrar(janela: str) -> tuple[int, int] | None:
    """A faixa de horas que a leitura ainda precisa filtrar hora a hora: a de uma janela de
    vários dias (ou de um dia com mais de 3 horas). A de 5 em 5 minutos já é a própria janela."""
    dias = dias_da_janela(janela)
    if dias is None or dias.faixa is None or dias.de_cinco_minutos:
        return None
    return dias.faixa


def na_faixa(momento: datetime, faixa: tuple[int, int] | None) -> bool:
    return faixa is None or faixa[0] <= momento.astimezone(FUSO).hour < faixa[1]


def filtro_da_faixa_no_logs(faixa: tuple[int, int] | None) -> str:
    """O pedaço da consulta do Logs Insights que deixa só as linhas da faixa (hora de Brasília)."""
    if faixa is None:
        return ""
    return f" | fields (toMillis(@timestamp) - 10800000) % 86400000 as msNoDia | filter msNoDia >= {faixa[0] * 3600000} and msNoDia < {faixa[1] * 3600000}"


def passo_da_janela(janela: str) -> timedelta:
    dias = dias_da_janela(janela)
    if janela == "1h" or (dias is not None and dias.de_cinco_minutos):
        return timedelta(minutes=5)
    return timedelta(hours=1)


def limites_da_janela(janela: str, agora: datetime) -> tuple[datetime, datetime, timedelta]:
    """O começo, o fim e o tamanho de cada pedaço de uma janela. Janela desconhecida vira "24h"."""
    hora = agora.replace(minute=0, second=0, microsecond=0)
    dias = dias_da_janela(janela)
    if dias is not None:
        inicio = datetime.combine(dias.primeiro, datetime.min.time(), tzinfo=FUSO)
        fim = datetime.combine(dias.ultimo + timedelta(days=1), datetime.min.time(), tzinfo=FUSO)
        if dias.de_cinco_minutos and dias.faixa is not None:
            inicio, fim = inicio + timedelta(hours=dias.faixa[0]), inicio + timedelta(hours=dias.faixa[1])
        fim = min(fim, agora)
        return inicio, max(fim, inicio), passo_da_janela(janela)
    if janela == "1h":
        cinco = agora.replace(minute=agora.minute - agora.minute % 5, second=0, microsecond=0)
        return cinco - timedelta(minutes=55), agora, timedelta(minutes=5)
    if janela in ("7dias", "14dias"):
        quantos = 7 if janela == "7dias" else 14
        inicio = datetime.combine(agora.date() - timedelta(days=quantos - 1), datetime.min.time(), tzinfo=FUSO)
        return inicio, agora, timedelta(hours=1)
    mes = mes_da_janela(janela)
    if mes is not None:
        inicio = datetime.combine(mes, datetime.min.time(), tzinfo=FUSO)
        fim = datetime.combine(ultimo_dia_do_mes(mes) + timedelta(days=1), datetime.min.time(), tzinfo=FUSO)
        return inicio, min(fim, agora), timedelta(hours=1)
    return hora - timedelta(hours=23), agora, timedelta(hours=1)


def descrever_janela(janela: str) -> str:
    """ "na última hora, de 5 em 5 minutos", "em novembro de 2026, hora a hora",
    "de 05/12 a 11/12, das 14h às 16h, hora a hora"."""
    dias = dias_da_janela(janela)
    if dias is not None:
        texto = f"em {dias.primeiro:%d/%m}" if dias.primeiro == dias.ultimo else f"de {dias.primeiro:%d/%m} a {dias.ultimo:%d/%m}"
        if dias.faixa is not None:
            texto += f", das {dias.faixa[0]}h às {dias.faixa[1]}h"
        return texto + (", de 5 em 5 minutos" if dias.de_cinco_minutos else ", hora a hora")
    mes = mes_da_janela(janela)
    if mes is not None:
        return f"em {mes:%m/%Y}, hora a hora"
    return {
        "1h": "na última hora, de 5 em 5 minutos",
        "7dias": "nos 7 dias até hoje, hora a hora",
        "14dias": "nos 14 dias até hoje, hora a hora",
    }.get(janela, "nas últimas 24 horas, hora a hora")


def fonte_infra_da_janela(ambiente: Ambiente, janela: str) -> Fonte:
    base = _fonte_infra(ambiente, descrever_janela(janela))
    return Fonte(
        curto=base.curto,
        nome=base.nome,
        identificador=base.identificador
        + f"; AWS/ApplicationELB RequestCount e HTTPCode_Target_5XX_Count e HealthyHostCount de minuto, {TARGET_GROUP[ambiente]}; "
        + f"AWS/ECS CPUUtilization e MemoryUtilization médias, serviço {SERVICO_ECS[ambiente]}; AWS/Bedrock Invocations; AWS/Lambda Invocations",
        atraso=base.atraso,
    )


# Os três serviços da Maria no ECS (03/12): a produção da Virgínia segue no ar, com a
# distribuição dela (E3AYMLBF0ZRZL3, "sem domínio"), ao lado da de São Paulo e do release.
# (ambiente, região, cluster, serviço, grupo de logs, distribuição do CloudFront)
SERVICOS_DA_MARIA: tuple[tuple[Ambiente, str, str, str, str, str], ...] = (
    (Ambiente.PRODUCAO, "us-east-1", "maria-langgraph-pp", "api", GRUPO_PRODUCAO_VIRGINIA, "E3AYMLBF0ZRZL3"),
    (Ambiente.PRODUCAO, "sa-east-1", CLUSTER[Ambiente.PRODUCAO], SERVICO_ECS[Ambiente.PRODUCAO], GRUPO_PRODUCAO_SP, DISTRIBUICAO[Ambiente.PRODUCAO]),
    (Ambiente.RELEASE, "sa-east-1", CLUSTER[Ambiente.RELEASE], SERVICO_ECS[Ambiente.RELEASE], GRUPO_RELEASE, DISTRIBUICAO[Ambiente.RELEASE]),
)


def fonte_servicos_no_ar(janela: str) -> Fonte:
    servicos = ", ".join(f"{cluster}/{servico} ({regiao})" for _, regiao, cluster, servico, _, _ in SERVICOS_DA_MARIA)
    distribuicoes = ", ".join(d for *_, d in SERVICOS_DA_MARIA)
    grupos = ", ".join(g for *_, g, _ in SERVICOS_DA_MARIA)
    return Fonte(
        curto="ECS, CloudFront e logs da Maria",
        nome=f"Os três serviços da Maria no ECS, {descrever_janela(janela).split(',')[0]}: cópias, CPU, memória, pedidos e subidas",
        identificador=(
            f"ECS/ContainerInsights RunningTaskCount e DesiredTaskCount, AWS/ECS CPUUtilization e MemoryUtilization, {servicos}; "
            f'AWS/CloudFront Requests, {distribuicoes}; {grupos}, linha "Application startup complete." (30 dias)'
        ),
        atraso="cerca de 1 minuto",
    )


def fonte_chamadas_ao_verde(ambiente: Ambiente, janela: str) -> Fonte:
    return _logs(
        ambiente,
        f"consultas ao Verde e as que falharam, por código de resposta, {descrever_janela(janela).split(',')[0]}",
        'evento verde_chamada por resultado, status e tipoErro; falha: sem sucesso e sem tipoErro "nao_encontrado"',
    )


# O QA começou em 13/11 (o roteiro da staging); o ponta a ponta do CI, em 16/11 (#502).
INICIO_DO_QA = date(2026, 11, 13)


def fonte_qa() -> Fonte:
    return Fonte(
        curto="GitHub",
        nome="Rodadas de QA desde 13/11: o ponta a ponta do CI e o resumo do QA da staging nos PRs para a staging",
        identificador=(
            'dgd-dprj/maria-langgraph-pp: ci.yml, job ponta_a_ponta (linhas "cenários OK" e "FALHOU" do log); '
            'comentários "QA da staging" nos PRs com base staging (linhas "de N OK", "Custo de IA" e "❌")'
        ),
        atraso="minutos",
    )


def fonte_alertas_de_codigo() -> Fonte:
    return Fonte(
        curto="GitHub",
        nome="Alertas abertos do CodeQL",
        identificador="dgd-dprj/maria-langgraph-pp: code scanning, state=open (codeql.yml, #502)",
        atraso="minutos",
    )


# O resultado da comparação de tom é publicado como comentário na #508, com o bloco de dados marcado.
ISSUE_DO_TOM = 508
MARCA_DO_TOM = "<!-- visor:tom-da-ia -->"


def fonte_tom_da_ia() -> Fonte:
    return Fonte(
        curto="GitHub",
        nome="Comparação do tom da pergunta de desambiguação (Haiku e Qwen) e as notas da equipe",
        identificador=(
            f'dgd-dprj/maria-langgraph-pp: comentário mais novo da #{ISSUE_DO_TOM} com "{MARCA_DO_TOM}" '
            '(scripts/avaliacao/tom_desambiguacao.py); issues com título "[nota de tom]"'
        ),
        atraso="minutos",
    )


# O tom de verdade (17/11): onde a Maria registra o evento desambiguacao_tom, grupo a grupo.
ONDE_O_TOM_E_LIDO: tuple[tuple[str, str, str], ...] = (
    ("Produção", "us-east-1", GRUPO_PRODUCAO_VIRGINIA),
    ("Produção em São Paulo", "sa-east-1", GRUPO_PRODUCAO_SP),
    ("Release", "sa-east-1", GRUPO_RELEASE),
)


def fonte_tom_na_producao() -> Fonte:
    return Fonte(
        curto="logs de produção e do release",
        nome="Tom das perguntas de desambiguação de verdade, nos últimos 30 dias (só números, sem texto)",
        identificador=", ".join(grupo for _, _, grupo in ONDE_O_TOM_E_LIDO) + ", evento desambiguacao_tom",
        atraso="segundos",
    )


class FonteDeDados(Protocol):
    """As consultas com `dia` leem, com ele, aquele dia de Brasília, de 0h a 24h
    (ou até agora, se for hoje), em vez da janela padrão. É o filtro de dia das
    telas: o clique num dia de um gráfico refaz a tela inteira naquele dia."""

    # Entra na chave do cache: duas fontes nunca dividem leitura guardada.
    @property
    def nome(self) -> str: ...

    def saude_servico(self, ambiente: Ambiente) -> Leitura[SaudeServico]: ...

    def implantacoes_em_curso(self, ambiente: Ambiente) -> Leitura[int]: ...

    def ultimo_reinicio(self, ambiente: Ambiente) -> Leitura[datetime]: ...

    def resumo_do_dia(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[ResumoDoDia]: ...

    def credencial(self, ambiente: Ambiente) -> Leitura[Credencial]: ...

    def rotinas(self) -> Leitura[list[Rotina]]: ...

    def renovacoes(self) -> Leitura[list[Renovacao]]: ...

    def verde_por_dia(self, ambiente: Ambiente) -> Leitura[list[DiaDoVerde]]: ...

    def incidentes_de_credencial(self) -> Leitura[list[IncidenteDeCredencial]]: ...

    def tempo_de_resposta(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[TempoDeResposta]: ...

    def duracao_do_verde(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[list[DuracaoDoVerde]]: ...

    def resultado_do_verde(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[ResultadoDoVerde]: ...

    def respostas_com_erro(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[RespostasComErro]: ...

    def tokens_por_dia(self) -> Leitura[list[TokensDoDia]]: ...

    def gasto_do_dia(self, dia: date) -> Leitura[GastoDeIA]: ...

    def gasto_do_mes(self, mes: date) -> Leitura[GastoDeIA]: ...

    def gasto_da_ia_por_hora(self, mes: date) -> Leitura[dict[int, GastoDeIA]]: ...

    def gasto_por_assunto(self, ambiente: Ambiente, dia: date) -> Leitura[list[GastoDoAssunto]]: ...

    def tokens_registrados(self, ambiente: Ambiente) -> Leitura[list[TokensRegistrados]]: ...

    def atendimentos_por_hora(self, ambiente: Ambiente, dia: date) -> Leitura[list[ContagemPorHora]]: ...

    def atendimentos_por_dia(self, ambiente: Ambiente) -> Leitura[list[ContagemPorDia]]: ...

    def desfechos(self, origem: Origem, dia: date | None = None) -> Leitura[list[Desfecho]]: ...

    def desfechos_do_dia(self, ambiente: Ambiente, dia: date) -> Leitura[list[Desfecho]]: ...

    def origem_nao_atendida(self, origem: Origem, dia: date | None = None) -> Leitura[OrigemNaoAtendida]: ...

    def requisicoes_por_hora(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[list[RequisicoesPorHora]]: ...

    def recursos_do_servico(self, ambiente: Ambiente) -> Leitura[RecursosDoServico]: ...

    def alarmes(self) -> Leitura[list[Alarme]]: ...

    def cpu_e_latencia(self, dia: date | None = None) -> Leitura[list[CpuELatencia]]: ...

    def horarios_da_conferencia(self, mes: date | None = None) -> Leitura[list[HorarioDaConferencia]]: ...

    def verde_do_mes(self, ambiente: Ambiente, mes: date | None = None) -> Leitura[list[DiaDoVerde]]: ...

    def erros_da_ia(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[list[ErroDaIA]]: ...

    def uso_da_ia(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[UsoDaIA]: ...

    def saude_do_modelo(self) -> Leitura[list[DiaDoModelo]]: ...

    def mudancas_na_ia(self) -> Leitura[list[MudancaNaIA]]: ...

    def versoes(self) -> Leitura[Versoes]: ...

    def publicacoes_da_maria(self, mes: date) -> Leitura[list[PublicacaoNoMes]]: ...

    def gasto_da_conta(self) -> Leitura[GastoDaConta]: ...

    def custos_da_conta(self) -> Leitura[CustosDaConta]: ...

    def orcamento_da_conta(self) -> Leitura[OrcamentoDaConta]: ...

    def grupos_de_log(self) -> Leitura[list[GrupoDeLog]]: ...

    def acessos(self) -> Leitura[list[AcessoNoDia]]: ...

    def chamadas_da_ia(self) -> Leitura[ChamadasDaIA]: ...

    def mudancas_nas_aplicacoes(self) -> Leitura[list[MudancaNaAplicacao]]: ...

    # Acessos e mudanças (04/12): quem entrou (só a administração vê), a lista de acesso, as mudanças
    # do mês no GitHub e no CloudTrail, e como o próprio Visor está
    def acessos_com_quem(self) -> Leitura[AcessosComQuem]: ...

    def pessoas_com_acesso(self) -> Leitura[int]: ...

    def pedidos_do_mes(self, mes: date) -> Leitura[list[MudancaNaAplicacao]]: ...

    def mudancas_na_conta(self, mes: date) -> Leitura[list[MudancaNaConta]]: ...

    def maquina_do_visor(self) -> Leitura[MaquinaDoVisor]: ...

    def publicacoes_do_visor(self) -> Leitura[PublicacoesDoVisor]: ...

    def leituras_com_falha(self) -> Leitura[int]: ...

    def orcamento_do_visor(self) -> Leitura[OrcamentoDoVisor]: ...

    def resumo_do_periodo(self, origem: Origem, dia: date | None = None) -> Leitura[ResumoDoPeriodo]: ...

    def nao_encontrado(self, origem: Origem, dia: date | None = None) -> Leitura[list[TrechoDeNaoEncontrado]]: ...

    def orquestrador(self, origem: Origem, dia: date | None = None) -> Leitura[ResumoDoOrquestrador]: ...

    def sistema_no_dia(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[SistemaNoDia]: ...

    # Tela Fluxos
    def conversas_por_fluxo(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[list[ConversasDoFluxo]]: ...

    def desfechos_por_fluxo(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[list[DesfechoDoFluxo]]: ...

    def triagem(self, ambiente: Ambiente, dia: date | None = None, entre: tuple[date, date] | None = None) -> Leitura[list[RodadaDaTriagem]]: ...

    # O histórico dos fluxos: os 30 dias de logs, por dia, fluxo e fim da conversa
    def historico_dos_fluxos(self, ambiente: Ambiente) -> Leitura[list[ConversasNoDia]]: ...

    def problemas_por_dia(self, ambiente: Ambiente) -> Leitura[list[ProblemaNoDia]]: ...

    def duracao_das_conversas(
        self, ambiente: Ambiente, dia: date | None = None, entre: tuple[date, date] | None = None
    ) -> Leitura[list[DuracaoDasConversas]]: ...

    def envios_do_whatsapp(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[list[EnvioDoWhatsapp]]: ...

    # Custos da Aplicação: atendimento humano
    def encaminhamentos_por_dia(self, ambiente: Ambiente) -> Leitura[list[EncaminhamentoNoDia]]: ...

    # Visão geral: as outras aplicações da DGD, pelas métricas da conta
    def aplicacoes_da_dgd(self) -> Leitura[list[RecursoDaAplicacao]]: ...

    # Por aplicação: a Maria hora a hora nos 30 dias
    def maria_por_hora(self, ambiente: Ambiente) -> Leitura[MariaPorHora]: ...

    # Atendimento: cada problema, uma linha por ocorrência
    def ocorrencias(self, origem: Origem, dia: date | None = None) -> Leitura[OcorrenciasDoPeriodo]: ...

    # Infra: hora a hora, nas últimas 24 horas ou no dia (ou hora) escolhido; e os 14 dias, hora a hora
    def infra_por_hora(self, ambiente: Ambiente, dia: date | None = None) -> Leitura[list[HoraDaInfra]]: ...

    def infra_por_dia(self, ambiente: Ambiente) -> Leitura[list[HoraDaInfra]]: ...

    # Sistema (03/12): a janela do período ("1h", "24h", "7dias", "14dias" ou o mês "2026-11"),
    # os três serviços da Maria no ECS e as consultas ao Verde que falharam
    def infra_da_janela(self, ambiente: Ambiente, janela: str) -> Leitura[list[HoraDaInfra]]: ...

    def servicos_no_ar(self, janela: str) -> Leitura[list[ServicoNoAr]]: ...

    def chamadas_ao_verde(self, ambiente: Ambiente, janela: str) -> Leitura[ChamadasAoVerde]: ...

    # QA: as rodadas (ponta a ponta do CI e QA da staging), os defeitos e o gasto; e os alertas do CodeQL
    def qa(self) -> Leitura[QA]: ...

    def alertas_de_codigo(self) -> Leitura[list[AlertaDeCodigo]]: ...

    # Observatório da IA e Custos da Aplicação: a comparação de tom mais nova e as notas da equipe
    def tom_da_ia(self) -> Leitura[TomDaIA]: ...

    # O tom das perguntas de verdade, nos 30 dias de logs, por lugar e modelo
    def tom_na_producao(self) -> Leitura[list[TomNaProducao]]: ...

    # Skills (03/12): os módulos da Maria no ramo de cada ambiente, as ferramentas da pasta .claude
    # e os envios de fora (WhatsApp e email ao NUDECON) dia a dia, nos 30 dias
    def modulos_da_maria(self, ambiente: Ambiente) -> Leitura[ModulosDaMaria]: ...

    def ferramentas_de_desenvolvimento(self) -> Leitura[list[FerramentaDeDesenvolvimento]]: ...

    def integracoes_por_dia(self, ambiente: Ambiente) -> Leitura[list[UsoDaIntegracaoNoDia]]: ...
