"""
角色管理 API。

支持：
- 角色 CRUD（含组织）
- AI 批量生成角色
- 角色关系管理
"""
import json

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.api.deps import (
    AdminRepoDep,
    CharacterRepoDep,
    CurrentUser,
    ProjectRepoDep,
    SessionDep,
)
from app.models import (
    Character,
    CharacterCreate,
    CharacterRead,
    CharacterRelationship,
    CharacterUpdate,
)

router = APIRouter(prefix="/characters", tags=["角色"])


# ── CRUD ──────────────────────────────────────────────────────

@router.get("/project/{project_id}", response_model=list[CharacterRead],
            summary="获取项目所有角色")
async def list_characters(
    project_id: str,
    _: CurrentUser,
    repo: CharacterRepoDep,
) -> list[CharacterRead]:
    chars = await repo.list_by_project(project_id)
    return [CharacterRead.model_validate(c) for c in chars]


@router.post("", response_model=CharacterRead, status_code=status.HTTP_201_CREATED,
             summary="创建角色")
async def create_character(
    data: CharacterCreate,
    _: CurrentUser,
    repo: CharacterRepoDep,
    session: SessionDep,
) -> CharacterRead:
    char = await repo.create(data)
    await session.commit()
    return CharacterRead.model_validate(char)


