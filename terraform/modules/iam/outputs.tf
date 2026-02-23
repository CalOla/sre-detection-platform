output "github_actions_role_arn" { value = aws_iam_role.github_actions_deploy.arn }
output "ecs_execution_role_arn"  { value = aws_iam_role.ecs_execution.arn }
output "ecs_task_role_arn"       { value = aws_iam_role.ecs_task.arn }
output "data_loader_role_arn"    { value = aws_iam_role.data_loader.arn }
