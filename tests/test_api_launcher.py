from zhishu.devtools.api_launcher import (
    build_uvicorn_exec_args,
    is_python_spawn_helper,
    port_is_free_for_pid,
    is_zhishu_api_process,
    parse_pid_lines,
)


def test_parse_pid_lines_filters_empty_rows() -> None:
    assert parse_pid_lines("123\n\n456\n") == [123, 456]


def test_is_zhishu_api_process_matches_current_backend_command() -> None:
    command = "python -m uvicorn zhishu.api.main:app --host 127.0.0.1 --port 8000 --reload"
    assert is_zhishu_api_process(command) is True


def test_is_zhishu_api_process_rejects_unrelated_listener() -> None:
    command = "python -m http.server 8000"
    assert is_zhishu_api_process(command) is False


def test_is_python_spawn_helper_matches_uvicorn_child_shape() -> None:
    command = "/home/wdx/miniconda3/envs/zhishu/bin/python -c from multiprocessing.spawn import spawn_main; spawn_main(tracker_fd=5, pipe_handle=7) --multiprocessing-fork"
    assert is_python_spawn_helper(command) is True


def test_build_uvicorn_exec_args_keeps_fixed_port_and_reload() -> None:
    assert build_uvicorn_exec_args(host="127.0.0.1", port=8000, reload_enabled=True) == [
        "python",
        "-m",
        "uvicorn",
        "zhishu.api.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        "8000",
        "--reload",
    ]


def test_port_is_free_for_pid_returns_true_when_pid_no_longer_listens() -> None:
    assert port_is_free_for_pid(pid=123, listening_pids=[456, 789]) is True


def test_port_is_free_for_pid_returns_false_when_pid_still_listens() -> None:
    assert port_is_free_for_pid(pid=123, listening_pids=[123, 456]) is False
