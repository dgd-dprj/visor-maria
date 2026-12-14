"""O guia das telas Visão geral, Por aplicação e Resultados, da visão Gestão do menu."""

from __future__ import annotations

from painel.guia.modelo import Pergunta, Quadro, Tarefa, Tela, Termo

# ── Visão geral ──────────────────────────────────────────────────────────────

VISAO_GERAL = Tela(
    chave="/visao-geral",
    nome="Visão geral",
    onde_fica="No menu, aperte Gestão no topo e escolha o primeiro item, Visão geral. No celular, o menu abre pelo botão Menu.",
    em_uma_frase="Todas as aplicações da DGD num só lugar: o que está funcionando, o que pede atenção e quanto a conta da AWS gasta no mês.",
    para_quem=(
        "Gestão e coordenação da DGD: para saber, num relance, se alguma aplicação precisa de cuidado e quanto a conta custa, "
        "antes de abrir o detalhe de cada uma."
    ),
    quando_usar="No começo do dia, numa reunião de acompanhamento ou quando alguém pergunta se está tudo bem com as aplicações.",
    quadros=(
        Quadro(
            nome="PERÍODO",
            mostra=(
                "No canto direito do topo, um botão com o período ('30 dias · 12/11 a 11/12'). Ele abre um quadro com os atalhos "
                "(Hoje, Ontem, 7, 15 e 30 dias, Este mês, Mês passado) e dois meses lado a lado (um só no celular): o primeiro clique "
                "marca o começo, o segundo, o fim; ao passar o mouse, o intervalo aparece antes do clique. Esc desfaz. "
                "Embaixo do título, os FILTROS LIGADOS, cada um com × para tirar, 'Limpar tudo' e 'Copiar link'. A tela abre em 30 dias."
            ),
            como_ler=(
                "O período muda só os números da Maria. As outras aplicações ficam sempre nos últimos 7 dias, e o gasto da conta fica "
                "sempre no mês. "
                "O endereço da página guarda o filtro, e o link copiado abre a mesma vista para outra pessoa."
            ),
            de_onde="O período é montado na hora, pelo horário de Brasília; os dias da Maria saem dos logs, que guardam 30 dias.",
            por_dentro=(
                "componentes/intervalo (filtro_de_intervalo, ligados, registrar; o valor vai num dcc.Store) e periodo.montar, com "
                "Escolha.INTERVALO ('2026-11-02/2026-11-15'). O endereço: ?periodo=, ?de=&ate=, ?mes= e ?dia=. Com o primeiro dia a 30 dias "
                "ou mais de hoje (DIAS_DO_REGISTRO), corpo() põe o aviso 'Os números da Maria cobrem só os últimos 30 dias'."
            ),
        ),
        Quadro(
            nome="Botões das aplicações",
            mostra="Uma fileira no topo: Todas (esta tela) e um botão por aplicação, cada um com uma bolinha da cor do estado dela.",
            como_ler=(
                "A bolinha repete o estado do cartão: verde funciona, âmbar pede atenção, cinza sem leitura. "
                "Clicar num botão abre a tela daquela aplicação na Gestão; passar o mouse mostra o nome do estado."
            ),
            de_onde="Os estados saem das mesmas regras dos cartões, em painel/aplicacoes.py.",
            por_dentro=(
                "_botoes(): dcc.Link para TELA_DA_APLICACAO[chave] = /gestao/<chave> (pages/gestao_aplicacao.py, path_template). "
                "_existe() confere o page_registry; sem a tela, vira um Span desativado com 'em breve'."
            ),
        ),
        Quadro(
            nome="Aplicações no Visor",
            mostra="Quantas aplicações da DGD o Visor acompanha. A legenda lembra que só uma tem números de negócio, a Maria.",
            como_ler="É um número de referência: não muda com o período. Se aparecer 'Não deu para ler agora', alguma leitura da tela falhou.",
            de_onde="Conta os cartões montados pela tela, um por aplicação.",
            por_dentro=(
                "len(lista) de aplicacoes.cartoes(). O indicador recebe as leituras de todos os cartões: se qualquer uma estiver "
                "INDISPONIVEL ou VAZIO, mostra a falha ou 'Nenhuma leitura.' no lugar do número (blocos.indicador, _problema)."
            ),
        ),
        Quadro(
            nome="Funcionando",
            mostra="Quantas aplicações estão com o estado funcionando agora.",
            como_ler=(
                "Quanto mais, melhor. A legenda fala em 'sem erro nos últimos 7 dias', o que vale para Email NUDECON e CoiLab; "
                "a Maria conta como funcionando quando nada dela pede atenção agora."
            ),
            de_onde="Conta os cartões com estado funcionando, pelas regras de painel/aplicacoes.py.",
            por_dentro="conta('ok') sobre os cartões; a legenda usa DIAS_DAS_APLICACOES = 7 (dados/fontes.py).",
        ),
        Quadro(
            nome="Pedem atenção",
            mostra="Quantas aplicações pedem atenção, com o nome de cada uma embaixo.",
            como_ler=(
                "Zero é o bom, e o número fica verde. Com uma ou mais, o número fica âmbar: abra a aplicação citada para ver o motivo, "
                "que também aparece na frase do cartão dela."
            ),
            de_onde=(
                "Maria: a credencial do Verde vence em 14 dias ou menos, menos de 90% das consultas ao Verde de hoje foram aceitas, "
                "ou a API está sem container saudável no balanceador. Email NUDECON: qualquer erro na função de envio em 7 dias. "
                "CoiLab: qualquer erro nas funções em 7 dias, ou o banco sem métrica na última hora."
            ),
            por_dentro=(
                "aplicacoes.cartao_da_maria: valida_ate menos agora <= timedelta(days=14); round(100 * aceitas_verde / consultas_verde) < 90 "
                "no resumo_do_dia (desde 0h); hosts_saudaveis < 1 em qualquer ambiente lido, produção ou release (saude_servico de "
                "todo Ambiente). cartao_do_email: funcao.erros > 0. cartao_do_coilab: algum r.erros ou banco sem no_ar."
            ),
        ),
        Quadro(
            nome="Sem leitura completa",
            mostra="Quantas aplicações o Visor ainda não consegue ler inteiras, com os nomes.",
            como_ler=(
                "Não é defeito da aplicação: é o que o Visor ainda não enxerga. A Autoriza Maria fica sempre sem leitura, porque nada dela "
                "aparece nas métricas; os Painéis Analíticos ficam só em parte, porque só o banco deles aparece."
            ),
            de_onde="Cartões com estado 'só em parte' ou 'sem leitura'. Email NUDECON e CoiLab também caem aqui quando a leitura das métricas falha.",
            por_dentro="conta('parcial', 'sem'); cartao_da_autoriza devolve sempre 'sem'; cartao_dos_paineis devolve 'parcial' com o banco no ar, senão 'sem'.",
        ),
        Quadro(
            nome="Gasto da conta",
            mostra="Quanto a conta inteira da AWS gastou no mês, todas as aplicações juntas, em dólar.",
            como_ler=(
                "A legenda diz o mês e até que dia, ou 'inteiro' quando o mês já fechou. Não muda com o período nem com o dia escolhido. "
                "Nos primeiros dias do mês, antes de aparecer gasto novo, mostra o mês anterior inteiro."
            ),
            de_onde="Do Cost Explorer, o serviço da AWS que mostra a fatura, pelo custo sem descontos (UnblendedCost) do mês. Chega com cerca de 1 dia de atraso.",
            por_dentro=(
                "real.gasto_da_conta: ce.get_cost_and_usage do mês anterior até amanhã, Granularity MONTHLY. Usa o mês corrente se tiver "
                ">= US$ 0,01 (ate = ontem); senão o anterior, inteiro=True. Para o detalhe por serviço e aplicação, a tela Custos."
            ),
        ),
        Quadro(
            nome="Aplicações",
            mostra=(
                "Um cartão por aplicação: nome, tipo, estado, até três números, uma frase e o botão Abrir. "
                "A etiqueta do quadro diz 'últimos 7 dias', que é a janela das outras aplicações."
            ),
            como_ler=(
                "A borda e a etiqueta do cartão têm a cor do estado: funcionando, atenção, só em parte ou sem leitura. "
                "A frase resume o que pede atenção. '[n]' em cinza é número que o Visor ainda não lê."
            ),
            de_onde="As regras de cada cartão ficam em painel/aplicacoes.py; as checagens de cada peça ficam na tela da aplicação, que o botão Abrir leva.",
            por_dentro="_cartao(): c.numeros (valor 'sem leitura' vira '[n]'), codigo(c.frase) põe nomes de recursos da AWS em código, _ir() para /gestao/<chave>.",
        ),
        Quadro(
            nome="Cartão da Maria",
            mostra="Conversas no período, a parte concluída na Maria e a parte que foi para o atendimento humano, mais uma frase sobre o que pede atenção agora.",
            como_ler=(
                "Concluídas na Maria é o número que se quer ver alto: a Maria resolveu sozinha. Atendimento humano alto pede olhar os motivos "
                "na tela Resultados. As duas partes não somam 100%: o resto são conversas que pararam no meio ou em que a pessoa saiu."
            ),
            de_onde=(
                "Dos logs de produção da Maria no CloudWatch, contados dia a dia: as conversas pelo dia em que começaram, "
                "e como terminaram pelo dia em que terminaram."
            ),
            por_dentro=(
                "aplicacoes.numeros_da_maria: conversas = soma de comecaram (atendimento_criado) em atendimentos_por_dia; concluidas = "
                "encaminhamentos_por_dia com Destino.IA (agendamento ou destino vazio); humano = Destino.HUMANO (atendimento_humano, "
                "mais orquestrador_finalizado_sem_fluxo e orquestrador_inconsistencia com esse destino). Destino.SAIU (sessao_expirada, "
                "saida_manual) não entra em nenhuma das duas. As partes dividem pelas conversas que começaram."
            ),
        ),
        Quadro(
            nome="Cartões Email NUDECON, Autoriza Maria, Painéis Analíticos e CoiLab Web",
            mostra=(
                "Email NUDECON: envios e erros em 7 dias. CoiLab Web: chamadas e erros da API e logins com erro. "
                "Painéis Analíticos e Autoriza Maria: os lugares dos números, em cinza."
            ),
            como_ler="Erro zero é o bom. Qualquer erro em 7 dias deixa o cartão em atenção. Os números cinza não são zero: são o que ainda não se lê.",
            de_onde=(
                "Das métricas do CloudWatch: chamadas e erros das funções Lambda somados em 7 dias, e se cada banco RDS mandou métrica "
                "na última hora (banco parado não manda)."
            ),
            por_dentro=(
                "real.aplicacoes_da_dgd sobre fontes.RECURSOS_DAS_APLICACOES: maria-email-nudecon, coilab-api-prod-api, "
                "coilab-pre-authentication, coilab-db, db-dashboards (us-east-1) e o banco da Maria. AWS/Lambda Invocations e Errors "
                "(Sum, 86400 s); AWS/RDS CPUUtilization (300 s, última hora)."
            ),
        ),
        Quadro(
            nome="Na conta, sem uso nos últimos 7 dias",
            mostra="Uma lista de funções da conta que não rodaram nenhuma vez e não são de nenhuma das 5 aplicações: candidatas a revisão.",
            como_ler="É a foto de uma varredura de 27/11, não uma leitura ao vivo: a lista não muda sozinha. Serve para decidir se essas funções podem sair da conta.",
            de_onde="Função parada não manda métrica ao CloudWatch, então o Visor não a acha sozinho. A lista foi escrita à mão depois da varredura.",
            por_dentro="Constante PARADOS em pages/visao_geral.py, com a data, até haver a permissão de listar funções.",
        ),
        Quadro(
            nome="Rodapé da varredura",
            mostra="Duas linhas no pé: a varredura só de leitura de 27/11 (serviços, funções, bancos e métricas, em Virgínia e São Paulo) e o que ficou de fora.",
            como_ler="Servidores (EC2) e o balanceador ficaram de fora porque o acesso atual não deixa ler. Por isso partes da Autoriza Maria e dos Painéis não aparecem.",
            de_onde="Texto fixo da tela, escrito depois da varredura.",
            por_dentro="html.Footer com classe geral-rodape em corpo().",
        ),
        Quadro(
            nome="De onde vem cada número",
            mostra="No pé da tela, uma lista que abre com um clique: cada fonte usada, o nome técnico e o atraso.",
            como_ler="Use para conferir um número ou saber de que hora ele é.",
            de_onde="Cada leitura carrega a sua fonte, descrita em dados/fontes.py: nome, identificador e atraso.",
            por_dentro="blocos.lista_de_fontes(dados.todas(), dados.agora).",
        ),
    ),
    tarefas=(
        Tarefa(
            "Ver se alguma aplicação pede atenção",
            (
                "Abra a Visão geral.",
                "Olhe o quadro Pedem atenção: zero é o bom.",
                "Se tiver alguma, leia o nome embaixo do número e a frase do cartão dela.",
                "Aperte Abrir no cartão para ver cada checagem.",
            ),
        ),
        Tarefa(
            "Ver os números da Maria de outro período",
            (
                "No canto direito do topo, em PERÍODO, escolha Hoje, 7 dias, 15 dias ou 30 dias.",
                "Para um mês, aperte Mês inteiro, escolha o ano e o mês.",
                "O cartão da Maria muda; o resto da tela continua igual.",
            ),
        ),
        Tarefa(
            "Abrir o detalhe de uma aplicação",
            (
                "Aperte o botão da aplicação na fileira do topo, ou Abrir no cartão dela.",
                "A tela da aplicação mostra as checagens de cada peça.",
                "Para voltar, use Visão geral no menu.",
            ),
        ),
        Tarefa(
            "Ver os números da Maria de um dia só",
            (
                "Abra a tela por um link com o dia escolhido (o endereço termina em ?dia= e a data).",
                "Uma faixa no topo diz que os números da Maria passam a ser só daquele dia.",
                "Aperte Tirar o filtro na faixa para voltar ao período.",
            ),
        ),
    ),
    perguntas=(
        Pergunta(
            "A Maria está em atenção. O que eu faço?",
            "Leia a frase do cartão: ela diz se é a credencial do Verde vencendo, o Verde recusando consultas hoje ou a API sem container. "
            "A credencial se acompanha na tela Credenciais e prazos; a API, na tela Sistema. Avise a equipe técnica.",
        ),
        Pergunta(
            "Por que a Autoriza Maria aparece sem leitura?",
            "Porque nada dela aparece nas métricas que o acesso atual do Visor lê. Não quer dizer que ela esteja fora do ar.",
        ),
        Pergunta(
            "Por que o gasto não muda quando troco o período?",
            "O gasto da conta é sempre do mês corrente (ou do anterior, nos primeiros dias). O período muda só os números da Maria. "
            "Para ver gastos de outros meses, use a tela Custos.",
        ),
        Pergunta(
            "Por que concluídas e atendimento humano não somam 100%?",
            "Porque há conversas que pararam no meio, sem terminar, e conversas em que a pessoa saiu ou o tempo acabou. "
            "Essas não entram em nenhuma das duas partes.",
        ),
        Pergunta(
            "Por que a porcentagem de concluídas aqui não bate com a da tela Por aplicação?",
            "As contas são parecidas, mas não iguais. Aqui, como a conversa terminou conta no dia em que terminou, e a saída por tempo esgotado "
            "fica de fora; na Por aplicação e na Resultados, tudo conta no dia em que a conversa começou. Diferenças pequenas são normais.",
        ),
        Pergunta(
            "O que quer dizer o [n] em cinza?",
            "É um número que o Visor ainda não lê, por falta de acesso ou de conexão com a aplicação. Não é zero.",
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
        "nudecon",
        "periodo",
        "filtro_de_dia",
        "leitura",
        "cinza_sem_leitura",
        "de_onde_vem_cada_numero",
        "log",
        "cloudwatch",
        "cost_explorer",
        "container",
        "balanceador",
        "banco_rds",
        "funcao_lambda",
        "producao",
        "release",
        "sao_paulo_e_virginia",
    ),
    cuidados=(
        "O que aparece em cinza ('[n]' ou 'sem leitura') o Visor ainda não lê: a entrega e a devolução dos emails, tudo da Autoriza Maria, "
        "as cargas e os acessos dos Painéis Analíticos.",
        "Se uma única leitura falhar, os quatro primeiros quadros do resumo mostram 'Não deu para ler agora' com o motivo, mesmo com as outras boas.",
        "O período só muda os números da Maria. As outras aplicações ficam nos últimos 7 dias; a API, o banco e o Verde, com agora; o gasto, com o mês.",
        "Os números da Maria cobrem no máximo 30 dias, o que os logs guardam. Com um mês mais antigo, aparece um aviso.",
        "A Maria entra em atenção também quando o ambiente de teste (release) fica sem container saudável, não só a produção.",
        "A lista de funções sem uso é de 27/11 e não se atualiza sozinha. Servidores EC2 e o balanceador das outras aplicações ficam fora, por falta de acesso.",
        "Esta tela não tem gráfico para escolher o dia: o filtro de dia só chega por link.",
    ),
    codigo=(
        "pages/visao_geral.py (layout, corpo, _botoes, _resumo, _cartao, PARADOS; filtro_de_dia.registrar com FILTRADO e DE_AGORA). "
        "Regras em painel/aplicacoes.py (ler, cartoes, cartao_da_maria, numeros_da_maria, cartao_do_email, cartao_do_coilab, "
        "cartao_dos_paineis, cartao_da_autoriza). Leituras de dados/real.py: atendimentos_por_dia e encaminhamentos_por_dia (produção), "
        "aplicacoes_da_dgd, saude_servico (os dois ambientes), credencial, resumo_do_dia, gasto_da_conta, grupos_de_log; todas em paralelo "
        "por dados/telas.ler_ja, com cache em disco (dados/cache.py: a leitura vencida aparece por até 12 horas enquanto a nova é lida por "
        "trás). O callback atualizar roda a cada minuto (dcc.Interval 'relogio', 60 s) e quando muda o período, o tema ou o filtro de dia."
    ),
    apelidos=("gestão geral", "resumo das aplicações", "cartões das aplicações", "todas na gestão"),
)


# ── Por aplicação ────────────────────────────────────────────────────────────

POR_APLICACAO = Tela(
    chave="/por-aplicacao",
    nome="Por aplicação",
    onde_fica="No menu, aperte Gestão no topo e escolha Por aplicação, o segundo item. No celular, o menu abre pelo botão Menu.",
    em_uma_frase="O dia a dia da Maria: quantas conversas, como terminaram, em que dias e horas, e o que pede atenção agora.",
    para_quem=(
        "Gestão e coordenação: para entender o volume de atendimento, os horários de pico e onde as conversas vão para o atendimento humano, "
        "e decidir onde agir."
    ),
    quando_usar="Para acompanhar a semana ou o mês, preparar um relatório, ou investigar um dia ou um horário que pareceu diferente.",
    quadros=(
        Quadro(
            nome="Título e PERÍODO E HORÁRIO",
            mostra=(
                "O rosto da Maria, a linha 'MARIA · GESTÃO · POR APLICAÇÃO' e, em destaque, 'Visão geral'. À direita, PERÍODO E HORÁRIO, com "
                "dois botões. O do período ('30 dias · 12/11 a 11/12') abre o calendário de dois meses, com os atalhos Hoje, Ontem, 7, 15 e "
                "30 dias, Este mês e Mês passado; clique no primeiro dia e depois no último. O do horário ('Dia todo') abre a régua de horas. "
                "A tela abre em 30 dias, o dia todo."
            ),
            como_ler=(
                "O período e o horário cortam todos os quadros da Maria, menos a credencial do Verde e o Mapa da Maria, que são de agora. "
                "As horas são de Brasília. O endereço da página guarda o período, o horário, o dia e a aba: o link copiado abre a tela igual."
            ),
            de_onde="O período é montado na hora, pelo relógio de Brasília; os dados vêm dos logs, que guardam 30 dias.",
            por_dentro=(
                "_titulo(escolha); componentes/intervalo.filtro_de_intervalo(ID_DO_PERIODO) e intervalo.registrar(ID_DO_PERIODO, TELA, PADRAO, "
                "com_ligados=False); o H1 é 'Visão geral' por desenho do canvas (MariaGeral). Endereço: ?periodo=, ?de=&ate=, ?mes=, ?dia=, "
                "?horas=14-16 e ?app=."
            ),
        ),
        Quadro(
            nome="Régua de horas (botão do horário)",
            mostra=(
                "As 24 horas lado a lado, cada uma com uma barra clara das conversas que começaram nela no período, e os atalhos "
                "Dia todo, Madrugada (0h às 6h), Manhã (6h às 12h), Tarde (12h às 18h) e Noite (18h às 24h)."
            ),
            como_ler=(
                "Clique numa hora para ver só ela, ou arraste por várias (das 14h às 16h, por exemplo). A faixa vale para todos os dias do "
                "período e muda os medidores, o Fluxo do atendimento, os gráficos e os maiores motivos. É a mesma faixa que o clique numa "
                "barra do Hora a hora ou num quadradinho do Mês e hora escolhe. O número de cada hora aparece ao passar o mouse."
            ),
            de_onde="A mesma leitura hora a hora dos logs de produção: as conversas e os motivos contam na hora em que a conversa começou; o Verde, na hora em que aconteceu.",
            por_dentro=(
                "componentes/regua.py (filtro_de_horas, miolo, REGUA_JS no navegador), ID_DAS_HORAS = 'porapp-horas'; Recorte.faixa filtra "
                "a hora; _volume dá as barras (só fluxo e motivo, sem dia nem hora). Os cliques das barras e das células passam por horas_depois()."
            ),
        ),
        Quadro(
            nome="Abas das aplicações",
            mostra="Uma aba por aplicação: Maria, Email NUDECON, Autoriza Maria, Painéis Analíticos e CoiLab Web, com a linha TIPOS embaixo.",
            como_ler="A bolinha verde na aba da Maria quer dizer dados reais; nas outras, 'a ler quando conectar'. Trocar de aba limpa os filtros da tela, menos o dia.",
            de_onde="Os tipos de cada aplicação são texto fixo (MARIA_TIPOS e OUTRAS em pages/por_aplicacao.py).",
            por_dentro="_abas(); o clique vira Escolha(app) em proxima(), que descarta fluxo, dia da semana, motivo e comparação; o período e o horário ficam.",
        ),
        Quadro(
            nome="FLUXO e FILTROS ATIVOS",
            mostra=(
                "Na linha FLUXO, os botões Todos os fluxos, Pessoa presa, Violência doméstica e Plano de saúde, cada um com o número de conversas. "
                "Na linha FILTROS ATIVOS, o período (ou o botão 'Período' com x, quando não é o de 30 dias), o horário, o motivo, o dia e o "
                "dia da semana escolhidos, cada um com x, e Limpar filtros. À direita, 'Comparar com o período anterior' e 'Copiar link'."
            ),
            como_ler=(
                "Clicar num fluxo mostra só ele; clicar de novo, ou em Todos os fluxos, tira. O x tira um filtro; Limpar filtros tira todos, "
                "inclusive o dia e o horário, e volta aos 30 dias. O número de cada fluxo é do período inteiro e não muda com os outros filtros. "
                "'Comparar com o período anterior' (desligado por padrão) mostra nos medidores Conversas, Verde aceitou e Concluídas na Maria "
                "a diferença para o mesmo número de dias logo antes, com os mesmos filtros e o mesmo horário. Só funciona com até 15 dias, "
                "porque os logs guardam 30. 'Copiar link' copia o endereço, que guarda os filtros."
            ),
            de_onde="O número de cada fluxo soma as conversas que começaram nos dias do período, pelos logs de produção.",
            por_dentro=(
                "_filtros(): por_fluxo soma h.comecaram dos dias do período; os fluxos vêm na ordem de NOME_DO_FLUXO, fluxo novo no fim. "
                "O estado fica em dcc.Store 'porapp-escolha' (Escolha: app, fluxo, sem, motivo, comparar); a hora fica só na régua. "
                "Comparação: _botao_comparar, _dias_do_recorte e conversas.anterior e variacao (as mesmas da Resultados e da Desempenho)."
            ),
        ),
        Quadro(
            nome="CONVERSAS",
            mostra="Quantas conversas começaram no recorte, com a média por dia e o dia recorde.",
            como_ler=(
                "O anel compara a média por dia com o recorde. O recorde é o dia com mais conversas nos 30 dias dos logs, só do fluxo escolhido; "
                "não muda com o período. Com a comparação ligada, aparece a diferença em porcentagem para o período anterior, sem cor: "
                "mais conversas não é bom nem ruim."
            ),
            de_onde="Dos logs de produção da Maria no CloudWatch, contados pelo Logs Insights hora a hora, na hora em que cada conversa começou.",
            por_dentro=(
                "_medidores: t.comecaram de _totais(valor, escolha, recorte); média = comecaram / dias com conversa; recorde = max de _por_dia(_base) "
                "(base só filtrada pelo fluxo). Consulta CONVERSAS_POR_HORA em dados/real.py, LIMITE_POR_HORA = 10000 linhas."
            ),
        ),
        Quadro(
            nome="VERDE ACEITOU",
            mostra="A parte das consultas ao Verde que o Verde aceitou no recorte, quantas de quantas e quantas foram recusadas ou deram erro.",
            como_ler=(
                "90% ou mais é 'dentro do normal'. Abaixo disso, fica âmbar com 'atenção': a Maria não está conseguindo consultar, e mais "
                "conversas vão para o atendimento humano. Com a comparação ligada, a diferença aparece em pontos percentuais: verde se subiu, "
                "vermelho se caiu."
            ),
            de_onde="Do evento de consulta ao Verde nos logs de produção, hora a hora: aceita é a consulta com sucesso; recusada, a resposta 401 ou 403.",
            por_dentro=(
                "_verde(valor, recorte) sobre VERDE_POR_HORA; VERDE_NORMAL = 0.9. Segue período, dia, hora e dia da semana, mas não o fluxo: "
                "a consulta não separa por fluxo."
            ),
        ),
        Quadro(
            nome="CONCLUÍDAS NA MARIA",
            mostra="A parte das conversas do recorte que a Maria concluiu sozinha, com a parte do atendimento humano e a das que pararam no meio.",
            como_ler=(
                "Quanto mais alta, melhor. Atendimento humano alto pede olhar os motivos, mais abaixo; muitas paradas no meio podem indicar "
                "pergunta difícil ou demora. Com a comparação ligada, a diferença aparece em pontos percentuais: verde se subiu, vermelho se caiu."
            ),
            de_onde="Dos logs de produção: concluída é a conversa que terminou sem motivo de atendimento humano; parada, a que não terminou.",
            por_dentro="Totais.concluidas = max(terminaram menos humano, 0); humano = encerramentos com motivoHandoff; pararam = sem_resposta + pararam. Tudo pela hora em que a conversa começou.",
        ),
        Quadro(
            nome="CREDENCIAL DO VERDE",
            mostra="Quanto falta da validade da credencial do Verde: a parte que resta, quantos dias de quantos e até quando vale.",
            como_ler="Com mais de 14 dias, fica dourado: 'renova perto do fim'. Com 14 dias ou menos, fica âmbar: 'vence em menos de 14 dias'. É sempre de agora, não muda com filtro.",
            de_onde="Do log da conferência diária da credencial (uma rotina do GitHub) e do log de renovação do Visor. O Visor nunca lê a credencial em si.",
            por_dentro=(
                "_medidor_da_credencial: restam = (valida_ate menos agora).days; total = valida_ate menos emitida_em, ou 30 sem a emissão; "
                "CREDENCIAL_PERTO = 14 dias. Fonte: verificar-token-verde.yml (linha 'status atual') e /ecs/visor-maria/renovador."
            ),
        ),
        Quadro(
            nome="Fluxo do atendimento",
            mostra=(
                "Um desenho em três colunas: ONDE SE DECIDIU (a etapa), O QUE ACONTECEU (o motivo) e RESULTADO (atendimento humano, "
                "pararam no meio ou concluída na Maria). A largura de cada faixa é a quantidade de conversas."
            ),
            como_ler=(
                "Vermelho é falha do Verde; âmbar é o que a pessoa não tinha ou não confirmou; verde escuro é concluída. "
                "Clicar num motivo do meio faz o calendário, o hora a hora e o mês e hora mostrarem só ele; clicar de novo tira."
            ),
            de_onde="Dos logs de produção: os motivos contam na hora em que a conversa terminou; concluídas e paradas, na hora em que começou.",
            por_dentro=(
                "_fluxo_do_atendimento e _desenho_do_fluxo (SVG em base64 com botões transparentes por cima). Etapas em ETAPA_DO_MOTIVO "
                "(Consulta ao Verde, Análise do processo, Pedido do RG, Número do processo, Outros motivos); cores em TOM_DO_MOTIVO; "
                "nomes curtos em NOME_CURTO. Consulta MOTIVOS_POR_HORA."
            ),
        ),
        Quadro(
            nome="Mapa da Maria",
            mostra=("Como cada parte da Maria está agora: WhatsApp, Tykhe, a Maria no meio, Verde, Modelo de IA, Banco e Email NUDECON, ligados por linhas."),
            como_ler=(
                "Verde escuro funciona; âmbar pede atenção; vermelho está fora; cinza é sem uso hoje ou sem leitura. A linha até uma parte com problema "
                "fica tracejada e se mexe. Não muda com nenhum filtro."
            ),
            de_onde=(
                "WhatsApp: envios e falhas de hoje nos logs. Tykhe: se houve conversa hoje. Maria: containers saudáveis no balanceador. "
                "Verde: consultas aceitas hoje (abaixo de 90% pede atenção). Modelo de IA: falhas de hoje. Banco: métrica na última hora. "
                "Email NUDECON: erros da função em 7 dias."
            ),
            por_dentro=(
                "_nos(dados) e svg_do_mapa(); leituras envios_do_whatsapp e erros_da_ia (hoje), saude_servico, resumo_do_dia, aplicacoes_da_dgd "
                "e maria_por_hora. A Tykhe não é lida: 'funciona' é haver conversa começada hoje."
            ),
        ),
        Quadro(
            nome="Conversas por dia",
            mostra="Um calendário dos 30 dias dos logs, uma coluna por semana, de segunda a domingo, com o número de conversas em cada dia.",
            como_ler=(
                "Quanto mais escuro, mais conversas. Dias fora do período ficam tracejados e não clicam. Os dias marcados são dias do 401 do Verde. "
                "Clicar num dia mostra a tela toda só dele; clicar de novo tira."
            ),
            de_onde="Dos logs de produção hora a hora, somados por dia. A marca do Verde vai no dia em que mais de 10% das consultas foram recusadas.",
            por_dentro=(
                "_calendario e _grade_do_calendario; o clique vai a escolher() com o = 'dia' e dia_escolhido() grava o filtro de dia da tela "
                "(componentes/filtro_de_dia). Cinco tons em TONS. _dias_do_verde_recusando: recusadas / total > 0,1."
            ),
        ),
        Quadro(
            nome="Hora a hora",
            mostra="Uma barra para cada hora do dia, de 0h a 23h, com as conversas do recorte, e a hora de pico.",
            como_ler=(
                "Clicar numa barra mostra a tela só daquela hora, em todos os dias do recorte; clicar de novo tira. A hora escolhida vai para "
                "o botão do horário, no alto, e as barras da faixa ficam marcadas; as outras barras continuam à vista, para comparar. "
                "Com um dia ou um dia da semana escolhido, as barras viram média por dia e uma marca mostra a média por dia do período inteiro."
            ),
            de_onde="Dos logs de produção, pela hora de Brasília em que cada conversa começou.",
            por_dentro=(
                "_hora_a_hora: o recorte sem a hora (passa(com_hora=False)); comparar = dia ou dia da semana escolhido; divisor = dias do "
                "recorte; media = soma por hora / dias do período. O clique vira (h, h+1) na régua por horas_depois()."
            ),
        ),
        Quadro(
            nome="Mês e hora",
            mostra=("Uma grade de dia da semana por hora, com o total de cada dia da semana, para o mês do título. Embaixo, o horário de mais movimento."),
            como_ler=(
                "Quanto mais escuro o quadradinho, mais conversas. Clicar no nome do dia da semana mostra só aquele dia; clicar num quadradinho, "
                "aquele dia da semana naquela hora (a hora vai para o botão do horário). Clicar de novo tira os dois."
            ),
            de_onde="Dos logs de produção, só os dias do mês do título que estão no período e nos 30 dias dos logs.",
            por_dentro="_semana_e_hora: mês = o do período quando a escolha é Mês, senão o mês de hoje; grade[weekday][hora] sobre _base().",
        ),
        Quadro(
            nome="Maiores motivos",
            mostra="Os três motivos que mais levaram conversas ao atendimento humano no recorte, com o número e a parte de cada um.",
            como_ler=(
                "O primeiro cartão é onde há mais a ganhar. Clicar num cartão faz o calendário e os gráficos de hora mostrarem só aquele motivo. "
                "Sem motivo, o cartão vazio diz por quê."
            ),
            de_onde="Dos logs de produção: o motivo registrado quando a conversa vai para o atendimento humano, contado na hora em que a conversa começou (desde 11/12), como o atendimento humano.",
            por_dentro="_maiores_motivos: motivos.most_common(3) de _motivos(valor, escolha, recorte); nomes em NOME_DO_CARTAO, cores em COR_DO_CARTAO.",
        ),
        Quadro(
            nome="Aba de outra aplicação",
            mostra=(
                "Nas abas Email NUDECON, Autoriza Maria, Painéis Analíticos e CoiLab Web: o quadro SITUAÇÃO, 'Ainda não conectada ao Visor', "
                "as fontes previstas, quatro medidores com '[n]' e o quadro Tendência vazio."
            ),
            como_ler="Nada aqui é número: é o lugar de cada número e de onde ele virá quando a aplicação for conectada.",
            de_onde="Texto fixo da tela, com as fontes declaradas para cada aplicação (logs da Lambda, SES, logs do Django, GOV.BR, BigQuery, banco do CoiLab).",
            por_dentro="_outra(dados, chave) sobre OUTRAS; o gráfico é blocos.grafico_a_ler().",
        ),
        Quadro(
            nome="De onde vem cada número",
            mostra="No pé da tela, a lista que abre com cada fonte usada, o nome técnico e o atraso.",
            como_ler="Use para conferir um número ou saber de que hora ele é.",
            de_onde="Cada leitura carrega a sua fonte (dados/fontes.py).",
            por_dentro="lista_de_fontes(dados.todas(), dados.agora), refeita no callback atualizar.",
        ),
    ),
    tarefas=(
        Tarefa(
            "Ver só um horário (por exemplo, das 14h às 16h)",
            (
                "No canto direito do topo, clique no botão do horário ('Dia todo').",
                "Na régua, clique na hora das 14h e arraste até a das 15h; solte. Para uma hora só, clique nela, ou clique na barra dela no Hora a hora.",
                "A tela toda passa a contar só essa faixa, em todos os dias do período. 'Horário 14h às 16h' aparece em FILTROS ATIVOS.",
                "Para voltar, clique no x do horário, em Limpar filtros, ou em 'Dia todo' na régua.",
            ),
        ),
        Tarefa(
            "Comparar com o período anterior",
            (
                "Escolha um período de até 15 dias, por exemplo 7 dias.",
                "Em FILTROS ATIVOS, clique em 'Comparar com o período anterior'.",
                "Os medidores Conversas, Verde aceitou e Concluídas na Maria mostram a diferença para os 7 dias antes, com os mesmos filtros.",
                "Para tirar, clique de novo no botão ('Comparando com ...').",
            ),
        ),
        Tarefa(
            "Ver só um fluxo",
            (
                "Na linha FLUXO, clique no fluxo, por exemplo Pessoa presa.",
                "Os medidores, o fluxo do atendimento, os gráficos e os maiores motivos passam a ser só dele.",
                "Para voltar, clique de novo no fluxo ou em Todos os fluxos.",
            ),
        ),
        Tarefa(
            "Ver um dia só",
            (
                "No quadro Conversas por dia, clique no dia.",
                "Uma faixa no topo avisa que a tela toda é só daquele dia.",
                "Para tirar, clique de novo no dia, no x de 'Dia' em FILTROS ATIVOS ou em Tirar o filtro na faixa.",
            ),
        ),
        Tarefa(
            "Descobrir os horários de mais movimento",
            (
                "Olhe o Hora a hora: a nota embaixo diz a hora de pico. A régua do botão do horário mostra o mesmo, em barras claras.",
                "No Mês e hora, a legenda diz o dia da semana e a hora com mais conversas.",
                "Clique num quadradinho para ver a tela só naquele dia da semana e hora.",
            ),
        ),
        Tarefa(
            "Ver quando acontece um motivo de atendimento humano",
            (
                "No Fluxo do atendimento, clique no motivo da coluna do meio, ou num cartão dos Maiores motivos.",
                "O calendário, o Hora a hora e o Mês e hora passam a contar só esse motivo.",
                "Clique de novo no motivo, ou no x em FILTROS ATIVOS, para tirar.",
            ),
        ),
    ),
    perguntas=(
        Pergunta(
            "O título diz Visão geral. Estou na tela certa?",
            "Sim. O título grande desta tela é Visão geral, como no desenho, e a linha de cima diz 'MARIA · GESTÃO · POR APLICAÇÃO'. "
            "A outra Visão geral, com todas as aplicações, é o primeiro item do menu.",
        ),
        Pergunta(
            "O que quer dizer cada motivo de atendimento humano?",
            "RG não encontrado: o Verde não achou a pessoa pelo RG. Falha do Verde: a consulta ao Verde falhou. Origem não atendida: o processo é "
            "de uma origem que a Maria não atende. Fora do perfil: a pessoa presa não está no perfil atendido. RG inválido: o RG veio num formato "
            "que não serve. Nome não confirmado: a pessoa não confirmou o nome. Sem o número: a pessoa não tinha o número do processo.",
        ),
        Pergunta(
            "Por que só aparecem motivos de Pessoa presa?",
            "Porque, pelo que o Visor lê, só o fluxo Pessoa presa registra o motivo quando a conversa vai para o atendimento humano. "
            "Nos outros fluxos aparecem só concluídas e paradas.",
        ),
        Pergunta(
            "O que é bom nesta tela?",
            "Concluídas na Maria alta, Verde aceitou com 90% ou mais, credencial com mais de 14 dias e o Mapa da Maria todo verde escuro.",
        ),
        Pergunta(
            "Por que tem conversa de hoje em pararam no meio?",
            "Conversa que ainda está acontecendo conta como parada no meio até terminar. Por isso, hoje, essa parte costuma ser maior.",
        ),
        Pergunta(
            "Por que o total do Mês e hora é menor que o de Conversas por dia?",
            "O Mês e hora conta só os dias do mês do título. Se o período pega dois meses, os dias do outro mês ficam de fora dele.",
        ),
    ),
    termos=(
        "conversa",
        "fluxo",
        "concluida_na_maria",
        "atendimento_humano",
        "motivo_do_atendimento_humano",
        "pararam_no_meio",
        "verde",
        "credencial_do_verde",
        "recusa_401_403",
        "incidente_do_verde",
        "tykhe",
        "nudecon",
        "modelo_de_ia",
        "periodo",
        "filtro_de_dia",
        "recorte",
        "leitura",
        "cinza_sem_leitura",
        "de_onde_vem_cada_numero",
        "log",
        "cloudwatch",
        "logs_insights",
        "producao",
        "container",
        "balanceador",
        "banco_rds",
    ),
    cuidados=(
        "As abas Email NUDECON, Autoriza Maria, Painéis Analíticos e CoiLab Web ainda não têm números: o '[n]' em cinza é o que o Visor não lê.",
        "Os logs guardam 30 dias. Com um período maior, aparece um aviso e os números cobrem só esses dias.",
        "O filtro de motivo muda só o calendário, o Hora a hora e o Mês e hora; os medidores e o Fluxo do atendimento continuam com todos os motivos.",
        "O Verde aceitou não separa por fluxo: escolher um fluxo não muda esse medidor.",
        "A credencial do Verde e o Mapa da Maria são sempre de agora e não mudam com o dia nem com o horário escolhidos.",
        "A comparação só aparece com até 15 dias no período: os logs guardam 30, e o período anterior precisa caber neles.",
        "No Mapa, a Tykhe não é lida de verdade: ela aparece funcionando quando houve conversa hoje. O cinza da legenda diz 'sem uso hoje', mas também cobre 'sem leitura'.",
    ),
    codigo=(
        "pages/por_aplicacao.py: layout, corpo, Escolha e proxima (filtros da tela, clicar de novo tira), ler (Leituras), _filtros, _medidores, "
        "_medidor_da_credencial, _fluxo_do_atendimento e _desenho_do_fluxo, _nos e svg_do_mapa, _calendario, _hora_a_hora, _semana_e_hora, "
        "_maiores_motivos, _outra. Leituras de produção: maria_por_hora (três consultas ao Logs Insights em paralelo: CONVERSAS_POR_HORA, "
        "MOTIVOS_POR_HORA e VERDE_POR_HORA, hora de Brasília, 30 dias), credencial, saude_servico, resumo_do_dia, aplicacoes_da_dgd, "
        "erros_da_ia e envios_do_whatsapp de hoje; via dados/telas.ler_ja e cache em disco (dados/cache.py). O filtro de dia é "
        "componentes/filtro_de_dia (tela 'porapp'); o período é componentes/intervalo e o horário, componentes/regua ('porapp-horas'); "
        "os outros filtros ficam no dcc.Store 'porapp-escolha'. Atualiza a cada minuto (relogio)."
    ),
    apelidos=("dia a dia da maria", "visão da maria", "mapa da maria", "calendário de conversas", "maria geral"),
)


# ── Resultados ───────────────────────────────────────────────────────────────

RESULTADOS = Tela(
    chave="/resultados",
    nome="Resultados",
    onde_fica="No menu, aperte Gestão no topo e escolha Resultados, o terceiro item. No celular, o menu abre pelo botão Menu.",
    em_uma_frase="Como terminam as conversas de cada fluxo da Maria, semana a semana, por que vão ao atendimento humano e o efeito do incidente do Verde.",
    para_quem=(
        "Gestão e coordenação: para medir o resultado de cada fluxo, ver se uma mudança melhorou a semana seguinte e escolher qual motivo atacar primeiro."
    ),
    quando_usar="Ao avaliar um fluxo, depois de uma mudança na Maria ou num incidente do Verde, e ao decidir prioridades de melhoria.",
    quadros=(
        Quadro(
            nome="Título e PERÍODO",
            mostra=(
                "A linha 'MARIA · GESTÃO · RESULTADOS', o título 'Resultados · Fluxos da Maria' e, à direita, o botão do PERÍODO, que abre "
                "os atalhos e dois meses lado a lado: o primeiro clique marca o começo, o segundo, o fim. A tela abre em 30 dias."
            ),
            como_ler="O título muda com a aba: envios no Email NUDECON, logins no Autoriza Maria, cargas nos Painéis e projetos e tarefas no CoiLab.",
            de_onde="O período é montado na hora, pelo horário de Brasília; os dados vêm dos logs, que guardam 30 dias. O endereço da página guarda o período.",
            por_dentro="_sobretitulo e _titulo (TITULO por aplicação); componentes/intervalo (registrar com com_ligados=False).",
        ),
        Quadro(
            nome="Abas das aplicações",
            mostra="Uma aba por aplicação e a linha O QUE É PRÓPRIO DELA: Fluxos na Maria, Envios, Logins, Cargas dos painéis ou Projetos e tarefas nas outras.",
            como_ler="Só a Maria tem dados reais (bolinha verde). Trocar de aba limpa os filtros da tela, menos o dia.",
            de_onde="Texto fixo da tela (OUTRAS em pages/resultados.py).",
            por_dentro="_abas(); o clique vira Escolha(app) em proxima().",
        ),
        Quadro(
            nome="FILTROS ATIVOS",
            mostra=(
                "O período (com x quando não é o de 30 dias) e um botão com x para cada filtro escolhido: fluxo, dia, trecho e motivo, mais o "
                "botão Limpar. À direita, 'Comparar com o período anterior' e 'Copiar link'."
            ),
            como_ler=(
                "O x tira um filtro; Limpar tira todos, inclusive o dia e o período. Clicar de novo no mesmo ponto também tira. 'Comparar' põe em "
                "cada fluxo a diferença para o mesmo número de dias logo antes: conversas em %, concluídas em pontos (p.p.), verde se melhorou e "
                "vermelho se piorou. Só funciona até 15 dias, porque o registro guarda 30. 'Copiar link' copia o endereço com o período."
            ),
            de_onde="Os filtros ficam guardados na própria tela, enquanto ela está aberta.",
            por_dentro="_filtros(), anterior() e variacao(); estado em dcc.Store 'result-escolha' (Escolha: app, fluxo, trecho 'AAAA-MM-DD:AAAA-MM-DD', motivo, comparar).",
        ),
        Quadro(
            nome="Cartões dos fluxos",
            mostra=(
                "Um cartão por fluxo (Pessoa presa, Violência doméstica, Plano de saúde): quantas conversas, uma barra com concluídas, "
                "atendimento humano e pararam, e a parte de cada uma."
            ),
            como_ler=(
                "Verde escuro é concluída na Maria, dourado é atendimento humano, cinza é pararam. Clicar num cartão filtra a tela por aquele fluxo "
                "e mostra 'filtrando'. Um fluxo sem conversa diz 'nenhuma conversa na produção no período'."
            ),
            de_onde="Dos logs de produção da Maria, contados hora a hora e somados por dia, no dia em que cada conversa começou.",
            por_dentro=(
                "_fluxos: conversas.somar(conversas.por_dia(valor, fluxo), dias) para cada fluxo de NOME_DO_FLUXO mais os novos vistos. "
                "Dias do recorte: o dia escolhido, senão o trecho, senão os dias do período que os logs guardam (_dias_do_recorte)."
            ),
        ),
        Quadro(
            nome="Semana a semana",
            mostra=(
                "Uma linha por trecho do período, cada uma com a barra de como terminaram as conversas, a parte concluída e o número de conversas. "
                "Com 14 dias ou menos, vira Dia a dia, uma linha por dia."
            ),
            como_ler=(
                "A porcentagem fica vermelha quando está mais de 4 pontos abaixo da média do período. A data fica vermelha nos dias do 401 do Verde. "
                "Clicar num trecho filtra a tela por ele."
            ),
            de_onde="Dos logs de produção, somados em trechos de 7 dias a partir do primeiro dia do período (o último pode ser menor).",
            por_dentro=(
                "_trechos: passo 1 se len(dias) <= 14, senão 7; abaixo = pc < media menos 4; incidente = algum dia em "
                "conversas.dias_do_verde_recusando. Segue o fluxo, mas não o dia escolhido (FILTRADO/DE_AGORA da tela)."
            ),
        ),
        Quadro(
            nome="Por que foram ao atendimento humano",
            mostra="Cada motivo registrado ao encaminhar, do maior para o menor, com o número e uma barra, e o total no recorte.",
            como_ler=(
                "O motivo do topo é o que mais pesa. Clicar num motivo filtra a tela: a Semana a semana passa a mostrar os casos dele em cada trecho "
                "e o gráfico do 401 mostra quanto ele pesou."
            ),
            de_onde="Dos logs de produção: o motivo registrado no fim da conversa que vai para o atendimento humano, contado no dia em que a conversa começou (desde 11/12): o total bate com o atendimento humano dos fluxos.",
            por_dentro="_motivos: conversas.somar_motivos(conversas.motivos_por_dia(valor, fluxo), dias); nomes e cores em conversas.MOTIVOS_DO_DESENHO.",
        ),
        Quadro(
            nome="Antes, durante e depois do 401",
            mostra=(
                "Três pontos ligados por uma linha: antes do 401, durante (os dias do incidente) e depois. Cada ponto mostra a parte concluída na Maria; "
                "com um motivo escolhido, a parte das idas ao atendimento humano por aquele motivo."
            ),
            como_ler=(
                "O ponto do meio fica vermelho. Se ele cai e o depois volta ao nível do antes, a Maria se recuperou do incidente. "
                "Clicar num ponto filtra a tela por aquele trecho."
            ),
            de_onde=(
                "O incidente é a maior sequência de dias seguidos em que o Verde recusou a credencial em mais de 10% das consultas, "
                "dentro do período e dos 30 dias dos logs."
            ),
            por_dentro=(
                "_incidente e _partes_do_incidente; conversas.maior_sequencia(conversas.dias_do_verde_recusando(valor)), RECUSA_QUE_MARCA = 0.1, "
                "a sequência mais nova no empate. Segue fluxo e motivo, não o dia nem o trecho."
            ),
        ),
        Quadro(
            nome="MAIOR ALAVANCA",
            mostra="O cartão dourado com o motivo que mais leva ao atendimento humano no recorte, quantas idas de quantas e a parte dele.",
            como_ler="É onde mexer primeiro para a Maria concluir mais sozinha. Com um motivo escolhido, o cartão vira MOTIVO ESCOLHIDO e mostra esse motivo.",
            de_onde="A mesma contagem do quadro Por que foram ao atendimento humano.",
            por_dentro="_alavanca: contagem.most_common(1); barra de 30 blocos proporcional a n / total.",
        ),
        Quadro(
            nome="Aba de outra aplicação",
            mostra="Nas outras abas: o aviso de que a aplicação ainda não está conectada, três cartões com '[n]', um gráfico por dia vazio e uma lista de etapas com '[n]'.",
            como_ler="Nada aqui é número: é o lugar de cada número e a fonte de onde ele virá.",
            de_onde="Texto fixo da tela, com a fonte prevista de cada aplicação (logs da Lambda e SES, logs do Django e GOV.BR, BigQuery, banco do CoiLab).",
            por_dentro="_outra(dados, chave) sobre OUTRAS; o gráfico é blocos.grafico_a_ler().",
        ),
        Quadro(
            nome="De onde vem cada número",
            mostra="No pé da tela, a lista que abre com cada fonte usada, o nome técnico e o atraso.",
            como_ler="Use para conferir um número ou saber de que hora ele é.",
            de_onde="A tela usa uma leitura só: as conversas da Maria hora a hora, dos logs de produção.",
            por_dentro="lista_de_fontes(dados.todas()) com fonte_maria_por_hora(Ambiente.PRODUCAO).",
        ),
    ),
    tarefas=(
        Tarefa(
            "Ver o resultado de um fluxo só",
            (
                "Clique no cartão do fluxo, por exemplo Violência doméstica.",
                "A Semana a semana, os motivos, o 401 e a maior alavanca passam a ser só dele.",
                "Clique de novo no cartão, ou no x em FILTROS ATIVOS, para tirar.",
            ),
        ),
        Tarefa(
            "Comparar antes, durante e depois do incidente do Verde",
            (
                "Olhe o quadro Antes, durante e depois do 401.",
                "Compare o ponto vermelho do meio com os dois dos lados.",
                "Clique no ponto do meio para ver os fluxos e os motivos só daqueles dias.",
            ),
        ),
        Tarefa(
            "Acompanhar um motivo ao longo das semanas",
            (
                "No quadro Por que foram ao atendimento humano, clique no motivo.",
                "Na Semana a semana, a direita de cada linha passa a mostrar os casos desse motivo.",
                "No gráfico do 401, cada ponto passa a mostrar a parte desse motivo nas idas ao atendimento humano.",
            ),
        ),
        Tarefa(
            "Ver uma semana específica",
            (
                "Na Semana a semana, clique na linha da semana.",
                "Os cartões dos fluxos, os motivos e a maior alavanca passam a ser só daquela semana.",
                "Clique de novo na linha para voltar ao período inteiro.",
            ),
        ),
    ),
    perguntas=(
        Pergunta(
            "O que é o 401 do Verde?",
            "São os dias em que o Verde recusou a credencial da Maria (respostas 401 ou 403) em mais de 1 a cada 10 consultas. "
            "Sem conseguir consultar, a Maria manda mais conversas para o atendimento humano.",
        ),
        Pergunta(
            "Por que uma semana aparece em vermelho?",
            "Há dois vermelhos. Na porcentagem: a semana concluiu mais de 4 pontos abaixo da média do período. Na data: a semana teve dia do 401 do Verde.",
        ),
        Pergunta(
            "Por que os outros fluxos não têm motivos?",
            "Pelo que o Visor lê, só o fluxo Pessoa presa registra o motivo ao encaminhar. Nos outros, o cartão avisa 'motivos só são registrados em Pessoa presa'.",
        ),
        Pergunta(
            "Estes números batem com os da Por aplicação?",
            "Sim, saem da mesma leitura dos logs e das mesmas contas da tela Desempenho do atendimento. Com a Visão geral podem diferir um pouco, "
            "porque lá como a conversa terminou conta no dia em que terminou.",
        ),
        Pergunta(
            "Por que escolher uma semana tira o dia escolhido?",
            "O trecho e o dia cortam a mesma coisa, os dias da tela. Escolher um trecho troca o dia por ele.",
        ),
        Pergunta(
            "O que é bom nesta tela?",
            "Concluídas altas em cada fluxo, poucas semanas em vermelho e, depois de um incidente do Verde, o ponto do depois de volta ao nível do antes.",
        ),
    ),
    termos=(
        "fluxo",
        "conversa",
        "concluida_na_maria",
        "atendimento_humano",
        "motivo_do_atendimento_humano",
        "pararam_no_meio",
        "verde",
        "recusa_401_403",
        "incidente_do_verde",
        "maior_alavanca",
        "periodo",
        "filtro_de_dia",
        "recorte",
        "cinza_sem_leitura",
        "de_onde_vem_cada_numero",
        "log",
        "logs_insights",
        "producao",
    ),
    cuidados=(
        "As abas das outras aplicações ainda não têm números: o '[n]' em cinza é o que o Visor não lê.",
        "A Semana a semana e o gráfico do 401 seguem o período inteiro, mesmo com um dia ou um trecho escolhido.",
        "Os logs guardam 30 dias: um período maior mostra aviso, e trechos antigos ficam de fora.",
        "Os motivos só existem no fluxo Pessoa presa.",
        "Conversa ainda em andamento conta como parada até terminar.",
        "A tela não tem calendário para escolher o dia: o filtro de dia só chega por link. Na Dia a dia, clicar num dia escolhe um trecho de um dia.",
    ),
    codigo=(
        "pages/resultados.py: layout, corpo, Escolha e proxima (clicar de novo tira; o trecho tira o dia), ler, _fluxos, _trechos, _motivos, "
        "_incidente e _partes_do_incidente, _alavanca, _outra. As contas ficam em componentes/conversas.py (por_dia, motivos_por_dia, somar, "
        "somar_motivos, dias_do_verde_recusando, maior_sequencia, pc, parte), as mesmas da tela Desempenho do atendimento. Uma leitura só: "
        "maria_por_hora(Ambiente.PRODUCAO) via dados/telas.ler_ja, com cache em disco. Filtro de dia da tela 'resultados'; os outros no dcc.Store "
        "'result-escolha'. Atualiza a cada minuto (relogio)."
    ),
    apelidos=("fluxos da gestão", "resultado dos fluxos", "incidente do verde", "maior alavanca", "semana a semana"),
)


TELAS: tuple[Tela, ...] = (VISAO_GERAL, POR_APLICACAO, RESULTADOS)


TERMOS: dict[str, Termo] = {
    "conversa": Termo(
        "Conversa",
        "Cada vez que alguém procura a Defensoria pela Maria, no WhatsApp, e começa um atendimento. Conta no dia e na hora em que começou, mesmo que termine depois.",
        "Um chatId com o evento atendimento_criado nos logs. Nas telas Por aplicação e Resultados, CONVERSAS_POR_HORA agrupa por fluxoId e chatId "
        "e conta a conversa na hora (Brasília) do primeiro evento; só contagens, o chatId nunca sai da consulta.",
    ),
    "fluxo": Termo(
        "Fluxo",
        "O assunto da conversa, que define as perguntas que a Maria faz. São três: Pessoa presa, Violência doméstica e Problemas com plano de saúde.",
        "Campo fluxoId (um código) dos eventos; os nomes ficam em NOME_DO_FLUXO (dados/modelo.py). Fluxo novo aparece como 'Fluxo' mais o começo do código.",
    ),
    "atendimento_humano": Termo(
        "Atendimento humano",
        "Quando a Maria não consegue resolver sozinha e a conversa vai para o atendimento humano, com alguém da equipe da Defensoria. Fica registrado o motivo.",
        "Por aplicação e Resultados: atendimento_finalizado com motivoHandoff. Visão geral: destino atendimento_humano no encerramento, "
        "mais as triagens que mandam direto (orquestrador_finalizado_sem_fluxo e orquestrador_inconsistencia).",
    ),
    "motivo_do_atendimento_humano": Termo(
        "Motivo do atendimento humano",
        "A razão registrada quando a conversa vai para o atendimento humano, como 'RG não encontrado no Verde' ou 'Sem o número do processo'. "
        "Pelo que o Visor lê, só o fluxo Pessoa presa registra motivo.",
        "Campo motivoHandoff do atendimento_finalizado; nomes em NOME_DO_DESFECHO (dados/modelo.py) e os curtos do canvas em NOME_CURTO, "
        "NOME_DO_CARTAO e conversas.MOTIVOS_DO_DESENHO.",
    ),
    "concluida_na_maria": Termo(
        "Concluída na Maria",
        "A conversa terminou sem ir para o atendimento humano: a Maria resolveu sozinha. É o número que a gestão quer ver subir.",
        "Por aplicação e Resultados: terminaram menos humano, pela hora em que a conversa começou. Visão geral: encerramentos com destino da Maria "
        "(agendamento ou vazio), pelo dia em que terminaram, sem sessão expirada nem saída manual.",
    ),
    "pararam_no_meio": Termo(
        "Pararam no meio",
        "A conversa começou mas não terminou: a pessoa não respondeu nada, ou parou depois de algumas respostas. Conversa ainda em andamento também conta aqui até terminar.",
        "Conversas sem atendimento_finalizado: sem_resposta (nenhuma resposta_recebida) mais pararam (uma ou mais respostas).",
    ),
    "verde": Termo(
        "Verde",
        "O sistema da Defensoria que a Maria consulta para achar a pessoa e o processo. Se a consulta falha, a conversa vai para o atendimento humano.",
        "Evento verde_chamada nos logs (campos resultado, status, chamada). Aceita: resultado = sucesso. Recusada: status 401 ou 403. O resto conta como outra.",
    ),
    "credencial_do_verde": Termo(
        "Credencial do Verde",
        "A chave de acesso que a Maria usa para consultar o Verde. Tem prazo de validade; com 14 dias ou menos para vencer, o Visor pede atenção.",
        "A validade vem do log da conferência diária (verificar-token-verde.yml, linha 'status atual') e do log de renovação do Visor "
        "(/ecs/visor-maria/renovador, evento renovacao_verde). O Visor nunca lê o segredo.",
    ),
    "recusa_401_403": Termo(
        "Recusa 401 ou 403",
        "Quando o Verde responde que não aceita a credencial da Maria. 401 e 403 são os códigos dessa resposta.",
        "status 401 (não autenticado) ou 403 (proibido) no evento verde_chamada; VERDE_POR_HORA conta como recusadas.",
    ),
    "incidente_do_verde": Termo(
        "Incidente do Verde (o 401)",
        "Os dias seguidos em que o Verde recusou a credencial em mais de 1 a cada 10 consultas. Nesses dias, mais conversas vão para o atendimento humano.",
        "conversas.dias_do_verde_recusando (recusadas / total > 0,1, RECUSA_QUE_MARCA) e maior_sequencia (a sequência mais longa, a mais nova no empate).",
    ),
    "tykhe": Termo(
        "Tykhe",
        "A plataforma que recebe as mensagens do WhatsApp e as passa para a Maria. No Mapa da Maria, fica entre o WhatsApp e a Maria.",
        "O Visor não lê a Tykhe: no mapa, 'funciona' quer dizer que houve conversa começada hoje nos logs da Maria.",
    ),
    "nudecon": Termo(
        "NUDECON",
        "O núcleo da Defensoria que recebe por email os casos de plano de saúde que a Maria encaminha. O Email NUDECON é a aplicação que faz esse envio.",
        "Função Lambda maria-email-nudecon, na Virgínia; o Visor lê chamadas e erros em 7 dias. Entrega e devolução viriam do SES, ainda não conectado.",
    ),
    "aplicacao_da_dgd": Termo(
        "Aplicação da DGD",
        "Um dos sistemas que o Visor acompanha: Maria, Email NUDECON, Autoriza Maria, Painéis Analíticos e CoiLab Web.",
        "ORDEM, NOMES e TIPOS em painel/aplicacoes.py; as peças de cada uma nas métricas em fontes.RECURSOS_DAS_APLICACOES.",
    ),
    "periodo": Termo(
        "Período",
        "O intervalo de dias que a tela mostra: Hoje, 7, 15 ou 30 dias, ou um mês inteiro, escolhido no canto direito do topo.",
        "painel/periodo.py (Escolha, montar, curto, descrever). O mês vai do dia 1 ao último, ou até hoje no mês corrente.",
    ),
    "filtro_de_dia": Termo(
        "Filtro de dia",
        "Escolher um dia só para a tela inteira. Uma faixa no topo diz o que mudou e o que continua sendo de agora, com o botão Tirar o filtro.",
        "componentes/filtro_de_dia.py: dcc.Store por tela, faixa no topo e o parâmetro ?dia=AAAA-MM-DD no endereço; só aceita dias dentro dos 30 dias dos logs.",
    ),
    "recorte": Termo(
        "Recorte",
        "Tudo o que está escolhido ao mesmo tempo: período, dia, fluxo, hora, dia da semana, trecho ou motivo. 'No recorte' quer dizer com todos esses filtros juntos.",
        "Recorte em pages/por_aplicacao.py (dias, dia, hora, sem); _dias_do_recorte em pages/resultados.py (dia, senão trecho, senão período nos logs).",
    ),
    "maior_alavanca": Termo(
        "Maior alavanca",
        "O motivo que mais leva conversas ao atendimento humano no recorte. É onde mexer primeiro para a Maria concluir mais sozinha.",
        "most_common(1) da contagem de motivos do recorte (resultados._alavanca).",
    ),
    "leitura": Termo(
        "Leitura",
        "Cada vez que o Visor busca um dado na fonte. Ao lado do número aparecem a fonte e a hora em que foi lido.",
        "Leitura[T] (dados/modelo.py) com estado OK, VAZIO ou INDISPONIVEL, a Fonte e lido_em; cache em disco (dados/cache.py), "
        "e a leitura vencida aparece por até 12 horas enquanto a nova é lida por trás.",
    ),
    "cinza_sem_leitura": Termo(
        "Cinza, [n] ou sem leitura",
        "O que aparece em cinza é o que o Visor ainda não lê. Não é zero, e não quer dizer problema na aplicação.",
        "'sem leitura' nos números dos cartões (painel/aplicacoes.py) vira '[n]'; nas abas não conectadas, blocos.grafico_a_ler(). Nenhum número inventado.",
    ),
    "de_onde_vem_cada_numero": Termo(
        "De onde vem cada número",
        "A lista no pé de cada tela que abre com um clique e mostra cada fonte usada, o nome técnico e o atraso, para conferir.",
        "blocos.lista_de_fontes: Fonte.nome, Fonte.identificador e Fonte.atraso (dados/fontes.py), com a hora da leitura.",
    ),
    "log": Termo(
        "Log",
        "O registro que a aplicação escreve a cada passo, como um diário. A Maria anota quando a conversa começa, quando a pessoa responde e quando termina.",
        "Grupos de log no CloudWatch Logs; os da Maria guardam 30 dias (retention_in_days nos .tf), por isso as telas cobrem no máximo 30 dias.",
    ),
    "cloudwatch": Termo(
        "CloudWatch",
        "O serviço da AWS que guarda os logs e as métricas, que são números medidos de tempo em tempo, das aplicações.",
        "CloudWatch Logs e CloudWatch Metrics (GetMetricData), em sa-east-1 e us-east-1.",
    ),
    "logs_insights": Termo(
        "Logs Insights",
        "A busca do CloudWatch que conta coisas dentro dos logs, como quantas conversas começaram em cada hora. Cobra pelo volume lido.",
        "StartQuery e GetQueryResults; o Visor lê até 8 consultas por vez (dados/telas.py), abaixo do limite de 30 simultâneas da conta.",
    ),
    "cost_explorer": Termo(
        "Cost Explorer",
        "O serviço da AWS que mostra quanto a conta gastou, como a fatura vai cobrar. Os números chegam com cerca de 1 dia de atraso.",
        "ce:GetCostAndUsage, métrica UnblendedCost; cada pedido custa US$ 0,01.",
    ),
    "producao": Termo(
        "Produção",
        "O ambiente onde a Maria atende de verdade quem procura a Defensoria. As telas da Gestão mostram a produção.",
        "Ambiente.PRODUCAO, em São Paulo (sa-east-1); os logs de produção somam o grupo antigo da Virgínia e o de São Paulo (fontes.GRUPO_DE_LOGS).",
    ),
    "release": Termo(
        "Release",
        "O ambiente de teste, igual ao da produção, onde cada versão é conferida antes de subir.",
        "Ambiente.RELEASE (homologação), alimentado pela branch staging.",
    ),
    "container": Termo(
        "Container",
        "A caixa onde a aplicação roda no servidor da AWS. Container saudável quer dizer que a Maria está no ar e respondendo.",
        "Tarefas do ECS atrás do balanceador; a saúde é a métrica HealthyHostCount do target group (AWS/ApplicationELB).",
    ),
    "balanceador": Termo(
        "Balanceador",
        "A porta de entrada que recebe os pedidos e os distribui entre os containers. O Visor pergunta a ele quantos containers estão saudáveis.",
        "Application Load Balancer; métrica HealthyHostCount, cerca de 1 minuto de atraso.",
    ),
    "banco_rds": Termo(
        "Banco (RDS)",
        "O banco de dados onde a aplicação guarda o que precisa. O Visor só sabe se ele está no ar.",
        "Amazon RDS; 'no ar' é ter mandado a métrica CPUUtilization na última hora (banco parado não manda).",
    ),
    "funcao_lambda": Termo(
        "Função (Lambda)",
        "Um pedaço de programa que a AWS roda só quando é chamado, como o envio de um email. O Visor conta as chamadas e os erros.",
        "AWS Lambda; métricas Invocations e Errors somadas em 7 dias (DIAS_DAS_APLICACOES).",
    ),
    "modelo_de_ia": Termo(
        "Modelo de IA",
        "A inteligência artificial que a Maria usa para entender e escrever mensagens. No Mapa da Maria, mostra quantas falhas teve hoje.",
        "Bedrock; as falhas são linhas de erro '[classificar] falha', '[desambiguar] falha', '[extrair] falha', '[reescrever] falha' e "
        "'[sumarizar] falha' nos logs (erros_da_ia).",
    ),
    "sao_paulo_e_virginia": Termo(
        "São Paulo e Virgínia",
        "As duas regiões da AWS que a DGD usa: São Paulo, onde a Maria roda, e Virgínia, nos Estados Unidos, onde ficam outras peças, como a função do email.",
        "sa-east-1 e us-east-1 (fontes.REGIAO, REGIAO_GLOBAL, RECURSOS_DAS_APLICACOES).",
    ),
}
