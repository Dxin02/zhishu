from __future__ import annotations

from zhishu.application.ingestion.chunkers.strategies.common import (
    LineRecord,
    structured_heading_level,
)


def build_paper_record_groups(*, line_records: list[LineRecord]) -> list[list[LineRecord]]:
    if not line_records:
        return []
    title_index = find_paper_title_index(line_records)
    abstract_index = find_paper_abstract_index(line_records, title_index=title_index)
    section_indexes = [
        index
        for index, record in enumerate(line_records)
        if record.is_heading
        and index != title_index
        and index != abstract_index
        and is_paper_major_heading(record.text)
    ]
    if not section_indexes:
        section_indexes = [
            index
            for index, record in enumerate(line_records)
            if record.is_heading and index != title_index and index != abstract_index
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


def find_paper_title_index(line_records: list[LineRecord]) -> int | None:
    for index, record in enumerate(line_records):
        if record.is_heading and not is_abstract_heading(record):
            return index
    return None


def find_paper_abstract_index(
    line_records: list[LineRecord],
    *,
    title_index: int | None,
) -> int | None:
    start = 0 if title_index is None else title_index + 1
    for index in range(start, len(line_records)):
        if is_abstract_heading(line_records[index]):
            return index
    return None


def is_abstract_heading(record: LineRecord) -> bool:
    return record.is_heading and record.text.strip().lower() in {"abstract", "summary", "摘要"}


def is_paper_major_heading(text: str) -> bool:
    level = paper_heading_level(text)
    return level is None or level == 1


def paper_heading_level(text: str) -> int | None:
    return structured_heading_level(text)
