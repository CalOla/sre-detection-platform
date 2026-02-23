from src.models.windows_event import WindowsEvent
from src.parsers.base import BaseParser


class WinEventLogParser(BaseParser):
    """Parser for WinEventLog:Security, WinEventLog:System, WinEventLog:Application."""

    SOURCETYPE = "WinEventLog:Security"

    def parse(self, raw: dict) -> WindowsEvent:
        # IpAddress is the canonical field for logon events; src_ip is an alias
        src_ip = raw.get("IpAddress") or raw.get("src_ip", "")
        # Normalize the loopback placeholder that Windows uses
        if src_ip in ("-", "::1", "127.0.0.1"):
            src_ip = ""

        account_name = (
            raw.get("Account_Name")
            or raw.get("TargetUserName")
            or raw.get("SubjectUserName", "")
        )

        logon_type_raw = raw.get("LogonType", 0)
        try:
            logon_type = int(logon_type_raw) if logon_type_raw else 0
        except (ValueError, TypeError):
            logon_type = 0

        return WindowsEvent(
            timestamp=raw["_time"],
            host=raw.get("host", ""),
            sourcetype=raw.get("sourcetype", self.SOURCETYPE),
            source=raw.get("source", ""),
            raw=raw.get("_raw", ""),
            event_code=int(raw.get("EventCode", 0)),
            account_name=account_name,
            target_domain=raw.get("TargetDomainName", raw.get("SubjectDomainName", "")),
            src_ip=src_ip,
            logon_type=logon_type,
            workstation_name=raw.get("WorkstationName", ""),
            status=raw.get("Status", ""),
            failure_reason=raw.get("FailureReason", ""),
            process_name=raw.get("NewProcessName", raw.get("ProcessName", "")),
            command_line=raw.get("CommandLine", ""),
            parent_process_name=raw.get("ParentProcessName", ""),
        )
