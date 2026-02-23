from src.models.base_event import BaseEvent

# Ports commonly used by Stratum cryptocurrency mining protocol
MINING_PORTS = frozenset([3333, 4444, 5555, 7777, 8888, 14444])


class FirewallEvent(BaseEvent):
    """Palo Alto Networks firewall traffic event (pan:traffic)."""

    src_ip: str = ""
    dest_ip: str = ""
    dest_port: int = 0
    src_port: int = 0
    action: str = ""  # allow, deny, drop, reset-client, reset-server
    app: str = ""
    bytes_total: int = 0
    bytes_sent: int = 0
    bytes_received: int = 0
    packets_total: int = 0
    session_end_reason: str = ""
    nat_src_ip: str = ""
    nat_dest_ip: str = ""
    rule_name: str = ""
    protocol: str = ""

    @property
    def is_allowed(self) -> bool:
        return self.action == "allow"

    @property
    def is_denied(self) -> bool:
        return self.action in ("deny", "drop")

    @property
    def is_mining_port(self) -> bool:
        return self.dest_port in MINING_PORTS
