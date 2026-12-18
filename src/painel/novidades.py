"""As novidades do Visor (14/12): o que as Notificações mostram.

Só o que muda no próprio Visor: tela nova, botão novo, mudança no jeito de usar. Os alertas das
aplicações (credencial, banco, alarmes) não entram: chegam pelo grupo da equipe no Telegram, e o
Visor já os mostra nas telas de cada assunto.

A lista começou em 14/12 com tudo o que entrou desde novembro, tirado dos PRs do visor-maria (o
número de cada um está no comentário). Daqui em diante, toda mudança no Visor que a equipe vai ver
ganha uma novidade aqui, no mesmo PR:
- `chave` única e fixa (é o que fica marcado como lido e salvo);
- `foto` em assets/novidades/<chave>.webp, tirada com os dados simulados (`PAINEL_FONTE=simulado`),
  nunca com conversa ou dado de pessoa atendida: o repositório é público. Sem foto, fica vazio;
- a data é a do dia em que a mudança entrou na produção; a mais nova primeiro;
- a aplicação de que ela fala (a coluna Aplicação da tabela, 14/12) sai da tela (`APLICACAO_DA_TELA`); quando a
  tela não diz, `aplicacao` diz.
"""

from __future__ import annotations

from datetime import date
from typing import NamedTuple

TIPOS = {"tela": "Tela nova", "botao": "Botão novo", "mudanca": "Mudança"}
VISOR, MARIA, TODAS_AS_APLICACOES = "Visor", "Maria", "Todas as aplicações"
# A aplicação de que a novidade fala, pela tela (e as abas dela): as telas da Maria, as de todas as aplicações e, no
# resto, o próprio Visor.
APLICACAO_DA_TELA = {
    "/gestao/maria": MARIA,
    "/conversas": MARIA,
    "/credencial": MARIA,
    "/fluxos": MARIA,
    "/sistema": MARIA,
    "/skills": MARIA,
    "/versoes": MARIA,
    "/resultados": MARIA,
    "/desempenho": MARIA,
    "/custos": TODAS_AS_APLICACOES,
    "/acessos": TODAS_AS_APLICACOES,
    "/visao-geral": TODAS_AS_APLICACOES,
}
MESES = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro")


class Novidade(NamedTuple):
    chave: str
    quando: date
    tipo: str  # uma chave de TIPOS
    titulo: str
    resumo: str  # uma frase: o que mudou e para que serve
    onde: str  # como chegar
    passos: tuple[str, ...]  # como usar
    tela: str  # o endereço do botão "Ir para" (com o nome da tela); /notificacoes não ganha botão
    foto: str = ""  # o arquivo em assets/novidades/; vazio: sem foto
    descricao_da_foto: str = ""  # o texto alternativo
    aplicacao: str = ""  # vazio: a da tela (APLICACAO_DA_TELA), ou o Visor

    @property
    def nome_do_tipo(self) -> str:
        return TIPOS[self.tipo]

    @property
    def nome_da_aplicacao(self) -> str:
        """A aplicação de que a novidade fala: Maria, todas as aplicações ou o próprio Visor."""
        if self.aplicacao:
            return self.aplicacao
        caminho = self.tela.split("?")[0]
        return next((app for tela, app in APLICACAO_DA_TELA.items() if caminho == tela or caminho.startswith(f"{tela}/")), VISOR)

    @property
    def mes(self) -> str:
        return f"{MESES[self.quando.month - 1].capitalize()} de {self.quando.year}"


def _n(
    chave: str, quando: date, tipo: str, titulo: str, resumo: str, onde: str, passos: tuple[str, ...], tela: str, foto: str = "", aplicacao: str = ""
) -> Novidade:
    """`foto` é o texto alternativo; o arquivo leva o nome da chave."""
    return Novidade(chave, quando, tipo, titulo, resumo, onde, passos, tela, f"{chave}.webp" if foto else "", foto, aplicacao)


NOV, DEZ = 11, 12


def _d(dia: int, mes: int) -> date:
    return date(2026, mes, dia)


