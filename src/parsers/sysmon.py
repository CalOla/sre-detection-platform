from src.models.sysmon_event import SysmonEvent
from src.parsers.base import BaseParser


class SysmonParser(BaseParser):
    """Parser for XmlWinEventLog:Microsoft-Windows-Sysmon/Operational."""

    SOURCETYPE = "XmlWinEventLog:Microsoft-Windows-Sysmon/Operational"

    def parse(self, raw: dict) -> SysmonEvent:
        dest_port_raw = raw.get("DestinationPort", 0)
        try:
            dest_port = int(dest_port_raw) if dest_port_raw else 0
        except (ValueError, TypeError):
            dest_port = 0

        initiated_raw = raw.get("Initiated", "false")
        initiated = str(initiated_raw).lower() == "true"

        signed_raw = raw.get("Signed", "false")
        signed = str(signed_raw).lower() == "true"

        return SysmonEvent(
            timestamp=raw["_time"],
            host=raw.get("host", ""),
            sourcetype=raw.get("sourcetype", self.SOURCETYPE),
            source=raw.get("source", ""),
            raw=raw.get("_raw", ""),
            event_id=int(raw.get("EventID", 0)),
            image=raw.get("Image", ""),
            command_line=raw.get("CommandLine", ""),
            parent_image=raw.get("ParentImage", ""),
            parent_command_line=raw.get("ParentCommandLine", ""),
            user=raw.get("User", ""),
            process_guid=raw.get("ProcessGuid", ""),
            hashes=raw.get("Hashes", ""),
            destination_ip=raw.get("DestinationIp", ""),
            destination_port=dest_port,
            destination_hostname=raw.get("DestinationHostname", ""),
            initiated=initiated,
            protocol=raw.get("Protocol", ""),
            image_loaded=raw.get("ImageLoaded", ""),
            signed=signed,
            signature=raw.get("Signature", ""),
            target_filename=raw.get("TargetFilename", ""),
            target_object=raw.get("TargetObject", ""),
            details=raw.get("Details", ""),
        )
