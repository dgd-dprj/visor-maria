# Os recursos da Maria são lidos por nome (docs/decisoes.md, 2026-10-26, regra 2),
# nunca pelo estado dela.
#
# Desde 30/11 os alarmes vigiam São Paulo: a produção roda lá desde 26/11, quase só lá
# desde 27/11 (#509 da Maria), e o release desde 16/11. Os dois ficam no mesmo cluster
# e no mesmo balanceador, cada um com o seu serviço e grupo de destino
# (maria-langgraph-pp, infra/terraform-sp/prod.tf e ecs.tf).

data "aws_lb" "maria" {
  name = "${var.projeto_da_maria}-sp-alb"
}

data "aws_lb_target_group" "producao" {
  name = "${var.projeto_da_maria}-prod-sp"
}

data "aws_lb_target_group" "release" {
  name = "${var.projeto_da_maria}-release-sp"
}

locals {
  cluster = "${var.projeto_da_maria}-sp"
  ambientes = {
    producao = {
      nome         = "produção"
      grupo        = data.aws_lb_target_group.producao.arn_suffix
      servico      = "api-prod-sp"
      grupo_de_log = "/ecs/${var.projeto_da_maria}-prod-sp/api"
    }
    release = {
      nome         = "release"
      grupo        = data.aws_lb_target_group.release.arn_suffix
      servico      = "api-release-sp"
      grupo_de_log = "/ecs/${var.projeto_da_maria}-release-sp/api"
    }
  }
}