"""
认证和项目 API 集成测试。

使用真实的 FastAPI 路由和测试数据库，
验证完整的请求-响应流程。
"""
import pytest
from httpx import AsyncClient


class TestAuth:
    async def test_login_success(self, client: AsyncClient):
        """正确的用户名密码登录成功，返回 token。"""
        response = await client.post(
            "/api/v1/auth/login",
            data={"username": "admin", "password": "admin123"},
        )
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
        assert data["username"] == "admin"

    async def test_login_wrong_password(self, client: AsyncClient):
        """错误密码返回 401。"""
        response = await client.post(
            "/api/v1/auth/login",
            data={"username": "admin", "password": "wrong"},
        )
        assert response.status_code == 401

    async def test_login_wrong_username(self, client: AsyncClient):
        """不存在的用户名返回 401。"""
        response = await client.post(
            "/api/v1/auth/login",
            data={"username": "nonexistent", "password": "admin123"},
        )
        assert response.status_code == 401

    async def test_get_me_authenticated(self, auth_client: AsyncClient):
        """已登录用户可以获取自己的信息。"""
        response = await auth_client.get("/api/v1/auth/me")
        assert response.status_code == 200
        data = response.json()
        assert data["username"] == "admin"

    async def test_get_me_unauthenticated(self, client: AsyncClient):
        """未登录访问受保护接口返回 401。"""
        response = await client.get("/api/v1/auth/me")
        assert response.status_code == 403  # HTTPBearer 返回 403


class TestProjects:
    async def test_create_project(
        self,
        auth_client: AsyncClient,
        sample_project_data: dict,
    ):
        """创建项目返回 201 和完整项目数据。"""
        response = await auth_client.post("/api/v1/projects", json=sample_project_data)
        assert response.status_code == 201
        data = response.json()
        assert data["title"] == sample_project_data["title"]
        assert data["genre"] == sample_project_data["genre"]
        assert "id" in data
        assert "created_at" in data

    async def test_list_projects(
        self,
        auth_client: AsyncClient,
        sample_project_data: dict,
    ):
        """创建项目后列表不为空。"""
        await auth_client.post("/api/v1/projects", json=sample_project_data)
        response = await auth_client.get("/api/v1/projects")
        assert response.status_code == 200
        projects = response.json()
        assert len(projects) >= 1

    async def test_get_project(
        self,
        auth_client: AsyncClient,
        sample_project_data: dict,
    ):
        """按 ID 获取项目详情。"""
        create_resp = await auth_client.post("/api/v1/projects", json=sample_project_data)
        project_id = create_resp.json()["id"]

        response = await auth_client.get(f"/api/v1/projects/{project_id}")
        assert response.status_code == 200
        assert response.json()["id"] == project_id

    async def test_get_nonexistent_project(self, auth_client: AsyncClient):
        """获取不存在的项目返回 404。"""
        response = await auth_client.get("/api/v1/projects/nonexistent-id")
        assert response.status_code == 404

    async def test_update_project(
        self,
        auth_client: AsyncClient,
        sample_project_data: dict,
    ):
        """更新项目字段（PATCH 只更新传入的字段）。"""
        create_resp = await auth_client.post("/api/v1/projects", json=sample_project_data)
        project_id = create_resp.json()["id"]

        response = await auth_client.patch(
            f"/api/v1/projects/{project_id}",
            json={"title": "更新后的标题"},
        )
        assert response.status_code == 200
        assert response.json()["title"] == "更新后的标题"
        # 其他字段不变
        assert response.json()["genre"] == sample_project_data["genre"]

    async def test_delete_project(
        self,
        auth_client: AsyncClient,
        sample_project_data: dict,
    ):
        """删除项目返回 204，再次获取返回 404。"""
        create_resp = await auth_client.post("/api/v1/projects", json=sample_project_data)
        project_id = create_resp.json()["id"]

        delete_resp = await auth_client.delete(f"/api/v1/projects/{project_id}")
        assert delete_resp.status_code == 204

        get_resp = await auth_client.get(f"/api/v1/projects/{project_id}")
        assert get_resp.status_code == 404

    async def test_unauthenticated_access(self, client: AsyncClient):
        """未认证请求项目接口返回 403。"""
        response = await client.get("/api/v1/projects")
        assert response.status_code == 403
