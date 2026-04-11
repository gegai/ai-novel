"""
章节管理 API。

路由层只做参数接收和权限检查，所有业务逻辑在 Service 层。
流式生成通过 StreamingResponse + SSE 格式推送。
"""
import json

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse

from app.api.deps import (
    AdminRepoDep,
    AnalysisRepoDep,
    BatchRepoDep,
    ChapterRepoDep,
    CurrentUser,
    SessionDep,
)
from app.models import (
    BatchGenerationTask,
    Chapter,
    ChapterCreate,
    ChapterRead,
    ChapterUpdate,
)
from app.services.ai.langchain_service import LangChainService
from app.services.chapter.generator import ChapterGenerationService
from app.services.memory.rag_service import rag_service

router = APIRouter(prefix="/chapters", tags=["章节"])


# ── 辅助：从 AdminConfig 构建 AI 服务 ───────────────────────

async def _build_ai_service(admin_repo: AdminRepoDep) -> LangChainService:
    """根据数据库中的管理员 AI 配置构建 LangChainService。"""
    config = await admin_repo.get()
    if not config or not config.ai_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI 服务未配置，请先在设置中填写 API Key",
        )
    return LangChainService(
        provider=config.ai_provider,
        model=config.ai_model,
        api_key=config.ai_api_key,
        base_url=config.ai_base_url,
        temperature=config.temperature,
        max_tokens=config.max_tokens,
        system_prompt=config.system_prompt,
    )


# ── CRUD ──────────────────────────────────────────────────────

@router.get("/project/{project_id}", response_model=list[ChapterRead], summary="获取项目章节列表")
async def list_chapters(
    project_id: str,
    _: CurrentUser,
    repo: ChapterRepoDep,
) -> list[ChapterRead]:
    chapters = await repo.list_by_project(project_id)
    return [ChapterRead.model_validate(c) for c in chapters]


@router.post("", response_model=ChapterRead, status_code=status.HTTP_201_CREATED,
             summary="创建章节")
async def create_chapter(
    data: ChapterCreate,
    _: CurrentUser,
    repo: ChapterRepoDep,
    session: SessionDep,
) -> ChapterRead:
    # 如果没有指定章节序号，自动计算下一个
    if not hasattr(data, "chapter_number") or data.chapter_number <= 0:
        data.chapter_number = await repo.next_chapter_number(data.project_id)
    chapter = await repo.create(data)
    await session.commit()
    return ChapterRead.model_validate(chapter)


