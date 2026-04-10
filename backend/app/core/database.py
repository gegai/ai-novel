"""
数据库连接管理。

使用 SQLModel（基于 SQLAlchemy 2.0）的异步引擎，
配合 aiosqlite 驱动实现 SQLite 异步操作。
"""
from collections.abc import AsyncGenerator
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession
from sqlalchemy.orm import sessionmaker

from app.core.config import settings


def _create_engine() -> AsyncEngine:
    """
    创建异步数据库引擎。
    SQLite 使用 check_same_thread=False 允许多线程访问，
    connect_args 只对同步连接有效，这里通过 creator 传递。
    """
    # 确保数据目录存在
    db_path = settings.database_url.replace("sqlite+aiosqlite:///", "")
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)

    return create_async_engine(
        settings.database_url,
        echo=settings.debug,      # debug 模式下打印 SQL
        connect_args={"check_same_thread": False},
    )


# 全局引擎，应用启动时创建一次
engine = _create_engine()

# 异步 session 工厂
AsyncSessionFactory = sessionmaker(  # type: ignore[call-overload]
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,  # 避免 commit 后访问属性触发额外查询
)


async def init_db() -> None:
    """
    初始化数据库：创建所有表。
    在 main.py 的 lifespan 中调用。
    """
    # 导入所有模型，确保 SQLModel.metadata 能发现它们
    import app.models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI 依赖注入：提供数据库 session。

    用法：
        async def endpoint(session: AsyncSession = Depends(get_session)):
            ...
    """
    async with AsyncSessionFactory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
