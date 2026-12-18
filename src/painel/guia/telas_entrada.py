"""O guia das telas de entrada: Todas as aplicações, Notificações (novidades do Visor), Conectar aplicação e a tela de uma aplicação na Gestão; e o uso comum a todas as telas."""

from __future__ import annotations

from painel.guia.modelo import Pergunta, Quadro, Tarefa, Tela, Termo

# ── O uso comum a todas as telas ─────────────────────────────────────────────

COMO_NAVEGAR: tuple[Tarefa, ...] = (
    Tarefa(
        "Entrar no Visor",
        (
            "Abra o endereço do Visor no navegador.",
            'Clique em "Entrar com o Google" e escolha a sua conta Google.',
            'Só entra quem está na lista de acesso da equipe da Maria. Quem não está vê a tela "Sem acesso" e pode pedir à equipe para incluir o email.',
            "O login vale por 8 horas. Depois disso, o Visor pede para entrar de novo.",
            "Para sair, clique no círculo do perfil, no alto da tela, à direita, e em Sair.",
        ),
    ),
    Tarefa(
        "Voltar à tela de entrada",
        (
            'No menu, clique em "Todas as aplicações", logo abaixo da marca VISOR.',
            "A marca VISOR, no alto do menu, leva ao mesmo lugar.",
            'No celular, toque em "Visor Maria", no topo da tela.',
        ),
    ),
    Tarefa(
        "Trocar entre as visões Gestão e Técnica",
        (
            "No menu, logo abaixo de Todas as aplicações, há dois botões: Gestão e Técnica.",
            "Gestão mostra como a Maria está atendendo e quanto custa: Visão geral, Por aplicação, Resultados, Desempenho do atendimento e Custos.",
            "Técnica mostra onde a equipe acha e corrige problemas: Fluxos, Sistema, Credenciais e prazos, Observatório da IA, Skills, Conectores de IA, QA e Versões e publicações.",
            'Itens com a etiqueta "em breve" ainda não têm tela e não abrem.',
            "Ao abrir uma tela, o menu mostra sozinho a visão em que ela fica. A última visão escolhida fica guardada no navegador.",
        ),
    ),
    Tarefa(
        "Escolher o período",
        (
            "Nas telas que têm o filtro PERÍODO, ele fica no alto, à direita do nome da tela.",
            "Escolha Hoje, 7 dias, 15 dias ou 30 dias. Cada um termina hoje.",
            'Para um mês, clique em "Mês inteiro", escolha o ano e o mês na grade, ou clique em "Este mês". Vai até 12 meses para trás.',
            'Algumas telas têm também "Data específica": uma lista de dias, até um ano para trás.',
            "Embaixo do filtro, a tela escreve o trecho que está mostrando, com a hora de agora quando o período termina hoje.",
            "Os quadros que leem os registros da Maria só alcançam os últimos 30 dias. Um período mais antigo aparece sem esses números.",
        ),
    ),
    Tarefa(
        "Filtrar a tela por um dia (o filtro de dia)",
        (
            "Nos gráficos por dia, clique na barra ou no ponto de um dia.",
            "Os quadros ligados ao gráfico passam a mostrar só aquele dia. O dia escolhido ganha contorno dourado e uma faixa clara; nada some do gráfico.",
            'No topo da tela aparece uma faixa: "Filtrado em" e o dia, o que mudou e, em cinza, o que continua sendo de agora (como a validade da credencial).',
            "Alguns gráficos também filtram por hora ou por categoria, como o resultado do Verde, pela barra ou pela legenda.",
            'Para tirar o filtro, clique de novo no mesmo ponto ou no botão "Tirar o filtro" da faixa.',
            "O filtro de dia só aceita os últimos 30 dias.",
        ),
    ),
    Tarefa(
        'Ler o "De onde vem cada número"',
        (
            'No pé de cada tela, clique em "De onde vem cada número".',
            "Abre a lista das fontes que a tela usa: o nome, o nome técnico para conferir na AWS ou no GitHub, o atraso de cada fonte e a hora da leitura.",
            'Ao lado de muitos números há também uma linha curta com a fonte e a hora da leitura, como "logs de produção, lido às" e a hora.',
            "Use a lista quando um número parecer estranho: ela diz de onde ele saiu e quão atrasado pode estar.",
        ),
    ),
    Tarefa(
        "Entender o cinza",
        (
            '"[n]" em cinza no lugar de um número quer dizer que o Visor ainda não lê esse dado. Não é zero.',
            '"Não deu para ler agora", com o motivo, quer dizer que a fonte não respondeu nesta leitura. A próxima volta do relógio tenta de novo.',
            'Uma frase em cinza, como "Nenhuma conversa", quer dizer que a leitura deu certo e não achou nada.',
            'Botão ou item do menu apagado, com "em breve", é tela ou ação que ainda não foi feita.',
        ),
    ),
    Tarefa(
        "Usar no celular",
        (
            "Em tela estreita (abaixo de 900 pixels, como no celular), o menu lateral some.",
            'Toque em "Menu", no topo, para abrir. Toque no fundo escuro, aperte Esc ou troque de tela para fechar.',
            "O filtro de período desce para baixo do nome da tela.",
            "Tabelas largas rolam para o lado. Os gráficos acompanham a largura da tela.",
        ),
    ),
)

GERAL: tuple[Pergunta, ...] = (
    Pergunta(
        "O que é o Visor?",
        "É o painel onde a equipe da Diretoria de Gestão de Dados (DGD) da Defensoria acompanha as suas aplicações: se estão no ar, os avisos, os prazos que vencem e quanto custam. A Maria é a única aplicação conectada por inteiro; as outras aparecem no cadastro e, algumas, pelas métricas da conta.",
    ),
    Pergunta(
        "O que é a Maria?",
        "É a assistente da Defensoria no WhatsApp. Atende quem procura notícia de uma pessoa presa, de uma vítima de violência doméstica ou de um problema com plano de saúde. Quando não consegue concluir, a conversa vai para o atendimento humano.",
    ),
    Pergunta(
        "De quanto em quanto tempo os números se atualizam?",
        'A tela aberta se refaz sozinha a cada minuto. Cada fonte tem o seu atraso: os registros da Maria chegam em segundos, as métricas da AWS em cerca de 1 minuto, o gasto da conta em cerca de 1 dia. O "De onde vem cada número" mostra o atraso e a hora da leitura. Ao trocar de tela, pode aparecer primeiro uma leitura um pouco mais antiga, com a hora ao lado, enquanto a nova é lida.',
    ),
    Pergunta(
        "Por que algo está em cinza?",
        '"[n]" em cinza é um número que o Visor ainda não lê, e não zero. "Não deu para ler agora" é uma fonte que não respondeu nesta leitura. "Em breve" é tela ou ação que ainda não existe. A tela diz o que falta, sem inventar número.',
    ),
    Pergunta(
        "O Visor mostra as conversas das pessoas?",
        "Não. O Visor só mostra números somados: quantas conversas, quantas foram para o atendimento humano, quanto tempo levou. Nenhuma tela traz o texto de uma conversa, o nome, o telefone ou o documento de quem procurou a Defensoria (é a regra 4 do Visor: nunca identificar a conversa).",
    ),
    Pergunta(
        "Quem pode ver o quê?",
        "Quem está na lista de acesso entra com a conta Google e vê todas as telas. Gestão e Técnica, no menu, só organizam as telas. Há também uma lista da Técnica: quem está nela usa todas as ferramentas do conector de IA e pode ligar e desligar ferramentas na tela Conectores de IA; o resto da lista tem o papel Gestão. Tirar um email da lista fecha o Visor para aquela pessoa em até um minuto.",
    ),
    Pergunta(
        "Por que um número de uma tela não bate com o de outra?",
        'Quase sempre é o período, o ambiente ou a fonte. Uma tela pode mostrar hoje e a outra 30 dias; uma, a produção, e a outra, o release; uma conta a conta inteira da AWS, e a outra, só a Maria. Confira o período no topo, o ambiente escolhido e o "De onde vem cada número" das duas.',
    ),
    Pergunta(
        'O que quer dizer a faixa "Dados simulados" ou "Sem acesso à AWS"?',
        '"Dados simulados" aparece quando o Visor roda com números de mentira, só para conferir o desenho: nenhum número é medido. "Sem acesso à AWS" aparece quando a máquina não tem permissão para ler a AWS: os números do CloudWatch somem e ficam só os do GitHub. No Visor publicado, nenhuma das duas deve aparecer.',
    ),
)

# ── As telas ─────────────────────────────────────────────────────────────────

