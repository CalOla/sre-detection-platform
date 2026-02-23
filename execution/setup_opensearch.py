"""
Create OpenSearch indices, mappings, ILM policies, and aliases for BOTSv2 data.

Usage:
    python execution/setup_opensearch.py --env local
    python execution/setup_opensearch.py --env dev --delete-existing
"""
import argparse
import logging
import os
import sys
from pathlib import Path

# Allow running from repo root
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.opensearch_client import OpenSearchClient

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Index mappings
# ---------------------------------------------------------------------------

COMMON_SETTINGS = {
    "number_of_shards": 1,
    "number_of_replicas": 0,       # Single-node dev; set to 1 for prod
    "refresh_interval": "30s",     # Reduce for bulk load; reset to "1s" after
}

WINEVENTLOG_INDEX = "botsv2-wineventlog-2017.08"
SYSMON_INDEX = "botsv2-sysmon-2017.08"
SURICATA_INDEX = "botsv2-suricata-2017.08"
DNS_INDEX = "botsv2-stream-dns-2017.08"
HTTP_INDEX = "botsv2-stream-http-2017.08"
FIREWALL_INDEX = "botsv2-pan-traffic-2017.08"

ALIAS = "botsv2-*"  # wildcard alias for cross-index dashboard queries

INDEX_CONFIGS = {
    WINEVENTLOG_INDEX: {
        "settings": COMMON_SETTINGS,
        "mappings": {
            "properties": {
                "@timestamp":           {"type": "date"},
                "host":                 {"type": "keyword"},
                "sourcetype":           {"type": "keyword"},
                "source":               {"type": "keyword"},
                "EventCode":            {"type": "integer"},
                "Account_Name":         {"type": "keyword"},
                "account_name":         {"type": "keyword"},
                "src_ip":               {"type": "ip"},
                "IpAddress":            {"type": "ip"},
                "LogonType":            {"type": "integer"},
                "logon_type":           {"type": "integer"},
                "WorkstationName":      {"type": "keyword"},
                "workstation_name":     {"type": "keyword"},
                "Status":               {"type": "keyword"},
                "status":               {"type": "keyword"},
                "TargetDomainName":     {"type": "keyword"},
                "process_name":         {"type": "keyword"},
                "command_line":         {"type": "text", "fields": {"keyword": {"type": "keyword"}}},
                "_raw":                 {"type": "text", "index": False},
            }
        },
    },
    SYSMON_INDEX: {
        "settings": COMMON_SETTINGS,
        "mappings": {
            "properties": {
                "@timestamp":           {"type": "date"},
                "host":                 {"type": "keyword"},
                "sourcetype":           {"type": "keyword"},
                "EventID":              {"type": "integer"},
                "event_id":             {"type": "integer"},
                "Image":                {"type": "keyword"},
                "image":                {"type": "keyword"},
                "CommandLine":          {"type": "text", "fields": {"keyword": {"type": "keyword"}}},
                "command_line":         {"type": "text", "fields": {"keyword": {"type": "keyword"}}},
                "ParentImage":          {"type": "keyword"},
                "parent_image":         {"type": "keyword"},
                "DestinationIp":        {"type": "ip"},
                "destination_ip":       {"type": "ip"},
                "DestinationPort":      {"type": "integer"},
                "destination_port":     {"type": "integer"},
                "DestinationHostname":  {"type": "keyword"},
                "destination_hostname": {"type": "keyword"},
                "Initiated":            {"type": "boolean"},
                "TargetFilename":       {"type": "keyword"},
                "target_filename":      {"type": "keyword"},
                "Hashes":               {"type": "keyword"},
                "User":                 {"type": "keyword"},
                "_raw":                 {"type": "text", "index": False},
            }
        },
    },
    SURICATA_INDEX: {
        "settings": COMMON_SETTINGS,
        "mappings": {
            "properties": {
                "@timestamp":           {"type": "date"},
                "host":                 {"type": "keyword"},
                "sourcetype":           {"type": "keyword"},
                "alert_signature":      {"type": "keyword"},
                "alert.signature":      {"type": "keyword"},
                "alert_category":       {"type": "keyword"},
                "alert.category":       {"type": "keyword"},
                "alert_severity":       {"type": "integer"},
                "alert.severity":       {"type": "integer"},
                "src_ip":               {"type": "ip"},
                "dest_ip":              {"type": "ip"},
                "dest_port":            {"type": "integer"},
                "proto":                {"type": "keyword"},
                "_raw":                 {"type": "text", "index": False},
            }
        },
    },
    DNS_INDEX: {
        "settings": COMMON_SETTINGS,
        "mappings": {
            "properties": {
                "@timestamp":   {"type": "date"},
                "host":         {"type": "keyword"},
                "sourcetype":   {"type": "keyword"},
                "query":        {"type": "keyword"},
                "record_type":  {"type": "keyword"},
                "src_ip":       {"type": "ip"},
                "dest_ip":      {"type": "ip"},
                "reply_code":   {"type": "keyword"},
                "_raw":         {"type": "text", "index": False},
            }
        },
    },
    HTTP_INDEX: {
        "settings": COMMON_SETTINGS,
        "mappings": {
            "properties": {
                "@timestamp":   {"type": "date"},
                "host":         {"type": "keyword"},
                "sourcetype":   {"type": "keyword"},
                "url":          {"type": "keyword"},
                "uri_stem":     {"type": "keyword"},
                "method":       {"type": "keyword"},
                "status":       {"type": "integer"},
                "src_ip":       {"type": "ip"},
                "dest_ip":      {"type": "ip"},
                "dest_port":    {"type": "integer"},
                "user_agent":   {"type": "text", "fields": {"keyword": {"type": "keyword"}}},
                "bytes_in":     {"type": "long"},
                "bytes_out":    {"type": "long"},
                "_raw":         {"type": "text", "index": False},
            }
        },
    },
    FIREWALL_INDEX: {
        "settings": COMMON_SETTINGS,
        "mappings": {
            "properties": {
                "@timestamp":   {"type": "date"},
                "host":         {"type": "keyword"},
                "sourcetype":   {"type": "keyword"},
                "src_ip":       {"type": "ip"},
                "dest_ip":      {"type": "ip"},
                "dest_port":    {"type": "integer"},
                "src_port":     {"type": "integer"},
                "action":       {"type": "keyword"},
                "app":          {"type": "keyword"},
                "bytes_total":  {"type": "long"},
                "protocol":     {"type": "keyword"},
                "rule_name":    {"type": "keyword"},
                "_raw":         {"type": "text", "index": False},
            }
        },
    },
}


