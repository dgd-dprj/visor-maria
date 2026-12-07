# A tela Acessos e mudanças do Visor (src/painel/pages/acessos.py, 04/12): quem entrou, quem foi recusado, o que
# mudou na conta e como o próprio Visor está.
#
# Aqui ficam: a lista da administração (quem vê as pessoas e os emails recusados), a permissão de o painel ler essa
# lista, o CloudTrail (as mudanças de permissão, segredo, parâmetro e login; nunca o valor) e a própria máquina no EC2,
# e a política para quem cuida da lista editá-la. Nada aqui muda o login, o conector de IA nem as outras permissões.

# Quem é da administração: emails separados por vírgula. Como a lista de acesso e a da Técnica, o Terraform só grava a
# primeira versão; daí em diante ela é editada no console, e o apply não desfaz a edição.
resource "aws_ssm_parameter" "emails_da_administracao" {
  name  = "/visor-maria/emails-administracao"
  type  = "StringList"
  value = join(",", var.emails_da_administracao)

  lifecycle {
    ignore_changes = [value]
  }
}

data "aws_iam_policy_document" "governanca" {
  statement {
    sid       = "ListaDaAdministracao"
    actions   = ["ssm:GetParameter"]
    resources = [aws_ssm_parameter.emails_da_administracao.arn]
  }

  # O CloudTrail não aceita recurso específico na leitura dos eventos. O painel lê só os nomes das chamadas que
  # mudam permissão, segredo, parâmetro e login (fontes.MUDANCAS_NO_CLOUDTRAIL), na Virgínia e em São Paulo.
  statement {
    sid       = "MudancasNaConta"
    actions   = ["cloudtrail:LookupEvents"]
    resources = ["*"]
  }

  # Se a máquina do Visor está no ar, o tipo e a região. DescribeInstances também não aceita recurso específico.
  statement {
    sid       = "MaquinaDoVisor"
    actions   = ["ec2:DescribeInstances"]
    resources = ["*"]
  }
}

resource "aws_iam_role_policy" "governanca" {
  name   = "acessos-e-mudancas"
  role   = aws_iam_role.painel.id
  policy = data.aws_iam_policy_document.governanca.json
}

# Para quem cuida da lista da administração (a Nicole): ler e editar só este parâmetro. O Ícaro anexa ao usuário dela.
data "aws_iam_policy_document" "editar_administracao" {
  statement {
    sid       = "EditarAListaDaAdministracao"
    actions   = ["ssm:GetParameter", "ssm:GetParameterHistory", "ssm:PutParameter"]
    resources = [aws_ssm_parameter.emails_da_administracao.arn]
  }
}

resource "aws_iam_policy" "editar_administracao" {
  name        = "visor-maria-editar-administracao"
  description = "Ler e editar a lista da administração do Visor Maria (/visor-maria/emails-administracao)."
  policy      = data.aws_iam_policy_document.editar_administracao.json
}

# Pedido de 07/12: a Nicole aplica o Terraform do Visor sem depender do Ícaro. O Ícaro aplica uma vez e anexa esta
# política ao usuário dela; dali em diante ela aplica sozinha. Vale só para o state do Visor e os recursos com nome
# visor-maria. EC2, ECR, CloudWatch Logs, CloudFront e Secrets Manager ela já tem pelo grupo maria-terraform-sp, e o
# Cognito pela política gerenciada dela. Fica negado, como no grupo maria-terraform-sp: anexar política gerenciada e
# mudar as políticas de usuário do Visor (visor-maria-editar-*) e esta mesma, para ninguém aumentar a própria permissão.
data "aws_iam_policy_document" "terraform_do_visor" {
  statement {
    sid       = "EstadoDoVisor"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["arn:aws:s3:::maria-tfstate-${local.conta}/visor-maria/*"]
  }

  statement {
    sid       = "ListarOsEstados"
    actions   = ["s3:ListBucket"]
    resources = ["arn:aws:s3:::maria-tfstate-${local.conta}"]
  }

  statement {
    sid = "PapeisDoVisor"
    actions = [
      "iam:CreateRole", "iam:DeleteRole", "iam:UpdateRole", "iam:UpdateAssumeRolePolicy", "iam:TagRole", "iam:UntagRole",
      "iam:PutRolePolicy", "iam:DeleteRolePolicy", "iam:PassRole",
      "iam:CreateInstanceProfile", "iam:DeleteInstanceProfile", "iam:AddRoleToInstanceProfile", "iam:RemoveRoleFromInstanceProfile",
      "iam:TagInstanceProfile", "iam:UntagInstanceProfile",
    ]
    resources = [
      "arn:aws:iam::${local.conta}:role/visor-maria-*",
      "arn:aws:iam::${local.conta}:instance-profile/visor-maria-*",
    ]
  }

  statement {
    sid       = "LerOIAM"
    actions   = ["iam:Get*", "iam:List*"]
    resources = ["*"]
  }

  statement {
    sid    = "NuncaAumentarAPropriaPermissao"
    effect = "Deny"
    actions = [
      "iam:AttachRolePolicy", "iam:AttachUserPolicy", "iam:PutUserPolicy", "iam:CreatePolicyVersion", "iam:SetDefaultPolicyVersion",
      "iam:DeletePolicy", "iam:CreatePolicy",
    ]
    resources = ["*"]
  }

  statement {
    sid = "ParametrosDoVisor"
    actions = [
      "ssm:PutParameter", "ssm:GetParameter", "ssm:GetParameters", "ssm:GetParameterHistory", "ssm:DeleteParameter",
      "ssm:AddTagsToResource", "ssm:RemoveTagsFromResource", "ssm:ListTagsForResource",
    ]
    resources = ["arn:aws:ssm:*:${local.conta}:parameter/visor-maria/*"]
  }

  # A imagem do Amazon Linux mais nova é um parâmetro público da AWS (data.tf).
  statement {
    sid       = "ParametrosPublicos"
    actions   = ["ssm:GetParameter", "ssm:GetParameters"]
    resources = ["arn:aws:ssm:*::parameter/aws/service/*"]
  }

  statement {
    sid       = "ListarParametros"
    actions   = ["ssm:DescribeParameters"]
    resources = ["*"]
  }

  statement {
    sid       = "LigarEDesligar"
    actions   = ["scheduler:*"]
    resources = ["arn:aws:scheduler:*:${local.conta}:schedule/*/visor-maria-*"]
  }

  statement {
    sid       = "OrcamentoDoVisor"
    actions   = ["budgets:ViewBudget", "budgets:ModifyBudget", "budgets:ListTagsForResource", "budgets:TagResource", "budgets:UntagResource"]
    resources = ["arn:aws:budgets::${local.conta}:budget/visor-maria*"]
  }
}

resource "aws_iam_policy" "terraform_do_visor" {
  name        = "visor-maria-terraform"
  description = "Aplicar o Terraform do Visor Maria (infra/painel): o state do Visor e os recursos visor-maria. Anexada ao usuário da Nicole."
  policy      = data.aws_iam_policy_document.terraform_do_visor.json
}
