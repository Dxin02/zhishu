# RAGFlow Parser Selection And Multimodal Blocks Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add backend PDF `parser_id` selection for `naive | book | paper`, preserve DeepDOC `table` and `figure` outputs as normalized blocks, and verify the result with real PDF artifacts.

**Architecture:** Keep the existing `sources -> source_import -> pdf -> chunking -> ragflow_chunking` pipeline, but make parser family explicit in the API and parser config. Normalize DeepDOC multimodal output into `DocumentBlock` entries with strong `block_type` values, then dispatch chunk generation by `parser_id` while preserving current chunk metadata shape.

**Tech Stack:** FastAPI, Pydantic, Python dataclasses, pytest, local file artifacts, RAGFlow DeepDOC worker via Docker, `/home/wdx/miniconda3/envs/zhishu/bin/python`

---

### Task 1: Add `parser_id` To The Import Contract

**Files:**
- Modify: `src/zhishu/api/schemas.py:37-45`
- Modify: `src/zhishu/api/routes/sources.py:35-65`
- Modify: `src/zhishu/application/ingestion/source_import.py:23-60`
- Test: `tests/test_source_import_jobs.py`

- [ ] **Step 1: Write the failing tests**

```python
def test_source_import_request_defaults_parser_id_to_naive() -> None:
    payload = SourceImportRequest(
        topic_id="topic_001",
        source_type=SourceType.PDF,
        title="Paper",
        uri="/tmp/paper.pdf",
    )

    assert payload.parser_id == "naive"


def test_import_pdf_persists_requested_parser_id(tmp_path) -> None:
    store = FileStore(tmp_path)
    topic = store.create_topic(name="PDF", description="", tags=[])
    pdf_path = tmp_path / "paper.pdf"
    pdf_path.write_bytes(b"%PDF fake")

    source, _job = import_source(
        store=store,
        topic_id=topic.topic_id,
        source_type=SourceType.PDF,
        title="Paper",
        uri=str(pdf_path),
        parser_id="paper",
        pdf_parser=lambda path: {
            "title": "Parsed Paper",
            "markdown_body": "# Parsed Paper\n\n正文。",
            "blocks": [{"block_type": "paragraph", "text": "正文。", "page_no": 1}],
        },
    )

    assert source.metadata["parser_id"] == "paper"
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
/home/wdx/miniconda3/envs/zhishu/bin/python -m pytest tests/test_source_import_jobs.py -k "parser_id or defaults_parser_id" -v
```

Expected: FAIL because `SourceImportRequest` and `import_source(...)` do not accept `parser_id`.

- [ ] **Step 3: Write the minimal implementation**

```python
# src/zhishu/api/schemas.py
class SourceImportRequest(BaseModel):
    topic_id: str
    source_type: SourceType
    parser_id: Literal["naive", "book", "paper"] = "naive"
    title: str = Field(min_length=1)
    uri: str | None = None
    content: str | None = None
    tags: list[str] = Field(default_factory=list)
    metadata: dict[str, str] = Field(default_factory=dict)


# src/zhishu/api/routes/sources.py
source, _job = run_source_import(
    store=store,
    topic_id=payload.topic_id,
    source_type=payload.source_type,
    parser_id=payload.parser_id,
    title=payload.title,
    uri=payload.uri,
    content=payload.content,
    tags=payload.tags,
    metadata=payload.metadata,
)


# src/zhishu/application/ingestion/source_import.py
def import_source(
    *,
    store: FileStore,
    topic_id: str,
    source_type: SourceType,
    parser_id: str = "naive",
    title: str,
    uri: str | None = None,
    content: str | None = None,
    tags: list[str] | None = None,
    metadata: dict[str, str] | None = None,
    pdf_parser: Any | None = None,
) -> tuple[Source, IngestJob]:
    base_metadata = dict(metadata or {})
    if source_type == SourceType.PDF:
        base_metadata["parser_id"] = parser_id
    source = Source(
        source_id=source_id,
        topic_id=topic_id,
        source_type=source_type,
        title=title,
        uri=_default_uri(source_id=source_id, source_type=source_type, uri=uri),
        status=SourceStatus.CREATED,
        tags=tags or [],
        metadata=base_metadata,
    )
```

