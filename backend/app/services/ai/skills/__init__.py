"""
LangChain Tools（细粒度 Skill）。

每个 Tool 封装一个具体的 AI 能力，可以被 Agent 自动调用。

Tool 设计原则：
1. 单一职责：每个 Tool 只做一件事
2. 描述清晰：description 决定 Agent 何时选择使用这个工具
3. 异步优先：使用 _arun 实现异步版本
4. 类型安全：使用 Pydantic 定义输入参数

使用示例：
    tools = [GenerateOutlineTool(ai_service), SearchMemoryTool(memory_service)]
    result = await ai.run_with_tools(prompt="帮我生成第3章大纲", tools=tools)
"""
from typing import Any, Type

from langchain_core.tools import BaseTool
from pydantic import BaseModel, Field


# ─────────────────────────────────────────────────────────────
# GenerateOutlineTool：生成/续写小说大纲
# ─────────────────────────────────────────────────────────────

class GenerateOutlineInput(BaseModel):
    project_id: str = Field(description="项目 ID")
    style: str = Field(default="balanced", description="展开风格: balanced / climax / detail")
    target_count: int = Field(default=20, description="目标大纲条数")


class GenerateOutlineTool(BaseTool):
    """
    生成小说大纲的 Tool。

    Agent 会在以下情况调用这个工具：
    - 用户请求生成或续写大纲
    - 向导创作的大纲步骤
    """
    name: str = "generate_outline"
    description: str = (
        "根据小说项目信息生成或续写故事大纲。"
        "输入项目ID和目标大纲条数，返回生成的大纲列表。"
    )
    args_schema: Type[BaseModel] = GenerateOutlineInput

    # 注入依赖（在初始化时传入，而非 LangChain 的内置机制）
    _ai_service: Any
    _outline_repo: Any
    _project_repo: Any

    def __init__(self, ai_service: Any, outline_repo: Any, project_repo: Any) -> None:
        super().__init__()
        # 使用 object.__setattr__ 绕过 Pydantic 的只读限制
        object.__setattr__(self, "_ai_service", ai_service)
        object.__setattr__(self, "_outline_repo", outline_repo)
        object.__setattr__(self, "_project_repo", project_repo)

    def _run(self, project_id: str, style: str = "balanced", target_count: int = 20) -> str:
        """同步版本（不使用，由 _arun 替代）。"""
        raise NotImplementedError("请使用异步版本")

    async def _arun(
        self, project_id: str, style: str = "balanced", target_count: int = 20
    ) -> str:
        """
        异步执行：读取项目信息，调用 AI 生成大纲。
        返回格式化的大纲文本，Agent 可继续处理。
        """
        # 延迟 import 避免循环依赖
        from app.services.chapter.context import build_project_summary

        project = await self._project_repo.get(project_id)
        if not project:
            return f"错误：项目 {project_id} 不存在"

        existing = await self._outline_repo.list_by_project(project_id)
        existing_text = "\n".join(
            f"{i+1}. {o.title}: {o.content or ''}" for i, o in enumerate(existing)
        ) or "（暂无大纲）"

        from app.prompts.loader import prompt_loader
        prompt = prompt_loader.render(
            "outline_create",
            title=project.title,
            genre=project.genre or "通用",
            theme=project.theme or "",
            world_setting=build_project_summary(project),
            characters_summary="",  # TODO: 可进一步注入角色摘要
            chapter_count=target_count,
            existing_outlines=existing_text,
        )

        result = await self._ai_service.generate(prompt)
        return result


# ─────────────────────────────────────────────────────────────
# AnalyzeChapterTool：分析章节剧情
# ─────────────────────────────────────────────────────────────

class AnalyzeChapterInput(BaseModel):
    chapter_id: str = Field(description="章节 ID")


class AnalyzeChapterTool(BaseTool):
    """
    分析章节剧情的 Tool（使用 Function Call 结构化输出）。

    分析内容包括：
    - 钩子/悬念
    - 新埋的伏笔
    - 回收的已有伏笔
    - 角色重要事件
    - 与已有设定的矛盾
    - 改进建议
    """
    name: str = "analyze_chapter"
    description: str = (
        "分析指定章节的剧情内容，识别钩子、伏笔、角色事件和设定矛盾。"
        "输入章节ID，返回结构化的分析结果。"
    )
    args_schema: Type[BaseModel] = AnalyzeChapterInput

    _ai_service: Any
    _chapter_repo: Any
    _foreshadow_repo: Any

    def __init__(
        self, ai_service: Any, chapter_repo: Any, foreshadow_repo: Any
    ) -> None:
        super().__init__()
        object.__setattr__(self, "_ai_service", ai_service)
        object.__setattr__(self, "_chapter_repo", chapter_repo)
        object.__setattr__(self, "_foreshadow_repo", foreshadow_repo)

    def _run(self, chapter_id: str) -> str:
        raise NotImplementedError("请使用异步版本")

    async def _arun(self, chapter_id: str) -> str:
        """分析章节，使用结构化输出（Function Call）解析 AI 返回。"""
        from pydantic import BaseModel as PydanticBase

        chapter = await self._chapter_repo.get(chapter_id)
        if not chapter:
            return f"错误：章节 {chapter_id} 不存在"

        if not chapter.content:
            return "错误：章节内容为空，无法分析"

        # 获取已有伏笔列表（用于匹配回收）
        planted = await self._foreshadow_repo.get_planted(chapter.project_id)
        foreshadow_text = "\n".join(
            f"- [{f.id[:8]}] {f.title}: {f.content[:100]}" for f in planted
        ) or "（暂无未回收伏笔）"

        from app.prompts.loader import prompt_loader
        prompt = prompt_loader.render(
            "plot_analysis",
            chapter_number=chapter.chapter_number,
            title=chapter.title,
            content=chapter.content[:8000],  # 截取前8000字避免超 token
            word_count=chapter.word_count,
            existing_foreshadows=foreshadow_text,
            characters_info="",
        )

        # 定义结构化输出 Schema
        class ChapterAnalysisSchema(PydanticBase):
            hooks: list[dict] = []
            foreshadows_planted: list[dict] = []
            foreshadows_resolved: list[dict] = []
            character_events: list[dict] = []
            contradictions: list[dict] = []
            suggestions: list[dict] = []

        try:
            result = await self._ai_service.generate_structured(
                prompt, ChapterAnalysisSchema
            )
            import json
            return json.dumps(result.model_dump(), ensure_ascii=False, indent=2)
        except Exception as e:
            return f"分析失败：{e}"


