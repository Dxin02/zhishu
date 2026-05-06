from __future__ import annotations

import re
from typing import Iterable

from zhishu.domain.documents import DocumentBlock, NormalizedDocument
from zhishu.domain.sources import Source
from zhishu.infrastructure.storage.file_store import FileStore

SUMMARY_KEY = "source_summary"
SUMMARY_ORIGIN_KEY = "source_summary_origin"


def extract_source_summary_metadata(document: NormalizedDocument) -> dict[str, str]:
    summary, origin = extract_source_summary(title=document.title, blocks=document.blocks)
    if not summary:
        return {}
    return {
        SUMMARY_KEY: summary,
        SUMMARY_ORIGIN_KEY: origin,
    }


def extract_source_summary(*, title: str, blocks: list[DocumentBlock]) -> tuple[str, str]:
    abstract = _collect_section_summary(
        blocks=blocks,
        section_markers=("abstract", "summary", "摘要"),
    )
    if abstract:
        return abstract, "abstract"

    intro = _collect_section_summary(
        blocks=blocks,
        section_markers=("introduction", "overview", "background", "motivation"),
    )
    if intro:
        return intro, "introduction"

    opening = _collect_opening_summary(title=title, blocks=blocks)
    if opening:
        return opening, "opening_paragraph"
    return "", ""


def ensure_source_summary(*, store: FileStore, source: Source) -> Source:
    if source.metadata.get(SUMMARY_KEY):
        return source
    blocks = store.get_blocks(source.source_id)
    if not blocks:
        return source
    summary, origin = extract_source_summary(title=source.title, blocks=blocks)
    if not summary:
        return source
    source.metadata = {
        **source.metadata,
        SUMMARY_KEY: summary,
        SUMMARY_ORIGIN_KEY: origin,
    }
    store.save_source(source)
    return source


def _collect_section_summary(
    *,
    blocks: list[DocumentBlock],
    section_markers: tuple[str, ...],
) -> str:
    collected: list[str] = []
    current_match = False
    for block in blocks:
        path = " > ".join(block.section_path or []).lower()
        block_type = (block.block_type or "").lower()
        if block_type == "heading":
            current_match = any(marker in path or marker == block.text.strip().lower() for marker in section_markers)
            continue
        if any(marker in path for marker in section_markers):
            current_match = True
        if not current_match:
            continue
        text = _clean_summary_text(block.text)
        if not _is_summary_candidate(text=text, block=block):
            continue
        collected.append(text)
        if len(" ".join(collected)) >= 1200:
            break
    return _finalize_summary(collected)


def _collect_opening_summary(*, title: str, blocks: list[DocumentBlock]) -> str:
    collected: list[str] = []
    for block in blocks[:20]:
        text = _clean_summary_text(block.text)
        if not _is_summary_candidate(text=text, block=block):
            continue
        if _looks_like_title_or_authors(text=text, title=title):
            continue
        collected.append(text)
        if len(" ".join(collected)) >= 700:
            break
        if len(collected) >= 2:
            break
    return _finalize_summary(collected)


def _is_summary_candidate(*, text: str, block: DocumentBlock) -> bool:
    block_type = (block.block_type or "").lower()
    if block_type not in {"paragraph", "text", "list_item"}:
        return False
    if len(text) < 24:
        return False
    lowered = text.lower()
    banned_markers = (
        "@",
        "http://",
        "https://",
        "版权所有",
        "published as",
    )
    if any(marker in lowered for marker in banned_markers):
        return False
    english_token_count = len(re.findall(r"[A-Za-z]{2,}", text))
    chinese_char_count = len(re.findall(r"[\u4e00-\u9fff]", text))
    if english_token_count < 8 and chinese_char_count < 8:
        return False
    return True


def _looks_like_title_or_authors(*, text: str, title: str) -> bool:
    lowered = text.lower()
    normalized_title = _clean_summary_text(title).lower()
    if normalized_title and normalized_title in lowered:
        return True
    if "@" in lowered or "university" in lowered or "laboratory" in lowered:
        return True
    if (
        re.fullmatch(r"[\w\s,.\-∗*]+", text)
        and len(text.split()) <= 12
        and "." not in text
        and not lowered.startswith(("this paper", "we ", "in this"))
    ):
        return True
    return False


def _clean_summary_text(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").strip())


def _finalize_summary(parts: Iterable[str]) -> str:
    text = _clean_summary_text(" ".join(part for part in parts if part))
    if not text:
        return ""
    if len(text) <= 900:
        return text
    clipped = text[:900]
    last_break = max(clipped.rfind("。"), clipped.rfind("."), clipped.rfind(";"), clipped.rfind("；"))
    if last_break >= 300:
        return clipped[: last_break + 1].strip()
    return f"{clipped.rstrip()}…"
