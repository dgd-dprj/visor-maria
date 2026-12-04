# O conector de IA do Visor (src/painel/conector_ia.py, tela Conectores de IA, 03/12): o Claude e outras IAs
# leem os números do Visor pelo padrão MCP, em https://<painel>/mcp, com o mesmo login da conta Google.
#
# Aqui ficam: o cliente das IAs no grupo de usuários coilab-users (público, sem segredo, com PKCE, só o Google),
# a configuração que o painel lê, a lista de quem é da Técnica, a lista das ferramentas desligadas, a permissão
# de ler as três e a de gravar só a das desligadas (a chave da tela). O cliente das telas (login.tf) e o do
# CoiLab não mudam. Quem não está na lista da Técnica, e está na de acesso, é Gestão.

# O grupo de usuários fica na Virgínia; o painel, na região dele.
provider "aws" {
  alias  = "virginia"
  region = "us-east-1"

  default_tags {
    tags = {
      projeto     = "visor-maria"
      gerenciado  = "terraform"
      repositorio = "dgd-dprj/visor-maria"
    }
  }
}

locals {
  # Para onde o Cognito devolve a pessoa depois do login: o conector do claude.ai e o Claude Code (o plugin do
  # Visor fixa a porta). Outra IA entra pela variável retornos_extras.
  retornos_da_ia = concat(
    ["https://claude.ai/api/mcp/auth_callback", "http://localhost:${var.porta_do_claude_code}/callback"],
    var.retornos_extras,
  )
}

resource "aws_cognito_user_pool_client" "ia" {
  provider     = aws.virginia
  name         = "visor-maria-ia"
  user_pool_id = var.grupo_de_usuarios

  generate_secret                      = false # público: as IAs usam PKCE
  supported_identity_providers         = ["Google"]
  allowed_oauth_flows_user_pool_client = true
  allowed_oauth_flows                  = ["code"]
  # O email, como o login das telas, e o nome (profile), para a tela Conectores de IA mostrar quem chamou (04/12).
  allowed_oauth_scopes          = ["openid", "email", "profile"]
  callback_urls                 = local.retornos_da_ia
  explicit_auth_flows           = ["ALLOW_REFRESH_TOKEN_AUTH"]
  prevent_user_existence_errors = "ENABLED"
  enable_token_revocation       = true

  # A IA renova o token sozinha; depois de 8 horas, o mesmo prazo do login das telas, entra de novo.
  access_token_validity  = 1
  id_token_validity      = 1
  refresh_token_validity = 8
  token_validity_units {
    access_token  = "hours"
    id_token      = "hours"
    refresh_token = "hours"
  }
}

# O que o painel precisa para conferir o token da IA e para o registro do cliente. Nada aqui é segredo.
resource "aws_ssm_parameter" "conector_ia" {
  name = "/visor-maria/conector-ia"
  type = "String"
  value = jsonencode({
    emissor  = "https://cognito-idp.us-east-1.amazonaws.com/${var.grupo_de_usuarios}"
    cliente  = aws_cognito_user_pool_client.ia.id
    retornos = local.retornos_da_ia
    # O painel só anuncia os escopos que o cliente aceita: com este campo, o login das IAs pede o nome.
    escopos = aws_cognito_user_pool_client.ia.allowed_oauth_scopes
  })
}

# Quem é da Técnica: e-mails separados por vírgula. Como a lista de acesso, o Terraform só grava a primeira
# versão; daí em diante ela é editada no console, e o apply não desfaz a edição.
resource "aws_ssm_parameter" "emails_da_tecnica" {
  name  = "/visor-maria/emails-tecnica"
  type  = "StringList"
  value = join(",", var.emails_da_tecnica)

  lifecycle {
    ignore_changes = [value]
  }
}

# As ferramentas que a Técnica desligou na tela Conectores de IA: uma lista JSON de nomes ("[]": todas ligadas).
# Quem escreve é o próprio painel, pela tela; o Terraform só cria o parâmetro e não desfaz a escolha.
resource "aws_ssm_parameter" "ferramentas_desligadas" {
  name  = "/visor-maria/ferramentas-ia-desligadas"
  type  = "String"
  value = "[]"

  lifecycle {
    ignore_changes = [value]
  }
}

data "aws_iam_policy_document" "conector_ia" {
  statement {
    sid       = "ConfiguracaoDoConectorDeIA"
    actions   = ["ssm:GetParameter"]
    resources = [aws_ssm_parameter.conector_ia.arn, aws_ssm_parameter.emails_da_tecnica.arn, aws_ssm_parameter.ferramentas_desligadas.arn]
  }

  # Ligar e desligar uma ferramenta na tela: o painel confere que quem clicou é da Técnica antes de gravar.
  statement {
    sid       = "LigarEDesligarFerramentas"
    actions   = ["ssm:PutParameter"]
    resources = [aws_ssm_parameter.ferramentas_desligadas.arn]
  }
}

resource "aws_iam_role_policy" "conector_ia" {
  name   = "conector-de-ia"
  role   = aws_iam_role.painel.id
  policy = data.aws_iam_policy_document.conector_ia.json
}

# Para quem cuida da lista da Técnica (a Nicole): ler e editar só este parâmetro. O Ícaro anexa ao usuário dela.
data "aws_iam_policy_document" "editar_tecnica" {
  statement {
    sid       = "EditarAListaDaTecnica"
    actions   = ["ssm:GetParameter", "ssm:GetParameterHistory", "ssm:PutParameter"]
    resources = [aws_ssm_parameter.emails_da_tecnica.arn]
  }
}

resource "aws_iam_policy" "editar_tecnica" {
  name        = "visor-maria-editar-tecnica"
  description = "Ler e editar a lista de quem é da Técnica no Visor Maria (/visor-maria/emails-tecnica)."
  policy      = data.aws_iam_policy_document.editar_tecnica.json
}
