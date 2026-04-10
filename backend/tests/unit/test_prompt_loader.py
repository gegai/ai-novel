"""
Prompt 模板加载器单元测试。
"""
import tempfile
from pathlib import Path

import pytest

from app.prompts.loader import PromptLoader, TEMPLATE_META


@pytest.fixture
def tmp_loader(tmp_path: Path) -> PromptLoader:
    """使用临时目录的 PromptLoader，避免修改真实模板文件。"""
    # 创建一个测试模板文件
    (tmp_path / "chapter_generation.jinja2").write_text(
        "章节 {{ chapter_number }}：{{ chapter_title }}",
        encoding="utf-8",
    )
    return PromptLoader(prompts_dir=tmp_path)


class TestPromptLoader:
    def test_render_template(self, tmp_loader: PromptLoader):
        """模板变量正确渲染。"""
        result = tmp_loader.render(
            "chapter_generation",
            chapter_number=1,
            chapter_title="测试章节",
        )
        assert "章节 1" in result
        assert "测试章节" in result

    def test_get_content(self, tmp_loader: PromptLoader):
        """读取原始模板内容（未渲染）。"""
        content = tmp_loader.get_content("chapter_generation")
        assert "{{ chapter_number }}" in content

    def test_save_content(self, tmp_loader: PromptLoader):
        """保存新内容后读取验证。"""
        new_content = "新的模板内容 {{ chapter_number }}"
        tmp_loader.save_content("chapter_generation", new_content)

        saved = tmp_loader.get_content("chapter_generation")
        assert saved == new_content

    def test_save_unknown_key_raises(self, tmp_loader: PromptLoader):
        """保存未知 key 抛出 ValueError。"""
        with pytest.raises(ValueError, match="未知模板"):
            tmp_loader.save_content("nonexistent_key", "content")

    def test_get_nonexistent_file_returns_empty(self, tmp_loader: PromptLoader):
        """文件不存在时 list_templates 返回空内容，不抛异常。"""
        # plot_analysis.jinja2 在 tmp_path 中不存在
        templates = tmp_loader.list_templates()
        plot_tmpl = next((t for t in templates if t.key == "plot_analysis"), None)
        assert plot_tmpl is not None
        assert plot_tmpl.content == ""  # 文件不存在返回空字符串

    def test_template_meta_has_variables(self):
        """所有模板元数据都有变量定义。"""
        for key, meta in TEMPLATE_META.items():
            assert "name" in meta, f"{key} 缺少 name"
            assert "category" in meta, f"{key} 缺少 category"
