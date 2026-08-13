from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Protocol

from .package_verifier import VerifiedPackage


class RuntimeUnavailable(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class SeqClsEngine(Protocol):
    def classify_view(self, view_text: str) -> list[float]:
        """Return per-label logits. Must not invent a verdict."""


@dataclass
class UnloadedEngine:
    reason: str = "weights_not_loaded"

    def classify_view(self, view_text: str) -> list[float]:
        raise RuntimeUnavailable("WEIGHTS_NOT_LOADED", self.reason)


@dataclass
class StubEngine:
    labels: tuple[str, ...]
    preferred_label: str = "Gmail"

    def classify_view(self, view_text: str) -> list[float]:
        if not view_text.strip():
            raise RuntimeUnavailable("EMPTY_VIEW", "materialized view is empty")
        logits = [-1.0] * len(self.labels)
        if self.preferred_label in self.labels:
            logits[self.labels.index(self.preferred_label)] = 3.0
        elif logits:
            logits[0] = 3.0
        return logits


def softmax(logits: list[float]) -> list[float]:
    if not logits:
        raise RuntimeUnavailable("EMPTY_LOGITS", "engine returned no logits")
    if any(not math.isfinite(value) for value in logits):
        raise RuntimeUnavailable("NON_FINITE_LOGITS", "engine returned a non-finite logit")
    peak = max(logits)
    exps = [math.exp(value - peak) for value in logits]
    total = sum(exps)
    if not math.isfinite(total) or total <= 0:
        raise RuntimeUnavailable("NON_FINITE_SOFTMAX", "softmax denominator is not finite")
    return [value / total for value in exps]


def prediction_from_logits(
    logits: list[float],
    *,
    labels: tuple[str, ...],
) -> tuple[str, dict[str, float], float]:
    if len(logits) != len(labels):
        raise RuntimeUnavailable("LABEL_COUNT_MISMATCH", "logit count does not match package labels")
    probabilities = softmax(logits)
    best_index = max(range(len(labels)), key=lambda index: probabilities[index])
    label_probabilities = {
        label: float(probabilities[index]) for index, label in enumerate(labels)
    }
    return labels[best_index], label_probabilities, float(probabilities[best_index])


def try_load_torch_engine(package: VerifiedPackage, *, base_model_path: str, device: str) -> SeqClsEngine:
    if not base_model_path:
        raise RuntimeUnavailable("BASE_MODEL_MISSING", "SEQCLS_BASE_MODEL_PATH is empty")
    try:
        import torch
        from peft import PeftModel
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
    except ImportError as exc:
        raise RuntimeUnavailable("TORCH_UNAVAILABLE", f"SEQ_CLS runtime dependencies missing: {exc}") from exc

    from training.adapter_pipeline.discriminative_adapter import configure_classification_head

    resolved_device = device
    if device == "auto":
        resolved_device = "cuda" if torch.cuda.is_available() else "cpu"
    labels = package.labels
    tokenizer = AutoTokenizer.from_pretrained(base_model_path, trust_remote_code=False, use_fast=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"
    dtype = torch.bfloat16 if resolved_device == "cuda" else torch.float32
    base = AutoModelForSequenceClassification.from_pretrained(
        base_model_path,
        trust_remote_code=False,
        dtype=dtype,
        attn_implementation="sdpa",
        num_labels=len(labels),
        id2label={index: label for index, label in enumerate(labels)},
        label2id={label: index for index, label in enumerate(labels)},
    )
    configure_classification_head(base, num_labels=len(labels), bias=True)
    model = PeftModel.from_pretrained(package.adapter_dir, is_trainable=False)
    if resolved_device == "cuda":
        model = model.cuda()
    model.eval()

    class TorchEngine:
        def classify_view(self, view_text: str) -> list[float]:
            encoded = tokenizer(
                view_text,
                return_tensors="pt",
                truncation=True,
                max_length=2048,
            )
            if resolved_device == "cuda":
                encoded = {key: value.cuda() for key, value in encoded.items()}
            with torch.inference_mode():
                logits = model(**encoded, use_cache=False).logits[0]
            if not torch.isfinite(logits).all():
                raise RuntimeUnavailable("NON_FINITE_LOGITS", "torch engine produced non-finite logits")
            return [float(value) for value in logits.detach().cpu().tolist()]

    return TorchEngine()
