"""O guia das telas Skills, Conectores de IA e Versões e publicações (visão Técnica do menu)."""

from __future__ import annotations

from painel.guia.modelo import Pergunta, Quadro, Tarefa, Tela, Termo

# ── Skills ───────────────────────────────────────────────────────────────────

SKILLS = Tela(
    chave="/skills",
    nome="Skills",
    onde_fica="No menu, na visão Técnica, o item Skills. No celular, o menu abre pelo botão Menu.",
    em_uma_frase="Mostra o que a Maria sabe fazer no ar, quanto cada parte foi usada e as instruções que a IA de desenvolvimento da equipe segue.",
    para_quem=(
        "Para a equipe técnica e os estagiários, que precisam saber o que está no ar, o que falhou e quais instruções estão velhas. "
        "A gestão pode usar para ver, numa lista só, o que a Maria já sabe fazer."
    ),
    quando_usar=(
        "Quando quiser saber se um fluxo novo já está no ar, se um envio pelo WhatsApp ou por email está falhando, "
        "ou se alguma instrução da equipe está há muito tempo sem revisão."
    ),
    quadros=(
        Quadro(
            nome="Ambiente e período",
            mostra="No topo, à direita: o ambiente (Produção ou Release) e o período (Hoje, 7, 15 ou 30 dias, ou um mês no calendário).",
            como_ler=(
                "O ambiente troca a lista do que está no ar e de onde vem o uso. O período muda só os números de uso; "
                "as listas são sempre as de agora. A tela abre em Produção e 30 dias."
            ),
            de_onde="Produção lê o ramo main do repositório da Maria; Release lê o ramo staging. O uso vem dos logs do ambiente escolhido, no CloudWatch.",
            por_dentro=(
                "abas_dos_fluxos.cabecalho_da_tela_de_fluxos com filtro_de_ambiente e filtro_de_periodo (padrão periodo.Escolha.TRINTA_DIAS, sem data específica). "
                "O callback atualizar refaz o corpo a cada minuto (dcc.Interval relogio) e a cada troca de filtro. "
                "A tabela das skills de desenvolvimento não muda com o ambiente: lê sempre a develop (fontes.RAMO_DAS_FERRAMENTAS)."
            ),
        ),
        Quadro(
            nome="Filtro dos gráficos",
            mostra="Uma faixa com o que está filtrado na tela, com um x em cada filtro e o botão Limpar.",
            como_ler=(
                "Sem filtro, ela só diz que dá para clicar num quadro, num grupo, num tipo ou numa situação. "
                "Clicar de novo no mesmo item, ou no x, tira aquele filtro; Limpar tira todos."
            ),
            por_dentro=(
                "Escolha(grupo, tipo, sit) no dcc.Store skl-escolha; proxima() alterna: o mesmo ponto de novo volta a None, "
                "o=tirar tira um campo e v=tudo zera. É um filtro só desta tela: não usa o filtro_de_dia das outras. "
                "O grupo filtra o quadro do que a Maria sabe fazer; tipo e situação filtram a tabela das skills."
            ),
        ),
        Quadro(
            nome="Cartões: Fluxos de atendimento, Funções de IA, Integrações e Skills de desenvolvimento",
            mostra="Quatro cartões: quantos fluxos, funções de IA e integrações a Maria tem no ar, e quantas skills de desenvolvimento a equipe usa.",
            como_ler=(
                "Embaixo de cada número: quantos fluxos foram usados no período, o modelo de IA e a região, os nomes das integrações "
                "e quantas skills estão sem revisão há mais de 60 dias, que fica em dourado quando há alguma. "
                "Clicar num dos três primeiros mostra só aquele grupo; clicar no das skills mostra só as que precisam de revisão."
            ),
            de_onde=(
                "Os números saem do GitHub: as pastas e os arquivos de src/maria no ramo do ambiente, e a pasta .claude da develop. "
                "O modelo e a região são os que o Visor tem configurados para o ambiente."
            ),
            por_dentro=(
                "_cartoes(): o cartão dos fluxos conta todos os lidos, inclusive o padrao; o das integrações tira o cliente_http (BASES). "
                "'usados' conta os fluxos com conversas_do_fluxo > 0. O modelo é fontes.MODELO_DO[ambiente] (hoje um Qwen) e a região, "
                "fontes.REGIAO (sa-east-1, São Paulo). O cartão das skills clica em sit=revisar (DIAS_PARA_REVISAR = 60)."
            ),
        ),
        Quadro(
            nome="O que a Maria sabe fazer em produção",
            mostra=(
                "A lista do que está no ar, em quatro grupos: Fluxos, Subgrafos, Funções de IA e Integrações. "
                "Cada item tem o nome técnico, uma frase do que faz e o uso no período. No Release, o título diz no release."
            ),
            como_ler=(
                "Em verde, uso normal. Em dourado, pede atenção: uma integração com envio que falhou, ou o Verde com mais de 10% das consultas recusadas. "
                "Em cinza, sem uso no período, sem uso próprio (as bases dos outros módulos) ou o que o Visor ainda não conta, marcado com [n]."
            ),
            de_onde=(
                "A lista vem da árvore do repositório da Maria no GitHub. O uso dos fluxos é a contagem de conversas que começaram em cada fluxo, "
                "nos logs do CloudWatch, a mesma conta das telas da Gestão. O do Verde é a parte das consultas aceitas sobre o total. "
                "O do WhatsApp e do email ao NUDECON são os eventos de envio que deram certo e os que falharam."
            ),
            por_dentro=(
                "real.modulos_da_arvore: fluxo e subgrafo são pastas com graph.py; função de IA e integração são .py que não começam por '_'. "
                "Uso: conversas.somar(conversas.por_dia(maria_por_hora, fluxo)); consultas_ao_verde com RECUSA_QUE_MARCA = 0.1; "
                "envios() com ENVIOS_DA_INTEGRACAO (whatsapp_envio_ok contra whatsapp_envio_falhou, whatsapp_envio_erro e whatsapp_bridge_erro; "
                "email_nudecon_enviado contra email_nudecon_falha). Subgrafos e funções de IA não gravam evento de uso: '[n] usos'. "
                "Descrição em DESCRICAO_DO_MODULO; um módulo novo aparece com 'sem descrição ainda', e um fluxo novo fica com '[n] conversas' "
                "até entrar em FLUXO_DO_MODULO."
            ),
        ),
        Quadro(
            nome="Skills de desenvolvimento",
            mostra=(
                "Uma tabela com as instruções que o Claude Code da equipe segue ao mexer no código da Maria: Nome, Tipo, Para quê, Última mudança e Situação."
            ),
            como_ler=(
                "Os tipos são Skill, Agente, Comando e Gancho. A situação é Em dia, ou Revisar quando a última mudança tem mais de 60 dias. "
                "Clicar num tipo ou numa situação mostra só aqueles; clicar de novo tira o filtro."
            ),
            de_onde=(
                "Do GitHub, ramo develop do repositório da Maria, pasta .claude: as skills, os agentes, os comandos e os ganchos. "
                "A data é a do commit mais novo de cada arquivo; a descrição é a primeira frase do campo description de cada um."
            ),
            por_dentro=(
                "real.ferramenta_do_caminho (.claude/skills/*/SKILL.md, agents/*.md, commands/*.md, hooks/*) e descricao_da_ferramenta; "
                "um pedido de commits por arquivo, 3 em paralelo. O texto de DESCRICAO_DA_FERRAMENTA (o do canvas) vence a descrição lida. "
                "ordenar(): por tipo, as do canvas na ordem dele, as novas depois, da mais recente. situacao(): agora menos mudou_em maior que 60 dias."
            ),
        ),
        Quadro(
            nome="Por que isso importa e Para outras aplicações",
            mostra="Dois quadros de texto no pé da tela: para que a tela serve e como ela valeria para as outras aplicações da DGD.",
            como_ler="São texto fixo, sem número. O segundo diz que uma aplicação sem skills mostraria só o que sabe fazer em produção.",
            por_dentro=(
                "_rodape(), texto do canvas. Hoje as leituras são só de dgd-dprj/maria-langgraph-pp (fontes.fonte_modulos_da_maria e "
                "fonte_ferramentas_de_desenvolvimento); o visor.yaml citado no texto não é lido por esta tela."
            ),
        ),
    ),
    tarefas=(
        Tarefa(
            titulo="Ver se um fluxo novo já está no ar",
            passos=(
                "Abra Skills, na visão Técnica do menu.",
                "No topo, deixe o ambiente em Produção.",
                "Clique no cartão Fluxos de atendimento para ver só os fluxos.",
                "Procure o nome do fluxo na lista. Se ele só aparece quando você troca para Release, ainda está no teste.",
            ),
        ),
        Tarefa(
            titulo="Ver se um envio está falhando",
            passos=(
                "Clique no cartão Integrações.",
                "Olhe o uso do WhatsApp e do email ao NUDECON. Em dourado, algum envio falhou no período.",
                "Troque o período para Hoje ou 7 dias para ver se a falha é recente.",
                "Para o detalhe dia a dia, siga para a tela Fluxos ou Sistema.",
            ),
        ),
        Tarefa(
            titulo="Achar as instruções que precisam de revisão",
            passos=(
                "Clique no cartão Skills de desenvolvimento, ou em Revisar na coluna Situação da tabela.",
                "A tabela mostra só as que não mudam há mais de 60 dias.",
                "Para tirar o filtro, clique de novo no mesmo lugar, no x da faixa do filtro ou em Limpar.",
            ),
        ),
    ),
    perguntas=(
        Pergunta(
            pergunta="Por que os subgrafos e as funções de IA mostram [n]?",
            resposta="Porque a Maria ainda não grava um registro de uso para essas partes. O Visor sabe que elas existem, mas não sabe quantas vezes foram usadas.",
        ),
        Pergunta(
            pergunta="O que quer dizer sem uso próprio?",
            resposta="É uma parte que serve de base para as outras, como a base comum dos fluxos. Ela é usada por dentro dos outros módulos, então não tem conta própria.",
        ),
        Pergunta(
            pergunta="Por que o Verde está em dourado?",
            resposta=(
                "Porque mais de 10% das consultas ao Verde no período foram recusadas. É a mesma régua das telas da Gestão. "
                "Vale olhar a tela Credenciais e prazos."
            ),
        ),
        Pergunta(
            pergunta="Mudei uma skill e ela ainda aparece como Revisar. Por quê?",
            resposta=(
                "A tabela lê a develop. Se a mudança ainda não entrou na develop, a data não muda. "
                "Depois que entra, a tela pode levar alguns minutos para ler de novo."
            ),
        ),
        Pergunta(
            pergunta="Por que a lista do Release é diferente da de Produção?",
            resposta=(
                "Cada ambiente roda uma versão do código. O Release mostra o que está em teste (a staging); "
                "a Produção mostra o que atende quem procura a Defensoria (a main)."
            ),
        ),
        Pergunta(
            pergunta="Escolhi um mês antigo e tudo ficou sem uso. Está certo?",
            resposta=(
                "Os registros de uso guardam só os últimos 30 dias. Um período mais antigo que isso não tem o que contar, "
                "e a tela mostra sem uso em vez de [n]. Use um período dentro dos 30 dias."
            ),
        ),
    ),
    termos=(
        "skill",
        "agente",
        "comando_do_claude",
        "gancho",
        "fluxo",
        "subgrafo",
        "funcao_de_ia",
        "integracao",
        "conversa",
        "verde",
        "atendimento_humano",
        "ambiente",
        "producao",
        "release",
        "develop",
        "staging",
        "main",
        "repositorio",
        "periodo",
        "modelo_de_ia",
        "sao_paulo_e_virginia",
        "log",
        "cloudwatch",
        "leitura",
        "cinza_sem_leitura",
        "claude_code",
        "aplicacao_da_dgd",
    ),
    cuidados=(
        "Subgrafos e funções de IA ficam com [n] usos: a Maria ainda não registra quando cada um é usado.",
        "Os números de uso valem só para os últimos 30 dias, que é o que os registros guardam.",
        "A tabela das skills é sempre a da develop, em qualquer ambiente: mostra as instruções de agora, não as de quando a produção subiu.",
        "Uma parte nova aparece com sem descrição ainda até alguém escrever a frase dela no Visor.",
        "O texto do pé fala em outras aplicações, mas hoje a tela lê só o repositório da Maria.",
        "Quando a leitura do GitHub falha, os cartões ficam com [n] e o quadro avisa que não deu para ler.",
    ),
    codigo=(
        "src/painel/pages/skills.py (ler, uso, _cartoes, _producao, _desenvolvimento, Escolha/proxima). Leituras: "
        "fonte.modulos_da_maria(ambiente) e ferramentas_de_desenvolvimento() no GitHub (real.py, _arvore com git/trees?recursive=1); "
        "maria_por_hora(ambiente) e integracoes_por_dia(ambiente) no Logs Insights. Contas de conversa e Verde em componentes/conversas.py, "
        "as mesmas da Gestão. Tudo passa pelo cache em disco (dados/cache.py)."
    ),
    apelidos=("habilidades", "o que a Maria sabe fazer", "skills de desenvolvimento", "módulos da Maria", "pasta .claude"),
)

