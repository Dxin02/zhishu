# RAGFlow Parser Selection And Multimodal Blocks Design

## Scope

This spec covers only the current RAG backend milestone:

- add backend PDF `parser_id` selection with `naive | book | paper`
- keep `naive` as the default
- preserve multimodal parse results as normalized `table` and `figure` blocks
- keep the implementation backend-only; no frontend changes

This spec does not cover chat, memory, or new retrieval product behavior beyond what is required to keep parsed multimodal content in artifacts and chunking inputs.

## Goal

Make `zhishu` closer to the RAGFlow ingestion model by letting the caller explicitly choose the PDF chunk parser path and by preserving DeepDOC multimodal outputs instead of dropping table and figure data during normalization.

## Constraints

- must use `/home/wdx/miniconda3/envs/zhishu/bin/python` for validation runs
- real validation only; no toy or mock artifacts as completion evidence
- artifacts must be stored under `.artifacts/runs/<case>/`
- do not silently downgrade parser behavior
- ask the user first if a new environment, model, parser backend, or other backend choice is required
- do not touch the frontend

## Current Gap

Current `zhishu` behavior has three mismatches against the intended RAGFlow-aligned backend:

1. PDF ingest does not expose `parser_id`; chunking is implicitly driven by local parser config.
2. Chunking logic is still centered on local modes such as `auto/group/hierarchy` instead of explicit RAGFlow parser families `naive/book/paper`.
3. DeepDOC worker output includes tables, and can support figures, but the wrapper currently normalizes only text sections and drops multimodal blocks from `blocks.jsonl`.

## Chosen Design

### 1. Explicit parser selection

PDF source import accepts a backend field:

- `parser_id: "naive" | "book" | "paper"`

Rules:

- default is `naive`
- the field is accepted on the source import API payload
- the value is propagated through source import, PDF ingest, parser config resolution, and chunk dispatch
- the chosen value is persisted in `source.metadata` and parser metadata so artifacts clearly show which RAGFlow path was used

`markdown` and `web` ingestion continue to ignore this field for behavior, but the API contract remains stable by allowing it on the shared request object.

### 2. Normalized multimodal blocks

`DocumentBlock.block_type` is extended to allow:

- `heading`
- `paragraph`
- `table`
- `figure`

Normalization rules:

- text sections become `heading` or `paragraph`
- extracted table content becomes `table`
- extracted non-table visual content becomes `figure`

Field meaning:

- `text`: searchable text for the block
- `markdown`: readable rich representation when available
- `asset_refs`: reserved for future extracted file/image references
- `metadata`: raw parser details such as `layout_type`, `position_int`, `raw_box`, `figure_kind`, `table_rows`, `table_html`

Naming rule:

- `figure` is the only top-level non-table visual block type
- finer distinctions such as `image`, `chart`, `diagram`, or `photo` are carried in `metadata.figure_kind`

### 3. Parser-specific PDF chunk dispatch

`ragflow_chunking.py` becomes the single dispatch point for RAGFlow-aligned parser families:

- `naive`
- `book`
- `paper`

Behavior expectations:

- `naive` keeps the current token-split plus parent-child path as the default PDF chunker
- `book` follows RAGFlow book-style heading-frequency and hierarchical merge behavior
- `paper` follows RAGFlow paper-style title/abstract aware section grouping

The old local names `auto`, `group`, and `hierarchy` are no longer the external control surface for PDF ingest. Internally, helpers can still be reused, but the backend contract becomes `parser_id`.

### 4. Multimodal retention without separate user mode

Multimodal is a default backend capability, not a separate parser mode.

That means:

- `naive`, `book`, and `paper` all ingest the same normalized block stream
- `table` and `figure` blocks are always preserved when the parser produces them
- this round does not require full RAGFlow-equivalent media-context chunk expansion, but it must not discard the multimodal parse result

For this milestone, chunking remains text-led:

