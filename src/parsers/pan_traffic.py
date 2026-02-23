from src.models.firewall_event import FirewallEvent
from src.parsers.base import BaseParser


class PanTrafficParser(BaseParser):
    """Parser for Palo Alto Networks pan:traffic events."""

    SOURCETYPE = "pan:traffic"

    def parse(self, raw: dict) -> FirewallEvent:
        def _int(key: str, default: int = 0) -> int:
            try:
                return int(raw.get(key, default) or default)
            except (ValueError, TypeError):
                return default

        return FirewallEvent(
            timestamp=raw["_time"],
            host=raw.get("host", ""),
            sourcetype=raw.get("sourcetype", self.SOURCETYPE),
            source=raw.get("source", ""),
            raw=raw.get("_raw", ""),
            src_ip=raw.get("src_ip", raw.get("src", "")),
            dest_ip=raw.get("dest_ip", raw.get("dst", "")),
            dest_port=_int("dest_port"),
            src_port=_int("src_port"),
            action=raw.get("action", ""),
            app=raw.get("app", ""),
            bytes_total=_int("bytes"),
            bytes_sent=_int("bytes_sent"),
            bytes_received=_int("bytes_received"),
            packets_total=_int("packets"),
            session_end_reason=raw.get("session_end_reason", ""),
            nat_src_ip=raw.get("nat_src_ip", ""),
            nat_dest_ip=raw.get("nat_dest_ip", ""),
            rule_name=raw.get("rule", ""),
            protocol=raw.get("protocol", raw.get("proto", "")),
        )
