from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from zhishu.application.ingestion.source_import import import_source
from zhishu.application.retrieval.preview import preview_topic_retrieval
from zhishu.domain.sources import SourceType
from zhishu.infrastructure.storage.file_store import FileStore

load_dotenv()


def main() -> None:
    args = parse_args()
    pdf_path = args.pdf.resolve()
    if not pdf_path.exists():
        raise SystemExit(f"PDF not found: {pdf_path}")

    case_name = (
        args.case_name
        or f"{_slug(pdf_path.stem)}-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    )
    case_dir = args.output_root.resolve() / case_name
    workspace_dir = case_dir / "workspace"
    retrieval_dir = case_dir / "retrieval"
    case_dir.mkdir(parents=True, exist_ok=True)
    retrieval_dir.mkdir(parents=True, exist_ok=True)

    store = FileStore(workspace_dir)
    topic = store.create_topic(
        name=args.topic_name or pdf_path.stem,
        description=args.topic_description,
        tags=args.topic_tags,
    )
    source, job = import_source(
        store=store,
        topic_id=topic.topic_id,
        source_type=SourceType.PDF,
        title=pdf_path.stem,
        uri=pdf_path.as_uri(),
        parser_id=args.parser_id,
        tags=args.source_tags,
        metadata={"validation_case": case_name},
    )

    previews: list[dict[str, str]] = []
    for index, query in enumerate(args.query or [], start=1):
        preview = preview_topic_retrieval(
            store=store,
            topic_id=topic.topic_id,
            query=query,
            top_k=args.top_k,
            retrieval_mode="lexical",
        )
        preview_path = retrieval_dir / f"{index:02d}-{_slug(query)[:48] or 'query'}.json"
        preview_path.write_text(
            json.dumps(preview, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        previews.append({"query": query, "path": str(preview_path)})

    source_dir = workspace_dir / "data" / "sources" / source.source_id
    manifest = {
        "case_name": case_name,
        "created_at": datetime.now().isoformat(),
        "pdf_path": str(pdf_path),
        "workspace_dir": str(workspace_dir),
        "topic_id": topic.topic_id,
        "source_id": source.source_id,
        "job_id": job.job_id,
        "job_stage": job.stage.value,
        "parser_id": args.parser_id,
        "source_status": source.status.value,
        "source_title": source.title,
        "source_metadata": source.metadata,
        "artifact_paths": {
            "source_json": str(source_dir / "source.json"),
            "document_md": str(source_dir / "document.md"),
            "blocks_jsonl": str(source_dir / "blocks.jsonl"),
            "chunks_jsonl": str(source_dir / "chunks.jsonl"),
        },
        "retrieval_previews": previews,
    }
    (case_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"case_dir={case_dir}")
    print(f"workspace_dir={workspace_dir}")
    print(f"topic_id={topic.topic_id}")
    print(f"source_id={source.source_id}")
    print(f"job_stage={job.stage.value}")
    print(f"document_md={manifest['artifact_paths']['document_md']}")
    print(f"blocks_jsonl={manifest['artifact_paths']['blocks_jsonl']}")
    print(f"chunks_jsonl={manifest['artifact_paths']['chunks_jsonl']}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run a persistent real PDF ingest case for zhishu."
    )
    parser.add_argument("--pdf", type=Path, required=True, help="Path to a real PDF file.")
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path(".artifacts/runs"),
        help="Directory used to persist validation artifacts.",
    )
    parser.add_argument("--case-name", type=str, default="", help="Stable case directory name.")
    parser.add_argument("--topic-name", type=str, default="", help="Optional topic display name.")
    parser.add_argument("--topic-description", type=str, default="real pdf validation run")
    parser.add_argument("--topic-tags", nargs="*", default=[])
    parser.add_argument("--source-tags", nargs="*", default=[])
    parser.add_argument(
        "--parser-id",
        choices=("naive", "book", "paper"),
        default="naive",
        help="PDF parser family used for ingest and chunk dispatch.",
    )
    parser.add_argument(
        "--query",
        action="append",
        default=[],
        help="Optional retrieval query to persist.",
    )
    parser.add_argument("--top-k", type=int, default=5)
    return parser.parse_args()


def _slug(value: str) -> str:
    normalized = re.sub(r"\s+", "-", value.strip().lower())
    normalized = re.sub(r"[^0-9a-zA-Z\u4e00-\u9fff_-]+", "-", normalized)
    normalized = re.sub(r"-{2,}", "-", normalized).strip("-")
    return normalized or "case"


if __name__ == "__main__":
    main()
