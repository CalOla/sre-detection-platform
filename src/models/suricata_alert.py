from src.models.base_event import BaseEvent


class SuricataAlert(BaseEvent):
    """Suricata EVE JSON alert event."""

    alert_signature: str = ""
    alert_category: str = ""
    alert_severity: int = 3  # 1=critical, 2=major, 3=minor
    alert_rev: int = 0
    src_ip: str = ""
    dest_ip: str = ""
    dest_port: int = 0
    src_port: int = 0
    proto: str = ""
    # Packet info
    payload: str = ""
    app_proto: str = ""

    @property
    def is_critical(self) -> bool:
        return self.alert_severity == 1

    @property
    def is_cryptomining(self) -> bool:
        return any(
            kw in self.alert_signature.lower()
            for kw in ("coinminer", "mining", "bitcoin", "monero", "stratum")
        )

    @property
    def is_malware(self) -> bool:
        return any(
            kw in self.alert_category.lower()
            for kw in ("trojan", "malware", "exploit", "c2", "command and control")
        )
