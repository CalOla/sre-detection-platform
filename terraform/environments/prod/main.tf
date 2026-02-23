terraform {
  required_version = ">= 1.8.0"

  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.0" }
  }

  backend "s3" {
    # Populate via backend.hcl or CLI:
    #   terraform init -backend-config=backend.hcl
    bucket         = ""  # set via -backend-config
    key            = "botsv2/prod/terraform.tfstate"
    region         = "us-east-1"
    dynamodb_table = ""  # set via -backend-config
    encrypt        = true
  }
}

provider "aws" {
  region = var.aws_region
  default_tags {
    tags = {
      Project     = var.project
      Environment = "prod"
      Owner       = var.owner
      ManagedBy   = "terraform"
    }
  }
}

data "aws_caller_identity" "current" {}

# ---------------------------------------------------------------------------
# Modules — prod uses larger instances and multi-AZ where cost-justified
# ---------------------------------------------------------------------------

module "s3" {
  source      = "../../modules/s3"
  project     = var.project
  environment = "prod"
  owner       = var.owner
  account_id  = data.aws_caller_identity.current.account_id
}

module "vpc" {
  source      = "../../modules/vpc"
  project     = var.project
  environment = "prod"
  owner       = var.owner
  cidr_block  = "10.1.0.0/16"
  # Multi-AZ for prod: 3 AZs for OpenSearch HA
  availability_zones = ["us-east-1a", "us-east-1b", "us-east-1c"]
}

module "ecr" {
  source      = "../../modules/ecr"
  project     = var.project
  environment = "prod"
  owner       = var.owner
}

module "sns" {
  source       = "../../modules/sns"
  project      = var.project
  environment  = "prod"
  owner        = var.owner
  alert_emails = var.alert_emails
}

module "iam" {
  source      = "../../modules/iam"
  project     = var.project
  environment = "prod"
  owner       = var.owner

  github_org            = var.github_org
  github_repo           = var.github_repo
  ecr_repository_arn    = module.ecr.grafana_repository_arn
  opensearch_domain_arn = module.opensearch.domain_arn
  raw_logs_bucket_arn   = module.s3.raw_logs_bucket_arn
  tf_state_bucket       = module.s3.tf_state_bucket
  tf_lock_table         = module.s3.tf_lock_table
  secret_arns           = [aws_secretsmanager_secret.grafana_admin.arn]
}

module "opensearch" {
  source      = "../../modules/opensearch"
  project     = var.project
  environment = "prod"
  owner       = var.owner

  vpc_id              = module.vpc.vpc_id
  isolated_subnet_ids = module.vpc.isolated_subnet_ids
  master_user_arn     = module.iam.data_loader_role_arn

  # Prod: larger instance, replicas enabled, multi-AZ
  instance_type  = var.opensearch_instance_type   # t3.medium.search default
  instance_count = var.opensearch_instance_count  # 2 default
  volume_size_gb = var.opensearch_volume_size_gb  # 50GB default

  allowed_security_group_ids = [module.grafana.grafana_sg_id]
}

module "grafana" {
  source      = "../../modules/grafana"
  project     = var.project
  environment = "prod"
  owner       = var.owner

  vpc_id                   = module.vpc.vpc_id
  public_subnet_ids        = module.vpc.public_subnet_ids
  private_subnet_ids       = module.vpc.private_subnet_ids
  ecs_execution_role_arn   = module.iam.ecs_execution_role_arn
  ecs_task_role_arn        = module.iam.ecs_task_role_arn
  ecr_repository_url       = module.ecr.grafana_repository_url
  grafana_image_tag        = var.grafana_image_tag
  grafana_domain           = var.grafana_domain
  acm_certificate_arn      = var.acm_certificate_arn
  grafana_admin_secret_arn = aws_secretsmanager_secret.grafana_admin.arn
}

# ---------------------------------------------------------------------------
# Grafana Admin Secret
# ---------------------------------------------------------------------------
resource "aws_secretsmanager_secret" "grafana_admin" {
  name                    = "${var.project}/prod/grafana-admin"
  recovery_window_in_days = 7  # 7-day safety window in prod
}

resource "aws_secretsmanager_secret_version" "grafana_admin" {
  secret_id = aws_secretsmanager_secret.grafana_admin.id
  secret_string = jsonencode({
    password = var.grafana_admin_password
  })
}

# ---------------------------------------------------------------------------
# Outputs
# ---------------------------------------------------------------------------
output "opensearch_endpoint"     { value = module.opensearch.endpoint }
output "grafana_alb_dns"         { value = module.grafana.alb_dns_name }
output "ecr_repository_url"      { value = module.ecr.grafana_repository_url }
output "data_loader_role_arn"    { value = module.iam.data_loader_role_arn }
output "github_actions_role_arn" { value = module.iam.github_actions_role_arn }
output "sns_topic_arn"           { value = module.sns.topic_arn }
output "raw_logs_bucket"         { value = module.s3.raw_logs_bucket }
