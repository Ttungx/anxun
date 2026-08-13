from pathlib import Path


def test_training_readmes_state_current_model_and_execution_boundary() -> None:
    root_readme = Path("training/README.md").read_text(encoding="utf-8")
    pipeline_readme = Path("training/adapter_pipeline/README.md").read_text(encoding="utf-8")
    cloud_manual = Path("docs/operations/modelscope-a10-training.md").read_text(encoding="utf-8")

    for required in [
        "MiniCPM5-1B",
        "ModelScope",
        "A10 24GB",
        "本地",
        "最多 2 个 optimizer step",
        "独立 adapter",
    ]:
        assert required in root_readme

    for required in [
        "train_adapter.py",
        "tanwei_traffic",
        "encrypted-malware-traffic/v1",
        "no-think",
        "minicpm5_local_smoke.json",
        "A10 USTC pilot",
    ]:
        assert required in pipeline_readme

    assert "TrafficLLM 全任务" in root_readme
    assert "docs/operations/modelscope-a10-training.md" in pipeline_readme
    for required in [
        "modelscope_train.py",
        "--prepared-dir training/adapter_pipeline/data/ustc_e0_local",
        "--task-config training/adapter_pipeline/configs/ustc_malware_task.json",
        "--resume-from-checkpoint",
        "base_evaluation.json",
        "adapter_validation.json",
        "candidate 当前禁止启动",
    ]:
        assert required in cloud_manual


def test_modelscope_training_manual_is_reachable_from_docs_index() -> None:
    docs_index = Path("docs/README.md").read_text(encoding="utf-8")
    assert "operations/modelscope-a10-training.md" in docs_index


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
    assert (pipeline_root / "trainer.py").exists()
    assert "Local optimizer smoke is capped at 2 steps" in source
