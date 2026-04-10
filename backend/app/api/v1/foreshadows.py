"""
伏笔管理 API。

伏笔有三种状态：
- planted（已埋入）→ planned（计划回收）→ resolved（已回收）

状态只能单向流转，不可逆。
"""
from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.api.deps import (
    CurrentUser,
    ForeshadowRepoDep,
    SessionDep,
)
from app.models import Foreshadow

router = APIRouter(prefix="/foreshadows", tags=["伏笔管理"])


# ── 请求/响应 Schema ──────────────────────────────────────────

class ForeshadowCreate(BaseModel):
    project_id: str
    title: str
    content: str
    hint_text: str | None = None
    planted_chapter_id: str | None = None
    planted_chapter_number: int | None = None
    planned_resolution_chapter: int | None = None
    is_long_term: bool = False


class ForeshadowUpdate(BaseModel):
    title: str | None = None
    content: str | None = None
    hint_text: str | None = None
    planned_resolution_chapter: int | None = None
    is_long_term: bool | None = None


class ForeshadowRead(BaseModel):
    id: str
    project_id: str
    title: str
    content: str
    hint_text: str | None
    status: str
    resolution_text: str | None
    planted_chapter_id: str | None
    planted_chapter_number: int | None
    planned_resolution_chapter: int | None
    is_long_term: bool
    source_type: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ── 路由 ──────────────────────────────────────────────────────

@router.get("/project/{project_id}", response_model=list[ForeshadowRead],
            summary="获取项目伏笔列表")
async def list_foreshadows(
    project_id: str,
    status: str | None = None,   # planted / planned / resolved
    _: CurrentUser = None,
    repo: ForeshadowRepoDep = None,
) -> list[ForeshadowRead]:
    """
    获取项目伏笔列表，可按状态过滤。
    默认返回全部（含已回收）。
    """
    items = await repo.list_by_project(project_id, status=status)
    return [ForeshadowRead.model_validate(f) for f in items]


@router.post("", response_model=ForeshadowRead, status_code=status.HTTP_201_CREATED,
             summary="手动添加伏笔")
async def create_foreshadow(
    data: ForeshadowCreate,
    _: CurrentUser,
    session: SessionDep,
) -> ForeshadowRead:
    """手动添加伏笔（source_type=manual）。"""
    foreshadow = Foreshadow(
        project_id=data.project_id,
        title=data.title,
        content=data.content,
        hint_text=data.hint_text,
        planted_chapter_id=data.planted_chapter_id,
        planted_chapter_number=data.planted_chapter_number,
        planned_resolution_chapter=data.planned_resolution_chapter,
        is_long_term=data.is_long_term,
        status="planted",
        source_type="manual",
    )
    session.add(foreshadow)
    await session.commit()
    await session.refresh(foreshadow)
    return ForeshadowRead.model_validate(foreshadow)


@router.patch("/{foreshadow_id}", response_model=ForeshadowRead, summary="更新伏笔信息")
async def update_foreshadow(
    foreshadow_id: str,
    data: ForeshadowUpdate,
    _: CurrentUser,
    repo: ForeshadowRepoDep,
    session: SessionDep,
) -> ForeshadowRead:
    try:
        f = await repo.get_or_404(foreshadow_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    if data.title is not None:
        f.title = data.title
    if data.content is not None:
        f.content = data.content
    if data.hint_text is not None:
        f.hint_text = data.hint_text
    if data.planned_resolution_chapter is not None:
        f.planned_resolution_chapter = data.planned_resolution_chapter
    if data.is_long_term is not None:
        f.is_long_term = data.is_long_term
    f.updated_at = datetime.utcnow()

    session.add(f)
    await session.commit()
    await session.refresh(f)
    return ForeshadowRead.model_validate(f)


class ResolveRequest(BaseModel):
    resolution_text: str
    resolved_chapter_number: int | None = None


@router.post("/{foreshadow_id}/resolve", response_model=ForeshadowRead,
             summary="标记伏笔为已回收")
async def resolve_foreshadow(
    foreshadow_id: str,
    data: ResolveRequest,
    _: CurrentUser,
    repo: ForeshadowRepoDep,
    session: SessionDep,
) -> ForeshadowRead:
    """将伏笔状态从 planted/planned 改为 resolved。"""
    try:
        f = await repo.get_or_404(foreshadow_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    if f.status == "resolved":
        raise HTTPException(status_code=400, detail="伏笔已是回收状态")

    f.status = "resolved"
    f.resolution_text = data.resolution_text
    f.updated_at = datetime.utcnow()
    session.add(f)
    await session.commit()
    await session.refresh(f)
    return ForeshadowRead.model_validate(f)


@router.delete("/{foreshadow_id}", status_code=status.HTTP_204_NO_CONTENT,
               summary="删除伏笔")
async def delete_foreshadow(
    foreshadow_id: str,
    _: CurrentUser,
    repo: ForeshadowRepoDep,
    session: SessionDep,
) -> None:
    try:
        f = await repo.get_or_404(foreshadow_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    await repo.delete(f)
    await session.commit()