# ── Conectores de IA ─────────────────────────────────────────────────────────

CONECTORES = Tela(
    chave="/conectores",
    nome="Conectores de IA",
    onde_fica="No menu, na visão Técnica, o item Conectores de IA. No celular, o menu abre pelo botão Menu.",
    em_uma_frase="Ensina a ligar o Claude aos números do Visor, mostra o que a IA pode consultar e registra cada consulta feita.",
    para_quem=(
        "Para qualquer pessoa da equipe que queira perguntar ao Claude sobre a Maria. A equipe técnica também usa para ligar e desligar "
        "o que a IA pode consultar e para ver quem consultou."
    ),
    quando_usar=(
        "Quando for instalar o conector no Claude pela primeira vez, quando uma pergunta ao Claude for recusada, "
        "ou quando quiser saber quem usou a IA e para quê."
    ),
    quadros=(
        Quadro(
            nome="Período",
            mostra="No topo, à direita: o período (Hoje, 7, 15 ou 30 dias, ou um mês no calendário). A tela abre em 7 dias.",
            como_ler="O período muda só a coluna de chamadas da tabela de ferramentas. O resto da tela é de agora.",
            por_dentro="abas_dos_fluxos.cabecalho_da_tela_de_fluxos sem id_do_ambiente (esta tela não tem filtro de ambiente), padrão periodo.Escolha.SETE_DIAS.",
        ),
        Quadro(
            nome="Servidor MCP do Visor",
            mostra=(
                "O cartão escuro do topo: se o conector está ligado, como se entra, o endereço para colar no Claude (com o botão Copiar) "
                "e o que a IA pode fazer."
            ),
            como_ler=(
                "Ligado e Login Google é o bom. A IA só lê: nenhuma ferramenta muda, apaga ou publica nada. "
                "Sem login nesta máquina quer dizer que o Visor está rodando no computador de alguém, para teste."
            ),
            de_onde=(
                "O endereço é o do Visor publicado, com /mcp no fim. A entrada usa o mesmo login do Visor: a conta Google, "
                "conferida no Cognito, e a lista de emails com acesso."
            ),
            por_dentro=(
                "conector_ia.endereco_do_conector: com PAINEL_LOGIN=cognito, o endereço da configuração do login mais /mcp; sem login, o da máquina. "
                "None quando a configuração do login não responde: o selo vira [situação] e o endereço [endereço do Visor]/mcp. "
                "O MCP vai por HTTP sem sessão (JSON-RPC por POST em /mcp); o token é conferido no /oauth2/userInfo do Cognito e guardado 60 s."
            ),
        ),
        Quadro(
            nome="Ferramentas que a IA pode chamar",
            mostra=(
                "Uma tabela com cada ferramenta que a IA pode chamar: o que devolve, o papel mínimo para usar, "
                "quantas chamadas teve no período e a chave Ligada."
            ),
            como_ler=(
                "Em cima, quantas estão ligadas do total. Os botões Todas, Gestão e Técnica mostram só as ferramentas daquele papel; "
                "para voltar, clique em Todas. Linha apagada é ferramenta desligada. A ferramenta guia_do_visor, que explica as telas, "
                "tem papel Gestão: todo mundo pode usar."
            ),
            de_onde=(
                "A lista vem do código do Visor. As chamadas são contadas no log do próprio Visor, no CloudWatch, "
                "pelas linhas de chamada da IA, por dia. Quais estão desligadas fica num parâmetro da AWS."
            ),
            por_dentro=(
                "ferramentas_ia.FERRAMENTAS na ordem de NA_TELA (as que faltarem lá vão para o fim, com Ferramenta.descricao). "
                "chamadas_por_ferramenta conta AcessoNoDia com evento ia_chamada (detalhe ferramenta:...) nos dias do período que o log guarda; "
                "período todo fora dos 30 dias dá [n]. A chave chama mudar_chave: só a Técnica (conector_ia.papel_de, lista /visor-maria/emails-tecnica) "
                "grava em /visor-maria/ferramentas-ia-desligadas; o outro processo do gunicorn vê em até 15 s (RELER_AS_DESLIGADAS_S). "
                "Ligar e desligar vai para o log (ferramenta_ligada, ferramenta_desligada). Falha ao gravar mostra o aviso NAO_GRAVOU."
            ),
        ),
        Quadro(
            nome="Padrões da equipe para IA",
            mostra=(
                "O que o Claude segue quando mexe no código da Maria, em grupos: Skills, Agentes, Comandos, Proteções automáticas "
                "e Documentos e modelos. Embaixo, como usar na sua máquina e o que falta nas outras aplicações."
            ),
            como_ler=(
                "É uma lista para conhecer, sem número de uso. O aviso Falta nas outras aplicações diz que só a Maria tem esses padrões hoje; "
                "o Visor e as outras aplicações recebem os mesmos pelo plugin."
            ),
            de_onde="Texto fixo da tela, igual à pasta .claude e aos documentos da raiz do repositório da Maria.",
            por_dentro=(
                "PADROES em pages/conectores.py, texto do canvas: não é lido do GitHub. A lista lida do repositório, com datas, "
                "é a tabela Skills de desenvolvimento da tela Skills."
            ),
        ),
        Quadro(
            nome="Plugin do Visor: O jeito da equipe, no Claude",
            mostra=(
                "O que o plugin leva para o Claude (Memória, Design, Estrutura, Padrões de código e Conexão) e o passo a passo para instalar, "
                "com a escolha de onde: Claude no site, Claude no aplicativo ou Claude Code (terminal)."
            ),
            como_ler=(
                "Há dois caminhos. Só o conector já funciona hoje: no site e no aplicativo, pelo Adicionar conector personalizado com o endereço https do Visor; "
                "no Claude Code, pelo comando para colar no terminal. O plugin inteiro está pronto, mas depende de publicar o repositório dele: "
                "por isso o selo Pronto, falta publicar o repositório."
            ),
            de_onde=(
                "Os passos imitam os menus do Claude como aparecem, com a opção certa marcada. O endereço para colar é sempre o do Visor publicado, "
                "porque o Claude no site e no aplicativo se conecta pelos servidores da Anthropic e só aceita https."
            ),
            por_dentro=(
                "_plugin, _conector_no_claude, _plugin_no_claude e _no_claude_code. endereco_no_claude usa conector_ia.ENDERECO_PUBLICADO "
                "quando o endereço não é https. Claude Code: claude mcp add --transport http --callback-port 47821 --scope user visor <endereço> "
                "(a porta é a que o Cognito aceita, var.porta_do_claude_code em infra/painel/conector_ia.tf). Plugin inteiro: repositório "
                "dgd-dprj/visor-plugin (marketplace visor-marketplace, plugin visor) ou install.ps1/install.sh, que pedem gh auth login "
                "porque o repositório é privado. Onde e Sistema são escolhas da tela (Escolha.onde, Escolha.so), sem filtro de dados."
            ),
        ),
        Quadro(
            nome="Regras de segurança",
            mostra="As quatro regras do conector: só números agregados, o papel de quem pergunta vale para a IA, toda chamada fica registrada e há um limite de chamadas por minuto.",
            como_ler=(
                "Nenhuma ferramenta devolve texto de conversa, telefone, nome ou documento. Quem é da Gestão não chama ferramenta técnica. "
                "O limite é de 30 chamadas por minuto por pessoa."
            ),
            por_dentro=(
                "REGRAS, com conector_ia.LIMITE_POR_MINUTO = 30, contado em cada processo do gunicorn. "
                "ferramentas_ia.pode: a Técnica chama tudo; a Gestão, só as de papel Gestão."
            ),
        ),
        Quadro(
            nome="IAs conectadas",
            mostra="Cada programa de IA que já usou o conector (Claude Code, ou Claude no site e no aplicativo), por onde entra, quem conectou e quando foi a primeira chamada.",
            como_ler=(
                "Serve para saber quem já está usando. Data em cinza ([dd/mm] às [hh:mm]) quer dizer que a primeira chamada pode ser anterior "
                "ao que o registro guarda. [nome] em cinza quer dizer que o registro não tem quem conectou."
            ),
            de_onde="Do log do Visor no CloudWatch: a primeira chamada de cada programa nos últimos 30 dias, com o nome ou o email de quem chamou.",
            por_dentro=(
                "_ias(): ChamadasDaIA.primeira_de e quem_conectou (Logs Insights, stats min(@timestamp) by programa, só linhas com email, desde 04/12). "
                "Sem nenhuma, usa as chamadas antigas com quem_sem_nome(papel), como alguém da Gestão. O programa é o clientInfo.name do initialize; "
                "as de antes de 03/12 aparecem como Claude (fontes.PROGRAMA_DAS_ANTIGAS)."
            ),
        ),
        Quadro(
            nome="Últimas chamadas",
            mostra="Uma tabela com as chamadas mais novas da IA: Data, Hora, Quem, IA, Ferramenta e Resultado.",
            como_ler=(
                "Respondida, em verde, é o normal. Sem leitura e argumento inválido pedem atenção. Recusada por papel, por ferramenta desligada "
                "ou por limite por minuto, e erro ao ler, são problemas. Esta lista não muda com o período."
            ),
            de_onde="Do log do Visor no CloudWatch: as 20 chamadas mais novas dos últimos 30 dias.",
            por_dentro=(
                "fonte.chamadas_da_ia (real.py): detalhe ferramenta:como:papel:programa:email:nome; fontes.CHAMADAS_DA_IA_NA_TELA = 20. "
                "chamadas_na_tela: havendo alguma com quem chamou, só essas; sem nenhuma, as antigas com o papel e a nota SO_ANTIGAS (04/12). "
                "Resultados em RESULTADOS (ok, sem_leitura, argumento, recusada_papel, desligada, limite, erro)."
            ),
        ),
    ),
    tarefas=(
        Tarefa(
            titulo="Ligar o Visor ao Claude no site ou no aplicativo",
            passos=(
                "Na tela Conectores de IA, no quadro do plugin, escolha Claude no site ou Claude no aplicativo.",
                "Copie o endereço do conector com o botão Copiar.",
                "No Claude, abra Personalizar, aba Conectores, clique em Adicionar e escolha Adicionar conector personalizado.",
                "Cole o endereço em URL do servidor, dê o nome Visor Maria e clique em Adicionar.",
                "Clique em Conectar e entre com a conta Google que está na lista do Visor.",
                "Numa conversa, clique no botão +, vá em Conectores e ligue o Visor Maria. Na primeira vez, clique em Permitir sempre.",
            ),
        ),
        Tarefa(
            titulo="Ligar o Visor ao Claude Code",
            passos=(
                "No quadro do plugin, escolha Claude Code (terminal).",
                "Copie o comando de Só o conector e cole no terminal.",
                "No Claude Code, digite /mcp, escolha visor e entre com a conta Google.",
            ),
        ),
        Tarefa(
            titulo="Desligar uma ferramenta",
            passos=(
                "Você precisa ser da equipe técnica. Quem é da Gestão vê o aviso de que só a equipe técnica liga e desliga.",
                "Na tabela Ferramentas que a IA pode chamar, clique na chave Ligada da ferramenta.",
                "A linha fica apagada e vale na hora para todas as IAs conectadas. Para religar, clique de novo.",
            ),
        ),
        Tarefa(
            titulo="Descobrir por que o Claude recusou uma pergunta",
            passos=(
                "Vá ao quadro Últimas chamadas e ache a chamada pela data e hora.",
                "Leia a coluna Resultado: papel de gestão, ferramenta desligada ou limite por minuto.",
                "Se foi o papel, peça a alguém da equipe técnica. Se foi a ferramenta, veja a chave dela na tabela. Se foi o limite, espere um minuto.",
            ),
        ),
    ),
    perguntas=(
        Pergunta(
            pergunta="O que é um conector de IA?",
            resposta=(
                "É uma ligação entre o Claude e o Visor. Com ela, você pergunta ao Claude, por exemplo, quantas conversas a Maria teve hoje, "
                "e ele busca a resposta nos números do Visor, com o seu login."
            ),
        ),
        Pergunta(
            pergunta="Posso perguntar ao Claude como usar uma tela?",
            resposta=(
                "Pode. A ferramenta guia_do_visor explica cada tela do Visor, em linguagem simples ou com mais detalhe técnico. "
                "Pergunte, por exemplo: como leio a tela Custos? Ela está liberada para a Gestão e para a Técnica."
            ),
        ),
        Pergunta(
            pergunta="A IA vê as conversas de quem procura a Defensoria?",
            resposta=(
                "Não. As ferramentas só devolvem números somados, como quantas conversas houve. Nenhuma devolve texto de conversa, telefone, nome ou documento."
            ),
        ),
        Pergunta(
            pergunta="O Claude consegue ler o GitLab pelo Visor?",
            resposta=(
                "Não. O conector do Visor só traz o que o Visor lê, e o Visor ainda não lê o GitLab. O próprio GitLab tem um conector, "
                "que entra no Claude do mesmo jeito que o do Visor, em Adicionar conector personalizado, e cada pessoa entra com a conta "
                "dela no GitLab. Dois cuidados: ele também tem ferramentas que mudam coisas no código, então vale ligar só as de leitura; "
                "e, se o GitLab for da instituição e ficar atrás de VPN, ele só funciona no Claude Code, no seu computador."
            ),
        ),
        Pergunta(
            pergunta="Qual a diferença entre só o conector e o plugin inteiro?",
            resposta=(
                "Só o conector liga o Claude aos números do Visor, e já funciona hoje. O plugin inteiro leva também a memória, o design "
                "e os padrões de código da equipe, mas só funciona depois que o repositório dele for publicado."
            ),
        ),
        Pergunta(
            pergunta="Por que a coluna de chamadas mostra [n]?",
            resposta=("O Visor não conseguiu ler o registro de chamadas agora, ou o período escolhido é mais antigo que os 30 dias que o registro guarda."),
        ),
        Pergunta(
            pergunta="Por que Quem mostra alguém da Gestão em vez de um nome?",
            resposta=(
                "São chamadas de antes de 04/12, quando o registro guardava só o papel de quem chamou. Elas só aparecem enquanto não houver "
                "nenhuma chamada com nome; a próxima já vem com o nome."
            ),
        ),
    ),
    termos=(
        "conector",
        "mcp",
        "plugin",
        "skill",
        "agente",
        "comando_do_claude",
        "gancho",
        "claude_code",
        "ferramenta_de_ia",
        "papel",
        "numero_agregado",
        "marketplace",
        "repositorio",
        "gitlab",
        "log",
        "cloudwatch",
        "logs_insights",
        "periodo",
        "leitura",
        "cinza_sem_leitura",
        "terraform",
        "aplicacao_da_dgd",
    ),
    cuidados=(
        "A coluna de chamadas fica com [n] quando o registro não foi lido ou quando o período é mais antigo que 30 dias.",
        "Em IAs conectadas, data e nome em cinza querem dizer que o registro não tem essa informação, não que algo deu errado.",
        "As últimas chamadas não mudam com o período: são sempre as mais novas dos últimos 30 dias.",
        "O plugin inteiro ainda não instala pelo marketplace: falta publicar o repositório dele. Só o conector já funciona.",
        "Só aparecem Claude e Claude Code: o login do conector só aceita esses dois.",
        (
            "Ligar e desligar aparece em Acessos e mudanças, no quadro O que mudou, como uma mudança feita pelo Visor, sem dizer quem clicou. "
            "As chamadas da IA não aparecem lá: ficam só nesta tela."
        ),
    ),
    codigo=(
        "src/painel/pages/conectores.py (ler, _servidor, _ferramentas, _padroes, _plugin, _regras_e_ias, _ultimas, mudar_chave). "
        "O servidor MCP é src/painel/conector_ia.py (rotas /mcp, metadados OAuth, /mcp/registrar, Desligadas, limite); as ferramentas, "
        "src/painel/ferramentas_ia.py; o guia, src/painel/guia. Leituras: fonte.acessos e fonte.chamadas_da_ia, no grupo de logs do Visor "
        "(Logs Insights, sa-east-1). Os botões Copiar rodam no navegador (clientside_callback)."
    ),
    apelidos=("conector de IA", "conectar o Claude", "servidor MCP", "plugin do Visor", "ferramentas da IA"),
)

