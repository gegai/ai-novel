"""
FastAPI 应用主入口。

lifespan 管理应用的启动和关闭逻辑：
- 启动：初始化数据库、创建管理员账号
- 关闭：清理资源

路由注册遵循统一的 /api/v1 前缀。
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.database import get_session, init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理。"""
    # ── 启动 ──────────────────────────────────────────────────
    # 1. 初始化数据库（建表）
    await init_db()

    # 2. 确保管理员账号存在
    async for session in get_session():
        from app.api.v1.auth import ensure_admin_exists
        await ensure_admin_exists(session)
        break

    yield

    # ── 关闭 ──────────────────────────────────────────────────
    # RAG 服务使用持久化模式，无需显式关闭
    pass


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="AI 辅助小说创作平台 API",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

# ── CORS 配置 ─────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── 路由注册 ──────────────────────────────────────────────────
from app.api.v1 import (
    auth,
    careers,
    characters,
    chapters,
    foreshadows,
    inspiration,
    mcp,
    outlines,
    projects,
    prompts,
    settings as settings_router,
    writing_styles,
)

PREFIX = "/api/v1"

app.include_router(auth.router,           prefix=PREFIX)
app.include_router(projects.router,       prefix=PREFIX)
app.include_router(outlines.router,       prefix=PREFIX)
app.include_router(chapters.router,       prefix=PREFIX)
app.include_router(characters.router,     prefix=PREFIX)
app.include_router(careers.router,        prefix=PREFIX)
app.include_router(foreshadows.router,    prefix=PREFIX)
app.include_router(prompts.router,        prefix=PREFIX)
app.include_router(settings_router.router, prefix=PREFIX)
app.include_router(writing_styles.router,  prefix=PREFIX)
app.include_router(mcp.router,            prefix=PREFIX)
app.include_router(inspiration.router,    prefix=PREFIX)


# ── 健康检查 ──────────────────────────────────────────────────

@app.get("/api/health", tags=["系统"])
async def health() -> dict:
    return {"status": "ok", "version": settings.app_version}
