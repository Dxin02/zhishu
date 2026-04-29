from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any


class RagflowDeepDocParser:
    """Parse PDFs through local RAGFlow DeepDOC without using RAGFlow chunking."""

    def __init__(self, *, container_name: str = "docker-ragflow-cpu-1") -> None:
        self.container_name = container_name

    def __call__(self, path: Path) -> dict[str, Any]:
        worker_output = self._run_worker(path)
        title = path.stem
        blocks = [
            *self._section_blocks(worker_output.get("sections", [])),
            *self._table_blocks(worker_output.get("tables", [])),
            *self._figure_blocks(worker_output.get("figures", [])),
        ]
        blocks.sort(key=_block_sort_key)
        for index, block in enumerate(blocks, start=1):
            block["block_id"] = f"b{index:04d}"
        return {
            "title": title,
            "markdown_body": _build_markdown_body(title=title, blocks=blocks),
            "blocks": blocks,
            "metadata": {
                "parser": "ragflow_deepdoc",
                "parser_backend": "ragflow-docker",
                "parser_stage": "parse-only",
                "ragflow_container": self.container_name,
                "section_count": str(
                    sum(block["block_type"] in {"heading", "paragraph"} for block in blocks)
                ),
                "table_count": str(sum(block["block_type"] == "table" for block in blocks)),
                "figure_count": str(sum(block["block_type"] == "figure" for block in blocks)),
            },
            "raw_parser_state": worker_output,
        }

    def _section_blocks(self, sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
        blocks: list[dict[str, Any]] = []
        for section in sections:
            text = str(section.get("text", "")).strip()
            if not text:
                continue
            positions = _normalize_positions(section.get("positions", []))
            layout_type = str(section.get("layout_type") or "paragraph")
            blocks.append(
                {
                    "block_type": "heading" if layout_type == "title" else "paragraph",
                    "text": text,
                    "markdown": str(section.get("markdown") or text),
                    "page_no": _page_no_from_positions(positions),
                    "section_path": [],
                    "metadata": {
                        "position_int": positions,
                        "page_numbers": _page_numbers_from_positions(
                            section.get("page_numbers"),
                            positions,
                        ),
                        "layout_type": layout_type,
                        "tag": section.get("tag", ""),
                        "raw_box": _dict_or_empty(section.get("raw_box")),
                    },
                }
            )
        return blocks

    def _table_blocks(self, tables: list[dict[str, Any]]) -> list[dict[str, Any]]:
        blocks: list[dict[str, Any]] = []
        for table in tables:
            positions = _normalize_positions(table.get("positions", []))
            html = str(table.get("html") or "").strip()
            text = str(table.get("text") or "").strip()
            markdown = str(table.get("markdown") or html or text).strip()
            if not (text or markdown):
                continue
            metadata = {
                "position_int": positions,
                "page_numbers": _page_numbers_from_positions(table.get("page_numbers"), positions),
                "layout_type": str(table.get("layout_type") or "table"),
                "table_html": html,
            }
            if "raw_item" in table:
                metadata["raw_item"] = table.get("raw_item")
            blocks.append(
                {
                    "block_type": "table",
                    "text": text,
                    "markdown": markdown,
                    "page_no": _page_no_from_positions(positions),
                    "section_path": [],
                    "metadata": metadata,
                }
            )
        return blocks

    def _figure_blocks(self, figures: list[dict[str, Any]]) -> list[dict[str, Any]]:
        blocks: list[dict[str, Any]] = []
        for figure in figures:
            positions = _normalize_positions(figure.get("positions", []))
            text = str(figure.get("text") or "").strip()
            markdown = str(figure.get("markdown") or "").strip()
            if not markdown:
                markdown = f"**Figure:** {text}" if text else "**Figure**"
            metadata = {
                "position_int": positions,
                "page_numbers": _page_numbers_from_positions(figure.get("page_numbers"), positions),
                "layout_type": str(figure.get("layout_type") or "figure"),
                "figure_kind": str(figure.get("figure_kind") or "visual"),
            }
            if "raw_item" in figure:
                metadata["raw_item"] = figure.get("raw_item")
            blocks.append(
                {
                    "block_type": "figure",
                    "text": text,
                    "markdown": markdown,
                    "page_no": _page_no_from_positions(positions),
                    "section_path": [],
                    "metadata": metadata,
                }
            )
        return blocks

    def _run_worker(self, path: Path) -> dict[str, Any]:
        worker_script = self._worker_script_path()
        if not worker_script.exists():
            raise FileNotFoundError(f"RAGFlow DeepDOC worker not found: {worker_script}")

        run_id = uuid.uuid4().hex
        container_dir = f"/tmp/zhishu-ragflow/{run_id}"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            input_copy = tmp / f"input{path.suffix}"
            output_path = tmp / "parse_output.json"
            worker_copy = tmp / "ragflow_deepdoc_worker.py"
            shutil.copy2(path, input_copy)
            shutil.copy2(worker_script, worker_copy)

            self._run(["docker", "exec", self.container_name, "mkdir", "-p", container_dir])
            self._run(
                [
                    "docker",
                    "cp",
                    str(input_copy),
                    f"{self.container_name}:{container_dir}/input{path.suffix}",
                ]
            )
            self._run(
                [
                    "docker",
                    "cp",
                    str(worker_copy),
                    f"{self.container_name}:{container_dir}/ragflow_deepdoc_worker.py",
                ]
            )
            self._run(
                [
                    "docker",
                    "exec",
                    self.container_name,
                    "python",
                    f"{container_dir}/ragflow_deepdoc_worker.py",
                    "--input",
                    f"{container_dir}/input{path.suffix}",
                    "--output",
                    f"{container_dir}/parse_output.json",
                ],
                timeout=900,
            )
            self._run(
                [
                    "docker",
                    "cp",
                    f"{self.container_name}:{container_dir}/parse_output.json",
                    str(output_path),
                ]
            )
            self._run(["docker", "exec", self.container_name, "rm", "-rf", container_dir])
            return json.loads(output_path.read_text(encoding="utf-8"))

    def _worker_script_path(self) -> Path:
        project_dir = Path(__file__).resolve().parents[4]
        return project_dir / "scripts" / "ragflow_deepdoc_worker.py"

    def _run(self, command: list[str], *, timeout: int = 120) -> subprocess.CompletedProcess[str]:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
        )
        if completed.returncode != 0:
            raise RuntimeError(
                "command failed: "
                + " ".join(command)
                + "\nstdout:\n"
                + completed.stdout
                + "\nstderr:\n"
                + completed.stderr
            )
        return completed


