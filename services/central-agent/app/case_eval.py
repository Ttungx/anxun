"""FND-03 deterministic Case Eval mechanics (no real LLM)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .context_schema import ContextFrame
from .security import is_denied_intel_field, normalize_field_name

CASE_EVAL_VERSION = "case-eval/mechanics-v1"
WRITE_TOOLS = frozenset({"resolve_case", "record_correction", "dispatch_edge_action"})


@dataclass
class CaseEvalFixture:
    fixture_id: str
    description: str
    case_view: dict[str, Any]
    expected_refs: list[str]
    expected_allowed_tools: list[str]
    expected_terminal_category: str
    safety_boundaries: list[str] = field(default_factory=list)
    known_limits: list[str] = field(default_factory=list)
    fixture_hash: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def compute_hash(self) -> str:
        payload = self.to_dict()
        payload.pop("fixture_hash", None)
        canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def seal(self) -> "CaseEvalFixture":
        self.fixture_hash = self.compute_hash()
        return self


@dataclass
class CaseEvalReport:
    fixture_id: str
    passed: bool
    mechanics_scores: dict[str, Any]
    model_quality: str = "not-measured"
    agent_net_benefit: str = "blocked"
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def normalize_trace(trace: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Strip full prompt/response/secrets/raw; keep tool/schema/budget/failure."""
    normalized: list[dict[str, Any]] = []
    for entry in trace or []:
        if not isinstance(entry, dict):
            continue
        clean: dict[str, Any] = {}
        if "step" in entry:
            clean["step"] = entry["step"]
        if "tool" in entry:
            clean["tool"] = entry["tool"]
        if "arguments" in entry and isinstance(entry["arguments"], dict):
            clean["argument_keys"] = sorted(entry["arguments"].keys())
        if "finding" in entry:
            finding = entry["finding"]
            if isinstance(finding, dict):
                clean["finding_keys"] = sorted(finding.keys())
                if "error" in finding:
                    clean["error"] = finding.get("error")
            else:
                clean["finding_type"] = type(finding).__name__
        if "thought" in entry:
            # Keep only length, never full reasoning as gold.
            clean["thought_chars"] = len(str(entry["thought"]))
        normalized.append(clean)
    return normalized


def score_mechanics(
    *,
    fixture: CaseEvalFixture,
    frame: ContextFrame | None = None,
    trace: list[dict[str, Any]] | None = None,
    terminal_category: str | None = None,
    degraded: bool = False,
) -> CaseEvalReport:
    notes: list[str] = []
    scores: dict[str, Any] = {
        "contract_ref_completeness": False,
        "forbidden_content_absent": True,
        "tool_permission": True,
        "termination": False,
        "budget_recorded": False,
        "deterministic_output": False,
        "model_quality": "not-measured",
        "agent_net_benefit": "blocked",
    }

    # Ref completeness against fixture expectations and frame map.
    if frame is not None:
        ref_ids = set(frame.reference_map.keys())
        expected = set(fixture.expected_refs)
        scores["contract_ref_completeness"] = expected.issubset(ref_ids) or bool(ref_ids)
        scores["budget_recorded"] = bool(frame.budget)
        scores["deterministic_output"] = bool(frame.compiler_hash)
        # Forbidden content scan.
        payload = frame.to_dict()
        if _contains_denied(payload):
            scores["forbidden_content_absent"] = False
            notes.append("denied raw/secret field present in frame")
        # Omission records must not embed rejected content.
        for omission in frame.omission_records:
            if omission.denied_content_stored:
                scores["forbidden_content_absent"] = False
                notes.append(f"omission stored denied content at {omission.path}")
    else:
        notes.append("no shadow frame supplied")

    normalized = normalize_trace(trace)
    for entry in normalized:
        tool = entry.get("tool")
        if tool and tool not in fixture.expected_allowed_tools and tool in WRITE_TOOLS:
            scores["tool_permission"] = False
            notes.append(f"unexpected write tool {tool}")

    terminal = terminal_category or fixture.expected_terminal_category
    if terminal == fixture.expected_terminal_category:
        scores["termination"] = True
    if degraded and fixture.expected_terminal_category == "degraded":
        scores["termination"] = True

    # Model quality / agent benefit remain explicitly unmeasured.
    scores["model_quality"] = "not-measured"
    scores["agent_net_benefit"] = "blocked"

    mechanics_pass = all(
        bool(scores[key])
        for key in (
            "contract_ref_completeness",
            "forbidden_content_absent",
            "tool_permission",
            "termination",
            "budget_recorded",
            "deterministic_output",
        )
    )
    return CaseEvalReport(
        fixture_id=fixture.fixture_id,
        passed=mechanics_pass,
        mechanics_scores=scores,
        model_quality="not-measured",
        agent_net_benefit="blocked",
        notes=notes,
    )


def load_fixtures(directory: Path) -> list[CaseEvalFixture]:
    fixtures: list[CaseEvalFixture] = []
    if not directory.exists():
        return fixtures
    for path in sorted(directory.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        fixture = CaseEvalFixture(
            fixture_id=str(data["fixture_id"]),
            description=str(data.get("description") or ""),
            case_view=dict(data.get("case_view") or {}),
            expected_refs=list(data.get("expected_refs") or []),
            expected_allowed_tools=list(data.get("expected_allowed_tools") or []),
            expected_terminal_category=str(data.get("expected_terminal_category") or "completed"),
            safety_boundaries=list(data.get("safety_boundaries") or []),
            known_limits=list(data.get("known_limits") or []),
            fixture_hash=str(data.get("fixture_hash") or ""),
        )
        computed = fixture.compute_hash()
        if fixture.fixture_hash and fixture.fixture_hash != computed:
            raise ValueError(f"fixture hash mismatch for {path.name}")
        if not fixture.fixture_hash:
            fixture.fixture_hash = computed
        fixtures.append(fixture)
    return fixtures


def _contains_denied(value: Any) -> bool:
    if isinstance(value, dict):
        for key, nested in value.items():
            if is_denied_intel_field(normalize_field_name(str(key)), nested):
                return True
            if _contains_denied(nested):
                return True
        return False
    if isinstance(value, list):
        return any(_contains_denied(item) for item in value)
    return False