TODAS = Tela(
    chave="/",
    nome="Todas as aplicações",
    onde_fica='É a tela que abre ao entrar. No menu, o item "Todas as aplicações", logo abaixo da marca VISOR; a marca VISOR também leva a ela.',
    em_uma_frase="A entrada do Visor: a saúde, os avisos, os prazos e o custo das aplicações da DGD, num lugar só.",
    para_quem="Para todo mundo da equipe e da gestão, como primeira olhada do dia: decidir se há algo pedindo atenção e para qual tela ir.",
    quando_usar="Ao abrir o Visor; para saber, em segundos, se há aviso ativo, credencial perto de vencer ou dia em que o Verde recusou consultas.",
    quadros=(
        Quadro(
            "Procurar aplicação e Conectar aplicação",
            'No alto, à direita do nome: a caixa "Procurar aplicação" e o botão "Conectar aplicação".',
            'A busca procura pelo nome e pela descrição nos cartões de "Aplicações da DGD"; o cartão da Maria e a tabela de cobertura não mudam. O botão abre a tela Conectar aplicação.',
            "A busca roda no próprio Visor, sobre o cadastro escrito no código (lista OUTRAS), sem consultar a AWS.",
            'dcc.Input todas-busca com debounce; entra no callback escolher, que guarda Escolha.busca no dcc.Store todas-escolha. _cartoes filtra por busca em nome e descricao; o link do cartão "Conectar aplicação" some quando há busca ou filtro.',
        ),
        Quadro(
            "Conectadas ao Visor",
            "Quantas aplicações do cadastro já estão conectadas ao Visor, de quantas existem, com um segmento por aplicação.",
            'Pelo cadastro atual, só a Maria está conectada. A nota "cadastro do Visor" lembra que esse número vem do cadastro, e não de uma medição.',
            "Não vem de nenhuma fonte externa: é a contagem do cadastro do Visor, escrito em pages/todas.py.",
            'CONECTADAS conta as aplicações de COBERTURA com algum aspecto diferente de "nao"; o total é len(COBERTURA), a Maria mais as 7 de OUTRAS.',
        ),
        Quadro(
            "Avisos ativos",
            "Quantos alarmes do Visor estão disparados agora.",
            'Zero, em verde, é o bom. Qualquer número aparece em vermelho e pede para abrir Notificações. "Nenhum alarme lido" quer dizer que não há alarme criado para ler, e não que está tudo bem.',
            "Dos alarmes do CloudWatch com o prefixo visor-maria- (DescribeAlarms), em São Paulo; atraso de cerca de 1 minuto.",
            "fonte.alarmes(); conta os de EstadoDoAlarme.DISPARADO. Conta só alarmes.",
        ),
        Quadro(
            "Vencem em 30 dias",
            "Quantas credenciais do Verde vencem nos próximos 30 dias, e a data da primeira.",
            'Zero, em verde, é o bom. Um número em amarelo pede atenção: a rotina diária deve renovar a credencial antes do prazo, e a tela Credenciais e prazos mostra se renovou. "Nenhuma conferência da credencial" quer dizer que a validade não foi lida.',
            "Da validade da credencial de produção e do release, lida no log da conferência diária no GitHub (verificar-token-verde.yml) e no log do renovador do Visor; atraso de até 1 dia.",
            "_vencem: credenciais em Estado.OK com valida_ate <= agora + 30 dias, nos dois ambientes. Janela de 30 dias aqui; o alerta de credencial (painel/alertas.py) só abre com 14 dias (DIAS_DO_PRIMEIRO_AVISO).",
        ),
        Quadro(
            "Custo da IA no mês",
            "Quanto a inteligência artificial custou no mês corrente, em dólar.",
            'É só a IA da conta inteira da AWS, inclusive os testes da equipe. O resto da conta (bancos, servidores, rede) não entra aqui: a legenda diz "a conta inteira espera a leitura da fatura".',
            "Da medição de tokens do Bedrock (o serviço de IA da AWS), dia a dia, na Virgínia e em São Paulo, vezes o preço de tabela de cada modelo.",
            "fonte.gasto_do_mes(mês corrente) somado por precos.total (todos os modelos). Decisão de 30/11: a IA é o que o Visor mede; a fatura inteira espera a permissão do Cost Explorer (README, Permissões, item 3).",
        ),
        Quadro(
            "Maria",
            'O cartão verde da única aplicação conectada: a situação dos avisos, as etiquetas (LangGraph, AWS Virgínia e São Paulo, Nível 5 de 5), três números e o botão "Abrir a Maria".',
            '"Sem aviso agora", em verde, é o bom; "avisos ativos", em vermelho, pede atenção. Os números são "Conversas hoje", "Consultas ao Verde aceitas hoje" (quanto mais perto de 100%, melhor) e "Credencial do Verde vale até" (se passou, aparece "vencida" em vermelho).',
            "Conversas e Verde vêm dos registros de produção da Maria no CloudWatch (eventos atendimento_criado e verde_chamada, desde 0h); a validade, da conferência diária da credencial de produção; a situação, dos alarmes do CloudWatch.",
            'fonte.resumo_do_dia(PRODUCAO, dia): comecaram e aceitas/consultas. A credencial é sempre a de produção. "Abrir a Maria" leva a /gestao/maria. Com um dia escolhido, os rótulos trocam "hoje" pela data.',
        ),
        Quadro(
            "conversas por dia, produção, últimos 30 dias",
            "Dentro do cartão da Maria: uma curva dourada com as conversas que começaram em cada um dos últimos 30 dias, na produção.",
            "Os dias com fundo vermelho são os dias em que o Verde recusou consultas da Maria; vale abrir Credenciais e prazos. Clique num dia para filtrar o cartão.",
            "Das conversas por dia nos registros de produção (evento atendimento_criado, 30 dias); o vermelho, das recusas do Verde por dia no mês corrente e no anterior (evento verde_chamada).",
            "atendimentos_por_dia(PRODUCAO), últimos DIAS_DO_GRAFICO = 30; verde_do_mes do mês corrente e do anterior (_meses), vrect nos dias com recusadas > 0. O gráfico usa filtro_de_dia.grafico; ao abrir, layout() prepara por trás o resumo_do_dia dos 30 dias, para o clique não esperar.",
        ),
        Quadro(
            "Aplicações da DGD",
            'Os cartões das outras aplicações da DGD, cada um com o selo, a descrição, as tecnologias e o nível de conexão, e por último o cartão "Conectar aplicação".',
            'Os selos dizem "Em breve" ou "Não conectada"; a aplicação em breve aparece apagada. Clicar num cartão não abre a aplicação: filtra a tela por ela e marca a linha dela na cobertura. Clicar de novo tira o filtro.',
            'Não há leitura: é o cadastro do Visor, escrito no código. A nota "cadastro do Visor" no pé diz isso.',
            'OUTRAS (4 aplicações) e SELOS em pages/todas.py; o grupo vira a classe todas-app-<grupo>. O nível de conexão do cartão é _cobertos(nome), os aspectos "ok" em COBERTURA, desenhado em 5 pontos.',
        ),
        Quadro(
            "Aba Todas, Em breve e Não conectadas",
            'As três abas no topo de "Aplicações da DGD", cada uma com quantos cartões tem.',
            "Escolha uma aba para ver só as aplicações daquele grupo. A aba não mexe nos outros filtros.",
            "Contagem do cadastro do Visor (o campo grupo de cada aplicação).",
            'Botões {"tipo": "todas-grupo"}; proxima troca Escolha.grupo e mantém app, aspecto e busca.',
        ),
        Quadro(
            "Cobertura do monitoramento",
            "Uma tabela com o que o Visor já acompanha em cada aplicação: No ar, Erros, Tempo de resposta, Implantações, Credenciais, Custo e Segurança, e o total.",
            'A marca cheia é "monitorado", a metade é "parcial" e a vazia é "não conectado". Na Maria, custo e segurança são parciais: os recursos ainda não têm a etiqueta da aplicação, e faltam duas permissões. Clique no nome de uma coluna, de uma linha ou numa célula para filtrar.',
            "Cadastro do Visor, escrito no código (COBERTURA), e não medição.",
            'COBERTURA: Maria com 5 "ok" e 2 "parcial"; as outras, todas "nao". Clique na coluna: Escolha.aspecto; na linha: Escolha.app; na célula: os dois juntos (a mesma célula de novo tira os dois). Com filtro, aparece uma nota com quem tem o aspecto.',
        ),
        Quadro(
            "De onde vem cada número",
            "No pé da tela, a lista das fontes usadas, com o nome técnico, o atraso e a hora da leitura.",
            "Abra quando um número parecer estranho, para ver de onde veio e quão atrasado pode estar.",
            "Alarmes do CloudWatch, conferência da credencial no GitHub, registros de produção da Maria no CloudWatch Logs e a medição do Bedrock.",
            "lista_de_fontes(dados.todas()): alarmes, credencial dos dois ambientes, resumo_do_dia, atendimentos_por_dia, verde_do_mes (dois meses) e gasto_do_mes.",
        ),
    ),
    tarefas=(
        Tarefa(
            "Ver um dia no cartão da Maria",
            (
                'No gráfico "conversas por dia", clique no dia.',
                'Os números do cartão passam a ser daquele dia ("Conversas em" e a data, "Consultas ao Verde aceitas em" e a data).',
                "A faixa no topo diz o dia escolhido. Os avisos, o que vence e a credencial continuam sendo de agora.",
                'Para voltar a hoje, clique de novo no mesmo dia ou em "Tirar o filtro".',
            ),
        ),
        Tarefa(
            "Ver o que o Visor acompanha de um aspecto",
            (
                'Na tabela "Cobertura do monitoramento", clique no nome da coluna, como Custo.',
                "A coluna fica marcada, e a nota embaixo diz quais aplicações têm esse aspecto acompanhado.",
                'Em cima, aparece o filtro "Aspecto" com um x. Clique no x, de novo na coluna ou em "Limpar" para tirar.',
            ),
        ),
        Tarefa(
            "Achar uma aplicação",
            (
                'Escreva parte do nome ou da descrição em "Procurar aplicação".',
                'Os cartões de "Aplicações da DGD" mostram só as que combinam.',
                "Apague o texto da busca para ver todas de novo.",
            ),
        ),
        Tarefa(
            "Abrir a Maria em detalhe",
            (
                'No cartão verde da Maria, clique em "Abrir a Maria".',
                "Abre a tela da Maria na Gestão, com as conversas do período, o que está funcionando, os alertas, os recursos na AWS e o custo.",
            ),
        ),
    ),
    perguntas=(
        Pergunta(
            "O que é bom nesta tela?",
            'Avisos ativos em zero, nada vencendo em 30 dias, "Sem aviso agora" no cartão da Maria, consultas ao Verde aceitas perto de 100% e nenhum dia vermelho recente no gráfico.',
        ),
        Pergunta(
            "Por que Avisos ativos não bate com o número do sino, no alto da tela?",
            "Avisos ativos conta só os alarmes do Visor que estão disparados. O número do sino conta outra coisa: as novidades do Visor que você ainda não abriu.",
        ),
        Pergunta(
            "Por que esta tela diz que uma credencial vence em 30 dias, e o grupo do Telegram não avisou?",
            "Aqui a conta olha 30 dias à frente. O aviso da credencial só sai quando faltam 14 dias ou menos. A rotina diária renova a credencial quando faltam 7 dias.",
        ),
        Pergunta(
            "Por que o custo da IA aqui é diferente do custo na tela da Maria?",
            "Aqui entra a IA da conta inteira da AWS, inclusive os testes da equipe. Na tela da Maria, entram só os modelos que a Maria usa.",
        ),
        Pergunta(
            "Por que só a Maria tem números?",
            "Ela é a única aplicação conectada ao Visor. As outras estão no cadastro; a tela Conectar aplicação explica como cada uma entra.",
        ),
        Pergunta(
            "O que são os dias vermelhos no gráfico?",
            "São os dias em que o Verde, o sistema da Defensoria que a Maria consulta, recusou consultas. Nesses dias, as conversas sobre pessoa presa podem ter ido para o atendimento humano.",
        ),
    ),
    termos=(
        "aplicacao_da_dgd",
        "cadastro_do_visor",
        "cobertura_do_monitoramento",
        "nivel_de_conexao",
        "conversa",
        "verde",
        "credencial_do_verde",
        "alarme",
        "alerta",
        "producao",
        "release",
        "sao_paulo_e_virginia",
        "filtro_de_dia",
        "bedrock",
        "token_de_ia",
        "cost_explorer",
        "etiqueta_aplicacao",
        "cinza_sem_leitura",
        "de_onde_vem_cada_numero",
    ),
    cuidados=(
        'O cadastro das aplicações, a cobertura e o nível de conexão são escritos no código do Visor, e não medidos. A nota "cadastro do Visor" marca esses quadros.',
        "O custo é só o da inteligência artificial. O gasto inteiro da conta (bancos, servidores, rede) não aparece aqui.",
        "O filtro de dia muda só as conversas e o Verde do cartão da Maria. Avisos, prazos e a credencial são sempre de agora.",
        "O gráfico e os números da Maria são da produção. O release não aparece nesta tela.",
        "Clicar num cartão de outra aplicação filtra a tela; não abre tela nenhuma, porque essas aplicações ainda não estão conectadas.",
    ),
    codigo=(
        'pages/todas.py (path "/", order -1). ler() dispara em paralelo (dados/telas.ler_ja): alarmes, credencial dos dois ambientes, '
        "resumo_do_dia(PRODUCAO, dia), atendimentos_por_dia(PRODUCAO), verde_do_mes do mês corrente e do anterior, gasto_do_mes. "
        'Filtro de dia: componentes/filtro_de_dia.py, tela "todas", com FILTRADO e DE_AGORA registrados; ?dia=AAAA-MM-DD abre já filtrado. '
        "Filtros de aplicação, aspecto, grupo e busca: NamedTuple Escolha no dcc.Store todas-escolha, callbacks escolher/proxima e mostrar_as_outras. "
        "Cadastro estático: OUTRAS, COBERTURA, ASPECTOS. Atualiza a cada minuto pelo dcc.Interval relogio (app.py, ATUALIZACAO_MS = 60000)."
    ),
    apelidos=("entrada", "tela inicial", "início", "home", "todas", "Main"),
)

