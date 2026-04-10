"""
数据模型（SQLModel）。

SQLModel 让 ORM 模型和 Pydantic Schema 合一：
- 带 table=True 的类 → 数据库表
- 不带 table=True 的类 → 只用作 API 请求/响应的 Schema

命名约定：
- XxxBase   : 共享字段（不建表）
- Xxx       : 数据库表（table=True）
- XxxCreate : 创建请求体
- XxxUpdate : 更新请求体（所有字段可选）
- XxxRead   : API 响应体
"""
from datetime import datetime
from typing import Optional
import uuid

from sqlmodel import Field, SQLModel


# ─────────────────────────────────────────────────────────────
# 辅助函数
# ─────────────────────────────────────────────────────────────

def _uuid() -> str:
    return str(uuid.uuid4())

def _now() -> datetime:
    return datetime.utcnow()


# ─────────────────────────────────────────────────────────────
# 管理员配置（单行表，存凭据和 AI 设置）
# ─────────────────────────────────────────────────────────────

class AdminConfig(SQLModel, table=True):
    """
    管理员配置表，全局只有一行。
    id 固定为 "singleton"，方便 upsert。
    """
    __tablename__ = "admin_config"

    id: str = Field(default="singleton", primary_key=True)

    # 管理员登录凭据
    username: str = Field(index=True)
    hashed_password: str

    # AI 提供商配置（可在前端设置页修改）
    ai_provider: str = Field(default="openai")
    ai_model: str = Field(default="gpt-4o-mini")
    ai_api_key: str = Field(default="")
    ai_base_url: str = Field(default="")
    temperature: float = Field(default=0.7)
    max_tokens: int = Field(default=4096)

    # 全局系统提示词（每次 AI 调用都会注入）
    system_prompt: Optional[str] = Field(default=None)

    updated_at: datetime = Field(default_factory=_now)


# ─────────────────────────────────────────────────────────────
# 项目（小说）
# ─────────────────────────────────────────────────────────────

class ProjectBase(SQLModel):
    title: str = Field(max_length=200)
    description: Optional[str] = None
    theme: Optional[str] = None
    genre: Optional[str] = Field(default=None, max_length=50)
    target_words: int = Field(default=0)
    # 叙事视角：first_person / third_person / omniscient
    narrative_perspective: str = Field(default="third_person", max_length=50)
    # 大纲模式：one-to-one（传统）/ one-to-many（细化）
    outline_mode: str = Field(default="one-to-many", max_length=20)


class Project(ProjectBase, table=True):
    __tablename__ = "projects"

    id: str = Field(default_factory=_uuid, primary_key=True)
    current_words: int = Field(default=0)
    status: str = Field(default="planning", max_length=20)

    # 向导进度
    wizard_status: str = Field(default="incomplete", max_length=20)
    wizard_step: int = Field(default=0)

    # 世界构建字段
    world_time_period: Optional[str] = None
    world_location: Optional[str] = None
    world_atmosphere: Optional[str] = None
    world_rules: Optional[str] = None

    chapter_count: Optional[int] = None
    character_count: int = Field(default=5)

    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


class ProjectCreate(ProjectBase):
    pass


class ProjectUpdate(SQLModel):
    title: Optional[str] = None
    description: Optional[str] = None
    theme: Optional[str] = None
    genre: Optional[str] = None
    target_words: Optional[int] = None
    narrative_perspective: Optional[str] = None
    outline_mode: Optional[str] = None
    world_time_period: Optional[str] = None
    world_location: Optional[str] = None
    world_atmosphere: Optional[str] = None
    world_rules: Optional[str] = None
    status: Optional[str] = None


class ProjectRead(ProjectBase):
    id: str
    current_words: int
    status: str
    wizard_status: str
    wizard_step: int
    world_time_period: Optional[str] = None
    world_location: Optional[str] = None
    world_atmosphere: Optional[str] = None
    world_rules: Optional[str] = None
    chapter_count: Optional[int] = None
    character_count: int
    created_at: datetime
    updated_at: datetime


# ─────────────────────────────────────────────────────────────
# 大纲
# ─────────────────────────────────────────────────────────────

class OutlineBase(SQLModel):
    title: str = Field(max_length=200)
    content: Optional[str] = None
    # JSON 格式的结构化大纲数据
    structure: Optional[str] = None
    order_index: int = Field(default=0)


class Outline(OutlineBase, table=True):
    __tablename__ = "outlines"

    id: str = Field(default_factory=_uuid, primary_key=True)
    project_id: str = Field(foreign_key="projects.id", index=True)

    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


class OutlineCreate(OutlineBase):
    project_id: str


class OutlineUpdate(SQLModel):
    title: Optional[str] = None
    content: Optional[str] = None
    structure: Optional[str] = None
    order_index: Optional[int] = None


class OutlineRead(OutlineBase):
    id: str
    project_id: str
    created_at: datetime
    updated_at: datetime


# ─────────────────────────────────────────────────────────────
# 章节
# ─────────────────────────────────────────────────────────────

class ChapterBase(SQLModel):
    title: str = Field(max_length=200)
    chapter_number: int


