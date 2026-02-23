import logging
import sys
from abc import ABC, abstractmethod
from typing import Iterator

from src.models.base_event import BaseEvent

log = logging.getLogger(__name__)


class BaseParser(ABC):
    """Abstract base class for all BOTSv2 sourcetype parsers.

    Subclasses implement parse() for a single raw BOTSv2 JSON document.
    parse_stream() handles batches with per-record error isolation.
    """

    SOURCETYPE: str = ""

    @abstractmethod
    def parse(self, raw: dict) -> BaseEvent:
        """Parse a single raw BOTSv2 document into a typed model.

        Args:
            raw: Flat dict from a BOTSv2 JSON export (includes _time, host,
                 sourcetype, _raw, and all sourcetype-specific fields).

        Returns:
            A typed BaseEvent subclass instance.

        Raises:
            KeyError: If a required field is missing.
            ValueError: If a field value cannot be coerced to the expected type.
        """
        ...

    def parse_stream(self, records: Iterator[dict]) -> Iterator[BaseEvent]:
        """Parse multiple records, skipping and logging individual failures.

        Yields parsed events. Failed records are logged at WARNING and skipped —
        they never propagate exceptions to the caller. This makes the pipeline
        resilient to malformed or unexpected event shapes in the dataset.
        """
        success = 0
        failures = 0
        for record in records:
            try:
                yield self.parse(record)
                success += 1
            except Exception as exc:
                failures += 1
                log.warning(
                    "parse_failed sourcetype=%s error=%s raw_preview=%.200r",
                    self.SOURCETYPE,
                    exc,
                    record.get("_raw", ""),
                )
        log.info(
            "parse_stream_complete sourcetype=%s success=%d failures=%d",
            self.SOURCETYPE,
            success,
            failures,
        )