def setup(client: OpenSearchClient, delete_existing: bool = False) -> None:
    if not client.is_healthy():
        log.error("opensearch_not_healthy endpoint=%s", os.environ.get("OPENSEARCH_ENDPOINT"))
        sys.exit(1)

    for index_name, config in INDEX_CONFIGS.items():
        if delete_existing and client.index_exists(index_name):
            client.delete_index(index_name)
        client.create_index(index_name, config)

    log.info("setup_complete indices=%d", len(INDEX_CONFIGS))


def main() -> None:
    parser = argparse.ArgumentParser(description="Set up OpenSearch indices for BOTSv2")
    parser.add_argument("--env", default="local", help="Environment (local|dev|prod)")
    parser.add_argument("--delete-existing", action="store_true", help="Delete existing indices first")
    parser.add_argument(
        "--opensearch-endpoint",
        default="",
        help="Override OPENSEARCH_ENDPOINT env var",
    )
    args = parser.parse_args()

    endpoint = args.opensearch_endpoint or os.environ.get("OPENSEARCH_ENDPOINT", "http://localhost:9200")
    use_ssl = endpoint.startswith("https")
    client = OpenSearchClient(endpoint=endpoint, use_ssl=use_ssl, verify_certs=use_ssl)

    log.info("setting_up_opensearch env=%s endpoint=%s", args.env, endpoint)
    try:
        setup(client, delete_existing=args.delete_existing)
    except Exception as exc:
        log.exception("setup_failed error=%s", exc)
        sys.exit(1)


if __name__ == "__main__":
    main()