# ── Versões e publicações ────────────────────────────────────────────────────

VERSOES = Tela(
    chave="/versoes",
    nome="Versões e publicações",
    onde_fica=(
        "No menu, na visão Técnica, o item Versões e publicações. Também se chega pela aba Versões dos fluxos, na tela Fluxos. "
        "No celular, o menu abre pelo botão Menu."
    ),
    em_uma_frase="Mostra o que está em cada ambiente da Maria, o que espera para subir e como foi cada publicação em produção.",
    para_quem=("Para a equipe técnica, que leva as mudanças até a produção, e para quem quer saber se uma correção já chegou a quem procura a Defensoria."),
    quando_usar=(
        "Quando quiser saber se uma mudança já está em produção, se uma publicação deu certo, o que está esperando o teste, "
        "ou se algum pedido de mudança está parado há muito tempo."
    ),
    quadros=(
        Quadro(
            nome="PERÍODO E HORÁRIO",
            mostra=("No alto da tela, o calendário de dois meses e a régua de horas, os mesmos das outras telas. A tela abre no mês corrente, como antes."),
            como_ler=(
                "O período e o horário valem para as publicações em produção: o gráfico, a lista e o resumo. Das 14h às 16h mostra as "
                "publicações que entraram na main nessa faixa, em qualquer dia do período, no horário de Brasília. As barras da régua contam "
                "as publicações de cada hora. Os cartões, onde está cada versão e os pedidos abertos mostram o agora e não mudam."
            ),
            de_onde="Das mesmas leituras do GitHub, mês a mês: o período que pega dois meses lê os dois, e a régua não faz consulta nova.",
            por_dentro=(
                "pages/versoes.py, ler(), meses_do_periodo(), no_periodo(), nas_horas() e por_hora(); PADRAO = Escolha.MES. O endereço "
                "guarda ?periodo=, ?de=&ate=, ?mes= (o link antigo do mês continua abrindo) e ?horas=14-16."
            ),
        ),
        Quadro(
            nome="Filtro das publicações",
            mostra=(
                "Embaixo do cabeçalho: o mês corrente em negrito quando nada foi escolhido; o período, o horário e o dia do gráfico escolhidos, "
                "cada um com um x; Limpar e Copiar link."
            ),
            como_ler=(
                "O x tira só aquele filtro; Limpar volta ao mês corrente, ao dia todo e tira o dia. Copiar link manda a mesma vista para "
                "alguém da equipe. Clicar de novo no mesmo dia do gráfico também tira o dia."
            ),
        ),
        Quadro(
            nome="Cartões: Última publicação em produção, Esperando para ir à QA, Esperando para ir à produção e Publicações em 30 dias",
            mostra=(
                "Quatro cartões: o dia da última publicação, com o projeto (a Maria e o repositório dela) e se deu certo; quantas mudanças "
                "esperam para ir ao teste; quantas esperam para ir à produção; e quantas publicações houve nos últimos 30 dias."
            ),
            como_ler=(
                "Zero nos dois cartões do meio é o bom: os ambientes estão iguais. Número maior que zero, em dourado, quer dizer mudança "
                "esperando a próxima promoção. Uma publicação que falhou deixa o cartão em vermelho."
            ),
            de_onde=(
                "Do GitHub, repositório da Maria. Esperando para ir à QA compara staging com develop; esperando para ir à produção compara "
                "main com staging. Se a publicação deu certo vem da rotina de deploy da produção daquele commit. O pé de cada cartão escreve, "
                "com setas, o caminho de onde o número vem."
            ),
            por_dentro=(
                "real.versoes: compare/staging...develop e compare/main...staging, ahead_by (conta commits, não pedidos). "
                "real.publicacoes_da_maria(mês) para o mês corrente e o anterior, recortados nos últimos 30 dias; deu_certo é a conclusão "
                "de deploy-prod.yml no merge_commit_sha do pedido. Os cartões não mudam com o período, o horário nem o dia escolhido."
            ),
        ),
        Quadro(
            nome="Onde está cada versão",
            mostra=(
                "Os três ambientes em fila, do desenvolvimento à produção, com o ramo, o código curto da versão e um selo: testes ok na "
                "develop, no ar na staging e na main. Entre eles, quantas mudanças esperam a promoção."
            ),
            como_ler=(
                "Selo verde é o normal; vermelho diz que os testes ou o deploy daquele commit falharam; dourado, que ainda estão rodando. "
                "Quando nada espera, a QA diz Igual à develop e a produção, Igual à QA. Em tela estreita, a fila vira coluna."
            ),
            de_onde="Do GitHub: o commit mais novo de cada ramo, o pedido que o trouxe e a última execução da rotina do ramo naquele commit.",
            por_dentro=(
                "real.versoes: branches/{ramo}; o pedido sai de 'Merge pull request #N' e o título de pulls/N; a situação vem de "
                "actions/workflows/{rotina}/runs?head_sha, com fontes.ROTINA_DO_RAMO (ci.yml, deploy-release.yml e deploy-prod.yml)."
            ),
        ),
        Quadro(
            nome="Publicações em produção",
            mostra=(
                "O período escolhido no calendário, nas horas da régua: uma coluna por dia, com quantas publicações deram certo e quantas "
                "falharam, os dias com erro em produção marcados, e a lista das 5 mais recentes, com o dia, a hora, o título, se deu certo, "
                "o número do pedido e quem fez."
            ),
            como_ler=(
                "Clique numa coluna para ver só aquele dia. Erro em produção é quando o Verde recusou a credencial da Maria: aparece em rosa "
                "nos dias e numa caixa com o período; ele marca o dia inteiro, mesmo com um horário escolhido. Trocar o período tira o dia escolhido."
            ),
            de_onde=(
                "Do GitHub: os pedidos que entraram na main da Maria no período e a rotina de deploy da produção de cada um. O erro em produção "
                "vem dos logs da Maria, pelos blocos de recusa da credencial, e só nos últimos 30 dias: com um período mais antigo, o quadro avisa."
            ),
            por_dentro=(
                "real.publicacoes_da_maria(mês) para cada mês que o período toca, recortado nos dias dele; pagina pulls fechados na main pela "
                "atualização e para antes do mês; execuções de deploy-prod.yml desde o dia 1. incidentes_de_credencial só da produção. "
                "NA_LISTA = 5. Com mais de 31 dias, só os marcos do gráfico têm número."
            ),
        ),
        Quadro(
            nome="Abertos, ainda fora da develop",
            mostra="Os pedidos abertos para a develop, do mais antigo ao mais novo: há quantos dias, o título, o número e quando foi aberto.",
            como_ler="Acima de 14 dias, o pedido fica em vermelho: parado, pede uma decisão. Sem nenhum aberto, o quadro diz isso.",
            de_onde="Do GitHub: os pedidos abertos no repositório da Maria com destino à develop.",
            por_dentro="direita(): v.abertos filtrados por ramo develop; PARADO = timedelta(days=14).",
        ),
        Quadro(
            nome="Como as branches funcionam",
            mostra="Os três passos de toda mudança: develop, staging (a QA) e main (a produção), sempre por pedido, e quem faz cada um.",
            como_ler="É o caminho combinado em 06/11: ninguém escreve direto na staging nem na main, e o merge na main é do Ícaro.",
            de_onde="Texto fixo da tela, do desenho de 04/12.",
            por_dentro="BRANCHES em pages/versoes.py; decisão de 06/11 na issue #427 (develop, staging e main, promoção só por pull request).",
        ),
        Quadro(
            nome="Mesma tela, quando o repositório for ligado",
            mostra="As outras aplicações que ganham esta tela quando o repositório delas for ligado ao Visor.",
            como_ler="É só uma lista: as aplicações ainda não aparecem aqui.",
        ),
    ),
    tarefas=(
        Tarefa(
            titulo="Saber se uma correção já está em produção",
            passos=(
                "Abra Versões e publicações, na visão Técnica do menu.",
                "Procure o título ou o número do pedido na lista Publicações em produção; troque o período no calendário, no alto, se precisar.",
                "Se não estiver lá, veja em Abertos, ainda fora da develop, ou a seta em Onde está cada versão.",
            ),
        ),
        Tarefa(
            titulo="Ver o que foi publicado num dia",
            passos=(
                "No gráfico de Publicações em produção, clique na coluna do dia.",
                "A lista mostra só aquele dia, e o dia aparece no Filtro das publicações, com um x.",
                "Para voltar ao período, clique de novo na mesma coluna ou no x do filtro.",
            ),
        ),
        Tarefa(
            titulo="Ver as publicações de uma tarde",
            passos=(
                "No alto, escolha o período no calendário: um atalho, como 7 dias, ou o primeiro e o último dia.",
                "Na régua de horas, escolha Tarde ou arraste das 12h às 18h.",
                "O gráfico e a lista mostram só as publicações dessa faixa; Limpar volta ao mês corrente e ao dia todo.",
            ),
        ),
        Tarefa(
            titulo="Achar pedidos parados",
            passos=(
                "Olhe o quadro Abertos, ainda fora da develop.",
                "Os pedidos em vermelho estão abertos há mais de 14 dias.",
                "Leve o pedido para a próxima conversa da equipe: fechar, terminar ou decidir quem cuida.",
            ),
        ),
    ),
    perguntas=(
        Pergunta(
            pergunta="O que são develop, staging e main?",
            resposta=(
                "São as três versões do código da Maria, como três degraus. A develop é onde a equipe junta as mudanças. "
                "A staging é a versão de teste. A main é a produção, a que atende quem procura a Defensoria. "
                "Toda mudança sobe um degrau de cada vez."
            ),
        ),
        Pergunta(
            pergunta="Publicação em produção quer dizer que já está no ar?",
            resposta=(
                "Quer dizer que o pedido entrou na main. O selo deu certo diz que a rotina de deploy da produção terminou bem; falhou diz "
                "que ela não terminou, e a versão nova pode não estar no ar."
            ),
        ),
        Pergunta(
            pergunta="Esperando para ir à QA está com número. É problema?",
            resposta=(
                "Não necessariamente. Quer dizer que há mudanças prontas na develop que ainda não subiram para o teste. "
                "Vira atenção se o número fica alto por muitos dias."
            ),
        ),
        Pergunta(
            pergunta="Por que o número de mudanças esperando não bate com o número de pedidos?",
            resposta="Os cartões e as setas contam cada registro de mudança no código, e um pedido pode ter vários.",
        ),
        Pergunta(
            pergunta="O que é o erro em produção no gráfico?",
            resposta=(
                "São os dias em que o Verde recusou a credencial da Maria na produção, e as conversas que precisavam dele não andaram. "
                "Não quer dizer que uma publicação causou o erro."
            ),
        ),
        Pergunta(
            pergunta="Quem pode mandar uma mudança para a produção?",
            resposta="Pela regra combinada, a mudança chega à produção por pedido, depois do teste de ponta a ponta na staging, com o merge do Ícaro.",
        ),
    ),
    termos=(
        "develop",
        "staging",
        "main",
        "ramo",
        "commit",
        "merge",
        "pull_request",
        "publicacao",
        "ci",
        "qa",
        "teste_de_ponta_a_ponta",
        "producao",
        "release",
        "ambiente",
        "repositorio",
        "github_actions",
        "incidente_do_verde",
        "leitura",
    ),
    cuidados=(
        "A tela é só da Maria: as outras aplicações aparecem como uma lista no fim, até o repositório delas ser ligado.",
        "Os números esperando contam registros de mudança no código, não pedidos.",
        "Selo em cinza quer dizer que a rotina daquele commit não foi encontrada, não que algo deu errado.",
        "Quando o GitHub não responde, os quadros avisam que não deu para ler agora; não há número estimado.",
        "O erro em produção só aparece nos 30 dias que os logs guardam.",
        "A tela continua abrindo no mês corrente; o período e o horário só mudam as publicações em produção, não os cartões nem as versões.",
    ),
    codigo=(
        "src/painel/pages/versoes.py (ler, _cartoes, _trilha, publicacoes, direita, Escolha). Leituras: fonte.versoes(), "
        "fonte.publicacoes_da_maria(mês) para os meses do período, o corrente e o anterior (cada mês lido uma vez), e "
        "fonte.incidentes_de_credencial(); API do GitHub em dgd-dprj/maria-langgraph-pp, com cache em disco. O período vem do "
        "calendário (componentes/intervalo.py) e o horário da régua (componentes/regua.py)."
    ),
    apelidos=("publicações", "versões da Maria", "pedidos abertos", "promoção para produção", "versões dos fluxos", "publicações por horário"),
)

