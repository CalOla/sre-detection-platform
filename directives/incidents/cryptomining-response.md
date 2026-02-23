# Runbook: Cryptomining Incident Response

## Trigger
One or more of:
- Grafana alert **"Cryptomining - Mining Pool DNS Query"** fires
- Grafana alert **"Cryptomining - Mining Port Connection"** fires
- Suricata alert with signature containing `CoinMiner`, `Mining`, or `Bitcoin`

## Severity: Always SEV-2 minimum
Cryptomining = unauthorized code execution on company infrastructure = potential pivot to worse outcomes. Treat every cryptomining signal as serious until proven otherwise.

## Step 1 — Identify Infected Host(s) (< 5 min)

Open the **Cryptomining Hunting** dashboard in Grafana.

Identify:
- **Infected host(s)**: the `host` field in DNS/Sysmon alerts
- **Miner process**: Sysmon EventID 1 or 3 — what process is making mining connections?
  - Common miner binaries: `xmrig.exe`, `minerd.exe`, `cpuminer.exe`, `ethminer.exe`
- **Mining pool**: DNS query field or `DestinationHostname` in Sysmon EID 3
- **Infection time**: earliest mining signal in the time range

## Step 2 — Determine Entry Vector (< 15 min)

Check **Malware & Lateral Movement** dashboard for the infected host around the infection time:
- Was there a suspicious process creation (PowerShell -EncodedCommand) before the mining signal?
- Was there a dropper file created in `C:\Windows\Temp` or `%APPDATA%` (Sysmon EID 11)?
- Did the miner arrive via a Suricata-detected download?

Cross-reference with HTTP logs — was there a suspicious download to the infected host?

## Step 3 — Contain

```bash
# Option 1: Block outbound to mining pool at security group level
aws ec2 modify-security-group-rules \
  --group-id sg-XXXXXXXX \
  --security-group-rules "SecurityGroupRuleId=sgr-XXX,SecurityGroupRule={IpProtocol=tcp,FromPort=4444,ToPort=4444,CidrIpv4=0.0.0.0/0,Description=block-mining-port}"

# Option 2: Isolate the EC2 instance (emergency)
aws ec2 modify-instance-attribute \
  --instance-id i-XXXXXXXXXXXXXXXXX \
  --groups sg-QUARANTINE_SG_ID
```

**Do NOT power off the host if forensics are needed — memory contains active process evidence.**

## Step 4 — Eradicate

### Find the miner binary
From Sysmon EventID 1, note the `Image` field path.

Check if miner persisted:
```powershell
# On the infected host — check scheduled tasks
schtasks /query /fo LIST | findstr "xmrig\|miner\|Temp"

# Check registry run keys
reg query HKCU\Software\Microsoft\Windows\CurrentVersion\Run
reg query HKLM\Software\Microsoft\Windows\CurrentVersion\Run
```

### Search for the binary across all hosts using osquery:
```sql
SELECT path, sha256, username FROM processes
WHERE path LIKE '%xmrig%' OR path LIKE '%miner%';
```

### Remove:
1. Kill the miner process
2. Delete the binary and any persistence mechanisms
3. Remove startup entries (registry, scheduled tasks, services)

## Step 5 — Recover and Harden

- [ ] Restore from last known-good snapshot if persistent backdoor found
- [ ] Apply outstanding OS patches (especially the vulnerability used for initial access)
- [ ] Add miner binary hash to endpoint detection blocklist
- [ ] Add mining pool domains to DNS sinkhole or firewall block list
- [ ] Estimate cost of compute theft: CPU-hours × instance price × infection duration

## Step 6 — Document

Incident ticket must include:
- Infected host(s) and cloud resource ID(s)
- Miner binary name + SHA256 hash
- Entry vector (how miner got in)
- Duration of infection (first mining signal to containment)
- Estimated cost of unauthorized compute usage
- All IOCs (mining pool domains, miner hashes, C2 IPs)

**SEV-2 post-mortem required within 1 week.**

## Mining Pool IOC Reference

| Domain | Mining Protocol | Currency |
|---|---|---|
| pool.minexmr.com | Stratum | Monero (XMR) |
| xmrpool.eu | Stratum | Monero (XMR) |
| supportxmr.com | Stratum | Monero (XMR) |
| nanopool.org | Stratum | Multiple |
| f2pool.com | Stratum | Bitcoin, ETH |
| nicehash.com | NiceHash | Multiple |

Ports used: 3333, 4444, 5555, 7777, 8888, 14444
