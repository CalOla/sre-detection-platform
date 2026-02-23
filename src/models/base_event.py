import re
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, field_validator


class BaseEvent(BaseModel):
    """Common fields present on every BOTSv2 event regardless of sourcetype."""

    timestamp: datetime
    host: str
    sourcetype: str
    source: str = ""
    index: str = "botsv2"
    raw: str = ""

    model_config = {"populate_by_name": True}

    @field_validator("timestamp", mode="before")
    @classmethod
    def parse_timestamp(cls, v: Any) -> datetime:
        if isinstance(v, datetime):
            return v
        if isinstance(v, (int, float)):
            return datetime.fromtimestamp(float(v), tz=timezone.utc)
        if isinstance(v, str):
            # Unix epoch with milliseconds: "1503698829.000"
            if re.match(r"^\d+\.\d+$", v):
                return datetime.fromtimestamp(float(v), tz=timezone.utc)
            # ISO 8601 with offset: "2017-08-25T22:07:09.000+0000"
            v = v.replace("+0000", "+00:00").replace("Z", "+00:00")
            return datetime.fromisoformat(v)
        raise ValueError(f"Cannot parse timestamp: {v!r}")

    def to_opensearch_doc(self) -> dict:
        """Return a flat dict ready for OpenSearch bulk indexing."""
        d = self.model_dump()
        d["@timestamp"] = d.pop("timestamp").isoformat()
        d["_raw"] = d.pop("raw")
        return d
