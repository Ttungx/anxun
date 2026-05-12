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


def test_dev_up_adds_build_flag_for_default_up(tmp_path):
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

    subprocess.run(
        ["bash", str(ROOT / "scripts/dev-up.sh"), "-m"],
        check=True,
        cwd=ROOT,
        env=env,
    )

    calls = _read_docker_calls(log_path)
    assert len(calls) == 3
    assert "down" in calls[0]
    assert calls[1][:2] == ["ps", "-aq"]
    argv = calls[2]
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
    assert argv[:2] == ["compose", "-f"]


def test_dev_up_backend_only_skips_frontend_service(tmp_path):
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

    subprocess.run(
        ["bash", str(ROOT / "scripts/dev-up.sh"), "--backend-only"],
        check=True,
        cwd=ROOT,
        env=env,
    )

    calls = _read_docker_calls(log_path)
    assert len(calls) == 3
    assert "down" in calls[0]
    assert "--remove-orphans" in calls[0]
    assert calls[1][:2] == ["ps", "-aq"]
    argv = calls[2]
    assert "console-frontend-dev" not in argv
    assert "central-edge-model-service" in argv
    assert "svm-filter-service" in argv
    assert "edge-agent" in argv
    assert "central-agent" in argv
    assert "--build" in argv


def test_dev_up_backend_only_multi_edge_includes_extra_edge_services(tmp_path):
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

    subprocess.run(
        ["bash", str(ROOT / "scripts/dev-up.sh"), "--backend-only", "-m"],
        check=True,
        cwd=ROOT,
        env=env,
    )

    calls = _read_docker_calls(log_path)
    assert len(calls) == 3
    assert "down" in calls[0]
    assert "--remove-orphans" in calls[0]
    assert calls[1][:2] == ["ps", "-aq"]
    argv = calls[2]
    assert "--profile" in argv
    assert "multi-edge" in argv
    assert "edge-agent" in argv
    assert "edge-agent-edge2" in argv
    assert "edge-agent-edge3" in argv
    assert "console-frontend-dev" not in argv


def test_dev_up_removes_all_project_containers_before_up(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log_path = tmp_path / "docker-log.txt"

    docker_stub = bin_dir / "docker"
    docker_stub.write_text(
        "#!/bin/sh\n"
        f"printf 'CALL\\n' >> {log_path}\n"
        f"printf '%s\\n' \"$@\" >> {log_path}\n"
        "if [ \"$1\" = \"ps\" ]; then\n"
        "  if [ -f \"$TMPDIR/containers-removed\" ]; then\n"
        "    exit 0\n"
        "  fi\n"
        "  printf '%s\\n' stale-created stale-exited\n"
        "fi\n"
        "if [ \"$1\" = \"rm\" ]; then\n"
        "  touch \"$TMPDIR/containers-removed\"\n"
        "fi\n",
        encoding="utf-8",
    )
    docker_stub.chmod(docker_stub.stat().st_mode | stat.S_IEXEC)

    env = os.environ.copy()
    env["PATH"] = f"{bin_dir}:{env['PATH']}"
    env["TMPDIR"] = str(tmp_path)

    subprocess.run(
        ["bash", str(ROOT / "scripts/dev-up.sh"), "--backend-only", "-d"],
        check=True,
        cwd=ROOT,
        env=env,
    )

    calls = _read_docker_calls(log_path)
    assert len(calls) == 5
    assert "down" in calls[0]
    assert calls[1] == [
        "ps",
        "-aq",
        "--filter",
        "label=com.docker.compose.project=anxun",
    ]
    assert calls[2] == ["rm", "-f", "stale-created", "stale-exited"]
    assert calls[3] == [
        "ps",
        "-aq",
        "--filter",
        "label=com.docker.compose.project=anxun",
    ]
    assert "up" in calls[4]