@router.get("/{character_id}", response_model=CharacterRead, summary="获取角色详情")
async def get_character(
    character_id: str,
    _: CurrentUser,
    repo: CharacterRepoDep,
) -> CharacterRead:
    try:
        char = await repo.get_or_404(character_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return CharacterRead.model_validate(char)


@router.patch("/{character_id}", response_model=CharacterRead, summary="更新角色")
async def update_character(
    character_id: str,
    data: CharacterUpdate,
    _: CurrentUser,
    repo: CharacterRepoDep,
    session: SessionDep,
) -> CharacterRead:
    try:
        char = await repo.get_or_404(character_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    updated = await repo.update(char, data)
    await session.commit()
    return CharacterRead.model_validate(updated)


@router.delete("/{character_id}", status_code=status.HTTP_204_NO_CONTENT,
               summary="删除角色")
async def delete_character(
    character_id: str,
    _: CurrentUser,
    repo: CharacterRepoDep,
    session: SessionDep,
) -> None:
    try:
        char = await repo.get_or_404(character_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    await repo.delete(char)
    await session.commit()


# ── 关系管理 ──────────────────────────────────────────────────

class RelationshipCreate(BaseModel):
    source_id: str
    target_id: str
    relationship_type: str
    relationship_desc: str | None = None
    intimacy: str = "medium"
    is_bidirectional: bool = True


@router.post("/relationships", status_code=status.HTTP_201_CREATED,
             summary="创建角色关系")
async def create_relationship(
    data: RelationshipCreate,
    _: CurrentUser,
    repo: CharacterRepoDep,
    session: SessionDep,
) -> dict:
    """创建两个角色之间的关系。"""
    # 验证两个角色都存在
    source = await repo.get(data.source_id)
    target = await repo.get(data.target_id)
    if not source or not target:
        raise HTTPException(status_code=404, detail="角色不存在")

    rel = CharacterRelationship(
        project_id=source.project_id,
        source_id=data.source_id,
        target_id=data.target_id,
        relationship_type=data.relationship_type,
        relationship_desc=data.relationship_desc,
        intimacy=data.intimacy,
        is_bidirectional=data.is_bidirectional,
    )
    session.add(rel)
    await session.commit()
    await session.refresh(rel)
    return {"id": rel.id, "message": "关系创建成功"}


@router.get("/project/{project_id}/relationships", summary="获取项目所有角色关系")
async def list_relationships(
    project_id: str,
    _: CurrentUser,
    session: SessionDep,
) -> list[dict]:
    """返回项目中所有角色关系（用于关系图谱渲染）。"""
    from sqlmodel import select
    stmt = select(CharacterRelationship).where(
        CharacterRelationship.project_id == project_id
    )
    result = await session.exec(stmt)
    rels = result.all()
    return [
        {
            "id": r.id,
            "source_id": r.source_id,
            "target_id": r.target_id,
            "relationship_type": r.relationship_type,
            "relationship_desc": r.relationship_desc,
            "intimacy": r.intimacy,
            "is_bidirectional": r.is_bidirectional,
        }
        for r in rels
    ]


@router.delete("/relationships/{rel_id}", status_code=status.HTTP_204_NO_CONTENT,
               summary="删除角色关系")
async def delete_relationship(
    rel_id: str,
    _: CurrentUser,
    session: SessionDep,
) -> None:
    rel = await session.get(CharacterRelationship, rel_id)
    if not rel:
        raise HTTPException(status_code=404, detail="关系不存在")
    await session.delete(rel)
    await session.commit()


# ── AI 批量生成 ───────────────────────────────────────────────

class GenerateCharactersRequest(BaseModel):
    project_id: str
    count: int = 5


@router.post("/generate", summary="AI 批量生成角色（SSE）")
async def generate_characters(
    data: GenerateCharactersRequest,
    _: CurrentUser,
    session: SessionDep,
    project_repo: ProjectRepoDep,
    char_repo: CharacterRepoDep,
    admin_repo: AdminRepoDep,
) -> StreamingResponse:
    """使用 AI 批量生成角色，流式返回进度。"""
    from app.services.ai.langchain_service import LangChainService
    from app.services.chapter.context import build_project_summary
    from app.prompts.loader import prompt_loader

    config = await admin_repo.get()
    if not config or not config.ai_api_key:
        raise HTTPException(status_code=503, detail="AI 服务未配置")

    project = await project_repo.get(data.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")

    ai = LangChainService(
        provider=config.ai_provider,
        model=config.ai_model,
        api_key=config.ai_api_key,
        base_url=config.ai_base_url,
    )

    async def generate():
        yield f'data: {json.dumps({"type":"progress","message":"准备生成角色...","progress":5}, ensure_ascii=False)}\n\n'

        existing = await char_repo.list_by_project(data.project_id)
        existing_text = ", ".join(c.name for c in existing) or "（暂无角色）"

        prompt = prompt_loader.render(
            "characters_batch",
            title=project.title,
            genre=project.genre or "通用",
            world_setting=build_project_summary(project),
            existing_characters=existing_text,
            character_count=data.count,
        )

        yield f'data: {json.dumps({"type":"progress","message":"AI 生成中...","progress":20}, ensure_ascii=False)}\n\n'

        accumulated = ""
        async for chunk in ai.stream(prompt):
            accumulated += chunk
            pct = min(20 + int(len(accumulated) / 30), 85)
            yield f'data: {json.dumps({"type":"chunk","content":chunk,"progress":pct}, ensure_ascii=False)}\n\n'

        yield f'data: {json.dumps({"type":"progress","message":"保存角色...","progress":90}, ensure_ascii=False)}\n\n'

        try:
            import re
            match = re.search(r'```json\s*([\s\S]*?)\s*```', accumulated)
            json_str = match.group(1) if match else accumulated
            chars_data = json.loads(json_str)

            saved_names = []
            for item in chars_data:
                char = Character(
                    project_id=data.project_id,
                    name=item.get("name", "未命名"),
                    age=item.get("age"),
                    gender=item.get("gender"),
                    role_type=item.get("role_type", "supporting"),
                    personality=item.get("personality"),
                    background=item.get("background"),
                    appearance=item.get("appearance"),
                    relationships=json.dumps(
                        item.get("relationships", []), ensure_ascii=False
                    ),
                )
                session.add(char)
                saved_names.append(item.get("name", "未命名"))

            await session.commit()
            yield f'data: {json.dumps({"type":"done","names":saved_names}, ensure_ascii=False)}\n\n'

        except Exception as e:
            yield f'data: {json.dumps({"type":"error","message":str(e)}, ensure_ascii=False)}\n\n'

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
