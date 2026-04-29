from functools import lru_cache

from zhishu.application.agent.orchestrator import ControlledAgentLoop
from zhishu.core.config import get_settings
from zhishu.infrastructure.embeddings.openai_provider import build_embedding_provider_from_env
from zhishu.infrastructure.llm.openai_provider import build_chat_llm_from_env
from zhishu.infrastructure.storage.file_store import FileStore
from zhishu.infrastructure.vectorstore.milvus import build_milvus_adapter_from_env


@lru_cache
def _default_file_store() -> FileStore:
    settings = get_settings()
    # 这里缓存默认 store，保证真实应用运行时不会每个请求都重复初始化目录结构。
    # 测试里可以通过 dependency_overrides 替换掉它。
    return FileStore(settings.workspace)


def get_file_store() -> FileStore:
    return _default_file_store()


def get_agent_loop() -> ControlledAgentLoop:
    # 这里不缓存 LLM provider，避免本地开发调整 OPENAI_API_KEY / BASE_URL 后必须重启。
    # 未配置 key 时 provider 会抛出清晰错误；测试通过 dependency_overrides 注入 fake LLM。
    return ControlledAgentLoop(llm=build_chat_llm_from_env())


def get_embedding_provider():
    # 这里不缓存 provider，避免 API key / base_url 在本地开发中调整后必须重启进程。
    return build_embedding_provider_from_env()


@lru_cache
def _default_vector_store():
    settings = get_settings()
    return build_milvus_adapter_from_env(default_uri=str(settings.milvus_uri))


def get_vector_store():
    return _default_vector_store()
