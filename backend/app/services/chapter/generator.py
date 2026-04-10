"""
章节生成 Service。

职责：
1. 单章流式生成（SSE）
2. 章节分析（调用 AnalyzeChapterTool + 保存结果）
3. 批量顺序生成（带进度追踪）

所有 AI 调用通过 LangChainService，不直接调用 LLM SDK。
"""
import asyncio
import json
from collections.abc import AsyncGenerator
from datetime import datetime

from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import (
    BatchGenerationTask,
    Chapter,
    Foreshadow,
    PlotAnalysis,
    StoryMemory,
)
from app.prompts.loader import prompt_loader
from app.repositories import (
    BatchTaskRepository,
    ChapterRepository,
    ForeshadowRepository,
    PlotAnalysisRepository,
    ProjectRepository,
    StoryMemoryRepository,
)
from app.services.ai.langchain_service import LangChainService
from app.services.ai.skills import AnalyzeChapterTool, SearchMemoryTool
from app.services.chapter.context import build_chapter_context
from app.services.memory.rag_service import RAGService


class ChapterGenerationService:
    """
    章节生成服务。

    需要在每次请求时实例化（因为 session 是请求级别的）。
    LangChainService 和 RAGService 通过构造函数注入。
    """

    def __init__(
        self,
        session: AsyncSession,
        ai_service: LangChainService,
        rag_service: RAGService,
    ) -> None:
        self.session = session
        self.ai = ai_service
        self.rag = rag_service

        # 初始化 Repository
        self.chapter_repo = ChapterRepository(session)
        self.project_repo = ProjectRepository(session)
        self.foreshadow_repo = ForeshadowRepository(session)
        self.analysis_repo = PlotAnalysisRepository(session)
        self.memory_repo = StoryMemoryRepository(session)
        self.batch_repo = BatchTaskRepository(session)

    async def generate_stream(
        self,
        chapter_id: str,
        target_word_count: int = 3000,
        style_prompt: str | None = None,
    ) -> AsyncGenerator[str, None]:
        """
        流式生成章节内容，通过 SSE 推送给前端。

        Yields:
            SSE 格式的字符串，格式：
            - {"type":"progress","message":"...","progress":20}
            - {"type":"chunk","content":"生成的文字..."}
            - {"type":"done","word_count":3200}
            - {"type":"error","message":"..."}
        """
        try:
            # 1. 加载章节和项目
            yield _sse_progress("加载章节信息...", 5)
            chapter = await self.chapter_repo.get(chapter_id)
            if not chapter:
                yield _sse_error(f"章节 {chapter_id} 不存在")
                return

            project = await self.project_repo.get(chapter.project_id)
            if not project:
                yield _sse_error("项目不存在")
                return

            # 2. 构建 RTCO 上下文
            yield _sse_progress("构建上下文（RAG 检索中）...", 15)
            ctx = await build_chapter_context(
                chapter=chapter,
                project=project,
                session=self.session,
                rag_service=self.rag,
                target_word_count=target_word_count,
            )

            # 3. 渲染 Prompt
            yield _sse_progress("准备生成提示词...", 20)

            # 确定使用哪个模板（1:1 or 1:N）
            template_key = (
                "chapter_generation"
                if project.outline_mode == "one-to-many"
                else "chapter_generation_simple"
            )

            prompt = prompt_loader.render(
                template_key,
                title=ctx.title,
                genre=ctx.genre,
                chapter_number=ctx.chapter_number,
                chapter_title=ctx.chapter_title,
                chapter_outline=ctx.chapter_outline,
                continuation_point=ctx.continuation_point,
                previous_chapter_summary=ctx.previous_chapter_summary,
                chapter_characters=ctx.chapter_characters,
                relevant_memories=ctx.relevant_memories,
                foreshadow_reminders=ctx.foreshadow_reminders,
                target_word_count=ctx.target_word_count,
                narrative_perspective=ctx.narrative_perspective,
            )

            # 如果有写作风格，追加到 prompt
            if style_prompt:
                prompt += f"\n\n## 写作风格要求（最高优先级）\n{style_prompt}"

            # 4. 流式生成
            yield _sse_progress("AI 生成中...", 25)
            accumulated = ""

            async for chunk in self.ai.stream(prompt):
                accumulated += chunk
                yield _sse_chunk(chunk)

                # 每 200 字更新一次进度（20%~90%）
                char_count = len(accumulated)
                if char_count % 200 == 0:
                    progress = min(25 + int(char_count / target_word_count * 65), 90)
                    yield _sse_progress(f"已生成 {char_count} 字...", progress)

            # 5. 保存内容
            yield _sse_progress("保存章节内容...", 92)
            chapter.content = accumulated
            chapter.status = "generated"
            chapter.word_count = len(accumulated.replace(" ", "").replace("\n", ""))
            chapter.updated_at = datetime.utcnow()
            self.session.add(chapter)

            # 更新项目总字数
            await self._update_project_word_count(project.id)
            await self.session.commit()

            # 6. 异步触发分析（不阻塞生成流）
            yield _sse_progress("章节生成完成，后台启动分析...", 98)
            asyncio.create_task(
                self._analyze_in_background(chapter_id, chapter.project_id)
            )

            yield _sse_done(chapter.word_count)

        except Exception as e:
            yield _sse_error(str(e))

    async def _analyze_in_background(
        self, chapter_id: str, project_id: str
    ) -> None:
        """
        后台异步分析章节（不阻塞生成流）。
        分析完成后自动同步伏笔到伏笔表。
        """
        try:
            result_json = await self.analyze_chapter(chapter_id)
            result = json.loads(result_json)

            # 同步新发现的伏笔
            await self._sync_foreshadows(
                project_id=project_id,
                chapter_id=chapter_id,
                chapter_number=result.get("chapter_number", 0),
                planted=result.get("foreshadows_planted", []),
                resolved=result.get("foreshadows_resolved", []),
            )

            # 将角色事件和情节点存入 RAG
            await self._store_memories(
                project_id=project_id,
                chapter_id=chapter_id,
                chapter_number=result.get("chapter_number", 0),
                analysis=result,
            )
        except Exception:
            pass  # 后台任务失败不影响主流程

    async def analyze_chapter(self, chapter_id: str) -> str:
        """
        使用 AnalyzeChapterTool 分析章节（Function Call 结构化输出）。

        Returns:
            JSON 字符串格式的分析结果
        """
        tool = AnalyzeChapterTool(
            ai_service=self.ai,
            chapter_repo=self.chapter_repo,
            foreshadow_repo=self.foreshadow_repo,
        )
        result_json = await tool._arun(chapter_id)

        # 解析并保存到数据库
        try:
            result = json.loads(result_json)
            chapter = await self.chapter_repo.get(chapter_id)
            if chapter:
                analysis = await self.analysis_repo.get_by_chapter(chapter_id)
                if analysis is None:
                    analysis = PlotAnalysis(
                        chapter_id=chapter_id,
                        project_id=chapter.project_id,
                    )

                analysis.hooks = json.dumps(result.get("hooks", []), ensure_ascii=False)
                analysis.foreshadows_planted = json.dumps(
                    result.get("foreshadows_planted", []), ensure_ascii=False
                )
                analysis.foreshadows_resolved = json.dumps(
                    result.get("foreshadows_resolved", []), ensure_ascii=False
                )
                analysis.character_events = json.dumps(
                    result.get("character_events", []), ensure_ascii=False
                )
                analysis.contradictions = json.dumps(
                    result.get("contradictions", []), ensure_ascii=False
                )
                analysis.suggestions = json.dumps(
                    result.get("suggestions", []), ensure_ascii=False
                )
                self.session.add(analysis)
                await self.session.commit()
        except (json.JSONDecodeError, Exception):
            pass

        return result_json

    async def batch_generate(
        self,
        task_id: str,
    ) -> AsyncGenerator[str, None]:
        """
        批量顺序生成章节，推送整体进度。

        顺序生成确保每章都能用到前一章的内容作为衔接锚点。
        支持取消（检查 task.status == "cancelled"）。
        """
        task = await self.batch_repo.get(task_id)
        if not task:
            yield _sse_error(f"批量任务 {task_id} 不存在")
            return

        chapter_ids: list[str] = json.loads(task.chapter_ids)
        total = len(chapter_ids)

        # 更新任务状态为运行中
        task.status = "running"
        task.total_chapters = total
        self.session.add(task)
        await self.session.commit()

        yield _sse_progress(f"开始批量生成，共 {total} 章", 0)

        for i, chapter_id in enumerate(chapter_ids):
            # 检查是否被取消
            await self.session.refresh(task)
            if task.status == "cancelled":
                yield _sse_progress("批量生成已取消", int(i / total * 100))
                return

            chapter = await self.chapter_repo.get(chapter_id)
            if not chapter:
                failed: list = json.loads(task.failed_chapters)
                failed.append({"chapter_id": chapter_id, "error": "章节不存在"})
                task.failed_chapters = json.dumps(failed, ensure_ascii=False)
                continue

            task.current_chapter_id = chapter_id
            task.current_chapter_number = chapter.chapter_number
            self.session.add(task)
            await self.session.commit()

            yield _sse_progress(
                f"正在生成第 {chapter.chapter_number} 章《{chapter.title}》...",
                int(i / total * 100),
            )

            # 生成单章（收集所有 chunk，不流式推送单章内容）
            try:
                async for event in self.generate_stream(
                    chapter_id=chapter_id,
                    target_word_count=task.target_word_count,
                ):
                    # 批量模式下只推送 progress 事件
                    data = json.loads(event.replace("data: ", ""))
                    if data.get("type") == "error":
                        raise ValueError(data["message"])

                task.completed_chapters += 1
            except Exception as e:
                failed = json.loads(task.failed_chapters)
                failed.append({
                    "chapter_id": chapter_id,
                    "chapter_number": chapter.chapter_number,
                    "error": str(e),
                })
                task.failed_chapters = json.dumps(failed, ensure_ascii=False)

            self.session.add(task)
            await self.session.commit()

        # 完成
        task.status = "completed"
        task.updated_at = datetime.utcnow()
        self.session.add(task)
        await self.session.commit()

        yield _sse_done(task.completed_chapters)

    # ── 私有辅助方法 ──────────────────────────────────────────

    async def _update_project_word_count(self, project_id: str) -> None:
        """重新统计并更新项目总字数。"""
        from sqlalchemy import func, select
        stmt = select(func.sum(Chapter.word_count)).where(
            Chapter.project_id == project_id
        )
        result = await self.session.exec(stmt)  # type: ignore[call-overload]
        total = result.one() or 0

        project = await self.project_repo.get(project_id)
        if project:
            project.current_words = total
            self.session.add(project)

    async def _sync_foreshadows(
        self,
        project_id: str,
        chapter_id: str,
        chapter_number: int,
        planted: list[dict],
        resolved: list[dict],
    ) -> None:
        """将 AI 分析出的伏笔同步到伏笔表。"""
        # 新埋入的伏笔
        for item in planted:
            foreshadow = Foreshadow(
                project_id=project_id,
                title=item.get("title", "未命名伏笔"),
                content=item.get("content", ""),
                hint_text=item.get("hint_text"),
                status="planted",
                planted_chapter_id=chapter_id,
                planted_chapter_number=chapter_number,
                source_type="auto",
            )
            self.session.add(foreshadow)

        # 已回收的伏笔
        for item in resolved:
            # 通过标题匹配已有伏笔（简单实现，可改为 ID 匹配）
            existing = await self.foreshadow_repo.get_planted(project_id)
            for f in existing:
                if f.title == item.get("title"):
                    f.status = "resolved"
                    f.resolution_text = item.get("resolution")
                    self.session.add(f)
                    break

        await self.session.commit()

    async def _store_memories(
        self,
        project_id: str,
        chapter_id: str,
        chapter_number: int,
        analysis: dict,
    ) -> None:
        """将分析结果中的关键情节存入 RAG 记忆库。"""
        memories_to_add = []

        for event in analysis.get("character_events", []):
            memory_id = f"{chapter_id}_ce_{len(memories_to_add)}"
            content = f"{event.get('character_name', '')}: {event.get('event', '')}"
            memory = StoryMemory(
                id=memory_id,
                project_id=project_id,
                chapter_id=chapter_id,
                memory_type="character_event",
                content=content,
                chroma_doc_id=memory_id,
                chapter_number=chapter_number,
            )
            self.session.add(memory)
            memories_to_add.append({
                "id": memory_id,
                "content": content,
                "memory_type": "character_event",
                "chapter_number": chapter_number,
            })

        for hook in analysis.get("hooks", []):
            memory_id = f"{chapter_id}_hook_{len(memories_to_add)}"
            content = hook.get("description", "")
            if content:
                memory = StoryMemory(
                    id=memory_id,
                    project_id=project_id,
                    chapter_id=chapter_id,
                    memory_type="hook",
                    content=content,
                    chroma_doc_id=memory_id,
                    chapter_number=chapter_number,
                )
                self.session.add(memory)
                memories_to_add.append({
                    "id": memory_id,
                    "content": content,
                    "memory_type": "hook",
                    "chapter_number": chapter_number,
                })

        if memories_to_add:
            await self.session.commit()
            # 批量写入向量库
            from app.services.memory.rag_service import rag_service
            await rag_service.batch_add_memories(project_id, memories_to_add)


# ── SSE 消息格式化工具函数 ────────────────────────────────────

def _sse_progress(message: str, progress: int) -> str:
    return f'data: {json.dumps({"type":"progress","message":message,"progress":progress}, ensure_ascii=False)}\n\n'


def _sse_chunk(content: str) -> str:
    return f'data: {json.dumps({"type":"chunk","content":content}, ensure_ascii=False)}\n\n'


def _sse_done(value: int) -> str:
    return f'data: {json.dumps({"type":"done","value":value}, ensure_ascii=False)}\n\n'


def _sse_error(message: str) -> str:
    return f'data: {json.dumps({"type":"error","message":message}, ensure_ascii=False)}\n\n'
