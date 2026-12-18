# Novidades geradas por IA (issue #118): o banco do Visor, o bucket das imagens e as permissões da CI e do painel.
#
# Fluxo: ao entrar em produção (push na main), a CI (novidade-ia.yml) sobe o Visor no commit-base e no do PR de feature, tira os
# prints, chama o Bedrock e deixa no S3 as imagens (novidades/<uuid>.png) e um JSON por PR (pendentes/pr-<n>.json). O banco fica em
# rede privada, então a CI não chega nele: o painel, que chega, importa os pendentes para o banco (src/painel/novidades_ia/pacote.py)
# e serve as imagens por /imagens-das-novidades/<uuid>.png, só depois do login. O bucket nunca é público.

variable "tipo_do_banco" {
  description = "Classe da instância do RDS do Visor. O banco é pequeno (texto de novidades e referências a imagens)."
  type        = string
  default     = "db.t4g.micro"
}

variable "armazenamento_do_banco_gb" {
  description = "Disco do RDS, em GB (gp3). Cresce sozinho até o dobro."
  type        = number
  default     = 20
}

# ── O banco: Postgres só do Visor, separado do da Maria ──────────────────

resource "aws_db_subnet_group" "visor" {
  name        = "visor-maria"
  description = "Sub-redes da VPC padrao para o banco do Visor"
  subnet_ids  = data.aws_subnets.padrao.ids
}

resource "aws_security_group" "banco" {
  name        = "visor-maria-banco"
  description = "Banco do Visor: a porta 5432 so aceita o painel"
  vpc_id      = data.aws_vpc.padrao.id
}

resource "aws_vpc_security_group_ingress_rule" "banco_do_painel" {
  security_group_id            = aws_security_group.banco.id
  description                  = "Postgres, so a instancia do painel"
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
  referenced_security_group_id = aws_security_group.painel.id
}

resource "aws_db_instance" "visor" {
  identifier     = "visor-maria"
  engine         = "postgres"
  engine_version = "16"
  instance_class = var.tipo_do_banco

  allocated_storage     = var.armazenamento_do_banco_gb
  max_allocated_storage = var.armazenamento_do_banco_gb * 2
  storage_type          = "gp3"
  storage_encrypted     = true

  db_name  = "visor"
  username = "visor"
  # A senha nasce no Secrets Manager (gerenciada pelo RDS): nunca entra no estado do Terraform nem no repositório.
  manage_master_user_password = true

  db_subnet_group_name   = aws_db_subnet_group.visor.name
  vpc_security_group_ids = [aws_security_group.banco.id]
  publicly_accessible    = false
  multi_az               = false

  backup_retention_period    = 7
  auto_minor_version_upgrade = true
  copy_tags_to_snapshot      = true
  deletion_protection        = true
  skip_final_snapshot        = false
  final_snapshot_identifier  = "visor-maria-final"
}

# ── O bucket das imagens e dos pacotes da CI: privado ────────────────────

resource "aws_s3_bucket" "novidades" {
  bucket = "visor-maria-novidades-${local.conta}"
}

