"""O guia das telas Fluxos, Histórico dos fluxos e Sistema, da visão Técnica."""

from __future__ import annotations

from painel.guia.modelo import Pergunta, Quadro, Tarefa, Tela, Termo

# ── Fluxos ───────────────────────────────────────────────────────────────────

FLUXOS = Tela(
    chave="/fluxos",
    nome="Fluxos",
    onde_fica=("No menu, na visão Técnica, o primeiro item: Fluxos. A tela abre na aba Resumo dos fluxos. No celular, o menu abre pelo botão Menu."),
    em_uma_frase="Mostra onde as conversas da Maria travam, onde cada fluxo funciona melhor e quais problemas cada fluxo teve.",
    para_quem=(
        "Para a equipe técnica e para quem acompanha os fluxos: decidir qual fluxo precisa de ajuste, "
        "em que etapa as pessoas desistem e qual problema atacar primeiro."
    ),
    quando_usar=(
        "Quando um fluxo parece resolver pouco, quando muitas conversas vão para o atendimento humano, ou depois de uma publicação, para ver se algo piorou."
    ),
    quadros=(
        Quadro(
            nome="AMBIENTE e PERÍODO E HORÁRIO",
            mostra=(
                "No canto direito do topo: o ambiente (Produção ou Release) e dois botões. O do período ('30 dias · 12/11 a 11/12') abre o "
                "calendário de dois meses, com os atalhos Hoje, Ontem, 7, 15 e 30 dias, Este mês e Mês passado; clique no primeiro dia e "
                "depois no último. O do horário ('Dia todo') abre a régua de horas: clique numa hora, arraste por várias, ou use Madrugada, "
                "Manhã, Tarde e Noite. A tela abre em 30 dias, o dia todo."
            ),
            como_ler=(
                "O período muda a tela toda. O horário vale para todos os dias do período e muda os cartões, o funil e as conversas da "
                "tabela Comparar os fluxos; a triagem, o tempo médio e os problemas não separam por hora e seguem o dia todo (o quadro avisa). "
                "As horas são de Brasília. O endereço da página guarda o período, o horário e o dia: o link copiado abre a tela igual."
            ),
            de_onde="Só recorta as mesmas leituras: os logs guardam 30 dias.",
            por_dentro=(
                "componentes/intervalo (ID_DO_PERIODO 'fluxos-periodo', registrar com com_ligados=False) e componentes/regua "
                "(ID_DAS_HORAS 'fluxos-horas'); abas_dos_fluxos.topo(..., periodo_e_horas=). As contas por hora passam por "
                "conversas.so_nas_horas (_nas_horas). Endereço: ?periodo=, ?de=&ate=, ?mes=, ?dia= e ?horas=14-16."
            ),
        ),
        Quadro(
            nome="Filtro dos gráficos",
            mostra=(
                "Uma faixa no topo com o período e o que você escolheu: o período (quando não é o de 30 dias), o horário, o dia, um fluxo "
                "ou uma etapa do funil. À direita, os botões 'Mapa dia × hora' e 'Copiar link'."
            ),
            como_ler=(
                "Sem escolha, ela só lembra que dá para clicar num fluxo ou numa etapa. "
                "Com escolha, aparece uma etiqueta com um x, que tira aquela escolha, e o botão Limpar, que tira tudo e volta aos 30 dias, o dia todo. "
                "Clicar de novo no mesmo cartão, linha ou etapa também tira. 'Copiar link' copia o endereço, que guarda os filtros."
            ),
            de_onde="Não lê nada da AWS: a escolha fica guardada no navegador, num dcc.Store (flx-escolha), e o período e o horário no endereço.",
            por_dentro=(
                "Escolha(fluxo, etapa, mapa) e proxima() em pages/fluxos.py: o mesmo ponto de novo tira; trocar de fluxo tira a etapa; "
                "'tirar' com 'tudo' limpa, mas mantém o mapa aberto. 'periodo', 'horas' e 'dia' voltam ao padrão no callback escolher, "
                "que ignora o disparo de um botão que acabou de ser redesenhado (n_clicks 0)."
            ),
        ),
        Quadro(
            nome="Quando as conversas começam (mapa dia × hora)",
            mostra=(
                "Abre pelo botão 'Mapa dia × hora' e fica fechado até lá. Uma grade com os dias do período nas linhas (com o dia da semana) "
                "e as 24 horas nas colunas; cada quadrado tem a cor das conversas que começaram naquele dia e naquela hora."
            ),
            como_ler=(
                "Quanto mais escuro, mais conversas. O número aparece ao passar o mouse. Serve para ver padrões, como 'toda segunda de manhã'. "
                "Clique num quadrado para ver a tela toda só naquele dia e naquela hora: o dia vai para o filtro de dia e a hora para a régua. "
                "Clique de novo no mesmo quadrado para tirar os dois. Com um fluxo escolhido, o mapa é só dele. Ele não muda com o dia nem "
                "com o horário: mostra sempre o período inteiro, com o recorte marcado."
            ),
            de_onde="Da mesma leitura hora a hora dos logs da Maria no CloudWatch, pela hora de Brasília em que cada conversa começou.",
            por_dentro=(
                "_quadro_do_mapa(): Counter por (dia, hora) sobre maria_por_hora.fluxos, nos dias_do_periodo; cinco tons (_tom, as classes "
                "porapp-escala da Por aplicação). O clique (o='celula', v='AAAA-MM-DD:H') passa por no_mapa() e grava o filtro de dia e a régua."
            ),
        ),
        Quadro(
            nome="Cada fluxo",
            mostra=(
                "Um cartão para cada fluxo da Maria (Pessoa presa, Violência doméstica, Plano de saúde e algum novo que aparecer nos registros), "
                "com quantas conversas começaram no período e como terminaram."
            ),
            como_ler=(
                "O selo diz a situação: Funcionando, Problema ativo, Pouco uso (menos de 30 conversas no período) ou Sem conversas. "
                "Na barra, verde é a parte concluída na Maria, dourado a que foi para o atendimento humano e cinza a que parou no meio: quanto mais verde, melhor. "
                "Problema ativo pede atenção: houve falha nesse fluxo no último dia do período ou no dia anterior."
            ),
            de_onde=(
                "Dos logs da Maria no CloudWatch (na produção, Virgínia e São Paulo somadas; ou o release), lidos hora a hora nos últimos 30 dias "
                "pelo Logs Insights. Cada conversa conta no dia em que começou. O selo Problema ativo vem da leitura de problemas por dia; "
                "o problema principal é o motivo mais comum do atendimento humano no fluxo."
            ),
            por_dentro=(
                "_cartao() em pages/fluxos.py, com as contas de componentes/conversas.py sobre fonte.maria_por_hora (cache de 15 min). "
                "Concluídas = terminaram menos humano (atendimento_finalizado com motivoHandoff); pararam = sem atendimento_finalizado. "
                "POUCO_USO = 30. _com_problema_ativo olha problemas_por_dia no último dia de dados.dias e no anterior, sem atendimento_expirado "
                "(PROBLEMAS_DA_PESSOA: a pessoa que não voltou não é falha). 'Decide mais' é a etapa depois da maior queda do funil (_maior_queda). "
                "O número do outro ambiente ('N no release') sai da mesma leitura no outro ambiente e só aparece nos cartões Sem conversas e Pouco uso."
            ),
        ),
        Quadro(
            nome="Até onde as conversas chegam",
            mostra=("O funil das conversas em quatro etapas: começou a conversa, respondeu à 1ª pergunta, chegou ao fim da conversa e concluiu na Maria."),
            como_ler=(
                "Cada barra é quantas conversas chegaram até ali. Em amarelo fica a maior queda entre duas etapas: é ali que o fluxo trava. "
                "Clique numa etapa para ver quantas ficaram na etapa anterior; clique de novo para tirar."
            ),
            de_onde=(
                "Da mesma leitura hora a hora dos logs no CloudWatch: eventos atendimento_criado, resposta_recebida e atendimento_finalizado, "
                "juntados por conversa e só contados."
            ),
            por_dentro=(
                "_funil(): [comecaram, comecaram menos sem_resposta, terminaram, concluidas]. 'Chegou ao fim' inclui quem foi para o atendimento humano; "
                "'Concluiu na Maria' não. _maior_queda pega a maior perda, a mais cedo no empate. A etapa escolhida só muda a nota e o destaque do funil; "
                "o fluxo escolhido refaz o funil inteiro."
            ),
        ),
        Quadro(
            nome="Triagem por escrita livre",
            mostra=(
                "Quando a pessoa escreve o que precisa com as próprias palavras, para onde a Maria manda: entrou num fluxo da Maria, "
                "voltou à Tykhe com o tipo de caso, sem fluxo, ou precisou de outra pergunta."
            ),
            como_ler=(
                "Bom é a maior parte entrar num fluxo ou voltar à Tykhe com o tipo de caso. "
                "Muitos Sem fluxo ou muitas perguntas a mais pedem atenção: a Maria não entendeu o pedido de primeira. "
                "Embaixo vem a lista fixa dos tipos de caso que a Maria pode devolver à Tykhe, sem contagem."
            ),
            de_onde=(
                "Dos logs da Maria no CloudWatch, pelos eventos do orquestrador (orquestrador_fluxo_identificado, orquestrador_redirecionado, "
                "orquestrador_finalizado_sem_fluxo e orquestrador_pergunta_enviada), no período e ambiente da tela."
            ),
            por_dentro=(
                "fonte.triagem(ambiente, dia, entre), cache de 5 min; soma por SaidaDaTriagem. Conta rodadas (eventos), não conversas. "
                "A saída INCONSISTENCIA é lida mas não aparece aqui. Os tipos de caso vêm de NOME_DO_TIPO_DE_CASO "
                "(src/maria/fluxos/tipos_tykhe.py). Não muda com o fluxo escolhido."
            ),
        ),
        Quadro(
            nome="Comparar os fluxos",
            mostra=("Uma tabela com os fluxos lado a lado: conversas, resolvidas, atendimento humano, pararam no meio, tempo médio e versão no ar."),
            como_ler=(
                "Mais resolvidas é melhor; muito atendimento humano ou muitas paradas no meio pedem atenção. "
                "O tempo médio vai do começo ao fim e conta só as conversas que terminaram. "
                "Clique numa linha para ver a tela só daquele fluxo."
            ),
            de_onde=(
                "Conversas e porcentagens: a leitura hora a hora dos logs. Tempo médio: outra consulta ao Logs Insights, com a diferença "
                "entre atendimento_criado e atendimento_finalizado de cada conversa, no período."
            ),
            por_dentro=(
                "_quadro_da_comparacao(); _tempo_medio = soma dos minutos dividida pelas conversas de duracao_das_conversas "
                "(cache de 5 min; a soma entrou em 02/12, VERSAO 7 do cache). 'sem registro' quando nenhuma terminou. "
                "A coluna Versão no ar é o texto fixo [versão]: o Visor não lê a versão de cada fluxo."
            ),
        ),
        Quadro(
            nome="Problemas por fluxo",
            mostra=(
                "Os problemas no caminho das conversas no período, por fluxo: o Verde falhou, a conversa expirou sem resposta, "
                "a conversa foi cortada na troca de versão, a triagem se contradisse, e as falhas de envio pelo WhatsApp."
            ),
            como_ler=(
                "Vezes é quantas vezes aconteceu e Pior dia é o dia com mais. Situação aberto quer dizer que aconteceu hoje ou ontem; "
                "resolvido em uma data quer dizer só que não apareceu mais desde aquele dia. "
                "O link Ver o histórico dos fluxos, no canto, abre a aba Histórico."
            ),
            de_onde=(
                "Dos logs da Maria no CloudWatch, contados por dia nos últimos 30 dias: o encerramento com motivo falha_infra_verde e os eventos "
                "atendimento_expirado, atendimento_sem_checkpoint, orquestrador_inconsistencia, whatsapp_envio_falhou, whatsapp_envio_erro, "
                "whatsapp_bridge_erro e whatsapp_status_entrega com status failed."
            ),
            por_dentro=(
                "_quadro_dos_problemas(); fonte.problemas_por_dia (cache de 15 min), filtrada pelos dias do período e pelo fluxo escolhido. "
                "_situacao: 'aberto' se o último dia é ontem ou hoje; senão 'resolvido em' o dia seguinte ao último. Sem fluxoId vira "
                "'Fora de um fluxo'. O título leva o período ('30 dias', 'hoje', 'novembro de 2026', '01/12')."
            ),
        ),
    ),
    tarefas=(
        Tarefa(
            titulo="Ver a tela só de um fluxo",
            passos=(
                "Clique no cartão do fluxo, ou na linha dele em Comparar os fluxos.",
                "O funil e a tabela de problemas passam a ser só daquele fluxo; o cartão e a linha ficam marcados.",
                "Para voltar, clique de novo no mesmo cartão, no x da etiqueta do Filtro dos gráficos, ou em Limpar.",
            ),
        ),
        Tarefa(
            titulo="Achar onde um fluxo trava",
            passos=(
                "Clique no cartão do fluxo para escolher ele.",
                "Em Até onde as conversas chegam, olhe a barra em amarelo: é a maior queda.",
                "Clique nessa etapa para ler quantas conversas ficaram na etapa anterior.",
                "Em Problemas por fluxo, veja se há algum problema aberto nesse fluxo.",
            ),
        ),
        Tarefa(
            titulo="Trocar o ambiente ou o período",
            passos=(
                "No topo, em Ambiente, escolha Produção ou Release.",
                "Clique no botão do período e escolha um atalho (Hoje, Ontem, 7, 15 ou 30 dias, Este mês, Mês passado), ou clique no primeiro e no último dia no calendário.",
                "A tela inteira se refaz. Os registros guardam só 30 dias, então dias mais antigos ficam de fora.",
            ),
        ),
        Tarefa(
            titulo="Ver só um horário (por exemplo, das 14h às 16h)",
            passos=(
                "No canto direito do topo, clique no botão do horário ('Dia todo').",
                "Na régua, clique na hora das 14h e arraste até a das 15h; solte. Para uma hora só, clique nela.",
                "Os cartões, o funil e a tabela passam a contar só essa faixa, em todos os dias do período. 'Horário 14h às 16h' aparece no Filtro dos gráficos.",
                "Para voltar, clique no x do horário, em Limpar, ou em 'Dia todo' na régua.",
            ),
        ),
        Tarefa(
            titulo="Achar o dia e a hora em que as conversas se concentram",
            passos=(
                "No Filtro dos gráficos, clique em 'Mapa dia × hora'.",
                "Olhe os quadrados mais escuros; passe o mouse para ver o número.",
                "Clique num quadrado para ver a tela toda só naquele dia e hora; clique de novo para tirar.",
                "Para fechar o mapa, clique de novo no botão 'Mapa dia × hora'.",
            ),
        ),
        Tarefa(
            titulo="Ver o dia a dia dos fluxos",
            passos=(
                "Clique na aba Histórico, no alto da tela, ou no link Ver o histórico dos fluxos, no quadro dos problemas.",
                "A aba mostra as conversas dia a dia e semana a semana, com o mesmo ambiente e período escolhidos lá.",
            ),
        ),
    ),
    perguntas=(
        Pergunta(
            pergunta="Por que o cartão diz Sem conversas?",
            resposta=(
                "Ninguém começou uma conversa nesse fluxo no período e no ambiente escolhidos. Ou o fluxo não está ligado, "
                "ou ninguém chegou até ele. A aba Versões dos fluxos mostra se ele foi publicado."
            ),
        ),
        Pergunta(
            pergunta="O que é bom nesta tela?",
            resposta=(
                "Cartões com o selo Funcionando, barras com muito verde, um funil sem queda grande, triagem que acha o fluxo de primeira "
                "e a tabela de problemas vazia ou com tudo resolvido."
            ),
        ),
        Pergunta(
            pergunta="Qual a diferença entre Problema ativo e problema principal?",
            resposta=(
                "Problema ativo é o selo vermelho: houve falha nesse fluxo no último dia do período ou no anterior. Conversa que expirou "
                "não conta, porque é a pessoa que não voltou. Problema principal é o motivo mais comum de a conversa ir para o atendimento humano naquele fluxo."
            ),
        ),
        Pergunta(
            pergunta="Os números desta tela batem com os da Gestão?",
            resposta=(
                "As conversas sim: usam as mesmas contas das telas Resultados e Desempenho do atendimento, no mesmo período e ambiente. "
                "A triagem, o tempo médio e os problemas vêm de outras leituras dos registros."
            ),
        ),
        Pergunta(
            pergunta="Por que a soma da triagem não bate com o número de conversas?",
            resposta=(
                "A triagem conta rodadas, não conversas: a mesma conversa pode precisar de outra pergunta antes de achar o caminho. "
                "E só entra quem escreveu o pedido com as próprias palavras."
            ),
        ),
        Pergunta(
            pergunta="Por que a triagem e os problemas não mudam quando escolho um horário?",
            resposta=(
                "Porque essas leituras são contadas por dia, sem a hora. Com um horário escolhido, esses quadros avisam que seguem o dia todo. "
                "Os cartões, o funil e as conversas da tabela, sim, contam só o horário."
            ),
        ),
        Pergunta(
            pergunta="Resolvido quer dizer que alguém consertou?",
            resposta=(
                "Não necessariamente. Quer dizer só que o problema não apareceu mais nos registros desde aquele dia. "
                "Aberto quer dizer que apareceu hoje ou ontem."
            ),
        ),
    ),
    termos=(
        "conversa",
        "fluxo",
        "atendimento_humano",
        "concluida_na_maria",
        "pararam_no_meio",
        "funil",
        "triagem_por_escrita_livre",
        "tykhe",
        "tipo_de_caso",
        "verde",
        "ambiente",
        "producao",
        "release",
        "periodo",
        "filtro_de_dia",
        "log",
        "cloudwatch",
        "logs_insights",
        "leitura",
        "cinza_sem_leitura",
        "de_onde_vem_cada_numero",
        "regra_4",
    ),
    cuidados=(
        "A coluna Versão no ar mostra [versão]: o Visor ainda não lê qual versão de cada fluxo está no ar.",
        "As abas Onde param, Triagem e Problemas aparecem como em breve, sem link.",
        "Os registros guardam só 30 dias: um período mais antigo fica sem dados.",
        "Clicar numa etapa do funil muda só a nota do funil; não filtra os outros quadros. A triagem também não muda com o fluxo escolhido.",
        "Quando a tela abre vinda de outra com um dia escolhido, aparece no topo a faixa Filtrado em, e os quadros passam a ser só daquele dia; o botão Tirar o filtro volta ao período.",
        "Os números chegam com alguns minutos de atraso, porque cada leitura vale alguns minutos antes de ser refeita. A hora de cada uma está em De onde vem cada número, no pé da tela.",
        "Nada aqui identifica uma conversa ou uma pessoa: são só contagens.",
    ),
    codigo=(
        "pages/fluxos.py (register_page /fluxos, order 2). Topo, abas e nome curto dos fluxos em componentes/abas_dos_fluxos.py; "
        "contas das conversas em componentes/conversas.py (as mesmas da Gestão); faixa do ?dia= em componentes/filtro_de_dia.py (tela 'fluxos'). "
        "ler() busca em paralelo por dados/telas.ler_ja: maria_por_hora do ambiente e do outro, triagem e duracao_das_conversas (com o trecho "
        "de dias do período ou o dia), e problemas_por_dia; validades em dados/consultas.py, consultas ao Logs Insights em dados/real.py. "
        "O callback atualizar roda a cada volta do relógio (1 min) e a cada troca de ambiente, período, dia ou escolha."
    ),
    apelidos=("Resumo dos fluxos", "Fluxos da Técnica"),
)

