import logging
from typing import Optional

from src.parsers.base import BaseParser
from src.parsers.iis import IISParser
from src.parsers.pan_traffic import PanTrafficParser
from src.parsers.stream_dns import StreamDnsParser
from src.parsers.stream_http import StreamHttpParser
from src.parsers.suricata import SuricataParser
from src.parsers.sysmon import SysmonParser
from src.parsers.wineventlog import WinEventLogParser

log = logging.getLogger(__name__)

PARSER_REGISTRY: dict[str, type[BaseParser]] = {
    "WinEventLog:Security": WinEventLogParser,
    "WinEventLog:System": WinEventLogParser,
    "WinEventLog:Application": WinEventLogParser,
    "XmlWinEventLog:Microsoft-Windows-Sysmon/Operational": SysmonParser,
    "suricata": SuricataParser,
    "stream:dns": StreamDnsParser,
    "stream:http": StreamHttpParser,
    "pan:traffic": PanTrafficParser,
    "iis": IISParser,
}


def get_parser(sourcetype: str) -> Optional[BaseParser]:
    """Return a parser instance for the given sourcetype, or None if unsupported."""
    parser_class = PARSER_REGISTRY.get(sourcetype)
    if parser_class is None:
        log.debug("no_parser_registered", extra={"sourcetype": sourcetype})
        return None
    return parser_class()


__all__ = [
    "BaseParser",
    "WinEventLogParser",
    "SysmonParser",
    "SuricataParser",
    "StreamDnsParser",
    "StreamHttpParser",
    "PanTrafficParser",
    "IISParser",
    "PARSER_REGISTRY",
    "get_parser",
]