# ─────────────────────────────────────────────────────────────
# SearchMemoryTool：语义检索故事记忆（RAG）
# ─────────────────────────────────────────────────────────────

class SearchMemoryInput(BaseModel):
    query: str = Field(description="检索查询文本，描述你想找到的故事片段")
    project_id: str = Field(description="项目 ID")
    top_k: int = Field(default=5, description="返回最相关的记忆条数")


class SearchMemoryTool(BaseTool):
    """
    语义检索故事记忆的 Tool（RAG）。

    使用向量相似度在 ChromaDB 中检索最相关的历史故事片段，
    注入到章节生成的上下文中，确保情节一致性。
    """
    name: str = "search_memory"
    description: str = (
        "在故事历史记忆中进行语义搜索，找到与查询内容最相关的情节片段。"
        "用于章节生成前构建上下文，确保情节连贯。"
        "输入查询文本和项目ID，返回最相关的历史记忆列表。"
    )
    args_schema: Type[BaseModel] = SearchMemoryInput

    _memory_service: Any

    def __init__(self, memory_service: Any) -> None:
        super().__init__()
        object.__setattr__(self, "_memory_service", memory_service)

    def _run(self, query: str, project_id: str, top_k: int = 5) -> str:
        raise NotImplementedError("请使用异步版本")

    async def _arun(self, query: str, project_id: str, top_k: int = 5) -> str:
        """
        调用 RAG Service 进行向量检索，返回格式化的记忆文本。
        相关度低于 0.6 的结果会被过滤。
        """
        memories = await self._memory_service.search(
            query=query,
            project_id=project_id,
            top_k=top_k,
            min_score=0.6,
        )

        if not memories:
            return "未找到相关历史记忆"

        lines = []
        for i, mem in enumerate(memories, 1):
            lines.append(
                f"{i}. [{mem.memory_type}] {mem.title or ''}\n"
                f"   {mem.content}\n"
                f"   （第{mem.chapter_number}章，相关度: {mem.score:.2f}）"
            )
        return "\n".join(lines)


# ─────────────────────────────────────────────────────────────
# GetCharactersTool：获取项目角色信息
# ─────────────────────────────────────────────────────────────

class GetCharactersInput(BaseModel):
    project_id: str = Field(description="项目 ID")
    chapter_character_names: list[str] = Field(
        default=[],
        description="本章涉及的角色名称列表，为空则返回所有角色"
    )


class GetCharactersTool(BaseTool):
    """
    获取角色详细信息的 Tool。

    章节生成时用于构建 P1 层上下文（角色档案）。
    """
    name: str = "get_characters"
    description: str = (
        "获取项目中的角色详细信息，包括性格、背景、外貌和人际关系。"
        "可指定本章涉及的角色名称列表，精确获取相关角色信息。"
    )
    args_schema: Type[BaseModel] = GetCharactersInput

    _character_repo: Any

    def __init__(self, character_repo: Any) -> None:
        super().__init__()
        object.__setattr__(self, "_character_repo", character_repo)

    def _run(self, project_id: str, chapter_character_names: list[str] = []) -> str:
        raise NotImplementedError("请使用异步版本")

    async def _arun(
        self, project_id: str, chapter_character_names: list[str] = []
    ) -> str:
        """返回格式化的角色信息文本，用于注入章节生成 Prompt。"""
        characters = await self._character_repo.list_by_project(project_id)

        # 如果指定了角色名，只返回这些角色
        if chapter_character_names:
            characters = [
                c for c in characters
                if c.name in chapter_character_names
            ]

        if not characters:
            return "（暂无角色信息）"

        lines = []
        for c in characters:
            role_map = {
                "protagonist": "主角",
                "supporting": "配角",
                "antagonist": "反派",
            }
            role = role_map.get(c.role_type or "", c.role_type or "未知")
            lines.append(
                f"### {c.name}（{role}）\n"
                f"- 年龄/性别：{c.age or '未知'} / {c.gender or '未知'}\n"
                f"- 性格：{c.personality or '未设定'}\n"
                f"- 背景：{c.background or '未设定'}\n"
                f"- 外貌：{c.appearance or '未设定'}"
            )
        return "\n\n".join(lines)
