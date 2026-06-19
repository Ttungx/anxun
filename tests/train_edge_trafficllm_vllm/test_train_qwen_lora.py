from __future__ import annotations

from importlib import import_module
import json
from pathlib import Path
import sys
from types import ModuleType


REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _load_module():
    sys.modules.pop("training.train.new_tun.train.train_qwen_lora", None)
    return import_module("training.train.new_tun.train.train_qwen_lora")


class FakeTokenizer:
    def __init__(self, *, chat_template: str = "template-a"):
        self.name_or_path = "/models/qwen3.5-0.8b"
        self.chat_template = chat_template
        self.special_tokens_map = {"eos_token": "</s>"}
        self.vocab_size = 32000

    def get_added_vocab(self):
        return {}

    def apply_chat_template(self, messages, tokenize=False, add_generation_prompt=False):
        text = "\n".join(f"{message['role']}:{message['content']}" for message in messages)
        if add_generation_prompt:
            text += "\nassistant:"
        return text

    def encode(self, text, add_special_tokens=False):
        del add_special_tokens
        return [index + 1 for index, _ in enumerate(text)]


class FakeDataset:
    def __init__(self, rows):
        self.rows = list(rows)

    @classmethod
    def from_generator(cls, generator_fn):
        return cls(list(generator_fn()))

    def save_to_disk(self, path: str):
        target = Path(path)
        target.mkdir(parents=True, exist_ok=True)
        (target / "rows.json").write_text(json.dumps(self.rows), encoding="utf-8")

    def __len__(self):
        return len(self.rows)


def _install_fake_datasets(monkeypatch, *, broken_cache_dirs: set[str] | None = None):
    broken_cache_dirs = broken_cache_dirs or set()
    fake_module = ModuleType("datasets")
    fake_module.Dataset = FakeDataset

    def load_from_disk(path: str):
        if path in broken_cache_dirs:
            raise RuntimeError("corrupt cache")
        rows_path = Path(path) / "rows.json"
        if not rows_path.exists():
            raise RuntimeError("missing rows.json")
        return FakeDataset(json.loads(rows_path.read_text(encoding="utf-8")))

    fake_module.load_from_disk = load_from_disk
    monkeypatch.setitem(sys.modules, "datasets", fake_module)


def test_cache_key_changes_when_tokenizer_signature_changes(tmp_path: Path):
    module = _load_module()
    dataset_path = tmp_path / "train.jsonl"
    dataset_path.write_text('{"instruction":"i","output":"o"}\n', encoding="utf-8")

    key_a = module._build_cache_key(
        path=dataset_path,
        model_path="/models/qwen3.5-0.8b",
        max_length=1536,
        system_prompt="prompt",
        tokenizer=FakeTokenizer(chat_template="template-a"),
    )
    key_b = module._build_cache_key(
        path=dataset_path,
        model_path="/models/qwen3.5-0.8b",
        max_length=1536,
        system_prompt="prompt",
        tokenizer=FakeTokenizer(chat_template="template-b"),
    )

    assert key_a != key_b


def test_build_dataset_uses_saved_cache_on_second_run(tmp_path: Path, monkeypatch):
    module = _load_module()
    _install_fake_datasets(monkeypatch)
    dataset_path = tmp_path / "train.jsonl"
    record = {
        "instruction": "classify packet",
        "input": "payload",
        "output": '{"label":"Normal"}',
    }
    dataset_path.write_text(json.dumps(record) + "\n", encoding="utf-8")
    tokenizer = FakeTokenizer()

    dataset_first, stats_first = module.build_dataset(
        dataset_path,
        tokenizer,
        1536,
        "prompt",
        model_path="/models/qwen3.5-0.8b",
    )
    dataset_second, stats_second = module.build_dataset(
        dataset_path,
        tokenizer,
        1536,
        "prompt",
        model_path="/models/qwen3.5-0.8b",
    )

    assert len(dataset_first) == 1
    assert stats_first["cache_hit"] is False
    assert len(dataset_second) == 1
    assert stats_second["cache_hit"] is True
    assert Path(stats_second["cache_dir"]).is_dir()