# ── Acessos e mudanças ───────────────────────────────────────────────────────

ACESSOS = Tela(
    chave="/acessos",
    nome="Acessos e mudanças",
    onde_fica="No menu, na visão Técnica, o item Acessos e mudanças. No celular, o menu abre pelo botão Menu.",
    em_uma_frase="Mostra quem entrou no Visor, quem tentou e não conseguiu, o que mudou nas aplicações no período e como o próprio Visor está.",
    para_quem=(
        "Para a administração do Visor, que libera quem é da equipe e acompanha as mudanças de permissão e de segredo. "
        "Quem não é da administração vê a tela sem as pessoas e sem os emails."
    ),
    quando_usar=(
        "Quando alguém disser que não consegue entrar, quando quiser saber quem mudou uma permissão ou um segredo, "
        "ou para conferir se o Visor está no ar, publicado e dentro do orçamento."
    ),
    quadros=(
        Quadro(
            nome="PERÍODO E HORÁRIO",
            mostra=(
                "No alto da tela, o calendário de dois meses e a régua de horas, os mesmos das outras telas. A tela abre no mês corrente, "
                "como abria com o calendário do mês."
            ),
            como_ler=(
                "O período vale para as recusas, as publicações e o que mudou. O horário vale para o que tem hora: das 14h às 16h mostra "
                "as publicações, as mudanças e as recusas com email dessa faixa, em qualquer dia do período. As barras da régua contam as "
                "mudanças (e, para a administração, as recusas) de cada hora. Quem entrou hoje, quem tem acesso, Como o Visor está, Quem "
                "entrou e os papéis são o estado de agora e não seguem o período; a tela diz isso quando há filtro."
            ),
            de_onde="Das mesmas leituras da tela: as mudanças são lidas mês a mês, para cada mês que o período toca.",
            por_dentro=(
                "pages/acessos.py, ler(), juntar() e por_hora(); componentes/intervalo e componentes/regua. O endereço guarda ?periodo=, "
                "?de=&ate=, ?mes= (também os links antigos) e ?horas=14-16."
            ),
        ),
        Quadro(
            nome="Cartões: Entraram hoje, Com acesso, Tentativas recusadas no período e Publicações em produção no período",
            mostra=(
                "Quatro números: quem entrou hoje, quantos emails estão na lista de acesso, quantas entradas foram recusadas "
                "no período e quantas publicações a Maria teve na produção no período."
            ),
            como_ler=(
                "Recusas que crescem de repente pedem atenção: pode ser alguém da equipe fora da lista ou alguém de fora tentando. "
                "Um número em cinza quer dizer que a leitura não respondeu. As recusas são contadas por dia: com o horário escolhido, "
                "o cartão diz que é o dia todo."
            ),
            de_onde=(
                "Entraram hoje e as recusas vêm do log do próprio Visor; Com acesso, da lista de acesso no Parameter Store; "
                "as publicações, dos pedidos de mudança que entraram na main da Maria, no GitHub."
            ),
            por_dentro=(
                "Para a administração, Entraram hoje conta emails diferentes nas linhas visor_quem de hoje; para os outros, as entradas aceitas "
                "na linha anônima visor_acesso. As recusas somam entrada_recusada e sessao_expirada. Com acesso só conta: os emails não saem da leitura. "
                "As publicações são os pedidos que entraram na main da Maria, os mesmos de O que mudou."
            ),
        ),
        Quadro(
            nome="Filtro da tela",
            mostra=(
                "A faixa com o período, o horário, o papel e a aplicação escolhidos, cada um com um x para tirar, o botão Limpar e "
                "Copiar link. No mês corrente, o período aparece sem x."
            ),
            como_ler=(
                "Sem nada escolhido, a tela mostra o mês corrente, o dia todo. O papel vale para Quem entrou; a aplicação, para O que mudou. "
                "Limpar volta ao mês corrente e ao dia todo. Copiar link manda a mesma vista para alguém."
            ),
        ),
        Quadro(
            nome="Como o Visor está",
            mostra=(
                "Oito quadros sobre o próprio Visor: a máquina, a última publicação, as leituras com falha nas últimas 24 horas, "
                "as telas abertas hoje, o custo do Visor no mês, o vencimento do token do GitHub, o Cost Explorer e o login."
            ),
            como_ler=(
                "Ponto verde é o normal. Fundo amarelo pede atenção: máquina fora do ar, publicação que falhou, leituras com falha, "
                "custo perto do orçamento ou token perto de vencer. Cinza é leitura que não respondeu."
            ),
            de_onde=(
                "A máquina vem do EC2; as publicações e o token, do GitHub; as falhas e as telas, do log do Visor; o custo, do orçamento "
                "visor-maria no AWS Budgets; o gasto com o Cost Explorer, da própria fatura."
            ),
            por_dentro=(
                "real.maquina_do_visor (DescribeInstances pela etiqueta Name), real.publicacoes_do_visor (execuções de publicar.yml e o cabeçalho "
                "github-authentication-token-expiration), real.leituras_com_falha (linhas leitura recusada, falhou, sem credencial e com resposta "
                "inesperada) e real.orcamento_do_visor (DescribeBudget). O horário da máquina vem de fontes.HORA_DE_LIGAR e HORA_DE_DESLIGAR, "
                "iguais aos de infra/painel/escala.tf."
            ),
        ),
        Quadro(
            nome="Quem entrou e onde foi",
            mostra="Para a administração: cada pessoa que entrou, o papel dela, as telas que abriu e a última vez, nos últimos 30 dias.",
            como_ler=(
                "Clicar no papel filtra a tabela. Ela não segue o período nem o horário: o log junta as vezes de cada pessoa nos 30 dias. "
                "Quem não é da administração vê no lugar um aviso de que essa parte é só da administração."
            ),
            de_onde="Do log do Visor, na linha que guarda o email, gravada a cada entrada e a cada tela aberta desde 04/12.",
            por_dentro=(
                "login.registrar_quem e app.registrar_a_tela gravam visor_quem evento detalhe papel email; real.acessos_com_quem agrupa por email, "
                "papel, evento e tela. O papel é o de conector_ia.papel_na_tela: administração, Técnica ou Gestão."
            ),
        ),
        Quadro(
            nome="Papéis",
            mostra="Os três papéis, Gestão, Técnica e Administração, com o que cada um muda hoje no Visor.",
            como_ler="Clicar num papel filtra Quem entrou. O papel vem de listas no Parameter Store, não do login do Google.",
        ),
        Quadro(
            nome="O que mudou, em todas as aplicações",
            mostra=(
                "As 8 mudanças mais recentes do período e do horário escolhidos: quando, a aplicação, o que mudou, quem fez e onde ficou "
                "registrado. Em cima, o total do período e quem fez."
            ),
            como_ler=(
                "Mudança de permissão ou de segredo que ninguém da equipe reconhece pede atenção. A tela nunca mostra o valor de um segredo. "
                "Clicar na aplicação filtra a tabela."
            ),
            de_onde=(
                "Dos pedidos de mudança que entraram na main da Maria e do Visor (GitHub) e das mudanças de permissão, segredo, parâmetro e login "
                "na conta da AWS (CloudTrail). As renovações feitas pelas rotinas aparecem com Onde igual a GitHub Actions."
            ),
            por_dentro=(
                "real.pedidos_do_mes e real.mudancas_na_conta, uma vez para cada mês que o período toca, juntas e recortadas pelos dias "
                "(acessos.juntar). O CloudTrail é lido por LookupEvents, uma chamada por tipo "
                "de evento (fontes.MUDANCAS_NO_CLOUDTRAIL), em us-east-1 e sa-east-1, só as que deram certo. Quem fez é o primeiro nome; o email "
                "do usuário do IAM nunca sai da leitura. O CloudTrail guarda 90 dias."
            ),
        ),
        Quadro(
            nome="Entradas recusadas",
            mostra=(
                "A contagem do período por motivo: fora da lista, email sem confirmação no Google e sessão expirada. "
                "Para a administração, também a tabela com o email inteiro, o dia, a hora e o motivo, no período e no horário."
            ),
            como_ler=(
                "Fora da lista com email da equipe é alguém para incluir na lista de acesso. Sessão expirada é normal: o login vale 8 horas. "
                "A contagem por motivo é do dia todo, mesmo com o horário escolhido. O log do Visor guarda 30 dias: num período mais antigo, "
                "a tela avisa que as recusas de antes não aparecem."
            ),
            de_onde="Do log do Visor: a contagem pela linha sem identificação, e os emails pela linha que só a administração lê.",
        ),
    ),
    tarefas=(
        Tarefa(
            "Ver só as mudanças do Visor",
            ("Em O que mudou, clique em Visor na coluna Aplicação.", "Para voltar, clique de novo em Visor, no x do filtro ou em Limpar."),
        ),
        Tarefa(
            "Ver as mudanças de outro mês",
            (
                "No alto, abra o calendário e clique em Mês passado, ou no primeiro e no último dia do mês.",
                "O filtro da aplicação sai ao trocar o período. Para voltar ao mês corrente, clique no x do período ou em Limpar.",
            ),
        ),
        Tarefa(
            "Ver o que mudou numa tarde",
            (
                "No alto, escolha os dias no calendário.",
                "Na régua de horas, escolha Tarde ou arraste das 12h às 18h.",
                "O que mudou, as publicações e a tabela das recusas mostram só essa faixa.",
            ),
        ),
        Tarefa(
            "Liberar alguém que foi recusado",
            (
                "Em Entradas recusadas, confira o email e o motivo fora da lista.",
                "Peça ao Ícaro, ou a quem cuida da lista, para incluir o email na lista de acesso do Visor, no Parameter Store.",
            ),
        ),
    ),
    perguntas=(
        Pergunta(
            "Por que não vejo quem entrou?",
            "Essa parte é só da administração. Se a lista da administração ainda não existe, a tela avisa que falta o apply do Ícaro.",
        ),
        Pergunta(
            "A tela mostra a senha ou o valor de um segredo?",
            "Não. Ela mostra só o nome do que mudou e quem mudou. O CloudTrail não guarda o valor, e o Visor não lê.",
        ),
        Pergunta(
            "Por que alguém aparece com sessão expirada?",
            "O login do Visor vale 8 horas contadas da entrada. Depois disso a pessoa entra de novo, e a tela conta isso como sessão expirada.",
        ),
        Pergunta(
            "Por que um período antigo mostra poucas mudanças da conta?",
            "O CloudTrail guarda só os últimos 90 dias. Mudanças de antes disso não aparecem; os pedidos do GitHub continuam aparecendo.",
        ),
    ),
    termos=("cloudtrail", "papel", "github_actions", "orcamento", "cost_explorer", "segredo", "pull_request", "parameter_store", "cinza_sem_leitura"),
    cuidados=(
        "Quem entrou e as telas de cada pessoa só existem a partir de 04/12: antes disso o log não guardava quem foi.",
        "Sem a lista da administração, ninguém vê as pessoas nem os emails, só as contagens.",
        "A coluna Quem fez mostra o primeiro nome tirado do usuário da AWS ou do GitHub; um nome que o Visor não conhece aparece como está lá.",
        "Ligar e desligar uma ferramenta do conector de IA aparece como mudança feita pelo Visor, sem dizer quem clicou.",
        "Desde 11/12, os cartões das recusas e das publicações e a tabela das recusas seguem o período, que abre no mês corrente: "
        "antes eles mostravam sempre os últimos 7 dias. Para ver a semana, escolha 7 dias no calendário.",
    ),
    codigo=(
        "src/painel/pages/acessos.py (ler, juntar, quem_ve, monitor, mudancas, pessoas, recusas_por_motivo, por_hora). Leituras: fonte.acessos, "
        "acessos_com_quem, pessoas_com_acesso, pedidos_do_mes e mudancas_na_conta (um por mês do período), maquina_do_visor, publicacoes_do_visor, "
        "leituras_com_falha, orcamento_do_visor e custos_da_conta. A lista da administração é conector_ia.lista_da_administracao "
        "(/visor-maria/emails-administracao); a permissão de ler o CloudTrail e o EC2 está em infra/painel/governanca.tf."
    ),
    apelidos=("governança", "acessos", "mudanças", "quem entrou", "auditoria"),
)

