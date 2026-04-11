"""
各领域的具体 Repository。

每个 Repository 继承 BaseRepository，
可以在此添加领域专属的查询方法。
"""
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import (
    AdminConfig,
    BatchGenerationTask,
    Career,
    Chapter,
    ChapterCreate,
    ChapterUpdate,
    Character,
    CharacterCreate,
    CharacterUpdate,
    Foreshadow,
    MCPPlugin,
    Outline,
    OutlineCreate,
    OutlineUpdate,
    PlotAnalysis,
    Project,
    ProjectCreate,
    ProjectUpdate,
    StoryMemory,
    WritingStyle,
)
from app.repositories.base import BaseRepository


# ── 管理员配置 ────────────────────────────────────────────────

class AdminConfigRepository:
    """AdminConfig 是单行表，不继承通用 BaseRepository。"""

    SINGLETON_ID = "singleton"

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self) -> AdminConfig | None:
        return await self.session.get(AdminConfig, self.SINGLETON_ID)

    async def upsert(self, config: AdminConfig) -> AdminConfig:
        """插入或更新单行配置。"""
        config.id = self.SINGLETON_ID
        self.session.add(config)
        await self.session.flush()
        await self.session.refresh(config)
        return config


# ── 项目 ──────────────────────────────────────────────────────

class ProjectRepository(BaseRepository[Project, ProjectCreate, ProjectUpdate]):
    model = Project

    async def list_all(self) -> list[Project]:
        """返回所有项目，按创建时间倒序。"""
        stmt = select(Project).order_by(Project.created_at.desc())  # type: ignore[attr-defined]
        result = await self.session.exec(stmt)
        return list(result.all())


# ── 大纲 ──────────────────────────────────────────────────────

class OutlineRepository(BaseRepository[Outline, OutlineCreate, OutlineUpdate]):
    model = Outline

    async def list_by_project(self, project_id: str) -> list[Outline]:
        """返回项目的所有大纲，按 order_index 排序。"""
        stmt = (
            select(Outline)
            .where(Outline.project_id == project_id)
            .order_by(Outline.order_index)  # type: ignore[attr-defined]
        )
        result = await self.session.exec(stmt)
        return list(result.all())

    async def next_order_index(self, project_id: str) -> int:
        """获取下一个排序序号（最大值 + 1）。"""
        from sqlalchemy import func, select as sa_select
        stmt = sa_select(func.max(Outline.order_index)).where(
            Outline.project_id == project_id
        )
        result = await self.session.exec(stmt)  # type: ignore[call-overload]
        max_idx = result.one()
        return (max_idx or 0) + 1


# ── 章节 ──────────────────────────────────────────────────────

class ChapterRepository(BaseRepository[Chapter, ChapterCreate, ChapterUpdate]):
    model = Chapter

    async def list_by_project(self, project_id: str) -> list[Chapter]:
        """返回项目所有章节，按章节序号排序。"""
        stmt = (
            select(Chapter)
            .where(Chapter.project_id == project_id)
            .order_by(Chapter.chapter_number)  # type: ignore[attr-defined]
        )
        result = await self.session.exec(stmt)
        return list(result.all())

    async def get_previous(self, project_id: str, chapter_number: int) -> Chapter | None:
        """获取上一章（用于生成上下文）。"""
        stmt = (
            select(Chapter)
            .where(
                Chapter.project_id == project_id,
                Chapter.chapter_number == chapter_number - 1,
            )
        )
        result = await self.session.exec(stmt)
        return result.first()

    async def get_recent(self, project_id: str, before_number: int, n: int = 10) -> list[Chapter]:
        """获取指定章节之前的最近 n 章（用于构建上下文）。"""
        stmt = (
            select(Chapter)
            .where(
                Chapter.project_id == project_id,
                Chapter.chapter_number < before_number,
            )
            .order_by(Chapter.chapter_number.desc())  # type: ignore[attr-defined]
            .limit(n)
        )
        result = await self.session.exec(stmt)
        return list(reversed(result.all()))

    async def next_chapter_number(self, project_id: str) -> int:
        """获取下一个章节序号（最大值 + 1）。"""
        from sqlalchemy import func, select as sa_select
        stmt = sa_select(func.max(Chapter.chapter_number)).where(
            Chapter.project_id == project_id
        )
        result = await self.session.exec(stmt)  # type: ignore[call-overload]
        max_num = result.one()
        return (max_num or 0) + 1

    async def update_word_count(self, chapter_id: str, content: str) -> int:
        """根据内容更新字数统计，返回字数。"""
        word_count = len(content.replace(" ", "").replace("\n", ""))
        chapter = await self.get(chapter_id)
        if chapter:
            chapter.word_count = word_count
            self.session.add(chapter)
            await self.session.flush()
        return word_count


