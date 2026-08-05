from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any

import httpx
from fastapi import HTTPException

from .security import validate_egress_structured_intel


DEFAULT_MAX_EGRESS_BYTES = 64 * 1024
DEFAULT_MAX_MESSAGE_BYTES = 16 * 1024
ALLOWED_EGRESS_FIELDS = frozenset(
    {"model", "temperature", "messages", "tools", "response_format"}
)
ALLOWED_MESSAGE_FIELDS = frozenset(
    {"role", "content", "name", "tool_calls", "tool_call_id"}
)
ALLOWED_MESSAGE_ROLES = frozenset({"system", "user", "assistant", "tool"})

@dataclass
class ToolCallFunction:
    name: str
    arguments: str


@dataclass
class ToolCall:
    id: str
    type: str
    function: ToolCallFunction


@dataclass
class ChatResult:
    content: str | None
    tool_calls: list[ToolCall] | None
    model: str
    provider_response_id: str | None
    # Full assistant message dict (incl. role), so the Runner can replay it
    # verbatim into the next request's message list.
    raw_message: dict[str, Any]


class ExternalLLMClient:
    def __init__(
        self,
        *,
        max_egress_bytes: int | None = None,
        max_message_bytes: int | None = None,
    ) -> None:
        self.base_url = os.getenv("EXTERNAL_LLM_BASE_URL", "").strip()
        self.api_key = os.getenv("EXTERNAL_LLM_API_KEY", "").strip()
        self.model = os.getenv("EXTERNAL_LLM_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"
        self.timeout_seconds = float(os.getenv("EXTERNAL_LLM_TIMEOUT_SECONDS", "45"))
        self.max_egress_bytes = max(
            int(
                max_egress_bytes
                if max_egress_bytes is not None
                else os.getenv("EXTERNAL_LLM_MAX_EGRESS_BYTES", DEFAULT_MAX_EGRESS_BYTES)
            ),
            1,
        )
        self.max_message_bytes = max(
            int(
                max_message_bytes
                if max_message_bytes is not None
                else os.getenv("EXTERNAL_LLM_MAX_MESSAGE_BYTES", DEFAULT_MAX_MESSAGE_BYTES)
            ),
            1,
        )

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.api_key)

    async def analyze(
        self,
        scope: str,
        question: str,
        intel_bundle: dict[str, Any],
    ) -> dict[str, Any]:
        if not self.configured:
            raise HTTPException(
                status_code=503,
                detail={
                    "error_code": "EXTERNAL_LLM_NOT_CONFIGURED",
                    "message": "Set EXTERNAL_LLM_BASE_URL and EXTERNAL_LLM_API_KEY before calling analysis endpoints.",
                },
            )

        system_prompt = (
            "You are the Tanwei central analyst. "
            "You receive only structured security intelligence from multiple edge deployments. "
            "Never assume access to raw packet payloads. "
            "Return strict JSON with keys: summary, findings, recommended_actions, confidence_notes."
        )
        user_prompt = json.dumps(
            {
                "scope": scope,
                "question": question,
                "intel_bundle": intel_bundle,
            },
            ensure_ascii=False,
        )

        payload = {
            "model": self.model,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }

        data = await self._post(self._chat_completions_url(), payload)

        content = self._extract_content(data)
        parsed_content = self._parse_content(content)
        return {
            "provider_response_id": data.get("id"),
            "model": data.get("model", self.model),
            "analysis": parsed_content,
        }

    async def chat(
        self,
        *,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.1,
    ) -> ChatResult:
        """Function-calling chat. Drives the agent loop via native tool_calls.

        Unlike `analyze` (single-shot JSON, kept as the degraded fallback), this
        returns a structured ChatResult carrying either assistant content or
        tool_calls for the Runner to dispatch.
        """
        if not self.configured:
            raise HTTPException(
                status_code=503,
                detail={
                    "error_code": "EXTERNAL_LLM_NOT_CONFIGURED",
                    "message": "Set EXTERNAL_LLM_BASE_URL and EXTERNAL_LLM_API_KEY.",
                },
            )
        payload: dict[str, Any] = {
            "model": self.model,
            "temperature": temperature,
            "messages": messages,
        }
        if tools:
            payload["tools"] = tools
        data = await self._post(self._chat_completions_url(), payload)

        choices = data.get("choices") or []
        message = choices[0].get("message") if choices else None
        msg = message if isinstance(message, dict) else {}

        tool_calls = None
        raw_tcs = msg.get("tool_calls")
        if isinstance(raw_tcs, list) and raw_tcs:
            tool_calls = [
                ToolCall(
                    id=tc.get("id", "") if isinstance(tc, dict) else "",
                    type=tc.get("type", "function") if isinstance(tc, dict) else "function",
                    function=ToolCallFunction(
                        name=(tc.get("function", {}).get("name", "")
                              if isinstance(tc, dict) and isinstance(tc.get("function"), dict) else ""),
                        arguments=(tc.get("function", {}).get("arguments", "{}")
                                   if isinstance(tc, dict) and isinstance(tc.get("function"), dict) else "{}"),
                    ),
                )
                for tc in raw_tcs
                if isinstance(tc, dict)
            ]

        content = msg.get("content")
        if isinstance(content, list):
            content = "".join(
                part.get("text", "") for part in content if isinstance(part, dict)
            ).strip()
        elif content is not None:
            content = str(content)

        return ChatResult(
            content=content,
            tool_calls=tool_calls,
            model=data.get("model", self.model),
            provider_response_id=data.get("id"),
            raw_message=msg,
        )

    async def _post(self, url: str, payload: dict[str, Any]) -> dict[str, Any]:
        """POST a chat-completions payload and return the parsed JSON body.

        Centralizes the HTTP + error-mapping so both `analyze` and `chat` share
        one path. Raises HTTPException(503) on transport / HTTP-status errors.
        """
        try:
            validate_llm_egress_payload(
                payload,
                max_egress_bytes=self.max_egress_bytes,
                max_message_bytes=self.max_message_bytes,
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=413,
                detail={
                    "error_code": "EXTERNAL_LLM_EGRESS_REJECTED",
                    "message": str(exc),
                },
            ) from exc

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.post(url, json=payload, headers=headers)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPStatusError as exc:
            raise HTTPException(
                status_code=503,
                detail={
                    "error_code": "EXTERNAL_LLM_UNAVAILABLE",
                    "message": f"External LLM returned HTTP {exc.response.status_code}.",
                },
            ) from exc
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=503,
                detail={
                    "error_code": "EXTERNAL_LLM_UNAVAILABLE",
                    "message": f"External LLM request failed: {exc}",
                },
            ) from exc

    def _chat_completions_url(self) -> str:
        trimmed = self.base_url.rstrip("/")
        if trimmed.endswith("/chat/completions"):
            return trimmed
        if trimmed.endswith("/completions"):
            return trimmed
        return f"{trimmed}/chat/completions"

    def _extract_content(self, data: dict[str, Any]) -> str:
        choices = data.get("choices") or []
        if not choices:
            raise HTTPException(
                status_code=503,
                detail={
                    "error_code": "EXTERNAL_LLM_INVALID_RESPONSE",
                    "message": "External LLM response did not contain choices.",
                },
            )

        message = choices[0].get("message") or {}
        content = message.get("content", "")
        if isinstance(content, list):
            return "".join(
                part.get("text", "")
                for part in content
                if isinstance(part, dict)
            ).strip()
        return str(content).strip()

    def _parse_content(self, content: str) -> dict[str, Any]:
        content = self._strip_json_fence(content)
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError:
            parsed = {
                "summary": content,
                "findings": [],
                "recommended_actions": [],
                "confidence_notes": "The external model did not return valid JSON; raw_text contains the original answer.",
            }

        if not isinstance(parsed, dict):
            return {
                "summary": str(parsed),
                "findings": [],
                "recommended_actions": [],
                "confidence_notes": "The external model returned non-object JSON.",
            }

        return {
            "summary": parsed.get("summary", ""),
            "findings": parsed.get("findings", []),
            "recommended_actions": parsed.get("recommended_actions", []),
            "confidence_notes": parsed.get("confidence_notes", ""),
        }

    def _strip_json_fence(self, content: str) -> str:
        stripped = content.strip()
        if not stripped.startswith("```"):
            return stripped

        lines = stripped.splitlines()
        if len(lines) >= 3 and lines[0].strip().lower() in {"```", "```json"} and lines[-1].strip() == "```":
            return "\n".join(lines[1:-1]).strip()
        return stripped