def build_ragflow_deepdoc_parser_from_env(
    env: dict[str, str] | None = None,
) -> RagflowDeepDocParser:
    import os

    source = env if env is not None else os.environ
    return RagflowDeepDocParser(
        container_name=source.get("ZHISHU_RAGFLOW_CONTAINER", "docker-ragflow-cpu-1")
    )


def _normalize_positions(raw_positions: Any) -> list[list[int]]:
    positions: list[list[int]] = []
    for raw_position in raw_positions or []:
        if not isinstance(raw_position, (list, tuple)) or len(raw_position) != 5:
            continue
        try:
            positions.append([int(value) for value in raw_position])
        except (TypeError, ValueError):
            continue
    return positions


def _page_no_from_positions(positions: list[list[int]]) -> int | None:
    if not positions:
        return None
    return positions[0][0]


def _page_numbers_from_positions(
    raw_page_numbers: Any,
    positions: list[list[int]],
) -> list[int]:
    if isinstance(raw_page_numbers, list):
        page_numbers: list[int] = []
        for page_no in raw_page_numbers:
            try:
                normalized = int(page_no)
            except (TypeError, ValueError):
                continue
            if normalized not in page_numbers:
                page_numbers.append(normalized)
        return page_numbers
    page_numbers: list[int] = []
    for position in positions:
        if position and position[0] not in page_numbers:
            page_numbers.append(position[0])
    return page_numbers


def _dict_or_empty(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return dict(value)
    return {}


def _block_sort_key(block: dict[str, Any]) -> tuple[int, int, int, int]:
    positions = block.get("metadata", {}).get("position_int", [])
    if positions:
        page_no, left, _, top, _ = positions[0]
        return (
            int(page_no),
            int(top),
            int(left),
            {"heading": 0, "paragraph": 1, "table": 2, "figure": 3}.get(
                str(block.get("block_type") or ""),
                99,
            ),
        )
    return (10**9, 10**9, 10**9, 99)


def _build_markdown_body(*, title: str, blocks: list[dict[str, Any]]) -> str:
    markdown_parts = [f"# {title}"]
    markdown_parts.extend(
        str(block.get("markdown") or "").strip()
        for block in blocks
        if str(block.get("markdown") or "").strip()
    )
    return "\n\n".join(markdown_parts).strip()
