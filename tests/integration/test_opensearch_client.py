"""
Integration tests for OpenSearchClient against a real OpenSearch instance.

Requires: docker compose up -d (OpenSearch at http://localhost:9200)
Or set OPENSEARCH_ENDPOINT env var to point at another instance.

Run with: pytest tests/integration/ -v
"""
import os
import time

import pytest

from src.opensearch_client import OpenSearchClient

ENDPOINT = os.environ.get("OPENSEARCH_ENDPOINT", "http://localhost:9200")
TEST_INDEX = "test-integration-botsv2"


@pytest.fixture(scope="module")
def client() -> OpenSearchClient:
    c = OpenSearchClient(endpoint=ENDPOINT, use_ssl=False, verify_certs=False)
    # Wait up to 30s for OpenSearch to be ready
    for _ in range(10):
        if c.is_healthy():
            return c
        time.sleep(3)
    pytest.skip("OpenSearch not available at " + ENDPOINT)


@pytest.fixture(autouse=True)
def cleanup_test_index(client):
    """Delete the test index before and after each test."""
    client.delete_index(TEST_INDEX)
    yield
    client.delete_index(TEST_INDEX)


class TestOpenSearchClientHealth:
    def test_cluster_is_healthy(self, client):
        assert client.is_healthy() is True

    def test_cluster_health_has_status(self, client):
        health = client.get_cluster_health()
        assert health.get("status") in ("green", "yellow", "red")


class TestIndexManagement:
    MAPPING = {
        "mappings": {
            "properties": {
                "@timestamp": {"type": "date"},
                "host":       {"type": "keyword"},
                "event_code": {"type": "integer"},
            }
        }
    }

    def test_create_index(self, client):
        created = client.create_index(TEST_INDEX, self.MAPPING)
        assert created is True
        assert client.index_exists(TEST_INDEX) is True

    def test_create_index_idempotent(self, client):
        client.create_index(TEST_INDEX, self.MAPPING)
        # Second call returns False (already exists) and does not raise
        created = client.create_index(TEST_INDEX, self.MAPPING)
        assert created is False

    def test_delete_index(self, client):
        client.create_index(TEST_INDEX, self.MAPPING)
        deleted = client.delete_index(TEST_INDEX)
        assert deleted is True
        assert client.index_exists(TEST_INDEX) is False

    def test_delete_nonexistent_returns_false(self, client):
        assert client.delete_index("nonexistent-index-xyz") is False


class TestBulkIndexing:
    MAPPING = {"mappings": {"properties": {"@timestamp": {"type": "date"}, "host": {"type": "keyword"}}}}

    def test_bulk_index_documents(self, client):
        client.create_index(TEST_INDEX, self.MAPPING)
        docs = [
            {"@timestamp": "2017-08-25T14:00:00+00:00", "host": f"host-{i}", "_raw": "raw"}
            for i in range(50)
        ]
        success, errors = client.bulk_index(TEST_INDEX, docs)
        assert errors == 0
        assert success == 50

    def test_count_after_indexing(self, client):
        client.create_index(TEST_INDEX, self.MAPPING)
        docs = [{"@timestamp": "2017-08-25T14:00:00+00:00", "host": "test"} for _ in range(10)]
        client.bulk_index(TEST_INDEX, docs)

        # Force refresh so count is accurate
        client._client.indices.refresh(index=TEST_INDEX)
        count = client.count(TEST_INDEX)
        assert count == 10

    def test_search_returns_indexed_docs(self, client):
        client.create_index(TEST_INDEX, self.MAPPING)
        docs = [{"@timestamp": "2017-08-25T14:00:00+00:00", "host": "brute-force-host"}]
        client.bulk_index(TEST_INDEX, docs)
        client._client.indices.refresh(index=TEST_INDEX)

        resp = client.search(TEST_INDEX, {"query": {"term": {"host": "brute-force-host"}}})
        hits = resp["hits"]["total"]["value"]
        assert hits == 1

    def test_bulk_index_stream(self, client):
        client.create_index(TEST_INDEX, self.MAPPING)

        def doc_stream():
            for i in range(100):
                yield {"@timestamp": "2017-08-25T14:00:00+00:00", "host": f"stream-host-{i}"}

        success, errors = client.bulk_index_stream(TEST_INDEX, doc_stream())
        assert errors == 0
        assert success == 100
