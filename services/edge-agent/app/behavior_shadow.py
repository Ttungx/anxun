from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List

from .behavior_features import extract_behavior_features
from .behavior_classifier import classify_behavior


def dst_bucket_key(five_tuple: dict) -> str:
    """dst_ip:dst_port key for grouping pre-SVM flows."""
    ip = five_tuple.get("dst_ip", "")
    port = five_tuple.get("dst_port", 0)
    return f"{ip}:{port}"


def subject_from_flow_key(flow_key: object) -> str:
    """Compatibility helper (same as observation_ledger)."""
    if isinstance(flow_key, (tuple, list)):
        return ":".join(str(part) for part in flow_key)
    return str(flow_key)


def flow_to_behavior_input(flow: Any, flow_key: object) -> dict:
    """Adapter: convert Flow-like to threat-dict shape expected by extract_behavior_features.
    Uses ISO start_time so _parse_iso works.
    """
    five_tuple = getattr(flow, "five_tuple", {})
    if not isinstance(five_tuple, dict):
        if hasattr(five_tuple, "to_dict"):
            five_tuple = five_tuple.to_dict()
        else:
            five_tuple = {}
    start_time = getattr(flow, "start_time", 0.0)
    if isinstance(start_time, (int, float)):
        dt = datetime.fromtimestamp(start_time, tz=timezone.utc)
        start_iso = dt.isoformat()
    else:
        start_iso = str(start_time)
    metadata = {
        "packet_count": getattr(flow, "packet_count", 0),
        "byte_count": getattr(flow, "total_bytes", 0),
        "start_time": start_iso,
    }
    return {
        "five_tuple": five_tuple,
        "flow_metadata": metadata,
    }


class BehaviorShadowAggregator:
    """Pre-SVM shadow aggregator: groups flows by dst_ip:dst_port.
    Bounded buckets; evicts oldest bucket when over limit.
    Runs extract_behavior_features + classify_behavior (only on Suspicious base).
    """

    def __init__(self, *, max_buckets: int = 256, max_flows_per_bucket: int = 32):
        self.max_buckets = max_buckets
        self.max_flows_per_bucket = max_flows_per_bucket
        self.buckets: Dict[str, List[dict]] = {}

    def ingest(self, flow: Any, flow_key: object) -> None:
        """Add flow to its dst bucket. Never raises."""
        try:
            threat = flow_to_behavior_input(flow, flow_key)
            five_tuple = threat.get("five_tuple", {})
            bucket_key = dst_bucket_key(five_tuple)
            if bucket_key not in self.buckets:
                if len(self.buckets) >= self.max_buckets:
                    oldest_key = next(iter(self.buckets))
                    self.buckets.pop(oldest_key)
                self.buckets[bucket_key] = []
            bucket = self.buckets[bucket_key]
            if len(bucket) >= self.max_flows_per_bucket:
                return
            bucket.append(threat)
        except Exception:
            # swallow all errors (no logger dep)
            pass

    def finalize(self) -> List[dict]:
        """Run features + classify on each bucket, return shadow records.
        Never raises.
        """
        results: List[dict] = []
        for bucket_key, threats in list(self.buckets.items()):
            if len(threats) == 0:
                continue
            try:
                features = extract_behavior_features(threats)
                classification = classify_behavior(features, base_label="Suspicious")
                five_tuple = threats[0].get("five_tuple", {})
                record = {
                    "dst_ip": five_tuple.get("dst_ip", ""),
                    "dst_port": five_tuple.get("dst_port", 0),
                    "flow_count": len(threats),
                    "refined_label": classification.get("refined_label", "Suspicious"),
                    "refined_confidence": classification.get("refined_confidence", 0.5),
                    "classification_reason": classification.get("classification_reason", "behavior_rule: no_refinement"),
                    "decision_effect": "shadow_only",
                    "admission_eligible": False,
                }
                results.append(record)
            except Exception:
                pass
        return results


def maybe_record_behavior_shadow(task: Any, aggregator: BehaviorShadowAggregator) -> None:
    """Writes finalize() onto task.behavior_shadow_records and stage_counters.
    Like seqcls_shadow.record_seqcls_shadow + stage_counters.
    Never raises.
    """
    if not hasattr(task, "behavior_shadow_records"):
        task.behavior_shadow_records = []
    records = aggregator.finalize()
    task.behavior_shadow_records.extend(records)
    counters = getattr(task, "stage_counters", {}) or {}
    if not isinstance(counters, dict):
        counters = {}
    counters["behavior_shadow_records"] = len(task.behavior_shadow_records)
    counters["last_behavior_shadow"] = {
        "decision_effect": "shadow_only",
        "admission_eligible": False,
    }
    task.stage_counters = counters
