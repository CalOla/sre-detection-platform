variable "project"     { type = string }
variable "environment" { type = string }
variable "owner"       { type = string }

variable "github_org"  { type = string; description = "GitHub organization name" }
variable "github_repo" { type = string; description = "GitHub repository name" }

variable "ecr_repository_arn"   { type = string; default = "*" }
variable "opensearch_domain_arn" { type = string; default = "*" }
variable "raw_logs_bucket_arn"   { type = string; default = "*" }
variable "tf_state_bucket"       { type = string; default = "" }
variable "tf_lock_table"         { type = string; default = "" }

variable "secret_arns" {
  type    = list(string)
  default = []
  description = "Secrets Manager ARNs that ECS tasks may read"
}
