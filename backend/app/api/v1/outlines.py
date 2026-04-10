"""
大纲管理 API。

支持：
- 手动 CRUD
- AI 流式生成大纲（SSE）
- 大纲展开为多章节规划
"""
import json

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.api.deps import (
    AdminRepoDep,
    ChapterRepoDep,
    CurrentUser,
    OutlineRepoDep,
    ProjectRepoDep,
    SessionDep,
)
from app.models import Outline, OutlineCreate, OutlineRead, OutlineUpdate

router = APIRouter(prefix="/outlines", tags=["大纲"])


# ── CRUD ──────────────────────────────────────────────────────

@router.get("/project/{project_id}", response_model=list[OutlineRead],
            summary="获取项目大纲列表")
async def list_outlines(
    project_id: str,
    _: CurrentUser,
    repo: OutlineRepoDep,
) -> list[OutlineRead]:
    outlines = await repo.list_by_project(project_id)
    return [OutlineRead.model_validate(o) for o in outlines]


@router.post("", response_model=OutlineRead, status_code=status.HTTP_201_CREATED,
             summary="创建大纲条目")
async def create_outline(
    data: OutlineCreate,
    _: CurrentUser,
    repo: OutlineRepoDep,
    session: SessionDep,
) -> OutlineRead:
    # 自动计算排序序号
    if data.order_index == 0:
        data.order_index = await repo.next_order_index(data.project_id)
    outline = await repo.create(data)
    await session.commit()
    return OutlineRead.model_validate(outline)


