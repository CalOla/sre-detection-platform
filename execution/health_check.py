"""
Full-stack health check: validates OpenSearch cluster, index counts, and Grafana API.

Exit 0 = all checks pass. Exit 1 = one or more checks failed.

Usage:
    python execution/health_check.py --env local
    python execution/health_check.py --env dev
"""
import argparse
import logging
import os
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent.parent))
from src.opensearch_client import OpenSearchClient

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

REQUIRED_INDICES = [
    "botsv2-wineventlog-2017.08",
    "botsv2-sysmon-2017.08",
    "botsv2-suricata-2017.08",
    "botsv2-stream-dns-2017.08",
    "botsv2-stream-http-2017.08",
    "botsv2-pan-traffic-2017.08",
]


def check_opensearch(endpoint: str) -> list[str]:
    """Return list of failure messages (empty = all OK)."""
    failures: list[str] = []
    client = OpenSearchClient(endpoint=endpoint, use_ssl=endpoint.startswith("https"), verify_certs=True)

    if not client.is_healthy():
        failures.append(f"OpenSearch cluster is not healthy at {endpoint}")
        return failures  # No point checking indices if cluster is down

    health = client.get_cluster_health()
    status = health.get("status", "unknown")
    log.info("opensearch_cluster status=%s endpoint=%s", status, endpoint)

    for index in REQUIRED_INDICES:
        if not client.index_exists(index):
            failures.append(f"Required index missing: {index}")
        else:
            stats = client.get_index_stats(index)
            log.info("index=%s doc_count=%d size_bytes=%d", index, stats["doc_count"], stats["size_bytes"])

    return failures


def check_grafana(grafana_url: str, user: str, password: str) -> list[str]:
    """Return list of failure messages (empty = all OK)."""
    failures: list[str] = []
    try:
        resp = requests.get(f"{grafana_url}/api/health", timeout=10)
        if not resp.ok:
            failures.append(f"Grafana /api/health returned {resp.status_code}")
            return failures

        version = resp.json().get("version", "unknown")
        log.info("grafana_healthy version=%s url=%s", version, grafana_url)

        # Check datasource is configured
        ds_resp = requests.get(
            f"{grafana_url}/api/datasources/name/BOTSv2-OpenSearch",
            auth=(user, password),
            timeout=10,
        )
        if not ds_resp.ok:
            failures.append("Grafana datasource 'BOTSv2-OpenSearch' not found — run setup_grafana.py")
        else:
            log.info("grafana_datasource_ok uid=%s", ds_resp.json().get("uid"))

        # Check at least one dashboard exists in the botsv2 folder
        db_resp = requests.get(
            f"{grafana_url}/api/search?folderUIDs=botsv2&type=dash-db",
            auth=(user, password),
            timeout=10,
        )
        if db_resp.ok:
            dash_count = len(db_resp.json())
            log.info("grafana_dashboards_found count=%d", dash_count)
            if dash_count == 0:
                failures.append("No dashboards found in Grafana — run setup_grafana.py")
        else:
            failures.append(f"Grafana dashboard search failed: {db_resp.status_code}")

    except requests.RequestException as exc:
        failures.append(f"Grafana unreachable: {exc}")

    return failures


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate full stack is operational")
    parser.add_argument("--env", default="local", help="Environment label for logging")
    parser.add_argument(
        "--opensearch-endpoint",
        default=os.environ.get("OPENSEARCH_ENDPOINT", "http://localhost:9200"),
    )
    parser.add_argument(
        "--grafana-url",
        default=os.environ.get("GRAFANA_URL", "http://localhost:3000"),
    )
    parser.add_argument("--grafana-user", default=os.environ.get("GRAFANA_USER", "admin"))
    parser.add_argument("--grafana-password", default=os.environ.get("GRAFANA_PASSWORD", "admin"))
    parser.add_argument("--skip-grafana", action="store_true")
    args = parser.parse_args()

    log.info("health_check_start env=%s", args.env)
    all_failures: list[str] = []

    # OpenSearch
    os_failures = check_opensearch(args.opensearch_endpoint)
    all_failures.extend(os_failures)

    # Grafana
    if not args.skip_grafana:
        gf_failures = check_grafana(args.grafana_url, args.grafana_user, args.grafana_password)
        all_failures.extend(gf_failures)

    if all_failures:
        log.error("health_check_FAILED env=%s failures=%d", args.env, len(all_failures))
        for f in all_failures:
            log.error("  FAIL: %s", f)
        sys.exit(1)
    else:
        log.info("health_check_PASSED env=%s", args.env)


if __name__ == "__main__":
    main()
