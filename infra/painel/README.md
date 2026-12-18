# O painel na AWS: uma EC2 pequena com Docker, atrás do CloudFront

O Visor roda numa **EC2 pequena** (`t3.micro`, Amazon Linux 2023) na **VPC padrão** da conta, com um IP fixo, rodando a
imagem Docker do painel que está no **ECR**. Na frente dela, um **CloudFront** dá o endereço `https://xxxx.cloudfront.net` e o
certificado HTTPS (da AWS, sem domínio nosso). A porta 80 da instância só aceita os IPs do CloudFront. Sem balanceador, sem
ECS, sem VPC própria e sem Caddy. Estado próprio (`visor-maria/painel/terraform.tfstate`); nada é acrescentado dentro de
recurso da Maria (docs/decisoes.md, 2026-10-26).

| Recurso | Para quê (item do README principal) |
|---|---|
| `aws_instance.painel` | EC2 `t3.micro`, disco de 8 GB, IMDSv2; um serviço do systemd puxa a imagem e roda o contêiner na porta 80 (8) |
| `aws_cloudfront_distribution.painel` | o endereço público HTTPS (`*.cloudfront.net`); sem cache, métodos completos (o Dash usa POST) |
| `aws_eip.painel` | IP fixo, para o CloudFront achar a instância depois de ela desligar à noite |
| `aws_security_group.painel` | porta 80 só para os IPs do CloudFront (lista gerenciada da AWS); saída livre (8) |
| `aws_ecr_repository.painel` | repositório `visor-maria`, as 10 imagens mais novas (8) |
| `aws_secretsmanager_secret.github` | `visor-maria/github-token`, sem valor no estado (8) |
| `visor-maria-painel` | papel da instância, **só leitura**: Logs Insights, métricas, alarmes, ECR, o token do GitHub e o Session Manager (6) |
| `visor-maria-deploy` | papel do GitHub por OIDC (só a `main`): push no ECR do painel e `ssm:SendCommand` na instância (7) |
| `aws_scheduler_schedule` (2) | desliga às 21:00 e liga às 08:00, horário de Brasília |
| `aws_budgets_budget.painel` | aviso a 80% do gasto e a 100% da previsão de US$ 20 por mês (9) |

