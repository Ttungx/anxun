from pathlib import Path
import os
import stat
import subprocess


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


def test_competition_overlay_exists():
    assert Path("docker-compose.competition.yml").exists()


def test_competition_overlay_points_to_adapter_path():
    content = Path("docker-compose.competition.yml").read_text(encoding="utf-8")
    assert "ENABLE_ADAPTERS=true" in content
    assert "DEFAULT_ADAPTER=qwen3.5-0.8b-competition" in content
    assert "DEFAULT_ADAPTER_PATH=/adapters/qwen3.5-0.8b-competition" in content


def test_competition_up_supports_multi_edge_profile(tmp_path):
    root = Path(__file__).resolve().parents[1]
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
        ["bash", str(root / "scripts/competition-up.sh"), "-m", "-d"],
        check=True,
        cwd=root,
        env=env,
    )

    calls = _read_docker_calls(log_path)
    assert len(calls) == 3
    assert "down" in calls[0]
    assert "--remove-orphans" in calls[0]
    assert calls[1][:2] == ["ps", "-aq"]
    argv = calls[2]
    assert "-f" in argv
    assert "docker-compose.competition.yml" in argv
    assert "--profile" in argv
    assert "multi-edge" in argv
    assert "up" in argv
    assert "-d" in argv


def test_competition_up_removes_all_project_containers_before_up(tmp_path):
    root = Path(__file__).resolve().parents[1]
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
        ["bash", str(root / "scripts/competition-up.sh"), "-d"],
        check=True,
        cwd=root,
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
