"""
Provision Grafana data sources and dashboards via the Grafana HTTP API.

Usage:
    python execution/setup_grafana.py --env local
    python execution/setup_grafana.py --env dev --grafana-url https://grafana.example.com
"""
import argparse
import json
import logging
import os
import sys
from pathlib import Path

import requests
from requests.auth import HTTPBasicAuth

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

DASHBOARDS_DIR = Path(__file__).parent.parent / "dashboards"


def get_session(grafana_url: str, username: str, password: str) -> requests.Session:
    session = requests.Session()
    session.auth = HTTPBasicAuth(username, password)
    session.headers.update({"Content-Type": "application/json"})
    session.base_url = grafana_url.rstrip("/")  # type: ignore
    return session


def create_opensearch_datasource(session: requests.Session, opensearch_endpoint: str) -> None:
    """Create or update the OpenSearch data source in Grafana."""
    datasource = {
        "name": "BOTSv2-OpenSearch",
        "type": "grafana-opensearch-datasource",
        "access": "proxy",
        "url": opensearch_endpoint,
        "jsonData": {
            "version": "2.13.0",
            "timeField": "@timestamp",
            "logLevelField": "level",
            "logMessageField": "_raw",
            "maxConcurrentShardRequests": 5,
        },
        "isDefault": True,
    }

    url = f"{session.base_url}/api/datasources"  # type: ignore
    resp = session.post(url, json=datasource)

    if resp.status_code == 409:
        log.info("datasource_already_exists name=%s", datasource["name"])
    elif resp.ok:
        log.info("datasource_created name=%s id=%s", datasource["name"], resp.json().get("id"))
    else:
        log.error("datasource_create_failed status=%d body=%s", resp.status_code, resp.text)


def create_folder(session: requests.Session, folder_title: str = "BOTSv2 Detection Platform") -> int:
    """Create a Grafana folder for all dashboards. Returns folder ID."""
    url = f"{session.base_url}/api/folders"  # type: ignore
    resp = session.post(url, json={"title": folder_title, "uid": "botsv2"})
    if resp.status_code == 409:
        # Already exists — fetch it
        existing = session.get(f"{url}/botsv2")
        if existing.ok:
            return existing.json().get("id", 0)
    elif resp.ok:
        folder_id = resp.json().get("id", 0)
        log.info("folder_created title=%s id=%d", folder_title, folder_id)
        return folder_id
    return 0


def import_dashboard(session: requests.Session, dashboard_path: Path, folder_id: int) -> None:
    """Import a Grafana dashboard JSON file via the API."""
    with dashboard_path.open() as f:
        dashboard_json = json.load(f)

    # Reset the ID/UID so it creates fresh rather than conflicts
    dashboard_json.pop("id", None)
    payload = {
        "dashboard": dashboard_json,
        "folderId": folder_id,
        "overwrite": True,
    }

    url = f"{session.base_url}/api/dashboards/import"  # type: ignore
    resp = session.post(url, json=payload)
    if resp.ok:
        log.info("dashboard_imported title=%s", dashboard_json.get("title", dashboard_path.stem))
    else:
        log.error(
            "dashboard_import_failed file=%s status=%d body=%s",
            dashboard_path.name,
            resp.status_code,
            resp.text[:500],
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Provision Grafana dashboards and data sources")
    parser.add_argument("--env", default="local")
    parser.add_argument(
        "--grafana-url",
        default=os.environ.get("GRAFANA_URL", "http://localhost:3000"),
    )
    parser.add_argument("--grafana-user", default=os.environ.get("GRAFANA_USER", "admin"))
    parser.add_argument("--grafana-password", default=os.environ.get("GRAFANA_PASSWORD", "admin"))
    parser.add_argument(
        "--opensearch-endpoint",
        default=os.environ.get("OPENSEARCH_ENDPOINT", "http://opensearch:9200"),
    )
    args = parser.parse_args()

    session = get_session(args.grafana_url, args.grafana_user, args.grafana_password)

    # Verify connectivity
    health = session.get(f"{args.grafana_url}/api/health")
    if not health.ok:
        log.error("grafana_not_reachable url=%s", args.grafana_url)
        sys.exit(1)
    log.info("grafana_connected version=%s", health.json().get("version"))

    create_opensearch_datasource(session, args.opensearch_endpoint)
    folder_id = create_folder(session)

    if not DASHBOARDS_DIR.exists():
        log.warning("dashboards_dir_not_found path=%s", DASHBOARDS_DIR)
        return

    for dashboard_file in sorted(DASHBOARDS_DIR.glob("*.json")):
        import_dashboard(session, dashboard_file, folder_id)

    log.info("grafana_setup_complete env=%s", args.env)


if __name__ == "__main__":
    main()