NOTIFICACOES = Tela(
    chave="/notificacoes",
    nome="Notificações",
    onde_fica="No alto da tela, à direita, o sino, com o número em vermelho das novidades que você ainda não abriu. O clique abre o quadro com as últimas novidades: o título Notificações abre esta tela, e Ver todas abre a mesma tela com a lista completa. Abre sem trocar a visão do menu.",
    em_uma_frase="As novidades do próprio Visor: telas novas, botões novos e mudanças, cada uma com o passo a passo e a foto.",
    para_quem="Para toda a equipe que usa o Visor, da gestão à técnica.",
    quando_usar="Quando o sino, no alto da tela, mostrar um número em vermelho: é novidade que você ainda não leu.",
    quadros=(
        Quadro(
            "O sino",
            "Um quadro que abre ao clicar no sino, no alto da tela: quantas novidades faltam ler, até as 20 mais novas, numa lista que rola (a não lida com um ponto verde e o título em negrito; a lida, com o ponto cinza e o fundo cinza claro) e, no fim, Ver todas.",
            "Clique numa novidade para abrir nesta tela, já marcada como lida: o número do sino diminui. Ver todas abre esta tela, com todas as novidades. O quadro fecha ao clicar fora dele ou com o Esc.",
            "As mesmas novidades e as mesmas marcas desta tela: o que você leu num lugar aparece lido no outro.",
            "topo_da_tela em componentes/menu.py; lista_do_sino, resumo_do_sino e contar_no_sino em pages/notificacoes.py (topo-sino-lista e topo-sino-resumo); o endereço /notificacoes/<chave> (layout_da_novidade) abre e marca a novidade (abrir_pelo_endereco); o antigo ?n=<chave> ainda vale. Fecha pelo navegador.py.",
        ),
        Quadro(
            "Filtros, abas e busca",
            "O que aparece. No alto, à direita, o filtro de mês e o de tipo (Telas novas, Botões novos, Mudanças, com quantas há de cada). Embaixo do título, as abas Todas, Não lidas, Lidas e Salvas, cada uma com o número, e a busca. No topo da lista, quantas novidades aparecem e Marcar todas como lidas.",
            "A busca procura no título, no texto e no passo a passo, sem depender de acento nem de maiúscula. Os filtros e a busca valem juntos, e os números das abas acompanham. Sem resultado, a tela oferece Limpar busca e filtros.",
            "Lista escrita no código a cada mudança do Visor, desde novembro de 2026, com a foto tirada com dados simulados. Abre com todos os meses, a mais nova primeiro.",
            "layout, linhas_da_lista, contagens, seletor_da_situacao, opcoes_do_tipo e proximo_filtro em pages/notificacoes.py; o filtro fica no store nov-filtro e a busca é o campo nov-busca.",
        ),
        Quadro(
            "Exibir: como ver",
            "O botão Exibir, ao lado da busca, abre o menu de visualização, como no Outlook: Painel de leitura (à direita, embaixo ou desligado), Densidade (confortável ou compacta), Agrupar por (data, tipo, aplicação ou nenhum), Ordenar por (data, título, tipo ou aplicação), Mostrar (resumo, colunas Tipo e Aplicação, bolinha de não lida) e Restaurar padrão.",
            "Tudo muda na hora, sem recarregar. À direita, a lista vem em cartões e a leitura ao lado; embaixo, a lista vem em tabela e a leitura embaixo dela; desligado, só a tabela, com páginas, e a novidade abre numa página só dela, com ← Voltar para a lista; o endereço dessa página (/notificacoes/…) pode ser compartilhado. Clique de novo num campo de Ordenar por para inverter. Atalhos: ↑ e ↓ trocam de novidade, E marca como lida ou não lida, S salva.",
            "O padrão é painel à direita, confortável, agrupado por data, mais recentes primeiro. O que você escolher fica guardado no seu navegador.",
            "Exibir, proximo_exibir, opcoes_do_exibir, corpo, montar_lista, montar_tabela e layout_da_novidade (a página /notificacoes/<chave>) em pages/notificacoes.py; as escolhas ficam no store nov-exibir (storage_type local).",
        ),
        Quadro(
            "A lista",
            "As novidades que cabem nos filtros, agrupadas (por padrão, por data: Hoje, Ontem, Últimos 7 dias e depois cada mês). Cada uma mostra o tipo, o título, o resumo e a data; em tabela, também a aplicação e o menu ⋯.",
            "A não lida tem um ponto verde e o título em negrito; a lida, o ponto cinza e o fundo cinza claro; a salva, uma estrela. Clique numa para ler: ela fica como lida, e o número do sino diminui. O ⋯, no fim da linha em tabela, abre, marca como lida ou não lida, salva e leva à tela de que ela fala.",
            "As mesmas novidades e as mesmas marcas do sino.",
            "montar_lista (cartões) e montar_tabela (tabela) em pages/notificacoes.py; a novidade aberta fica no store notif-escolha.",
        ),
        Quadro(
            "Detalhe da novidade",
            "No painel de leitura (ao lado da lista, embaixo dela ou numa página própria, conforme o Exibir), a novidade aberta: o tipo e a data, o título, o que mudou, a foto, ONDE FICA, COMO USAR e, embaixo, o botão Ir para (com o nome da tela) e Próxima não lida. Em cima, Salvar para ler depois e Marcar como lida ou como não lida.",
            "Ir para leva à tela de que a novidade fala, para experimentar; a novidade sobre as próprias Notificações não tem esse botão. Próxima não lida abre a seguinte que você ainda não leu. Salve o que quiser rever depois: fica na aba Salvas até você tirar.",
            "Os textos e a foto vêm da lista de novidades; lido e salvo vêm das suas marcas, guardadas para você.",
            "painel/notificacoes.py guarda lido e salvo por pessoa: com o login ligado, um parâmetro do Parameter Store por pessoa (o nome leva um resumo do e-mail); sem login, na memória do servidor.",
        ),
        Quadro(
            "Grupo do Telegram: Monitoramento Maria CRC",
            "Embaixo da lista: uma frase dizendo que os alertas das aplicações chegam no grupo, e não nesta tela; três blocos (Avisos, Resumos e Comandos); a linha Como ler; e o botão Entrar no grupo do Telegram.",
            "Avisos chegam sozinhos: token do Verde, Verde fora do ar, conversa enviada ao atendimento humano por erro, publicação, infraestrutura, versão nova de fluxo e Terraform diferente da AWS. Resumos: todo dia às 9h e todo dia 1º às 10h. No grupo, /status, /hoje, /ontem e /mes respondem com uma imagem. Sem o link cadastrado, a tela pede o link à equipe técnica.",
            "O link fica fora do código, porque o repositório é público.",
            "_telegram(), AVISOS_DO_GRUPO, RESUMOS_DO_GRUPO e COMANDOS_DO_GRUPO em pages/notificacoes.py; notificacoes.link_do_telegram lê PAINEL_TELEGRAM_GRUPO ou, com o login ligado, o parâmetro /visor-maria/telegram-grupo. Só mostra link https.",
        ),
    ),
    tarefas=(
        Tarefa(
            "Ler uma novidade",
            (
                "Clique no sino, no alto da tela: abre o quadro com as últimas novidades.",
                "Clique na novidade. Se ela não estiver entre as últimas, clique em Ver todas e na aba Não lidas.",
                "Leia COMO USAR e clique em Ir para, com o nome da tela, para experimentar.",
                "Para seguir, clique em Próxima não lida.",
            ),
        ),
        Tarefa(
            "Achar uma novidade antiga",
            (
                "No sino, clique em Ver todas; ou abra Notificações.",
                "Escreva na busca uma palavra, como custos ou filtro: a tabela mostra só as que falam disso.",
                "Se quiser, escolha um mês em Todos os meses e o tipo em Todos os tipos.",
                "Em Exibir, em Ordenar por, clique em Data: a lista vai da mais antiga para a mais nova.",
            ),
        ),
        Tarefa(
            "Guardar uma novidade para depois",
            (
                "Abra a novidade.",
                'Clique em "☆ Salvar para ler depois".',
                "Ela aparece na aba Salvas. Para tirar, clique em ★ Salva ou, na tabela, em ⋯ e Tirar dos salvos.",
            ),
        ),
    ),
    perguntas=(
        Pergunta(
            "Onde vejo a explicação da tela que estou?",
            "No alto da tela, à direita, no botão ?: ele mostra para que a tela serve, como usar e o que tem em cada quadro, e o link para o Guia do Visor.",
        ),
        Pergunta(
            "Onde vejo com que conta entrei?",
            "No alto da tela, à direita, no círculo com a foto da sua conta Google: o clique mostra o seu nome, o seu email e o botão Sair.",
        ),
        Pergunta(
            "Li uma novidade em outro computador. Ela aparece como lida aqui?",
            "Sim. Lido e salvo ficam guardados para você, e não no navegador: valem em qualquer computador em que você entrar no Visor. Só o jeito de ver, em Exibir, fica no navegador.",
        ),
        Pergunta(
            "Como mudo o jeito de ver as novidades?",
            "Clique em Exibir, ao lado da busca: dá para pôr a leitura à direita, embaixo ou desligada, deixar a lista compacta, agrupar por data, tipo ou aplicação e mudar a ordem. A escolha fica guardada no seu navegador; Restaurar padrão volta ao começo.",
        ),
        Pergunta(
            "Onde ficaram os alertas de credencial, banco e alarmes?",
            "Chegam no grupo da equipe no Telegram, e o Visor mostra cada assunto na tela dele, como Credencial e Sistema. Desde 14/12, as Notificações falam só das novidades do Visor.",
        ),
        Pergunta(
            "Onde estão as novidades dos meses anteriores?",
            "Na própria tela: a lista tem todas, desde novembro, e o filtro de mês, no alto, à direita, deixa só as de um mês.",
        ),
    ),
    termos=("telegram",),
    cuidados=(
        "Lido e salvo valem por pessoa: uma pessoa não vê o que a outra leu ou salvou.",
        "As fotos das novidades usam dados simulados: os números delas não são os de hoje.",
    ),
    codigo=(
        "pages/notificacoes.py (path /notificacoes, a página única desde 18/12, issue #114; /notificacoes/todas e /alertas redirecionam para ela). "
        "As novidades vêm do banco do Visor (tabela visor.novidades, só as de status publicado; painel/novidades.py lê, painel/dados/banco.py conecta, painel/migracoes/ tem o esquema), fotos antigas em assets/novidades/. "
        "Stores: notif-escolha (a novidade aberta), nov-filtro (situação, tipo, mês e página), nov-exibir (o menu Exibir, no navegador), notif-marcou e notif-lido; a busca é o campo nov-busca. No menu, notificacoes-versao. "
        "contar_no_sino escreve o número de topo-sino-n e as últimas do quadro do sino a cada minuto e a cada marca. Os alertas das aplicações ficaram em painel/alertas.py, para o conector de IA."
    ),
    apelidos=("Notificações", "novidades", "sino", "alertas", "avisos"),
)

