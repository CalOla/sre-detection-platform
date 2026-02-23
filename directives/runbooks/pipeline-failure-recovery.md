# Runbook: Data Pipeline Failure Recovery

## Scope
Covers failures in the BOTSv2 data pipeline:
- `execution/load_botsv2.py` (bulk indexer)
- `execution/setup_opensearch.py` (index provisioning)
- `execution/compile_sigma.py` (rule compilation)
- OpenSearch cluster unhealthy or unreachable

---

## Failure Mode 1: Bulk Loader Exits Non-Zero

**Symptoms:** `load_botsv2.py` exits with code 1; partial data in index.

### Step 1 — Check the error
```bash
python execution/load_botsv2.py --source data/sample/ 2>&1 | tee .tmp/loader-error.log
tail -50 .tmp/loader-error.log
```

### Step 2 — Identify the failure type

| Error message | Cause | Fix |
|---|---|---|
| `ConnectionError` / `ConnectTimeout` | OpenSearch unreachable | Check cluster health (see Mode 2) |
| `RequestError 400` | Mapping conflict (wrong field type) | Run `setup_opensearch.py --delete-existing` then reload |
| `bulk index errors: N` | Individual document failures | Check `.tmp/loader-error.log` for field details |
| `FileNotFoundError` | Source path wrong | Verify `--source` argument |
| `MemoryError` | File too large for single pass | Use streaming mode (default); reduce `--batch-size` |

### Step 3 — Re-run after fix

The loader is idempotent — re-running overwrites duplicate `_id` values (keyed on
`sourcetype + host + _time + _raw hash`). Re-running on a partially-loaded index is safe.

```bash
python execution/load_botsv2.py \
  --source data/sample/ \
  --opensearch-endpoint ${OPENSEARCH_ENDPOINT} \
  --batch-size 500
```

---

## Failure Mode 2: OpenSearch Cluster Unhealthy

**Symptoms:** `health_check.py` fails with `OpenSearch cluster is not healthy`.

### Step 1 — Check status

```bash
curl -s "${OPENSEARCH_ENDPOINT}/_cluster/health?pretty"
```

| Status | Meaning |
|---|---|
| `green` | All shards allocated |
| `yellow` | Replica shards unassigned (OK for single-node) |
| `red` | Primary shards unassigned — potential data loss |

### Step 2 — Check logs

**AWS (ECS task / CloudWatch):**
```bash
aws logs tail /aws/opensearch/botsv2-dev --follow --region us-east-1
```

**Local Docker:**
```bash
docker compose logs opensearch --tail=100
```

### Step 3 — Red cluster recovery

```bash
# 1. Identify unassigned shards
curl -s "${OPENSEARCH_ENDPOINT}/_cat/shards?v&h=index,shard,prirep,state,unassigned.reason"

# 2. Reroute unassigned primary shard (last resort — may lose data)
curl -X POST "${OPENSEARCH_ENDPOINT}/_cluster/reroute" \
  -H 'Content-Type: application/json' \
  -d '{
    "commands": [{
      "allocate_stale_primary": {
        "index": "botsv2-wineventlog-2017.08",
        "shard": 0,
        "node": "NODE_NAME_HERE",
        "accept_data_loss": true
      }
    }]
  }'

# 3. After reroute, re-index from S3 archive if needed
python execution/load_botsv2.py \
  --source s3://${LOG_ARCHIVE_BUCKET}/raw/ \
  --opensearch-endpoint ${OPENSEARCH_ENDPOINT}
```

**For local Docker:** restart the container (data persists in named volume):
```bash
docker compose restart opensearch
# Wait for health check to pass
sleep 30
curl -s "http://localhost:9200/_cluster/health?pretty"
```

---

## Failure Mode 3: Index Mapping Conflict

**Symptoms:** `RequestError: [400]` with `mapper_parsing_exception` or
`illegal_argument_exception: mapper [field] cannot be changed from type [X] to [Y]`.

**Cause:** A document field arrived with a different type than the mapping expects
(e.g. `EventCode` as a string when mapping expects `integer`).

### Recovery

```bash
# 1. Delete the conflicted index (confirm data is in S3 archive first)
curl -X DELETE "${OPENSEARCH_ENDPOINT}/botsv2-wineventlog-2017.08"

# 2. Re-create with correct mapping
python execution/setup_opensearch.py \
  --opensearch-endpoint ${OPENSEARCH_ENDPOINT}

# 3. Reload data
python execution/load_botsv2.py \
  --source data/sample/ \
  --opensearch-endpoint ${OPENSEARCH_ENDPOINT}
```

**Prevention:** The `load_botsv2.py` script validates events through Pydantic models
before indexing. Malformed events are logged and skipped — they do not cause bulk failures.

---

## Failure Mode 4: Sigma Rule Compilation Failure

**Symptoms:** `compile_sigma.py` exits non-zero; CI `sigma-lint` job fails.

```bash
python execution/compile_sigma.py \
  --rules-dir sigma_rules/ \
  --output-dir .tmp/compiled/ \
  2>&1 | grep -i "error\|fail\|warn"
```

| Error | Cause | Fix |
|---|---|---|
| `YAML parse error` | Syntax error in `.yml` file | Fix indentation/quotes |
| `Missing required field: 'detection'` | Incomplete rule | Add detection block |
| `Unsupported modifier` | Uses `|re` or other unimplemented modifier | Rewrite rule using supported modifiers |
| `SigmaTranslationError` | Condition references undefined selection | Fix condition to reference defined block |

---

## Failure Mode 5: Detection Engine Produces No Matches on Known-Bad Data

**Symptoms:** `validate_detections.py` reports 0 matches against sample data.

```bash
python execution/validate_detections.py \
  --opensearch-endpoint ${OPENSEARCH_ENDPOINT} \
  --rules-dir sigma_rules/ \
  --verbose
```

### Diagnostic checklist:

1. **Is sample data loaded?**
   ```bash
   curl -s "${OPENSEARCH_ENDPOINT}/botsv2-*/_count" | python3 -m json.tool
   ```
   Expected: `count > 0`. If 0, re-run loader.

2. **Is the time filter too narrow?**
   Sample data uses timestamps from 2017-08-25. If the detection engine uses
   `now-5m`, it will never match. Run:
   ```bash
   python execution/validate_detections.py --no-time-filter
   ```

3. **Does the rule index pattern match?**
   Check `opensearch_index` field in the failing rule. Should match `botsv2-*` or
   the specific index containing the test events.

4. **Is the field name correct?**
   Run a direct OpenSearch query to confirm the field name:
   ```bash
   curl -s "${OPENSEARCH_ENDPOINT}/botsv2-sysmon-2017.08/_search?size=1" | \
     python3 -m json.tool | grep -i "eventid\|imagepath"
   ```

---

## Post-Recovery Verification

After any recovery action, run the full health check:

```bash
python execution/health_check.py --env dev
```

Expected: `health_check_PASSED`. If not, identify the remaining failure and repeat
from the appropriate step above.
