from __future__ import annotations

import json
import re
from dataclasses import dataclass

from zhishu.domain.chunks import Chunk
from zhishu.domain.documents import DocumentBlock, NormalizedDocument
from zhishu.domain.sources import Source

try:
    import tiktoken
except ImportError:  # pragma: no cover
    tiktoken = None  # type: ignore[assignment]


ASCII_PATTERN = re.compile(r"[a-z0-9_]+", re.IGNORECASE)
CJK_PATTERN = re.compile(r"[\u4e00-\u9fff]+")
BODY_LEVEL = 10**9
MIN_GROUP_TOKENS = 32
MAX_GROUP_TOKENS = 1024
TOKEN_ENCODER = tiktoken.get_encoding("cl100k_base") if tiktoken is not None else None
TITLE_PATTERNS: list[list[str]] = [
    [r"^第[一二三四五六七八九十百千0-9]+[章节部分篇].*$"],
    [r"^[一二三四五六七八九十]+[、.．].*$", r"^\([一二三四五六七八九十]+\).*$", r"^（[一二三四五六七八九十]+）.*$"],
    [r"^[0-9]+[、.．].*$", r"^\([0-9]+\).*$", r"^（[0-9]+）.*$"],
]


@dataclass(slots=True)
class LineRecord:
    block: DocumentBlock
    text: str
    doc_type: str
    layout: str
    is_heading: bool = False
    level: int = BODY_LEVEL


class _ChunkNode:
    def __init__(
        self,
        level: int,
        title_indexes: list[int] | None = None,
        body_indexes: list[int] | None = None,
    ) -> None:
        self.level = level
        self.title_indexes = title_indexes or []
        self.body_indexes = body_indexes or []
        self.children: list[_ChunkNode] = []

    def add_child(self, child: "_ChunkNode") -> None:
        self.children.append(child)

    def add_body_index(self, index: int) -> None:
        self.body_indexes.append(index)

    def build_tree(self, indexed_lines: list[tuple[int, int]], depth: int) -> "_ChunkNode":
        stack = [self]
        for level, index in indexed_lines:
            if level > depth:
                stack[-1].add_body_index(index)
                continue
            while len(stack) > 1 and level <= stack[-1].level:
                stack.pop()
            node = _ChunkNode(level, title_indexes=[index])
            stack[-1].add_child(node)
            stack.append(node)
        return self

    def get_paths(self, depth: int) -> list[list[int]]:
        chunk_paths: list[list[int]] = []
        self._dfs(chunk_paths, [], depth)
        return chunk_paths

    def _dfs(self, chunk_paths: list[list[int]], titles: list[int], depth: int) -> None:
        if self.level == 0 and self.body_indexes:
            chunk_paths.append(titles + self.body_indexes)

        path_titles = titles + self.title_indexes if 1 <= self.level <= depth else titles
        if self.body_indexes and 1 <= self.level <= depth:
            chunk_paths.append(path_titles + self.body_indexes)
        elif not self.children and 1 <= self.level <= depth:
            chunk_paths.append(path_titles)

        for child in self.children:
            child._dfs(chunk_paths, path_titles, depth)


def build_pdf_chunks(
    *,
    source: Source,
    document: NormalizedDocument,
    max_chars: int,
    parser_config: dict,
) -> list[Chunk]:
    parser_family = _resolve_parser_family(parser_config)
    line_records = _extract_line_records(document)
    media_blocks = _extract_media_blocks(document)
    text_chunks: list[Chunk]
    if parser_family == "book":
        levels = _resolve_title_levels(line_records)
        groups = _build_group_record_groups(line_records=line_records, levels=levels)
        text_chunks = _materialize_record_groups(
            source=source,
            groups=groups,
            child_delimiter=_normalize_child_delimiter(parser_config),
            chunker_name="local-ragflow-style-book",
            split_children=False,
        )
    elif parser_family == "paper":
        groups = _build_paper_record_groups(line_records=line_records)
        text_chunks = _materialize_record_groups(
            source=source,
            groups=groups,
            child_delimiter=_normalize_child_delimiter(parser_config),
            chunker_name="local-ragflow-style-paper",
            split_children=False,
        )
    else:
        groups = _build_token_record_groups(
            line_records=line_records,
            parser_config=parser_config,
            max_chars=max_chars,
        )
        text_chunks = _materialize_record_groups(
            source=source,
            groups=groups,
            child_delimiter=_normalize_child_delimiter(parser_config),
            chunker_name="local-ragflow-style-naive",
            split_children=True,
        )

    media_chunks = _materialize_media_chunks(source=source, blocks=media_blocks)
    return _renumber_chunks(
        source=source,
        chunks=[*text_chunks, *media_chunks],
    )


