from __future__ import annotations

import hashlib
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
SHORT_BOOK_GROUP_TOKENS = 218
TOKEN_ENCODER = tiktoken.get_encoding("cl100k_base") if tiktoken is not None else None
TITLE_PATTERNS: list[list[str]] = [
    [r"^第[一二三四五六七八九十百千0-9]+[章节部分篇].*$"],
    [
        r"^[一二三四五六七八九十]+[、.．].*$",
        r"^\([一二三四五六七八九十]+\).*$",
        r"^（[一二三四五六七八九十]+）.*$",
    ],
    [r"^[0-9]+[、.．].*$", r"^\([0-9]+\).*$", r"^（[0-9]+）.*$"],
]
TEXTUAL_BLOCK_TYPES = {"heading", "paragraph", "list", "code", "ref_text", "aside_text"}
MEDIA_BLOCK_TYPES = {"table", "chart", "equation", "image", "figure"}
NOISE_BLOCK_TYPES = {"header", "footer", "page_number"}


@dataclass(slots=True)
class LineRecord:
    block: DocumentBlock
    text: str
    doc_type: str
    layout: str
    is_heading: bool = False
    level: int = BODY_LEVEL


def extract_line_records(document: NormalizedDocument) -> list[LineRecord]:
    records: list[LineRecord] = []
    for block in document.blocks:
        group = block_group(block)
        if group == "media":
            continue
        text = " ".join(block.text.split()).strip()
        if not text:
            continue
        layout_type = str(block.metadata.get("layout_type", "") or "").strip()
        if group == "noise" or is_layout_noise(layout_type):
            continue
        is_heading = (
            block.block_type == "heading"
            or looks_like_heading_layout(layout_type)
            or looks_like_structural_heading_text(text)
        )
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


def extract_media_blocks(document: NormalizedDocument) -> list[DocumentBlock]:
    return [
        block
        for block in document.blocks
        if block_group(block) == "media" and media_display_text(block)
    ]


def block_group(block: DocumentBlock) -> str:
    block_type = str(block.block_type or "").strip().lower()
    layout_type = str(block.metadata.get("layout_type", "") or "").strip().lower()
    if block_type in MEDIA_BLOCK_TYPES:
        return "media"
    if block_type in NOISE_BLOCK_TYPES or is_layout_noise(layout_type):
        return "noise"
    if block_type in TEXTUAL_BLOCK_TYPES:
        return "textual"
    return "textual"


def looks_like_heading_layout(layout_type: str) -> bool:
    lowered = layout_type.lower()
    return any(token in lowered for token in ("title", "head"))


def looks_like_structural_heading_text(text: str) -> bool:
    stripped = text.strip()
    if not stripped or len(stripped) > 80:
        return False
    if stripped.startswith("#") and stripped.endswith("#") and len(stripped) > 2:
        return True
    if structured_heading_level(stripped) is None:
        return False
    return not not_title(stripped)


def is_layout_noise(layout_type: str) -> bool:
    normalized = re.sub(r"[^a-z0-9]+", "_", layout_type.strip().lower()).strip("_")
    if not normalized:
        return False
    if normalized in {"header", "footer"}:
        return True
    if normalized.startswith("aside_") or normalized.startswith("sidenote"):
        return True
    tokens = [token for token in normalized.split("_") if token]
    token_set = set(tokens)
    if "aside" in token_set:
        return True
    if "page" in token_set and ("number" in token_set or "num" in token_set or "no" in token_set):
        return True
    if "header" in token_set and ("page" in token_set or "running" in token_set):
        return True
    if "footer" in token_set and ("page" in token_set or "running" in token_set):
        return True
    return False


