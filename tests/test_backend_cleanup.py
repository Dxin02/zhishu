from pathlib import Path

from zhishu.infrastructure.storage.file_store import FileStore


def test_obsolete_topic_memory_report_modules_are_removed() -> None:
    repo_root = Path(__file__).resolve().parents[1]

    assert not (repo_root / "backend/src/zhishu/api/routes/topics.py").exists()
    assert not (repo_root / "backend/src/zhishu/api/routes/topic_services.py").exists()
    assert not (repo_root / "backend/src/zhishu/application/chat/topic_chat.py").exists()
    assert not (repo_root / "backend/src/zhishu/application/memory/topic_memory.py").exists()
    assert not (repo_root / "backend/src/zhishu/application/reports/reporting.py").exists()
    assert not (repo_root / "backend/src/zhishu/domain/topics.py").exists()
    assert not (repo_root / "backend/src/zhishu/domain/memory.py").exists()
    assert not (repo_root / "backend/src/zhishu/domain/reports.py").exists()
    assert not (repo_root / "backend/src/zhishu/infrastructure/ragflow").exists()
    assert not (repo_root / "scripts/ragflow_deepdoc_worker.py").exists()


def test_file_store_no_longer_exposes_topic_memory_report_entrypoints() -> None:
    assert not hasattr(FileStore, "create_topic")
    assert not hasattr(FileStore, "save_topic")
    assert not hasattr(FileStore, "get_topic")
    assert not hasattr(FileStore, "list_topics")
    assert not hasattr(FileStore, "save_topic_memory")
    assert not hasattr(FileStore, "get_topic_memory")
    assert not hasattr(FileStore, "append_stage_report")
    assert not hasattr(FileStore, "list_stage_reports")
    assert not hasattr(FileStore, "save_topic_chat_session")
    assert not hasattr(FileStore, "get_topic_chat_session")
    assert not hasattr(FileStore, "save_topic_chat_message")
    assert not hasattr(FileStore, "list_topic_chat_messages")


def test_evaluation_scripts_follow_space_kb_and_artifact_conventions() -> None:
    repo_root = Path(__file__).resolve().parents[1]

    common_text = (repo_root / "evaluation/common.py").read_text(encoding="utf-8")
    ingest_text = (repo_root / "evaluation/ingest.py").read_text(encoding="utf-8")
    retrieve_text = (repo_root / "evaluation/retrieve.py").read_text(encoding="utf-8")
    chat_text = (repo_root / "evaluation/chat.py").read_text(encoding="utf-8")

    assert ".artifacts/runs" in common_text
    assert "evaluation/runs" not in common_text
    assert "create_space" in ingest_text
    assert "create_default_kb" in ingest_text
    assert "chat_in_space" in chat_text
    assert "preview_space_retrieval" in retrieve_text
    assert "build_retrieve_knowledge_executor" in chat_text
    assert "chat_on_topic" not in chat_text
    assert "preview_topic_retrieval" not in retrieve_text
    assert "preview_topic_retrieval" not in chat_text
    assert "create_topic" not in ingest_text


def test_web_app_no_longer_calls_topic_memory_or_report_endpoints() -> None:
    repo_root = Path(__file__).resolve().parents[1]

    client_text = (repo_root / "frontend/src/api/client.ts").read_text(encoding="utf-8")
    types_text = (repo_root / "frontend/src/api/types.ts").read_text(encoding="utf-8")
    app_text = (repo_root / "frontend/src/App.tsx").read_text(encoding="utf-8")

    assert "/topics/" not in client_text
    assert "listTopics" not in client_text
    assert "memory(" not in client_text
    assert "reports(" not in client_text
    assert "TopicMemory" not in types_text
    assert "Report" not in types_text
    assert "Topic" not in types_text
    assert "memorySummary" not in app_text
    assert "generateReport" not in app_text


def test_web_app_uses_chat_first_shell_and_library_view() -> None:
    repo_root = Path(__file__).resolve().parents[1]

    client_text = (repo_root / "frontend/src/api/client.ts").read_text(encoding="utf-8")
    types_text = (repo_root / "frontend/src/api/types.ts").read_text(encoding="utf-8")
    app_text = (repo_root / "frontend/src/App.tsx").read_text(encoding="utf-8")
    sidebar_text = (repo_root / "frontend/src/workspace/WorkspaceSidebar.tsx").read_text(encoding="utf-8")
    chat_pane_text = (repo_root / "frontend/src/workspace/WorkspaceChatPane.tsx").read_text(encoding="utf-8")
    library_pane_text = (repo_root / "frontend/src/workspace/WorkspaceLibraryPane.tsx").read_text(encoding="utf-8")

    assert "listChatSessions(" in client_text
    assert "getChatSession(" in client_text
    assert "streamDirectChat(" in client_text
    assert "streamSpaceChat(" in client_text
    assert "retrievePreview(" in client_text
    assert "deleteSource(" not in client_text
    assert "ChatStreamMeta" in types_text
    assert "runRetrievePreview" in app_text
    assert "deleteSource(" not in app_text
    assert "无资料对话" in sidebar_text
    assert "导入并创建索引" in app_text
    assert "运行检索预览" in library_pane_text
    assert 'Session {sessionId || "pending"}' not in app_text