def _normalize_parser_id(value: object) -> str:
    normalized = str(value or "").strip().lower()
    if normalized in {"naive", "book", "paper"}:
        return normalized
    return ""


def _resolve_parser_family(parser_config: dict) -> str:
    parser_id = _normalize_parser_id(parser_config.get("parser_id"))
    if parser_id:
        return parser_id
    chunk_method = _normalize_parser_id(parser_config.get("chunk_method"))
    if chunk_method in {"book", "paper"}:
        return chunk_method
    return "naive"


def _extract_line_records(document: NormalizedDocument) -> list[LineRecord]:
    records: list[LineRecord] = []
    for block in document.blocks:
        if block.block_type in {"table", "figure"}:
            continue
        text = " ".join(block.text.split()).strip()
        if not text:
            continue
        layout_type = str(block.metadata.get("layout_type", "") or "").strip()
        is_heading = block.block_type == "heading" or _looks_like_heading_layout(layout_type)
        records.append(
            LineRecord(
                block=block,
                text=text,
                doc_type="text",
                layout=layout_type,
                is_heading=is_heading,
            )
        )
    return records


def _extract_media_blocks(document: NormalizedDocument) -> list[DocumentBlock]:
    return [
        block
        for block in document.blocks
        if block.block_type in {"table", "figure"} and _media_display_text(block)
    ]


def _looks_like_heading_layout(layout_type: str) -> bool:
    lowered = layout_type.lower()
    return any(token in lowered for token in ("title", "head", "section"))


def _resolve_title_levels(line_records: list[LineRecord]) -> list[int]:
    level_group = _select_level_group([record.text for record in line_records])
    fallback_level = len(level_group) + 1 if level_group else 1
    levels: list[int] = []
    for record in line_records:
        if not record.is_heading:
            levels.append(BODY_LEVEL)
            continue
        level = _match_heading_level(record.text, level_group)
        if level is None:
            if not _not_title(record.text):
                level = fallback_level
            else:
                level = BODY_LEVEL
        record.level = level
        levels.append(level)
    return levels


def _match_heading_level(text: str, level_group: list[str]) -> int | None:
    stripped = text.strip()
    for index, pattern in enumerate(level_group, start=1):
        if re.match(pattern, stripped) and not _not_bullet(stripped):
            return index
    return None


def _select_level_group(lines: list[str]) -> list[str]:
    hits = [0] * len(TITLE_PATTERNS)
    for index, group in enumerate(TITLE_PATTERNS):
        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue
            for pattern in group:
                if re.match(pattern, stripped) and not _not_bullet(stripped):
                    hits[index] += 1
                    break
    maximum = 0
    selected = -1
    for index, hit in enumerate(hits):
        if hit <= maximum:
            continue
        selected = index
        maximum = hit
    if selected < 0:
        return []
    return [pattern for pattern in TITLE_PATTERNS[selected] if pattern]


def _has_multi_level_titles(levels: list[int]) -> bool:
    title_levels = sorted({level for level in levels if 0 < level < BODY_LEVEL})
    return len(title_levels) > 1


def _build_group_record_groups(
    *,
    line_records: list[LineRecord],
    levels: list[int],
) -> list[list[LineRecord]]:
    target_level = _resolve_group_target_level(levels)
    sec_ids = _build_section_ids(levels, target_level)
    record_groups: list[list[LineRecord]] = []
    tk_cnt = 0
    last_sid = -2

    for record, sec_id in zip(line_records, sec_ids, strict=True):
        token_count = _token_count(record.text)
        should_merge = (
            record_groups
            and (
                tk_cnt < MIN_GROUP_TOKENS
                or (tk_cnt < MAX_GROUP_TOKENS and sec_id == last_sid)
            )
        )

        if should_merge:
            record_groups[-1].append(record)
            tk_cnt += token_count
        else:
            record_groups.append([record])
            tk_cnt = token_count
        last_sid = sec_id

    return record_groups


def _build_section_ids(levels: list[int], target_level: int | None) -> list[int]:
    sec_ids: list[int] = []
    sid = 0
    for index, level in enumerate(levels):
        if target_level is not None and level <= target_level and index > 0:
            sid += 1
        sec_ids.append(sid)
    return sec_ids


