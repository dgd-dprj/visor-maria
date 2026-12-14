"""O guia das telas Desempenho do atendimento, Custos e Custos da Aplicação (visão Gestão)."""

from __future__ import annotations

from painel.guia.modelo import Pergunta, Quadro, Tarefa, Tela, Termo

# ── Desempenho do atendimento ─────────────────────────────────────────────

DESEMPENHO = Tela(
    chave="/desempenho",
    nome="Desempenho do atendimento",
    onde_fica=(
        "No menu, na visão Gestão (botão Gestão no topo do menu), o item Desempenho do atendimento. A tela da Maria na Gestão "
        "também leva a ela, em Onde ver mais. No celular, o menu abre pelo botão Menu."
    ),
    em_uma_frase=(
        "Mostra se a Maria resolve as conversas: quantas terminam nela, quantas vão para o atendimento humano, por quê, e se as regras são cumpridas."
    ),
    para_quem=(
        "A gestão da DGD e quem cuida das perguntas da conversa. Serve para decidir onde mexer (as perguntas, a regra do serviço ou "
        "os sistemas) e para acompanhar se a Maria melhora ou piora."
    ),
    quando_usar=(
        "Para saber como a Maria está atendendo no mês, para entender por que conversas não terminaram nela, ou num dia ruim, "
        "para ver se algo saiu do normal (por exemplo, o Verde recusando a consulta)."
    ),
    quadros=(
        Quadro(
            nome="Selo ao lado do nome",
            mostra="Diz se os números são reais e até que dia os registros vão: 'dados reais · logs até' o dia de hoje.",
            como_ler="Selo verde é leitura feita. 'Sem a leitura das conversas agora' quer dizer que a tela não conseguiu ler e mostra menos quadros.",
            de_onde="Do estado da leitura das conversas hora a hora nos logs de produção (CloudWatch).",
            por_dentro="desempenho._selo: olha dados.horas.estado (Estado.OK). Refeito a cada volta do relógio pelo callback atualizar.",
        ),
        Quadro(
            nome="PERÍODO E HORÁRIO",
            mostra=(
                "Dois botões no canto direito. O do período ('30 dias · 12/11 a 11/12') abre o calendário de dois meses, com os atalhos "
                "Hoje, Ontem, 7, 15 e 30 dias, Este mês e Mês passado; clique no primeiro dia e depois no último. O do horário ('Dia todo') "
                "abre a régua de horas. A tela abre em 30 dias, o dia todo."
            ),
            como_ler=(
                "O período muda os indicadores, os motivos e o funil. O gráfico de 30 dias e as regras do atendimento não mudam com ele. "
                "As horas são de Brasília."
            ),
            de_onde="Só recorta a mesma leitura de 30 dias: os logs guardam 30 dias.",
            por_dentro=(
                "componentes/intervalo.filtro_de_intervalo(ID_DO_PERIODO) e intervalo.registrar(ID_DO_PERIODO, TELA, PADRAO, com_ligados=False), "
                "como na Resultados. O endereço guarda o filtro: ?periodo=7dias, ?de=&ate=, ?mes=, ?dia= e ?horas=14-16. Período que passa de "
                "DIAS_DO_REGISTRO (30) ganha o aviso 'O período passa dos 30 dias que os logs guardam'."
            ),
        ),
        Quadro(
            nome="Régua de horas (botão do horário)",
            mostra=(
                "As 24 horas lado a lado, cada uma com uma barra clara da quantidade de conversas que começaram nela no período, e os atalhos "
                "Dia todo, Madrugada (0h às 6h), Manhã (6h às 12h), Tarde (12h às 18h) e Noite (18h às 24h)."
            ),
            como_ler=(
                "Clique numa hora para ver só ela, ou arraste por várias (das 14h às 16h, por exemplo). A faixa vale para todos os dias do "
                "período. Muda os indicadores, o gráfico de 30 dias, os motivos e o funil; as regras do atendimento olham sempre o dia todo, "
                "e a faixa vermelha do 401 do Verde também. As barras são só para orientar: o número de cada hora aparece ao passar o mouse."
            ),
            de_onde="A mesma leitura hora a hora dos logs de produção: as conversas e os motivos contam na hora em que a conversa começou; o Verde, na hora em que aconteceu.",
            por_dentro=(
                "componentes/regua.py (filtro_de_horas, miolo, REGUA_JS no navegador) e conversas.so_nas_horas, faixa_de_horas e "
                "por_hora_do_dia. O valor fica no dcc.Store desemp-horas como '14-16' (a hora do fim fora) ou None."
            ),
        ),
        Quadro(
            nome="Faixa do filtro (topo da tela)",
            mostra="Aparece quando um dia foi escolhido no gráfico: 'Filtrado em' o dia, com o botão Tirar o filtro.",
            como_ler=(
                "Diz o que mudou: os indicadores, os motivos e o funil passam a ser só daquele dia. As regras do atendimento seguem com hoje e os 30 dias."
            ),
            de_onde="Do filtro de dia guardado na própria tela.",
            por_dentro=(
                "filtro_de_dia.registrar(TELA, filtrado, de_agora) com os dois textos; faixa e armazem com tela='desempenho'. "
                "Um link com ?dia=AAAA-MM-DD abre a tela já filtrada (layout lê filtro_de_dia.ler)."
            ),
        ),
        Quadro(
            nome="TIPOS",
            mostra="Os tipos da Maria (IA generativa, Conversa com fluxos, Integrações externas) e um aviso.",
            como_ler="O aviso lembra que só a Maria tem estes indicadores lidos. As outras aplicações aparecem juntas na Visão geral da Gestão.",
            de_onde="Texto fixo da tela.",
            por_dentro="desempenho._situacao e MARIA_TIPOS.",
        ),
        Quadro(
            nome="Indicadores do atendimento",
            mostra=(
                "Seis cartões com os números que mostram se a Maria está atendendo bem. Cada um traz a linha dos últimos 30 dias, "
                "a fonte e o responsável (DGD)."
            ),
            como_ler=(
                "Os cartões contam só o fluxo escolhido no quadro de 30 dias (a tela abre em Pessoa presa), menos o do Verde. Todos dizem "
                "'meta a definir': ainda não há meta, por isso o topo diz '0 com meta'. Conversas, Verde e maior motivo olham o último dia; "
                "com um horário que hoje ainda não começou (Noite às 15h), olham o dia anterior do período, e com o período só de hoje "
                "dizem 'ainda não'."
            ),
            de_onde=(
                "Dos logs de produção no CloudWatch, contados hora a hora pelo Logs Insights: os eventos de conversa criada, resposta "
                "recebida, atendimento finalizado e consulta ao Verde. Só contagens."
            ),
            por_dentro=(
                "desempenho._indicadores sobre MariaPorHora (fonte.maria_por_hora(PRODUCAO), cache de 15 minutos). Conversas, Verde e "
                "maior motivo usam o último dia do recorte; concluídas, atendimento humano e paradas somam o recorte inteiro "
                "(_dias_do_recorte: dia escolhido, senão trecho do funil, senão o período). A linha é _mini, um SVG só com a forma."
            ),
        ),
        Quadro(
            nome="CONVERSAS EM [dia]",
            mostra="Quantas conversas começaram no último dia do recorte, e uma barra com a parte do recorde dos 30 dias.",
            como_ler="A barra compara com o dia de mais conversas nos 30 dias. Barra curta só diz que o dia teve menos conversas, não que foi ruim.",
            de_onde="Conversas que começaram, pelo evento atendimento_criado nos logs de produção.",
            por_dentro="Dia.comecaram do último dia; recorde = max(_trinta) de comecaram; _pc arredonda a porcentagem.",
        ),
        Quadro(
            nome="CONCLUÍDAS NA MARIA",
            mostra="Quantas conversas do recorte terminaram na Maria, sem ir para o atendimento humano, e a parte delas no anel.",
            como_ler="Quanto maior, melhor. Compare com a linha dos 30 dias para ver se subiu ou caiu.",
            de_onde="Conversas com atendimento finalizado sem motivo de atendimento humano, contadas no dia em que começaram.",
            por_dentro="Dia.concluidas = terminaram menos humano (componentes/conversas.py), somado com _somar no recorte.",
        ),
        Quadro(
            nome="ATENDIMENTO HUMANO",
            mostra="Quantas conversas do recorte foram para o atendimento humano, e a parte delas no anel.",
            como_ler=("Não é sempre ruim: quando o caso está fora do que a Maria atende, encaminhar é o certo. Veja o motivo em 'Por que não concluíram'."),
            de_onde="Atendimento finalizado com motivo de atendimento humano (campo motivoHandoff), no dia em que a conversa começou.",
            por_dentro="Dia.humano, da consulta CONVERSAS_POR_HORA em dados/real.py (f > 0 e e > 0 por chatId).",
        ),
        Quadro(
            nome="PARARAM NO MEIO",
            mostra="Quantas conversas do recorte começaram e não terminaram: quem conversava parou de responder.",
            como_ler="Quanto menor, melhor. As conversas de hoje que ainda estão em curso também aparecem aqui até terminarem.",
            de_onde="Conversas sem atendimento finalizado, separadas pelo número de respostas que deram.",
            por_dentro="Dia.pararam = sem_resposta + pararam_ate2 + pararam_ate4 + pararam_mais.",
        ),
        Quadro(
            nome="VERDE ACEITOU A CONSULTA",
            mostra="Quantas consultas ao Verde foram aceitas no último dia do recorte, de quantas, e quantas tiveram erro.",
            como_ler=(
                "Fica verde com 90% ou mais aceitas e amarelo abaixo disso. Conta as consultas de todos os fluxos, não só o escolhido. "
                "'Nenhuma' quer dizer que ninguém consultou o Verde no dia."
            ),
            de_onde="Do evento de consulta ao Verde (verde_chamada) nos logs de produção: aceita é a consulta com resultado sucesso.",
            por_dentro="verde_por_dia(valor), contagens 'aceitas', 'recusadas' (401 ou 403) e 'outras'; VERDE_NORMAL = 0.9.",
        ),
        Quadro(
            nome="MAIOR MOTIVO DO ATEND. HUMANO",
            mostra="O motivo de atendimento humano mais comum no último dia do recorte, com a parte dele nos encaminhamentos do dia.",
            como_ler="Mostra para onde olhar primeiro. 'Nenhum' quer dizer que nenhuma conversa foi para o atendimento humano no dia.",
            de_onde="Dos motivos (motivoHandoff) dos atendimentos finalizados, no dia em que a conversa começou, como o cartão de atendimento humano.",
            por_dentro="motivos_por_dia(valor, fluxo).most_common(1); nome pelo NOME_DO_DESENHO ou nome_do_desfecho.",
        ),
        Quadro(
            nome="30 dias de [fluxo]",
            mostra=(
                "Um botão por fluxo, com as conversas de 30 dias, e as barras de cada dia: concluídas na Maria (verde), atendimento humano "
                "(dourado) e pararam (cinza). A linha é a parte concluída, no eixo da direita."
            ),
            como_ler=(
                "Dias com faixa vermelha são dias em que o Verde recusou mais de 10% das consultas; a maior sequência ganha o rótulo "
                "'401 do Verde'. Nesses dias, a linha de concluídas costuma cair. O gráfico mostra sempre os 30 dias, qualquer que seja o período."
            ),
            de_onde=(
                "A mesma leitura hora a hora dos logs de produção. Cada conversa conta no dia em que começou. As recusas são as consultas "
                "ao Verde com status 401 ou 403."
            ),
            por_dentro=(
                "_trinta_dias e _figura_dos_30_dias; botões de NOME_DO_FLUXO mais os fluxos com conversa; dias_do_verde_recusando "
                "(RECUSA_QUE_MARCA = 0.1) e maior_sequencia em componentes/conversas.py; filtro_de_dia.grafico(TELA, 'dias') e destacar."
            ),
        ),
        Quadro(
            nome="FILTROS ATIVOS",
            mostra=(
                "A linha logo abaixo dos tipos, como na Resultados: o período (com x quando não é o de 30 dias), o horário, o dia e o "
                "trecho do funil escolhidos, cada um com x, e Limpar. À direita, 'Comparar com o período anterior' e 'Copiar link'."
            ),
            como_ler=(
                "O x tira só aquele filtro; Limpar tira todos e volta aos 30 dias, o dia todo. 'Comparar com o período anterior' (desligado "
                "por padrão) mostra nos cartões de concluídas, atendimento humano e paradas a diferença, em pontos percentuais, para o mesmo "
                "número de dias logo antes, na mesma faixa de horas. Só funciona com até 15 dias, porque o registro guarda 30. 'Copiar link' "
                "copia o endereço, que guarda os filtros."
            ),
            de_onde="Do que foi escolhido na tela.",
            por_dentro=(
                "desempenho._filtros e _botao_comparar; conversas.anterior e variacao (as mesmas da Resultados). Cliques com o='tirar' e "
                "v='periodo', 'horas', 'dia', 'trecho' ou 'tudo'; o período e as horas voltam ao padrão em escolher."
            ),
        ),
        Quadro(
            nome="Por que não concluíram",
            mostra=(
                "As conversas que não terminaram na Maria, separadas em grupos e motivos. O topo diz quantas foram e o trecho de dias que está sendo contado."
            ),
            como_ler=(
                "Um grupo grande diz onde mexer. 'Fora do que a Maria atende' costuma ser encaminhamento certo; 'Falha técnica' (ou "
                "'Falha do Verde') e 'Sem motivo' pedem a equipe técnica; 'Não deu para identificar', 'A Maria não entendeu' e "
                "'Pararam no meio' pedem rever as perguntas."
            ),
            de_onde=("Dos logs de produção: os motivos de atendimento humano, no dia em que a conversa terminou, e as paradas, no dia em que começou."),
            por_dentro=(
                "_por_que e _contagens; GRUPOS (nome, tom, quem pode agir); PARADAS mapeia parou_0, parou_2, parou_4 e parou_5 para "
                "sem_resposta, pararam_ate2, pararam_ate4 e pararam_mais."
            ),
        ),
        Quadro(
            nome="DENTRO DE [MÊS]",
            mostra="Uma linha de botões acima dos motivos: 'Como no filtro', 'Mês todo' e cada semana do mês (1 a 7, 8 a 14 e assim por diante).",
            como_ler=(
                "Vale só para 'Por que não concluíram'. Escolher uma semana ou o mês todo tira o dia e o trecho escolhidos. As semanas "
                "mostram só os dias que os logs ainda guardam."
            ),
            de_onde="Recorta a mesma leitura de 30 dias.",
            por_dentro="_linha_do_mes, _semanas_do_mes e Escolha.faixa ('mes' ou 'AAAA-MM-DD:AAAA-MM-DD'); o='faixa' devolve tirar o dia.",
        ),
        Quadro(
            nome="Grupos de motivo",
            mostra="Uma barra com a parte de cada grupo e, embaixo, um botão por grupo com o total, mais o botão Todos.",
            como_ler="Clicar num grupo mostra só os motivos dele; clicar de novo, ou em Todos, volta a mostrar todos.",
            de_onde="O grupo de cada motivo vem da lista de tipos de problema do Visor.",
            por_dentro="grupo_do(motivo) com tipo_do_motivo e TIPOS_DE_PROBLEMA de dados/modelo.py; nome_do_grupo vira 'Falha do Verde' quando toda a falha é falha_infra_verde.",
        ),
        Quadro(
            nome="Lista de motivos",
            mostra="Cada motivo com o nome, uma barra, o número, a parte nas não concluídas e barrinhas de cada dia.",
            como_ler="O maior vem primeiro. Clicar num motivo abre o detalhe dele logo abaixo.",
            de_onde="Contagem dos motivos (motivoHandoff) e das paradas por número de respostas.",
            por_dentro="_minibarras é só desenho; o número de cada dia aparece no detalhe. Dica de cada linha: EXPLICA[motivo].quer.",
        ),
        Quadro(
            nome="Detalhe do motivo",
            mostra=(
                "O que o motivo quer dizer, quantas conversas, 'Quem pode agir', as barras POR DIA com o pico e as somas por semana. "
                "Para os motivos conhecidos, o CAMINHO DA CONVERSA e a PRÉVIA DA CONVERSA."
            ),
            como_ler=(
                "O caminho mostra em que pergunta a conversa parou ou foi encaminhada. A prévia usa os textos da Maria e respostas "
                "fictícias entre colchetes: nada vem de conversa real. Em 'Pessoa presa fora do perfil', um quadro diz o que o Verde "
                "precisa mostrar para a Maria seguir."
            ),
            de_onde="Os números vêm dos logs; os textos e o caminho são fixos, escritos a partir das mensagens da Maria.",
            por_dentro=(
                "_detalhe, _caminho, _previa; EXPLICA (Explica: quer, feitos, fim, nota, conversa, regra). O código técnico aparece "
                "embaixo: 'motivoHandoff: ...' ou 'conversa sem fim registrado'. Regra 4: nenhum texto de conversa real."
            ),
        ),
        Quadro(
            nome="Funil",
            mostra=(
                "As quatro etapas: Começaram a conversa, Responderam à 1ª pergunta, Chegaram ao fim da conversa e Concluídas na Maria, "
                "com o que se perde entre uma e outra. Embaixo, 'Como terminaram' as conversas."
            ),
            como_ler=(
                "Uma perda grande entre duas etapas mostra onde as pessoas desistem. Muitas que não respondem a 1ª pergunta sugerem que a "
                "primeira mensagem não está chegando ou não está clara."
            ),
            de_onde="A mesma leitura hora a hora dos logs de produção, contando cada conversa no dia em que começou.",
            por_dentro="_funil; responderam = comecaram menos sem_resposta; chegaram ao fim = terminaram; não usa a faixa do mês (escolha._replace(faixa=None)).",
        ),
        Quadro(
            nome="HISTÓRICO POR SEMANA (ou POR DIA)",
            mostra=(
                "Ao lado do funil, uma linha por semana do período (por dia, em período de até 15 dias), do mais velho ao mais novo, "
                "com as conversas e a parte concluída."
            ),
            como_ler=(
                "A parte concluída fica vermelha quando está mais de 4 pontos abaixo da média do recorte. Clicar numa linha mostra só "
                "aquele trecho na tela; clicar de novo tira."
            ),
            de_onde="A mesma leitura, somada por bloco de dias do período.",
            por_dentro="passo_h = 1 se o período tem até 15 dias, senão 7; clique o='trecho' guarda Escolha.trecho e tira o dia escolhido.",
        ),
        Quadro(
            nome="Regras do atendimento",
            mostra=(
                "Quatro regras que precisam ser verdade todo dia, com um placar: todo atendimento humano sai com motivo registrado; "
                "concluídas na média de 30 dias ou acima; consulta ao Verde aceita; nenhuma semana com queda forte nas concluídas."
            ),
            como_ler=(
                "Cada regra diz 'cumpre', 'atenção', 'não cumpre' (vermelho) ou 'a ler' (cinza, quando falta dado). Olham sempre hoje e "
                "os 30 dias, com todos os fluxos: não mudam com o período, o dia nem o fluxo escolhidos."
            ),
            de_onde=("Dos logs de produção: os encaminhamentos por dia (para o motivo registrado) e a leitura hora a hora (para concluídas e Verde)."),
            por_dentro=(
                "desempenho.regras: motivo vazio hoje dá 'não cumpre'; concluídas com menos de 10 conversas hoje dá 'a ler', senão "
                "'cumpre' se hoje >= média de 30 dias; Verde >= 0.9 cumpre, >= 0.5 atenção, abaixo não cumpre; queda forte é semana "
                "(das 4 últimas) com menos da metade da anterior, quando a anterior tinha 5% ou mais."
            ),
        ),
        Quadro(
            nome="De onde vem cada número",
            mostra="A lista no pé da tela com cada fonte, o atraso dela e a hora da última leitura.",
            como_ler="Abra para conferir de onde saiu um número e se a leitura é recente.",
            de_onde="Das fontes usadas pela tela: conversas hora a hora e encaminhamentos por dia, nos logs de produção.",
            por_dentro="blocos.lista_de_fontes(dados.todas()) com Fonte.nome, identificador e atraso de dados/fontes.py.",
        ),
    ),
    tarefas=(
        Tarefa(
            "Ver outro fluxo",
            (
                "No quadro '30 dias de', clique no botão do fluxo (por exemplo, Violência doméstica).",
                "Os indicadores, 'Por que não concluíram' e o funil passam a contar só esse fluxo.",
                "O cartão do Verde e as regras do atendimento continuam com todos os fluxos.",
            ),
        ),
        Tarefa(
            "Ver um dia só",
            (
                "No gráfico de 30 dias, clique na barra do dia.",
                "A faixa no topo diz 'Filtrado em' o dia, e aparece o botão 'Dia' em FILTROS ATIVOS.",
                "Para voltar, clique de novo no mesmo dia, no x do botão, em Limpar ou em Tirar o filtro.",
            ),
        ),
        Tarefa(
            "Ver só um horário (por exemplo, das 14h às 16h)",
            (
                "No canto direito do topo, clique no botão do horário ('Dia todo').",
                "Na régua, clique na hora das 14h e arraste até a das 15h; solte. Para uma hora só, clique nela. Os atalhos escolhem Madrugada, Manhã, Tarde ou Noite.",
                "Os números passam a contar só essa faixa, em todos os dias do período. 'Horário 14h às 16h' aparece em FILTROS ATIVOS.",
                "Para voltar, clique no x do horário, em Limpar, ou em 'Dia todo' na régua.",
            ),
        ),
        Tarefa(
            "Entender por que conversas foram para o atendimento humano",
            (
                "Em 'Por que não concluíram', clique num grupo (ou deixe em Todos).",
                "Clique no motivo que quer entender.",
                "Leia o detalhe: o que o motivo quer dizer, quem pode agir, os dias com mais casos, o caminho da conversa e a prévia.",
            ),
        ),
        Tarefa(
            "Comparar semanas no funil",
            (
                "No funil, olhe o histórico ao lado: a parte concluída em vermelho é a semana bem abaixo da média.",
                "Clique na linha da semana para ver a tela só com ela.",
                "Clique de novo na linha, ou no x do botão 'Trecho', para tirar.",
            ),
        ),
    ),
    perguntas=(
        Pergunta(
            "Por que a tela abre só com Pessoa presa?",
            "É como no desenho da tela: ela abre no fluxo Pessoa presa. Os botões do quadro de 30 dias trocam de fluxo.",
        ),
        Pergunta(
            "O que é bom nesta tela?",
            (
                "Concluídas na Maria alta e estável, poucas paradas no meio, o Verde aceitando 90% ou mais das consultas e as quatro "
                "regras em 'cumpre'. Atendimento humano por 'Fora do que a Maria atende' é o caminho certo, não um defeito."
            ),
        ),
        Pergunta(
            "Por que todos os cartões dizem 'meta a definir'?",
            "Ainda não há meta combinada para nenhum indicador. A tela mostra o número e a tendência, sem dizer se bateu a meta.",
        ),
        Pergunta(
            "Por que conversas de hoje aparecem como paradas?",
            "Cada conversa conta no dia em que começou. A que ainda está em curso aparece como parada até terminar.",
        ),
        Pergunta(
            "Por que o total de 'Por que não concluíram' não bate com Atendimento humano mais Pararam no meio?",
            (
                "Os cartões contam as conversas no dia em que começaram; os motivos contam no dia em que a conversa terminou. Além disso, "
                "'Por que não concluíram' pode estar no mês todo ou numa semana (linha 'Dentro de'), e os cartões não."
            ),
        ),
        Pergunta(
            "Por que as regras não mudam quando clico num dia?",
            "As regras são o que precisa ser verdade todo dia: olham sempre hoje e os 30 dias, com todos os fluxos.",
        ),
    ),
    termos=(
        "conversa",
        "fluxo",
        "atendimento_humano",
        "concluida_na_maria",
        "pararam_no_meio",
        "motivo_do_atendimento_humano",
        "funil",
        "verde",
        "credencial_do_verde",
        "recusa_401_403",
        "periodo",
        "filtro_de_dia",
        "producao",
        "log",
        "cloudwatch",
        "logs_insights",
        "leitura",
        "cinza_sem_leitura",
        "de_onde_vem_cada_numero",
        "regra_4",
    ),
    cuidados=(
        "Só a produção da Maria: o release (ambiente de teste) não entra.",
        "Os logs guardam 30 dias. Um período maior mostra o aviso de que os números cobrem só esses dias.",
        "'Meta a definir' em todos os cartões: nenhuma meta foi combinada ainda.",
        "Regra em cinza ('a ler') é regra sem dado suficiente: menos de 10 conversas hoje, nenhuma consulta ao Verde hoje ou leitura que falhou.",
        "Os exemplos de conversa são fictícios: textos da Maria e respostas entre colchetes. Nada vem de conversa real.",
        "Os nomes das paradas falam das perguntas de Pessoa presa. Em outro fluxo, leia como o número de respostas dadas.",
        "Com a leitura das conversas fora do ar, a tela mostra só o quadro de 30 dias e as regras.",
    ),
    codigo=(
        "src/painel/pages/desempenho.py: layout, corpo, atualizar e escolher; Escolha (fluxo, grupo, motivo, trecho, faixa) no dcc.Store "
        "desemp-escolha, e proxima trata os cliques (CLIQUE = 'desemp-clique'). As contas ficam em componentes/conversas.py, as mesmas "
        "da tela Resultados. Leituras: fonte.maria_por_hora(PRODUCAO) (dados/real.py, três consultas Logs Insights em paralelo: "
        "CONVERSAS_POR_HORA, MOTIVOS_POR_HORA e VERDE_POR_HORA, LIMITE_POR_HORA = 10000; validade de 15 minutos em dados/consultas.py) "
        "e fonte.encaminhamentos_por_dia(PRODUCAO) (15 minutos), lidas juntas com dados/telas.ler_ja. Filtro de dia em "
        "componentes/filtro_de_dia.py; período em painel/periodo.py."
    ),
    apelidos=("desempenho", "funil", "por que não concluíram", "regras do atendimento", "indicadores do atendimento"),
)