- [ ] **Step 4: Run tests to verify they pass**

Run:

```bash
/home/wdx/miniconda3/envs/zhishu/bin/python -m pytest tests/test_source_import_jobs.py -k "parser_id or defaults_parser_id" -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add tests/test_source_import_jobs.py src/zhishu/api/schemas.py src/zhishu/api/routes/sources.py src/zhishu/application/ingestion/source_import.py
git commit -m "feat: add pdf parser selection contract"
```

### Task 2: Resolve PDF Parser Config From `parser_id`

**Files:**
- Modify: `src/zhishu/application/ingestion/pdf.py:15-24`
- Modify: `src/zhishu/application/ingestion/source_import.py:117-127`
- Test: `tests/test_pdf_ingestion.py`

- [ ] **Step 1: Write the failing tests**

```python
def test_ingest_pdf_file_uses_parser_id_to_resolve_naive_config(tmp_path) -> None:
    store = FileStore(tmp_path)
    pdf_path = tmp_path / "paper.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 fake")

    source, _document, _job = ingest_pdf_file(
        store=store,
        path=pdf_path,
        source_id="src_pdf",
        topic_id="topic_001",
        parser=lambda path: {
            "title": "Agent Paper",
            "markdown_body": "# Agent Paper\n\n第一段。",
            "blocks": [{"block_type": "paragraph", "text": "第一段。", "page_no": 1}],
            "metadata": {"parser": "fake"},
        },
        metadata={"parser_id": "naive"},
    )

    assert source.metadata["parser_id"] == "naive"
    assert store.get_chunks(source.source_id)


def test_resolve_pdf_parser_config_maps_book_and_paper() -> None:
    assert _resolve_pdf_parser_config({"metadata": {"parser_id": "book"}})["parser_id"] == "book"
    assert _resolve_pdf_parser_config({"metadata": {"parser_id": "paper"}})["parser_id"] == "paper"
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
/home/wdx/miniconda3/envs/zhishu/bin/python -m pytest tests/test_pdf_ingestion.py -k "parser_id or resolve_pdf_parser_config" -v
```

Expected: FAIL because parser config does not derive from `parser_id`.

- [ ] **Step 3: Write the minimal implementation**

```python
DEFAULT_PDF_PARSER_CONFIG = {
    "parser_id": "naive",
    "chunk_method": "naive",
    "chunk_token_num": 512,
    "delimiter": "\n",
    "parent_child": {"use_parent_child": False, "children_delimiter": "\n"},
}


def _resolve_pdf_parser_config(parsed: dict[str, Any]) -> dict[str, Any]:
    parser_config = parsed.get("parser_config")
    if isinstance(parser_config, dict):
        resolved = dict(DEFAULT_PDF_PARSER_CONFIG)
        resolved.update(parser_config)
        return resolved

    parser_id = str(
        (parsed.get("metadata") or {}).get("parser_id")
        or DEFAULT_PDF_PARSER_CONFIG["parser_id"]
    ).strip().lower()

    if parser_id == "book":
        return {**DEFAULT_PDF_PARSER_CONFIG, "parser_id": "book", "chunk_method": "book"}
    if parser_id == "paper":
        return {**DEFAULT_PDF_PARSER_CONFIG, "parser_id": "paper", "chunk_method": "paper"}
    return dict(DEFAULT_PDF_PARSER_CONFIG)
```

- [ ] **Step 4: Run tests to verify they pass**

Run:

```bash
/home/wdx/miniconda3/envs/zhishu/bin/python -m pytest tests/test_pdf_ingestion.py -k "parser_id or resolve_pdf_parser_config" -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add tests/test_pdf_ingestion.py src/zhishu/application/ingestion/pdf.py src/zhishu/application/ingestion/source_import.py
git commit -m "feat: resolve pdf parser config from parser id"
```

