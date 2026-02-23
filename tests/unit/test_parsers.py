"""Unit tests for sourcetype parsers."""
from datetime import timezone

import pytest

from src.models.dns_event import DnsEvent
from src.models.firewall_event import FirewallEvent
from src.models.http_event import HttpEvent
from src.models.suricata_alert import SuricataAlert
from src.models.sysmon_event import SysmonEvent
from src.models.windows_event import WindowsEvent
from src.parsers import get_parser
from src.parsers.iis import IISParser
from src.parsers.pan_traffic import PanTrafficParser
from src.parsers.stream_dns import StreamDnsParser
from src.parsers.stream_http import StreamHttpParser
from src.parsers.suricata import SuricataParser
from src.parsers.sysmon import SysmonParser
from src.parsers.wineventlog import WinEventLogParser


class TestWinEventLogParser:
    def test_parses_failed_logon(self, failed_logon_raw):
        event = WinEventLogParser().parse(failed_logon_raw)
        assert isinstance(event, WindowsEvent)
        assert event.event_code == 4625
        assert event.account_name == "administrator"
        assert event.src_ip == "192.168.99.105"
        assert event.logon_type == 3
        assert event.host == "wrk-klagerf"
        assert event.is_failed_logon is True

    def test_normalizes_loopback_src_ip(self, failed_logon_raw):
        failed_logon_raw["IpAddress"] = "::1"
        event = WinEventLogParser().parse(failed_logon_raw)
        assert event.src_ip == ""

    def test_accepts_unix_epoch_timestamp(self, failed_logon_raw):
        failed_logon_raw["_time"] = "1503698829.000"
        event = WinEventLogParser().parse(failed_logon_raw)
        assert event.timestamp.tzinfo == timezone.utc

    def test_parses_timestamp_field(self, failed_logon_raw):
        event = WinEventLogParser().parse(failed_logon_raw)
        assert event.timestamp.year == 2017
        assert event.timestamp.month == 8

    def test_to_opensearch_doc_has_required_fields(self, failed_logon_raw):
        doc = WinEventLogParser().parse(failed_logon_raw).to_opensearch_doc()
        assert "@timestamp" in doc
        assert "_raw" in doc
        assert "event_code" in doc

    def test_parse_stream_skips_bad_records(self, failed_logon_raw):
        bad_record = {"_time": "not-a-date", "host": "h"}
        records = [failed_logon_raw, bad_record, failed_logon_raw]
        results = list(WinEventLogParser().parse_stream(iter(records)))
        assert len(results) == 2

    def test_fallback_account_name_fields(self, base_raw):
        raw = {**base_raw, "EventCode": "4624", "TargetUserName": "jdoe"}
        event = WinEventLogParser().parse(raw)
        assert event.account_name == "jdoe"


class TestSysmonParser:
    def test_parses_process_create(self, sysmon_process_raw):
        event = SysmonParser().parse(sysmon_process_raw)
        assert isinstance(event, SysmonEvent)
        assert event.event_id == 1
        assert "powershell.exe" in event.image.lower()
        assert event.uses_encoded_command is True
        assert "cmd.exe" in event.parent_image.lower()

    def test_parses_network_connect(self, sysmon_network_raw):
        event = SysmonParser().parse(sysmon_network_raw)
        assert isinstance(event, SysmonEvent)
        assert event.event_id == 3
        assert event.destination_port == 4444
        assert event.destination_ip == "1.2.3.4"
        assert event.initiated is True
        assert event.is_network_connect is True

    def test_handles_non_numeric_port_gracefully(self, sysmon_network_raw):
        sysmon_network_raw["DestinationPort"] = "N/A"
        event = SysmonParser().parse(sysmon_network_raw)
        assert event.destination_port == 0

    def test_initiated_false_for_absent_field(self, sysmon_process_raw):
        event = SysmonParser().parse(sysmon_process_raw)
        assert event.initiated is False


