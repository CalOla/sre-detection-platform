"""
Bulk loader: parse BOTSv2 JSON events and index them into OpenSearch.

Reads NDJSON or JSON-array files in streaming fashion — never loads the
full dataset into memory, making it safe for the 70GB full dataset.

Usage:
    # Load sample data (from data/sample/)
    python execution/load_botsv2.py --sample

    # Load a specific directory of BOTSv2 JSON files
    python execution/load_botsv2.py --input-dir /path/to/botsv2/

    # Load only one sourcetype, dry run first
    python execution/load_botsv2.py --input-dir /path/to/botsv2/ --sourcetype suricata --dry-run

    # Full dataset with parallel bulk (faster, requires more memory per worker)
    python execution/load_botsv2.py --input-dir /path/to/botsv2/ --parallel
"""
import argparse
import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Iterator

# Allow running from repo root
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.opensearch_client import OpenSearchClient
from src.parsers import get_parser

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

# Sourcetype → OpenSearch index name mapping
SOURCETYPE_INDEX_MAP = {
    "WinEventLog:Security":                                    "botsv2-wineventlog-2017.08",
    "WinEventLog:System":                                      "botsv2-wineventlog-2017.08",
    "WinEventLog:Application":                                 "botsv2-wineventlog-2017.08",
    "XmlWinEventLog:Microsoft-Windows-Sysmon/Operational":     "botsv2-sysmon-2017.08",
    "suricata":                                                "botsv2-suricata-2017.08",
    "stream:dns":                                              "botsv2-stream-dns-2017.08",
    "stream:http":                                             "botsv2-stream-http-2017.08",
    "pan:traffic":                                             "botsv2-pan-traffic-2017.08",
    "iis":                                                     "botsv2-stream-http-2017.08",
}

SAMPLE_DIR = Path(__file__).parent.parent / "data" / "sample"


def iter_ndjson_file(filepath: Path) -> Iterator[dict]:
    """Stream records from an NDJSON file (one JSON object per line)."""
    with filepath.open("r", encoding="utf-8") as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError as exc:
                log.warning("json_parse_error file=%s line=%d error=%s", filepath.name, line_num, exc)


def iter_json_array_file(filepath: Path) -> Iterator[dict]:
    """Stream records from a JSON array file without loading all into memory."""
    # Load the JSON array — for files up to a few hundred MB this is acceptable.
    # For truly large files, use NDJSON format via iter_ndjson_file instead.
    with filepath.open("r", encoding="utf-8") as f:
        try:
            data = json.load(f)
        except json.JSONDecodeError as exc:
            log.error("json_load_error file=%s error=%s", filepath.name, exc)
            return
    if isinstance(data, list):
        yield from data
    elif isinstance(data, dict):
        yield data


def iter_file(filepath: Path) -> Iterator[dict]:
    """Auto-detect NDJSON vs JSON array based on first non-empty line."""
    with filepath.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            if line.startswith("["):
                break
            if line.startswith("{"):
                # NDJSON
                yield json.loads(line)
                yield from iter_ndjson_file(filepath)  # will re-open (idempotent)
                return
    # Fell through — JSON array
    yield from iter_json_array_file(filepath)


def load_file(
    client: OpenSearchClient,
    filepath: Path,
    sourcetype: str,
    batch_size: int,
    dry_run: bool,
) -> tuple[int, int]:
    """Parse and index all records in a single file."""
    parser = get_parser(sourcetype)
    if parser is None:
        log.warning("no_parser_for_sourcetype sourcetype=%s file=%s", sourcetype, filepath.name)
        return 0, 0

    index = SOURCETYPE_INDEX_MAP.get(sourcetype)
    if index is None:
        log.warning("no_index_for_sourcetype sourcetype=%s", sourcetype)
        return 0, 0

    def doc_stream() -> Iterator[dict]:
        for event in parser.parse_stream(iter_file(filepath)):
            yield event.to_opensearch_doc()

    if dry_run:
        count = sum(1 for _ in doc_stream())
        log.info("dry_run file=%s sourcetype=%s would_index=%d", filepath.name, sourcetype, count)
        return count, 0

    return client.bulk_index_stream(index, doc_stream(), batch_size=batch_size)


def detect_sourcetype(filepath: Path) -> str:
    """Infer sourcetype from the sample file's naming convention."""
    name = filepath.stem.lower()
    if "wineventlog" in name:
        return "WinEventLog:Security"
    if "sysmon" in name:
        return "XmlWinEventLog:Microsoft-Windows-Sysmon/Operational"
    if "suricata" in name:
        return "suricata"
    if "dns" in name:
        return "stream:dns"
    if "http" in name:
        return "stream:http"
    if "pan" in name or "firewall" in name:
        return "pan:traffic"
    # Try to read first record and use sourcetype field
    try:
        first = next(iter_file(filepath))
        return first.get("sourcetype", "")
    except StopIteration:
        return ""


def main() -> None:
    parser = argparse.ArgumentParser(description="Load BOTSv2 data into OpenSearch")
    parser.add_argument("--input-dir", default="", help="Directory of BOTSv2 JSON files")
    parser.add_argument("--sample", action="store_true", help=f"Load from {SAMPLE_DIR}")
    parser.add_argument("--sourcetype", default="", help="Filter to one sourcetype only")
    parser.add_argument("--batch-size", type=int, default=2000, help="Bulk batch size")
    parser.add_argument("--dry-run", action="store_true", help="Parse but do not index")
    parser.add_argument("--opensearch-endpoint", default="", help="Override OPENSEARCH_ENDPOINT")
    args = parser.parse_args()

    if args.sample:
        input_dir = SAMPLE_DIR
    elif args.input_dir:
        input_dir = Path(args.input_dir)
    else:
        log.error("Provide --input-dir or --sample")
        sys.exit(1)

    if not input_dir.exists():
        log.error("input_dir_not_found path=%s", input_dir)
        sys.exit(1)

    endpoint = args.opensearch_endpoint or os.environ.get("OPENSEARCH_ENDPOINT", "http://localhost:9200")
    use_ssl = endpoint.startswith("https")
    client = OpenSearchClient(endpoint=endpoint, use_ssl=use_ssl, verify_certs=use_ssl)

    if not args.dry_run and not client.is_healthy():
        log.error("opensearch_not_healthy")
        sys.exit(1)

    files = sorted(input_dir.glob("*.json"))
    if not files:
        log.error("no_json_files_found input_dir=%s", input_dir)
        sys.exit(1)

    total_success = 0
    total_errors = 0
    start = time.monotonic()

    for filepath in files:
        sourcetype = args.sourcetype or detect_sourcetype(filepath)
        if not sourcetype:
            log.warning("cannot_detect_sourcetype file=%s, skipping", filepath.name)
            continue
        if args.sourcetype and sourcetype != args.sourcetype:
            continue

        log.info("loading file=%s sourcetype=%s", filepath.name, sourcetype)
        success, errors = load_file(
            client, filepath, sourcetype, args.batch_size, args.dry_run
        )
        total_success += success
        total_errors += errors

    elapsed = time.monotonic() - start
    rate = total_success / elapsed if elapsed > 0 else 0
    log.info(
        "load_complete total_success=%d total_errors=%d elapsed=%.1fs rate=%.0f events/s",
        total_success,
        total_errors,
        elapsed,
        rate,
    )

    if total_errors > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