def test_build_dataset_rebuilds_after_corrupt_cache(tmp_path: Path, monkeypatch):
    module = _load_module()
    dataset_path = tmp_path / "train.jsonl"
    record = {
        "instruction": "classify packet",
        "input": "payload",
        "output": '{"label":"Normal"}',
    }
    dataset_path.write_text(json.dumps(record) + "\n", encoding="utf-8")
    tokenizer = FakeTokenizer()

    cache_dir = module._resolve_dataset_cache_dir(
        dataset_path=dataset_path,
        model_path="/models/qwen3.5-0.8b",
        max_length=1536,
    ) / f"{dataset_path.stem}-{module._build_cache_key(path=dataset_path, model_path='/models/qwen3.5-0.8b', max_length=1536, system_prompt='prompt', tokenizer=tokenizer)}"
    cache_dir.mkdir(parents=True, exist_ok=True)
    (cache_dir / "broken.txt").write_text("broken", encoding="utf-8")

    _install_fake_datasets(monkeypatch, broken_cache_dirs={str(cache_dir)})
    dataset, stats = module.build_dataset(
        dataset_path,
        tokenizer,
        1536,
        "prompt",
        model_path="/models/qwen3.5-0.8b",
    )

    assert len(dataset) == 1
    assert stats["cache_hit"] is False
    assert (cache_dir / "rows.json").is_file()


def test_build_data_collator_pads_variable_length_labels():
    module = _load_module()
    tokenizer = FakeTokenizer()
    tokenizer.pad_token_id = 0
    tokenizer.padding_side = "left"
    collator = module.build_data_collator(tokenizer)

    batch = collator(
        [
            {
                "input_ids": [11, 12, 13],
                "attention_mask": [1, 1, 1],
                "labels": [-100, 12, 13],
            },
            {
                "input_ids": [21, 22],
                "attention_mask": [1, 1],
                "labels": [-100, 22],
            },
        ]
    )

    assert tuple(batch["input_ids"].shape) == (2, 3)
    assert tuple(batch["attention_mask"].shape) == (2, 3)
    assert tuple(batch["labels"].shape) == (2, 3)
    assert batch["input_ids"].tolist()[1] == [0, 21, 22]
    assert batch["attention_mask"].tolist()[1] == [0, 1, 1]
    assert batch["labels"].tolist()[1] == [-100, -100, 22]


def test_synchronize_resume_checkpoint_state_overrides_cadence(tmp_path: Path):
    module = _load_module()
    checkpoint_dir = tmp_path / "checkpoint-600"
    checkpoint_dir.mkdir(parents=True)
    trainer_state_path = checkpoint_dir / "trainer_state.json"
    trainer_state_path.write_text(
        json.dumps(
            {
                "logging_steps": 10,
                "save_steps": 200,
                "eval_steps": 200,
                "max_steps": 600,
                "num_train_epochs": 1.0,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    module.synchronize_resume_checkpoint_state(
        resume_from_checkpoint=str(checkpoint_dir),
        logging_steps=20,
        save_steps=1000,
        eval_steps=5000,
        has_eval_dataset=True,
        max_steps=-1,
        num_train_epochs=1.0,
    )

    payload = json.loads(trainer_state_path.read_text(encoding="utf-8"))
    assert payload["logging_steps"] == 20
    assert payload["save_steps"] == 1000
    assert payload["eval_steps"] == 5000
    assert payload["max_steps"] == -1


def test_synchronize_resume_checkpoint_state_clears_eval_steps_when_eval_disabled(tmp_path: Path):
    module = _load_module()
    checkpoint_dir = tmp_path / "checkpoint-600"
    checkpoint_dir.mkdir(parents=True)
    trainer_state_path = checkpoint_dir / "trainer_state.json"
    trainer_state_path.write_text(
        json.dumps({"eval_steps": 200}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    module.synchronize_resume_checkpoint_state(
        resume_from_checkpoint=str(checkpoint_dir),
        logging_steps=20,
        save_steps=1000,
        eval_steps=None,
        has_eval_dataset=False,
        max_steps=-1,
        num_train_epochs=1.0,
    )

    payload = json.loads(trainer_state_path.read_text(encoding="utf-8"))
    assert payload["eval_steps"] is None