@router.get("/{chapter_id}", response_model=ChapterRead, summary="获取章节详情")
async def get_chapter(
    chapter_id: str,
    _: CurrentUser,
    repo: ChapterRepoDep,
) -> ChapterRead:
    try:
        chapter = await repo.get_or_404(chapter_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return ChapterRead.model_validate(chapter)


@router.patch("/{chapter_id}", response_model=ChapterRead, summary="更新章节")
async def update_chapter(
    chapter_id: str,
    data: ChapterUpdate,
    _: CurrentUser,
    repo: ChapterRepoDep,
    session: SessionDep,
) -> ChapterRead:
    try:
        chapter = await repo.get_or_404(chapter_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    # 如果内容有更新，重新统计字数
    if data.content is not None:
        data_dict = data.model_dump(exclude_unset=True)
        data_dict["word_count"] = len(
            data.content.replace(" ", "").replace("\n", "")
        )
        # 创建一个包含 word_count 的临时 update 对象
        from app.models import ChapterUpdate as CU
        data = CU(**data_dict)

    updated = await repo.update(chapter, data)
    await session.commit()
    return ChapterRead.model_validate(updated)


@router.delete("/{chapter_id}", status_code=status.HTTP_204_NO_CONTENT,
               summary="删除章节")
async def delete_chapter(
    chapter_id: str,
    _: CurrentUser,
    repo: ChapterRepoDep,
    session: SessionDep,
) -> None:
    try:
        chapter = await repo.get_or_404(chapter_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    project_id = chapter.project_id
    await repo.delete(chapter)
    # 同步删除向量库中的章节记忆
    await rag_service.delete_chapter_memories(project_id, chapter_id)
    await session.commit()


# ── AI 生成 ───────────────────────────────────────────────────

@router.post("/{chapter_id}/generate", summary="流式生成章节内容（SSE）")
async def generate_chapter(
    chapter_id: str,
    target_word_count: int = 3000,
    style_id: int | None = None,
    _: CurrentUser = None,
    session: SessionDep = None,
    admin_repo: AdminRepoDep = None,
) -> StreamingResponse:
    """
    流式生成章节内容，返回 SSE 事件流。

    前端使用 EventSource 或 fetch + ReadableStream 接收。
    事件格式：
        data: {"type":"progress","message":"...","progress":20}
        data: {"type":"chunk","content":"生成的文字"}
        data: {"type":"done","value":3200}
        data: {"type":"error","message":"..."}
    """
    # 获取写作风格（如果指定）
    style_prompt: str | None = None
    if style_id:
        from app.repositories import WritingStyleRepository
        style_repo = WritingStyleRepository(session)
        style = await style_repo.get(style_id)
        if style:
            style_prompt = style.prompt_content

    ai_service = await _build_ai_service(admin_repo)
    gen_service = ChapterGenerationService(
        session=session,
        ai_service=ai_service,
        rag_service=rag_service,
    )

    return StreamingResponse(
        gen_service.generate_stream(
            chapter_id=chapter_id,
            target_word_count=target_word_count,
            style_prompt=style_prompt,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # 禁用 Nginx 缓冲
        },
    )


@router.get("/{chapter_id}/analysis", summary="获取章节已保存的分析结果")
async def get_chapter_analysis(
    chapter_id: str,
    _: CurrentUser,
    analysis_repo: AnalysisRepoDep,
) -> dict:
    """
    返回该章节最近一次保存的分析结果（PlotAnalysis 记录）。
    若尚未分析过，返回 404。
    """
    analysis = await analysis_repo.get_by_chapter(chapter_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="该章节尚未进行分析")
    return {
        "id": analysis.id,
        "chapter_id": analysis.chapter_id,
        "project_id": analysis.project_id,
        "hooks": json.loads(analysis.hooks or "[]"),
        "foreshadows_planted": json.loads(analysis.foreshadows_planted or "[]"),
        "foreshadows_resolved": json.loads(analysis.foreshadows_resolved or "[]"),
        "character_events": json.loads(analysis.character_events or "[]"),
        "contradictions": json.loads(analysis.contradictions or "[]"),
        "suggestions": json.loads(analysis.suggestions or "[]"),
        "created_at": analysis.created_at.isoformat(),
    }


@router.post("/{chapter_id}/analyze", summary="手动触发章节分析")
async def analyze_chapter(
    chapter_id: str,
    _: CurrentUser,
    session: SessionDep,
    admin_repo: AdminRepoDep,
) -> dict:
    """分析章节剧情，返回结构化分析结果。"""
    ai_service = await _build_ai_service(admin_repo)
    gen_service = ChapterGenerationService(
        session=session,
        ai_service=ai_service,
        rag_service=rag_service,
    )
    result_json = await gen_service.analyze_chapter(chapter_id)
    return json.loads(result_json)


# ── 批量生成 ──────────────────────────────────────────────────

class BatchGenerateRequest:
    project_id: str
    start_chapter_number: int
    count: int
    target_word_count: int = 3000
    enable_analysis: bool = False
    style_id: int | None = None


@router.post("/batch/start", summary="启动批量生成任务")
async def start_batch_generate(
    project_id: str,
    chapter_ids: list[str],
    target_word_count: int = 3000,
    enable_analysis: bool = False,
    _: CurrentUser = None,
    session: SessionDep = None,
    batch_repo: BatchRepoDep = None,
) -> dict:
    """
    创建批量生成任务，返回 task_id。
    客户端用 task_id 订阅 /batch/{task_id}/stream 获取进度。
    """
    # 检查是否有正在运行的任务
    active = await batch_repo.get_active(project_id)
    if active:
        raise HTTPException(
            status_code=409,
            detail=f"项目已有正在运行的批量任务 {active.id}",
        )

    chapters = []
    for cid in chapter_ids:
        from app.repositories import ChapterRepository
        repo = ChapterRepository(session)
        c = await repo.get(cid)
        if c:
            chapters.append(c)

    if not chapters:
        raise HTTPException(status_code=400, detail="未找到有效章节")

    chapters.sort(key=lambda c: c.chapter_number)

    task = BatchGenerationTask(
        project_id=project_id,
        start_chapter_number=chapters[0].chapter_number,
        chapter_count=len(chapters),
        chapter_ids=json.dumps(chapter_ids),
        target_word_count=target_word_count,
        enable_analysis=enable_analysis,
        total_chapters=len(chapters),
    )
    session.add(task)
    await session.commit()
    await session.refresh(task)

    return {"task_id": task.id, "total_chapters": len(chapters)}


@router.get("/batch/{task_id}/stream", summary="批量生成进度流（SSE）")
async def batch_generate_stream(
    task_id: str,
    _: CurrentUser,
    session: SessionDep,
    admin_repo: AdminRepoDep,
) -> StreamingResponse:
    """订阅批量生成任务的进度流。"""
    ai_service = await _build_ai_service(admin_repo)
    gen_service = ChapterGenerationService(
        session=session,
        ai_service=ai_service,
        rag_service=rag_service,
    )

    return StreamingResponse(
        gen_service.batch_generate(task_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/batch/{task_id}/cancel", summary="取消批量生成任务")
async def cancel_batch(
    task_id: str,
    _: CurrentUser,
    session: SessionDep,
    batch_repo: BatchRepoDep,
) -> dict:
    task = await batch_repo.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    task.status = "cancelled"
    session.add(task)
    await session.commit()
    return {"message": "已发送取消信号"}
