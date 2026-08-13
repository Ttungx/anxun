import json
import subprocess
import sys
from pathlib import Path
from typing import Any


def _write_dataset_file(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8",
    )


def test_prepare_dataset_writes_balanced_manifest(tmp_path):
    train_source = tmp_path / "train.jsonl"
    eval_source = tmp_path / "eval.jsonl"
    _write_dataset_file(
        train_source,
        [
            {"instruction": "Inspect one", "input": "flow=1", "output": "benign"},
            {"instruction": "Inspect two", "input": "flow=2", "output": "malicious"},
        ],
    )
    _write_dataset_file(
        eval_source,
        [
            {"instruction": "Inspect three", "input": "flow=3", "output": "benign"},
        ],
    )
    plan_path = tmp_path / "dataset_plan.json"
    profile_path = tmp_path / "profile.json"
    plan_path.write_text(
        json.dumps(
            {
                "datasets": {
                    "demo": {
                        "train_file": "train.jsonl",
                        "test_file": "eval.jsonl",
                        "label_map": {"benign": "Normal", "malicious": "Exploit"},
                    }
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    profile_path.write_text(
        json.dumps(
            {
                "profile": "local_smoke",
                "train_per_label": 4,
                "eval_per_label": 2,
                "datasets": ["demo"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    output_dir = tmp_path / "prepared"
    result = subprocess.run(
        [
            sys.executable,
            "training/adapter_pipeline/scripts/prepare_dataset.py",
            "--plan",
            str(plan_path),
            "--profile",
            str(profile_path),
            "--output-dir",
            str(output_dir),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    manifest = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["profile"] == "local_smoke"
    assert (output_dir / "train.jsonl").exists()
    assert (output_dir / "eval.jsonl").exists()
    assert manifest["train_count"] == 2
    assert manifest["eval_count"] == 1
    assert len(manifest["train_sha256"]) == 64
    assert len(manifest["eval_sha256"]) == 64


def test_prepare_dataset_emits_runtime_metadata_for_packet_rows(tmp_path):
    train_source = tmp_path / "train.jsonl"
    eval_source = tmp_path / "eval.jsonl"
    _write_dataset_file(
        train_source,
        [
            {
                "instruction": (
                    "Classify packet trace\n"
                    "<packet>: ip.src: 10.0.0.1, ip.dst: 10.0.0.2, "
                    "tcp.srcport: 12345, tcp.dstport: 445"
                ),
                "output": "malicious",
            }
        ],
    )
    _write_dataset_file(
        eval_source,
        [
            {
                "instruction": "Classify HTTP request",
                "input": "GET /tienda1/publico/anadir.jsp?id=2 HTTP/1.1",
                "output": "benign",
            }
        ],
    )
    plan_path = tmp_path / "dataset_plan.json"
    profile_path = tmp_path / "profile.json"
    plan_path.write_text(
        json.dumps(
            {
                "datasets": {
                    "demo": {
                        "train_file": "train.jsonl",
                        "test_file": "eval.jsonl",
                        "label_map": {"benign": "Normal", "malicious": "Exploit"},
                    }
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    profile_path.write_text(
        json.dumps(
            {
                "profile": "local_smoke",
                "train_per_label": 1,
                "eval_per_label": 1,
                "datasets": ["demo"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    output_dir = tmp_path / "prepared"
    result = subprocess.run(
        [
            sys.executable,
            "training/adapter_pipeline/scripts/prepare_dataset.py",
            "--plan",
            str(plan_path),
            "--profile",
            str(profile_path),
            "--output-dir",
            str(output_dir),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    train_row = json.loads((output_dir / "train.jsonl").read_text(encoding="utf-8").splitlines()[0])
    eval_row = json.loads((output_dir / "eval.jsonl").read_text(encoding="utf-8").splitlines()[0])

    assert train_row["flow_text"] == (
        "ip.proto: TCP, tcp.srcport: 12345, tcp.dstport: 445, flags: "
    )
    assert train_row["five_tuple"] == {
        "src_ip": "10.0.0.1",
        "dst_ip": "10.0.0.2",
        "src_port": 12345,
        "dst_port": 445,
        "protocol": "TCP",
    }
    assert train_row["flow"] == {
        "five_tuple": train_row["five_tuple"],
        "flow_metadata": {"packet_count": 1},
    }
    assert "flow_text" not in eval_row
    assert "five_tuple" not in eval_row
    assert "flow" not in eval_row


def test_prepare_dataset_preserves_preexisting_runtime_metadata(tmp_path):
    train_source = tmp_path / "train.jsonl"
    eval_source = tmp_path / "eval.jsonl"
    source_five_tuple = {
        "src_ip": "192.0.2.10",
        "dst_ip": "198.51.100.20",
        "src_port": 53000,
        "dst_port": 443,
        "protocol": "TCP",
    }
    source_flow = {
        "five_tuple": source_five_tuple,
        "flow_metadata": {"packet_count": 7},
    }
    source_guardrail_flow = {
        "five_tuple": {"dst_port": 443},
        "flow_metadata": {"packet_count": 11},
    }
    _write_dataset_file(
        train_source,
        [
            {
                "instruction": "Inspect normalized flow",
                "input": "already tokenized upstream",
                "flow_text": "ip.src: 192.0.2.10, ip.dst: 198.51.100.20, tcp.dstport: 443",
                "five_tuple": source_five_tuple,
                "flow": source_flow,
                "guardrail_flow": source_guardrail_flow,
                "svm_confidence": 0.87,
                "output": "malicious",
            }
        ],
    )
    _write_dataset_file(
        eval_source,
        [
            {
                "instruction": "Classify HTTP request",
                "input": "GET / HTTP/1.1",
                "output": "benign",
            }
        ],
    )
    plan_path = tmp_path / "dataset_plan.json"
    profile_path = tmp_path / "profile.json"
    plan_path.write_text(
        json.dumps(
            {
                "datasets": {
                    "demo": {
                        "train_file": "train.jsonl",
                        "test_file": "eval.jsonl",
                        "label_map": {"benign": "Normal", "malicious": "Exploit"},
                    }
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    profile_path.write_text(
        json.dumps(
            {
                "profile": "local_smoke",
                "train_per_label": 1,
                "eval_per_label": 1,
                "datasets": ["demo"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    output_dir = tmp_path / "prepared"
    result = subprocess.run(
        [
            sys.executable,
            "training/adapter_pipeline/scripts/prepare_dataset.py",
            "--plan",
            str(plan_path),
            "--profile",
            str(profile_path),
            "--output-dir",
            str(output_dir),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    train_row = json.loads((output_dir / "train.jsonl").read_text(encoding="utf-8").splitlines()[0])

    assert train_row["flow_text"] == "ip.proto: TCP, tcp.dstport: 443, flags: "
    assert train_row["five_tuple"] == source_five_tuple
    assert train_row["flow"] == source_flow
    assert train_row["guardrail_flow"] == source_guardrail_flow
    assert train_row["svm_confidence"] == 0.87


def test_prepare_dataset_fails_for_empty_source_file(tmp_path):
    train_source = tmp_path / "empty-train.jsonl"
    eval_source = tmp_path / "eval.jsonl"
    train_source.write_text("", encoding="utf-8")
    _write_dataset_file(
        eval_source,
        [
            {"instruction": "Inspect three", "input": "flow=3", "output": "benign"},
        ],
    )
    plan_path = tmp_path / "dataset_plan.json"
    profile_path = tmp_path / "profile.json"
    plan_path.write_text(
        json.dumps(
            {
                "datasets": {
                    "demo": {
                        "train_file": "empty-train.jsonl",
                        "test_file": "eval.jsonl",
                        "label_map": {"benign": "Normal"},
                    }
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    profile_path.write_text(
        json.dumps(
            {
                "profile": "local_smoke",
                "train_per_label": 1,
                "eval_per_label": 1,
                "datasets": ["demo"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            "training/adapter_pipeline/scripts/prepare_dataset.py",
            "--plan",
            str(plan_path),
            "--profile",
            str(profile_path),
            "--output-dir",
            str(tmp_path / "prepared"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "Empty dataset source file" in result.stderr
    assert "empty-train.jsonl" in result.stderr


def test_prepare_dataset_fails_for_unmapped_label(tmp_path):
    train_source = tmp_path / "train.jsonl"
    _write_dataset_file(
        train_source,
        [{"instruction": "Inspect", "input": "flow=1", "output": "unknown"}],
    )
    plan_path = tmp_path / "dataset_plan.json"
    profile_path = tmp_path / "profile.json"
    plan_path.write_text(
        json.dumps({"datasets": {"demo": {"train_file": "train.jsonl", "label_map": {}}}}),
        encoding="utf-8",
    )
    profile_path.write_text(
        json.dumps(
            {
                "profile": "local_smoke",
                "train_per_label": 1,
                "eval_per_label": 1,
                "datasets": ["demo"],
            }
        ),
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            "training/adapter_pipeline/scripts/prepare_dataset.py",
            "--plan",
            str(plan_path),
            "--profile",
            str(profile_path),
            "--output-dir",
            str(tmp_path / "prepared"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "Unmapped labels in demo/train" in result.stderr



def test_prepare_dataset_fails_for_missing_source_file(tmp_path):
    plan_path = tmp_path / "dataset_plan.json"
    profile_path = tmp_path / "profile.json"
    plan_path.write_text(
        json.dumps(
            {
                "datasets": {
                    "demo": {
                        "train_file": "missing-train.jsonl",
                        "test_file": "missing-eval.jsonl",
                        "label_map": {"benign": "Normal"},
                    }
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    profile_path.write_text(
        json.dumps(
            {
                "profile": "local_smoke",
                "train_per_label": 1,
                "eval_per_label": 1,
                "datasets": ["demo"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            "training/adapter_pipeline/scripts/prepare_dataset.py",
            "--plan",
            str(plan_path),
            "--profile",
            str(profile_path),
            "--output-dir",
            str(tmp_path / "prepared"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "Missing dataset source file" in result.stderr
    assert "missing-train.jsonl" in result.stderr


def test_prepare_dataset_resolves_worktree_relative_dataset_paths(tmp_path):
    repo_root = tmp_path / "repo"
    worktree_root = repo_root / ".worktrees" / "runtime-eval"
    config_dir = worktree_root / "training" / "adapter_pipeline" / "configs"
    dataset_dir = repo_root / "training" / "trafficllm_raw_data" / "TrafficLLM_Datasets" / "demo"
    config_dir.mkdir(parents=True, exist_ok=True)
    dataset_dir.mkdir(parents=True, exist_ok=True)

    train_source = dataset_dir / "train.jsonl"
    eval_source = dataset_dir / "eval.jsonl"
    _write_dataset_file(
        train_source,
        [
            {"instruction": "Inspect one", "input": "flow=1", "output": "benign"},
        ],
    )
    _write_dataset_file(
        eval_source,
        [
            {"instruction": "Inspect two", "input": "flow=2", "output": "malicious"},
        ],
    )

    plan_path = config_dir / "dataset_plan.json"
    profile_path = tmp_path / "profile.json"
    plan_path.write_text(
        json.dumps(
            {
                "datasets": {
                    "demo": {
                        "train_file": "../../trafficllm_raw_data/TrafficLLM_Datasets/demo/train.jsonl",
                        "test_file": "../../trafficllm_raw_data/TrafficLLM_Datasets/demo/eval.jsonl",
                        "label_map": {"benign": "Normal", "malicious": "Exploit"},
                    }
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    profile_path.write_text(
        json.dumps(
            {
                "profile": "local_preflight",
                "train_per_label": 1,
                "eval_per_label": 1,
                "datasets": ["demo"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    output_dir = tmp_path / "prepared"
    result = subprocess.run(
        [
            sys.executable,
            "training/adapter_pipeline/scripts/prepare_dataset.py",
            "--plan",
            str(plan_path),
            "--profile",
            str(profile_path),
            "--output-dir",
            str(output_dir),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    manifest = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["train_count"] == 1
    assert manifest["eval_count"] == 1
