"""Unit tests for Pydantic data models."""
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from src.models.base_event import BaseEvent
from src.models.dns_event import DnsEvent
from src.models.firewall_event import FirewallEvent, MINING_PORTS
from src.models.http_event import HttpEvent
from src.models.sysmon_event import SysmonEvent
from src.models.suricata_alert import SuricataAlert
from src.models.windows_event import WindowsEvent, FAILED_LOGON, SUCCESSFUL_LOGON

FIXED_DT = datetime(2017, 8, 25, 22, 7, 9, tzinfo=timezone.utc)


class TestBaseEventTimestampParsing:
    def test_iso8601_with_utc_offset(self):
        event = BaseEvent(
            timestamp="2017-08-25T22:07:09.000+0000",
            host="host1",
            sourcetype="test",
        )
        assert event.timestamp == FIXED_DT

    def test_unix_epoch_float_string(self):
        event = BaseEvent(
            timestamp="1503698829.000",
            host="host1",
            sourcetype="test",
        )
        assert event.timestamp.year == 2017
        assert event.timestamp.tzinfo is not None

    def test_datetime_passthrough(self):
        event = BaseEvent(
            timestamp=FIXED_DT,
            host="host1",
            sourcetype="test",
        )
        assert event.timestamp == FIXED_DT

    def test_invalid_timestamp_raises(self):
        with pytest.raises(ValidationError):
            BaseEvent(timestamp="not-a-date", host="h", sourcetype="t")


class TestBaseEventToOpensearchDoc:
    def test_field_remapping(self):
        event = BaseEvent(
            timestamp=FIXED_DT,
            host="host1",
            sourcetype="test",
            raw="raw line",
        )
        doc = event.to_opensearch_doc()
        assert "@timestamp" in doc
        assert "_raw" in doc
        assert "timestamp" not in doc
        assert "raw" not in doc

    def test_timestamp_is_iso_string(self):
        event = BaseEvent(timestamp=FIXED_DT, host="h", sourcetype="t")
        doc = event.to_opensearch_doc()
        assert isinstance(doc["@timestamp"], str)
        assert "2017-08-25" in doc["@timestamp"]


class TestWindowsEvent:
    def test_failed_logon_properties(self):
        event = WindowsEvent(
            timestamp=FIXED_DT,
            host="srv1",
            sourcetype="WinEventLog:Security",
            event_code=FAILED_LOGON,
            logon_type=3,
        )
        assert event.is_failed_logon is True
        assert event.is_successful_logon is False
        assert event.is_network_logon is True
        assert event.is_rdp_logon is False

    def test_rdp_logon(self):
        event = WindowsEvent(
            timestamp=FIXED_DT,
            host="srv1",
            sourcetype="WinEventLog:Security",
            event_code=SUCCESSFUL_LOGON,
            logon_type=10,
        )
        assert event.is_rdp_logon is True
        assert event.is_network_logon is False


class TestSysmonEvent:
    def test_uses_encoded_command_detects_flags(self):
        for flag in [" -EncodedCommand ", " -enc ", " -ec "]:
            event = SysmonEvent(
                timestamp=FIXED_DT,
                host="h",
                sourcetype="XmlWinEventLog:Microsoft-Windows-Sysmon/Operational",
                event_id=1,
                command_line=f"powershell.exe{flag}dABlAHMAdAA=",
            )
            assert event.uses_encoded_command is True

    def test_normal_command_not_encoded(self):
        event = SysmonEvent(
            timestamp=FIXED_DT,
            host="h",
            sourcetype="XmlWinEventLog:Microsoft-Windows-Sysmon/Operational",
            event_id=1,
            command_line="powershell.exe Get-Process",
        )
        assert event.uses_encoded_command is False

    def test_event_type_properties(self):
        for eid, prop in [(1, "is_process_create"), (3, "is_network_connect"), (11, "is_file_create")]:
            event = SysmonEvent(
                timestamp=FIXED_DT,
                host="h",
                sourcetype="XmlWinEventLog:Microsoft-Windows-Sysmon/Operational",
                event_id=eid,
            )
            assert getattr(event, prop) is True


class TestSuricataAlert:
    def test_cryptomining_detection(self):
        for sig in ["ET POLICY Bitcoin/Altcoin Mining", "ET MALWARE CoinMiner", "SURICATA Monero Stratum"]:
            alert = SuricataAlert(
                timestamp=FIXED_DT,
                host="sensor",
                sourcetype="suricata",
                alert_signature=sig,
            )
            assert alert.is_cryptomining is True

    def test_malware_category_detection(self):
        alert = SuricataAlert(
            timestamp=FIXED_DT,
            host="sensor",
            sourcetype="suricata",
            alert_category="Trojan Activity",
        )
        assert alert.is_malware is True

    def test_severity_critical(self):
        alert = SuricataAlert(
            timestamp=FIXED_DT,
            host="sensor",
            sourcetype="suricata",
            alert_severity=1,
        )
        assert alert.is_critical is True
        assert SuricataAlert(
            timestamp=FIXED_DT, host="s", sourcetype="suricata", alert_severity=3
        ).is_critical is False


class TestDnsEvent:
    @pytest.mark.parametrize("domain", ["pool.minexmr.com", "supportxmr.com", "nanopool.org"])
    def test_mining_pool_query_detection(self, domain):
        event = DnsEvent(
            timestamp=FIXED_DT,
            host="h",
            sourcetype="stream:dns",
            query=domain,
        )
        assert event.is_mining_pool_query is True

    def test_benign_query_not_flagged(self):
        event = DnsEvent(
            timestamp=FIXED_DT,
            host="h",
            sourcetype="stream:dns",
            query="google.com",
        )
        assert event.is_mining_pool_query is False

    def test_nxdomain(self):
        event = DnsEvent(
            timestamp=FIXED_DT,
            host="h",
            sourcetype="stream:dns",
            reply_code="NXDOMAIN",
        )
        assert event.is_nxdomain is True


class TestFirewallEvent:
    @pytest.mark.parametrize("port", [3333, 4444, 5555, 7777, 8888, 14444])
    def test_mining_port_detection(self, port):
        event = FirewallEvent(
            timestamp=FIXED_DT,
            host="fw",
            sourcetype="pan:traffic",
            dest_port=port,
        )
        assert event.is_mining_port is True

    def test_normal_port_not_flagged(self):
        event = FirewallEvent(
            timestamp=FIXED_DT,
            host="fw",
            sourcetype="pan:traffic",
            dest_port=443,
        )
        assert event.is_mining_port is False

    def test_action_properties(self):
        allow = FirewallEvent(timestamp=FIXED_DT, host="fw", sourcetype="pan:traffic", action="allow")
        deny = FirewallEvent(timestamp=FIXED_DT, host="fw", sourcetype="pan:traffic", action="deny")
        assert allow.is_allowed is True
        assert allow.is_denied is False
        assert deny.is_denied is True
