from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# 统一在配置层加载 .env，避免部分模块走 Pydantic，部分模块直接读 os.environ 时出现分裂。
load_dotenv()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="ZHISHU_", extra="ignore")

    env: str = "development"
    workspace: Path = Path(".zhishu")
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    cors_origins: list[str] = [
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:4173",
        "http://localhost:4173",
    ]
    cors_origin_regex: str = r"^https?://(127\.0\.0\.1|localhost)(:\d+)?$"
    llm_provider: str = "openai"
    embedding_provider: str = "qwen3_vl_embedding"
    embedding_model: str = "Qwen/Qwen3-VL-Embedding-2B"
    vectorstore: str = "milvus"
    milvus_uri: str = ".zhishu/milvus_lite.db"
    pdf_parser_backend: str = "mineru_local_service"
    mineru_local_service_url: str = "http://127.0.0.1:8001"
    mineru_local_backend: str = "hybrid-auto-engine"
    mineru_local_lang_list: str = ""
    mineru_api_base_url: str = "https://mineru.net"
    mineru_api_token: str = ""
    mineru_force_lightweight: str = ""
    mineru_mode: str = "precise_preferred"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value):
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
