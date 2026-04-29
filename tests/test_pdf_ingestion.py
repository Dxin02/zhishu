import json
import sys
from pathlib import Path
from types import SimpleNamespace

import scripts.run_real_pdf_ingest as run_real_pdf_ingest
import zhishu.application.ingestion.pdf as pdf_ingestion

from zhishu.application.ingestion.pdf import (
    DEFAULT_PDF_PARSER_CONFIG,
    _resolve_pdf_parser_config,
    ingest_pdf_file,
)
from zhishu.domain.jobs import IngestStage
from zhishu.domain.sources import SourceType
from zhishu.infrastructure.storage.file_store import FileStore


def test_ingest_pdf_file_uses_parser_output_and_writes_artifacts(tmp_path) -> None:
    store = FileStore(tmp_path)
    pdf_path = tmp_path / "paper.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 fake")

    def parser(path: Path) -> dict:
        assert path == pdf_path
        return {
            "title": "Agent Paper",
            "markdown_body": "# Agent Paper\n\n工具调用需要状态管理。",
            "blocks": [
                {
                    "block_id": "b0001",
                    "block_type": "heading",
                    "text": "Agent Paper",
                    "markdown": "# Agent Paper",
                    "page_no": 1,
                    "section_path": ["Agent Paper"],
                },
                {
                    "block_id": "b0002",
                    "block_type": "paragraph",
                    "text": "工具调用需要状态管理。",
                    "markdown": "工具调用需要状态管理。",
                    "page_no": 1,
                    "section_path": ["Agent Paper"],
                },
            ],
            "metadata": {"parser": "fake_mineru"},
        }

    source, document, job = ingest_pdf_file(
        store=store,
        path=pdf_path,
        source_id="src_pdf",
        topic_id="topic_001",
        parser=parser,
    )

    assert source.source_type == SourceType.PDF
    assert source.title == "Agent Paper"
    assert document.blocks[1].page_no == 1
    assert store.get_chunks("src_pdf")[0].citation_anchor == "p1#b0002"
    assert job.stage == IngestStage.CHUNKED
    assert store.get_job("job_src_pdf") == job


def test_ingest_pdf_file_defaults_to_naive_chunking_for_pdf(tmp_path) -> None:
    store = FileStore(tmp_path)
    pdf_path = tmp_path / "paper.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 fake")

    source, document, job = ingest_pdf_file(
        store=store,
        path=pdf_path,
        source_id="src_pdf_parent",
        topic_id="topic_001",
        parser=lambda path: {
            "title": "Agent Paper",
            "markdown_body": "# Agent Paper\n\n第一段\n\n第二段",
            "blocks": [
                {
                    "block_id": "b0001",
                    "block_type": "paragraph",
                    "text": "第一段",
                    "markdown": "第一段",
                    "page_no": 1,
                    "section_path": [],
                },
                {
                    "block_id": "b0002",
                    "block_type": "paragraph",
                    "text": "第二段",
                    "markdown": "第二段",
                    "page_no": 1,
                    "section_path": [],
                },
            ],
            "metadata": {"parser": "fake_ragflow_deepdoc"},
        },
    )

    chunks = store.get_chunks(source.source_id)
    assert document.blocks[0].text == "第一段"
    assert job.stage == IngestStage.CHUNKED
    assert len(chunks) == 1
    assert chunks[0].available_int == 1
    assert not chunks[0].mom_id
    assert "mom_with_weight" not in chunks[0].metadata
    assert chunks[0].text == "第一段\n第二段"


def test_default_pdf_parser_config_matches_ragflow_chunk_budget() -> None:
    assert DEFAULT_PDF_PARSER_CONFIG["chunk_token_num"] == 512
    assert DEFAULT_PDF_PARSER_CONFIG["delimiter"] == "\n"


def test_resolve_pdf_parser_config_uses_source_metadata_parser_id() -> None:
    assert _resolve_pdf_parser_config(parsed={}, source_metadata={"parser_id": "naive"}) == {
        **DEFAULT_PDF_PARSER_CONFIG,
        "parser_id": "naive",
    }


def test_resolve_pdf_parser_config_maps_book_and_paper() -> None:
    book_config = _resolve_pdf_parser_config(parsed={}, source_metadata={"parser_id": "book"})
    paper_config = _resolve_pdf_parser_config(parsed={}, source_metadata={"parser_id": "paper"})

    assert book_config["parser_id"] == "book"
    assert book_config["chunk_method"] == "book"
    assert book_config["chunk_token_num"] == 512
    assert paper_config["parser_id"] == "paper"
    assert paper_config["chunk_method"] == "paper"
    assert paper_config["chunk_token_num"] == 512


