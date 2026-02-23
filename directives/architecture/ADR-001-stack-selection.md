# ADR-001: Technology Stack Selection
Date: 2026-02-21
Status: Accepted

## Context

We need a security analytics platform that:
- Stores and searches 70GB of heterogeneous BOTSv2 security logs
- Runs detection rules against the data in near-real-time
- Visualizes attack patterns in interactive dashboards
- Deploys on AWS (stack constraint)
- Serves as a portfolio demo for SRE and DevOps engineering roles

The system must be operable by a single engineer and cost-conscious at demo scale.

## Decision

| Component | Choice |
|---|---|
| Log storage & search | AWS OpenSearch Service (t3.small.search, 10GB gp3, single-node for dev) |
| Visualization | Grafana OSS 10.4 on ECS Fargate |
| Data pipeline | Python + opensearch-py bulk helpers + S3 raw archive |
| Detection rules | Sigma YAML → OpenSearch Query DSL |
| IaC | Terraform 1.8, modules pattern, state in S3 + DynamoDB lock |
| CI/CD | GitHub Actions + OIDC (no long-lived AWS keys) |
| Local dev | Docker Compose (OpenSearch single-node + Grafana + LocalStack) |

## Consequences

### Positive
- OpenSearch is the direct Elasticsearch successor and underpins most enterprise SIEM tools. Proficiency here directly maps to Splunk, Elastic SIEM, and AWS Security Lake workflows.
- Sigma rules translate directly to OpenSearch Query DSL — the detection engineering story is coherent end-to-end.
- Grafana is the industry-standard SRE visualization tool. Has a native OpenSearch data source plugin. More recognizable than OpenSearch Dashboards in a portfolio context.
- Python bulk loader is transparent, testable, and portfolio-legible. Streaming NDJSON reads handle 70GB without loading into memory.
- Terraform is the most recognized IaC tool in SRE/DevOps job descriptions.
- OIDC auth eliminates the security antipattern of long-lived CI credentials.

### Negative / Trade-offs
- Single-node OpenSearch (t3.small.search) has ~1GB JVM heap. Complex multi-level aggregations will be slow. Acceptable at demo scale; production sizing is documented in `directives/infrastructure/opensearch-sizing.md`.
- No native Sigma correlation rules in OpenSearch. Only event-count thresholds supported currently. Full correlation would require an additional detection layer (e.g., Elastic Security's EQL or AWS Security Lake + Athena).
- Grafana alerting on OpenSearch requires the `grafana-opensearch-datasource` plugin. This is included in `Dockerfile.grafana` to ensure reproducibility.
- ALB adds ~$20/month fixed cost to provide HTTPS to Grafana. Alternative: SSH tunnel for demo access, saving $20/month but losing the public URL.

## Alternatives Considered

### S3 + Athena
- **Pro**: Very cheap for 70GB at rest (~$1.50/month). No operational overhead.
- **Con**: Query latency (seconds to minutes) makes real-time dashboards impractical.
- **Con**: No native Sigma translation path. Detection engineering story is lost.
- **Rejected**: Does not demonstrate real-time SIEM engineering skills.

### CloudWatch Logs + CloudWatch Dashboards
- **Pro**: Native AWS, serverless, no clusters to manage.
- **Con**: No Sigma translation. Detection rules must be written as CloudWatch Logs Insights queries — less transferable skill demonstration.
- **Con**: CloudWatch dashboards are not Grafana. Weaker portfolio signal for SRE roles.
- **Con**: Data must be in CloudWatch format; significant reformatting required.
- **Rejected**: Weaker portfolio story with higher data ingestion cost at 70GB scale.

### Elastic Cloud (Elastic SIEM)
- **Pro**: Native SIEM with excellent Sigma support via detection-rules repo.
- **Con**: Not AWS-native. Violates the AWS-only stack constraint.
- **Rejected**: Stack constraint.

### OpenSearch Dashboards (instead of Grafana)
- **Pro**: Native to OpenSearch, no additional service.
- **Con**: Less recognizable in SRE roles. Grafana is the industry-standard dashboard tool.
- **Rejected**: Weaker portfolio signal.

## Cost Implications

Dev deployment: ~$107/month always-on. When stopped (OpenSearch + ECS off between sessions): ~$45/month. Full cost analysis in README.md.
