from src.models.http_event import HttpEvent
from src.parsers.base import BaseParser


class IISParser(BaseParser):
    """Parser for Microsoft IIS W3C log events (sourcetype: iis)."""

    SOURCETYPE = "iis"

    def parse(self, raw: dict) -> HttpEvent:
        def _int(key: str, default: int = 0) -> int:
            try:
                return int(raw.get(key, default) or default)
            except (ValueError, TypeError):
                return default

        # IIS field names use hyphens (cs-method) or underscores depending on Splunk version
        method = raw.get("cs_method") or raw.get("cs-method", "")
        uri_stem = raw.get("cs_uri_stem") or raw.get("cs-uri-stem", "")
        status = _int("sc_status") or _int("sc-status")
        src_ip = raw.get("c_ip") or raw.get("c-ip", "")
        dest_ip = raw.get("s_ip") or raw.get("s-ip", "")
        user_agent = raw.get("cs_User_Agent") or raw.get("cs(User-Agent)", "")
        referer = raw.get("cs_Referer") or raw.get("cs(Referer)", "")
        username = raw.get("cs_username") or raw.get("cs-username", "")
        bytes_out = _int("sc_bytes") or _int("sc-bytes")
        bytes_in = _int("cs_bytes") or _int("cs-bytes")
        time_taken = _int("time_taken")
        dest_port = _int("s_port") or _int("s-port") or 80

        return HttpEvent(
            timestamp=raw["_time"],
            host=raw.get("host", ""),
            sourcetype=raw.get("sourcetype", self.SOURCETYPE),
            source=raw.get("source", ""),
            raw=raw.get("_raw", ""),
            method=method,
            uri_stem=uri_stem,
            url=f"http://{dest_ip}{uri_stem}",
            status=status,
            src_ip=src_ip,
            dest_ip=dest_ip,
            dest_port=dest_port,
            user_agent=user_agent,
            referer=referer,
            username=username,
            bytes_in=bytes_in,
            bytes_out=bytes_out,
            time_taken_ms=time_taken,
        )
