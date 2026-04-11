"""
职业体系管理 API。

职业体系是项目维度的资源（有 project_id），用于描述小说世界观中的修炼体系、职业分类等。
分为主职（main）和副职（sub）。
每个职业有多个阶段（stages，JSON 数组），以及修炼要求、特殊能力描述等。
"""
import json
from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.api.deps import (
    CareerRepoDep,
    CurrentUser,
    SessionDep,
)
from app.models import Career

router = APIRouter(prefix="/careers", tags=["职业体系"])


# ── 请求/响应 Schema ──────────────────────────────────────────

class CareerStage(BaseModel):
    level: int
    name: str
    description: str = ""


class CareerCreate(BaseModel):
    project_id: str
    name: str
    career_type: str = "main"          # main / sub
    description: str | None = None
    category: str | None = None
    stages: list[CareerStage] = []
    max_stage: int = 10
    requirements: str | None = None
    special_abilities: str | None = None


class CareerUpdate(BaseModel):
    name: str | None = None
    career_type: str | None = None
    description: str | None = None
    category: str | None = None
    stages: list[CareerStage] | None = None
    max_stage: int | None = None
    requirements: str | None = None
    special_abilities: str | None = None


class CareerRead(BaseModel):
    id: str
    project_id: str
    name: str
    career_type: str
    description: str | None
    category: str | None
    stages: list[dict]
    max_stage: int
    requirements: str | None
    special_abilities: str | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

    @classmethod
    def from_orm(cls, obj: Career) -> "CareerRead":
        stages = []
        try:
            stages = json.loads(obj.stages or "[]")
        except (json.JSONDecodeError, TypeError):
            pass
        return cls(
            id=obj.id,
            project_id=obj.project_id,
            name=obj.name,
            career_type=obj.career_type,
            description=obj.description,
            category=obj.category,
            stages=stages,
            max_stage=obj.max_stage,
            requirements=obj.requirements,
            special_abilities=obj.special_abilities,
            created_at=obj.created_at,
            updated_at=obj.updated_at,
        )


# ── 路由 ──────────────────────────────────────────────────────

@router.get("/project/{project_id}", response_model=list[CareerRead],
            summary="获取项目所有职业")
async def list_careers(
    project_id: str,
    _: CurrentUser,
    repo: CareerRepoDep,
) -> list[CareerRead]:
    items = await repo.list_by_project(project_id)
    return [CareerRead.from_orm(c) for c in items]


@router.post("", response_model=CareerRead, status_code=status.HTTP_201_CREATED,
             summary="创建职业")
async def create_career(
    data: CareerCreate,
    _: CurrentUser,
    session: SessionDep,
) -> CareerRead:
    career = Career(
        project_id=data.project_id,
        name=data.name,
        career_type=data.career_type,
        description=data.description,
        category=data.category,
        stages=json.dumps([s.model_dump() for s in data.stages], ensure_ascii=False),
        max_stage=data.max_stage,
        requirements=data.requirements,
        special_abilities=data.special_abilities,
    )
    session.add(career)
    await session.commit()
    await session.refresh(career)
    return CareerRead.from_orm(career)


@router.get("/{career_id}", response_model=CareerRead, summary="获取职业详情")
async def get_career(
    career_id: str,
    _: CurrentUser,
    repo: CareerRepoDep,
) -> CareerRead:
    try:
        career = await repo.get_or_404(career_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return CareerRead.from_orm(career)


@router.patch("/{career_id}", response_model=CareerRead, summary="更新职业")
async def update_career(
    career_id: str,
    data: CareerUpdate,
    _: CurrentUser,
    repo: CareerRepoDep,
    session: SessionDep,
) -> CareerRead:
    try:
        career = await repo.get_or_404(career_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    if data.name is not None:
        career.name = data.name
    if data.career_type is not None:
        career.career_type = data.career_type
    if data.description is not None:
        career.description = data.description
    if data.category is not None:
        career.category = data.category
    if data.stages is not None:
        career.stages = json.dumps([s.model_dump() for s in data.stages], ensure_ascii=False)
    if data.max_stage is not None:
        career.max_stage = data.max_stage
    if data.requirements is not None:
        career.requirements = data.requirements
    if data.special_abilities is not None:
        career.special_abilities = data.special_abilities
    career.updated_at = datetime.utcnow()

    session.add(career)
    await session.commit()
    await session.refresh(career)
    return CareerRead.from_orm(career)


@router.delete("/{career_id}", status_code=status.HTTP_204_NO_CONTENT,
               summary="删除职业")
async def delete_career(
    career_id: str,
    _: CurrentUser,
    repo: CareerRepoDep,
    session: SessionDep,
) -> None:
    try:
        career = await repo.get_or_404(career_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    await repo.delete(career)
    await session.commit()
