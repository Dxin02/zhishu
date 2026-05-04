from __future__ import annotations

import argparse
import os
from pathlib import Path
import signal
import subprocess
import sys
import time


def parse_pid_lines(stdout: str) -> list[int]:
    pids: list[int] = []
    for line in stdout.splitlines():
        normalized = line.strip()
        if not normalized:
            continue
        pids.append(int(normalized))
    return pids


def list_listening_pids(port: int) -> list[int]:
    result = subprocess.run(
        ["lsof", "-nP", "-t", f"-iTCP:{port}", "-sTCP:LISTEN"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode not in {0, 1}:
        raise RuntimeError(result.stderr.strip() or "Failed to inspect listening sockets via lsof")
    return parse_pid_lines(result.stdout)


def read_process_command(pid: int) -> str:
    result = subprocess.run(
        ["ps", "-p", str(pid), "-o", "args="],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return ""
    return result.stdout.strip()


def is_zhishu_api_process(command: str) -> bool:
    normalized = " ".join(command.split())
    return "uvicorn" in normalized and "zhishu.api.main:app" in normalized


def is_python_spawn_helper(command: str) -> bool:
    normalized = " ".join(command.split())
    return "python -c from multiprocessing.spawn import spawn_main" in normalized


def read_process_cwd(pid: int) -> str:
    try:
        return str(Path(f"/proc/{pid}/cwd").resolve())
    except OSError:
        return ""


def process_exists(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def port_is_free_for_pid(*, pid: int, listening_pids: list[int]) -> bool:
    return pid not in listening_pids


def stop_process(pid: int, *, port: int, timeout_seconds: float = 5.0) -> None:
    if not process_exists(pid):
        return
    os.kill(pid, signal.SIGTERM)
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        if not process_exists(pid) or port_is_free_for_pid(pid=pid, listening_pids=list_listening_pids(port)):
            return
        time.sleep(0.1)
    os.kill(pid, signal.SIGKILL)
    deadline = time.time() + 2.0
    while time.time() < deadline:
        if not process_exists(pid) or port_is_free_for_pid(pid=pid, listening_pids=list_listening_pids(port)):
            return
        time.sleep(0.1)
    raise RuntimeError(
        f"Process {pid} did not release port {port} after SIGKILL"
    )


def ensure_port_available(port: int, *, repo_root: Path | None = None) -> None:
    pids = list_listening_pids(port)
    if not pids:
        return
    normalized_repo_root = str((repo_root or Path.cwd()).resolve())
    commands = {pid: read_process_command(pid) for pid in pids}
    foreign = {}
    for pid, command in commands.items():
        cwd = read_process_cwd(pid)
        if is_zhishu_api_process(command):
            continue
        if is_python_spawn_helper(command) and cwd.startswith(normalized_repo_root):
            continue
        foreign[pid] = command
    if foreign:
        details = "; ".join(f"{pid}: {command or '(unknown)'}" for pid, command in foreign.items())
        raise RuntimeError(
            f"Port {port} is occupied by a non-zhishu process. Refusing to kill it automatically: {details}"
        )
    for pid in sorted(commands.keys(), reverse=True):
        stop_process(pid, port=port)


def build_uvicorn_exec_args(*, host: str, port: int, reload_enabled: bool) -> list[str]:
    args = [
        "python",
        "-m",
        "uvicorn",
        "zhishu.api.main:app",
        "--host",
        host,
        "--port",
        str(port),
    ]
    if reload_enabled:
        args.append("--reload")
    return args


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Start zhishu API on a fixed port and auto-clean stale uvicorn listeners."
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", dest="reload_enabled", action="store_true", default=True)
    parser.add_argument("--no-reload", dest="reload_enabled", action="store_false")
    args = parser.parse_args(argv)

    ensure_port_available(args.port, repo_root=Path.cwd())
    exec_args = build_uvicorn_exec_args(
        host=args.host,
        port=args.port,
        reload_enabled=args.reload_enabled,
    )
    os.execvp(sys.executable, [sys.executable, *exec_args[1:]])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
