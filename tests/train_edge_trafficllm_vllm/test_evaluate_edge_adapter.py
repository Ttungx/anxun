# pyright: reportMissingImports=false

from __future__ import annotations

from importlib import import_module
import json
from pathlib import Path
import sys


REPO_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE = REPO_ROOT / "training/train/edge_trafficllm_vllm"
EDGE_AGENT_DIR = REPO_ROOT / "services" / "edge-agent"
EDGE_AGENT_APP_DIR = EDGE_AGENT_DIR / "app"
for path in (REPO_ROOT, WORKSPACE, EDGE_AGENT_DIR, EDGE_AGENT_APP_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))


def _reload_module():
    sys.modules.pop("scripts.evaluate_edge_adapter", None)
    return import_module("scripts.evaluate_edge_adapter")


def _write_eval_file(tmp_path: Path, rows: list[dict]) -> Path:
    eval_file = tmp_path / "eval.jsonl"
    eval_file.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
        encoding="utf-8",
    )
    return eval_file


def test_main_uses_runtime_contract_prompt_and_runtime_client(tmp_path: Path, monkeypatch):
    module = _reload_module()
    monkeypatch.setenv("MAX_TOKEN_LENGTH", "777")
    monkeypatch.setenv("CLASSIFICATION_API_KEY", "runtime-secret")
    eval_file = _write_eval_file(
        tmp_path,
        [
            {
                "instruction": "ignore me",
                "input": "ignore me too",
                "flow_text": "<pck>deadbeef",
                "five_tuple": {
                    "src_ip": "10.0.0.1",
                    "dst_ip": "10.0.0.2",
                    "src_port": 1111,
                    "dst_port": 445,
                    "protocol": "TCP",
                },
                "output": json.dumps({"label": "Malware"}),
            }
        ],
    )
    report_file = tmp_path / "report.json"
    calls: dict[str, object] = {}

    class RawHttpxClient:
        def __init__(self, *args, **kwargs):
            raise AssertionError("raw httpx client path should not be used")

    class FakeTokenizer:
        def __init__(self, max_token_length):
            calls["tokenizer_init"] = max_token_length

        def tokenize_flow(self, flow_text, five_tuple):
            calls["tokenize_flow"] = (flow_text, five_tuple)
            return "runtime-contract-prompt", 42, False

        def parse_llm_response(self, response):
            calls["parse_input"] = response
            return {
                "final_label": "Malware",
                "parse_status": "ok",
                "guardrail_candidate": False,
                "llm_raw_label": "Malware",
                "llm_confidence": 0.98,
                "final_reason": "matched runtime contract",
                "evidence_signals": ["dst_port_445"],
            }

    class FakeModelClient:
        def __init__(self, *, base_url, model_name, api_key=None, timeout_seconds=30.0, http_client=None):
            calls["client_init"] = {
                "base_url": base_url,
                "model_name": model_name,
                "api_key": api_key,
                "timeout_seconds": timeout_seconds,
                "http_client": http_client,
            }

        async def classify(self, *, system_prompt, user_prompt, adapter_name, max_tokens):
            calls["classify"] = {
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "adapter_name": adapter_name,
                "max_tokens": max_tokens,
            }
            return '{"label":"Malware","confidence":0.98,"rationale":"ok","evidence_signals":["dst_port_445"]}'

    class FakeGuardrailPolicy:
        @classmethod
        def from_env(cls):
            calls["guardrail_policy_from_env"] = True
            return cls()

    def fake_apply_guardrails(*, flow, classification, svm_confidence=None, policy=None):
        raise AssertionError("guardrails should not run when no guardrail metadata is present")

    monkeypatch.setattr(module.httpx, "Client", RawHttpxClient)
    monkeypatch.setattr(module, "TrafficTokenizer", FakeTokenizer, raising=False)
    monkeypatch.setattr(module, "OpenAICompatibleModelClient", FakeModelClient, raising=False)
    monkeypatch.setattr(module, "GuardrailPolicy", FakeGuardrailPolicy, raising=False)
    monkeypatch.setattr(module, "apply_guardrails", fake_apply_guardrails, raising=False)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "evaluate_edge_adapter.py",
            "--eval-file",
            str(eval_file),
            "--base-url",
            "http://127.0.0.1:8090",
            "--model",
            "edge-traffic-v1",
            "--report-file",
            str(report_file),
        ],
    )

    module.main()

    report = json.loads(report_file.read_text(encoding="utf-8"))
    assert report["model"] == "edge-traffic-v1"
    assert report["total"] == 1
    assert report["accuracy"] == 1.0
    assert report["macro_f1"] == 1.0
    assert report["contract_ok_rate"] == 1.0
    assert report["parse_status_counts"] == {"ok": 1}
    assert report["prompt_mode_counts"] == {"runtime_contract": 1}
    assert report["guardrail_adjusted_count"] == 0
    assert calls["guardrail_policy_from_env"] is True
    assert calls["tokenizer_init"] == 777
    assert calls["tokenize_flow"] == (
        "<pck>deadbeef",
        {
            "src_ip": "10.0.0.1",
            "dst_ip": "10.0.0.2",
            "src_port": 1111,
            "dst_port": 445,
            "protocol": "TCP",
        },
    )
    assert calls["classify"]["adapter_name"] == "edge-traffic-v1"
    assert calls["classify"]["user_prompt"] == "runtime-contract-prompt"
    assert calls["classify"]["max_tokens"] == 96
    assert calls["classify"]["system_prompt"]
    assert calls["client_init"]["api_key"] == "runtime-secret"
    assert calls["parse_input"] == '{"label":"Malware","confidence":0.98,"rationale":"ok","evidence_signals":["dst_port_445"]}'


