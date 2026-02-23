from src.models.suricata_alert import SuricataAlert
from src.parsers.base import BaseParser


class SuricataParser(BaseParser):
    """Parser for Suricata EVE JSON alerts."""

    SOURCETYPE = "suricata"

    def parse(self, raw: dict) -> SuricataAlert:
        dest_port_raw = raw.get("dest_port", raw.get("DestinationPort", 0))
        src_port_raw = raw.get("src_port", raw.get("SourcePort", 0))

        try:
            dest_port = int(dest_port_raw) if dest_port_raw else 0
        except (ValueError, TypeError):
            dest_port = 0

        try:
            src_port = int(src_port_raw) if src_port_raw else 0
        except (ValueError, TypeError):
            src_port = 0

        severity_raw = raw.get("alert.severity", raw.get("severity", 3))
        try:
            severity = int(severity_raw)
        except (ValueError, TypeError):
            severity = 3

        return SuricataAlert(
            timestamp=raw["_time"],
            host=raw.get("host", ""),
            sourcetype=raw.get("sourcetype", self.SOURCETYPE),
            source=raw.get("source", ""),
            raw=raw.get("_raw", ""),
            alert_signature=raw.get("alert.signature", raw.get("signature", "")),
            alert_category=raw.get("alert.category", raw.get("category", "")),
            alert_severity=severity,
            alert_rev=int(raw.get("alert.rev", 0) or 0),
            src_ip=raw.get("src_ip", ""),
            dest_ip=raw.get("dest_ip", ""),
            dest_port=dest_port,
            src_port=src_port,
            proto=raw.get("proto", raw.get("protocol", "")),
            app_proto=raw.get("app_proto", ""),
        )
