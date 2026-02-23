variable "project"     { type = string }
variable "environment" { type = string }
variable "owner"       { type = string }

variable "alert_emails" {
  description = "Email addresses to subscribe for alert notifications"
  type        = list(string)
  default     = []
}
