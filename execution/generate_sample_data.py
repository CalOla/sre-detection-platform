"""
Generate synthetic BOTSv2-schema events covering all three attack scenarios.

Usage:
    python execution/generate_sample_data.py --output-dir data/sample/
    python execution/generate_sample_data.py --scenario brute_force --output-dir data/sample/

The generated events are schema-identical to real BOTSv2 exports and are safe
to commit to the repository for use in CI and local demo setups.
"""
import argparse
import json
import logging
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

BASE_TIME = datetime(2017, 8, 25, 14, 0, 0, tzinfo=timezone.utc)


def _ts(offset_seconds: float) -> str:
    return (BASE_TIME + timedelta(seconds=offset_seconds)).strftime("%Y-%m-%dT%H:%M:%S.000+0000")


def _base(sourcetype: str, source: str, host: str, offset: float, raw: str = "") -> dict:
    return {
        "_time": _ts(offset),
        "host": host,
        "sourcetype": sourcetype,
        "source": source,
        "index": "botsv2",
        "_raw": raw or f"[{_ts(offset)}] {sourcetype} {host}",
    }


# ---------------------------------------------------------------------------
# Brute Force Scenario
# ---------------------------------------------------------------------------

def generate_brute_force_scenario(
    target_host: str = "wrk-klagerf",
    attacker_ip: str = "192.168.99.105",
    target_account: str = "administrator",
    failure_count: int = 50,
    success_at_end: bool = True,
) -> list[dict]:
    """
    Generate a realistic Windows brute force sequence:
    - failure_count EventCode 4625 events from attacker_ip targeting target_account
    - Optional EventCode 4624 success at the end (simulates account compromise)
    """
    events: list[dict] = []
    for i in range(failure_count):
        offset = i * 6  # ~10 failures per minute
        events.append({
            **_base(
                "WinEventLog:Security",
                "WinEventLog:Security",
                target_host,
                offset,
                f"EventCode=4625 Account_Name={target_account} IpAddress={attacker_ip}",
            ),
            "EventCode": "4625",
            "Account_Name": target_account,
            "IpAddress": attacker_ip,
            "LogonType": "3",
            "WorkstationName": "ATTACKER-PC",
            "Status": "0xC000006D",
            "FailureReason": "%%2313",
            "TargetDomainName": "CORP",
        })

    if success_at_end:
        # 4624: successful logon — the attack worked
        events.append({
            **_base(
                "WinEventLog:Security",
                "WinEventLog:Security",
                target_host,
                failure_count * 6 + 10,
                f"EventCode=4624 Account_Name={target_account} IpAddress={attacker_ip}",
            ),
            "EventCode": "4624",
            "Account_Name": target_account,
            "IpAddress": attacker_ip,
            "LogonType": "3",
            "TargetDomainName": "CORP",
        })

    # Also generate HTTP 401 burst against a web app
    for i in range(25):
        offset = 400 + i * 5
        events.append({
            **_base(
                "stream:http",
                "stream:http",
                "web-svr-apache",
                offset,
                f"POST /wp-login.php HTTP/1.1 401",
            ),
            "http_method": "POST",
            "url": f"http://192.168.50.9/wp-login.php",
            "uri": "/wp-login.php",
            "status": "401",
            "src_ip": attacker_ip,
            "dest_ip": "192.168.50.9",
            "dest_port": "80",
            "http_user_agent": "python-requests/2.18.4",
            "bytes_in": "512",
            "bytes_out": "1200",
        })

    log.info("brute_force_scenario events=%d", len(events))
    return events


# ---------------------------------------------------------------------------
# Cryptomining Scenario
# ---------------------------------------------------------------------------

