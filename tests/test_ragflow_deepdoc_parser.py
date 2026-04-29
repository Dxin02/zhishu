from pathlib import Path

from scripts.ragflow_deepdoc_worker import (
    serialize_figures,
    serialize_tables,
    split_mixed_media_items,
)
from zhishu.infrastructure.ragflow.deepdoc_parser import RagflowDeepDocParser


def test_ragflow_deepdoc_parser_resolves_worker_script_inside_repo() -> None:
    parser = RagflowDeepDocParser()

    worker_script = parser._worker_script_path()
    expected = Path(__file__).resolve().parents[1] / "scripts" / "ragflow_deepdoc_worker.py"

    assert worker_script == expected
    assert worker_script.exists()


def test_ragflow_deepdoc_parser_emits_table_and_figure_blocks(monkeypatch, tmp_path) -> None:
    pdf_path = tmp_path / "sample.pdf"
    pdf_path.write_bytes(b"%PDF fake")
    parser = RagflowDeepDocParser(container_name="test")

    monkeypatch.setattr(
        parser,
        "_run_worker",
        lambda path: {
            "sections": [
                {
                    "text": "第一章",
                    "positions": [[1, 1, 20, 1, 2]],
                    "layout_type": "title",
                    "tag": "@@1\t1\t20\t1\t2##",
                },
                {
                    "text": "正文。",
                    "positions": [[1, 1, 20, 3, 4]],
                    "layout_type": "text",
                    "tag": "@@1\t1\t20\t3\t4##",
                },
            ],
            "tables": [
                {
                    "text": "列1 列2 值1 值2",
                    "html": "<table><tr><th>列1</th><th>列2</th></tr><tr><td>值1</td><td>值2</td></tr></table>",
                    "positions": [[1, 1, 20, 7, 8]],
                    "layout_type": "table",
                }
            ],
            "figures": [
                {
                    "text": "图1 说明",
                    "figure_kind": "diagram",
                    "positions": [[1, 1, 20, 11, 12]],
                    "layout_type": "figure",
                }
            ],
        },
    )

    payload = parser(pdf_path)

    assert [block["block_type"] for block in payload["blocks"]] == [
        "heading",
        "paragraph",
        "table",
        "figure",
    ]
    assert payload["metadata"]["section_count"] == "2"
    assert payload["metadata"]["table_count"] == "1"
    assert payload["metadata"]["figure_count"] == "1"
    assert "<table>" in payload["markdown_body"]
    assert "图1 说明" in payload["markdown_body"]

    table_block = next(block for block in payload["blocks"] if block["block_type"] == "table")
    figure_block = next(block for block in payload["blocks"] if block["block_type"] == "figure")

    assert table_block["metadata"]["position_int"] == [[1, 1, 20, 7, 8]]
    assert table_block["metadata"]["table_html"].startswith("<table>")
    assert figure_block["metadata"]["position_int"] == [[1, 1, 20, 11, 12]]
    assert figure_block["metadata"]["figure_kind"] == "diagram"


def test_serialize_tables_normalizes_tuple_shaped_items_and_page_numbers() -> None:
    serialized = serialize_tables(
        [
            (
                (
                    None,
                    "<table><tr><th>列1</th><th>列2</th></tr><tr><td>值1</td><td>值2</td></tr></table>",
                ),
                [
                    (0, 10, 20, 30, 40),
                    (2, 11, 21, 31, 41),
                ],
            )
        ]
    )

    assert serialized == [
        {
            "text": "列1 列2 值1 值2",
            "html": "<table><tr><th>列1</th><th>列2</th></tr><tr><td>值1</td><td>值2</td></tr></table>",
            "positions": [
                [1, 10, 20, 30, 40],
                [3, 11, 21, 31, 41],
            ],
            "page_numbers": [1, 3],
            "layout_type": "table",
            "raw_item": [
                [
                    None,
                    "<table><tr><th>列1</th><th>列2</th></tr><tr><td>值1</td><td>值2</td></tr></table>",
                ],
                [
                    [0, 10, 20, 30, 40],
                    [2, 11, 21, 31, 41],
                ],
            ],
        }
    ]


def test_serialize_figures_normalizes_tuple_shaped_items_and_page_numbers() -> None:
    serialized = serialize_figures(
        [
            (
                (
                    None,
                    ["图1 说明", "补充描述"],
                ),
                [
                    (0, 5, 15, 25, 35),
                    (1, 6, 16, 26, 36),
                ],
            )
        ]
    )

    assert serialized == [
        {
            "text": "图1 说明\n补充描述",
            "figure_kind": "visual",
            "positions": [
                [1, 5, 15, 25, 35],
                [2, 6, 16, 26, 36],
            ],
            "page_numbers": [1, 2],
            "layout_type": "figure",
            "raw_item": [
                [
                    None,
                    ["图1 说明", "补充描述"],
                ],
                [
                    [0, 5, 15, 25, 35],
                    [1, 6, 16, 26, 36],
                ],
            ],
        }
    ]


def test_split_mixed_media_items_separates_tables_and_figures() -> None:
    mixed_media = [
        (
            (
                None,
                "<table><tr><th>列1</th></tr><tr><td>值1</td></tr></table>",
            ),
            [
                (0, 10, 20, 30, 40),
            ],
        ),
        (
            (
                None,
                ["图1 说明", "补充描述"],
            ),
            [
                (1, 11, 21, 31, 41),
            ],
        ),
    ]

    tables, figures = split_mixed_media_items(mixed_media)

    assert tables == [mixed_media[0]]
    assert figures == [mixed_media[1]]
