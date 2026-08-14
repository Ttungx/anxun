from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys
import time

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from training.adapter_pipeline.serializer import TRAIN_CHAT_TEMPLATE
from training.adapter_pipeline.source_identity import source_identity_sha256
from training.adapter_pipeline.trainer import (
    EXPECTED_BASE_IDENTITY_SHA256,
    validate_package_versions,
    validate_profile_execution_status,
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_manifest_group_isolation(manifest: dict[str, object]) -> dict[str, int]:
    overlap = manifest.get("group_overlap")
    if isinstance(overlap, dict):
        normalized = {str(name): int(value) for name, value in overlap.items()}
        required = {"train_validation", "train_test", "validation_test"}
        if set(normalized) != required or any(normalized.values()):
            raise RuntimeError(f"Prepared dataset has split group overlap: {normalized}")
        return normalized
    legacy = int(manifest.get("train_eval_group_overlap", -1))
    if legacy != 0:
        raise RuntimeError("Prepared dataset has train/eval group overlap.")
    return {"train_eval": legacy}


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate MiniCPM5 data/template/model without optimizer steps.")
    parser.add_argument("--profile", required=True)
    parser.add_argument("--prepared-dir", required=True)
    parser.add_argument("--model-path", required=True)
    parser.add_argument("--report-file", required=True)
    parser.add_argument("--load-model", action="store_true")
    parser.add_argument("--quota-hours-remaining", type=float)
    args = parser.parse_args()

    profile_path = Path(args.profile).resolve()
    prepared_dir = Path(args.prepared_dir).resolve()
    model_path = Path(args.model_path).resolve()
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    validate_profile_execution_status(profile)

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from trl.chat_template_utils import is_chat_template_stop_token_trained

    packages = validate_package_versions()
    rows = [
        json.loads(line)
        for line in (prepared_dir / "train.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not rows:
        raise ValueError("Prepared training dataset is empty.")

    tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=False, use_fast=True)
    native_chat_template = tokenizer.chat_template or ""
    original_template_hash = hashlib.sha256(native_chat_template.encode()).hexdigest()
    if not native_chat_template:
        raise RuntimeError("MiniCPM5 base tokenizer is missing its native runtime chat template")
    tokenizer.chat_template = TRAIN_CHAT_TEMPLATE
    lengths: list[int] = []
    assistant_tokens: list[int] = []
    runtime_prompt_parity = 0
    for row in rows:
        tokenizer.chat_template = native_chat_template
        runtime_prompt = tokenizer.apply_chat_template(
            row["messages"][:-1],
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        tokenizer.chat_template = TRAIN_CHAT_TEMPLATE
        training_prompt = tokenizer.apply_chat_template(
            row["messages"][:-1],
            tokenize=False,
            add_generation_prompt=True,
        )
        if training_prompt != runtime_prompt:
            raise RuntimeError("Training and runtime no-think prompt prefixes differ")
        runtime_prompt_parity += 1
        encoded = tokenizer.apply_chat_template(
            row["messages"],
            tokenize=True,
            return_dict=True,
            return_assistant_tokens_mask=True,
        )
        lengths.append(len(encoded["input_ids"]))
        assistant_tokens.append(sum(encoded.get("assistant_masks", [])))
    if min(assistant_tokens) <= 0:
        raise RuntimeError("At least one row has no assistant loss tokens.")
    if not is_chat_template_stop_token_trained(tokenizer):
        raise RuntimeError("Training template does not include the assistant stop token in the loss mask.")
    max_length = int(profile["training"]["max_length"])
    over_max_length = sum(length > max_length for length in lengths)
    if over_max_length:
        raise RuntimeError(
            f"{over_max_length} prepared rows exceed max_length={max_length}; "
            "field-aware truncation must happen before training"
        )
    manifest = json.loads((prepared_dir / "manifest.json").read_text(encoding="utf-8"))
    group_overlap = validate_manifest_group_isolation(manifest)
    if profile["environment"] == "modelscope_a10_24gb" and args.quota_hours_remaining is None:
        raise RuntimeError("Cloud preflight requires --quota-hours-remaining.")

    batch_size = int(profile["training"]["per_device_train_batch_size"])
    sorted_lengths = sorted(lengths)
    padded_tokens = 0
    real_tokens = sum(sorted_lengths)
    for start in range(0, len(sorted_lengths), batch_size):
        batch = sorted_lengths[start : start + batch_size]
        padded_tokens += max(batch) * len(batch)
    padding_ratio = 1.0 - (real_tokens / padded_tokens) if padded_tokens else 0.0

    try:
        nvidia_smi = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=driver_version,name,memory.total",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        nvidia_smi = "unavailable"

    model_config = json.loads((model_path / "config.json").read_text(encoding="utf-8"))
    if model_config.get("model_type") != "llama" or model_config.get("architectures") != ["LlamaForCausalLM"]:
        raise RuntimeError("Unexpected MiniCPM5 architecture metadata.")

    identity_names = [
        "config.json",
        "generation_config.json",
        "chat_template.jinja",
        "special_tokens_map.json",
        "tokenizer_config.json",
        "tokenizer.json",
        "model.safetensors.index.json",
    ]
    identity_paths = [model_path / name for name in identity_names]
    identity_paths.extend(sorted(model_path.glob("model-*.safetensors")))
    missing_identity = [str(path) for path in identity_paths if not path.exists()]
    if missing_identity:
        raise FileNotFoundError(f"Incomplete MiniCPM5 base artifact: {missing_identity}")
    base_artifact_hashes = {path.name: _sha256(path) for path in identity_paths}
    base_identity_sha256 = hashlib.sha256(
        json.dumps(base_artifact_hashes, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    if base_identity_sha256 != EXPECTED_BASE_IDENTITY_SHA256:
        raise RuntimeError(
            f"Base artifact identity mismatch: expected {EXPECTED_BASE_IDENTITY_SHA256}, "
            f"got {base_identity_sha256}"
        )

    load_report: dict[str, object] = {"executed": False}
    if args.load_model:
        if not torch.cuda.is_available():
            raise RuntimeError("--load-model requires CUDA.")
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats()
        started = time.perf_counter()
        model = AutoModelForCausalLM.from_pretrained(
            model_path,
            trust_remote_code=False,
            dtype=torch.bfloat16,
            attn_implementation="sdpa",
        ).cuda()
        probe_index = min(range(len(rows)), key=lambda index: lengths[index])
        probe_encoding = tokenizer.apply_chat_template(
            rows[probe_index]["messages"][:-1],
            tokenize=True,
            add_generation_prompt=True,
            return_tensors="pt",
            return_dict=True,
        )
        probe = probe_encoding["input_ids"][:, : int(profile["training"]["max_length"])]
        with torch.inference_mode():
            logits = model(input_ids=probe.cuda(), use_cache=False).logits
        load_report = {
            "executed": True,
            "elapsed_seconds": round(time.perf_counter() - started, 3),
            "peak_vram_bytes": torch.cuda.max_memory_allocated(),
            "logits_shape": list(logits.shape),
            "probe_row": probe_index,
            "probe_full_length": lengths[probe_index],
        }
        del model, logits, probe
        torch.cuda.empty_cache()

    report = {
        "schema_version": "tanwei-training-preflight/v1",
        "profile": profile["profile"],
        "profile_sha256": _sha256(profile_path),
        "training_source_identity_sha256": source_identity_sha256(),
        "dataset_manifest_sha256": _sha256(prepared_dir / "manifest.json"),
        "group_overlap": group_overlap,
        "model_config_sha256": _sha256(model_path / "config.json"),
        "base_identity_sha256": base_identity_sha256,
        "base_artifact_hashes": base_artifact_hashes,
        "original_chat_template_sha256": original_template_hash,
        "training_chat_template_sha256": hashlib.sha256(TRAIN_CHAT_TEMPLATE.encode()).hexdigest(),
        "rows": len(rows),
        "token_lengths": {
            "min": min(lengths),
            "median": statistics.median(lengths),
            "max": max(lengths),
            "over_max_length": over_max_length,
        },
        "estimated_grouped_padding_ratio": round(padding_ratio, 6),
        "assistant_tokens": {"min": min(assistant_tokens), "max": max(assistant_tokens)},
        "assistant_stop_token_trained": True,
        "runtime_prompt_parity_rows": runtime_prompt_parity,
        "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        "gpu_total_memory_bytes": torch.cuda.get_device_properties(0).total_memory if torch.cuda.is_available() else 0,
        "nvidia_smi": nvidia_smi,
        "python": sys.version,
        "cuda_runtime": torch.version.cuda,
        "quota_hours_remaining": args.quota_hours_remaining,
        "packages": packages,
        "model_load_forward": load_report,
    }
    report_path = Path(args.report_file)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
