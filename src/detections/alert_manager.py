"""
Alert manager: publishes detection matches to AWS SNS.
"""
import json
import logging
import os

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from src.detections.engine import DetectionMatch

log = logging.getLogger(__name__)

RUNBOOK_BASE_URL = os.environ.get(
    "RUNBOOK_BASE_URL",
    "https://github.com/YOUR_ORG/sre-detection-platform/blob/main/directives/incidents",
)

RUNBOOK_MAP = {
    "brute_force":   f"{RUNBOOK_BASE_URL}/brute-force-response.md",
    "cryptomining":  f"{RUNBOOK_BASE_URL}/cryptomining-response.md",
    "malware":       f"{RUNBOOK_BASE_URL}/malware-response.md",
}


def _get_runbook_url(tags: list[str]) -> str:
    for tag in tags:
        if "brute" in tag:
            return RUNBOOK_MAP["brute_force"]
        if "mining" in tag or "t1496" in tag:
            return RUNBOOK_MAP["cryptomining"]
        if "malware" in tag or "lateral" in tag or "t1059" in tag or "t1570" in tag:
            return RUNBOOK_MAP["malware"]
    return RUNBOOK_BASE_URL


class AlertManager:
    """Publishes detection matches to an SNS topic."""

    def __init__(self, topic_arn: str = "", region: str = "us-east-1") -> None:
        self._topic_arn = topic_arn or os.environ.get("SNS_ALERT_TOPIC_ARN", "")
        self._sns = boto3.client("sns", region_name=region)

    def publish(self, match: DetectionMatch) -> bool:
        """Publish a detection match to SNS. Returns True on success."""
        if not self._topic_arn:
            log.warning("no_sns_topic_arn_configured match=%s", match.rule.title)
            return False

        runbook_url = _get_runbook_url(match.rule.tags)
        message = {
            "rule_id":        match.rule.id,
            "title":          match.rule.title,
            "level":          match.rule.level,
            "hit_count":      match.hit_count,
            "timeframe_min":  match.rule.timeframe_minutes,
            "tags":           match.rule.tags,
            "runbook_url":    runbook_url,
            "evaluated_at":   match.evaluated_at.isoformat(),
            "aggregations":   match.aggregations,
        }

        subject = f"[{match.rule.level.upper()}] {match.rule.title}"
        try:
            self._sns.publish(
                TopicArn=self._topic_arn,
                Subject=subject[:100],  # SNS subject max 100 chars
                Message=json.dumps(message, indent=2),
                MessageAttributes={
                    "level": {"DataType": "String", "StringValue": match.rule.level},
                    "rule_id": {"DataType": "String", "StringValue": match.rule.id},
                },
            )
            log.info("alert_published rule=%s level=%s", match.rule.title, match.rule.level)
            return True
        except (BotoCoreError, ClientError) as exc:
            log.error("alert_publish_failed rule=%s error=%s", match.rule.title, exc)
            return False

    def publish_batch(self, matches: list[DetectionMatch]) -> int:
        """Publish all matches. Returns count of successfully published alerts."""
        return sum(1 for m in matches if self.publish(m))