def _resolve_group_target_level(levels: list[int]) -> int | None:
    title_levels = [level for level in levels if 0 < level < BODY_LEVEL]
    if not title_levels:
        return None
    counts: dict[int, int] = {}
    for level in title_levels:
        counts[level] = counts.get(level, 0) + 1
    return max(counts.items(), key=lambda item: item[1])[0]


def _build_hierarchy_record_groups(
    *,
    line_records: list[LineRecord],
    levels: list[int],
    hierarchy: int,
) -> list[list[LineRecord]]:
    title_levels = sorted({level for level in levels if 0 < level < BODY_LEVEL})
    if not title_levels:
        return _build_group_record_groups(line_records=line_records, levels=levels)
    depth = title_levels[min(max(hierarchy, 1), len(title_levels)) - 1]
    root = _ChunkNode(0)
    root.build_tree(list(zip(levels, range(len(line_records)), strict=True)), depth)
    return [
        [line_records[index] for index in path]
        for path in root.get_paths(depth)
        if path
    ]


def _build_paper_record_groups(*, line_records: list[LineRecord]) -> list[list[LineRecord]]:
    if not line_records:
        return []
    title_index = _find_paper_title_index(line_records)
    abstract_index = _find_paper_abstract_index(line_records, title_index=title_index)
    section_indexes = [
        index
        for index, record in enumerate(line_records)
        if record.is_heading
        and index != title_index
        and index != abstract_index
    ]
    if not section_indexes:
        return [line_records]

    first_section_index = section_indexes[0]
    preamble = line_records[:first_section_index]
    groups: list[list[LineRecord]] = []
    for offset, start in enumerate(section_indexes):
        end = section_indexes[offset + 1] if offset + 1 < len(section_indexes) else len(line_records)
        group = list(line_records[start:end])
        if offset == 0 and preamble:
            group = [*preamble, *group]
        groups.append(group)
    return groups


def _find_paper_title_index(line_records: list[LineRecord]) -> int | None:
    for index, record in enumerate(line_records):
        if record.is_heading and not _is_abstract_heading(record):
            return index
    return None


def _find_paper_abstract_index(
    line_records: list[LineRecord],
    *,
    title_index: int | None,
) -> int | None:
    start = 0 if title_index is None else title_index + 1
    for index in range(start, len(line_records)):
        if _is_abstract_heading(line_records[index]):
            return index
    return None


def _is_abstract_heading(record: LineRecord) -> bool:
    return record.is_heading and record.text.strip().lower() in {"abstract", "summary", "摘要"}


def _build_token_record_groups(
    *,
    line_records: list[LineRecord],
    parser_config: dict,
    max_chars: int,
) -> list[list[LineRecord]]:
    chunk_token_num = max(1, int(parser_config.get("chunk_token_num", max_chars or 512) or 512))
    groups: list[list[LineRecord]] = []
    current_group: list[LineRecord] = []
    current_tokens = 0
    for record in line_records:
        token_count = _token_count(record.text)
        if not current_group or current_tokens > chunk_token_num:
            if current_group:
                groups.append(current_group)
            current_group = []
            current_tokens = 0
        current_group.append(record)
        current_tokens += token_count
    if current_group:
        groups.append(current_group)
    return groups