### Task 3: Dispatch Chunking By `naive | book | paper`

**Files:**
- Modify: `src/zhishu/application/ingestion/chunking.py:11-26`
- Modify: `src/zhishu/application/ingestion/ragflow_chunking.py:90-144`
- Test: `tests/test_chunking.py`

- [ ] **Step 1: Write the failing tests**

```python
def test_build_chunks_uses_book_chunker_name_for_pdf() -> None:
    source = Source(
        source_id="src_pdf",
        topic_id="topic_001",
        source_type=SourceType.PDF,
        title="real.pdf",
        uri="file:///tmp/real.pdf",
        status=SourceStatus.CHUNKED,
    )
    document = NormalizedDocument(
        doc_id="src_pdf",
        source_id="src_pdf",
        title="real.pdf",
        language="zh",
        markdown_body="# 第一章\n\n第一段。",
        blocks=[
            DocumentBlock(block_id="b0001", block_type="heading", text="第一章", metadata={"layout_type": "title"}),
            DocumentBlock(block_id="b0002", block_type="paragraph", text="第一段。", metadata={"layout_type": "text"}),
        ],
    )

    chunks = build_chunks(source=source, document=document, parser_config={"parser_id": "book"})

    assert chunks
    assert chunks[0].metadata["chunker"] == "local-ragflow-style-book"


def test_build_chunks_uses_paper_chunker_name_for_pdf() -> None:
    source = Source(
        source_id="src_pdf",
        topic_id="topic_001",
        source_type=SourceType.PDF,
        title="paper.pdf",
        uri="file:///tmp/paper.pdf",
        status=SourceStatus.CHUNKED,
    )
    document = NormalizedDocument(
        doc_id="src_pdf",
        source_id="src_pdf",
        title="paper.pdf",
        language="zh",
        markdown_body="# 论文标题\n\n摘要\n\n这里是摘要正文。\n\n1. 引言\n\n这里是引言。",
        blocks=[
            DocumentBlock(block_id="b0001", block_type="heading", text="论文标题", metadata={"layout_type": "title"}),
            DocumentBlock(block_id="b0002", block_type="paragraph", text="摘要", metadata={"layout_type": "text", "abstract": True}),
            DocumentBlock(block_id="b0003", block_type="paragraph", text="这里是摘要正文。", metadata={"layout_type": "text", "abstract": True}),
            DocumentBlock(block_id="b0004", block_type="heading", text="1. 引言", metadata={"layout_type": "title"}),
            DocumentBlock(block_id="b0005", block_type="paragraph", text="这里是引言。", metadata={"layout_type": "text"}),
        ],
    )
    chunks = build_chunks(source=source, document=document, parser_config={"parser_id": "paper"})
    assert chunks[0].metadata["chunker"] == "local-ragflow-style-paper"
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
/home/wdx/miniconda3/envs/zhishu/bin/python -m pytest tests/test_chunking.py -k "book_chunker_name or paper_chunker_name" -v
```

Expected: FAIL because the chunker only exposes `auto/group/hierarchy/naive`.

- [ ] **Step 3: Write the minimal implementation**

