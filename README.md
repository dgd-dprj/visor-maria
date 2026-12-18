# Visor Maria

Painel de acompanhamento da Maria, a assistente de atendimento da Defensoria
Pública do Estado do Rio de Janeiro. Feito em Dash e Plotly (Python), roda em
Docker. A Maria em si mora em outro repositório,
[dgd-dprj/maria-langgraph-pp](https://github.com/dgd-dprj/maria-langgraph-pp);
o painel só lê os logs, as métricas e as rotinas dela, sem nunca mexer nela.

**No ar em https://d3turnj90gx193.cloudfront.net/**, só com login pela conta Google
e só para os e-mails da lista ([Acesso](#acesso)).

O menu tem duas visões, trocadas pelo botão no topo: **Gestão**, para quem
acompanha o resultado, e **Técnica**, para quem cuida do funcionamento. Cada
tela responde a uma pergunta, e todo número aparece com a fonte e a hora da
leitura ao lado:

| Visão | Tela | Pergunta | Endereço |
|---|---|---|---|
| Gestão | Relatório do dia | Como foi o dia? | `/dia` |
| Gestão | Atendimento | Como as conversas terminam? E cada problema, uma linha por ocorrência | `/atendimento` |
| Gestão | Custos da Aplicação | De onde vem o gasto, em que dia e em que mês? | `/aplicacao` |
| Técnica | Agora | Está funcionando? | `/` |
| Técnica | Credencial do Verde | Está valendo, e por quanto tempo? | `/credencial` |
| Técnica | Fluxos | Por onde as conversas passam, e onde travam? | `/fluxos` |
| Técnica | Sistema | Está estável, e por que está assim? Cada parte da infraestrutura, nos dois ambientes (a antiga Infra, desde 24/11; `/infra` leva para cá) | `/sistema` |
| Técnica | Observatório da IA | A IA está respondendo bem, e onde ela erra? | `/ia` |
| Técnica | QA | O QA está pegando os defeitos, e quanto custa? | `/qa` |

> **Estado em 30/11/2026:** as nove telas leem **dados reais** (CloudWatch e
> GitHub). O painel roda numa EC2 atrás do CloudFront, com login Google (desde
> 24/11), ligado das 08:00 às 21:00. A **produção da Maria é lida em duas regiões**
> desde 30/11: ela passou a rodar também em São Paulo em 26/11, e quase só lá desde
> 27/11; o release é lido em São Paulo desde 16/11. A **base do layout novo** entrou
> em 30/11: o menu Gestão e Técnica, o tema Claro como padrão, a paleta de 27/11 e a
> escolha do mês numa grade de meses. As telas novas do layout entram por etapas.
> Toda tela tem, à direita, a coluna "Mais sinais" (embaixo, em tela menor que
> 1600 px), menos a Agora e o QA, que usam a largura toda. Por que o painel tem
> repositório próprio está em [docs/decisoes.md](docs/decisoes.md).

### O que o painel precisa para ler os dados reais

- **AWS:** credencial com leitura de Logs Insights nos dois grupos de logs da
  Maria e de métricas do CloudWatch (lista em [Permissões](#permissões), item 6).
  O painel usa a cadeia padrão do boto3: o perfil padrão da máquina, as
  variáveis `AWS_*` ou o papel da tarefa. Na máquina da Nicole, o perfil padrão
  funciona; o perfil `maria`, com login pelo `aws login`, precisa do pacote
  `botocore[crt]` (já nas dependências) e de um login válido.
- **GitHub:** `GITHUB_TOKEN` com leitura do `dgd-dprj/maria-langgraph-pp` ou,
  sem ele, o login do `gh` da máquina. Serve para as rotinas, a validade da
  credencial do Verde (do log da conferência diária), as mudanças na IA e a tela
  QA (logs do job `ponta_a_ponta`, comentários "QA da staging" e os alertas do
  CodeQL, que pedem a permissão `security_events`).
- **Nada mais:** o painel não lê o banco da Maria nem o segredo da credencial.

A primeira abertura de cada tela, com o cache vazio, leva de 10 a 40 segundos
(as consultas reais vão juntas, até 8 por vez). Depois, os dias e os meses
fechados ficam guardados, e só o período em curso é relido. Trocar de tela não
espera a releitura: a leitura vencida há menos de 30 minutos aparece na hora,
com a hora em que foi lida, e a nova vem por trás (ver `docs/decisoes.md`).

Todo gráfico filtra a tela, como no Power BI: um dia, uma hora (nos gráficos hora
a hora), um resultado do Verde (no segmento da barra ou na legenda) ou um motivo
de "Como terminaram". O escolhido ganha um contorno dourado, e o resto continua
com a cor de sempre (nada fica apagado). Clicar de novo no mesmo ponto, ou em
"Tirar o filtro", volta ao normal. Um link com `?dia=2026-10-22` abre a tela já
filtrada no dia.

## Branches: develop para testar, main para produção

Decisão da Nicole em 30/11 (`docs/decisoes.md`): menos branches, e uma só para testar.

- **`develop`** é onde se trabalha e se testa. Todo commit vai para ela; a cada push o CI
  roda (lint, tipos, testes, contrato e imagem). Rodar na máquina antes de subir
  (`uv run python -m painel.app`).
- **`main`** é a produção, o que está no ar no CloudFront. Só recebe PR vindo da `develop`,
  e o PR entra com **"Create a merge commit"** (não squash): com squash, a `develop` e a
  `main` deixam de ter o mesmo histórico e o PR seguinte traz tudo de novo.
- **Branch nova só quando precisa** (duas coisas grandes ao mesmo tempo): sai da `develop`,
  volta para a `develop` por PR e é **apagada quando o PR entra**. O workflow
  `apagar-branch.yml` apaga sozinho; `main` e `develop` nunca são apagadas.
- **Depois do merge na `main`:** o workflow `publicar.yml` gera a imagem, envia ao ECR,
  reinicia o painel e confere que o endereço responde (precisa da variável
  `AWS_ROLE_ARN_DEPLOY`, o papel `visor-maria-deploy`; sem ela, publicar à mão pelo
  `infra/painel/README.md`, "Para atualizar o painel"). Depois, testar em produção, em
  https://d3turnj90gx193.cloudfront.net/.

## Como rodar

### Primeira vez

Sem credencial da AWS, o painel abre, mas quase todo número fica de fora (a
Agora inteira, que é quase toda do CloudWatch). Só aparecem os que vêm do
GitHub. Antes de rodar:

1. **Acesso à AWS.** Peça ao Ícaro leitura na conta da Maria, nas duas regiões:
   `us-east-1` (produção até 27/11, CloudFront, alarmes e Lambda do e-mail) e
   `sa-east-1` (produção desde 26/11 e release desde 16/11), com as permissões do
   item 6 de [Permissões](#permissões).
2. **Login na AWS** com a [AWS CLI](https://docs.aws.amazon.com/cli/), no perfil
   que o Ícaro indicar:

   ```sh
   aws login                     # ou: aws configure sso
   aws sts get-caller-identity   # tem que mostrar a conta 185327115563
   ```

   Se o login não for no perfil padrão, diga ao painel qual é o perfil antes de
   rodar: `AWS_PROFILE=nome` (bash) ou `$env:AWS_PROFILE = "nome"` (PowerShell).
   Um perfil que não existe faz o painel falhar na subida.
3. **Login no GitHub**, com uma conta que leia o `dgd-dprj/maria-langgraph-pp`:
   `gh auth login`, ou um `GITHUB_TOKEN`.
4. **Rode** (abaixo). A primeira abertura de cada tela leva de 10 a 40 segundos.

O login feito com o painel já aberto só vale depois de reiniciar o painel. Como
saber o que falta, pelo que a tela diz:

| A tela diz | O que fazer |
|---|---|
| Faixa "Sem acesso à AWS" no topo, ou "Esta máquina não tem credencial da AWS, ou o login venceu" num quadro | Fazer o login (passo 2) e reiniciar o painel |
| "Falta permissão de leitura nesta fonte" | A credencial vale, mas não lê aquela fonte: pedir ao Ícaro |
| "Sem acesso ao GitHub" | Fazer o passo 3 |
| "A fonte não respondeu" | Rede ou AWS fora do ar: a tela tenta de novo a cada minuto |

Sem acesso nenhum, `PAINEL_FONTE=simulado` mostra o desenho com números inventados.

### Com Docker

Precisa do Docker com o Compose.

```sh
docker compose up --build
```

Abra http://localhost:8050. O container roda o painel com o gunicorn, sem modo
de depuração.

O container lê o perfil padrão da pasta `.aws` da máquina e não tem o `gh`:
passe o token do GitHub na subida, com `GITHUB_TOKEN=$(gh auth token) docker
compose up --build` (bash). Para outro perfil da AWS, acrescente
`AWS_PROFILE: nome` em `environment`, no `compose.yaml`.

O job `imagem` do CI confere, a cada PR, que a imagem constrói e responde.

### Sem Docker (para desenvolver)

Precisa do [uv](https://docs.astral.sh/uv/) 0.13 ou mais novo. O uv baixa o
Python 3.12 sozinho, se faltar.

```sh
uv sync                        # instala as dependências
uv run python -m painel.app    # http://127.0.0.1:8050
```

Com recarregamento automático e a barra de depuração do Dash:

```sh
# bash
PAINEL_DEPURACAO=1 uv run python -m painel.app
```

```powershell
# PowerShell
$env:PAINEL_DEPURACAO = "1"; uv run python -m painel.app
```

### O banco do Visor (novidades)

As novidades (Notificações) vivem num Postgres só do Visor, separado do banco da Maria (issue #118): schema `visor`,
ids `uuid`, esquema em `src/painel/migracoes/`. O painel lê só as de status `publicado`.

```sh
docker compose up -d banco                                     # Postgres 16 em 127.0.0.1:5442
export VISOR_BANCO_URL=postgresql://visor:visor@127.0.0.1:5442/visor
uv run python -m painel.dados.banco migrar                     # aplica o que falta (e semeia as novidades antigas)
```

Sem `VISOR_BANCO_URL`, a tela Notificações avisa que não leu as novidades; as outras telas seguem normais.

### Novidade gerada por IA (issue #118, em teste local)

Para um PR de feature já mergeado, o script sobe o Visor no commit-base e no do PR (dados simulados), tira os prints, pede o
rascunho ao Bedrock (`sa-east-1`, perfil global do Claude Sonnet 5.5, projeto com retenção zero), varre dado pessoal e texto e
grava como `rascunho`. Quem revisa abre `/notificacoes/<chave>/revisao`, marca revisado e publica. Nada publica sozinho.

```sh
export VISOR_BANCO_URL=postgresql://visor:visor@127.0.0.1:5442/visor
# precisa do Node com o pacote playwright (NODE_PATH) e, se não for o do Playwright, CHROME=<navegador>
uv run python scripts/gerar_novidade.py --pr 116 --telas /notificacoes
```

**Na CI** (`.github/workflows/novidade-ia.yml`, a cada push na `main`): para cada PR de feature da subida, o mesmo script roda com
`--destino pacote` (as telas saem do que o PR mexeu em `src/painel/pages`). O banco fica em rede privada, então a CI só fala com o S3
(`VISOR_BUCKET_IMAGENS`): guarda as imagens com nome uuid e um JSON em `pendentes/pr-<n>.json`. O Visor importa os pendentes para o
banco ao abrir a fila (no máximo uma vez por minuto), conferindo de novo o texto, e serve as imagens por
`/imagens-das-novidades/<uuid>.png`, só depois do login. Sem `VISOR_BUCKET_IMAGENS`, as imagens ficam em
`src/painel/assets/novidades/geradas/` (ignorada pelo git).

### Variáveis de ambiente

| Variável | Valores | Para quê |
|---|---|---|
| `PAINEL_FONTE` | `real` (padrão), `simulado` | De onde vêm os dados. `simulado` inventa os números, para conferir o desenho sem credencial, e põe a faixa "Dados simulados" no topo de toda tela. Um valor desconhecido faz o painel falhar na subida, e não no meio de uma tela. |
| `AWS_PROFILE` | um perfil da AWS | O perfil com o login da AWS, quando não é o padrão. Lido pela AWS, e não pelo painel. |
| `GITHUB_TOKEN` | um token | Leitura do repositório da Maria no GitHub. Sem ele, o painel usa o login do `gh` da máquina. |
| `PAINEL_CENARIO` | `normal` (padrão), `vazio`, `falha` | O que o simulado devolve em todas as leituras. `vazio` e `falha` servem para conferir o texto próprio de cada estado. |
| `PAINEL_DEPURACAO` | `1` | Liga o modo de depuração do Dash (só fora do Docker). |
| `VISOR_BANCO_URL` | `postgresql://usuario:senha@maquina:5432/banco` | O banco do Visor (as novidades). Sem ela, a tela Notificações mostra um aviso. |
| `VISOR_BUCKET_IMAGENS` | nome de um bucket S3 | Onde ficam as imagens das novidades geradas e os pacotes da CI. Sem ela, as imagens ficam numa pasta local. |
| `VISOR_BANCO_URL_TESTE` | idem | Só nos testes: o banco que a suíte apaga e refaz a cada execução. Padrão: `postgresql://visor:visor@127.0.0.1:5442/visor_teste`. |
| `PAINEL_CACHE` | uma pasta | Onde o cache das leituras fica em disco, dividido pelos processos do servidor. Sem ela, uma pasta `visor-maria-cache` na área temporária do sistema. |

Exemplo, para ver todas as telas com a fonte fora do ar:

```sh
PAINEL_CENARIO=falha docker compose up --build
```

## Verificação

Os testes precisam do banco de testes (`docker compose up -d banco` e
`docker compose exec banco psql -U visor -c "create database visor_teste"`, uma vez só).

```sh
uv run ruff check
uv run ruff format --check
uv run mypy
uv run pytest
```

O CI (`.github/workflows/ci.yml`) roda três jobs:

| Job | Quando | O que confere |
|---|---|---|
| `verificar` | todo PR e push para `main` e `develop` | lint, formatação, tipos e testes |
| `contrato` | todo PR, push e **todo dia às 07:00** | os nomes que o painel lê dos logs da Maria ainda existem no código dela, em `main` e em `develop` |
| `imagem` | todo PR e push para `main` e `develop` | a imagem constrói, sobe e as telas respondem |

Os outros workflows: `publicar.yml` (publica a imagem depois do merge na `main`),
`apagar-branch.yml` (apaga a branch do PR que entrou) e `renovar-token-verde.yml`
(a renovação da credencial do Verde, issue #14).

Os testes cobrem as regras do painel em todas as telas e nos três cenários
(normal, vazio e falha):

- nenhum texto que a pessoa lê tem hífen; nomes técnicos vão como código;
- nenhum texto diz "sem dados": o vazio tem texto próprio;
- todo indicador e todo quadro mostra a fonte e a hora da leitura;
- "buscas que não acharam a pessoa" só aparece junto da credencial do Verde;
- quando uma fonte falta, os quadros de regra dizem qual faltou;
- a camada de dados só devolve agregados, sem dado de conversa;
- nada no código lê o banco da Maria (bloqueado até a #309 dela);
- a marca do corte de versão (23/10, 12:31) só aparece em série de produção que cruza o corte;
- nenhum arquivo JavaScript ou TypeScript: o código de navegador fica em `painel/navegador.py`;
- as regras de renovação, linha do tempo, frase do dia e custo, com o caso real de 25/10.

## O contrato com os logs da Maria

O painel lê os logs da Maria pelo nome do evento (`verde_chamada`) e do campo
(`tipoErro`, `tokensGastos`). Como a Maria mora em outro repositório, uma
renomeação lá faria as consultas do painel devolverem zero, sem erro nenhum. Por
isso o acoplamento é tratado como contrato:

- `src/painel/dados/contrato.py` declara todo evento e campo que o painel lê.
  **Toda consulta nova a log entra ali primeiro**; um teste acusa evento citado
  numa fonte e ausente do contrato.
- `scripts/extrair_contrato_da_maria.py` tira um retrato do que a Maria registra,
  lendo o código dela (`src/maria`) e as linhas que a conferência diária da
  credencial imprime. O retrato fica em `tests/fixtures/maria/contrato_extraido.json`.
- `tests/fixtures/maria/logs/` tem a cópia dos logs de referência da Maria. Eles
  são da versão TypeScript e ainda não mostram alguns eventos; as lacunas estão
  declaradas em `FORA_DOS_LOGS_DE_REFERENCIA`, e o teste avisa quando elas fecham.
- `tests/test_contrato_da_maria.py` falha quando um nome some. O job `contrato`
  refaz o retrato todo dia, a partir de `main` e de `develop` da Maria, e roda o
  teste. As linhas da conferência diária só são cobradas de `develop`, que é a
  branch de onde a rotina agendada roda.

Para atualizar o retrato à mão, a partir de um clone da Maria:

```sh
uv run python scripts/extrair_contrato_da_maria.py ../maria-langgraph-pp --branch develop
```

## Estrutura

```
visor-maria/
├─ .github/workflows/              ci, publicar, apagar-branch e renovar-token-verde
├─ Dockerfile, compose.yaml        imagem e execução em container
├─ pyproject.toml, uv.lock         dependências (uv) e configuração de pytest, ruff e mypy
├─ docs/decisoes.md                decisões do painel, com data, motivo e custo
├─ infra/                          Terraform: painel (EC2, CloudFront, login, papéis),
│                                  alertas e renovador da credencial
├─ scripts/
│  └─ extrair_contrato_da_maria.py retrato do que a Maria registra nos logs
├─ src/painel/
│  ├─ app.py                       moldura: menu, tema, relógio de 1 minuto, Dash Pages
│  ├─ navegador.py                 o código que roda no navegador (menu, tema, relógio)
│  ├─ pages/                       uma tela por arquivo (Dash Pages)
│  ├─ componentes/                 peças repetidas
│  │  ├─ blocos.py                 indicador, quadro, selo, barra, espaço reservado,
│  │  │                            "De onde vem cada número"
│  │  ├─ cabecalho.py, menu.py     cabeçalho com os três temas; barra lateral e hambúrguer
│  │  ├─ filtro_de_dia.py          o clique num dia de um gráfico filtra a tela
│  │  ├─ formato.py                números, datas e durações, sem hífen
│  │  ├─ graficos.py               cores dos gráficos por tema e a marca do corte de versão
│  │  └─ grafico_do_verde.py       o gráfico do Verde da tela Agora
│  ├─ dados/
│  │  ├─ modelo.py                 Leitura: valor, fonte, hora e estado de todo número
│  │  ├─ fontes.py                 o contrato da camada de dados e a fonte de cada consulta
│  │  ├─ contrato.py               os eventos e campos que o painel lê dos logs da Maria
│  │  ├─ real.py                   a fonte real: Logs Insights, métricas e GitHub, só agregado
│  │  ├─ juntar.py                 junta a mesma consulta feita nas duas regiões da produção
│  │  ├─ simulado.py               fonte inventada, com a mesma forma da real
│  │  ├─ consultas.py              a janela e a validade de cada consulta (o cache lê daqui)
│  │  ├─ cache.py                  cache em disco, dividido pelos processos do servidor
│  │  └─ telas.py                  o que cada tela lê numa rodada, lido uma vez só e em paralelo
│  ├─ lateral.py                   a coluna da direita ("Mais sinais") de cada tela
│  ├─ funcoes_de_ia.py             as funções de IA da Maria, como o código as descreve
│  ├─ periodo.py, gasto.py         filtro de dia e contas da tela financeira
│  ├─ atencao.py                   regra do "Exige atenção" e dos incidentes abertos
│  ├─ renovacao.py                 quando a conferência diária renova a credencial
│  ├─ linha_do_tempo.py            a linha do tempo da credencial, a partir dos dados
│  ├─ frase_do_dia.py              "o dia em uma frase", a partir dos dados
│  ├─ precos.py                    preço por milhão de tokens, com a fonte de cada um
│  └─ assets/painel.css            temas e layout
└─ tests/
   └─ fixtures/maria/              retrato do código e logs de referência da Maria
```

### Como acrescentar uma tela

1. Crie `src/painel/pages/<nome>.py` com `dash.register_page(...)` e uma função `layout`.
2. Ponha as leituras da tela em `dados/telas.py` (`ler_<tela>()`), para cada fonte ser lida uma vez por rodada.
3. Se a tela lê um evento ou campo novo dos logs da Maria, declare em `dados/contrato.py`.
4. Monte a tela com os blocos de `componentes/blocos.py`. Todo número entra por um `indicador` ou um `quadro`, que já mostram a fonte e a hora.
5. Atualize pelo `Input("relogio", "n_intervals")`. Filtros ficam fora da área que se refaz, senão voltam ao padrão a cada minuto.
6. Ligue o filtro (`componentes/filtro_de_dia.py`): `registrar` o que ele filtra, `armazem` e `faixa` no topo, todo gráfico por `grafico` (com `por="dia"`, `"hora"` ou `"categoria"`), `entrada` em cada callback que refaz um quadro, `layout(dia=...)` para o link com `?dia=`, e `preparar` para os dias passados do gráfico. As consultas com janela recebem o `quando` do filtro (`dados/fontes.py`).
7. Acrescente o nome em `TELAS`, em `componentes/menu.py`. Os testes de regra passam a valer para a tela sozinhos, também filtrada num dia.

## Padrões que valem para todas as telas

- **A fonte e a hora ao lado de cada número**, e a lista "De onde vem cada número", com o nome técnico, no pé da tela.
- **Listas de alerta saem de regra sobre o dado**, nunca de texto fixo: "Exige atenção", "O que fica para amanhã", a linha do tempo e a frase do dia.
- **O quadro diz qual fonte não foi lida**, em vez de parecer tranquilo.
- **Ambiente é filtro**, nunca duas séries no mesmo gráfico; a tela Agora compara os dois de propósito, em tabela.
- **Todo gráfico filtra a tela** (dia, hora ou categoria), e o que não tem dia (saúde agora, validade da credencial) diz que continua sendo de agora.
- **Nunca listar conversa**: só agregados.
- **Nada lê o banco da Maria antes da #309.**

## Acesso

O painel fica em **https://d3turnj90gx193.cloudfront.net/**: uma EC2 pequena com
Docker, atrás de um CloudFront, ligada das 08:00 às 21:00 (horário de Brasília).
Fora desse horário o endereço não responde.

**Só entra quem faz login com a conta Google e está na lista de e-mails.** A lista
fica no Parameter Store (`/visor-maria/emails-com-acesso`, em São Paulo), e não no
repositório, que é público. Como pôr ou tirar alguém, e como o login funciona,
está em [infra/painel/README.md](infra/painel/README.md).

**Conector de IA.** O Claude (no site, no aplicativo e no Claude Code) pergunta sobre os números do
Visor em `/mcp`, com o mesmo login e o papel de quem pergunta (Gestão ou Técnica): 14 ferramentas
de dados, só leitura, só agregados, e o guia do Visor, que ensina a usar cada tela em três níveis
(simples, estagiário e sênior; o conteúdo fica em `src/painel/guia/`). O plugin do Visor já traz o
conector para o Claude Code. A tela
Conectores de IA mostra o endereço, as ferramentas com as chamadas de cada uma (a Técnica liga
e desliga), os padrões da equipe, o plugin, as IAs conectadas e as últimas chamadas. Como
funciona e o que falta para ir ao ar: [infra/painel/README.md](infra/painel/README.md#conector-de-ia-mcp).

## Permissões

O que o painel precisa para ler os dados reais e ficar no ar. Os itens 1, 2 e 4 a 9
já existem: o painel está no ar desde 24/11, pelo Terraform de `infra/painel`. Fica
em aberto a decisão do item 3. O Terraform do painel tem estado próprio e não toca
o estado da Maria (as três regras estão em `docs/decisoes.md`). A lista abaixo é a
original, de 26/10; o desenho que foi ao ar (EC2 no lugar do Fargate) está em
[infra/painel/README.md](infra/painel/README.md).

### A Nicole faz (administra o repositório)

1. **Criar `dgd-dprj/visor-maria`**, público, com ruleset em `main` exigindo os checks `verificar`, `contrato` e `imagem`.
2. **Token só de leitura para as execuções do Actions** do `maria-langgraph-pp`: fine-grained, com `Actions: read` e `Metadata: read`, de uma conta de serviço, e não pessoal. Serve para listar as execuções e baixar o log da conferência diária, que exige autenticação mesmo em repositório público. Se a organização exigir aprovação de token, o dono dela aprova.

### O Ícaro decide

3. **Ler o custo da conta: `ce:GetCostAndUsage`.** É decisão, e não só execução, porque a conta tem outros projetos (coilab, tesseract, a API de consulta de processo, Amplify, knowledge bases), e a permissão lê o custo de todos. Se a resposta for sim, a execução vem junto: ativar a etiqueta `Project` como etiqueta de custo no Billing, e, se preferir no lugar do Cost Explorer, uma exportação CUR 2.0 para o S3. Se for não, a tela Custos da Aplicação continua mostrando só o consumo de IA, com a fatura em espaço reservado.

### O Ícaro executa

> O Terraform dos itens 6 a 9 está pronto em `infra/painel` (README da pasta): uma EC2 pequena com Docker, na VPC padrão, atrás de um CloudFront. Falta o Ícaro aplicar. Os itens 4 e 5 (chave no bucket de estado e papel para aplicar o Terraform) continuam dele.

4. **Chave nova no bucket de estado** (`maria-tfstate-185327115563`, chave `visor-maria/terraform.tfstate`) e uso da trava `maria-tf-lock`, que são do stack antigo.
5. **Um papel para aplicar o Terraform do painel**, restrito a recursos com prefixo `visor-maria`. Com ele, a Nicole aplica dali em diante sem acesso a nada da Maria. (A credencial dela hoje não cria recursos na AWS, pelo que os testes de leitura mostraram; ela não tem permissão nem para simular a própria política.)
6. **Papel da tarefa do painel, só leitura:**
   - Logs Insights nos grupos da produção, `/ecs/maria-langgraph-pp/api` (em `us-east-1`) e `/ecs/maria-langgraph-pp-prod-sp/api` (em `sa-east-1`, desde 26/11), e no do release, `/ecs/maria-langgraph-pp-release-sp/api` (em `sa-east-1`): `logs:StartQuery`, `logs:GetQueryResults`, `logs:StopQuery` e `logs:DescribeLogGroups`;
   - o mesmo Logs Insights no grupo `/ecs/visor-maria/renovador` (em `sa-east-1`), de onde a tela Credencial lê a validade e as renovações feitas pelo Visor (issue #14). Sem essa permissão a tela segue só com o workflow;
   - métricas: `cloudwatch:GetMetricData` e `cloudwatch:ListMetrics` (`AWS/ApplicationELB`, `AWS/ECS`, `ECS/ContainerInsights`, `AWS/Bedrock` e, para a infraestrutura na tela Sistema, `AWS/CloudFront`, `AWS/RDS`, `AWS/NATGateway` e `AWS/Lambda`); o `GetMetricData` exige `"Resource": "*"`;
   - alertas (quadro "Alertas" da Agora): `cloudwatch:DescribeAlarms` e `cloudwatch:DescribeAlarmHistory`, nos alarmes `visor-maria-*` de `infra/alertas`;
   - opcionais: `pricing:GetProducts`, para conferir preço, e `rds:DescribeDBInstances`, para o rateio do stack antigo.
7. **Papel de deploy do GitHub** (`visor-maria-deploy`, na variável `AWS_ROLE_ARN_DEPLOY` do repositório desde 30/11), que só confia na `main` deste repositório, usando o provedor OIDC que já existe (consultado por nome, sem mexer nele nem no papel da Maria), com push só no ECR do painel e `ssm:SendCommand` só na instância do painel. Em 30/11 faltou `ecr:BatchGetImage` (já no `iam.tf`, falta aplicar).
8. **Infraestrutura da etapa 1:** repositório ECR `visor-maria`, cluster ECS próprio (sem Container Insights), tarefa e serviço Fargate em subrede privada com ECS Exec ligado, grupo de segurança sem entrada, grupo de logs, segredo do token do GitHub e papel de execução que o lê. Sem balanceador e sem CloudFront.
9. **Alarme de orçamento** no AWS Budgets para o painel (por exemplo, US$ 20 por mês), por causa do custo das consultas (ver abaixo).

**O que o painel não precisa:** acesso ao banco da Maria (bloqueado até a #309),
ao segredo da credencial do Verde (a validade vem do log da conferência diária)
e a qualquer recurso dentro do estado da Maria.

## Custo mensal estimado (desenho de 26/10, com Fargate)

> **Histórico.** Esta conta é do desenho de 26/10 (Fargate e túnel). O que foi ao ar
> é uma EC2 `t3.micro` ligada das 08:00 às 21:00, com alarme de orçamento a US$ 20 por
> mês (`infra/painel`). O gasto de verdade aparece na tela Custos da Aplicação, quando
> a leitura de custo (item 3) for aprovada. A parte do Logs Insights continua valendo.

Com o que se sabe em 26/10/2026. Preços de tabela de `us-east-1`; o do Fargate
foi conferido na página da AWS em 26/10, os outros não.

| Item | Por mês | Como chegou |
|---|---|---|
| Fargate, 0,25 vCPU e 0,5 GB, ligado 24 horas | **US$ 9,01** | 730 h × (0,25 × US$ 0,0404784 + 0,5 × US$ 0,004446); em ARM, US$ 7,21 |
| Logs Insights, com cache das janelas longas | **US$ 0,30** | cerca de 0,7 GB varridos por hora de tela aberta × 88 h × US$ 0,005/GB |
| Logs Insights da tela Fluxos, só quando aberta | **até US$ 1,30** | 5 consultas de 7 dias a cada 5 minutos e 2 de 30 dias a cada 15: cerca de 3 GB por hora × 88 h × US$ 0,005/GB, se ela ficar aberta o tempo todo |
| Métricas do CloudWatch (`GetMetricData`) | **US$ 0,50** | cerca de 6 métricas por minuto de tela aberta, 2 pessoas, a US$ 0,01 por mil |
| A infraestrutura do Sistema (a antiga Infra) e os problemas do Atendimento, só quando abertas | **até US$ 0,50** | cerca de 20 métricas a cada 5 minutos e consultas de logs de poucos MB (levantamento de 10/11) |
| Segredo do token do GitHub | **US$ 0,40** | 1 segredo no Secrets Manager |
| Tráfego pelo NAT, imagem no ECR, logs do painel | **US$ 0,30** | centavos cada; o NAT por hora já é pago pelo stack antigo |
| Túnel (Session Manager, ECS Exec) | US$ 0 | sem cobrança própria |
| **Total** | **cerca de US$ 11 a 12** | o máximo com a tela Fluxos aberta o tempo todo |

**Premissas e o que muda o número:**

- **Uso:** duas pessoas, cerca de 2 horas por dia útil cada (88 horas de tela aberta por mês). Os volumes de log são os do levantamento de 23/10 (cerca de 8 MB por dia, somando os dois ambientes).
- **Cache é o que segura o Logs Insights.** Desde 26/10 toda consulta passa pelo cache em disco (`dados/cache.py`), com a janela e a validade declaradas em `dados/consultas.py`; um teste falha se alguma consulta nova não declarar. Dia e mês fechados são lidos uma vez e guardados. As janelas que andam com o relógio (30 dias de reinícios, 8 dias do Verde) ainda são relidas na validade de cada uma, até virarem soma de dias fechados nas telas que vêm depois da financeira. Sem cache nas janelas longas (30 dias de reinícios, 8 dias do Verde), uma tela aberta varre cerca de 21 GB por hora: com o mesmo uso, o Logs Insights sobe para cerca de US$ 10, e o total, para uns **US$ 20**. Uma tela esquecida aberta 24 horas sem cache passaria de **US$ 80** só de consulta. A fonte real precisa nascer com cache, e o alarme de orçamento cobre o esquecimento.
- **Se o Ícaro aprovar a leitura de custo:** mais cerca de US$ 1 (Cost Explorer consultado no máximo de hora em hora, só com tela aberta) a US$ 7 (de hora em hora, o mês inteiro).
- **Se a tarefa só subir quando alguém for olhar:** o Fargate cai para cerca de US$ 2, e o total, para uns US$ 4, ao custo de esperar a tarefa subir.
- **Etapa 2 (link para os outros públicos):** mais um balanceador interno, cerca de US$ 16 por mês mais uso (US$ 0,0225 por hora, preço não conferido), e uma CloudFront, que nesse volume cabe na camada gratuita. Algo como **US$ 29 por mês** no total.
- A conta não conta com a camada gratuita do CloudWatch: ela é da conta AWS inteira e, provavelmente, já é usada pelos outros projetos.

## O que ainda falta

- **A publicação automática**: o papel `visor-maria-deploy` precisa de `ecr:BatchGetImage` (já no `infra/painel/iam.tf`, falta o `terraform apply`). Até lá, publicar à mão pelo `infra/painel/README.md`.
- **As métricas de servidor da produção** (CPU, memória, pedidos do balanceador) seguem lidas só da Virgínia; trazer as de São Paulo pede os nomes do serviço e do balanceador de lá.
- **As telas novas do layout**, por etapas, a partir da base de 30/11.
- **O contrato com os logs da Maria ainda não confere as mensagens** que a fonte real lê pela linha (`MENSAGENS` em `dados/contrato.py`): o retrato do código só extrai eventos. A conferência dessas foi manual, em 26/10.
- **Temas.** O Claro é o padrão desde 30/11, com a paleta de 27/11 (`#ffffff`, `#114e2f`, `#9b8748`, `#ccc692`). Os outros temas ainda não passaram pela paleta nova. A fonte é Archivo; a mono (JetBrains Mono) é provisória.
- **Fontes da internet.** As fontes vêm do Google Fonts. Sem internet, o painel cai nas fontes do sistema.
- **Logs de referência da Maria** da versão Python, para fechar as lacunas de `FORA_DOS_LOGS_DE_REFERENCIA`. Isso depende de a Maria gravar amostras novas.
- **O export do rascunho** (`Painel da Maria.html`, 1,5 MB, quase tudo fonte em base64) fica na pasta e fora do controle de versão, por decisão (veja `docs/decisoes.md`).