NOVIDADES: tuple[Novidade, ...] = (
    # ── Dezembro ──
    _n(
        "novidades-em-uma-pagina",
        _d(18, DEZ),
        "mudanca",
        "Novidades do Visor em uma página só, com o menu Exibir",
        "A lista com o painel de leitura e a tabela Todas as novidades viraram uma página só. Em Exibir, como no Outlook, "
        "você põe a leitura à direita, embaixo ou desligada, deixa a lista compacta e agrupa por data, tipo ou aplicação.",
        "No sino, no alto da tela, Ver todas; ou o título Notificações do quadro do sino. Em Exibir, ao lado da busca.",
        (
            "Abra o sino e clique em Ver todas: abre a página Novidades do Visor.",
            "Clique em Exibir, ao lado da busca, e escolha Painel de leitura: à direita, embaixo ou desligado.",
            "Com o painel desligado, clique numa novidade: ela abre numa página só dela, com ← Voltar para a lista; o endereço serve para compartilhar.",
            "Em Exibir, escolha também a densidade (confortável ou compacta), o agrupamento (data, tipo, aplicação ou nenhum) e a ordem.",
            "Mês e tipo ficam no alto, à direita; as abas Todas, Não lidas, Lidas e Salvas ficam ao lado da busca.",
            "Atalhos: ↑ e ↓ trocam de novidade, E marca como lida e S salva. Restaurar padrão, no fim do Exibir, volta ao começo.",
        ),
        "/notificacoes",
    ),
    _n(
        "pagina-digitada",
        _d(15, DEZ),
        "mudanca",
        "Todas as novidades: digite a página",
        "Embaixo da tabela de Todas as novidades, o menu de linhas por página saiu. No lugar, Página [n] de N: "
        "digite o número da página e tecle Enter. O de N mostra até onde a lista vai.",
        "Em Todas as novidades, embaixo da tabela, à direita.",
        (
            "Abra o sino e clique em Ver todas.",
            "Embaixo da tabela, clique no número da página e digite outro.",
            "Tecle Enter (ou clique fora do campo) para ir até ela.",
            "Um número maior que o limite leva à última página; as setas continuam indo e voltando.",
        ),
        "/notificacoes/todas",
        "A tabela de Todas as novidades com o campo da página embaixo, à direita.",
    ),
    _n(
        "aplicacoes-em-breve",
        _d(15, DEZ),
        "mudanca",
        "Email NUDECON em breve e CoiLab fora do Visor",
        "O Email NUDECON aparece apagado, com o selo Em breve, e as telas dele não abrem até ele ser conectado. "
        "O CoiLab saiu das aplicações acompanhadas. O gráfico da Maria, em Todas as aplicações, não corta mais as datas.",
        "Na tela Todas as aplicações, em Aplicações da DGD, e nas abas de aplicação das telas da Gestão.",
        (
            "Abra Todas as aplicações.",
            "Em Aplicações da DGD, o Email NUDECON aparece apagado, com o selo Em breve.",
            "Nas abas de aplicação de Por aplicação, Resultados e Custos, ele também aparece apagado e não abre.",
            "No alto da tela, o gráfico da Maria mostra as datas inteiras embaixo.",
        ),
        "/",
        "A tela Todas as aplicações com o Email NUDECON apagado e o selo Em breve.",
    ),
    _n(
        "ajuda-desta-tela",
        _d(14, DEZ),
        "botao",
        "Ajuda desta tela: um tour pelo botão ?",
        "No alto de toda tela, o botão ? faz um tour pela tela aberta: cada quadro fica em destaque, um por vez, com uma explicação curta ao lado.",
        "No alto da tela, à direita, ao lado do sino.",
        (
            "Clique no ? no alto da tela.",
            "Leia o balão e clique em Próximo para ir ao quadro seguinte (ou use as setas do teclado).",
            "Voltar mostra o quadro anterior; o X ou a tecla Esc saem do tour.",
            "No último passo, abra o Guia do Visor para o passo a passo completo.",
        ),
        "/",
        "O tour aberto na tela Todas as aplicações, com o quadro Conectadas ao Visor em destaque e o balão ao lado.",
    ),
    _n(
        "menu-mais-curto-e-perfil",
        _d(14, DEZ),
        "mudanca",
        "Menu mais curto e o seu nome no perfil",
        "O bloco da Maria saiu do menu lateral: a sua foto e o seu nome ficam no perfil, no alto da tela, com o nome escrito como nome, e não todo em maiúsculas.",
        "No alto da tela, à direita, o círculo do perfil.",
        (
            "Para voltar a todas as aplicações, use Todas as aplicações, no alto do menu.",
            "Clique no círculo do perfil para ver o seu nome, o seu email e Sair.",
        ),
        "/",
    ),
    _n(
        "guia-do-visor",
        _d(14, DEZ),
        "mudanca",
        "Guia de estudo agora se chama Guia do Visor",
        "O botão do guia da equipe, no pé do menu, mudou de nome: agora é Guia do Visor. O guia é o mesmo.",
        'No menu, embaixo da lista de telas, o botão "Guia do Visor".',
        ('Clique em "Guia do Visor".', "O guia abre numa aba nova; o Visor continua aberto na aba de antes."),
        "/",
    ),
    _n(
        "topo-com-sino-e-perfil",
        _d(14, DEZ),
        "botao",
        "No alto da tela: o sino e o seu perfil",
        "No alto de toda tela, à direita, ficam o sino das notificações e o círculo do perfil, com a foto da sua conta Google.",
        "No alto da tela, à direita.",
        (
            "Clique no sino: abre o quadro com as últimas novidades e Ver todas. A lida fica com a bolinha cinza e o fundo cinza claro.",
            "O número em vermelho no sino diz quantas você ainda não leu.",
            "Clique no círculo com a sua foto: mostra o seu nome e sobrenome, o seu email e o botão Sair.",
            "Para fechar, clique fora do quadro ou aperte Esc.",
        ),
        "/",
        "O alto da tela com o sino e o perfil, e o quadro do perfil aberto, com a conta e o botão Sair.",
    ),
    _n(
        "notificacoes-ultimas-e-todas",
        _d(14, DEZ),
        "mudanca",
        "Todas as novidades numa tabela",
        "Ver todas, no sino ou no fim da lista das Notificações, abre a tabela com todas as novidades: busca, filtro de mês, situação e tipo, e colunas que ordenam.",
        "No sino, no alto da tela, Ver todas; ou em Notificações, Ver todas as novidades, no fim da lista.",
        (
            "Clique em Ver todas: abre a página Todas as novidades.",
            "Em cima, escreva na busca uma palavra, como custos, ou escolha um mês em Todos os meses.",
            "Ao lado da busca, escolha Não lidas, Lidas ou Salvas, e o tipo em Todos os tipos. O número diz quantas há.",
            "A coluna Aplicação diz de que aplicação a novidade fala: Maria, todas as aplicações ou o próprio Visor.",
            "Clique em Novidade ou em Data, no alto da tabela, para ordenar.",
            "Clique no título para ler a novidade, ou em ⋯, no fim da linha, para marcar como lida ou salvar.",
        ),
        "/notificacoes/todas",
        "A página Todas as novidades: numa linha, a busca, o mês, o tipo e a situação (Todas, Não lidas, Lidas, Salvas); embaixo, a tabela com a largura toda e as colunas Novidade, Tipo, Aplicação e Data.",
    ),
    _n(
        "notificacoes-novidades",
        _d(14, DEZ),
        "mudanca",
        "As Notificações agora mostram as novidades do Visor",
        "O sino avisa quando o Visor ganha tela nova, botão novo ou muda o jeito de usar, com o passo a passo e a foto.",
        "No alto da tela, à direita, o sino. O número em vermelho conta as novidades que você ainda não abriu.",
        (
            "Clique no sino, no alto da tela, e no título Notificações do quadro: a tela mostra as últimas.",
            "Clique numa novidade para ver o passo a passo e a foto. Ela fica lida, com a bolinha cinza e o fundo cinza claro, e o número do sino diminui.",
            'Para ler depois, clique em "☆ Salvar para ler depois": ela aparece em Salvas, na tabela de Ver todas.',
            "Embaixo de cada novidade, Ir para leva à tela de que ela fala, e Próxima não lida abre a seguinte.",
            "Lido e salvo ficam guardados para você, em qualquer computador em que entrar no Visor.",
            "Os alertas das aplicações, como credencial e banco, chegam no grupo da equipe no Telegram. O link para entrar fica embaixo da lista.",
        ),
        "/notificacoes",
        "A tela Notificações: as últimas novidades à esquerda, o detalhe de uma à direita e Ver todas as novidades no fim da lista.",
    ),
    _n(
        "custos-horario-ia",
        _d(14, DEZ),
        "botao",
        "Custos: o gasto de IA por horário",
        "No quadro de IA da tela Custos, um botão de horário mostra quanto a IA gastou numa faixa de horas do mês.",
        'Gestão › Custos, no quadro "IA", à direita, o botão "Dia todo".',
        (
            'No quadro de IA, clique em "Dia todo".',
            "Clique numa hora na régua, ou arraste por várias. Madrugada, Manhã, Tarde e Noite escolhem a faixa de uma vez.",
            "O total do quadro passa a somar só aquela faixa, em todos os dias do mês.",
            'Para voltar, clique em "Dia todo" de novo.',
        ),
        "/custos",
        "O quadro de IA da tela Custos com a régua de horas aberta.",
    ),
    _n(
        "custos-tendencia",
        _d(14, DEZ),
        "botao",
        "Custos: o filtro Tendência",
        "Na tela Custos, o filtro Tendência separa os serviços cujo gasto está subindo, caindo ou que começaram a cobrar no mês.",
        "Gestão › Custos, no topo, ao lado do mês, o botão TENDÊNCIA.",
        (
            "No topo, clique em TENDÊNCIA.",
            "Escolha Subindo, Caindo ou Novos. A lista de serviços passa a mostrar só esses, com a marca de cada um.",
            'Para ver todos de novo, escolha "Todos" ou clique no x do filtro.',
        ),
        "/custos",
        "O botão Tendência da tela Custos aberto, com as opções Todos, Subindo, Caindo e Novos.",
    ),
    _n(
        "custos-texto-do-topo",
        _d(14, DEZ),
        "mudanca",
        "Custos: o texto do topo explica a tela e o teto",
        "O topo da tela Custos diz o que ela acompanha e que o teto do orçamento é fixo: só muda se for mudado na AWS.",
        "Gestão › Custos, embaixo do título.",
        ("Leia o texto do topo antes dos números.", "O teto é o orçamento mensal cadastrado na AWS; os outros números se atualizam sozinhos."),
        "/custos",
    ),
    _n(
        "periodo-e-horario",
        _d(11, DEZ),
        "mudanca",
        "Período e horário iguais em todas as telas",
        "As telas com data ganharam o mesmo calendário de dois meses e a mesma régua de horas, com o filtro escolhido sempre à vista.",
        'No topo das telas com data, os botões do período (por exemplo, "30 dias") e do horário ("Dia todo").',
        (
            "Clique no botão do período. No calendário, clique no primeiro dia e depois no último, ou use um atalho, como 7 dias ou Mês passado.",
            'Clique em "Dia todo" para abrir a régua de horas e escolher uma faixa.',
            "Embaixo do título aparece o que está escolhido. O x tira cada filtro, e Limpar tira todos.",
            '"Copiar link" guarda a tela com os filtros: quem abrir o link vê igual.',
        ),
        "/resultados",
        "O calendário de dois meses aberto no topo de uma tela.",
        aplicacao=VISOR,  # vale para todas as telas com data
    ),
    # 10/12, #90 (na develop).
    _n(
        "conversa-de-teste",
        _d(10, DEZ),
        "botao",
        "Conversas: conversa de teste com a Maria do release",
        "Na tela Conversas, dá para conversar com a Maria do release para testar o acolhimento e a escuta do relato, sem usar o WhatsApp.",
        "Técnica › Conversas (só para a administração).",
        (
            "Abra a tela Conversas.",
            "Escreva a mensagem de teste e envie: a resposta vem da Maria do release.",
            "Use só dados inventados: o release consulta o Verde de homologação, que tem cópia de dados reais.",
        ),
        "/conversas",
    ),
    # 09/12, #80 e #82.
    _n(
        "guia-de-estudo-no-menu",
        _d(9, DEZ),
        "botao",
        "Guia do Visor no menu",
        "Um botão no pé do menu abre o guia da equipe numa aba nova, sem sair do Visor.",
        'No menu, embaixo da lista de telas, o botão "Guia do Visor".',
        ('Clique em "Guia do Visor".', "O guia abre numa aba nova; o Visor continua aberto na aba de antes."),
        "/",
        "O pé do menu do Visor com o botão Guia do Visor.",
    ),
    # 08/12, #76 e #77.
    _n(
        "tom-emocao-humor-risco",
        _d(8, DEZ),
        "mudanca",
        "Conversas e Análise do tom: emoção, humor e risco",
        "O classificador do tom passou a dizer também a emoção, o humor e o risco de cada fala, nas Conversas e na Análise do tom.",
        "Técnica › Conversas, e a aba Análise do tom (só para a administração).",
        (
            "Abra uma conversa: cada fala da pessoa mostra o tom, a emoção e o humor.",
            "Na Análise do tom, os quadros somam essas marcas no período escolhido.",
            "O risco aparece quando a fala pede atenção, como medo ou ameaça.",
        ),
        "/conversas/tom",
        "A tela Análise do tom, com dados simulados.",
    ),
    # 07/12, #74.
    _n(
        "tom-de-1-a-5",
        _d(7, DEZ),
        "mudanca",
        "Conversas: o tom de 1 a 5",
        "Cada fala da pessoa nas Conversas ganhou uma nota de tom de 1 a 5, e a demora do Verde ganhou rótulo próprio.",
        "Técnica › Conversas (só para a administração).",
        ("Abra uma conversa.", "Ao lado de cada fala da pessoa, a nota de 1 (muito mal) a 5 (bem)."),
        "/conversas",
    ),
    # 07/12, #72.
    _n(
        "todas-as-mudancas",
        _d(7, DEZ),
        "tela",
        "Tela Todas as mudanças",
        "A lista completa das mudanças que entraram na produção de cada aplicação, com filtro de período e de aplicação.",
        'Técnica › Acessos e mudanças, o botão "Todas as mudanças".',
        ("Abra Acessos e mudanças.", 'Clique em "Todas as mudanças".', "Escolha o período e a aplicação no topo."),
        "/acessos/mudancas",
        "A tela Todas as mudanças, com a lista das mudanças.",
    ),
    # 07/12, #70.
    _n(
        "conversas",
        _d(7, DEZ),
        "tela",
        "Tela Conversas",
        "A conversa inteira de cada atendimento do release, para a administração acompanhar como a Maria responde.",
        "Técnica › Conversas. Só aparece para a administração.",
        ("Abra a tela Conversas.", "Escolha uma conversa na lista dos últimos 7 dias.", "A conversa aparece inteira, fala por fala."),
        "/conversas",
        "A tela Conversas com uma conversa simulada aberta.",
    ),
    # 07/12, #71; 04/12, #69.
    _n(
        "historico-de-publicacoes",
        _d(7, DEZ),
        "tela",
        "Tela Histórico de publicações",
        "Todas as publicações de cada aplicação, dia a dia, com o que entrou em cada uma. Desde 07/12 tem item próprio no menu.",
        "Técnica › Histórico de publicações.",
        ("Abra Histórico de publicações.", "Escolha o período no calendário.", "Clique numa publicação para ver o que entrou."),
        "/versoes/historico",
        "A tela Histórico de publicações.",
    ),
    # 04/12, #67.
    _n(
        "saida-por-inatividade",
        _d(4, DEZ),
        "mudanca",
        "Saída por inatividade",
        "Depois de um tempo parado, o Visor sai sozinho e volta para o login quando a sessão acaba.",
        "Em qualquer tela.",
        ("Se a tela voltar para o login, entre de novo com a conta Google.", "Você volta para a tela em que estava."),
        "/",
    ),
    # 04/12, #64 e #65.
    _n(
        "acessos-e-mudancas",
        _d(4, DEZ),
        "tela",
        "Tela Acessos e mudanças",
        "Quantos acessos cada aplicação teve e as mudanças que entraram na produção, sem dizer quem entrou.",
        "Técnica › Acessos e mudanças.",
        ("Abra Acessos e mudanças.", "Escolha o período no topo.", "Os cartões contam os acessos; a lista mostra as mudanças."),
        "/acessos",
        "A tela Acessos e mudanças.",
    ),
    _n(
        "versoes-e-publicacoes",
        _d(4, DEZ),
        "tela",
        "Tela Versões e publicações no desenho novo",
        "A versão de cada aplicação em cada ambiente, o que espera para subir e de onde vêm os dados.",
        "Técnica › Versões e publicações.",
        ("Abra Versões e publicações.", "Veja a versão de cada ambiente e o que espera para a produção.", "Clique num dia das colunas do mês para filtrar."),
        "/versoes",
        "A tela Versões e publicações.",
    ),
    # 04/12, #61 e #63.
    _n(
        "conectores-de-ia",
        _d(4, DEZ),
        "tela",
        "Tela Conectores de IA",
        "Como ligar o Claude ao Visor, as ferramentas que ele pode usar e quem chamou cada uma.",
        "Técnica › Conectores de IA.",
        (
            "Abra Conectores de IA.",
            "Siga o passo a passo para ligar o Claude com a sua conta.",
            "No Claude, pergunte sobre o Visor: ele responde com os dados e com gráficos.",
        ),
        "/conectores",
        "A tela Conectores de IA.",
    ),
    # 03/12, #59.
    _n(
        "skills",
        _d(3, DEZ),
        "tela",
        "Tela Skills",
        "As skills que a equipe usa com o Claude, por grupo, tipo e situação.",
        "Técnica › Skills.",
        ("Abra Skills.", "Filtre por grupo, tipo ou situação.", "Clique numa skill para ver o detalhe."),
        "/skills",
        "A tela Skills.",
    ),
    # 03/12, #56.
    _n(
        "credenciais-e-prazos",
        _d(3, DEZ),
        "tela",
        "Tela Credenciais e prazos no desenho novo",
        "A validade da credencial do Verde em cada ambiente, as renovações e quando e por onde a equipe é avisada.",
        "Técnica › Credenciais e prazos.",
        ("Abra Credenciais e prazos.", "Veja quantos dias faltam em cada ambiente.", "Clique num dia do gráfico para filtrar as renovações."),
        "/credencial",
        "A tela Credenciais e prazos.",
    ),
    # 03/12, #55.
    _n(
        "sistema-e-historico-dos-fluxos",
        _d(3, DEZ),
        "tela",
        "Telas Sistema e Histórico dos fluxos",
        "Sistema mostra se os serviços estão de pé, a memória, o processador e a segurança; o Histórico dos fluxos mostra os fluxos dia a dia.",
        "Técnica › Sistema; e, em Fluxos, a aba Histórico.",
        ("Abra Sistema e escolha o período: 1 hora, 24 horas, 7 ou 14 dias ou um mês.", "Em Fluxos, clique na aba Histórico."),
        "/sistema",
        "A tela Sistema.",
    ),
    # 02/12, #52.
    _n(
        "fluxos",
        _d(2, DEZ),
        "tela",
        "Tela Fluxos e a entrada fixa no menu",
        "Fluxos mostra por onde as conversas passam e onde param. O menu ganhou o item fixo Todas as aplicações, para voltar à entrada.",
        "Técnica › Fluxos; e, no topo do menu, Todas as aplicações.",
        ("Abra Fluxos.", "Escolha o período no topo.", "Para voltar à entrada de qualquer tela, clique em Todas as aplicações no menu."),
        "/fluxos",
        "A tela Fluxos.",
    ),
    # 01/12, #50.
    _n(
        "voltar-a-entrada",
        _d(1, DEZ),
        "mudanca",
        "Volta à tela de entrada de qualquer tela",
        "A marca VISOR no topo do menu (e Visor Maria, no celular) volta para a tela de entrada.",
        "No topo do menu, a marca VISOR.",
        ("Clique na marca VISOR.", "Você volta para Todas as aplicações."),
        "/",
    ),
    # 01/12, #43.
    _n(
        "busca-e-conectar",
        _d(1, DEZ),
        "botao",
        "Busca e Conectar aplicação na tela de entrada",
        "A tela de entrada ganhou a busca de aplicações e o botão Conectar aplicação, lado a lado.",
        "Todas as aplicações, no topo.",
        ("Digite o nome de uma aplicação na busca.", "Para trazer uma aplicação nova para o Visor, clique em Conectar aplicação."),
        "/",
        "A tela de entrada, Todas as aplicações.",
    ),
    # 01/12, #42.
    _n(
        "telas-das-outras-aplicacoes",
        _d(1, DEZ),
        "tela",
        "A tela de cada aplicação",
        "Email NUDECON, Autoriza Maria e Painéis Analíticos ganharam a tela delas, no mesmo desenho da Maria.",
        "Todas as aplicações, clique no cartão da aplicação.",
        ("Na tela de entrada, clique no cartão de uma aplicação.", "A tela mostra o que está funcionando, o que ela usa na AWS e quanto custa."),
        "/gestao/maria",
        "A tela de uma aplicação na Gestão.",
        aplicacao=TODAS_AS_APLICACOES,
    ),
    # 01/12, #40, #47 e #48.
    _n(
        "resultados-e-desempenho",
        _d(1, DEZ),
        "tela",
        "Telas Resultados e Desempenho do atendimento",
        "Resultados mostra como as conversas terminam; Desempenho do atendimento, quanto tempo a Maria leva e onde demora.",
        "Gestão › Resultados e Gestão › Desempenho do atendimento.",
        ("Abra Resultados ou Desempenho do atendimento.", "Escolha o período no topo.", "Passe o mouse num gráfico para ver o número de cada dia."),
        "/resultados",
        "A tela Resultados.",
    ),
    # 30/11 e 01/12, #39 e #49.
    _n(
        "custos",
        _d(1, DEZ),
        "tela",
        "Tela Custos",
        "Quanto a conta da AWS gasta, em quê e para qual aplicação, mês a mês, e se cabe no orçamento.",
        "Gestão › Custos.",
        ("Abra Custos.", "Escolha o mês no topo.", "Clique num serviço ou numa aplicação para filtrar os gráficos."),
        "/custos",
        "A tela Custos.",
    ),
    # ── Novembro ──
    # 30/11, #36 e #44.
    _n(
        "visao-geral-e-por-aplicacao",
        _d(30, NOV),
        "tela",
        "Telas Visão geral e Por aplicação",
        "Visão geral resume o mês de todas as aplicações; Por aplicação compara as aplicações dia a dia, no calendário.",
        "Gestão › Visão geral e Gestão › Por aplicação.",
        ("Abra Visão geral para o resumo.", "Abra Por aplicação e clique num dia do calendário."),
        "/visao-geral",
        "A tela Visão geral.",
    ),
    # 30/11, #31 e #35.
    _n(
        "layout-novo",
        _d(30, NOV),
        "mudanca",
        "Layout novo: menu com Gestão e Técnica",
        "O Visor ganhou o desenho novo: o menu se divide em Gestão e Técnica, com a paleta da Defensoria e a tela de entrada com todas as aplicações.",
        "No menu, os botões Gestão e Técnica.",
        ("Clique em Gestão para as telas de acompanhamento.", "Clique em Técnica para as telas de quem cuida do sistema."),
        "/",
        "O menu do Visor com os botões Gestão e Técnica.",
    ),
    # 24/11, #28 e #29.
    _n(
        "login-google",
        _d(24, NOV),
        "mudanca",
        "Entrar com a conta Google",
        "O Visor passou a pedir login com a conta Google, só para os emails da lista da equipe.",
        "Ao abrir o endereço do Visor.",
        ("Clique em Entrar com o Google.", "Use o email que está na lista da equipe; outro email não entra."),
        "/",
    ),
    # 23/11, #1, #18 e #20.
    _n(
        "visor-no-ar",
        _d(23, NOV),
        "tela",
        "O Visor no ar, com a tela Credencial",
        "A primeira versão do Visor na produção: as telas de acompanhamento da Maria e a validade da credencial do Verde, com as renovações.",
        "No endereço do Visor.",
        ("Entre no Visor.", "Use o menu para escolher a tela."),
        "/",
    ),
)
