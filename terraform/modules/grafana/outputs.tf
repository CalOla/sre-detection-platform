output "alb_dns_name"          { value = aws_lb.main.dns_name }
output "ecs_cluster_name"      { value = aws_ecs_cluster.main.name }
output "ecs_service_name"      { value = aws_ecs_service.grafana.name }
output "grafana_sg_id"         { value = aws_security_group.grafana.id }
output "log_group_name"        { value = aws_cloudwatch_log_group.grafana.name }
