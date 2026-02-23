# ADR-002: Data Pipeline Design
Date: 2026-02-21
Status: Accepted

## Context

We need to ingest up to 70GB of BOTSv2 JSON events into OpenSearch. The dataset is static (not a live stream). We also need:
- A CI-testable sample data approach that does not require the full dataset.
- A durable raw archive for ad-hoc Athena queries and long-term retention.
- The ability to re-ingest specific sourcetypes after mapping changes.

## Decision

### Two-phase pipeline

**Phase 1 — Raw archive**: Events are first uploaded to S3 (Intelligent-Tiering storage class) before any transformation. This provides a durable, cheap, Athena-queryable archive that is independent of OpenSearch lifecycle.

**Phase 2 — Bulk indexing**: `execution/load_botsv2.py` reads NDJSON files in streaming fashion, routes each event to the appropriate parser (`src/parsers/`), validates the parsed output against a Pydantic model (`src/models/`), and bulk-indexes to OpenSearch using `opensearch-py`'s `helpers.bulk` with `batch_size=2000` and payload target of ~3MB per request (per OpenSearch bulk API guidance).

### Index design

One index per sourcetype + date suffix:
```
botsv2-wineventlog-2017.08
botsv2-sysmon-2017.08
botsv2-suricata-2017.08
botsv2-stream-dns-2017.08
botsv2-stream-http-2017.08
botsv2-pan-traffic-2017.08
```

Alias `botsv2-*` enables cross-index queries in dashboards without knowing individual index names.

Mappings define: `@timestamp` as `date`, IP fields as `ip` type (enables CIDR queries), EventCode/EventID as `integer`, all keyword fields as `keyword` not `text` (required for aggregations and exact-match detection queries).

### Sample data strategy

`execution/generate_sample_data.py` produces synthetic events that are schema-identical to real BOTSv2 events but contain controlled attack patterns for testing detection rules. Sample output (~1,500 events, <5MB) is committed to `data/sample/` for:
- CI integration tests (no OpenSearch Service account required)
- Local demo setup
- Detection rule validation

The 70GB full dataset is never committed. Operators download it separately via the documented procedure in `directives/deployments/deploy-dev.md`.

## Consequences

### Positive
- Streaming NDJSON reading means even 70GB does not load into memory.
- Pydantic validation catches schema errors early, preventing type mismatches that corrupt OpenSearch mappings (e.g., a port number stored as a string indexing into a field mapped as `integer`).
- S3 archive is durable and cheap. Athena can query it for ad-hoc analysis that OpenSearch cannot efficiently serve (e.g., full-text search across raw logs).
- Sample data makes all tests deterministic and runnable without AWS credentials.
- Per-sourcetype indices allow mapping changes to one sourcetype without re-indexing everything.

### Negative / Trade-offs
- Python single-threaded bulk loader takes hours for 70GB. Mitigation: run from EC2 in the same region; use `opensearch-py`'s `parallel_bulk` helper for multi-threaded indexing (documented in `execution/load_botsv2.py`).
- Pydantic validation adds ~10-20% CPU overhead compared to raw dict indexing. Acceptable for a one-time bulk load.
- Per-sourcetype indices require dashboard queries to use the alias `botsv2-*` or specify multiple indices.

## Alternatives Considered

### Logstash
- **Pro**: Purpose-built for log transformation + OpenSearch output.
- **Con**: Adds Java + Logstash configuration language to the stack. Two languages to maintain.
- **Con**: Less portfolio-legible than Python. Python parsers are directly testable with pytest; Logstash pipelines require the Logstash runtime to test.
- **Rejected**: Python is more demonstrable and testable.

### AWS Glue
- **Pro**: Serverless, handles large datasets natively with DynamicFrames.
- **Con**: Significant cost for one-time bulk load (~$5/DPU-hour). No native OpenSearch output connector.
- **Con**: Glue's execution model is Spark-based — significant complexity overhead for a one-time load.
- **Rejected**: Overcomplicated and expensive for a one-time static dataset.

### Kinesis Firehose → OpenSearch Delivery Stream (live streaming)
- **Pro**: Native AWS managed service. No ETL code to maintain.
- **Con**: BOTSv2 is a static dataset, not a live stream. Firehose is the right tool for live log pipelines, not batch replay.
- **Note**: The architecture is designed so this path can be added for live log sources without rearchitecting. The same Pydantic models and OpenSearch index mappings would be reused. Document this in `directives/infrastructure/` as the streaming extension path.

### Single monolithic index (instead of per-sourcetype)
- **Pro**: Simpler — no routing logic, one index.
- **Con**: Different sourcetypes have incompatible field types (e.g., `status` is a string in some events and an integer in others). A single index requires a common mapping that cannot handle this without field aliasing hacks.
- **Con**: Re-indexing after a mapping change requires re-indexing all 70GB.
- **Rejected**: Per-sourcetype indices are the correct OpenSearch pattern for heterogeneous log data.
