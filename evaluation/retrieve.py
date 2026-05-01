"""手动验收检索结果。

你先用 `ingest.py` 导入一份资料，再把它产出的 `manifest.json` 传给这里。
这个脚本会直接调用项目的真实检索接口，把每个 query 的结果单独落盘。
"""

from __future__ import annotations

import argparse
from pathlib import Path

from evaluation.common import append_log, bootstrap_env, load_manifest, prepare_run_dir, write_json
from zhishu.application.retrieval.preview import preview_space_retrieval
from zhishu.infrastructure.embeddings.openai_provider import (
    EmbeddingConfigurationError,
    build_embedding_provider_from_env,
)
from zhishu.infrastructure.storage.file_store import FileStore
from zhishu.infrastructure.vectorstore.milvus import (
    MilvusConfigurationError,
    build_milvus_adapter_from_env,
)


def main() -> None:
    """执行一次检索验收，并把命中结果写到本地目录。"""

    bootstrap_env()
    args = parse_args()
    ingest_manifest = load_manifest(Path(args.manifest))
    workspace_dir = Path(ingest_manifest["workspace_dir"])
    space_id = str(args.space_id or ingest_manifest["space_id"])
    kb_ids = [str(args.kb_id)] if args.kb_id else list(ingest_manifest.get("kb_id", []) or [])
    if isinstance(ingest_manifest.get("kb_id"), str):
        kb_ids = [str(args.kb_id or ingest_manifest["kb_id"])]
    store = FileStore(workspace_dir)
    run_dir = prepare_run_dir(name=args.name or "retrieve")
    log_path = run_dir / "inspect.log"
    embedding_provider = None
    vector_store = None
    fallback_reason = None
    if args.mode in {"milvus", "auto"}:
        try:
            embedding_provider = build_embedding_provider_from_env()
            vector_store = build_milvus_adapter_from_env()
        except (EmbeddingConfigurationError, MilvusConfigurationError) as exc:
            if args.mode == "milvus":
                raise
            fallback_reason = str(exc)

    queries = args.query or []
    if not queries:
        raise SystemExit("至少传一个 --query")

    results = []
    for index, query in enumerate(queries, start=1):
        payload = preview_space_retrieval(
            store=store,
            space_id=space_id,
            kb_ids=kb_ids,
            query=query,
            top_k=args.top_k,
            retrieval_mode=args.mode,
            embedding_provider=embedding_provider,
            vector_store=vector_store,
            fallback_reason=fallback_reason,
        )
        result_path = run_dir / f"query-{index:02d}.json"
        write_json(result_path, payload)
        results.append({"query": query, "path": str(result_path)})

        # 日志里只保留前几个命中，方便你快速判断有没有检对。
        hits = (
            payload.get("reranked_hits")
            or payload.get("sparse_hits")
            or payload.get("dense_hits")
            or []
        )
        lines = [f"query: {query}", f"mode: {payload.get('index', {}).get('mode')}"]
        for hit_index, hit in enumerate(hits[:5], start=1):
            lines.append(
                f"{hit_index}. score={hit.get('score')} "
                f"anchor={hit.get('citation_anchor')} title={hit.get('title')}"
            )
            lines.append(f"   snippet={str(hit.get('snippet') or '').strip()}")
        append_log(log_path, f"Query {index}", "\n".join(lines))

    manifest = {
        "module": "retrieve",
        "run_dir": str(run_dir),
        "workspace_dir": str(workspace_dir),
        "space_id": space_id,
        "kb_ids": kb_ids,
        "ingest_manifest": str(Path(args.manifest).resolve()),
        "mode": args.mode,
        "results": results,
        "log": str(log_path),
    }
    write_json(run_dir / "manifest.json", manifest)

    print("已完成：检索验收")
    print(f"运行目录: {run_dir}")
    print(f"space_id: {space_id}")
    print(f"kb_ids: {kb_ids}")
    print("你现在应该检查：")
    print("1. 每个 query-xx.json 里命中了哪些 chunk，分数是否合理。")
    print("2. inspect.log 里前 5 条命中摘要，是否一眼就知道检索对不对。")
    print("3. 如果结果差，回头对照 chunks.jsonl 看是不是切块本身就脏。")
    print(f"日志: {log_path}")
    for item in results:
        print(f"结果文件: {item['path']}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="对已导入资料执行真实检索，并把结果保留在本地给你人工检查。",
        formatter_class=argparse.RawTextHelpFormatter,
        epilog=(
            "示例:\n"
            "  python evaluation/retrieve.py --manifest .artifacts/runs/.../manifest.json \\\n"
            "    --query \"知枢第一版目标是什么？\" --query \"长期记忆如何工作？\""
        ),
    )
    parser.add_argument("--manifest", required=True, help="ingest.py 产出的 manifest.json")
    parser.add_argument("--space-id", default="", help="可选；覆盖 manifest 里的 space_id")
    parser.add_argument("--kb-id", default="", help="可选；只检索某个 kb")
    parser.add_argument("--query", action="append", default=[], help="检索问题；可重复传")
    parser.add_argument("--mode", choices=["lexical", "milvus", "auto"], default="milvus")
    parser.add_argument("--top-k", type=int, default=5, help="每个 query 返回多少条命中")
    parser.add_argument("--name", default="", help="本次验收目录名")
    return parser.parse_args()


if __name__ == "__main__":
    main()
