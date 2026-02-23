from src.models.base_event import BaseEvent

# Known cryptocurrency mining pool domains (subset for detection)
MINING_POOL_DOMAINS = frozenset(
    [
        "pool.minexmr.com",
        "xmr.pool.minergate.com",
        "monero.crypto-pool.fr",
        "xmrpool.eu",
        "monerohash.com",
        "supportxmr.com",
        "nanopool.org",
        "f2pool.com",
        "nicehash.com",
        "pool.hashvault.pro",
        "rx.unmineable.com",
        "xmr.2miners.com",
    ]
)


class DnsEvent(BaseEvent):
    """stream:dns event from Splunk stream."""

    query: str = ""
    record_type: str = ""
    src_ip: str = ""
    dest_ip: str = ""
    reply_code: str = ""
    transaction_id: int = 0
    answers: list[str] = []

    @property
    def is_mining_pool_query(self) -> bool:
        return any(self.query.lower().endswith(domain) for domain in MINING_POOL_DOMAINS)

    @property
    def is_nxdomain(self) -> bool:
        return self.reply_code.upper() == "NXDOMAIN"
