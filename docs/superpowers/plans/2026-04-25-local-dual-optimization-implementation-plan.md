# Local Dual Optimization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a locally testable, contract-aligned training and runtime loop that produces a repo-specific adapter, evaluates it offline, and loads it in `central-edge-model-service` while tightening prompt and guardrail behavior in the project.

**Architecture:** Reuse `model/train/new_tun/train/train_qwen_lora.py` as the LoRA engine, but insert a new contract-aware dataset reconstruction layer and an offline evaluator in `model/train/edge_trafficllm_vllm/`. In parallel, upgrade `central-edge-model-service` to load a default adapter and upgrade the edge prompt and guardrail path so the runtime actually exploits the new adapter instead of treating it as a passive add-on.

**Tech Stack:** Python 3.10+, pytest, FastAPI, httpx, vLLM, Transformers, PEFT/LoRA, JSONL-style dataset processing, Docker Compose.

---

## File Structure

### New files

- Create: `.gitignore` exceptions for trackable training code under `model/train/edge_trafficllm_vllm/`
- Create: `tests/test_model_train_workspace_tracking.py`
- Create: `tests/train_edge_trafficllm_vllm/test_dataset_utils.py`
- Create: `tests/train_edge_trafficllm_vllm/test_prepare_edge_dataset.py`
- Create: `tests/train_edge_trafficllm_vllm/test_train_and_eval_wrappers.py`
- Create: `tests/test_dual_optimization_docs.py`
- Create: `model/train/edge_trafficllm_vllm/README.md`
- Create: `model/train/edge_trafficllm_vllm/__init__.py`
- Create: `model/train/edge_trafficllm_vllm/dataset_utils.py`
- Create: `model/train/edge_trafficllm_vllm/evaluation_utils.py`
- Create: `model/train/edge_trafficllm_vllm/configs/dataset_plan.json`
- Create: `model/train/edge_trafficllm_vllm/configs/local_smoke.json`
- Create: `model/train/edge_trafficllm_vllm/configs/local_small.json`
- Create: `model/train/edge_trafficllm_vllm/configs/modelscope_full.json`
- Create: `model/train/edge_trafficllm_vllm/scripts/prepare_edge_dataset.py`
- Create: `model/train/edge_trafficllm_vllm/scripts/train_edge_adapter.py`
- Create: `model/train/edge_trafficllm_vllm/scripts/evaluate_edge_adapter.py`
- Create: `model/train/edge_trafficllm_vllm/scripts/modelscope_train.py`
- Create: `model/train/edge_trafficllm_vllm/scripts/render_service_env.py`
- Create: `model/train/edge_trafficllm_vllm/data/.gitkeep`
- Create: `model/train/edge_trafficllm_vllm/artifacts/.gitkeep`
- Create: `model/train/edge_trafficllm_vllm/reports/.gitkeep`
- Create: `edge-agent/app/classification_guardrail_policy.py`
- Create: `edge-agent/tests/test_classification_guardrail_policy.py`

### Existing files to modify

- Modify: `.gitignore:22-26`
- Modify: `model/train/README.md:1-62`
- Modify: `model/train/docs/project-adaptation-reference.md:1-190`
- Modify: `central-edge-model-service/app/config.py:7-24`
- Modify: `central-edge-model-service/app/main.py:23-80`
- Modify: `central-edge-model-service/start.sh:4-44`
- Modify: `central-edge-model-service/tests/test_config.py:16-47`
- Modify: `central-edge-model-service/tests/test_proxy.py:38-185`
- Modify: `central-edge-model-service/README.md:15-29`
- Modify: `docker-compose.yml:20-25, 98-105`
- Modify: `docs/references/deployment.md:83-91`
- Modify: `edge-agent/app/classification_contract.py:97-109`
- Modify: `edge-agent/app/classification_guardrails.py:18-97`
- Modify: `edge-agent/tests/test_classification_contract.py`
- Modify: `edge-agent/tests/test_classification_guardrails.py`

### Responsibilities

- `model/train/edge_trafficllm_vllm/dataset_utils.py`: canonical dataset loading, label mapping, and contract-target record generation.
- `model/train/edge_trafficllm_vllm/evaluation_utils.py`: JSON compliance scoring, per-label metrics, and split aggregation.
- `prepare_edge_dataset.py`: build train/eval JSONL plus manifest from TrafficLLM raw train/test splits.
- `train_edge_adapter.py`: wrap `new_tun/train/train_qwen_lora.py` for stage-1/stage-2/local runs.
- `evaluate_edge_adapter.py`: offline inference and metric generation for base-vs-adapter comparisons.
- `modelscope_train.py`: hand local wrapper settings through to ModelScope.
- `render_service_env.py`: generate consistent adapter env snippets for local service runs.
- `classification_guardrail_policy.py`: move guardrail thresholds into a focused config surface.

## Task 1: Make The Training Workspace Trackable

**Files:**
- Create: `tests/test_model_train_workspace_tracking.py`
- Modify: `.gitignore:22-26`
- Create: `model/train/edge_trafficllm_vllm/README.md`
- Create: `model/train/edge_trafficllm_vllm/__init__.py`
- Create: `model/train/edge_trafficllm_vllm/data/.gitkeep`
- Create: `model/train/edge_trafficllm_vllm/artifacts/.gitkeep`
- Create: `model/train/edge_trafficllm_vllm/reports/.gitkeep`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_model_train_workspace_tracking.py
import subprocess


