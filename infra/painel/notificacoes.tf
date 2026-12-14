# Notificações (14/12): lido, não lido e salvo, guardados por pessoa e valendo em qualquer computador.
# O painel grava um parâmetro por pessoa, /visor-maria/notificacoes/<resumo do e-mail> (painel/notificacoes.py):
# o nome leva um resumo SHA-256 do e-mail, e não o e-mail. Quem cria e escreve os parâmetros é o próprio
# painel; o Terraform só dá a permissão, presa a esse prefixo.

data "aws_iam_policy_document" "notificacoes" {
  statement {
    sid       = "LidoESalvoPorPessoa"
    actions   = ["ssm:GetParameter", "ssm:PutParameter"]
    resources = ["arn:aws:ssm:${var.regiao}:${local.conta}:parameter/visor-maria/notificacoes/*"]
  }
}

resource "aws_iam_role_policy" "notificacoes" {
  name   = "notificacoes-por-pessoa"
  role   = aws_iam_role.painel.id
  policy = data.aws_iam_policy_document.notificacoes.json
}
