from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv


def bootstrap_env() -> None:
    """统一加载 `.env`。

    这几个验收脚本都会直接复用项目现有的真实接口，所以这里先把环境变量加载好，
    避免每个脚本各自处理一遍。
    """

    load_dotenv()


def slugify(value: str) -> str:
    """把用户传入的名字整理成适合目录名的短字符串。"""

    normalized = re.sub(r"\s+", "-", value.strip().lower())
    normalized = re.sub(r"[^0-9a-zA-Z\u4e00-\u9fff_-]+", "-", normalized)
    normalized = re.sub(r"-{2,}", "-", normalized).strip("-")
    return normalized or "run"


def prepare_run_dir(*, name: str) -> Path:
    """为一次验收创建独立目录。

    目录统一放在 `.artifacts/runs/` 下，时间戳在前，方便你连续跑多次后还能按时间回看。
    """

    run_root = Path(__file__).resolve().parents[1] / ".artifacts" / "runs"
    run_dir = run_root / f"{datetime.now().strftime('%Y%m%d-%H%M%S')}-{slugify(name)}"
    run_dir.mkdir(parents=True, exist_ok=True)
    return run_dir


def write_json(path: Path, payload: dict[str, Any]) -> None:
    """把结构化结果写成 JSON，方便你后续精确复查。"""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def append_log(path: Path, title: str, content: str) -> None:
    """把长内容写进日志。

    终端只打印最关键的路径，避免刷屏；更长的预览和说明统一写到 `inspect.log`。
    """

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(f"## {title}\n\n{content.rstrip()}\n\n")


def load_manifest(path: Path) -> dict[str, Any]:
    """读取上一步 `ingest.py` 产出的 manifest。

    ingest / retrieve / chat 三个脚本通过这个文件串起来，
    这样你导入一次资料后，后续复查都能直接复用同一批产物。
    """

    return json.loads(path.read_text(encoding="utf-8"))
