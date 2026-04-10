"""
Prompt 模板管理 API。

前端可以：
1. 获取所有模板列表（含当前内容和变量说明）
2. 获取单个模板详情
3. 更新模板内容（写回 .jinja2 文件）
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.api.deps import CurrentUser
from app.prompts.loader import TemplateInfo, TemplateVar, prompt_loader

router = APIRouter(prefix="/prompts", tags=["Prompt模板"])


# ── 响应 Schema ───────────────────────────────────────────────

class TemplateVarRead(BaseModel):
    name: str
    description: str
    example: str


class TemplateInfoRead(BaseModel):
    key: str
    name: str
    category: str
    content: str
    variables: list[TemplateVarRead]


class TemplateUpdateRequest(BaseModel):
    content: str


# ── 路由 ──────────────────────────────────────────────────────

@router.get("", response_model=list[TemplateInfoRead], summary="获取所有模板")
async def list_templates(_: CurrentUser) -> list[TemplateInfoRead]:
    """
    返回所有 Prompt 模板的列表，包含当前文件内容和变量说明。
    前端 Prompt 编辑器调用此接口初始化。
    """
    templates = prompt_loader.list_templates()
    return [_to_read(t) for t in templates]


@router.get("/{key}", response_model=TemplateInfoRead, summary="获取单个模板")
async def get_template(key: str, _: CurrentUser) -> TemplateInfoRead:
    """获取指定模板的详细信息。"""
    try:
        info = prompt_loader.get_template_info(key)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return _to_read(info)


@router.put("/{key}", response_model=TemplateInfoRead, summary="更新模板内容")
async def update_template(
    key: str,
    data: TemplateUpdateRequest,
    _: CurrentUser,
) -> TemplateInfoRead:
    """
    更新模板内容，写回 .jinja2 文件。
    修改后立即生效（Jinja2 缓存自动清除）。
    """
    try:
        prompt_loader.save_content(key, data.content)
        info = prompt_loader.get_template_info(key)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except OSError as e:
        raise HTTPException(status_code=500, detail=f"文件写入失败: {e}")
    return _to_read(info)


# ── 工具函数 ──────────────────────────────────────────────────

def _to_read(info: TemplateInfo) -> TemplateInfoRead:
    return TemplateInfoRead(
        key=info.key,
        name=info.name,
        category=info.category,
        content=info.content,
        variables=[
            TemplateVarRead(
                name=v.name,
                description=v.description,
                example=v.example,
            )
            for v in info.variables
        ],
    )
