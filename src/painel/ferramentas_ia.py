"""As 15 ferramentas que uma IA pode chamar pelo conector do Visor (Conectores de IA, 03/12): 14 de dados
e o guia do Visor (04/12), que ensina a usar as telas (painel/guia).

Cada ferramenta devolve os mesmos números agregados da tela que mostra o assunto, com as mesmas
contas (componentes/conversas.py, aplicacoes.py, pages/custos.py, pages/alertas.py,
pages/credencial.py), e nada que a tela não mostre: nenhum texto de conversa, telefone, nome,
documento ou identificador de conversa, nem quem publicou ou entrou. Toda ferramenta só lê;
nenhuma muda, apaga ou publica nada. A equipe técnica desliga uma ferramenta na tela Conectores
de IA (conector_ia.Desligadas); desligada, ela some da lista e é recusada.

Toda ferramenta recebe aplicação, ambiente e período. Hoje só a Maria tem leitura. Sem leitura, a
ferramenta diz que não tem o número (`SemLeitura`), e nunca devolve um número inventado.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from functools import partial
from typing import Any

import dash

from painel import guia, periodo
from painel.componentes import conversas
from painel.dados import obter_fonte
from painel.dados.modelo import (
    FUSO,
    NOME_DO_AMBIENTE,
    NOME_DO_FLUXO,
    Ambiente,
    Credencial,
    Estado,
    EstadoDoAlarme,
    Leitura,
    MariaPorHora,
    nome_do_desfecho,
    nome_do_fluxo,
)
from painel.dados.telas import ler_ja

GESTAO, TECNICA = "gestao", "tecnica"
NOME_DO_PAPEL = {GESTAO: "Gestão", TECNICA: "Técnica"}
APLICACOES = ("maria",)
PERIODOS = tuple(e.value for e in periodo.ESCOLHAS_DO_FILTRO)


class SemLeitura(Exception):
    """A fonte do número não respondeu: a ferramenta diz isso, sem número."""


class ArgumentoInvalido(ValueError):
    """Um argumento fora do que a ferramenta aceita."""


@dataclass(frozen=True)
class Pedido:
    """Os argumentos comuns, já conferidos."""

    aplicacao: str
    ambiente: Ambiente
    periodo: periodo.Periodo
    mes: date | None


@dataclass(frozen=True)
class Ferramenta:
    nome: str
    titulo: str
    descricao: str
    papel: str  # o papel mínimo: gestão ou técnica
    periodo_padrao: str
    executar: Callable[[Any], dict[str, Any]]
    # Os argumentos: os das ferramentas de dados (aplicação, ambiente e período), salvo as que têm os seus (o guia).
    esquema: Callable[[str], dict[str, Any]] | None = None
    ler_argumentos: Callable[[Any, str], Any] | None = None

    def esquema_dos_argumentos(self) -> dict[str, Any]:
        return (self.esquema or esquema)(self.periodo_padrao)

    def pedido(self, argumentos: Any) -> Any:
        return (self.ler_argumentos or pedido)(argumentos, self.periodo_padrao)


# ── Os argumentos ────────────────────────────────────────────────────────────


def esquema(periodo_padrao: str) -> dict[str, Any]:
    """O JSON Schema dos argumentos: os mesmos para as 14 ferramentas de dados (o guia tem os seus)."""
    return {
        "type": "object",
        "properties": {
            "aplicacao": {"type": "string", "enum": list(APLICACOES), "default": "maria", "description": "A aplicação. Hoje só a Maria tem leitura."},
            "ambiente": {
                "type": "string",
                "enum": [a.value for a in Ambiente],
                "default": Ambiente.PRODUCAO.value,
                "description": "producao (quem procura a Defensoria) ou release (os testes da equipe).",
            },
            "periodo": {
                "type": "string",
                "enum": list(PERIODOS),
                "default": periodo_padrao,
                "description": "hoje, 7dias, 15dias, 30dias, mes (com 'mes') ou data (com 'dia'). Os registros das conversas guardam 30 dias.",
            },
            "dia": {"type": "string", "format": "date", "description": "O dia, AAAA-MM-DD, quando o período é 'data'."},
            "mes": {"type": "string", "pattern": "^[0-9]{4}-[0-9]{2}$", "description": "O mês, AAAA-MM, quando o período é 'mes'."},
        },
        "additionalProperties": False,
    }


def pedido(argumentos: Any, periodo_padrao: str, agora: datetime | None = None) -> Pedido:
    if argumentos is None:
        argumentos = {}
    if not isinstance(argumentos, dict):
        raise ArgumentoInvalido("os argumentos precisam ser um objeto")
    sobra = set(argumentos) - {"aplicacao", "ambiente", "periodo", "dia", "mes"}
    if sobra:
        raise ArgumentoInvalido(f"argumento desconhecido: {', '.join(sorted(sobra))}")
    aplicacao = argumentos.get("aplicacao", "maria")
    if aplicacao not in APLICACOES:
        raise ArgumentoInvalido(f"aplicacao={aplicacao!r}: hoje só a Maria tem leitura")
    try:
        ambiente = Ambiente(argumentos.get("ambiente", Ambiente.PRODUCAO.value))
    except ValueError:
        raise ArgumentoInvalido("ambiente: use producao ou release") from None
    escolha = argumentos.get("periodo", periodo_padrao)
    if escolha not in PERIODOS:
        raise ArgumentoInvalido(f"periodo: use {', '.join(PERIODOS)}")
    dia, mes = argumentos.get("dia"), argumentos.get("mes")
    if escolha == periodo.Escolha.DATA.value and not isinstance(dia, str):
        raise ArgumentoInvalido("periodo 'data' precisa de 'dia' (AAAA-MM-DD)")
    agora = agora or datetime.now(FUSO)
    escolhido = periodo.montar(escolha, dia if isinstance(dia, str) else None, agora, mes if isinstance(mes, str) else None)
    if escolha == periodo.Escolha.DATA.value and escolhido.primeiro_dia.isoformat() != dia:
        raise ArgumentoInvalido(f"dia {dia!r}: use AAAA-MM-DD, de hoje até {periodo.DIAS_PARA_TRAS} dias atrás")
    mes_escolhido = escolhido.primeiro_dia if escolha == periodo.Escolha.MES.value else None
    if escolha == periodo.Escolha.MES.value and isinstance(mes, str) and mes_escolhido is not None and f"{mes_escolhido:%Y-%m}" != mes:
        raise ArgumentoInvalido(f"mes {mes!r}: use AAAA-MM, dos últimos 12 meses")
    return Pedido(aplicacao, ambiente, escolhido, mes_escolhido)


# ── Ajudas ───────────────────────────────────────────────────────────────────


def _hora(momento: datetime | None) -> str | None:
    return momento.astimezone(FUSO).isoformat(timespec="minutes") if momento else None


def _fonte(leitura: Leitura[Any]) -> dict[str, Any]:
    return {"de_onde": leitura.fonte.curto, "lido_em": _hora(leitura.lido_em)}


def _valor[T](leitura: Leitura[T], vazio: T) -> T:
    """O valor lido; `vazio` quando a consulta rodou e não achou nada. Sem leitura, para tudo."""
    if leitura.estado is Estado.INDISPONIVEL:
        raise SemLeitura(f"{leitura.fonte.curto}: {leitura.motivo or 'a fonte não respondeu'}")
    return leitura.valor if leitura.valor is not None else vazio


def _pc(parte: int, total: int) -> int | None:
    return conversas.pc(parte, total) if total else None


def _base(p: Pedido, fontes: list[Leitura[Any]], **dados: Any) -> dict[str, Any]:
    return {
        "aplicacao": "Maria",
        "ambiente": NOME_DO_AMBIENTE[p.ambiente],
        "periodo": {"de": p.periodo.primeiro_dia.isoformat(), "ate": p.periodo.ultimo_dia.isoformat(), "descricao": periodo.descrever(p.periodo)},
        **dados,
        "fontes": [_fonte(f) for f in fontes],
    }


VAZIO_POR_HORA = MariaPorHora((), (), ())


def tela_carregada(nome: str) -> Any:
    """O módulo de uma tela, o mesmo que o Dash carregou (ele carrega como `pages.<nome>`). Importar
    de novo como `painel.pages.<nome>` rodaria a tela duas vezes, com os callbacks registrados em dobro."""
    for pagina in dash.page_registry.values():
        modulo = str(pagina.get("module", ""))
        if modulo.rsplit(".", 1)[-1] == nome and modulo in sys.modules:
            return sys.modules[modulo]
    raise SemLeitura(f"a tela {nome} não está carregada")


def _dias_no_registro(p: Pedido) -> tuple[list[date], str | None]:
    """Os dias do período que os registros das conversas ainda guardam (30 dias), e um aviso se faltar algum."""
    guardados = set(conversas.trinta(p.periodo.agora))
    dias = [d for d in p.periodo.dias if d in guardados]
    if len(dias) == len(p.periodo.dias):
        return dias, None
    if not dias:
        return dias, "O período inteiro passa dos 30 dias que os registros das conversas guardam: não há número para ele."
    return dias, f"Só de {dias[0]:%d/%m} a {dias[-1]:%d/%m}: os registros das conversas guardam 30 dias."


def _conversas(t: conversas.Dia) -> dict[str, Any]:
    return {
        "conversas": t.comecaram,
        "concluidas_na_maria": t.concluidas,
        "atendimento_humano": t.humano,
        "pararam_sem_terminar": t.pararam,
        "porcentagem": {
            "concluidas_na_maria": _pc(t.concluidas, t.comecaram),
            "atendimento_humano": _pc(t.humano, t.comecaram),
            "pararam_sem_terminar": _pc(t.pararam, t.comecaram),
        },
    }


def _por_hora(p: Pedido) -> tuple[Leitura[MariaPorHora], MariaPorHora]:
    leitura = obter_fonte().maria_por_hora(p.ambiente)
    return leitura, _valor(leitura, VAZIO_POR_HORA)


# ── Gestão ───────────────────────────────────────────────────────────────────


def resumo_do_dia(p: Pedido) -> dict[str, Any]:
    fonte = obter_fonte()
    tempo_futuro = ler_ja(partial(fonte.tempo_de_resposta, p.ambiente))
    leitura, valor = _por_hora(p)
    dias, aviso = _dias_no_registro(p)
    total = conversas.somar(conversas.por_dia(valor, None), dias)
    tempo = tempo_futuro.result()
    resposta: dict[str, Any] = {"nas_ultimas_24_horas": None, "sem_leitura": None}
    if tempo.estado is Estado.OK and tempo.valor is not None:
        t = tempo.valor
        resposta = {
            "nas_ultimas_24_horas": {
                "respostas": t.requisicoes,
                "metade_ate_s": round(t.metade_ate, 2),
                "nove_em_dez_ate_s": round(t.nove_em_dez_ate, 2),
                "mais_lenta_s": round(t.mais_lenta, 2),
            }
        }
    else:
        resposta["sem_leitura"] = tempo.motivo or ("nenhuma resposta nas últimas 24 horas" if tempo.estado is Estado.VAZIO else "a fonte não respondeu")
    return _base(
        p,
        [leitura, tempo],
        **_conversas(total),
        tempo_de_resposta=resposta,
        observacao=aviso or "Cada conversa conta no dia em que começou. O tempo de resposta é sempre das últimas 24 horas, qualquer que seja o período.",
    )


def resultados_dos_fluxos(p: Pedido) -> dict[str, Any]:
    leitura, valor = _por_hora(p)
    dias, aviso = _dias_no_registro(p)
    vistos = {h.fluxo for h in valor.fluxos if h.fluxo}
    fluxos = []
    for fluxo in [*NOME_DO_FLUXO, *sorted(vistos - set(NOME_DO_FLUXO))]:
        t = conversas.somar(conversas.por_dia(valor, fluxo), dias)
        fluxos.append({"fluxo": nome_do_fluxo(fluxo), **_conversas(t)})
    return _base(p, [leitura], fluxos=fluxos, observacao=aviso or "Cada conversa conta no dia em que começou, no fluxo em que entrou.")


def motivos_do_atendimento_humano(p: Pedido) -> dict[str, Any]:
    leitura, valor = _por_hora(p)
    dias, aviso = _dias_no_registro(p)
    total = conversas.somar(conversas.por_dia(valor, None), dias)
    contagem = conversas.somar_motivos(conversas.motivos_por_dia(valor, None), dias)

    def nome(codigo: str) -> str:
        if codigo in conversas.MOTIVOS_DO_DESENHO:
            return conversas.MOTIVOS_DO_DESENHO[codigo][0]
        texto = nome_do_desfecho(codigo)
        return texto[:1].upper() + texto[1:]

    motivos = [{"motivo": nome(c), "codigo": c, "vezes": n} for c, n in contagem.most_common() if n]
    return _base(
        p,
        [leitura],
        atendimento_humano=total.humano,
        conversas=total.comecaram,
        motivos=motivos,
        observacao=aviso
        or "As conversas contam no dia em que começaram; os motivos, no dia em que a conversa foi ao atendimento humano. Hoje só o fluxo Pessoa presa registra o motivo.",
    )


def custos(p: Pedido) -> dict[str, Any]:
    tela = tela_carregada("custos")

    dados = tela.ler(tela.Escolha(mes=f"{p.mes:%Y-%m}" if p.mes else None))
    c = _valor(dados.custos, None)
    if c is None:
        return _base(p, [dados.custos], mes=f"{dados.mes:%Y-%m}", gasto_da_conta=None, observacao="O Cost Explorer não tem gasto lido para este mês.")
    m = tela.do_mes(c, dados.mes)
    orcamento = dados.orcamento.valor if dados.orcamento.estado is Estado.OK else None
    previsao = tela.previsao_do_mes(dados, m)
    itens = sorted(m.itens, key=lambda i: -i.valor)
    return _base(
        p,
        [dados.custos, dados.orcamento],
        moeda="USD",
        mes=f"{m.mes:%Y-%m}",
        gasto_da_conta={"no_mes": round(m.total, 2), "ate": m.dias[-1][0].isoformat() if m.dias else c.ate.isoformat(), "mes_fechado": not m.parcial},
        mes_anterior=round(m.anterior, 2),
        orcamento_do_mes=round(orcamento.limite, 2) if orcamento else None,
        previsao_do_mes=round(previsao, 2) if previsao is not None else None,
        por_recurso=[{"categoria": tela.CATEGORIAS[i.cat].nome, "recurso": i.nome, "valor": round(i.valor, 2)} for i in itens if i.valor >= 0.005],
        ligado_a_maria=[{"recurso": nome, "valor": round(valor, 2), "como": como} for nome, valor, como, _cor in tela._atribuido(c, m.mes, "maria")],
        observacao="O gasto é da conta inteira da AWS, todas as aplicações juntas; o Cost Explorer chega com cerca de 1 dia de atraso. "
        "Ambiente e período não mudam este número: vale o mês.",
    )


# ── Técnica ──────────────────────────────────────────────────────────────────


def historico_dos_fluxos(p: Pedido) -> dict[str, Any]:
    leitura, valor = _por_hora(p)
    dias, aviso = _dias_no_registro(p)
    por_dia = conversas.por_dia(valor, None)
    linhas = []
    for d in dias:
        t = por_dia.get(d, conversas.Dia())
        linhas.append(
            {
                "dia": d.isoformat(),
                "conversas": t.comecaram,
                "concluidas_na_maria": t.concluidas,
                "atendimento_humano": t.humano,
                "pararam_sem_terminar": t.pararam,
            }
        )
    return _base(p, [leitura], dias=linhas, observacao=aviso or "Cada conversa conta no dia em que começou.")


def credencial_do_verde(p: Pedido) -> dict[str, Any]:
    fonte = obter_fonte()
    credencial_futura = ler_ja(partial(fonte.credencial, p.ambiente))
    incidentes_futuros = ler_ja(fonte.incidentes_de_credencial)
    leitura, valor = _por_hora(p)
    dias, aviso = _dias_no_registro(p)
    lida = credencial_futura.result()
    c: Credencial | None = _valor(lida, None)
    verde = conversas.somar_motivos(conversas.verde_por_dia(valor), dias)
    incidentes = incidentes_futuros.result()
    abertos = [i for i in (incidentes.valor or []) if i.ambiente is p.ambiente and i.fim is None] if incidentes.estado is Estado.OK else None
    return _base(
        p,
        [lida, leitura, incidentes],
        credencial=None
        if c is None
        else {
            "valida_ate": _hora(c.valida_ate),
            "dias_para_vencer": (c.valida_ate.astimezone(FUSO).date() - p.periodo.agora.astimezone(FUSO).date()).days,
            "emitida_em": _hora(c.emitida_em),
            "ultima_consulta_aceita": _hora(c.ultima_aceita),
            "ultima_conferencia_diaria": _hora(c.ultima_conferencia),
            "conferencia_passou": c.conferencia_passou,
        },
        consultas_ao_verde={"aceitas": verde["aceitas"], "credencial_recusada": verde["recusadas"], "outras": verde["outras"]},
        recusas_em_aberto=None if abertos is None else [{"desde": _hora(i.inicio), "recusadas": i.recusadas} for i in abertos],
        observacao=aviso
        or "A validade vem do log da conferência diária: o Visor nunca lê o segredo. 'Outras' junta processo não achado, erro do Verde e consulta sem resposta.",
    )


def o_que_esta_no_ar(p: Pedido) -> dict[str, Any]:
    fonte = obter_fonte()
    servicos_futuros = ler_ja(partial(fonte.servicos_no_ar, "24h"))
    versoes_futuras = ler_ja(fonte.versoes)
    credencial_futura = ler_ja(partial(fonte.credencial, p.ambiente))
    servicos = servicos_futuros.result()
    lista = _valor(servicos, [])
    versoes, credencial = versoes_futuras.result(), credencial_futura.result()
    v = versoes.valor if versoes.estado is Estado.OK else None
    c = credencial.valor if credencial.estado is Estado.OK else None
    ramo = {Ambiente.PRODUCAO: "main", Ambiente.RELEASE: "staging"}[p.ambiente]
    versao = next((a for a in (v.ambientes if v else ()) if a.ramo == ramo), None)
    return _base(
        p,
        [servicos, versoes, credencial],
        servicos=[
            {
                "servico": s.servico,
                "regiao": s.regiao,
                "copias_rodando": s.copias,
                "copias_pedidas": s.desejadas,
                "pedidos_nas_ultimas_24_horas": s.pedidos,
                "subiu_em": _hora(s.subiu_em),
            }
            for s in lista
            if s.ambiente is p.ambiente
        ],
        versao=None if versao is None else {"ramo": versao.ramo, "commit": versao.sha[:7], "quando": _hora(versao.quando)},
        esperando_para_subir=None if v is None else (v.para_producao if p.ambiente is Ambiente.PRODUCAO else v.para_qa),
        segredos={"credencial_do_verde_valida_ate": _hora(c.valida_ate) if c else None, "segredo_trocado_em": None},
        observacao="Dos segredos, só datas. 'segredo_trocado_em' fica vazio: o Visor ainda não lê a troca do segredo. Período não muda esta leitura: é o agora.",
    )


def alertas_ativos(p: Pedido) -> dict[str, Any]:
    tela = tela_carregada("alertas")

    dados = tela.ler()
    todos = tela.todos_os_alertas(dados)
    ativos = [a for a in todos if a.ativo and (a.ambiente is None or a.ambiente is p.ambiente) and ("todas" in a.apps or p.aplicacao in a.apps)]
    sem_leitura = [lida.fonte.curto for lida in dados.todas() if lida.estado is Estado.INDISPONIVEL]
    return _base(
        p,
        dados.todas(),
        alertas=[
            {"nivel": a.nome_do_nivel, "titulo": a.titulo, "desde": _hora(a.inicio), "quando": a.quando, "o_que": a.oque, "impacto": a.impacto} for a in ativos
        ],
        fontes_sem_leitura=sem_leitura,
        observacao="Só os alertas disparados agora; o período não muda a lista. Uma fonte sem leitura pode esconder um alerta: veja fontes_sem_leitura.",
    )


def _no_periodo(p: Pedido, momento: datetime | None) -> bool:
    return momento is not None and p.periodo.primeiro_dia <= momento.astimezone(FUSO).date() <= p.periodo.ultimo_dia


def erros_da_ia(p: Pedido) -> dict[str, Any]:
    leitura = obter_fonte().saude_do_modelo()
    dias = {d.dia: d for d in _valor(leitura, [])}
    pedidos = [d for d in p.periodo.dias if d in dias]
    return _base(
        p,
        [leitura],
        dias=[
            {
                "dia": d.isoformat(),
                "chamadas": dias[d].chamadas,
                "erros_do_pedido": dias[d].erros_do_pedido,
                "erros_do_servico": dias[d].erros_do_servico,
                "limitadas": dias[d].limitadas,
                "demora_media_s": round(dias[d].demora_media, 2),
            }
            for d in pedidos
        ],
        observacao="O modelo de conversa da conta inteira da AWS, pelas métricas do Bedrock: vale para os dois ambientes juntos. "
        "A métrica guarda os últimos 14 dias; um dia do período fora deles não aparece.",
    )


def publicacoes(p: Pedido) -> dict[str, Any]:
    leitura = obter_fonte().versoes()
    v = _valor(leitura, None)
    if v is None:
        return _base(p, [leitura], ambientes=[], publicacoes=[], observacao="O GitHub não devolveu versões.")
    return _base(
        p,
        [leitura],
        ambientes=[{"ambiente": a.nome, "ramo": a.ramo, "commit": a.sha[:7], "quando": _hora(a.quando)} for a in v.ambientes],
        esperando_para_subir={"para_o_qa": v.para_qa, "para_a_producao": v.para_producao},
        publicacoes=[{"pedido": pub.numero, "titulo": pub.titulo, "quando": _hora(pub.quando)} for pub in v.publicacoes if _no_periodo(p, pub.quando)],
        observacao="Publicação é um pedido de mudança que entrou na main, a produção da Maria. Ambiente não muda esta leitura: mostra todos.",
    )


def mudancas_e_acessos(p: Pedido) -> dict[str, Any]:
    fonte = obter_fonte()
    mudancas_futuras = ler_ja(fonte.mudancas_nas_aplicacoes)
    acessos = fonte.acessos()
    lista = [a for a in _valor(acessos, []) if p.periodo.primeiro_dia <= a.dia <= p.periodo.ultimo_dia]
    mudancas = mudancas_futuras.result()

    def somar(evento: str) -> dict[str, int]:
        contagem: dict[str, int] = {}
        for a in lista:
            if a.evento == evento:
                chave = a.detalhe.split(":", 1)[0] if evento.startswith("ia_") else a.detalhe or "sem detalhe"
                contagem[chave] = contagem.get(chave, 0) + a.vezes
        return dict(sorted(contagem.items(), key=lambda item: -item[1]))

    return _base(
        p,
        [acessos, mudancas],
        entradas_no_visor={"aceitas": sum(somar("entrada_aceita").values()), "recusadas_por_motivo": somar("entrada_recusada")},
        telas_abertas=somar("tela_aberta"),
        chamadas_de_ia_por_ferramenta=somar("ia_chamada"),
        mudancas=None
        if mudancas.estado is Estado.INDISPONIVEL
        else [
            {"aplicacao": m.aplicacao, "pedido": m.numero, "titulo": m.titulo, "quando": _hora(m.quando)}
            for m in mudancas.valor or []
            if _no_periodo(p, m.quando)
        ],
        observacao="Os acessos são só contagem, sem dizer quem entrou (decisão de 30/11). Mudança é um pedido que entrou na produção de uma aplicação.",
    )


NOME_DO_ESTADO = {EstadoDoAlarme.NORMAL: "normal", EstadoDoAlarme.DISPARADO: "disparado", EstadoDoAlarme.SEM_DADO: "sem dado"}


def alarmes_da_infra(p: Pedido) -> dict[str, Any]:
    nomes = tela_carregada("alertas").NOME_DO_ALARME
    leitura = obter_fonte().alarmes()
    return _base(
        p,
        [leitura],
        alarmes=[
            {
                "alarme": nomes.get(a.tipo, str(a.tipo)),
                "estado": NOME_DO_ESTADO[a.estado],
                "desde": _hora(a.desde),
                "disparos_nos_ultimos_7_dias": a.disparos_na_semana,
            }
            for a in _valor(leitura, [])
            if a.ambiente is p.ambiente
        ],
        observacao="Os alarmes do CloudWatch da Maria: o estado de agora e quantas vezes cada um disparou nos últimos 7 dias. O período não muda esta leitura.",
    )


def avisos_enviados(p: Pedido) -> dict[str, Any]:
    tela = tela_carregada("alertas")
    dados = tela.ler()
    nome_da_regra = {r[0]: r[1] for r in tela.REGRAS}
    grupo_avisa = getattr(tela, "o_grupo_avisa", None)
    por_tipo: dict[str, dict[str, int]] = {}
    for a in tela.todos_os_alertas(dados):
        if (a.ambiente is not None and a.ambiente is not p.ambiente) or not (a.ativo or _no_periodo(p, a.fim)):
            continue
        pela_rotina = a.regra in ("rotina", "renovou")
        telegram = grupo_avisa(a) if callable(grupo_avisa) else pela_rotina
        conta = por_tipo.setdefault(nome_da_regra.get(a.regra, "Outros"), {"alertas": 0, "visor": 0, "email": 0, "telegram": 0})
        conta["alertas"] += 1
        conta["visor"] += 1
        conta["email"] += int(pela_rotina)
        conta["telegram"] += int(bool(telegram))
    return _base(
        p,
        dados.todas(),
        por_tipo=[{"tipo": tipo, **conta} for tipo, conta in sorted(por_tipo.items(), key=lambda item: -item[1]["alertas"])],
        fontes_sem_leitura=[lida.fonte.curto for lida in dados.todas() if lida.estado is Estado.INDISPONIVEL],
        observacao="Os alertas ativos agora e os resolvidos no período, por tipo, e por onde cada um avisou, pela regra de cada canal da tela Alertas: "
        "o Visor sempre; email, só o que a própria rotina avisa; Telegram, o que o grupo recebe. O Visor não lê as mensagens enviadas.",
    )


def prazos(p: Pedido) -> dict[str, Any]:
    tela = tela_carregada("credencial")
    dados = tela.ler()
    lista: list[dict[str, Any]] = []
    if tela.virginia_no_ar(dados) is not None:
        lista.append(
            {"aplicacao": "Maria", "credencial": "Credencial do Verde", "onde": "Produção, Virgínia", "vence_em": None, "faltam": None, "quem_renova": "manual"}
        )
    for ambiente, onde in ((Ambiente.PRODUCAO, "Produção, São Paulo"), (Ambiente.RELEASE, "Release, São Paulo")):
        c = dados.credencial(ambiente)
        lista.append(
            {
                "aplicacao": "Maria",
                "credencial": "Credencial do Verde",
                "onde": onde,
                "vence_em": _hora(c.valida_ate) if c else None,
                "faltam": tela.faltam(c.valida_ate, dados.agora)[0] if c else None,
                "quem_renova": "rotina diária",
            }
        )

    def lido(texto: str) -> str | None:
        return None if not texto or texto.startswith("[") else texto

    for _chave, app, cred, onde, vence, quem, _troca in tela.OUTRAS:
        lista.append({"aplicacao": app, "credencial": cred, "onde": lido(onde), "vence_em": lido(vence), "faltam": None, "quem_renova": lido(quem)})
    return _base(
        p,
        dados.todas(),
        prazos=lista,
        observacao="Nunca o valor de um segredo: só o nome, o prazo e quem renova. Vazio é o que o Visor ainda não lê. Da Maria, a validade vem "
        "da conferência diária. O período não muda esta leitura: é o agora.",
    )


# ── O guia do Visor (04/12): como usar cada tela, em três níveis ─────────────


@dataclass(frozen=True)
class PedidoDoGuia:
    tela: str | None
    nivel: str
    termo: str | None


def esquema_do_guia(_periodo_padrao: str) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "tela": {
                "type": "string",
                "description": "A tela do Visor, pelo nome (Fluxos, Custos, Credenciais e prazos...) ou pelo endereço (/fluxos). "
                "Sem tela: o mapa do Visor, onde fica cada tela, e como navegar.",
            },
            "nivel": {
                "type": "string",
                "enum": list(guia.NIVEIS),
                "default": "simples",
                "description": "; ".join(f"{n}: {o}" for n, o in guia.O_QUE_E_CADA_NIVEL.items()),
            },
            "termo": {"type": "string", "description": "Um termo do Visor para explicar: atendimento humano, Verde, release, p90..."},
        },
        "additionalProperties": False,
    }


def pedido_do_guia(argumentos: Any, _periodo_padrao: str) -> PedidoDoGuia:
    if argumentos is None:
        argumentos = {}
    if not isinstance(argumentos, dict):
        raise ArgumentoInvalido("os argumentos precisam ser um objeto")
    sobra = set(argumentos) - {"tela", "nivel", "termo"}
    if sobra:
        raise ArgumentoInvalido(f"argumento desconhecido: {', '.join(sorted(sobra))}")
    nivel = argumentos.get("nivel", "simples")
    if nivel not in guia.NIVEIS:
        raise ArgumentoInvalido(f"nivel: use {', '.join(guia.NIVEIS)}")
    tela, termo = argumentos.get("tela"), argumentos.get("termo")
    if tela is not None and not isinstance(tela, str) or termo is not None and not isinstance(termo, str):
        raise ArgumentoInvalido("tela e termo são texto")
    return PedidoDoGuia(tela or None, nivel, termo or None)


def guia_do_visor(p: PedidoDoGuia) -> dict[str, Any]:
    saida: dict[str, Any] = {"nivel": p.nivel, "como_explicar": guia.COMO_EXPLICAR}
    if p.tela:
        tela = guia.achar_tela(p.tela)
        if tela is None:
            raise ArgumentoInvalido(f"tela {p.tela!r} não existe no Visor; as telas são: {', '.join(guia.nomes_das_telas())}")
        saida.update(guia.tela_no_nivel(tela, p.nivel))
    if p.termo:
        achados = guia.achar_termos(p.termo)
        saida["glossario"] = [guia.termo_no_nivel(k, t, p.nivel) for k, t in achados] or (
            f"O termo {p.termo!r} não está no glossário do Visor. Explique só se souber pelo que as telas mostram, sem inventar."
        )
    if not p.tela and not p.termo:
        saida.update(guia.mapa())
    return saida


FERRAMENTAS = {
    f.nome: f
    for f in (
        Ferramenta("resumo_do_dia", "Resumo do dia", "Conversas, concluídas na Maria, atendimento humano e tempo de resposta.", GESTAO, "hoje", resumo_do_dia),
        Ferramenta(
            "resultados_dos_fluxos",
            "Resultados dos fluxos",
            "Procura e resultado de cada fluxo: conversas e como terminaram.",
            GESTAO,
            "7dias",
            resultados_dos_fluxos,
        ),
        Ferramenta(
            "motivos_do_atendimento_humano",
            "Motivos do atendimento humano",
            "Quantas conversas foram ao atendimento humano e por qual motivo.",
            GESTAO,
            "7dias",
            motivos_do_atendimento_humano,
        ),
        Ferramenta("custos", "Custos", "Gasto do mês na AWS, previsão, orçamento e gasto por recurso.", GESTAO, "mes", custos),
        Ferramenta("historico_dos_fluxos", "Histórico dos fluxos", "Conversas por dia e como terminaram.", TECNICA, "30dias", historico_dos_fluxos),
        Ferramenta(
            "credencial_do_verde",
            "Credencial do Verde",
            "Validade da credencial, última consulta aceita e recusas.",
            TECNICA,
            "7dias",
            credencial_do_verde,
        ),
        Ferramenta("o_que_esta_no_ar", "O que está no ar", "Serviços, versão no ar e segredos (só datas).", TECNICA, "hoje", o_que_esta_no_ar),
        Ferramenta("alertas_ativos", "Alertas ativos", "O que está disparado e desde quando.", TECNICA, "hoje", alertas_ativos),
        Ferramenta("erros_da_ia", "Erros da IA", "Falhas e tempo de resposta do modelo de conversa, por dia.", TECNICA, "7dias", erros_da_ia),
        Ferramenta(
            "publicacoes",
            "Publicações",
            "O que está em cada ambiente, o que espera para subir e o que foi publicado, por qual pedido.",
            TECNICA,
            "30dias",
            publicacoes,
        ),
        Ferramenta(
            "mudancas_e_acessos",
            "Mudanças e acessos",
            "O que mudou nas aplicações e quantas vezes entraram no Visor, sem dizer quem.",
            TECNICA,
            "7dias",
            mudancas_e_acessos,
        ),
        Ferramenta(
            "alarmes_da_infra", "Alarmes da infra", "Os alarmes da AWS, o estado de cada um e quantas vezes disparou.", TECNICA, "hoje", alarmes_da_infra
        ),
        Ferramenta(
            "avisos_enviados", "Avisos enviados", "Os alertas por tipo e por onde cada um avisou: Visor, email e Telegram.", TECNICA, "7dias", avisos_enviados
        ),
        Ferramenta("prazos", "Prazos", "Credenciais, chaves e segredos que vencem ou venceram, sem nunca o valor.", TECNICA, "hoje", prazos),
        Ferramenta(
            "guia_do_visor",
            "Guia do Visor",
            "Como usar o Visor: para que serve cada tela, como ler cada quadro, passo a passo, dúvidas comuns e o glossário, "
            "em três níveis (simples, estagiário e sênior). Use para qualquer dúvida sobre o próprio Visor.",
            GESTAO,
            "hoje",
            guia_do_visor,
            esquema_do_guia,
            pedido_do_guia,
        ),
    )
}


def pode(papel: str, ferramenta: Ferramenta) -> bool:
    """A Técnica chama tudo; a Gestão, só as da Gestão."""
    return papel == TECNICA or ferramenta.papel == GESTAO


def descricao_completa(f: Ferramenta) -> str:
    so_le = "Só lê o texto do guia, sem número." if f.nome == "guia_do_visor" else "Só lê números agregados."
    return f"{f.descricao} {so_le} Papel mínimo: {NOME_DO_PAPEL[f.papel]}."
