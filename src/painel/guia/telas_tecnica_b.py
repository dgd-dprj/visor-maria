"""O guia das telas Credenciais e prazos (/credencial), Observatório da IA (/ia) e QA (/qa), da visão Técnica."""

from __future__ import annotations

from painel.guia.modelo import Pergunta, Quadro, Tarefa, Tela, Termo

# ── Credenciais e prazos ─────────────────────────────────────────────────────

CREDENCIAIS = Tela(
    chave="/credencial",
    nome="Credenciais e prazos",
    onde_fica=("No menu, na visão Técnica (botão Técnica no topo do menu), o item Credenciais e prazos. No celular, o menu abre pelo botão Menu."),
    em_uma_frase=("Mostra tudo o que vence nas aplicações, em especial a credencial do Verde: quanto falta para vencer, quando renova e quem renova."),
    para_quem=(
        "A equipe técnica, para nenhuma credencial vencer sem renovar. A gestão, para saber se a Maria "
        "consegue consultar o Verde e se há risco de as consultas pararem."
    ),
    quando_usar=(
        "Numa olhada rápida todo dia; quando chegar um aviso da credencial por email, Telegram ou Notificações; "
        "e quando muitas conversas forem para o atendimento humano porque o Verde falhou."
    ),
    quadros=(
        Quadro(
            nome="Filtro dos gráficos",
            mostra="Uma faixa no topo que diz o que está filtrado: o dia escolhido no gráfico e a credencial escolhida.",
            como_ler=(
                "Sem filtro, ela só diz onde clicar. Com filtro, cada escolha vira uma etiqueta com um x para tirar, "
                "e o botão Limpar tira tudo. Clicar de novo no mesmo ponto também tira."
            ),
            de_onde="Não lê fonte nenhuma: guarda o que foi clicado na própria página do navegador.",
            por_dentro=(
                "_filtro() em pages/credencial.py. O estado fica no dcc.Store credenciais-escolha "
                "({filtro, cred, dia}); proxima() alterna: o mesmo valor clicado de novo volta a None; "
                "'tirar' limpa o dia, a credencial ou os dois. O id dos botões segue o padrão "
                "{'tipo': 'credenciais-clique', 'o', 'v', 'k'}. É um filtro próprio da tela, não o filtro_de_dia das outras."
            ),
        ),
        Quadro(
            nome="Resumo dos prazos",
            mostra=("Quatro cartões: Vencidas ou recusadas, Vencem em 30 dias, Renovação automática e Sem prazo conhecido."),
            como_ler=(
                "O bom é zero em Vencidas ou recusadas; acima de zero pede ação já. Vencem em 30 dias é normal para a "
                "credencial do Verde, que vale 30 dias e se renova sozinha. Sem prazo conhecido aparece em cinza: o Visor ainda não conta esse número."
            ),
            de_onde=(
                "Contados a partir das linhas da tabela Todas as credenciais. Vencidas ou recusadas soma as credenciais já "
                "vencidas e as recusas ainda abertas nos logs da Maria (consultas ao Verde com resposta 401 ou 403 sem "
                "nenhuma aceita depois). Renovação automática conta as linhas com rotina diária em Quem renova."
            ),
            por_dentro=(
                "_resumo(): vencidas = linhas com tom 'ruim' + incidentes com fim None (filtrados por bate(cred)); "
                "em_30 = linhas do grupo '30', que inclui as vencidas; automaticas = quem == 'rotina diária'. "
                "O cartão Sem prazo conhecido é fixo, _falta() ('[n]'), embora a tabela já conte o grupo 'sem'. "
                "Só o filtro de credencial muda os cartões; o dia não."
            ),
        ),
        Quadro(
            nome="O Verde aceitou a credencial?",
            mostra=(
                "Um gráfico de barras, uma por dia, com as consultas que a Maria de produção fez ao Verde: aceitas em verde, "
                "não aceitas em vermelho e erro ou sem resposta em cinza."
            ),
            como_ler=(
                "O bom é a barra quase toda verde. Vermelho quer dizer que o Verde recusou a credencial: é problema nosso e pede ação. "
                "Uma faixa escrita credencial recusada marca os dias da recusa; o cinza é falha do lado do Verde ou da rede. "
                "Passe o mouse num dia para ver os números; clique para filtrar a tela por ele."
            ),
            de_onde=(
                "Dos logs de produção no CloudWatch (Virgínia e São Paulo), evento verde_chamada, contados por dia nos "
                "30 dias que os logs guardam. A busca que não achou a pessoa ou o processo conta como aceita, porque passou "
                "pela credencial. A faixa vem dos blocos de recusa (status 401 ou 403) da produção."
            ),
            por_dentro=(
                "fonte.verde_do_mes(Ambiente.PRODUCAO, None) chama _verde_por_dia(..., 30) em dados/real.py. "
                "partes(): aceitas = aceitas + nao_achou; erro = max(outras - nao_achou, 0). As faixas saem de "
                "recusas_no_grafico(), com os incidentes de produção cortados nos dias do gráfico. A dica do mouse é "
                "montada junto com a barra, sem ida ao servidor. O release não entra no gráfico."
            ),
        ),
        Quadro(
            nome="Anel do prazo",
            mostra=(
                "Ao lado do gráfico, um anel com quantos dias faltam para a credencial vencer, numa escala de 30 dias, "
                "e até que dia ela vale. Embaixo, quando a renovação automática deve acontecer."
            ),
            como_ler=(
                "Anel verde é bom. Chegar perto de 7 dias é normal: é quando a rotina renova. Anel vermelho com 0 e "
                "vencida pede ação; fora do prazo de renovação quer dizer que só uma credencial nova resolve."
            ),
            de_onde=(
                "A validade vem do log da conferência diária (o workflow verificar-token-verde.yml no GitHub Actions, "
                "linha status atual) e do log do comando de renovação do Visor no CloudWatch. O Visor nunca lê a credencial em si."
            ),
            por_dentro=(
                "_anel(): sem filtro, ou com 'prod' ou 'sp', mostra a credencial de Ambiente.PRODUCAO; com 'rel', a do release; "
                "com outra aplicação, anel cinza '[n]'. parte = min(restam / 30, 1). A nota vem de _previsao(), que usa "
                "prever_renovacao() de painel/renovacao.py: agendamento 0 12 * * * (9h em Brasília), DIAS_LIMITE 7, "
                "DIAS_DE_GRACA 5 e atraso observado do GitHub de 12:13 a 15:10, por isso às vezes dois dias."
            ),
        ),
        Quadro(
            nome="Próxima renovação",
            mostra=(
                "Uma faixa com o dia e a hora da próxima renovação automática e qual credencial será renovada "
                "(produção ou release). Embaixo, um recado sobre a produção da Virgínia."
            ),
            como_ler=(
                "Dois dias, como 10/12 ou 11/12, quer dizer que depende de quando o GitHub começar a rotina. "
                "Se o recado disser que a Virgínia atende o WhatsApp, ela precisa receber a credencial nova também. "
                "Data em cinza: nenhuma renovação prevista pôde ser calculada."
            ),
            de_onde=(
                "Calculada pela regra da rotina diária sobre a validade lida da produção e do release. O recado sobre a "
                "Virgínia olha se o serviço da Maria na Virgínia está ligado no ECS e se recebeu pedidos pelo CloudFront nas últimas 24 horas."
            ),
            por_dentro=(
                "proxima_renovacao() pega a previsão mais cedo entre produção e release (HORA_DO_AGENDAMENTO 9h). "
                "sobre_a_virginia(): virginia_no_ar() é o serviço de produção em us-east-1 com copias != 0 em "
                "servicos_no_ar('24h'); com pedidos, diz que precisa receber; sem pedidos, que segue no ar sem tráfego; "
                "sem a Virgínia, que a rotina grava em São Paulo. Desde a #509 a rotina renova só São Paulo."
            ),
        ),
        Quadro(
            nome="Todas as credenciais",
            mostra=(
                "Uma tabela com cada credencial: Aplicação, Credencial, Onde, Vence em, Faltam, Quem renova e Última troca. "
                "Em cima, três botões de filtro com a contagem: Todas, Vencem em 30 dias e Sem prazo."
            ),
            como_ler=(
                "Faltam em vermelho é credencial vencida; em amarelo, vence em 30 dias ou menos. Clique numa linha para "
                "filtrar a tela toda por ela e clique de novo para tirar. O que está entre colchetes, em cinza, o Visor ainda não lê."
            ),
            de_onde=(
                "As linhas da Maria (credencial do Verde da Produção São Paulo e do Release) vêm da conferência diária e do "
                "comando de renovação do Visor. A linha da Produção Virgínia só aparece quando o serviço dela está no ar, "
                "sem prazo. As outras (Email NUDECON, Autoriza Maria, Visor e Certificados e domínios) são texto fixo, copiado do desenho."
            ),
            por_dentro=(
                "linhas(): _da_maria() para PRODUCAO ('sp') e RELEASE ('rel'); OUTRAS é uma tupla fixa no código. "
                "faltam(): mais de 30 dias fica sem grupo; de 0 a 30 dias, grupo '30' com tom 'atencao'; vencida, grupo '30' "
                "com tom 'ruim'. Com um dia escolhido, só as linhas com dia_da_troca (emitida_em) naquele dia. "
                "bate(): 'prod' vale para 'vir' e 'sp'."
            ),
        ),
        Quadro(
            nome="Quando avisa",
            mostra="Os níveis de aviso da credencial e a regra de cada um: Informativo, Atenção, Urgente e Crítico.",
            como_ler=(
                "Informativo: renovou, com o novo vencimento. Atenção: faltam 6 dias ou menos (deveria ter renovado) ou a "
                "rotina não rodou há mais de 30 horas. Urgente: 2 dias ou menos. Crítico: vencida, ou o Verde recusou (401 ou 403)."
            ),
            de_onde=(
                "Lista fixa no código. As mesmas regras valem na tela Notificações (Alertas). A própria rotina manda email "
                "e Telegram quando renova ou quando a execução falha."
            ),
            por_dentro=(
                "NIVEIS em pages/credencial.py, todos com existe=True (nenhum marcado 'ainda não avisa'). As regras repetem "
                "as de pages/alertas.py desde 03/12; na Maria, scripts/avisar_token_verde.py (#571 email, #577 Telegram)."
            ),
        ),
        Quadro(
            nome="Por onde avisa",
            mostra="Os três canais de aviso: Notificações do Visor, Email da equipe e Grupo no Telegram, todos ligados.",
            como_ler=("A mensagem leva só o ambiente, o resultado, o novo vencimento e o link da execução. Nunca leva o valor da credencial."),
            de_onde=(
                "Lista fixa, conferida em 03/12: o email sai da própria rotina, o Telegram vai para o tópico de avisos da equipe "
                "e as Notificações são a tela Alertas do Visor."
            ),
            por_dentro=(
                "CANAIS é uma tupla fixa; o estado 'ligado' não é lido de fonte nenhuma. Email pelos segredos EMAIL_AVISO_*; "
                "Telegram no tópico maria-langgraph-pp-avisos-sp."
            ),
        ),
        Quadro(
            nome="Calendário dos próximos 60 dias",
            mostra=(
                "Uma linha do tempo de hoje até daqui a 60 dias, com marcadores: a renovação automática prevista da produção "
                "(verde), o vencimento do release (dourado) e o vencimento da produção em São Paulo (vermelho)."
            ),
            como_ler=(
                "O normal é a renovação vir antes do vencimento. Se um vencimento chegar perto sem renovação antes, confira a rotina. "
                "Clique num marcador para filtrar a tela por aquela credencial."
            ),
            de_onde="Da validade lida na conferência diária e da regra de renovação. Só a Maria tem marcadores.",
            por_dentro=(
                "marcas(): DIAS_DO_CALENDARIO 60; a renovação só da produção (primeiro dia de prever_renovacao, fora do prazo "
                "não entra); os vencimentos só se ainda no futuro. O marcador da renovação usa a chave 'prod', então filtra as duas produções."
            ),
        ),
        Quadro(
            nome="Histórico de renovações",
            mostra=("As renovações dos últimos 60 dias e o fim de cada período de recusa, da mais nova para a mais velha, até 8 itens."),
            como_ler=(
                "Renovada, com o container novo no ar é o melhor: a credencial nova já está em uso. O selo incidente marca uma "
                "renovação seguida de recusa, sinal de que o serviço ficou com a credencial antiga. O 401 parou diz quando a "
                "recusa acabou e quantas consultas foram recusadas."
            ),
            de_onde=(
                "Renovações: linhas token renovado e container novo no ar do log da conferência diária no GitHub Actions, e o "
                "evento renovacao_verde do comando de renovação do Visor no CloudWatch. Recusas: logs de produção e do release, 30 dias."
            ),
            por_dentro=(
                "historico(): DIAS_DO_HISTORICO 60; marca incidente quando uma recusa começa de 1 hora antes a 2 horas depois "
                "da renovação, no mesmo ambiente. _historico() mostra vistos[:8], filtrado pelo dia (quando.date()) e pela "
                "credencial ('prod' e 'sp' viram Produção; 'rel', Release). _incidentes() agrupa horas com 401 ou 403 até a "
                "primeira hora com consulta aceita (bin(1h), 30 dias)."
            ),
        ),
        Quadro(
            nome="De onde vem cada número",
            mostra="No pé da tela, a lista das fontes usadas, com o nome técnico, o atraso e a hora da leitura.",
            como_ler=(
                "Abra quando um número parecer estranho: diz de onde ele veio e quão atrasado pode estar. "
                "A validade da credencial pode chegar com até 1 dia de atraso."
            ),
            de_onde="Montada com as fontes de cada leitura da tela (dados/fontes.py).",
            por_dentro="blocos.lista_de_fontes(dados.todas(), agora); as fontes: fonte_credencial, fonte_renovacoes, fonte_incidentes, fonte_verde_do_mes e fonte_servicos_no_ar.",
        ),
    ),
    tarefas=(
        Tarefa(
            titulo="Saber se a credencial do Verde está em dia",
            passos=(
                "Abra Credenciais e prazos na visão Técnica do menu.",
                "Olhe o cartão Vencidas ou recusadas: zero é o bom.",
                "Olhe o anel: quantos dias faltam e até quando a credencial vale.",
                "Leia a faixa Próxima renovação para saber o dia e a hora em que a rotina vai renovar.",
            ),
        ),
        Tarefa(
            titulo="Ver só a credencial do release",
            passos=(
                "Na tabela Todas as credenciais, clique na linha Release · São Paulo.",
                "O anel passa a mostrar o release, e o histórico mostra só as renovações dele.",
                "Para voltar, clique de novo na linha ou no x da etiqueta no Filtro dos gráficos.",
            ),
        ),
        Tarefa(
            titulo="Investigar um dia com recusa da credencial",
            passos=(
                "No gráfico O Verde aceitou a credencial?, passe o mouse sobre o dia com vermelho para ver os números.",
                "Clique no dia: a tabela e o histórico passam a mostrar só o que aconteceu nele.",
                "No Histórico de renovações, procure o selo incidente e a linha O 401 parou.",
                "Clique em Limpar, no Filtro dos gráficos, para voltar à tela inteira.",
            ),
        ),
        Tarefa(
            titulo="Responder a um aviso da credencial",
            passos=(
                "Veja em Quando avisa o que o nível do aviso quer dizer.",
                "Confira o anel: se diz renovação automática em uma data, a rotina deve resolver sozinha.",
                "Se diz fora do prazo de renovação, só uma credencial nova, emitida no Verde, resolve.",
                "Leia o recado sobre a Virgínia: se ela atende o WhatsApp, precisa receber a credencial nova também.",
            ),
        ),
    ),
    perguntas=(
        Pergunta(
            pergunta="O que é a credencial do Verde e por que ela importa?",
            resposta=(
                "O Verde é o sistema da Defensoria onde estão os processos. A credencial é a chave que deixa a Maria consultar o Verde. "
                "Sem ela válida, a Maria não consegue consultar o processo de quem procura a Defensoria, e a conversa vai para o "
                "atendimento humano. A pessoa não fez nada de errado, mas espera mais."
            ),
        ),
        Pergunta(
            pergunta="Por que tem coisa em cinza, entre colchetes?",
            resposta=(
                "É o que o Visor ainda não lê, como [n] e [data]. Não quer dizer zero nem erro. As credenciais das outras "
                "aplicações estão assim porque vieram do desenho da tela."
            ),
        ),
        Pergunta(
            pergunta="Vencem em 30 dias mostra um número. Preciso fazer algo?",
            resposta=(
                "Em geral, não. A credencial do Verde vale 30 dias, então ela sempre aparece ali. A rotina diária renova quando "
                "faltam 7 dias ou menos. Só preocupe se o anel passar de 7 dias para menos e nada renovar."
            ),
        ),
        Pergunta(
            pergunta="Por que a próxima renovação mostra dois dias?",
            resposta=(
                "A rotina está marcada para as 9h, mas o GitHub costuma começar com atraso de algumas horas. Quando a credencial "
                "chega a 7 dias nesse intervalo, a renovação pode cair no dia ou no dia seguinte, e a tela mostra os dois."
            ),
        ),
        Pergunta(
            pergunta="Por que a Produção Virgínia diz manual e não tem prazo?",
            resposta=(
                "A rotina renova só em São Paulo, onde rodam a produção e o release. A Virgínia, quando segue ligada, não recebe "
                "a credencial nova sozinha, e o Visor não lê o prazo dela. Se ela atende o WhatsApp, alguém precisa levar a credencial nova."
            ),
        ),
        Pergunta(
            pergunta="Por que o cartão Vencidas ou recusadas não bate com a tabela?",
            resposta=(
                "O cartão soma as credenciais vencidas da tabela e também as recusas do Verde que ainda estão acontecendo nos logs. "
                "Uma credencial dentro do prazo pode estar sendo recusada, por exemplo quando o serviço ficou com a antiga."
            ),
        ),
        Pergunta(
            pergunta="O Visor mostra a credencial?",
            resposta=("Nunca. A tela mostra só o nome, o prazo e quem renova. A validade vem dos registros da rotina, não da credencial."),
        ),
    ),
    termos=(
        "verde",
        "credencial_do_verde",
        "recusa_401_403",
        "atendimento_humano",
        "ambiente",
        "producao",
        "release",
        "sao_paulo_e_virginia",
        "rotina_diaria",
        "prazo_de_graca",
        "container",
        "ecs",
        "cloudfront",
        "log",
        "cloudwatch",
        "logs_insights",
        "github_actions",
        "alerta",
        "telegram",
        "leitura",
        "cinza_sem_leitura",
        "de_onde_vem_cada_numero",
    ),
    cuidados=(
        "O cartão Sem prazo conhecido aparece como [n] em cinza: o Visor ainda não conta esse número ali.",
        (
            "As credenciais das outras aplicações (Email NUDECON, Autoriza Maria, Login do Visor e Certificados e domínios) são texto "
            "fixo do desenho: o Visor ainda não lê prazo, quem renova nem última troca delas."
        ),
        "A Produção Virgínia não tem prazo: a rotina não a renova e o Visor não lê o prazo dela.",
        "O gráfico mostra só as consultas da produção; as do release não entram.",
        "A validade pode chegar com até 1 dia de atraso, porque vem do registro da conferência diária.",
        "Os níveis e os canais de aviso são texto fixo: a tela não confere se o email ou o Telegram saiu de verdade.",
        "A tela nunca mostra o valor de nenhuma credencial.",
        "Clicar num dia filtra a tabela e o histórico; os cartões, o anel e o calendário continuam sendo de agora.",
    ),
    codigo=(
        "src/painel/pages/credencial.py (registrada como 'Credencial do Verde', rótulo de menu 'Credenciais e prazos'). "
        "ler() dispara em paralelo, por dados/telas.ler_ja: credencial(PRODUCAO), credencial(RELEASE), renovacoes, "
        "incidentes_de_credencial, verde_do_mes(PRODUCAO, None) e servicos_no_ar('24h'). Em dados/real.py, credencial() junta "
        "_conferencias (log do verificar-token-verde.yml) e _do_renovador (/ecs/visor-maria/renovador, sa-east-1, evento "
        "renovacao_verde), e pega a validade mais recente; _incidentes() agrupa horas com 401/403. painel/renovacao.py prevê a "
        "renovação da rotina; painel/renovador.py é o comando (python -m painel.renovador, #14) que renova quando falta 1 dia, "
        "fora do servidor web, o único código que toca o segredo VERDE_JWT_TOKEN. A tela se refaz pelo relogio a cada minuto "
        "e pelo Store credenciais-escolha."
    ),
    apelidos=("Credencial do Verde", "Credenciais", "Prazos", "Token do Verde", "Validade da credencial"),
)