```python
def build_pdf_chunks(
    *,
    source: Source,
    document: NormalizedDocument,
    max_chars: int,
    parser_config: dict,
) -> list[Chunk]:
    parser_id = str(
        parser_config.get("parser_id") or parser_config.get("chunk_method") or "naive"
    ).strip().lower()
    line_records = _extract_line_records(document)

    if parser_id == "book":
        levels = _resolve_title_levels(line_records)
        groups = _build_group_record_groups(line_records=line_records, levels=levels)
        return _renumber_chunks(
            source=source,
            chunks=_materialize_record_groups(
                source=source,
                groups=groups,
                child_delimiter=_normalize_child_delimiter(parser_config),
                chunker_name="local-ragflow-style-book",
                split_children=False,
            ),
        )

    if parser_id == "paper":
        groups = _build_paper_record_groups(line_records=line_records)
        return _renumber_chunks(
            source=source,
            chunks=_materialize_record_groups(
                source=source,
                groups=groups,
                child_delimiter=_normalize_child_delimiter(parser_config),
                chunker_name="local-ragflow-style-paper",
                split_children=False,
            ),
        )

    groups = _build_token_record_groups(
        line_records=line_records,
        parser_config=parser_config,
        max_chars=max_chars,
    )
    return _renumber_chunks(
        source=source,
        chunks=_materialize_record_groups(
            source=source,
            groups=groups,
            child_delimiter=_normalize_child_delimiter(parser_config),
            chunker_name="local-ragflow-style-naive",
            split_children=True,
        ),
    )
```

- [ ] **Step 4: Run tests to verify they pass**

Run:

```bash
/home/wdx/miniconda3/envs/zhishu/bin/python -m pytest tests/test_chunking.py -k "book_chunker_name or paper_chunker_name" -v
```

Expected: PASS.

- [ ] **Step 5: Run the broader chunking regression**

Run:

```bash
/home/wdx/miniconda3/envs/zhishu/bin/python -m pytest tests/test_chunking.py tests/test_pdf_ingestion.py -v
```

Expected: PASS, including existing naive parent-child coverage.

- [ ] **Step 6: Commit**

```bash
git add tests/test_chunking.py tests/test_pdf_ingestion.py src/zhishu/application/ingestion/chunking.py src/zhishu/application/ingestion/ragflow_chunking.py
git commit -m "feat: dispatch pdf chunking by ragflow parser id"
```

### Task 4: Preserve DeepDOC `table` And `figure` Blocks

**Files:**
- Modify: `scripts/ragflow_deepdoc_worker.py:1-107`
- Modify: `src/zhishu/infrastructure/ragflow/deepdoc_parser.py:18-61`
- Test: `tests/test_ragflow_deepdoc_parser.py`
- Test: `tests/test_pdf_ingestion.py`

- [ ] **Step 1: Write the failing tests**

```python
def test_ragflow_deepdoc_parser_emits_table_and_figure_blocks(monkeypatch, tmp_path) -> None:
    pdf_path = tmp_path / "sample.pdf"
    pdf_path.write_bytes(b"%PDF fake")
    parser = RagflowDeepDocParser(container_name="test")

    monkeypatch.setattr(
        parser,
        "_run_worker",
        lambda path: {
            "sections": [{"text": "正文。", "positions": [[1, 1, 2, 3, 4]], "layout_type": "text"}],
            "tables": [{"text": "列1 列2", "html": "<table><tr><td>列1</td><td>列2</td></tr></table>", "positions": [[1, 5, 6, 7, 8]]}],
            "figures": [{"text": "图1 说明", "figure_kind": "image", "positions": [[1, 9, 10, 11, 12]]}],
        },
    )

    payload = parser(pdf_path)

    block_types = [block["block_type"] for block in payload["blocks"]]
    assert "paragraph" in block_types
    assert "table" in block_types
    assert "figure" in block_types
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
/home/wdx/miniconda3/envs/zhishu/bin/python -m pytest tests/test_ragflow_deepdoc_parser.py tests/test_pdf_ingestion.py -k "table_and_figure_blocks" -v
```

Expected: FAIL because the wrapper only serializes `sections`.

- [ ] **Step 3: Write the minimal implementation**

