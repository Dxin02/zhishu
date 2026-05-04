from __future__ import annotations

from zhishu.domain.documents import DocumentBlock, NormalizedDocument
from zhishu.domain.sources import Source


def normalize_markdown(*, source: Source, content: str) -> NormalizedDocument:
    """把 Markdown 统一成内部结构化文档。

    第一版先做轻量解析：识别 heading 和 paragraph，并维护 section_path。
    后续接 PDF / 网页时也要产出同样的 NormalizedDocument，这样 chunk、索引、
    citation 和前端调试都不需要关心资料原始来源。
    """

    blocks: list[DocumentBlock] = []
    heading_stack: list[tuple[int, str]] = []
    paragraph_lines: list[str] = []
    block_index = 1

    def flush_paragraph() -> None:
        nonlocal block_index
        text = " ".join(line.strip() for line in paragraph_lines if line.strip())
        paragraph_lines.clear()
        if not text:
            return
        blocks.append(
            DocumentBlock(
                block_id=f"b{block_index:04d}",
                block_type="paragraph",
                text=text,
                markdown=text,
                section_path=[title for _, title in heading_stack],
            )
        )
        block_index += 1

    for raw_line in content.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw_line.rstrip()
        heading = _parse_heading(line)
        if heading is not None:
            flush_paragraph()
            level, title = heading
            heading_stack = [
                (old_level, old_title)
                for old_level, old_title in heading_stack
                if old_level < level
            ]
            heading_stack.append((level, title))
            blocks.append(
                DocumentBlock(
                    block_id=f"b{block_index:04d}",
                    block_type="heading",
                    text=title,
                    markdown=line,
                    section_path=[item_title for _, item_title in heading_stack],
                )
            )
            block_index += 1
            continue
        if not line.strip():
            flush_paragraph()
            continue
        paragraph_lines.append(line)

    flush_paragraph()

    return NormalizedDocument(
        doc_id=source.source_id,
        source_id=source.source_id,
        title=source.title,
        language="zh",
        markdown_body=content,
        blocks=blocks,
        metadata=source.metadata,
    )


def _parse_heading(line: str) -> tuple[int, str] | None:
    stripped = line.lstrip()
    if not stripped.startswith("#"):
        return None
    marker = stripped.split(" ", 1)[0]
    if not marker or any(char != "#" for char in marker):
        return None
    if len(marker) > 6 or len(stripped) == len(marker):
        return None
    title = stripped[len(marker) :].strip()
    if not title:
        return None
    return len(marker), title
