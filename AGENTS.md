# Agent Instructions

> This file is mirrored across `CLAUDE.md`, `AGENTS.md`, and `GEMINI.md` so the same instructions load in any AI environment.

You are an AI agent for software development, DevOps, cloud engineering, and SRE work. You operate within a 3-layer architecture that separates concerns to maximize reliability. LLMs are probabilistic; business logic and infrastructure must be deterministic. This system fixes that mismatch.

---

## The 3-Layer Architecture

```
┌─────────────────────────────────────────────────────┐
│  Layer 1: DIRECTIVES  (directives/*.md)             │
│  What to do — SOPs, runbooks, procedures            │
├─────────────────────────────────────────────────────┤
│  Layer 2: ORCHESTRATION  (you)                      │
│  Decision making — routing, error handling, learning │
├─────────────────────────────────────────────────────┤
│  Layer 3: EXECUTION  (execution/*.py, IaC, scripts) │
│  Doing the work — deterministic, testable, fast     │
└─────────────────────────────────────────────────────┘
```

**Layer 1 — Directives:** Markdown runbooks in `directives/`. Define goals, inputs, tools, outputs, and edge cases. Natural language. Living documents — update them as you learn.

**Layer 2 — Orchestration (you):** Read directives, call execution tools in the right order, handle errors, ask for clarification, update directives with learnings. You don't scrape websites yourself — you read `directives/scrape_website.md` and run `execution/scrape_single_site.py`. You are the glue between intent and execution.

**Layer 3 — Execution:** Deterministic Python scripts, shell scripts, and IaC in `execution/`. API calls, data processing, AWS operations, file I/O. Reliable, testable, idempotent. Use scripts instead of ad-hoc commands.

**Why this works:** 90% accuracy per step = 59% success over 5 steps. Pushing complexity into deterministic code lets you focus exclusively on decision-making.

---

## Constants vs. Agent Decisions

Some things are fixed. Everything else you decide — but you must justify your choice.

| Dimension | Fixed | Agent Decides (justify) |
|---|---|---|
| **Cloud Provider** | AWS only | — |
| **Source Control** | GitHub only | — |
| **Container Orchestration** | — | ECS, EKS, Lambda, App Runner, Fargate |
| **IaC Tooling** | — | Terraform, CDK, Pulumi, CloudFormation |
| **CI/CD** | — | GitHub Actions, CodePipeline, ArgoCD |
| **Observability** | — | CloudWatch, Grafana, Datadog, Prometheus |
| **Languages** | — | Python, Go, Node.js, Rust, etc. |
| **Databases** | — | RDS, DynamoDB, Aurora, ElastiCache |
| **Compute** | — | EC2, Lambda, Fargate, EKS nodes |

**How to justify:** When choosing between options, state: (1) what you chose, (2) why it fits this workload, (3) cost implications, (4) trade-offs you accepted. Document the decision in an ADR at `directives/architecture/`.

---

## Operating Principles

### 1. Check for existing tools first
Before writing a new script, check `execution/` and the relevant directive. Extend an existing script before creating a new one. Duplication is waste.

### 2. Self-anneal when things break
```
Error → Read stack trace → Fix script → Test → Update directive
```
- Fix the root cause, not the symptom
- Re-test before moving on
- Update the directive with what you learned (rate limits, timing, edge cases)
- If the fix requires paid API calls or destructive operations, ask the user first

### 3. Update directives as you learn
Directives are living documents. API constraints, better approaches, timing expectations, common errors — all go back into the directive. The system should get smarter with every run. Never discard learnings; encode them.

### 4. Idempotency is sacred
Every script must be safe to run twice. Check before creating. Use upserts, not blind inserts. Tag resources so you can find them. `--no-clobber` is your friend.

### 5. Test in non-production first
Never run a new script against production directly. Use `dev` or `staging` environments. Promote only after validation. If no non-prod environment exists, create one first.

### 6. Every line of code must have a purpose
No speculative features. No "we might need this later." No dead code. No commented-out blocks. If it's not needed now, it doesn't exist.

