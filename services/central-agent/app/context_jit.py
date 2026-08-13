"""MS-05 JIT Context expansion over the existing CaseView compiler.

Does not own retrieval or sanitization. Does not write to the store.
Production runner prompts stay on CaseViewBundle.
"""

from __future__ import annotations

from typing import Any, Final

from .case_view import CASE_VIEW_TIMELINE_LIMIT, build_case_view_bundle
from .context_compiler import compile_context_frame_from_bundle
from .context_schema import ContextFrame
from .memory_schema import CaseViewBundle

JIT_COMPILER_VERSION: Final = "context-compiler/jit-v1"


def compile_jit_context_frame(
    store: Any,
    case_id: str,
    *,
    intent: str = "adjudicate",
    objective: str = "jit-context-expand",
    timeline_limit: int | None = None,
    exclude_event_id: str | None = None,
) -> tuple[CaseViewBundle, ContextFrame]:
    """Expand the current case view along the timeline axis and seal a JIT frame.

    Reuses ``build_case_view_bundle`` so the projection remains reconstructible
    from the same store. Never writes and never calls FetchEdgeContext.
    """
    requested = CASE_VIEW_TIMELINE_LIMIT if timeline_limit is None else timeline_limit
    bundle = build_case_view_bundle(
        store,
        case_id,
        timeline_limit=requested,
        exclude_event_id=exclude_event_id,
    )
    frame = compile_context_frame_from_bundle(
        bundle,
        intent=intent,
        objective=objective,
    )
    frame.compiler_version = JIT_COMPILER_VERSION
    frame.budget["compiler_version"] = JIT_COMPILER_VERSION
    frame.budget["expand_axis"] = "timeline"
    frame.budget["requested_timeline_limit"] = requested
    frame.budget["filled_timeline_count"] = len(bundle.recent_timeline or [])
    return bundle, frame.seal()
