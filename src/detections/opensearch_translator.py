"""
Translates Sigma rule YAML files to OpenSearch Query DSL.

Supported Sigma constructs:
- Selection blocks with field|modifier syntax
- Modifiers: exact (no modifier), contains, startswith, endswith
- Filter blocks (prefixed with 'filter') → must_not clauses
- Condition: AND combinations of selections and filter negations
- OR conditions across selection blocks (using 'or' in condition)

Not yet supported (planned):
- near operator
- Sigma correlation rules
- All of / 1 of operators across dynamic selections
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


class SigmaTranslationError(Exception):
    """Raised when a Sigma rule contains constructs this translator cannot handle."""


class SigmaTranslator:
    """Translates a Sigma rule YAML file into an OpenSearch Query DSL dict."""

    # Maps Sigma canonical field names to OpenSearch field names.
    # Direct matches are not strictly required (we use the field name as-is
    # if not in this map), but aliases handle common Sigma ↔ event field differences.
    FIELD_MAP: dict[str, str] = {
        "EventCode":        "EventCode",
        "EventID":          "EventID",
        "Image":            "Image",
        "CommandLine":      "CommandLine",
        "ParentImage":      "ParentImage",
        "ParentCommandLine": "ParentCommandLine",
        "DestinationPort":  "DestinationPort",
        "DestinationIp":    "DestinationIp",
        "IpAddress":        "IpAddress",
        "TargetUserName":   "Account_Name",
        "LogonType":        "LogonType",
        "query":            "query",
        "status":           "status",
        "src_ip":           "src_ip",
        "dest_ip":          "dest_ip",
        "sourcetype":       "sourcetype",
        "Initiated":        "Initiated",
        "alert_severity":   "alert_severity",
        "alert_category":   "alert_category",
        "counter_name":     "counter_name",
        "Value":            "Value",
        "auth_success":     "auth_success",
        "TargetFilename":   "TargetFilename",
    }

    def translate(self, sigma_path: Path) -> dict[str, Any]:
        """
        Parse a Sigma YAML file and return an OpenSearch Query DSL dict.

        Returns a dict with a top-level "query" key suitable for use in
        an OpenSearch search request body.
        """
        with sigma_path.open() as f:
            rule: dict = yaml.safe_load(f)

        detection = rule.get("detection", {})
        condition: str = detection.get("condition", "selection")

        # Collect all selection and filter blocks
        selections: dict[str, list[dict]] = {}
        filters: dict[str, list[dict]] = {}

        for key, value in detection.items():
            if key in ("condition", "timeframe", "groupby", "threshold"):
                continue
            if not isinstance(value, dict):
                continue
            clauses = self._translate_selection(value)
            if key.startswith("filter"):
                filters[key] = clauses
            else:
                selections[key] = clauses

        return {"query": self._build_bool(condition, selections, filters)}

    def _build_bool(
        self,
        condition: str,
        selections: dict[str, list[dict]],
        filters: dict[str, list[dict]],
    ) -> dict:
        """Build the OpenSearch bool query from parsed selections and filters."""
        must_clauses: list[dict] = []
        must_not_clauses: list[dict] = []
        should_clauses: list[dict] = []

        # Detect 'or' condition pattern: "selection_a or selection_b"
        if " or " in condition:
            parts = [p.strip() for p in condition.split(" or ")]
            for part in parts:
                if part in selections:
                    if len(selections[part]) == 1:
                        should_clauses.append(selections[part][0])
                    else:
                        should_clauses.append({"bool": {"must": selections[part]}})
            return {"bool": {"should": should_clauses, "minimum_should_match": 1}}

        # Default: AND all selections, negate all filters
        for key, clauses in selections.items():
            must_clauses.extend(clauses)
        for key, clauses in filters.items():
            must_not_clauses.extend(clauses)

        query: dict[str, Any] = {}
        if must_not_clauses:
            query["bool"] = {"must": must_clauses, "must_not": must_not_clauses}
        elif len(must_clauses) == 1:
            return must_clauses[0]
        else:
            query["bool"] = {"must": must_clauses}

        return query

    def _translate_selection(self, selection: dict) -> list[dict]:
        """Convert a Sigma selection dict to a list of OpenSearch query clauses."""
        clauses: list[dict] = []
        for field_raw, value in selection.items():
            field_name, modifier = self._parse_field_modifier(field_raw)
            os_field = self.FIELD_MAP.get(field_name, field_name)
            clauses.append(self._build_clause(os_field, modifier, value))
        return clauses

    def _parse_field_modifier(self, field_raw: str) -> tuple[str, str]:
        """Split 'FieldName|modifier' into (field_name, modifier)."""
        if "|" in field_raw:
            field, modifier = field_raw.split("|", 1)
            return field, modifier
        return field_raw, "exact"

    def _build_clause(self, field: str, modifier: str, value: Any) -> dict:
        """Map a Sigma field+modifier+value to a single OpenSearch query clause."""
        if modifier == "exact" or modifier == "":
            if isinstance(value, list):
                return {"terms": {field: value}}
            return {"term": {field: value}}

        if modifier == "contains":
            if isinstance(value, list):
                return {
                    "bool": {
                        "should": [{"wildcard": {field: f"*{v}*"}} for v in value],
                        "minimum_should_match": 1,
                    }
                }
            return {"wildcard": {field: f"*{value}*"}}

        if modifier == "startswith":
            if isinstance(value, list):
                return {
                    "bool": {
                        "should": [{"prefix": {field: v}} for v in value],
                        "minimum_should_match": 1,
                    }
                }
            return {"prefix": {field: value}}

        if modifier == "endswith":
            if isinstance(value, list):
                return {
                    "bool": {
                        "should": [{"wildcard": {field: f"*{v}"}} for v in value],
                        "minimum_should_match": 1,
                    }
                }
            return {"wildcard": {field: f"*{value}"}}

        if modifier == "gte":
            return {"range": {field: {"gte": value}}}

        if modifier == "lte":
            return {"range": {field: {"lte": value}}}

        if modifier == "gt":
            return {"range": {field: {"gt": value}}}

        if modifier == "lt":
            return {"range": {field: {"lt": value}}}

        raise SigmaTranslationError(
            f"Modifier '{modifier}' is not supported by this translator. "
            f"Add it to SigmaTranslator._build_clause() or simplify the rule."
        )

    def validate(self, sigma_path: Path) -> list[str]:
        """
        Validate a Sigma rule file without translating. Returns a list of error
        messages. An empty list means the rule is valid and translatable.
        """
        errors: list[str] = []
        try:
            with sigma_path.open() as f:
                rule = yaml.safe_load(f)
        except yaml.YAMLError as exc:
            return [f"YAML parse error: {exc}"]

        required_top_level = ["title", "status", "detection"]
        for field in required_top_level:
            if field not in rule:
                errors.append(f"Missing required field: '{field}'")

        if "detection" in rule:
            detection = rule["detection"]
            if "condition" not in detection:
                errors.append("detection block is missing 'condition'")
            # Check for unsupported modifiers
            for key, value in detection.items():
                if key in ("condition", "timeframe", "groupby", "threshold"):
                    continue
                if isinstance(value, dict):
                    for field_raw in value:
                        if "|" in field_raw:
                            _, modifier = field_raw.split("|", 1)
                            supported = {"contains", "startswith", "endswith", "exact", "gte", "lte", "gt", "lt"}
                            if modifier not in supported:
                                errors.append(
                                    f"Unsupported modifier '|{modifier}' in field '{field_raw}'"
                                )

        return errors