# ── Histórico dos fluxos ─────────────────────────────────────────────────────

HISTORICO = Tela(
    chave="/fluxos/historico",
    nome="Histórico dos fluxos",
    onde_fica=(
        "No menu, na visão Técnica, o item Fluxos; depois a aba Histórico, no alto da tela. "
        "O quadro Problemas por fluxo também tem o link Ver o histórico dos fluxos."
    ),
    em_uma_frase="Mostra as conversas da Maria dia a dia e semana a semana, como terminaram e quanto a Maria concluiu sozinha.",
    para_quem=(
        "Para a equipe técnica e para a gestão: ver se a Maria melhora ou piora, comparar semanas e explicar dias ruins, "
        "como os dias em que o Verde recusou a credencial."
    ),
    quando_usar=("Quando quiser saber a tendência do atendimento, explicar por que um dia foi ruim, ou comparar uma semana com a outra."),
    quadros=(
        Quadro(
            nome="AMBIENTE e PERÍODO E HORÁRIO",
            mostra=(
                "No canto direito do topo: o ambiente (Produção ou Release) e dois botões, os mesmos da aba Resumo dos fluxos. O do período "
                "('30 dias · 12/11 a 11/12') abre o calendário de dois meses, com os atalhos Hoje, Ontem, 7, 15 e 30 dias, Este mês e Mês "
                "passado; clique no primeiro dia e depois no último. O do horário ('Dia todo') abre a régua de horas: clique numa hora, "
                "arraste por várias, ou use Madrugada, Manhã, Tarde e Noite. A tela abre em 30 dias, o dia todo."
            ),
            como_ler=(
                "O período muda a tela toda. O horário vale para todos os dias do período e muda todos os números: cada conversa conta na "
                "hora em que começou. Só a faixa do Verde recusando a credencial segue o dia todo, porque marca dias (a nota das barras avisa). "
                "As horas são de Brasília. O endereço da página guarda o período e o horário: o link copiado abre a tela igual."
            ),
            de_onde="Só recorta a mesma leitura: os logs guardam 30 dias. Um período que começa antes disso ganha um aviso e conta só os dias guardados.",
            por_dentro=(
                "componentes/intervalo (ID_DO_PERIODO 'historico-periodo', registrar com com_ligados=False, PADRAO 30 dias) e componentes/regua "
                "(ID_DAS_HORAS 'historico-horas'); abas_dos_fluxos.topo(..., periodo_e_horas=). Leituras.nas_horas passa por conversas.so_nas_horas; "
                "o incidente usa Leituras.valor, o dia todo. Endereço: ?periodo=, ?de=&ate=, ?mes= e ?horas=14-16."
            ),
        ),
        Quadro(
            nome="Filtro dos gráficos",
            mostra=(
                "Uma faixa no topo com o período e o que você escolheu: o período (quando não é o de 30 dias), o horário, e o que você "
                "clicou na tela: um dia, uma semana ou um fluxo. À direita, o botão 'Copiar link'."
            ),
            como_ler=(
                "Dia e semana não valem juntos: escolher um tira o outro. O fluxo vale junto com eles. "
                "O x de cada etiqueta tira aquela escolha, e Limpar tira tudo e volta aos 30 dias, o dia todo. "
                "'Copiar link' copia o endereço, que guarda o período e o horário."
            ),
            de_onde="Não lê nada da AWS: a escolha fica guardada no navegador, num dcc.Store (hist-escolha), e o período e o horário no endereço.",
            por_dentro=(
                "Escolha(dia, semana, fluxo) e proxima() em pages/historico.py. A semana é guardada como 'primeiro:último' em ISO, "
                "que continua certa se o período mudar; um dia ou semana fora do período deixa de valer. 'periodo' e 'horas' voltam ao "
                "padrão no callback escolher, que ignora o disparo de um botão que acabou de ser redesenhado (n_clicks 0)."
            ),
        ),
        Quadro(
            nome="Resumo do período",
            mostra=(
                "Quatro cartões: quantas conversas no recorte, a parte concluída na Maria, a parte que foi para o atendimento humano "
                "e quantos dias não tiveram nenhuma conversa concluída."
            ),
            como_ler=(
                "A média do primeiro cartão é por dia útil, de segunda a sexta, porque fim de semana tem pouco movimento. "
                "Dias sem concluir nenhuma em zero é o bom. Quando há dias assim, o cartão lista quais e avisa se coincidem com o 401 do Verde."
            ),
            de_onde="Dos logs da Maria no CloudWatch, lidos hora a hora nos últimos 30 dias pelo Logs Insights; cada conversa conta no dia em que começou.",
            por_dentro=(
                "_cartoes() em pages/historico.py. Contas.de(): concluídas = terminaram menos humano; pararam = começaram menos concluídas menos humano. "
                "_media(): média só dos dias de semana (weekday < 5); sem dia útil no trecho, média de todos com uma casa. "
                "'Dias sem concluir nenhuma' = dias do trecho com conversa e nenhuma concluída, cruzados com r.incidente."
            ),
        ),
        Quadro(
            nome="Conversas por dia, e como terminaram",
            mostra=(
                "Uma barra por dia, dividida em concluídas na Maria (verde escuro), atendimento humano (dourado) e pararam no meio (cinza). "
                "Uma faixa marca os dias em que o Verde estava recusando a credencial."
            ),
            como_ler=(
                "Os dias baixos são fins de semana e feriados. Passe o mouse num dia para ver os números; clique para ver a tela só dele e clique de novo para tirar. "
                "Muita parte cinza ou dourada pede atenção, sobretudo dentro da faixa do Verde."
            ),
            de_onde=(
                "Dos logs da Maria no CloudWatch, hora a hora, somados por dia. A faixa do Verde sai do evento verde_chamada: dias seguidos "
                "com mais de 10% das consultas recusadas (status 401 ou 403)."
            ),
            por_dentro=(
                "_barras(): topo do eixo em passos redondos (topo_das_barras). recortar(): incidente = conversas.maior_sequencia("
                "dias_do_verde_recusando), a maior sequência de dias seguidos acima de RECUSA_QUE_MARCA (0,1), a mais nova no empate, cortada ao período; "
                "não depende do fluxo escolhido. A dica do mouse vem pronta no HTML, sem ida ao servidor."
            ),
        ),
        Quadro(
            nome="Parte concluída na Maria, dia a dia",
            mostra="Uma linha com a porcentagem das conversas de cada dia que a Maria concluiu sem o atendimento humano.",
            como_ler=(
                "Linha alta é bom. A área colorida marca os dias do Verde recusando a credencial, e o texto embaixo compara antes e durante esse incidente. "
                "O dia ou a semana escolhidos ficam num quadro dourado."
            ),
            de_onde="Da mesma leitura hora a hora dos logs no CloudWatch: concluídas do dia divididas pelas conversas que começaram no dia.",
            por_dentro=(
                "_quadro_da_linha(): SVG montado no servidor (base64) com zonas clicáveis por dia; topo_da_linha: 40% ou mais, de 20 em 20 pontos. "
                "_texto_da_linha: com incidente, a parte concluída antes do primeiro dia dele e durante ele; sem incidente, a do período."
            ),
        ),
        Quadro(
            nome="Por fluxo",
            mostra="Quantas conversas cada fluxo teve no recorte, com uma barra para comparar.",
            como_ler=(
                "A nota diz que parte do total é de cada fluxo; quando passa de 90%, diz quase todas as conversas. "
                "Clique num fluxo para ver a tela só dele; clique de novo para tirar."
            ),
            de_onde="Da mesma leitura hora a hora dos logs, separada pelo fluxoId.",
            por_dentro=(
                "_quadro_por_fluxo(): conta por fluxo no trecho (dia, semana ou período), sem aplicar o fluxo escolhido, que só fica marcado. "
                "Ordem: NOME_DO_FLUXO como no canvas, depois os novos vistos nos logs."
            ),
        ),
        Quadro(
            nome="Semana a semana",
            mostra=("Uma tabela com semanas de 7 dias, da mais nova para a mais velha: conversas, concluídas na Maria, atendimento humano e pararam no meio."),
            como_ler=(
                "Compare a porcentagem de concluídas entre as semanas: subir é bom. A semana mais velha pode ter menos de 7 dias, porque "
                "as semanas são contadas do último dia para trás. Clique numa semana para ver a tela só dela."
            ),
            de_onde="Da mesma leitura hora a hora dos logs, somada de 7 em 7 dias.",
            por_dentro=(
                "semanas(): fatias de 7 dias contadas de trás para a frente a partir do último dia do período. "
                "A semana que contém o dia escolhido ganha a classe 'contem'. Segue o fluxo escolhido."
            ),
        ),
    ),
    tarefas=(
        Tarefa(
            titulo="Explicar um dia ruim",
            passos=(
                "Em Conversas por dia, e como terminaram, passe o mouse no dia para ver os números.",
                "Clique no dia: os cartões, a linha e o quadro Por fluxo passam a ser só dele.",
                "Veja se o dia está dentro da faixa Verde recusando a credencial.",
                "Clique de novo no dia, ou no x da etiqueta, para voltar ao período.",
            ),
        ),
        Tarefa(
            titulo="Comparar semanas",
            passos=(
                "Em Semana a semana, compare a coluna Concluídas na Maria.",
                "Clique numa semana para ver os cartões e a linha só dela.",
                "Clique de novo na mesma semana para tirar.",
            ),
        ),
        Tarefa(
            titulo="Ver o histórico de um fluxo",
            passos=(
                "No quadro Por fluxo, clique no fluxo.",
                "Os cartões, as barras, a linha e as semanas passam a contar só ele.",
                "O x da etiqueta do fluxo, no Filtro dos gráficos, tira o filtro.",
            ),
        ),
        Tarefa(
            titulo="Trocar o ambiente ou o período",
            passos=(
                "No topo, em Ambiente, escolha Produção ou Release.",
                "Clique no botão do período e escolha um atalho (Hoje, Ontem, 7, 15 ou 30 dias, Este mês, Mês passado), ou clique no primeiro e no último dia no calendário.",
                "A tela inteira se refaz, e 'Período' aparece no Filtro dos gráficos. Para voltar aos 30 dias, clique no x dele ou em Limpar.",
            ),
        ),
        Tarefa(
            titulo="Ver só um horário (por exemplo, das 14h às 16h)",
            passos=(
                "No canto direito do topo, clique no botão do horário ('Dia todo').",
                "Na régua, clique na hora das 14h e arraste até a das 15h; solte. Para uma hora só, clique nela.",
                "Os cartões, as barras, a linha, os fluxos e as semanas passam a contar só as conversas que começaram nessa faixa, em todos os dias do período. 'Horário 14h às 16h' aparece no Filtro dos gráficos.",
                "Para voltar, clique no x do horário, em Limpar, ou em 'Dia todo' na régua.",
            ),
        ),
    ),
    perguntas=(
        Pergunta(
            pergunta="Por que alguns dias são tão baixos?",
            resposta=(
                "Em geral são fins de semana e feriados, quando pouca gente procura a Defensoria pelo WhatsApp. "
                "Por isso a média do primeiro cartão conta só os dias úteis."
            ),
        ),
        Pergunta(
            pergunta="O que é a faixa Verde recusando a credencial?",
            resposta=(
                "Marca os dias seguidos em que o Verde, o sistema da Defensoria que a Maria consulta, recusou mais de 10% das consultas "
                "por causa da credencial. Nesses dias a Maria não consegue consultar e manda mais conversas para o atendimento humano."
            ),
        ),
        Pergunta(
            pergunta="Os números batem com a aba Resumo dos fluxos?",
            resposta=("Sim, no mesmo ambiente e período: as duas usam as mesmas contas, que também são as de Resultados e Desempenho do atendimento."),
        ),
        Pergunta(
            pergunta="O que conta como Pararam no meio?",
            resposta=(
                "A conversa que começou e não terminou: a pessoa parou de responder antes do fim. Não é falha da Maria por si só, "
                "mas muita parada pede atenção."
            ),
        ),
        Pergunta(
            pergunta="Por que a semana mais antiga tem menos dias?",
            resposta=("As semanas são contadas de 7 em 7 a partir do último dia do período, para trás. O que sobra no começo vira uma semana menor."),
        ),
        Pergunta(
            pergunta="Por que não consigo ver antes de 30 dias?",
            resposta=(
                "Os registros da Maria guardam só 30 dias. Um período que começa antes ganha o aviso de que passa dos 30 dias e conta só os "
                "dias guardados; um período todo fora disso aparece com o aviso de que fica fora dos dias que os logs guardam."
            ),
        ),
        Pergunta(
            pergunta="Por que a faixa do Verde não muda quando escolho um horário?",
            resposta=(
                "Porque ela marca dias: os dias seguidos em que o Verde recusou mais de 10% das consultas, contando o dia todo. "
                "Os números das conversas, sim, contam só o horário escolhido."
            ),
        ),
    ),
    termos=(
        "conversa",
        "fluxo",
        "atendimento_humano",
        "concluida_na_maria",
        "pararam_no_meio",
        "verde",
        "credencial_do_verde",
        "recusa_401_403",
        "ambiente",
        "producao",
        "release",
        "periodo",
        "log",
        "cloudwatch",
        "logs_insights",
        "leitura",
        "de_onde_vem_cada_numero",
        "regra_4",
    ),
    cuidados=(
        "Esta aba não abre já filtrada num dia vindo de outra tela; escolha o dia clicando nas barras.",
        "A faixa do Verde mostra só a maior sequência de dias seguidos de recusa dentro do período, e segue o dia todo mesmo com um horário escolhido.",
        "O dia de hoje vai só até a hora da leitura, escrita embaixo do gráfico das barras.",
        "As abas Onde param, Triagem e Problemas aparecem como em breve, sem link.",
        "Os registros guardam só 30 dias: um período mais antigo fica sem dados, e um que começa antes ganha um aviso.",
        "O período e o horário vão no endereço da página, mas trocar de aba pelo link das abas abre a outra tela no padrão dela.",
        "Nada aqui identifica uma conversa ou uma pessoa: são só contagens.",
    ),
    codigo=(
        "pages/historico.py (register_page em abas_dos_fluxos.HISTORICO, /fluxos/historico). Uma leitura só: fonte.maria_por_hora do ambiente "
        "(cache de 15 min), recortada em recortar() pelo período, o dia ou a semana e o fluxo; contas e incidente do Verde em componentes/conversas.py "
        "(dias_do_verde_recusando, maior_sequencia). Gráficos são SVG ou HTML montados no servidor, com botões por dia para a dica e o clique. "
        "O filtro_de_dia só entra pelo armazém vazio da tela 'historico', que o calendário (componentes/intervalo) lê e grava; o dia "
        "escolhido fica no hist-escolha, e o layout ignora ?dia=. O layout lê ?periodo=, ?de=&ate=, ?mes= e ?horas=. O callback atualizar "
        "roda a cada volta do relógio (1 min) e a cada troca de ambiente, período, horário ou escolha, e redesenha a régua."
    ),
    apelidos=("Histórico", "Aba Histórico"),
)

