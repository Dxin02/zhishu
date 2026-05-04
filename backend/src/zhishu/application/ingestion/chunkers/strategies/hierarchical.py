from __future__ import annotations

import re

from zhishu.application.ingestion.chunkers.strategies.common import (
    BODY_LEVEL,
    MAX_GROUP_TOKENS,
    MIN_GROUP_TOKENS,
    SHORT_BOOK_GROUP_TOKENS,
    TITLE_PATTERNS,
    LineRecord,
    not_bullet,
    not_title,
    structured_heading_level,
    token_count,
)


def build_book_record_groups(*, line_records: list[LineRecord]) -> list[list[LineRecord]]:
    levels = resolve_title_levels(line_records)
    groups = build_group_record_groups(line_records=line_records, levels=levels)
    return merge_book_record_groups(groups)


def resolve_title_levels(line_records: list[LineRecord]) -> list[int]:
    level_group = select_level_group([record.text for record in line_records])
    fallback_level = len(level_group) + 1 if level_group else 1
    levels: list[int] = []
    for record in line_records:
        if not record.is_heading:
            levels.append(BODY_LEVEL)
            continue
        level = structured_heading_level(record.text)
        if level is None:
            level = match_heading_level(record.text, level_group)
        if level is None:
            if not not_title(record.text):
                level = fallback_level
            else:
                level = BODY_LEVEL
        record.level = level
        levels.append(level)
    return levels


def match_heading_level(text: str, level_group: list[str]) -> int | None:
    stripped = text.strip()
    for index, pattern in enumerate(level_group, start=1):
        if re.match(pattern, stripped) and not not_bullet(stripped):
            return index
    return None


def select_level_group(lines: list[str]) -> list[str]:
    hits = [0] * len(TITLE_PATTERNS)
    for index, group in enumerate(TITLE_PATTERNS):
        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue
            for pattern in group:
                if re.match(pattern, stripped) and not not_bullet(stripped):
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


def build_group_record_groups(
    *,
    line_records: list[LineRecord],
    levels: list[int],
) -> list[list[LineRecord]]:
    target_level = resolve_group_target_level(levels)
    sec_ids = build_section_ids(levels, target_level)
    record_groups: list[list[LineRecord]] = []
    tk_cnt = 0
    last_sid = -2

    for record, sec_id in zip(line_records, sec_ids, strict=True):
        current_token_count = token_count(record.text)
        should_merge = record_groups and (
            tk_cnt < MIN_GROUP_TOKENS or (tk_cnt < MAX_GROUP_TOKENS and sec_id == last_sid)
        )

        if should_merge:
            record_groups[-1].append(record)
            tk_cnt += current_token_count
        else:
            record_groups.append([record])
            tk_cnt = current_token_count
        last_sid = sec_id

    return record_groups


def build_section_ids(levels: list[int], target_level: int | None) -> list[int]:
    sec_ids: list[int] = []
    sid = 0
    for index, level in enumerate(levels):
        if target_level is not None and level <= target_level and index > 0:
            sid += 1
        sec_ids.append(sid)
    return sec_ids


def resolve_group_target_level(levels: list[int]) -> int | None:
    title_levels = [level for level in levels if 0 < level < BODY_LEVEL]
    if not title_levels:
        return None
    counts: dict[int, int] = {}
    for level in title_levels:
        counts[level] = counts.get(level, 0) + 1
    return max(counts.items(), key=lambda item: item[1])[0]


def merge_book_record_groups(groups: list[list[LineRecord]]) -> list[list[LineRecord]]:
    merged: list[list[LineRecord]] = []
    for group in groups:
        if not group:
            continue
        if not merged:
            merged.append(list(group))
            continue
        heading_records = [record for record in group if record.is_heading]
        if not heading_records:
            merged[-1].extend(group)
            continue
        group_tokens = sum(token_count(record.text) for record in group)
        first_heading_level = structured_heading_level(heading_records[0].text) or BODY_LEVEL
        if first_heading_level > 2 and group_tokens < SHORT_BOOK_GROUP_TOKENS:
            merged[-1].extend(group)
            continue
        merged.append(list(group))
    return merged