# ── Custos ────────────────────────────────────────────────────────────────

CUSTOS = Tela(
    chave="/custos",
    nome="Custos",
    onde_fica=(
        "No menu, na visão Gestão (botão Gestão no topo do menu), o item Custos. A tela de cada aplicação na Gestão tem o atalho "
        "Custos, que abre a aba dela; o atalho da Maria leva a Custos da Aplicação. No celular, o menu abre pelo botão Menu."
    ),
    em_uma_frase="Mostra quanto a conta da AWS gasta por mês, em quê, para qual aplicação, e se o gasto cabe no orçamento.",
    para_quem=(
        "Quem cuida de finanças e do orçamento na DGD, e a gestão. Serve para acompanhar o gasto do mês, ver se cabe no orçamento e "
        "saber para onde vai o dinheiro."
    ),
    quando_usar=("No acompanhamento de cada mês, antes de uma conversa sobre orçamento, ou quando o gasto sobe e é preciso saber em quê."),
    quadros=(
        Quadro(
            nome="MÊS",
            mostra="O calendário no canto direito: o mês que a tela inteira mostra. Abre no mês corrente.",
            como_ler=(
                "Trocar o mês refaz todos os quadros e tira a categoria escolhida. No primeiro dia do mês, antes de a AWS ter o gasto "
                "dele, a tela abre no mês anterior."
            ),
            de_onde="O Cost Explorer guarda 13 meses: o corrente e os 12 de antes.",
            por_dentro="cabecalho.filtro_de_mes(ID_DO_MES) e custos.mes_padrao (corrente, ou o mês de CustosDaConta.ate se ele ainda não chegou).",
        ),
        Quadro(
            nome="TENDÊNCIA",
            mostra=(
                "O botão ao lado do mês, desligado por padrão (Todos os serviços). Escolhe uma lente para a lista dos maiores gastos: Subindo, Caindo ou Novos."
            ),
            como_ler=(
                "Compara o gasto por dia de cada serviço no mês com o gasto por dia do mês anterior inteiro. Por dia, o mês corrente, ainda "
                "pela metade, fica justo com o anterior: um serviço pode estar subindo mesmo com o total do mês ainda abaixo do traço cinza. "
                "Subindo e Caindo pedem 15% de diferença ou mais; Novos são os serviços sem gasto no mês anterior. Menos de 5 centavos não "
                "conta. A lente aparece no filtro dos gráficos, com o x, e cada serviço da lista ganha o sinal (seta ou novo)."
            ),
            de_onde="Do mesmo Cost Explorer da lista: a lente não faz consulta nova.",
            por_dentro="custos.tendencia(item, mes), com DoMes.dias_lidos e dias_antes; Escolha.tend; filtro_de_tendencia no alto.",
        ),
        Quadro(
            nome="Abas das aplicações",
            mostra=(
                "Todas (a conta inteira), Maria, Email NUDECON, Autoriza Maria, Painéis Analíticos e CoiLab Web. O ponto de cada aba diz "
                "se já há parte do custo ligada a ela."
            ),
            como_ler=(
                "Todas mostra a conta inteira da AWS, com todos os quadros. Numa aplicação, a tela mostra só o que já dá para separar pelo "
                "nome do recurso; o resto aparece como 'a separar com a etiqueta Aplicacao'."
            ),
            de_onde="A conta inteira vem do Cost Explorer; a parte de cada aplicação, do nome dos bancos e da IA.",
            por_dentro="custos._abas e _atribuido; ?app=email (e as outras chaves de aplicacoes.ORDEM) abre a aba direto.",
        ),
        Quadro(
            nome="FILTRO DOS GRÁFICOS",
            mostra="Aparece com um mês clicado nos 12 meses, uma categoria escolhida ou uma tendência: um botão para cada um, com o x, e o botão Limpar.",
            como_ler="O x tira só aquele filtro; Limpar tira o mês clicado, a categoria e a tendência. Clicar de novo no mesmo ponto do gráfico também tira.",
            de_onde="Do que foi clicado na tela.",
            por_dentro="custos._filtros_dos_graficos e proxima (o='tirar', v='mes', 'cat' ou 'tudo').",
        ),
        Quadro(
            nome="Cartão do mês ([MÊS] ATÉ [dia] ou [MÊS] DE [ANO] · MÊS INTEIRO)",
            mostra=(
                "O gasto total do mês em dólar e a variação sobre o mês anterior inteiro. Com uma categoria escolhida, mostra o gasto dela e a parte no mês."
            ),
            como_ler=(
                "Seta para cima em amarelo: gastou mais que o mês anterior; para baixo em verde: menos. No mês em curso, o total vai só "
                "até o último dia que a AWS já tem, então a comparação com o mês anterior inteiro sai mais baixa."
            ),
            de_onde="Do Cost Explorer da AWS: o gasto de cada serviço e região no mês, sem desconto.",
            por_dentro="custos.do_mes (DoMes: total, anterior, rotulo, parcial) e _numeros; UnblendedCost mensal por SERVICE e REGION.",
        ),
        Quadro(
            nome="ORÇAMENTO USADO",
            mostra="Um anel com a parte do orçamento mensal já gasta e o valor gasto sobre o limite.",
            como_ler=(
                "Abaixo de 100% está dentro do orçamento. Num mês já fechado, a tela compara com o orçamento de hoje ('mês fechado · "
                "orçamento atual'). Em cinza, com '[n]' e 'sem leitura', o Visor não leu o orçamento, e a nota diz por quê."
            ),
            de_onde="Do AWS Budgets, o serviço de orçamentos da AWS: o orçamento mensal de custo da conta inteira.",
            por_dentro=(
                "orcamento_da_conta em dados/real.py: orçamento COST, MONTHLY, sem CostFilters; com mais de um, o maior. Sem a permissão "
                "budgets:ViewBudget, o motivo da leitura aparece; sem orçamento, 'A conta não tem orçamento mensal'."
            ),
        ),
        Quadro(
            nome="PREVISÃO DO MÊS",
            mostra="Só no mês corrente: quanto o mês deve fechar, e a parte do orçamento que isso vai usar.",
            como_ler="Se passa de 100%, o mês tende a estourar o orçamento. É uma previsão da AWS, não um valor cobrado.",
            de_onde="O gasto até o último dia lido, mais a previsão do Cost Explorer para os dias que faltam.",
            por_dentro="custos.previsao_do_mes = DoMes.total + OrcamentoDaConta.previsao (ce:GetCostForecast de amanhã ao dia 1 do mês seguinte).",
        ),
        Quadro(
            nome="MAIOR GASTO DO MÊS",
            mostra="No lugar da previsão (mês fechado, ou sem orçamento): a categoria que mais pesou no mês e a parte dela.",
            como_ler="Diz onde está a maior parte do dinheiro. Para ver o detalhe, clique na categoria.",
            de_onde="Do Cost Explorer, somado por categoria.",
            por_dentro="DoMes.categorias()[0], ordenadas pelo gasto.",
        ),
        Quadro(
            nome="CUSTO POR CONVERSA (ou COMO O MÊS SE DIVIDE)",
            mostra=(
                "Uma rosca com até quatro fatias: Computação, Banco, Rede e Outros (impostos, monitoramento, IA e segurança). Quando os "
                "registros guardam o mês inteiro, o centro mostra o custo por conversa."
            ),
            como_ler=(
                "O custo por conversa é a conta inteira, de todas as aplicações, dividida pelas conversas da Maria no mês. Clicar numa "
                "fatia da legenda filtra a categoria, menos Outros, que junta várias."
            ),
            de_onde="Gasto do Cost Explorer; conversas da produção da Maria, contadas nos logs (que guardam 30 dias).",
            por_dentro="custos._rosca e conversas_do_mes (só quando fontes.primeiro_dia_nos_logs <= dia 1 do mês).",
        ),
        Quadro(
            nome="CATEGORIA e POR REGIÃO",
            mostra="Um botão por categoria com gasto no mês, com o valor, e o gasto por região (Virgínia, São Paulo, sem região, global).",
            como_ler=(
                "Clicar numa categoria filtra a tela; clicar de novo, ou em Todas, tira. As regiões só informam. 'Sem região' são os "
                "impostos; 'Global' são nomes de endereço e entrega de conteúdo."
            ),
            de_onde="Do Cost Explorer, por serviço e por região.",
            por_dentro="custos._categorias; REGIOES traduz us-east-1, sa-east-1, NoRegion, global e eu-west-1.",
        ),
        Quadro(
            nome="Para onde vai o dinheiro",
            mostra="Blocos por categoria: o tamanho de cada bloco é o gasto do mês. Os três maiores mostram a parte no mês.",
            como_ler=(
                "Computação são as máquinas onde as aplicações rodam; Banco, os bancos de dados; Rede, a saída para a internet, endereços, "
                "o balanceador e a entrega de conteúdo; IA, os modelos de inteligência artificial. Clique num bloco para filtrar; de novo, para tirar."
            ),
            de_onde="Do Cost Explorer: cada serviço da AWS cai numa categoria pela tabela do Visor.",
            por_dentro="custos._blocos; CATEGORIAS e SERVICOS; serviço desconhecido vai para Outros; nome com 'Bedrock' vai para IA.",
        ),
        Quadro(
            nome="Os 10 maiores gastos",
            mostra=(
                "Os dez serviços que mais gastaram no mês, com uma barra e o valor. Com uma categoria escolhida, o título vira o nome "
                "dela e a lista mostra só os serviços dela."
            ),
            como_ler=(
                "O traço cinza em cada barra é o gasto do mesmo serviço no mês anterior inteiro, quando havia uso. Barra que passa do "
                "traço gastou mais. Clicar numa linha filtra a categoria do serviço."
            ),
            de_onde="Do Cost Explorer, serviço a serviço.",
            por_dentro="custos._detalhe; Item.antes = mesmo (categoria, nome) no mês anterior.",
        ),
        Quadro(
            nome="Ritmo do mês",
            mostra=(
                "O gasto acumulado dia a dia (verde). Com orçamento, a linha vermelha do ritmo do orçamento e o limite tracejado; no mês "
                "corrente, a previsão em dourado até o fim do mês."
            ),
            como_ler=(
                "Linha verde abaixo da vermelha: o mês está abaixo do ritmo do orçamento. Passe o mouse (ou toque) num dia para ver o gasto "
                "no dia, o acumulado e a folga. O dia 1 costuma ser alto porque inclui as cobranças do mês."
            ),
            de_onde="Do Cost Explorer, o gasto total de cada dia; do AWS Budgets, o limite.",
            por_dentro=(
                "custos._ritmo, SVG desenhado no servidor; ritmo do orçamento = limite x dia / dias do mês; a nota 'inclui as cobranças do "
                "mês' aparece quando o dia 1 passa de 2 vezes a média dos outros dias."
            ),
        ),
        Quadro(
            nome="12 meses",
            mostra=(
                "Uma barra por mês, dos últimos 12 até o corrente, com o valor em cima e a linha do orçamento. O mês na tela fica verde "
                "escuro; o corrente, com contorno tracejado da previsão."
            ),
            como_ler="Mostra se o gasto vem subindo. Clique num mês para ver a tela nele; clique de novo para voltar.",
            de_onde="Do Cost Explorer, o total de cada mês, e do AWS Budgets, o orçamento e a previsão.",
            por_dentro="custos._doze_meses; clique o='mes' guarda Escolha.clicado, que vale por cima do calendário e zera a categoria.",
        ),
        Quadro(
            nome="Bancos de dados",
            mostra=(
                "Um cartão por banco com gasto no mês: o nome, a aplicação, a região, se está no ar ou parado, o total e as partes "
                "(máquina, proxy, disco e cópia de segurança)."
            ),
            como_ler=(
                "Um aviso diz quanto os proxies custam no gasto com banco. Disco e cópia são divididos entre os bancos da mesma região. "
                "O que o Visor não liga a um banco (transferência e outros usos) aparece à parte."
            ),
            de_onde="Do Cost Explorer, o banco de dados (RDS) por região e tipo de uso; se está no ar, das métricas da conta.",
            por_dentro=(
                "custos.custo_dos_bancos com a ficha BANCOS (conferida em 01/12): a classe da máquina separa cada banco; ProxyUsage vai "
                "para os bancos da Maria; Storage pelo tipo de disco (gp3 ou gp2); BackupUsage dividido na região."
            ),
        ),
        Quadro(
            nome="Inteligência artificial",
            mostra=(
                "Quanto a IA custou no mês: a rosca de texto lido e texto escrito, o gasto por região, o custo da IA por conversa da "
                "Maria e uma tabela modelo a modelo."
            ),
            como_ler=(
                "Texto lido é o que a IA recebe; texto escrito é o que ela responde. O escrito custa cerca de 5 vezes o lido por token. "
                "O custo por conversa inclui os testes de modelos da equipe na mesma região. A régua de horas no canto do quadro escolhe "
                "uma faixa, como a Tarde: o quadro passa a mostrar só a IA gasta nessas horas, somando todos os dias do mês, e as barras "
                "da régua contam o gasto de cada hora. O custo por conversa fica só no dia todo. O resto da tela não tem régua: banco, "
                "máquinas e rede custam o mesmo a qualquer hora."
            ),
            de_onde=(
                "Das métricas do Bedrock (o serviço de IA da AWS), que contam os tokens de cada modelo por dia nas duas regiões, vezes "
                "o preço de tabela de cada modelo na sua região."
            ),
            por_dentro=(
                "custos._ia sobre fonte.gasto_do_mes(mes) e PRECOS de painel/precos.py; modelo sem preço fica fora do total e é listado "
                "(sem_preco). Por conversa: IA da região de modelo_de_conversa(PRODUCAO) dividida por conversas_do_mes."
            ),
        ),
        Quadro(
            nome="Fonte: Cost Explorer da AWS (rodapé)",
            mostra="A fonte do gasto e até que dia o mês está lido, ou, num mês fechado, a data da consulta.",
            como_ler="No mês em curso, o último dia lido costuma ser ontem: o Cost Explorer chega com cerca de 1 dia de atraso.",
            de_onde="Cost Explorer, gasto sem desconto, por serviço e região.",
            por_dentro="custos._rodape com CustosDaConta.ate e Leitura.lido_em.",
        ),
        Quadro(
            nome="Aba de uma aplicação: cartão do mês e PARTE DA CONTA",
            mostra=("O gasto já ligado à aplicação no mês e a parte dele na conta inteira. Sem nada ligado, os dois mostram '[n]' em cinza."),
            como_ler="É só o que já tem dono pelo nome do recurso. O resto da conta ainda está junto, sem dono.",
            de_onde="Do Cost Explorer: os bancos com o nome da aplicação e, para a Maria, a IA.",
            por_dentro="custos._da_aplicacao e _atribuido.",
        ),
        Quadro(
            nome="ETIQUETA APLICACAO",
            mostra="Se a etiqueta Aplicacao já aparece no gasto: 'Vazia em todos os recursos' ou 'Em parte dos recursos', com o valor.",
            como_ler="Com a etiqueta ativa, cada aba vai mostrar o custo inteiro da aplicação. Enquanto estiver vazia, o custo é da conta inteira.",
            de_onde="Do Cost Explorer, o gasto agrupado pela etiqueta Aplicacao.",
            por_dentro="custos._etiquetado soma CustosDaConta.etiquetas do mês com valor de etiqueta preenchido.",
        ),
        Quadro(
            nome="Já é desta aplicação",
            mostra="O que já dá para ligar à aplicação pelo nome do recurso: os bancos dela e, na Maria, a IA (Bedrock).",
            como_ler="'Nenhum recurso com o nome desta aplicação' quer dizer que o custo dela está dentro dos serviços compartilhados.",
            de_onde="Do Cost Explorer: o custo de cada banco e o da categoria IA.",
            por_dentro="_atribuido: bancos da ficha BANCOS com b.app == app; na Maria, toda a categoria IA do mês.",
        ),
        Quadro(
            nome="Falta separar",
            mostra=(
                "As categorias que ainda estão só no custo da conta inteira, todas com '[n]': Computação, Rede, Monitoramento, Segurança, "
                "Impostos e, fora da Maria, IA."
            ),
            como_ler="Esses serviços são usados por mais de uma aplicação. Sem a etiqueta, não dá para dizer quanto é de cada uma.",
            de_onde="Ainda sem leitura: depende da etiqueta Aplicacao ativa no faturamento.",
            por_dentro="Lista fixa em _da_aplicacao (faltam); nenhum valor é lido para ela.",
        ),
        Quadro(
            nome="Sem gasto registrado neste mês",
            mostra="Aparece no lugar dos quadros quando o mês escolhido não tem gasto.",
            como_ler="Num mês que acabou de começar, o gasto chega com cerca de 1 dia de atraso. Num mês antigo, escolha outro mês.",
            de_onde="Do Cost Explorer.",
            por_dentro="custos._sem_gasto, quando DoMes.total < 0.005.",
        ),
        Quadro(
            nome="De onde vem cada número",
            mostra="A lista no pé da tela com cada fonte, o atraso dela e a hora da última leitura.",
            como_ler="Abra para conferir de onde saiu um número e quando foi lido.",
            de_onde="Cost Explorer, AWS Budgets, métricas do Bedrock, logs de produção e métricas da conta.",
            por_dentro="blocos.lista_de_fontes(dados.todas()).",
        ),
    ),
    tarefas=(
        Tarefa(
            "Ver o gasto de um mês passado",
            (
                "Clique no calendário MÊS, no canto direito, e escolha o mês.",
                "Ou clique na barra do mês no quadro '12 meses'.",
                "Para voltar ao mês corrente, clique de novo na mesma barra, ou escolha o mês corrente no calendário.",
            ),
        ),
        Tarefa(
            "Ver só uma categoria",
            (
                "Clique na categoria: no botão de CATEGORIA, num bloco de 'Para onde vai o dinheiro', numa linha dos 10 maiores gastos ou na legenda da rosca.",
                "O cartão do mês e a lista mostram só ela.",
                "Para tirar, clique de novo nela, no x do botão em FILTRO DOS GRÁFICOS ou em Limpar.",
            ),
        ),
        Tarefa(
            "Saber se o mês cabe no orçamento",
            (
                "Olhe ORÇAMENTO USADO e PREVISÃO DO MÊS: abaixo de 100% está dentro.",
                "No 'Ritmo do mês', veja se a linha verde está abaixo da vermelha.",
                "Passe o mouse no último dia para ver a folga em relação ao ritmo do orçamento.",
            ),
        ),
        Tarefa(
            "Ver o custo de uma aplicação",
            (
                "Clique na aba da aplicação, no topo.",
                "Leia 'Já é desta aplicação' para o que já tem dono e 'Falta separar' para o que ainda é da conta inteira.",
                "Para a Maria, o detalhe do gasto de IA fica na tela Custos da Aplicação.",
            ),
        ),
    ),
    perguntas=(
        Pergunta(
            "Os valores estão em reais?",
            "Não. Estão em dólar americano, a moeda em que a AWS cobra, sem desconto. A tela não converte para reais.",
        ),
        Pergunta(
            "Por que o mês corrente parece bem mais barato que o anterior?",
            (
                "O mês corrente vai só até o último dia que a AWS já tem, e a seta compara com o mês anterior inteiro. Para saber como o "
                "mês deve fechar, olhe a PREVISÃO DO MÊS."
            ),
        ),
        Pergunta(
            "O que é a previsão do mês?",
            ("É o gasto até agora mais o que a AWS prevê para os dias que faltam. É uma estimativa, não uma cobrança, e só aparece no mês corrente."),
        ),
        Pergunta(
            "Por que o valor do quadro Inteligência artificial não bate com a categoria IA?",
            (
                "São contas diferentes. A categoria IA é o que a AWS registra como cobrança. O quadro conta os tokens que cada modelo "
                "usou e multiplica pelo preço de tabela; modelo sem preço na tabela fica fora e é avisado."
            ),
        ),
        Pergunta(
            "Por que a aba da aplicação mostra [n] em cinza?",
            (
                "O Visor ainda não sabe quanto é dela. Só separa pelo nome do recurso, e a maioria dos serviços é compartilhada. Quando "
                "a etiqueta Aplicacao estiver ativa, cada aba mostra o custo inteiro."
            ),
        ),
        Pergunta(
            "O custo por conversa é só da Maria?",
            (
                "Não. Na rosca, é a conta inteira, de todas as aplicações, dividida pelas conversas da Maria. No quadro de IA, é a IA "
                "da região da Maria dividida pelas conversas, e inclui os testes de modelos."
            ),
        ),
    ),
    termos=(
        "dolar",
        "cost_explorer",
        "orcamento",
        "previsao_do_mes",
        "categoria_de_custo",
        "etiqueta_aplicacao",
        "aplicacao_da_dgd",
        "sao_paulo_e_virginia",
        "ecs",
        "container",
        "banco_rds",
        "proxy_do_banco",
        "cloudfront",
        "bedrock",
        "modelo_de_ia",
        "token_de_ia",
        "texto_lido",
        "texto_escrito",
        "preco_de_tabela",
        "custo_por_conversa",
        "producao",
        "cinza_sem_leitura",
        "leitura",
        "de_onde_vem_cada_numero",
    ),
    cuidados=(
        "É a conta inteira da AWS, com todas as aplicações juntas. A parte de cada aplicação é só a ligada pelo nome do recurso (bancos e, na Maria, a IA).",
        "O que aparece como [n] em cinza o Visor ainda não lê: o custo das abas sem recurso com o nome da aplicação, tudo em 'Falta separar', o custo por conversa quando os registros não guardam o mês inteiro e o orçamento sem leitura.",
        "O Cost Explorer chega com cerca de 1 dia de atraso, e o Visor relê a cada 6 horas, porque cada consulta custa US$ 0,01.",
        "Valores em dólar, sem desconto e sem conversão para reais.",
        "O quadro de IA usa o preço de tabela da AWS; modelo sem preço fica fora do total, com aviso.",
        "Num mês fechado, o orçamento comparado é o de hoje.",
    ),
    codigo=(
        "src/painel/pages/custos.py: layout(app), corpo, atualizar e escolher; Escolha (app, mes, clicado, cat) no dcc.Store "
        "custos-escolha. Leituras: fonte.custos_da_conta() (dados/real.py, quatro pedidos ce:GetCostAndUsage com UnblendedCost: mensal por "
        "SERVICE e REGION, diário, RDS por REGION e USAGE_TYPE, mensal pela TAG Aplicacao; 13 meses), fonte.orcamento_da_conta() "
        "(budgets.describe_budgets e ce.get_cost_forecast), ambos com validade de 6 horas (SEIS_HORAS em dados/consultas.py); "
        "fonte.gasto_do_mes(mes) (métricas AWS/Bedrock por ModelId, us-east-1 e sa-east-1) com painel/precos.py; "
        "atendimentos_por_dia(PRODUCAO) e aplicacoes_da_dgd. Ficha dos bancos em BANCOS; categorias em CATEGORIAS e SERVICOS."
    ),
    apelidos=("gastos", "gasto da conta", "conta da AWS", "orçamento", "custos da conta"),
)

