variable "project"     { type = string }
variable "environment" { type = string }
variable "owner"       { type = string }

variable "vpc_id" {
  description = "VPC ID from the vpc module"
  type        = string
}

variable "isolated_subnet_ids" {
  description = "Isolated subnet IDs for OpenSearch (no internet access)"
  type        = list(string)
}

variable "allowed_security_group_ids" {
  description = "SG IDs allowed to reach OpenSearch on 443 (ECS tasks, data loader)"
  type        = list(string)
  default     = []
}

variable "master_user_arn" {
  description = "IAM role ARN that becomes the OpenSearch master user (fine-grained access control)"
  type        = string
}

variable "instance_type" {
  description = "OpenSearch instance type (t3.small.search for dev, t3.medium.search for prod)"
  type        = string
  default     = "t3.small.search"
}

variable "instance_count" {
  description = "Number of data nodes (1 for dev, 2+ for prod)"
  type        = number
  default     = 1
}

variable "volume_size_gb" {
  description = "EBS volume size in GB (10 for dev, 50 for prod)"
  type        = number
  default     = 10
}
