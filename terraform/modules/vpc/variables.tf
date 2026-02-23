variable "project" {
  description = "Project name used in all resource tags and names"
  type        = string
}

variable "environment" {
  description = "Deployment environment (dev, staging, prod)"
  type        = string
}

variable "owner" {
  description = "Team or individual responsible for this infrastructure"
  type        = string
}

variable "cost_center" {
  description = "Cost center tag for AWS Cost Explorer grouping"
  type        = string
  default     = "engineering"
}

variable "cidr_block" {
  description = "VPC CIDR block"
  type        = string
  default     = "10.0.0.0/16"
}

variable "availability_zones" {
  description = "List of AZs to deploy into (2 minimum for ALB)"
  type        = list(string)
  default     = ["us-east-1a", "us-east-1b"]
}