# ── Custos da Aplicação ───────────────────────────────────────────────────

CUSTOS_DA_APLICACAO = Tela(
    chave="/aplicacao",
    nome="Custos da Aplicação",
    onde_fica=(
        "Não está no menu. Abra a tela da Maria na Gestão (em Visão geral, o botão Maria; ou em Todas as aplicações, 'Abrir a "
        "Maria') e, em 'Onde ver mais sobre Maria', clique em Custos. O endereço é /aplicacao."
    ),
    em_uma_frase=("Detalha o gasto com inteligência artificial: de onde vem, em que dia e mês, quanto é da Maria e quanto custa cada atendimento."),
    para_quem=("Quem lê de finanças e a gestão: os rótulos não têm nome técnico. Serve para entender o gasto de IA e o custo de cada atendimento."),
    quando_usar=(
        "Quando o gasto de IA sobe num dia ou num mês, para saber se veio das conversas da Maria ou de fora delas, ou para saber quanto custa um atendimento."
    ),
    quadros=(
        Quadro(
            nome="PERÍODO",
            mostra="O filtro no canto direito: Hoje (o padrão), 7 dias, 15 dias, 30 dias, Data específica ou um mês no calendário.",
            como_ler=(
                "A data específica vai até 12 meses para trás. Clicar num dia de um gráfico vira Data específica; clicar num mês vira Mês. "
                "Os três gastos do topo e as barras por dia ficam no último dia do período."
            ),
            de_onde="Só escolhe os dias; cada quadro lê os dias que precisa.",
            por_dentro="cabecalho.filtro_de_periodo(ID_DO_PERIODO, com_data=True), periodo.montar (DIAS_PARA_TRAS = 365).",
        ),
        Quadro(
            nome="Gasto do dia, Gasto em 7 dias e Gasto do mês (período de um dia)",
            mostra=(
                "Com Hoje ou uma data: o gasto de IA do dia, dos 7 dias até ele e do mês até ele, cada um comparado com o trecho anterior do mesmo tamanho."
            ),
            como_ler=(
                "A frase diz, em porcentagem e sem sinal, quanto foi 'a mais que' ou 'a menos que' o trecho anterior. O dia de hoje ainda está em curso, "
                "então tende a ficar abaixo de ontem."
            ),
            de_onde=("Das métricas do Bedrock: os tokens lidos e escritos de cada modelo, por dia de Brasília, na conta inteira, vezes o preço de tabela."),
            por_dentro="relatorio_aplicacao._indicadores e _comparado; gasto.trechos(ancora) e gasto.variacao; o período anterior sem gasto conta como zero.",
        ),
        Quadro(
            nome="Gasto do período, Média por dia no período e Dia mais caro do período (vários dias)",
            mostra="Com 7, 15, 30 dias ou um mês: o gasto do período, a média por dia e o dia mais caro, com a comparação.",
            como_ler=(
                "O período se compara com os mesmos tantos dias logo antes; um mês, com o mês anterior inteiro (ou o mesmo trecho dele, "
                "se o mês ainda corre). O dia mais caro mostra a parte dele no período."
            ),
            de_onde="Das mesmas métricas do Bedrock, somadas dia a dia.",
            por_dentro="_indicadores_do_periodo; gasto.anterior_ao_periodo.",
        ),
        Quadro(
            nome="De onde vem o gasto",
            mostra=(
                "Uma tabela com Gasto, O que é, Valor e Parte: texto lido, texto escrito, busca por semelhança, Servidores e rede (que "
                "espera a fatura) e o Total medido. Embaixo, como a AWS mede, quem chama a IA na Maria e o preço de tabela usado."
            ),
            como_ler=(
                "O texto lido costuma ser a maior parte dos tokens; o escrito é pouco, mas cada token custa cerca de 5 vezes o lido. "
                "Servidores e rede não entram no total: dependem da fatura."
            ),
            de_onde=(
                "Tokens contados pela AWS hora a hora para cada modelo usado na conta, vezes o preço de tabela publicado em 29/11/2026, "
                "cada modelo com o preço da sua região."
            ),
            por_dentro=(
                "_origem; precos.parcelas (Parcela.LIDO, ESCRITO, BUSCA); O_QUE_E; _precos lista PRECOS pelo papel; _quem_chama lista "
                "funcoes_de_ia.FUNCOES; _sem_preco avisa modelo fora da tabela."
            ),
        ),
        Quadro(
            nome="Quanto do gasto é da Maria",
            mostra=(
                "Os 30 dias em barras: conversas da Maria (verde), fora das conversas da Maria com o mesmo modelo (amarelo) e busca por "
                "semelhança (cinza). Embaixo, um resumo do período e 'Antes de ler'."
            ),
            como_ler=(
                "Muito amarelo num dia quer dizer que outro programa da conta usou o mesmo modelo. Quando isso passa da metade, a faixa "
                "'Gasto que não veio das conversas da Maria' cita os dias. Clicar num dia escolhe aquela data."
            ),
            de_onde=(
                "A parte da Maria é a fração dos tokens que as conversas registraram nos logs (produção e release), aplicada ao gasto "
                "medido do modelo; nunca passa do medido."
            ),
            por_dentro=(
                "_de_quem, gasto.dividir; tokens_registrados nos dois ambientes (validade de 15 minutos); faixa quando fora > US$ 0,50 e "
                "fora > maria, até 3 dias."
            ),
        ),
        Quadro(
            nome="Gasto fora do atendimento",
            mostra=(
                "Uma tabela com o gasto de IA que não é de atendimento: a comparação do jeito de a IA falar (detalhe no Observatório da "
                "IA), os testes no ambiente de homologação e o teste automático a cada mudança (sem gasto, simulado)."
            ),
            como_ler="Mostra quanto custam as avaliações e o QA. A nota explica que parte disso já está no gasto medido da conta.",
            de_onde="Do resultado da comparação de tom e das rodadas do QA da staging lidas no GitHub.",
            por_dentro="_fora_do_atendimento; dados.tom (TomDaIA, #508) e dados.qa (rodadas tipo 'staging').",
        ),
        Quadro(
            nome="Gasto por dia em [mês]",
            mostra="As barras de cada dia do mês do último dia do período, empilhadas em texto lido, texto escrito e busca por semelhança.",
            como_ler=(
                "Os dias do período ficam em destaque; os outros, mais claros. Passe o mouse para ver as três partes. Clique num dia para "
                "ver só ele. Uma linha pontilhada marca a troca para a versão Python, quando cai no mês."
            ),
            de_onde="Métricas do Bedrock, dia a dia, vezes o preço de tabela.",
            por_dentro="_quadro_dos_dias e figura_dos_dias; graficos.marcar_corte_de_versao (23/10, 12:31).",
        ),
        Quadro(
            nome="Gasto por mês, últimos 12 meses",
            mostra="Uma barra por mês, nas mesmas três partes. O mês do último dia do período vai só até esse dia.",
            como_ler="Mostra se o gasto de IA vem subindo. Clique num mês para ver o mês inteiro.",
            de_onde="Métricas do Bedrock somadas por mês. Dia e mês fechados são lidos uma vez e guardados.",
            por_dentro="_quadro_dos_meses, LeiturasDaAplicacao.doze_meses (11 meses fechados mais o mês da âncora pela soma dos dias).",
        ),
        Quadro(
            nome="Qual atendimento custa mais",
            mostra=(
                "Uma tabela por assunto (Pessoa presa, Violência doméstica, Triagem por escrita livre, Outros assuntos): atendimentos, "
                "gasto e gasto por atendimento. Tem o filtro Produção ou Release."
            ),
            como_ler=(
                "Compare o gasto por atendimento entre os assuntos, lendo antes os avisos. A triagem aparece como 'A medir', porque só o total é registrado."
            ),
            de_onde="Dos logs do ambiente escolhido: os atendimentos que terminaram e os tokens que cada um registrou, vezes o preço do modelo do dia.",
            por_dentro=(
                "_assuntos e _linha_do_assunto; fonte.gasto_por_assunto(ambiente, dia), um por dia do período, só dentro dos 30 dias; "
                "telas._com_custo usa precos.custo_do_assunto_no_dia (Haiku na Virgínia ou Qwen em São Paulo)."
            ),
        ),
        Quadro(
            nome="Atendimentos que terminaram, Resolvidos pela Maria, Foram para atendimento humano e Por falha técnica",
            mostra="Quatro números do período no ambiente escolhido: quantos terminaram, quantos a Maria resolveu, quantos foram para o atendimento humano e quantos por falha técnica.",
            como_ler=(
                "Resolvidos alto é bom. 'Por falha técnica' fica vermelho quando há algum: é problema que a equipe pode corrigir. O resto "
                "dos encaminhamentos foi por regra ou pelos dados da pessoa."
            ),
            de_onde="Dos logs do ambiente: o destino de cada atendimento que terminou, no dia em que terminou.",
            por_dentro="_indicadores_do_humano sobre encaminhamentos_por_dia (Destino.IA, HUMANO, SAIU); falha pelo TipoDeProblema.FALHA.",
        ),
        Quadro(
            nome="Quanto custa cada atendimento",
            mostra=(
                "Três números: o gasto por atendimento, o gasto por atendimento resolvido pela Maria e quanto foi gasto, pela média, nos "
                "que acabaram no atendimento humano."
            ),
            como_ler=(
                "O terceiro é gasto que não evitou o atendimento humano. Para dizer quanto a Maria economiza, falta saber quanto custa um "
                "atendimento feito pela equipe."
            ),
            de_onde="Só o que as conversas registraram, sem a triagem por escrita livre e sem o gasto de fora das conversas.",
            por_dentro="_custo_por_atendimento; custo_do_assunto somado sem Assunto.TRIAGEM.",
        ),
        Quadro(
            nome="IA e atendimento humano, dia a dia",
            mostra="Os 30 dias em barras: resolvidos pela Maria, foram para o atendimento humano, e a pessoa saiu ou a conversa expirou.",
            como_ler="O período fica em destaque. Clicar num dia escolhe aquela data.",
            de_onde="Dos logs do ambiente escolhido, os encerramentos por dia.",
            por_dentro="_figura_do_humano; ID_DO_HUMANO entra em escolher_no_grafico.",
        ),
        Quadro(
            nome="Por que foi para atendimento humano",
            mostra="Uma barra por motivo de atendimento humano no período; a cor é o tipo de problema.",
            como_ler="O maior motivo fica no alto, na barra mais longa. Passe o mouse para ver o tipo de problema.",
            de_onde="Do campo de motivo dos encerramentos nos logs.",
            por_dentro="_figura_dos_motivos, cores de TIPOS_DE_PROBLEMA.",
        ),
        Quadro(
            nome="Que problema levou ao atendimento humano",
            mostra="Os motivos juntos por tipo de problema, com a explicação de cada tipo, os mais comuns e a parte de cada um.",
            como_ler="'Fora do que a Maria atende' é encaminhamento certo; 'Falha técnica' dá para corrigir; os outros pedem rever as perguntas ou o cadastro.",
            de_onde="Os mesmos motivos, agrupados pela lista de tipos de problema do Visor.",
            por_dentro="_tipos_de_problema com tipo_do_motivo e TIPOS_DE_PROBLEMA.",
        ),
        Quadro(
            nome="Em cada fluxo",
            mostra="Uma linha por fluxo (e a triagem, antes de um fluxo): terminaram, pela Maria, atendimento humano, parte humana e o motivo mais comum.",
            como_ler="Um fluxo com parte humana alta é onde olhar primeiro.",
            de_onde="Dos encerramentos nos logs do ambiente escolhido.",
            por_dentro="_por_fluxo; fluxo vazio é a triagem (eventos orquestrador_finalizado_sem_fluxo e orquestrador_inconsistencia).",
        ),
        Quadro(
            nome="O que ainda não dá para medir",
            mostra="As pendências, cada uma com o que falta e de quem depende: a fatura e os servidores, separar a Maria dos outros projetos, quem chama o modelo de fora da Maria, separar produção do release, dividir o compartilhado, custos fora da AWS e valor em reais.",
            como_ler="É a lista do que a tela não mostra de propósito, em vez de mostrar zero. Cada linha diz quem precisa agir.",
            de_onde="Texto fixo, do levantamento de custos de 26/10.",
            por_dentro="PENDENCIAS = blocos.reservado(...), com Pendencia(titulo, falta, depende_de).",
        ),
        Quadro(
            nome="Notas do pé",
            mostra="Dois avisos: a IA medida é da conta inteira, e os gastos se refazem a cada minuto.",
            como_ler="Dia e mês fechados são lidos uma vez e guardados; só o período em curso é lido de novo.",
            de_onde="Texto fixo.",
            por_dentro="LIMITES; validade de 1 minuto para gasto_do_dia e gasto_do_mes, que fecham no fim do dia ou do mês (dados/consultas.py).",
        ),
        Quadro(
            nome="De onde vem cada número",
            mostra="A lista no pé da tela com cada fonte, o atraso dela e a hora da última leitura, com os nomes técnicos.",
            como_ler="É o único lugar da tela com os nomes técnicos (modelos, métricas, grupos de log).",
            de_onde="Métricas do Bedrock, registro da aplicação, comparação de tom e QA.",
            por_dentro="blocos.lista_de_fontes(dados.todas()).",
        ),
        Quadro(
            nome="Mais sinais: Projeção do mês",
            mostra="Na coluna da direita: se o ritmo do mês continuar, em quanto o mês fecha, com a conta escrita.",
            como_ler="É conta sobre o medido, só da IA: o gasto até agora dividido pelos dias que passaram, vezes os dias do mês. Servidores e rede esperam a fatura.",
            de_onde="Métricas do Bedrock do mês do último dia do período.",
            por_dentro="lateral._projecao; é diferente da previsão do Cost Explorer da tela Custos.",
        ),
        Quadro(
            nome="Mais sinais: Texto escrito por chamada",
            mostra="Na coluna da direita: quantos tokens o modelo escreve, em média, a cada chamada, nos últimos 14 dias.",
            como_ler="O texto escrito custa cerca de 5 vezes o lido: se este número sobe, o gasto sobe junto. Clicar num dia escolhe aquela data.",
            de_onde="Das métricas do modelo de conversa (chamadas e tokens escritos), na conta inteira.",
            por_dentro="lateral.da_aplicacao e _escritos sobre fonte.saude_do_modelo(); ID_DOS_ESCRITOS.",
        ),
    ),
    tarefas=(
        Tarefa(
            "Ver um dia",
            (
                "Clique na barra do dia em 'Gasto por dia', 'Quanto do gasto é da Maria', 'IA e atendimento humano' ou 'Texto escrito por chamada'.",
                "O período vira Data específica, e a tela toda se refaz naquele dia.",
                "Para voltar, escolha Hoje ou outro período no filtro PERÍODO.",
            ),
        ),
        Tarefa(
            "Ver um mês inteiro",
            (
                "Clique na barra do mês em 'Gasto por mês, últimos 12 meses', ou escolha o mês no calendário do PERÍODO.",
                "Os três gastos passam a ser do mês, com a média por dia e o dia mais caro.",
            ),
        ),
        Tarefa(
            "Descobrir se um gasto alto veio da Maria",
            (
                "Em 'Quanto do gasto é da Maria', olhe o dia: verde é das conversas, amarelo é de fora delas.",
                "Leia a faixa 'Gasto que não veio das conversas da Maria', se aparecer.",
                "Para saber quem usou, veja a pendência 'Saber quem chama o modelo de fora da Maria'.",
            ),
        ),
        Tarefa(
            "Comparar produção e release nos atendimentos",
            (
                "Em 'Qual atendimento custa mais', escolha Produção ou Release.",
                "A tabela e os quadros de atendimento humano logo abaixo passam a ser do ambiente escolhido.",
                "Os gastos do topo não mudam: a medição da IA é da conta inteira.",
            ),
        ),
    ),
    perguntas=(
        Pergunta(
            "Este gasto inclui os servidores?",
            (
                "Não. Esta tela mostra só a inteligência artificial. Servidores e rede aparecem como 'Espera a fatura'. O gasto da conta "
                "inteira, por categoria, está na tela Custos."
            ),
        ),
        Pergunta(
            "O que é texto lido, texto escrito e busca por semelhança?",
            (
                "Texto lido é tudo o que a Maria manda a IA ler a cada chamada. Texto escrito é o que a IA responde, e cada token custa "
                "cerca de 5 vezes o lido. Busca por semelhança transforma textos em números para achar o fluxo mais parecido com o relato."
            ),
        ),
        Pergunta(
            "Por que o valor daqui não bate com a fatura ou com a tela Custos?",
            (
                "Aqui o Visor multiplica os tokens medidos pelo preço de tabela da AWS, ainda não conferido contra a fatura. A tela "
                "Custos lê o que a AWS registra como cobrança. Os dois podem sair um pouco diferentes."
            ),
        ),
        Pergunta(
            "Por que aparece gasto fora das conversas da Maria?",
            (
                "A medição é da conta inteira: outro programa da conta que use o mesmo modelo entra nela, como uma rotina de teste. Conversa "
                "abandonada no meio também gasta e não registra."
            ),
        ),
        Pergunta(
            "Por que 'Qual atendimento custa mais' pede um dia mais recente?",
            "O registro da aplicação guarda 30 dias. Para ver os assuntos, o período precisa começar dentro desses 30 dias.",
        ),
        Pergunta(
            "Por que os números de atendimento humano daqui não batem com Desempenho do atendimento?",
            (
                "Aqui cada atendimento conta no dia em que terminou, pelo destino registrado, e quem saiu ou deixou a conversa expirar "
                "aparece à parte. Desempenho conta cada conversa no dia em que começou."
            ),
        ),
    ),
    termos=(
        "texto_lido",
        "texto_escrito",
        "busca_por_semelhanca",
        "token_de_ia",
        "modelo_de_ia",
        "bedrock",
        "preco_de_tabela",
        "fatura_da_aws",
        "projecao_do_mes",
        "sao_paulo_e_virginia",
        "ambiente",
        "producao",
        "release",
        "staging",
        "qa",
        "atendimento_humano",
        "motivo_do_atendimento_humano",
        "fluxo",
        "periodo",
        "dolar",
        "leitura",
        "de_onde_vem_cada_numero",
    ),
    cuidados=(
        "Só a inteligência artificial: servidores, banco e rede não entram nesta tela ('Espera a fatura').",
        "A medição da IA é da conta inteira e soma produção e release. O filtro Produção ou Release vale só para os atendimentos.",
        "O preço é o de tabela da AWS, publicado em 29/11/2026, ainda não conferido contra a fatura.",
        "Os assuntos e o atendimento humano só existem nos 30 dias que o registro da aplicação guarda.",
        "Um defeito na contagem da Maria (issue #230) faz alguns caminhos contarem até 6 vezes o gasto real; a triagem por escrita livre registra só o total (issue #340) e aparece como 'A medir'.",
        "Modelo usado sem preço na tabela do Visor fica fora do total, com aviso.",
        "Valores em dólar; o valor em reais é uma das pendências.",
    ),
    codigo=(
        "src/painel/pages/relatorio_aplicacao.py: layout, atualizar e escolher_no_grafico (o clique num dia leva a Escolha.DATA; num mês, "
        "a Escolha.MES). Leituras em dados/telas.ler_aplicacao: gasto_do_dia de cada dia usado (todos saem de real._bedrock_por_dia, "
        "uma chamada get_metric_data por região guardada 1 minuto em memória), gasto_do_mes dos 11 meses fechados, gasto_por_assunto por "
        "dia (só dentro de DIAS_DO_REGISTRO), tokens_registrados nos dois ambientes, encaminhamentos_por_dia do ambiente, tom_da_ia e qa. "
        "Contas em painel/gasto.py (trechos, variacao, dividir) e painel/precos.py (PRECOS, parcelas, custo_do_assunto_no_dia). "
        "Coluna da direita em painel/lateral.da_aplicacao."
    ),
    apelidos=("custos da Maria", "gasto da IA", "relatório da aplicação", "custo da IA", "aplicacao"),
)