def test_main_falls_back_to_training_prompt_and_applies_guardrails(tmp_path: Path, monkeypatch):
    module = _reload_module()
    eval_file = _write_eval_file(
        tmp_path,
        [
            {
                "instruction": "Classify the traffic",
                "input": "Flow summary A",
                "guardrail_flow": {
                    "five_tuple": {"dst_port": 80},
                    "flow_metadata": {"packet_count": 8},
                },
                "svm_confidence": 0.95,
                "output": json.dumps({"label": "Suspicious"}),
            },
            {
                "instruction": "Classify the traffic",
                "input": "Flow summary B",
                "output": json.dumps({"label": "Malware"}),
            },
        ],
    )
    report_file = tmp_path / "report.json"
    calls: dict[str, object] = {"user_prompts": [], "guardrail_calls": []}

    class RawHttpxClient:
        def __init__(self, *args, **kwargs):
            raise AssertionError("raw httpx client path should not be used")

    class FakeTokenizer:
        def __init__(self, max_token_length):
            calls["tokenizer_init"] = max_token_length

        def tokenize_flow(self, flow_text, five_tuple):
            raise AssertionError("training-record fallback should not call tokenize_flow")

        def parse_llm_response(self, response):
            if response == "needs-guardrail":
                return {
                    "final_label": "Normal",
                    "parse_status": "ok",
                    "guardrail_candidate": True,
                    "llm_raw_label": "Normal",
                    "llm_confidence": 0.25,
                    "final_reason": "low confidence normal",
                    "evidence_signals": ["port_scan"],
                }
            if response == "invalid-label":
                return {
                    "final_label": "Suspicious",
                    "parse_status": "invalid_label",
                    "guardrail_candidate": True,
                    "llm_raw_label": "Suspicious",
                    "llm_confidence": None,
                    "final_reason": "LLM returned an invalid label",
                    "evidence_signals": [],
                }
            raise AssertionError(f"unexpected response: {response}")

    class FakeModelClient:
        def __init__(self, *, base_url, model_name, api_key=None, timeout_seconds=30.0, http_client=None):
            calls["client_init"] = {
                "base_url": base_url,
                "model_name": model_name,
            }
            self._responses = iter(["needs-guardrail", "invalid-label"])

        async def classify(self, *, system_prompt, user_prompt, adapter_name, max_tokens):
            calls["user_prompts"].append(user_prompt)
            calls.setdefault("max_tokens", []).append(max_tokens)
            return next(self._responses)

    class FakeGuardrailPolicy:
        @classmethod
        def from_env(cls):
            calls["guardrail_policy_from_env"] = True
            return cls()

    def fake_apply_guardrails(*, flow, classification, svm_confidence=None, policy=None):
        calls["guardrail_calls"].append(
            {
                "flow": flow,
                "classification": classification,
                "svm_confidence": svm_confidence,
                "policy_type": type(policy).__name__ if policy is not None else None,
            }
        )
        adjusted = dict(classification)
        adjusted["final_label"] = "Suspicious"
        adjusted["guardrail_adjusted"] = True
        adjusted["final_reason"] = "overruled_by_guardrail: port_scan_pattern"
        return adjusted

    monkeypatch.setattr(module.httpx, "Client", RawHttpxClient)
    monkeypatch.setattr(module, "TrafficTokenizer", FakeTokenizer, raising=False)
    monkeypatch.setattr(module, "OpenAICompatibleModelClient", FakeModelClient, raising=False)
    monkeypatch.setattr(module, "GuardrailPolicy", FakeGuardrailPolicy, raising=False)
    monkeypatch.setattr(module, "apply_guardrails", fake_apply_guardrails, raising=False)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "evaluate_edge_adapter.py",
            "--eval-file",
            str(eval_file),
            "--base-url",
            "http://127.0.0.1:8090",
            "--model",
            "edge-traffic-v1",
            "--report-file",
            str(report_file),
        ],
    )

    module.main()

    report = json.loads(report_file.read_text(encoding="utf-8"))
    assert report["model"] == "edge-traffic-v1"
    assert report["total"] == 2
    assert report["accuracy"] == 0.5
    assert report["contract_ok_rate"] == 0.5
    assert report["parse_status_counts"] == {"ok": 1, "invalid_label": 1}
    assert report["prompt_mode_counts"] == {"training_record": 2}
    assert report["guardrail_adjusted_count"] == 1
    assert calls["tokenizer_init"] == 690
    assert calls["guardrail_policy_from_env"] is True
    assert calls["max_tokens"] == [96, 96]
    assert calls["user_prompts"] == [
        "Classify the traffic\n\nContext:\nFlow summary A",
        "Classify the traffic\n\nContext:\nFlow summary B",
    ]
    assert calls["guardrail_calls"] == [
        {
            "flow": {
                "five_tuple": {"dst_port": 80},
                "flow_metadata": {"packet_count": 8},
            },
            "classification": {
                "final_label": "Normal",
                "parse_status": "ok",
                "guardrail_candidate": True,
                "llm_raw_label": "Normal",
                "llm_confidence": 0.25,
                "final_reason": "low confidence normal",
                "evidence_signals": ["port_scan"],
            },
            "svm_confidence": 0.95,
            "policy_type": "FakeGuardrailPolicy",
        }
    ]