CONECTAR = Tela(
    chave="/conectar",
    nome="Conectar aplicação",
    onde_fica='Não fica no menu. Abre pelo botão "Conectar aplicação" no alto de Todas as aplicações, ou pelo último cartão de "Aplicações da DGD". A trilha no topo volta para Todas as aplicações.',
    em_uma_frase="Explica como uma aplicação nova entra no Visor: os níveis de conexão, os seis passos e o padrão mínimo de eventos.",
    para_quem="Para a equipe que cuida de outra aplicação da DGD e quer acompanhar essa aplicação no Visor, e para a gestão entender o que falta em cada uma.",
    quando_usar="Antes de pedir que uma aplicação nova apareça no Visor, ou para entender o nível de conexão mostrado nos cartões.",
    quadros=(
        Quadro(
            "Conectar uma aplicação nova",
            "O título e a explicação: toda aplicação entra do mesmo jeito, com um arquivo de cadastro no repositório dela, as fontes de dados que ela já tem e um padrão mínimo de eventos nos registros.",
            "A ideia é não refazer telas: as telas comuns servem a todas as aplicações.",
        ),
        Quadro(
            "Níveis de conexão",
            "Os cinco níveis, um por vez: Está no ar, Erros e tempo, Custo, Prazos e mudanças, Telas próprias.",
            "Cada aplicação sobe um nível por vez, e o nível aparece no cartão dela em Todas as aplicações. O primeiro é o Visor abrir o endereço dela a cada minuto; o último é ter telas só dela, como os Fluxos da Maria.",
            "Texto fixo, sem número medido.",
            "NIVEIS em pages/conectar.py.",
        ),
        Quadro(
            "Os passos",
            "Seis passos: Cadastro, Fontes de dados, Eventos no padrão, O que vence, Avisos e Telas próprias, se precisar.",
            "Os registros da aplicação nunca podem levar nome, telefone, documento ou texto de conversa: só o que se conta. Cada credencial, chave e certificado entra com o prazo e quem renova.",
            "Texto fixo. As fontes citadas: logs e métricas da AWS, ECS ou Lambda, custos, GitHub, a API ou o MCP da Nukk, ou só o endereço.",
            "PASSOS em pages/conectar.py.",
        ),
        Quadro(
            "visor.yaml",
            "Um exemplo do arquivo de cadastro, com o Email NUDECON: nome, para que serve, equipe, repositório, onde roda, ambientes, fontes, o que vence e quem recebe os avisos.",
            "Os campos entre colchetes são lugares a preencher, e não dados reais.",
            "Arquivo em YAML (texto com chave e valor) que ficaria no repositório da aplicação.",
            "EXEMPLO_DO_CADASTRO. Nenhum módulo do Visor lê visor.yaml hoje: o cadastro real das aplicações está em pages/todas.py (OUTRAS, COBERTURA) e painel/aplicacoes.py.",
        ),
        Quadro(
            "Campos mínimos de cada evento",
            "O formato de cada evento nos registros da aplicação: aplicação, ambiente, evento, resultado, duração e motivo.",
            "A Maria já usa evento e resultado: é o mesmo padrão para todas.",
            "Um evento é uma linha em JSON (texto estruturado) no log da aplicação, que o Visor conta com o Logs Insights.",
            "CAMPOS_DO_EVENTO: aplicacao, ambiente, evento, resultado, duracao_ms, motivo.",
        ),
        Quadro(
            "Como o Visor fica por dentro",
            "Três blocos: Conectores de fonte, Telas comuns e Módulos próprios.",
            "Um conector serve a várias aplicações. As telas comuns leem qualquer aplicação pelo cadastro. Fluxos e Credencial do Verde são o módulo da Maria; outra aplicação traz o dela.",
            "Texto fixo.",
            'POR_DENTRO em pages/conectar.py. Cita a tela Acessos, que no menu ainda está "em breve".',
        ),
    ),
    tarefas=(
        Tarefa(
            "Preparar uma aplicação para entrar no Visor",
            (
                'Leia "Os passos" e junte o cadastro: nome, para que serve, equipe, repositório, onde roda e ambientes.',
                "Liste as fontes de dados que a aplicação já tem.",
                'Combine com quem desenvolve a aplicação os "Campos mínimos de cada evento" nos registros, sem nenhum dado de pessoa.',
                "Liste o que vence (credenciais, chaves, certificados), com o prazo e quem renova.",
                "Diga quem recebe os avisos e por onde. Leve tudo à equipe do Visor.",
            ),
        ),
        Tarefa(
            "Entender o nível de um cartão",
            (
                'Em Todas as aplicações, veja o "Nível de conexão" no cartão da aplicação.',
                'Aqui, em "Níveis de conexão", leia o que cada nível acrescenta.',
            ),
        ),
    ),
    perguntas=(
        Pergunta(
            "Esta tela conecta a aplicação sozinha?",
            "Não. É uma explicação, sem botão de cadastro. A conexão é feita pela equipe do Visor, com as informações dos passos.",
        ),
        Pergunta(
            "Os dados do exemplo são reais?",
            "Não. O exemplo do Email NUDECON mostra o formato; os campos entre colchetes são lugares a preencher.",
        ),
        Pergunta(
            "Por que o evento não pode ter nome nem telefone?",
            "Porque o Visor só conta, e nunca identifica a pessoa nem a conversa. Os registros levam só o que se conta: o evento, o resultado, a duração e o motivo.",
        ),
        Pergunta(
            "A aplicação guarda o código no GitLab, e não no GitHub. Dá para conectar?",
            "Em parte. Os níveis que não dependem do repositório (Está no ar, Erros e tempo, Custo) funcionam igual. A parte do "
            "repositório (rotinas, versões e publicações) o Visor ainda só lê no GitHub. Para ler o GitLab, a equipe do Visor precisa "
            "de três coisas: o endereço do GitLab; saber se a máquina do Visor alcança esse endereço, porque o GitLab da instituição "
            "costuma ficar atrás de VPN; e uma chave só de leitura, que vence em até um ano e entra em Credenciais e prazos.",
        ),
        Pergunta(
            "Por que esta tela não está no menu?",
            "Porque ela é usada poucas vezes, quando uma aplicação nova vai entrar. Ela abre pelo botão Conectar aplicação, em Todas as aplicações.",
        ),
    ),
    termos=(
        "aplicacao_da_dgd",
        "nivel_de_conexao",
        "cadastro_do_visor",
        "log",
        "logs_insights",
        "conector",
        "mcp",
        "lambda",
        "ecs",
        "etiqueta_aplicacao",
        "regra_4",
        "gitlab",
    ),
    cuidados=(
        "A tela é só texto: não mostra nenhum número medido.",
        "O arquivo visor.yaml é o caminho combinado. Hoje o Visor ainda não lê esse arquivo: o cadastro das aplicações está escrito no próprio Visor.",
    ),
    codigo="pages/conectar.py (path /conectar, order -1), só texto fixo: NIVEIS, PASSOS, EXEMPLO_DO_CADASTRO, CAMPOS_DO_EVENTO e POR_DENTRO. Sem leitura nem callback.",
    apelidos=("conectar", "nova aplicação", "cadastrar aplicação"),
)