def generate_cryptomining_scenario(
    infected_host: str = "wrk-bitcoinguy",
    mining_pool: str = "pool.minexmr.com",
    mining_pool_ip: str = "1.2.3.4",
    mining_port: int = 4444,
) -> list[dict]:
    """
    Generate cryptomining detection signals:
    - DNS queries to mining pool domain
    - Sysmon EID 3 network connections to mining pool IP:port
    - Suricata alert with mining signature
    - Firewall allow events to mining pool
    """
    events: list[dict] = []

    # DNS queries to mining pool
    for i in range(10):
        events.append({
            **_base("stream:dns", "stream:dns", infected_host, i * 30),
            "query": mining_pool,
            "record_type": "A",
            "src_ip": "192.168.1.50",
            "dest_ip": "8.8.8.8",
            "reply_code": "NOERROR",
            "answers": mining_pool_ip,
        })

    # Sysmon EID 3: network connections from miner process
    for i in range(20):
        events.append({
            **_base(
                "XmlWinEventLog:Microsoft-Windows-Sysmon/Operational",
                "XmlWinEventLog:Microsoft-Windows-Sysmon/Operational",
                infected_host,
                300 + i * 60,
            ),
            "EventID": "3",
            "Image": "C:\\Users\\user\\AppData\\Local\\Temp\\xmrig.exe",
            "DestinationIp": mining_pool_ip,
            "DestinationPort": str(mining_port),
            "DestinationHostname": mining_pool,
            "Initiated": "true",
            "Protocol": "tcp",
            "User": f"CORP\\{infected_host.replace('wrk-', '')}",
        })

    # Sysmon EID 1: process creation of miner
    events.append({
        **_base(
            "XmlWinEventLog:Microsoft-Windows-Sysmon/Operational",
            "XmlWinEventLog:Microsoft-Windows-Sysmon/Operational",
            infected_host,
            299,
        ),
        "EventID": "1",
        "Image": "C:\\Users\\user\\AppData\\Local\\Temp\\xmrig.exe",
        "CommandLine": "xmrig.exe --url pool.minexmr.com:4444 --user wallet_address",
        "ParentImage": "C:\\Windows\\System32\\cmd.exe",
        "ParentCommandLine": "cmd.exe /c xmrig.exe",
        "User": f"CORP\\{infected_host.replace('wrk-', '')}",
        "Hashes": "MD5=9E2A4B8C7D1F3E6A0B5C2D4F8E9A1B3C",
    })

    # Suricata alert: mining signature
    for i in range(5):
        events.append({
            **_base("suricata", "suricata", "ids-sensor", 300 + i * 60),
            "alert.signature": "ET POLICY Bitcoin/Altcoin Mining",
            "alert.category": "Potential Corporate Privacy Violation",
            "alert.severity": "2",
            "src_ip": "192.168.1.50",
            "dest_ip": mining_pool_ip,
            "dest_port": str(mining_port),
            "src_port": "45231",
            "proto": "tcp",
            "app_proto": "failed",
        })

    # Firewall traffic to mining pool
    for i in range(10):
        events.append({
            **_base("pan:traffic", "pan:traffic", "pa-firewall", 300 + i * 120),
            "src_ip": "192.168.1.50",
            "dest_ip": mining_pool_ip,
            "dest_port": str(mining_port),
            "src_port": str(40000 + i),
            "action": "allow",
            "app": "unknown-tcp",
            "bytes": "524288",
            "bytes_sent": "102400",
            "bytes_received": "421888",
            "protocol": "tcp",
        })

    log.info("cryptomining_scenario events=%d", len(events))
    return events


# ---------------------------------------------------------------------------
# Malware + Lateral Movement Scenario
# ---------------------------------------------------------------------------

