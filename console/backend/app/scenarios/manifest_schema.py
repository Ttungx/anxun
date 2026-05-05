"""Pydantic schema for multi-edge demo scenario manifests.

A scenario manifest is a JSON file that tells the console backend how to
replay a scripted attack story across multiple edge agents and what
collaboration outcome to expect from the central-agent. The schema is
intentionally minimal at P0: every field that scenarios reference today is
declared, but nothing forces a manifest to wire up real pcap files yet —
the ``pcap_path`` field stays optional so we can ship pure metadata
skeletons until P4 lands the full traffic library.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

from pydantic import BaseModel, ConfigDict, Field, field_validator

DEFAULT_MANIFESTS_DIR = Path(__file__).resolve().parent / "manifests"

_REVIEW_DECISIONS = frozenset({"confirm", "correct", "request_more_context"})
_ACTION_TYPES = frozenset(
    {"increase_observation", "track_entity", "extend_window", "raise_priority"}
)


class ScenarioStep(BaseModel):
    """One sample replay step inside a scenario."""

    model_config = ConfigDict(extra="forbid")

    step_id: str = Field(..., min_length=1, max_length=128)
    edge_id: str = Field(..., min_length=1, max_length=128)
    sample: str = Field(..., min_length=1, max_length=512)
    pcap_path: str | None = Field(default=None, max_length=1024)
    expected_label: str = Field(..., min_length=1, max_length=128)
    expected_agent_effect: str = Field(..., min_length=1, max_length=512)
    delay_seconds: float = Field(default=0.0, ge=0.0, le=600.0)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("step_id", "edge_id", "sample", "expected_label", "expected_agent_effect")
    @classmethod
    def _strip(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be empty.")
        return cleaned

    @field_validator("pcap_path")
    @classmethod
    def _strip_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ScenarioExpectations(BaseModel):
    """Hard expectations a scenario run must satisfy."""

    model_config = ConfigDict(extra="forbid")

    min_case_count: int = Field(default=1, ge=0, le=100)
    min_cross_edge_signal_count: int = Field(default=0, ge=0, le=100)
    expected_review_decision: str | None = Field(default=None, max_length=64)
    expected_action_types: list[str] = Field(default_factory=list)
    requires_context_request: bool = False
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("expected_review_decision")
    @classmethod
    def _validate_decision(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if cleaned not in _REVIEW_DECISIONS:
            raise ValueError(
                f"expected_review_decision must be one of {sorted(_REVIEW_DECISIONS)}; got {cleaned!r}."
            )
        return cleaned

    @field_validator("expected_action_types")
    @classmethod
    def _validate_actions(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for item in value:
            if not isinstance(item, str):
                raise ValueError("expected_action_types entries must be strings.")
            stripped = item.strip()
            if not stripped:
                raise ValueError("expected_action_types entries must not be empty.")
            if stripped not in _ACTION_TYPES:
                raise ValueError(
                    f"expected_action_types entry {stripped!r} is not a known action_type "
                    f"({sorted(_ACTION_TYPES)})."
                )
            if stripped in seen:
                continue
            seen.add(stripped)
            cleaned.append(stripped)
        return cleaned


class ScenarioManifest(BaseModel):
    """Top-level manifest describing one scripted scenario."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default="scenario/v1", max_length=32)
    scenario_id: str = Field(..., min_length=1, max_length=128)
    title: str = Field(..., min_length=1, max_length=256)
    summary: str = Field(..., min_length=1, max_length=2000)
    goals: list[str] = Field(default_factory=list)
    target_edges: list[str] = Field(default_factory=list)
    steps: list[ScenarioStep] = Field(default_factory=list)
    expectations: ScenarioExpectations = Field(default_factory=ScenarioExpectations)
    tags: list[str] = Field(default_factory=list)

    @field_validator("scenario_id", "title", "summary")
    @classmethod
    def _strip(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be empty.")
        return cleaned

    @field_validator("goals", "tags")
    @classmethod
    def _strip_list(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for item in value:
            if not isinstance(item, str):
                raise ValueError("List entries must be strings.")
            stripped = item.strip()
            if not stripped:
                continue
            if stripped in seen:
                continue
            seen.add(stripped)
            cleaned.append(stripped)
        return cleaned

    @field_validator("target_edges")
    @classmethod
    def _validate_edges(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for item in value:
            if not isinstance(item, str):
                raise ValueError("target_edges entries must be strings.")
            stripped = item.strip()
            if not stripped:
                raise ValueError("target_edges entries must not be empty.")
            if stripped in seen:
                continue
            seen.add(stripped)
            cleaned.append(stripped)
        return cleaned

    @field_validator("steps")
    @classmethod
    def _validate_steps(cls, value: list[ScenarioStep]) -> list[ScenarioStep]:
        if not value:
            raise ValueError("A scenario manifest must declare at least one step.")
        seen_ids: set[str] = set()
        for step in value:
            if step.step_id in seen_ids:
                raise ValueError(f"Duplicate step_id {step.step_id!r} in scenario manifest.")
            seen_ids.add(step.step_id)
        return value


def iter_manifest_paths(directory: Path = DEFAULT_MANIFESTS_DIR) -> Iterable[Path]:
    """Yield every JSON manifest under ``directory`` in stable order."""
    if not directory.exists():
        return iter(())
    return sorted(p for p in directory.iterdir() if p.is_file() and p.suffix == ".json")


def load_manifest(path: Path) -> ScenarioManifest:
    """Load and validate a single manifest file."""
    raw: Any = json.loads(Path(path).read_text(encoding="utf-8"))
    return ScenarioManifest.model_validate(raw)


def load_all_manifests(
    directory: Path = DEFAULT_MANIFESTS_DIR,
) -> list[ScenarioManifest]:
    """Load every manifest in ``directory`` and validate them."""
    return [load_manifest(path) for path in iter_manifest_paths(directory)]
