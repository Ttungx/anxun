from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from .models import utc_now_iso


class ReportStore:
    def __init__(self, db_path: str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS reports (
                    report_id TEXT PRIMARY KEY,
                    edge_id TEXT NOT NULL,
                    source TEXT,
                    reported_at TEXT NOT NULL,
                    received_at TEXT NOT NULL,
                    report_json TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_reports_edge_reported_at ON reports(edge_id, reported_at DESC)"
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS cases (
                    case_id TEXT PRIMARY KEY,
                    primary_event_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    edge_ids_json TEXT NOT NULL,
                    opened_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    final_label TEXT,
                    final_confidence REAL,
                    resolution_reason TEXT
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS case_events (
                    event_id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL,
                    edge_id TEXT NOT NULL,
                    flow_id TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    source TEXT,
                    reported_at TEXT NOT NULL,
                    received_at TEXT NOT NULL,
                    event_json TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS case_timeline (
                    timeline_id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL,
                    entry_type TEXT NOT NULL,
                    agent_role TEXT,
                    runtime TEXT,
                    created_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                )
                """
            )
            # Ensure legacy databases gain the collaboration metadata columns
            # without requiring a manual migration.
            self._ensure_column(connection, "case_timeline", "agent_role", "TEXT")
            self._ensure_column(connection, "case_timeline", "runtime", "TEXT")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS case_actions (
                    action_id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL,
                    edge_id TEXT NOT NULL,
                    event_id TEXT,
                    action_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    runtime TEXT,
                    payload_json TEXT NOT NULL,
                    dispatched_at TEXT NOT NULL,
                    ack_at TEXT,
                    applied_at TEXT,
                    expires_at TEXT,
                    response_json TEXT,
                    ack_payload_json TEXT
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_case_actions_case_id ON case_actions(case_id, dispatched_at DESC)"
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS corrections (
                    record_id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    edge_id TEXT NOT NULL,
                    flow_id TEXT NOT NULL,
                    edge_label TEXT NOT NULL,
                    edge_confidence REAL,
                    central_label TEXT NOT NULL,
                    central_confidence REAL,
                    correction_reason TEXT NOT NULL,
                    review_notes TEXT,
                    initial_evidence_summary_json TEXT NOT NULL,
                    retrieved_context_summary_json TEXT NOT NULL,
                    model_versions_json TEXT NOT NULL,
                    review_status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            self._ensure_column(connection, "corrections", "review_notes", "TEXT")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS case_relations (
                    relation_id TEXT PRIMARY KEY,
                    relation_type TEXT NOT NULL,
                    source_id TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    evidence_paths_json TEXT NOT NULL,
                    explanation TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_case_relations_source ON case_relations(source_id, created_at DESC)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_case_relations_target ON case_relations(target_id, created_at DESC)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_case_relations_type ON case_relations(relation_type, created_at DESC)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_case_events_case_id ON case_events(case_id, reported_at DESC)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_case_timeline_case_id ON case_timeline(case_id, created_at DESC)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_corrections_created_at ON corrections(created_at DESC)"
            )
            # FND-02 additive tables: Investigation Session + domain audit envelope.
            # Closing feature gates simply stops reading/writing these; legacy
            # case/timeline/action paths remain authoritative for product state.
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS investigation_sessions (
                    session_id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL,
                    intent TEXT NOT NULL,
                    status TEXT NOT NULL,
                    budget_total INTEGER NOT NULL DEFAULT 0,
                    budget_remaining INTEGER NOT NULL DEFAULT 0,
                    checkpoint_json TEXT NOT NULL,
                    runtime_ref TEXT,
                    model_ref TEXT,
                    opened_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    terminated_reason TEXT
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_investigation_sessions_case "
                "ON investigation_sessions(case_id, updated_at DESC)"
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS domain_audit (
                    entry_id TEXT PRIMARY KEY,
                    schema_version TEXT NOT NULL,
                    command_id TEXT,
                    entry_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    role TEXT NOT NULL,
                    runtime TEXT,
                    case_id TEXT,
                    session_id TEXT,
                    occurred_at TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    payload_ref_json TEXT NOT NULL,
                    result_ref_json TEXT NOT NULL,
                    prev_hash TEXT,
                    entry_hash TEXT,
                    chain_status TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_domain_audit_case "
                "ON domain_audit(case_id, recorded_at DESC)"
            )
            connection.commit()

    def insert_report(self, record: dict[str, Any]) -> None:
        payload_json = self._encode_json(record["report"])
        with self._lock, self._connect() as connection:
            connection.execute(
                """
                INSERT INTO reports(report_id, edge_id, source, reported_at, received_at, report_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    record["report_id"],
                    record["edge_id"],
                    record.get("source"),
                    record["reported_at"],
                    record["received_at"],
                    payload_json,
                ),
            )
            connection.commit()

    def create_case(
        self,
        *,
        edge_ids: list[str],
        primary_event_id: str,
        case_id: str | None = None,
    ) -> str:
        primary_event = self._validate_identifier(primary_event_id, field_name="primary_event_id")
        cleaned_edge_ids = self._normalize_edge_ids(edge_ids)
        if not cleaned_edge_ids:
            raise ValueError("edge_ids must include at least one value.")

        target_case_id = self._validate_identifier(case_id, field_name="case_id") if case_id else str(uuid4())
        now = self._normalize_timestamp(utc_now_iso())
        with self._lock, self._connect() as connection:
            self._create_case_row(
                connection,
                case_id=target_case_id,
                edge_ids=cleaned_edge_ids,
                primary_event_id=primary_event,
                opened_at=now,
                updated_at=now,
            )
            connection.commit()
        return target_case_id

    def insert_event(self, record: dict[str, Any]) -> dict[str, Any]:
        event_id = self._require_identifier(record, "event_id")
        edge_id = self._require_identifier(record, "edge_id")
        flow_id = self._require_identifier(record, "flow_id")
        session_id = self._require_identifier(record, "session_id")
        source = record.get("source", "edge-agent")
        if not isinstance(source, str):
            raise ValueError("source must be a non-empty string when provided.")
        source = source.strip()
        if not source:
            raise ValueError("source must be a non-empty string when provided.")
        reported_at = self._normalize_timestamp(record.get("reported_at"))
        received_at = self._normalize_timestamp(record.get("received_at"))
        case_id = record.get("case_id")
        case_id = self._validate_identifier(case_id, field_name="case_id") if case_id is not None else None

        event_value = record.get("event")
        if event_value is None:
            event_payload: dict[str, Any] = {}
        elif isinstance(event_value, dict):
            event_payload = dict(event_value)
        else:
            raise ValueError("event must be a JSON object when provided.")

        with self._lock, self._connect() as connection:
            existing_case = self._case_row(connection, case_id) if case_id else None
            if existing_case:
                target_case_id = case_id
                self._touch_case_with_edge(connection, case_id=target_case_id, edge_id=edge_id)
            else:
                target_case_id = case_id or str(uuid4())
                self._create_case_row(
                    connection,
                    case_id=target_case_id,
                    edge_ids=[edge_id],
                    primary_event_id=event_id,
                    opened_at=received_at,
                    updated_at=received_at,
                )

            connection.execute(
                """
                INSERT INTO case_events(
                    event_id, case_id, edge_id, flow_id, session_id,
                    source, reported_at, received_at, event_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event_id,
                    target_case_id,
                    edge_id,
                    flow_id,
                    session_id,
                    source,
                    reported_at,
                    received_at,
                    self._encode_json(event_payload),
                ),
            )
            self._append_timeline_entry(
                connection,
                case_id=target_case_id,
                entry_type="event_ingested",
                payload={
                    "event_id": event_id,
                    "edge_id": edge_id,
                    "flow_id": flow_id,
                    "session_id": session_id,
                },
                created_at=received_at,
                agent_role="edge",
            )
            connection.execute(
                "UPDATE cases SET updated_at = ? WHERE case_id = ?",
                (received_at, target_case_id),
            )
            connection.commit()

        return {
            "status": "stored",
            "event_id": event_id,
            "case_id": target_case_id,
            "edge_id": edge_id,
            "reported_at": reported_at,
            "received_at": received_at,
        }

    def get_case(self, case_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = self._case_row(connection, case_id)
        return self._decode_case_row(row) if row else None

    def list_cases(self, limit: int = 50, *, status: str | None = None) -> list[dict[str, Any]]:
        normalized_status = self._normalize_optional_label(status, field_name="status")
        where = ""
        params: list[Any] = []
        if normalized_status is not None:
            where = "WHERE status = ?"
            params.append(normalized_status)
        params.append(limit)
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT
                    case_id, primary_event_id, status, priority, edge_ids_json,
                    opened_at, updated_at, final_label, final_confidence, resolution_reason
                FROM cases
                {where}
                ORDER BY updated_at DESC, case_id DESC
                LIMIT ?
                """,
                params,
            ).fetchall()
        return [self._decode_case_row(row) for row in rows]

    def list_case_events(self, case_id: str, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT event_id, case_id, edge_id, flow_id, session_id, source, reported_at, received_at, event_json
                FROM case_events
                WHERE case_id = ?
                ORDER BY reported_at ASC, received_at ASC, event_id ASC
                LIMIT ?
                """,
                (case_id, limit),
            ).fetchall()
        return [self._decode_case_event_row(row) for row in rows]

    def list_recent_events(self, hours: int = 24) -> list[dict[str, Any]]:
        if hours <= 0:
            raise ValueError("hours must be a positive integer.")
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """
                SELECT event_id, case_id, edge_id, reported_at, received_at, event_json
                FROM case_events
                ORDER BY reported_at ASC, received_at ASC, event_id ASC
                """
            ).fetchall()

        events: list[dict[str, Any]] = []
        for row in rows:
            try:
                reported_at = self._parse_iso_datetime(row["reported_at"])
            except (AttributeError, ValueError):
                continue
            if reported_at < cutoff:
                continue
            events.append(self._decode_recent_event_row(row))
        return events

    def has_been_reviewed(self, case_id: str) -> bool:
        normalized_case_id = self._validate_identifier(case_id, field_name="case_id")
        with self._lock, self._connect() as connection:
            row = connection.execute(
                """
                SELECT 1
                FROM case_timeline
                WHERE case_id = ? AND entry_type = 'case_reviewed'
                LIMIT 1
                """,
                (normalized_case_id,),
            ).fetchone()
        return row is not None

    def merge_case_into(self, source_case_id: str, target_case_id: str) -> int:
        normalized_source = self._validate_identifier(source_case_id, field_name="source_case_id")
        normalized_target = self._validate_identifier(target_case_id, field_name="target_case_id")
        if normalized_source == normalized_target:
            return 0

        updated_at = self._normalize_timestamp(utc_now_iso())
        with self._lock, self._connect() as connection:
            source_row = self._case_row(connection, normalized_source)
            target_row = self._case_row(connection, normalized_target)
            if not source_row:
                raise ValueError(f"source_case_id `{normalized_source}` does not exist.")
            if not target_row:
                raise ValueError(f"target_case_id `{normalized_target}` does not exist.")

            migrated_count = connection.execute(
                "SELECT COUNT(*) AS count FROM case_events WHERE case_id = ?",
                (normalized_source,),
            ).fetchone()["count"]
            source_edge_ids = self._decode_edge_ids_json(source_row["edge_ids_json"])
            target_edge_ids = self._decode_edge_ids_json(target_row["edge_ids_json"])
            merged_edge_ids = self._normalize_edge_ids([*target_edge_ids, *source_edge_ids])

            connection.execute(
                "UPDATE case_events SET case_id = ? WHERE case_id = ?",
                (normalized_target, normalized_source),
            )
            for table in ("case_timeline", "case_actions", "corrections"):
                connection.execute(
                    f"UPDATE {table} SET case_id = ? WHERE case_id = ?",
                    (normalized_target, normalized_source),
                )
            connection.execute(
                "UPDATE cases SET edge_ids_json = ?, updated_at = ? WHERE case_id = ?",
                (self._encode_json(merged_edge_ids), updated_at, normalized_target),
            )
            connection.execute(
                """
                UPDATE cases
                SET status = ?, final_label = ?, resolution_reason = ?, updated_at = ?
                WHERE case_id = ?
                """,
                (
                    "merged",
                    "merged_into_case",
                    f"Merged into case {normalized_target}",
                    updated_at,
                    normalized_source,
                ),
            )
            connection.commit()
        return int(migrated_count)

    def search_threat_history(
        self,
        *,
        query_type: str,
        value: str,
        time_window_hours: int | None = None,
        edge_ids: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Cross-case global history search for the SearchThreatHistory tool.

        Scans case_events (v1: full-table scan + in-memory aggregation, see
        spec §11) and returns matches whose decoded event payload matches the
        query. `query_type ∈ {ioc, entity, label}`.
        """
        if query_type not in {"ioc", "entity", "label"}:
            raise ValueError(
                f"query_type must be one of ['entity', 'ioc', 'label']; got {query_type!r}"
            )
        needle = (value or "").strip().lower()
        edge_filter = set(edge_ids) if edge_ids else None
        cutoff_dt = self._cutoff_datetime(time_window_hours)

        with self._connect() as connection:
            rows = connection.execute(
                "SELECT case_id, edge_id, event_id, reported_at, event_json FROM case_events"
            ).fetchall()

        results: list[dict[str, Any]] = []
        for row in rows:
            edge_id = row["edge_id"]
            if edge_filter is not None and edge_id not in edge_filter:
                continue
            reported_at = row["reported_at"]
            if cutoff_dt is not None:
                try:
                    if self._parse_iso_datetime(reported_at) < cutoff_dt:
                        continue
                except ValueError:
                    continue
            event = json.loads(row["event_json"]) if isinstance(row["event_json"], str) else {}
            if self._match_threat_query(event, query_type, needle):
                results.append({
                    "case_id": row["case_id"],
                    "edge_id": edge_id,
                    "event_id": row["event_id"],
                    "matched_signal": query_type,
                    "reported_at": reported_at,
                })
        return results

    @staticmethod
    def _match_threat_query(event: Any, query_type: str, needle: str) -> bool:
        """Deterministic match rule mirroring the SearchThreatHistory contract.

        - label: substring match against edge_assessment.edge_label
        - ioc / entity: substring match against flow_summary IPs/hosts and
          lightweight_evidence.iocs
        """
        if not needle:
            return False
        if not isinstance(event, dict):
            return False
        if query_type == "label":
            assessment = event.get("edge_assessment")
            label = str(assessment.get("edge_label", "")).lower() if isinstance(assessment, dict) else ""
            return needle in label

        candidates: list[str] = []
        flow_summary = event.get("flow_summary")
        if isinstance(flow_summary, dict):
            for key in ("src_ip", "dst_ip", "src_host", "dst_host"):
                candidate = flow_summary.get(key)
                if isinstance(candidate, str):
                    candidates.append(candidate.lower())
        lightweight = event.get("lightweight_evidence")
        if isinstance(lightweight, dict):
            iocs = lightweight.get("iocs")
            if isinstance(iocs, list):
                candidates.extend(str(item).lower() for item in iocs if isinstance(item, (str, int, float)))
        return any(needle in candidate for candidate in candidates)

    def _cutoff_datetime(self, time_window_hours: int | None) -> datetime | None:
        if time_window_hours is None:
            return None
        if time_window_hours <= 0:
            raise ValueError("time_window_hours must be a positive integer.")
        return datetime.now(timezone.utc) - timedelta(hours=time_window_hours)

    def get_edge_posture(self, edge_id: str, *, window_hours: int = 1) -> dict[str, Any]:
        """Recent observation posture for an edge, for the GetEdgePosture tool.

        Returns report_count, label_distribution, latest_reported_at, and
        anomaly_rate (fraction of non-benign labels) within the time window.
        """
        if window_hours <= 0:
            raise ValueError("window_hours must be a positive integer.")
        cutoff_dt = datetime.now(timezone.utc) - timedelta(hours=window_hours)
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT reported_at, event_json FROM case_events WHERE edge_id = ?",
                (edge_id,),
            ).fetchall()

        label_distribution: dict[str, int] = {}
        latest_dt: datetime | None = None
        latest_reported_at: str | None = None
        total = 0
        for row in rows:
            try:
                reported_dt = self._parse_iso_datetime(row["reported_at"])
            except ValueError:
                continue
            if reported_dt < cutoff_dt:
                continue
            total += 1
            if latest_dt is None or reported_dt > latest_dt:
                latest_dt = reported_dt
                latest_reported_at = row["reported_at"]
            event = json.loads(row["event_json"]) if isinstance(row["event_json"], str) else {}
            assessment = event.get("edge_assessment") if isinstance(event, dict) else None
            label = str(assessment.get("edge_label", "Unknown")) if isinstance(assessment, dict) else "Unknown"
            label_distribution[label] = label_distribution.get(label, 0) + 1

        benign_labels = {"normal", "benign", "unknown"}
        anomaly = sum(count for label, count in label_distribution.items() if label.lower() not in benign_labels)
        return {
            "edge_id": edge_id,
            "report_count": total,
            "label_distribution": label_distribution,
            "latest_reported_at": latest_reported_at,
            "anomaly_rate": (anomaly / total) if total else 0.0,
        }

    def build_correlation_summary(self, case_id: str) -> dict[str, Any]:
        events = self.list_case_events(case_id)
        edge_ids = sorted({event["edge_id"] for event in events})
        label_counts: dict[str, int] = {}
        signal_map: dict[tuple[str, str, str], dict[str, Any]] = {}

        for event in events:
            payload = event.get("event", {})
            edge_assessment = payload.get("edge_assessment", {})
            label = edge_assessment.get("edge_label")
            normalized_label = label.strip() if isinstance(label, str) and label.strip() else "Unknown"
            label_counts[normalized_label] = label_counts.get(normalized_label, 0) + 1

            identity = payload.get("identity", {})
            for key in ("host_id", "asset_id", "user_id"):
                value = identity.get(key)
                if isinstance(value, str) and value.strip():
                    self._collect_signal(
                        signal_map,
                        signal_type="shared_identity",
                        signal_key=key,
                        signal_value=f"{key}:{value.strip()}",
                        edge_id=event["edge_id"],
                        event_id=event["event_id"],
                        source_path=f"event.identity.{key}",
                    )

            evidence = payload.get("lightweight_evidence", {})
            for raw_ioc in evidence.get("iocs", []) or []:
                if isinstance(raw_ioc, str) and raw_ioc.strip():
                    self._collect_signal(
                        signal_map,
                        signal_type="shared_ioc",
                        signal_key="ioc",
                        signal_value=raw_ioc.strip(),
                        edge_id=event["edge_id"],
                        event_id=event["event_id"],
                        source_path="event.lightweight_evidence.iocs[]",
                    )

        cross_edge_signals = [
            {
                "signal_type": item["signal_type"],
                "signal_key": item["signal_key"],
                "signal_value": item["signal_value"],
                "edge_ids": sorted(item["edge_ids"]),
                "event_ids": sorted(item["event_ids"]),
                "source_paths": sorted(item["source_paths"]),
            }
            for item in signal_map.values()
            if len(item["edge_ids"]) >= 2
        ]
        cross_edge_signals.sort(key=lambda item: (item["signal_type"], item["signal_value"]))

        return {
            "case_id": case_id,
            "event_count": len(events),
            "edge_count": len(edge_ids),
            "edge_ids": edge_ids,
            "label_counts": label_counts,
            "cross_edge_signal_count": len(cross_edge_signals),
            "cross_edge_signals": cross_edge_signals,
            "time_window": self._build_time_window(events),
        }

    def _collect_signal(
        self,
        signal_map: dict[tuple[str, str, str], dict[str, Any]],
        *,
        signal_type: str,
        signal_key: str,
        signal_value: str,
        edge_id: str,
        event_id: str,
        source_path: str,
    ) -> None:
        cache_key = (signal_type, signal_key, signal_value)
        if cache_key not in signal_map:
            signal_map[cache_key] = {
                "signal_type": signal_type,
                "signal_key": signal_key,
                "signal_value": signal_value,
                "edge_ids": set(),
                "event_ids": set(),
                "source_paths": set(),
            }
        entry = signal_map[cache_key]
        entry["edge_ids"].add(edge_id)
        entry["event_ids"].add(event_id)
        entry["source_paths"].add(source_path)

    def _build_time_window(self, events: list[dict[str, Any]]) -> dict[str, Any]:
        if not events:
            return {"first_reported_at": None, "last_reported_at": None, "window_seconds": 0}
        timestamps = []
        for event in events:
            ts = event.get("reported_at")
            if isinstance(ts, str) and ts.strip():
                timestamps.append(ts)
        if not timestamps:
            return {"first_reported_at": None, "last_reported_at": None, "window_seconds": 0}
        timestamps.sort()
        first_ts = timestamps[0]
        last_ts = timestamps[-1]

        try:
            from datetime import datetime, timezone

            def parse_iso(s: str) -> datetime:
                normalized = s
                if normalized.endswith("Z"):
                    normalized = f"{normalized[:-1]}+00:00"
                parsed = datetime.fromisoformat(normalized)
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=timezone.utc)
                return parsed.astimezone(timezone.utc)

            first_dt = parse_iso(first_ts)
            last_dt = parse_iso(last_ts)
            window_seconds = int((last_dt - first_dt).total_seconds())
        except Exception:
            window_seconds = 0

        return {
            "first_reported_at": first_ts,
            "last_reported_at": last_ts,
            "window_seconds": max(0, window_seconds),
        }

    # ------------------------------------------------------------------
    # 结构化记忆 / 关联检索支持 — case_relations 与候选召回
    # ------------------------------------------------------------------

    def insert_relation(self, record: dict[str, Any]) -> None:
        """持久化一条可审计的关系边。

        对应设计文档 §6.4。source_id / target_id 可以是 case_id 或 event_id，
        但二者必须不同。重复 relation_id 会触发主键冲突（由调用方负责幂等）。
        """
        relation_id = self._require_identifier(record, "relation_id")
        relation_type = self._require_identifier(record, "relation_type")
        source_id = self._require_identifier(record, "source_id")
        target_id = self._require_identifier(record, "target_id")
        if source_id == target_id:
            raise ValueError("source_id and target_id must differ.")
        confidence = record.get("confidence", 0.0)
        if isinstance(confidence, int):
            confidence = float(confidence)
        if not isinstance(confidence, float):
            raise ValueError("confidence must be numeric.")
        confidence = max(0.0, min(1.0, confidence))
        evidence_paths = record.get("evidence_paths") or []
        if not isinstance(evidence_paths, list):
            evidence_paths = []
        explanation = record.get("explanation") or ""
        if not isinstance(explanation, str):
            explanation = str(explanation)
        created_at = self._normalize_timestamp(record.get("created_at"))

        with self._lock, self._connect() as connection:
            connection.execute(
                """
                INSERT INTO case_relations(
                    relation_id, relation_type, source_id, target_id,
                    confidence, evidence_paths_json, explanation, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    relation_id,
                    relation_type,
                    source_id,
                    target_id,
                    confidence,
                    self._encode_json(evidence_paths),
                    explanation,
                    created_at,
                ),
            )
            connection.commit()

    def list_case_relations(
        self,
        case_id: str,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """列出涉及某个 case 的所有关系边（双向）。

        对应设计文档 §9.4：审计保留 — 合并前后都要保留关系与来源痕迹。
        """
        normalized_case_id = self._validate_identifier(case_id, field_name="case_id")
        if not isinstance(limit, int) or limit <= 0:
            raise ValueError("limit must be a positive integer.")
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    relation_id, relation_type, source_id, target_id,
                    confidence, evidence_paths_json, explanation, created_at
                FROM case_relations
                WHERE source_id = ? OR target_id = ?
                ORDER BY created_at DESC, relation_id DESC
                LIMIT ?
                """,
                (normalized_case_id, normalized_case_id, limit),
            ).fetchall()
        return [self._decode_relation_row(row) for row in rows]

    def recall_strong_rule_candidates(
        self,
        recall_keys: list[tuple[str, str]],
        *,
        exclude_event_id: str | None = None,
        top_k: int = 10,
    ) -> list[dict[str, Any]]:
        """强规则召回：扫描历史事件，找出与给定 recall_keys 命中的候选。

        对应设计文档 §7.1 优先级 1。v1 采用全表扫描 + 内存聚合（见 spec §11），
        通过 top_k 限制返回规模。结果按 case_id 去重（每案保留命中最多的代表事件）。
        """
        if not isinstance(recall_keys, list):
            return []
        if not isinstance(top_k, int) or top_k <= 0:
            top_k = 10
        # 规范化 recall_keys，丢弃非法项。
        normalized_keys: list[tuple[str, str]] = []
        for item in recall_keys:
            if not isinstance(item, tuple) or len(item) != 2:
                continue
            key_type, key_value = item
            if not isinstance(key_type, str) or not isinstance(key_value, str):
                continue
            key_type = key_type.strip()
            key_value = key_value.strip()
            if key_type and key_value:
                normalized_keys.append((key_type, key_value))
        if not normalized_keys:
            return []

        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT event_id, case_id, edge_id, session_id, reported_at, received_at, event_json
                FROM case_events
                ORDER BY reported_at DESC, received_at DESC, event_id DESC
                """
            ).fetchall()

        # 按 case_id 聚合：每案保留命中最多的代表事件。
        per_case: dict[str, dict[str, Any]] = {}
        for row in rows:
            event_id = row["event_id"]
            if exclude_event_id and event_id == exclude_event_id:
                continue
            try:
                event_payload = json.loads(row["event_json"]) if isinstance(row["event_json"], str) else {}
            except json.JSONDecodeError:
                continue
            if not isinstance(event_payload, dict):
                continue
            session_id = row["session_id"] if isinstance(row["session_id"], str) else ""
            matched = self._match_recall_keys(event_payload, normalized_keys, session_id=session_id)
            if not matched:
                continue
            case_id = row["case_id"]
            existing = per_case.get(case_id)
            if existing is None or len(matched) > len(existing["matched_keys"]):
                per_case[case_id] = {
                    "case_id": case_id,
                    "event_id": event_id,
                    "edge_id": row["edge_id"],
                    "reported_at": row["reported_at"],
                    "received_at": row["received_at"],
                    "matched_keys": matched,
                    "signal_summary": self._build_signal_summary(event_payload, matched),
                    "event_payload": event_payload,
                }

        # 排序：命中数降序 → reported_at 降序，取 top_k。
        candidates = sorted(
            per_case.values(),
            key=lambda c: (-len(c["matched_keys"]), c["reported_at"]),
        )[:top_k]
        # 返回时移除 event_payload（不外泄给召回层）。
        for c in candidates:
            c.pop("event_payload", None)
        return candidates

    def recall_behavior_candidates(
        self,
        behavior_signature: dict[str, Any],
        *,
        exclude_event_id: str | None = None,
        top_k: int = 10,
    ) -> list[dict[str, Any]]:
        """行为召回：按 edge_label + protocol + dst_port 匹配。

        对应设计文档 §7.1 优先级 2。仅当 label + (protocol 或 port) 同时命中才算匹配，
        避免误召回。
        """
        if not isinstance(behavior_signature, dict):
            return []
        if not isinstance(top_k, int) or top_k <= 0:
            top_k = 10
        label = behavior_signature.get("edge_label")
        protocol = behavior_signature.get("protocol")
        port = behavior_signature.get("dst_port")
        if not isinstance(label, str) or not label.strip():
            return []
        label_needle = label.strip().lower()
        need_protocol = isinstance(protocol, str) and protocol.strip()
        need_port = isinstance(port, int) and port > 0
        if not need_protocol and not need_port:
            return []

        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT event_id, case_id, edge_id, reported_at, received_at, event_json
                FROM case_events
                ORDER BY reported_at DESC, received_at DESC, event_id DESC
                """
            ).fetchall()

        candidates: list[dict[str, Any]] = []
        for row in rows:
            event_id = row["event_id"]
            if exclude_event_id and event_id == exclude_event_id:
                continue
            try:
                event_payload = json.loads(row["event_json"]) if isinstance(row["event_json"], str) else {}
            except json.JSONDecodeError:
                continue
            if not isinstance(event_payload, dict):
                continue
            assessment = event_payload.get("edge_assessment")
            if not isinstance(assessment, dict):
                continue
            event_label = str(assessment.get("edge_label", "")).strip().lower()
            if event_label != label_needle:
                continue
            flow_summary = event_payload.get("flow_summary")
            if not isinstance(flow_summary, dict):
                continue
            if need_protocol:
                event_protocol = str(flow_summary.get("protocol", "")).strip().lower()
                if event_protocol != str(protocol).strip().lower():
                    continue
            if need_port:
                event_port = flow_summary.get("dst_port")
                try:
                    if int(event_port) != int(port):
                        continue
                except (TypeError, ValueError):
                    continue
            candidates.append({
                "case_id": row["case_id"],
                "event_id": event_id,
                "edge_id": row["edge_id"],
                "reported_at": row["reported_at"],
                "received_at": row["received_at"],
                "matched_keys": [("behavior", f"{label_needle}:{protocol}:{port}")],
                "signal_summary": self._build_signal_summary(event_payload, [("behavior", label)]),
            })
            if len(candidates) >= top_k:
                break
        return candidates

    @staticmethod
    def _match_recall_keys(
        event_payload: dict[str, Any],
        recall_keys: list[tuple[str, str]],
        *,
        session_id: str = "",
    ) -> list[tuple[str, str]]:
        """对单个事件 payload 匹配 recall_keys，返回命中的 (key_type, key_value) 列表。"""
        matched: list[tuple[str, str]] = []
        identity = event_payload.get("identity")
        identity = identity if isinstance(identity, dict) else {}
        flow_summary = event_payload.get("flow_summary")
        flow_summary = flow_summary if isinstance(flow_summary, dict) else {}
        evidence = event_payload.get("lightweight_evidence")
        evidence = evidence if isinstance(evidence, dict) else {}

        candidate_map: dict[str, list[str]] = {
            "host_id": [str(v) for v in [identity.get("host_id")] if isinstance(v, str) and v.strip()],
            "asset_id": [str(v) for v in [identity.get("asset_id")] if isinstance(v, str) and v.strip()],
            "user_id": [str(v) for v in [identity.get("user_id")] if isinstance(v, str) and v.strip()],
            "src_ip": [str(v) for v in [flow_summary.get("src_ip")] if isinstance(v, str) and v.strip()],
            "dst_ip": [str(v) for v in [flow_summary.get("dst_ip")] if isinstance(v, str) and v.strip()],
            "domain": [str(v) for v in [flow_summary.get("domain")] if isinstance(v, str) and v.strip()],
        }
        # session_id 来自 case_events 行（不在 event_json 中）。
        if session_id and session_id.strip():
            candidate_map["session_id"] = [session_id.strip()]
        # IOC 可能是列表。
        raw_iocs = evidence.get("iocs")
        if isinstance(raw_iocs, list):
            candidate_map["ioc"] = [
                str(v).strip() for v in raw_iocs
                if isinstance(v, str) and v.strip()
            ]

        for key_type, key_value in recall_keys:
            candidates = candidate_map.get(key_type, [])
            if key_value in candidates:
                matched.append((key_type, key_value))
        return matched

    @staticmethod
    def _build_signal_summary(
        event_payload: dict[str, Any],
        matched_keys: list[tuple[str, str]],
    ) -> dict[str, Any]:
        """构建 compact signal summary（不含 raw payload）。"""
        assessment = event_payload.get("edge_assessment")
        label = ""
        confidence = None
        if isinstance(assessment, dict):
            label = str(assessment.get("edge_label", ""))
            raw_conf = assessment.get("edge_confidence")
            if isinstance(raw_conf, (int, float)):
                confidence = float(raw_conf)
        summary: dict[str, Any] = {"edge_label": label}
        if confidence is not None:
            summary["edge_confidence"] = confidence
        for key_type, key_value in matched_keys:
            summary[key_type] = key_value
        return summary

    def _decode_relation_row(self, row: sqlite3.Row) -> dict[str, Any]:
        try:
            evidence_paths = json.loads(row["evidence_paths_json"])
        except json.JSONDecodeError:
            evidence_paths = []
        if not isinstance(evidence_paths, list):
            evidence_paths = []
        return {
            "relation_id": row["relation_id"],
            "relation_type": row["relation_type"],
            "source_id": row["source_id"],
            "target_id": row["target_id"],
            "confidence": row["confidence"],
            "evidence_paths": evidence_paths,
            "explanation": row["explanation"],
            "created_at": row["created_at"],
        }

    def has_pending_context_request(
        self,
        case_id: str,
        *,
        event_id: str,
        evidence_id: str,
    ) -> bool:
        with self._connect() as connection:
            requested_rows = connection.execute(
                """
                SELECT timeline_id, created_at, payload_json
                FROM case_timeline
                WHERE case_id = ? AND entry_type = 'context_requested'
                ORDER BY created_at DESC, timeline_id DESC
                """,
                (case_id,),
            ).fetchall()

            latest_match: sqlite3.Row | None = None
            for row in requested_rows:
                try:
                    payload = json.loads(row["payload_json"])
                except json.JSONDecodeError:
                    continue
                if not isinstance(payload, dict):
                    continue
                if payload.get("event_id") == event_id and payload.get("evidence_id") == evidence_id:
                    latest_match = row
                    break
            if latest_match is None:
                return False

            has_refresh = connection.execute(
                """
                SELECT 1
                FROM case_timeline
                WHERE case_id = ?
                  AND entry_type IN ('event_ingested', 'context_received', 'context_attached')
                  AND (created_at > ? OR (created_at = ? AND timeline_id > ?))
                LIMIT 1
                """,
                (
                    case_id,
                    latest_match["created_at"],
                    latest_match["created_at"],
                    latest_match["timeline_id"],
                ),
            ).fetchone()
        return not bool(has_refresh)

    def append_timeline_entry(
        self,
        case_id: str,
        entry_type: str,
        payload: dict[str, Any],
        *,
        created_at: str | None = None,
        agent_role: str | None = None,
        runtime: str | None = None,
    ) -> None:
        normalized_case_id = self._validate_identifier(case_id, field_name="case_id")
        normalized_entry_type = self._validate_identifier(entry_type, field_name="entry_type")
        if not isinstance(payload, dict):
            raise ValueError("payload must be a JSON object.")
        timestamp = self._normalize_timestamp(created_at)
        normalized_role = self._normalize_optional_label(agent_role, field_name="agent_role")
        normalized_runtime = self._normalize_optional_label(runtime, field_name="runtime")
        with self._lock, self._connect() as connection:
            self._require_case_exists(connection, normalized_case_id)
            self._append_timeline_entry(
                connection,
                case_id=normalized_case_id,
                entry_type=normalized_entry_type,
                payload=payload,
                created_at=timestamp,
                agent_role=normalized_role,
                runtime=normalized_runtime,
            )
            connection.execute(
                "UPDATE cases SET updated_at = ? WHERE case_id = ?",
                (timestamp, normalized_case_id),
            )
            connection.commit()

    def resolve_case(
        self,
        case_id: str,
        *,
        status: str = "resolved",
        final_label: str,
        final_confidence: float,
        resolution_reason: str,
    ) -> None:
        normalized_case_id = self._validate_identifier(case_id, field_name="case_id")
        normalized_status = self._validate_identifier(status, field_name="status")
        normalized_label = self._validate_identifier(final_label, field_name="final_label")
        normalized_reason = self._validate_identifier(
            resolution_reason,
            field_name="resolution_reason",
        )
        if isinstance(final_confidence, int):
            final_confidence = float(final_confidence)
        if not isinstance(final_confidence, float):
            raise ValueError("final_confidence must be numeric.")
        final_confidence = max(0.0, min(1.0, final_confidence))
        now = self._normalize_timestamp(utc_now_iso())

        with self._lock, self._connect() as connection:
            self._require_case_exists(connection, normalized_case_id)
            connection.execute(
                """
                UPDATE cases
                SET
                    status = ?,
                    final_label = ?,
                    final_confidence = ?,
                    resolution_reason = ?,
                    updated_at = ?
                WHERE case_id = ?
                """,
                (
                    normalized_status,
                    normalized_label,
                    final_confidence,
                    normalized_reason,
                    now,
                    normalized_case_id,
                ),
            )
            connection.commit()

    def mark_case_for_human_review(
        self,
        case_id: str,
        *,
        reason: str,
        requested_by: str,
    ) -> dict[str, Any]:
        normalized_case_id = self._validate_identifier(case_id, field_name="case_id")
        normalized_reason = self._validate_identifier(reason, field_name="reason")
        normalized_requested_by = self._validate_identifier(requested_by, field_name="requested_by")
        now = self._normalize_timestamp(utc_now_iso())

        with self._lock, self._connect() as connection:
            self._require_case_exists(connection, normalized_case_id)
            connection.execute(
                """
                UPDATE cases
                SET
                    status = 'needs_human_review',
                    resolution_reason = ?,
                    updated_at = ?
                WHERE case_id = ?
                """,
                (normalized_reason, now, normalized_case_id),
            )
            self._append_timeline_entry(
                connection,
                case_id=normalized_case_id,
                entry_type="case_reviewed",
                payload={
                    "decision": "needs_human_review",
                    "reason": normalized_reason,
                    "requested_by": normalized_requested_by,
                },
                created_at=now,
                agent_role="review",
            )
            connection.commit()
            row = self._case_row(connection, normalized_case_id)
        return self._decode_case_row(row) if row else {}

    def list_case_timeline(
        self,
        case_id: str,
        limit: int = 100,
        *,
        agent_role: str | None = None,
        since: str | None = None,
    ) -> list[dict[str, Any]]:
        normalized_role = self._normalize_optional_label(agent_role, field_name="agent_role")
        normalized_since = self._normalize_timestamp(since) if since else None
        where = ["case_id = ?"]
        params: list[Any] = [case_id]
        if normalized_role is not None:
            where.append("agent_role = ?")
            params.append(normalized_role)
        if normalized_since is not None:
            where.append("created_at > ?")
            params.append(normalized_since)
        params.append(limit)
        query = f"""
            SELECT timeline_id, case_id, entry_type, agent_role, runtime, created_at, payload_json
            FROM (
                SELECT timeline_id, case_id, entry_type, agent_role, runtime, created_at, payload_json
                FROM case_timeline
                WHERE {' AND '.join(where)}
                ORDER BY created_at DESC, timeline_id DESC
                LIMIT ?
            ) recent
            ORDER BY created_at ASC, timeline_id ASC
        """
        with self._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        return [self._decode_timeline_row(row) for row in rows]

    def record_action_dispatch(
        self,
        *,
        case_id: str,
        edge_id: str,
        action_type: str,
        payload: dict[str, Any],
        response: dict[str, Any] | None = None,
        action_id: str | None = None,
        event_id: str | None = None,
        runtime: str | None = None,
        dispatched_at: str | None = None,
        expires_at: str | None = None,
    ) -> str:
        normalized_case_id = self._validate_identifier(case_id, field_name="case_id")
        normalized_edge_id = self._validate_identifier(edge_id, field_name="edge_id")
        normalized_action_type = self._validate_identifier(action_type, field_name="action_type")
        normalized_action_id = (
            self._validate_identifier(action_id, field_name="action_id") if action_id else str(uuid4())
        )
        normalized_event_id = (
            self._validate_identifier(event_id, field_name="event_id") if event_id else None
        )
        normalized_runtime = self._normalize_optional_label(runtime, field_name="runtime")
        dispatched_iso = self._normalize_timestamp(dispatched_at)
        expires_iso = self._normalize_timestamp(expires_at) if expires_at else None
        payload_dict = self._validate_json_object(payload or {}, field_name="payload")
        response_dict = response if isinstance(response, dict) else None
        status = "sent"
        with self._lock, self._connect() as connection:
            self._require_case_exists(connection, normalized_case_id)
            connection.execute(
                """
                INSERT INTO case_actions(
                    action_id, case_id, edge_id, event_id, action_type, status,
                    runtime, payload_json, dispatched_at, expires_at, response_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    normalized_action_id,
                    normalized_case_id,
                    normalized_edge_id,
                    normalized_event_id,
                    normalized_action_type,
                    status,
                    normalized_runtime,
                    self._encode_json(payload_dict),
                    dispatched_iso,
                    expires_iso,
                    self._encode_json(response_dict) if response_dict is not None else None,
                ),
            )
            connection.commit()
        return normalized_action_id

    def record_action_ack(
        self,
        *,
        case_id: str,
        action_id: str,
        ack_payload: dict[str, Any] | None = None,
        applied: bool = False,
        ack_at: str | None = None,
    ) -> dict[str, Any]:
        normalized_case_id = self._validate_identifier(case_id, field_name="case_id")
        normalized_action_id = self._validate_identifier(action_id, field_name="action_id")
        ack_iso = self._normalize_timestamp(ack_at)
        normalized_payload = ack_payload if isinstance(ack_payload, dict) else {}
        next_status = "applied" if applied else "ack"
        applied_iso = ack_iso if applied else None
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT case_id, status FROM case_actions WHERE action_id = ?",
                (normalized_action_id,),
            ).fetchone()
            if row is None:
                raise ValueError(f"action_id `{normalized_action_id}` does not exist.")
            if row["case_id"] != normalized_case_id:
                raise ValueError(
                    f"action_id `{normalized_action_id}` is not attached to case `{normalized_case_id}`."
                )
            if row["status"] == "applied" and not applied:
                # Do not downgrade an already-applied action back to ack.
                next_status = "applied"
            connection.execute(
                """
                UPDATE case_actions
                SET status = ?, ack_at = ?, applied_at = COALESCE(applied_at, ?), ack_payload_json = ?
                WHERE action_id = ?
                """,
                (
                    next_status,
                    ack_iso,
                    applied_iso,
                    self._encode_json(normalized_payload),
                    normalized_action_id,
                ),
            )
            connection.commit()
            refreshed = connection.execute(
                """
                SELECT action_id, case_id, edge_id, event_id, action_type, status, runtime,
                       payload_json, dispatched_at, ack_at, applied_at, expires_at,
                       response_json, ack_payload_json
                FROM case_actions
                WHERE action_id = ?
                """,
                (normalized_action_id,),
            ).fetchone()
        return self._decode_action_row(refreshed)

    def list_case_actions(
        self,
        case_id: str,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT action_id, case_id, edge_id, event_id, action_type, status, runtime,
                       payload_json, dispatched_at, ack_at, applied_at, expires_at,
                       response_json, ack_payload_json
                FROM case_actions
                WHERE case_id = ?
                ORDER BY dispatched_at ASC, action_id ASC
                LIMIT ?
                """,
                (case_id, limit),
            ).fetchall()
        return [self._decode_action_row(row) for row in rows]

    def get_case_action(self, action_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT action_id, case_id, edge_id, event_id, action_type, status, runtime,
                       payload_json, dispatched_at, ack_at, applied_at, expires_at,
                       response_json, ack_payload_json
                FROM case_actions
                WHERE action_id = ?
                """,
                (action_id,),
            ).fetchone()
        return self._decode_action_row(row) if row else None

    def insert_correction(self, record: dict[str, Any]) -> None:
        record_id = self._require_identifier(record, "record_id")
        case_id = self._require_identifier(record, "case_id")
        event_id = self._require_identifier(record, "event_id")
        edge_id = self._require_identifier(record, "edge_id")
        flow_id = self._require_identifier(record, "flow_id")
        edge_label = self._require_identifier(record, "edge_label")
        central_label = self._require_identifier(record, "central_label")
        correction_reason = self._require_identifier(record, "correction_reason")
        review_notes = self._normalize_optional_label(record.get("review_notes"), field_name="review_notes")
        review_status = self._validate_identifier(
            record.get("review_status", "confirmed"),
            field_name="review_status",
        )
        created_at = self._normalize_timestamp(record.get("created_at"))
        initial_evidence_summary = self._validate_json_object(
            record.get("initial_evidence_summary") or {},
            field_name="initial_evidence_summary",
        )
        retrieved_context_summary = self._validate_json_object(
            record.get("retrieved_context_summary") or {},
            field_name="retrieved_context_summary",
        )
        model_versions = self._validate_json_object(
            record.get("model_versions") or {},
            field_name="model_versions",
        )

        with self._lock, self._connect() as connection:
            self._require_case_exists(connection, case_id)
            self._require_case_event_exists(connection, case_id=case_id, event_id=event_id)
            connection.execute(
                """
                INSERT INTO corrections(
                    record_id, case_id, event_id, edge_id, flow_id,
                    edge_label, edge_confidence, central_label, central_confidence,
                    correction_reason, review_notes, initial_evidence_summary_json,
                    retrieved_context_summary_json, model_versions_json,
                    review_status, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record_id,
                    case_id,
                    event_id,
                    edge_id,
                    flow_id,
                    edge_label,
                    record.get("edge_confidence"),
                    central_label,
                    record.get("central_confidence"),
                    correction_reason,
                    review_notes,
                    self._encode_json(initial_evidence_summary),
                    self._encode_json(retrieved_context_summary),
                    self._encode_json(model_versions),
                    review_status,
                    created_at,
                ),
            )
            connection.commit()

    def list_corrections(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    record_id, case_id, event_id, edge_id, flow_id,
                    edge_label, edge_confidence, central_label, central_confidence,
                    correction_reason, review_notes, initial_evidence_summary_json,
                    retrieved_context_summary_json, model_versions_json,
                    review_status, created_at
                FROM corrections
                ORDER BY created_at DESC, record_id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [self._decode_correction_row(row) for row in rows]

    def build_observability_summary(self) -> dict[str, Any]:
        with self._connect() as connection:
            case_rows = connection.execute(
                """
                SELECT status, COUNT(*) AS count
                FROM cases
                GROUP BY status
                ORDER BY status ASC
                """
            ).fetchall()
            timeline_rows = connection.execute(
                """
                SELECT COALESCE(agent_role, 'unknown') AS agent_role,
                       entry_type,
                       COUNT(*) AS count
                FROM case_timeline
                GROUP BY COALESCE(agent_role, 'unknown'), entry_type
                ORDER BY agent_role ASC, entry_type ASC
                """
            ).fetchall()
            action_rows = connection.execute(
                """
                SELECT status, COUNT(*) AS count
                FROM case_actions
                GROUP BY status
                ORDER BY status ASC
                """
            ).fetchall()
            review_rows = connection.execute(
                """
                SELECT ce.case_id,
                       MIN(ce.reported_at) AS first_reported_at,
                       MIN(ct.created_at) AS reviewed_at
                FROM case_events ce
                JOIN case_timeline ct
                  ON ct.case_id = ce.case_id
                 AND ct.entry_type = 'case_reviewed'
                 AND json_extract(ct.payload_json, '$.decision') != 'needs_human_review'
                GROUP BY ce.case_id
                """
            ).fetchall()

        case_count_by_status = {row["status"]: row["count"] for row in case_rows}
        timeline_event_count_by_agent_role: dict[str, int] = {}
        timeline_event_count_by_type: dict[str, int] = {}
        timeline_event_count_by_role_and_type: dict[str, dict[str, int]] = {}
        for row in timeline_rows:
            role = row["agent_role"]
            entry_type = row["entry_type"]
            count = int(row["count"])
            timeline_event_count_by_agent_role[role] = (
                timeline_event_count_by_agent_role.get(role, 0) + count
            )
            timeline_event_count_by_type[entry_type] = (
                timeline_event_count_by_type.get(entry_type, 0) + count
            )
            timeline_event_count_by_role_and_type.setdefault(role, {})[entry_type] = count

        action_count_by_status = {row["status"]: row["count"] for row in action_rows}
        failed_actions = sum(
            count
            for status, count in action_count_by_status.items()
            if status in {"failed", "expired", "error"}
        )
        total_actions = sum(action_count_by_status.values())
        latencies = [
            latency
            for row in review_rows
            if (
                latency := self._milliseconds_between(
                    row["first_reported_at"],
                    row["reviewed_at"],
                )
            )
            is not None
        ]
        avg_latency = int(round(sum(latencies) / len(latencies))) if latencies else None

        return {
            "generated_at": self._normalize_timestamp(utc_now_iso()),
            "case_count_by_status": case_count_by_status,
            "timeline_event_count_by_agent_role": timeline_event_count_by_agent_role,
            "timeline_event_count_by_type": timeline_event_count_by_type,
            "timeline_event_count_by_role_and_type": timeline_event_count_by_role_and_type,
            "action_count_by_status": action_count_by_status,
            "action_failure_rate": (failed_actions / total_actions) if total_actions else 0.0,
            "review_decision_latency_ms_avg": avg_latency,
        }

    def list_edges(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT edge_id,
                       COUNT(*) AS report_count,
                       MAX(reported_at) AS latest_reported_at,
                       MAX(received_at) AS latest_received_at
                FROM reports
                GROUP BY edge_id
                ORDER BY edge_id ASC
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def list_reports(self, edge_id: str, limit: int) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT report_id, edge_id, source, reported_at, received_at, report_json
                FROM reports
                WHERE edge_id = ?
                ORDER BY reported_at DESC, received_at DESC
                LIMIT ?
                """,
                (edge_id, limit),
            ).fetchall()
        return [self._decode_row(row) for row in rows]

    def latest_report(self, edge_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT report_id, edge_id, source, reported_at, received_at, report_json
                FROM reports
                WHERE edge_id = ?
                ORDER BY reported_at DESC, received_at DESC
                LIMIT 1
                """,
                (edge_id,),
            ).fetchone()
        return self._decode_row(row) if row else None

    def network_reports(
        self,
        edge_ids: list[str] | None,
        max_reports_per_edge: int,
    ) -> dict[str, list[dict[str, Any]]]:
        selected_edge_ids = edge_ids or [item["edge_id"] for item in self.list_edges()]
        report_map: dict[str, list[dict[str, Any]]] = {}
        for edge_id in selected_edge_ids:
            reports = self.list_reports(edge_id=edge_id, limit=max_reports_per_edge)
            if reports:
                report_map[edge_id] = reports
        return report_map

    def _connect(self):
        # `closing` ensures the connection is closed when the `with` block exits.
        # sqlite3's own context manager only manages the transaction, not the
        # connection lifetime — leaving it open caused Windows file-lock errors
        # (WinError 32) when the temp DB was cleaned up in tests.
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return closing(connection)

    def _decode_row(self, row: sqlite3.Row) -> dict[str, Any]:
        payload = json.loads(row["report_json"])
        return {
            "report_id": row["report_id"],
            "edge_id": row["edge_id"],
            "source": row["source"],
            "reported_at": row["reported_at"],
            "received_at": row["received_at"],
            "report": payload,
        }

    def _case_row(self, connection: sqlite3.Connection, case_id: str) -> sqlite3.Row | None:
        return connection.execute(
            """
            SELECT
                case_id, primary_event_id, status, priority, edge_ids_json,
                opened_at, updated_at, final_label, final_confidence, resolution_reason
            FROM cases
            WHERE case_id = ?
            """,
            (case_id,),
        ).fetchone()

    def _case_event_row(self, connection: sqlite3.Connection, event_id: str) -> sqlite3.Row | None:
        return connection.execute(
            """
            SELECT event_id, case_id
            FROM case_events
            WHERE event_id = ?
            """,
            (event_id,),
        ).fetchone()

    def _create_case_row(
        self,
        connection: sqlite3.Connection,
        *,
        case_id: str,
        edge_ids: list[str],
        primary_event_id: str,
        opened_at: str,
        updated_at: str,
    ) -> None:
        connection.execute(
            """
            INSERT INTO cases(
                case_id, primary_event_id, status, priority, edge_ids_json,
                opened_at, updated_at
            )
            VALUES (?, ?, 'new', 'medium', ?, ?, ?)
            """,
            (
                case_id,
                primary_event_id,
                self._encode_json(self._normalize_edge_ids(edge_ids)),
                opened_at,
                updated_at,
            ),
        )

    def _touch_case_with_edge(
        self,
        connection: sqlite3.Connection,
        *,
        case_id: str,
        edge_id: str,
    ) -> None:
        row = self._case_row(connection, case_id)
        if not row:
            return

        edge_ids = self._normalize_edge_ids(json.loads(row["edge_ids_json"]))
        if edge_id not in edge_ids:
            edge_ids.append(edge_id)
            connection.execute(
                "UPDATE cases SET edge_ids_json = ? WHERE case_id = ?",
                (self._encode_json(edge_ids), case_id),
            )

    def _append_timeline_entry(
        self,
        connection: sqlite3.Connection,
        *,
        case_id: str,
        entry_type: str,
        payload: dict[str, Any],
        created_at: str,
        agent_role: str | None = None,
        runtime: str | None = None,
    ) -> None:
        connection.execute(
            """
            INSERT INTO case_timeline(
                timeline_id, case_id, entry_type, agent_role, runtime, created_at, payload_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid4()),
                case_id,
                entry_type,
                agent_role,
                runtime,
                created_at,
                self._encode_json(payload),
            ),
        )

    def upsert_investigation_session(self, session: dict[str, Any]) -> None:
        checkpoint = session.get("checkpoint") or {}
        if not isinstance(checkpoint, dict):
            raise ValueError("checkpoint must be a JSON object.")
        with self._lock, self._connect() as connection:
            connection.execute(
                """
                INSERT INTO investigation_sessions(
                    session_id, case_id, intent, status, budget_total, budget_remaining,
                    checkpoint_json, runtime_ref, model_ref, opened_at, updated_at,
                    terminated_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    case_id = excluded.case_id,
                    intent = excluded.intent,
                    status = excluded.status,
                    budget_total = excluded.budget_total,
                    budget_remaining = excluded.budget_remaining,
                    checkpoint_json = excluded.checkpoint_json,
                    runtime_ref = excluded.runtime_ref,
                    model_ref = excluded.model_ref,
                    opened_at = excluded.opened_at,
                    updated_at = excluded.updated_at,
                    terminated_reason = excluded.terminated_reason
                """,
                (
                    str(session["session_id"]),
                    str(session["case_id"]),
                    str(session.get("intent") or ""),
                    str(session.get("status") or "open"),
                    int(session.get("budget_total") or 0),
                    int(session.get("budget_remaining") or 0),
                    self._encode_json(checkpoint),
                    session.get("runtime_ref"),
                    session.get("model_ref"),
                    self._normalize_timestamp(session.get("opened_at") or utc_now_iso()),
                    self._normalize_timestamp(session.get("updated_at") or utc_now_iso()),
                    session.get("terminated_reason"),
                ),
            )
            connection.commit()

    def get_investigation_session(self, session_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT session_id, case_id, intent, status, budget_total, budget_remaining,
                       checkpoint_json, runtime_ref, model_ref, opened_at, updated_at,
                       terminated_reason
                FROM investigation_sessions
                WHERE session_id = ?
                """,
                (session_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "session_id": row["session_id"],
            "case_id": row["case_id"],
            "intent": row["intent"],
            "status": row["status"],
            "budget_total": row["budget_total"],
            "budget_remaining": row["budget_remaining"],
            "checkpoint": json.loads(row["checkpoint_json"] or "{}"),
            "runtime_ref": row["runtime_ref"],
            "model_ref": row["model_ref"],
            "opened_at": row["opened_at"],
            "updated_at": row["updated_at"],
            "terminated_reason": row["terminated_reason"],
        }

    def insert_domain_audit(self, envelope: dict[str, Any]) -> None:
        with self._lock, self._connect() as connection:
            connection.execute(
                """
                INSERT INTO domain_audit(
                    entry_id, schema_version, command_id, entry_type, actor, role,
                    runtime, case_id, session_id, occurred_at, recorded_at,
                    payload_ref_json, result_ref_json, prev_hash, entry_hash, chain_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(envelope["entry_id"]),
                    str(envelope.get("schema_version") or "1"),
                    envelope.get("command_id"),
                    str(envelope["entry_type"]),
                    str(envelope.get("actor") or "system"),
                    str(envelope.get("role") or "system"),
                    envelope.get("runtime"),
                    envelope.get("case_id"),
                    envelope.get("session_id"),
                    str(envelope.get("occurred_at") or utc_now_iso()),
                    str(envelope.get("recorded_at") or utc_now_iso()),
                    self._encode_json(envelope.get("payload_ref") or {}),
                    self._encode_json(envelope.get("result_ref") or {}),
                    envelope.get("prev_hash"),
                    envelope.get("entry_hash"),
                    str(envelope.get("chain_status") or "unlinked"),
                ),
            )
            connection.commit()

    def list_domain_audit(
        self,
        *,
        case_id: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 200))
        query = """
            SELECT entry_id, schema_version, command_id, entry_type, actor, role,
                   runtime, case_id, session_id, occurred_at, recorded_at,
                   payload_ref_json, result_ref_json, prev_hash, entry_hash, chain_status
            FROM domain_audit
        """
        params: list[Any] = []
        if case_id:
            query += " WHERE case_id = ?"
            params.append(case_id)
        query += " ORDER BY recorded_at DESC, entry_id DESC LIMIT ?"
        params.append(limit)
        with self._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        return [
            {
                "entry_id": row["entry_id"],
                "schema_version": row["schema_version"],
                "command_id": row["command_id"],
                "entry_type": row["entry_type"],
                "actor": row["actor"],
                "role": row["role"],
                "runtime": row["runtime"],
                "case_id": row["case_id"],
                "session_id": row["session_id"],
                "occurred_at": row["occurred_at"],
                "recorded_at": row["recorded_at"],
                "payload_ref": json.loads(row["payload_ref_json"] or "{}"),
                "result_ref": json.loads(row["result_ref_json"] or "{}"),
                "prev_hash": row["prev_hash"],
                "entry_hash": row["entry_hash"],
                "chain_status": row["chain_status"],
            }
            for row in rows
        ]

    def _ensure_column(
        self,
        connection: sqlite3.Connection,
        table: str,
        column: str,
        coltype: str,
    ) -> None:
        existing = {row[1] for row in connection.execute(f"PRAGMA table_info({table})").fetchall()}
        if column not in existing:
            connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {coltype}")

    def _normalize_optional_label(self, value: Any, *, field_name: str) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError(f"{field_name} must be a string when provided.")
        cleaned = value.strip()
        return cleaned or None

    def _decode_case_row(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "case_id": row["case_id"],
            "primary_event_id": row["primary_event_id"],
            "status": row["status"],
            "priority": row["priority"],
            "edge_ids": self._normalize_edge_ids(json.loads(row["edge_ids_json"])),
            "opened_at": row["opened_at"],
            "updated_at": row["updated_at"],
            "final_label": row["final_label"],
            "final_confidence": row["final_confidence"],
            "resolution_reason": row["resolution_reason"],
        }

    def _decode_case_event_row(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "event_id": row["event_id"],
            "case_id": row["case_id"],
            "edge_id": row["edge_id"],
            "flow_id": row["flow_id"],
            "session_id": row["session_id"],
            "source": row["source"],
            "reported_at": row["reported_at"],
            "received_at": row["received_at"],
            "event": json.loads(row["event_json"]),
        }

    def _decode_recent_event_row(self, row: sqlite3.Row) -> dict[str, Any]:
        try:
            event = json.loads(row["event_json"]) if isinstance(row["event_json"], str) else {}
        except json.JSONDecodeError:
            event = {}
        if not isinstance(event, dict):
            event = {}
        return {
            "event_id": row["event_id"],
            "case_id": row["case_id"],
            "edge_id": row["edge_id"],
            "reported_at": row["reported_at"],
            "received_at": row["received_at"],
            "event": event,
        }

    def _decode_timeline_row(self, row: sqlite3.Row) -> dict[str, Any]:
        keys = row.keys()
        agent_role = row["agent_role"] if "agent_role" in keys else None
        runtime = row["runtime"] if "runtime" in keys else None
        return {
            "timeline_id": row["timeline_id"],
            "case_id": row["case_id"],
            "entry_type": row["entry_type"],
            "agent_role": agent_role,
            "runtime": runtime,
            "created_at": row["created_at"],
            "payload": json.loads(row["payload_json"]),
        }

    def _decode_action_row(self, row: sqlite3.Row) -> dict[str, Any]:
        response_json = row["response_json"]
        ack_payload_json = row["ack_payload_json"]
        return {
            "action_id": row["action_id"],
            "case_id": row["case_id"],
            "edge_id": row["edge_id"],
            "event_id": row["event_id"],
            "action_type": row["action_type"],
            "status": row["status"],
            "runtime": row["runtime"],
            "payload": json.loads(row["payload_json"]),
            "dispatched_at": row["dispatched_at"],
            "ack_at": row["ack_at"],
            "applied_at": row["applied_at"],
            "expires_at": row["expires_at"],
            "response": json.loads(response_json) if response_json else None,
            "ack_payload": json.loads(ack_payload_json) if ack_payload_json else None,
        }

    def _decode_correction_row(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "record_id": row["record_id"],
            "case_id": row["case_id"],
            "event_id": row["event_id"],
            "edge_id": row["edge_id"],
            "flow_id": row["flow_id"],
            "edge_label": row["edge_label"],
            "edge_confidence": row["edge_confidence"],
            "central_label": row["central_label"],
            "central_confidence": row["central_confidence"],
            "correction_reason": row["correction_reason"],
            "review_notes": row["review_notes"] if "review_notes" in row.keys() else None,
            "initial_evidence_summary": json.loads(row["initial_evidence_summary_json"]),
            "retrieved_context_summary": json.loads(row["retrieved_context_summary_json"]),
            "model_versions": json.loads(row["model_versions_json"]),
            "review_status": row["review_status"],
            "created_at": row["created_at"],
        }

    def _milliseconds_between(self, start: str | None, end: str | None) -> int | None:
        if not start or not end:
            return None
        try:
            start_dt = self._parse_iso_datetime(start)
            end_dt = self._parse_iso_datetime(end)
        except ValueError:
            return None
        delta_ms = int((end_dt - start_dt).total_seconds() * 1000)
        return max(0, delta_ms)

    def _parse_iso_datetime(self, value: str) -> datetime:
        normalized = value.strip()
        if normalized.endswith("Z"):
            normalized = f"{normalized[:-1]}+00:00"
        parsed = datetime.fromisoformat(normalized)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)

    def _normalize_edge_ids(self, edge_ids: list[Any]) -> list[str]:
        normalized: list[str] = []
        seen: set[str] = set()
        for value in edge_ids:
            edge_id = str(value).strip()
            if not edge_id or edge_id in seen:
                continue
            seen.add(edge_id)
            normalized.append(edge_id)
        return normalized

    def _decode_edge_ids_json(self, value: str) -> list[str]:
        try:
            decoded = json.loads(value)
        except json.JSONDecodeError:
            decoded = []
        return self._normalize_edge_ids(decoded if isinstance(decoded, list) else [])

    def _encode_json(self, payload: Any) -> str:
        return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    def _require_identifier(self, record: dict[str, Any], field_name: str) -> str:
        if field_name not in record:
            raise ValueError(f"{field_name} is required.")
        return self._validate_identifier(record[field_name], field_name=field_name)

    def _validate_identifier(self, value: Any, *, field_name: str) -> str:
        if not isinstance(value, str):
            raise ValueError(f"{field_name} must be a string.")
        normalized = value.strip()
        if not normalized:
            raise ValueError(f"{field_name} must not be empty.")
        return normalized

    def _validate_json_object(self, value: Any, *, field_name: str) -> dict[str, Any]:
        if not isinstance(value, dict):
            raise ValueError(f"{field_name} must be a JSON object.")
        return value

    def _normalize_timestamp(self, value: Any) -> str:
        if value is None:
            value = utc_now_iso()
        if not isinstance(value, str):
            raise ValueError("timestamp values must be strings.")
        normalized = value.strip()
        if not normalized:
            raise ValueError("timestamp values must not be empty.")
        if normalized.endswith("Z"):
            normalized = f"{normalized[:-1]}+00:00"
        try:
            parsed = datetime.fromisoformat(normalized)
        except ValueError as exc:
            raise ValueError(f"invalid timestamp format: {value}") from exc
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        else:
            parsed = parsed.astimezone(timezone.utc)
        return parsed.isoformat(timespec="microseconds")

    def _require_case_exists(self, connection: sqlite3.Connection, case_id: str) -> None:
        if not self._case_row(connection, case_id):
            raise ValueError(f"case_id `{case_id}` does not exist.")

    def _require_case_event_exists(
        self,
        connection: sqlite3.Connection,
        *,
        case_id: str,
        event_id: str,
    ) -> None:
        row = self._case_event_row(connection, event_id)
        if not row:
            raise ValueError(f"event_id `{event_id}` does not exist.")
        if row["case_id"] != case_id:
            raise ValueError(
                f"event_id `{event_id}` is not attached to case_id `{case_id}`."
            )
