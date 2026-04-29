from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from lxml import html
from readability import Document

from zhishu.domain.documents import DocumentBlock, NormalizedDocument
from zhishu.domain.sources import Source


def normalize_web_html(*, source: Source, html_body: str) -> NormalizedDocument:
    """把网页 HTML 解析成统一文档结构。

    这一层对应旧项目里的 readability fallback。MinerU-HTML 以后会作为更上游的
    parser 接入，但无论 MinerU 成功还是 fallback，这里最终都要产出 NormalizedDocument。
    """

    document = Document(html_body)
    title = (document.short_title() or document.title() or source.title).strip()
    summary_html = document.summary(html_partial=True)
    readability_blocks = _blocks_from_html_fragment(summary_html, title=title)
    direct_blocks = _blocks_from_html_fragment(html_body, title=title)

    # readability 对短 HTML 有时会抽取失败，或者把列表/代码块压平。
    # 第一版以调试可见性优先：如果直接解析保留了更多结构，就采用直接解析结果。
    blocks = direct_blocks if len(direct_blocks) > len(readability_blocks) else readability_blocks

    markdown_body = "\n\n".join(block.markdown for block in blocks if block.markdown).strip()
    return NormalizedDocument(
        doc_id=source.source_id,
        source_id=source.source_id,
        title=title,
        language="zh",
        markdown_body=markdown_body,
        blocks=blocks,
        metadata={
            **source.metadata,
            "parser": "readability",
            "parse_path": "readability",
            "site_name": urlparse(source.uri).netloc,
        },
    )


def _blocks_from_html_fragment(fragment_html: str, *, title: str) -> list[DocumentBlock]:
    root = html.fromstring(f"<div>{fragment_html}</div>")
    blocks: list[DocumentBlock] = []
    heading_stack = [title] if title else []
    if title:
        blocks.append(
            DocumentBlock(
                block_id="b0001",
                block_type="heading",
                text=title,
                markdown=f"# {title}".rstrip(),
                section_path=heading_stack.copy(),
            )
        )

    for child in root.iterchildren():
        _append_blocks_from_element(child, blocks=blocks, heading_stack=heading_stack)

    return [block for block in blocks if block.text or block.markdown]


def _append_blocks_from_element(
    element: Any,
    *,
    blocks: list[DocumentBlock],
    heading_stack: list[str],
) -> None:
    tag = element.tag.lower() if isinstance(element.tag, str) else ""
    text = " ".join(part.strip() for part in element.itertext() if part.strip()).strip()
    if not text and tag != "img":
        for child in element.iterchildren():
            _append_blocks_from_element(child, blocks=blocks, heading_stack=heading_stack)
        return

    if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
        level = int(tag[1])
        heading_stack[:] = heading_stack[: max(level - 1, 0)]
        heading_stack.append(text)
        blocks.append(
            DocumentBlock(
                block_id=f"b{len(blocks) + 1:04d}",
                block_type="heading",
                text=text,
                markdown=f"{'#' * level} {text}",
                section_path=heading_stack.copy(),
            )
        )
        return

    if tag in {"div", "article", "section"} and len(element):
        # 容器节点优先递归子节点，否则列表、引用、代码块会被压扁成一个大段落。
        for child in element.iterchildren():
            _append_blocks_from_element(child, blocks=blocks, heading_stack=heading_stack)
        return

    if tag in {"p", "div", "article", "section"}:
        blocks.append(
            DocumentBlock(
                block_id=f"b{len(blocks) + 1:04d}",
                block_type="paragraph",
                text=text,
                markdown=text,
                section_path=heading_stack.copy(),
            )
        )
        return

    if tag in {"ul", "ol"}:
        items = [
            " ".join(part.strip() for part in child.itertext() if part.strip()).strip()
            for child in element.xpath("./li")
        ]
        items = [item for item in items if item]
        if items:
            markdown = "\n".join(f"- {item}" for item in items)
            blocks.append(
                DocumentBlock(
                    block_id=f"b{len(blocks) + 1:04d}",
                    block_type="list",
                    text="\n".join(items),
                    markdown=markdown,
                    section_path=heading_stack.copy(),
                )
            )
        return

    if tag == "blockquote":
        blocks.append(
            DocumentBlock(
                block_id=f"b{len(blocks) + 1:04d}",
                block_type="quote",
                text=text,
                markdown="\n".join(f"> {line}" for line in text.splitlines() if line.strip()),
                section_path=heading_stack.copy(),
            )
        )
        return

    if tag == "pre":
        blocks.append(
            DocumentBlock(
                block_id=f"b{len(blocks) + 1:04d}",
                block_type="code",
                text=text,
                markdown=f"```\n{text}\n```",
                section_path=heading_stack.copy(),
            )
        )
        return

    if tag == "img":
        src = str(element.get("src") or "").strip()
        alt = str(element.get("alt") or "").strip()
        if src:
            blocks.append(
                DocumentBlock(
                    block_id=f"b{len(blocks) + 1:04d}",
                    block_type="image",
                    text=alt,
                    markdown=f"![{alt}]({src})" if alt else f"![]({src})",
                    section_path=heading_stack.copy(),
                )
            )
        return

    for child in element.iterchildren():
        _append_blocks_from_element(child, blocks=blocks, heading_stack=heading_stack)