class TestSuricataParser:
    def test_parses_mining_alert(self, suricata_mining_raw):
        alert = SuricataParser().parse(suricata_mining_raw)
        assert isinstance(alert, SuricataAlert)
        assert alert.alert_signature == "ET POLICY Bitcoin/Altcoin Mining"
        assert alert.dest_port == 4444
        assert alert.is_cryptomining is True

    def test_dot_notation_field_names(self, suricata_mining_raw):
        alert = SuricataParser().parse(suricata_mining_raw)
        assert alert.alert_severity == 2

    def test_severity_defaults_to_3(self, base_raw):
        raw = {**base_raw, "sourcetype": "suricata"}
        del raw  # silence linter
        raw2 = {**base_raw, "sourcetype": "suricata", "alert.signature": "test"}
        alert = SuricataParser().parse(raw2)
        assert alert.alert_severity == 3


class TestStreamDnsParser:
    def test_parses_mining_pool_query(self, dns_mining_raw):
        event = StreamDnsParser().parse(dns_mining_raw)
        assert isinstance(event, DnsEvent)
        assert event.query == "pool.minexmr.com"
        assert event.is_mining_pool_query is True

    def test_splits_semicolon_answers(self, dns_mining_raw):
        dns_mining_raw["answers"] = "1.2.3.4;5.6.7.8"
        event = StreamDnsParser().parse(dns_mining_raw)
        assert len(event.answers) == 2
        assert "1.2.3.4" in event.answers

    def test_handles_list_answers(self, dns_mining_raw):
        dns_mining_raw["answers"] = ["1.2.3.4", "5.6.7.8"]
        event = StreamDnsParser().parse(dns_mining_raw)
        assert len(event.answers) == 2


class TestStreamHttpParser:
    def test_parses_unauthorized(self, http_unauthorized_raw):
        event = StreamHttpParser().parse(http_unauthorized_raw)
        assert isinstance(event, HttpEvent)
        assert event.status == 401
        assert event.is_unauthorized is True
        assert event.src_ip == "192.168.99.105"
        assert event.bytes_in == 512

    def test_handles_non_numeric_status(self, http_unauthorized_raw):
        http_unauthorized_raw["status"] = ""
        event = StreamHttpParser().parse(http_unauthorized_raw)
        assert event.status == 0


class TestPanTrafficParser:
    def test_parses_deny_event(self, firewall_deny_raw):
        event = PanTrafficParser().parse(firewall_deny_raw)
        assert isinstance(event, FirewallEvent)
        assert event.action == "deny"
        assert event.dest_port == 4444
        assert event.is_denied is True
        assert event.is_mining_port is True

    def test_handles_non_numeric_bytes(self, firewall_deny_raw):
        firewall_deny_raw["bytes"] = "N/A"
        event = PanTrafficParser().parse(firewall_deny_raw)
        assert event.bytes_total == 0


class TestIISParser:
    def test_parses_iis_event(self):
        raw = {
            "_time": "2017-08-25T22:07:09.000+0000",
            "host": "web-server",
            "sourcetype": "iis",
            "source": "iis",
            "_raw": "2017-08-25 22:07:09 POST /wp-login.php - 443 - 192.168.99.105 - - 401 0 0 250",
            "cs_method": "POST",
            "cs_uri_stem": "/wp-login.php",
            "sc_status": "401",
            "c_ip": "192.168.99.105",
            "s_ip": "192.168.50.9",
            "s_port": "443",
        }
        event = IISParser().parse(raw)
        assert isinstance(event, HttpEvent)
        assert event.method == "POST"
        assert event.uri_stem == "/wp-login.php"
        assert event.status == 401
        assert event.is_unauthorized is True


class TestGetParser:
    def test_returns_correct_parser_for_known_sourcetype(self):
        p = get_parser("WinEventLog:Security")
        assert isinstance(p, WinEventLogParser)

    def test_returns_none_for_unknown_sourcetype(self):
        p = get_parser("unknown:sourcetype")
        assert p is None

    def test_sysmon_parser_registered(self):
        p = get_parser("XmlWinEventLog:Microsoft-Windows-Sysmon/Operational")
        assert isinstance(p, SysmonParser)