def _ignored(path: str) -> bool:
    result = subprocess.run(
        ["git", "check-ignore", path],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode == 0


def test_edge_training_workspace_is_not_ignored():
    assert not _ignored("model/train/edge_trafficllm_vllm/README.md")
    assert not _ignored("model/train/edge_trafficllm_vllm/configs/local_smoke.json")
```

- [ ] **Step 2: Run test to verify it fails**

Run:
```bash
rtk proxy uv run --with pytest pytest tests/test_model_train_workspace_tracking.py -q
```

Expected: FAIL because `model/*` currently hides the new training workspace.

- [ ] **Step 3: Write minimal implementation**

```gitignore
# .gitignore
*.gguf
*.bin
model/*
!model/train/
model/train/*
!model/train/README.md
!model/train/docs/
!model/train/docs/**
!model/train/edge_trafficllm_vllm/
!model/train/edge_trafficllm_vllm/**
```

```markdown
# model/train/edge_trafficllm_vllm/README.md

# edge_trafficllm_vllm

Contract-aligned local training workspace for the first phase of the dual optimization plan.
```

```python
# model/train/edge_trafficllm_vllm/__init__.py
"""Contract-aligned TrafficLLM local training workspace."""
```

- [ ] **Step 4: Run test to verify it passes**

Run:
```bash
rtk proxy uv run --with pytest pytest tests/test_model_train_workspace_tracking.py -q
```

Expected: PASS with `1 passed`.

- [ ] **Step 5: Commit**

```bash
rtk proxy git add .gitignore tests/test_model_train_workspace_tracking.py model/train/edge_trafficllm_vllm
rtk proxy git commit -m "chore: track local edge training workspace"
```

## Task 2: Build Contract-Aware Dataset Mapping

**Files:**
- Create: `tests/train_edge_trafficllm_vllm/test_dataset_utils.py`
- Create: `model/train/edge_trafficllm_vllm/dataset_utils.py`
- Create: `model/train/edge_trafficllm_vllm/configs/dataset_plan.json`
- Create: `model/train/edge_trafficllm_vllm/configs/local_smoke.json`
- Create: `model/train/edge_trafficllm_vllm/configs/local_small.json`
- Create: `model/train/edge_trafficllm_vllm/configs/modelscope_full.json`

- [ ] **Step 1: Write the failing tests**

```python
# tests/train_edge_trafficllm_vllm/test_dataset_utils.py
from pathlib import Path
import sys


WORKSPACE = Path("model/train/edge_trafficllm_vllm").resolve()
if str(WORKSPACE) not in sys.path:
    sys.path.insert(0, str(WORKSPACE))

from dataset_utils import build_training_record, load_plan, map_label, load_records


def test_load_records_supports_jsonl(tmp_path):
    source = tmp_path / "records.json"
    source.write_text('{"instruction":"a","output":"Geodo"}\n{"instruction":"b","output":"normal"}\n', encoding="utf-8")
    records = load_records(source)
    assert len(records) == 2
    assert records[0]["output"] == "Geodo"


def test_map_core_detection_labels_to_contract():
    plan = load_plan(Path("model/train/edge_trafficllm_vllm/configs/dataset_plan.json"))
    assert map_label("ustc-tfc-2016", "Geodo", plan) == "Malware"
    assert map_label("iscx-botnet-2014", "RBot", plan) == "C2"
    assert map_label("csic-2010", "malicious", plan) == "Exploit"
    assert map_label("dapt-2020", "APT", plan) == "C2"


def test_build_training_record_emits_contract_json():
    record = build_training_record(
        dataset_name="ustc-tfc-2016",
        raw_record={"instruction": "Inspect flow", "input": "dst_port=445", "output": "Geodo"},
        mapped_label="Malware",
    )
    assert '"label": "Malware"' in record["output"]
    assert record["instruction"] == "Inspect flow"
```

- [ ] **Step 2: Run tests to verify they fail**

Run:
```bash
rtk proxy uv run --with pytest pytest tests/train_edge_trafficllm_vllm/test_dataset_utils.py -q
```

Expected: FAIL with `ModuleNotFoundError` for `dataset_utils`.

- [ ] **Step 3: Write minimal implementation**

```python
# model/train/edge_trafficllm_vllm/dataset_utils.py
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


CONTRACT_LABELS = ("Malware", "Exploit", "C2", "Scan", "DDoS", "Suspicious", "Normal")


def load_plan(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def load_records(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return []
    if text[0] == "[":
        payload = json.loads(text)
        return payload if isinstance(payload, list) else [payload]
    if text[0] == "{":
        try:
            payload = json.loads(text)
            return payload if isinstance(payload, list) else [payload]
        except json.JSONDecodeError:
            return [json.loads(line) for line in text.splitlines() if line.strip()]
    raise ValueError(f"Unsupported dataset format: {path}")


def map_label(dataset_name: str, raw_label: str, plan: dict[str, Any]) -> str:
    dataset = plan["datasets"][dataset_name]
    if "label_map" in dataset and raw_label in dataset["label_map"]:
        return dataset["label_map"][raw_label]
    if dataset.get("map_all_labels_to"):
        return dataset["map_all_labels_to"]
    return dataset.get("default_label", "Suspicious")


def build_training_record(dataset_name: str, raw_record: dict[str, Any], mapped_label: str) -> dict[str, str]:
    output = {
        "label": mapped_label,
        "confidence": 0.9 if mapped_label != "Suspicious" else 0.6,
        "rationale": f"{dataset_name} mapped to {mapped_label}",
        "evidence_signals": [f"source_dataset={dataset_name}"],
    }
    return {
        "instruction": str(raw_record["instruction"]).strip(),
        "input": str(raw_record.get("input", "")).strip(),
        "output": json.dumps(output, ensure_ascii=False),
    }
```

```json
{
  "datasets": {
    "ustc-tfc-2016": {
      "train_file": "../../TrafficLLM_Datasets/ustc-tfc-2016/ustc-tfc-2016_detection_packet_train.json",
      "test_file": "../../TrafficLLM_Datasets/ustc-tfc-2016/ustc-tfc-2016_detection_packet_test.json",
      "label_map": {
        "Geodo": "Malware",
        "Cridex": "Malware",
        "Tinba": "Malware",
        "Shifu": "Malware",
        "Zeus": "Malware",
        "Miuref": "Malware",
        "Htbot": "Malware",
        "Virut": "Malware",
        "Nsis-ay": "Malware",
        "Neris": "Malware",
        "Gmail": "Normal",
        "SMB": "Normal",
        "Weibo": "Normal",
        "WorldOfWarcraft": "Normal",
        "FTP": "Normal",
        "MySQL": "Normal",
        "BitTorrent": "Normal",
        "Skype": "Normal",
        "Outlook": "Normal",
        "Facetime": "Normal"
      }
    },
    "iscx-botnet-2014": {
      "train_file": "../../TrafficLLM_Datasets/iscx-botnet-2014/iscx-botnet_detection_packet_train.json",
      "test_file": "../../TrafficLLM_Datasets/iscx-botnet-2014/iscx-botnet_detection_packet_test.json",
      "label_map": {
        "IRC": "C2",
        "Virut": "C2",
        "Neris": "C2",
        "RBot": "C2",
        "normal": "Normal"
      }
    },
    "dohbrw-2020": {
      "train_file": "../../TrafficLLM_Datasets/dohbrw-2020/dohbrw-2020_detection_packet_train.json",
      "test_file": "../../TrafficLLM_Datasets/dohbrw-2020/dohbrw-2020_detection_packet_test.json",
      "label_map": {
        "malicious": "C2",
        "benign": "Normal"
      }
    },
    "csic-2010": {
      "train_file": "../../TrafficLLM_Datasets/csic-2010/csic-2010_detection_packet_train.json",
      "test_file": "../../TrafficLLM_Datasets/csic-2010/csic-2010_detection_packet_test.json",
      "label_map": {
        "malicious": "Exploit",
        "benign": "Normal"
      }
    },
    "dapt-2020": {
      "train_file": "../../TrafficLLM_Datasets/dapt-2020/dapt-2020_detection_packet_train.json",
      "test_file": "../../TrafficLLM_Datasets/dapt-2020/dapt-2020_detection_packet_test.json",
      "label_map": {
        "APT": "C2",
        "normal": "Normal"
      }
    },
    "app53-2023": {
      "train_file": "../../TrafficLLM_Datasets/app53-2023/app53-2023_detection_packet_train.json",
      "test_file": "../../TrafficLLM_Datasets/app53-2023/app53-2023_detection_packet_test.json",
      "map_all_labels_to": "Normal"
    }
  }
}
```

```json
{
  "profile": "local_smoke",
  "train_per_label": 8,
  "eval_per_label": 4,
  "datasets": ["ustc-tfc-2016", "iscx-botnet-2014", "dohbrw-2020", "csic-2010", "dapt-2020"]
}
```

```json
{
  "profile": "local_small",
  "train_per_label": 128,
  "eval_per_label": 32,
  "datasets": ["ustc-tfc-2016", "iscx-botnet-2014", "dohbrw-2020", "csic-2010", "dapt-2020", "app53-2023"]
}
```

```json
{
  "profile": "modelscope_full",
  "train_per_label": -1,
  "eval_per_label": -1,
  "datasets": ["ustc-tfc-2016", "iscx-botnet-2014", "dohbrw-2020", "csic-2010", "dapt-2020", "app53-2023"]
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run:
```bash
rtk proxy uv run --with pytest pytest tests/train_edge_trafficllm_vllm/test_dataset_utils.py -q
```

Expected: PASS with `3 passed`.

- [ ] **Step 5: Commit**

```bash
rtk proxy git add tests/train_edge_trafficllm_vllm/test_dataset_utils.py model/train/edge_trafficllm_vllm/dataset_utils.py model/train/edge_trafficllm_vllm/configs
rtk proxy git commit -m "feat: add contract-aware dataset mapping"
```

## Task 3: Build The Dataset Preparation CLI

**Files:**
- Create: `tests/train_edge_trafficllm_vllm/test_prepare_edge_dataset.py`
- Create: `model/train/edge_trafficllm_vllm/scripts/prepare_edge_dataset.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/train_edge_trafficllm_vllm/test_prepare_edge_dataset.py
import json
import subprocess
from pathlib import Path


def test_prepare_edge_dataset_writes_balanced_manifest(tmp_path):
    output_dir = tmp_path / "prepared"
    result = subprocess.run(
        [
            "python3",
            "model/train/edge_trafficllm_vllm/scripts/prepare_edge_dataset.py",
            "--plan",
            "model/train/edge_trafficllm_vllm/configs/dataset_plan.json",
            "--profile",
            "model/train/edge_trafficllm_vllm/configs/local_smoke.json",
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
```

- [ ] **Step 2: Run test to verify it fails**

Run:
```bash
rtk proxy uv run --with pytest pytest tests/train_edge_trafficllm_vllm/test_prepare_edge_dataset.py -q
```

Expected: FAIL because the CLI script does not exist yet.

- [ ] **Step 3: Write minimal implementation**

```python
# model/train/edge_trafficllm_vllm/scripts/prepare_edge_dataset.py
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
import sys

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dataset_utils import build_training_record, load_plan, load_records, map_label


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Prepare contract-aligned train/eval JSONL files.")
    parser.add_argument("--plan", required=True)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--output-dir", required=True)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    plan_path = Path(args.plan).resolve()
    plan = load_plan(plan_path)
    profile = json.loads(Path(args.profile).read_text(encoding="utf-8"))
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    train_grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    eval_grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for dataset_name in profile["datasets"]:
        dataset = plan["datasets"][dataset_name]
        train_file = (plan_path.parent / dataset["train_file"]).resolve()
        for raw in load_records(train_file):
            label = map_label(dataset_name, str(raw["output"]), plan)
            train_grouped[label].append(build_training_record(dataset_name, raw, label))
        test_file = dataset.get("test_file")
        if test_file:
            eval_file = (plan_path.parent / test_file).resolve()
            for raw in load_records(eval_file):
                label = map_label(dataset_name, str(raw["output"]), plan)
                eval_grouped[label].append(build_training_record(dataset_name, raw, label))

    def _slice(rows: list[dict[str, str]], limit: int) -> list[dict[str, str]]:
        if limit < 0:
            return list(rows)
        return rows[:limit]

    train_rows: list[dict[str, str]] = []
    eval_rows: list[dict[str, str]] = []
    for label, rows in sorted(train_grouped.items()):
        train_rows.extend(_slice(rows, int(profile["train_per_label"])))
    for label, rows in sorted(eval_grouped.items()):
        eval_rows.extend(_slice(rows, int(profile["eval_per_label"])))

    (output_dir / "train.jsonl").write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in train_rows), encoding="utf-8")
    (output_dir / "eval.jsonl").write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in eval_rows), encoding="utf-8")
    (output_dir / "manifest.json").write_text(
        json.dumps(
            {
                "profile": profile["profile"],
                "train_count": len(train_rows),
                "eval_count": len(eval_rows),
                "train_labels": {label: len(rows) for label, rows in sorted(train_grouped.items())},
                "eval_labels": {label: len(rows) for label, rows in sorted(eval_grouped.items())},
            },
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run test to verify it passes**

Run:
```bash
rtk proxy uv run --with pytest pytest tests/train_edge_trafficllm_vllm/test_prepare_edge_dataset.py -q
```

Expected: PASS with `1 passed`.

- [ ] **Step 5: Commit**

```bash
rtk proxy git add tests/train_edge_trafficllm_vllm/test_prepare_edge_dataset.py model/train/edge_trafficllm_vllm/scripts/prepare_edge_dataset.py
rtk proxy git commit -m "feat: add local dataset preparation cli"
```

## Task 4: Add Training, Evaluation, And ModelScope Wrappers

**Files:**
- Create: `tests/train_edge_trafficllm_vllm/test_train_and_eval_wrappers.py`
- Create: `model/train/edge_trafficllm_vllm/evaluation_utils.py`
- Create: `model/train/edge_trafficllm_vllm/scripts/train_edge_adapter.py`
- Create: `model/train/edge_trafficllm_vllm/scripts/evaluate_edge_adapter.py`
- Create: `model/train/edge_trafficllm_vllm/scripts/modelscope_train.py`
- Create: `model/train/edge_trafficllm_vllm/scripts/render_service_env.py`
- Read: `model/train/new_tun/train/train_qwen_lora.py:31-372`
- Read: `model/train/new_tun/modelscope/modelscope_train.py:14-59`

- [ ] **Step 1: Write the failing tests**

```python
# tests/train_edge_trafficllm_vllm/test_train_and_eval_wrappers.py
from pathlib import Path
import sys


WORKSPACE = Path("model/train/edge_trafficllm_vllm").resolve()
if str(WORKSPACE) not in sys.path:
    sys.path.insert(0, str(WORKSPACE))

from evaluation_utils import score_predictions
from scripts.modelscope_train import build_modelscope_command
from scripts.train_edge_adapter import build_stage2_command
from scripts.render_service_env import build_env_payload


def test_build_stage2_command_uses_new_tun_core():
    command = build_stage2_command(
        model_path="/models/qwen3.5-0.8b",
        train_file="train.jsonl",
        validation_file="eval.jsonl",
        stage1_adapter="artifacts/stage1",
        output_dir="artifacts/edge-traffic-v1",
    )
    assert "model/train/new_tun/train/train_qwen_lora.py" in " ".join(command)
    assert "--adapter-path" in command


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


def test_build_modelscope_command_reuses_local_wrapper():
    command = build_modelscope_command(
        prepared_dir="model/train/edge_trafficllm_vllm/data/local_small",
        model_path="/models/qwen3.5-0.8b",
        stage1_adapter="artifacts/stage1",
        output_dir="model/train/edge_trafficllm_vllm/artifacts/edge-traffic-ms",
    )
    rendered = " ".join(command)
    assert "model/train/edge_trafficllm_vllm/scripts/train_edge_adapter.py" in rendered
    assert "--stage1-adapter" in command
```

- [ ] **Step 2: Run tests to verify they fail**

Run:
```bash
rtk proxy uv run --with pytest pytest tests/train_edge_trafficllm_vllm/test_train_and_eval_wrappers.py -q
```

Expected: FAIL because `evaluation_utils` and wrapper scripts do not exist yet.

- [ ] **Step 3: Write minimal implementation**

```python
# model/train/edge_trafficllm_vllm/scripts/train_edge_adapter.py
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


NEW_TUN_TRAIN = Path("model/train/new_tun/train/train_qwen_lora.py").resolve()


def build_stage2_command(*, model_path: str, train_file: str, validation_file: str, stage1_adapter: str, output_dir: str) -> list[str]:
    return [
        sys.executable,
        str(NEW_TUN_TRAIN),
        "--model-path",
        model_path,
        "--train-file",
        train_file,
        "--validation-file",
        validation_file,
        "--adapter-path",
        stage1_adapter,
        "--output-dir",
        output_dir,
        "--task-name",
        "edge_trafficllm_contract",
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="Run contract-aligned adapter training.")
    parser.add_argument("--model-path", required=True)
    parser.add_argument("--train-file", required=True)
    parser.add_argument("--validation-file", required=True)
    parser.add_argument("--stage1-adapter", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    command = build_stage2_command(
        model_path=args.model_path,
        train_file=args.train_file,
        validation_file=args.validation_file,
        stage1_adapter=args.stage1_adapter,
        output_dir=args.output_dir,
    )
    if args.dry_run:
        print(" ".join(command))
        return
    subprocess.run(command, check=True)
```

```python
# model/train/edge_trafficllm_vllm/evaluation_utils.py
from __future__ import annotations

from collections import Counter


def score_predictions(*, expected: list[str], predicted: list[str], contract_ok: list[bool]) -> dict[str, float]:
    total = len(expected)
    correct = sum(1 for e, p in zip(expected, predicted) if e == p)
    labels = sorted(set(expected) | set(predicted))
    per_label_f1 = []
    for label in labels:
        tp = sum(1 for e, p in zip(expected, predicted) if e == label and p == label)
        fp = sum(1 for e, p in zip(expected, predicted) if e != label and p == label)
        fn = sum(1 for e, p in zip(expected, predicted) if e == label and p != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_label_f1.append(f1)
    return {
        "total": total,
        "accuracy": correct / total if total else 0.0,
        "macro_f1": sum(per_label_f1) / len(per_label_f1) if per_label_f1 else 0.0,
        "contract_ok_rate": sum(1 for ok in contract_ok if ok) / total if total else 0.0,
    }
```

```python
# model/train/edge_trafficllm_vllm/scripts/render_service_env.py
from __future__ import annotations

import argparse


def build_env_payload(adapter_name: str, adapter_path: str) -> str:
    return "\n".join(
        [
            "ENABLE_ADAPTERS=true",
            f"DEFAULT_ADAPTER={adapter_name}",
            f"DEFAULT_ADAPTER_PATH={adapter_path}",
            "VLLM_MAX_LORA_RANK=32",
        ]
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Render central-edge-model-service adapter env.")
    parser.add_argument("--adapter-name", required=True)
    parser.add_argument("--adapter-path", required=True)
    args = parser.parse_args()
    print(build_env_payload(args.adapter_name, args.adapter_path))


if __name__ == "__main__":
    main()
```

```python
# model/train/edge_trafficllm_vllm/scripts/evaluate_edge_adapter.py
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import httpx

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from evaluation_utils import score_predictions


def _build_prompt(record: dict[str, str]) -> str:
    instruction = str(record.get("instruction", "")).strip()
    context = str(record.get("input", "")).strip()
    if not context:
        return instruction
    return f"{instruction}\n\nContext:\n{context}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate adapter predictions against contract labels.")
    parser.add_argument("--eval-file", required=True)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--report-file", required=True)
    args = parser.parse_args()

    rows = [
        json.loads(line)
        for line in Path(args.eval_file).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    expected: list[str] = []
    predicted: list[str] = []
    contract_ok: list[bool] = []

    with httpx.Client(timeout=60.0) as client:
        for row in rows:
            gold = json.loads(row["output"])
            expected.append(str(gold["label"]))
            response = client.post(
                f"{args.base_url.rstrip('/')}/v1/chat/completions",
                json={
                    "model": args.model,
                    "messages": [{"role": "user", "content": _build_prompt(row)}],
                    "max_tokens": 256,
                    "temperature": 0,
                },
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            try:
                parsed = json.loads(content)
            except json.JSONDecodeError:
                parsed = {}
            predicted.append(str(parsed.get("label", "Suspicious")))
            contract_ok.append(
                isinstance(parsed.get("evidence_signals"), list)
                and isinstance(parsed.get("rationale"), str)
                and parsed.get("label") is not None
            )

    metrics = score_predictions(
        expected=expected,
        predicted=predicted,
        contract_ok=contract_ok,
    )
    Path(args.report_file).write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
```

```python
# model/train/edge_trafficllm_vllm/scripts/modelscope_train.py
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


TRAIN_WRAPPER = Path("model/train/edge_trafficllm_vllm/scripts/train_edge_adapter.py").resolve()


def build_modelscope_command(*, prepared_dir: str, model_path: str, stage1_adapter: str, output_dir: str) -> list[str]:
    return [
        sys.executable,
        str(TRAIN_WRAPPER),
        "--model-path",
        model_path,
        "--train-file",
        str(Path(prepared_dir) / "train.jsonl"),
        "--validation-file",
        str(Path(prepared_dir) / "eval.jsonl"),
        "--stage1-adapter",
        stage1_adapter,
        "--output-dir",
        output_dir,
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="ModelScope entrypoint for edge adapter training.")
    parser.add_argument("--prepared-dir", required=True)
    parser.add_argument("--model-path", required=True)
    parser.add_argument("--stage1-adapter", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    command = build_modelscope_command(
        prepared_dir=args.prepared_dir,
        model_path=args.model_path,
        stage1_adapter=args.stage1_adapter,
        output_dir=args.output_dir,
    )
    if args.dry_run:
        print(" ".join(command))
        return
    subprocess.run(command, check=True)
```

- [ ] **Step 4: Run tests to verify they pass**

Run:
```bash
rtk proxy uv run --with pytest pytest tests/train_edge_trafficllm_vllm/test_train_and_eval_wrappers.py -q
rtk proxy python3 -m py_compile model/train/edge_trafficllm_vllm/scripts/train_edge_adapter.py model/train/edge_trafficllm_vllm/scripts/evaluate_edge_adapter.py model/train/edge_trafficllm_vllm/scripts/modelscope_train.py model/train/edge_trafficllm_vllm/scripts/render_service_env.py model/train/edge_trafficllm_vllm/evaluation_utils.py
```

Expected: pytest PASS and `py_compile` exits cleanly.

- [ ] **Step 5: Commit**

```bash
rtk proxy git add tests/train_edge_trafficllm_vllm/test_train_and_eval_wrappers.py model/train/edge_trafficllm_vllm/evaluation_utils.py model/train/edge_trafficllm_vllm/scripts
rtk proxy git commit -m "feat: add training and evaluation wrappers"
```

## Task 5: Enable Adapter Loading In The Shared Model Service

**Files:**
- Modify: `central-edge-model-service/app/config.py:7-24`
- Modify: `central-edge-model-service/app/main.py:23-80`
- Modify: `central-edge-model-service/start.sh:4-44`
- Modify: `central-edge-model-service/tests/test_config.py:16-47`
- Modify: `central-edge-model-service/tests/test_proxy.py:38-185`
- Modify: `central-edge-model-service/README.md:15-29`
- Modify: `docker-compose.yml:20-25`
- Modify: `docs/references/deployment.md:83-91`

- [ ] **Step 1: Write the failing tests**

```python
# append to central-edge-model-service/tests/test_config.py
def test_settings_support_default_adapter_path(monkeypatch):
    monkeypatch.setenv("ENABLE_ADAPTERS", "true")
    monkeypatch.setenv("DEFAULT_ADAPTER", "edge-traffic-v1")
    monkeypatch.setenv("DEFAULT_ADAPTER_PATH", "/models/adapter/edge-traffic-v1")
    monkeypatch.setenv("VLLM_MAX_LORA_RANK", "32")
    settings = Settings()
    assert settings.enable_adapters is True
    assert settings.default_adapter == "edge-traffic-v1"
    assert settings.default_adapter_path == "/models/adapter/edge-traffic-v1"
    assert settings.vllm_max_lora_rank == 32
```

```python
# append to central-edge-model-service/tests/test_proxy.py
def test_chat_completions_injects_default_adapter_when_enabled(self):
    with patch.object(main.settings, "enable_adapters", True), \
         patch.object(main.settings, "default_adapter", "edge-traffic-v1"), \
         patch.object(main, "_post_to_vllm", AsyncMock(return_value={"choices": [{"message": {"content": "{}"}}]})) as mocked:
        response = self._post("/v1/chat/completions", json={"messages": [{"role": "user", "content": "hello"}]})
    self.assertEqual(response.status_code, 200)
    forwarded = mocked.await_args.args[0]
    self.assertEqual(forwarded["model"], "edge-traffic-v1")
```

- [ ] **Step 2: Run tests to verify they fail**

Run:
```bash
rtk proxy uv run --with pytest pytest central-edge-model-service/tests/test_config.py central-edge-model-service/tests/test_proxy.py -q
```

Expected: FAIL because `Settings` and proxy code do not yet support adapter path injection.

- [ ] **Step 3: Write minimal implementation**

```python
# central-edge-model-service/app/config.py
class Settings(BaseSettings):
    model_path: str = Field(default="/models/qwen3.5-0.8b", alias="MODEL_PATH")
    model_name: str = Field(default="qwen3.5-0.8b", alias="MODEL_NAME")
    host: str = Field(default="0.0.0.0", alias="HOST")
    port: int = Field(default=8090, alias="PORT")
    api_key: str = Field(default="", alias="API_KEY")
    vllm_base_url: str = Field(default="http://127.0.0.1:8000", alias="VLLM_BASE_URL")
    vllm_gpu_memory_utilization: float = Field(default=0.8, alias="VLLM_GPU_MEMORY_UTILIZATION")
    upstream_timeout_seconds: float = Field(default=60.0, alias="UPSTREAM_TIMEOUT_SECONDS")
    enable_adapters: bool = Field(default=False, alias="ENABLE_ADAPTERS")
    default_adapter: str = Field(default="", alias="DEFAULT_ADAPTER")
    default_adapter_path: str = Field(default="", alias="DEFAULT_ADAPTER_PATH")
    vllm_max_lora_rank: int = Field(default=32, alias="VLLM_MAX_LORA_RANK")
```

```python
# central-edge-model-service/app/main.py
def _prepare_payload_for_upstream(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Request body must be a JSON object")
    forwarded = dict(payload)
    model = str(forwarded.get("model") or "").strip()
    if settings.enable_adapters and settings.default_adapter and (not model or model == settings.model_name):
        forwarded["model"] = settings.default_adapter
    elif not model:
        forwarded["model"] = settings.model_name
    return forwarded


@app.post("/v1/chat/completions")
async def chat_completions(...):
    ...
    payload = _prepare_payload_for_upstream(await request.json())
    body = await _post_to_vllm(payload)
```

```sh
# central-edge-model-service/start.sh
LORA_ARGS=""
if [ "${ENABLE_ADAPTERS:-false}" = "true" ]; then
  LORA_ARGS="--enable-lora --max-lora-rank ${VLLM_MAX_LORA_RANK:-32}"
  if [ -n "${DEFAULT_ADAPTER:-}" ] && [ -n "${DEFAULT_ADAPTER_PATH:-}" ]; then
    LORA_ARGS="$LORA_ARGS --lora-modules ${DEFAULT_ADAPTER}=${DEFAULT_ADAPTER_PATH}"
  fi
fi

vllm serve "${MODEL_PATH}" \
  --host "${VLLM_HOST}" \
  --port "${VLLM_PORT}" \
  --gpu-memory-utilization "${VLLM_GPU_MEMORY_UTILIZATION}" \
  --served-model-name "${MODEL_NAME}" \
  ${LORA_ARGS} &
```

```yaml
# docker-compose.yml
    environment:
      - MODEL_PATH=/models/qwen3.5-0.8b
      - MODEL_NAME=qwen3.5-0.8b
      - VLLM_GPU_MEMORY_UTILIZATION=0.8
      - ENABLE_ADAPTERS=false
      - DEFAULT_ADAPTER=
      - DEFAULT_ADAPTER_PATH=
      - VLLM_MAX_LORA_RANK=32
```

- [ ] **Step 4: Run tests to verify they pass**

Run:
```bash
rtk proxy uv run --with pytest pytest central-edge-model-service/tests/test_config.py central-edge-model-service/tests/test_proxy.py -q
```

Expected: PASS with all service config and proxy tests green.

- [ ] **Step 5: Commit**

```bash
rtk proxy git add central-edge-model-service/app/config.py central-edge-model-service/app/main.py central-edge-model-service/start.sh central-edge-model-service/tests/test_config.py central-edge-model-service/tests/test_proxy.py central-edge-model-service/README.md docker-compose.yml docs/references/deployment.md
rtk proxy git commit -m "feat: load default adapter in central edge model service"
```

## Task 6: Tighten Prompting And Make Guardrails Tunable

**Files:**
- Create: `edge-agent/app/classification_guardrail_policy.py`
- Create: `edge-agent/tests/test_classification_guardrail_policy.py`
- Modify: `edge-agent/app/classification_contract.py:97-109`
- Modify: `edge-agent/app/classification_guardrails.py:18-97`
- Modify: `edge-agent/tests/test_classification_contract.py`
- Modify: `edge-agent/tests/test_classification_guardrails.py`

- [ ] **Step 1: Write the failing tests**

```python
# edge-agent/tests/test_classification_guardrail_policy.py
from app.classification_guardrail_policy import GuardrailPolicy


def test_policy_defaults_match_existing_runtime():
    policy = GuardrailPolicy()
    assert policy.low_confidence_normal_threshold == 0.8
    assert policy.scan_conflict_threshold == 0.7
    assert policy.svm_conflict_threshold == 0.9
```

```python
# append to edge-agent/tests/test_classification_contract.py
def test_prompt_tells_model_to_use_suspicious_when_not_confident():
    prompt = build_classification_prompt(flow_text="dst_port=445", five_tuple={"dst_port": 445})
    assert "If you are not confident enough to return Normal" in prompt
    assert '"evidence_signals"' in prompt
```

- [ ] **Step 2: Run tests to verify they fail**

Run:
```bash
rtk proxy uv run --with pytest pytest edge-agent/tests/test_classification_contract.py edge-agent/tests/test_classification_guardrails.py edge-agent/tests/test_classification_guardrail_policy.py -q
```

Expected: FAIL because the new policy module and stronger prompt contract do not exist yet.

- [ ] **Step 3: Write minimal implementation**

```python
# edge-agent/app/classification_guardrail_policy.py
from dataclasses import dataclass


@dataclass(frozen=True)
class GuardrailPolicy:
    low_confidence_normal_threshold: float = 0.8
    scan_conflict_threshold: float = 0.7
    svm_conflict_threshold: float = 0.9
    smb_conflict_threshold: float = 0.7
```

```python
# edge-agent/app/classification_contract.py
def build_classification_prompt(*, flow_text: str, five_tuple: dict) -> str:
    return (
        "You are a network traffic classifier. Return JSON only. "
        'Use one label from ["Malware","Exploit","C2","Scan","DDoS","Suspicious","Normal"].\n'
        'Output schema: {"label":"...","confidence":0.0,"rationale":"...","evidence_signals":["..."]}\n'
        "If you are not confident enough to return Normal, prefer Suspicious.\n"
        f"Five-tuple: {json.dumps(five_tuple, ensure_ascii=False)}\n"
        f"Flow text: {flow_text}"
    )
```

```python
# edge-agent/app/classification_guardrails.py
from .classification_guardrail_policy import GuardrailPolicy


def apply_guardrails(*, flow: dict, classification: dict, svm_confidence: float | None = None, policy: GuardrailPolicy | None = None) -> dict:
    policy = policy or GuardrailPolicy()
    ...
    low_confidence_normal = (
        llm_raw_label == "Normal"
        and (llm_confidence is None or llm_confidence < policy.low_confidence_normal_threshold)
    )
    if suspicious_smb and low_confidence_normal and (svm_confidence or 0) >= policy.smb_conflict_threshold:
        ...
    if scan_signals and llm_raw_label == "Normal" and (svm_confidence or 0) >= policy.scan_conflict_threshold:
        ...
    if llm_raw_label == "Normal" and (llm_confidence is None or llm_confidence < policy.low_confidence_normal_threshold) and (svm_confidence or 0) >= policy.svm_conflict_threshold:
        ...
```

- [ ] **Step 4: Run tests to verify they pass**

Run:
```bash
rtk proxy uv run --with pytest pytest edge-agent/tests/test_classification_contract.py edge-agent/tests/test_classification_guardrails.py edge-agent/tests/test_classification_guardrail_policy.py -q
```

Expected: PASS with the new policy surface covered by unit tests.

- [ ] **Step 5: Commit**

```bash
rtk proxy git add edge-agent/app/classification_guardrail_policy.py edge-agent/app/classification_contract.py edge-agent/app/classification_guardrails.py edge-agent/tests/test_classification_contract.py edge-agent/tests/test_classification_guardrails.py edge-agent/tests/test_classification_guardrail_policy.py
rtk proxy git commit -m "feat: make edge classification prompt and guardrails tunable"
```

## Task 7: Document The Local Runbook And Comparison Matrix

**Files:**
- Create: `tests/test_dual_optimization_docs.py`
- Modify: `model/train/README.md:1-62`
- Modify: `model/train/docs/project-adaptation-reference.md:1-190`
- Modify: `model/train/edge_trafficllm_vllm/README.md`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_dual_optimization_docs.py
from pathlib import Path


def test_workspace_readme_mentions_local_matrix_and_service_env():
    text = Path("model/train/edge_trafficllm_vllm/README.md").read_text(encoding="utf-8")
    assert "baseline-0" in text
    assert "opt-2" in text
    assert "render_service_env.py" in text
    assert "evaluate_edge_adapter.py" in text
```

- [ ] **Step 2: Run test to verify it fails**

Run:
```bash
rtk proxy uv run --with pytest pytest tests/test_dual_optimization_docs.py -q
```

Expected: FAIL because the workspace README does not yet describe the local matrix.

- [ ] **Step 3: Write minimal implementation**

```markdown
# model/train/edge_trafficllm_vllm/README.md

## Purpose

This workspace builds a contract-aligned adapter for the repo and validates it locally before ModelScope scale-up.

## Local workflow

1. Build train/eval JSONL:
   `rtk proxy python3 model/train/edge_trafficllm_vllm/scripts/prepare_edge_dataset.py --plan model/train/edge_trafficllm_vllm/configs/dataset_plan.json --profile model/train/edge_trafficllm_vllm/configs/local_smoke.json --output-dir model/train/edge_trafficllm_vllm/data/local_smoke`
2. Train adapter:
   `rtk proxy python3 model/train/edge_trafficllm_vllm/scripts/train_edge_adapter.py --model-path model/train/qwen3.5-0.8b --train-file model/train/edge_trafficllm_vllm/data/local_smoke/train.jsonl --validation-file model/train/edge_trafficllm_vllm/data/local_smoke/eval.jsonl --stage1-adapter model/train/qwen3.5-0.8B-traffic_adapter/qwen3.5-traffic-instruction-smoke --output-dir model/train/edge_trafficllm_vllm/artifacts/edge-traffic-v1`
3. Evaluate offline:
   `rtk proxy python3 model/train/edge_trafficllm_vllm/scripts/evaluate_edge_adapter.py --eval-file model/train/edge_trafficllm_vllm/data/local_smoke/eval.jsonl --base-url http://127.0.0.1:8090 --model edge-traffic-v1 --report-file model/train/edge_trafficllm_vllm/reports/local_smoke_edge-traffic-v1.json`
4. Render service env:
   `rtk proxy python3 model/train/edge_trafficllm_vllm/scripts/render_service_env.py --adapter-name edge-traffic-v1 --adapter-path /models/adapter/edge-traffic-v1`

## Comparison matrix

- `baseline-0`: base model only
- `baseline-1`: adapter + minimal runtime wiring
- `opt-1`: adapter + prompt alignment
- `opt-2`: adapter + prompt alignment + guardrail calibration
```

- [ ] **Step 4: Run test to verify it passes**

Run:
```bash
rtk proxy uv run --with pytest pytest tests/test_dual_optimization_docs.py -q
```

Expected: PASS with `1 passed`.

- [ ] **Step 5: Commit**

```bash
rtk proxy git add tests/test_dual_optimization_docs.py model/train/README.md model/train/docs/project-adaptation-reference.md model/train/edge_trafficllm_vllm/README.md
rtk proxy git commit -m "docs: add local dual optimization runbook"
```

## Plan Self-Review

### Spec Coverage

- Training-side data reconstruction: covered by Tasks 2 and 3.
- Local train/eval loop: covered by Task 4.
- Service adapter loading and runtime JSON path: covered by Task 5.
- Project-side prompt and guardrail tuning: covered by Task 6.
- Local comparison matrix and runbook: covered by Task 7.

No uncovered first-phase spec requirement remains.

### Placeholder Scan

- No unresolved `TODO`, `TBD`, or "implement later" markers remain in this plan.
- Existing repo task codes from TrafficLLM are intentionally not reused as placeholders in the plan text.

### Type And Naming Consistency

- The plan consistently uses `edge_trafficllm_vllm` as the local workspace.
- The runtime env surface is consistently named `DEFAULT_ADAPTER_PATH` and `VLLM_MAX_LORA_RANK`.
- The tunable guardrail object is consistently named `GuardrailPolicy`.
