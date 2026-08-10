from pathlib import Path


def test_training_readmes_state_current_model_and_execution_boundary() -> None:
    root_readme = Path("training/README.md").read_text(encoding="utf-8")
    pipeline_readme = Path("training/adapter_pipeline/README.md").read_text(encoding="utf-8")

    for required in [
        "MiniCPM5-1B",
        "ModelScope",
        "A10 24GB",
        "本地",
        "禁止 optimizer step",
        "独立 adapter",
    ]:
        assert required in root_readme

    for required in [
        "暂时没有训练入口",
        "canonical serializer",
        "local_preflight.json",
        "A10 小规模 pilot",
    ]:
        assert required in pipeline_readme


def test_archive_is_declared_non_executable() -> None:
    text = Path("training/archive/README.md").read_text(encoding="utf-8")

    assert "不属于当前运行路径" in text
    assert "不得导入或执行" in text


def test_current_pipeline_does_not_import_archive_or_expose_old_trainer() -> None:
    pipeline_root = Path("training/adapter_pipeline")
    source = "\n".join(
        path.read_text(encoding="utf-8")
        for path in pipeline_root.rglob("*.py")
    )

    assert "training.archive" not in source
    assert "train_qwen_lora" not in source
    assert not (pipeline_root / "trainer.py").exists()