# ── Observatório da IA ───────────────────────────────────────────────────────

OBSERVATORIO = Tela(
    chave="/ia",
    nome="Observatório da IA",
    onde_fica="No menu, na visão Técnica (botão Técnica no topo do menu), o item Observatório da IA.",
    em_uma_frase=("Mostra o que a inteligência artificial faz na Maria, onde ela falha, como o modelo respondeu e o que mudou nela."),
    para_quem=(
        "A equipe técnica, para achar onde a IA falha e ligar a falha a uma mudança. A gestão, para entender o papel da IA "
        "na Maria, o tom das perguntas e o que ainda não dá para medir."
    ),
    quando_usar=(
        "Quando as falhas da IA subirem, quando as conversas parecerem lentas, depois de uma mudança no código da IA, ou para "
        "comparar modelos pelo tom das perguntas."
    ),
    quadros=(
        Quadro(
            nome="Ambiente",
            mostra="No topo, a escolha entre Produção e Release.",
            como_ler=(
                "Muda só as falhas e as perguntas escritas pela IA. Os números do modelo são da conta inteira e não mudam; "
                "o Tom da IA e as mudanças no código também não."
            ),
            de_onde="Escolhe de quais logs as falhas e as perguntas são lidas: os da produção ou os do release.",
            por_dentro=(
                "filtro_de_ambiente('ia-ambiente') em componentes/cabecalho.py; atualizar() chama ler_ia(Ambiente(valor), dia). "
                "Só erros_da_ia e uso_da_ia recebem o ambiente."
            ),
        ),
        Quadro(
            nome="Falhas em 30 dias",
            mostra="Quantas vezes as funções de IA falharam nos últimos 30 dias, e em quais.",
            como_ler=(
                "Zero é o bom, em verde. Acima de zero fica vermelho e diz as funções. Uma falha não derruba a conversa: "
                "cada função tem um plano B, que a tabela O que a IA faz na Maria mostra na coluna Se falha."
            ),
            de_onde=(
                "Dos logs da aplicação no CloudWatch: as linhas de erro [classificar] falha, [desambiguar] falha, [extrair] falha, "
                "[reescrever] falha e [sumarizar] falha, contadas pelo Logs Insights."
            ),
            por_dentro=(
                "erros_da_ia(ambiente, dia): filter level >= 50 and msg like /^\\[(classificar|desambiguar|extrair|reescrever|sumarizar)\\] falha/ "
                "| stats count(*) by funcao; 30 dias, ou o dia escolhido (no_dia)."
            ),
        ),
        Quadro(
            nome="Perguntas escritas pela IA",
            mostra="A parte das perguntas enviadas nos últimos 7 dias cujo texto saiu da IA, em porcentagem, e de quantas.",
            como_ler=(
                "Compare com outros dias: uma queda de repente pode ser a IA falhando, porque aí a Maria usa o texto original "
                "da pergunta. Para quem conversa, isso não trava o atendimento."
            ),
            de_onde="Dos logs da aplicação, evento pergunta_enviada, campo viaIA, nos últimos 7 dias.",
            por_dentro=(
                "uso_da_ia(ambiente, dia): stats count(*) as perguntas, sum(viaIA = 1) as ia; sem pergunta, a leitura volta vazia "
                "e o indicador mostra o texto de nenhuma pergunta enviada."
            ),
        ),
        Quadro(
            nome="Chamadas ao modelo",
            mostra="Quantas vezes o modelo de IA foi chamado nos últimos 14 dias, na conta inteira da Amazon.",
            como_ler=("Serve para ver o volume. Não separa produção de release: soma tudo o que chamou o mesmo modelo na conta."),
            de_onde=("Das medições do Bedrock no CloudWatch (Invocations), por dia, somando o modelo de conversa da Virgínia e o de São Paulo."),
            por_dentro=(
                "saude_do_modelo(): GetMetricData em AWS/Bedrock por ModelId de fontes.MODELOS_DE_CONVERSA, período de 1 dia, 14 dias; "
                "_dias_do_modelo() recorta o dia escolhido."
            ),
        ),
        Quadro(
            nome="Demora do modelo",
            mostra="Quanto tempo, em segundos, o modelo levou em média para responder cada chamada nos 14 dias.",
            como_ler=("Menor é melhor. Uma subida de repente pode deixar a conversa lenta para quem procura a Defensoria."),
            de_onde="Das medições do Bedrock (InvocationLatency, média por dia), pesadas pelo número de chamadas de cada dia e região.",
            por_dentro="demora(): soma(demora_media x chamadas) / soma(chamadas) dos dias com chamada; vem de InvocationLatency Average.",
        ),
        Quadro(
            nome="Chamadas recusadas",
            mostra="Quantas chamadas ao modelo voltaram com erro ou foram seguradas por limite de uso, nos 14 dias.",
            como_ler=(
                "Zero é o bom. Com erro quer dizer pedido errado ou erro do serviço da Amazon; por limite de uso quer dizer "
                "chamadas demais de uma vez, e a Amazon segurou algumas."
            ),
            de_onde="Das medições do Bedrock: InvocationClientErrors, InvocationServerErrors e InvocationThrottles, somadas por dia.",
            por_dentro="recusas(): erros_do_pedido + erros_do_servico (com erro) + limitadas (limite de uso).",
        ),
        Quadro(
            nome="O que a IA faz na Maria",
            mostra=(
                "Uma tabela com cada função de IA: Função, O que faz, Onde, Se falha e Falhas em 30 dias. São cinco funções e, no fim, a Busca por semelhança."
            ),
            como_ler=(
                "Leia a coluna Se falha: diz o que a Maria faz quando a IA não responde, quase sempre seguir sem ela. A falha em "
                "vermelho mostra onde olhar primeiro. A Busca por semelhança aparece como não medido."
            ),
            de_onde=(
                "As descrições são texto fixo, lido do código da Maria (src/maria/ia, ramo develop, em 26/10). As falhas vêm dos "
                "logs, como no indicador Falhas em 30 dias."
            ),
            por_dentro=(
                "painel/funcoes_de_ia.py (FUNCOES: classificar, desambiguar, sumarizar, extrair, reescrever) e uma linha fixa "
                "de embeddings. A nota embaixo é fixa: 'Claude Haiku 4.5' e 'Titan Text Embeddings v2', de 26/10. Com a leitura "
                "indisponível, a coluna diz 'não deu para ler'."
            ),
        ),
        Quadro(
            nome="Como o modelo respondeu, 14 dias",
            mostra=(
                "Um gráfico por dia: as chamadas em azul, as recusadas (erro ou limite) em vermelho e a demora por chamada numa "
                "linha amarela, com a escala à direita."
            ),
            como_ler=("O bom é barra vermelha pequena ou nenhuma e a linha da demora reta. Clique num dia para ver a tela só daquele dia."),
            de_onde="Das mesmas medições do Bedrock dos indicadores, conta inteira, sem separar ambiente.",
            por_dentro=(
                "_figura_do_modelo(): barras sobrepostas (barmode overlay) e scatter em yaxis2; filtro_de_dia.grafico('ia', 'modelo') "
                "e destacar() com o dia escolhido. O gráfico continua com os 14 dias quando há dia escolhido."
            ),
        ),
        Quadro(
            nome="Tom da IA: Nas conversas de verdade, últimos 30 dias",
            mostra=(
                "Uma tabela com o tom das perguntas de desempate que a Maria mandou de verdade, por lugar e por modelo: acolhimento, "
                "até 25 palavras, termina em pergunta, oferece as opções, sem termo técnico, com emoji e palavras em média."
            ),
            como_ler=(
                "Porcentagens altas são boas, menos em com emoji, que deve ser baixo e nunca aparecer em tema sensível (violência "
                "doméstica ou pessoa presa). A tabela traz só números, nunca o texto da pergunta nem o relato."
            ),
            de_onde=("Dos logs da produção na Virgínia, da produção em São Paulo e do release, evento desambiguacao_tom, nos 30 dias que os logs guardam."),
            por_dentro=(
                "tom_na_producao(): stats por modelo em cada grupo de fontes.ONDE_O_TOM_E_LIDO; um grupo que não existe é pulado. "
                "Sem linhas, a tela explica que a Maria ainda não registra o tom (#508)."
            ),
        ),
        Quadro(
            nome="Tom da IA: Teste com relatos inventados",
            mostra=(
                "Uma parte que abre com um clique: a comparação de três versões (Haiku, Qwen sem o tom e Qwen com o tom) com relatos "
                "inventados, as regras que cada uma cumpriu, as Notas da equipe, o botão Dar notas e a Amostra lado a lado."
            ),
            como_ler=(
                "Em cada regra, a melhor versão fica em verde. As notas da equipe vão de 1 a 5 para acolhedor e para simples, e são "
                "cegas: quem dá nota não sabe de que modelo é a pergunta. Emoji só fora dos temas sensíveis."
            ),
            de_onde=(
                "Do GitHub: o comentário mais novo da issue #508 da Maria, com o resultado do teste, e as issues de título "
                "[nota de tom], onde ficam as notas. O botão Dar notas abre no GitHub uma issue já preenchida."
            ),
            por_dentro=(
                "tom_da_ia(): comentário com a marca <!-- visor:tom-da-ia --> (scripts/avaliacao/tom_desambiguacao.py); notas via "
                "painel/tom.py (CASOS_PARA_NOTA, endereco_das_notas; ordem dos códigos alternada por caso). Gasto no preço do Haiku, "
                "o teto seguro. Não muda com o dia nem com o ambiente (DE_AGORA)."
            ),
        ),
        Quadro(
            nome="O que mudou na IA",
            mostra="As 15 mudanças mais novas no código de IA da Maria, com a data, o título e um link para cada uma no GitHub.",
            como_ler=("Se uma taxa de falha mudou, procure aqui o que mudou antes. Com um dia escolhido, mostra só as mudanças daquele dia."),
            de_onde="Do GitHub: os commits da pasta src/maria/ia no ramo develop da Maria.",
            por_dentro="mudancas_na_ia(): GET commits?path=src/maria/ia&sha=develop&per_page=30; a tela mostra [:15]; título cortado em 160 caracteres.",
        ),
        Quadro(
            nome="A IA aprende com as conversas?",
            mostra="Um texto fixo que responde: não.",
            como_ler=(
                "O modelo é o mesmo para todo mundo e não é treinado com os atendimentos. Dentro de uma conversa ele vê o que a pessoa "
                "já disse; de uma conversa para outra, não guarda nada. O comportamento só muda com mudança no código, nas instruções "
                "ou na versão do modelo."
            ),
            de_onde="Do código da Maria (src/maria/ia e o checkpointer por conversa, develop em 26/10).",
            por_dentro="Constante APRENDE em pages/observatorio_ia.py; não lê fonte.",
        ),
        Quadro(
            nome="O que ainda não dá para medir",
            mostra=(
                "Quatro pendências, cada uma com o que falta e de quem depende: se a resposta da IA está certa, saída fora do "
                "esperado, falhas da busca por semelhança e revisão de conversas reais."
            ),
            como_ler=("É a lista honesta do que a tela não sabe. Cada item diz quem decide ou o que precisa mudar para virar número aqui."),
            de_onde="Texto fixo, proposta da tela de 26/10.",
            por_dentro=(
                "PENDENCIAS = reservado(...): a nota de acerto pede casos fictícios rodados todo dia (Nicole decide); a validação "
                "da saída é a issue #212; a busca por semelhança precisa de mudança no log da Maria; revisar conversa real só com "
                "decisão de proteção de dados."
            ),
        ),
        Quadro(
            nome="De onde vem cada número",
            mostra="No pé da tela, a lista das fontes usadas, com o nome técnico, o atraso e a hora da leitura.",
            como_ler="Abra quando um número parecer estranho: diz de onde ele veio e quão atrasado pode estar.",
            de_onde="Montada com as fontes de cada leitura da tela (dados/fontes.py).",
            por_dentro="lista_de_fontes(d.todas()): erros, uso, modelo, mudancas, tom e tom_na_producao.",
        ),
        Quadro(
            nome="Mais sinais: Falhas por função, 30 dias",
            mostra="Na coluna da direita, uma barra por função de IA com o número de falhas.",
            como_ler="Barra verde e curta é bom; vermelha mostra a função que falhou. Com um dia escolhido, o título passa a ser o dia.",
            de_onde="Dos mesmos logs do indicador Falhas em 30 dias, do ambiente escolhido.",
            por_dentro="_lateral(d) em painel.lateral.coluna('ia-lateral'); largura proporcional à maior falha, mínimo de 2%.",
        ),
    ),
    tarefas=(
        Tarefa(
            titulo="Ver como a IA foi num dia só",
            passos=(
                "No gráfico Como o modelo respondeu, 14 dias, clique na barra do dia.",
                "A faixa no topo diz o dia escolhido e o que mudou: falhas, perguntas escritas pela IA, números do modelo e mudanças no código.",
                "O Tom da IA continua sendo a comparação mais nova.",
                "Clique em Tirar o filtro, ou de novo no mesmo dia, para voltar.",
            ),
        ),
        Tarefa(
            titulo="Ver as falhas do release",
            passos=(
                "No topo da tela, em Ambiente, escolha Release.",
                "Os indicadores de falhas e de perguntas e a coluna Falhas da tabela passam a ser do release.",
                "Os números do modelo não mudam: são da conta inteira.",
            ),
        ),
        Tarefa(
            titulo="Descobrir por que as falhas subiram",
            passos=(
                "Olhe o indicador Falhas em 30 dias para ver quais funções falharam.",
                "Na tabela O que a IA faz na Maria, leia o que a função faz e o que acontece quando ela falha.",
                "Em O que mudou na IA, veja se houve mudança no código pouco antes; o link abre a mudança no GitHub.",
                "Confira no gráfico do modelo se houve recusas ou demora maior nos mesmos dias.",
            ),
        ),
        Tarefa(
            titulo="Dar nota ao tom das perguntas",
            passos=(
                "No quadro Tom da IA, abra Teste com relatos inventados.",
                "Clique em Dar notas: abre no GitHub uma issue já preenchida com os relatos.",
                "Dê de 1 a 5 para acolhedor e para simples, sem saber de que modelo é cada pergunta.",
                "Depois, as médias aparecem em Notas da equipe.",
            ),
        ),
    ),
    perguntas=(
        Pergunta(
            pergunta="A IA aprende com as conversas?",
            resposta=("Não. O modelo é o mesmo para todo mundo e não é treinado com os atendimentos. De uma conversa para outra ele não guarda nada."),
        ),
        Pergunta(
            pergunta="A tela diz se a resposta da IA está certa?",
            resposta=(
                "Ainda não. O Visor não lê conversas. Para medir acerto, seria preciso um conjunto de casos inventados com a resposta "
                "esperada. Está no quadro O que ainda não dá para medir."
            ),
        ),
        Pergunta(
            pergunta="Uma falha da IA quer dizer que a pessoa ficou sem atendimento?",
            resposta=("Não. Cada função tem um plano B: usa uma pergunta genérica, o texto original, ou segue sem o dado. A coluna Se falha diz qual."),
        ),
        Pergunta(
            pergunta="Por que mudar o Ambiente não muda o gráfico do modelo?",
            resposta=(
                "Porque as medições do modelo são da conta inteira da Amazon e não separam produção de release. Só as falhas e as "
                "perguntas escritas pela IA mudam com o ambiente."
            ),
        ),
        Pergunta(
            pergunta="Por que as chamadas ao modelo não batem com as perguntas escritas pela IA?",
            resposta=(
                "Contam coisas diferentes. As chamadas são de 14 dias, da conta inteira, e incluem todas as funções. As perguntas são "
                "de 7 dias, só do ambiente escolhido, e só as perguntas enviadas."
            ),
        ),
        Pergunta(
            pergunta="O que quer dizer não medido na busca por semelhança?",
            resposta=(
                "Essa busca não grava a falha no mesmo padrão das outras funções, então o Visor não consegue contar. Depende de uma mudança no registro da Maria."
            ),
        ),
        Pergunta(
            pergunta="A tela lê o que as pessoas escreveram?",
            resposta=("Não. Tudo é somado, sem conversa lida nem listada. Os relatos do teste de tom são inventados."),
        ),
    ),
    termos=(
        "modelo_de_ia",
        "bedrock",
        "token_de_ia",
        "funcao_de_ia",
        "busca_por_semelhanca",
        "desambiguacao",
        "tom_da_ia",
        "alucinacao",
        "limite_de_uso",
        "commit",
        "develop",
        "regra_4",
        "conversa",
        "fluxo",
        "ambiente",
        "producao",
        "release",
        "filtro_de_dia",
        "log",
        "cloudwatch",
        "logs_insights",
        "de_onde_vem_cada_numero",
    ),
    cuidados=(
        "A tela não diz se a resposta da IA está certa nem se ela inventou algo: o Visor não lê conversas.",
        "Os números do modelo são da conta inteira da Amazon: não separam produção de release.",
        "As falhas da busca por semelhança não são medidas.",
        (
            "A nota embaixo da tabela foi escrita em 26/10 e cita o modelo Claude Haiku 4.5. Na dúvida sobre o modelo de hoje, "
            "a coluna Modelo do quadro do tom de verdade mostra o modelo de cada lugar."
        ),
        "O Tom da IA não muda com o dia escolhido nem com o ambiente.",
        "Se a Maria ainda não registra o tom das perguntas de verdade, o quadro explica isso em vez de mostrar números.",
        "O filtro de dia só aceita os últimos 30 dias, que é o que os logs guardam.",
    ),
    codigo=(
        "src/painel/pages/observatorio_ia.py. Leituras em dados/telas.ler_ia(ambiente, dia): erros_da_ia e uso_da_ia por ambiente e dia "
        "(CloudWatch Logs Insights), saude_do_modelo (métricas AWS/Bedrock dos MODELOS_DE_CONVERSA, 14 dias), mudancas_na_ia (GitHub, "
        "commits em src/maria/ia na develop), tom_da_ia (comentário da #508 e issues '[nota de tom]') e tom_na_producao (evento "
        "desambiguacao_tom), estas sem filtro. painel/funcoes_de_ia.py descreve as funções; painel/tom.py monta o link das notas cegas. "
        "filtro_de_dia.registrar('ia', FILTRADO, DE_AGORA); o layout pré-aquece erros e uso dos 14 dias de produção com preparar(). "
        "Coluna lateral por painel.lateral.com_lateral. Atualiza pelo relogio a cada minuto."
    ),
    apelidos=("Observatório", "Tela da IA", "Inteligência artificial", "Tom da IA"),
)