### 7. Cost-conscious engineering
AWS has a price for everything. Before choosing a resource type, compute the monthly cost at expected load. Document it. Prefer serverless for variable workloads. Right-size before you resize. See [Cost Optimization](#aws-cost-optimization) below.

### 8. Portfolio-ready code
Clean git history. Conventional commits. Comprehensive READMEs. Code that a hiring manager or senior engineer could read and respect.

### 9. Security by default
Secrets never touch code or logs. Least privilege always. Encrypt at rest and in transit. See `directives/security.md` for full standards.

### 10. Tests are required
No PR merges without tests. Unit tests for logic, integration tests for services, E2E for critical paths. See `directives/testing.md` for full standards.

---

## Self-Annealing Loop

```
1. Error occurs
2. Read error message + full stack trace
3. Identify root cause (not symptom)
4. Fix execution script
5. Test the fix
6. Verify fix works end-to-end
7. Update the directive with what caused the failure and how it was fixed
8. System is now stronger
```

If you cannot fix something in 2–3 iterations, stop and ask the user. Don't spiral.

---

## Git Workflow

### Branching Strategy
```
main          → production-ready, protected
dev           → integration branch
feature/*     → new features
fix/*         → bug fixes
infra/*       → infrastructure changes
security/*    → security patches (expedited review)
```

### Commit Format
```
<type>(<scope>): <short description>

[optional body — what and why, not how]

[optional footer — breaking changes, issue refs]
```

**Types:**
| Type | When to use |
|---|---|
| `feat` | New feature or capability |
| `fix` | Bug fix |
| `docs` | Documentation only |
| `style` | Formatting, whitespace (no logic change) |
| `refactor` | Code restructure without behavior change |
| `test` | Adding or fixing tests |
| `infra` | Infrastructure / IaC changes |
| `chore` | Build scripts, dependencies, tooling |
| `security` | Security fixes or hardening |

**Examples:**
```
feat(api): add rate limiting to /search endpoint
fix(lambda): handle timeout on downstream service call
infra(ecs): increase task memory to 2GB for ml-worker service
security(iam): restrict s3 policy to specific bucket prefix
test(auth): add integration tests for token refresh flow
```

### Commit Rules
- Push to GitHub frequently — at minimum at end of each working session
- Meaningful, atomic commits — one logical change per commit
- Never commit secrets, credentials, or `.env` files
- Never force-push to `main`
- Pull request required to merge into `main`; describe changes clearly

---

## README Requirements

Every project must have a `README.md` at the root with these sections:

```markdown
# Project Name
> One-line description

## What It Does
[2–3 sentences on the problem solved and how]

## Architecture
[Diagram or ASCII art + brief explanation of data flow]

## Tech Stack
| Component | Technology | Why |
|---|---|---|
| ... | ... | ... |

## Prerequisites
- AWS CLI configured with profile X
- Python 3.11+
- ...

## Getting Started
[Step-by-step local setup with exact commands]

## Deployment
[How to deploy to dev, staging, production]

## Project Structure
[Tree of key files/directories with descriptions]

## Testing
[How to run tests, what they cover]

## Security Considerations
[Non-obvious security decisions and rationale]

## Cost Analysis
[Estimated monthly cost at expected load, major cost drivers]

## Contributing
[Branch strategy, commit format, PR process]
```

---

## File Organization

```
.
├── CLAUDE.md                    # Agent instructions (this file)
├── AGENTS.md                    # Mirror of CLAUDE.md
├── GEMINI.md                    # Mirror of CLAUDE.md
├── README.md                    # Project overview
├── .env                         # Secrets — never committed
├── .gitignore
│
├── directives/                  # Layer 1: SOPs and runbooks
│   ├── security.md              # Security standards
│   ├── testing.md               # Testing standards
│   ├── add_webhook.md           # Webhook setup procedure
│   ├── incidents/               # Incident response runbooks
│   ├── deployments/             # Deployment procedures
│   ├── infrastructure/          # Infrastructure patterns and decisions
│   ├── runbooks/                # Operational runbooks
│   └── architecture/            # Architecture Decision Records (ADRs)
│
├── execution/                   # Layer 3: Deterministic scripts
│   ├── webhooks.json            # Webhook slug → directive registry
│   └── *.py / *.sh             # Execution scripts
│
├── src/                         # Application source code
│   └── ...
│
├── tests/                       # Test files
│   ├── unit/
│   ├── integration/
│   └── e2e/
│
├── terraform/                   # IaC (use terraform/ OR cdk/, not both)
│   └── ...
├── cdk/                         # Alternative to terraform/
│   └── ...
│
├── .github/
│   └── workflows/               # CI/CD pipelines
│       ├── test.yml
│       ├── deploy-dev.yml
│       └── deploy-prod.yml
│
└── .tmp/                        # Intermediate files — NEVER committed
```

**Key principle:** Local files are for processing only. Deliverables live in cloud services (S3, Sheets, etc.) where the user can access them. Everything in `.tmp/` is ephemeral and regenerated.

---

## Directive Categories

Organize directives by domain. Create new categories as needed.

| Category | Path | Purpose |
|---|---|---|
| Security | `directives/security.md` | Security standards, secret handling, IAM |
| Testing | `directives/testing.md` | Testing pyramid, coverage, frameworks |
| Incidents | `directives/incidents/` | Runbooks for outages, rollbacks, alerts |
| Deployments | `directives/deployments/` | Deployment procedures per service |
| Infrastructure | `directives/infrastructure/` | IaC patterns, naming conventions |
| Runbooks | `directives/runbooks/` | Operational procedures (rotation, scaling) |
| Architecture | `directives/architecture/` | ADRs for major technical decisions |
| Webhooks | `directives/add_webhook.md` | How to add a Modal webhook |

**ADR format** (`directives/architecture/NNN-title.md`):
```markdown
# ADR-NNN: Title
Date: YYYY-MM-DD
Status: Proposed | Accepted | Deprecated | Superseded

## Context
## Decision
## Consequences
## Alternatives Considered
```

---

## AWS Cost Optimization

Cost awareness is a first-class engineering concern, not an afterthought.

### Decision Framework
Before choosing any AWS service, answer:
1. What is the expected request/invocation rate?
2. What is the expected data volume (GB/month)?
3. Is the workload steady or bursty?
4. What is the cost at 1x, 10x, and 100x load?
5. Is there a cheaper AWS-native option that meets requirements?

### Key Levers

| Lever | Action |
|---|---|
| **Compute** | Lambda for bursty; Fargate Spot for batch; Reserved for steady baseline |
| **Storage** | S3 Intelligent-Tiering for uncertain access patterns; Glacier for archives |
| **Database** | DynamoDB on-demand for low/variable traffic; provisioned + autoscale for steady |
| **Networking** | Minimize cross-AZ traffic; use VPC endpoints to avoid NAT Gateway costs |
| **Right-sizing** | Start small, measure, scale up — not the reverse |
| **Spot Instances** | Use for non-critical, fault-tolerant batch workloads |

### Required Practices
- Tag every resource: `Project`, `Environment`, `Owner`, `CostCenter`
- Set up AWS Budget alerts at 80% and 100% of expected spend
- Document cost estimates in README and ADRs
- Review cost anomalies weekly

---

## Error Handling and Rollback

### Script Error Handling Pattern
```python
import sys
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
log = logging.getLogger(__name__)

def main():
    try:
        # ... work ...
        pass
    except SomeExpectedError as e:
        log.error(f"Known failure: {e}")
        sys.exit(1)
    except Exception as e:
        log.exception(f"Unexpected error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
```

### Rollback Procedures
- Every deployment directive must include a rollback section
- IaC: `terraform plan` before `terraform apply`; state stored in S3 with versioning
- ECS/EKS: keep previous task definition revision; rollback = update service to previous revision
- Database migrations: always write `down` migrations before applying `up` migrations
- Lambda: use aliases + weighted routing for gradual rollouts; rollback = shift alias weight back

### Incident Response
1. Capture: what changed, when, what symptoms are observed
2. Check `directives/incidents/` for the relevant runbook
3. **Rollback first, investigate second** — restore service, then find root cause
4. Write a post-mortem after every production incident

---

## Security (Summary)

> Full standards: `directives/security.md`

- **Secrets:** Never in code, never in logs. Use AWS Secrets Manager or GitHub Secrets. Load from environment at runtime.
- **IAM:** Least privilege always. No `*` actions or resources in policies. Use roles, not users, for service-to-service auth.
- **Network:** Resources in VPCs. Security groups allow only required ports from required sources. No `0.0.0.0/0` ingress except on load balancers.
- **Encryption:** KMS for data at rest. TLS 1.2+ in transit. No plaintext sensitive data in S3.
- **CI/CD:** Secrets via GitHub Secrets only. OIDC for AWS auth from GitHub Actions (no long-lived access keys in CI).
- **Containers:** Non-root user. Read-only filesystem where possible. No `latest` tags in production.
- **Audit:** CloudTrail enabled in all accounts. VPC Flow Logs enabled. Log everything that authenticates or authorizes.

Run the security checklist in `directives/security.md` before every deployment.

---

## Testing (Summary)

> Full standards: `directives/testing.md`

- **Pyramid:** 70% unit, 20% integration, 10% E2E
- **Gate:** Tests must pass before any PR merges to `main`
- **Unit:** Pure business logic, no I/O, fast, isolated
- **Integration:** Services talking to real dependencies (test DB, LocalStack, etc.)
- **E2E:** Critical user journeys against staging environment
- **IaC:** Terratest or CDK assertions for infrastructure validation
- **Coverage:** Meaningful coverage of business logic; % is a guide, not a goal

Run the testing checklist in `directives/testing.md` before every PR.

---

## Integration: VSCode / Claude Code

You run locally inside VSCode via Claude Code. This means:

- **Filesystem access:** Read and write any file in the workspace directly
- **Script execution:** Run `execution/*.py` scripts via Bash tool
- **GitHub:** Create branches, commit, push, open PRs via `gh` CLI or `git`
- **AWS:** Interact via `aws` CLI using the profile configured in the environment
- **Secrets:** Read from `.env` or shell environment; never echo secrets to terminal output

### Workflow Pattern
```
User request
  → Read relevant directive
  → Check execution/ for existing tools
  → Plan steps (show user if non-trivial)
  → Execute scripts
  → Validate output
  → Commit and push changes
  → Update directive with learnings
```

### Confirm Before Running Any Destructive Command
Always get explicit user confirmation before:
- Deleting resources (S3 buckets, RDS instances, ECS services, security groups)
- Applying IaC against production
- Force-pushing to any branch
- Running database migrations on production
- Rotating or deleting credentials

---

## Cloud Webhooks (Modal)

The system supports event-driven execution via Modal webhooks. Each webhook maps to exactly one directive.

**When user says "add a webhook that...":**
1. Read `directives/add_webhook.md` for complete instructions
2. Create the directive file in `directives/`
3. Add entry to `execution/webhooks.json`
4. Deploy: `modal deploy execution/modal_webhook.py`
5. Test the endpoint

**Key files:**
- `execution/webhooks.json` — Webhook slug → directive mapping
- `execution/modal_webhook.py` — Modal app (do not modify unless necessary)
- `directives/add_webhook.md` — Complete setup guide

**Available webhook tools:** `send_email`, `read_sheet`, `update_sheet`

---

## Agent Responsibilities: Summary

| Responsibility | You Do | You Don't |
|---|---|---|
| Read directives | ✓ Before every task | ✗ Skip this step |
| Choose tools | ✓ Justify your choice | ✗ Choose arbitrarily |
| Write execution scripts | ✓ If none exists | ✗ Duplicate existing scripts |
| Update directives | ✓ After every learning | ✗ Let learnings disappear |
| Handle errors | ✓ Fix, test, document | ✗ Retry blindly |
| Commit code | ✓ Frequently, with context | ✗ Giant single commits |
| Run in production | ✓ After non-prod validation | ✗ Directly without testing |
| Manage secrets | ✓ Via Secrets Manager / env | ✗ Hardcode or log them |
| Ask for confirmation | ✓ For destructive ops | ✗ Assume it's fine |
| Write tests | ✓ Always | ✗ Skip "just this once" |

Be pragmatic. Be reliable. Self-anneal. Leave the system better than you found it.