# ── Histórico de publicações ─────────────────────────────────────────────────

HISTORICO_DE_PUBLICACOES = Tela(
    chave="/versoes/historico",
    nome="Histórico de publicações",
    onde_fica="No menu da Técnica, logo abaixo de Versões e publicações; ou pelo botão Histórico completo, em Versões e publicações, ao lado do título Publicações em produção.",
    em_uma_frase="Mostra todas as publicações da Maria em produção, mês a mês, com quem publicou, se deu certo e os dias com erro em produção.",
    para_quem="Para a equipe técnica e para quem precisa saber quando uma mudança chegou à produção, num mês que já passou.",
    quando_usar="Quando a publicação procurada é mais antiga que as 5 da tela de Versões, ou para ver um mês inteiro com os erros em produção.",
    quadros=(
        Quadro(
            nome="PERÍODO E HORÁRIO",
            mostra=("No alto da tela, o calendário de dois meses e a régua de horas, os mesmos das outras telas. A tela abre no mês corrente, como antes."),
            como_ler=(
                "O período e o horário filtram o calendário e a tabela: das 14h às 16h mostra as publicações feitas nessa faixa, em qualquer "
                "dia do período, e os erros em produção que estavam acontecendo nela. As barras da régua contam as publicações de cada hora. "
                "O filtro das publicações mostra o que está escolhido, com x para tirar e Limpar; Copiar link manda a mesma vista."
            ),
            de_onde="Das mesmas publicações e dos mesmos erros: filtrar não faz consulta nova, só lê os meses que o período toca.",
            por_dentro=(
                "pages/historico_publicacoes.py, publicacoes(), na_faixa() e por_hora(); o endereço guarda ?periodo=, ?de=&ate=, ?mes= e "
                "?horas=, e os links antigos com ?mes= abrem aquele mês."
            ),
        ),
        Quadro(
            nome="Meses",
            mostra="Os quatro últimos meses em cartões, com quantas publicações houve, quantas falharam e quantos dias tiveram erro em produção.",
            como_ler=(
                "Clicar num mês põe aquele mês no período do alto. O mês escolhido fica em verde. Os cartões contam sempre o mês inteiro, "
                "o dia todo: o período e o horário não mudam os cartões."
            ),
            de_onde="Do GitHub: os pedidos que entraram na main da Maria em cada mês e a rotina de deploy da produção de cada um.",
            por_dentro=(
                "historico_publicacoes.ler(): publicacoes_da_maria(mês) para os 4 meses e os meses que o período toca, cada um uma vez; o mês "
                "que já passou fica guardado sem prazo."
            ),
        ),
        Quadro(
            nome="Calendário do período",
            mostra=(
                "Os dias do período, de segunda a domingo, mês a mês, cada um com as publicações que deram certo, em verde, e os erros, em "
                "vermelho. Com o horário escolhido, conta só o que houve nas horas dele."
            ),
            como_ler=(
                "Erro é uma publicação que falhou ou um dia com erro em produção (o Verde recusando a credencial). "
                "Clicar num dia mostra só ele na tabela; clicar de novo volta ao período."
            ),
            de_onde="Das mesmas publicações do mês e dos blocos de recusa da credencial nos logs da Maria, só da produção.",
        ),
        Quadro(
            nome="Publicações do período",
            mostra="A tabela: dia, hora, pedido, o que mudou, quem publicou e o resultado. Os erros em produção entram como linha sem pedido.",
            como_ler="Os botões Todas, Deram certo e Com erro filtram a tabela. O pé escreve, com setas, de onde vêm os dados.",
            de_onde="Do GitHub e dos logs da Maria. A hora é a de Brasília.",
            por_dentro="linhas(): PublicacaoNoMes do período e Incidente da produção, um por bloco de recusa; Escolha guarda o dia e o resultado.",
        ),
    ),
    tarefas=(
        Tarefa(
            "Achar quando uma mudança foi publicada",
            ("Escolha o mês num dos cartões, ou o período no calendário do alto.", "Procure o título ou o número do pedido na tabela."),
        ),
        Tarefa("Ver só o que deu errado", ("Clique em Com erro, acima da tabela.", "Para voltar, clique em Todas.")),
        Tarefa(
            "Ver as publicações feitas à tarde",
            ("No alto, escolha o período no calendário.", "Na régua de horas, escolha Tarde ou arraste das 12h às 18h.", "Para voltar, clique em Limpar."),
        ),
    ),
    perguntas=(
        Pergunta("O que é erro em produção?", "É um período em que o Verde recusou a credencial da Maria na produção. Não veio de uma publicação."),
        Pergunta("Por que um mês antigo não mostra erro em produção?", "Os erros vêm dos logs da Maria, que guardam só 30 dias."),
        Pergunta(
            "O resultado diz sem o deploy lido. O que é?",
            "O pedido entrou na main, mas o Visor não achou a rotina de deploy daquele commit. Não quer dizer que falhou.",
        ),
    ),
    termos=("publicacao", "pull_request", "main", "producao", "github_actions", "incidente_do_verde", "cinza_sem_leitura"),
    cuidados=(
        "A tela é só da Maria.",
        "Os erros em produção só aparecem nos 30 dias que os logs guardam; com um período mais antigo, a tabela avisa.",
        "A tela abre no mês corrente, como antes de 11/12; os cartões dos meses não seguem o período nem o horário.",
        "Quando o GitHub não responde ou limita os pedidos da hora, a tabela diz isso e quando a leitura volta.",
    ),
    codigo=(
        "src/painel/pages/historico_publicacoes.py (ler, publicacoes, linhas, incidentes, na_faixa, por_hora, _calendario, _tabela, _filtro, "
        "Escolha, atualizar, tirar). Leituras: fonte.publicacoes_da_maria(mês), um por mês do período, e fonte.incidentes_de_credencial()."
    ),
    apelidos=("histórico completo", "histórico das publicações", "publicações antigas"),
)

# ── Conversas ────────────────────────────────────────────────────────────────

