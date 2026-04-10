"""
pytest 测试配置和公共 fixture。

使用 SQLite 内存数据库进行测试，每个测试函数都有独立的数据库状态。
"""
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.security import create_access_token, hash_password
from app.main import app
from app.models import AdminConfig


# ── 测试数据库（内存 SQLite）─────────────────────────────────

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def session():
    """
    提供独立的测试数据库 session。
    每个测试函数使用独立的内存数据库，测试完成后自动销毁。
    """
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)

    # 创建所有表
    import app.models  # noqa: F401 确保模型已导入
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)

    AsyncSessionFactory = sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    async with AsyncSessionFactory() as s:
        # 创建测试用管理员账号
        config = AdminConfig(
            id="singleton",
            username="admin",
            hashed_password=hash_password("admin123"),
            ai_provider="openai",
            ai_model="gpt-4o-mini",
            ai_api_key="test-key",
        )
        s.add(config)
        await s.commit()
        yield s

    await engine.dispose()


@pytest_asyncio.fixture
async def client(session: AsyncSession):
    """
    提供带认证的 HTTP 测试客户端。

    重写 get_session 依赖，注入测试数据库 session。
    """
    from app.core.database import get_session

    async def override_session():
        yield session

    app.dependency_overrides[get_session] = override_session

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as c:
        yield c

    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def auth_client(client: AsyncClient):
    """
    已登录状态的测试客户端（带有效的 Authorization header）。
    """
    token = create_access_token("admin")
    client.headers["Authorization"] = f"Bearer {token}"
    return client


# ── 测试数据工厂 ──────────────────────────────────────────────

@pytest.fixture
def sample_project_data() -> dict:
    return {
        "title": "测试小说",
        "description": "这是一部测试小说",
        "genre": "玄幻",
        "theme": "成长与冒险",
        "target_words": 100000,
    }


@pytest.fixture
def sample_chapter_data() -> dict:
    return {
        "title": "第一章：开端",
        "chapter_number": 1,
        "project_id": "",  # 由测试用例填入
    }
