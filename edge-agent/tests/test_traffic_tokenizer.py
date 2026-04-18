import importlib
import sys
from pathlib import Path
import types


SERVICE_DIR = Path(__file__).resolve().parents[1]
APP_DIR = SERVICE_DIR / "app"
for name in list(sys.modules):
    if name == "app" or name.startswith("app."):
        sys.modules.pop(name, None)
for path in (SERVICE_DIR, APP_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

if "loguru" not in sys.modules:
    class _DummyLogger:
        def remove(self):
            return None

        def add(self, *args, **kwargs):
            return None

        def bind(self, **kwargs):
            return self

        def info(self, *args, **kwargs):
            return None

    sys.modules["loguru"] = types.SimpleNamespace(logger=_DummyLogger())


def _reload_tokenizer_module():
    sys.modules.pop("app.traffic_tokenizer", None)
    return importlib.import_module("app.traffic_tokenizer")


def test_tokenizer_does_not_require_external_trafficllm_path(monkeypatch, tmp_path):
    external_reference = tmp_path / "TrafficLLM-master"
    external_reference.mkdir()
    monkeypatch.setenv("TRAFFICLLM_PATH", str(external_reference))

    tokenizer_module = _reload_tokenizer_module()

    assert str(external_reference) not in sys.path
    tokenizer = tokenizer_module.TrafficTokenizer(max_token_length=256)
    prompt, token_count, was_truncated = tokenizer.tokenize_flow(
        flow_text="<pck>00112233",
        five_tuple={
            "src_ip": "10.0.0.10",
            "dst_ip": "10.0.0.20",
            "src_port": 12345,
            "dst_port": 443,
            "protocol": "TCP",
        },
    )

    assert "10.0.0.10" in prompt
    assert "<pck>00112233" in prompt
    assert token_count > 0
    assert isinstance(was_truncated, bool)
