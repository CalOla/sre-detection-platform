# Security Standards

> This directive defines security standards for all software development, DevOps, and cloud engineering work. It is a living document — update it when new threats, tools, or patterns emerge.

---

## Core Principles

1. **Security by default** — the secure path is the easy path. Insecure configurations require explicit opt-in.
2. **Least privilege** — grant only the permissions required for the task, nothing more.
3. **Defense in depth** — multiple independent controls; assume one will fail.
4. **Shift left** — find security issues in development, not production. Automated checks in CI.
5. **Secrets are never plaintext** — in code, in logs, in environment output, ever.
6. **Auditability** — every privileged action must be logged and attributable.

---

## Input Validation and Sanitization

### Rules
- Validate **all** input at the system boundary (API endpoints, queue consumers, webhook handlers)
- Reject input that doesn't match the expected schema — don't try to fix it
- Never trust client-supplied data for authorization decisions
- Validate on the server side regardless of client-side validation

### What to Validate
| Input Type | Validation |
|---|---|
| Strings | Max length, allowed character set, pattern match where applicable |
| Numbers | Min/max range, type check |
| Enums | Allowlist only — reject anything not in the set |
| File uploads | MIME type, file size, filename (strip path components), content scan |
| URLs | Allowlist schemes (`https` only), validate host against allowlist for SSRF prevention |
| SQL / query params | Use parameterized queries / ORMs — never string interpolation |
| HTML content | Sanitize with an allowlist library (e.g. `bleach`); never trust raw HTML from users |

### Code Examples
```python
# WRONG: string interpolation in SQL
query = f"SELECT * FROM users WHERE id = {user_id}"

# RIGHT: parameterized query
cursor.execute("SELECT * FROM users WHERE id = %s", (user_id,))
```

```python
# WRONG: trusting user-supplied redirect URL
redirect_url = request.args.get("next")
return redirect(redirect_url)

# RIGHT: validate against allowlist
ALLOWED_HOSTS = {"app.example.com", "api.example.com"}
parsed = urlparse(redirect_url)
if parsed.netloc not in ALLOWED_HOSTS:
    return redirect("/")
return redirect(redirect_url)
```

### OWASP Top 10 Awareness
Before completing any feature that accepts user input, mentally check:
- SQL Injection — parameterized queries everywhere
- XSS — output encoding, Content-Security-Policy header
- SSRF — validate and allowlist outbound URLs
- Path Traversal — never use user input in file paths directly
- Command Injection — never pass user input to shell commands (`subprocess` with list args, never `shell=True`)

---

## Authentication and Authorization

### Authentication Standards
- Use established libraries — never roll your own auth
- JWT tokens: short-lived (15 min access, 7 day refresh), signed with RS256 or ES256
- Passwords: bcrypt or argon2 with appropriate cost factor; minimum 12 characters
- MFA: required for all admin/production access
- Session tokens: cryptographically random, minimum 128 bits, invalidated on logout

### Authorization Standards
- **RBAC** as default pattern; ABAC for complex permission models
- Authorization checks happen server-side, every request — never rely on UI hiding
- Fail closed: deny by default, explicitly grant access
- Log every authorization failure with user identity, resource, and action

### AWS-Specific Auth
- Humans authenticate via AWS SSO (IAM Identity Center), not IAM users
- Services authenticate via IAM roles with instance profiles or ECS task roles
- GitHub Actions authenticates via OIDC (no long-lived access keys in CI)
- Cross-account access via IAM roles with explicit trust policies

```json
// GitHub Actions OIDC trust policy — allow only specific repo/branch
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": {
      "Federated": "arn:aws:iam::ACCOUNT_ID:oidc-provider/token.actions.githubusercontent.com"
    },
    "Action": "sts:AssumeRoleWithWebIdentity",
    "Condition": {
      "StringEquals": {
        "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
        "token.actions.githubusercontent.com:sub": "repo:ORG/REPO:ref:refs/heads/main"
      }
    }
  }]
}
```

---

## Secrets Management

### The Rule
**Secrets never appear in:**
- Source code (including configuration files committed to git)
- Log output (mask before logging)
- Environment variable dumps (`env`, `printenv`, debug output)
- Error messages returned to clients
- URLs or query parameters