@router.patch("/{outline_id}", response_model=OutlineRead, summary="更新大纲")
async def update_outline(
    outline_id: str,
    data: OutlineUpdate,
    _: CurrentUser,
    repo: OutlineRepoDep,
    session: SessionDep,
) -> OutlineRead:
    try:
        outline = await repo.get_or_404(outline_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    updated = await repo.update(outline, data)
    await session.commit()
    return OutlineRead.model_validate(updated)


@router.delete("/{outline_id}", status_code=status.HTTP_204_NO_CONTENT,
               summary="删除大纲")
async def delete_outline(
    outline_id: str,
    _: CurrentUser,
    repo: OutlineRepoDep,
    session: SessionDep,
) -> None:
    try:
        outline = await repo.get_or_404(outline_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    await repo.delete(outline)
    await session.commit()


@router.post("/reorder", summary="批量更新大纲排序")
async def reorder_outlines(
    items: list[dict],  # [{"id": "...", "order_index": 1}, ...]
    _: CurrentUser,
    repo: OutlineRepoDep,
    session: SessionDep,
) -> dict:
    """批量更新大纲的 order_index，用于拖拽排序。"""
    for item in items:
        outline = await repo.get(item["id"])
        if outline:
            outline.order_index = item["order_index"]
            session.add(outline)
    await session.commit()
    return {"updated": len(items)}


# ── AI 生成 ───────────────────────────────────────────────────

class GenerateOutlineRequest(BaseModel):
    project_id: str
    target_count: int = 20


@router.post("/generate", summary="AI 流式生成大纲（SSE）")
async def generate_outline(
    data: GenerateOutlineRequest,
    _: CurrentUser,
    session: SessionDep,
    project_repo: ProjectRepoDep,
    outline_repo: OutlineRepoDep,
    admin_repo: AdminRepoDep,
) -> StreamingResponse:
    """
    使用 AI 生成大纲列表，流式返回进度和结果。
    生成完成后自动保存到数据库。
    """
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
        temperature=config.temperature,
        max_tokens=config.max_tokens,
    )

    async def generate():
        yield f'data: {json.dumps({"type":"progress","message":"准备生成大纲...","progress":5}, ensure_ascii=False)}\n\n'

        existing = await outline_repo.list_by_project(data.project_id)
        existing_text = "\n".join(
            f"{i+1}. {o.title}: {o.content or ''}"
            for i, o in enumerate(existing)
        ) or "（暂无已有大纲）"

        prompt = prompt_loader.render(
            "outline_create",
            title=project.title,
            genre=project.genre or "通用",
            theme=project.theme or "成长与冒险",
            world_setting=build_project_summary(project),
            characters_summary="",
            chapter_count=data.target_count,
            existing_outlines=existing_text,
        )

        yield f'data: {json.dumps({"type":"progress","message":"AI 生成中...","progress":20}, ensure_ascii=False)}\n\n'

        # 流式接收，累积内容
        accumulated = ""
        async for chunk in ai.stream(prompt):
            accumulated += chunk
            # 每隔一定字符数更新进度
            pct = min(20 + int(len(accumulated) / 50), 85)
            yield f'data: {json.dumps({"type":"chunk","content":chunk,"progress":pct}, ensure_ascii=False)}\n\n'

        # 解析 JSON 并保存
        yield f'data: {json.dumps({"type":"progress","message":"解析并保存大纲...","progress":90}, ensure_ascii=False)}\n\n'

        try:
            import re
            # 提取 JSON 代码块
            match = re.search(r'```json\s*([\s\S]*?)\s*```', accumulated)
            json_str = match.group(1) if match else accumulated
            outlines_data = json.loads(json_str)

            saved = []
            for item in outlines_data:
                outline = Outline(
                    project_id=data.project_id,
                    title=item.get("title", "未命名"),
                    content=item.get("content", ""),
                    structure=json.dumps({
                        "key_events": item.get("key_events", []),
                        "character_focus": item.get("character_focus", ""),
                        "emotional_tone": item.get("emotional_tone", ""),
                    }, ensure_ascii=False),
                    order_index=item.get("order_index", len(saved) + 1),
                )
                session.add(outline)
                saved.append(outline)

            await session.commit()

            yield f'data: {json.dumps({"type":"done","count":len(saved)}, ensure_ascii=False)}\n\n'
        except (json.JSONDecodeError, Exception) as e:
            yield f'data: {json.dumps({"type":"error","message":f"解析失败：{e}"}, ensure_ascii=False)}\n\n'

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ── 大纲展开为章节规划 ────────────────────────────────────────

@router.post("/{outline_id}/expand", summary="将大纲展开为章节列表")
async def expand_outline_to_chapters(
    outline_id: str,
    target_chapters: int = 3,
    _: CurrentUser = None,
    session: SessionDep = None,
    outline_repo: OutlineRepoDep = None,
    chapter_repo: ChapterRepoDep = None,
    admin_repo: AdminRepoDep = None,
) -> StreamingResponse:
    """
    将一个大纲节点展开为多个章节（带 expansion_plan），
    使用 GenerateOutlineTool 的 AI 能力。
    """
    from app.services.ai.langchain_service import LangChainService

    config = await admin_repo.get()
    if not config or not config.ai_api_key:
        raise HTTPException(status_code=503, detail="AI 服务未配置")

    outline = await outline_repo.get(outline_id)
    if not outline:
        raise HTTPException(status_code=404, detail="大纲不存在")

    ai = LangChainService(
        provider=config.ai_provider,
        model=config.ai_model,
        api_key=config.ai_api_key,
        base_url=config.ai_base_url,
    )

    async def expand():
        yield f'data: {json.dumps({"type":"progress","message":"AI 规划章节...","progress":10}, ensure_ascii=False)}\n\n'

        prompt = f"""
将以下大纲节点展开为 {target_chapters} 个详细章节规划。

大纲标题：{outline.title}
大纲内容：{outline.content}

请输出 JSON 数组：
```json
[
  {{
    "title": "章节标题",
    "key_events": ["事件1", "事件2"],
    "character_focus": "本章核心角色",
    "emotional_tone": "情感基调",
    "scene_description": "主要场景描述"
  }}
]
```
共输出 {target_chapters} 个章节，排列顺序要符合情节递进逻辑。
"""
        result = await ai.generate(prompt)

        yield f'data: {json.dumps({"type":"progress","message":"保存章节规划...","progress":85}, ensure_ascii=False)}\n\n'

        try:
            import re
            match = re.search(r'```json\s*([\s\S]*?)\s*```', result)
            json_str = match.group(1) if match else result
            plans = json.loads(json_str)

            # 获取当前最大章节序号
            next_num = await chapter_repo.next_chapter_number(outline.project_id)

            created_ids = []
            for i, plan in enumerate(plans):
                from app.models import Chapter
                chapter = Chapter(
                    project_id=outline.project_id,
                    outline_id=outline_id,
                    chapter_number=next_num + i,
                    title=plan.get("title", f"第{next_num + i}章"),
                    sub_index=i + 1,
                    expansion_plan=json.dumps(plan, ensure_ascii=False),
                )
                session.add(chapter)
                created_ids.append(next_num + i)

            await session.commit()
            yield f'data: {json.dumps({"type":"done","chapter_numbers":created_ids}, ensure_ascii=False)}\n\n'

        except Exception as e:
            yield f'data: {json.dumps({"type":"error","message":str(e)}, ensure_ascii=False)}\n\n'

    return StreamingResponse(
        expand(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
