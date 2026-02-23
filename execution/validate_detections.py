"""
Validate that Sigma detection rules fire against known-bad sample events in OpenSearch.

Runs all rules in sigma_rules/ against the loaded dataset. Reports which rules match
and which do not. Designed for use after loading sample data with load_botsv2.py.

Usage:
    python execution/validate_detections.py
    python execution/validate_detections.py --opensearch-endpoint http://localhost:9200
    python execution/validate_detections.py --no-time-filter  # required for historical data
    python execution/validate_detections.py --rules-dir sigma_rules/malware/
    python execution/validate_detections.py --verbose

Exit 0 = all rules matched. Exit 1 = one or more rules produced zero matches.
"""
import argparse
import json
import logging
import os
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.detections.opensearch_translator import SigmaTranslator, SigmaTranslationError
from src.opensearch_client import OpenSearchClient

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)


def build_query_for_rule(rule_path: Path, no_time_filter: bool):
    """Translate a Sigma rule to an OpenSearch query. Returns None on translation error."""
    translator = SigmaTranslator()
    try:
        dsl = translator.translate(rule_path)
    except SigmaTranslationError as exc:
        log.error("translation_error rule=%s error=%s", rule_path.name, exc)
        return None

    with rule_path.open() as f:
        raw = yaml.safe_load(f)

    detection = raw.get("detection", {})
    base_query = dsl.get("query", {})

    if no_time_filter:
        # Query as-is — match any event regardless of timestamp
        return {"query": base_query, "size": 0}

    # Add time filter matching the sample data window (2017-08-25)
    time_filter = {
        "range": {
            "@timestamp": {
                "gte": "2017-08-01T00:00:00Z",
                "lte": "2017-09-01T00:00:00Z",
            }
        }
    }

    if "bool" in base_query:
        must_list = base_query["bool"].setdefault("must", [])
        if isinstance(must_list, list):
            must_list.append(time_filter)
        else:
            base_query["bool"]["must"] = [must_list, time_filter]
    else:
        base_query = {"bool": {"must": [base_query, time_filter]}}

    return {"query": base_query, "size": 0}


def validate_rule(
    rule_path: Path,
    client: OpenSearchClient,
    no_time_filter: bool,
    verbose: bool,
) -> bool:
    """
    Run one rule against OpenSearch and return True if it matched at least one event.
    """
    with rule_path.open() as f:
        raw = yaml.safe_load(f)

    index = raw.get("opensearch_index", "botsv2-*")
    title = raw.get("title", rule_path.stem)

    search_body = build_query_for_rule(rule_path, no_time_filter)
    if search_body is None:
        log.error("SKIP rule=%s (translation failed)", title)
        return False

    try:
        resp = client.search(index, search_body, size=0)
    except Exception as exc:
        log.error("SKIP rule=%s index=%s opensearch_error=%s", title, index, exc)
        return False

    hit_count = resp.get("hits", {}).get("total", {}).get("value", 0)

    if verbose:
        log.info("rule=%s index=%s hits=%d", title, index, hit_count)
        if hit_count > 0:
            log.info("  query=%s", json.dumps(search_body, indent=2))

    if hit_count > 0:
        log.info("PASS rule=%s hits=%d", title, hit_count)
        return True
    else:
        log.error("FAIL rule=%s hits=0 (rule did not fire — check data or field names)", title)
        return False


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate Sigma rules fire against sample data")
    parser.add_argument(
        "--opensearch-endpoint",
        default=os.environ.get("OPENSEARCH_ENDPOINT", "http://localhost:9200"),
    )
    parser.add_argument(
        "--rules-dir",
        default="sigma_rules/",
        help="Directory containing Sigma YAML rules (searched recursively)",
    )
    parser.add_argument(
        "--no-time-filter",
        action="store_true",
        help="Disable time-window filter (required for historical sample data)",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print query DSL for matching rules",
    )
    args = parser.parse_args()

    rules_dir = Path(args.rules_dir)
    if not rules_dir.exists():
        log.error("rules_dir_not_found path=%s", rules_dir)
        sys.exit(1)

    client = OpenSearchClient(
        endpoint=args.opensearch_endpoint,
        use_ssl=args.opensearch_endpoint.startswith("https"),
        verify_certs=True,
    )

    if not client.is_healthy():
        log.error("opensearch_unhealthy endpoint=%s", args.opensearch_endpoint)
        sys.exit(1)

    rule_paths = sorted(rules_dir.rglob("*.yml"))
    if not rule_paths:
        log.error("no_rules_found rules_dir=%s", rules_dir)
        sys.exit(1)

    log.info("validate_start rules=%d no_time_filter=%s", len(rule_paths), args.no_time_filter)

    passed = 0
    failed = 0
    for rule_path in rule_paths:
        ok = validate_rule(rule_path, client, args.no_time_filter, args.verbose)
        if ok:
            passed += 1
        else:
            failed += 1

    log.info("validate_complete passed=%d failed=%d total=%d", passed, failed, len(rule_paths))

    if failed > 0:
        log.error(
            "%d rule(s) did not fire. If using historical sample data, re-run with --no-time-filter",
            failed,
        )
        sys.exit(1)

    log.info("ALL RULES PASSED")


if __name__ == "__main__":
    main()
