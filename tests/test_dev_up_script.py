import os
import stat
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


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


def _make_docker_env(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log_path = tmp_path / "docker-log.txt"

    docker_stub = bin_dir / "docker"
    docker_stub.write_text(
        "#!/bin/sh\n"
        f"printf 'CALL\\n' >> {log_path}\n"
        f"printf '%s\\n' \"$@\" >> {log_path}\n",
        encoding="utf-8",
    )
    docker_stub.chmod(docker_stub.stat().st_mode | stat.S_IEXEC)

    env = os.environ.copy()
    env["PATH"] = f"{bin_dir}:{env['PATH']}"
    env["TMPDIR"] = str(tmp_path)
    return log_path, env


def test_dev_up_default_includes_build_and_dev_services(tmp_path):
    log_path, env = _make_docker_env(tmp_path)

    subprocess.run(
        ["bash", str(ROOT / "scripts/dev-up.sh"), "-m"],
        check=True,
        cwd=ROOT,
        env=env,
    )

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
    log_path, env = _make_docker_env(tmp_path)

    subprocess.run(
        ["bash", str(ROOT / "scripts/dev-up.sh"), "-m", "--fast"],
        check=True,
        cwd=ROOT,
        env=env,
    )

    calls = _read_docker_calls(log_path)
    assert len(calls) == 1
    argv = calls[0]
    assert "up" in argv
    assert "--build" not in argv


def test_dev_up_backend_only_skips_frontend_service(tmp_path):
    log_path, env = _make_docker_env(tmp_path)

    subprocess.run(
        ["bash", str(ROOT / "scripts/dev-up.sh"), "--backend-only"],
        check=True,
        cwd=ROOT,
        env=env,
    )

    calls = _read_docker_calls(log_path)
    assert len(calls) == 1
    argv = calls[0]
    assert "console-frontend-dev" not in argv
    assert "edge-agent" in argv
    assert "central-agent" in argv
    assert "--build" in argv


def test_dev_up_reset_runs_down_before_up(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log_path = tmp_path / "docker-log.txt"

    docker_stub = bin_dir / "docker"
    docker_stub.write_text(
        "#!/bin/sh\n"
        f"printf 'CALL\\n' >> {log_path}\n"
        f"printf '%s\\n' \"$@\" >> {log_path}\n"
        "if [ \"$1\" = \"ps\" ]; then\n"
        "  exit 0\n"
        "fi\n",
        encoding="utf-8",
    )
    docker_stub.chmod(docker_stub.stat().st_mode | stat.S_IEXEC)

    env = os.environ.copy()
    env["PATH"] = f"{bin_dir}:{env['PATH']}"
    env["TMPDIR"] = str(tmp_path)

    subprocess.run(
        ["bash", str(ROOT / "scripts/dev-up.sh"), "--reset", "--backend-only", "-d"],
        check=True,
        cwd=ROOT,
        env=env,
    )

    calls = _read_docker_calls(log_path)
    assert len(calls) >= 3
    assert "down" in calls[0]
    assert "--remove-orphans" in calls[0]
    assert calls[1][:2] == ["ps", "-aq"]
    assert "up" in calls[-1]


def test_dev_up_backend_only_multi_edge_includes_extra_edge_services(tmp_path):
    log_path, env = _make_docker_env(tmp_path)

    subprocess.run(
        ["bash", str(ROOT / "scripts/dev-up.sh"), "--backend-only", "-m"],
        check=True,
        cwd=ROOT,
        env=env,
    )

    calls = _read_docker_calls(log_path)
    assert len(calls) == 1
    argv = calls[0]
    assert "--profile" in argv
    assert "multi-edge" in argv
    assert "edge-agent" in argv
    assert "edge-agent-edge2" in argv
    assert "edge-agent-edge3" in argv
    assert "console-frontend-dev" not in argv