GESTAO_APLICACAO = Tela(
    chave="/gestao",
    nome="Página da aplicação",
    onde_fica='Na visão Gestão, em Visão geral, clique no botão de uma aplicação na fileira do topo ou em "Abrir" no cartão dela. Em Todas as aplicações, o botão "Abrir a Maria" abre a da Maria. O endereço é /gestao/ e o nome da aplicação.',
    em_uma_frase="A situação de uma aplicação: o que está funcionando, os alertas, o que ela usa na AWS e quanto custa.",
    para_quem="Para a gestão e a equipe que querem a foto de uma aplicação só, antes de ir às telas detalhadas.",
    quando_usar="Quando a Visão geral marca uma aplicação em atenção, ou para ver os números da Maria num período.",
    quadros=(
        Quadro(
            "Botões das aplicações",
            "No topo, o botão Todas e um botão por aplicação: Maria, Email NUDECON, Autoriza Maria e Painéis Analíticos, cada um com um ponto colorido.",
            "O ponto diz a situação: funcionando, atenção, só em parte ou sem leitura (passe o mouse para ver). Todas volta para a Visão geral.",
            "A situação vem das mesmas regras da Visão geral, pelas métricas da conta e pelos registros da Maria.",
            "aplicacoes.cartoes(dados) e ESTADOS; os links vão para /gestao/<chave>. Chave desconhecida abre a Maria (_chave).",
        ),
        Quadro(
            "PERÍODO",
            "O filtro de período, à direita do nome: Hoje, 7 dias, 15 dias, 30 dias e Mês inteiro. Aparece só na tela da Maria.",
            "Muda só os números principais da Maria. Nas outras aplicações, os números são sempre dos últimos 7 dias.",
            "Os números da Maria vêm dos registros de produção, que guardam 30 dias.",
            "filtro_de_periodo(app-periodo), começa em 30 dias; escondido quando chave != maria. periodo.montar.",
        ),
        Quadro(
            "Resumo",
            "Uma frase com o que a aplicação faz e como está agora.",
            "Na Maria, diz se está no ar em São Paulo e, se houver, o que pede atenção. Nas outras, diz o que dá para ver com o acesso atual.",
            "Montada com as checagens da aplicação (métricas da conta e registros).",
            "_resumo: O_QUE_FAZ mais a frase do Cartao; textos próprios para email, autoriza e paineis.",
        ),
        Quadro(
            "Números principais",
            'Quatro números. Na Maria: CONVERSAS, CONCLUÍDAS NA MARIA, ATENDIMENTO HUMANO e PARARAM NO MEIO. Nas outras, os números próprios de cada uma, com "[n]" onde ainda não há leitura.',
            "Na Maria, as três partes são em porcentagem das conversas que começaram no período: concluídas na Maria alto é o bom; atendimento humano e pararam no meio altos pedem atenção. No Email NUDECON, erros em zero é o bom.",
            "Maria: conversas por dia e destino de cada conversa nos registros de produção (eventos atendimento_criado, atendimento_finalizado e da triagem). Email: chamadas e erros da função Lambda em 7 dias, pelas métricas da conta.",
            "numeros_da_maria: conversas = soma de comecaram; concluídas = destino IA; humano = destino HUMANO; pararam = comecaram menos terminaram (mínimo 0). Por isso as três partes nem sempre somam 100%. Outras: NUMEROS_A_LER e fontes.DIAS_DAS_APLICACOES = 7.",
        ),
        Quadro(
            "O que está funcionando",
            "As checagens de cada parte da aplicação, nos últimos 7 dias, com um sinal de certo, alerta, erro ou sem leitura.",
            "Na Maria: a API no ar em São Paulo (produção e release), o banco das conversas e o Verde (consultas aceitas hoje e validade da credencial). Sinal de certo é o bom; alerta e erro pedem atenção.",
            "Containers saudáveis do balanceador, métricas do banco (RDS) e das funções (Lambda), retenção dos grupos de log e registros do Verde.",
            "Cartao.checagens de painel/aplicacoes.py. Maria em atenção: credencial vence em 14 dias ou menos, menos de 90% das consultas ao Verde aceitas hoje, ou API sem container saudável. Email: qualquer erro em 7 dias.",
        ),
        Quadro(
            "Alertas",
            "Os avisos desta aplicação, com o nível, a situação, o título e quando.",
            '"Nada pedindo atenção nesta aplicação agora" é o bom. Na Maria, entram também os alarmes do Visor disparados.',
            "As checagens em atenção ou erro, o log sem prazo do Email NUDECON e os alarmes do CloudWatch.",
            "_alertas: checagens atencao/erro (menos Log da função), _alerta_dos_logs (email), alarmes DISPARADO só na Maria.",
        ),
        Quadro(
            "Recursos na AWS",
            "Uma tabela com o que a aplicação usa na AWS: RECURSO, TIPO, REGIÃO, ESTADO e o uso nos ÚLTIMOS 7 DIAS.",
            '"no ar", "funcionando" e "disponível" são o bom; "fora do ar", "com erro" e "sem métrica" pedem atenção. Sem nenhum recurso achado, a tela diz que o acesso atual não deixa ver servidor próprio.',
            "Achados pelo nome nas métricas da conta: serviços do ECS (pelo balanceador, só na Maria), funções Lambda e bancos RDS, em Virgínia e São Paulo.",
            '_recursos: na Maria, saude por ambiente (fontes.SERVICO_ECS); depois aplicacoes.recursos_de com RECURSOS_DAS_APLICACOES. Banco "sem métrica" = nenhuma métrica na última hora.',
        ),
        Quadro(
            "Custo",
            'O custo do mês até hoje ("CUSTO EM" e o mês). Na Maria, só a inteligência artificial; nas outras, "[n]" com a explicação.',
            "Na Maria, bancos, serviços e rede ainda não são separados por aplicação. Nas outras, o custo fica separado quando os recursos tiverem a etiqueta Aplicacao.",
            "Na Maria, da medição de tokens do Bedrock, só dos modelos que a Maria usa, vezes o preço de tabela.",
            "precos.total_da_maria(gasto_do_mes) (MODELOS_DA_MARIA); NOTA_DO_CUSTO nas outras. Decisão de 30/11: a fatura inteira ficou de fora.",
        ),
        Quadro(
            "Onde ver mais",
            'Os atalhos para as telas com mais detalhe ("ONDE VER MAIS SOBRE" e o nome): Por aplicação, Resultados, Desempenho do atendimento e Custos.',
            "Use para ir do resumo ao detalhe. Nas outras aplicações, os atalhos já abrem a aba delas.",
            "Links fixos.",
            "LINKS: na Maria, Custos leva a /aplicacao (Custos da Aplicação, o detalhe antigo); nas outras, ?app=<chave>.",
        ),
        Quadro(
            "De onde vem cada número",
            "No pé da tela, uma nota sobre o que fica de fora e a lista das fontes, com o nome técnico, o atraso e a hora da leitura.",
            "A nota lembra que servidores próprios ficam de fora: o acesso atual não permite ler.",
            "Registros da Maria, métricas do balanceador, de Lambda e RDS, conferência da credencial, Cost Explorer, retenção dos logs, alarmes e Bedrock.",
            "lista_de_fontes(_todas): aplicacoes.Leituras.todas() mais alarmes e, na Maria, gasto_do_mes.",
        ),
    ),
    tarefas=(
        Tarefa(
            "Ver os números da Maria num mês",
            (
                "Abra a tela da Maria (Visão geral, botão Maria).",
                'No PERÍODO, clique em "Mês inteiro" e escolha o mês.',
                "Os quatro números principais passam a contar aquele mês. Lembre que os registros guardam só 30 dias.",
            ),
        ),
        Tarefa(
            "Trocar de aplicação",
            (
                "Na fileira de botões do topo, clique no nome da aplicação.",
                "A tela troca para ela; o ponto colorido de cada botão diz a situação.",
                "Clique em Todas para voltar à Visão geral.",
            ),
        ),
        Tarefa(
            "Investigar uma aplicação em atenção",
            (
                'Veja em "O que está funcionando" qual checagem está com alerta ou erro.',
                'Veja em "Recursos na AWS" qual recurso está com erro ou sem métrica.',
                'Use "Onde ver mais" para o detalhe e os passos.',
            ),
        ),
    ),
    perguntas=(
        Pergunta(
            "Por que as partes da Maria não somam 100%?",
            "Porque elas contam coisas diferentes. Concluídas e atendimento humano contam como as conversas terminaram no período; pararam no meio é a diferença entre as que começaram e as que terminaram. Uma conversa que começou antes do período e terminou dentro dele entra numa conta e não na outra.",
        ),
        Pergunta(
            "Por que o período não aparece nas outras aplicações?",
            "Porque, nelas, o Visor só lê as métricas dos últimos 7 dias. O período muda só os números da Maria.",
        ),
        Pergunta(
            'O que quer dizer "[n]"?',
            "É um número que o Visor ainda não lê para essa aplicação. Não é zero: a nota embaixo diz o que falta, como conectar o serviço de envio de email ou o banco de dados dos painéis.",
        ),
        Pergunta(
            "Por que a Autoriza Maria não mostra nada?",
            "Nas métricas da conta não aparece nenhum recurso com esse nome. Se ela roda em servidor próprio, o acesso atual do Visor não deixa ver.",
        ),
        Pergunta(
            "Quando a Maria fica em atenção?",
            "Quando a credencial do Verde vence em 14 dias ou menos, quando menos de 90% das consultas ao Verde de hoje foram aceitas, ou quando a API está sem container saudável.",
        ),
        Pergunta(
            "Por que o custo da Maria é menor que o da tela Todas as aplicações?",
            "Aqui entram só os modelos de IA que a Maria usa. Em Todas as aplicações, entra a IA da conta inteira, inclusive os testes da equipe.",
        ),
    ),
    termos=(
        "aplicacao_da_dgd",
        "conversa",
        "concluida_na_maria",
        "atendimento_humano",
        "pararam_no_meio",
        "verde",
        "credencial_do_verde",
        "periodo",
        "container",
        "ecs",
        "lambda",
        "banco_rds",
        "bedrock",
        "modelo_de_ia",
        "etiqueta_aplicacao",
        "retencao_de_log",
        "sao_paulo_e_virginia",
        "cinza_sem_leitura",
        "de_onde_vem_cada_numero",
    ),
    cuidados=(
        '"[n]" em cinza é número que o Visor ainda não lê para essa aplicação: entregas do email, tudo da Autoriza Maria e dos Painéis Analíticos.',
        "O custo da Maria é só o da inteligência artificial. Bancos, serviços e rede ainda não são separados por aplicação; nas outras aplicações, o custo não aparece.",
        "Servidores próprios das aplicações ficam de fora: o acesso atual não permite ler.",
        "Os números da Maria vêm dos registros, que guardam 30 dias: um período mais antigo aparece sem conversas.",
        "As checagens do Verde são de hoje e de agora, mesmo com outro período escolhido.",
    ),
    codigo=(
        "pages/gestao_aplicacao.py (path_template /gestao/<app>, chaves de aplicacoes.ORDEM: maria, email, autoriza, paineis). "
        "As regras de estado e as checagens ficam em painel/aplicacoes.py, as mesmas da Visão geral (pages/visao_geral.py, TELA_DA_APLICACAO). "
        "aplicacoes.ler(escolha, data, mes) lê atendimentos_por_dia, encaminhamentos_por_dia, aplicacoes_da_dgd, saude_servico dos dois ambientes, "
        "credencial e resumo_do_dia de produção, gasto_da_conta e grupos_de_log; _ler_extra lê alarmes e, na Maria, gasto_do_mes. "
        "Callback atualizar no relogio e no período; State app-chave."
    ),
    apelidos=("Aplicação", "tela da Maria", "Gestão da Maria", "tela da aplicação", "GestaoMaria", "Abrir a Maria"),
)

