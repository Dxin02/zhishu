from __future__ import annotations

from zhishu.application.ingestion.chunkers.strategies.common import LineRecord, structured_heading_level, token_count


def build_linear_record_groups(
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
        current_token_count = token_count(record.text)
        if not current_group or _should_start_new_group(
            current_group=current_group,
            record=record,
            current_tokens=current_tokens,
            chunk_token_num=chunk_token_num,
        ):
            if current_group:
                groups.append(current_group)
            current_group = []
            current_tokens = 0
        current_group.append(record)
        current_tokens += current_token_count
    if current_group:
        groups.append(current_group)
    return groups


def _should_start_new_group(
    *,
    current_group: list[LineRecord],
    record: LineRecord,
    current_tokens: int,
    chunk_token_num: int,
) -> bool:
    if current_tokens > chunk_token_num:
        return True
    if not record.is_heading:
        return False
    record_is_structured = _is_structured_heading(record)
    group_has_structured_heading = any(_is_structured_heading(item) for item in current_group)
    current_pages = {line.block.page_no for line in current_group if line.block.page_no is not None}

    if _group_has_body(current_group):
        if group_has_structured_heading or record_is_structured:
            return True
        if current_pages and record.block.page_no not in current_pages:
            return True
        return False
    if current_pages and record.block.page_no not in current_pages:
        return True
    return False


def _group_has_body(group: list[LineRecord]) -> bool:
    return any(not record.is_heading for record in group)


def _is_structured_heading(record: LineRecord) -> bool:
    return structured_heading_level(record.text) is not None