# ── Sistema ──────────────────────────────────────────────────────────────────

SISTEMA = Tela(
    chave="/sistema",
    nome="Sistema",
    onde_fica=(
        "No menu, na visão Técnica, o item Sistema. O endereço antigo /infra também abre esta tela. "
        "As nove abas ficam logo abaixo do título, e a linha do tempo aparece embaixo de todas."
    ),
    em_uma_frase="Mostra tudo o que faz a Maria funcionar por baixo: onde roda, servidores, banco, serviços de fora, versões, erros, segurança e limites.",
    para_quem=(
        "Para a equipe técnica, que cuida da casa onde a Maria mora. E para a gestão, quando precisa saber se uma queda veio da estrutura "
        "ou de um serviço de fora, como o Verde."
    ),
    quando_usar=(
        "Quando a Maria parece lenta ou fora do ar, quando chega um alerta, depois de uma publicação ou da renovação da credencial do Verde, "
        "ou para conferir se algo está perto do limite."
    ),
    quadros=(
        Quadro(
            nome="AMBIENTE e PERÍODO E HORÁRIO",
            mostra=(
                "No canto direito do topo: o ambiente (Produção ou Release) e dois botões. O do período ('Hoje · 11/12') abre o calendário de "
                "dois meses, com os atalhos Hoje, Ontem, 7, 15 e 30 dias, Este mês e Mês passado. O do horário ('Dia todo') abre a régua de "
                "horas, com a barra dos pedidos de cada hora. A tela abre em hoje, o dia todo. Desde 11/12 eles ficam no lugar de 1 h, 24 h, 7 e 14 dias."
            ),
            como_ler=(
                "O tamanho do pedaço dos gráficos segue a escolha: um dia com até 3 horas na régua, de 5 em 5 minutos (para olhar a última hora, "
                "escolha Hoje e a hora de agora na régua); um ou dois dias, hora a hora; três dias ou mais, dia a dia. Com vários dias, a régua "
                "deixa só as horas dela em cada dia. As horas são de Brasília. O endereço guarda o período e o horário: o link copiado abre a tela igual."
            ),
            de_onde="O período só muda o trecho lido do CloudWatch e dos logs; os logs guardam 30 dias, e o que for mais antigo fica de fora.",
            por_dentro=(
                "janela_de() em pages/sistema.py monta a janela de dias ('2026-12-05/2026-12-11@14-16'); fontes.dias_da_janela, limites_da_janela, "
                "passo_da_janela e faixa_a_filtrar (HORAS_DE_CINCO_MINUTOS = 3). Com vários dias e a régua, infra e serviços filtram os pontos pela "
                "hora, e as consultas do Logs Insights ganham filtro_da_faixa_no_logs (conferido na AWS em 11/12: as quatro faixas de 6 horas "
                "somam o dia todo). Componentes intervalo e regua ('sistema-horas')."
            ),
        ),
        Quadro(
            nome="Filtro dos gráficos",
            mostra=(
                "Uma faixa no topo com o período (o padrão, Hoje, sem x), o período e o horário escolhidos e o pedaço dos gráficos que você "
                "escolheu clicando, cada um com x. À direita, 'Marcos no tempo' e 'Copiar link'."
            ),
            como_ler=(
                "O pedaço muda só os cartões da aba Visão geral; a saúde de cada parte e a linha do tempo continuam sendo de agora. "
                "Clique de novo no mesmo pedaço, no x ou em Limpar para tirar; Limpar também volta a hoje, o dia todo. Trocar o período tira o pedaço."
            ),
            de_onde="Não lê nada da AWS: a escolha fica no navegador (dcc.Store sistema-escolha), presa ao período em que foi feita.",
            por_dentro=(
                "escolhido() e proxima() em pages/sistema.py: guarda a janela, o início do pedaço em ISO e os marcos; se a janela muda ou o pedaço "
                "some do gráfico, o pedaço deixa de valer. O nome da etiqueta é 'Hora 13h', '10:25' ou 'Dia 02/12'."
            ),
        ),
        Quadro(
            nome="Marcos no tempo",
            mostra=(
                "Desligados até o botão 'Marcos no tempo'. Ligados, os gráficos de pedidos e de CPU ganham uma linha tracejada numerada em cada "
                "acontecimento do período: publicação na produção, renovação da credencial, container novo, alarme disparado e começo e fim do 401 "
                "do Verde. Embaixo do gráfico, a lista com o número, o dia e a hora e o que aconteceu."
            ),
            como_ler=(
                "Serve para ligar uma mudança no gráfico a um acontecimento, como 'o tempo de resposta subiu logo depois da publicação'. "
                "A cor da linha é a mesma da linha do tempo: vermelho é 401 do Verde ou alarme; verde, publicação, container novo ou 401 que acabou; "
                "amarelo escuro, renovação. Só entram os que caem num pedaço do gráfico; com a régua, os de fora das horas ficam de fora."
            ),
            de_onde="As mesmas leituras da linha do tempo (GitHub, GitHub Actions, renovador, logs do ECS e do Verde) e os alarmes do CloudWatch.",
            por_dentro=(
                "marcos_no_grafico(): posição = início do pedaço mais a parte do passo já passada; até 12, na ordem do tempo. _linhas_dos_marcos no "
                "SVG e _lista_dos_marcos embaixo. Os alarmes só são lidos na aba Visão geral (PRECISA)."
            ),
        ),
        Quadro(
            nome="Aba Visão geral",
            mostra=(
                "A parte da casa que diz se a Maria está de pé: as cópias rodando, o esforço do servidor, os pedidos que chegaram, "
                "a saúde de cada parte e dois gráficos do período."
            ),
            como_ler=(
                "É a aba que abre primeiro. Os cartões e os gráficos seguem o período e o ambiente escolhidos no topo; "
                "a saúde de cada parte é sempre de agora. Tudo é do serviço de São Paulo do ambiente escolhido."
            ),
            de_onde=(
                "Das medições da AWS no CloudWatch (CloudFront, balanceador, ECS, RDS, Bedrock e Lambda) e dos logs da Maria, "
                "no período: de 5 em 5 minutos num dia com até 3 horas na régua, hora a hora em um ou dois dias e por dia em três dias ou mais."
            ),
            por_dentro=(
                "aba_geral(); leituras infra (infra_da_janela), agora (infra_por_hora, 24 h) e alarmes, mais as da linha do tempo "
                "(PRECISA['geral'] | DA_LINHA_DO_TEMPO). Cada aba só lê o que usa."
            ),
        ),
        Quadro(
            nome="Cópias rodando",
            mostra="Um anel com quantas cópias da Maria estão de pé agora, das que deveriam estar.",
            como_ler=(
                "Todas saudáveis é o bom. Nem todas saudáveis pede atenção, e sem cópia saudável quer dizer que a Maria está fora do ar. "
                "Embaixo vêm os reinícios no período; com um pedaço escolhido, o cartão continua mostrando a situação de agora."
            ),
            de_onde=(
                "Do balanceador (HealthyHostCount, o mínimo) e do ECS (DesiredTaskCount), na última hora que trouxe a contagem. "
                "Os reinícios contam a linha 'Application startup complete.' nos logs."
            ),
            por_dentro=(
                "_cartoes() e _anel(): ultima_hora com saudaveis não nulo; 'todas saudáveis' quando saudaveis >= desejadas. "
                "Reinícios = soma de Pedaco.reinicios na janela."
            ),
        ),
        Quadro(
            nome="CPU agora e Memória agora",
            mostra="Dois medidores: quanto do processador (CPU) e quanto da memória do servidor a Maria está usando.",
            como_ler=(
                "O alerta é em 80% de CPU: abaixo disso está tranquilo. A nota da memória diz se ela ficou estável no período ou entre quais valores variou. "
                "Com um pedaço escolhido, os medidores mostram aquele pedaço."
            ),
            de_onde="Do ECS no CloudWatch (CPUUtilization e MemoryUtilization, o máximo de cada pedaço), do serviço de São Paulo do ambiente escolhido.",
            por_dentro=(
                "_medidor(); 'agora' é o último pedaço com ponto. LIMITE_DA_CPU = 80 (dados/modelo.py, decidido em 10/11, docs/decisoes.md). "
                "Memória 'estável' quando o maior menos o menor valor dos pedaços fica abaixo de 3 pontos."
            ),
        ),
        Quadro(
            nome="Pedidos",
            mostra=(
                "Quantos pedidos chegaram ao servidor da Maria no período, com três selos: erros 5xx, minutos fora do ar e o tempo das respostas mais lentas."
            ),
            como_ler=(
                "Zero erros e zero minutos fora do ar é o bom; esses selos ficam vermelhos quando há algum. "
                "O selo dourado diz em quanto tempo saíram 99 de cada 100 respostas no pior pedaço: perto de 30 segundos é ruim, porque a entrada corta a resposta aí."
            ),
            de_onde=(
                "Do balanceador no CloudWatch: RequestCount, HTTPCode_Target_5XX_Count e TargetResponseTime (p99). Os minutos fora do ar são os minutos "
                "sem nenhum container saudável (HealthyHostCount de 1 minuto)."
            ),
            por_dentro=(
                "Pedaco.pedidos e erros = soma do balanceador; o p99 do pedaço é o maior p99 das horas dele. Minutos fora só nos últimos 15 dias "
                "(DIAS_DA_METRICA_DE_MINUTO), numa consulta a mais (com_minutos=True); antes disso o selo mostra [n]. O título muda com o pedaço escolhido."
            ),
        ),
        Quadro(
            nome="Pedidos por hora e o tempo das respostas mais lentas",
            mostra=(
                "Barras verdes com os pedidos de cada pedaço e uma linha dourada com o tempo das 1% respostas mais lentas, "
                "com um tracejado vermelho no limite de 30 s. De 5 em 5 minutos, o título diz isso; em três dias ou mais, por dia."
            ),
            como_ler=(
                "Barras altas são movimento, não problema. A linha dourada chegando perto do tracejado de 30 s pede atenção: a resposta pode ser cortada. "
                "Passe o mouse num pedaço para ver os números e clique para ver a Visão geral só dele."
            ),
            de_onde=("Do balanceador no CloudWatch (RequestCount e TargetResponseTime p99), em pedaços de 5 minutos, de uma hora ou somados por dia."),
            por_dentro=(
                "desenho_dos_pedidos(): SVG montado no servidor; o eixo do tempo para em LIMITE_DO_CORTE_S (30 s, a espera padrão do CloudFront). "
                "pedacos(): nas janelas de dias, junta as horas por dia (soma os pedidos, guarda o maior p99, CPU e memória)."
            ),
        ),
        Quadro(
            nome="Saúde de cada parte",
            mostra=("A lista do estado de agora de cada parte: Servidor (ECS), Entrada, Banco, Verde, Modelo de IA, Email NUDECON e Alarmes da conta."),
            como_ler=(
                "Funciona é o bom; atenção e com problema pedem olhar; sem uso quer dizer que não houve movimento. "
                "Alarmes da conta com nenhum ligado, em vermelho, quer dizer que não há alarme criado para o ambiente. Não muda com o pedaço escolhido."
            ),
            de_onde=(
                "Das duas últimas horas da infraestrutura hora a hora (CloudFront, balanceador, ECS, RDS, Bedrock, Lambda e o evento verde_chamada dos logs) "
                "e dos alarmes do CloudWatch com o prefixo visor-maria-."
            ),
            por_dentro=(
                "estado_agora() em componentes/infraestrutura.py: o pior entre a hora corrente e a anterior, pelos limites de estado_da_parte "
                "(dados/modelo.py, 10/11). Entrada: ruim com 5 ou mais 5xx ou 5% dos pedidos, atenção com algum. Containers: ruim sem cópia saudável; "
                "atenção com menos cópias que o desejado, reinício, CPU >= 80% ou memória >= 90%. Banco: atenção com CPU >= 60%, ruim >= 80%. "
                "Verde: ruim com 5 falhas na hora. IA: ruim com 10 recusas (conta inteira). Email: soma de erros da Lambda nas duas horas. "
                "Alarmes filtrados pelo ambiente."
            ),
        ),
        Quadro(
            nome="CPU e memória do servidor",
            mostra="Duas linhas no período: o esforço do processador (CPU, em verde) e a memória (em azul), com o tracejado do alerta em 80%.",
            como_ler=(
                "Linhas baixas e estáveis são o bom; passar do tracejado pede atenção. O ponto marcado é o pico de CPU e avisa se houve reinício naquele pedaço. "
                "Clicar num pedaço também filtra a Visão geral."
            ),
            de_onde="Do ECS no CloudWatch (CPUUtilization e MemoryUtilization, o máximo de cada pedaço).",
            por_dentro="desenho_da_cpu() em pages/sistema.py; o mesmo gráfico, sem clique, aparece na aba Servidores.",
        ),
        Quadro(
            nome="Aba Ambientes",
            mostra=(
                "A parte da casa que mostra onde a Maria roda: um cartão para cada serviço, a produção na Virgínia, a produção em São Paulo e o release em São Paulo."
            ),
            como_ler=(
                "O selo diz quem recebe o WhatsApp, quem está sem tráfego e qual é o de testes da equipe. Com as duas produções no ar, um aviso amarelo "
                "lembra que, ao renovar a credencial do Verde, as duas precisam receber a nova. Versão no ar e Segredo trocado em ficam em cinza: o Visor ainda não lê."
            ),
            de_onde=(
                "Do ECS (RunningTaskCount e DesiredTaskCount, o último ponto de 1 minuto dos últimos 10 minutos), do CloudFront (pedidos no período, "
                "que decidem quem recebe o WhatsApp), dos logs (a subida mais recente nos 30 dias) e da conferência diária da credencial (a validade)."
            ),
            por_dentro=(
                "aba_ambientes(); fonte.servicos_no_ar(janela) para os três de SERVICOS_DA_MARIA (dados/fontes.py, 03/12), cache de 5 min. "
                "'Recebe o WhatsApp' = produção com pedidos do CloudFront na janela, então muda com o período. A validade só existe em São Paulo "
                "(a conferência diária lê o segredo de lá); a Virgínia mostra [data]. Faltam leituras do ECR e do CloudTrail na função do Visor (infra/painel/iam.tf)."
            ),
        ),
        Quadro(
            nome="Containers de cada serviço",
            mostra=(
                "Na aba Servidores, a parte da casa com as máquinas: uma tabela dos três serviços com cópias, CPU média e pico, memória pico e reinícios, "
                "e embaixo o gráfico de CPU e memória do ambiente escolhido."
            ),
            como_ler=(
                "Cópias iguais às desejadas e reinícios em zero são o bom. Pico de CPU perto do alerta de 80% pede atenção. "
                "A coluna Sem memória (OOM) fica em cinza: o Visor ainda não lê."
            ),
            de_onde=(
                "Do ECS no CloudWatch, no período: CPUUtilization média e máxima e MemoryUtilization máxima; reinícios contados pela linha "
                "'Application startup complete.' nos logs de cada serviço."
            ),
            por_dentro=(
                "aba_servidores(); a tabela mostra os três serviços, seja qual for o ambiente (a produção da Virgínia aparece como 'Produção'); "
                "o gráfico é o do ambiente escolhido e não é clicável. Pontos de 5 min num dia com até 3 horas na régua, de 1 hora nas outras."
            ),
        ),
        Quadro(
            nome="Bancos (RDS)",
            mostra=("Na aba Banco, a parte da casa onde a Maria guarda em que ponto cada conversa parou: o esforço do banco agora e as conexões abertas."),
            como_ler=(
                "CPU do banco abaixo de 60% é tranquilo; a partir de 60% pede atenção e de 80% é problema. "
                "Disco usado e Conversas guardadas ficam em cinza: o Visor ainda não lê. A frase sobre as instâncias da conta é fixa, não uma leitura."
            ),
            de_onde=(
                "Do RDS no CloudWatch (CPUUtilization e DatabaseConnections, o máximo da hora), na última hora com ponto das últimas 24 horas. "
                "Não segue o período escolhido."
            ),
            por_dentro=(
                "aba_banco() usa a leitura 'agora' (infra_por_hora, 24 h, cache de 5 min). Produção e release usam a mesma instância "
                "(BANCO em dados/fontes.py: maria-chat-sp-pg), então o ambiente não muda o número."
            ),
        ),
        Quadro(
            nome="Cópias de segurança",
            mostra="Na aba Banco: a última cópia da produção, quantas cópias estão guardadas e por quantos dias.",
            como_ler="Hoje fica tudo em cinza: falta ao Visor a permissão de ler as cópias do banco.",
            de_onde="Precisaria de rds:DescribeDBSnapshots, que a função do Visor não tem.",
            por_dentro="Texto fixo com _falta() em aba_banco(); nenhuma leitura.",
        ),
        Quadro(
            nome="Serviços de fora",
            mostra=(
                "A parte da casa que fala com quem está fora: o Verde, o modelo de IA, o email ao NUDECON e a Tykhe. "
                "Para cada um, as chamadas, as que deram erro e o que acontece se ele cair."
            ),
            como_ler=(
                "Com erro em zero é o bom; erro no Verde aparece em vermelho. A coluna 9 em 10 até e a linha da Tykhe ficam em cinza: o Visor ainda não lê. "
                "A coluna Se cair explica o efeito para quem procura a Defensoria, como a conversa ir ao atendimento humano quando o Verde cai."
            ),
            de_onde=(
                "Verde: evento verde_chamada dos logs (falha é sem sucesso e diferente de 'não encontrado'). Modelo de IA: Bedrock Invocations e os erros "
                "e limitações. Email: a função Lambda maria-email-nudecon (Invocations, Errors e Throttles). No período e ambiente escolhidos."
            ),
            por_dentro=(
                "aba_fora(); chamadas_ao_verde (cache de 5 min) e as somas de infra_da_janela. A linha se chama 'Email (SES)', mas os números "
                "vêm das métricas da Lambda do email."
            ),
        ),
        Quadro(
            nome="Implantações e mudanças",
            mostra=(
                "Na aba Implantações, a parte da casa que mostra o que mudou: os pedidos de mudança que entraram na produção da Maria, "
                "as renovações da credencial do Verde e cada container novo que subiu."
            ),
            como_ler=(
                "Aparecem as 12 mudanças mais novas dos últimos 30 dias, da mais nova para a mais velha. Uma renovação com o aviso de que o container novo "
                "não subiu pede atenção. As duas linhas em cinza no fim (segredo trocado e imagem nova) são o que o Visor ainda não lê."
            ),
            de_onde=(
                "GitHub (pedidos de mudança fechados na main do maria-langgraph-pp), GitHub Actions e o log do renovador do Visor (as renovações) "
                "e os logs do ECS (a subida mais recente de cada serviço)."
            ),
            por_dentro=(
                "aba_versoes() junta _publicacoes (com título), _renovacoes e _subidas dos últimos DIAS_DO_REGISTRO (30) dias, até 12. "
                "Não segue o período nem o ambiente. Só a subida mais recente de cada serviço entra (subiu_em)."
            ),
        ),
        Quadro(
            nome="Erros mais frequentes",
            mostra="Na aba Erros e logs: as falhas mais comuns nas consultas ao Verde no período, pelo código de resposta, com quantas vezes cada uma.",
            como_ler=(
                "Nenhuma falha é o bom. Verde respondeu 401 costuma ser a credencial recusada; O Verde não respondeu quer dizer que ele não deu resposta. "
                "São só contagens, nunca o texto de uma conversa."
            ),
            de_onde="Do evento verde_chamada dos logs, agrupado por status; não conta 'não encontrado', que é a pessoa que não está no Verde.",
            por_dentro="aba_erros(); ChamadasAoVerde.erros, os 3 primeiros. Apesar do título, só entram erros do Verde.",
        ),
        Quadro(
            nome="Guarda dos logs",
            mostra="Na aba Erros e logs: por quantos dias os registros da Maria ficam guardados e quantos grupos de registros guardam para sempre.",
            como_ler=(
                "Ter prazo é o bom. Grupos sem prazo para apagar aparecem em marrom, com o nome de cada um: guardam para sempre e o custo cresce todo mês."
            ),
            de_onde="Do CloudWatch Logs (DescribeLogGroups, retentionInDays), na Virgínia e em São Paulo.",
            por_dentro=(
                "Logs da Maria = o menor prazo entre os grupos /ecs/ de GRUPOS_DE_LOG; os sem prazo ganham nome amigável por NOME_DO_GRUPO. Cache de 1 hora."
            ),
        ),
        Quadro(
            nome="Aba Segurança",
            mostra=(
                "A parte da casa que cuida das portas: vulnerabilidades nas imagens, ameaças, falhas, o painel de segurança da AWS e os alertas do código."
            ),
            como_ler=(
                "Só o cartão do código traz número: quantos alertas abertos são altos e quantos são médios; zero altos é o bom. "
                "Os outros quatro cartões dizem falta a permissão ou ficam em cinza: o Visor ainda não lê."
            ),
            de_onde=(
                "Alertas abertos do CodeQL no GitHub (code scanning, state=open) do maria-langgraph-pp. Os outros precisariam de leituras do ECR, "
                "GuardDuty, Inspector e Security Hub."
            ),
            por_dentro=(
                "aba_seguranca(); alta = critical, high ou error; média = medium ou warning. O texto diz 'de cada repositório' e o título "
                "'CodeQL e dependências', mas fonte_alertas_de_codigo lê só o CodeQL do maria-langgraph-pp. Cache de 15 min."
            ),
        ),
        Quadro(
            nome="Cotas e limites perto do teto",
            mostra="Na aba Cotas e limites: os limites da conta da AWS que passam de 70% do teto.",
            como_ler="Hoje fica tudo em cinza: falta ao Visor a permissão de ler as cotas.",
            de_onde="Precisaria de servicequotas:ListServiceQuotas e GetServiceQuota.",
            por_dentro="aba_cotas(): sem leitura, um item modelo com _falta().",
        ),
        Quadro(
            nome="Linha do tempo do sistema",
            mostra=(
                "Embaixo de todas as abas, até 8 acontecimentos dos últimos 14 dias: publicações na produção, renovações da credencial, "
                "containers novos e o começo e o fim de recusas do Verde."
            ),
            como_ler=(
                "Ponto vermelho é o início de uma recusa do Verde; verde é publicação, container novo ou recusa que acabou; amarelo escuro é renovação. "
                "Serve para ligar um problema a uma mudança. Não muda com o pedaço, o período nem o ambiente."
            ),
            de_onde=("GitHub, GitHub Actions e o log do renovador, logs do ECS e o evento verde_chamada da produção e do release (blocos de 401 ou 403)."),
            por_dentro=(
                "linha_do_tempo(); DIAS_DA_LINHA_DO_TEMPO = 14, até 8, mais nova primeiro; lê mudancas, renovacoes, incidentes e servicos "
                "em todas as abas (DA_LINHA_DO_TEMPO)."
            ),
        ),
    ),
    tarefas=(
        Tarefa(
            titulo="Ver se a Maria está no ar agora",
            passos=(
                "Abra Sistema; a aba Visão geral abre primeiro.",
                "Olhe o cartão Cópias rodando: todas saudáveis é o bom.",
                "Confira a lista Saúde de cada parte: tudo em funciona é o bom.",
                "Se algo estiver com problema, veja na Linha do tempo do sistema se houve mudança logo antes.",
            ),
        ),
        Tarefa(
            titulo="Investigar um momento lento",
            passos=(
                "No topo, escolha o dia no calendário e, se quiser, só algumas horas na régua (até 3 horas num dia mostra de 5 em 5 minutos).",
                "No gráfico dos pedidos, passe o mouse nos pedaços e procure a linha dourada perto do tracejado de 30 s.",
                "Clique no pedaço: os cartões de CPU, memória e pedidos passam a ser só dele.",
                "Clique de novo no mesmo pedaço, no x ou em Limpar para voltar.",
            ),
        ),
        Tarefa(
            titulo="Ver se uma mudança piorou a Maria",
            passos=(
                "Escolha o período em volta da mudança, por exemplo 7 dias.",
                "No Filtro dos gráficos, clique em 'Marcos no tempo'.",
                "Procure a linha numerada da publicação ou da renovação e compare o gráfico antes e depois dela.",
                "Clique de novo em 'Marcos no tempo' para tirar as linhas.",
            ),
        ),
        Tarefa(
            titulo="Olhar a última hora de perto",
            passos=(
                "No botão do período, escolha Hoje.",
                "No botão do horário, clique na hora de agora (ou arraste por até 3 horas).",
                "Os gráficos passam a ser de 5 em 5 minutos.",
            ),
        ),
        Tarefa(
            titulo="Conferir qual produção recebe o WhatsApp",
            passos=(
                "Abra a aba Ambientes.",
                "Veja qual cartão de produção tem o selo Recebe o WhatsApp.",
                "Confira a validade da credencial do Verde nos cartões de São Paulo.",
            ),
        ),
        Tarefa(
            titulo="Ver se um serviço de fora está falhando",
            passos=(
                "Abra a aba Serviços de fora e olhe a coluna Com erro de cada linha.",
                "Se o Verde tiver erros, abra a aba Erros e logs para ver os códigos que ele respondeu.",
                "Na Linha do tempo do sistema, veja se há um início de recusa do Verde.",
            ),
        ),
    ),
    perguntas=(
        Pergunta(
            pergunta="Por que tanta coisa aparece em cinza?",
            resposta=(
                "O cinza, como [n], [data e hora] ou falta a permissão, é o que o Visor ainda não consegue ler: falta essa permissão para ele na AWS. "
                "Não quer dizer que está zerado nem que está com problema."
            ),
        ),
        Pergunta(
            pergunta="Por que a saúde de cada parte não muda quando clico num pedaço do gráfico?",
            resposta=(
                "Porque ela é sempre a situação de agora, da hora atual e da anterior. Só os cartões de CPU, memória e pedidos seguem o pedaço escolhido."
            ),
        ),
        Pergunta(
            pergunta="Pedidos são conversas?",
            resposta=(
                "Não. Um pedido é cada chamada que chega ao servidor da Maria; uma conversa gera vários pedidos. Para contar conversas, use a tela Fluxos."
            ),
        ),
        Pergunta(
            pergunta="Por que há duas produções?",
            resposta=(
                "A Maria tem um serviço de produção em São Paulo e outro na Virgínia. A aba Ambientes mostra qual recebe o WhatsApp no período. "
                "Enquanto as duas estiverem no ar, a renovação da credencial do Verde precisa chegar às duas."
            ),
        ),
        Pergunta(
            pergunta="O que é bom nesta tela?",
            resposta=(
                "Todas as cópias saudáveis, CPU abaixo de 80%, nenhum erro 5xx, zero minutos fora do ar, respostas bem abaixo de 30 segundos, "
                "tudo em funciona na saúde de cada parte e nenhum erro nos serviços de fora."
            ),
        ),
        Pergunta(
            pergunta="Por que o banco mostra o mesmo número na produção e no release?",
            resposta=("Os dois ambientes usam o mesmo banco. E a aba Banco mostra sempre a última hora, não o período escolhido no topo."),
        ),
    ),
    termos=(
        "ambiente",
        "producao",
        "release",
        "sao_paulo_e_virginia",
        "periodo",
        "pedaco_do_grafico",
        "container",
        "copias_rodando",
        "reinicio",
        "ecs",
        "cpu_e_memoria",
        "balanceador",
        "erro_5xx",
        "p99",
        "tempo_de_resposta",
        "cloudfront",
        "banco_rds",
        "verde",
        "credencial_do_verde",
        "recusa_401_403",
        "segredo",
        "bedrock",
        "modelo_de_ia",
        "email_nudecon",
        "tykhe",
        "alarme",
        "publicacao",
        "pull_request",
        "ecr",
        "cloudtrail",
        "codeql",
        "servicos_de_seguranca_da_aws",
        "cota",
        "log",
        "cloudwatch",
        "retencao_dos_logs",
        "qa",
        "leitura",
        "cinza_sem_leitura",
        "de_onde_vem_cada_numero",
    ),
    cuidados=(
        "O que aparece em cinza ([n], [data e hora], [imagem], falta a permissão) o Visor ainda não lê: a versão no ar, a troca do segredo, "
        "o disco e as cópias do banco, a falta de memória dos containers, as cotas, a segurança da conta, a demora do Verde, da IA e do email, e a Tykhe.",
        "A Visão geral, a Saúde de cada parte e os serviços de fora são do serviço de São Paulo do ambiente escolhido; a produção da Virgínia aparece só nas abas Ambientes e Servidores.",
        "Os minutos fora do ar só existem para os últimos 15 dias; num período mais antigo, o selo fica em cinza.",
        "A tela abre em hoje, desde 0h; antes de 11/12 abria nas últimas 24 horas.",
        "A aba Banco mostra sempre a última hora. As abas Implantações e a Linha do tempo não seguem o período nem o ambiente.",
        "A escolha de um pedaço do gráfico só vale na aba Visão geral.",
        "A aba Segurança fala em alertas de cada repositório, mas hoje conta só os alertas do código da Maria.",
        "Nada aqui identifica uma conversa: são só contagens e medições.",
    ),
    codigo=(
        "pages/sistema.py (register_page /sistema, order 3); app.py redireciona /infra para /sistema (301, com a mesma consulta, mas o layout "
        "do Sistema ignora ?dia=); ?aba=<chave> abre uma aba. Peças de componentes/infraestrutura.py (estado_agora) e limites de dados/modelo.py "
        "(PARTES_DA_INFRA, estado_da_parte, LIMITE_DA_CPU 80, LIMITE_DO_CORTE_S 30). ler() busca em paralelo (dados/telas.ler_ja) só as leituras "
        "da aba (PRECISA) mais as da linha do tempo: infra_da_janela, infra_por_hora, alarmes, servicos_no_ar, credencial (produção e release), "
        "chamadas_ao_verde, mudancas_nas_aplicacoes, renovacoes, incidentes_de_credencial, grupos_de_log e alertas_de_codigo. Janelas em "
        "dados/fontes.py (janela_de_dias, dias_da_janela, limites_da_janela, faixa_a_filtrar); validades em dados/consultas.py (5 min; a janela "
        "de dias que já passaram fecha e fica guardada). "
        "Gráficos em SVG montados no servidor, com zonas HTML para a dica e o clique."
    ),
    apelidos=("Infra", "Infraestrutura", "tela Infra"),
)

