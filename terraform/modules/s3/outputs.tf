output "tf_state_bucket" { value = aws_s3_bucket.tf_state.id }
output "tf_lock_table"   { value = aws_dynamodb_table.tf_lock.name }
output "raw_logs_bucket" { value = aws_s3_bucket.raw_logs.id }
output "raw_logs_bucket_arn" { value = aws_s3_bucket.raw_logs.arn }