O papel da instância já inclui a leitura de `/ecs/visor-maria/renovador`, de onde a tela Credencial lê as renovações (#14).
`ce:GetCostAndUsage` só entra com `ler_custo = true`: é decisão do Ícaro (custo da conta toda, README principal, item 3).

## Login com a conta Google

O painel só abre depois do login com uma conta Google, e só para os e-mails da lista (decisão da Nicole, 24/11). O
caminho: o painel manda ao Cognito (`login.tf`), que manda direto ao Google; o Google volta ao Cognito, e o Cognito ao
painel, que pergunta o e-mail e confere a lista. Sem a configuração ou a lista, o painel **fecha** (503), nunca abre.

**Quem pode abrir: a lista de e-mails.** Fica no Parameter Store, e não no repositório (que é público):

1. Console da AWS, região **São Paulo (sa-east-1)**, **Systems Manager > Parameter Store**.
2. Abrir `/visor-maria/emails-com-acesso` e clicar em **Editar**.
3. Os e-mails, separados por vírgula, sem espaço dentro deles: `pessoa.um@gmail.com,pessoa.dois@gmail.com`.
4. Salvar. Vale em até um minuto, para entrar e para sair: tirar um e-mail fecha o painel para aquela pessoa sem esperar o
   login dela vencer. O `terraform apply` não desfaz a edição.

Para editar, o usuário precisa da política `visor-maria-editar-emails` (`terraform output politica_para_editar_a_lista`),
que o Ícaro anexa: ela só lê e edita esse parâmetro.

**O Cognito é o `coilab-users` (us-east-1, domínio `coilab-auth`), que já tem o Google.** Ele é do projeto CoiLab:
o Visor tem um **cliente próprio** nele e não mexe no cliente `coilab-web`. Os usuários do CoiLab estão no mesmo grupo,
mas só entra no Visor quem está na lista de e-mails. O que falta, na ordem:

1. **Cognito, no `coilab-users`:**
   - **Clientes da aplicação > Criar:** tipo **Aplicação de página única (SPA)** (sem segredo), nome `visor-maria`;
     URL de retorno e URL de saída de `terraform output retorno_e_saida_no_cognito` (e, para testar na máquina,
     `http://localhost:8060/auth/callback` e `http://localhost:8060/saiu`); provedor **só o Google**; escopos
     `openid` e `email`;
   - **A URL de saída é obrigatória.** Sem ela no cliente, o Cognito recusa o `/logout` e quem sai do painel cai em
     "Required parameters missing". Confira com `aws cognito-idp describe-user-pool-client --region us-east-1
     --user-pool-id <grupo> --client-id <cliente>`: `LogoutURLs` deve listar `…/saiu` (issue #93);
   - **Provedores sociais e externos > Google:** acrescentar ao mapeamento `email_verified` ← `email_verified`. Sem ele,
     o Visor recusa todo login (só aceita e-mail confirmado). Não muda nada para o CoiLab, mas o grupo é dele: combinar
     com o Ícaro.
   - O grupo tem um gatilho **PreAuthentication** (Lambda do CoiLab), que roda para todo cliente do grupo. Se ele
     barrar quem não é do CoiLab, o login do Visor falha: conferir com o Ícaro.
2. **Terraform** (quem tem o papel do painel): o cliente `visor-maria` já está em `cliente_do_login`
   (`5f9m55vv6uo9g8m1gsp9raemmh`). Num arquivo local `login.auto.tfvars` (fora do git), a primeira versão da lista,
   `emails_com_acesso = ["pessoa.um@gmail.com"]`; depois `terraform apply`. Ele cria `/visor-maria/login`,
   `/visor-maria/emails-com-acesso`, a política `visor-maria-editar-emails` e a leitura dos dois pelo painel.
3. **Publicar a imagem nova**: ela já vem com `PAINEL_LOGIN=cognito`. Imagem nova antes do passo 2 deixa o painel
   fechado (503) até o apply.

O Google Cloud Console não muda: o domínio `coilab-auth` já está autorizado lá. Se o app do Google estiver "em teste",
só as contas cadastradas como usuárias de teste entram.

O login dura 8 horas, e todo mundo entra de novo a cada dia (a chave da sessão é recriada quando a instância liga). Rodando
na máquina (`uv run`), sem `PAINEL_LOGIN`, o painel continua abrindo sem login.

Cada abertura de tela faz consultas pagas ao CloudWatch; com o login, só quem está na lista dispara essas consultas, e o
alarme de orçamento continua como aviso.

## Disco da instância

O disco tem 8 GB, e cada imagem traz o ambiente Python inteiro numa camada nova. Por isso a publicação
(`.github/workflows/publicar.yml`) para o serviço, apaga as imagens que nenhum container usa e sobe de novo, mostrando
o espaço livre antes e depois. Em 04/12, sem essa limpeza, 29 imagens encheram o disco, o pull da nova falhava a cada
minuto e o painel ficou fora do ar. Para limpar à mão, pelo Session Manager:
`systemctl stop visor-maria; docker image prune -af; systemctl start visor-maria`.

## Conector de IA (MCP)

O Claude e outras IAs leem os números do Visor em `https://<painel>/mcp` (`src/painel/conector_ia.py`, tela Conectores
de IA), com o mesmo login: a IA abre o login do Cognito, a pessoa entra com a conta Google, e o painel confere o token,
a lista de acesso e o papel a cada chamada. Só leitura, só números agregados, 30 chamadas por minuto por pessoa. O
`conector_ia.tf` cria:

- o cliente **`visor-maria-ia`** no `coilab-users` (público, sem segredo, PKCE, só o Google, escopos `openid`,
  `email` e `profile`, que traz o nome), com a volta do login do claude.ai e do Claude Code
  (`http://localhost:47821/callback`, a porta fixa do plugin do Visor). O cliente das telas e o do CoiLab não mudam;
- `/visor-maria/conector-ia`: o emissor dos tokens, o cliente das IAs, as voltas aceitas e os escopos do cliente. O
  painel só anuncia os escopos que estão aqui: antes do apply de 04/12, sem o campo, ele pede só `openid` e `email`;
- `/visor-maria/emails-tecnica`: quem é da **Técnica** (as 15 ferramentas). Quem está na lista de acesso e não nesta é
  **Gestão** (5 ferramentas: 4 de dados e o guia do Visor). Editada no console como a lista de acesso; a política `visor-maria-editar-tecnica`
  (`terraform output politica_para_editar_a_tecnica`) dá a edição só dela;
- `/visor-maria/ferramentas-ia-desligadas`: as ferramentas que a Técnica desligou na tela Conectores de IA (lista JSON,
  `[]` com todas ligadas). O painel relê a cada 15 segundos, então a mudança vale para os dois processos e para todas
  as IAs. O Terraform cria com `[]` e não mexe mais no valor;
- a leitura dos três parâmetros pelo papel do painel, e a gravação só do das desligadas. Sem essa gravação (antes do
  apply), a chave da tela avisa que não gravou e nada muda.

Cada chamada vai para o log do Visor como
`visor_acesso evento=ia_chamada detalhe=ferramenta:resultado:papel:programa:email:nome`. O programa é o nome que a IA
diz no `initialize` (`claude-code`, `claude-ai`), devolvido a ela no `Mcp-Session-Id` e lido de volta a cada chamada.
O email e o nome são de quem chamou (decisão de 04/12); o nome só vem quando o login pediu o `profile`. As linhas de
antes de 03/12 não têm o programa (a tela mostra Claude), e as de antes de 04/12 não têm quem chamou. A tela lê as 20
chamadas mais novas e a primeira de cada programa.

O que falta, na ordem:

1. **Terraform:** no `login.auto.tfvars` (fora do git), `emails_da_tecnica = ["pessoa.um@gmail.com"]`; depois
   `terraform apply`. O endereço e o cliente saem em `terraform output conector_de_ia`.
2. **Publicar a imagem nova.** Imagem nova antes do apply deixa só o conector fechado (503); as telas seguem abrindo.
3. **Testar o login de verdade**, com o plugin do Visor no Claude Code e com o conector do claude.ai (Configurações >
   Conectores > Adicionar, com o endereço de `/mcp`). O que só esse teste confirma: que o Cognito aceita o pedido de login
   com o `resource` que as IAs mandam (o grupo é do plano Essentials, que aceita) e que o gatilho **PreAuthentication**
   do CoiLab deixa passar o cliente novo, como deixa o das telas.

Como o Cognito não publica os metadados de autorização que as IAs procuram (RFC 8414) nem aceita registro de cliente
(RFC 7591), o painel publica os dois: `/.well-known/oauth-authorization-server` aponta o login e o token para o Cognito,
e `/mcp/registrar` devolve sempre o cliente `visor-maria-ia`, só com as voltas que ele já tem. Nada é criado no Cognito
por esse caminho. Outra IA (Gemini, Codex) entra quando a volta do login dela for testada e posta em `retornos_extras`.

Na máquina, sem `PAINEL_LOGIN`, o conector abre sem token, com o papel de `PAINEL_CONECTOR_PAPEL` (`tecnica`, sem a
variável; `gestao` para testar a recusa). `PAINEL_CONECTOR_IA` e `PAINEL_EMAILS_TECNICA` fazem o papel dos dois
parâmetros, como as variáveis do login.

**Por que `cloudfront.net` e não `sslip.io`:** o `sslip.io` (DNS dinâmico) é bloqueado por firewalls corporativos, como o
FortiGuard da Defensoria, e o Let's Encrypt recusa nomes `ec2-*.amazonaws.com`. O endereço do CloudFront é da AWS e tem
certificado próprio, sem precisar de domínio.

**Limite conhecido:** o trecho CloudFront → EC2 é HTTP, e a lista de IPs do CloudFront é de todos os clientes dele: quem criar
uma distribuição própria apontando para o IP da instância também chega à porta 80. Para fechar isso, um cabeçalho secreto
conferido na instância, ou um WAF. Quem chegar por esse caminho cai no mesmo login, que é conferido pelo próprio painel.
Com um domínio da Defensoria, o certificado fica no lugar certo.

## Conversas (07/12)

A tela Conversas lê a conversa gravada pela Maria em `GET /conversas/:chatId` do release. O endereço e a
chave ficam no segredo `visor-maria/api-do-release` (São Paulo), criado fora do Terraform para o valor
nunca entrar no state:

```bash
aws secretsmanager create-secret --region sa-east-1 --name visor-maria/api-do-release \
  --description "Endereço e chave da API do release da Maria, para a tela Conversas do Visor" \
  --secret-string file://api-do-release.json   # {"endereco": "https://<release>", "chave": "<API_KEY do release>"}
```

Apague o arquivo depois. O segredo foi criado em 07/12, com o endereço do release
(`d29e2r1w5lfmic.cloudfront.net`, a distribuição `E1ZY4LVRDV8EK3`) e a `API_KEY` do segredo
`maria-langgraph-pp-release/app`. Se a chave do release mudar, troque também aqui (`put-secret-value`).
A permissão de o painel ler o segredo está em `conversas.tf`. Sem o segredo ou sem a permissão, a lista
aparece e a conversa diz o que falta.

O botão Rodar o classificador chama o Bedrock em São Paulo (`qwen.qwen3-32b-v1:0`, o classificador de
tom da Maria). A permissão, só desse modelo, está em `conversas.tf`; cerca de 230 tokens por mensagem.

Quem vê: a lista da administração (`emails_da_administracao`, no `administracao.auto.tfvars` local, fora
do git). Pedido de 07/12: o Ícaro, a Nicole e a Marcelle.

**Aplicar sem o Ícaro.** `governanca.tf` cria a política `visor-maria-terraform` (o state do Visor e os
recursos `visor-maria`). Depois que o Ícaro a aplicar e anexar ao usuário da Nicole, ela aplica o
Terraform do Visor sozinha. A política não deixa criar nem mudar política de IAM: uma política nova
de usuário (como as `visor-maria-editar-*`) continua com o Ícaro.

## Custo (estimativa, sem conferir os preços de São Paulo)

Com a instância ligada 13 h por dia: EC2 `t3.micro` cerca de US$ 8, disco cerca de US$ 1, IPv4 público fixo cerca de
US$ 3,6 (cobrado também com a instância parada), consultas ao CloudWatch cerca de US$ 1 a 3, token no Secrets Manager
US$ 0,40, CloudFront centavos. **Total na casa de US$ 14 a 17 por mês.** Parada, a instância só cobra disco e IP.

## Como aplicar

**Quem aplica é o Ícaro.** Os e-mails ficam num arquivo local, fora do git (o repositório é público):

```sh
cd infra/painel
cat > painel.auto.tfvars <<'EOF2'
emails_do_orcamento = ["equipe@exemplo.org"]
# ler_custo         = true                 # depois da decisão do item 3
EOF2
terraform init
terraform plan    # conferir: só recursos visor-maria*; na Maria, nada é alterado
terraform apply
```

Depois do `apply`:

1. Guardar o token do GitHub (conta de serviço, só `Actions: read` e `Metadata: read` do `maria-langgraph-pp`):
   `aws secretsmanager put-secret-value --secret-id visor-maria/github-token --secret-string <token> --region sa-east-1`
2. Enviar a primeira imagem ao ECR (`terraform output repositorio_ecr`): `docker build`, `docker tag` e `docker push` com `:latest`.
   A instância tenta puxar a imagem a cada minuto e sobe sozinha quando ela existir.
3. Guardar `terraform output papel_de_deploy` na variável `AWS_ROLE_ARN_DEPLOY` do repositório, para o workflow de deploy.
4. Ativar a etiqueta de custo `projeto` no Billing, senão o orçamento não enxerga o gasto do painel.
5. Abrir `terraform output endereco_do_painel`.

Para atualizar o painel: enviar a imagem nova e reiniciar o serviço, que puxa a imagem mais nova:
`aws ssm send-command --document-name AWS-RunShellScript --parameters 'commands=["systemctl restart visor-maria"]' --instance-ids <id>`.
Para mudar o script de subida, recrie a instância: `terraform apply -replace=aws_instance.painel`.

## Novidades geradas por IA (issue #118, `novidades_ia.tf`)

Só planejado até aqui: nada disto existe na AWS enquanto o Ícaro não aplicar.

- **Banco**: um RDS Postgres 16 só do Visor (`visor-maria`, `db.t4g.micro`, 20 GB gp3 criptografado, sem acesso público, backup de
  7 dias, proteção contra exclusão). Fica na VPC padrão; o grupo de segurança `visor-maria-banco` só aceita a porta 5432 vinda do
  grupo do painel. A senha é gerenciada pelo RDS no Secrets Manager e nunca entra no estado do Terraform.
- **Bucket** `visor-maria-novidades-<conta>`: privado (bloqueio total de acesso público, só HTTPS, criptografia, sem versionamento).
  `novidades/` guarda as imagens (nome uuid), `pendentes/` os pacotes da CI e `processados/` os já importados (expiram em 90 dias).
- **Papel da CI** `visor-maria-novidade-ia`: só aceita a `main` deste repositório (OIDC). Só escreve em `novidades/` e `pendentes/`
  e só chama o Claude Sonnet 5.5 (perfil global) pelo projeto de retenção zero. Não lê o bucket nem alcança o banco.
- **Papel do painel**: ganha a senha do banco, a leitura de `novidades/` e `pendentes/`, e mover o pacote para `processados/`.

Depois do `apply`:

1. Guardar `terraform output papel_da_novidade_ia` na variável `NOVIDADE_IA_ROLE_ARN` e `terraform output bucket_das_novidades` na
   `VISOR_BUCKET_IMAGENS` do repositório (o workflow `novidade-ia.yml` não roda sem as duas).
2. O script de subida da instância só roda na criação e agora lê a senha do banco, aplica as migrações e passa o bucket ao painel:
   recriar a instância com `terraform apply -replace=aws_instance.painel` (o painel não guarda estado; fica fora do ar por alguns
   minutos). Sem isso, a instância atual não enxerga o banco.
3. Quem aplica precisa de permissão para criar RDS, bucket e grupo de segurança: a política `visor-maria-terraform` (`governanca.tf`)
   não cobre isso hoje, então este apply é do Ícaro.

Custo estimado: RDS `db.t4g.micro` cerca de US$ 15 a 20 por mês com o disco; bucket e chamadas ao Bedrock, centavos.

## Horário

Desliga todo dia às 21:00 e liga às 08:00, no fuso de Brasília (`hora_de_desligar`, `hora_de_ligar`;
`horario_comercial = false` para ficar sempre ligado). Ao ligar, o serviço sobe sozinho, e a tela abre com o cache frio.

## Acesso à máquina (para quem tem conta AWS)

Sem SSH nem porta de administração: o acesso é pelo Session Manager, e cada sessão fica no CloudTrail com o nome da pessoa.

```sh
aws ssm start-session --target <id-da-instancia>     # terminal; o id sai de `terraform output instancia`
sudo journalctl -u visor-maria                      # log do serviço do painel
```

## Não está aqui

- O **papel para aplicar o Terraform do painel** (item 5), restrito a `visor-maria*`, é da conta e fica com o Ícaro.
- O **workflow de deploy** (build, push e `ssm send-command` com `visor-maria-deploy`) fica para um PR próprio.
- A leitura do **banco da Maria** continua bloqueada até a #309.
