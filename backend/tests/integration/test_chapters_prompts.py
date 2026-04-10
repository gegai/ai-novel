"""
章节和 Prompt API 集成测试。
"""
import pytest
from httpx import AsyncClient


class TestChapters:
    async def test_create_chapter(
        self,
        auth_client: AsyncClient,
        sample_project_data: dict,
    ):
        """创建项目后可创建章节。"""
        # 先创建项目
        proj = await auth_client.post("/api/v1/projects", json=sample_project_data)
        project_id = proj.json()["id"]

        # 创建章节
        response = await auth_client.post(
            "/api/v1/chapters",
            json={"title": "第一章：序章", "project_id": project_id, "chapter_number": 1},
        )
        assert response.status_code == 201
        data = response.json()
        assert data["title"] == "第一章：序章"
        assert data["chapter_number"] == 1
        assert data["status"] == "draft"
        assert data["word_count"] == 0

    async def test_list_chapters(
        self,
        auth_client: AsyncClient,
        sample_project_data: dict,
    ):
        """创建多章后列表按序号排序。"""
        proj = await auth_client.post("/api/v1/projects", json=sample_project_data)
        project_id = proj.json()["id"]

        # 乱序创建
        await auth_client.post("/api/v1/chapters", json={
            "title": "第三章", "project_id": project_id, "chapter_number": 3,
        })
        await auth_client.post("/api/v1/chapters", json={
            "title": "第一章", "project_id": project_id, "chapter_number": 1,
        })

        response = await auth_client.get(f"/api/v1/chapters/project/{project_id}")
        assert response.status_code == 200
        chapters = response.json()
        assert len(chapters) == 2
        assert chapters[0]["chapter_number"] == 1
        assert chapters[1]["chapter_number"] == 3

    async def test_update_chapter_content(
        self,
        auth_client: AsyncClient,
        sample_project_data: dict,
    ):
        """更新章节内容后自动计算字数。"""
        proj = await auth_client.post("/api/v1/projects", json=sample_project_data)
        project_id = proj.json()["id"]

        ch = await auth_client.post("/api/v1/chapters", json={
            "title": "测试章", "project_id": project_id, "chapter_number": 1,
        })
        chapter_id = ch.json()["id"]

        content = "这是测试章节的内容，共有三十个汉字左右的文字用于测试字数统计功能。"
        response = await auth_client.patch(
            f"/api/v1/chapters/{chapter_id}",
            json={"content": content},
        )
        assert response.status_code == 200
        assert response.json()["word_count"] > 0

    async def test_delete_chapter(
        self,
        auth_client: AsyncClient,
        sample_project_data: dict,
    ):
        """删除章节返回 204，再次获取返回 404。"""
        proj = await auth_client.post("/api/v1/projects", json=sample_project_data)
        project_id = proj.json()["id"]

        ch = await auth_client.post("/api/v1/chapters", json={
            "title": "待删章节", "project_id": project_id, "chapter_number": 1,
        })
        chapter_id = ch.json()["id"]

        del_resp = await auth_client.delete(f"/api/v1/chapters/{chapter_id}")
        assert del_resp.status_code == 204

        get_resp = await auth_client.get(f"/api/v1/chapters/{chapter_id}")
        assert get_resp.status_code == 404


class TestPromptTemplates:
    async def test_list_templates(self, auth_client: AsyncClient):
        """获取模板列表返回所有已知模板。"""
        response = await auth_client.get("/api/v1/prompts")
        assert response.status_code == 200
        templates = response.json()
        assert len(templates) > 0
        # 检查结构
        for t in templates:
            assert "key" in t
            assert "name" in t
            assert "category" in t
            assert "content" in t
            assert "variables" in t

    async def test_get_single_template(self, auth_client: AsyncClient):
        """获取单个模板详情。"""
        response = await auth_client.get("/api/v1/prompts/chapter_generation")
        assert response.status_code == 200
        data = response.json()
        assert data["key"] == "chapter_generation"
        assert len(data["variables"]) > 0

    async def test_get_unknown_template_returns_404(self, auth_client: AsyncClient):
        """获取不存在的模板返回 404。"""
        response = await auth_client.get("/api/v1/prompts/nonexistent_key")
        assert response.status_code == 404

    async def test_update_template(
        self,
        auth_client: AsyncClient,
        tmp_path,
        monkeypatch,
    ):
        """
        更新模板内容写回文件后再读取验证。
        使用 monkeypatch 替换 prompts_dir 为临时目录。
        """
        from app.prompts.loader import prompt_loader, TEMPLATE_META
        import shutil

        # 在临时目录创建模板文件
        tmp_prompts = tmp_path / "prompts"
        tmp_prompts.mkdir()
        (tmp_prompts / "chapter_generation.jinja2").write_text(
            "原始内容 {{ chapter_number }}", encoding="utf-8"
        )

        # 临时替换 loader 的目录
        original_dir = prompt_loader.prompts_dir
        prompt_loader.prompts_dir = tmp_prompts
        prompt_loader._env.loader.searchpath = [str(tmp_prompts)]

        try:
            new_content = "修改后的内容 {{ chapter_number }} {{ chapter_title }}"
            response = await auth_client.put(
                "/api/v1/prompts/chapter_generation",
                json={"content": new_content},
            )
            assert response.status_code == 200
            assert response.json()["content"] == new_content

            # 验证文件确实被修改
            saved = (tmp_prompts / "chapter_generation.jinja2").read_text(encoding="utf-8")
            assert saved == new_content
        finally:
            prompt_loader.prompts_dir = original_dir
            prompt_loader._env.loader.searchpath = [str(original_dir)]
