# A tela Conversas do Visor (src/painel/pages/conversas.py, 07/12): a conversa inteira de cada atendimento do release,
# como a Maria gravou (maria-langgraph-pp #649), lida em GET /conversas/:chatId (#653). Só a administração vê.
#
# O endereço e a chave da API do release ficam no segredo visor-maria/api-do-release, como JSON
# {"endereco": "https://...", "chave": "..."}. O segredo é criado e preenchido fora do Terraform (o valor nunca entra
# no state), pelo README, em "Conversas". Aqui fica só a permissão de o painel ler esse segredo, pelo nome: o sufixo
# que o Secrets Manager acrescenta ao ARN entra no curinga.

data "aws_iam_policy_document" "conversas" {
  statement {
    sid       = "ApiDoRelease"
    actions   = ["secretsmanager:GetSecretValue"]
    resources = ["arn:aws:secretsmanager:sa-east-1:${local.conta}:secret:visor-maria/api-do-release-*"]
  }

  # O classificador de tom da Maria (#649), rodado sob pedido na tela (src/painel/dados/classificador.py): só este
  # modelo, só em São Paulo, onde a Maria roda o mesmo classificador. Cerca de 230 tokens por mensagem (medido em 07/12).
  statement {
    sid     = "ClassificadorDeTom"
    actions = ["bedrock:InvokeModel"]
    resources = [
      "arn:aws:bedrock:sa-east-1::foundation-model/qwen.qwen3-32b-v1:0",
      # maria-langgraph-pp #714: a chamada vai pelo projeto sentimento-zdr, com retenção zero (#712), e chamar por um
      # projeto exige InvokeModel também no ARN dele.
      "arn:aws:bedrock:sa-east-1:${local.conta}:project/proj_g4uengtpffhdsmnqhqh6",
    ]
  }
}

resource "aws_iam_role_policy" "conversas" {
  name   = "conversas-do-release"
  role   = aws_iam_role.painel.id
  policy = data.aws_iam_policy_document.conversas.json
}