def generate_malware_scenario(
    patient_zero: str = "wrk-aturing",
    lateral_target: str = "wrk-ghopkins",
    lateral_target_ip: str = "192.168.1.75",
) -> list[dict]:
    """
    Generate malware + lateral movement signals:
    - cmd.exe spawning PowerShell with -EncodedCommand (initial execution)
    - PowerShell dropping a file to Temp (Sysmon EID 11)
    - psexec.exe executing on patient_zero targeting lateral_target
    - Windows 4648 explicit credential logon to lateral_target
    - Sysmon EID 3 network connection from psexec to lateral_target:445
    """
    events: list[dict] = []

    # EID 1: cmd spawns PowerShell with encoded command (T1059.001)
    events.append({
        **_base(
            "XmlWinEventLog:Microsoft-Windows-Sysmon/Operational",
            "XmlWinEventLog:Microsoft-Windows-Sysmon/Operational",
            patient_zero,
            0,
        ),
        "EventID": "1",
        "Image": "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe",
        "CommandLine": "powershell.exe  -EncodedCommand JABjAG8AbQBwAHUAdABlAHIA",
        "ParentImage": "C:\\Windows\\System32\\cmd.exe",
        "ParentCommandLine": "cmd.exe /c powershell -enc JABjAG8A",
        "User": f"CORP\\{patient_zero.replace('wrk-', '')}",
        "Hashes": "MD5=7353F60B1739074EB17C5F4DDDEFE239",
        "ProcessGuid": "{12345678-1234-1234-1234-123456789001}",
    })

    # EID 11: file dropped to Temp (T1105)
    events.append({
        **_base(
            "XmlWinEventLog:Microsoft-Windows-Sysmon/Operational",
            "XmlWinEventLog:Microsoft-Windows-Sysmon/Operational",
            patient_zero,
            5,
        ),
        "EventID": "11",
        "Image": "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe",
        "TargetFilename": "C:\\Windows\\Temp\\PsExec.exe",
        "User": f"CORP\\{patient_zero.replace('wrk-', '')}",
    })

    # EID 1: psexec.exe spawns (T1569.002)
    events.append({
        **_base(
            "XmlWinEventLog:Microsoft-Windows-Sysmon/Operational",
            "XmlWinEventLog:Microsoft-Windows-Sysmon/Operational",
            patient_zero,
            10,
        ),
        "EventID": "1",
        "Image": "C:\\Windows\\Temp\\PsExec.exe",
        "CommandLine": f"PsExec.exe \\\\{lateral_target} -u CORP\\administrator -p P@ssw0rd cmd",
        "ParentImage": "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe",
        "User": f"CORP\\{patient_zero.replace('wrk-', '')}",
        "Hashes": "MD5=27304B246C7D5B4E228B73E976BCBA96",
    })

    # EID 3: psexec connects to lateral target SMB (T1570)
    events.append({
        **_base(
            "XmlWinEventLog:Microsoft-Windows-Sysmon/Operational",
            "XmlWinEventLog:Microsoft-Windows-Sysmon/Operational",
            patient_zero,
            11,
        ),
        "EventID": "3",
        "Image": "C:\\Windows\\Temp\\PsExec.exe",
        "DestinationIp": lateral_target_ip,
        "DestinationPort": "445",
        "DestinationHostname": lateral_target,
        "Initiated": "true",
        "Protocol": "tcp",
        "User": f"CORP\\{patient_zero.replace('wrk-', '')}",
    })

    # WinEventLog 4648: explicit credential logon to lateral target (T1078)
    events.append({
        **_base(
            "WinEventLog:Security",
            "WinEventLog:Security",
            lateral_target,
            13,
        ),
        "EventCode": "4648",
        "Account_Name": "administrator",
        "IpAddress": "192.168.1.50",
        "TargetServerName": lateral_target,
        "TargetDomainName": "CORP",
        "LogonType": "3",
    })

    # Suricata alert on lateral target: detect psexec traffic
    events.append({
        **_base("suricata", "suricata", "ids-sensor", 12),
        "alert.signature": "ET POLICY PsExec Service Installation",
        "alert.category": "Potentially Bad Traffic",
        "alert.severity": "2",
        "src_ip": "192.168.1.50",
        "dest_ip": lateral_target_ip,
        "dest_port": "445",
        "proto": "tcp",
    })

    log.info("malware_scenario events=%d", len(events))
    return events


# ---------------------------------------------------------------------------
# Per-sourcetype grouping and file writing
# ---------------------------------------------------------------------------

SOURCETYPE_TO_FILE = {
    "WinEventLog:Security": "wineventlog_sample.json",
    "XmlWinEventLog:Microsoft-Windows-Sysmon/Operational": "sysmon_sample.json",
    "suricata": "suricata_sample.json",
    "stream:dns": "stream_dns_sample.json",
    "stream:http": "stream_http_sample.json",
    "pan:traffic": "pan_traffic_sample.json",
}


def write_sample_files(events: list[dict], output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    by_sourcetype: dict[str, list[dict]] = {}
    for event in events:
        st = event.get("sourcetype", "unknown")
        by_sourcetype.setdefault(st, []).append(event)

    for sourcetype, evts in by_sourcetype.items():
        filename = SOURCETYPE_TO_FILE.get(sourcetype, f"{sourcetype.replace(':', '_')}_sample.json")
        filepath = output_dir / filename
        # Write as JSON array
        existing: list[dict] = []
        if filepath.exists():
            existing = json.loads(filepath.read_text())
        existing.extend(evts)
        filepath.write_text(json.dumps(existing, indent=2))
        log.info("wrote file=%s events=%d", filepath, len(evts))


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate BOTSv2-schema sample data")
    parser.add_argument(
        "--output-dir", default="data/sample/", help="Directory to write sample JSON files"
    )
    parser.add_argument(
        "--scenario",
        choices=["brute_force", "cryptomining", "malware", "all"],
        default="all",
        help="Which attack scenario to generate",
    )
    args = parser.parse_args()
    output_dir = Path(args.output_dir)

    events: list[dict] = []
    if args.scenario in ("brute_force", "all"):
        events.extend(generate_brute_force_scenario())
    if args.scenario in ("cryptomining", "all"):
        events.extend(generate_cryptomining_scenario())
    if args.scenario in ("malware", "all"):
        events.extend(generate_malware_scenario())

    write_sample_files(events, output_dir)
    log.info("sample_data_complete total_events=%d output_dir=%s", len(events), output_dir)


if __name__ == "__main__":
    main()