### Where Secrets Live
| Secret Type | Storage |
|---|---|
| AWS credentials (CI) | GitHub OIDC — no stored credentials |
| AWS credentials (local) | `~/.aws/credentials` with named profiles |
| Application secrets | AWS Secrets Manager |
| Build-time secrets | GitHub Actions Secrets |
| Local dev secrets | `.env` file (gitignored) |
| Rotation | AWS Secrets Manager automatic rotation where supported |

### Loading Secrets at Runtime
```python
import boto3
import json

def get_secret(secret_name: str, region: str = "us-east-1") -> dict:
    client = boto3.client("secretsmanager", region_name=region)
    response = client.get_secret_value(SecretId=secret_name)
    return json.loads(response["SecretString"])

# Usage
db_creds = get_secret("prod/myapp/database")
```

### Scanning for Leaked Secrets
- Enable **git-secrets** or **trufflehog** in pre-commit hooks
- Enable **GitHub Secret Scanning** on all repositories
- If a secret is committed: rotate it immediately, then remove from history

```bash
# Install git-secrets
brew install git-secrets
git secrets --install
git secrets --register-aws

# Scan existing history
git secrets --scan-history
```

### Secret Rotation
- Rotate all secrets on a schedule: API keys every 90 days, DB passwords every 180 days
- Use AWS Secrets Manager rotation lambdas for database credentials
- Never reuse secrets across environments (dev/staging/prod each have their own)

---

## AWS IAM Security

### Policy Rules
```
✓ Specific actions (e.g., s3:GetObject)     ✗ Wildcard actions (s3:*)
✓ Specific resources (ARN)                  ✗ Wildcard resources (*)
✓ Conditions where possible                 ✗ Unconditional broad policies
✓ Separate roles per service                ✗ One role for everything
```

### Example: Minimal S3 Policy
```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Action": [
      "s3:GetObject",
      "s3:PutObject"
    ],
    "Resource": "arn:aws:s3:::my-bucket/my-prefix/*",
    "Condition": {
      "StringEquals": {
        "aws:RequestedRegion": "us-east-1"
      }
    }
  }]
}
```

### Permission Boundaries
- Attach permission boundaries to all developer-created roles
- Permission boundaries cap the maximum permissions a role can ever have
- Use AWS Organizations SCPs to enforce org-wide guardrails

### IAM Access Analyzer
- Enable IAM Access Analyzer in every account and region
- Review findings weekly; resolve or acknowledge each one
- Zero tolerance for publicly accessible S3 buckets or KMS keys unless explicitly intended

### Privileged Access
- Production console access requires MFA
- Break-glass accounts for emergency access — access is logged and alerted
- No standing admin access — use just-in-time access via AWS SSO

---

## Data Protection

### Encryption at Rest
| Service | Configuration |
|---|---|
| S3 | SSE-KMS with customer-managed key; bucket policy denies unencrypted puts |
| RDS / Aurora | Encryption enabled at creation (cannot add later); use KMS CMK |
| DynamoDB | Encryption at rest enabled; AWS-managed or customer-managed KMS |
| EBS volumes | Encrypted by default — enable account-level default |
| Secrets Manager | Encrypted by default with KMS |
| CloudWatch Logs | Encrypt log groups with KMS |

### Encryption in Transit
- TLS 1.2 minimum everywhere; TLS 1.3 preferred
- ACM certificates for all public-facing endpoints via ALB/CloudFront
- Enforce HTTPS: HTTP → HTTPS redirect on all load balancers
- Internal service-to-service: mTLS where possible, TLS minimum

### Data Classification
| Class | Examples | Handling |
|---|---|---|
| Public | Marketing content, public docs | No restrictions |
| Internal | Business data, config | Access controls, logging |
| Confidential | PII, financial, health data | Encryption, strict access, audit logs |
| Secret | Credentials, private keys | Secrets Manager, no logging |

### PII Handling
- Identify PII fields at design time; document in data model
- Minimize collection — don't store what you don't need
- Mask PII in logs: `user_id=...` not `email=user@example.com`
- Comply with retention policies — delete when no longer needed

---

## Network Security

### VPC Design
```
┌──────────────────────────────────────────────────────┐
│  VPC (e.g. 10.0.0.0/16)                             │
│                                                      │
│  Public Subnets (10.0.1.0/24, 10.0.2.0/24)         │
│  └── ALB, NAT Gateway, Bastion (if needed)          │
│                                                      │
│  Private Subnets (10.0.11.0/24, 10.0.12.0/24)      │
│  └── ECS tasks, Lambda (VPC-attached), EC2           │
│                                                      │
│  Isolated Subnets (10.0.21.0/24, 10.0.22.0/24)     │
│  └── RDS, ElastiCache — no internet route           │
└──────────────────────────────────────────────────────┘
```

