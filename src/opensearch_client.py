"""Thin OpenSearch client wrapper used by all execution scripts."""
import logging
import os
from typing import Any, Iterator, Optional, Tuple

from opensearchpy import OpenSearch, RequestsHttpConnection, helpers
from opensearchpy.exceptions import NotFoundError, TransportError

log = logging.getLogger(__name__)


class OpenSearchClient:
    """Thin wrapper around opensearch-py for bulk indexing and search."""

    def __init__(
        self,
        endpoint: str = "",
        region: str = "us-east-1",
        use_ssl: bool = True,
        verify_certs: bool = True,
        http_auth: Optional[Tuple[str, str]] = None,
    ) -> None:
        endpoint = endpoint or os.environ.get("OPENSEARCH_ENDPOINT", "http://localhost:9200")
        # Strip trailing slash
        endpoint = endpoint.rstrip("/")

        use_ssl = use_ssl and endpoint.startswith("https")
        host = endpoint.replace("https://", "").replace("http://", "")

        kwargs: dict[str, Any] = {
            "hosts": [{"host": host, "port": 443 if use_ssl else 9200}],
            "use_ssl": use_ssl,
            "verify_certs": verify_certs,
            "connection_class": RequestsHttpConnection,
        }
        if http_auth:
            kwargs["http_auth"] = http_auth

        self._client = OpenSearch(**kwargs)
        self._endpoint = endpoint

    # ------------------------------------------------------------------
    # Index management
    # ------------------------------------------------------------------

    def index_exists(self, index: str) -> bool:
        return self._client.indices.exists(index=index)

    def create_index(self, index: str, body: dict) -> bool:
        """Create an index with the given mapping+settings body. Idempotent."""
        if self.index_exists(index):
            log.info("index_already_exists index=%s", index)
            return False
        self._client.indices.create(index=index, body=body)
        log.info("index_created index=%s", index)
        return True

    def delete_index(self, index: str) -> bool:
        """Delete an index. Returns False if it did not exist."""
        if not self.index_exists(index):
            return False
        self._client.indices.delete(index=index)
        log.info("index_deleted index=%s", index)
        return True

    def put_alias(self, index: str, alias: str) -> None:
        self._client.indices.put_alias(index=index, name=alias)
        log.info("alias_set alias=%s index=%s", alias, index)

    # ------------------------------------------------------------------
    # Data operations
    # ------------------------------------------------------------------

    def bulk_index(
        self,
        index: str,
        documents: list[dict],
        batch_size: int = 2000,
    ) -> tuple[int, int]:
        """Bulk index documents. Returns (success_count, error_count)."""
        actions = ({"_index": index, "_source": doc} for doc in documents)
        success, errors = helpers.bulk(
            self._client,
            actions,
            chunk_size=batch_size,
            raise_on_error=False,
        )
        if errors:
            log.warning("bulk_index_errors index=%s error_count=%d", index, len(errors))
        log.info("bulk_index_complete index=%s success=%d errors=%d", index, success, len(errors))
        return success, len(errors)

    def bulk_index_stream(
        self,
        index: str,
        document_stream: Iterator[dict],
        batch_size: int = 2000,
    ) -> tuple[int, int]:
        """Bulk index from a generator without loading all docs into memory."""
        actions = ({"_index": index, "_source": doc} for doc in document_stream)
        total_success = 0
        total_errors = 0
        for ok, item in helpers.streaming_bulk(
            self._client,
            actions,
            chunk_size=batch_size,
            raise_on_error=False,
        ):
            if ok:
                total_success += 1
            else:
                total_errors += 1
                log.warning("streaming_bulk_error item=%r", item)
        log.info(
            "streaming_bulk_complete index=%s success=%d errors=%d",
            index,
            total_success,
            total_errors,
        )
        return total_success, total_errors

    def search(self, index: str, query: dict, size: int = 100) -> dict:
        """Execute a search query and return the raw OpenSearch response."""
        return self._client.search(index=index, body=query, size=size)

    def count(self, index: str, query: Optional[dict] = None) -> int:
        """Return the count of documents matching the query."""
        body = {"query": query} if query else {}
        try:
            resp = self._client.count(index=index, body=body)
            return resp.get("count", 0)
        except NotFoundError:
            return 0

    # ------------------------------------------------------------------
    # Health / diagnostics
    # ------------------------------------------------------------------

    def get_cluster_health(self) -> dict:
        return self._client.cluster.health()

    def is_healthy(self) -> bool:
        try:
            health = self.get_cluster_health()
            return health.get("status") in ("green", "yellow")
        except TransportError:
            return False

    def get_index_stats(self, index: str) -> dict:
        """Return document count and store size for an index."""
        try:
            stats = self._client.indices.stats(index=index, metric="docs,store")
            idx_stats = stats["indices"].get(index, {})
            primaries = idx_stats.get("primaries", {})
            return {
                "doc_count": primaries.get("docs", {}).get("count", 0),
                "size_bytes": primaries.get("store", {}).get("size_in_bytes", 0),
            }
        except NotFoundError:
            return {"doc_count": 0, "size_bytes": 0}
