"""A janela e a validade de cada consulta, declaradas uma a uma.

O cache é requisito, não otimização: o Logs Insights cobra pelo que varre, a
leitura de métrica cobra por métrica, e as telas ficam abertas o dia todo. Por
isso toda consulta do `FonteDeDados` tem aqui:

- a janela, em palavras: o período que ela lê;
- a validade: quanto tempo a leitura de uma janela ainda aberta vale;
- quando a janela fecha, se fecha. Janela fechada não muda mais (o dia 25/10
  continua igual amanhã), então é lida uma vez e guardada sem prazo. Janela que
  anda com o relógio ("últimas 24 horas") nunca fecha.

Um teste (tests/test_cache.py) falha se o `FonteDeDados` ganhar uma consulta que
não esteja aqui, e o cache recusa chamar uma consulta não declarada.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any

from painel.dados.modelo import FUSO

UM_MINUTO = timedelta(minutes=1)
CINCO_MINUTOS = timedelta(minutes=5)
QUINZE_MINUTOS = timedelta(minutes=15)
UMA_HORA = timedelta(hours=1)
# O Cost Explorer cobra US$ 0,01 por consulta e se atualiza algumas vezes por dia.
SEIS_HORAS = timedelta(hours=6)
# A métrica do Bedrock chega com cerca de 1 minuto de atraso, e um log pode
# chegar alguns segundos depois do fim do dia. Uma hora de folga cobre os dois.
FOLGA_PARA_FECHAR = timedelta(hours=1)


@dataclass(frozen=True)
class Consulta:
    janela: str
    validade: timedelta
    # Recebe os mesmos argumentos da consulta e diz quando a janela fecha (None: não fecha).
    fecha_em: Callable[..., datetime | None] | None = None


def fim_do_dia(dia: date) -> datetime:
    return datetime.combine(dia + timedelta(days=1), time(), tzinfo=FUSO) + FOLGA_PARA_FECHAR


def fim_do_mes(mes: date) -> datetime:
    proximo = (mes.replace(day=28) + timedelta(days=4)).replace(day=1)
    return datetime.combine(proximo, time(), tzinfo=FUSO) + FOLGA_PARA_FECHAR


def _dia_do_assunto(_ambiente: Any, dia: date) -> datetime:
    return fim_do_dia(dia)


def _dia_escolhido(*argumentos: Any) -> datetime | None:
    """Com o dia escolhido na tela, a janela é aquele dia, e fecha no fim dele; com a
    hora escolhida (o começo dela, um `datetime`), fecha no fim da hora. Sem os dois,
    a janela anda com o relógio e nunca fecha."""
    escolhido = next((a for a in argumentos if isinstance(a, date)), None)
    if isinstance(escolhido, datetime):
        return escolhido + timedelta(hours=1) + FOLGA_PARA_FECHAR
    return fim_do_dia(escolhido) if escolhido is not None else None


# A janela de quem aceita o dia escolhido, dita quando ele vem.
COM_DIA = ", ou o dia escolhido na tela"


def _mes_escolhido(*argumentos: Any) -> datetime | None:
    """Com o mês escolhido no gráfico, a janela fecha no fim dele; sem ele, anda com o relógio."""
    mes = next((a for a in argumentos if isinstance(a, date)), None)
    return fim_do_mes(mes) if mes is not None else None


# A janela de quem aceita o mês escolhido no gráfico.
COM_MES = ", ou o mês escolhido no gráfico"

# O período da tela Sistema (03/12).
JANELA_DO_SISTEMA = "os dias escolhidos no calendário, hora a hora (um dia com até 3 horas na régua, de 5 em 5 minutos); antes de 11/12, a última hora, as 24 horas, os 7 ou 14 dias ou o mês"


def _janela_fechada(*argumentos: Any) -> datetime | None:
    """A janela de um mês ("2026-11") fecha no fim dele, e a de dias ("2026-12-05/2026-12-11"), no
    fim do último dia; a que anda com o relógio nunca fecha."""
    from painel.dados import fontes

    for a in argumentos:
        if isinstance(a, str) and (dias := fontes.dias_da_janela(a)) is not None:
            return datetime.combine(dias.ultimo + timedelta(days=1), datetime.min.time(), tzinfo=FUSO)
        if isinstance(a, str):
            try:
                return fim_do_mes(date.fromisoformat(f"{a}-01"))
            except ValueError:
                continue
    return None


CONSULTAS: dict[str, Consulta] = {
    # Agora e Sistema
    "saude_servico": Consulta("o último minuto da métrica do balanceador", UM_MINUTO),
    "implantacoes_em_curso": Consulta("o último minuto da métrica do ECS", UM_MINUTO),
    "ultimo_reinicio": Consulta("os 30 dias de logs, até a subida mais recente", CINCO_MINUTOS),
    "resumo_do_dia": Consulta("hoje, de 0h até agora" + COM_DIA, UM_MINUTO, _dia_escolhido),
    "credencial": Consulta("as conferências diárias desde 19/09 e a última consulta aceita, nos 30 dias de logs", CINCO_MINUTOS),
    "rotinas": Consulta("as execuções desde 19/09", CINCO_MINUTOS),
    "renovacoes": Consulta("as execuções da conferência diária desde 19/09", CINCO_MINUTOS),
    "verde_por_dia": Consulta("os 8 dias até hoje, de 0h do primeiro até agora", UM_MINUTO),
    "incidentes_de_credencial": Consulta("os 30 dias de logs", CINCO_MINUTOS),
    "tempo_de_resposta": Consulta("as últimas 24 horas" + COM_DIA, UM_MINUTO, _dia_escolhido),
    "duracao_do_verde": Consulta("os últimos 7 dias" + COM_DIA, CINCO_MINUTOS, _dia_escolhido),
    "resultado_do_verde": Consulta("os últimos 7 dias" + COM_DIA, CINCO_MINUTOS, _dia_escolhido),
    "respostas_com_erro": Consulta("as últimas 24 horas" + COM_DIA, UM_MINUTO, _dia_escolhido),
    "tokens_por_dia": Consulta("os 30 dias até hoje, de 0h do primeiro até agora", UM_MINUTO),
    # Atendimento
    "resumo_do_periodo": Consulta(
        "o trecho da origem: o TypeScript de 16/10 ao corte, o Python do corte até agora, o release nos últimos 7 dias" + COM_DIA, UM_MINUTO, _dia_escolhido
    ),
    "nao_encontrado": Consulta("o trecho da origem, como em resumo_do_periodo" + COM_DIA, UM_MINUTO, _dia_escolhido),
    "orquestrador": Consulta("os últimos 7 dias" + COM_DIA, UM_MINUTO, _dia_escolhido),
    # Relatório do dia
    "sistema_no_dia": Consulta("hoje, de 0h até agora" + COM_DIA, UM_MINUTO, _dia_escolhido),
    # Custos da Aplicação
    "gasto_do_dia": Consulta("o dia pedido, de 0h a 24h em Brasília", UM_MINUTO, fim_do_dia),
    "gasto_do_mes": Consulta("o mês pedido, do dia 1 ao último dia, em Brasília", UM_MINUTO, fim_do_mes),
    "gasto_da_ia_por_hora": Consulta("o mês pedido, do dia 1 ao último dia, somado por hora de Brasília", UM_MINUTO, fim_do_mes),
    # Hoje relê a cada 5 minutos: cada leitura varre o dia inteiro de logs.
    # Quanto do gasto é da Maria: 30 dias de registro, relidos a cada 15 minutos.
    "tokens_registrados": Consulta("os 30 dias até hoje, de 0h do primeiro até agora", QUINZE_MINUTOS),
    "gasto_por_assunto": Consulta("o dia pedido, de 0h a 24h em Brasília, num ambiente", CINCO_MINUTOS, _dia_do_assunto),
    # Coluna da direita das telas
    "atendimentos_por_hora": Consulta("o dia pedido, hora a hora, de 0h a 24h em Brasília", UM_MINUTO, _dia_do_assunto),
    "atendimentos_por_dia": Consulta("os 30 dias até hoje, de 0h do primeiro até agora", CINCO_MINUTOS),
    "desfechos": Consulta("o trecho da origem, como em resumo_do_periodo" + COM_DIA, CINCO_MINUTOS, _dia_escolhido),
    "desfechos_do_dia": Consulta("o dia pedido, de 0h a 24h em Brasília", CINCO_MINUTOS, _dia_do_assunto),
    "origem_nao_atendida": Consulta("o trecho da origem, como em resumo_do_periodo" + COM_DIA, CINCO_MINUTOS, _dia_escolhido),
    "requisicoes_por_hora": Consulta("as últimas 24 horas, hora a hora" + COM_DIA, CINCO_MINUTOS, _dia_escolhido),
    "recursos_do_servico": Consulta("os últimos 10 minutos e o máximo das últimas 24 horas", UM_MINUTO),
    "alarmes": Consulta("o estado de agora e os disparos dos últimos 7 dias", UM_MINUTO),
    "cpu_e_latencia": Consulta("as últimas 24 horas, hora a hora, dos dois ambientes" + COM_DIA, CINCO_MINUTOS, _dia_escolhido),
    "horarios_da_conferencia": Consulta("as conferências diárias dos últimos 30 dias" + COM_MES, CINCO_MINUTOS, _mes_escolhido),
    "verde_do_mes": Consulta("os 30 dias até hoje, de 0h do primeiro até agora" + COM_MES, CINCO_MINUTOS, _mes_escolhido),
    # Observatório da IA
    "erros_da_ia": Consulta("os 30 dias de logs" + COM_DIA, CINCO_MINUTOS, _dia_escolhido),
    "uso_da_ia": Consulta("os últimos 7 dias" + COM_DIA, CINCO_MINUTOS, _dia_escolhido),
    "saude_do_modelo": Consulta("os 14 dias até hoje, de 0h do primeiro até agora", CINCO_MINUTOS),
    "mudancas_na_ia": Consulta("os 30 commits mais novos em src/maria/ia, na develop", CINCO_MINUTOS),
    "acessos": Consulta("os 30 dias até agora, por dia", CINCO_MINUTOS),
    "chamadas_da_ia": Consulta("os 30 dias até agora: as chamadas mais novas e a primeira de cada programa", UM_MINUTO),
    "mudancas_nas_aplicacoes": Consulta("os pedidos que entraram na main nos últimos 30 dias", CINCO_MINUTOS),
    # Acessos e mudanças (04/12). O mês que já passou fecha no fim dele; o CloudTrail é de graça,
    # mas aceita só 2 pedidos por segundo: o mês corrente é relido a cada 15 minutos.
    "acessos_com_quem": Consulta("os 30 dias até agora", CINCO_MINUTOS),
    "pessoas_com_acesso": Consulta("agora", CINCO_MINUTOS),
    "pedidos_do_mes": Consulta("o mês escolhido", CINCO_MINUTOS, fim_do_mes),
    "mudancas_na_conta": Consulta("o mês escolhido, dentro dos 90 dias do CloudTrail", QUINZE_MINUTOS, fim_do_mes),
    "maquina_do_visor": Consulta("agora", UM_MINUTO),
    "publicacoes_do_visor": Consulta("as publicações dos últimos 30 dias", CINCO_MINUTOS),
    "leituras_com_falha": Consulta("as últimas 24 horas", CINCO_MINUTOS),
    "orcamento_do_visor": Consulta("o mês corrente", SEIS_HORAS),
    "grupos_de_log": Consulta("agora", UMA_HORA),
    "gasto_da_conta": Consulta("o mês corrente e o anterior", SEIS_HORAS),
    # A tela Custos: cada leitura do Cost Explorer custa US$ 0,01; relidas a cada 6 horas.
    "custos_da_conta": Consulta("os 13 meses até hoje", SEIS_HORAS),
    "orcamento_da_conta": Consulta("o mês corrente", SEIS_HORAS),
    "publicacoes_da_maria": Consulta("o mês escolhido", CINCO_MINUTOS, fim_do_mes),
    "versoes": Consulta("os ramos agora, as publicações dos últimos 30 dias e os pedidos abertos", CINCO_MINUTOS),
    # Fluxos: os detalhes em 7 dias, ou no dia ou hora escolhidos.
    "conversas_por_fluxo": Consulta("os últimos 7 dias" + COM_DIA, CINCO_MINUTOS, _dia_escolhido),
    "desfechos_por_fluxo": Consulta("os últimos 7 dias" + COM_DIA, CINCO_MINUTOS, _dia_escolhido),
    "triagem": Consulta("os últimos 7 dias" + COM_DIA, CINCO_MINUTOS, _dia_escolhido),
    "duracao_das_conversas": Consulta("os últimos 7 dias" + COM_DIA, CINCO_MINUTOS, _dia_escolhido),
    "envios_do_whatsapp": Consulta("os últimos 7 dias" + COM_DIA, CINCO_MINUTOS, _dia_escolhido),
    # O histórico dos fluxos varre os 30 dias de logs e muda devagar: relido a cada
    # hora. O período escolhido na tela (7, 15 ou 30 dias) recorta esta mesma leitura.
    "historico_dos_fluxos": Consulta("os 30 dias até hoje, de 0h do primeiro até agora", UMA_HORA),
    # Os problemas também varrem 30 dias: relidos a cada 15 minutos, para a tela
    # aberta não varrer 30 dias de logs a cada volta do relógio.
    "problemas_por_dia": Consulta("os 30 dias até hoje, de 0h do primeiro até agora", QUINZE_MINUTOS),
    "encaminhamentos_por_dia": Consulta("os 30 dias até hoje, de 0h do primeiro até agora", QUINZE_MINUTOS),
    "maria_por_hora": Consulta("os 30 dias até agora, hora a hora", QUINZE_MINUTOS),
    "aplicacoes_da_dgd": Consulta("os últimos 7 dias das funções e a última hora dos bancos", QUINZE_MINUTOS),
    # Atendimento, problemas e defeitos: cada leitura são duas ou três consultas ao
    # trecho inteiro da origem (cerca de 4 MB de logs por dia em produção, medido em 10/11).
    "ocorrencias": Consulta("o trecho da origem, como em resumo_do_periodo" + COM_DIA, CINCO_MINUTOS, _dia_escolhido),
    # Infra: métricas hora a hora (cobradas por métrica pedida) e duas linhas de log por hora.
    "infra_por_hora": Consulta("as últimas 24 horas, hora a hora" + COM_DIA, CINCO_MINUTOS, _dia_escolhido),
    "infra_por_dia": Consulta("os 14 dias até hoje, hora a hora, de 0h do primeiro até agora", QUINZE_MINUTOS),
    # Sistema (03/12): o período da tela. A janela do mês que já passou fecha no fim dele.
    "infra_da_janela": Consulta(JANELA_DO_SISTEMA, CINCO_MINUTOS, _janela_fechada),
    "servicos_no_ar": Consulta(JANELA_DO_SISTEMA + "; a subida mais recente nos 30 dias de logs", CINCO_MINUTOS, _janela_fechada),
    "chamadas_ao_verde": Consulta(JANELA_DO_SISTEMA, CINCO_MINUTOS, _janela_fechada),
    # QA: só GitHub, sem custo de consulta. O log de um job que terminou não muda,
    # e a fonte real guarda o que já leu de cada um; a lista de rodadas é relida a cada 5 minutos.
    "qa": Consulta("as rodadas de QA desde 13/11", CINCO_MINUTOS),
    "alertas_de_codigo": Consulta("os alertas do CodeQL abertos agora", QUINZE_MINUTOS),
    # A comparação de tom muda só quando roda de novo; as notas chegam aos poucos.
    "tom_da_ia": Consulta("a comparação de tom mais nova (#508) e as notas da equipe", CINCO_MINUTOS),
    # Três grupos de logs (produção, produção em São Paulo e release), 30 dias, relidos a cada 15 minutos.
    "tom_na_producao": Consulta("os 30 dias de logs, nos três lugares onde a Maria roda", QUINZE_MINUTOS),
    # Skills (03/12): a árvore do repositório e a pasta .claude mudam devagar, e cada leitura
    # das ferramentas são cerca de 20 pedidos ao GitHub; os envios varrem 30 dias de logs.
    "modulos_da_maria": Consulta("a árvore do ramo do ambiente, agora", UMA_HORA),
    "ferramentas_de_desenvolvimento": Consulta("a pasta .claude da develop, agora, e o commit mais novo de cada arquivo", UMA_HORA),
    "integracoes_por_dia": Consulta("os 30 dias até hoje, de 0h do primeiro até agora", QUINZE_MINUTOS),
}
