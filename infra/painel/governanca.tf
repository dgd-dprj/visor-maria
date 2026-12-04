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