```python
# scripts/ragflow_deepdoc_worker.py
payload = {
    "backend": "ragflow-local-worker",
    "stage": "parse-only",
    "filename": input_path.name,
    "events": events,
    "sections": serialize_sections(sections or [], parser),
    "tables": serialize_tables(tables or []),
    "figures": serialize_figures(parser),
}


# src/zhishu/infrastructure/ragflow/deepdoc_parser.py
def __call__(self, path: Path) -> dict[str, Any]:
    worker_output = self._run_worker(path)
    blocks = []
    blocks.extend(self._section_blocks(worker_output.get("sections", [])))
    blocks.extend(self._table_blocks(worker_output.get("tables", [])))
    blocks.extend(self._figure_blocks(worker_output.get("figures", [])))
    blocks.sort(key=_block_sort_key)
    return {
        "title": path.stem,
        "markdown_body": _build_markdown_body(path.stem, blocks),
        "blocks": blocks,
        "metadata": {
            "parser": "ragflow_deepdoc",
            "parser_backend": "ragflow-docker",
            "parser_stage": "parse-only",
            "ragflow_container": self.container_name,
            "section_count": str(sum(block["block_type"] in {"heading", "paragraph"} for block in blocks)),
            "table_count": str(sum(block["block_type"] == "table" for block in blocks)),
            "figure_count": str(sum(block["block_type"] == "figure" for block in blocks)),
        },
        "raw_parser_state": worker_output,
    }
```

- [ ] **Step 4: Run tests to verify they pass**

Run:

```bash
/home/wdx/miniconda3/envs/zhishu/bin/python -m pytest tests/test_ragflow_deepdoc_parser.py tests/test_pdf_ingestion.py -k "table_and_figure_blocks" -v
```

Expected: PASS.

- [ ] **Step 5: Run the broader parser regression**

Run:

```bash
/home/wdx/miniconda3/envs/zhishu/bin/python -m pytest tests/test_ragflow_deepdoc_parser.py tests/test_pdf_ingestion.py tests/test_source_import_jobs.py -v
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add tests/test_ragflow_deepdoc_parser.py tests/test_pdf_ingestion.py scripts/ragflow_deepdoc_worker.py src/zhishu/infrastructure/ragflow/deepdoc_parser.py
git commit -m "feat: preserve deepdoc multimodal blocks"
```

### Task 5: Thread `parser_id` Through Real PDF Validation

**Files:**
- Modify: `scripts/run_real_pdf_ingest.py:1-120`
- Modify: `src/zhishu/application/ingestion/pdf.py:27-96`
- Test: `tests/test_pdf_ingestion.py`

- [ ] **Step 1: Write the failing tests**

```python
def test_run_real_pdf_ingest_parser_id_argument_defaults_to_naive() -> None:
    parser = parse_args(["--pdf", "sample.pdf"])
    assert parser.parser_id == "naive"
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
/home/wdx/miniconda3/envs/zhishu/bin/python -m pytest tests/test_pdf_ingestion.py -k "parser_id_argument_defaults_to_naive" -v
```

Expected: FAIL because the script does not accept `--parser-id`.

- [ ] **Step 3: Write the minimal implementation**

```python
# scripts/run_real_pdf_ingest.py
parser.add_argument(
    "--parser-id",
    choices=["naive", "book", "paper"],
    default="naive",
)

source, job = import_source(
    store=store,
    topic_id=topic.topic_id,
    source_type=SourceType.PDF,
    parser_id=args.parser_id,
    title=pdf_path.stem,
    uri=pdf_path.as_uri(),
    tags=args.source_tags,
    metadata={"validation_case": case_name},
)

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
    "artifact_paths": {
        "source_json": str(source_dir / "source.json"),
        "document_md": str(source_dir / "document.md"),
        "blocks_jsonl": str(source_dir / "blocks.jsonl"),
        "chunks_jsonl": str(source_dir / "chunks.jsonl"),
    },
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run:

```bash
/home/wdx/miniconda3/envs/zhishu/bin/python -m pytest tests/test_pdf_ingestion.py -k "parser_id_argument_defaults_to_naive" -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add tests/test_pdf_ingestion.py scripts/run_real_pdf_ingest.py src/zhishu/application/ingestion/pdf.py
git commit -m "feat: support parser id in real pdf validation script"
```

### Task 6: Run Real Validation And Update Current Docs

**Files:**
- Modify: `docs/CURRENT.md`
- Modify: `docs/rag.md`
- Modify: `docs/HANDOFF.md`
- Artifact: `.artifacts/runs/<case>/`

- [ ] **Step 1: Run targeted unit regression before real validation**

Run:

```bash
/home/wdx/miniconda3/envs/zhishu/bin/python -m pytest tests/test_source_import_jobs.py tests/test_pdf_ingestion.py tests/test_chunking.py tests/test_ragflow_deepdoc_parser.py -v
```

Expected: PASS.

- [ ] **Step 2: Run real ingest for the multimodal sample with `naive`**

Run:

```bash
/home/wdx/miniconda3/envs/zhishu/bin/python scripts/run_real_pdf_ingest.py \
  --pdf /home/wdx/Project/zhishu/中医临床诊疗智能助手20251217.pdf \
  --case-name tcm-pdf-multimodal-20260429b \
  --parser-id naive
