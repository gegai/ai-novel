"""
MCP 插件管理 API。

MCP（Model Context Protocol）插件是全局资源，用于扩展 AI 的工具能力。
支持两种类型：
- http：通过 HTTP 接口调用远程 MCP 服务
- stdio：通过本地命令行进程通信
"""
import json
from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.api.deps import (
    CurrentUser,
    MCPRepoDep,
    SessionDep,
)
from app.models import MCPPlugin

router = APIRouter(prefix="/mcp", tags=["MCP插件"])


# ── 请求/响应 Schema ──────────────────────────────────────────

class MCPPluginCreate(BaseModel):
    plugin_name: str
    display_name: str
    description: str | None = None
    plugin_type: str = "http"          # http / stdio
    server_url: str | None = None
    command: str | None = None
    args: list[str] = []
    env: dict[str, str] = {}
    headers: dict[str, str] = {}
    enabled: bool = True


class MCPPluginUpdate(BaseModel):
    display_name: str | None = None
    description: str | None = None
    plugin_type: str | None = None
    server_url: str | None = None
    command: str | None = None
    args: list[str] | None = None
    env: dict[str, str] | None = None
    headers: dict[str, str] | None = None
    enabled: bool | None = None


class MCPPluginRead(BaseModel):
    id: str
    plugin_name: str
    display_name: str
    description: str | None
    plugin_type: str
    server_url: str | None
    command: str | None
    args: list[str]
    env: dict[str, str]
    headers: dict[str, str]
    enabled: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

    @classmethod
    def from_orm(cls, obj: MCPPlugin) -> "MCPPluginRead":
        return cls(
            id=obj.id,
            plugin_name=obj.plugin_name,
            display_name=obj.display_name,
            description=obj.description,
            plugin_type=obj.plugin_type,
            server_url=obj.server_url,
            command=obj.command,
            args=json.loads(obj.args or "[]"),
            env=json.loads(obj.env or "{}"),
            headers=json.loads(obj.headers or "{}"),
            enabled=obj.enabled,
            created_at=obj.created_at,
            updated_at=obj.updated_at,
        )


# ── 路由 ──────────────────────────────────────────────────────

@router.get("", response_model=list[MCPPluginRead], summary="获取所有 MCP 插件")
async def list_mcp_plugins(
    _: CurrentUser,
    repo: MCPRepoDep,
) -> list[MCPPluginRead]:
    from sqlmodel import select as _select
    result = await repo.session.exec(_select(MCPPlugin))
    items = list(result.all())
    return [MCPPluginRead.from_orm(p) for p in items]


@router.post("", response_model=MCPPluginRead, status_code=status.HTTP_201_CREATED,
             summary="添加 MCP 插件")
async def create_mcp_plugin(
    data: MCPPluginCreate,
    _: CurrentUser,
    session: SessionDep,
) -> MCPPluginRead:
    plugin = MCPPlugin(
        plugin_name=data.plugin_name,
        display_name=data.display_name,
        description=data.description,
        plugin_type=data.plugin_type,
        server_url=data.server_url,
        command=data.command,
        args=json.dumps(data.args, ensure_ascii=False),
        env=json.dumps(data.env, ensure_ascii=False),
        headers=json.dumps(data.headers, ensure_ascii=False),
        enabled=data.enabled,
    )
    session.add(plugin)
    await session.commit()
    await session.refresh(plugin)
    return MCPPluginRead.from_orm(plugin)


@router.get("/{plugin_id}", response_model=MCPPluginRead, summary="获取插件详情")
async def get_mcp_plugin(
    plugin_id: str,
    _: CurrentUser,
    repo: MCPRepoDep,
) -> MCPPluginRead:
    try:
        plugin = await repo.get_or_404(plugin_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return MCPPluginRead.from_orm(plugin)


@router.patch("/{plugin_id}", response_model=MCPPluginRead, summary="更新插件配置")
async def update_mcp_plugin(
    plugin_id: str,
    data: MCPPluginUpdate,
    _: CurrentUser,
    repo: MCPRepoDep,
    session: SessionDep,
) -> MCPPluginRead:
    try:
        plugin = await repo.get_or_404(plugin_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    if data.display_name is not None:
        plugin.display_name = data.display_name
    if data.description is not None:
        plugin.description = data.description
    if data.plugin_type is not None:
        plugin.plugin_type = data.plugin_type
    if data.server_url is not None:
        plugin.server_url = data.server_url
    if data.command is not None:
        plugin.command = data.command
    if data.args is not None:
        plugin.args = json.dumps(data.args, ensure_ascii=False)
    if data.env is not None:
        plugin.env = json.dumps(data.env, ensure_ascii=False)
    if data.headers is not None:
        plugin.headers = json.dumps(data.headers, ensure_ascii=False)
    if data.enabled is not None:
        plugin.enabled = data.enabled
    plugin.updated_at = datetime.utcnow()

    session.add(plugin)
    await session.commit()
    await session.refresh(plugin)
    return MCPPluginRead.from_orm(plugin)


@router.delete("/{plugin_id}", status_code=status.HTTP_204_NO_CONTENT,
               summary="删除 MCP 插件")
async def delete_mcp_plugin(
    plugin_id: str,
    _: CurrentUser,
    repo: MCPRepoDep,
    session: SessionDep,
) -> None:
    try:
        plugin = await repo.get_or_404(plugin_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    await repo.delete(plugin)
    await session.commit()
