"""
应用配置
使用 pydantic-settings 从环境变量 / .env 文件加载配置。
所有配置项都有类型注解和默认值，修改时请同步更新 .env.example。
"""
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",  # 忽略 .env 中多余的字段
    )

    # ── 应用基础 ──────────────────────────────────────────────
    app_name: str = "NovelAI"
    app_version: str = "1.0.0"
    debug: bool = False

    # ── 数据库 ────────────────────────────────────────────────
    database_url: str = "sqlite+aiosqlite:///./data/novel_ai.db"

    # ── 安全 ──────────────────────────────────────────────────
    secret_key: str = "dev-secret-key-change-in-production"
    access_token_expire_minutes: int = 1440  # 24 小时

    # ── 管理员账号（首次启动自动创建）────────────────────────
    admin_username: str = "admin"
    admin_password: str = "admin123"

    # ── AI 配置 ───────────────────────────────────────────────
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_default_model: str = "gpt-4o-mini"

    anthropic_api_key: str = ""
    anthropic_default_model: str = "claude-3-5-sonnet-20241022"

    default_ai_provider: str = "openai"
    default_temperature: float = 0.7
    default_max_tokens: int = 4096

    mcp_max_rounds: int = 3

    # ── RAG ───────────────────────────────────────────────────
    embedding_model: str = (
        "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    )
    chroma_persist_dir: str = "./data/chroma"

    # ── Prompt 模板 ───────────────────────────────────────────
    prompts_dir: str = "./app/prompts"

    # ── CORS ──────────────────────────────────────────────────
    cors_origins: list[str] = ["http://localhost:5173"]

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors(cls, v: str | list[str]) -> list[str]:
        """支持逗号分隔的字符串形式：CORS_ORIGINS=a,b,c"""
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",")]
        return v

    @property
    def prompts_path(self) -> Path:
        return Path(self.prompts_dir)

    @property
    def chroma_path(self) -> Path:
        return Path(self.chroma_persist_dir)


@lru_cache
def get_settings() -> Settings:
    """
    返回全局单例配置。
    使用 lru_cache 确保整个应用只读取一次 .env 文件。
    """
    return Settings()


# 方便其他模块直接 from app.core.config import settings
settings = get_settings()