TELAS: tuple[Tela, ...] = (FLUXOS, HISTORICO, SISTEMA)

# ── Glossário ────────────────────────────────────────────────────────────────

TERMOS: dict[str, Termo] = {
    "conversa": Termo(
        nome="Conversa",
        simples="Cada atendimento de uma pessoa com a Maria pelo WhatsApp, do primeiro contato ao fim. Conta no dia em que começou.",
        tecnico=(
            "Nos logs, um chatId com o evento atendimento_criado; os eventos da mesma conversa são juntados pelo chatId, que nunca sai da consulta (regra 4)."
        ),
    ),
    "fluxo": Termo(
        nome="Fluxo",
        simples="Um caminho de atendimento da Maria para um tipo de caso, como Pessoa presa, Violência doméstica ou Plano de saúde.",
        tecnico="fluxoId nos logs; os nomes conhecidos ficam em NOME_DO_FLUXO (dados/modelo.py); um fluxo novo aparece pelo começo do código.",
    ),
    "atendimento_humano": Termo(
        nome="Atendimento humano",
        simples="Quando a Maria não resolve sozinha e a conversa vai para o atendimento humano da Defensoria.",
        tecnico="Conversa com atendimento_finalizado e motivoHandoff preenchido; o motivo diz por quê (rg_nao_encontrado, falha_infra_verde e outros).",
    ),
    "concluida_na_maria": Termo(
        nome="Concluída na Maria",
        simples="Conversa que chegou ao fim sem precisar do atendimento humano. Quanto maior essa parte, melhor.",
        tecnico="terminaram menos humano: atendimento_finalizado sem motivoHandoff (Dia.concluidas em componentes/conversas.py).",
    ),
    "pararam_no_meio": Termo(
        nome="Pararam no meio",
        simples="Conversa que começou e não terminou: a pessoa parou de responder no caminho.",
        tecnico="Conversa sem atendimento_finalizado, separada pelo número de resposta_recebida (nenhuma, 1 a 2, 3 a 4, 5 ou mais).",
    ),
    "funil": Termo(
        nome="Funil",
        simples="Um gráfico que mostra quantas conversas chegam a cada etapa, do começo ao fim. A maior queda mostra onde as pessoas desistem.",
        tecnico="Na tela Fluxos: começaram, responderam à 1ª pergunta (começaram menos sem_resposta), terminaram e concluídas.",
    ),
    "triagem_por_escrita_livre": Termo(
        nome="Triagem por escrita livre",
        simples="Quando a pessoa escreve o que precisa com as próprias palavras e a Maria decide para onde mandar.",
        tecnico=(
            "O orquestrador da Maria; eventos orquestrador_fluxo_identificado, orquestrador_redirecionado, orquestrador_finalizado_sem_fluxo, "
            "orquestrador_pergunta_enviada e orquestrador_inconsistencia."
        ),
    ),
    "tykhe": Termo(
        nome="Tykhe",
        simples=("O sistema que atende a pessoa pelo WhatsApp e chama a Maria. Quando o pedido não é de um fluxo da Maria, a conversa volta para a Tykhe."),
        tecnico="Chama a API da Maria pela entrada do CloudFront; o Visor ainda não lê a saúde da Tykhe (linha em cinza em Serviços de fora).",
    ),
    "tipo_de_caso": Termo(
        nome="Tipo de caso",
        simples="O assunto que a Maria devolve à Tykhe quando o pedido não é de um fluxo dela, como saúde, novo processo ou agendamentos.",
        tecnico="Campo tipoCaso de orquestrador_redirecionado; lista em NOME_DO_TIPO_DE_CASO, espelho de src/maria/fluxos/tipos_tykhe.py.",
    ),
    "verde": Termo(
        nome="Verde",
        simples=(
            "O sistema da Defensoria, fora da AWS, que a Maria consulta para achar a pessoa e o processo. Se ele falha, a conversa vai para o atendimento humano."
        ),
        tecnico="Evento verde_chamada nos logs, com resultado, status e tipoErro; 'nao_encontrado' não conta como falha.",
    ),
    "credencial_do_verde": Termo(
        nome="Credencial do Verde",
        simples="A chave que dá à Maria o direito de consultar o Verde. Ela vence e precisa ser renovada.",
        tecnico=(
            "Conferida todo dia pelo verificar-token-verde.yml (linha 'status atual') e renovada por ele ou pelo renovador do Visor; "
            "o Visor nunca lê o valor, só a validade pelos logs."
        ),
    ),
    "recusa_401_403": Termo(
        nome="Recusa 401 ou 403",
        simples="Quando o Verde recusa a consulta porque a credencial venceu ou não vale. Nesses dias a Maria não consegue consultar.",
        tecnico="verde_chamada com status 401 ou 403; o dia é marcado com mais de 10% de recusas (conversas.RECUSA_QUE_MARCA).",
    ),
    "ambiente": Termo(
        nome="Ambiente",
        simples="Qual Maria você está olhando: a Produção, que atende de verdade, ou o Release, onde a equipe testa.",
        tecnico="Ambiente.PRODUCAO e Ambiente.RELEASE (dados/modelo.py); cada um com o seu grupo de logs, serviço no ECS e distribuição do CloudFront.",
    ),
    "producao": Termo(
        nome="Produção",
        simples="A Maria que atende quem procura a Defensoria de verdade.",
        tecnico=(
            "Serviço api-prod-sp no cluster maria-langgraph-pp-sp (São Paulo) e o serviço da Virgínia (maria-langgraph-pp/api); nos logs, os dois grupos somam."
        ),
    ),
    "release": Termo(
        nome="Release",
        simples="A Maria de testes da equipe, onde uma versão é conferida antes de ir para a produção.",
        tecnico="Serviço api-release-sp no cluster maria-langgraph-pp-sp, em São Paulo, com o código da branch staging.",
    ),
    "sao_paulo_e_virginia": Termo(
        nome="São Paulo e Virgínia",
        simples="As duas regiões da AWS onde a Maria tem servidores: São Paulo, no Brasil, e Virgínia, nos Estados Unidos.",
        tecnico="sa-east-1 e us-east-1. O CloudFront e a Lambda do email mandam as métricas para us-east-1.",
    ),
    "periodo": Termo(
        nome="Período",
        simples="O intervalo de tempo que a tela mostra, escolhido no topo.",
        tecnico="painel/periodo.py e componentes/intervalo.py: o calendário de dois meses, com Hoje, Ontem, 7, 15 e 30 dias, Este mês e Mês passado. No Sistema, vira a janela de dias de fontes.janela_de_dias.",
    ),
    "pedaco_do_grafico": Termo(
        nome="Pedaço do gráfico",
        simples="Cada parte dos gráficos do Sistema: 5 minutos num dia com até 3 horas na régua, uma hora em um ou dois dias, e um dia em três dias ou mais.",
        tecnico="Pedaco em pages/sistema.py; pedacos() junta as horas por dia nas janelas de dias.",
    ),
    "filtro_de_dia": Termo(
        nome="Filtro de dia",
        simples=("Quando você chega a uma tela vinda de outra com um dia escolhido, ela mostra só aquele dia, com uma faixa no topo e o botão Tirar o filtro."),
        tecnico="componentes/filtro_de_dia.py; o dia vem no endereço (?dia=AAAA-MM-DD) e vale só dentro dos 30 dias de registro.",
    ),
    "leitura": Termo(
        nome="Leitura",
        simples="Cada vez que o Visor busca um número na fonte. A hora da leitura fica junto, para você saber se o número é recente.",
        tecnico=(
            "Leitura (dados/modelo.py): valor, estado (OK, VAZIO, INDISPONIVEL), fonte e lido_em; cache em disco com a validade de cada consulta "
            "(dados/consultas.py)."
        ),
    ),
    "cinza_sem_leitura": Termo(
        nome="Em cinza",
        simples="O que aparece em cinza, como [n] ou falta a permissão, o Visor ainda não lê. Não quer dizer zero nem problema.",
        tecnico="Classe sis-falta no Sistema; em geral falta a permissão na função do Visor (infra/painel/iam.tf).",
    ),
    "de_onde_vem_cada_numero": Termo(
        nome="De onde vem cada número",
        simples="A lista no pé da tela que diz de onde saiu cada número, com que atraso e a que horas foi lido. Clique para abrir.",
        tecnico="blocos.lista_de_fontes: o nome da fonte, o identificador técnico (grupo de logs, métrica) e o atraso.",
    ),
    "log": Termo(
        nome="Log (registro)",
        simples=(
            "O diário que a Maria escreve enquanto trabalha: cada conversa que começa, cada resposta, cada erro. O Visor só conta essas linhas, sem ler o que a pessoa escreveu."
        ),
        tecnico="Linhas JSON nos grupos /ecs/ do CloudWatch Logs, guardadas 30 dias; o Visor lê só eventos e contagens.",
    ),
    "cloudwatch": Termo(
        nome="CloudWatch",
        simples="O serviço da AWS que guarda os registros e as medições da Maria.",
        tecnico="CloudWatch Logs (grupos de log) e CloudWatch Metrics (GetMetricData), nas duas regiões.",
    ),
    "logs_insights": Termo(
        nome="Logs Insights",
        simples="A ferramenta da AWS que faz contas em cima dos registros. Cobra pelo que lê, por isso o Visor guarda as respostas por alguns minutos.",
        tecnico="StartQuery e GetQueryResults; as consultas estão em dados/real.py, cada uma declarada com janela e validade em dados/consultas.py.",
    ),
    "container": Termo(
        nome="Container",
        simples="Uma caixa onde a Maria roda, como um computador alugado. Cada cópia da Maria é um container.",
        tecnico="Tarefa do ECS; a imagem fica guardada no ECR.",
    ),
    "copias_rodando": Termo(
        nome="Cópias rodando",
        simples="Quantas cópias da Maria estão de pé, das que deveriam estar. Se nenhuma está, a Maria está fora do ar.",
        tecnico="HealthyHostCount do balanceador e RunningTaskCount e DesiredTaskCount do ECS ContainerInsights.",
    ),
    "reinicio": Termo(
        nome="Reinício",
        simples="Quando uma cópia da Maria desliga e liga de novo, por publicação, renovação da credencial ou falha.",
        tecnico="Contado pela linha 'Application startup complete.' nos logs do serviço.",
    ),
    "ecs": Termo(
        nome="ECS",
        simples="O serviço da AWS que liga, desliga e vigia as cópias da Maria.",
        tecnico="Elastic Container Service; métricas AWS/ECS e ECS/ContainerInsights por cluster e serviço.",
    ),
    "cpu_e_memoria": Termo(
        nome="CPU e memória",
        simples="CPU é o esforço do processador do servidor; memória é o espaço de trabalho dele. Perto de 100%, o servidor fica lento ou reinicia.",
        tecnico="AWS/ECS CPUUtilization e MemoryUtilization; atenção a partir de 80% de CPU e de 90% de memória (dados/modelo.py).",
    ),
    "balanceador": Termo(
        nome="Balanceador",
        simples="A peça que recebe os pedidos e divide entre as cópias da Maria. É dele que vêm a contagem de pedidos e o tempo das respostas.",
        tecnico="Application Load Balancer: RequestCount, HTTPCode_Target_5XX_Count, TargetResponseTime e HealthyHostCount do target group de cada ambiente.",
    ),
    "erro_5xx": Termo(
        nome="Erro 5xx",
        simples="Quando o servidor da Maria não conseguiu responder um pedido por falha dele. Zero é o bom.",
        tecnico="Códigos HTTP de 500 a 599; HTTPCode_Target_5XX_Count do balanceador ou 5xxErrorRate do CloudFront.",
    ),
    "p99": Termo(
        nome="99 em 100 até (p99)",
        simples="O tempo em que saíram 99 de cada 100 respostas: mostra as mais lentas. Perto de 30 segundos é ruim.",
        tecnico="Percentil 99 de TargetResponseTime do balanceador; no pedaço de um dia, o maior p99 das horas dele.",
    ),
    "tempo_de_resposta": Termo(
        nome="Tempo de resposta",
        simples="Quanto a Maria leva para responder. Acima de 10 segundos pede atenção; a partir de 30, a resposta é cortada.",
        tecnico="LIMITE_DE_LENTIDAO_S = 10 e LIMITE_DO_CORTE_S = 30 em dados/modelo.py; 'request completed' com responseTime de 30000 ms ou mais conta como cortada.",
    ),
    "cloudfront": Termo(
        nome="CloudFront (entrada)",
        simples="A porta de entrada da Maria: recebe o pedido da Tykhe e passa ao servidor. Se a resposta passa de 30 segundos, ela corta.",
        tecnico="Uma distribuição por serviço; métricas Requests, 5xxErrorRate e 4xxErrorRate em us-east-1 (Region=Global); espera da origem padrão de 30 s.",
    ),
    "banco_rds": Termo(
        nome="Banco (RDS)",
        simples="Onde a Maria guarda em que ponto cada conversa parou, para continuar de onde parou.",
        tecnico="Amazon RDS maria-chat-sp-pg, com o proxy maria-chat-sp-proxy; o mesmo para produção e release.",
    ),
    "segredo": Termo(
        nome="Segredo",
        simples="Uma informação guardada com cuidado, como a credencial do Verde, que a Maria usa sem mostrar a ninguém.",
        tecnico="AWS Secrets Manager; o Visor nunca lê o valor. A troca do segredo precisaria do CloudTrail.",
    ),
    "bedrock": Termo(
        nome="Bedrock",
        simples="O serviço da AWS que dá acesso aos modelos de inteligência artificial que a Maria usa.",
        tecnico="Métricas AWS/Bedrock por ModelId: Invocations, InvocationClientErrors, InvocationServerErrors e InvocationThrottles.",
    ),
    "modelo_de_ia": Termo(
        nome="Modelo de IA",
        simples="O programa de inteligência artificial (IA) que ajuda a Maria a entender o que a pessoa escreveu.",
        tecnico="Em São Paulo, o Qwen (qwen.qwen3-vl-235b-a22b) no Bedrock, para a inferência ficar no Brasil; as recusas contam na conta inteira.",
    ),
    "email_nudecon": Termo(
        nome="Email ao NUDECON",
        simples="O email que a Maria manda ao NUDECON com o pedido do fluxo de plano de saúde. Se falha, o núcleo não recebe o caso.",
        tecnico="Função Lambda maria-email-nudecon; métricas AWS/Lambda Invocations, Errors e Throttles em us-east-1.",
    ),
    "alarme": Termo(
        nome="Alarme",
        simples="Um aviso automático da AWS para a equipe quando um número passa do limite.",
        tecnico="CloudWatch Alarms com o prefixo visor-maria- (infra/alertas); DescribeAlarms e DescribeAlarmHistory.",
    ),
    "publicacao": Termo(
        nome="Publicação",
        simples="Quando uma versão nova da Maria entra no ar.",
        tecnico="Pedido de mudança fechado na main do maria-langgraph-pp; a publicação sobe um container novo no ECS.",
    ),
    "pull_request": Termo(
        nome="Pedido de mudança (PR)",
        simples="O pedido de juntar uma mudança ao código, conferido antes de entrar. Na linha do tempo aparece como PR com o número.",
        tecnico="Pull request do GitHub; o Visor lê os fechados na main dos últimos 30 dias.",
    ),
    "ecr": Termo(
        nome="ECR (imagens)",
        simples="Onde ficam guardadas as versões empacotadas da Maria, prontas para subir.",
        tecnico="Elastic Container Registry; a versão no ar e a varredura de vulnerabilidades (ecr:DescribeImageScanFindings) estão sem permissão.",
    ),
    "cloudtrail": Termo(
        nome="CloudTrail",
        simples="O registro da AWS de quem mudou o quê na conta, como a troca de um segredo.",
        tecnico="Eventos de API da conta; o Visor não tem a leitura, por isso a troca do segredo fica em cinza.",
    ),
    "codeql": Termo(
        nome="CodeQL",
        simples="Uma ferramenta do GitHub que lê o código da Maria procurando falhas de segurança e abre alertas.",
        tecnico="Code scanning do GitHub (codeql.yml, #502), alertas state=open; critical, high e error contam como altos.",
    ),
    "servicos_de_seguranca_da_aws": Termo(
        nome="GuardDuty, Inspector e Security Hub",
        simples="Serviços da AWS que vigiam ameaças, procuram falhas e juntam o estado de segurança da conta. O Visor ainda não tem permissão de ler.",
        tecnico="guardduty:ListDetectors, inspector2:ListFindings e securityhub:DescribeHub, que faltam na função do Visor.",
    ),
    "cota": Termo(
        nome="Cota",
        simples="Um limite que a AWS põe em cada serviço da conta. Perto do teto, algo pode parar de funcionar.",
        tecnico="Service Quotas (servicequotas:ListServiceQuotas e GetServiceQuota); a tela mostraria só as acima de 70%.",
    ),
    "retencao_dos_logs": Termo(
        nome="Guarda dos logs",
        simples="Por quantos dias os registros ficam guardados antes de serem apagados. Sem prazo, ficam para sempre e o custo cresce.",
        tecnico="retentionInDays de cada grupo (logs:DescribeLogGroups); 30 dias nos grupos da aplicação.",
    ),
    "qa": Termo(
        nome="QA",
        simples="A conferência de qualidade: os testes que rodam antes de uma versão ir para a produção.",
        tecnico="O ponta a ponta do CI e o QA da staging; a tela QA mostra as rodadas e os alertas do código.",
    ),
    "regra_4": Termo(
        nome="Regra 4",
        simples="A regra do Visor de nunca identificar ninguém: só contagens, nunca o texto, o nome ou o número de uma conversa.",
        tecnico="Citada no código das telas ('Nada identifica uma conversa (regra 4)'); o chatId só junta eventos dentro da consulta e não sai dela.",
    ),
}
