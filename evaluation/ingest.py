"""手动验收资料摄入结果。

用法非常直接：
1. 传入一份本地资料文件；
2. 脚本调用项目里真实的 ingest 流程；
3. 把 `document.md / blocks.jsonl / chunks.jsonl` 保存在独立目录；
4. 终端只告诉你关键路径，详细预览写进 `inspect.log`。

这个脚本不是评测框架，只是为了让你亲自看解析和切块质量。
"""

from __future__ import annotations

import argparse
from pathlib import Path

from evaluation.common import append_log, bootstrap_env, prepare_run_dir, write_json
from zhishu.application.ingestion.source_import import import_source
from zhishu.domain.sources import SourceType
from zhishu.infrastructure.storage.file_store import FileStore


def main() -> None:
    """执行一次真实资料摄入，并把结果保留到本地目录。"""

    bootstrap_env()
    args = parse_args()

    run_name = args.name or Path(args.input).stem or args.title or "ingest"
    run_dir = prepare_run_dir(name=run_name)
    workspace_dir = run_dir / "workspace"
    log_path = run_dir / "inspect.log"
    store = FileStore(workspace_dir)

    space = store.create_space(
        name=args.space or args.title or Path(args.input).stem,
        description=args.note or "manual ingest inspection",
    )
    kb = store.create_default_kb(space_id=space.space_id)
    source_type = detect_source_type(args)
    title = args.title or Path(args.input).stem

    # PDF 走文件 URI，让后端按真实文件导入流程处理。
    # Markdown / HTML 直接读取文本内容传入，方便快速复查。
    if source_type == SourceType.PDF:
        source, job = import_source(
            store=store,
            space_id=space.space_id,
            kb_id=kb.kb_id,
            source_type=source_type,
            title=title,
            uri=Path(args.input).resolve().as_uri(),
            tags=args.tag,
            metadata={"eval_note": args.note or ""},
        )
    else:
        content = Path(args.input).read_text(encoding="utf-8")
        source, job = import_source(
            store=store,
            space_id=space.space_id,
            kb_id=kb.kb_id,
            source_type=source_type,
            title=title,
            uri=args.uri if source_type == SourceType.WEB else None,
            content=content,
            tags=args.tag,
            metadata={"eval_note": args.note or ""},
        )

    source_dir = workspace_dir / "data" / "spaces" / space.space_id / "kbs" / kb.kb_id / "sources" / source.source_id
    manifest = {
        "module": "ingest",
        "run_dir": str(run_dir),
        "workspace_dir": str(workspace_dir),
        "space_id": space.space_id,
        "kb_id": kb.kb_id,
        "source_id": source.source_id,
        "job_id": job.job_id,
        "job_stage": job.stage.value,
        "source_status": source.status.value,
        "source_type": source.source_type.value,
        "title": source.title,
        "input": str(Path(args.input).resolve()),
        "artifacts": {
            "source_json": str(source_dir / "source.json"),
            "document_md": str(source_dir / "document.md"),
            "blocks_jsonl": str(source_dir / "blocks.jsonl"),
            "chunks_jsonl": str(source_dir / "chunks.jsonl"),
        },
        "log": str(log_path),
    }
    write_json(run_dir / "manifest.json", manifest)

    # 终端不刷长内容，预览统一写入日志，方便你慢慢看。
    document_text = (source_dir / "document.md").read_text(encoding="utf-8")
    blocks_text = (source_dir / "blocks.jsonl").read_text(encoding="utf-8")
    chunks_text = (source_dir / "chunks.jsonl").read_text(encoding="utf-8")
    append_log(
        log_path,
        "先看什么",
        "\n".join(
            [
                "1. 先看 document.md：正文是否干净，标题层级是否正常。",
                "2. 再看 blocks.jsonl：段落、标题、页码是否保留下来。",
                "3. 最后看 chunks.jsonl：是否重复、是否过碎、是否把脏前缀拼进去了。",
            ]
        ),
    )
    append_log(log_path, "Document Preview", "\n".join(document_text.splitlines()[:120]))
    append_log(log_path, "Blocks Preview", "\n".join(blocks_text.splitlines()[:40]))
    append_log(log_path, "Chunks Preview", "\n".join(chunks_text.splitlines()[:20]))

    print("已完成：资料摄入验收")
    print(f"运行目录: {run_dir}")
    print(f"space_id: {space.space_id}")
    print(f"kb_id: {kb.kb_id}")
    print(f"source_id: {source.source_id}")
    print("请按这个顺序检查：")
    print(f"1. document.md  正文预览: {source_dir / 'document.md'}")
    print(f"2. blocks.jsonl 结构分块: {source_dir / 'blocks.jsonl'}")
    print(f"3. chunks.jsonl 检索切块: {source_dir / 'chunks.jsonl'}")
    print(f"4. inspect.log  简短导读: {log_path}")
    print(f"5. manifest.json 供 retrieve/chat 复用: {run_dir / 'manifest.json'}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="导入一份真实资料，并把解析产物保留在本地给你人工检查。",
        formatter_class=argparse.RawTextHelpFormatter,
        epilog=(
            "示例:\n"
            "  python evaluation/ingest.py --input /path/to/file.pdf --space 中医验收\n"
            "  python evaluation/ingest.py --input "
            "tests/fixtures/ingestion/real_notes.md --name md-check"
        ),
    )
    parser.add_argument("--input", required=True, help="本地资料路径，支持 .pdf / .md / .html")
    parser.add_argument("--type", choices=["auto", "pdf", "markdown", "web"], default="auto")
    parser.add_argument("--title", default="", help="资料标题；不传就使用文件名")
    parser.add_argument("--space", default="", help="本次资料归属的 space；不传就使用标题")
    parser.add_argument("--uri", default="", help="如果这是网页导出的 HTML，可补原始 URL")
    parser.add_argument("--name", default="", help="本次验收目录名；不传就自动生成")
    parser.add_argument("--note", default="", help="写一点备注，方便回头看")
    parser.add_argument("--tag", action="append", default=[], help="source 标签；可重复传")
    return parser.parse_args()


def detect_source_type(args: argparse.Namespace) -> SourceType:
    """根据参数或文件后缀推断资料类型。"""

    if args.type != "auto":
        return SourceType(args.type)
    suffix = Path(args.input).suffix.lower()
    if suffix == ".pdf":
        return SourceType.PDF
    if suffix in {".html", ".htm"}:
        return SourceType.WEB
    return SourceType.MARKDOWN


if __name__ == "__main__":
    main()
