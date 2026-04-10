"""
写作风格管理 API。

写作风格是全局资源（无 project_id），分两类：
- preset：系统预设，不可删除
- custom：用户自定义，可增删改

prompt_content 字段会在章节生成时注入到 Prompt，指定叙事风格。
"""
from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.api.deps import (
    CurrentUser,
    SessionDep,
    StyleRepoDep,
)
from app.models import WritingStyle

router = APIRouter(prefix="/writing-styles", tags=["写作风格"])


# ── 请求/响应 Schema ──────────────────────────────────────────

class WritingStyleCreate(BaseModel):
    name: str
    description: str | None = None
    prompt_content: str
    order_index: int = 0


class WritingStyleUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    prompt_content: str | None = None
    order_index: int | None = None


class WritingStyleRead(BaseModel):
    id: int
    name: str
    style_type: str
    description: str | None
    prompt_content: str
    order_index: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ── 路由 ──────────────────────────────────────────────────────

@router.get("", response_model=list[WritingStyleRead], summary="获取所有写作风格")
async def list_writing_styles(
    _: CurrentUser,
    repo: StyleRepoDep,
) -> list[WritingStyleRead]:
    """获取所有写作风格，按 order_index 升序排列。"""
    items = await repo.list_all()
    return [WritingStyleRead.model_validate(s) for s in items]


@router.post("", response_model=WritingStyleRead, status_code=status.HTTP_201_CREATED,
             summary="新建自定义写作风格")
async def create_writing_style(
    data: WritingStyleCreate,
    _: CurrentUser,
    session: SessionDep,
) -> WritingStyleRead:
    """创建用户自定义写作风格（style_type 固定为 custom）。"""
    style = WritingStyle(
        name=data.name,
        description=data.description,
        prompt_content=data.prompt_content,
        order_index=data.order_index,
        style_type="custom",
    )
    session.add(style)
    await session.commit()
    await session.refresh(style)
    return WritingStyleRead.model_validate(style)


@router.patch("/{style_id}", response_model=WritingStyleRead, summary="更新写作风格")
async def update_writing_style(
    style_id: int,
    data: WritingStyleUpdate,
    _: CurrentUser,
    repo: StyleRepoDep,
    session: SessionDep,
) -> WritingStyleRead:
    try:
        s = await repo.get_or_404(style_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    if data.name is not None:
        s.name = data.name
    if data.description is not None:
        s.description = data.description
    if data.prompt_content is not None:
        s.prompt_content = data.prompt_content
    if data.order_index is not None:
        s.order_index = data.order_index
    s.updated_at = datetime.utcnow()

    session.add(s)
    await session.commit()
    await session.refresh(s)
    return WritingStyleRead.model_validate(s)


@router.delete("/{style_id}", status_code=status.HTTP_204_NO_CONTENT,
               summary="删除写作风格")
async def delete_writing_style(
    style_id: int,
    _: CurrentUser,
    repo: StyleRepoDep,
    session: SessionDep,
) -> None:
    try:
        s = await repo.get_or_404(style_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    if s.style_type == "preset":
        raise HTTPException(status_code=400, detail="系统预设风格不可删除")

    await repo.delete(s)
    await session.commit()


# ── 预设风格初始化 ────────────────────────────────────────────

_PRESET_STYLES = [
    {
        "name": "白描写实",
        "description": "简洁直白，以人物动作和对话推进剧情，少用修辞",
        "prompt_content": "请以白描手法写作：语言简洁克制，用精准的动作和对话刻画人物，避免过多心理描写和修辞堆砌。",
        "order_index": 1,
    },
    {
        "name": "细腻抒情",
        "description": "注重情感渲染，大量内心独白，意象丰富",
        "prompt_content": "请以抒情风格写作：细腻描绘人物内心世界，运用丰富的意象和感官描写，情感饱满，文字富有诗意。",
        "order_index": 2,
    },
    {
        "name": "快节奏爽文",
        "description": "情节紧凑，爽点密集，对话简短有力",
        "prompt_content": "请以快节奏风格写作：情节推进迅速，每段都要有爽点或冲突，对话简短有力，减少铺垫，突出主角的能力和成就。",
        "order_index": 3,
    },
    {
        "name": "悬疑推理",
        "description": "层层铺垫，线索隐藏，制造悬念和反转",
        "prompt_content": "请以悬疑风格写作：在叙述中埋设隐性线索，制造信息不对称，保持悬念感，适时设置反转，语气冷静克制。",
        "order_index": 4,
    },
]


@router.post("/seed", response_model=list[WritingStyleRead],
             status_code=status.HTTP_201_CREATED,
             summary="初始化系统预设风格")
async def seed_preset_styles(
    _: CurrentUser,
    repo: StyleRepoDep,
    session: SessionDep,
) -> list[WritingStyleRead]:
    """
    一键写入内置预设风格。若同名预设已存在则跳过，避免重复。
    用于首次部署或演示时快速填充数据。
    """
    existing = await repo.list_all()
    existing_names = {s.name for s in existing if s.style_type == "preset"}

    created = []
    for preset in _PRESET_STYLES:
        if preset["name"] in existing_names:
            continue
        style = WritingStyle(
            name=preset["name"],
            description=preset["description"],
            prompt_content=preset["prompt_content"],
            order_index=preset["order_index"],
            style_type="preset",
        )
        session.add(style)
        await session.flush()
        await session.refresh(style)
        created.append(WritingStyleRead.model_validate(style))

    await session.commit()
    return created
