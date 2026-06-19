# pyright: reportMissingImports=false

from importlib import import_module
from pathlib import Path
import sys


REPO_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE = REPO_ROOT / "training/train/edge_trafficllm_vllm"
if str(WORKSPACE) not in sys.path:
    sys.path.insert(0, str(WORKSPACE))

from evaluation_utils import score_predictions
from scripts.render_service_env import build_env_payload


def _reload_module(module_name: str):
    sys.modules.pop(module_name, None)
    return import_module(module_name)


def test_build_stage2_command_uses_new_tun_core(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    module = _reload_module("scripts.train_edge_adapter")
    command = module.build_stage2_command(
        model_path="/models/qwen3.5-0.8b",
        train_file="train.jsonl",
        validation_file="eval.jsonl",
        stage1_adapter="artifacts/stage1",
        output_dir="artifacts/edge-traffic-v1",
    )
    assert Path(command[1]).is_file()
    assert Path(command[1]) == REPO_ROOT / "training/train/new_tun/train/train_qwen_lora.py"
    assert "--adapter-path" in command


def test_build_stage2_command_forwards_resume_from_checkpoint(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    module = _reload_module("scripts.train_edge_adapter")
    command = module.build_stage2_command(
        model_path="/models/qwen3.5-0.8b",
        train_file="train.jsonl",
        validation_file="eval.jsonl",
        stage1_adapter="artifacts/stage1",
        output_dir="artifacts/edge-traffic-v1",
        resume_from_checkpoint="artifacts/edge-traffic-v1/checkpoint-100",
    )
    assert "--resume-from-checkpoint" in command
    assert command[-1] == "artifacts/edge-traffic-v1/checkpoint-100"


def test_build_stage2_command_forwards_training_tuning_args(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    module = _reload_module("scripts.train_edge_adapter")
    command = module.build_stage2_command(
        model_path="/models/qwen3.5-0.8b",
        train_file="train.jsonl",
        validation_file="eval.jsonl",
        stage1_adapter="artifacts/stage1",
        output_dir="artifacts/edge-traffic-v1",
        max_length=1024,
        max_steps=1000,
        per_device_train_batch_size=2,
        per_device_eval_batch_size=2,
        save_steps=50,
        eval_steps=50,
        gradient_checkpointing=False,
    )
    rendered = " ".join(command)
    assert "--max-length 1024" in rendered
    assert "--max-steps 1000" in rendered
    assert "--per-device-train-batch-size 2" in rendered
    assert "--per-device-eval-batch-size 2" in rendered
    assert "--save-steps 50" in rendered
    assert "--eval-steps 50" in rendered
    assert "--no-gradient-checkpointing" in rendered


def test_build_stage2_command_can_disable_eval(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    module = _reload_module("scripts.train_edge_adapter")
    command = module.build_stage2_command(
        model_path="/models/qwen3.5-0.8b",
        train_file="train.jsonl",
        stage1_adapter="artifacts/stage1",
        output_dir="artifacts/edge-traffic-v1",
        validation_file="",
        eval_steps=None,
    )
    rendered = " ".join(command)
    assert "--validation-file" not in rendered
    assert "--eval-steps" not in rendered


def test_score_predictions_reports_contract_and_label_metrics():
    metrics = score_predictions(
        expected=["Malware", "Normal", "Exploit"],
        predicted=["Malware", "Suspicious", "Exploit"],
        contract_ok=[True, True, False],
    )
    assert metrics["total"] == 3
    assert metrics["contract_ok_rate"] == 2 / 3
    assert "macro_f1" in metrics


def test_render_service_env_builds_adapter_contract():
    env = build_env_payload("edge-traffic-v1", "/models/adapter/edge-traffic-v1")
    assert "ENABLE_ADAPTERS=true" in env
    assert "DEFAULT_ADAPTER=edge-traffic-v1" in env


def test_build_modelscope_command_reuses_local_wrapper(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    module = _reload_module("scripts.modelscope_train")
    command = module.build_modelscope_command(
        prepared_dir="training/train/edge_trafficllm_vllm/data/local_small",
        model_path="/models/qwen3.5-0.8b",
        stage1_adapter="artifacts/stage1",
        output_dir="training/train/edge_trafficllm_vllm/artifacts/edge-traffic-ms",
    )
    assert Path(command[1]).is_file()
    assert Path(command[1]) == WORKSPACE / "scripts/train_edge_adapter.py"
    assert "--stage1-adapter" in command


def test_build_modelscope_command_forwards_resume_from_checkpoint(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    module = _reload_module("scripts.modelscope_train")
    command = module.build_modelscope_command(
        prepared_dir="training/train/edge_trafficllm_vllm/data/local_small",
        model_path="/models/qwen3.5-0.8b",
        stage1_adapter="artifacts/stage1",
        output_dir="training/train/edge_trafficllm_vllm/artifacts/edge-traffic-ms",
        resume_from_checkpoint="training/train/edge_trafficllm_vllm/artifacts/edge-traffic-ms/checkpoint-200",
    )
    assert "--resume-from-checkpoint" in command
    assert command[-1] == "training/train/edge_trafficllm_vllm/artifacts/edge-traffic-ms/checkpoint-200"


def test_build_modelscope_command_forwards_training_tuning_args(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    module = _reload_module("scripts.modelscope_train")
    command = module.build_modelscope_command(
        prepared_dir="training/train/edge_trafficllm_vllm/data/local_small",
        model_path="/models/qwen3.5-0.8b",
        stage1_adapter="artifacts/stage1",
        output_dir="training/train/edge_trafficllm_vllm/artifacts/edge-traffic-ms",
        max_length=1024,
        max_steps=1000,
        num_train_epochs=1,
        per_device_train_batch_size=2,
        gradient_accumulation_steps=1,
        logging_steps=10,
        save_steps=50,
        eval_steps=50,
        gradient_checkpointing=False,
    )
    rendered = " ".join(command)
    assert "--max-length 1024" in rendered
    assert "--max-steps 1000" in rendered
    assert "--num-train-epochs 1" in rendered
    assert "--per-device-train-batch-size 2" in rendered
    assert "--gradient-accumulation-steps 1" in rendered
    assert "--logging-steps 10" in rendered
    assert "--save-steps 50" in rendered
    assert "--eval-steps 50" in rendered
    assert "--no-gradient-checkpointing" in rendered


def test_build_modelscope_command_can_disable_eval(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    module = _reload_module("scripts.modelscope_train")
    command = module.build_modelscope_command(
        prepared_dir="training/train/edge_trafficllm_vllm/data/local_small",
        model_path="/models/qwen3.5-0.8b",
        stage1_adapter="artifacts/stage1",
        output_dir="training/train/edge_trafficllm_vllm/artifacts/edge-traffic-ms",
        eval_steps=50,
        disable_eval=True,
    )
    rendered = " ".join(command)
    assert "--validation-file" not in rendered
    assert "--eval-steps" not in rendered
    assert "--disable-eval" in rendered
