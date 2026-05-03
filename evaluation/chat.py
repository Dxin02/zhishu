"""手动验收聊天效果。

这个脚本不是前端替代品，只做一件事：
把同一个 space 上的问答结果、citation 和会话落盘，方便你自己复查。
"""

from __future__ import annotations

import argparse
import asyncio
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

from evaluation.common import append_log, bootstrap_env, load_manifest, prepare_run_dir, write_json
from zhishu.application.agent.orchestrator import ControlledAgentLoop
from zhishu.application.agent.tool_registry import AgentToolRegistry
from zhishu.application.agent.tools import (
    RetrieveKnowledgeTool,
    build_retrieve_knowledge_executor,
)
from zhishu.application.chat.space_chat import chat_in_space
from zhishu.infrastructure.embeddings.openai_provider import (
    EmbeddingConfigurationError,
    build_embedding_provider_from_env,
)
from zhishu.infrastructure.llm.openai_provider import build_chat_llm_from_env
from zhishu.infrastructure.storage.file_store import FileStore
from zhishu.infrastructure.vectorstore.milvus import (
    MilvusConfigurationError,
    build_milvus_adapter_from_env,
)


class FakeAgentLoop:
    """本地假 Agent。

    当你只想先检查 retrieval / citation，而不想真的调 LLM 时，用它最快。
    它会把前几个证据片段直接拼出来，方便看“检到了什么”。
    """

    async def answer_space_chat(
        self,
        *,
        space_id: str,
        session_id: str,
        query: str,
        rewritten_query: str,
        evidence: list[dict[str, Any]],
    ) -> str:
        snippets = [
            str(item.get("snippet") or "").strip()
            for item in evidence[:2]
            if item.get("snippet")
        ]
        if not snippets:
            return "【FAKE】当前资料不足以支持这个回答。"
        return "【FAKE】\n\n" + "\n\n".join(snippets)