def test_main_uses_flow_metadata_when_guardrail_flow_is_missing(tmp_path: Path, monkeypatch):
    module = _reload_module()
    eval_file = _write_eval_file(
        tmp_path,
        [
            {
                "instruction": "Classify the traffic",
                "input": "Flow summary C",
                "flow": {
                    "five_tuple": {"dst_port": 443},
                    "flow_metadata": {"packet_count": 5},
                },
                "svm_confidence": 0.91,
                "output": json.dumps({"label": "Suspicious"}),
            }
        ],
    )
    report_file = tmp_path / "report.json"
    calls: dict[str, object] = {"guardrail_calls": []}

    class RawHttpxClient:
        def __init__(self, *args, **kwargs):
            raise AssertionError("raw httpx client path should not be used")

    class FakeTokenizer:
        def __init__(self, max_token_length):
            calls["tokenizer_init"] = max_token_length

        def tokenize_flow(self, flow_text, five_tuple):
            raise AssertionError("training-record fallback should not call tokenize_flow")

        def parse_llm_response(self, response):
            assert response == "needs-flow-fallback-guardrail"
            return {
                "final_label": "Normal",
                "parse_status": "ok",
                "guardrail_candidate": True,
                "llm_raw_label": "Normal",
                "llm_confidence": 0.4,
                "final_reason": "guardrail me",
                "evidence_signals": [],
            }

    class FakeModelClient:
        def __init__(self, *, base_url, model_name, api_key=None, timeout_seconds=30.0, http_client=None):
            calls["client_init"] = {
                "base_url": base_url,
                "model_name": model_name,
            }

        async def classify(self, *, system_prompt, user_prompt, adapter_name, max_tokens):
            calls["user_prompt"] = user_prompt
            return "needs-flow-fallback-guardrail"

    class FakeGuardrailPolicy:
        @classmethod
        def from_env(cls):
            calls["guardrail_policy_from_env"] = True
            return cls()

    def fake_apply_guardrails(*, flow, classification, svm_confidence=None, policy=None):
        calls["guardrail_calls"].append(
            {
                "flow": flow,
                "classification": classification,
                "svm_confidence": svm_confidence,
                "policy_type": type(policy).__name__ if policy is not None else None,
            }
        )
        adjusted = dict(classification)
        adjusted["final_label"] = "Suspicious"
        adjusted["guardrail_adjusted"] = True
        adjusted["final_reason"] = "overruled_by_guardrail: svm_llm_conflict"
        return adjusted

    monkeypatch.setattr(module.httpx, "Client", RawHttpxClient)
    monkeypatch.setattr(module, "TrafficTokenizer", FakeTokenizer, raising=False)
    monkeypatch.setattr(module, "OpenAICompatibleModelClient", FakeModelClient, raising=False)
    monkeypatch.setattr(module, "GuardrailPolicy", FakeGuardrailPolicy, raising=False)
    monkeypatch.setattr(module, "apply_guardrails", fake_apply_guardrails, raising=False)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "evaluate_edge_adapter.py",
            "--eval-file",
            str(eval_file),
            "--base-url",
            "http://127.0.0.1:8090",
            "--model",
            "edge-traffic-v1",
            "--report-file",
            str(report_file),
        ],
    )

    module.main()

    report = json.loads(report_file.read_text(encoding="utf-8"))
    assert report["total"] == 1
    assert report["accuracy"] == 1.0
    assert report["contract_ok_rate"] == 1.0
    assert report["prompt_mode_counts"] == {"training_record": 1}
    assert report["guardrail_adjusted_count"] == 1
    assert calls["guardrail_policy_from_env"] is True
    assert calls["user_prompt"] == "Classify the traffic\n\nContext:\nFlow summary C"
    assert calls["guardrail_calls"] == [
        {
            "flow": {
                "five_tuple": {"dst_port": 443},
                "flow_metadata": {"packet_count": 5},
            },
            "classification": {
                "final_label": "Normal",
                "parse_status": "ok",
                "guardrail_candidate": True,
                "llm_raw_label": "Normal",
                "llm_confidence": 0.4,
                "final_reason": "guardrail me",
                "evidence_signals": [],
            },
            "svm_confidence": 0.91,
            "policy_type": "FakeGuardrailPolicy",
        }
    ]