TELAS: tuple[Tela, ...] = (TODAS, NOTIFICACOES, CONECTAR, GESTAO_APLICACAO)

# ── O glossário ──────────────────────────────────────────────────────────────

TERMOS: dict[str, Termo] = {
    "aplicacao_da_dgd": Termo(
        "Aplicação da DGD",
        "Um sistema feito ou cuidado pela Diretoria de Gestão de Dados da Defensoria, como a Maria, o Email NUDECON, a Autoriza Maria e os Painéis Analíticos.",
        "O Visor lista as aplicações em pages/todas.py (OUTRAS e COBERTURA) e lê as quatro de painel/aplicacoes.py (ORDEM) pelas métricas da conta AWS.",
    ),
    "cadastro_do_visor": Termo(
        "Cadastro do Visor",
        'A lista das aplicações e do que se acompanha de cada uma, escrita no próprio Visor, e não medida. Os quadros que vêm dele têm a nota "cadastro do Visor".',
        "Constantes OUTRAS, SELOS, ASPECTOS e COBERTURA em pages/todas.py. A tela Conectar aplicação propõe um visor.yaml por repositório, que ainda não é lido.",
    ),
    "cobertura_do_monitoramento": Termo(
        "Cobertura do monitoramento",
        "O que o Visor já acompanha de cada aplicação: se está no ar, erros, tempo de resposta, implantações, credenciais, custo e segurança.",
        "Tabela COBERTURA em pages/todas.py, com o estado ok, parcial ou nao por aspecto; o total conta só os ok.",
    ),
    "nivel_de_conexao": Termo(
        "Nível de conexão",
        "Quanto uma aplicação já está ligada ao Visor, em cinco níveis: está no ar, erros e tempo, custo, prazos e mudanças, telas próprias.",
        "Os níveis estão em pages/conectar.py (NIVEIS). No cartão de Todas as aplicações, o número é _cobertos(nome): os aspectos ok da cobertura, desenhados em 5 pontos.",
    ),
    "conversa": Termo(
        "Conversa",
        "Um atendimento da Maria no WhatsApp, do primeiro contato até terminar ou parar.",
        "Contada pelos eventos atendimento_criado (começou) e atendimento_finalizado (terminou) nos logs da Maria no CloudWatch.",
    ),
    "concluida_na_maria": Termo(
        "Concluída na Maria",
        "A conversa que a própria Maria terminou, sem precisar do atendimento humano.",
        "atendimento_finalizado com destino IA, em encaminhamentos_por_dia (dados/real.py).",
    ),
    "atendimento_humano": Termo(
        "Atendimento humano",
        "Quando a Maria não consegue concluir, a conversa vai para o atendimento humano: uma pessoa da Defensoria continua o atendimento.",
        "atendimento_finalizado com destino atendimento_humano e motivoHandoff, mais a triagem que manda direto (orquestrador_finalizado_sem_fluxo, orquestrador_inconsistencia).",
    ),
    "pararam_no_meio": Termo(
        "Pararam no meio",
        "Conversas que começaram e não terminaram, por exemplo porque a pessoa parou de responder.",
        "Na tela da aplicação: soma de comecaram menos soma de terminaram no período (atendimentos_por_dia), nunca abaixo de zero.",
    ),
    "verde": Termo(
        "Verde",
        "O sistema da Defensoria que a Maria consulta para dar notícia de uma pessoa presa.",
        "Chamado pela Maria por API; cada chamada gera o evento verde_chamada nos logs, com resultado e status HTTP.",
    ),
    "credencial_do_verde": Termo(
        "Credencial do Verde",
        "A senha de sistema que a Maria usa para consultar o Verde. Ela tem prazo: se vencer sem renovar, o Verde recusa as consultas.",
        'Token guardado num segredo da AWS. O Visor nunca lê o token: lê a validade no log da conferência diária (verificar-token-verde.yml, linha "status atual") e do renovador (/ecs/visor-maria/renovador). A rotina renova com 7 dias (renovacao.DIAS_LIMITE).',
    ),
    "recusa_401_403": Termo(
        "Recusa do Verde (401 ou 403)",
        "Quando o Verde não aceita a credencial da Maria. Nesses momentos, as conversas sobre pessoa presa vão para o atendimento humano.",
        "Status HTTP 401 (não autenticado) ou 403 (proibido) no evento verde_chamada. Um bloco de recusa vai da primeira hora com recusa até a primeira hora com consulta aceita (incidentes_de_credencial).",
    ),
    "rotina_diaria": Termo(
        "Rotina diária da credencial",
        "Uma tarefa automática que confere todo dia a validade da credencial do Verde e renova quando está perto de vencer.",
        "Workflow verificar-token-verde.yml no GitHub Actions do maria-langgraph-pp, agendado para 9h de Brasília (pode começar até 6 horas depois). Mais de 30 horas sem conferência vira alerta (HORAS_SEM_RODAR).",
    ),
    "github_actions": Termo(
        "Rotinas do GitHub",
        "Tarefas automáticas que rodam no GitHub: testes a cada mudança, subidas para o release e a produção e a conferência da credencial.",
        "GitHub Actions do repositório dgd-dprj/maria-langgraph-pp; o Visor lê as execuções desde 19/09 (fonte_rotinas) e marca a rotina como falhando pela última execução.",
    ),
    "gitlab": Termo(
        "GitLab",
        "Um lugar para guardar o código e rodar tarefas automáticas, parecido com o GitHub. Pode estar na internet (gitlab.com) ou instalado num servidor da própria instituição.",
        "O Visor ainda não lê o GitLab (estudo de 04/12 em migracao-specs). Caminho para o Visor: API REST v4 (pipelines, releases, tags, deployments) "
        "com token só de leitura (read_api), que vence em até 365 dias; no gitlab.com Free, 100 chamadas por minuto. Para o Claude: o servidor MCP "
        "do próprio GitLab em /api/v4/mcp (versão 18.6 em diante), com OAuth por pessoa; tem ferramentas de escrita, escolhidas por grupo.",
    ),
    "alarme": Termo(
        "Alarme",
        "Um vigia automático da AWS que olha um número o tempo todo (por exemplo, se a Maria saiu do ar) e dispara quando passa do limite.",
        "Alarmes do CloudWatch com o prefixo visor-maria-, em São Paulo, criados pelo Terraform (infra/alertas); o Visor lê com DescribeAlarms e DescribeAlarmHistory.",
    ),
    "alerta": Termo(
        "Alerta",
        "Um aviso sobre algo que pode vencer, falhar ou expirar, com o impacto, a causa e como resolver. Chega no grupo da equipe no Telegram.",
        "Montado em painel/alertas.py a partir das leituras (credencial, recusas, rotinas, alarmes, métricas, logs, orçamento, ECS), com nível crítico, urgente, atenção ou informativo.",
    ),
    "ambiente": Termo(
        "Ambiente",
        "Cada cópia da Maria rodando: a produção, que atende quem procura a Defensoria, e o release, onde a equipe testa antes.",
        "Ambiente.PRODUCAO e Ambiente.RELEASE (dados/modelo.py), cada um com o seu serviço no ECS e o seu grupo de logs.",
    ),
    "producao": Termo(
        "Produção",
        "A Maria de verdade, que atende as pessoas pelo WhatsApp.",
        "Serviço api-prod-sp no ECS de São Paulo; logs em /ecs/maria-langgraph-pp-prod-sp/api e, da época da Virgínia, /ecs/maria-langgraph-pp/api. Vem da branch main.",
    ),
    "release": Termo(
        "Release",
        "A cópia da Maria para testes da equipe. Não atende pessoas.",
        "Serviço api-release-sp no ECS de São Paulo; logs em /ecs/maria-langgraph-pp-release-sp/api. Recebe a branch staging.",
    ),
    "sao_paulo_e_virginia": Termo(
        "São Paulo e Virgínia",
        "As duas regiões da AWS onde a Maria tem peças: São Paulo, onde ela roda hoje, e Virgínia, nos Estados Unidos, de onde ela veio.",
        "sa-east-1 e us-east-1. A produção mudou para São Paulo; a rotina da credencial grava o segredo só em São Paulo (alerta previsto:virginia).",
    ),
    "periodo": Termo(
        "Período",
        "O trecho de tempo que a tela mostra: hoje, 7, 15 ou 30 dias, um mês inteiro ou uma data.",
        "painel/periodo.py (Escolha e montar): os períodos de dias terminam hoje; o mês vai até 12 meses para trás; a data, até 365 dias.",
    ),
    "filtro_de_dia": Termo(
        "Filtro de dia",
        "Clicar num dia de um gráfico faz a tela mostrar só aquele dia; clicar de novo, ou em Tirar o filtro, volta.",
        "componentes/filtro_de_dia.py: o Filtro (dia, hora, série) fica num dcc.Store por tela; aceita só os últimos 30 dias (DIAS_DO_REGISTRO); ?dia=AAAA-MM-DD abre já filtrado.",
    ),
    "cinza_sem_leitura": Termo(
        "Cinza ou [n]",
        "Um número que o Visor ainda não lê aparece como [n] em cinza. Não é zero: é falta de leitura.",
        'Estado.VAZIO (a consulta não achou nada) e Estado.INDISPONIVEL (a fonte não respondeu, com o motivo) em dados/modelo.py; "[n]" é o lugar reservado do número ainda não conectado.',
    ),
    "de_onde_vem_cada_numero": Termo(
        "De onde vem cada número",
        "A lista no pé de cada tela com a fonte de cada número, o atraso e a hora da leitura.",
        "componentes/blocos.lista_de_fontes: um item por Fonte (nome, identificador técnico, atraso) com a hora da Leitura.",
    ),
    "log": Termo(
        "Log (registro)",
        "O diário que a aplicação escreve enquanto trabalha: cada conversa que começa, cada consulta ao Verde. O Visor conta essas linhas.",
        "Linhas JSON com o campo evento, gravadas pelo maria-langgraph-pp no CloudWatch Logs; guardam 30 dias.",
    ),
    "retencao_de_log": Termo(
        "Log que guarda para sempre",
        "Um registro sem prazo para apagar. Não afeta as pessoas, mas o custo cresce todo mês.",
        "Grupo do CloudWatch Logs sem retentionInDays (logs:DescribeLogGroups); a correção é definir 30 ou 90 dias.",
    ),
    "cloudwatch": Termo(
        "CloudWatch",
        "O serviço da AWS que guarda os registros e as medições das aplicações.",
        "CloudWatch Logs (os logs), CloudWatch Metrics (as métricas, como HealthyHostCount) e CloudWatch Alarms.",
    ),
    "logs_insights": Termo(
        "Logs Insights",
        "A ferramenta da AWS que faz contas sobre os registros, como contar conversas por dia.",
        "Consultas do CloudWatch Logs Insights (stats ... by datefloor) feitas por dados/real.py; cobra pelo volume varrido.",
    ),
    "cost_explorer": Termo(
        "Cost Explorer",
        "A ferramenta da AWS que mostra quanto a conta gastou, como a fatura vai cobrar.",
        "ce:GetCostAndUsage (UnblendedCost) e ce:GetCostForecast, na Virgínia; atraso de cerca de 1 dia.",
    ),
    "orcamento": Termo(
        "Orçamento",
        "O valor por mês combinado para a conta da AWS. O Visor avisa em 80%, em 100% e quando a previsão do mês passa dele.",
        "AWS Budgets (budgets:ViewBudget): o orçamento mensal de custo sem filtro; se houver mais de um, o maior.",
    ),
    "etiqueta_aplicacao": Termo(
        "Etiqueta Aplicacao",
        "Uma marca em cada recurso da AWS dizendo de qual aplicação ele é. Sem ela, o custo não se separa por aplicação.",
        "Tag Aplicacao nos recursos da AWS; o Cost Explorer agrupa o custo mensal por ela (fonte_custos_da_conta).",
    ),
    "container": Termo(
        "Container",
        "Uma cópia da Maria rodando num servidor. Se nenhuma está saudável, a Maria sai do ar.",
        "Tarefa do ECS; o Visor conta as saudáveis pelo HealthyHostCount do balanceador e as rodando pelo RunningTaskCount.",
    ),
    "ecs": Termo(
        "ECS",
        "O serviço da AWS que mantém a Maria rodando.",
        "Amazon Elastic Container Service, cluster maria-langgraph-pp-sp, serviços api-prod-sp e api-release-sp.",
    ),
    "lambda": Termo(
        "Função (Lambda)",
        "Um pedaço de programa que a AWS roda só quando é chamado, como o envio de email ao NUDECON.",
        "AWS Lambda; o Visor lê Invocations e Errors dos últimos 7 dias (aplicacoes_da_dgd).",
    ),
    "banco_rds": Termo(
        "Banco (RDS)",
        "O banco de dados onde uma aplicação guarda o que precisa.",
        "Amazon RDS; o Visor considera o banco no ar se ele mandou CPUUtilization na última hora.",
    ),
    "bedrock": Termo(
        "Bedrock",
        "O serviço da AWS que dá acesso aos modelos de inteligência artificial que a Maria usa.",
        "Amazon Bedrock; o Visor lê InputTokenCount e OutputTokenCount por modelo, na Virgínia e em São Paulo, e multiplica pelo preço de tabela (painel/precos.py).",
    ),
    "modelo_de_ia": Termo(
        "Modelo de IA",
        "O programa de inteligência artificial que escreve as respostas e entende as mensagens.",
        "Na produção em São Paulo, qwen.qwen3-vl-235b-a22b; na Virgínia, até 26/11, o Claude Haiku 4.5; e o amazon.titan-embed-text-v2:0 para a busca.",
    ),
    "token_de_ia": Termo(
        "Token de IA",
        "O pedaço de texto que a inteligência artificial lê ou escreve. A AWS cobra por quantidade de tokens.",
        "InputTokenCount e OutputTokenCount do Bedrock; o preço de tabela muda por modelo e por região, e é diferente para o texto lido e o escrito (painel/precos.py).",
    ),
    "telegram": Termo(
        "Grupo do Telegram",
        "O grupo de monitoramento da Maria no Telegram, que recebe avisos automáticos e responde a alguns comandos.",
        "Tópico de avisos da equipe (#577): avisos da credencial, das publicações, dos alarmes de infraestrutura (#583) e do drift do Terraform (#584), e os resumos do bot (#581, #595).",
    ),
    "terraform": Termo(
        "Terraform",
        "A ferramenta que descreve a estrutura da AWS em arquivos de texto, para ela ser criada sempre igual.",
        "Arquivos .tf nos repositórios; uma checagem diária às 8h avisa no Telegram quando a AWS diverge deles (drift, #584).",
    ),
    "conector": Termo(
        "Conector",
        "Uma ligação que deixa o Visor, ou uma IA, ler dados de outro lugar.",
        "No Visor: as fontes de dados (AWS, GitHub, Nukk) e o conector de IA em /mcp (painel/conector_ia.py).",
    ),
    "mcp": Termo(
        "MCP",
        "O padrão que o Claude e outras IAs usam para se ligar a outros sistemas e fazer perguntas a eles.",
        "Model Context Protocol, por HTTP sem sessão (JSON-RPC em /mcp); o Visor confere o token do Cognito e o papel (Gestão ou Técnica) a cada chamada.",
    ),
    "regra_4": Termo(
        "Regra 4",
        "A regra do Visor de nunca identificar uma conversa: só números somados, sem nome, telefone, documento ou texto.",
        'Revista em 10/11 (docs/decisoes.md): de "nunca listar" para "nunca identificar a conversa"; nenhuma linha traz chatId, telefone, IP ou texto digitado.',
    ),
}
