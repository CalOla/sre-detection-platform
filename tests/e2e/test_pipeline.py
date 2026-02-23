"""
End-to-end pipeline smoke test.

Requires a running OpenSearch instance with sample data already loaded.
Set OPENSEARCH_ENDPOINT environment variable (defaults to localhost:9200).

Run with:
    pytest tests/e2e/test_pipeline.py -v
    OPENSEARCH_ENDPOINT=https://my-domain.us-east-1.es.amazonaws.com pytest tests/e2e/ -v
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parent.parent.parent
OPENSEARCH_ENDPOINT = os.environ.get("OPENSEARCH_ENDPOINT", "http://localhost:9200")

REQUIRED_INDICES = [
    "botsv2-wineventlog-2017.08",
    "botsv2-sysmon-2017.08",
    "botsv2-suricata-2017.08",
    "botsv2-stream-dns-2017.08",
    "botsv2-stream-http-2017.08",
    "botsv2-pan-traffic-2017.08",
]

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def opensearch_client():
    """Return an OpenSearchClient connected to the test endpoint."""
    sys.path.insert(0, str(REPO_ROOT))
    from src.opensearch_client import OpenSearchClient

    client = OpenSearchClient(
        endpoint=OPENSEARCH_ENDPOINT,
        use_ssl=OPENSEARCH_ENDPOINT.startswith("https"),
        verify_certs=True,
    )
    if not client.is_healthy():
        pytest.skip(f"OpenSearch not healthy at {OPENSEARCH_ENDPOINT} — skipping e2e tests")
    return client


# ---------------------------------------------------------------------------
# Cluster health
# ---------------------------------------------------------------------------

class TestClusterHealth:
    def test_cluster_is_healthy(self, opensearch_client):
        assert opensearch_client.is_healthy()

    def test_cluster_status_not_red(self, opensearch_client):
        health = opensearch_client.get_cluster_health()
        assert health.get("status") in ("green", "yellow"), (
            f"Cluster status is 'red' — data may be at risk. Health: {health}"
        )


# ---------------------------------------------------------------------------
# Index presence and data
# ---------------------------------------------------------------------------

class TestIndicesPresent:
    @pytest.mark.parametrize("index_name", REQUIRED_INDICES)
    def test_index_exists(self, opensearch_client, index_name):
        assert opensearch_client.index_exists(index_name), (
            f"Required index '{index_name}' not found. "
            "Run: python execution/setup_opensearch.py && python execution/load_botsv2.py --sample"
        )

    @pytest.mark.parametrize("index_name", REQUIRED_INDICES)
    def test_index_has_documents(self, opensearch_client, index_name):
        stats = opensearch_client.get_index_stats(index_name)
        assert stats["doc_count"] > 0, (
            f"Index '{index_name}' is empty. "
            "Run: python execution/load_botsv2.py --sample"
        )


# ---------------------------------------------------------------------------
# Sample data correctness
# ---------------------------------------------------------------------------

class TestSampleDataContent:
    def test_wineventlog_has_failed_logon_events(self, opensearch_client):
        """Brute force scenario: must have EventCode 4625 events."""
        resp = opensearch_client.search(
            "botsv2-wineventlog-2017.08",
            {"query": {"term": {"EventCode": 4625}}, "size": 0},
        )
        count = resp["hits"]["total"]["value"]
        assert count >= 50, f"Expected >= 50 failed logon events, got {count}"

    def test_sysmon_has_powershell_events(self, opensearch_client):
        """Malware scenario: must have PowerShell process creation events."""
        resp = opensearch_client.search(
            "botsv2-sysmon-2017.08",
            {
                "query": {
                    "bool": {
                        "must": [
                            {"term": {"EventID": 1}},
                            {"wildcard": {"CommandLine": "*EncodedCommand*"}},
                        ]
                    }
                },
                "size": 0,
            },
        )
        count = resp["hits"]["total"]["value"]
        assert count >= 1, "Expected at least 1 PowerShell -EncodedCommand event"

    def test_dns_has_mining_pool_queries(self, opensearch_client):
        """Cryptomining scenario: must have DNS queries to mining pool."""
        resp = opensearch_client.search(
            "botsv2-stream-dns-2017.08",
            {
                "query": {
                    "wildcard": {"query": "*minexmr*"}
                },
                "size": 0,
            },
        )
        count = resp["hits"]["total"]["value"]
        assert count >= 1, "Expected at least 1 DNS query to mining pool"

    def test_sysmon_has_mining_port_connections(self, opensearch_client):
        """Cryptomining scenario: must have Sysmon EID 3 to port 4444."""
        resp = opensearch_client.search(
            "botsv2-sysmon-2017.08",
            {
                "query": {
                    "bool": {
                        "must": [
                            {"term": {"EventID": 3}},
                            {"term": {"DestinationPort": 4444}},
                        ]
                    }
                },
                "size": 0,
            },
        )
        count = resp["hits"]["total"]["value"]
        assert count >= 1, "Expected at least 1 Sysmon network event to port 4444"

    def test_suricata_has_malware_alerts(self, opensearch_client):
        """Malware/cryptomining scenario: must have Suricata alerts."""
        resp = opensearch_client.search(
            "botsv2-suricata-2017.08",
            {
                "query": {"match_all": {}},
                "size": 0,
            },
        )
        count = resp["hits"]["total"]["value"]
        assert count >= 1, "Expected at least 1 Suricata alert"


# ---------------------------------------------------------------------------
# Detection engine against sample data
# ---------------------------------------------------------------------------

class TestDetectionEngineE2E:
    def test_brute_force_rule_fires(self, opensearch_client):
        """Brute force Sigma rule should match the 50+ 4625 events in sample data."""
        from src.detections.engine import DetectionEngine

        engine = DetectionEngine(opensearch_client)
        rules_dir = REPO_ROOT / "sigma_rules" / "brute_force"
        count = engine.load_rules(rules_dir)
        assert count > 0

        # Override timeframe to match historical data
        for rule in engine._rules:
            rule.timeframe_minutes = 60 * 24 * 365 * 10  # ~10 years — covers 2017 data

        matches = engine.run_all()
        # At least the windows_failed_logon_burst rule should fire
        titles = {m.rule.title for m in matches}
        assert any("Brute Force" in t or "Failed Logon" in t for t in titles), (
            f"Brute force rule did not fire. Matches: {titles}"
        )

    def test_cryptomining_rule_fires(self, opensearch_client):
        """Cryptomining DNS rule should match mining pool queries in sample data."""
        from src.detections.engine import DetectionEngine

        engine = DetectionEngine(opensearch_client)
        rules_dir = REPO_ROOT / "sigma_rules" / "cryptomining"
        engine.load_rules(rules_dir)

        for rule in engine._rules:
            rule.timeframe_minutes = 60 * 24 * 365 * 10

        matches = engine.run_all()
        assert len(matches) >= 1, (
            "Expected at least 1 cryptomining detection. "
            "Check that mining pool DNS events are in botsv2-stream-dns-2017.08"
        )

    def test_malware_rule_fires(self, opensearch_client):
        """PowerShell encoded command rule should match malware scenario data."""
        from src.detections.engine import DetectionEngine

        engine = DetectionEngine(opensearch_client)
        rules_dir = REPO_ROOT / "sigma_rules" / "malware"
        engine.load_rules(rules_dir)

        for rule in engine._rules:
            rule.timeframe_minutes = 60 * 24 * 365 * 10

        matches = engine.run_all()
        assert len(matches) >= 1, (
            "Expected at least 1 malware detection. "
            "Check that PowerShell / psexec events are in botsv2-sysmon-2017.08"
        )


# ---------------------------------------------------------------------------
# health_check.py script
# ---------------------------------------------------------------------------

class TestHealthCheckScript:
    def test_health_check_exits_zero_with_skip_grafana(self):
        """health_check.py should pass when OpenSearch is healthy (Grafana skipped)."""
        result = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "execution" / "health_check.py"),
                "--env", "e2e-test",
                "--opensearch-endpoint", OPENSEARCH_ENDPOINT,
                "--skip-grafana",
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 0, (
            f"health_check.py failed.\nSTDOUT: {result.stdout}\nSTDERR: {result.stderr}"
        )
        assert "health_check_PASSED" in result.stderr or "health_check_PASSED" in result.stdout
