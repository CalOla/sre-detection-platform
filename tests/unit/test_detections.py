"""Unit tests for the detection engine and alert manager."""
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.detections.engine import DetectionEngine, DetectionMatch, DetectionRule
from src.detections.opensearch_translator import SigmaTranslator

SIGMA_RULES_DIR = Path(__file__).parent.parent.parent / "sigma_rules"


# ---------------------------------------------------------------------------
# DetectionRule helpers
# ---------------------------------------------------------------------------

def _make_rule(
    title: str = "Test Rule",
    level: str = "medium",
    index: str = "botsv2-*",
    threshold: int = 1,
    timeframe_minutes: int = 60,
    groupby=None,
) -> DetectionRule:
    return DetectionRule(
        id="test-rule-id",
        title=title,
        level=level,
        index=index,
        query={"query": {"term": {"EventCode": 4625}}},
        threshold=threshold,
        timeframe_minutes=timeframe_minutes,
        groupby=groupby or [],
    )


# ---------------------------------------------------------------------------
# DetectionRule
# ---------------------------------------------------------------------------

class TestDetectionRule:
    def test_summary_includes_title_and_level(self):
        rule = _make_rule(title="Brute Force", level="high")
        match = DetectionMatch(rule=rule, hit_count=50, aggregations={})
        assert "HIGH" in match.summary
        assert "Brute Force" in match.summary
        assert "50" in match.summary

    def test_summary_includes_timeframe(self):
        rule = _make_rule(timeframe_minutes=5)
        match = DetectionMatch(rule=rule, hit_count=15, aggregations={})
        assert "5m" in match.summary

    def test_dataclass_defaults(self):
        rule = _make_rule()
        assert rule.tags == []
        assert rule.groupby == []
        assert rule.sigma_path == ""


# ---------------------------------------------------------------------------
# DetectionEngine._parse_timeframe
# ---------------------------------------------------------------------------

class TestParseTimeframe:
    def test_minutes(self):
        assert DetectionEngine._parse_timeframe("5m") == 5
        assert DetectionEngine._parse_timeframe("30m") == 30

    def test_hours(self):
        assert DetectionEngine._parse_timeframe("1h") == 60
        assert DetectionEngine._parse_timeframe("2h") == 120
        assert DetectionEngine._parse_timeframe("24h") == 1440

    def test_days(self):
        assert DetectionEngine._parse_timeframe("1d") == 1440
        assert DetectionEngine._parse_timeframe("7d") == 10080

    def test_default_on_unknown(self):
        assert DetectionEngine._parse_timeframe("unknown") == 60

    def test_whitespace_stripped(self):
        assert DetectionEngine._parse_timeframe("  5m  ") == 5


# ---------------------------------------------------------------------------
# DetectionEngine.load_rules
# ---------------------------------------------------------------------------

class TestDetectionEngineLoadRules:
    def test_loads_all_sigma_rules(self):
        client = MagicMock()
        engine = DetectionEngine(client)
        count = engine.load_rules(SIGMA_RULES_DIR)
        assert count == 10  # 3 brute_force + 3 cryptomining + 4 malware

    def test_rules_have_required_fields(self):
        client = MagicMock()
        engine = DetectionEngine(client)
        engine.load_rules(SIGMA_RULES_DIR)
        for rule in engine._rules:
            assert rule.title
            assert rule.level in ("low", "medium", "high", "critical")
            assert rule.index
            assert "query" in rule.query
            assert rule.timeframe_minutes > 0

    def test_rules_have_queries(self):
        client = MagicMock()
        engine = DetectionEngine(client)
        engine.load_rules(SIGMA_RULES_DIR)
        for rule in engine._rules:
            assert isinstance(rule.query, dict)
            assert "query" in rule.query

    def test_skip_invalid_rule_gracefully(self, tmp_path):
        """Engine should skip rules with unsupported modifiers, not crash."""
        bad_rule = tmp_path / "bad.yml"
        bad_rule.write_text(
            "title: Bad\n"
            "status: stable\n"
            "detection:\n"
            "  selection:\n"
            "    CommandLine|regex: '.*bad.*'\n"  # unsupported modifier → SigmaTranslationError
            "  condition: selection\n"
        )
        client = MagicMock()
        engine = DetectionEngine(client)
        # Should not raise — gracefully skip rule with unsupported modifier
        count = engine.load_rules(tmp_path)
        assert count == 0  # bad rule skipped

    def test_rules_loaded_from_subdirectories(self):
        client = MagicMock()
        engine = DetectionEngine(client)
        engine.load_rules(SIGMA_RULES_DIR)
        categories = {Path(r.sigma_path).parent.name for r in engine._rules}
        assert "brute_force" in categories
        assert "cryptomining" in categories
        assert "malware" in categories


# ---------------------------------------------------------------------------
# DetectionEngine._evaluate
# ---------------------------------------------------------------------------

