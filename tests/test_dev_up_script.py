import os
import shlex
import stat
import subprocess
from pathlib import Path
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]


def _bash_path(path: Path) -> str:
    raw_path = str(path)
    if os.name == "nt":
        try:
            result = subprocess.run(
                ["wslpath", "-a", raw_path],
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode == 0 and result.stdout.strip():
                return result.stdout.strip()
        except FileNotFoundError:
            pass
        drive = path.drive.rstrip(":").lower()
        if drive:
            parts = path.parts[1:]
            return "/mnt/" + drive + "/" + "/".join(parts)
    return raw_path


DEV_UP_SCRIPT = _bash_path(ROOT / "scripts/dev-up.sh")


def _read_docker_calls(log_path: Path) -> list[list[str]]:
    lines = log_path.read_text(encoding="utf-8").splitlines()
    calls: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        if line == "CALL":
            if current:
                calls.append(current)
            current = []
            continue
        current.append(line)
    if current:
        calls.append(current)
    return calls


def _run_dev_up(work_dir: Path, *args: str) -> None:
    bin_dir = work_dir / "bin"
    command = "; ".join(
        [
            f"export PATH={shlex.quote(_bash_path(bin_dir))}:\"$PATH\"",
            f"export TMPDIR={shlex.quote(_bash_path(work_dir))}",
            " ".join(
                ["exec", shlex.quote(DEV_UP_SCRIPT), *(shlex.quote(arg) for arg in args)]
            ),
        ]
    )
    subprocess.run(["bash", "-lc", command], check=True, cwd=ROOT)


def _make_test_workspace() -> tuple[Path, Path]:
    work_dir = ROOT / ".tmp" / f"dev-up-test-{uuid4().hex}"
    work_dir.mkdir(parents=True, exist_ok=True)
    return work_dir, work_dir / "docker-log.txt"


def _make_docker_env() -> tuple[Path, Path]:
    work_dir, log_path = _make_test_workspace()
    bin_dir = work_dir / "bin"
    bin_dir.mkdir()
    bash_log_path = _bash_path(log_path)

    docker_stub = bin_dir / "docker"
    docker_stub.write_text(
        "#!/bin/sh\n"
        f"printf 'CALL\\n' >> {bash_log_path}\n"
        f"printf '%s\\n' \"$@\" >> {bash_log_path}\n",
        encoding="utf-8",
        newline="\n",
    )
    docker_stub.chmod(docker_stub.stat().st_mode | stat.S_IEXEC)

    return work_dir, log_path


def test_dev_up_default_includes_build_and_dev_services(tmp_path):
    work_dir, log_path = _make_docker_env()

    _run_dev_up(work_dir, "-m")

    calls = _read_docker_calls(log_path)
    assert len(calls) == 1
    argv = calls[0]
    assert argv[:7] == [
        "compose",
        "-f",
        "docker-compose.yml",
        "-f",
        "docker-compose.dev.yml",
        "--profile",
        "multi-edge",
    ]
    assert "up" in argv
    assert "--build" in argv
    assert "--no-deps" in argv
    assert "edge-agent" in argv
    assert "console" in argv
    assert "console-frontend-dev" in argv


def test_dev_up_fast_skips_build(tmp_path):
    work_dir, log_path = _make_docker_env()

    _run_dev_up(work_dir, "-m", "--fast")

    calls = _read_docker_calls(log_path)
    assert len(calls) == 1
    argv = calls[0]
    assert "up" in argv
    assert "--build" not in argv


def test_dev_up_backend_only_skips_frontend_service(tmp_path):
    work_dir, log_path = _make_docker_env()

    _run_dev_up(work_dir, "--backend-only")

    calls = _read_docker_calls(log_path)
    assert len(calls) == 1
    argv = calls[0]
    assert "console-frontend-dev" not in argv
    assert "edge-agent" in argv
    assert "central-agent" in argv
    assert "--build" in argv


def test_dev_up_reset_runs_down_before_up(tmp_path):
    work_dir, log_path = _make_test_workspace()
    bin_dir = work_dir / "bin"
    bin_dir.mkdir()
    bash_log_path = _bash_path(log_path)

    docker_stub = bin_dir / "docker"
    docker_stub.write_text(
        "#!/bin/sh\n"
        f"printf 'CALL\\n' >> {bash_log_path}\n"
        f"printf '%s\\n' \"$@\" >> {bash_log_path}\n"
        "if [ \"$1\" = \"ps\" ]; then\n"
        "  exit 0\n"
        "fi\n",
        encoding="utf-8",
        newline="\n",
    )
    docker_stub.chmod(docker_stub.stat().st_mode | stat.S_IEXEC)

    _run_dev_up(work_dir, "--reset", "--backend-only", "-d")

    calls = _read_docker_calls(log_path)
    assert len(calls) >= 3
    assert "down" in calls[0]
    assert "--remove-orphans" in calls[0]
    assert calls[1][:2] == ["ps", "-aq"]
    assert "up" in calls[-1]


def test_dev_up_backend_only_multi_edge_includes_extra_edge_services(tmp_path):
    work_dir, log_path = _make_docker_env()

    _run_dev_up(work_dir, "--backend-only", "-m")

    calls = _read_docker_calls(log_path)
    assert len(calls) == 1
    argv = calls[0]
    assert "--profile" in argv
    assert "multi-edge" in argv
    assert "edge-agent" in argv
    assert "edge-agent-edge2" in argv
    assert "edge-agent-edge3" in argv
    assert "console-frontend-dev" not in argv
