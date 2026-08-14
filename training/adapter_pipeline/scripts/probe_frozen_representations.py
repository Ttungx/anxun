from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import time
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from training.adapter_pipeline.evaluation import score_predictions
from training.adapter_pipeline.trainer import sha256_file, validate_package_versions


def select_rows_per_label(
    rows: list[dict[str, Any]],
    *,
    labels: list[str],
    rows_per_label: int,
) -> list[dict[str, Any]]:
    if rows_per_label <= 0:
        raise ValueError("rows_per_label must be positive")
    selected: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    for row in rows:
        label = str(row["source_label"])
        if label in labels and counts[label] < rows_per_label:
            selected.append(row)
            counts[label] += 1
    missing = {label: rows_per_label - counts[label] for label in labels if counts[label] < rows_per_label}
    if missing:
        raise ValueError(f"Not enough rows for frozen representation probe: {missing}")
    return selected


def classification_metrics(
    *,
    expected: list[str],
    predicted: list[str],
    labels: list[str],
    benign_labels: list[str],
) -> dict[str, Any]:
    report = score_predictions(
        expected=expected,
        predicted=predicted,
        contract_ok=[True] * len(expected),
        label_universe=labels,
        benign_labels=benign_labels,
    )
    report["prediction_counts"] = dict(sorted(Counter(predicted).items()))
    return report