def materialize_record_groups(
    *,
    source: Source,
    groups: list[list[LineRecord]],
    child_delimiter: str,
    parser_config: dict,
    chunker_name: str,
    split_children: bool,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    normalized_child_delimiter = normalize_child_delimiter(
        parser_config=parser_config,
        explicit_delimiter=child_delimiter,
    )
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
            child_texts = (
                split_children_text(child_seed_text, normalized_child_delimiter)
                if child_seed_text
                else []
            )
            if heading_text and body_text:
                child_texts = [
                    with_heading_text(heading_text=heading_text, body_text=child_text)
                    for child_text in child_texts
                ]
            if not child_texts:
                child_texts = [parent_text]
        else:
            child_texts = [parent_text]
        chunks.extend(
            materialize_chunk_family(
                source=source,
                parent_text=parent_text,
                child_texts=child_texts,
                records=material_records,
                section_path=section_path,
                chunker_name=chunker_name,
            )
        )
    return chunks


def materialize_chunk_family(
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
    positions = collect_positions(blocks)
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
        tokens = tokenize_text(child_text)
        metadata = {
            "source_type": source.source_type.value,
            "chunker": chunker_name,
            "doc_type": "text",
            "doc_type_kwd": "text",
            "path_text": path_text,
            "content_with_weight": child_text,
            "content_ltks": " ".join(tokens),
            "content_sm_ltks": " ".join(fine_grained_tokens(tokens)),
            "position_int": json.dumps(positions, ensure_ascii=False),
            "page_num_int": json.dumps(page_numbers(positions), ensure_ascii=False),
            "top_int": json.dumps([position[3] for position in positions], ensure_ascii=False),
            "layout_types": layout_types,
        }
        if len(child_texts) > 1 and parent_text != child_text:
            metadata["mom_with_weight"] = parent_text
            metadata["mom_id"] = parent_id_for_text(parent_text)
        chunks.append(
            Chunk(
                chunk_id="",
                source_id=source.source_id,
                kb_id=source.kb_id,
                space_id=source.space_id,
                text=child_text,
                title=source.title,
                section_path=list(section_path),
                block_ids=block_ids,
                page_no=page_no,
                tags=list(source.tags),
                citation_anchor=citation_anchor(blocks[0]),
                available_int=1,
                mom_id=str(metadata.get("mom_id", "") or ""),
                metadata=metadata,
            )
        )
    return chunks


def collect_positions(blocks: list[DocumentBlock]) -> list[list[int]]:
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


def media_display_text(block: DocumentBlock) -> str:
    text = " ".join(str(block.text or "").split()).strip()
    if text:
        return text
    markdown = " ".join(str(block.markdown or "").split()).strip()
    if not markdown:
        return ""
    if block.block_type == "table":
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", markdown)).strip()
    return markdown


def page_numbers(positions: list[list[int]]) -> list[int]:
    pages: list[int] = []
    seen: set[int] = set()
    for position in positions:
        page = int(position[0])
        if page in seen:
            continue
        seen.add(page)
        pages.append(page)
    return pages


def normalize_child_delimiter(*, parser_config: dict, explicit_delimiter: str = "") -> str:
    parent_child = parser_config.get("parent_child") or {}
    delimiter = explicit_delimiter or parser_config.get("children_delimiter", "")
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


def not_bullet(line: str) -> bool:
    return any(re.match(pattern, line) for pattern in (r"0", r"[0-9]+ +[0-9~个只-]", r"[0-9]+\.{2,}"))


def not_title(text: str) -> bool:
    if re.match(r"第[零一二三四五六七八九十百0-9]+条", text):
        return False
    if len(text.split()) > 12 or (text.find(" ") < 0 and len(text) >= 32):
        return True
    return bool(re.search(r"[,;，。；！!]", text))


def split_children_text(text: str, delimiter: str) -> list[str]:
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


def with_heading_text(*, heading_text: str, body_text: str) -> str:
    normalized_body = body_text.strip()
    if not heading_text:
        return normalized_body
    return f"{heading_text}\n{normalized_body}".strip()


def token_count(text: str) -> int:
    if TOKEN_ENCODER is not None:
        try:
            return max(1, len(TOKEN_ENCODER.encode(text or "")))
        except Exception:
            pass
    ascii_count = len(ASCII_PATTERN.findall(text))
    cjk_count = sum(len(segment) for segment in CJK_PATTERN.findall(text))
    other_count = len(re.sub(r"[a-z0-9_\u4e00-\u9fff\s]", "", text, flags=re.IGNORECASE)) // 2
    return max(1, ascii_count + cjk_count + other_count)


def tokenize_text(text: str) -> list[str]:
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


def fine_grained_tokens(tokens: list[str]) -> list[str]:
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


def parent_id_for_text(text: str) -> str:
    return hashlib.blake2b(text.encode("utf-8"), digest_size=8).hexdigest()


def structured_heading_level(text: str) -> int | None:
    stripped = text.strip()
    if not stripped:
        return None

    if re.match(r"^第[一二三四五六七八九十百千0-9]+[章节部分篇].*$", stripped):
        return 1
    if re.match(r"^[一二三四五六七八九十百]+[、.．].*$", stripped):
        return 1
    if re.match(r"^[（(][一二三四五六七八九十百0-9]+[)）].*$", stripped):
        return 2

    dotted = re.match(r"^(\d{1,2}(?:\.\d{1,2})+)\.?(?:\s|$)", stripped)
    if dotted:
        return dotted.group(1).count(".") + 1

    if re.match(r"^\d{1,2}(?:[、]|\.(?!\d)|\s|$)", stripped):
        return 1
    return None


def citation_anchor(block: DocumentBlock) -> str:
    if block.page_no is not None:
        return f"p{block.page_no}#{block.block_id}"
    return block.block_id


def renumber_chunks(*, source: Source, chunks: list[Chunk]) -> list[Chunk]:
    for index, chunk in enumerate(chunks, start=1):
        chunk.chunk_id = f"chunk_{source.source_id}_{index:03d}"
    return chunks
