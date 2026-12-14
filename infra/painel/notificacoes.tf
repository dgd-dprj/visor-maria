# Notificações (14/12): lido, não lido e salvo, guardados por pessoa e valendo em qualquer computador.
# O painel grava um parâmetro por pessoa, /visor-maria/notificacoes/<resumo do e-mail> (painel/notificacoes.py):
# o nome leva um resumo SHA-256 do e-mail, e não o e-mail. Quem cria e escreve os parâmetros é o próprio
# painel; o Terraform só dá a permissão, presa a esse prefixo.
#
# O botão "Entrar no grupo do Telegram" da tela Notificações lê o link de /visor-maria/telegram-grupo. O link fica
# fora do código porque o repositório é público. O parâmetro é criado à mão por quem tem acesso ao Parameter Store
# (tipo String, nível padrão); o Terraform não o cria nem mexe no valor, só deixa o painel ler:
#   aws ssm put-parameter --name /visor-maria/telegram-grupo --type String --value "https://t.me/..."
# Sem o parâmetro, a tela diz para pedir a entrada à equipe técnica.

data "aws_iam_policy_document" "notificacoes" {
  statement {
    sid       = "LidoESalvoPorPessoa"
    actions   = ["ssm:GetParameter", "ssm:PutParameter"]
    resources = ["arn:aws:ssm:${var.regiao}:${local.conta}:parameter/visor-maria/notificacoes/*"]
  }

  statement {
    sid       = "LinkDoGrupoDoTelegram"
    actions   = ["ssm:GetParameter"]
    resources = ["arn:aws:ssm:${var.regiao}:${local.conta}:parameter/visor-maria/telegram-grupo"]
  }
}

resource "aws_iam_role_policy" "notificacoes" {
  name   = "notificacoes-por-pessoa"
  role   = aws_iam_role.painel.id
  policy = data.aws_iam_policy_document.notificacoes.json
}