def rich_observation_features(payload: dict[str, Any], *, max_packets: int = 10) -> tuple[float, ...]:
    """Flatten only existing FlowObservationV2 allowlisted, identity-free fields."""
    header = payload["flow_header"]
    protocol = str(header.get("l4_protocol", "")).upper()
    values: list[float] = [
        float(protocol == "TCP"),
        float(protocol == "UDP"),
        float(protocol not in {"TCP", "UDP"}),
        float(header.get("originator_role") == "first_observed"),
        float(header.get("packet_count") or 0),
        float(header.get("total_bytes") or 0),
        float(header.get("duration_us") or 0),
        float(bool(header.get("truncated"))),
    ]
    packets = list(payload.get("packets", []))[:max_packets]
    for index in range(max_packets):
        packet = packets[index] if index < len(packets) else {}
        direction = str(packet.get("direction", "unknown"))
        flags = str(packet.get("tcp_flags") or "")
        values.extend(
            [
                float(index < len(packets)),
                float(direction == "o2r"),
                float(direction == "r2o"),
                float(direction == "unknown"),
                float(packet.get("frame_length") or 0),
                float(packet.get("ip_length") or 0),
                float(packet.get("transport_payload_length") or 0),
                float(packet.get("delta_us") or 0),
                float("S" in flags),
                float("A" in flags),
                float("P" in flags),
                float("F" in flags),
                float("R" in flags),
                float(packet.get("tcp_window") or 0),
                float(packet.get("transport_header_length") or 0),
                float(packet.get("udp_length") or 0),
                float(len(packet.get("missing_fields", []))),
            ]
        )
    values.append(float(len(payload.get("protocol_facts", []))))
    values.append(float(len(payload.get("missing_fields", []))))
    return tuple(values)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compare frozen MiniCPM and identity-free numeric representations on USTC labels."
    )
    parser.add_argument("--model-path")
    parser.add_argument(
        "--feature-source",
        choices=("minicpm_last_token", "tanwei_svm_v1", "tanwei_rich_v2"),
        default="minicpm_last_token",
    )
    parser.add_argument("--prepared-dir", required=True)
    parser.add_argument("--task-config", required=True)
    parser.add_argument("--report-file", required=True)
    parser.add_argument("--train-rows-per-label", type=int, default=20)
    parser.add_argument("--validation-rows-per-label", type=int, default=20)
    parser.add_argument("--evaluation-split", choices=("validation", "test"), default="validation")
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--head-steps", type=int, default=400)
    parser.add_argument("--head-learning-rate", type=float, default=0.03)
    parser.add_argument("--head-weight-decay", type=float, default=0.001)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--head-seeds", default="42")
    parser.add_argument("--head-type", choices=("linear", "mlp"), default="linear")
    parser.add_argument("--head-hidden-dim", type=int, default=128)
    parser.add_argument("--head-device", choices=("auto", "cpu", "cuda"), default="auto")
    args = parser.parse_args()
    if not 1 <= args.batch_size <= 4:
        raise ValueError("batch-size must be between 1 and 4 for the local frozen probe")
    if not 10 <= args.head_steps <= 2000:
        raise ValueError("head-steps must be between 10 and 2000")
    head_seeds = [int(value.strip()) for value in args.head_seeds.split(",") if value.strip()]
    if not head_seeds or len(set(head_seeds)) != len(head_seeds):
        raise ValueError("head-seeds must contain one or more unique integers")
    if args.head_type == "mlp" and not 16 <= args.head_hidden_dim <= 512:
        raise ValueError("head-hidden-dim must be between 16 and 512")

    import torch

    cuda_available = torch.cuda.is_available() and torch.cuda.device_count() > 0
    if args.feature_source == "minicpm_last_token":
        if not args.model_path:
            raise ValueError("--model-path is required for minicpm_last_token")
        if not cuda_available:
            raise RuntimeError("Frozen representation probe requires CUDA.")
        validate_package_versions()
    if args.head_device == "cuda" and not cuda_available:
        raise RuntimeError("--head-device=cuda requires CUDA")
    torch.manual_seed(args.seed)
    if cuda_available:
        torch.cuda.manual_seed_all(args.seed)

    model_path = Path(args.model_path).resolve() if args.model_path else None
    prepared_dir = Path(args.prepared_dir).resolve()
    task_path = Path(args.task_config).resolve()
    task = json.loads(task_path.read_text(encoding="utf-8"))
    labels = [str(label) for label in task["labels"]]
    malware_labels = frozenset(str(label) for label in task["malware_labels"])
    benign_labels = [str(label) for label in task["benign_application_labels"]]

    def load_split(name: str, rows_per_label: int) -> list[dict[str, Any]]:
        rows = [
            json.loads(line)
            for line in (prepared_dir / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        return select_rows_per_label(rows, labels=labels, rows_per_label=rows_per_label)

    train_rows = load_split("train", args.train_rows_per_label)
    validation_rows = load_split(args.evaluation_split, args.validation_rows_per_label)
    extraction_started = time.perf_counter()
    if cuda_available:
        torch.cuda.reset_peak_memory_stats()

    def extract_minicpm(rows: list[dict[str, Any]]) -> torch.Tensor:
        vectors: list[torch.Tensor] = []
        for start in range(0, len(rows), args.batch_size):
            batch = rows[start : start + args.batch_size]
            token_rows = [
                tokenizer.apply_chat_template(
                    row["messages"][:-1],
                    tokenize=True,
                    add_generation_prompt=True,
                    enable_thinking=False,
                    return_dict=True,
                )["input_ids"]
                for row in batch
            ]
            width = max(len(ids) for ids in token_rows)
            input_ids = torch.full(
                (len(batch), width),
                int(tokenizer.pad_token_id),
                dtype=torch.long,
                device="cuda",
            )
            attention_mask = torch.zeros_like(input_ids)
            for index, ids in enumerate(token_rows):
                input_ids[index, : len(ids)] = torch.tensor(ids, device="cuda")
                attention_mask[index, : len(ids)] = 1
            with torch.inference_mode():
                hidden = backbone(
                    input_ids=input_ids,
                    attention_mask=attention_mask,
                    use_cache=False,
                    return_dict=True,
                ).last_hidden_state
            last_indices = attention_mask.sum(dim=1) - 1
            pooled = hidden[torch.arange(len(batch), device="cuda"), last_indices]
            vectors.append(pooled.float().cpu())
            del hidden, pooled, input_ids, attention_mask
        return torch.cat(vectors, dim=0)

    def extract_svm(rows: list[dict[str, Any]]) -> torch.Tensor:
        from tanwei_traffic.schema import (
            FlowHeaderV2,
            FlowObservationV2,
            PacketObservationV2,
            ProtocolFact,
        )
        from tanwei_traffic.views import to_svm_feature_view

        vectors: list[tuple[float, ...]] = []
        for row in rows:
            payload = row["observation"]
            observation = FlowObservationV2(
                sample_id=str(payload["sample_id"]),
                task_id=str(payload["task_id"]),
                source_dataset=str(payload["source_dataset"]),
                source_label=str(payload["source_label"]),
                label_provenance=str(payload["label_provenance"]),
                capture_identity_kind=payload["capture_identity_kind"],
                capture_identity=payload.get("capture_identity"),
                flow_identity=str(payload["flow_identity"]),
                flow_header=FlowHeaderV2(**payload["flow_header"]),
                packets=tuple(PacketObservationV2(**packet) for packet in payload["packets"]),
                protocol_facts=tuple(ProtocolFact(**fact) for fact in payload.get("protocol_facts", [])),
                missing_fields=tuple(payload.get("missing_fields", [])),
                schema_version=str(payload["schema_version"]),
            )
            vectors.append(to_svm_feature_view(observation).values)
        return torch.tensor(vectors, dtype=torch.float32)

    def extract_rich(rows: list[dict[str, Any]]) -> torch.Tensor:
        return torch.tensor(
            [rich_observation_features(row["observation"]) for row in rows],
            dtype=torch.float32,
        )

    model = None
    backbone = None
    if args.feature_source == "minicpm_last_token":
        from transformers import AutoModelForCausalLM, AutoTokenizer

        assert model_path is not None
        tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=False, use_fast=True)
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token
        model = AutoModelForCausalLM.from_pretrained(
            model_path,
            trust_remote_code=False,
            dtype=torch.bfloat16,
            attn_implementation="sdpa",
        ).cuda().eval()
        backbone = getattr(model, "model", None)
        if backbone is None:
            raise RuntimeError("MiniCPM causal LM does not expose its frozen backbone as model.model")
        train_features = extract_minicpm(train_rows)
        validation_features = extract_minicpm(validation_rows)
    elif args.feature_source == "tanwei_svm_v1":
        train_features = extract_svm(train_rows)
        validation_features = extract_svm(validation_rows)
    else:
        train_features = extract_rich(train_rows)
        validation_features = extract_rich(validation_rows)
    extraction_seconds = time.perf_counter() - extraction_started
    if model is not None:
        del model, backbone
        torch.cuda.empty_cache()

    mean = train_features.mean(dim=0, keepdim=True)
    std = train_features.std(dim=0, keepdim=True).clamp_min(1e-5)
    device = (
        "cuda"
        if args.head_device == "cuda"
        or (args.head_device == "auto" and cuda_available)
        else "cpu"
    )
    train_features = ((train_features - mean) / std).to(device)
    validation_features = ((validation_features - mean) / std).to(device)

    def fit_head(
        *,
        train_targets: list[int],
        validation_targets: list[int],
        class_names: list[str],
        benign: list[str],
        head_seed: int,
    ) -> dict[str, Any]:
        torch.manual_seed(head_seed)
        head = (
            torch.nn.Linear(train_features.shape[1], len(class_names))
            if args.head_type == "linear"
            else torch.nn.Sequential(
                torch.nn.Linear(train_features.shape[1], args.head_hidden_dim),
                torch.nn.GELU(),
                torch.nn.Linear(args.head_hidden_dim, len(class_names)),
            )
        ).to(device)
        optimizer = torch.optim.AdamW(
            head.parameters(),
            lr=args.head_learning_rate,
            weight_decay=args.head_weight_decay,
        )
        targets = torch.tensor(train_targets, dtype=torch.long, device=device)
        initial_loss: float | None = None
        final_loss = 0.0
        head.train()
        for _ in range(args.head_steps):
            optimizer.zero_grad(set_to_none=True)
            loss = torch.nn.functional.cross_entropy(head(train_features), targets)
            if initial_loss is None:
                initial_loss = float(loss.detach().cpu())
            loss.backward()
            optimizer.step()
            final_loss = float(loss.detach().cpu())
        head.eval()
        with torch.inference_mode():
            train_prediction_ids = head(train_features).argmax(dim=-1).cpu().tolist()
            validation_prediction_ids = head(validation_features).argmax(dim=-1).cpu().tolist()
        expected = [class_names[index] for index in validation_targets]
        predicted = [class_names[index] for index in validation_prediction_ids]
        train_accuracy = sum(
            int(observed == inferred)
            for observed, inferred in zip(train_targets, train_prediction_ids)
        ) / len(train_targets)
        return {
            "seed": head_seed,
            "parameter_count": sum(parameter.numel() for parameter in head.parameters()),
            "initial_loss": initial_loss,
            "final_loss": final_loss,
            "train_accuracy": train_accuracy,
            "validation": classification_metrics(
                expected=expected,
                predicted=predicted,
                labels=class_names,
                benign_labels=benign,
            ),
        }

    def fit_head_runs(
        *,
        train_targets: list[int],
        validation_targets: list[int],
        class_names: list[str],
        benign: list[str],
    ) -> dict[str, Any]:
        runs = [
            fit_head(
                train_targets=train_targets,
                validation_targets=validation_targets,
                class_names=class_names,
                benign=benign,
                head_seed=head_seed,
            )
            for head_seed in head_seeds
        ]
        accuracies = [float(run["validation"]["accuracy"]) for run in runs]
        macro_f1_values = [float(run["validation"]["macro_f1"]) for run in runs]
        return {
            "runs": runs,
            "summary": {
                "run_count": len(runs),
                "accuracy_mean": sum(accuracies) / len(accuracies),
                "accuracy_min": min(accuracies),
                "accuracy_max": max(accuracies),
                "macro_f1_mean": sum(macro_f1_values) / len(macro_f1_values),
                "macro_f1_min": min(macro_f1_values),
                "macro_f1_max": max(macro_f1_values),
            },
        }

    label_to_index = {label: index for index, label in enumerate(labels)}
    train_twenty = [label_to_index[str(row["source_label"])] for row in train_rows]
    validation_twenty = [label_to_index[str(row["source_label"])] for row in validation_rows]
    binary_names = ["Malware", "Normal"]
    train_binary = [0 if str(row["source_label"]) in malware_labels else 1 for row in train_rows]
    validation_binary = [0 if str(row["source_label"]) in malware_labels else 1 for row in validation_rows]

    twenty_way_report = fit_head_runs(
        train_targets=train_twenty,
        validation_targets=validation_twenty,
        class_names=labels,
        benign=benign_labels,
    )
    malware_normal_report = fit_head_runs(
        train_targets=train_binary,
        validation_targets=validation_binary,
        class_names=binary_names,
        benign=["Normal"],
    )
    peak_vram_bytes = torch.cuda.max_memory_allocated() if cuda_available else 0

    report = {
        "schema_version": "tanwei-representation-comparator/v2",
        "model_config_sha256": (
            sha256_file(model_path / "config.json") if model_path is not None else None
        ),
        "dataset_manifest_sha256": sha256_file(prepared_dir / "manifest.json"),
        "task_config_sha256": sha256_file(task_path),
        "gpu": torch.cuda.get_device_name(0) if cuda_available else None,
        "feature_source": args.feature_source,
        "train_rows": len(train_rows),
        "validation_rows": len(validation_rows),
        "evaluation_split": args.evaluation_split,
        "train_rows_per_label": args.train_rows_per_label,
        "validation_rows_per_label": args.validation_rows_per_label,
        "feature_dim": int(train_features.shape[1]),
        "pooling": (
            "last_non_padding_prompt_token"
            if args.feature_source == "minicpm_last_token"
            else (
                "tanwei.svm-features/v1"
                if args.feature_source == "tanwei_svm_v1"
                else "flow-observation-v2-fixed-packet-flattening"
            )
        ),
        "extraction_seconds": round(extraction_seconds, 3),
        "peak_vram_bytes": peak_vram_bytes,
        "head_steps": args.head_steps,
        "head_learning_rate": args.head_learning_rate,
        "head_weight_decay": args.head_weight_decay,
        "head_type": args.head_type,
        "head_hidden_dim": args.head_hidden_dim if args.head_type == "mlp" else None,
        "head_device": device,
        "feature_extraction_seed": args.seed,
        "head_seeds": head_seeds,
        "twenty_way": twenty_way_report,
        "malware_normal": malware_normal_report,
        "evidence_limit": (
            "Frozen same-source proxy-group-isolated probe only; no capture-isolated or production claim."
        ),
    }
    output = Path(args.report_file)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "train_rows": report["train_rows"],
                "validation_rows": report["validation_rows"],
                "feature_dim": report["feature_dim"],
                "feature_source": report["feature_source"],
                "extraction_seconds": report["extraction_seconds"],
                "peak_vram_bytes": report["peak_vram_bytes"],
                "evaluation_split": report["evaluation_split"],
                "head_seeds": report["head_seeds"],
                "twenty_way_summary": report["twenty_way"]["summary"],
                "twenty_way_runs": [
                    {
                        "seed": run["seed"],
                        "train_accuracy": run["train_accuracy"],
                        "validation_accuracy": run["validation"]["accuracy"],
                        "validation_macro_f1": run["validation"]["macro_f1"],
                        "prediction_counts": run["validation"]["prediction_counts"],
                    }
                    for run in report["twenty_way"]["runs"]
                ],
                "binary_summary": report["malware_normal"]["summary"],
                "binary_runs": [
                    {
                        "seed": run["seed"],
                        "train_accuracy": run["train_accuracy"],
                        "validation_accuracy": run["validation"]["accuracy"],
                        "validation_macro_f1": run["validation"]["macro_f1"],
                        "per_label": run["validation"]["per_label"],
                    }
                    for run in report["malware_normal"]["runs"]
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
