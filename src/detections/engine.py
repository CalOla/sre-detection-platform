"""
Detection engine: loads compiled Sigma rules and evaluates them against OpenSearch.
"""
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

import yaml

from src.detections.opensearch_translator import SigmaTranslator
from src.opensearch_client import OpenSearchClient

log = logging.getLogger(__name__)


@dataclass
class DetectionRule:
    id: str
    title: str
    level: str
    index: str
    query: dict
    timeframe_minutes: int = 60
    groupby: list[str] = field(default_factory=list)
    threshold: int = 1
    tags: list[str] = field(default_factory=list)
    sigma_path: str = ""


@dataclass
class DetectionMatch:
    rule: DetectionRule
    hit_count: int
    aggregations: dict
    evaluated_at: datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))

    @property
    def summary(self) -> str:
        return (
            f"[{self.rule.level.upper()}] {self.rule.title} — "
            f"{self.hit_count} events in the last {self.rule.timeframe_minutes}m"
        )


class DetectionEngine:
    """Loads Sigma rules from a directory and evaluates them against OpenSearch."""

    def __init__(self, client: OpenSearchClient) -> None:
        self._client = client
        self._translator = SigmaTranslator()
        self._rules: list[DetectionRule] = []

    def load_rules(self, rules_dir: Path) -> int:
        """Load all Sigma YAML rules from rules_dir recursively."""
        loaded = 0
        for rule_path in sorted(rules_dir.rglob("*.yml")):
            try:
                rule = self._load_rule(rule_path)
                self._rules.append(rule)
                loaded += 1
            except Exception as exc:
                log.warning("rule_load_failed path=%s error=%s", rule_path, exc)
        log.info("rules_loaded count=%d", loaded)
        return loaded

    def _load_rule(self, rule_path: Path) -> DetectionRule:
        with rule_path.open() as f:
            raw: dict = yaml.safe_load(f)

        detection = raw["detection"]
        timeframe_str: str = detection.get("timeframe", "1h")
        timeframe_minutes = self._parse_timeframe(timeframe_str)

        dsl = self._translator.translate(rule_path)

        return DetectionRule(
            id=raw.get("id", rule_path.stem),
            title=raw["title"],
            level=raw.get("level", "medium"),
            index=raw.get("opensearch_index", "botsv2-*"),
            query=dsl,
            timeframe_minutes=timeframe_minutes,
            groupby=detection.get("groupby", []),
            threshold=int(detection.get("threshold", 1)),
            tags=raw.get("tags", []),
            sigma_path=str(rule_path),
        )

    def run_all(self) -> list[DetectionMatch]:
        """Evaluate all loaded rules and return matches that exceed their threshold."""
        matches: list[DetectionMatch] = []
        for rule in self._rules:
            try:
                match = self._evaluate(rule)
                if match:
                    matches.append(match)
                    log.info("detection_match rule=%s hits=%d", rule.title, match.hit_count)
            except Exception as exc:
                log.warning("rule_evaluation_failed rule=%s error=%s", rule.title, exc)
        return matches

    def _evaluate(self, rule: DetectionRule) -> Optional[DetectionMatch]:
        """Run one rule against OpenSearch. Return a match if threshold exceeded."""
        time_filter = {
            "range": {
                "@timestamp": {
                    "gte": f"now-{rule.timeframe_minutes}m",
                    "lte": "now",
                }
            }
        }

        # Add time filter to the rule query
        base_query = rule.query.get("query", {})
        if "bool" in base_query:
            must_list = base_query["bool"].setdefault("must", [])
            if isinstance(must_list, list):
                must_list.append(time_filter)
            elif isinstance(must_list, dict):
                base_query["bool"]["must"] = [must_list, time_filter]
        else:
            base_query = {"bool": {"must": [base_query, time_filter]}}

        search_body: dict[str, Any] = {"query": base_query, "size": 0}

        # Add aggregations for groupby fields
        if rule.groupby:
            aggs: dict = {}
            nested = aggs
            for gf in rule.groupby:
                agg_name = f"by_{gf.lower().replace('.', '_')}"
                nested[agg_name] = {"terms": {"field": gf, "size": 50}}
                nested = nested[agg_name].setdefault("aggs", {})
            search_body["aggs"] = aggs

        try:
            resp = self._client.search(rule.index, search_body, size=0)
        except Exception as exc:
            log.warning("opensearch_search_failed rule=%s error=%s", rule.title, exc)
            return None

        hit_count = resp.get("hits", {}).get("total", {}).get("value", 0)
        if hit_count >= rule.threshold:
            return DetectionMatch(
                rule=rule,
                hit_count=hit_count,
                aggregations=resp.get("aggregations", {}),
            )
        return None

    @staticmethod
    def _parse_timeframe(timeframe: str) -> int:
        """Parse Sigma timeframe string (e.g. '5m', '1h', '24h') to minutes."""
        timeframe = timeframe.strip().lower()
        if timeframe.endswith("m"):
            return int(timeframe[:-1])
        if timeframe.endswith("h"):
            return int(timeframe[:-1]) * 60
        if timeframe.endswith("d"):
            return int(timeframe[:-1]) * 60 * 24
        return 60  # default 1h