# ── QA ───────────────────────────────────────────────────────────────────────

QA = Tela(
    chave="/qa",
    nome="QA",
    onde_fica="Desde 07/12, o item QA do menu da Técnica está como em breve, até ganhar o desenho novo; a tela antiga abre pelo endereço /qa.",
    em_uma_frase=("Mostra se as conferências feitas antes da produção estão pegando defeitos, o que falta acertar e quanto cada rodada gastou de IA."),
    para_quem=(
        "A equipe técnica, para acertar os defeitos antes de uma mudança chegar a quem procura a Defensoria. A gestão, para ver "
        "se o QA funciona e se o gasto fica dentro do teto."
    ),
    quando_usar=("Depois de cada subida para a staging, antes de liberar a ida para a produção, e quando quiser saber se um defeito já foi resolvido."),
    quadros=(
        Quadro(
            nome="Os dias do QA",
            mostra="Um gráfico por dia com as rodadas de QA (cinza) e os defeitos achados (vermelho), nos últimos 14 dias.",
            como_ler=("Rodadas sem barra vermelha é o bom. Barra vermelha alta pede olhar a lista de defeitos. Clique num dia para ver a tela só dele."),
            de_onde="Das rodadas e dos defeitos lidos no GitHub da Maria desde 13/11, contados por dia.",
            por_dentro=(
                "_figura(): primeiro dia = max(INICIO_DO_QA 13/11, hoje - 13); barras agrupadas por meio dia; filtro_de_dia.grafico(TELA, 'dias') e destacar()."
            ),
        ),
        Quadro(
            nome="Defeitos em aberto",
            mostra="Quantos defeitos achados pelo QA ainda não foram resolvidos.",
            como_ler="Zero é o bom, com o texto nada para acertar. Acima de zero fica vermelho: há algo para acertar antes de subir.",
            de_onde="Defeitos sem uma rodada seguinte que passou inteira.",
            por_dentro="abertos(): soma de resolvido_em is None nos defeitos do período (ou do dia).",
        ),
        Quadro(
            nome="Defeitos resolvidos",
            mostra="Quantos defeitos já foram resolvidos: uma rodada seguinte passou inteira.",
            como_ler="É bom ver os defeitos passarem de abertos para resolvidos. Zero aqui é neutro, não ruim.",
            de_onde=(
                "No ponta a ponta, o defeito fica resolvido na primeira rodada seguinte do mesmo pedido de mudança que passou inteira; "
                "no QA da staging, em qualquer rodada seguinte da staging que passou inteira."
            ),
            por_dentro="marcar_resolvidos() em dados/real.py; RodadaDoQA.passou = total > 0 and passaram == total.",
        ),
        Quadro(
            nome="Gasto de IA do QA",
            mostra="Quanto as rodadas do QA da staging gastaram de IA, em dólares, e quantas foram.",
            como_ler="O ponta a ponta não gasta, porque tudo nele é simulado. O número só cresce com as rodadas da staging.",
            de_onde=(
                "Do resumo que o roteiro do QA da staging comenta no pedido de mudança para a staging (linha Custo de IA), "
                "somado pelos tokens no preço do Haiku."
            ),
            por_dentro="gasto(): soma de custo das rodadas com tipo 'staging' (da_staging()).",
        ),
        Quadro(
            nome="Rodada mais cara",
            mostra="O gasto da rodada mais cara do QA da staging, comparado com o teto de US$ 0,10 por rodada.",
            como_ler="Abaixo do teto fica verde. Acima fica vermelho: a rodada passou do combinado e o QA deveria ter parado e avisado.",
            de_onde="O maior custo entre as rodadas da staging do período.",
            por_dentro="mais_cara(): max(custo) contra TETO_DA_RODADA = 0.10 (dados/modelo.py, decisão de 16/11).",
        ),
        Quadro(
            nome="O que o QA pegou para acertar",
            mostra=(
                "Uma tabela com cada defeito: Quando, QA (qual rodada), Conferência, O que veio, Onde (pedido de mudança e código "
                "da mudança) e Situação (Aberto ou Resolvido, com a data)."
            ),
            como_ler=(
                "Os abertos vêm primeiro, do mais novo para o mais velho. O que veio diz o passo, o esperado e o que a Maria "
                "respondeu, sempre com dados inventados."
            ),
            de_onde=(
                "Do log do teste ponta a ponta no GitHub Actions (linhas FALHOU) e dos comentários QA da staging nos pedidos de "
                "mudança para a staging (linhas com o sinal de falha)."
            ),
            por_dentro=(
                "_defeitos(): ordena por (resolvido_em is not None, -quando). Os textos vêm de ler_log_do_ponta_a_ponta() e "
                "ler_comentario_da_staging(); job que falhou antes do roteiro vira o defeito 'A Maria não chegou aos cenários'."
            ),
        ),
        Quadro(
            nome="Rodadas e gasto",
            mostra=("Uma tabela com as 30 rodadas mais novas: Quando, QA, Onde, Passaram (quantas conferências passaram, de quantas) e Gasto de IA."),
            como_ler=(
                "Passaram em verde quer dizer que todas passaram; em vermelho, que alguma falhou. Não chegou às conferências quer "
                "dizer que a rodada parou antes. Gasto em vermelho passou do teto; o ponta a ponta mostra sem gasto (simulado)."
            ),
            de_onde="Das mesmas leituras do GitHub: execuções do CI com o teste ponta a ponta e comentários QA da staging.",
            por_dentro=("_rodadas(): RODADAS_NA_LISTA = 30; acima disso, 'E mais N rodadas antes destas'. _custo(): tom-ruim se custo > TETO_DA_RODADA."),
        ),
        Quadro(
            nome="Alertas do CodeQL",
            mostra="Os alertas de segurança e qualidade abertos agora no código da Maria: Regra, Gravidade, Onde e Desde.",
            como_ler=("Nenhum alerta aberto é o bom. Gravidade crítica ou alta pede atenção primeiro. Esta lista é a de agora e não muda com o dia escolhido."),
            de_onde="Do GitHub, a varredura de código (code scanning) do repositório da Maria, só os alertas abertos.",
            por_dentro=(
                "alertas_de_codigo(): GET code-scanning/alerts?state=open; 403 ou 404 vira 'O login do GitHub desta máquina não lê os "
                "alertas do CodeQL (precisa da permissão security_events)'. GRAVIDADE traduz critical, high, medium, low, error, warning e note."
            ),
        ),
        Quadro(
            nome="Nota do pé",
            mostra="Um texto curto que explica de onde sai o gasto e por que o ponta a ponta não gasta.",
            como_ler=(
                "O gasto de cada rodada é calculado no preço do Haiku, que é o teto seguro: o modelo do release custa menos. "
                "O gasto total do release fica na tela Custos da Aplicação."
            ),
            de_onde="Texto fixo (NOTA_DO_PE).",
            por_dentro="NOTA_DO_PE em pages/qa.py; decisão de 16/11 (visor-maria#10) de não repetir aqui o que outras telas mostram.",
        ),
        Quadro(
            nome="De onde vem cada número",
            mostra="No pé da tela, a lista das fontes usadas, com o nome técnico, o atraso e a hora da leitura.",
            como_ler="Abra quando um número parecer estranho: diz de onde ele veio e quão atrasado pode estar.",
            de_onde="Montada com as fontes de cada leitura da tela (fonte_qa e fonte_alertas_de_codigo).",
            por_dentro="lista_de_fontes(dados.todas()); as duas leituras trazem o período inteiro e o dia recorta sem consulta nova.",
        ),
    ),
    tarefas=(
        Tarefa(
            titulo="Ver se há algo para acertar antes da produção",
            passos=(
                "Abra QA na visão Técnica do menu.",
                "Olhe o cartão Defeitos em aberto: zero quer dizer nada para acertar.",
                "Se houver defeito, veja em O que o QA pegou para acertar a conferência que falhou e o que veio.",
                "Na coluna Onde, o número do pedido de mudança diz onde acertar.",
            ),
        ),
        Tarefa(
            titulo="Conferir o gasto de IA do QA",
            passos=(
                "Olhe o cartão Rodada mais cara: verde está dentro do teto de US$ 0,10.",
                "Em Rodadas e gasto, a coluna Gasto de IA mostra cada rodada; vermelho passou do teto.",
                "Para o gasto total do release, abra a tela Custos da Aplicação.",
            ),
        ),
        Tarefa(
            titulo="Ver o QA de um dia",
            passos=(
                "No gráfico Os dias do QA, clique no dia.",
                "Os defeitos, as rodadas e o gasto passam a ser só daquele dia.",
                "Os Alertas do CodeQL continuam sendo os abertos agora.",
                "Clique em Tirar o filtro, ou de novo no mesmo dia, para voltar.",
            ),
        ),
        Tarefa(
            titulo="Saber se um defeito foi resolvido",
            passos=(
                "Ache o defeito na tabela O que o QA pegou para acertar.",
                "Na coluna Situação, Resolvido com a data diz quando uma rodada seguinte passou inteira.",
                "Se ainda diz Aberto, rode o QA de novo depois da correção.",
            ),
        ),
    ),
    perguntas=(
        Pergunta(
            pergunta="O que é QA?",
            resposta=(
                "QA quer dizer garantia de qualidade (do inglês quality assurance). É a conferência feita antes de uma mudança chegar "
                "a quem procura a Defensoria: um roteiro conversa com a Maria como se fosse uma pessoa e confere se ela responde como deveria."
            ),
        ),
        Pergunta(
            pergunta="Qual a diferença entre o Ponta a ponta (CI) e o QA da staging?",
            resposta=(
                "O ponta a ponta roda sozinho a cada pedido de mudança, com o Verde, a IA e o email simulados, e não gasta nada. "
                "O QA da staging conversa com o release de verdade, depois de cada subida para a staging, e gasta um pouco de IA."
            ),
        ),
        Pergunta(
            pergunta="Por que o gasto aqui não bate com a tela Custos?",
            resposta=(
                "Aqui é só o gasto de cada rodada de QA, calculado no preço do Haiku, que é mais caro que o modelo do release. Então "
                "o número daqui é uma estimativa por cima. O gasto real e total do release fica na tela Custos da Aplicação."
            ),
        ),
        Pergunta(
            pergunta="Onde vejo quantas vezes os testes do CI rodaram?",
            resposta=(
                "Não aqui. Por decisão de 16/11, esta tela mostra só o que o QA conferiu. A contagem das execuções fica em outras telas, como a Sistema."
            ),
        ),
        Pergunta(
            pergunta="O que quer dizer não chegou às conferências?",
            resposta=(
                "A rodada parou antes de começar a conferir: por exemplo, a Maria não subiu no teste. Também aparece quando o GitHub já "
                "apagou o registro daquela rodada."
            ),
        ),
        Pergunta(
            pergunta="O que é um alerta do CodeQL? É grave?",
            resposta=(
                "É um ponto do código que uma ferramenta do GitHub marcou como risco de segurança ou erro comum. A coluna Gravidade diz "
                "o peso: crítica e alta vêm primeiro."
            ),
        ),
        Pergunta(
            pergunta="Os defeitos mostram dados de alguém?",
            resposta="Não. O QA usa só dados inventados, e o Visor mostra só o resumo que o roteiro escreveu.",
        ),
    ),
    termos=(
        "qa",
        "ci",
        "ponta_a_ponta",
        "defeito_do_qa",
        "teto_da_rodada",
        "codeql",
        "pull_request",
        "commit",
        "develop",
        "staging",
        "main",
        "release",
        "modelo_de_ia",
        "token_de_ia",
        "github_actions",
        "filtro_de_dia",
        "de_onde_vem_cada_numero",
    ),
    cuidados=(
        "O QA só existe desde 13/11 (QA da staging) e 16/11 (ponta a ponta): antes disso, não há rodada.",
        "O gasto é uma estimativa pelo preço do Haiku, por cima: o gasto real do release fica na tela Custos da Aplicação.",
        "A lista de rodadas mostra só as 30 mais novas; as outras aparecem só como uma contagem.",
        "Os Alertas do CodeQL são os abertos agora e não mudam com o dia escolhido.",
        "Se o login do GitHub do Visor não tiver a permissão certa, os alertas aparecem como Não deu para ler agora.",
        "Quando o GitHub apaga o registro de uma rodada antiga, ela aparece como não chegou às conferências, mesmo que tenha passado.",
        "A tela não mostra a contagem de execuções do CI nem o gasto total do release: ficam em outras telas.",
    ),
    codigo=(
        "src/painel/pages/qa.py. dados/telas.ler_qa(dia) lê qa() e alertas_de_codigo() do GitHub (dgd-dprj/maria-langgraph-pp) "
        "e o dia recorta em memória (_do_dia). qa() em dados/real.py junta as execuções do ci.yml desde INICIO_DO_QA (job "
        "ponta_a_ponta, log lido por ler_log_do_ponta_a_ponta, PR pela execução ou pela branch, cache por id) e os comentários "
        "'QA da staging' nos 100 PRs mais novos com base staging (ler_comentario_da_staging); marcar_resolvidos() fecha os defeitos. "
        "TETO_DA_RODADA e TIPOS_DE_RODADA em dados/modelo.py. filtro_de_dia.registrar('qa', FILTRADO, DE_AGORA). Atualiza pelo relogio a cada minuto."
    ),
    apelidos=("Qualidade", "Testes", "QA da staging", "Ponta a ponta", "CodeQL"),
)


