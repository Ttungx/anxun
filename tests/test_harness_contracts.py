"""
Harness contract tests — mechanically enforce architectural red lines.

These tests turn the principles in ``architecture.md`` and ``AGENTS.md``
into executable checks that fail the build when violated.  They cover:

1. **Forbidden dependencies** — edge-agent must not import torch/transformers/pandas
2. **Architecture boundaries** — console must not bypass edge-agent
3. **Feature consistency** — train and inference feature extractors share semantics
4. **Confidence semantics** — get_confidence preserves sign direction
5. **Model artefact health** — trained model meets minimum quality bar
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


# ── 1. Forbidden dependencies ─────────────────────────────────────────

FORBIDDEN_IMPORTS = {
    "torch": "Use central-edge-model-service via HTTP instead of loading torch in edge-agent",
    "tensorflow": "Use central-edge-model-service via HTTP instead",
    "transformers": "Dependency chain too heavy for edge-agent",
    "pandas": "Use native dict/list — pandas memory overhead is too high",
}


def _read_python_sources(directory: Path) -> list[tuple[Path, str]]:
    """Read all .py files under *directory*, excluding tests and __pycache__."""
    sources: list[tuple[Path, str]] = []
    for py_file in directory.rglob("*.py"):
        rel = py_file.relative_to(directory)
        parts = rel.parts
        if "__pycache__" in parts or "tests" in parts:
            continue
        try:
            sources.append((py_file, py_file.read_text(encoding="utf-8")))
        except (OSError, UnicodeDecodeError):
            continue
    return sources


class TestForbiddenDependencies:
    """edge-agent must not import heavy ML libraries (core-beliefs red line)."""

    def _check_imports(self, sources: list[tuple[Path, str]], tag: str):
        violations: list[str] = []
        for py_file, content in sources:
            for module, reason in FORBIDDEN_IMPORTS.items():
                # Match: import torch / import torch.nn / from torch import
                if f"import {module}" in content or f"from {module}" in content:
                    violations.append(
                        f"{py_file.relative_to(ROOT)}: imports '{module}' — {reason}"
                    )
        assert not violations, (
            f"{tag} has forbidden imports:\n" + "\n".join(violations)
        )

    def test_edge_agent_no_forbidden_imports(self):
        edge_dir = ROOT / "services" / "edge-agent" / "app"
        sources = _read_python_sources(edge_dir)
        self._check_imports(sources, "edge-agent/app")

    def test_console_backend_no_forbidden_imports(self):
        console_dir = ROOT / "services" / "console" / "backend" / "app"
        sources = _read_python_sources(console_dir)
        self._check_imports(sources, "console/backend/app")

    def test_svm_filter_no_forbidden_imports(self):
        svm_dir = ROOT / "services" / "svm-filter-service" / "app"
        if not svm_dir.exists():
            pytest.skip("svm-filter-service/app not found")
        sources = _read_python_sources(svm_dir)
        self._check_imports(sources, "svm-filter-service/app")


# ── 2. Architecture boundaries ────────────────────────────────────────

class TestArchitectureBoundaries:
    """console must not bypass edge-agent to call svm/model-service directly."""

    def test_console_does_not_import_svm_or_model_service(self):
        console_dir = ROOT / "services" / "console" / "backend" / "app"
        sources = _read_python_sources(console_dir)
        violations: list[str] = []
        for py_file, content in sources:
            # Check for direct HTTP calls to svm-filter or model-service
            # (console should only talk to edge-agent and central-agent)
            if "svm-filter-service" in content and "SVM_SERVICE_URL" in content:
                violations.append(
                    f"{py_file.relative_to(ROOT)}: references SVM_SERVICE_URL — "
                    "console must not bypass edge-agent"
                )
        assert not violations, "Architecture boundary violated:\n" + "\n".join(violations)

    def test_edge_agent_uses_svm_client_module(self):
        """edge-agent should delegate SVM calls through svm_client.py, not
        create ad-hoc httpx clients."""
        main_py = ROOT / "services" / "edge-agent" / "app" / "main.py"
        content = main_py.read_text(encoding="utf-8")
        # The call_svm_service function should delegate to svm_client
        assert "svm_client" in content or "_svm_classify" in content, (
            "edge-agent main.py should use svm_client module for SVM calls"
        )

    def test_edge_agent_main_uses_refactor_boundaries(self):
        """active-plan requires edge-agent main.py to shed task/API duties."""
        edge_app = ROOT / "services" / "edge-agent" / "app"
        task_manager = edge_app / "task_manager.py"
        api_routes = edge_app / "api_routes.py"
        main_py = edge_app / "main.py"

        assert task_manager.exists(), (
            "active-plan.md requires edge-agent task lifecycle state to live in "
            "task_manager.py, not only in main.py"
        )
        assert api_routes.exists(), (
            "active-plan.md requires edge-agent API route helper logic to live in "
            "api_routes.py, not only in main.py"
        )

        main_content = main_py.read_text(encoding="utf-8")
        task_manager_content = task_manager.read_text(encoding="utf-8")
        api_routes_content = api_routes.read_text(encoding="utf-8")

        assert "from .task_manager import" in main_content
        assert "from .api_routes import" in main_content
        assert "class TaskStage" in task_manager_content
        assert "def build_task_status_payload" in api_routes_content

    def test_edge_context_contract_does_not_advertise_raw_window(self):
        """central may request structured evidence, never raw packet windows."""
        edge_app = ROOT / "services" / "edge-agent" / "app"
        checked_files = [
            edge_app / "main.py",
            edge_app / "api_routes.py",
            edge_app / "evidence_cache.py",
            edge_app / "report_mapper.py",
            edge_app / "task_manager.py",
            ROOT / "docs" / "references" / "api_specs.md",
        ]
        violations = [
            path.relative_to(ROOT).as_posix()
            for path in checked_files
            if "raw_window" in path.read_text(encoding="utf-8")
        ]
        assert not violations, (
            "raw_window must not be exposed in edge-central retrieval contracts; "
            "use summary_plus/evidence_plus/correlated_flows only. Offenders: "
            + ", ".join(violations)
        )


# ── 2.1 Verification entrypoints ──────────────────────────────────────

class TestVerificationEntrypoints:
    """Windows is the primary development host; bash remains a compatibility path."""

    def test_windows_full_regression_entrypoint_exists(self):
        script = ROOT / "scripts" / "test.ps1"
        assert script.exists(), (
            "Windows-first development requires scripts/test.ps1 as the native "
            "full-regression entrypoint"
        )

        content = script.read_text(encoding="utf-8")
        required_fragments = [
            'Set-StrictMode -Version Latest',
            'Resolve-ProjectPython',
            'Invoke-Native',
            'Command failed with exit code',
            'services\\central-agent',
            'services\\edge-agent',
            'services\\console\\backend',
            'services\\central-edge-model-service',
            'Invoke-Native -FilePath "npm" -Arguments @("--prefix", $frontendDir, "test", "--", "--run")',
            'Invoke-Native -FilePath "npm" -Arguments @("--prefix", $frontendDir, "run", "build")',
        ]
        missing = [fragment for fragment in required_fragments if fragment not in content]
        assert not missing, (
            "scripts/test.ps1 must cover the same Python services and frontend "
            f"checks as the full regression path. Missing: {missing}"
        )


# ── 2.2 Documentation harness ─────────────────────────────────────────

class TestDocumentationHarness:
    """Documentation should be a compact map plus split, versioned truth files."""

    def test_agents_md_keeps_map_and_hard_constraints(self):
        text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        lines = text.splitlines()

        assert len(lines) <= 120, "AGENTS.md should stay a compact entry map"
        for required in (
            "校园",
            "园区",
            "科研机构",
            "政企",
            ".\\scripts\\test.ps1",
            "raw bytes",
            "packet hex",
            "central-agent` 不重跑边缘检测",
            "docs/harness/doc-gardening.md",
        ):
            assert required in text

    def test_claude_md_points_to_agents_md_in_git_index(self):
        """CLAUDE.md is a compatibility alias; AGENTS.md is the single entry map."""
        result = subprocess.run(
            ["git", "ls-files", "-s", "CLAUDE.md"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        parts = result.stdout.strip().split()
        assert parts[:1] == ["120000"], "CLAUDE.md must stay a symlink entry"

        target = subprocess.run(
            ["git", "show", ":CLAUDE.md"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        assert target == "AGENTS.md", "CLAUDE.md must point at AGENTS.md"

    def test_split_documentation_truth_files_exist(self):
        required_paths = [
            "docs/product/positioning.md",
            "docs/architecture/overview.md",
            "docs/architecture/edge.md",
            "docs/architecture/central.md",
            "docs/architecture/data-boundary.md",
            "docs/contracts/api.md",
            "docs/contracts/event-package.md",
            "docs/contracts/case-collaboration.md",
            "docs/operations/windows-dev.md",
            "docs/operations/verification.md",
            "docs/operations/deployment.md",
            "docs/harness/agent-operating-model.md",
            "docs/harness/doc-gardening.md",
        ]
        missing = [path for path in required_paths if not (ROOT / path).exists()]
        assert not missing, f"Missing documentation truth files: {missing}"

    def test_legacy_reference_docs_are_short_indexes(self):
        legacy_paths = [
            ROOT / "docs" / "design-docs" / "architecture.md",
            ROOT / "docs" / "references" / "api_specs.md",
            ROOT / "docs" / "references" / "deployment.md",
        ]
        for path in legacy_paths:
            text = path.read_text(encoding="utf-8")
            assert "兼容入口" in text
            assert len(text.splitlines()) <= 20, (
                f"{path.relative_to(ROOT)} should stay a compatibility index, "
                "not become a long truth document again"
            )


# ── 3. Feature consistency ────────────────────────────────────────────

class TestFeatureConsistency:
    """Train and inference feature extractors must share the same source."""

    def test_feature_extractor_exists(self):
        extractor = ROOT / "services" / "svm-filter-service" / "feature_extractor.py"
        assert extractor.exists(), (
            "svm-filter-service/feature_extractor.py must exist as the "
            "single source of truth for 32-dim features"
        )

    def test_feature_names_in_extractor(self):
        extractor = ROOT / "services" / "svm-filter-service" / "feature_extractor.py"
        content = extractor.read_text(encoding="utf-8")
        assert "FEATURE_NAMES" in content
        assert "N_FEATURES" in content
        assert "extract_features_from_packet_text" in content
        assert "extract_features_from_flow" in content

    def test_svm_service_imports_unified_names(self):
        """svm-filter-service/app/main.py should import FEATURE_NAMES from
        the unified extractor, not define its own copy."""
        main_py = ROOT / "services" / "svm-filter-service" / "app" / "main.py"
        content = main_py.read_text(encoding="utf-8")
        assert "from feature_extractor import" in content, (
            "svm-filter-service main.py should import from feature_extractor, "
            "not define FEATURE_NAMES locally"
        )


# ── 4. Confidence semantics ───────────────────────────────────────────

class TestConfidenceSemantics:
    """Verify get_confidence preserves sign (P0 fix regression guard)."""

    def test_confidence_uses_signed_sigmoid(self):
        main_py = ROOT / "services" / "svm-filter-service" / "app" / "main.py"
        content = main_py.read_text(encoding="utf-8")
        # The buggy version used abs(decision_value); the fixed version
        # must NOT contain abs in the confidence function.
        # Find the get_confidence function body
        idx = content.find("def get_confidence")
        assert idx != -1, "get_confidence function not found"
        func_body = content[idx:idx + 300]
        assert "abs(" not in func_body, (
            "get_confidence must not use abs() — it breaks anomaly/normal "
            "direction. Use raw sigmoid: 1/(1+exp(-decision_value))"
        )


# ── 5. Model artefact health ──────────────────────────────────────────

class TestModelHealth:
    """Verify the trained model meets minimum quality standards."""

    def test_metadata_exists(self):
        meta_path = ROOT / "services" / "svm-filter-service" / "models" / "saved" / "metadata.json"
        assert meta_path.exists(), (
            "metadata.json not found — train with: python "
            "svm-filter-service/models/train_svm.py"
        )

    def test_model_meets_quality_bar(self):
        meta_path = ROOT / "services" / "svm-filter-service" / "models" / "saved" / "metadata.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8"))

        accuracy = meta.get("accuracy", 0)
        normal_filter = meta.get("normal_filter_rate", 0)
        anomaly_detect = meta.get("anomaly_detect_rate", 0)

        assert accuracy >= 0.85, (
            f"Model accuracy {accuracy:.1%} below 85% threshold — retrain needed"
        )
        assert anomaly_detect >= 0.80, (
            f"Anomaly detection rate {anomaly_detect:.1%} below 80% — "
            "too many threats are being filtered out by SVM"
        )
        assert normal_filter >= 0.85, (
            f"Normal filter rate {normal_filter:.1%} below 85% — "
            "bandwidth savings insufficient"
        )

    def test_model_uses_unified_extractor(self):
        meta_path = ROOT / "services" / "svm-filter-service" / "models" / "saved" / "metadata.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        note = meta.get("feature_extractor", "")
        assert "unified" in note.lower(), (
            "Model should be trained with the unified feature extractor"
        )


# ── 6. Stage contract alignment ──────────────────────────────────────

# The pipeline stages declared in the API contract. Parsed from
# ``docs/references/api_specs.md`` so the spec stays the single source of
# truth — if the contract changes, these tests follow automatically.
_API_SPECS = ROOT / "docs" / "contracts" / "api.md"
_FRONTEND_PIPELINE = ROOT / "services" / "console" / "frontend" / "src" / "lib" / "view-models.ts"

# Terminal stages that wrap the pipeline (not rendered as chain nodes).
_TERMINAL_STAGES = {"pending", "completed", "failed"}
# Stages the edge-agent must actually advance through during detection.
_REQUIRED_PIPELINE_STAGES = [
    "packet_intake",
    "flow_sketch",
    "flow_reconstruction",
    "svm_prefilter",
    "windowed_reassembly",
    "deep_analysis",
    "archive_report",
]


def _parse_contract_stages() -> list[str]:
    """Extract the ordered stage enum from the ``"stage":`` line in api_specs."""
    import re

    content = _API_SPECS.read_text(encoding="utf-8")
    # Match:  "stage": "a|b|c|..."  (allowing optional trailing comma)
    match = re.search(r'"stage":\s*"([a-z_|]+)"', content)
    if not match:
        raise AssertionError("Could not parse stage enum from api_specs.md")
    return [part.strip() for part in match.group(1).split("|") if part.strip()]


class TestStageContract:
    """Mechanically enforce that the detection stage chain does not drift.

    Regression guard for the bug where edge-agent collapsed the flow_sketch /
    flow_reconstruction stages into packet_intake, leaving them permanently
    "queued" on the console pipeline (visual break in the progress chain).
    """

    def test_contract_stage_enum_is_parseable(self):
        stages = _parse_contract_stages()
        assert stages, "api_specs.md must declare a non-empty stage enum"
        # Every required pipeline stage must appear in the contract.
        missing = [s for s in _REQUIRED_PIPELINE_STAGES if s not in stages]
        assert not missing, (
            f"api_specs.md stage enum missing pipeline stages: {missing}"
        )

    def test_edge_agent_enum_matches_contract(self):
        """edge-agent TaskStage must enumerate every contract pipeline stage."""
        task_manager = ROOT / "services" / "edge-agent" / "app" / "task_manager.py"
        content = task_manager.read_text(encoding="utf-8")
        for stage in _REQUIRED_PIPELINE_STAGES:
            const = stage.upper()
            assert f'{const} = "{stage}"' in content, (
                f"edge-agent TaskStage enum missing {const} = \"{stage}\" - "
                "the pipeline node will never advance and the console will "
                "show a permanent visual break"
            )

    def test_edge_agent_advances_through_all_stages(self):
        """update_task_progress must be called for each pipeline stage.

        A stage declared in the enum but never passed to
        update_task_progress is effectively dead — the console renders it as
        permanently queued. This catches that drift mechanically.
        """
        main_py = ROOT / "services" / "edge-agent" / "app" / "main.py"
        content = main_py.read_text(encoding="utf-8")
        for stage in _REQUIRED_PIPELINE_STAGES:
            assert f"TaskStage.{stage.upper()}" in content, (
                f"edge-agent never advances to TaskStage.{stage.upper()} — "
                f"the '{stage}' node will never light up on the console pipeline"
            )

    def test_frontend_pipeline_matches_contract(self):
        """Frontend PIPELINE ids must match the contract stage order exactly."""
        content = _FRONTEND_PIPELINE.read_text(encoding="utf-8")
        contract_stages = [
            s for s in _parse_contract_stages() if s not in _TERMINAL_STAGES
        ]
        for stage in contract_stages:
            assert f"id: '{stage}'" in content, (
                f"frontend view-models.ts PIPELINE missing id: '{stage}' — "
                "the console chain is out of sync with the API contract"
            )

    def test_console_backend_simulates_full_chain(self):
        """console backend pre-edge simulation must walk the full early chain.

        The mock progress emitted before edge-agent takes over must not skip
        packet_intake / flow_sketch / flow_reconstruction, otherwise the
        console shows a broken chain even when edge-agent is unreachable.
        """
        main_py = ROOT / "services" / "console" / "backend" / "app" / "main.py"
        content = main_py.read_text(encoding="utf-8")
        for stage in ("packet_intake", "flow_sketch", "flow_reconstruction"):
            assert f'"stage": "{stage}"' in content, (
                f"console backend pre-edge simulation skips '{stage}' — "
                "the chain breaks while waiting for edge-agent"
            )
