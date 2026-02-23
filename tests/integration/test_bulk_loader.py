"""
Integration test for the full parse → validate → index pipeline.
Loads the committed sample data files and verifies they index correctly.
"""
import os
import time
from pathlib import Path

import pytest

from src.opensearch_client import OpenSearchClient

ENDPOINT = os.environ.get("OPENSEARCH_ENDPOINT", "http://localhost:9200")
SAMPLE_DIR = Path(__file__).parent.parent.parent / "data" / "sample"


@pytest.fixture(scope="module")
def client() -> OpenSearchClient:
    c = OpenSearchClient(endpoint=ENDPOINT, use_ssl=False, verify_certs=False)
    for _ in range(10):
        if c.is_healthy():
            return c
        time.sleep(3)
    pytest.skip("OpenSearch not available at " + ENDPOINT)


@pytest.fixture(scope="module")
def loaded_indices(client) -> dict[str, int]:
    """Run the full pipeline once and return {index: doc_count}."""
    import subprocess, sys
    result = subprocess.run(
        [sys.executable, "execution/setup_opensearch.py", "--env", "integration-test", "--delete-existing"],
        capture_output=True,
        text=True,
        env={**os.environ, "OPENSEARCH_ENDPOINT": ENDPOINT},
    )
    assert result.returncode == 0, f"setup_opensearch failed: {result.stderr}"

    result = subprocess.run(
        [sys.executable, "execution/load_botsv2.py", "--sample"],
        capture_output=True,
        text=True,
        env={**os.environ, "OPENSEARCH_ENDPOINT": ENDPOINT},
    )
    assert result.returncode == 0, f"load_botsv2 failed: {result.stderr}"

    # Refresh all indices
    client._client.indices.refresh(index="botsv2-*")
    time.sleep(1)

    indices = [
        "botsv2-wineventlog-2017.08",
        "botsv2-sysmon-2017.08",
        "botsv2-suricata-2017.08",
        "botsv2-stream-dns-2017.08",
        "botsv2-stream-http-2017.08",
        "botsv2-pan-traffic-2017.08",
    ]
    return {idx: client.count(idx) for idx in indices}


class TestPipelineLoadsData:
    def test_wineventlog_has_events(self, loaded_indices):
        assert loaded_indices["botsv2-wineventlog-2017.08"] > 0

    def test_sysmon_has_events(self, loaded_indices):
        assert loaded_indices["botsv2-sysmon-2017.08"] > 0

    def test_suricata_has_events(self, loaded_indices):
        assert loaded_indices["botsv2-suricata-2017.08"] > 0

    def test_dns_has_events(self, loaded_indices):
        assert loaded_indices["botsv2-stream-dns-2017.08"] > 0

    def test_http_has_events(self, loaded_indices):
        assert loaded_indices["botsv2-stream-http-2017.08"] > 0

    def test_firewall_has_events(self, loaded_indices):
        assert loaded_indices["botsv2-pan-traffic-2017.08"] > 0


class TestDetectionQueries:
    """Verify that detection queries return results against the loaded sample data."""

    def test_brute_force_events_queryable(self, client, loaded_indices):
        resp = client.search(
            "botsv2-wineventlog-2017.08",
            {"query": {"term": {"EventCode": 4625}}},
        )
        assert resp["hits"]["total"]["value"] > 10

    def test_cryptomining_dns_queryable(self, client, loaded_indices):
        resp = client.search(
            "botsv2-stream-dns-2017.08",
            {"query": {"wildcard": {"query": "*minexmr*"}}},
        )
        assert resp["hits"]["total"]["value"] > 0

    def test_sysmon_mining_connection_queryable(self, client, loaded_indices):
        resp = client.search(
            "botsv2-sysmon-2017.08",
            {
                "query": {
                    "bool": {
                        "must": [
                            {"term": {"EventID": 3}},
                            {"term": {"DestinationPort": 4444}},
                        ]
                    }
                }
            },
        )
        assert resp["hits"]["total"]["value"] > 0

    def test_powershell_encoded_queryable(self, client, loaded_indices):
        resp = client.search(
            "botsv2-sysmon-2017.08",
            {
                "query": {
                    "bool": {
                        "must": [
                            {"term": {"EventID": 1}},
                            {"wildcard": {"CommandLine": "*EncodedCommand*"}},
                        ]
                    }
                }
            },
        )
        assert resp["hits"]["total"]["value"] > 0

    def test_psexec_queryable(self, client, loaded_indices):
        resp = client.search(
            "botsv2-sysmon-2017.08",
            {"query": {"wildcard": {"Image": "*PsExec*"}}},
        )
        assert resp["hits"]["total"]["value"] > 0
