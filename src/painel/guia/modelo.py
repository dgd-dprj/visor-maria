"""O formato do guia do Visor: como cada tela é explicada à IA, que ensina quem pergunta (pedido de 04/12).

O guia serve para quem nunca abriu o Visor e para quem mexe no código dele. Por isso cada texto tem
um nível, e a ferramenta `guia_do_visor` devolve só até o nível pedido:

- simples: para todo mundo, inclusive quem não é da área técnica. Frases curtas, sem sigla nem
  termo técnico sem explicação, com o que é bom e o que é ruim em cada número;
- estagiario: o simples, mais de onde vem cada número, em termos técnicos explicados
  (logs do CloudWatch, Cost Explorer, GitHub), e os termos técnicos do glossário;
- senior: tudo, mais como a conta é feita, em que módulo, com que limite e por qual decisão.

Regras do texto, as mesmas das telas: sem hífen nem travessão no texto simples ("email", nunca
"e-mail"); "atendimento humano", nunca "foi para pessoa"; nenhum número de exemplo inventado (o
guia diz o que a tela mostra, não quanto); nenhum dado de pessoa nem segredo. O que a tela marca em
cinza ("[n]") é o que o Visor ainda não lê, e o guia diz isso, sem prometer.
"""

from __future__ import annotations

from dataclasses import dataclass, field

NIVEIS = ("simples", "estagiario", "senior")


@dataclass(frozen=True)
class Quadro:
    """Um quadro (ou bloco, ou aba) da tela, na ordem em que aparece, com o nome que está na tela."""

    nome: str
    mostra: str  # simples: o que o quadro mostra, em até duas frases
    como_ler: str  # simples: como ler, o que é bom e o que pede atenção, em até três frases
    de_onde: str = ""  # estagiario: de onde vem o número, em termos técnicos explicados
    por_dentro: str = ""  # senior: a conta, o módulo, o limite, a decisão


@dataclass(frozen=True)
class Tarefa:
    """Um jeito de usar a tela, passo a passo: "ver só um fluxo", "ver um dia"."""

    titulo: str
    passos: tuple[str, ...]


@dataclass(frozen=True)
class Pergunta:
    """Uma dúvida comum sobre a tela, com a resposta em linguagem simples."""

    pergunta: str
    resposta: str


@dataclass(frozen=True)
class Tela:
    chave: str  # o endereço da tela no Visor: "/fluxos", "/custos"
    nome: str  # como está no menu e no título
    onde_fica: str  # simples: como chegar ("No menu, na visão Técnica, o item Fluxos")
    em_uma_frase: str  # simples: para que a tela serve, em até 25 palavras
    para_quem: str  # simples: quem usa e para decidir o quê
    quando_usar: str  # simples: em que situação abrir esta tela
    quadros: tuple[Quadro, ...]
    tarefas: tuple[Tarefa, ...] = ()
    perguntas: tuple[Pergunta, ...] = ()
    termos: tuple[str, ...] = ()  # as chaves do glossário que a tela usa
    cuidados: tuple[str, ...] = ()  # simples: o que a tela não mostra, o que fica em cinza e por quê
    codigo: str = ""  # senior: os módulos e as leituras da tela
    apelidos: tuple[str, ...] = field(default=())  # outros nomes que as pessoas usam para a tela


@dataclass(frozen=True)
class Termo:
    """Um termo do glossário: o que é, em linguagem simples, e o detalhe técnico."""

    nome: str  # como aparece no Visor
    simples: str  # para todo mundo, em até duas frases, com um exemplo do dia a dia se ajudar
    tecnico: str = ""  # estagiario e senior: o que é por dentro
