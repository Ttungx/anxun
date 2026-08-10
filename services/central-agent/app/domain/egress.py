from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any

from ..security import validate_egress_structured_intel

DEFAULT_MAX_EGRESS_BYTES = 64 * 1024
DEFAULT_MAX_MESSAGE_BYTES = 16 * 1024
ALLOWED_EGRESS_FIELDS = frozenset(
    {"model", "temperature", "messages", "tools", "response_format"}
)
ALLOWED_MESSAGE_FIELDS = frozenset(
    {"role", "content", "name", "tool_calls", "tool_call_id"}
)
ALLOWED_MESSAGE_ROLES = frozenset({"system", "user", "assistant", "tool"})
EGRESS_POLICY_VERSION = "fnd02-egress-v1"


@dataclass(frozen=True)
class EgressPolicy:
    """Versioned deterministic External LLM egress policy.

    All External LLM requests must be validated by this policy before any
    network send. Rejection preserves ``EXTERNAL_LLM_EGRESS_REJECTED``.
    """

    version: str = EGRESS_POLICY_VERSION
    max_egress_bytes: int = DEFAULT_MAX_EGRESS_BYTES
    max_message_bytes: int = DEFAULT_MAX_MESSAGE_BYTES
    allowed_egress_fields: frozenset[str] = ALLOWED_EGRESS_FIELDS
    allowed_message_fields: frozenset[str] = ALLOWED_MESSAGE_FIELDS
    allowed_message_roles: frozenset[str] = ALLOWED_MESSAGE_ROLES

    def validate(self, payload: dict[str, Any]) -> None:
        if not isinstance(payload, dict):
            raise ValueError("External LLM request must be a JSON object.")

        unknown = set(payload) - self.allowed_egress_fields
        if unknown:
            raise ValueError(f"Unsupported external LLM egress fields: {sorted(unknown)}")

        messages = payload.get("messages")
        if not isinstance(messages, list) or not messages:
            raise ValueError("External LLM egress requires a non-empty messages list.")

        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if len(encoded) > self.max_egress_bytes:
            raise ValueError(
                f"External LLM egress exceeds {self.max_egress_bytes} bytes: {len(encoded)}."
            )

        for index, message in enumerate(messages):
            self._validate_message(index, message)

        tools = payload.get("tools")
        if tools is not None:
            self._validate_tools(tools)

    def _validate_message(self, index: int, message: Any) -> None:
        if not isinstance(message, dict):
            raise ValueError(f"messages[{index}] must be an object.")
        unknown_message_fields = set(message) - self.allowed_message_fields
        if unknown_message_fields:
            raise ValueError(
                f"Unsupported messages[{index}] fields: {sorted(unknown_message_fields)}"
            )

        role = message.get("role")
        if role not in self.allowed_message_roles:
            raise ValueError(f"messages[{index}].role is not allowed.")

        content = message.get("content")
        if content is not None and not isinstance(content, str):
            raise ValueError(f"messages[{index}].content must be a string or null.")
        if isinstance(content, str):
            content_bytes = len(content.encode("utf-8"))
            if content_bytes > self.max_message_bytes:
                raise ValueError(
                    f"messages[{index}].content exceeds {self.max_message_bytes} bytes: {content_bytes}."
                )
            # Non-JSON strings still go through a lightweight deny-list scan.
            self._validate_freeform_text(content, path=f"messages[{index}].content")
            try:
                parsed_content = json.loads(content)
            except json.JSONDecodeError:
                parsed_content = None
            if parsed_content is not None:
                validate_egress_structured_intel(
                    parsed_content,
                    path=f"messages[{index}].content",
                )

        tool_calls = message.get("tool_calls")
        if tool_calls is not None and not isinstance(tool_calls, list):
            raise ValueError(f"messages[{index}].tool_calls must be a list.")
        if isinstance(tool_calls, list):
            for tc_index, tool_call in enumerate(tool_calls):
                if not isinstance(tool_call, dict):
                    raise ValueError(f"messages[{index}].tool_calls[{tc_index}] must be an object.")
                function = tool_call.get("function")
                if function is not None and not isinstance(function, dict):
                    raise ValueError(
                        f"messages[{index}].tool_calls[{tc_index}].function must be an object."
                    )
                if isinstance(function, dict):
                    arguments = function.get("arguments")
                    if isinstance(arguments, str):
                        self._validate_freeform_text(
                            arguments,
                            path=f"messages[{index}].tool_calls[{tc_index}].function.arguments",
                        )
                        try:
                            parsed_args = json.loads(arguments)
                        except json.JSONDecodeError:
                            parsed_args = None
                        if parsed_args is not None:
                            validate_egress_structured_intel(
                                parsed_args,
                                path=f"messages[{index}].tool_calls[{tc_index}].function.arguments",
                            )

        tool_call_id = message.get("tool_call_id")
        if tool_call_id is not None and not isinstance(tool_call_id, str):
            raise ValueError(f"messages[{index}].tool_call_id must be a string.")

    def _validate_tools(self, tools: Any) -> None:
        if not isinstance(tools, list):
            raise ValueError("tools must be a list when provided.")
        for index, tool in enumerate(tools):
            if not isinstance(tool, dict):
                raise ValueError(f"tools[{index}] must be an object.")
            # Tool schemas are structured; scan for denied raw fields.
            validate_egress_structured_intel(tool, path=f"tools[{index}]")

    def _validate_freeform_text(self, text: str, *, path: str) -> None:
        lowered = text.lower()
        denied_tokens = (
            "pcapbase64",
            "payloadhex",
            "rawpayload",
            "packethex",
            "api_key",
            "authorization: bearer",
        )
        for token in denied_tokens:
            if token in lowered:
                raise ValueError(f"Field `{path}` contains denied content token `{token}`.")


_POLICY: EgressPolicy | None = None


def get_egress_policy(
    *,
    max_egress_bytes: int | None = None,
    max_message_bytes: int | None = None,
) -> EgressPolicy:
    global _POLICY
    if max_egress_bytes is not None or max_message_bytes is not None:
        return EgressPolicy(
            max_egress_bytes=max(
                int(
                    max_egress_bytes
                    if max_egress_bytes is not None
                    else os.getenv("EXTERNAL_LLM_MAX_EGRESS_BYTES", DEFAULT_MAX_EGRESS_BYTES)
                ),
                1,
            ),
            max_message_bytes=max(
                int(
                    max_message_bytes
                    if max_message_bytes is not None
                    else os.getenv("EXTERNAL_LLM_MAX_MESSAGE_BYTES", DEFAULT_MAX_MESSAGE_BYTES)
                ),
                1,
            ),
        )
    if _POLICY is None:
        _POLICY = EgressPolicy(
            max_egress_bytes=max(
                int(os.getenv("EXTERNAL_LLM_MAX_EGRESS_BYTES", DEFAULT_MAX_EGRESS_BYTES)),
                1,
            ),
            max_message_bytes=max(
                int(os.getenv("EXTERNAL_LLM_MAX_MESSAGE_BYTES", DEFAULT_MAX_MESSAGE_BYTES)),
                1,
            ),
        )
    return _POLICY
