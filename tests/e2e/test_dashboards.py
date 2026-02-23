"""
End-to-end Grafana dashboard smoke tests.

Requires a running Grafana instance. Set environment variables:
  GRAFANA_URL     (default: http://localhost:3000)
  GRAFANA_USER    (default: admin)
  GRAFANA_PASSWORD (default: admin)

Run with:
    pytest tests/e2e/test_dashboards.py -v

These tests validate the Grafana API is healthy and dashboards were provisioned
correctly via setup_grafana.py. They do NOT render panels or validate data.
"""
import os

import pytest
import requests

GRAFANA_URL = os.environ.get("GRAFANA_URL", "http://localhost:3000")
GRAFANA_USER = os.environ.get("GRAFANA_USER", "admin")
GRAFANA_PASSWORD = os.environ.get("GRAFANA_PASSWORD", "admin")
GRAFANA_AUTH = (GRAFANA_USER, GRAFANA_PASSWORD)

EXPECTED_DASHBOARD_TITLES = {
    "BOTSv2 Overview",
    "Brute Force Investigation",
    "Cryptomining Hunting",
    "Malware & Lateral Movement",
}

EXPECTED_DATASOURCE_NAME = "BOTSv2-OpenSearch"


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def grafana_healthy():
    """Check Grafana API health. Skip all tests if unreachable."""
    try:
        resp = requests.get(f"{GRAFANA_URL}/api/health", timeout=10)
        if not resp.ok:
            pytest.skip(f"Grafana returned {resp.status_code} — skipping dashboard tests")
    except requests.RequestException as exc:
        pytest.skip(f"Grafana unreachable at {GRAFANA_URL}: {exc} — skipping dashboard tests")
    return resp.json()


# ---------------------------------------------------------------------------
# API health
# ---------------------------------------------------------------------------

class TestGrafanaHealth:
    def test_api_health_returns_ok(self, grafana_healthy):
        assert grafana_healthy.get("database") == "ok", (
            f"Grafana database not OK: {grafana_healthy}"
        )

    def test_version_reported(self, grafana_healthy):
        assert "version" in grafana_healthy
        version = grafana_healthy["version"]
        assert version, "Grafana version string is empty"
        # Expect at least Grafana 10.x
        major = int(version.split(".")[0])
        assert major >= 10, f"Expected Grafana 10+, got {version}"


# ---------------------------------------------------------------------------
# Datasource
# ---------------------------------------------------------------------------

class TestGrafanaDatasource:
    def test_opensearch_datasource_exists(self, grafana_healthy):
        resp = requests.get(
            f"{GRAFANA_URL}/api/datasources/name/{EXPECTED_DATASOURCE_NAME}",
            auth=GRAFANA_AUTH,
            timeout=10,
        )
        assert resp.status_code == 200, (
            f"Datasource '{EXPECTED_DATASOURCE_NAME}' not found (HTTP {resp.status_code}). "
            "Run: python execution/setup_grafana.py"
        )

    def test_datasource_type_is_opensearch(self, grafana_healthy):
        resp = requests.get(
            f"{GRAFANA_URL}/api/datasources/name/{EXPECTED_DATASOURCE_NAME}",
            auth=GRAFANA_AUTH,
            timeout=10,
        )
        if resp.status_code != 200:
            pytest.skip("Datasource not found — skipping type check")
        ds = resp.json()
        # Grafana uses "grafana-opensearch-datasource" as the type ID
        assert "opensearch" in ds.get("type", "").lower(), (
            f"Expected OpenSearch datasource type, got: {ds.get('type')}"
        )


# ---------------------------------------------------------------------------
# Dashboards
# ---------------------------------------------------------------------------

class TestGrafanaDashboards:
    def _get_dashboards(self) -> list[dict]:
        resp = requests.get(
            f"{GRAFANA_URL}/api/search?type=dash-db",
            auth=GRAFANA_AUTH,
            timeout=10,
        )
        assert resp.ok, f"Dashboard search failed: HTTP {resp.status_code}"
        return resp.json()

    def test_at_least_four_dashboards_exist(self, grafana_healthy):
        dashboards = self._get_dashboards()
        assert len(dashboards) >= 4, (
            f"Expected >= 4 dashboards, found {len(dashboards)}. "
            "Run: python execution/setup_grafana.py"
        )

    def test_expected_dashboard_titles_present(self, grafana_healthy):
        dashboards = self._get_dashboards()
        found_titles = {d["title"] for d in dashboards}
        missing = EXPECTED_DASHBOARD_TITLES - found_titles
        assert not missing, (
            f"Missing dashboards: {missing}. "
            f"Found: {found_titles}. "
            "Run: python execution/setup_grafana.py"
        )

    def test_dashboards_in_botsv2_folder(self, grafana_healthy):
        resp = requests.get(
            f"{GRAFANA_URL}/api/search?folderUIDs=botsv2&type=dash-db",
            auth=GRAFANA_AUTH,
            timeout=10,
        )
        assert resp.ok
        folder_dashboards = resp.json()
        assert len(folder_dashboards) >= 4, (
            f"Expected >= 4 dashboards in 'botsv2' folder, found {len(folder_dashboards)}."
        )

    def test_overview_dashboard_has_panels(self, grafana_healthy):
        """Overview dashboard must have at least 4 panels."""
        dashboards = self._get_dashboards()
        overview = next((d for d in dashboards if "Overview" in d["title"]), None)
        if overview is None:
            pytest.skip("Overview dashboard not found — run setup_grafana.py first")

        uid = overview["uid"]
        resp = requests.get(
            f"{GRAFANA_URL}/api/dashboards/uid/{uid}",
            auth=GRAFANA_AUTH,
            timeout=10,
        )
        assert resp.ok, f"Failed to fetch dashboard uid={uid}"
        dashboard_data = resp.json()
        panels = dashboard_data.get("dashboard", {}).get("panels", [])
        assert len(panels) >= 4, (
            f"Overview dashboard has only {len(panels)} panels — expected >= 4"
        )


# ---------------------------------------------------------------------------
# Alert rules
# ---------------------------------------------------------------------------

class TestGrafanaAlerts:
    def test_alert_rules_exist(self, grafana_healthy):
        """At least some alert rules should be configured."""
        resp = requests.get(
            f"{GRAFANA_URL}/api/ruler/grafana/api/v1/rules",
            auth=GRAFANA_AUTH,
            timeout=10,
        )
        if resp.status_code == 404:
            pytest.skip("Grafana alerting API not available (possibly OSS without unified alerting)")

        assert resp.ok, f"Alert rules API failed: HTTP {resp.status_code}"
        rules_by_namespace = resp.json()
        total_rules = sum(
            len(group.get("rules", []))
            for namespace in rules_by_namespace.values()
            for group in namespace
        )
        assert total_rules >= 1, (
            "No alert rules found. Run: python execution/deploy_alerts.py"
        )