### Security Group Rules
```
✓ Source = specific SG ID or CIDR          ✗ Source = 0.0.0.0/0 (except ALB port 443)
✓ Port = specific port                     ✗ Port range 0-65535
✓ Separate SG per tier                     ✗ One SG for everything
✓ Egress restricted to known destinations  ✗ Unrestricted egress
```

### Network Access Control
- Use NACLs as a secondary defense layer (stateless, subnet-level)
- Block known malicious CIDRs at NACL level
- Use AWS WAF on CloudFront/ALB for public endpoints:
  - AWS Managed Rules (AWSManagedRulesCommonRuleSet)
  - Rate limiting rules
  - Geo-blocking where required

### VPC Endpoints
Use VPC endpoints for AWS services to avoid traffic leaving the VPC via NAT Gateway:
```hcl
# Terraform example
resource "aws_vpc_endpoint" "s3" {
  vpc_id       = aws_vpc.main.id
  service_name = "com.amazonaws.us-east-1.s3"
  route_table_ids = [aws_route_table.private.id]
}
```
Services to endpoint: S3, DynamoDB, Secrets Manager, SSM, ECR, CloudWatch Logs.

---

## Container Security

### Image Standards
- Base images: use official, minimal images (e.g. `python:3.11-slim`, `node:20-alpine`)
- Never use `:latest` in production — pin to a specific digest or tag
- Scan images for vulnerabilities: Amazon ECR image scanning (on push), or Trivy in CI
- Rebuild images regularly to pick up base image security patches

### Dockerfile Hardening
```dockerfile
# Use specific version
FROM python:3.11.9-slim

# Create non-root user
RUN groupadd -r appuser && useradd -r -g appuser appuser

WORKDIR /app

# Copy and install dependencies first (layer caching)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY --chown=appuser:appuser src/ ./src/

# Drop to non-root
USER appuser

# No shell form — use exec form to avoid shell injection
ENTRYPOINT ["python", "-m", "src.main"]
```

### Runtime Security
- `readOnlyRootFilesystem: true` where possible (mount tmpfs for writable paths)
- Drop all Linux capabilities; add back only what's needed
- No privileged containers
- Resource limits set on all containers (CPU and memory)
- No secrets as environment variables — use Secrets Manager + sidecar or ECS secrets integration

### ECS Task Definition Security
```json
{
  "containerDefinitions": [{
    "name": "app",
    "image": "123456789.dkr.ecr.us-east-1.amazonaws.com/myapp:1.2.3",
    "readonlyRootFilesystem": true,
    "user": "1000:1000",
    "secrets": [
      {
        "name": "DB_PASSWORD",
        "valueFrom": "arn:aws:secretsmanager:us-east-1:123:secret:prod/db/password"
      }
    ],
    "linuxParameters": {
      "capabilities": {
        "drop": ["ALL"]
      }
    }
  }]
}
```

---

## CI/CD Security

### Pipeline Security Rules
- Secrets live in GitHub Secrets — never hardcoded in workflows
- AWS authentication via OIDC — no stored access keys
- Pinned action versions: use commit SHA, not tag (`actions/checkout@abc1234`)
- Minimal permissions on `GITHUB_TOKEN`
- No `pull_request_target` with access to secrets unless carefully scoped

### Secure GitHub Actions Pattern
```yaml
name: Deploy

on:
  push:
    branches: [main]

permissions:
  id-token: write   # Required for OIDC
  contents: read

jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4  # Pin to specific version

      - name: Configure AWS credentials
        uses: aws-actions/configure-aws-credentials@v4
        with:
          role-to-assume: arn:aws:iam::123456789:role/github-actions-deploy
          aws-region: us-east-1

      - name: Deploy
        run: |
          # Use scripts, not inline shell logic
          python execution/deploy.py --env prod
```

### Supply Chain Security
- Review third-party actions before use; prefer AWS-maintained or GitHub-maintained actions
- Enable Dependabot for dependency updates
- Use `pip-audit` or `npm audit` in CI to catch vulnerable dependencies
- Lock dependency versions (`requirements.txt`, `package-lock.json`, `go.sum`)

---

## Logging and Monitoring

