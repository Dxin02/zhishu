from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path
from typing import Any


POSITION_TAG_PATTERN = re.compile(r"@@([^#]+?)##")


def sanitize_for_json(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): sanitize_for_json(item) for key, item in value.items() if key != "image"}
    if isinstance(value, list):
        return [sanitize_for_json(item) for item in value]
    if isinstance(value, tuple):
        return [sanitize_for_json(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def positions_from_tag(tag: str) -> list[list[int]]:
    positions: list[list[int]] = []
    for match in POSITION_TAG_PATTERN.finditer(tag or ""):
        parts = match.group(1).split("\t")
        if len(parts) != 5:
            continue
        page_part, left, right, top, bottom = parts
        for page_number in page_part.split("-"):
            try:
                positions.append(
                    [
                        int(float(page_number)),
                        int(float(left)),
                        int(float(right)),
                        int(float(top)),
                        int(float(bottom)),
                    ]
                )
            except ValueError:
                continue
    return positions


def normalize_positions(raw_positions: Any, *, page_offset: int = 0) -> list[list[int]]:
    positions: list[list[int]] = []
    for raw_position in raw_positions or []:
        if not isinstance(raw_position, (list, tuple)) or len(raw_position) != 5:
            continue
        page_no, left, right, top, bottom = raw_position
        try:
            positions.append(
                [
                    int(float(page_no)) + page_offset,
                    int(float(left)),
                    int(float(right)),
                    int(float(top)),
                    int(float(bottom)),
                ]
            )
        except (TypeError, ValueError):
            continue
    return positions


def page_numbers_from_positions(positions: list[list[int]]) -> list[int]:
    page_numbers: list[int] = []
    for position in positions:
        if not position:
            continue
        page_no = position[0]
        if page_no not in page_numbers:
            page_numbers.append(page_no)
    return page_numbers


def stringify_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (list, tuple)):
        parts = [stringify_text(item) for item in value]
        return "\n".join(part for part in parts if part).strip()
    return str(value).strip()


def text_from_html(value: str) -> str:
    if not value:
        return ""
    plain_text = re.sub(r"<[^>]+>", " ", value)
    plain_text = html.unescape(plain_text)
    return re.sub(r"\s+", " ", plain_text).strip()


def serialize_sections(parsed_sections: list[Any], parser: Any) -> list[dict[str, Any]]:
    boxes = list(getattr(parser, "boxes", []) or [])
    serialized = []
    for index, section in enumerate(parsed_sections):
        if isinstance(section, (list, tuple)):
            text = str(section[0] if len(section) > 0 else "")
            tag = str(section[1] if len(section) > 1 else "")
        else:
            text = str(section)
            tag = ""
        box = boxes[index] if index < len(boxes) and isinstance(boxes[index], dict) else {}
        positions = positions_from_tag(tag)
        serialized.append(
            {
                "text": text,
                "tag": tag,
                "positions": positions,
                "page_numbers": page_numbers_from_positions(positions),
                "layout_type": str(box.get("layout_type", "")),
                "raw_box": sanitize_for_json(
                    {
                        key: value
                        for key, value in box.items()
                        if key in {"page_number", "x0", "x1", "top", "bottom", "layout_type", "layoutno"}
                    }
                ),
            }
        )
    return serialized


def serialize_tables(parsed_tables: list[Any]) -> list[dict[str, Any]]:
    serialized = []
    for table in parsed_tables:
        table_content = table[0] if isinstance(table, (list, tuple)) and table else table
        raw_positions = table[1] if isinstance(table, (list, tuple)) and len(table) > 1 else []

        html_value = ""
        text_value = ""
        if isinstance(table_content, dict):
            html_value = stringify_text(table_content.get("html") or table_content.get("markdown"))
            text_value = stringify_text(table_content.get("text")) or text_from_html(html_value)
        elif isinstance(table_content, (list, tuple)):
            html_value = stringify_text(table_content[1] if len(table_content) > 1 else "")
            text_value = text_from_html(html_value) or stringify_text(table_content[1] if len(table_content) > 1 else "")
        else:
            html_value = stringify_text(table_content)
            text_value = text_from_html(html_value) or html_value

        positions = normalize_positions(raw_positions, page_offset=1)
        serialized.append(
            {
                "text": text_value,
                "html": html_value,
                "positions": positions,
                "page_numbers": page_numbers_from_positions(positions),
                "layout_type": "table",
                "raw_item": sanitize_for_json(table),
            }
        )
    return serialized


def serialize_figures(parsed_figures: list[Any]) -> list[dict[str, Any]]:
    serialized = []
    for figure in parsed_figures:
        figure_content = figure[0] if isinstance(figure, (list, tuple)) and figure else figure
        raw_positions = figure[1] if isinstance(figure, (list, tuple)) and len(figure) > 1 else []

        text_value = ""
        figure_kind = "visual"
        if isinstance(figure_content, dict):
            text_value = stringify_text(
                figure_content.get("text")
                or figure_content.get("description")
                or figure_content.get("caption")
            )
            figure_kind = stringify_text(
                figure_content.get("figure_kind") or figure_content.get("kind") or "visual"
            ) or "visual"
        elif isinstance(figure_content, (list, tuple)):
            text_value = stringify_text(figure_content[1] if len(figure_content) > 1 else "")
        else:
            text_value = stringify_text(figure_content)

        positions = normalize_positions(raw_positions, page_offset=1)
        serialized.append(
            {
                "text": text_value,
                "figure_kind": figure_kind,
                "positions": positions,
                "page_numbers": page_numbers_from_positions(positions),
                "layout_type": "figure",
                "raw_item": sanitize_for_json(figure),
            }
        )
    return serialized


def split_mixed_media_items(parsed_media: list[Any]) -> tuple[list[Any], list[Any]]:
    tables: list[Any] = []
    figures: list[Any] = []
    for item in parsed_media or []:
        media_content = item[0] if isinstance(item, (list, tuple)) and item else item
        if isinstance(media_content, dict):
            if any(key in media_content for key in ("figure_kind", "caption", "description")):
                figures.append(item)
            else:
                tables.append(item)
            continue
        if isinstance(media_content, (list, tuple)) and len(media_content) > 1:
            payload = media_content[1]
            if isinstance(payload, list):
                figures.append(item)
                continue
        tables.append(item)
    return tables, figures


def run_worker(args: argparse.Namespace) -> int:
    from rag.app.naive import Pdf

    input_path = Path(args.input)
    parser = Pdf()
    events: list[dict[str, Any]] = []

    def callback(prog: float | None = None, msg: str = "") -> None:
        events.append({"progress": prog, "message": msg})

    sections, media = parser(
        input_path.name,
        binary=input_path.read_bytes(),
        from_page=0,
        to_page=100000,
        callback=callback,
    )
    tables, figures = split_mixed_media_items(media or [])
    payload = {
        "backend": "ragflow-local-worker",
        "stage": "parse-only",
        "filename": input_path.name,
        "events": events,
        "sections": serialize_sections(sections or [], parser),
        "tables": serialize_tables(tables or []),
        "figures": serialize_figures(figures or []),
        "chunks": [],
    }
    Path(args.output).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run RAGFlow DeepDOC parse-only worker.")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    return parser


if __name__ == "__main__":
    try:
        raise SystemExit(run_worker(build_parser().parse_args()))
    except Exception as exc:
        print(f"ragflow_deepdoc_worker failed: {exc}", file=sys.stderr)
        raise
