from src.models.dns_event import DnsEvent
from src.parsers.base import BaseParser


class StreamDnsParser(BaseParser):
    """Parser for stream:dns events."""

    SOURCETYPE = "stream:dns"

    def parse(self, raw: dict) -> DnsEvent:
        answers_raw = raw.get("answers", "")
        if isinstance(answers_raw, list):
            answers = [str(a) for a in answers_raw]
        elif isinstance(answers_raw, str) and answers_raw:
            answers = [a.strip() for a in answers_raw.split(";") if a.strip()]
        else:
            answers = []

        try:
            txid = int(raw.get("transaction_id", raw.get("id", 0)) or 0)
        except (ValueError, TypeError):
            txid = 0

        return DnsEvent(
            timestamp=raw["_time"],
            host=raw.get("host", ""),
            sourcetype=raw.get("sourcetype", self.SOURCETYPE),
            source=raw.get("source", ""),
            raw=raw.get("_raw", ""),
            query=raw.get("query", raw.get("name", "")),
            record_type=raw.get("record_type", raw.get("qtype_name", "")),
            src_ip=raw.get("src_ip", raw.get("client", "")),
            dest_ip=raw.get("dest_ip", raw.get("server", "")),
            reply_code=raw.get("reply_code", raw.get("rcode_name", "")),
            transaction_id=txid,
            answers=answers,
        )
