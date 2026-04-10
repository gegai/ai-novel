"""
项目（小说）管理 API。

路由层只做：参数验证 + 权限检查 + 调用 repository/service。
不包含业务逻辑。
"""
from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentUser, ProjectRepoDep, SessionDep
from app.models import ProjectCreate, ProjectRead, ProjectUpdate

router = APIRouter(prefix="/projects", tags=["项目"])


@router.get("", response_model=list[ProjectRead], summary="获取所有项目")
async def list_projects(
    _: CurrentUser,
    repo: ProjectRepoDep,
) -> list[ProjectRead]:
    """返回所有项目，按创建时间倒序排列。"""
    projects = await repo.list_all()
    return [ProjectRead.model_validate(p) for p in projects]


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED,
             summary="创建项目")
async def create_project(
    data: ProjectCreate,
    _: CurrentUser,
    repo: ProjectRepoDep,
    session: SessionDep,
) -> ProjectRead:
    """创建新小说项目。"""
    project = await repo.create(data)
    await session.commit()
    return ProjectRead.model_validate(project)


@router.get("/{project_id}", response_model=ProjectRead, summary="获取项目详情")
async def get_project(
    project_id: str,
    _: CurrentUser,
    repo: ProjectRepoDep,
) -> ProjectRead:
    try:
        project = await repo.get_or_404(project_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return ProjectRead.model_validate(project)


@router.patch("/{project_id}", response_model=ProjectRead, summary="更新项目")
async def update_project(
    project_id: str,
    data: ProjectUpdate,
    _: CurrentUser,
    repo: ProjectRepoDep,
    session: SessionDep,
) -> ProjectRead:
    """部分更新项目字段（只更新传入的字段）。"""
    try:
        project = await repo.get_or_404(project_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    updated = await repo.update(project, data)
    await session.commit()
    return ProjectRead.model_validate(updated)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT,
               summary="删除项目")
async def delete_project(
    project_id: str,
    _: CurrentUser,
    repo: ProjectRepoDep,
    session: SessionDep,
) -> None:
    """
    删除项目及其所有关联数据（章节/大纲/角色等通过数据库 CASCADE 自动删除）。
    """
    try:
        project = await repo.get_or_404(project_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    await repo.delete(project)
    await session.commit()