class TestDetectionEngineEvaluate:
    def _make_engine_with_mock(self, hit_count: int) -> DetectionEngine:
        client = MagicMock()
        client.search.return_value = {
            "hits": {"total": {"value": hit_count}},
            "aggregations": {},
        }
        engine = DetectionEngine(client)
        return engine

    def test_returns_match_when_threshold_exceeded(self):
        engine = self._make_engine_with_mock(hit_count=25)
        rule = _make_rule(threshold=10)
        match = engine._evaluate(rule)
        assert match is not None
        assert match.hit_count == 25

    def test_returns_none_when_below_threshold(self):
        engine = self._make_engine_with_mock(hit_count=5)
        rule = _make_rule(threshold=10)
        match = engine._evaluate(rule)
        assert match is None

    def test_returns_match_at_exact_threshold(self):
        engine = self._make_engine_with_mock(hit_count=10)
        rule = _make_rule(threshold=10)
        match = engine._evaluate(rule)
        assert match is not None

    def test_returns_none_on_zero_hits(self):
        engine = self._make_engine_with_mock(hit_count=0)
        rule = _make_rule(threshold=1)
        match = engine._evaluate(rule)
        assert match is None

    def test_adds_time_filter_to_query(self):
        client = MagicMock()
        client.search.return_value = {"hits": {"total": {"value": 5}}, "aggregations": {}}
        engine = DetectionEngine(client)
        rule = _make_rule(threshold=1, timeframe_minutes=5)
        engine._evaluate(rule)

        # Verify search was called with a time range filter added
        call_args = client.search.call_args
        search_body = call_args[0][1]
        query_str = str(search_body)
        assert "@timestamp" in query_str
        assert "now-5m" in query_str

    def test_adds_aggregations_for_groupby_fields(self):
        client = MagicMock()
        client.search.return_value = {"hits": {"total": {"value": 15}}, "aggregations": {}}
        engine = DetectionEngine(client)
        rule = _make_rule(threshold=1, groupby=["IpAddress", "Account_Name"])
        engine._evaluate(rule)

        search_body = client.search.call_args[0][1]
        assert "aggs" in search_body
        assert "by_ipaddress" in search_body["aggs"]

    def test_returns_none_on_opensearch_exception(self):
        client = MagicMock()
        client.search.side_effect = ConnectionError("OpenSearch unreachable")
        engine = DetectionEngine(client)
        rule = _make_rule(threshold=1)
        # Should not raise — return None gracefully
        match = engine._evaluate(rule)
        assert match is None


# ---------------------------------------------------------------------------
# DetectionEngine.run_all
# ---------------------------------------------------------------------------

class TestDetectionEngineRunAll:
    def test_run_all_returns_only_matches(self):
        client = MagicMock()
        # Alternate: first rule matches, second doesn't, third matches
        client.search.side_effect = [
            {"hits": {"total": {"value": 25}}, "aggregations": {}},
            {"hits": {"total": {"value": 0}}, "aggregations": {}},
            {"hits": {"total": {"value": 15}}, "aggregations": {}},
        ]
        engine = DetectionEngine(client)
        engine._rules = [
            _make_rule(title="Rule A", threshold=10),
            _make_rule(title="Rule B", threshold=10),
            _make_rule(title="Rule C", threshold=10),
        ]
        matches = engine.run_all()
        assert len(matches) == 2
        titles = {m.rule.title for m in matches}
        assert "Rule A" in titles
        assert "Rule C" in titles

    def test_run_all_continues_after_single_rule_error(self):
        client = MagicMock()
        client.search.side_effect = [
            ConnectionError("timeout"),
            {"hits": {"total": {"value": 5}}, "aggregations": {}},
        ]
        engine = DetectionEngine(client)
        engine._rules = [
            _make_rule(title="Rule Broken", threshold=1),
            _make_rule(title="Rule OK", threshold=1),
        ]
        matches = engine.run_all()
        # Broken rule skipped, OK rule still runs
        assert len(matches) == 1
        assert matches[0].rule.title == "Rule OK"

    def test_run_all_with_no_rules_returns_empty(self):
        client = MagicMock()
        engine = DetectionEngine(client)
        matches = engine.run_all()
        assert matches == []


# ---------------------------------------------------------------------------
# Real Sigma rule translation smoke tests
# ---------------------------------------------------------------------------

class TestRealRuleTranslations:
    """Verify that all real Sigma rules translate without error."""

    @pytest.mark.parametrize(
        "rule_path",
        sorted(SIGMA_RULES_DIR.rglob("*.yml")),
        ids=lambda p: p.stem,
    )
    def test_rule_translates_successfully(self, rule_path: Path):
        translator = SigmaTranslator()
        dsl = translator.translate(rule_path)
        assert "query" in dsl
        assert isinstance(dsl["query"], dict)

    @pytest.mark.parametrize(
        "rule_path",
        sorted(SIGMA_RULES_DIR.rglob("*.yml")),
        ids=lambda p: p.stem,
    )
    def test_rule_validates_without_errors(self, rule_path: Path):
        translator = SigmaTranslator()
        errors = translator.validate(rule_path)
        assert errors == [], f"Validation errors in {rule_path.name}: {errors}"