class Chapter(ChapterBase, table=True):
    __tablename__ = "chapters"

    id: str = Field(default_factory=_uuid, primary_key=True)
    project_id: str = Field(foreign_key="projects.id", index=True)

    content: Optional[str] = None
    summary: Optional[str] = None
    word_count: int = Field(default=0)
    # draft / generated / published
    status: str = Field(default="draft", max_length=20)

    # 关联大纲（one-to-many 模式）
    outline_id: Optional[str] = Field(default=None, foreign_key="outlines.id")
    sub_index: int = Field(default=1)

    # 展开规划（JSON），包含 key_events / character_focus / emotional_tone
    expansion_plan: Optional[str] = None

    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


class ChapterCreate(ChapterBase):
    project_id: str
    outline_id: Optional[str] = None


class ChapterUpdate(SQLModel):
    title: Optional[str] = None
    content: Optional[str] = None
    summary: Optional[str] = None
    status: Optional[str] = None
    expansion_plan: Optional[str] = None


class ChapterRead(ChapterBase):
    id: str
    project_id: str
    content: Optional[str] = None
    summary: Optional[str] = None
    word_count: int
    status: str
    outline_id: Optional[str] = None
    sub_index: int
    expansion_plan: Optional[str] = None
    created_at: datetime
    updated_at: datetime


# ─────────────────────────────────────────────────────────────
# 角色
# ─────────────────────────────────────────────────────────────

class CharacterBase(SQLModel):
    name: str = Field(max_length=100)
    age: Optional[str] = Field(default=None, max_length=50)
    gender: Optional[str] = Field(default=None, max_length=50)
    # protagonist / supporting / antagonist
    role_type: Optional[str] = Field(default=None, max_length=50)
    personality: Optional[str] = None
    background: Optional[str] = None
    appearance: Optional[str] = None
    # 是否为组织（复用角色表存组织信息）
    is_organization: bool = Field(default=False)


class Character(CharacterBase, table=True):
    __tablename__ = "characters"

    id: str = Field(default_factory=_uuid, primary_key=True)
    project_id: str = Field(foreign_key="projects.id", index=True)

    # 心理状态追踪（JSON），记录角色在各章节的情感变化
    psychological_state: Optional[str] = None
    # 角色关系（JSON）
    relationships: Optional[str] = None

    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


class CharacterCreate(CharacterBase):
    project_id: str


class CharacterUpdate(SQLModel):
    name: Optional[str] = None
    age: Optional[str] = None
    gender: Optional[str] = None
    role_type: Optional[str] = None
    personality: Optional[str] = None
    background: Optional[str] = None
    appearance: Optional[str] = None
    psychological_state: Optional[str] = None
    relationships: Optional[str] = None


class CharacterRead(CharacterBase):
    id: str
    project_id: str
    psychological_state: Optional[str] = None
    relationships: Optional[str] = None
    created_at: datetime
    updated_at: datetime


# ─────────────────────────────────────────────────────────────
# 职业体系
# ─────────────────────────────────────────────────────────────

class Career(SQLModel, table=True):
    __tablename__ = "careers"

    id: str = Field(default_factory=_uuid, primary_key=True)
    project_id: str = Field(foreign_key="projects.id", index=True)

    name: str = Field(max_length=100)
    # main（主职业）/ sub（副职业）
    career_type: str = Field(default="main", max_length=20)
    description: Optional[str] = None
    category: Optional[str] = Field(default=None, max_length=50)

    # 阶段列表（JSON），格式：[{"level": 1, "name": "练气", "description": "..."}]
    stages: str = Field(default="[]")
    max_stage: int = Field(default=10)

    requirements: Optional[str] = None
    special_abilities: Optional[str] = None

    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


# 角色-职业关联表（多对多）
class CharacterCareer(SQLModel, table=True):
    __tablename__ = "character_careers"

    id: str = Field(default_factory=_uuid, primary_key=True)
    character_id: str = Field(foreign_key="characters.id", index=True)
    career_id: str = Field(foreign_key="careers.id", index=True)
    current_stage: int = Field(default=1)
    notes: Optional[str] = None


# ─────────────────────────────────────────────────────────────
# 角色关系
# ─────────────────────────────────────────────────────────────

class CharacterRelationship(SQLModel, table=True):
    __tablename__ = "character_relationships"

    id: str = Field(default_factory=_uuid, primary_key=True)
    project_id: str = Field(foreign_key="projects.id", index=True)

    source_id: str = Field(foreign_key="characters.id")
    target_id: str = Field(foreign_key="characters.id")

    relationship_type: str = Field(max_length=50)     # 朋友 / 敌人 / 师徒...
    relationship_desc: Optional[str] = None
    # high / medium / low
    intimacy: str = Field(default="medium", max_length=20)
    is_bidirectional: bool = Field(default=True)

    created_at: datetime = Field(default_factory=_now)


# ─────────────────────────────────────────────────────────────
# 伏笔
# ─────────────────────────────────────────────────────────────