TELAS: tuple[Tela, ...] = (DESEMPENHO, CUSTOS, CUSTOS_DA_APLICACAO)

TERMOS: dict[str, Termo] = {
    "conversa": Termo(
        "Conversa",
        "Uma troca de mensagens de quem procura a Defensoria com a Maria pelo WhatsApp, do começo ao fim. Cada conversa conta no dia em que começou.",
        "Agrupada pelo chatId nos logs (evento atendimento_criado); o chatId nunca sai da consulta, só a contagem.",
    ),
    "fluxo": Termo(
        "Fluxo",
        "O caminho de perguntas que a Maria segue para um assunto: Pessoa presa, Violência doméstica ou Problemas com plano de saúde.",
        "Identificado pelo fluxoId nos logs; os nomes vêm de NOME_DO_FLUXO em dados/modelo.py.",
    ),
    "atendimento_humano": Termo(
        "Atendimento humano",
        "Quando a Maria não consegue concluir, a conversa vai para o atendimento humano: alguém da equipe da Defensoria continua o caso.",
        "Evento atendimento_finalizado com motivoHandoff, ou destino atendimento_humano no encerramento.",
    ),
    "concluida_na_maria": Termo(
        "Concluída na Maria",
        "Conversa que chegou ao fim sem precisar do atendimento humano.",
        "Dia.concluidas = terminaram menos humano: atendimento_finalizado sem motivoHandoff (componentes/conversas.py).",
    ),
    "pararam_no_meio": Termo(
        "Pararam no meio",
        "Conversa que começou e não terminou: quem conversava parou de responder. As de hoje ainda em curso também contam aqui até terminarem.",
        "Sem atendimento_finalizado; separadas pelo número de resposta_recebida: nenhuma, 1 a 2, 3 a 4, 5 ou mais.",
    ),
    "motivo_do_atendimento_humano": Termo(
        "Motivo do atendimento humano",
        "Por que a Maria mandou a conversa para o atendimento humano, como 'RG não encontrado no Verde' ou 'Origem do processo não atendida'.",
        "Campo motivoHandoff do evento atendimento_finalizado; o tipo de problema de cada motivo vem de TIPO_DO_MOTIVO em dados/modelo.py.",
    ),
    "funil": Termo(
        "Funil",
        "As etapas da conversa, da que começa à concluída, com quantas se perdem entre uma e outra. Entra muito em cima e sai menos embaixo, como num funil.",
        "desempenho._funil: comecaram, comecaram menos sem_resposta, terminaram e concluidas.",
    ),
    "verde": Termo(
        "Verde",
        "O sistema externo que a Maria consulta para localizar a pessoa presa (pelo RG) e o processo.",
        "Cada consulta grava o evento verde_chamada (resultado, status); aceita é resultado 'sucesso'.",
    ),
    "credencial_do_verde": Termo(
        "Credencial do Verde",
        "A chave de acesso que a Maria usa para consultar o Verde. Quando vence ou é recusada, as consultas falham e as conversas vão para o atendimento humano.",
        "Token renovado pela conferência diária; a recusa aparece como status 401 ou 403 em verde_chamada. Prazos na tela Credenciais e prazos.",
    ),
    "recusa_401_403": Termo(
        "401 do Verde",
        "Quando o Verde recusa a consulta porque não aceitou a credencial. Na tela Desempenho, os dias com mais de 10% de recusas ganham uma faixa vermelha.",
        "Status 401 (não autenticado) ou 403 (proibido) no evento verde_chamada; RECUSA_QUE_MARCA = 0.1 em componentes/conversas.py.",
    ),
    "periodo": Termo(
        "Período",
        "O trecho de tempo que a tela cobre: Hoje, 7, 15 ou 30 dias, um mês no calendário e, em algumas telas, uma data específica.",
        "painel/periodo.py (montar, descrever); o filtro é componentes/cabecalho.filtro_de_periodo.",
    ),
    "filtro_de_dia": Termo(
        "Filtro de dia",
        "Clicar num dia de um gráfico faz a tela mostrar só aquele dia. Uma faixa no topo diz o que mudou; clicar de novo no mesmo dia, ou em Tirar o filtro, desfaz.",
        "componentes/filtro_de_dia.py: Filtro num dcc.Store da tela; ?dia=AAAA-MM-DD abre a tela já filtrada; aceita só os 30 dias de registro.",
    ),
    "producao": Termo(
        "Produção",
        "O ambiente de verdade, onde a Maria atende quem procura a Defensoria.",
        "Ambiente.PRODUCAO: grupos de log /ecs/maria-langgraph-pp/api (Virgínia) e /ecs/maria-langgraph-pp-prod-sp/api (São Paulo); ramo main.",
    ),
    "release": Termo(
        "Release",
        "O ambiente de teste da Maria, onde uma mudança é conferida antes de ir para a produção.",
        "Ambiente.RELEASE: grupo /ecs/maria-langgraph-pp-release-sp/api, em São Paulo, publicado a partir do ramo staging.",
    ),
    "staging": Termo(
        "Staging",
        "A versão do código que está em teste, antes da produção. É ela que roda no release.",
        "Ramo staging do maria-langgraph-pp (fluxo develop, staging, main, #427); QA a cada subida.",
    ),
    "ambiente": Termo(
        "Ambiente",
        "Cada lugar onde a Maria roda: a produção, de verdade, e o release, de teste.",
        "dados/modelo.Ambiente; o filtro é componentes/cabecalho.filtro_de_ambiente.",
    ),
    "qa": Termo(
        "QA",
        "A conferência de qualidade: testes que rodam antes de uma mudança ir para a produção.",
        "Rodadas do QA da staging (migracao-specs/qa/qa_staging.py) e o ponta a ponta do CI; tela QA.",
    ),
    "log": Termo(
        "Log",
        "O registro que a aplicação escreve a cada passo, como um diário. O Visor conta esses registros, sem ler o que a pessoa escreveu.",
        "Eventos JSON da Maria no CloudWatch Logs, grupos /ecs/maria-langgraph-pp*, com retenção de 30 dias.",
    ),
    "cloudwatch": Termo(
        "CloudWatch",
        "O serviço da AWS que guarda os logs e as métricas das aplicações.",
        "Amazon CloudWatch: Logs (grupos de log) e Metrics (AWS/Bedrock, AWS/RDS, AWS/ECS e outros).",
    ),
    "logs_insights": Termo(
        "Logs Insights",
        "A ferramenta da AWS que faz contas nos logs, como uma pesquisa. Cada pesquisa é cobrada pelo tamanho do que varre.",
        "CloudWatch Logs Insights; consultas em dados/real.py, com as duas regiões juntadas em dados/juntar.py.",
    ),
    "leitura": Termo(
        "Leitura",
        "Cada vez que o Visor busca um número na fonte. A leitura fica guardada por um tempo e depois é refeita.",
        "dados/modelo.Leitura (estado OK, VAZIO ou INDISPONIVEL, motivo, lido_em); validade de cada consulta em dados/consultas.py.",
    ),
    "cinza_sem_leitura": Termo(
        "[n] e textos em cinza",
        "O que a tela marca em cinza, como [n], é o que o Visor ainda não lê. Não é zero: é número que falta.",
        "Classes de vazio (cus-vazio, porapp-ponto-falta, anel tracejado) e o bloco reservado de componentes/blocos.py.",
    ),
    "de_onde_vem_cada_numero": Termo(
        "De onde vem cada número",
        "A lista no pé de cada tela com a fonte de cada número, o atraso dela e a hora da última leitura.",
        "blocos.lista_de_fontes: Fonte.nome, Fonte.identificador (a consulta ou a métrica) e Fonte.atraso, de dados/fontes.py.",
    ),
    "regra_4": Termo(
        "Regra 4",
        "Regra do Visor: nunca identificar uma conversa. As telas mostram contagens, e os exemplos de conversa são fictícios.",
        "docs/decisoes.md, 10/11/2026: nenhuma linha traz chatId, telefone, IP ou texto digitado.",
    ),
    "dolar": Termo(
        "Dólar ($)",
        "Os custos estão em dólar americano, a moeda em que a AWS cobra, com vírgula nos centavos. O Visor não converte para reais.",
        "UnblendedCost em USD do Cost Explorer; formato em pages/custos.py (_d, _d0) e componentes/formato.dinheiro.",
    ),
    "cost_explorer": Termo(
        "Cost Explorer",
        "A ferramenta de custos da AWS: diz quanto a conta gastou, por serviço, região e dia, como a fatura vai cobrar. Chega com cerca de 1 dia de atraso.",
        "ce:GetCostAndUsage com UnblendedCost (sem desconto); cada pedido custa US$ 0,01, por isso o Visor relê a cada 6 horas.",
    ),
    "orcamento": Termo(
        "Orçamento",
        "O limite de gasto mensal da conta, cadastrado na AWS. A tela Custos compara o gasto do mês com ele.",
        "AWS Budgets (budgets:ViewBudget): o orçamento mensal de custo da conta, sem filtro; com mais de um, o maior.",
    ),
    "previsao_do_mes": Termo(
        "Previsão do mês",
        "Quanto o mês deve fechar: o gasto até o último dia lido mais o que a AWS prevê para os dias que faltam. É estimativa, não cobrança.",
        "ce:GetCostForecast (UNBLENDED_COST) de amanhã ao fim do mês, somado ao total do mês; só no mês corrente (custos.previsao_do_mes).",
    ),
    "categoria_de_custo": Termo(
        "Categoria",
        "Os grupos em que a tela Custos junta os serviços da AWS: Computação, Banco, Rede, Impostos, Monitoramento, IA, Segurança e Outros.",
        "custos.CATEGORIAS e SERVICOS: o nome do serviço no Cost Explorer decide a categoria; desconhecido vai para Outros; com Bedrock no nome, para IA.",
    ),
    "etiqueta_aplicacao": Termo(
        "Etiqueta Aplicacao",
        "Uma marca em cada recurso da AWS dizendo de qual aplicação ele é. Enquanto ela não aparece no faturamento, o custo fica junto, da conta inteira.",
        "Tag Aplicacao, lida no Cost Explorer com GroupBy TAG; custos._etiquetado soma o que já tem valor.",
    ),
    "aplicacao_da_dgd": Termo(
        "Aplicação da DGD",
        "Cada sistema da DGD que o Visor acompanha: Maria, Email NUDECON, Autoriza Maria, Painéis Analíticos e CoiLab Web.",
        "painel/aplicacoes.py (ORDEM, NOMES, ICONES).",
    ),
    "sao_paulo_e_virginia": Termo(
        "São Paulo e Virgínia",
        "As duas regiões da AWS que a conta usa: São Paulo, no Brasil, e Virgínia, nos Estados Unidos. O mesmo serviço pode ter preço diferente em cada uma.",
        "sa-east-1 e us-east-1; o custo de cada modelo usa o preço da sua região (painel/precos.py).",
    ),
    "ecs": Termo(
        "ECS",
        "O serviço da AWS que liga e mantém no ar os containers onde a Maria roda.",
        "Amazon Elastic Container Service com Fargate; cluster maria-langgraph-pp-sp. Entra na categoria Computação.",
    ),
    "container": Termo(
        "Container",
        "Uma caixa com a aplicação e tudo o que ela precisa para rodar, igual em qualquer máquina.",
        "Imagem guardada no ECR e rodada como tarefa do ECS (Fargate).",
    ),
    "banco_rds": Termo(
        "Banco de dados (RDS)",
        "Onde a aplicação guarda o que precisa lembrar. RDS é o serviço de bancos de dados da AWS.",
        "Amazon RDS for PostgreSQL; na conta: maria-chat-sp-pg, maria-chat-prod-pg, coilab-db e db-dashboards (custos.BANCOS).",
    ),
    "proxy_do_banco": Termo(
        "Proxy do banco",
        "Um intermediário entre a aplicação e o banco de dados, que organiza as conexões. É cobrado à parte.",
        "RDS Proxy (uso ProxyUsage no Cost Explorer), ligado aos bancos da Maria em cada região.",
    ),
    "cloudfront": Termo(
        "CloudFront",
        "O serviço da AWS que recebe os pedidos de fora e os entrega à aplicação. Entra na categoria Rede.",
        "Amazon CloudFront (CDN); uma distribuição por ambiente (fontes.DISTRIBUICAO).",
    ),
    "bedrock": Termo(
        "Bedrock",
        "O serviço da AWS que dá acesso aos modelos de inteligência artificial. Cobra pelo texto lido e pelo texto escrito.",
        "Amazon Bedrock; métricas AWS/Bedrock InputTokenCount e OutputTokenCount por ModelId, na Virgínia e em São Paulo.",
    ),
    "modelo_de_ia": Termo(
        "Modelo de IA",
        "O programa de inteligência artificial que lê e escreve texto. A Maria conversa com o Qwen em São Paulo desde 26/11; antes, com o Claude Haiku na Virgínia.",
        "qwen.qwen3-vl-235b-a22b (sa-east-1) e us.anthropic.claude-haiku-4-5-20251001-v1:0 (us-east-1); busca com amazon.titan-embed-text-v2:0 (painel/precos.py).",
    ),
    "token_de_ia": Termo(
        "Token",
        "Um pedaço de palavra: é a unidade com que a IA lê e escreve, e a AWS cobra por milhão de tokens. Um milhão de tokens são cerca de 750 mil palavras.",
        "InputTokenCount (lidos) e OutputTokenCount (escritos) do Bedrock; preço por milhão em painel/precos.py.",
    ),
    "texto_lido": Termo(
        "Texto lido (tokens lidos)",
        "Tudo o que a Maria manda a IA ler a cada chamada: a instrução, o que a pessoa escreveu e o que a conversa já tem. É a maior parte dos tokens.",
        "InputTokenCount do Bedrock vezes Preco.entrada por milhão; Parcela.LIDO.",
    ),
    "texto_escrito": Termo(
        "Texto escrito (tokens escritos)",
        "O que a IA escreve de volta: o assunto escolhido, os dados tirados do relato, a pergunta reescrita. São poucos tokens, mas cada um custa cerca de 5 vezes o lido.",
        "OutputTokenCount vezes Preco.saida por milhão; Parcela.ESCRITO.",
    ),
    "busca_por_semelhanca": Termo(
        "Busca por semelhança",
        "Transforma textos em números para achar, no catálogo dos fluxos, o mais parecido com o relato. Em São Paulo custa dez vezes o que custa na Virgínia.",
        "Embeddings do Titan Text Embeddings v2 (amazon.titan-embed-text-v2:0), só tokens de entrada; Parcela.BUSCA.",
    ),
    "preco_de_tabela": Termo(
        "Preço de tabela",
        "O preço público da AWS para cada modelo de IA, por milhão de tokens. O Visor multiplica os tokens medidos por ele; a fatura pode sair um pouco diferente.",
        "painel/precos.py (PRECOS): tabela pública do Bedrock publicada em 29/11/2026, preço padrão sob demanda; modelo sem preço fica fora (sem_preco).",
    ),
    "custo_por_conversa": Termo(
        "Custo por conversa",
        "Um gasto dividido pelo número de conversas da Maria no mês. Na rosca da tela Custos, entra a conta inteira, inclusive o que é de outras aplicações.",
        "custos._rosca e custos._ia; só quando os logs de 30 dias guardam o mês inteiro (custos.conversas_do_mes).",
    ),
    "projecao_do_mes": Termo(
        "Projeção do mês",
        "Se o ritmo do mês continuar, em quanto ele fecha: o gasto até agora dividido pelos dias que passaram, vezes os dias do mês. Só a IA.",
        "lateral._projecao: conta linear sobre gasto_do_dia; não é a previsão do Cost Explorer da tela Custos.",
    ),
    "fatura_da_aws": Termo(
        "Fatura da AWS",
        "A conta que a AWS cobra no fim do mês. É o valor real; o gasto de IA do Visor é uma conta com o preço de tabela.",
        "Pendência 'A fatura e os servidores' em relatorio_aplicacao.PENDENCIAS; na tela Custos, o Cost Explorer (UnblendedCost).",
    ),
}