def test_main_derives_runtime_metadata_for_legacy_packet_eval_rows(tmp_path: Path, monkeypatch):
    module = _reload_module()
    eval_file = _write_eval_file(
        tmp_path,
        [
            {
                "instruction": (
                    "Classify packet trace\n"
                    "<packet>: ip.src: 10.0.0.1, ip.dst: 10.0.0.2, "
                    "tcp.srcport: 12345, tcp.dstport: 445"
                ),
                "output": json.dumps({"label": "Suspicious"}),
            }
        ],
    )
    report_file = tmp_path / "report.json"
    calls: dict[str, object] = {"guardrail_calls": []}

    class RawHttpxClient:
        def __init__(self, *args, **kwargs):
            raise AssertionError("raw httpx client path should not be used")

    class FakeTokenizer:
        def __init__(self, max_token_length):
            calls["tokenizer_init"] = max_token_length

        def tokenize_flow(self, flow_text, five_tuple):
            calls["tokenize_flow"] = (flow_text, five_tuple)
            return "runtime-contract-prompt", 42, False

        def parse_llm_response(self, response):
            assert response == "needs-derived-guardrail"
            return {
                "final_label": "Normal",
                "parse_status": "ok",
                "guardrail_candidate": True,
                "llm_raw_label": "Normal",
                "llm_confidence": 0.35,
                "final_reason": "guardrail me",
                "evidence_signals": ["dst_port_445"],
            }

    class FakeModelClient:
        def __init__(self, *, base_url, model_name, api_key=None, timeout_seconds=30.0, http_client=None):
            calls["client_init"] = {
                "base_url": base_url,
                "model_name": model_name,
            }

        async def classify(self, *, system_prompt, user_prompt, adapter_name, max_tokens):
            calls["classify"] = {
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "adapter_name": adapter_name,
                "max_tokens": max_tokens,
            }
            return "needs-derived-guardrail"

    class FakeGuardrailPolicy:
        @classmethod
        def from_env(cls):
            calls["guardrail_policy_from_env"] = True
            return cls()

    def fake_apply_guardrails(*, flow, classification, svm_confidence=None, policy=None):
        calls["guardrail_calls"].append(
            {
                "flow": flow,
                "classification": classification,
                "svm_confidence": svm_confidence,
                "policy_type": type(policy).__name__ if policy is not None else None,
            }
        )
        adjusted = dict(classification)
        adjusted["final_label"] = "Suspicious"
        adjusted["guardrail_adjusted"] = True
        adjusted["final_reason"] = "overruled_by_guardrail: derived_packet_contract"
        return adjusted

    monkeypatch.setattr(module.httpx, "Client", RawHttpxClient)
    monkeypatch.setattr(module, "TrafficTokenizer", FakeTokenizer, raising=False)
    monkeypatch.setattr(module, "OpenAICompatibleModelClient", FakeModelClient, raising=False)
    monkeypatch.setattr(module, "GuardrailPolicy", FakeGuardrailPolicy, raising=False)
    monkeypatch.setattr(module, "apply_guardrails", fake_apply_guardrails, raising=False)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "evaluate_edge_adapter.py",
            "--eval-file",
            str(eval_file),
            "--base-url",
            "http://127.0.0.1:8090",
            "--model",
            "edge-traffic-v1",
            "--report-file",
            str(report_file),
        ],
    )

    module.main()

    report = json.loads(report_file.read_text(encoding="utf-8"))
    assert report["total"] == 1
    assert report["accuracy"] == 1.0
    assert report["contract_ok_rate"] == 1.0
    assert report["prompt_mode_counts"] == {"runtime_contract": 1}
    assert report["guardrail_adjusted_count"] == 1
    assert calls["guardrail_policy_from_env"] is True
    assert calls["classify"]["user_prompt"] == "runtime-contract-prompt"
    assert calls["tokenize_flow"] == (
        "ip.src: 10.0.0.1, ip.dst: 10.0.0.2, tcp.srcport: 12345, tcp.dstport: 445",
        {
            "src_ip": "10.0.0.1",
            "dst_ip": "10.0.0.2",
            "src_port": 12345,
            "dst_port": 445,
            "protocol": "TCP",
        },
    )
    assert calls["guardrail_calls"] == [
        {
            "flow": {
                "five_tuple": {
                    "src_ip": "10.0.0.1",
                    "dst_ip": "10.0.0.2",
                    "src_port": 12345,
                    "dst_port": 445,
                    "protocol": "TCP",
                },
                "flow_metadata": {"packet_count": 1},
            },
            "classification": {
                "final_label": "Normal",
                "parse_status": "ok",
                "guardrail_candidate": True,
                "llm_raw_label": "Normal",
                "llm_confidence": 0.35,
                "final_reason": "guardrail me",
                "evidence_signals": ["dst_port_445"],
            },
            "svm_confidence": None,
            "policy_type": "FakeGuardrailPolicy",
        }
    ]