def _materialize_record_groups(
    *,
    source: Source,
    groups: list[list[LineRecord]],
    child_delimiter: str,
    chunker_name: str,
    split_children: bool,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for group in groups:
        if not group:
            continue
        heading_records = [record for record in group if record.is_heading]
        body_records = [record for record in group if not record.is_heading]
        material_records = body_records or group
        section_path = [record.text for record in heading_records]
        if not section_path:
            for record in material_records:
                if record.block.section_path:
                    section_path = list(record.block.section_path)
                    break
        heading_text = "\n".join(section_path).strip()
        body_text = "\n".join(record.text for record in body_records if record.text.strip()).strip()
        if not body_text and not heading_text:
            continue
        parent_text = f"{heading_text}\n{body_text}".strip() if heading_text else body_text
        if split_children:
            child_seed_text = body_text or parent_text
            child_texts = _split_children(child_seed_text, child_delimiter) if child_seed_text else []
            if heading_text and body_text:
                child_texts = [
                    _with_heading_text(heading_text=heading_text, body_text=child_text)
                    for child_text in child_texts
                ]
            if not child_texts:
                child_texts = [parent_text]
        else:
            child_texts = [parent_text]
        chunks.extend(
            _materialize_chunk_family(
                source=source,
                parent_text=parent_text,
                child_texts=child_texts,
                records=material_records,
                section_path=section_path,
                chunker_name=chunker_name,
            )
        )
    return chunks


def _materialize_chunk_family(
    *,
    source: Source,
    parent_text: str,
    child_texts: list[str],
    records: list[LineRecord],
    section_path: list[str],
    chunker_name: str,
) -> list[Chunk]:
    blocks = [record.block for record in records]
    if not blocks:
        return []
    positions = _collect_positions(blocks)
    page_no = blocks[0].page_no
    block_ids = [block.block_id for block in blocks]
    layout_types = [
        str(block.metadata.get("layout_type", "") or "")
        for block in blocks
        if str(block.metadata.get("layout_type", "") or "")
    ]
    path_text = " > ".join(section_path).strip()
    chunks: list[Chunk] = []
    for child_text in child_texts:
        tokens = _tokenize_text(child_text)
        metadata = {
            "source_type": source.source_type.value,
            "chunker": chunker_name,
            "doc_type": "text",
            "doc_type_kwd": "text",
            "path_text": path_text,
            "content_with_weight": child_text,
            "content_ltks": " ".join(tokens),
            "content_sm_ltks": " ".join(_fine_grained_tokens(tokens)),
            "position_int": json.dumps(positions, ensure_ascii=False),
            "page_num_int": json.dumps(_page_numbers(positions), ensure_ascii=False),
            "top_int": json.dumps([position[3] for position in positions], ensure_ascii=False),
            "layout_types": layout_types,
        }
        if len(child_texts) > 1 and parent_text != child_text:
            metadata["mom_with_weight"] = parent_text
            metadata["mom_id"] = _parent_id_for_text(parent_text)
        chunks.append(
            Chunk(
                chunk_id="",
                source_id=source.source_id,
                topic_id=source.topic_id,
                text=child_text,
                title=source.title,
                section_path=list(section_path),
                block_ids=block_ids,
                page_no=page_no,
                tags=list(source.tags),
                citation_anchor=_citation_anchor(blocks[0]),
                available_int=1,
                mom_id=str(metadata.get("mom_id", "") or ""),
                metadata=metadata,
            )
        )
    return chunks


def _materialize_media_chunks(*, source: Source, blocks: list[DocumentBlock]) -> list[Chunk]:
    chunks: list[Chunk] = []
    for block in blocks:
        text = _media_display_text(block)
        if not text:
            continue
        positions = _collect_positions([block])
        doc_type = "table" if block.block_type == "table" else "image"
        tokens = _tokenize_text(text)
        metadata = {
            "source_type": source.source_type.value,
            "chunker": "local-ragflow-style-media",
            "doc_type": doc_type,
            "doc_type_kwd": doc_type,
            "path_text": " > ".join(block.section_path).strip(),
            "content_with_weight": text,
            "content_ltks": " ".join(tokens),
            "content_sm_ltks": " ".join(_fine_grained_tokens(tokens)),
            "position_int": json.dumps(positions, ensure_ascii=False),
            "page_num_int": json.dumps(_page_numbers(positions), ensure_ascii=False),
            "top_int": json.dumps([position[3] for position in positions], ensure_ascii=False),
            "layout_types": [
                str(block.metadata.get("layout_type", "") or block.block_type)
            ],
            "media_block_type": block.block_type,
        }
        if block.block_type == "table":
            metadata["table_html"] = str(block.metadata.get("table_html", "") or "")
        if block.block_type == "figure":
            metadata["figure_kind"] = str(block.metadata.get("figure_kind", "") or "visual")
        chunks.append(
            Chunk(
                chunk_id="",
                source_id=source.source_id,
                topic_id=source.topic_id,
                text=text,
                title=source.title,
                section_path=list(block.section_path),
                block_ids=[block.block_id],
                page_no=block.page_no,
                tags=list(source.tags),
                citation_anchor=_citation_anchor(block),
                available_int=1,
                mom_id="",
                metadata=metadata,
            )
        )
    return chunks


def _collect_positions(blocks: list[DocumentBlock]) -> list[list[int]]:
    positions: list[list[int]] = []
    seen: set[tuple[int, int, int, int, int]] = set()
    for block in blocks:
        for raw in block.metadata.get("position_int", []):
            if not isinstance(raw, list) or len(raw) != 5:
                continue
            key = tuple(int(value) for value in raw)
            if key in seen:
                continue
            seen.add(key)
            positions.append(list(key))
    return positions


def _media_display_text(block: DocumentBlock) -> str:
    text = " ".join(str(block.text or "").split()).strip()
    if text:
        return text
    markdown = " ".join(str(block.markdown or "").split()).strip()
    if not markdown:
        return ""
    if block.block_type == "table":
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", markdown)).strip()
    return markdown


def _page_numbers(positions: list[list[int]]) -> list[int]:
    pages: list[int] = []
    seen: set[int] = set()
    for position in positions:
        page = int(position[0])
        if page in seen:
            continue
        seen.add(page)
        pages.append(page)
    return pages


def _normalize_child_delimiter(parser_config: dict) -> str:
    parent_child = parser_config.get("parent_child") or {}
    delimiter = parser_config.get("children_delimiter", "")
    if isinstance(parent_child, dict) and parent_child.get("use_parent_child"):
        delimiter = parent_child.get("children_delimiter", delimiter or "\n")
    if not delimiter:
        return ""
    delimiter = (
        str(delimiter)
        .encode("utf-8")
        .decode("unicode_escape")
        .encode("latin1")
        .decode("utf-8")
    )
    custom = re.findall(r"`([^`]+)`", delimiter)
    simple = "|".join(re.sub(r"`([^`]+)`", "", delimiter))
    if custom:
        custom_pattern = "|".join(
            re.escape(item) for item in sorted(set(custom), key=len, reverse=True) if item
        )
        return simple + custom_pattern
    return simple


def _not_bullet(line: str) -> bool:
    return any(re.match(pattern, line) for pattern in (r"0", r"[0-9]+ +[0-9~个只-]", r"[0-9]+\.{2,}"))


def _not_title(text: str) -> bool:
    if re.match(r"第[零一二三四五六七八九十百0-9]+条", text):
        return False
    if len(text.split()) > 12 or (text.find(" ") < 0 and len(text) >= 32):
        return True
    return bool(re.search(r"[,;，。；！!]", text))


def _split_children(text: str, delimiter: str) -> list[str]:
    if not delimiter:
        return [text]
    try:
        pattern = re.compile(r"(%s)" % delimiter, flags=re.DOTALL)
    except re.error:
        return [text]
    parts = pattern.split(text)
    children: list[str] = []
    for index in range(0, len(parts), 2):
        piece = parts[index]
        if not piece:
            continue
        if index + 1 < len(parts):
            piece += parts[index + 1]
        piece = piece.strip()
        if piece:
            children.append(piece)
    return children or [text]


def _with_heading_text(*, heading_text: str, body_text: str) -> str:
    normalized_body = body_text.strip()
    if not heading_text:
        return normalized_body
    return f"{heading_text}\n{normalized_body}".strip()


def _token_count(text: str) -> int:
    if TOKEN_ENCODER is not None:
        try:
            return max(1, len(TOKEN_ENCODER.encode(text or "")))
        except Exception:
            pass
    ascii_count = len(ASCII_PATTERN.findall(text))
    cjk_count = sum(len(segment) for segment in CJK_PATTERN.findall(text))
    other_count = (
        len(re.sub(r"[a-z0-9_\u4e00-\u9fff\s]", "", text, flags=re.IGNORECASE)) // 2
    )
    return max(1, ascii_count + cjk_count + other_count)


def _tokenize_text(text: str) -> list[str]:
    tokens: list[str] = []
    tokens.extend(token.lower() for token in ASCII_PATTERN.findall(text))
    for segment in CJK_PATTERN.findall(text):
        tokens.extend(segment[index] for index in range(len(segment)))
        for size in range(2, min(5, len(segment)) + 1):
            for start in range(0, len(segment) - size + 1):
                tokens.append(segment[start : start + size])
    unique: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        if token in seen:
            continue
        seen.add(token)
        unique.append(token)
    return unique


def _fine_grained_tokens(tokens: list[str]) -> list[str]:
    fine: list[str] = []
    for token in tokens:
        fine.append(token)
        if CJK_PATTERN.fullmatch(token) and len(token) > 2:
            fine.extend(token[index : index + 2] for index in range(len(token) - 1))
    unique: list[str] = []
    seen: set[str] = set()
    for token in fine:
        if token in seen:
            continue
        seen.add(token)
        unique.append(token)
    return unique


def _parent_id_for_text(text: str) -> str:
    import hashlib

    return hashlib.blake2b(text.encode("utf-8"), digest_size=8).hexdigest()


def _citation_anchor(block: DocumentBlock) -> str:
    if block.page_no is not None:
        return f"p{block.page_no}#{block.block_id}"
    return block.block_id


def _renumber_chunks(*, source: Source, chunks: list[Chunk]) -> list[Chunk]:
    for index, chunk in enumerate(chunks, start=1):
        chunk.chunk_id = f"chunk_{source.source_id}_{index:03d}"
    return chunks
