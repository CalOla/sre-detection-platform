# Runbook: Brute Force Attack Response

## Trigger
Grafana alert **"Brute Force - Windows Failed Logon Burst"** fires —
≥10 EventCode 4625 from a single source IP in 5 minutes, OR
≥20 HTTP 401 responses to a single IP in 2 minutes.

## Severity Assessment

| Failed attempts (5 min window) | Severity |
|---|---|
| 10–50 | SEV-3 |
| 50–200 | SEV-2 |
| 200+ OR post-failure 4624 success | SEV-1 |

## Step 1 — Identify the Attacker (< 5 min)

Open the **Brute Force Investigation** dashboard in Grafana.

Note:
- **Source IP(s)** triggering the alert
- **Target account(s)** (Account_Name field)
- **Logon Type** (3 = SMB/network, 10 = RDP)
- **First seen / Last seen** of the burst

## Step 2 — Check for Post-Failure Success (Critical)

Run in OpenSearch Dev Tools (`/app/dev_tools` in Grafana or OpenSearch UI):

```json
GET botsv2-wineventlog-2017.08/_search
{
  "query": {
    "bool": {
      "must": [
        {"term": {"EventCode": 4624}},
        {"term": {"Account_Name": "TARGET_ACCOUNT_HERE"}},
        {"range": {"@timestamp": {"gte": "now-1h"}}}
      ]
    }
  }
}
```

**If ANY successful 4624 logon follows the failure burst → escalate to SEV-1 immediately.**

## Step 3 — Contain

### For external attackers (source IP is internet-facing):
```bash
# Add WAF rule to block the attacker IP at the ALB level
aws wafv2 create-ip-set --name "brute-force-blocklist" \
  --scope REGIONAL --ip-address-version IPV4 \
  --addresses "ATTACKER_IP/32" --region us-east-1
```

### For internal attackers:
```bash
# Revoke access at the security group level (emergency)
aws ec2 revoke-security-group-ingress \
  --group-id sg-XXXXXXXX \
  --protocol tcp --port 3389 \
  --cidr ATTACKER_IP/32
```

### If account is compromised:
- Disable the account in Active Directory immediately
- Force password reset via AD admin
- Revoke any active sessions (Kerberos ticket purge)

## Step 4 — Investigate Lateral Movement

If **SEV-1** (compromise confirmed), immediately check the **Malware & Lateral Movement** dashboard:
- Any PsExec executions from the compromised host?
- Any outbound connections from the compromised host to internal IPs on port 445?
- Any new scheduled tasks or services (Sysmon EventID 12/13)?

## Step 5 — Remediate

- [ ] Rotate credentials for targeted account(s)
- [ ] Enable account lockout policy if not enforced (AD: lock after 5 failures)
- [ ] Review and tighten password complexity policy
- [ ] Add attacker IP to permanent block list in WAF/firewall

## Step 6 — Document

Open an incident ticket with:
- Attacker IP and geolocation
- Targeted account(s)
- Time window (first failure → last failure)
- Whether compromise occurred (4624 post-failure)
- Containment actions taken

**SEV-1 requires a post-mortem within 48 hours.**

## Escalation Matrix

| Severity | Escalation | SLA |
|---|---|---|
| SEV-1 | Page security lead + management. Preserve all evidence before remediation. | Immediate |
| SEV-2 | Alert security lead during business hours | 4 hours |
| SEV-3 | Log in ticketing system | 24 hours |

## Rollback

There is no infrastructure rollback for brute force. The response is containment and credential remediation. If WAF/SG rules were applied incorrectly, reverse with:
```bash
aws wafv2 delete-ip-set --name "brute-force-blocklist" --scope REGIONAL --id XXXX --lock-token XXXX
```