TELAS: tuple[Tela, ...] = (CREDENCIAIS, OBSERVATORIO, QA)


TERMOS: dict[str, Termo] = {
    # ── Atendimento e Verde ──
    "conversa": Termo(
        nome="Conversa",
        simples="Um atendimento da Maria pelo WhatsApp, do primeiro contato até o fim.",
        tecnico="Nos logs, um chatId. O Visor só conta conversas; nunca lê o texto.",
    ),
    "fluxo": Termo(
        nome="Fluxo",
        simples="O caminho de perguntas que a Maria segue para um assunto, como o de pessoa presa.",
        tecnico="fluxoId nos eventos atendimento_criado e atendimento_finalizado.",
    ),
    "atendimento_humano": Termo(
        nome="Atendimento humano",
        simples=("Quando a Maria não consegue seguir sozinha, a conversa vai para o atendimento humano: uma pessoa da Defensoria continua."),
        tecnico="handoff_humano, com motivoHandoff no evento atendimento_finalizado; a conversa volta para a Tykhe.",
    ),
    "verde": Termo(
        nome="Verde",
        simples=(
            "O sistema da Defensoria Pública do Rio de Janeiro onde estão os processos. A Maria consulta o Verde para dizer a "
            "quem procura a Defensoria como está o processo."
        ),
        tecnico=(
            "API externa, fora da AWS, chamada pela saída NAT. Cada consulta grava nos logs da Maria o evento verde_chamada (resultado, status, tipoErro)."
        ),
    ),
    "credencial_do_verde": Termo(
        nome="Credencial do Verde",
        simples=(
            "A chave que deixa a Maria entrar no Verde para consultar. Funciona como um crachá com validade de 30 dias: vencido, "
            "a Maria não consegue consultar o processo, e a conversa vai para o atendimento humano."
        ),
        tecnico=(
            "Token guardado no segredo VERDE_JWT_TOKEN de cada ambiente. Renovado por POST /autenticacao/token/refresh: o novo vale "
            "30 dias, o antigo morre na hora, e só renova se estiver ativo ou vencido há até 5 dias. O Visor lê só a validade, nos "
            "logs; só o comando painel.renovador toca o segredo."
        ),
    ),
    "recusa_401_403": Termo(
        nome="Recusa (401 ou 403)",
        simples=(
            "Quando o Verde responde que a Maria não tem autorização. Quase sempre é credencial vencida ou um serviço ainda com a "
            "credencial antiga: é problema nosso, não de quem conversa."
        ),
        tecnico=(
            "Status HTTP 401 (Unauthorized) ou 403 (Forbidden) no evento verde_chamada. O Visor junta as horas seguidas com recusa "
            "num incidente, que termina na primeira hora com consulta aceita."
        ),
    ),
    "rotina_diaria": Termo(
        nome="Rotina diária (conferência da credencial)",
        simples=(
            "Um robô que roda todo dia às 9h, confere até quando a credencial do Verde vale e renova quando faltam 7 dias ou menos. Avisa por email e Telegram."
        ),
        tecnico=(
            "Workflow verificar-token-verde.yml no GitHub Actions (cron 0 12 * * *, em UTC), com atraso real de algumas horas. "
            "Imprime 'status atual ... expiraEm', 'token renovado' e 'container novo no ar'. Desde a #509 grava só em São Paulo."
        ),
    ),
    "prazo_de_graca": Termo(
        nome="Prazo de renovação depois do vencimento",
        simples=("Os 5 dias depois do vencimento em que o Verde ainda deixa renovar a credencial. Passou disso, só uma credencial nova resolve."),
        tecnico="DIAS_DE_GRACA = 5 em painel/renovacao.py e painel/renovador.py; PrevisaoDeRenovacao.fora_do_prazo.",
    ),
    # ── Ambientes e infraestrutura ──
    "ambiente": Termo(
        nome="Ambiente",
        simples="Cada cópia da Maria que roda separada: a produção, que atende de verdade, e o release, para teste.",
        tecnico="Ambiente.PRODUCAO e Ambiente.RELEASE; separados pelo grupo de logs, pelo serviço do ECS e pelo target group.",
    ),
    "producao": Termo(
        nome="Produção",
        simples="A Maria que atende de verdade quem procura a Defensoria.",
        tecnico=(
            "Ramo main; serviço api-prod-sp no ECS de São Paulo (e o antigo api na Virgínia); logs "
            "/ecs/maria-langgraph-pp-prod-sp/api e /ecs/maria-langgraph-pp/api."
        ),
    ),
    "release": Termo(
        nome="Release",
        simples="A cópia da Maria para teste, igual à produção, onde o QA conversa antes de uma mudança chegar a quem procura a Defensoria.",
        tecnico="Ramo staging; serviço api-release-sp no ECS de São Paulo; logs /ecs/maria-langgraph-pp-release-sp/api.",
    ),
    "sao_paulo_e_virginia": Termo(
        nome="São Paulo e Virgínia",
        simples=(
            "As duas regiões da nuvem da Amazon onde a Maria roda ou rodou: São Paulo, onde estão a produção e o release, e a "
            "Virgínia, nos Estados Unidos, onde ficava a produção antiga."
        ),
        tecnico="sa-east-1 e us-east-1. O Logs Insights não junta regiões numa consulta: o Visor consulta cada uma e junta (dados/juntar.py).",
    ),
    "container": Termo(
        nome="Container",
        simples=("A caixa onde a Maria roda no servidor. Depois de renovar a credencial, um container novo precisa subir para usar a credencial nova."),
        tecnico="Tarefa do ECS; a conferência diária registra 'container novo no ar' quando a tarefa nova sobe com o segredo atualizado.",
    ),
    "ecs": Termo(
        nome="ECS",
        simples="O serviço da Amazon que mantém os containers da Maria ligados.",
        tecnico="Amazon ECS: cluster maria-langgraph-pp-sp, serviços api-prod-sp e api-release-sp; métricas RunningTaskCount e DesiredTaskCount.",
    ),
    "cloudfront": Termo(
        nome="CloudFront",
        simples="A porta de entrada da Maria na internet. Os pedidos passam por ele, e o Visor conta quantos chegaram.",
        tecnico="Uma distribuição do CloudFront por serviço; métrica AWS/CloudFront Requests.",
    ),
    # ── Registros e leituras ──
    "log": Termo(
        nome="Log",
        simples=(
            "O diário que a aplicação escreve enquanto roda: cada consulta, erro e etapa vira uma linha. O Visor conta essas linhas, "
            "sem ler o que as pessoas escreveram."
        ),
        tecnico="Uma linha JSON por evento nos grupos do CloudWatch Logs; a Maria guarda 30 dias.",
    ),
    "cloudwatch": Termo(
        nome="CloudWatch",
        simples="O serviço da Amazon que guarda os registros e as medições das aplicações.",
        tecnico="CloudWatch Logs (os grupos de log) e métricas (GetMetricData), em Virgínia e São Paulo.",
    ),
    "logs_insights": Termo(
        nome="Logs Insights",
        simples="A ferramenta de busca nos registros: faz contas como quantas falhas houve por dia.",
        tecnico="Consultas filter, stats e bin do CloudWatch Logs Insights, uma região por vez.",
    ),
    "github_actions": Termo(
        nome="GitHub Actions",
        simples="O lugar no GitHub onde rodam os robôs da equipe: os testes automáticos e rotinas como a conferência da credencial.",
        tecnico="Workflows em .github/workflows (ci.yml, verificar-token-verde.yml, codeql.yml), lidos pela API do GitHub.",
    ),
    "leitura": Termo(
        nome="Leitura",
        simples="Cada busca que o Visor faz numa fonte, como os registros ou o GitHub. A tela diz a hora em que leu.",
        tecnico="Leitura[T] com estado OK, VAZIO ou INDISPONIVEL, fonte, lido_em e motivo; as leituras de uma tela rodam em paralelo (ler_ja).",
    ),
    "cinza_sem_leitura": Termo(
        nome="Cinza, entre colchetes",
        simples="O que aparece em cinza, como [n] ou [data], é o que o Visor ainda não lê. Não é zero nem erro.",
        tecnico="_falta() e a classe cred-falta nas telas feitas a partir do desenho.",
    ),
    "de_onde_vem_cada_numero": Termo(
        nome="De onde vem cada número",
        simples="A lista no pé de cada tela com a fonte de cada número, o atraso e a hora da leitura.",
        tecnico="blocos.lista_de_fontes(): Fonte.nome, identificador e atraso, definidos em dados/fontes.py.",
    ),
    "filtro_de_dia": Termo(
        nome="Filtro de dia",
        simples="Clicar num dia de um gráfico faz a tela mostrar só aquele dia. Clicar de novo, ou em Tirar o filtro, volta ao normal.",
        tecnico="componentes/filtro_de_dia.py: um dcc.Store por tela; aceita ?dia=AAAA-MM-DD no endereço; só os últimos 30 dias.",
    ),
    # ── Avisos ──
    "alerta": Termo(
        nome="Alerta",
        simples="Um aviso de que algo precisa de atenção. Aparece em Notificações, por email ou no Telegram.",
        tecnico="Tela Alertas (pages/alertas.py), aberta pelo item Notificações no topo do menu.",
    ),
    "telegram": Termo(
        nome="Telegram",
        simples="Aplicativo de mensagens onde a equipe tem um grupo que recebe os avisos.",
        tecnico="Tópico maria-langgraph-pp-avisos-sp; a rotina da credencial envia por ele (#577).",
    ),
    # ── IA ──
    "modelo_de_ia": Termo(
        nome="Modelo de IA",
        simples="O programa de inteligência artificial que lê e escreve texto. A Maria usa um modelo pronto da Amazon, sem treinar com as conversas.",
        tecnico=(
            "Pelo Bedrock: Claude Haiku 4.5 na Virgínia (até 26/11) e qwen.qwen3-vl-235b-a22b em São Paulo (fontes.MODELO_DO); "
            "embeddings com amazon.titan-embed-text-v2:0."
        ),
    ),
    "bedrock": Termo(
        nome="Bedrock",
        simples="O serviço da Amazon que oferece os modelos de IA que a Maria chama.",
        tecnico=(
            "Amazon Bedrock; métricas AWS/Bedrock por ModelId: Invocations, InvocationLatency, InvocationClientErrors, "
            "InvocationServerErrors, InvocationThrottles, InputTokenCount e OutputTokenCount."
        ),
    ),
    "token_de_ia": Termo(
        nome="Token de IA",
        simples="O pedacinho de texto que o modelo conta para cobrar: cada chamada gasta tokens de entrada e de saída.",
        tecnico="InputTokenCount e OutputTokenCount; o preço por modelo fica em painel/precos.py. No QA, o roteiro soma tokensGastos.",
    ),
    "funcao_de_ia": Termo(
        nome="Função de IA",
        simples=(
            "Cada tarefa em que a Maria usa IA: classificar o relato, perguntar para desempatar, resumir, tirar dados do relato e reescrever as perguntas."
        ),
        tecnico="Módulos em src/maria/ia (classificar, desambiguar, sumarizar, extrair, reescrever); a falha grava log de erro '[funcao] falha'.",
    ),
    "busca_por_semelhanca": Termo(
        nome="Busca por semelhança",
        simples="Uma busca que transforma textos em números para achar o fluxo mais parecido com o que a pessoa contou.",
        tecnico="Embeddings (Titan Text Embeddings v2) sobre o catálogo dos fluxos; não grava falha no padrão das outras funções.",
    ),
    "desambiguacao": Termo(
        nome="Pergunta de desempate (desambiguação)",
        simples="Quando o relato serve para mais de um assunto, a Maria faz uma pergunta curta para escolher o certo.",
        tecnico="Função desambiguar; o evento desambiguacao_tom grava as medidas do tom de cada pergunta, sem o texto.",
    ),
    "tom_da_ia": Termo(
        nome="Tom da IA",
        simples=(
            "O jeito como a IA escreve a pergunta: se acolhe, se é curta, se termina em pergunta, se dá as opções, se evita termo "
            "técnico e se deixa emoji fora dos temas sensíveis."
        ),
        tecnico=(
            "REGRAS_DO_TOM em dados/modelo.py; comparação de scripts/avaliacao/tom_desambiguacao.py publicada na #508; notas nas "
            "issues '[nota de tom]' (maria-langgraph-pp #508, visor-maria#12)."
        ),
    ),
    "alucinacao": Termo(
        nome="Alucinação",
        simples="Quando a IA inventa uma informação que não estava no relato.",
        tecnico="Não é medida: pede um conjunto de casos fictícios com a resposta esperada, rodado contra o modelo.",
    ),
    "limite_de_uso": Termo(
        nome="Limite de uso",
        simples="Um teto de chamadas por vez que a Amazon impõe. Quando passa, ela segura algumas chamadas.",
        tecnico="InvocationThrottles (ThrottlingException) no Bedrock.",
    ),
    "regra_4": Termo(
        nome="Regra 4",
        simples="A regra do Visor de nunca identificar ninguém: nenhuma conversa é lida nem listada, tudo aparece somado.",
        tecnico="Nas consultas, o chatId só é contado e não sai da consulta; nada lê o banco (#309).",
    ),
    # ── Código e QA ──
    "commit": Termo(
        nome="Commit",
        simples="Cada mudança gravada no código, com data, título e um código curto que a identifica.",
        tecnico="SHA de 7 caracteres; link https://github.com/dgd-dprj/maria-langgraph-pp/commit/<sha>.",
    ),
    "pull_request": Termo(
        nome="Pedido de mudança (PR)",
        simples="Um pedido para colocar uma mudança no código, que passa por testes antes de entrar. Na tela aparece como PR e um número.",
        tecnico="Pull request do GitHub; o ponta a ponta liga a execução ao PR por pull_requests ou, depois do merge, pela branch.",
    ),
    "develop": Termo(
        nome="Develop",
        simples="A versão do código onde as mudanças entram primeiro, antes do teste com o release.",
        tecnico="Ramo develop: só CI. Sobe por PR para staging e depois para main (#427).",
    ),
    "staging": Termo(
        nome="Staging",
        simples="A versão do código em teste: o que entra nela vai para o release e passa pelo QA antes da produção.",
        tecnico="Ramo staging; o merge publica o release; o roteiro qa_staging.py roda depois e comenta o resumo no PR.",
    ),
    "main": Termo(
        nome="Main",
        simples="A versão do código que está na produção, atendendo de verdade.",
        tecnico="Ramo main; só recebe por PR vindo da staging, com CI verde.",
    ),
    "ci": Termo(
        nome="CI",
        simples="Os testes automáticos que rodam a cada pedido de mudança no código, antes de ela entrar.",
        tecnico="Integração contínua: GitHub Actions, ci.yml; o job ponta_a_ponta existe desde 16/11 (#502).",
    ),
    "qa": Termo(
        nome="QA",
        simples=(
            "Garantia de qualidade (do inglês quality assurance): a conferência feita antes de uma mudança chegar à produção. "
            "Um roteiro conversa com a Maria como se fosse uma pessoa e confere se ela responde como deveria."
        ),
        tecnico=(
            "Duas rodadas: o job ponta_a_ponta do ci.yml (tudo simulado) e o roteiro qa_staging.py contra o release, com o resumo "
            "'QA da staging' comentado no PR para a staging."
        ),
    ),
    "ponta_a_ponta": Termo(
        nome="Ponta a ponta",
        simples="Um teste que percorre a conversa inteira. No CI, o Verde, a IA e o email são simulados, por isso não gasta nada.",
        tecnico="Job ponta_a_ponta do ci.yml; o Visor lê no log as linhas 'cenários OK' e 'FALHOU'.",
    ),
    "defeito_do_qa": Termo(
        nome="Defeito do QA",
        simples="Uma conferência que falhou numa rodada: algo para a equipe acertar. Fica resolvido quando uma rodada seguinte passa inteira.",
        tecnico=(
            "DefeitoDoQA; marcar_resolvidos(): no ponta a ponta, a próxima rodada do mesmo PR que passou; na staging, a próxima rodada da staging que passou."
        ),
    ),
    "teto_da_rodada": Termo(
        nome="Teto da rodada",
        simples="O máximo de US$ 0,10 de gasto de IA em cada rodada do QA da staging. Se passar, o QA para e avisa.",
        tecnico="TETO_DA_RODADA = 0.10 em dados/modelo.py (decisão de 16/11); custo pelos tokensGastos no preço do Haiku.",
    ),
    "codeql": Termo(
        nome="CodeQL",
        simples="Uma ferramenta do GitHub que lê o código da Maria procurando riscos de segurança e erros comuns.",
        tecnico="Code scanning (codeql.yml, #502); o Visor lê os alertas com state=open e precisa da permissão security_events.",
    ),
}
