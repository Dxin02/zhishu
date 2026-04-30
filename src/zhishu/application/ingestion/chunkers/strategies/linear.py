from __future__ import annotations

from zhishu.application.ingestion.chunkers.strategies.common import LineRecord, token_count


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
        if not current_group or current_tokens > chunk_token_num:
            if current_group:
                groups.append(current_group)
            current_group = []
            current_tokens = 0
        current_group.append(record)
        current_tokens += current_token_count
    if current_group:
        groups.append(current_group)
    return groups
