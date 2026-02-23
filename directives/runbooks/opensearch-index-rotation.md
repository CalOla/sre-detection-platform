# Runbook: OpenSearch Index Rotation and ILM Management

## Purpose
Manage index lifecycle to control storage costs and search performance. Rotate monthly
indices, apply ILM policies, and reindex historical data as needed.

## Index Naming Convention

```
botsv2-{sourcetype}-{YYYY.MM}
```

Examples:
- `botsv2-wineventlog-2017.08`
- `botsv2-sysmon-2017.08`

Alias `botsv2-*` covers all indices and is used for cross-sourcetype dashboard queries.

---

## Routine: Create Next Month's Index

Run at the start of each new month before new data arrives.

```bash
python execution/setup_opensearch.py \
  --index-prefix botsv2 \
  --month 2017.09 \
  --opensearch-endpoint ${OPENSEARCH_ENDPOINT}
```

Verify the index was created:

```bash
curl -s "${OPENSEARCH_ENDPOINT}/_cat/indices/botsv2-*?v&h=index,docs.count,store.size,status"
```

Expected output: new index appears with 0 docs, status `green`.

---

## Routine: Check Index Storage Usage

```bash
curl -s "${OPENSEARCH_ENDPOINT}/_cat/indices/botsv2-*?v&s=store.size:desc&h=index,docs.count,store.size,pri.store.size,status"
```

**Alert thresholds:**
| Condition | Action |
|---|---|
| Domain storage > 80% | Run ILM rollover or archive oldest index |
| Single index > 5GB | Consider force-merge and compression |
| Any index `red` | See [pipeline-failure-recovery.md](pipeline-failure-recovery.md) |

---

## Routine: Force-Merge Old Indices (Read-Only)

After an index is no longer being written to, force-merge reduces segment count and
improves search performance.

```bash
# Mark index read-only first
curl -s -X PUT "${OPENSEARCH_ENDPOINT}/botsv2-wineventlog-2017.08/_settings" \
  -H 'Content-Type: application/json' \
  -d '{"index.blocks.write": true}'

# Force-merge to 1 segment
curl -s -X POST "${OPENSEARCH_ENDPOINT}/botsv2-wineventlog-2017.08/_forcemerge?max_num_segments=1"
```

Force-merge is CPU-intensive and should run during off-peak hours. Typical duration:
5–30 minutes depending on index size.

---

## Routine: Delete Old Indices (Data Retention)

Before deleting, confirm the data has been archived to S3:

```bash
# Verify archive exists in S3
aws s3 ls s3://${LOG_ARCHIVE_BUCKET}/raw/wineventlog/2017.08/ --recursive | head -20
```

Delete only if archived:

```bash
curl -s -X DELETE "${OPENSEARCH_ENDPOINT}/botsv2-wineventlog-2017.08"
```

**Never delete without S3 archive confirmation.**

---

## ILM Policy: Standard Log Index

The policy below is applied automatically by `execution/setup_opensearch.py`. Shown here
for reference and manual troubleshooting.

```json
PUT _plugins/_ism/policies/botsv2-standard
{
  "policy": {
    "description": "Standard lifecycle for BOTSv2 log indices",
    "default_state": "hot",
    "states": [
      {
        "name": "hot",
        "actions": [],
        "transitions": [
          {
            "state_name": "warm",
            "conditions": {"min_index_age": "30d"}
          }
        ]
      },
      {
        "name": "warm",
        "actions": [
          {"read_only": {}},
          {"force_merge": {"max_num_segments": 1}}
        ],
        "transitions": [
          {
            "state_name": "delete",
            "conditions": {"min_index_age": "90d"}
          }
        ]
      },
      {
        "name": "delete",
        "actions": [{"delete": {}}],
        "transitions": []
      }
    ],
    "ism_template": [
      {"index_patterns": ["botsv2-*"], "priority": 100}
    ]
  }
}
```

Check policy execution status:

```bash
curl -s "${OPENSEARCH_ENDPOINT}/_plugins/_ism/explain/botsv2-wineventlog-2017.08" | python3 -m json.tool
```

---

## Troubleshooting

### Index stuck in `yellow` status
Caused by unassigned replica shards. For single-node clusters, replicas are always
unassigned. This is expected — change alert threshold to `red` only.

```bash
# Confirm single-node is the cause
curl -s "${OPENSEARCH_ENDPOINT}/_cluster/allocation/explain" | python3 -m json.tool
```

To suppress: set `number_of_replicas: 0` (already done in `setup_opensearch.py`).

### Index in `red` status
One or more primary shards unassigned. Potential data loss.

1. Check cluster health: `curl -s "${OPENSEARCH_ENDPOINT}/_cluster/health?pretty"`
2. Check shard allocation: `curl -s "${OPENSEARCH_ENDPOINT}/_cat/shards?h=index,shard,prirep,state,unassigned.reason&v"`
3. See [pipeline-failure-recovery.md](pipeline-failure-recovery.md) for recovery steps.

### ILM policy not executing
```bash
# Check ISM job interval (default: 5 minutes)
curl -s "${OPENSEARCH_ENDPOINT}/_plugins/_ism/explain/botsv2-*" | python3 -m json.tool

# Retry manually
curl -s -X POST "${OPENSEARCH_ENDPOINT}/_plugins/_ism/retry/botsv2-wineventlog-2017.08"
```

---

## Rollback

Index deletion is irreversible in OpenSearch. Rollback means restoring from S3 archive:

```bash
# Restore from S3 NDJSON archive
python execution/load_botsv2.py \
  --source s3://${LOG_ARCHIVE_BUCKET}/raw/wineventlog/2017.08/ \
  --opensearch-endpoint ${OPENSEARCH_ENDPOINT}
```