```

Expected: creates `.artifacts/runs/tcm-pdf-multimodal-20260429b/` and prints the artifact paths.

- [ ] **Step 3: Verify artifact content**

Run:

```bash
rg -n '"block_type": "(table|figure)"' .artifacts/runs/tcm-pdf-multimodal-20260429b/workspace/data/sources/*/blocks.jsonl
```

Expected: at least one `table` or `figure` block for the multimodal sample.

- [ ] **Step 4: Persist retrieval output when the run includes queries**

Run:

```bash
/home/wdx/miniconda3/envs/zhishu/bin/python scripts/run_real_pdf_ingest.py \
  --pdf /home/wdx/Project/zhishu/#2024冲刺系列#X02分析题押题仿真模板【十页纸】！.pdf \
  --case-name x02-zhishu-ragflow-parser-20260429b \
  --parser-id naive \
  --query "如何正确认识和把握主观能动性和客观规律性的关系" \
  --query "认识世界和改造世界的关系是什么"
```

Expected: creates `manifest.json`, `document.md`, `blocks.jsonl`, `chunks.jsonl`, and retrieval files under `.artifacts/runs/x02-zhishu-ragflow-parser-20260429b/`.

- [ ] **Step 5: Compare the result against the fixed baseline**

Run:

```bash
diff -u \
  .artifacts/runs/x02-ragflow-parity-20260429h/manifest.json \
  .artifacts/runs/x02-zhishu-ragflow-parser-20260429b/manifest.json
```

Expected: differences should be explainable by parser metadata or chunk ids, not by missing artifact classes.

- [ ] **Step 6: Rewrite current docs after validation**

```markdown
## docs/CURRENT.md
- 当前状态
  - 后端已支持 `parser_id: naive|book|paper`
  - DeepDOC `table/figure` 已进入 normalized blocks
  - 最新真实 rerun: `.artifacts/runs/x02-zhishu-ragflow-parser-20260429b/`

## docs/rag.md
- 当前实现
  - PDF parse 保留 `paragraph/table/figure`
  - chunk dispatch 使用 `parser_id`

## docs/HANDOFF.md
- 下一会话建议
  1. 继续对齐 `book` / `paper` 的更细粒度输出差异
  2. 评估 `figure` 是否需要进入检索 chunk
```

- [ ] **Step 7: Run a final verification pass**

Run:

```bash
/home/wdx/miniconda3/envs/zhishu/bin/python -m pytest tests/test_source_import_jobs.py tests/test_pdf_ingestion.py tests/test_chunking.py tests/test_ragflow_deepdoc_parser.py -v
```

Expected: PASS, and the artifact directories already exist with required files.

- [ ] **Step 8: Commit**

```bash
git add docs/CURRENT.md docs/rag.md docs/HANDOFF.md .artifacts/runs/tcm-pdf-multimodal-20260429b .artifacts/runs/x02-zhishu-ragflow-parser-20260429b
git commit -m "feat: align parser selection and multimodal ragflow ingest"
```
