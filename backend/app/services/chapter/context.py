"""
章节生成上下文构建器（RTCO 框架）。

RTCO = Retrieval + Template + Context + Output
将章节生成所需的上下文分三个优先级层注入 Prompt：
- P0 核心：大纲、衔接锚点、字数要求（必须）
- P1 重要：角色信息、职业、情感基调（几乎必须）
- P2 参考：RAG 记忆检索、伏笔提醒（按 token 预算选择性注入）
"""
from dataclasses import dataclass, field

from sqlmodel.ext.asyncio.session import AsyncSession

from app.models import Chapter, Foreshadow, Project
from app.repositories import (
    CharacterRepository,
    ChapterRepository,
    ForeshadowRepository,
)
from app.services.memory.rag_service import RAGService


@dataclass
class ChapterContext:
    """
    章节生成上下文数据类。
    所有字段都是字符串，最终渲染到 Jinja2 模板中。
    """
    # P0 核心
    chapter_outline: str = ""
    continuation_point: str | None = None    # 上章最后约 500 字
    previous_chapter_summary: str | None = None
    target_word_count: int = 3000
    min_word_count: int = 2500
    narrative_perspective: str = "第三人称"

    # 章节基本信息
    chapter_number: int = 1
    chapter_title: str = ""

    # 项目基本信息
    title: str = ""
    genre: str = ""
    theme: str = ""

    # P1 重要
    chapter_characters: str = ""
    emotional_tone: str = ""

    # P2 参考
    relevant_memories: str | None = None     # RAG 检索结果
    foreshadow_reminders: str | None = None  # 未回收伏笔提醒


def build_project_summary(project: Project) -> str:
    """
    构建项目世界观摘要（用于角色/大纲生成的简短引用）。
    """
    parts = []
    if project.world_time_period:
        parts.append(f"时代背景：{project.world_time_period}")
    if project.world_location:
        parts.append(f"地理背景：{project.world_location}")
    if project.world_rules:
        parts.append(f"世界规则：{project.world_rules}")
    return "\n".join(parts) or "（暂无世界观设定）"


def _format_foreshadows(foreshadows: list[Foreshadow]) -> str:
    """将伏笔列表格式化为 Prompt 可读文本。"""
    if not foreshadows:
        return ""
    lines = ["以下伏笔尚未回收，请在适当时机推进或维持："]
    for f in foreshadows[:10]:  # 最多取 10 个，避免上下文过长
        lines.append(f"- 【{f.title}】{f.content[:100]}")
    return "\n".join(lines)


async def build_chapter_context(
    chapter: Chapter,
    project: Project,
    session: AsyncSession,
    rag_service: RAGService,
    target_word_count: int = 3000,
) -> ChapterContext:
    """
    构建章节生成所需的完整上下文。

    Args:
        chapter: 当前要生成的章节
        project: 所属项目
        session: 数据库 session
        rag_service: RAG 向量检索服务
        target_word_count: 目标字数

    Returns:
        ChapterContext 数据类，传入章节生成 Service
    """
    chapter_repo = ChapterRepository(session)
    character_repo = CharacterRepository(session)
    foreshadow_repo = ForeshadowRepository(session)

    ctx = ChapterContext(
        chapter_number=chapter.chapter_number,
        chapter_title=chapter.title,
        title=project.title,
        genre=project.genre or "通用",
        theme=project.theme or "",
        target_word_count=target_word_count,
        min_word_count=int(target_word_count * 0.85),
        narrative_perspective=_map_perspective(project.narrative_perspective),
    )

    # ── P0：获取本章大纲 ──────────────────────────────────────
    if chapter.expansion_plan:
        import json
        try:
            plan = json.loads(chapter.expansion_plan)
            ctx.chapter_outline = _format_expansion_plan(plan)
        except (json.JSONDecodeError, KeyError):
            ctx.chapter_outline = chapter.expansion_plan
    elif chapter.outline_id:
        from app.repositories import OutlineRepository
        outline_repo = OutlineRepository(session)
        outline = await outline_repo.get(chapter.outline_id)
        if outline:
            ctx.chapter_outline = outline.content or outline.title

    # ── P0：获取衔接锚点（上一章最后 500 字）────────────────
    prev = await chapter_repo.get_previous(project.id, chapter.chapter_number)
    if prev and prev.content:
        # 取最后 500 字作为衔接锚点
        ctx.continuation_point = prev.content[-500:]
        ctx.previous_chapter_summary = prev.summary

    # ── P1：获取角色信息 ─────────────────────────────────────
    characters = await character_repo.list_by_project(project.id)
    if characters:
        ctx.chapter_characters = _format_characters(characters)

    # ── P2：RAG 检索相关记忆 ─────────────────────────────────
    # 用本章大纲作为检索 query，找最相关的历史情节
    if ctx.chapter_outline:
        memories = await rag_service.search(
            query=ctx.chapter_outline,
            project_id=project.id,
            top_k=5,
            min_score=0.6,
        )
        if memories:
            lines = []
            for m in memories:
                lines.append(
                    f"- [{m.memory_type}] {m.title or ''}: {m.content[:150]}"
                    f"（第{m.chapter_number}章，相关度{m.score:.2f}）"
                )
            ctx.relevant_memories = "\n".join(lines)

    # ── P2：未回收伏笔提醒 ───────────────────────────────────
    planted = await foreshadow_repo.get_planted(project.id)
    if planted:
        ctx.foreshadow_reminders = _format_foreshadows(planted)

    return ctx


# ── 内部工具函数 ──────────────────────────────────────────────

def _map_perspective(raw: str | None) -> str:
    """将数据库中存储的英文视角标识转为中文描述。"""
    mapping = {
        "first_person": "第一人称（我）",
        "third_person": "第三人称限知视角",
        "omniscient": "第三人称全知视角",
    }
    return mapping.get(raw or "third_person", "第三人称限知视角")


def _format_expansion_plan(plan: dict) -> str:
    """
    将大纲展开计划（expansion_plan JSON）格式化为 Prompt 文本。
    expansion_plan 格式：{key_events, character_focus, emotional_tone, ...}
    """
    parts = []
    if plan.get("key_events"):
        parts.append("关键事件：")
        for e in plan["key_events"]:
            parts.append(f"  - {e}")
    if plan.get("character_focus"):
        parts.append(f"聚焦角色：{plan['character_focus']}")
    if plan.get("emotional_tone"):
        parts.append(f"情感基调：{plan['emotional_tone']}")
    if plan.get("scene_description"):
        parts.append(f"场景设定：{plan['scene_description']}")
    return "\n".join(parts)


def _format_characters(characters: list) -> str:
    """将角色列表格式化为 Prompt 可读的角色档案文本。"""
    role_map = {
        "protagonist": "主角",
        "supporting": "配角",
        "antagonist": "反派",
    }
    lines = []
    for c in characters:
        role = role_map.get(c.role_type or "", "配角")
        line = f"### {c.name}（{role}）"
        if c.personality:
            line += f"\n性格：{c.personality[:100]}"
        if c.background:
            line += f"\n背景：{c.background[:100]}"
        lines.append(line)
    return "\n\n".join(lines)