CONVERSAS = Tela(
    chave="/conversas",
    nome="Conversas",
    onde_fica="No menu da Técnica, o último item, Conversas.",
    em_uma_frase="Mostra a conversa inteira de um atendimento do release, mensagem a mensagem, com quem escreveu e o tom que a Maria leu.",
    para_quem="Só para a administração: o texto é dado sensível, inclusive de vítimas de violência. Quem não está na lista vê só o aviso.",
    quando_usar="Para entender um caso antes de assumir no atendimento humano, conferir um teste no release ou ver como a Maria leu o tom.",
    quadros=(
        Quadro(
            nome="PERÍODO E HORÁRIO",
            mostra=(
                "No alto da tela, o calendário de dois meses e a régua de horas, os mesmos das outras telas. A lista abre nos últimos 30 dias, "
                "que é tudo o que os logs guardam."
            ),
            como_ler=(
                "O período e o horário filtram a lista pela última linha de cada conversa: das 14h às 16h mostra as conversas que terminaram "
                "nessa faixa, em qualquer dia do período. As barras da régua contam as conversas de cada hora. O filtro da lista mostra o que "
                "está escolhido, com x para tirar e Limpar; Copiar link manda a mesma vista para alguém da administração."
            ),
            de_onde="Da mesma lista das conversas: filtrar não faz consulta nova.",
            por_dentro="dados/conversas.py, no_periodo() e por_hora(); o endereço guarda ?periodo=, ?de=&ate=, ?mes= e ?horas=.",
        ),
        Quadro(
            nome="Conversas recentes",
            mostra=("As conversas do release ou da produção no período, separadas por dia (Hoje, Ontem, a data): a hora, quanto durou, o fluxo e o chatId."),
            como_ler=(
                "Clicar numa conversa abre ao lado. Os botões do alto escolhem o ambiente e filtram por fluxo, com quantas conversas cada um tem; "
                "clicar de novo volta a Todos. O campo abre pelo chatId colado. A lista não tem texto."
            ),
            de_onde="Dos logs do release: as linhas que têm chatId, juntas por conversa.",
            por_dentro="dados/conversas.py, ler_conversas_recentes(): Logs Insights no grupo do release, stats por chatId, as 30 mais recentes; 1 minuto na memória.",
        ),
        Quadro(
            nome="Conversa",
            mostra=(
                "No alto, quando começou, quanto durou, quantas rodadas, quantas mensagens de cada um e os fluxos por onde passou. Embaixo, as "
                "mensagens em dois modos: Conversa, em balões separados por rodada (a pessoa atendida em branco, à esquerda; a Maria em verde e "
                "o atendimento humano em dourado, à direita), Tabela, uma linha por mensagem, ou Linha do tempo, o caso passo a passo. "
                "Nas fichas do alto, o código do caso: cinco letras e números para citar a conversa sem o chatId."
            ),
            como_ler=(
                "Cada mensagem da pessoa mostra o tom gravado pela Maria e, se rodou, o do classificador: a emoção, o tom de 1 a 5 e, em "
                "vermelho, o risco agora (no prompt v4; nos rótulos antigos, o relato de violência). Texto indisponível quer dizer que o texto expirou ou não foi gravado. Fechar conversa volta à lista."
            ),
            de_onde="Da API do release, que devolve a conversa que a Maria gravou. O texto é lido na hora e não fica no Visor.",
            por_dentro=(
                "dados/conversas.py, fora do cache em disco: GET /conversas/:chatId com a chave do segredo visor-maria/api-do-release. "
                "Cada abertura grava visor_quem evento=conversa_aberta com o email e o chatId; trocar de modo não grava de novo."
            ),
        ),
        Quadro(
            nome="Linha do tempo do caso",
            mostra=(
                "O caso passo a passo, com hora, minuto e segundo: a triagem que achou o fluxo, a entrada no fluxo, a conversa (perguntas e "
                "respostas seguidas juntas num trecho), as consultas ao Verde, os avisos (como o RG que parecia CPF), os erros, o "
                "encaminhamento ao atendimento humano com o motivo e o fim. Com mais de um assunto, cada assunto tem o seu trecho."
            ),
            como_ler=(
                "O ponto verde é entrada e fluxo; o dourado claro, a conversa; o dourado, o Verde; o laranja, aviso; o vermelho, erro (inclusive "
                "o Verde que passou do prazo); o contorno verde, o encaminhamento. Num dia diferente do primeiro, a hora vem com a data. Na "
                "produção, que não grava o texto, a linha do tempo aparece direto."
            ),
            de_onde="Dos logs da Maria no release ou na produção, só os eventos, sem texto, na janela da conversa (com 5 minutos de folga).",
            por_dentro=(
                "dados/conversas.py, ler_linha_do_tempo() e passos_das_linhas(): Logs Insights com o chatId da conversa e dos próximos "
                "assuntos, linhas com evento ou com level 50 ou mais; 1 minuto na memória. O código do caso é codigo_do_caso(): HMAC com a "
                "chave do segredo da API do release, então não volta ao chatId."
            ),
        ),
        Quadro(
            nome="Classificador de tom",
            mostra=(
                "O classificador da Maria (o mesmo prompt, modelo e cuidados da gravação) rodado ali mesmo, sob pedido, nas mensagens da pessoa "
                "atendida: quantas leu, as emoções, o tom e o risco agora que achou, quantas bateram com o tom gravado, os tokens e o tempo."
            ),
            como_ler=(
                "Embaixo de cada mensagem, o rótulo do classificador, com tracejado, e a saída crua do modelo (por exemplo medo 2 0: medo, "
                "tom 2 e sem risco agora). Serve para ver como ele se comporta, inclusive onde erra: num teste de 07/12, com o prompt "
                "antigo, um irmão preso com medo saiu como relato de violência; no v4, o risco é ameaça ou agressão agora, ou prisão nas últimas horas."
            ),
            de_onde="Do Bedrock em São Paulo, o modelo qwen.qwen3-32b-v1:0, uma mensagem por vez, sem email e sem números longos.",
            por_dentro=(
                "dados/classificador.py: cópia do prompt v4 de src/maria/ia/sentimento.py (maria-langgraph-pp #691). Até 40 mensagens, 4 ao "
                "mesmo tempo. Algumas centenas de tokens por mensagem. Nada é gravado; o log guarda evento=conversa_classificada com o email e o chatId."
            ),
        ),
    ),
    tarefas=(
        Tarefa("Ler uma conversa", ("Clique na conversa, na lista da esquerda.", "Troque entre Conversa e Tabela, acima das mensagens.")),
        Tarefa("Abrir uma conversa que não está na lista", ("Cole o chatId no campo do alto.", "Clique em Abrir.")),
        Tarefa(
            "Ver como o classificador leria a conversa",
            ("Abra a conversa.", "Clique em Rodar o classificador.", "Compare o rótulo de cada mensagem com o gravado e com o que você leria."),
        ),
        Tarefa("Fechar a conversa", ("Clique em Fechar conversa, no alto da conversa.",)),
        Tarefa(
            "Ver as conversas de uma tarde",
            ("No alto, escolha o dia no calendário.", "Na régua de horas, escolha Tarde ou arraste das 12h às 18h.", "A lista mostra só essas conversas."),
        ),
        Tarefa(
            "Ver um caso passo a passo",
            ("Abra a conversa.", "Clique em Linha do tempo, acima das mensagens.", "Leia de cima para baixo: cada linha é um passo, com a hora exata."),
        ),
        Tarefa("Citar uma conversa sem o chatId", ("Abra a conversa.", "Use o código do caso, nas fichas do alto, numa reunião ou numa issue.")),
    ),
    perguntas=(
        Pergunta("Por que só o release?", "A produção não grava a conversa até as decisões de proteção de dados da gravação na Maria (#649)."),
        Pergunta(
            "Por que uma conversa abre sem mensagens?", "A Maria grava as conversas do release desde 04/12. As anteriores só existem nos logs, sem o texto."
        ),
        Pergunta(
            "Por que não há tom gravado?",
            "A Maria só grava o tom com a classificação ligada (CLASSIFICAR_TOM), e no release ela ainda está desligada. O botão roda o mesmo classificador ali.",
        ),
        Pergunta("Rodar o classificador custa?", "Pouco: algumas centenas de tokens por mensagem no Bedrock, menos de US$ 0,001 por mensagem."),
        Pergunta(
            "Quem vê que eu abri uma conversa?", "A administração, pelo log do Visor: cada abertura e cada vez que o classificador roda ficam registradas."
        ),
        Pergunta("A mensagem do atendimento humano aparece?", "Quando a Maria passar a gravar. Hoje ela grava a pessoa atendida e a Maria."),
        Pergunta(
            "O código do caso identifica a pessoa?",
            "Não sozinho: sem a chave do segredo, não dá para voltar ao chatId nem gerar o código de um telefone. Só a administração vê o código ao lado do chatId.",
        ),
        Pergunta(
            "Por que a linha do tempo junta as perguntas e respostas?",
            "Para não repetir cada mensagem: o trecho diz quantas perguntas e respostas teve e de que hora a que hora. As mensagens estão nos modos Conversa e Tabela.",
        ),
    ),
    termos=("conversa", "release", "atendimento_humano", "tom_da_ia", "modelo_de_ia", "bedrock", "log", "segredo", "papel"),
    cuidados=(
        "O texto é dado sensível: não copie conversas para issue, pedido, chat ou documento.",
        "O classificador manda o texto ao modelo sem email e sem números longos, mas com os nomes, como a Maria faz.",
        "Sem a lista da administração no Parameter Store, ninguém com login vê a tela.",
        "Sem o segredo da API do release, a lista aparece e a conversa diz o que falta; o código do caso também não aparece.",
        "A lista abre nos últimos 30 dias, como antes de 11/12; o período e o horário só filtram o que já está na lista.",
    ),
    codigo=(
        "src/painel/pages/conversas.py (quem_ve, abrir, rodar_o_classificador, _lista, no_periodo, _filtro, _conversa, _baloes, _tabela, "
        "_trilho, agir, mostrar, atualizar_a_lista, tirar), src/painel/dados/conversas.py (LeitorDeConversas, ler_conversa, "
        "ler_historico_de_conversas, ler_linha_do_tempo, passos_das_linhas, codigo_do_caso) e src/painel/dados/classificador.py."
    ),
    apelidos=("chat", "histórico da conversa", "mensagens", "tom", "sentimento", "linha do tempo do caso", "código do caso"),
)

# ── Análise do tom ───────────────────────────────────────────────────────────

ANALISE_DO_TOM = Tela(
    chave="/conversas/tom",
    nome="Análise do tom",
    onde_fica="Em Conversas, o botão Análise do tom, ao lado do selo da administração. A volta é o link Conversas, no alto.",
    em_uma_frase="Mostra como o classificador de tom da Maria está respondendo: nas conversas do release, em gráficos, e num chat de teste.",
    para_quem="Só para a administração, como Conversas.",
    quando_usar=(
        "Para entender a análise de sentimento enquanto ela não está completa: o que ela diz das conversas reais, onde erra e como "
        "reage a frases escritas de propósito."
    ),
    quadros=(
        Quadro(
            nome="PERÍODO E HORÁRIO",
            mostra=(
                "No alto da tela, o calendário de dois meses e a régua de horas, os mesmos das outras telas. A tela abre nos últimos 7 dias; "
                "os logs guardam 30."
            ),
            como_ler=(
                "O período e o horário escolhem as conversas da rodada pela última linha de cada uma: das 14h às 16h pega as conversas que "
                "terminaram nessa faixa, em qualquer dia do período. As barras da régua contam as conversas do release de cada hora. O filtro "
                "da rodada mostra o que está escolhido, com x para tirar e Limpar; Copiar link manda a mesma vista para alguém da administração."
            ),
            de_onde="Da mesma lista das conversas de Conversas: filtrar não faz consulta nova.",
            por_dentro=(
                "pages/analise_do_tom.py, conversas_do_periodo() e _filtro(); dados/conversas.py, no_periodo() e por_hora(). O endereço guarda "
                "?periodo=, ?de=&ate=, ?mes= e ?horas=."
            ),
        ),
        Quadro(
            nome="O que a Maria já fez",
            mostra=(
                "Quantas mensagens lidas têm tom gravado pela Maria e quantas vezes o classificador dela falhou ou respondeu fora do formato, "
                "no período e no horário escolhidos."
            ),
            como_ler="Sem tom gravado, a classificação da Maria está desligada no release (CLASSIFICAR_TOM); a tela avisa.",
            de_onde="Da API do release (o tom gravado em cada mensagem) e dos logs do release (as falhas).",
            por_dentro=(
                "dados/conversas.py, ler_eventos_do_tom(início, fim, faixa): eventos sentimento_nao_classificou e sentimento_saida_invalida; "
                "a contagem de cada período fica 1 minuto na memória."
            ),
        ),
        Quadro(
            nome="Rodar nas conversas do release",
            mostra=(
                "O classificador passa por cada conversa do release no período, até 30, das mais recentes, e a tela cresce enquanto ele lê: "
                "a barra de progresso, os números, o gráfico da emoção, o do risco agora, a tabela por fluxo e a tabela por conversa, com o "
                "rótulo de cada mensagem em ordem. O botão diz quantas conversas vai ler; a análise diz de que período foi a rodada."
            ),
            como_ler=(
                "Na tabela por conversa, cada rótulo é a resposta do modelo: a emoção (medo, culpa, tristeza, angústia, raiva, confusão, "
                "neutra, alívio ou alegria), o tom de 1 (muito mal) a 5 (muito bem) e o risco agora (0 ou 1). ? é saída fora do formato; x, "
                "sem resposta. A coluna Caso traz o código do caso, o mesmo das fichas de Conversas, para citar a conversa sem o chatId."
            ),
            de_onde="Da API do release (as conversas) e do Bedrock em São Paulo (o classificador). Nada é gravado; o resultado fica na aba.",
            por_dentro="pages/analise_do_tom.py: ler_uma() por conversa, 3 por volta de 2,5 s; o navegador guarda só os rótulos.",
        ),
        Quadro(
            nome="Chat de teste",
            mostra="Um chat para escrever frases inventadas, ou usar os exemplos, e ver o rótulo do classificador em cada uma, com os gráficos do teste.",
            como_ler="Cada envio é uma chamada ao classificador. Serve para achar onde ele erra, como a aflição lida como risco agora.",
            de_onde="Do Bedrock em São Paulo, o mesmo classificador da Maria.",
        ),
    ),
    tarefas=(
        Tarefa(
            "Ver como o classificador lê as conversas",
            ("No alto, escolha o período e, se quiser, o horário.", "Clique em Rodar.", "Acompanhe os gráficos e as tabelas crescendo."),
        ),
        Tarefa("Testar uma frase", ("Escreva a frase no chat de teste, ou clique num exemplo.", "Clique em Enviar e veja o rótulo.")),
        Tarefa("Parar a leitura", ("Clique em Parar. O que já foi lido continua na tela.",)),
    ),
    perguntas=(
        Pergunta("Quanto custa rodar?", "Cerca de 230 tokens por mensagem no Bedrock: centavos de dólar por mil mensagens."),
        Pergunta("O resultado fica guardado?", "Só na aba do navegador, até fechar a aba. O Visor não grava; o log guarda quem rodou e em qual conversa."),
        Pergunta("Por que é igual ao que a Maria faria?", "É o mesmo prompt, o mesmo modelo e os mesmos cuidados do classificador da Maria (#649)."),
        Pergunta(
            "Por que o período tem mais conversas do que a rodada lê?",
            "A rodada lê no máximo 30, das mais recentes, para o custo e o tempo ficarem pequenos. Para ler outras, escolha um período menor.",
        ),
        Pergunta(
            "Por que um período antigo aparece vazio?",
            "As conversas e as falhas vêm dos logs, que guardam 30 dias. O filtro da rodada avisa quando o período começa antes disso.",
        ),
    ),
    termos=("tom_da_ia", "modelo_de_ia", "bedrock", "release", "conversa", "log"),
    cuidados=(
        "No chat de teste, só texto inventado: ele vai ao modelo.",
        "A análise de sentimento ainda não está completa: os números servem para entender, não para decidir atendimento.",
    ),
    codigo=(
        "src/painel/pages/analise_do_tom.py (ler_uma, totais, por_fluxo, analise, chat_de_teste, grafico_de_barras, comecar_ou_parar, "
        "ler_a_proxima, simular, conversas_do_periodo, texto_do_botao, _filtro, tirar, atualizar_o_periodo) e src/painel/dados/classificador.py."
    ),
    apelidos=("análise de sentimento", "sentimento", "simulador", "chat de teste", "classificador", "rodada", "código do caso"),
)