### What to Log
| Event Type | Log Level | Include |
|---|---|---|
| Auth success | INFO | user_id, ip, timestamp, method |
| Auth failure | WARN | user_id (if known), ip, timestamp, reason |
| Authorization denial | WARN | user_id, resource, action, timestamp |
| Data access (sensitive) | INFO | user_id, resource_id, action, timestamp |
| Errors | ERROR | error type, stack trace (sanitized), request_id |
| Admin actions | INFO | admin_id, action, target, timestamp |

### What to Never Log
- Passwords, tokens, API keys (even partial)
- Full credit card numbers, SSNs, health data
- Session cookies or auth tokens
- PII beyond what's required for audit

### AWS Logging Requirements
| Service | Requirement |
|---|---|
| CloudTrail | Enabled in all regions, all accounts; S3 + CloudWatch Logs |
| VPC Flow Logs | Enabled for all VPCs |
| ALB Access Logs | Enabled; stored in S3 |
| RDS Logs | Error, slow query, audit logs enabled |
| Lambda | CloudWatch Logs with structured JSON |
| ECS | CloudWatch Logs via awslogs driver |

### Security Alerting
Set up CloudWatch alarms or AWS Security Hub findings for:
- Root account login
- Console login without MFA
- IAM policy changes
- Security group changes
- S3 bucket policy changes
- CloudTrail disabled or modified
- Failed login attempts (> threshold)
- Unusual API call volume

---

## Incident Response

### Severity Levels
| Level | Definition | Response Time |
|---|---|---|
| SEV-1 | Production down, data breach suspected | Immediate |
| SEV-2 | Major feature broken, partial outage | < 30 min |
| SEV-3 | Degraded performance, minor feature broken | < 2 hours |
| SEV-4 | Non-urgent bug, cosmetic issue | Next business day |

### Response Steps
1. **Detect** — CloudWatch alarm, user report, or anomaly detection fires
2. **Triage** — Assess severity; page the right people
3. **Contain** — Stop the bleeding: isolate affected resources, block malicious traffic
4. **Rollback** — Revert to last known good state
5. **Investigate** — Root cause analysis using logs, CloudTrail, VPC Flow Logs
6. **Remediate** — Fix root cause; don't just restore service
7. **Post-mortem** — Blameless writeup within 48 hours; action items tracked to completion

### Runbook Location
Security incident runbooks live in `directives/incidents/`. Create one per incident type:
- `directives/incidents/credential-compromise.md`
- `directives/incidents/data-exfiltration.md`
- `directives/incidents/ddos.md`
- `directives/incidents/ransomware.md`

### Evidence Preservation
Before remediating, preserve:
- CloudTrail events for the incident window
- VPC Flow Logs
- Application logs
- Snapshot of affected EC2/RDS instances
- Network captures if available

---

## Security Checklist: Before Every Deployment

Run through this before deploying to any environment.

### Code
- [ ] No secrets, tokens, or credentials in code or config files
- [ ] All user input validated and sanitized at boundaries
- [ ] Parameterized queries for all database interactions
- [ ] No `shell=True` in subprocess calls
- [ ] Error responses don't leak stack traces or internal details to clients
- [ ] Dependencies scanned (`pip-audit`, `npm audit`) — no critical/high CVEs unaddressed

### AWS Resources
- [ ] IAM roles follow least privilege — reviewed the policy
- [ ] No `*` actions or resources in IAM policies (or justified exception documented)
- [ ] Security groups reviewed — no unnecessary open ports
- [ ] S3 buckets: public access blocked unless explicitly required
- [ ] Encryption at rest enabled for all data stores
- [ ] KMS CMKs used for sensitive data (not AWS-managed keys)
- [ ] VPC endpoints configured for services that support them
- [ ] Resource tags applied: Project, Environment, Owner

### CI/CD and Secrets
- [ ] No secrets in workflow files or environment variable dumps
- [ ] AWS auth via OIDC in GitHub Actions (no stored access keys)
- [ ] Action versions pinned
- [ ] Tests pass (including security-focused tests)

### Containers (if applicable)
- [ ] Image scanned — no critical/high CVEs
- [ ] Non-root user in container
- [ ] No `latest` tag in production
- [ ] Secrets loaded from Secrets Manager, not environment variables

### Monitoring
- [ ] CloudTrail enabled in target account/region
- [ ] Alerting configured for security-relevant events
- [ ] Log groups exist and are not publicly accessible
- [ ] Runbook exists for incident response if this deployment goes wrong
