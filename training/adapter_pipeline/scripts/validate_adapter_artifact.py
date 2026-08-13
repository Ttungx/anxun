from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from training.adapter_pipeline.serializer import TRAIN_CHAT_TEMPLATE
from training.adapter_pipeline.trainer import LORA_TARGET_MODULES, sha256_file


def main() -> None:
    parser = argparse.ArgumentParser(description="Reload a standalone MiniCPM5 LoRA artifact and run one forward.")
    parser.add_argument("--model-path", required=True)
    parser.add_argument("--adapter-path", required=True)
    parser.add_argument("--prepared-dir", required=True)
    parser.add_argument("--report-file", required=True)
    args = parser.parse_args()

    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    if not torch.cuda.is_available():
        raise RuntimeError("Adapter artifact validation requires CUDA.")
    model_path = Path(args.model_path).resolve()
    adapter_path = Path(args.adapter_path).resolve()
    rows = [
        json.loads(line)
        for line in (Path(args.prepared_dir) / "train.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=False, use_fast=True)
    tokenizer.chat_template = TRAIN_CHAT_TEMPLATE
    encoded_rows = []
    for row in rows:
        encoded = tokenizer.apply_chat_template(
            row["messages"][:-1], tokenize=True, add_generation_prompt=True, return_dict=True
        )
        encoded_rows.append(encoded["input_ids"])
    probe_index = min(range(len(rows)), key=lambda index: len(encoded_rows[index]))
    input_ids = torch.tensor([encoded_rows[probe_index]], dtype=torch.long, device="cuda")

    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats()
    started = time.perf_counter()
    base = AutoModelForCausalLM.from_pretrained(
        model_path,
        trust_remote_code=False,
        dtype=torch.bfloat16,
        attn_implementation="sdpa",
    )
    model = PeftModel.from_pretrained(base, adapter_path, is_trainable=False).cuda().eval()
    with torch.inference_mode():
        last_logits = model(input_ids=input_ids, use_cache=False).logits[:, -1, :]
    if not bool(torch.isfinite(last_logits).all()):
        raise RuntimeError("Reloaded adapter produced non-finite logits.")

    adapter_config = json.loads((adapter_path / "adapter_config.json").read_text(encoding="utf-8"))
    actual_targets = sorted(adapter_config.get("target_modules", []))
    if actual_targets != sorted(LORA_TARGET_MODULES):
        raise RuntimeError(f"Unexpected LoRA target modules: {actual_targets}")
    report = {
        "schema_version": "tanwei-adapter-artifact-validation/v1",
        "model_config_sha256": sha256_file(model_path / "config.json"),
        "adapter_config_sha256": sha256_file(adapter_path / "adapter_config.json"),
        "adapter_weights_sha256": sha256_file(adapter_path / "adapter_model.safetensors"),
        "training_template_sha256": hashlib.sha256(TRAIN_CHAT_TEMPLATE.encode()).hexdigest(),
        "gpu": torch.cuda.get_device_name(0),
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "peak_vram_bytes": torch.cuda.max_memory_allocated(),
        "probe_tokens": int(input_ids.shape[1]),
        "logits_finite": True,
        "target_modules": actual_targets,
    }
    report_path = Path(args.report_file)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
