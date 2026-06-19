from importlib import import_module
import json
from pathlib import Path
import sys
import tempfile


REPO_ROOT = Path(__file__).resolve().parents[1]
CENTRAL_AGENT_DIR = REPO_ROOT / "services" / "central-agent"
if str(CENTRAL_AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(CENTRAL_AGENT_DIR))

from app.storage import ReportStore


def build_event_payload() -> dict:
    return {
        "event_id": "event-001",
        "edge_id": "edge-a",
        "flow_id": "flow-001",
        "session_id": "session-001",
        "reported_at": "2026-05-01T08:00:00Z",
        "received_at": "2026-05-01T08:00:00Z",
        "event": {
            "identity": {
                "event_id": "event-001",
                "edge_id": "edge-a",
                "flow_id": "flow-001",
                "session_id": "session-001",
            },
            "flow_summary": {
                "five_tuple": {
                    "src_ip": "10.0.0.4",
                    "dst_ip": "10.0.0.8",
                    "src_port": 51514,
                    "dst_port": 443,
                    "protocol": "TCP",
                }
            },
            "edge_assessment": {
                "edge_label": "Botnet",
                "edge_confidence": 0.73,
            },
            "lightweight_evidence": {
                "summary": "Periodic outbound TLS connections",
                "key_tokens": ["tls", "periodic"],
            },
        },
    }


def test_export_corrections_to_training_writes_contract_aligned_jsonl():
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        db_path = tmp_path / "central-agent.db"
        output_dir = tmp_path / "training-export"

        store = ReportStore(str(db_path))
        store.initialize()
        created = store.insert_event(build_event_payload())
        case_id = created["case_id"]
        store.append_timeline_entry(
            case_id,
            "context_attached",
            {
                "event_id": "event-001",
                "level": "evidence_plus",
                "context": {
                    "summary": "Context retrieval confirmed a sanctioned update channel.",
                    "hostname": "patching.internal",
                },
            },
            agent_role="edge",
        )
        store.insert_correction(
            {
                "record_id": "corr-001",
                "case_id": case_id,
                "event_id": "event-001",
                "edge_id": "edge-a",
                "flow_id": "flow-001",
                "edge_label": "Botnet",
                "edge_confidence": 0.73,
                "central_label": "Benign",
                "central_confidence": 1.0,
                "correction_reason": "Known patching traffic",
                "review_notes": "Validated against the maintenance schedule.",
                "initial_evidence_summary": {"summary": "Periodic outbound TLS connections"},
                "retrieved_context_summary": {"summary": "Context retrieval confirmed a sanctioned update channel."},
                "model_versions": {"edge": "edge-v1", "central": "central-v3"},
                "review_status": "human_reviewed",
                "created_at": "2026-05-01T08:10:00Z",
            }
        )

        module = import_module("scripts.export_corrections_to_training")
        manifest = module.export_corrections_to_training(
            db_path=db_path,
            output_dir=output_dir,
            limit=10,
        )

        train_rows = [
            json.loads(line)
            for line in (output_dir / "train.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        eval_rows = (output_dir / "eval.jsonl").read_text(encoding="utf-8")

        assert manifest["train_count"] == 1
        assert manifest["eval_count"] == 0
        assert train_rows[0]["instruction"].startswith("Human analyst correction")
        assert train_rows[0]["five_tuple"]["dst_port"] == 443
        assert "Known patching traffic" in json.loads(train_rows[0]["output"])["rationale"]
        assert "review_notes=Validated against the maintenance schedule." in json.loads(train_rows[0]["output"])["evidence_signals"]
        assert "context_level=evidence_plus" in json.loads(train_rows[0]["output"])["evidence_signals"]
        assert eval_rows == ""