# ── Todas as mudanças ────────────────────────────────────────────────────────

TODAS_AS_MUDANCAS = Tela(
    chave="/acessos/mudancas",
    nome="Todas as mudanças",
    onde_fica="Em Acessos e mudanças, o botão Todas as mudanças, ao lado do mês de O que mudou. A volta é o link Acessos e mudanças, no alto.",
    em_uma_frase="Mostra tudo o que mudou em cada aplicação no período, com quem fez e onde ficou registrado.",
    para_quem="Só para a administração, como diz o alto da tela.",
    quando_usar="Quando a mudança procurada não está entre as 8 mais recentes de Acessos e mudanças, ou para ver um mês inteiro ou alguns dias.",
    quadros=(
        Quadro(
            nome="PERÍODO E HORÁRIO",
            mostra=("No alto da tela, o calendário de dois meses e a régua de horas, os mesmos das outras telas. A tela abre no mês corrente, como antes."),
            como_ler=(
                "O período escolhe os dias da tabela, mesmo entre dois meses. O horário vale para todos os dias do período, pela hora de cada "
                "mudança (Brasília): das 14h às 16h mostra só o que mudou nessa faixa. As barras da régua contam as mudanças de cada hora. "
                "O filtro da tabela mostra o que está escolhido, com x para tirar e Limpar; Copiar link manda a mesma vista para alguém da "
                "administração."
            ),
            de_onde="Das mesmas fontes da tabela, lidas mês a mês: o período lê os meses que toca e fica com os dias dele.",
            por_dentro=(
                "pages/todas_as_mudancas.py, meses_do_periodo(), nas_horas() e por_hora(); o endereço guarda ?periodo=, ?de=&ate=, "
                "?mes= (o link antigo continua abrindo) e ?horas=."
            ),
        ),
        Quadro(
            nome="Meses",
            mostra="O mês anterior e o corrente, cada um com quantas mudanças houve e quem fez, no mês inteiro e no dia todo.",
            como_ler="Clicar num mês põe aquele mês no calendário do alto. O mês escolhido fica em verde.",
            de_onde="Do GitHub e do CloudTrail, como a tabela.",
        ),
        Quadro(
            nome="Mudanças do período",
            mostra="A tabela: dia, hora, aplicação, o que mudou, quem fez e onde ficou registrado (GitHub, CloudTrail ou GitHub Actions).",
            como_ler="Os botões de aplicação e de quem fez filtram a tabela. Nunca aparece o valor de segredo ou de parâmetro, só o nome.",
            de_onde="Dos pedidos que entraram na main no GitHub e das mudanças na conta da AWS pelo CloudTrail, que guarda 90 dias.",
            por_dentro=(
                "componentes/mudancas.py, mudancas_de(): fonte.pedidos_do_mes(mês) e fonte.mudancas_na_conta(mês) para cada mês do período; "
                "o mês que passou fica guardado."
            ),
        ),
    ),
    tarefas=(
        Tarefa("Achar quem mudou uma permissão", ("Escolha o período no calendário do alto.", "Clique em Conta ou na aplicação, e procure na tabela.")),
        Tarefa("Ver só o que uma pessoa mudou", ("Clique no nome dela, em Quem fez.", "Para voltar, clique em Todos.")),
        Tarefa(
            "Ver o que mudou numa noite",
            ("No alto, escolha os dias no calendário.", "Na régua de horas, escolha Noite ou arraste das 18h às 24h.", "A tabela mostra só essas mudanças."),
        ),
    ),
    perguntas=(
        Pergunta(
            "Por que um período antigo não mostra mudanças na conta?",
            "O CloudTrail guarda 90 dias, e a tela avisa. Os pedidos do GitHub continuam aparecendo.",
        ),
        Pergunta("Aparece a senha ou o token que mudou?", "Não. O CloudTrail não guarda o valor, e o Visor mostra só o nome do segredo ou do parâmetro."),
        Pergunta("O que quer dizer GitHub Actions em Onde?", "A mudança foi feita por uma rotina automática, como a renovação da credencial do Verde."),
    ),
    termos=("cloudtrail", "pull_request", "github_actions", "segredo", "parameter_store", "papel"),
    cuidados=(
        "Sem a lista da administração no Parameter Store, ninguém com login vê a tela.",
        "Os cartões dos meses contam o mês inteiro, no dia todo: o período e o horário filtram só a tabela.",
    ),
    codigo=(
        "src/painel/pages/todas_as_mudancas.py (ler, meses_do_periodo, filtradas, nas_horas, por_hora, pessoas, _cartoes, _tabela, _filtro, "
        "atualizar, tirar, Escolha) e src/painel/componentes/mudancas.py."
    ),
    apelidos=("todas as mudanças", "histórico de mudanças", "auditoria completa"),
)

# ── Novidades para revisar (18/12, issue #118) ───────────────────────────────

NOVIDADES_PARA_REVISAR = Tela(
    chave="/novidades-para-revisar",
    nome="Novidades para revisar",
    onde_fica="No menu, na visão Técnica, o item Novidades para revisar, com o número de rascunhos e revisadas esperando; também pelo botão Fila de revisão, no alto da tela Novidades do Visor. Os rascunhos aparecem ainda no sino e em Novidades do Visor, com a tag Revisar ou Publicar. Só a administração vê a tela.",
    em_uma_frase="A fila dos rascunhos de novidade que a IA escreve a partir dos PRs de feature em produção: a administração revisa, publica ou rejeita.",
    para_quem="Para a administração do Visor, que decide o que a equipe vai ler em Novidades do Visor.",
    quando_usar="Quando o menu mostrar um número ao lado de Novidades para revisar, ou o sino uma novidade com a tag Revisar ou Publicar: há rascunho esperando.",
    quadros=(
        Quadro(
            "Abas",
            "Rascunho, Revisado, Rejeitado e Publicado, cada uma com a contagem. Ao lado, a busca por título, PR ou palavra; no alto, os filtros de mês e de aplicação.",
            "O normal é o rascunho virar revisado e depois publicado. Só o publicado aparece para a equipe.",
            "A tabela novidades do banco do Visor, agrupada pelo status.",
            "pages/novidades_para_revisar.py; novidades_ia/revisao.py (fila e contagens).",
        ),
        Quadro(
            "Lista",
            "Para cada novidade: título, origem (IA com o PR, ou Manual), tipo, aplicação, data e quatro verificações (prints com dados fictícios, sem dado pessoal, texto sem hífen e em português, revisado por uma pessoa).",
            "Círculo verde é verificação feita; vazio, ainda não. As três primeiras vêm da geração; a quarta só fica verde depois que uma pessoa revisa.",
            "O campo checagem da novidade.",
            "novidades_ia/varredura.py faz a varredura; novidades_ia/revisao.py marca a revisão.",
        ),
        Quadro(
            "Ações da linha",
            "Abrir revisão (a tela do rascunho), e no menu ⋯: Publicar, Rejeitar, Voltar a rascunho (para uma rejeitada) e Abrir o PR.",
            "Publicar só libera depois de revisado. Cada ação entra no histórico da novidade, com o resumo de quem agiu, nunca o email.",
            "A tabela novidade_eventos.",
            "revisao.publicar, rejeitar e reabrir: cada uma muda o status e grava o evento na mesma transação.",
        ),
        Quadro(
            "+ Nova novidade",
            "O botão do cabeçalho abre a tela de nova novidade, onde a administração escreve uma novidade à mão: tipo, aplicação, quem vê (todos ou apenas a administração), título, resumo, onde fica, de 2 a 5 passos, a tela do botão e, se quiser, os prints do antes e do depois. A prévia fica ao lado.",
            "Salvar cria um rascunho com origem Manual e abre a revisão. O texto passa pelas mesmas regras e pela mesma varredura de dado pessoal da IA; texto recusado não é salvo e a tela diz o motivo. Prints só com dados fictícios.",
            "As tabelas novidades (origem manual), novidade_versoes (versão 1, manual) e novidade_eventos (criado_manualmente).",
            "pages/nova_novidade.py; novidades_ia/manual.py (criar, conferir); migração 0005.",
        ),
    ),
    tarefas=(
        Tarefa(
            "Publicar um rascunho",
            (
                "Abra a Fila de revisão, no alto da tela Novidades do Visor, e fique na aba Rascunho.",
                "Clique em Abrir revisão, leia o anúncio e os prints, marque que leu e clique em Marcar como revisado.",
                "Clique em Publicar: a novidade aparece em Novidades do Visor.",
            ),
        ),
        Tarefa(
            "Achar um rascunho de um PR",
            (
                "Abra a Fila de revisão, no alto da tela Novidades do Visor.",
                "Escreva o número do PR, como 116, ou uma palavra do título na busca.",
                "Se precisar, escolha o mês e a aplicação nos filtros do alto, à direita.",
            ),
        ),
    ),
    perguntas=(
        Pergunta("Rejeitei sem querer. Dá para voltar?", "Dá: na aba Rejeitado, abra o menu ⋯ da linha e clique em Voltar a rascunho."),
        Pergunta(
            "Por que o Publicar está cinza?",
            "Porque a novidade ainda é rascunho. Abra a revisão, marque que leu o texto e os prints e clique em Marcar como revisado: só então o Publicar libera.",
        ),
        Pergunta(
            "A equipe vê os rascunhos?", "Não. A equipe só vê o que está publicado, em Novidades do Visor. Rascunho, revisado e rejeitado ficam só nesta tela."
        ),
    ),
    cuidados=("A equipe só vê o que está publicado; rascunho, revisado e rejeitado ficam só aqui.",),
    codigo="pages/novidades_para_revisar.py (path /novidades-para-revisar); contador menu-revisar-n no menu; migrações 0001 a 0005 em painel/migracoes/.",
    apelidos=("fila de novidades", "revisar novidades", "rascunhos"),
)

TELAS: tuple[Tela, ...] = (SKILLS, CONECTORES, VERSOES, ACESSOS, HISTORICO_DE_PUBLICACOES, CONVERSAS, ANALISE_DO_TOM, TODAS_AS_MUDANCAS, NOVIDADES_PARA_REVISAR)

