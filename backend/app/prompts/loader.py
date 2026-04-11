"""
Prompt 模板加载器。

所有 Prompt 模板存储为 .jinja2 文件，位于 app/prompts/ 目录。
前端可通过 API 读取和修改这些文件的内容。

设计原则：
- 文件即模板，Git 可追踪变更历史
- 使用 Jinja2 的 {{ variable }} 语法标注动态变量
- 提供变量说明，方便前端编辑器显示提示
"""
import json
from dataclasses import dataclass, field
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, TemplateNotFound

from app.core.config import settings


@dataclass
class TemplateVar:
    """模板变量描述，用于前端编辑器的提示信息。"""
    name: str
    description: str
    example: str = ""


@dataclass
class TemplateInfo:
    """模板的完整信息，用于前端编辑器展示。"""
    key: str           # 文件名（不含 .jinja2 后缀）
    name: str          # 显示名称
    category: str      # 分类
    content: str       # 当前文件内容（可编辑）
    variables: list[TemplateVar] = field(default_factory=list)


# ── 模板元数据（名称、分类、变量说明）────────────────────────
# key 对应 prompts/ 目录下的文件名（不含 .jinja2）

TEMPLATE_META: dict[str, dict] = {
    "world_building": {
        "name": "世界观构建",
        "category": "向导创作",
        "variables": [
            TemplateVar("title", "小说标题"),
            TemplateVar("genre", "小说类型", "玄幻"),
            TemplateVar("theme", "核心主题"),
            TemplateVar("description", "故事简介"),
        ],
    },
    "characters_batch": {
        "name": "批量生成角色",
        "category": "向导创作",
        "variables": [
            TemplateVar("title", "小说标题"),
            TemplateVar("genre", "小说类型"),
            TemplateVar("world_setting", "世界观摘要"),
            TemplateVar("character_count", "角色数量", "5"),
        ],
    },
    "outline_create": {
        "name": "生成大纲",
        "category": "向导创作",
        "variables": [
            TemplateVar("title", "小说标题"),
            TemplateVar("genre", "小说类型"),
            TemplateVar("theme", "主题"),
            TemplateVar("world_setting", "世界观"),
            TemplateVar("characters_summary", "角色简介"),
            TemplateVar("chapter_count", "目标章节数"),
        ],
    },
    "chapter_generation": {
        "name": "章节生成（1:N模式）",
        "category": "章节创作",
        "variables": [
            TemplateVar("title", "小说标题"),
            TemplateVar("genre", "类型"),
            TemplateVar("chapter_number", "章节序号"),
            TemplateVar("chapter_title", "章节标题"),
            TemplateVar("chapter_outline", "本章大纲"),
            TemplateVar("continuation_point", "衔接锚点（上章结尾）"),
            TemplateVar("chapter_characters", "本章角色信息"),
            TemplateVar("relevant_memories", "相关历史记忆"),
            TemplateVar("foreshadow_reminders", "未回收伏笔"),
            TemplateVar("target_word_count", "目标字数"),
            TemplateVar("narrative_perspective", "叙事视角"),
        ],
    },
    "chapter_generation_simple": {
        "name": "章节生成（1:1模式）",
        "category": "章节创作",
        "variables": [
            TemplateVar("title", "小说标题"),
            TemplateVar("chapter_number", "章节序号"),
            TemplateVar("chapter_title", "章节标题"),
            TemplateVar("outline_content", "本章大纲内容"),
            TemplateVar("previous_summary", "上章摘要"),
            TemplateVar("chapter_characters", "角色信息"),
            TemplateVar("target_word_count", "目标字数"),
        ],
    },
    "plot_analysis": {
        "name": "剧情分析",
        "category": "分析",
        "variables": [
            TemplateVar("chapter_number", "章节序号"),
            TemplateVar("title", "章节标题"),
            TemplateVar("content", "章节正文"),
            TemplateVar("existing_foreshadows", "已有伏笔列表"),
            TemplateVar("characters_info", "项目角色信息"),
        ],
    },
    "single_character": {
        "name": "生成单个角色",
        "category": "角色",
        "variables": [
            TemplateVar("title", "小说标题"),
            TemplateVar("genre", "类型"),
            TemplateVar("world_setting", "世界观"),
            TemplateVar("role_type", "角色类型（主角/配角/反派）"),
            TemplateVar("existing_characters", "已有角色列表"),
        ],
    },
    "career_system": {
        "name": "职业体系生成",
        "category": "世界构建",
        "variables": [
            TemplateVar("title", "小说标题"),
            TemplateVar("genre", "类型"),
            TemplateVar("world_rules", "世界规则"),
        ],
    },
    "inspiration_title": {
        "name": "灵感 - 书名生成",
        "category": "灵感",
        "variables": [
            TemplateVar("initial_idea", "初始想法"),
        ],
    },
    "inspiration_description": {
        "name": "灵感 - 简介生成",
        "category": "灵感",
        "variables": [
            TemplateVar("initial_idea", "初始想法"),
            TemplateVar("title", "已确定的书名"),
        ],
    },
    "inspiration_theme": {
        "name": "灵感 - 主题生成",
        "category": "灵感",
        "variables": [
            TemplateVar("initial_idea", "初始想法"),
            TemplateVar("title", "书名"),
            TemplateVar("description", "简介"),
        ],
    },
    "inspiration_genre": {
        "name": "灵感 - 类型生成",
        "category": "灵感",
        "variables": [
            TemplateVar("initial_idea", "初始想法"),
            TemplateVar("title", "书名"),
            TemplateVar("description", "简介"),
            TemplateVar("theme", "主题"),
        ],
    },
    "inspiration_quick_complete": {
        "name": "灵感 - 智能补全",
        "category": "灵感",
        "variables": [
            TemplateVar("existing", "用户已提供的信息（格式化文本）"),
        ],
    },
    "chapter_regeneration": {
        "name": "章节重写（系统提示词）",
        "category": "章节创作",
        "variables": [
            TemplateVar("genre", "类型"),
            TemplateVar("style_requirements", "写作风格要求"),
        ],
    },
}