def test_resolve_pdf_parser_config_maps_direct_parsed_parser_id() -> None:
    book_config = _resolve_pdf_parser_config(parsed={"parser_id": "book"})
    paper_config = _resolve_pdf_parser_config(parsed={"parser_id": "paper"})

    assert book_config["parser_id"] == "book"
    assert book_config["chunk_method"] == "book"
    assert paper_config["parser_id"] == "paper"
    assert paper_config["chunk_method"] == "paper"


def test_resolve_pdf_parser_config_prefers_source_metadata_over_direct_parsed_parser_id() -> None:
    resolved = _resolve_pdf_parser_config(
        parsed={"parser_id": "paper"},
        source_metadata={"parser_id": "book"},
    )

    assert resolved["parser_id"] == "book"
    assert resolved["chunk_method"] == "book"


def test_ingest_pdf_file_preserves_requested_parser_id_over_parser_payload(monkeypatch, tmp_path) -> None:
    store = FileStore(tmp_path)
    pdf_path = tmp_path / "paper.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 fake")
    seen: dict[str, object] = {}

    def fake_build_chunks(*, source, document, parser_config, max_chars=800):
        seen["source"] = source
        seen["parser_config"] = parser_config
        return []

    monkeypatch.setattr(pdf_ingestion, "build_chunks", fake_build_chunks)
    monkeypatch.setattr(pdf_ingestion, "materialize_parent_child_chunks", lambda chunks: chunks)

    source, _document, _job = ingest_pdf_file(
        store=store,
        path=pdf_path,
        source_id="src_pdf_requested_parser",
        topic_id="topic_001",
        metadata={"parser_id": "paper"},
        parser=lambda path: {
            "title": "Agent Paper",
            "parser_id": "book",
            "parser_config": {"parser_id": "book", "chunk_method": "book"},
            "markdown_body": "# Agent Paper\n\n第一段。",
            "blocks": [
                {
                    "block_id": "b0001",
                    "block_type": "paragraph",
                    "text": "第一段。",
                    "markdown": "第一段。",
                    "page_no": 1,
                    "section_path": [],
                }
            ],
            "metadata": {"parser_id": "book", "parser": "fake_ragflow_deepdoc"},
        },
    )

    assert source.metadata["parser_id"] == "paper"
    assert seen["parser_config"]["parser_id"] == "paper"
    assert seen["parser_config"]["chunk_method"] == "paper"


def test_run_real_pdf_ingest_parse_args_defaults_parser_id_to_naive(
    monkeypatch, tmp_path
) -> None:
    pdf_path = tmp_path / "paper.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 fake")
    monkeypatch.setattr(
        sys,
        "argv",
        ["run_real_pdf_ingest.py", "--pdf", str(pdf_path)],
    )

    args = run_real_pdf_ingest.parse_args()

    assert args.parser_id == "naive"


def test_run_real_pdf_ingest_main_passes_parser_id_and_persists_manifest(
    monkeypatch, tmp_path
) -> None:
    pdf_path = tmp_path / "paper.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 fake")
    output_root = tmp_path / "runs"
    seen: dict[str, object] = {}

    monkeypatch.setattr(
        run_real_pdf_ingest,
        "parse_args",
        lambda: SimpleNamespace(
            pdf=pdf_path,
            output_root=output_root,
            case_name="case-a",
            topic_name="",
            topic_description="real pdf validation run",
            topic_tags=[],
            source_tags=[],
            query=[],
            top_k=5,
            parser_id="paper",
        ),
    )

    class FakeStore:
        def __init__(self, workspace_dir: Path) -> None:
            self.workspace_dir = workspace_dir

        def create_topic(self, *, name: str, description: str, tags: list[str]):
            seen["topic"] = {"name": name, "description": description, "tags": tags}
            return SimpleNamespace(topic_id="topic_001")

    def fake_import_source(**kwargs):
        seen["import_source"] = kwargs
        return (
            SimpleNamespace(
                source_id="src_001",
                status=SimpleNamespace(value="chunked"),
                title="paper",
                metadata={"validation_case": "case-a", "parser_id": "paper"},
            ),
            SimpleNamespace(
                job_id="job_001",
                stage=SimpleNamespace(value="chunked"),
            ),
        )

    monkeypatch.setattr(run_real_pdf_ingest, "FileStore", FakeStore)
    monkeypatch.setattr(run_real_pdf_ingest, "import_source", fake_import_source)

    run_real_pdf_ingest.main()

    manifest = json.loads((output_root / "case-a" / "manifest.json").read_text(encoding="utf-8"))
    assert seen["import_source"]["parser_id"] == "paper"
    assert manifest["parser_id"] == "paper"
    assert manifest["source_metadata"]["parser_id"] == "paper"
