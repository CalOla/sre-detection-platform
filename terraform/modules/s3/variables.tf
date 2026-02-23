variable "project"     { type = string }
variable "environment" { type = string }
variable "owner"       { type = string }

variable "account_id" {
  description = "AWS account ID (used in globally-unique bucket names)"
  type        = string
}
