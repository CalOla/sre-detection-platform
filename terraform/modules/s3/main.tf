terraform {
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.0" }
  }
}

locals {
  common_tags = {
    Project     = var.project
    Environment = var.environment
    Owner       = var.owner
    ManagedBy   = "terraform"
  }
}

# ---------------------------------------------------------------------------
# Terraform State Bucket (bootstrap — created first, referenced in backend config)
# ---------------------------------------------------------------------------
resource "aws_s3_bucket" "tf_state" {
  bucket        = "${var.project}-${var.environment}-tf-state-${var.account_id}"
  force_destroy = false
  tags          = merge(local.common_tags, { Name = "Terraform state", Purpose = "terraform-state" })
}

resource "aws_s3_bucket_versioning" "tf_state" {
  bucket = aws_s3_bucket.tf_state.id
  versioning_configuration { status = "Enabled" }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "tf_state" {
  bucket = aws_s3_bucket.tf_state.id
  rule {
    apply_server_side_encryption_by_default { sse_algorithm = "AES256" }
  }
}

resource "aws_s3_bucket_public_access_block" "tf_state" {
  bucket                  = aws_s3_bucket.tf_state.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# ---------------------------------------------------------------------------
# DynamoDB table for Terraform state locking
# ---------------------------------------------------------------------------
resource "aws_dynamodb_table" "tf_lock" {
  name         = "${var.project}-${var.environment}-tf-lock"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "LockID"
  attribute {
    name = "LockID"
    type = "S"
  }
  tags = merge(local.common_tags, { Name = "Terraform state lock" })
}

# ---------------------------------------------------------------------------
# Raw Log Archive Bucket (BOTSv2 events + future log sources)
# ---------------------------------------------------------------------------
resource "aws_s3_bucket" "raw_logs" {
  bucket        = "${var.project}-${var.environment}-raw-logs-${var.account_id}"
  force_destroy = var.environment != "prod"
  tags          = merge(local.common_tags, { Name = "Raw log archive", Purpose = "log-archive" })
}

resource "aws_s3_bucket_intelligent_tiering_configuration" "raw_logs" {
  bucket = aws_s3_bucket.raw_logs.id
  name   = "entire-bucket"
  tiering {
    access_tier = "DEEP_ARCHIVE_ACCESS"
    days        = 180
  }
  tiering {
    access_tier = "ARCHIVE_ACCESS"
    days        = 90
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "raw_logs" {
  bucket = aws_s3_bucket.raw_logs.id
  rule {
    apply_server_side_encryption_by_default { sse_algorithm = "AES256" }
  }
}

resource "aws_s3_bucket_public_access_block" "raw_logs" {
  bucket                  = aws_s3_bucket.raw_logs.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "raw_logs" {
  bucket = aws_s3_bucket.raw_logs.id
  rule {
    id     = "intelligent-tiering"
    status = "Enabled"
    transition {
      days          = 30
      storage_class = "INTELLIGENT_TIERING"
    }
    filter { prefix = "" }
  }
}
