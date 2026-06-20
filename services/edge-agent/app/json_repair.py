"""探微 (Tanwei) - LLM output JSON repair / extraction.

Small-LLM (qwen3.5-0.8b) classification outputs are frequently:
  * wrapped in markdown fences (```json ... ```),
  * surrounded by explanatory prose,
  * truncated mid-object because of a tight ``max_tokens`` budget.

This module exposes :func:`extract_json_object`, a multi-layer tolerance
strategy that returns the most likely valid JSON object string it can
recover, or ``None`` when nothing parseable is present.  It is deliberately
self-contained (stdlib only) so it can run inside the edge-agent runtime
without new dependencies.

The layered attempts, cheapest first:
  1. ``json.loads(text.strip())``         — fast path, ~90% of real outputs
  2. strip markdown fences, retry         — covers ```json``` wrapping
  3. substring between first '{' and last '}' — covers prose-wrapped JSON
  4. truncation repair + retry            — covers max_tokens cut-offs
"""

from __future__ import annotations

import json

__all__ = [
    "extract_json_object",
    "try_loads",
    "strip_markdown_fence",
    "extract_brace_span",
    "repair_truncated",
]


def try_loads(text: str) -> str | None:
    """Return ``text`` if it parses as JSON, else ``None``."""
    try:
        json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None
    return text


def strip_markdown_fence(text: str) -> str:
    stripped = text.strip()
    if not stripped.startswith("```"):
        return stripped
    lines = stripped.splitlines()
    if len(lines) >= 3 and lines[-1].strip() == "```":
        # drop the opening fence line and the closing fence line
        return "\n".join(lines[1:-1]).strip()
    return stripped


def extract_brace_span(text: str) -> str | None:
    """Return the substring from the first '{' to the last '}', or None."""
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    return text[start : end + 1]


def _scan_structure(text: str) -> dict | None:
    """Walk ``text`` once, tracking string context, structural depth, and the
    position immediately after the last *complete value* at each depth.

    A value is only treated as complete once it is *confirmed* by a following
    structural terminator (``,`` ``}`` ``]``) or end-of-input — this prevents
    object *keys* (strings followed by ``:``) from being mistaken for values.

    Returns a dict with:
      - ``depth_obj`` / ``depth_arr``: unclosed counts at end of input,
      - ``in_string``: whether we ended inside a string literal,
      - ``value_end``: index right after the last confirmed complete value
        (object scope); the safe truncation point,
      - ``early_balanced``: True if the top object already closed.
    Returns ``None`` when no '{' is present.
    """
    start = text.find("{")
    if start == -1:
        return None

    candidate = text[start:]
    in_string = False
    escape = False
    depth_obj = 0
    depth_arr = 0
    value_end = -1            # index after the last confirmed complete value
    token_end = -1            # index after the most recently closed token
    scalar_start = -1         # start index of an in-progress unquoted scalar

    i = 0
    n = len(candidate)
    while i < n:
        ch = candidate[i]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
                token_end = i + 1
        else:
            if ch == '"':
                in_string = True
                scalar_start = -1
            elif ch == "{":
                depth_obj += 1
                scalar_start = -1
                token_end = -1  # entering a nested structure; no scalar yet
            elif ch == "}":
                depth_obj -= 1
                scalar_start = -1
                if depth_obj == 0:
                    return {
                        "early_balanced": True,
                        "depth_obj": 0,
                        "depth_arr": depth_arr,
                        "in_string": False,
                        "value_end": i + 1,
                        "candidate": candidate,
                    }
                # a nested object just closed → it is a complete value
                token_end = i + 1
                value_end = i + 1
            elif ch == "[":
                depth_arr += 1
                scalar_start = -1
                token_end = -1
            elif ch == "]":
                depth_arr -= 1
                scalar_start = -1
                token_end = i + 1
                if depth_obj >= 1:
                    value_end = i + 1
            elif ch == ",":
                # comma confirms the preceding token (value) is complete
                if scalar_start != -1:
                    token_end = i
                    scalar_start = -1
                if token_end > value_end and depth_obj >= 1:
                    value_end = token_end
                token_end = -1
            elif ch == ":":
                # ':' means the preceding string was a key, NOT a value.
                # Do not promote token_end to value_end here.
                scalar_start = -1
                token_end = -1
            elif ch in " \t\r\n":
                if scalar_start != -1:
                    token_end = i
                    scalar_start = -1
            else:
                if scalar_start == -1:
                    scalar_start = i
        i += 1

    # end of input: confirm any trailing scalar as a complete value
    if scalar_start != -1:
        token_end = n
    if token_end > value_end and depth_obj >= 1:
        value_end = token_end

    return {
        "early_balanced": False,
        "depth_obj": depth_obj,
        "depth_arr": depth_arr,
        "in_string": in_string,
        "value_end": value_end,
        "candidate": candidate,
    }


def repair_truncated(text: str) -> str | None:
    """Best-effort repair of a JSON object truncated by a token budget.

    Cuts at the last *complete value* and appends the missing closing
    brackets so the result parses.  Returns a parseable string or ``None``.
    """
    state = _scan_structure(text)
    if state is None:
        return None
    if state["early_balanced"]:
        return None  # nothing to repair

    depth_obj = state["depth_obj"]
    depth_arr = state["depth_arr"]
    if depth_obj < 1:
        return None

    candidate = state["candidate"]
    cut = state["value_end"]

    if cut <= 0:
        # no complete value at all (e.g. only an opening brace) — cannot
        # produce a meaningful object.
        return None

    repaired = candidate[:cut].rstrip()
    if repaired.endswith(","):
        repaired = repaired[:-1].rstrip()

    suffix = "]" * depth_arr + "}" * depth_obj
    candidate_final = repaired + suffix

    if try_loads(candidate_final) is not None:
        return candidate_final
    return None


def _last_separator_index(candidate: str) -> int:
    """Find the index just after the last structural ',' or ':' outside of a
    string. Falls back to 0 (no useful cut point)."""
    in_string = False
    escape = False
    last = 0
    for i, ch in enumerate(candidate):
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
        else:
            if ch == '"':
                in_string = True
            elif ch in ",:":
                last = i + 1
    return last


def extract_json_object(text: str) -> str | None:
    """Recover a valid JSON object string from an LLM output.

    Returns a string that ``json.loads`` accepts, or ``None`` when the input
    contains no recoverable JSON object.

    Layers applied (cheapest first):
      1. direct parse of the stripped text,
      2. markdown-fence stripping + parse,
      3. brace-span extraction + parse,
      4. truncation repair for token-budget cut-offs.
    """
    if not text or not text.strip():
        return None

    # Layer 1: fast path
    if (result := try_loads(text.strip())) is not None:
        return result

    # Layer 2: markdown fence
    unfenced = strip_markdown_fence(text)
    if unfenced != text.strip():
        if (result := try_loads(unfenced)) is not None:
            return result

    # Layer 3: prose-wrapped — extract brace span
    span = extract_brace_span(unfenced)
    if span is not None:
        if (result := try_loads(span)) is not None:
            return result

    # Layer 4: truncation repair. Operates on the brace span if we have one,
    # otherwise the unfenced text (it must still start with '{').
    repair_source = span if span is not None else unfenced
    if (repaired := repair_truncated(repair_source)) is not None:
        return repaired

    return None