- text-bearing `table` blocks can participate in chunk text if their normalized text is non-empty
- `figure` blocks are preserved in artifacts even if they do not yet drive first-class retrieval chunk generation

This keeps the backend truthful to parsed structure now, without inventing a second retrieval subsystem in the same milestone.

## Data Flow

### Import API

`SourceImportRequest`

- add `parser_id` with default `naive`

### Source import application layer

`import_source(...)`

- accepts `parser_id`
- stores it in source metadata for PDF sources
- passes it to PDF ingest

### PDF ingest

`ingest_pdf_file(...)`

- resolves parser config using the chosen `parser_id`
- persists parser metadata alongside parser output metadata
- writes normalized document artifacts with multimodal blocks intact

### DeepDOC worker and wrapper

Worker responsibilities:

- return text sections
- return table results
- return figure results when available from the underlying parse path

Wrapper responsibilities:

- map worker output into normalized `DocumentBlock` values
- preserve order as much as available from parser output
- retain positional metadata for downstream chunk metadata and validation

### Chunking

`build_pdf_chunks(...)`

- dispatches by `parser_id`
- reuses existing tokenization and metadata shaping where possible
- keeps emitted chunk metadata compatible with the current retrieval/indexing pipeline

## File Responsibilities

- `src/zhishu/api/schemas.py`
  - request schema contract for `parser_id`
- `src/zhishu/api/routes/sources.py`
  - API pass-through for parser selection
- `src/zhishu/application/ingestion/source_import.py`
  - source import propagation and source metadata persistence
- `src/zhishu/application/ingestion/pdf.py`
  - parser config resolution and document normalization entry point
- `src/zhishu/application/ingestion/chunking.py`
  - dispatch into PDF chunking with the chosen parser family
- `src/zhishu/application/ingestion/ragflow_chunking.py`
  - parser-family-specific chunk assembly
- `src/zhishu/infrastructure/ragflow/deepdoc_parser.py`
  - worker output normalization into `paragraph/table/figure`
- `scripts/ragflow_deepdoc_worker.py`
  - parse-only DeepDOC worker with multimodal payload output

## Testing Strategy

Unit tests are only regression protection.

Required regression coverage:

- `parser_id` request default and propagation
- PDF chunk dispatch for `naive`, `book`, `paper`
- DeepDOC normalization producing `table` and `figure` blocks
- existing PDF ingest path still writes `document.md`, `blocks.jsonl`, `chunks.jsonl`

Real validation is the completion gate.

Required real artifacts:

- `document.md`
- `blocks.jsonl`
- `chunks.jsonl`
- retrieval output
- `manifest.json`

Required real checks:

- artifacts live under `.artifacts/runs/<case>/`
- `blocks.jsonl` contains `table` and/or `figure` for the multimodal sample when produced by the parser
- the resulting chunk set remains comparable against `.artifacts/runs/x02-ragflow-parity-20260429h/`

## Risks

### Worker output shape mismatch

RAGFlow parse helpers may expose tables and figures in non-uniform structures. The wrapper must normalize conservatively and preserve raw payload in metadata when exact structure is uncertain.

### Ordering ambiguity across sections and media

If worker output does not provide a single stable merged stream, normalized block order may only be approximately recoverable. Positional metadata must therefore be retained even when order reconstruction is imperfect.

### Paper and book parity drift

Current local helpers only partially resemble RAGFlow `book` and `paper`. The implementation should prefer direct alignment with the reference behavior instead of layering new local abstractions that hide divergence.

## Success Criteria

The milestone is complete when all of the following are true:

- PDF import accepts `parser_id=naive|book|paper` with default `naive`
- chosen parser family reaches chunk dispatch and affects emitted chunks
- DeepDOC normalization preserves `table` and `figure` blocks in `blocks.jsonl`
- a real PDF validation run produces required artifacts under `.artifacts/runs/<case>/`
- no frontend files are modified
