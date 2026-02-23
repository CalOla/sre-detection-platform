"""Shared pytest fixtures for unit, integration, and e2e tests."""
from datetime import datetime, timezone

import pytest

FIXED_TIMESTAMP = "2017-08-25T22:07:09.000+0000"
FIXED_DT = datetime(2017, 8, 25, 22, 7, 9, tzinfo=timezone.utc)


@pytest.fixture
def base_raw() -> dict:
    """Minimal fields common to every BOTSv2 event."""
    return {
        "_time": FIXED_TIMESTAMP,
        "host": "wrk-klagerf",
        "sourcetype": "WinEventLog:Security",
        "source": "WinEventLog:Security",
        "index": "botsv2",
        "_raw": "raw log line here",
    }


@pytest.fixture
def failed_logon_raw(base_raw) -> dict:
    """Raw dict for a Windows failed logon (EventCode 4625)."""
    return {
        **base_raw,
        "EventCode": "4625",
        "Account_Name": "administrator",
        "IpAddress": "192.168.99.105",
        "LogonType": "3",
        "WorkstationName": "ATTACKER-HOST",
        "Status": "0xC000006D",
        "FailureReason": "Unknown user name or bad password",
    }


@pytest.fixture
def sysmon_process_raw(base_raw) -> dict:
    """Raw dict for a Sysmon process creation (EventID 1)."""
    return {
        **base_raw,
        "sourcetype": "XmlWinEventLog:Microsoft-Windows-Sysmon/Operational",
        "EventID": "1",
        "Image": "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe",
        "CommandLine": "powershell.exe  -EncodedCommand dABlAHMAdAA=",
        "ParentImage": "C:\\Windows\\System32\\cmd.exe",
        "ParentCommandLine": "cmd.exe /c whoami",
        "User": "CORP\\jsmith",
        "Hashes": "MD5=7353F60B1739074EB17C5F4DDDEFE239",
    }


@pytest.fixture
def sysmon_network_raw(base_raw) -> dict:
    """Raw dict for a Sysmon network connection (EventID 3) to a mining port."""
    return {
        **base_raw,
        "sourcetype": "XmlWinEventLog:Microsoft-Windows-Sysmon/Operational",
        "EventID": "3",
        "Image": "C:\\Users\\user\\AppData\\Local\\xmrig.exe",
        "DestinationIp": "1.2.3.4",
        "DestinationPort": "4444",
        "DestinationHostname": "pool.minexmr.com",
        "Initiated": "true",
        "Protocol": "tcp",
    }


@pytest.fixture
def suricata_mining_raw(base_raw) -> dict:
    """Raw dict for a Suricata cryptomining alert."""
    return {
        **base_raw,
        "sourcetype": "suricata",
        "alert.signature": "ET POLICY Bitcoin/Altcoin Mining",
        "alert.category": "Potential Corporate Privacy Violation",
        "alert.severity": "2",
        "src_ip": "192.168.1.50",
        "dest_ip": "1.2.3.4",
        "dest_port": "4444",
        "proto": "tcp",
    }


@pytest.fixture
def dns_mining_raw(base_raw) -> dict:
    """Raw dict for a DNS query to a mining pool domain."""
    return {
        **base_raw,
        "sourcetype": "stream:dns",
        "query": "pool.minexmr.com",
        "record_type": "A",
        "src_ip": "192.168.1.50",
        "reply_code": "NOERROR",
    }


@pytest.fixture
def http_unauthorized_raw(base_raw) -> dict:
    """Raw dict for an HTTP 401 response."""
    return {
        **base_raw,
        "sourcetype": "stream:http",
        "url": "http://192.168.50.9/wp-login.php",
        "http_method": "POST",
        "status": "401",
        "src_ip": "192.168.99.105",
        "dest_ip": "192.168.50.9",
        "http_user_agent": "python-requests/2.18.4",
        "bytes_in": "512",
        "bytes_out": "1200",
    }


@pytest.fixture
def firewall_deny_raw(base_raw) -> dict:
    """Raw dict for a Palo Alto firewall deny event."""
    return {
        **base_raw,
        "sourcetype": "pan:traffic",
        "src_ip": "192.168.1.50",
        "dest_ip": "8.8.8.8",
        "dest_port": "4444",
        "action": "deny",
        "app": "unknown-tcp",
        "bytes": "0",
        "protocol": "tcp",
    }
