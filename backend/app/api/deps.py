"""
FastAPI 依赖注入（Depends）统一入口。

所有路由需要的依赖都从这里 import，不允许在路由文件中直接 import 数据库或服务。
这样修改依赖实现时只需改这一个文件。
"""
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.database import get_session
from app.core.security import decode_access_token
from app.repositories import (
    AdminConfigRepository,
    BatchTaskRepository,
    CareerRepository,
    ChapterRepository,
    CharacterRepository,
    ForeshadowRepository,
    MCPPluginRepository,
    OutlineRepository,
    PlotAnalysisRepository,
    ProjectRepository,
    StoryMemoryRepository,
    WritingStyleRepository,
)

# ── 数据库 Session ────────────────────────────────────────────

SessionDep = Annotated[AsyncSession, Depends(get_session)]

# ── 认证 ──────────────────────────────────────────────────────

_bearer = HTTPBearer()


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(_bearer)],
) -> str:
    """
    验证 JWT Bearer token，返回用户名（subject）。
    验证失败时抛出 401。
    """
    username = decode_access_token(credentials.credentials)
    if username is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token 无效或已过期",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return username


CurrentUser = Annotated[str, Depends(get_current_user)]

# ── Repository 工厂 ───────────────────────────────────────────
# 路由使用示例：
#   async def endpoint(repo: ProjectRepoDep):
#       projects = await repo.list_all()


def _project_repo(session: SessionDep) -> ProjectRepository:
    return ProjectRepository(session)


def _outline_repo(session: SessionDep) -> OutlineRepository:
    return OutlineRepository(session)


def _chapter_repo(session: SessionDep) -> ChapterRepository:
    return ChapterRepository(session)


def _character_repo(session: SessionDep) -> CharacterRepository:
    return CharacterRepository(session)


def _foreshadow_repo(session: SessionDep) -> ForeshadowRepository:
    return ForeshadowRepository(session)


def _memory_repo(session: SessionDep) -> StoryMemoryRepository:
    return StoryMemoryRepository(session)


def _analysis_repo(session: SessionDep) -> PlotAnalysisRepository:
    return PlotAnalysisRepository(session)


def _career_repo(session: SessionDep) -> CareerRepository:
    return CareerRepository(session)


def _style_repo(session: SessionDep) -> WritingStyleRepository:
    return WritingStyleRepository(session)


def _mcp_repo(session: SessionDep) -> MCPPluginRepository:
    return MCPPluginRepository(session)


def _batch_repo(session: SessionDep) -> BatchTaskRepository:
    return BatchTaskRepository(session)


def _admin_repo(session: SessionDep) -> AdminConfigRepository:
    return AdminConfigRepository(session)


# Annotated 类型别名，路由文件中直接使用这些类型注解
ProjectRepoDep     = Annotated[ProjectRepository,      Depends(_project_repo)]
CareerRepoDep      = Annotated[CareerRepository,       Depends(_career_repo)]
OutlineRepoDep     = Annotated[OutlineRepository,      Depends(_outline_repo)]
ChapterRepoDep     = Annotated[ChapterRepository,      Depends(_chapter_repo)]
CharacterRepoDep   = Annotated[CharacterRepository,    Depends(_character_repo)]
ForeshadowRepoDep  = Annotated[ForeshadowRepository,   Depends(_foreshadow_repo)]
MemoryRepoDep      = Annotated[StoryMemoryRepository,  Depends(_memory_repo)]
AnalysisRepoDep    = Annotated[PlotAnalysisRepository, Depends(_analysis_repo)]
StyleRepoDep       = Annotated[WritingStyleRepository,  Depends(_style_repo)]
MCPRepoDep         = Annotated[MCPPluginRepository,    Depends(_mcp_repo)]
BatchRepoDep       = Annotated[BatchTaskRepository,    Depends(_batch_repo)]
AdminRepoDep       = Annotated[AdminConfigRepository,  Depends(_admin_repo)]
