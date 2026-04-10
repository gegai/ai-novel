"""
通用 Repository 基类。

将所有数据库操作封装在 Repository 层，
API 路由和 Service 层不直接写 SQL，保持职责清晰。

泛型参数：
    M  - SQLModel 表模型类型
    C  - Create schema 类型
    U  - Update schema 类型
"""
from typing import Any, Generic, Sequence, TypeVar

from sqlmodel import SQLModel, select
from sqlmodel.ext.asyncio.session import AsyncSession


M = TypeVar("M", bound=SQLModel)
C = TypeVar("C", bound=SQLModel)
U = TypeVar("U", bound=SQLModel)


class BaseRepository(Generic[M, C, U]):
    """
    通用 CRUD 基类。

    子类示例：
        class ProjectRepository(BaseRepository[Project, ProjectCreate, ProjectUpdate]):
            model = Project
    """

    model: type[M]  # 子类必须设置此属性

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, id: str | int) -> M | None:
        """按主键查询单条记录。"""
        return await self.session.get(self.model, id)

    async def get_or_404(self, id: str | int) -> M:
        """按主键查询，不存在时抛出 ValueError（由路由转为 404）。"""
        obj = await self.get(id)
        if obj is None:
            raise ValueError(f"{self.model.__name__} {id} 不存在")
        return obj

    async def list(
        self,
        *,
        skip: int = 0,
        limit: int = 100,
        **filters: Any,
    ) -> Sequence[M]:
        """
        列表查询，支持简单的等值过滤。

        示例：
            await repo.list(project_id="xxx", status="draft")
        """
        stmt = select(self.model)
        for field, value in filters.items():
            stmt = stmt.where(getattr(self.model, field) == value)
        stmt = stmt.offset(skip).limit(limit)

        result = await self.session.exec(stmt)
        return result.all()

    async def create(self, data: C) -> M:
        """
        创建新记录。
        data 是 Create schema，会以 model_dump() 的方式映射到 Model。
        """
        obj = self.model.model_validate(data)
        self.session.add(obj)
        await self.session.flush()   # 获取数据库生成的 id，但不提交事务
        await self.session.refresh(obj)
        return obj

    async def update(self, obj: M, data: U) -> M:
        """
        更新记录。
        只更新 data 中非 None 的字段（partial update）。
        """
        update_data = data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(obj, field, value)

        # 更新 updated_at（如果模型有该字段）
        if hasattr(obj, "updated_at"):
            from app.models import _now
            setattr(obj, "updated_at", _now())

        self.session.add(obj)
        await self.session.flush()
        await self.session.refresh(obj)
        return obj

    async def delete(self, obj: M) -> None:
        """删除记录。"""
        await self.session.delete(obj)
        await self.session.flush()

    async def count(self, **filters: Any) -> int:
        """计数查询，支持等值过滤。"""
        from sqlalchemy import func, select as sa_select
        stmt = sa_select(func.count()).select_from(self.model)
        for field, value in filters.items():
            stmt = stmt.where(getattr(self.model, field) == value)
        result = await self.session.exec(stmt)  # type: ignore[call-overload]
        return result.one()