resource "aws_s3_bucket_public_access_block" "novidades" {
  bucket                  = aws_s3_bucket.novidades.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "novidades" {
  bucket = aws_s3_bucket.novidades.id
  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "novidades" {
  bucket = aws_s3_bucket.novidades.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
    bucket_key_enabled = true
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "novidades" {
  bucket = aws_s3_bucket.novidades.id

  rule {
    id     = "pacotes-ja-importados"
    status = "Enabled"
    filter {
      prefix = "processados/"
    }
    expiration {
      days = 90
    }
  }

  rule {
    id     = "envios-incompletos"
    status = "Enabled"
    filter {}
    abort_incomplete_multipart_upload {
      days_after_initiation = 2
    }
  }
}

data "aws_iam_policy_document" "bucket_das_novidades" {
  statement {
    sid       = "SoPorHttps"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.novidades.arn, "${aws_s3_bucket.novidades.arn}/*"]
    principals {
      type        = "*"
      identifiers = ["*"]
    }
    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "novidades" {
  bucket = aws_s3_bucket.novidades.id
  policy = data.aws_iam_policy_document.bucket_das_novidades.json

  depends_on = [aws_s3_bucket_public_access_block.novidades]
}

# ── O painel: lê o banco e o bucket ──────────────────────────────────────

data "aws_iam_policy_document" "painel_novidades" {
  statement {
    sid       = "SenhaDoBancoDoVisor"
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [aws_db_instance.visor.master_user_secret[0].secret_arn]
  }

  statement {
    sid       = "LerAsImagensEOsPacotes"
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.novidades.arn}/novidades/*", "${aws_s3_bucket.novidades.arn}/pendentes/*"]
  }

  statement {
    sid       = "ListarOsPacotes"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.novidades.arn]
    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["pendentes/*", "pendentes/"]
    }
  }

  # Depois de importar, o pacote vai de pendentes/ para processados/.
  statement {
    sid       = "MoverOPacoteImportado"
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.novidades.arn}/processados/*"]
  }

  statement {
    sid       = "TirarOPacoteDePendentes"
    actions   = ["s3:DeleteObject"]
    resources = ["${aws_s3_bucket.novidades.arn}/pendentes/*"]
  }
}

resource "aws_iam_role_policy" "painel_novidades" {
  name   = "novidades-do-visor"
  role   = aws_iam_role.painel.id
  policy = data.aws_iam_policy_document.painel_novidades.json
}

# ── A CI: só a main, só escreve no bucket e só chama este modelo ─────────

data "aws_iam_policy_document" "confianca_da_novidade_ia" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [data.aws_iam_openid_connect_provider.github.arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["${var.sub_do_repositorio}:ref:refs/heads/main"]
    }
  }
}

resource "aws_iam_role" "novidade_ia" {
  name               = "visor-maria-novidade-ia"
  assume_role_policy = data.aws_iam_policy_document.confianca_da_novidade_ia.json
}

data "aws_iam_policy_document" "novidade_ia" {
  statement {
    sid       = "DeixarOPacoteNoBucket"
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.novidades.arn}/novidades/*", "${aws_s3_bucket.novidades.arn}/pendentes/*"]
  }

  # O Claude Sonnet 5.5 pelo perfil global, chamado pelo projeto de retenção zero (o mesmo da Maria). O perfil global
  # encaminha a outras regiões: por isso o modelo aparece com qualquer região no ARN.
  statement {
    sid     = "ModeloDaNovidade"
    actions = ["bedrock:InvokeModel"]
    resources = [
      "arn:aws:bedrock:${var.regiao}:${local.conta}:inference-profile/global.anthropic.claude-sonnet-5-5",
      "arn:aws:bedrock:*::foundation-model/anthropic.claude-sonnet-5-5",
      "arn:aws:bedrock:${var.regiao}:${local.conta}:project/proj_g4uengtpffhdsmnqhqh6",
    ]
  }
}

resource "aws_iam_role_policy" "novidade_ia" {
  name   = "novidade-ia"
  role   = aws_iam_role.novidade_ia.id
  policy = data.aws_iam_policy_document.novidade_ia.json
}

output "papel_da_novidade_ia" {
  description = "ARN do papel da CI das novidades: vai na variável NOVIDADE_IA_ROLE_ARN do repositório."
  value       = aws_iam_role.novidade_ia.arn
}

output "bucket_das_novidades" {
  description = "O bucket privado das imagens e dos pacotes: vai na variável VISOR_BUCKET_IMAGENS do repositório."
  value       = aws_s3_bucket.novidades.bucket
}

output "banco_do_visor" {
  description = "Onde está o banco do Visor (a senha fica no segredo gerenciado pelo RDS)."
  value       = aws_db_instance.visor.endpoint
}