class PromptLoader:
    """
    Jinja2 Prompt 模板加载器。

    提供读取、渲染、保存模板的接口。
    修改模板内容会直接写回 .jinja2 文件。
    """

    def __init__(self, prompts_dir: Path | None = None) -> None:
        self.prompts_dir = prompts_dir or settings.prompts_path
        self.prompts_dir.mkdir(parents=True, exist_ok=True)

        self._env = Environment(
            loader=FileSystemLoader(str(self.prompts_dir)),
            trim_blocks=True,       # 去掉块标签后的换行
            lstrip_blocks=True,     # 去掉块标签前的空白
            keep_trailing_newline=True,
        )

    def render(self, key: str, **kwargs: object) -> str:
        """
        渲染指定模板。

        Args:
            key: 模板 key（不含 .jinja2 后缀）
            **kwargs: 传入模板的变量

        Returns:
            渲染后的字符串

        Raises:
            TemplateNotFound: 模板文件不存在
        """
        template = self._env.get_template(f"{key}.jinja2")
        return template.render(**kwargs)

    def get_content(self, key: str) -> str:
        """读取模板文件的原始内容（未渲染）。"""
        path = self.prompts_dir / f"{key}.jinja2"
        if not path.exists():
            raise FileNotFoundError(f"模板文件不存在: {key}.jinja2")
        return path.read_text(encoding="utf-8")

    def save_content(self, key: str, content: str) -> None:
        """
        将新内容写回模板文件。
        前端编辑后调用此方法持久化。
        """
        if key not in TEMPLATE_META:
            raise ValueError(f"未知模板 key: {key}")
        path = self.prompts_dir / f"{key}.jinja2"
        path.write_text(content, encoding="utf-8")
        # 清除 Jinja2 的模板缓存，使修改立即生效
        self._env.cache.clear()  # type: ignore[attr-defined]

    def list_templates(self) -> list[TemplateInfo]:
        """返回所有已知模板的信息列表（用于前端编辑器）。"""
        result = []
        for key, meta in TEMPLATE_META.items():
            try:
                content = self.get_content(key)
            except FileNotFoundError:
                content = ""  # 文件不存在时返回空字符串

            result.append(
                TemplateInfo(
                    key=key,
                    name=meta["name"],
                    category=meta["category"],
                    content=content,
                    variables=meta.get("variables", []),
                )
            )
        return result

    def get_template_info(self, key: str) -> TemplateInfo:
        """获取单个模板的详细信息。"""
        if key not in TEMPLATE_META:
            raise ValueError(f"未知模板 key: {key}")
        meta = TEMPLATE_META[key]
        try:
            content = self.get_content(key)
        except FileNotFoundError:
            content = ""
        return TemplateInfo(
            key=key,
            name=meta["name"],
            category=meta["category"],
            content=content,
            variables=meta.get("variables", []),
        )


# 全局单例
prompt_loader = PromptLoader()
