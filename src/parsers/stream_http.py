from src.models.http_event import HttpEvent
from src.parsers.base import BaseParser


class StreamHttpParser(BaseParser):
    """Parser for stream:http events."""

    SOURCETYPE = "stream:http"

    def parse(self, raw: dict) -> HttpEvent:
        try:
            status = int(raw.get("status", 0) or 0)
        except (ValueError, TypeError):
            status = 0

        try:
            bytes_in = int(raw.get("bytes_in", 0) or 0)
        except (ValueError, TypeError):
            bytes_in = 0

        try:
            bytes_out = int(raw.get("bytes_out", 0) or 0)
        except (ValueError, TypeError):
            bytes_out = 0

        return HttpEvent(
            timestamp=raw["_time"],
            host=raw.get("host", ""),
            sourcetype=raw.get("sourcetype", self.SOURCETYPE),
            source=raw.get("source", ""),
            raw=raw.get("_raw", ""),
            url=raw.get("url", ""),
            uri_stem=raw.get("uri", raw.get("cs-uri-stem", "")),
            method=raw.get("http_method", raw.get("method", "")),
            status=status,
            src_ip=raw.get("src_ip", raw.get("c-ip", "")),
            dest_ip=raw.get("dest_ip", raw.get("s-ip", "")),
            dest_port=int(raw.get("dest_port", 80) or 80),
            user_agent=raw.get("http_user_agent", raw.get("cs(User-Agent)", "")),
            referer=raw.get("http_referer", raw.get("cs(Referer)", "")),
            bytes_in=bytes_in,
            bytes_out=bytes_out,
            content_type=raw.get("http_content_type", ""),
        )