def validate_llm_egress_payload(
    payload: dict[str, Any],
    *,
    max_egress_bytes: int = DEFAULT_MAX_EGRESS_BYTES,
    max_message_bytes: int = DEFAULT_MAX_MESSAGE_BYTES,
) -> None:
    """Enforce the explicit, structured external-LLM egress contract."""
    if not isinstance(payload, dict):
        raise ValueError("External LLM request must be a JSON object.")

    unknown = set(payload) - ALLOWED_EGRESS_FIELDS
    if unknown:
        raise ValueError(f"Unsupported external LLM egress fields: {sorted(unknown)}")

    messages = payload.get("messages")
    if not isinstance(messages, list) or not messages:
        raise ValueError("External LLM egress requires a non-empty messages list.")

    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(encoded) > max_egress_bytes:
        raise ValueError(
            f"External LLM egress exceeds {max_egress_bytes} bytes: {len(encoded)}."
        )

    for index, message in enumerate(messages):
        if not isinstance(message, dict):
            raise ValueError(f"messages[{index}] must be an object.")
        unknown_message_fields = set(message) - ALLOWED_MESSAGE_FIELDS
        if unknown_message_fields:
            raise ValueError(
                f"Unsupported messages[{index}] fields: {sorted(unknown_message_fields)}"
            )

        role = message.get("role")
        if role not in ALLOWED_MESSAGE_ROLES:
            raise ValueError(f"messages[{index}].role is not allowed.")

        content = message.get("content")
        if content is not None and not isinstance(content, str):
            raise ValueError(f"messages[{index}].content must be a string or null.")
        if isinstance(content, str):
            content_bytes = len(content.encode("utf-8"))
            if content_bytes > max_message_bytes:
                raise ValueError(
                    f"messages[{index}].content exceeds {max_message_bytes} bytes: {content_bytes}."
                )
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

        tool_call_id = message.get("tool_call_id")
        if tool_call_id is not None and not isinstance(tool_call_id, str):
            raise ValueError(f"messages[{index}].tool_call_id must be a string.")