class Foreshadow(SQLModel, table=True):
    __tablename__ = "foreshadows"

    id: str = Field(default_factory=_uuid, primary_key=True)
    project_id: str = Field(foreign_key="projects.id", index=True)

    title: str = Field(max_length=200)
    content: str                                    # 伏笔详细描述
    hint_text: Optional[str] = None                 # 原文暗示摘录

    # planted（已埋）/ planned（计划回收）/ resolved（已回收）
    status: str = Field(default="planted", max_length=20)
    resolution_text: Optional[str] = None           # 回收时的揭示文本

    # 埋入章节
    planted_chapter_id: Optional[str] = Field(default=None, foreign_key="chapters.id")
    planted_chapter_number: Optional[int] = None

    # 计划回收章节
    planned_resolution_chapter: Optional[int] = None

    is_long_term: bool = Field(default=False)
    # auto（分析自动同步）/ manual（用户手动添加）
    source_type: str = Field(default="auto", max_length=20)

    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


# ─────────────────────────────────────────────────────────────
# 故事记忆（RAG 向量检索的元数据，向量存 ChromaDB）
# ─────────────────────────────────────────────────────────────

class StoryMemory(SQLModel, table=True):
    __tablename__ = "story_memories"

    id: str = Field(default_factory=_uuid, primary_key=True)
    project_id: str = Field(foreign_key="projects.id", index=True)
    chapter_id: Optional[str] = Field(default=None, foreign_key="chapters.id")

    # plot_point / character_event / world_detail / foreshadow / hook
    memory_type: str = Field(max_length=50, index=True)

    title: Optional[str] = Field(default=None, max_length=200)
    content: str                                    # 记忆摘要（100-500字）

    # ChromaDB 中对应文档的 ID（用于更新/删除向量）
    chroma_doc_id: Optional[str] = Field(default=None, max_length=100)

    chapter_number: Optional[int] = None
    importance: int = Field(default=5)              # 1-10 重要性评分

    created_at: datetime = Field(default_factory=_now)


# ─────────────────────────────────────────────────────────────
# 章节分析结果
# ─────────────────────────────────────────────────────────────

class PlotAnalysis(SQLModel, table=True):
    __tablename__ = "plot_analyses"

    id: str = Field(default_factory=_uuid, primary_key=True)
    chapter_id: str = Field(foreign_key="chapters.id", index=True, unique=True)
    project_id: str = Field(foreign_key="projects.id", index=True)

    # 以下均为 JSON 字符串
    hooks: Optional[str] = None                     # 钩子/悬念列表
    foreshadows_planted: Optional[str] = None       # 本章新埋的伏笔
    foreshadows_resolved: Optional[str] = None      # 本章回收的伏笔
    character_events: Optional[str] = None          # 角色重要事件
    contradictions: Optional[str] = None            # 与已有设定的矛盾
    suggestions: Optional[str] = None              # 改进建议

    created_at: datetime = Field(default_factory=_now)


# ─────────────────────────────────────────────────────────────
# 写作风格
# ─────────────────────────────────────────────────────────────

class WritingStyle(SQLModel, table=True):
    __tablename__ = "writing_styles"

    id: int = Field(default=None, primary_key=True)
    name: str = Field(max_length=100)
    # preset（系统预设）/ custom（用户自定义）
    style_type: str = Field(default="custom", max_length=20)
    description: Optional[str] = None
    # 注入到章节生成 Prompt 的风格指令
    prompt_content: str
    order_index: int = Field(default=0)

    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


# ─────────────────────────────────────────────────────────────
# MCP 插件配置
# ─────────────────────────────────────────────────────────────

class MCPPlugin(SQLModel, table=True):
    __tablename__ = "mcp_plugins"

    id: str = Field(default_factory=_uuid, primary_key=True)
    plugin_name: str = Field(max_length=100, index=True)
    display_name: str = Field(max_length=200)
    description: Optional[str] = None

    # http / stdio
    plugin_type: str = Field(default="http", max_length=20)
    server_url: Optional[str] = Field(default=None, max_length=500)
    command: Optional[str] = Field(default=None, max_length=500)

    # JSON 字符串
    args: Optional[str] = None
    env: Optional[str] = None
    headers: Optional[str] = None

    enabled: bool = Field(default=True)

    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


# ─────────────────────────────────────────────────────────────
# 批量生成任务
# ─────────────────────────────────────────────────────────────

class BatchGenerationTask(SQLModel, table=True):
    __tablename__ = "batch_generation_tasks"

    id: str = Field(default_factory=_uuid, primary_key=True)
    project_id: str = Field(foreign_key="projects.id", index=True)

    start_chapter_number: int
    chapter_count: int
    # JSON 列表，待生成的 chapter_id 列表
    chapter_ids: str

    style_id: Optional[int] = None
    target_word_count: int = Field(default=3000)
    enable_analysis: bool = Field(default=False)

    # pending / running / completed / failed / cancelled
    status: str = Field(default="pending", max_length=20)
    total_chapters: int = Field(default=0)
    completed_chapters: int = Field(default=0)
    # JSON，记录失败章节信息
    failed_chapters: str = Field(default="[]")

    current_chapter_id: Optional[str] = None
    current_chapter_number: Optional[int] = None

    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)
