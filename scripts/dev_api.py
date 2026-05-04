import os
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_SRC = REPO_ROOT / "backend" / "src"
backend_src_text = str(BACKEND_SRC)
if backend_src_text not in sys.path:
    sys.path.insert(0, backend_src_text)
current_pythonpath = os.environ.get("PYTHONPATH", "")
if backend_src_text not in current_pythonpath.split(":"):
    os.environ["PYTHONPATH"] = f"{backend_src_text}:{current_pythonpath}".rstrip(":")

from zhishu.devtools.api_launcher import main


if __name__ == "__main__":
    raise SystemExit(main())