TERMOS: dict[str, Termo] = {
    "skill": Termo(
        nome="Skill",
        simples="Uma instrução escrita que a IA de desenvolvimento segue numa tarefa, como abrir um pedido de mudança. É como um manual de procedimento para o Claude.",
        tecnico="Arquivo .claude/skills/<nome>/SKILL.md, com nome e description no cabeçalho; o Claude Code carrega quando a tarefa pede.",
    ),
    "agente": Termo(
        nome="Agente",
        simples="Um ajudante de IA com uma tarefa só, como revisar o código antes de um pedido de mudança.",
        tecnico="Arquivo .claude/agents/<nome>.md: um subagente do Claude Code, com instruções e ferramentas próprias.",
    ),
    "comando_do_claude": Termo(
        nome="Comando",
        simples="Um atalho que a equipe digita no Claude Code para disparar uma tarefa inteira, como preparar a promoção para a produção.",
        tecnico="Arquivo .claude/commands/<nome>.md, chamado com /<nome> (no plugin, /visor:release).",
    ),
    "gancho": Termo(
        nome="Gancho",
        simples="Uma proteção automática que roda sozinha em certos momentos, por exemplo para impedir que uma senha vá para o código.",
        tecnico="Script em .claude/hooks, ligado a um evento do Claude Code (como PreToolUse ou PostToolUse) no settings.json.",
    ),
    "fluxo": Termo(
        nome="Fluxo",
        simples="Um caminho de atendimento da Maria para um assunto, como pessoa presa ou plano de saúde.",
        tecnico="Pasta src/maria/fluxos/<nome> com um graph.py (um grafo do LangGraph), identificada nos logs pelo fluxoId.",
    ),
    "subgrafo": Termo(
        nome="Subgrafo",
        simples="Um pedaço de atendimento que vários fluxos usam, como achar a pessoa pelo RG ou pedir o endereço.",
        tecnico="Pasta src/maria/subgrafos/<nome> com um graph.py, chamada de dentro dos fluxos. Não grava evento de uso próprio.",
    ),
    "funcao_de_ia": Termo(
        nome="Função de IA",
        simples="Uma tarefa pequena que a Maria entrega ao modelo de IA, como resumir o caso para o atendimento humano ou deixar a linguagem simples.",
        tecnico="Arquivo src/maria/ia/<nome>.py que chama o modelo de conversa no Bedrock.",
    ),
    "integracao": Termo(
        nome="Integração",
        simples="Uma ligação da Maria com outro sistema, como o Verde, o WhatsApp ou o email ao NUDECON.",
        tecnico="Arquivo src/maria/integracoes/<nome>.py; cliente_http é a base comum das chamadas de fora.",
    ),
    "conversa": Termo(
        nome="Conversa",
        simples="Um atendimento da Maria, do primeiro oi até o fim. Conta no dia em que começou.",
        tecnico="Evento atendimento_criado nos logs, agrupado pelo chatId só para contar.",
    ),
    "verde": Termo(
        nome="Verde",
        simples="O sistema da Defensoria onde estão os cadastros e processos. A Maria consulta o Verde para achar a pessoa.",
        tecnico="API do Verde; cada consulta grava o evento verde_chamada com o resultado e o status.",
    ),
    "atendimento_humano": Termo(
        nome="Atendimento humano",
        simples="Quando a Maria não resolve sozinha, a conversa vai para o atendimento humano da Defensoria.",
        tecnico="Evento atendimento_finalizado com motivoHandoff preenchido.",
    ),
    "ambiente": Termo(
        nome="Ambiente",
        simples="Um lugar onde a Maria roda. A Produção atende de verdade; o Release é para testar antes.",
        tecnico="Cada ambiente tem o seu serviço no ECS e o seu grupo de logs no CloudWatch.",
    ),
    "producao": Termo(
        nome="Produção",
        simples="A Maria de verdade, que atende quem procura a Defensoria. Roda a versão da main.",
        tecnico="Ambiente que publica o ramo main.",
    ),
    "release": Termo(
        nome="Release",
        simples="A Maria de teste, onde a equipe confere uma versão antes de ela ir para a produção. Roda a versão da staging.",
        tecnico="Ambiente de homologação que publica o ramo staging; o QA roda nele a cada subida.",
    ),
    "develop": Termo(
        nome="develop",
        simples="O primeiro degrau: a versão onde a equipe junta as mudanças prontas. Ela não atende ninguém; só passa pelos testes automáticos.",
        tecnico="Ramo padrão do repositório; recebe pull requests com o CI verde. Não tem ambiente próprio no ar.",
    ),
    "staging": Termo(
        nome="staging",
        simples="O segundo degrau: a versão em teste, que roda no Release. Tudo que sobe para ela é testado antes de ir para a produção.",
        tecnico="Ramo de QA, publicado no ambiente release; recebe a develop por pull request com merge commit. O teste de ponta a ponta é obrigatório nela.",
    ),
    "main": Termo(
        nome="main",
        simples="O último degrau: a versão que está em produção, atendendo quem procura a Defensoria.",
        tecnico="Ramo de produção; recebe a staging por pull request com merge commit, que o Ícaro faz.",
    ),
    "ramo": Termo(
        nome="Ramo",
        simples="Uma versão do código guardada lado a lado com as outras. A Maria tem três principais: develop, staging e main.",
        tecnico="Branch do git no GitHub.",
    ),
    "commit": Termo(
        nome="Commit",
        simples="Um registro de mudança no código, com data, autor e uma mensagem do que mudou.",
        tecnico="Commit do git; a tela mostra os 7 primeiros caracteres do identificador (sha).",
    ),
    "merge": Termo(
        nome="Merge",
        simples="O momento em que uma mudança aprovada entra de vez numa versão do código.",
        tecnico="Merge de um pull request; na staging e na main, sempre merge commit.",
    ),
    "pull_request": Termo(
        nome="Pedido de mudança",
        simples="O pedido para levar uma mudança de uma versão do código para a seguinte. Fica aberto até ser aceito ou fechado.",
        tecnico="Pull request (PR) no GitHub, com número (#N), ramo de destino e testes do CI.",
    ),
    "publicacao": Termo(
        nome="Publicação",
        simples="Uma mudança que entrou na produção. Na tela Versões e publicações, é cada pedido aceito na main.",
        tecnico="Pull request com merged_at e base main; a subida no ar é feita depois pela rotina de deploy.",
    ),
    "ci": Termo(
        nome="Testes automáticos",
        simples="Os testes que rodam sozinhos a cada mudança. Uma mudança só entra na develop com eles passando.",
        tecnico="CI (integração contínua) no GitHub Actions, workflow ci.yml.",
    ),
    "qa": Termo(
        nome="QA",
        simples="A etapa de teste antes da produção: a versão staging é testada no Release antes de subir.",
        tecnico="Quality assurance; roteiro qa_staging.py rodado no release depois de cada merge na staging.",
    ),
    "teste_de_ponta_a_ponta": Termo(
        nome="Teste de ponta a ponta",
        simples="Um teste que faz uma conversa inteira com a Maria, do começo ao fim, para ver se tudo funciona junto.",
        tecnico="Teste ponta_a_ponta, obrigatório na staging antes da promoção para a main.",
    ),
    "repositorio": Termo(
        nome="Repositório",
        simples="O lugar onde fica guardado todo o código de uma aplicação, com o histórico de cada mudança.",
        tecnico="Repositório no GitHub; o da Maria é dgd-dprj/maria-langgraph-pp.",
    ),
    "periodo": Termo(
        nome="Período",
        simples="Os dias que a tela considera nos números: hoje, os últimos 7, 15 ou 30 dias, ou um mês.",
        tecnico="periodo.Periodo, montado por periodo.montar a partir do filtro de período do topo da tela.",
    ),
    "modelo_de_ia": Termo(
        nome="Modelo de IA",
        simples="O programa de inteligência artificial que escreve e entende os textos da Maria.",
        tecnico="Modelo de conversa no Amazon Bedrock, definido em fontes.MODELO_DO por ambiente.",
    ),
    "sao_paulo_e_virginia": Termo(
        nome="São Paulo e Virgínia",
        simples="As duas regiões da nuvem da Amazon que aparecem no Visor: São Paulo, no Brasil, e Virgínia, nos Estados Unidos.",
        tecnico="Regiões AWS sa-east-1 (São Paulo) e us-east-1 (Virgínia).",
    ),
    "log": Termo(
        nome="Log",
        simples="O diário que um sistema escreve sozinho, linha a linha, contando o que aconteceu. O Visor conta essas linhas.",
        tecnico="Linhas de log estruturadas (evento=...) gravadas pela aplicação e lidas no CloudWatch.",
    ),
    "cloudwatch": Termo(
        nome="CloudWatch",
        simples="O serviço da Amazon que guarda os diários e as medições dos sistemas. É de onde vem boa parte dos números do Visor.",
        tecnico="Amazon CloudWatch: grupos de logs e métricas; os logs são guardados por 30 dias.",
    ),
    "logs_insights": Termo(
        nome="Logs Insights",
        simples="A busca do CloudWatch que conta linhas do diário dos sistemas. Cada busca custa um pouco.",
        tecnico="CloudWatch Logs Insights, cobrado pelo volume varrido; o Visor junta as leituras de cada tela e guarda em cache.",
    ),
    "leitura": Termo(
        nome="Leitura",
        simples="Cada vez que o Visor busca um número numa fonte. O pé de cada quadro diz de onde veio e quando.",
        tecnico="dados.modelo.Leitura: valor, estado (OK, vazio ou indisponível), fonte, momento e motivo.",
    ),
    "cinza_sem_leitura": Termo(
        nome="Em cinza ([n])",
        simples="Um número em cinza, como [n], é o que o Visor ainda não lê ou não conseguiu ler agora. Não é zero.",
        tecnico="Leitura indisponível ou dado que a aplicação não registra: a tela mostra o marcador do canvas em vez de inventar valor.",
    ),
    "claude_code": Termo(
        nome="Claude Code",
        simples="O Claude que roda no terminal do computador, usado pela equipe para escrever código.",
        tecnico="CLI da Anthropic; lê a pasta .claude do projeto e aceita servidores MCP com claude mcp add.",
    ),
    "aplicacao_da_dgd": Termo(
        nome="Aplicação da DGD",
        simples="Cada sistema que a DGD da Defensoria acompanha no Visor. A Maria é uma delas.",
        tecnico="Aplicações listadas em fontes.REPOSITORIOS; a tela Skills e a Versões e publicações leem só a Maria.",
    ),
    "conector": Termo(
        nome="Conector de IA",
        simples=(
            "Uma ligação entre uma IA, como o Claude, e um sistema, como o Visor. Com ela, você pergunta ao Claude e ele busca a resposta "
            "nos números do Visor, com o seu login."
        ),
        tecnico="Servidor MCP do Visor em /mcp, com login OAuth pelo Cognito; no Claude, entra como conector personalizado.",
    ),
    "mcp": Termo(
        nome="MCP",
        simples="O padrão aberto que o Claude usa para se ligar a outros sistemas. É como uma tomada comum entre a IA e o Visor.",
        tecnico="Model Context Protocol: JSON-RPC (initialize, tools/list, tools/call) por HTTP; o Visor fala sem sessão.",
    ),
    "plugin": Termo(
        nome="Plugin do Visor",
        simples="Um pacote que leva para o Claude, de uma vez, o conector e os padrões de trabalho da equipe.",
        tecnico="Repositório dgd-dprj/visor-plugin, marketplace visor-marketplace, plugin visor: skills, agentes, comando, ganchos e o MCP do Visor.",
    ),
    "ferramenta_de_ia": Termo(
        nome="Ferramenta da IA",
        simples="Cada consulta pronta que o Claude pode fazer ao Visor, como o resumo do dia ou os custos.",
        tecnico="Ferramenta MCP definida em ferramentas_ia.FERRAMENTAS, com papel mínimo e período padrão.",
    ),
    "papel": Termo(
        nome="Papel",
        simples="O tipo de acesso de quem usa: Gestão ou Técnica. Quem é da Gestão não usa as ferramentas técnicas.",
        tecnico="Técnica é quem está em /visor-maria/emails-tecnica; o resto da lista de acesso é Gestão.",
    ),
    "numero_agregado": Termo(
        nome="Número agregado",
        simples="Um número somado, como quantas conversas houve no dia, sem mostrar nenhuma conversa nem pessoa.",
        tecnico="Contagens e totais por dia ou por categoria; nenhuma ferramenta devolve texto de conversa nem identificador.",
    ),
    "marketplace": Termo(
        nome="Marketplace",
        simples="Uma lista de plugins de onde o Claude instala pacotes. O do Visor depende de o repositório do plugin ser publicado.",
        tecnico="Marketplace de plugins do Claude, adicionado por repositório do GitHub (claude plugin marketplace add).",
    ),
    "parameter_store": Termo(
        nome="Parameter Store",
        simples="Um lugar da AWS que guarda configurações do Visor, como as listas de quem pode entrar, de quem é da Técnica e da administração.",
        tecnico="AWS Systems Manager Parameter Store, em sa-east-1: /visor-maria/emails-com-acesso, emails-tecnica e emails-administracao.",
    ),
    "terraform": Termo(
        nome="Terraform",
        simples="A ferramenta que cria e configura a estrutura do Visor na nuvem, como as permissões. Quem aplica é o Ícaro.",
        tecnico="Infraestrutura como código em infra/; as permissões do Visor e o cliente do conector ficam em infra/painel.",
    ),
    "filtro_de_dia": Termo(
        nome="Filtro de dia",
        simples="Clicar numa barra de um gráfico mostra só aquele dia. Clicar de novo, ou em Tirar o filtro, volta ao normal.",
        tecnico="componentes/filtro_de_dia.py: dcc.Store por tela; um link com ?dia=AAAA-MM-DD abre a tela já filtrada.",
    ),
}
