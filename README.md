# SRE Detection Engineering Platform

> Security observability platform that ingests 70GB of BOTSv2 attack logs into AWS OpenSearch, applies Sigma detection rules across three attack campaigns, and surfaces everything through Grafana dashboards with automated alerting.

[![CI](https://github.com/YOUR_ORG/sre-detection-platform/actions/workflows/test.yml/badge.svg)](https://github.com/YOUR_ORG/sre-detection-platform/actions/workflows/test.yml)
[![Coverage](https://codecov.io/gh/YOUR_ORG/sre-detection-platform/badge.svg)](https://codecov.io/gh/YOUR_ORG/sre-detection-platform)
[![Python 3.11](https://img.shields.io/badge/python-3.11-blue.svg)](https://python.org)
[![Terraform](https://img.shields.io/badge/IaC-Terraform-purple.svg)](https://terraform.io)

## What It Does

The platform ingests the [Splunk Boss of the SOC v2 (BOTSv2)](https://github.com/splunk/botsv2) dataset — 70GB of heterogeneous enterprise logs containing normal traffic alongside brute force, cryptomining, and malware attack campaigns. A Python ETL pipeline parses six log sourcetypes (Windows Event Log, Sysmon, Suricata IDS, DNS, HTTP, and firewall), validates each event against strict Pydantic schemas, and bulk-loads them into AWS OpenSearch Service. Eight Sigma detection rules (the open standard for portable SIEM rules) are compiled to OpenSearch Query DSL and evaluated continuously by Grafana, which fires alerts to SNS when thresholds are crossed. All infrastructure is declared in Terraform and deployed via GitHub Actions with OIDC authentication.

## Architecture

```
  BOTSv2 Dataset (70GB)        AWS (us-east-1)
  ─────────────────────   ────────────────────────────────────────────────────

  ┌──────────────────┐    ┌────────────┐    ┌───────────────────────────────┐
  │  wineventlog     │    │  S3 Bucket │    │   AWS OpenSearch Service      │
  │  sysmon          │───►│  (raw log  │───►│   t3.small.search  10GB gp3   │
  │  suricata        │    │  archive)  │    │                               │
  │  stream:dns      │    └────────────┘    │   botsv2-wineventlog-2017.08  │
  │  stream:http     │                      │   botsv2-sysmon-2017.08       │
  │  pan:traffic     │    Python ETL        │   botsv2-suricata-2017.08     │
  └──────────────────┘    execution/        │   botsv2-stream-*-2017.08     │
                          load_botsv2.py    │   botsv2-pan-traffic-2017.08  │
                          src/parsers/      └───────────────┬───────────────┘
                          src/models/                       │
                                                            ▼
  Sigma Rules                               ┌───────────────────────────────┐
  ──────────────                            │   ECS Fargate — Grafana OSS   │
  sigma_rules/                              │                               │
  ┌────────────────┐   Detection Engine     │  ┌──────────────────────────┐ │
  │ brute_force/   │──►src/detections/     │  │ Security Overview         │ │
  │ cryptomining/  │   opensearch_          │  │ Brute Force Investigation │ │
  │ malware/       │   translator.py        │  │ Cryptomining Hunting      │ │
  └────────────────┘                        │  │ Malware & Lateral Move.   │ │
                                            │  └──────────────────────────┘ │
  execution/compile_sigma.py                └──────────────┬────────────────┘
  (Sigma YAML → OpenSearch DSL)                            │ Alerts
                                                           ▼
                                            ┌───────────────────────────────┐
  GitHub Actions CI/CD                      │  SNS Topic → Email / Slack    │
  ─────────────────────                     │  with runbook_url annotation  │
  test.yml  deploy-dev.yml                  └───────────────────────────────┘
  deploy-prod.yml (manual gate)
  OIDC auth — no long-lived keys
```

## Tech Stack

| Component | Technology | Why |
|---|---|---|
| Log storage & search | [AWS OpenSearch Service](https://aws.amazon.com/opensearch-service/) 2.13 | Industry-standard SIEM backend; direct Sigma translation target |
| Dashboards | [Grafana OSS](https://grafana.com/) 10.4 on ECS Fargate | SRE industry standard; native OpenSearch data source |
| Data models | [Pydantic](https://docs.pydantic.dev/) v2 | Schema validation catches malformed events before they corrupt mappings |
| ETL pipeline | Python 3.11 + [opensearch-py](https://github.com/opensearch-project/opensearch-py) | Portfolio-legible; streaming NDJSON reads handle 70GB without loading into memory |
| Detection rules | [Sigma](https://sigmahq.io/) YAML | Open standard; portable to any SIEM; demonstrates rule-writing depth |
| IaC | [Terraform](https://terraform.io/) 1.8 (modules pattern) | Most recognized IaC tool; state in S3 + DynamoDB lock |
| CI/CD | [GitHub Actions](https://github.com/features/actions) + OIDC | AWS auth with no long-lived credentials |
| Local dev | [Docker Compose](https://docs.docker.com/compose/) + LocalStack | Zero-cost; full stack available in one command |
| Alerting | Grafana Alerts → AWS SNS | Managed delivery; runbook URLs in every alert annotation |

## Prerequisites

- Python 3.11+
- Docker Desktop (for local dev)
- AWS CLI v2, configured with a profile that has permissions to deploy the Terraform modules
- Terraform 1.8+
- `gh` CLI (for PR workflows)

## Getting Started (Local)

```bash
# 1. Clone and install
git clone https://github.com/YOUR_ORG/sre-detection-platform.git
cd sre-detection-platform
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

# 2. Start local stack (OpenSearch + Grafana + LocalStack)
docker compose up -d

# 3. Create OpenSearch indices with correct mappings
python execution/setup_opensearch.py --env local

# 4. Generate and load sample data (~1,500 synthetic events)
python execution/generate_sample_data.py --output-dir data/sample/
python execution/load_botsv2.py --input-dir data/sample/ --sample

# 5. Compile Sigma rules to OpenSearch Query DSL
python execution/compile_sigma.py --rules-dir sigma_rules/ --output-dir .tmp/compiled_rules/

# 6. Provision Grafana dashboards and alerts
python execution/setup_grafana.py --env local
python execution/deploy_alerts.py --env local

# 7. Open Grafana at http://localhost:3000 (admin/admin in dev)
#    Navigate to Dashboards → Security Overview
```

## Loading the Full 70GB Dataset

The full BOTSv2 dataset requires a free account at [Splunk's download page](https://github.com/splunk/botsv2).

```bash
# Download and extract
tar -xzf botsv2_data_set.tgz -C /tmp/botsv2/

# Upload raw events to S3 for archival (optional)
aws s3 sync /tmp/botsv2/ s3://YOUR-BUCKET/raw/botsv2/ --storage-class INTELLIGENT_TIERING

# Load into OpenSearch (run from EC2 in same region to avoid NAT Gateway costs)
python execution/load_botsv2.py --input-dir /tmp/botsv2/ --batch-size 2000
```

Loading from the same AWS region as OpenSearch achieves ~1,000–2,000 events/second throughput.

## Deployment (AWS)

```bash
# Bootstrap Terraform state infrastructure (first time only)
cd terraform/environments/dev
terraform init
terraform apply -target=module.s3

# Deploy full dev environment
terraform apply

# Validate deployment
python execution/health_check.py --env dev

# Load sample data into dev
python execution/load_botsv2.py --input-dir data/sample/ --sample \
  --opensearch-endpoint $(terraform output -raw opensearch_endpoint)
```

See [directives/deployments/deploy-dev.md](directives/deployments/deploy-dev.md) for the complete SOP.

## Project Structure

```
.
├── execution/              # Layer 3: Deterministic scripts (entry points)
│   ├── load_botsv2.py      # Bulk loader: parse → validate → index
│   ├── generate_sample_data.py  # Synthetic BOTSv2-schema event generator
│   ├── setup_opensearch.py # Create indices, mappings, ILM policies
│   ├── compile_sigma.py    # Sigma YAML → OpenSearch Query DSL
│   ├── setup_grafana.py    # Push dashboards via Grafana HTTP API
│   ├── deploy_alerts.py    # Create alert rules + SNS contact points
│   └── health_check.py     # Validate full stack operational
│
├── src/                    # Application source (imported by execution/)
│   ├── parsers/            # One parser per BOTSv2 sourcetype
│   ├── models/             # Pydantic schemas for each event type
│   ├── detections/         # Sigma translator, detection engine, alert manager
│   └── opensearch_client.py
│
├── sigma_rules/            # Sigma detection rules (YAML)
│   ├── brute_force/        # Windows 4625, HTTP 401, SSH failures
│   ├── cryptomining/       # Mining pool DNS, mining ports, high CPU
│   └── malware/            # Suspicious PowerShell, PsExec, lateral movement
│
├── dashboards/             # Grafana dashboard JSON (provisioned programmatically)
├── data/sample/            # ~1,500 synthetic events for CI and demo
├── terraform/              # IaC (modules + environments/dev + environments/prod)
├── tests/                  # pytest: unit (52 tests), integration, e2e
├── directives/             # Layer 1: SOPs, runbooks, ADRs
│   ├── architecture/       # ADR-001 (stack), ADR-002 (pipeline)
│   ├── incidents/          # Runbooks: brute force, cryptomining, malware
│   └── runbooks/           # Ops: index rotation, pipeline failure, cost optimization
└── .github/workflows/      # test.yml, deploy-dev.yml, deploy-prod.yml
```

## Testing

```bash
# Unit tests (52 tests, no external dependencies)
pytest tests/unit/ -v

# Integration tests (requires docker compose up -d)
pytest tests/integration/ -v

# E2E smoke tests (requires deployed environment)
GRAFANA_URL=https://your-grafana.example.com pytest tests/e2e/ -v -k smoke
```

Test pyramid: 70% unit (parser logic, model validation, Sigma translation), 20% integration (OpenSearch client, bulk loader against LocalStack), 10% e2e (full pipeline against dev environment).

## Detection Rules

| Rule | Sourcetype | Trigger | MITRE ATT&CK |
|---|---|---|---|
| Windows Failed Logon Burst | wineventlog | ≥10 EventCode 4625 from one IP in 5 min | T1110.001 |
| Web Application Brute Force | iis | ≥20 HTTP 401 from one IP in 2 min | T1110.003 |
| SSH Failed Authentication | stream:ssh | ≥15 SSH failures in 5 min | T1110.001 |
| Mining Pool DNS Query | stream:dns | Query to known mining pool domain | T1496 |
| Mining Port Connection | sysmon | EID 3 outbound to ports 3333/4444/5555/7777 | T1496 |
| Sustained High CPU | perfmon | CPU >90% for 10+ minutes | T1496 |
| PowerShell Encoded Command | sysmon | EID 1: -EncodedCommand from suspicious parent | T1059.001 |
| PsExec Lateral Movement | sysmon | EID 1/3: psexec.exe execution or SMB connection | T1570 |

## Security Considerations

- **Secrets**: Never in code. All credentials loaded from AWS Secrets Manager at runtime; local dev uses `.env` (gitignored).
- **IAM**: All roles follow least-privilege. No `*` actions or resources in any policy. GitHub Actions authenticates via OIDC — no long-lived access keys.
- **Network**: OpenSearch in isolated subnets; only ECS task SG and data-loader SG allowed inbound on 443. No direct internet access to OpenSearch.
- **Container**: Grafana runs as non-root UID 472. Image pinned to exact version tag (`grafana:10.4.3`) — never `latest` in deployment.
- **Encryption**: OpenSearch encrypt-at-rest (KMS) + node-to-node encryption + TLS 1.2+ enforced. S3 buckets server-side encrypted.
- **Audit**: CloudTrail enabled. OpenSearch slow query logs to CloudWatch. All ECS container logs to CloudWatch Logs.

See [directives/security.md](directives/security.md) for complete standards.

## Cost Analysis

Estimated monthly cost for the demo deployment (us-east-1, always-on):

| Component | Spec | Monthly |
|---|---|---|
| OpenSearch Service | t3.small.search, 1 node, 10GB gp3 | $27 |
| ECS Fargate (Grafana) | 0.5 vCPU, 1GB, 24/7 | $18 |
| Application Load Balancer | Low traffic | $20 |
| NAT Gateway | 1 AZ, minimal data | $35 |
| S3 (logs + state) | ~5GB Intelligent-Tiering | $1 |
| CloudWatch Logs | ECS + OpenSearch | $3 |
| Secrets Manager | 3 secrets | $2 |
| ACM + ECR | — | Free / $1 |
| **Total** | | **~$107/month** |

**Cost reduction:** Stop OpenSearch and ECS when not presenting → ~$45/month (S3 + NAT Gateway baseline only). See [directives/runbooks/cost-optimization.md](directives/runbooks/cost-optimization.md) for the teardown/startup procedure.

## Contributing

Branch strategy: `main` (production, protected) → `dev` (integration) → `feature/*` / `fix/*` / `infra/*`.

```
feat(detection): add SSH brute force sigma rule
fix(parser): handle missing IpAddress field in wineventlog
infra(opensearch): increase EBS volume to 20GB for prod
```

Pull requests to `main` require: all CI checks green + manual reviewer approval. See [directives/deployments/deploy-prod.md](directives/deployments/deploy-prod.md).