async def async_main(args: argparse.Namespace) -> None:
    """执行一次聊天验收，并把每轮回答写到本地目录。"""

    bootstrap_env()
    ingest_manifest = load_manifest(Path(args.manifest))
    workspace_dir = Path(ingest_manifest["workspace_dir"])
    space_id = str(args.space_id or ingest_manifest["space_id"])
    kb_id = str(args.kb_id or ingest_manifest["kb_id"])
    store = FileStore(workspace_dir)
    run_dir = prepare_run_dir(name=args.name or "chat")
    log_path = run_dir / "inspect.log"
    agent_loop = build_agent_loop(args.llm, store=store)

    queries = args.query or []
    if not queries:
        queries = interactive_queries()
    if not queries:
        raise SystemExit("没有收到 query")

    session_id = args.session_id or "eval_chat_session"
    turns = []
    for index, query in enumerate(queries, start=1):
        payload = await chat_in_space(
            store=store,
            space_id=space_id,
            query=query,
            agent_loop=agent_loop,
            kb_ids=[kb_id],
            top_k=args.top_k,
            session_id=session_id,
            retrieval_mode=args.mode,
        )
        turn_path = run_dir / f"turn-{index:02d}.json"
        write_json(turn_path, payload)
        turns.append({"query": query, "path": str(turn_path)})

        # 这里只记你复查最需要的信息：问题、答案、引用。
        lines = [
            f"query: {query}",
            f"grounded: {payload.get('grounded')}",
            f"answer: {payload.get('answer')}",
            "citations:",
        ]
        for citation in payload.get("citations", [])[:4]:
            lines.append(
                f"- score={citation.get('score')} "
                f"anchor={citation.get('citation_anchor')} title={citation.get('title')}"
            )
            lines.append(f"  snippet={str(citation.get('snippet') or '').strip()}")
        append_log(log_path, f"Turn {index}", "\n".join(lines))

    session_snapshot = {
        "session": _to_jsonable(store.get_space_chat_session(space_id, session_id)),
        "messages": _to_jsonable(store.list_space_chat_messages(space_id, session_id)),
        "tool_traces": store.list_space_chat_tool_traces(space_id, session_id),
    }
    write_json(run_dir / "session.json", session_snapshot)

    manifest = {
        "module": "chat",
        "run_dir": str(run_dir),
        "workspace_dir": str(workspace_dir),
        "space_id": space_id,
        "kb_id": kb_id,
        "ingest_manifest": str(Path(args.manifest).resolve()),
        "mode": args.mode,
        "llm": args.llm,
        "session_id": session_id,
        "turns": turns,
        "log": str(log_path),
    }
    write_json(run_dir / "manifest.json", manifest)

    print("已完成：聊天验收")
    print(f"运行目录: {run_dir}")
    print(f"space_id: {space_id}")
    print(f"kb_id: {kb_id}")
    print(f"session_id: {session_id}")
    print("你现在应该检查：")
    print("1. 每个 turn-xx.json 里的 answer、grounded、citations。")
    print("2. inspect.log 里每轮问答摘要，确认回答是不是像人话。")
    print("3. session.json 里的 messages、summary 和 tool_traces。")
    print("4. 如果 citation 不对，回头先查 retrieval，再查 chunks。")
    print(f"日志: {log_path}")
    print(f"会话快照: {run_dir / 'session.json'}")
    for item in turns:
        print(f"轮次文件: {item['path']}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="对已导入资料发起真实聊天，并把回答与 citation 保留在本地给你人工检查。",
        formatter_class=argparse.RawTextHelpFormatter,
        epilog=(
            "示例:\n"
            "  python evaluation/chat.py --manifest .artifacts/runs/.../manifest.json \\\n"
            "    --query \"这份资料讲了什么？\" --query \"请给出关键结论\" --llm openai"
        ),
    )
    parser.add_argument("--manifest", required=True, help="ingest.py 产出的 manifest.json")
    parser.add_argument("--space-id", default="", help="可选；覆盖 manifest 里的 space_id")
    parser.add_argument("--kb-id", default="", help="可选；覆盖 manifest 里的 kb_id")
    parser.add_argument(
        "--query",
        action="append",
        default=[],
        help="聊天问题；可重复传；不传则进入交互模式",
    )
    parser.add_argument("--mode", choices=["lexical", "milvus", "auto"], default="milvus")
    parser.add_argument(
        "--llm",
        choices=["fake", "openai"],
        default="fake",
        help="fake 只看证据；openai 看真实生成",
    )
    parser.add_argument("--top-k", type=int, default=5, help="每轮聊天最多取多少条检索证据")
    parser.add_argument("--session-id", default="", help="固定 session_id，方便连续多轮复查")
    parser.add_argument("--name", default="", help="本次验收目录名")
    return parser.parse_args()


def build_agent_loop(name: str, *, store: FileStore) -> Any:
    """按参数选择假 Agent 或真实 LLM Agent。"""

    if name == "fake":
        return FakeAgentLoop()
    try:
        embedding_provider = build_embedding_provider_from_env()
        vector_store = build_milvus_adapter_from_env()
    except (EmbeddingConfigurationError, MilvusConfigurationError):
        embedding_provider = None
        vector_store = None
    tool_registry = AgentToolRegistry(
        tools={
            "retrieve_knowledge": RetrieveKnowledgeTool(
                executor=build_retrieve_knowledge_executor(
                    store=store,
                    embedding_provider=embedding_provider,
                    vector_store=vector_store,
                )
            )
        }
    )
    return ControlledAgentLoop(llm=build_chat_llm_from_env(), tool_registry=tool_registry)


def _to_jsonable(value: Any) -> Any:
    if value is None:
        return None
    if hasattr(value, "__dataclass_fields__"):
        return _to_jsonable(asdict(value))
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, list):
        return [_to_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _to_jsonable(item) for key, item in value.items()}
    return value


def interactive_queries() -> list[str]:
    """不传 `--query` 时进入简单交互模式。"""

    print("进入交互模式。连续输入问题，直接回车结束。")
    queries: list[str] = []
    while True:
        query = input("query> ").strip()
        if not query:
            break
        queries.append(query)
    return queries


if __name__ == "__main__":
    asyncio.run(async_main(parse_args()))
