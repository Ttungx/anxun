"""MS-06 default-off shadow investigation eval.

Reuses JIT Context + frozen Case Eval. Never writes. Never replaces
the production runner payload.
"""

from __future__ import annotations

import os
from typing import Any, Final

from ..case_eval import CaseEvalFixture, score_mechanics
from ..context_jit import compile_jit_context_frame

SHADOW_ENABLED_DEFAULT: Final = "false"
INLINE_FIXTURE_ID: Final = "wp0-shadow-inline"


def shadow_agentic_enabled() -> bool:
    return os.getenv("CENTRAL_AGENTIC_SHADOW_ENABLED", SHADOW_ENABLED_DEFAULT).strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def shadow_eval_run(
    store: Any,
    case_id: str | None,
    *,
    intent: str,
    trace: list[dict[str, Any]],
    terminal_category: str,
    allowed_tools: list[str] | set[str] | frozenset[str],
) -> dict[str, Any] | None:
    """Compile a JIT frame and score the real run. Returns None when disabled."""
    if not shadow_agentic_enabled() or not case_id:
        return None
    try:
        _bundle, frame = compile_jit_context_frame(store, case_id, intent=intent)
    except (ValueError, TypeError, AttributeError, KeyError):
        return None
    fixture = CaseEvalFixture(
        fixture_id=INLINE_FIXTURE_ID,
        description="ephemeral shadow eval over current runner",
        case_view={},
        expected_refs=["case", "current_event"],
        expected_allowed_tools=list(allowed_tools),
        expected_terminal_category=terminal_category,
    )
    report = score_mechanics(
        fixture=fixture,
        frame=frame,
        trace=trace,
        terminal_category=terminal_category,
        degraded=terminal_category == "degraded",
    )
    return {
        "shadow": True,
        "frame_compiler_version": frame.compiler_version,
        "frame_hash": frame.compiler_hash,
        "mechanics": report.to_dict(),
        "terminal_category": terminal_category,
    }
