# RAGFlow Parity Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade `zhishu` chunking and retrieval so the current RAG flow is more title-aware, more query-aware, and closer to `RAGFlow` behavior on real validation cases.

**Architecture:** Keep local `DeepDOC parse` as the parser boundary, but replace the naive PDF chunk path with strategy-based chunk builders and a richer retrieval pipeline. The retrieval path will add optional query processing and rerank hooks, while preserving explicit configuration failures instead of silent fallbacks.

**Tech Stack:** Python 3.11, FastAPI, pytest, local file artifacts, Milvus adapter, OpenAI-compatible embedding/LLM providers

---

### Task 1: Add Query Processing And Rerank Provider Boundaries

**Files:**
- Create: `src/zhishu/application/retrieval/query_processing.py`
- Create: `src/zhishu/infrastructure/llm/query_services.py`
- Modify: `src/zhishu/infrastructure/llm/openai_provider.py`
- Modify: `src/zhishu/api/dependencies.py`
- Test: `tests/test_llm_provider.py`

- [ ] **Step 1: Write the failing tests**

```python
def test_build_query_processor_requires_openai_api_key() -> None:
    with pytest.raises(LLMConfigurationError, match="OPENAI_API_KEY"):
        build_query_processor_from_env(env={"ZHISHU_QUERY_PROCESSING_ENABLED": "1"})


def test_build_reranker_requires_openai_api_key() -> None:
    with pytest.raises(LLMConfigurationError, match="OPENAI_API_KEY"):
        build_reranker_from_env(env={"ZHISHU_RERANK_ENABLED": "1"})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_llm_provider.py -k "query_processor or reranker" -v`
Expected: FAIL with missing builder functions

- [ ] **Step 3: Write minimal implementation**

```python
class QueryProcessor(Protocol):
    async def analyze(self, query: str) -> dict[str, Any]: ...


class Reranker(Protocol):
    async def rerank(self, query: str, candidates: list[dict[str, Any]]) -> list[dict[str, Any]]: ...
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_llm_provider.py -k "query_processor or reranker" -v`
Expected: PASS

### Task 2: Replace Naive PDF Chunking With Strategy-Based Chunkers

**Files:**
- Modify: `src/zhishu/application/ingestion/chunking.py`
- Modify: `src/zhishu/application/ingestion/pdf.py`
- Modify: `src/zhishu/domain/chunks.py`
- Test: `tests/test_chunking.py`

- [ ] **Step 1: Write the failing tests**

```python
def test_build_chunks_prefers_title_grouping_for_pdf() -> None:
    chunks = build_chunks(source=source, document=document, parser_config={"chunk_method": "group"})
    assert len(chunks) == 2
    assert chunks[0].section_path == ["第一章"]
    assert "第一章" in chunks[0].metadata["path_text"]


def test_materialize_parent_child_keeps_parent_metadata() -> None:
    materialized = materialize_parent_child_chunks(chunks)
    parent = materialized[0]
    assert parent.available_int == 0
    assert parent.metadata["content_with_weight"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_chunking.py -k "prefers_title_grouping or keeps_parent_metadata" -v`
Expected: FAIL with wrong chunk count or missing metadata

- [ ] **Step 3: Write minimal implementation**

```python
def build_chunks(...):
    if source.source_type.value == "pdf":
        return _build_pdf_chunks(...)
    return _build_section_chunks(...)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_chunking.py -k "prefers_title_grouping or keeps_parent_metadata" -v`
Expected: PASS

### Task 3: Enrich Retrieval Pipeline With Query Analysis, Fusion, And Parent Expansion Debug

**Files:**
- Modify: `src/zhishu/application/retrieval/preview.py`
- Modify: `src/zhishu/api/routes/retrieval.py`
- Modify: `src/zhishu/api/schemas.py`
- Test: `tests/test_retrieval_preview.py`

- [ ] **Step 1: Write the failing tests**

```python
def test_retrieve_preview_includes_query_processing_and_rerank_debug(tmp_path) -> None:
    payload = response.json()
    assert payload["query_analysis"]["rewritten_query"] == "混合检索"
    assert payload["index"]["debug"]["rerank_inputs"]
    assert payload["index"]["debug"]["rerank_outputs"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_retrieval_preview.py -k "query_processing_and_rerank_debug" -v`
Expected: FAIL with missing keys

- [ ] **Step 3: Write minimal implementation**

```python
response["query_analysis"] = {
    "original_query": query,
    "rewritten_query": rewritten_query,
    "keywords": keywords,
    "analysis": analysis,
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_retrieval_preview.py -k "query_processing_and_rerank_debug" -v`
Expected: PASS

### Task 4: Persist Richer Validation Artifacts

**Files:**
- Modify: `scripts/run_real_pdf_ingest.py`
- Modify: `src/zhishu/application/retrieval/preview.py`
- Test: `tests/test_reporting.py`

- [ ] **Step 1: Write the failing tests**

```python
def test_manifest_records_chunk_and_query_pipeline_details(tmp_path) -> None:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["artifact_paths"]["chunks_jsonl"]
    assert manifest["retrieval_previews"][0]["query"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_reporting.py -k "chunk_and_query_pipeline_details" -v`
Expected: FAIL with missing manifest fields

- [ ] **Step 3: Write minimal implementation**

```python
manifest["retrieval_pipeline"] = {
    "query_processing_enabled": args.enable_query_processing,
    "rerank_enabled": args.enable_rerank,
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_reporting.py -k "chunk_and_query_pipeline_details" -v`
Expected: PASS

### Task 5: Run Focused Regression And Real Validation

**Files:**
- Modify: `docs/CURRENT.md`
- Modify: `docs/rag.md`
- Modify: `docs/HANDOFF.md`
- Output: `.artifacts/runs/<new-case>/`

- [ ] **Step 1: Run focused regression suite**

Run: `pytest tests/test_chunking.py tests/test_retrieval_preview.py tests/test_llm_provider.py tests/test_reporting.py -v`
Expected: PASS

- [ ] **Step 2: Run real PDF validation**

Run: `python scripts/run_real_pdf_ingest.py --pdf '#2024冲刺系列#X02分析题押题仿真模板【十页纸】！.pdf' --case-name x02-ragflow-parity-20260429h-plus --query '如何正确认识和把握主观能动性和客观规律性的关系' --query '认识世界和改造世界的关系是什么'`
Expected: New artifact directory with updated `manifest.json`, `document.md`, `blocks.jsonl`, `chunks.jsonl`, and retrieval outputs

- [ ] **Step 3: Update current docs**

```markdown
## 当前状态
- 已增加 title-aware chunking
- 已增加 query processing / rerank pipeline
```

- [ ] **Step 4: Re-run the focused verification after docs if code changed**

Run: `pytest tests/test_chunking.py tests/test_retrieval_preview.py tests/test_llm_provider.py tests/test_reporting.py -v`
Expected: PASS
