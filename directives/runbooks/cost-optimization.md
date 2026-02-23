# Runbook: Cost Optimization

## Monthly Cost Baseline (Dev Environment)

| Resource | Config | Monthly Cost |
|---|---|---|
| OpenSearch Service | t3.small.search, 10GB gp3, 1 node | ~$30 |
| ECS Fargate (Grafana) | 0.25 vCPU, 512MB, always-on | ~$9 |
| ALB | 1 ALB, ~1GB data processed | ~$17 |
| NAT Gateway | 1 NAT, ~1GB data | ~$35 |
| S3 (state + archive) | <5GB total | ~$1 |
| ECR | <1GB stored | ~$0.10 |
| CloudWatch Logs | ~5GB/month | ~$2.50 |
| SNS | <1M requests | ~$0 |
| ACM | Free | $0 |
| **Total** | | **~$95–107/month** |

**Largest cost driver: NAT Gateway (~33% of bill).** See optimization steps below.

---

## Strategy 1: Stop Resources When Not Presenting

The biggest savings come from stopping compute resources between demos.

### Stop OpenSearch domain

```bash
# Domains cannot be "stopped" — only deleted or left running.
# Instead, use the --start-time option to schedule a CloudWatch event to delete:
# Or: scale down to single-node and reduce to minimum volume (10GB minimum).
# Cheapest always-on option is t3.small.search (~$30/month).
```

### Stop Grafana ECS service (saves ~$9/month when idle)

```bash
# Scale Fargate service to 0 tasks (free when stopped)
aws ecs update-service \
  --cluster botsv2-dev \
  --service grafana \
  --desired-count 0 \
  --region us-east-1

# Restart before a demo
aws ecs update-service \
  --cluster botsv2-dev \
  --service grafana \
  --desired-count 1 \
  --region us-east-1

# Wait for stabilization
aws ecs wait services-stable \
  --cluster botsv2-dev \
  --services grafana \
  --region us-east-1
```

**Estimated savings: ~$9/month if stopped for 3 weeks out of 4.**

---

## Strategy 2: Eliminate NAT Gateway (Largest Lever)

NAT Gateway costs ~$0.045/GB processed + $0.045/hour. It is required for private subnet
resources to reach the internet (ECR pull, AWS APIs, S3).

### Option A: Use VPC Endpoints (Recommended)

Already included in the Terraform VPC module:
- S3 Gateway endpoint (free)
- Add Interface endpoints for ECR and CloudWatch Logs (~$7.50/endpoint/month each)

**Cost trade-off:** 2 interface endpoints (~$15/month) vs. NAT Gateway (~$35/month) =
**save $20/month** if data processed through NAT is low.

### Option B: Move Grafana to public subnet

If Grafana does not need to access any private resources, move the ECS service to the
public subnet (has direct internet access via IGW — no NAT charges).

Update `terraform/environments/dev/main.tf`:
```hcl
module "grafana" {
  ...
  subnet_ids = module.vpc.public_subnet_ids   # was: private_subnet_ids
  assign_public_ip = true
}
```

**Trade-off:** Slightly reduced network isolation. Acceptable for dev/demo.

---

## Strategy 3: Right-Size OpenSearch

For a demo/portfolio use case with ~1500 events, the compute requirements are minimal.

| Instance | vCPU | RAM | Cost/month | Suitable for |
|---|---|---|---|---|
| t3.small.search | 2 | 2GB | ~$30 | Demo, < 1M docs |
| t3.medium.search | 2 | 4GB | ~$60 | Dev, 1–10M docs |
| m6g.large.search | 2 | 8GB | ~$110 | Production |

For the sample dataset (1500 events), `t3.small.search` is sufficient.

Check current cluster metrics before resizing:
```bash
aws cloudwatch get-metric-statistics \
  --namespace AWS/ES \
  --metric-name CPUUtilization \
  --dimensions Name=DomainName,Value=botsv2-dev Name=ClientId,Value=$(aws sts get-caller-identity --query Account --output text) \
  --start-time $(date -u -v-7d +%Y-%m-%dT%H:%M:%SZ) \
  --end-time $(date -u +%Y-%m-%dT%H:%M:%SZ) \
  --period 86400 \
  --statistics Average \
  --region us-east-1
```

If CPU average < 10%, the instance is over-provisioned.

---

## Strategy 4: Reduce CloudWatch Log Retention

Default CloudWatch log retention is unlimited. Set to 7 days for dev:

```hcl
# In terraform/modules/grafana/main.tf
resource "aws_cloudwatch_log_group" "grafana" {
  name              = "/ecs/botsv2-grafana-dev"
  retention_in_days = 7    # was: 30
}
```

**Savings:** ~$0.50–2/month. Small but easy.

---

## Strategy 5: S3 Intelligent-Tiering

Raw log archives in S3 are configured with Intelligent-Tiering (already in Terraform).
Verify the lifecycle rule is active:

```bash
aws s3api get-bucket-lifecycle-configuration \
  --bucket ${LOG_ARCHIVE_BUCKET} \
  --region us-east-1
```

Expected: lifecycle rule with `INTELLIGENT_TIERING` transition after 0 days (immediate).

---

## Monitoring Costs

### AWS Budget Alert (required — do not skip)

```bash
aws budgets create-budget \
  --account-id $(aws sts get-caller-identity --query Account --output text) \
  --budget '{
    "BudgetName": "botsv2-dev-monthly",
    "BudgetLimit": {"Amount": "120", "Unit": "USD"},
    "TimeUnit": "MONTHLY",
    "BudgetType": "COST"
  }' \
  --notifications-with-subscribers '[
    {
      "Notification": {
        "NotificationType": "ACTUAL",
        "ComparisonOperator": "GREATER_THAN",
        "Threshold": 80,
        "ThresholdType": "PERCENTAGE"
      },
      "Subscribers": [{"SubscriptionType": "EMAIL", "Address": "YOUR_EMAIL"}]
    }
  ]'
```

### View current month spend by service

```bash
aws ce get-cost-and-usage \
  --time-period Start=$(date +%Y-%m-01),End=$(date +%Y-%m-%d) \
  --granularity MONTHLY \
  --metrics BlendedCost \
  --group-by Type=DIMENSION,Key=SERVICE \
  --query 'ResultsByTime[0].Groups[?Metrics.BlendedCost.Amount > `1`].[Keys[0], Metrics.BlendedCost.Amount]' \
  --output table
```

---

## Teardown (Full Cost Elimination)

To completely stop all charges:

```bash
# 1. Save any data you want to keep
curl -s "${OPENSEARCH_ENDPOINT}/botsv2-*/_search?size=10000" > .tmp/data-backup.json

# 2. Destroy all infrastructure
cd terraform/environments/dev
terraform destroy -auto-approve

# 3. Delete S3 buckets (empty first — Terraform cannot delete non-empty buckets)
aws s3 rm s3://${LOG_ARCHIVE_BUCKET} --recursive
aws s3 rm s3://${TERRAFORM_STATE_BUCKET} --recursive
terraform destroy -auto-approve  # run again to remove now-empty buckets
```

**After teardown: $0/month.**

To restore: `terraform apply` followed by `python execution/load_botsv2.py --sample`.
