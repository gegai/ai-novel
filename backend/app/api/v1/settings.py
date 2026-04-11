"""
设置管理 API。

管理员可以在此修改 AI 配置（提供商、模型、API Key 等）。
"""
from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.api.deps import AdminRepoDep, CurrentUser, SessionDep

router = APIRouter(prefix="/settings", tags=["设置"])


class AISettingsRead(BaseModel):
    ai_provider: str
    ai_model: str
    ai_base_url: str
    ai_api_key_set: bool   # 是否已设置 API Key（不返回明文）
    temperature: float
    max_tokens: int
    system_prompt: str | None


class AISettingsUpdate(BaseModel):
    ai_provider: str | None = None
    ai_model: str | None = None
    ai_api_key: str | None = None   # 更新时才传，读取时不返回（安全）
    ai_base_url: str | None = None
    temperature: float | None = None
    max_tokens: int | None = None
    system_prompt: str | None = None


@router.get("/ai", response_model=AISettingsRead, summary="获取 AI 配置")
async def get_ai_settings(
    _: CurrentUser,
    repo: AdminRepoDep,
) -> AISettingsRead:
    config = await repo.get()
    if not config:
        raise HTTPException(status_code=404, detail="配置不存在")
    return AISettingsRead(
        ai_provider=config.ai_provider,
        ai_model=config.ai_model,
        ai_base_url=config.ai_base_url,
        ai_api_key_set=bool(config.ai_api_key),
        temperature=config.temperature,
        max_tokens=config.max_tokens,
        system_prompt=config.system_prompt,
    )


@router.patch("/ai", response_model=AISettingsRead, summary="更新 AI 配置")
async def update_ai_settings(
    data: AISettingsUpdate,
    _: CurrentUser,
    repo: AdminRepoDep,
    session: SessionDep,
) -> AISettingsRead:
    config = await repo.get()
    if not config:
        raise HTTPException(status_code=404, detail="配置不存在")

    if data.ai_provider is not None:
        config.ai_provider = data.ai_provider
    if data.ai_model is not None:
        config.ai_model = data.ai_model
    if data.ai_api_key is not None:
        config.ai_api_key = data.ai_api_key
    if data.ai_base_url is not None:
        config.ai_base_url = data.ai_base_url
    if data.temperature is not None:
        config.temperature = data.temperature
    if data.max_tokens is not None:
        config.max_tokens = data.max_tokens
    if data.system_prompt is not None:
        config.system_prompt = data.system_prompt

    config.updated_at = datetime.utcnow()
    await repo.upsert(config)
    await session.commit()

    return AISettingsRead(
        ai_provider=config.ai_provider,
        ai_model=config.ai_model,
        ai_base_url=config.ai_base_url,
        ai_api_key_set=bool(config.ai_api_key),
        temperature=config.temperature,
        max_tokens=config.max_tokens,
        system_prompt=config.system_prompt,
    )


@router.post("/ai/test", summary="测试 AI 连接")
async def test_ai_connection(
    _: CurrentUser,
    repo: AdminRepoDep,
) -> dict:
    """发送一条简单消息测试 AI 配置是否有效。"""
    config = await repo.get()
    if not config or not config.ai_api_key:
        raise HTTPException(status_code=400, detail="AI 未配置")

    from app.services.ai.langchain_service import LangChainService
    try:
        ai = LangChainService(
            provider=config.ai_provider,
            model=config.ai_model,
            api_key=config.ai_api_key,
            base_url=config.ai_base_url,
        )
        response = await ai.generate("请回复'连接正常'三个字")
        return {"success": True, "response": response[:100]}
    except Exception as e:
        return {"success": False, "error": str(e)}
