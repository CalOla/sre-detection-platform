"""
Create Grafana alert rules and SNS contact point for BOTSv2 detections.

Usage:
    python execution/deploy_alerts.py --env local
    python execution/deploy_alerts.py --env dev --grafana-url https://grafana.example.com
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

RUNBOOK_BASE = "https://github.com/YOUR_ORG/sre-detection-platform/blob/main/directives/incidents"

ALERT_RULES = [
    {
        "name":    "Brute Force - Windows Failed Logon Burst",
        "summary": "≥10 EventCode 4625 from a single IP in 5 minutes",
        "runbook": f"{RUNBOOK_BASE}/brute-force-response.md",
        "severity": "high",
        # Grafana alert rule referencing an OpenSearch query
        "opensearch_query": json.dumps({
            "query": {
                "bool": {
                    "must": [
                        {"term": {"EventCode": 4625}},
                        {"terms": {"LogonType": [3, 10]}},
                        {"range": {"@timestamp": {"gte": "now-5m"}}}
                    ],
                    "must_not": [{"prefix": {"IpAddress": "127."}}]
                }
            },
            "aggs": {"by_ip": {"terms": {"field": "IpAddress", "size": 10}}}
        }),
        "index": "botsv2-wineventlog-2017.08",
        "threshold": 10,
    },
    {
        "name":    "Cryptomining - Mining Pool DNS Query",
        "summary": "DNS query to a known cryptocurrency mining pool domain",
        "runbook": f"{RUNBOOK_BASE}/cryptomining-response.md",
        "severity": "critical",
        "opensearch_query": json.dumps({
            "query": {
                "bool": {
                    "should": [
                        {"wildcard": {"query": "*pool.minexmr.com*"}},
                        {"wildcard": {"query": "*supportxmr.com*"}},
                        {"wildcard": {"query": "*nanopool.org*"}},
                        {"wildcard": {"query": "*nicehash.com*"}},
                    ],
                    "minimum_should_match": 1,
                    "filter": [{"range": {"@timestamp": {"gte": "now-24h"}}}]
                }
            }
        }),
        "index": "botsv2-stream-dns-2017.08",
        "threshold": 1,
    },
    {
        "name":    "Malware - PowerShell Encoded Command",
        "summary": "PowerShell -EncodedCommand from suspicious parent process",
        "runbook": f"{RUNBOOK_BASE}/malware-response.md",
        "severity": "high",
        "opensearch_query": json.dumps({
            "query": {
                "bool": {
                    "must": [
                        {"term": {"EventID": 1}},
                        {"bool": {"should": [
                            {"wildcard": {"Image": "*\\powershell.exe"}},
                            {"wildcard": {"Image": "*\\pwsh.exe"}}
                        ]}},
                        {"bool": {"should": [
                            {"wildcard": {"CommandLine": "* -EncodedCommand *"}},
                            {"wildcard": {"CommandLine": "* -enc *"}},
                        ]}},
                        {"range": {"@timestamp": {"gte": "now-1h"}}}
                    ]
                }
            }
        }),
        "index": "botsv2-sysmon-2017.08",
        "threshold": 1,
    },
    {
        "name":    "Lateral Movement - PsExec Execution",
        "summary": "psexec.exe or PSEXESVC.exe detected on a host",
        "runbook": f"{RUNBOOK_BASE}/malware-response.md",
        "severity": "critical",
        "opensearch_query": json.dumps({
            "query": {
                "bool": {
                    "should": [
                        {"wildcard": {"Image": "*\\psexec.exe"}},
                        {"wildcard": {"Image": "*\\PSEXESVC.exe"}},
                        {"wildcard": {"Image": "*\\psexec64.exe"}},
                    ],
                    "minimum_should_match": 1,
                    "filter": [{"range": {"@timestamp": {"gte": "now-1h"}}}]
                }
            }
        }),
        "index": "botsv2-sysmon-2017.08",
        "threshold": 1,
    },
]


def get_session(grafana_url: str, username: str, password: str) -> requests.Session:
    session = requests.Session()
    session.auth = HTTPBasicAuth(username, password)
    session.headers.update({"Content-Type": "application/json"})
    return session


def create_sns_contact_point(session: requests.Session, grafana_url: str, topic_arn: str) -> str:
    """Create an SNS contact point. Returns the contact point UID."""
    contact = {
        "name": "BOTSv2-SNS-Alerts",
        "type": "sns",
        "settings": {
            "topic": topic_arn,
            "authProvider": "default",  # Uses EC2 instance role / ECS task role
        },
        "disableResolveMessage": False,
    }
    resp = session.post(f"{grafana_url}/api/v1/provisioning/contact-points", json=contact)
    if resp.ok:
        uid = resp.json().get("uid", "botsv2-sns")
        log.info("contact_point_created uid=%s", uid)
        return uid
    log.warning("contact_point_create_status status=%d body=%s", resp.status_code, resp.text[:200])
    return "botsv2-sns"


def create_alert_rule(
    session: requests.Session,
    grafana_url: str,
    rule: dict,
    datasource_uid: str,
    folder_uid: str = "botsv2",
) -> None:
    """Create a Grafana alert rule using the provisioning API."""
    alert_body = {
        "title": rule["name"],
        "condition": "C",
        "data": [
            {
                "refId": "A",
                "datasourceUid": datasource_uid,
                "model": {
                    "query": rule["opensearch_query"],
                    "metrics": [{"type": "count", "id": "1"}],
                },
            },
            {
                "refId": "C",
                "datasourceUid": "-100",
                "model": {
                    "type": "threshold",
                    "conditions": [{
                        "evaluator": {"params": [rule["threshold"]], "type": "gt"},
                        "reducer": {"type": "last"},
                    }],
                },
            },
        ],
        "for": "1m",
        "labels": {"severity": rule["severity"]},
        "annotations": {
            "summary": rule["summary"],
            "runbook_url": rule["runbook"],
        },
        "folderUID": folder_uid,
        "ruleGroup": "BOTSv2 Detections",
        "noDataState": "NoData",
        "execErrState": "Alerting",
    }

    resp = session.post(f"{grafana_url}/api/v1/provisioning/alert-rules", json=alert_body)
    if resp.ok:
        log.info("alert_rule_created name=%s", rule["name"])
    else:
        log.error(
            "alert_rule_create_failed name=%s status=%d body=%s",
            rule["name"], resp.status_code, resp.text[:300],
        )


def get_datasource_uid(session: requests.Session, grafana_url: str) -> str:
    """Retrieve the UID of the BOTSv2 OpenSearch datasource."""
    resp = session.get(f"{grafana_url}/api/datasources/name/BOTSv2-OpenSearch")
    if resp.ok:
        return resp.json().get("uid", "")
    return ""


def main() -> None:
    parser = argparse.ArgumentParser(description="Deploy Grafana alert rules and SNS contact point")
    parser.add_argument("--env", default="local")
    parser.add_argument(
        "--grafana-url", default=os.environ.get("GRAFANA_URL", "http://localhost:3000")
    )
    parser.add_argument("--grafana-user", default=os.environ.get("GRAFANA_USER", "admin"))
    parser.add_argument("--grafana-password", default=os.environ.get("GRAFANA_PASSWORD", "admin"))
    parser.add_argument("--sns-topic-arn", default=os.environ.get("SNS_ALERT_TOPIC_ARN", ""))
    args = parser.parse_args()

    session = get_session(args.grafana_url, args.grafana_user, args.grafana_password)

    # Verify Grafana is up
    health = session.get(f"{args.grafana_url}/api/health")
    if not health.ok:
        log.error("grafana_not_reachable url=%s", args.grafana_url)
        sys.exit(1)

    datasource_uid = get_datasource_uid(session, args.grafana_url)
    if not datasource_uid:
        log.warning("datasource_not_found run setup_grafana.py first")
        datasource_uid = "__datasource__"

    if args.sns_topic_arn:
        create_sns_contact_point(session, args.grafana_url, args.sns_topic_arn)

    for rule in ALERT_RULES:
        create_alert_rule(session, args.grafana_url, rule, datasource_uid)

    log.info("alert_deployment_complete env=%s rules=%d", args.env, len(ALERT_RULES))


if __name__ == "__main__":
    main()