# ── 角色 ──────────────────────────────────────────────────────

class CharacterRepository(BaseRepository[Character, CharacterCreate, CharacterUpdate]):
    model = Character

    async def list_by_project(self, project_id: str) -> list[Character]:
        stmt = (
            select(Character)
            .where(Character.project_id == project_id)
            .order_by(Character.created_at)  # type: ignore[attr-defined]
        )
        result = await self.session.exec(stmt)
        return list(result.all())


# ── 伏笔 ──────────────────────────────────────────────────────

class ForeshadowRepository(BaseRepository[Foreshadow, Foreshadow, Foreshadow]):
    model = Foreshadow

    async def list_by_project(
        self, project_id: str, status: str | None = None
    ) -> list[Foreshadow]:
        stmt = select(Foreshadow).where(Foreshadow.project_id == project_id)
        if status:
            stmt = stmt.where(Foreshadow.status == status)
        stmt = stmt.order_by(Foreshadow.created_at)  # type: ignore[attr-defined]
        result = await self.session.exec(stmt)
        return list(result.all())

    async def get_planted(self, project_id: str) -> list[Foreshadow]:
        """获取所有已埋入但未回收的伏笔，用于章节生成时提醒。"""
        return await self.list_by_project(project_id, status="planted")


# ── 故事记忆 ──────────────────────────────────────────────────

class StoryMemoryRepository(BaseRepository[StoryMemory, StoryMemory, StoryMemory]):
    model = StoryMemory

    async def list_by_project(self, project_id: str, limit: int = 200) -> list[StoryMemory]:
        stmt = (
            select(StoryMemory)
            .where(StoryMemory.project_id == project_id)
            .order_by(StoryMemory.created_at.desc())  # type: ignore[attr-defined]
            .limit(limit)
        )
        result = await self.session.exec(stmt)
        return list(result.all())

    async def delete_by_chapter(self, chapter_id: str) -> None:
        """删除章节关联的所有记忆（章节删除时调用）。"""
        stmt = select(StoryMemory).where(StoryMemory.chapter_id == chapter_id)
        result = await self.session.exec(stmt)
        for memory in result.all():
            await self.session.delete(memory)
        await self.session.flush()


# ── 章节分析 ──────────────────────────────────────────────────

class PlotAnalysisRepository(BaseRepository[PlotAnalysis, PlotAnalysis, PlotAnalysis]):
    model = PlotAnalysis

    async def get_by_chapter(self, chapter_id: str) -> PlotAnalysis | None:
        stmt = select(PlotAnalysis).where(PlotAnalysis.chapter_id == chapter_id)
        result = await self.session.exec(stmt)
        return result.first()


# ── 职业体系 ──────────────────────────────────────────────────

class CareerRepository(BaseRepository[Career, Career, Career]):
    model = Career

    async def list_by_project(self, project_id: str) -> list[Career]:
        stmt = (
            select(Career)
            .where(Career.project_id == project_id)
            .order_by(Career.created_at)  # type: ignore[attr-defined]
        )
        result = await self.session.exec(stmt)
        return list(result.all())


# ── 写作风格 ──────────────────────────────────────────────────

class WritingStyleRepository(BaseRepository[WritingStyle, WritingStyle, WritingStyle]):
    model = WritingStyle

    async def list_all(self) -> list[WritingStyle]:
        stmt = select(WritingStyle).order_by(WritingStyle.order_index)  # type: ignore[attr-defined]
        result = await self.session.exec(stmt)
        return list(result.all())


# ── MCP 插件 ──────────────────────────────────────────────────

class MCPPluginRepository(BaseRepository[MCPPlugin, MCPPlugin, MCPPlugin]):
    model = MCPPlugin

    async def list_enabled(self) -> list[MCPPlugin]:
        stmt = select(MCPPlugin).where(MCPPlugin.enabled == True)  # noqa: E712
        result = await self.session.exec(stmt)
        return list(result.all())


# ── 批量生成任务 ──────────────────────────────────────────────

class BatchTaskRepository(
    BaseRepository[BatchGenerationTask, BatchGenerationTask, BatchGenerationTask]
):
    model = BatchGenerationTask

    async def get_active(self, project_id: str) -> BatchGenerationTask | None:
        """获取项目当前运行中的批量任务。"""
        stmt = (
            select(BatchGenerationTask)
            .where(
                BatchGenerationTask.project_id == project_id,
                BatchGenerationTask.status == "running",
            )
        )
        result = await self.session.exec(stmt)
        return result.first()
