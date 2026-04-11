"""
灵感模式 API。

通过对话式引导帮助用户一步步确定小说的核心要素：
书名 → 简介 → 主题 → 类型

每个步骤调用 AI 生成 6 个选项供用户选择，支持：
- generate-options: 首次生成选项
- refine-options: 根据用户反馈重新生成
- quick-generate: 一键智能补全所有字段
"""
import json
import re
from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.api.deps import AdminRepoDep, CurrentUser
from app.models import AdminConfig
from app.prompts.loader import prompt_loader
from app.services.ai.langchain_service import LangChainService

router = APIRouter(prefix="/inspiration", tags=["灵感模式"])

# 各步骤推荐的 temperature（逐步降低，保持与前文一致性）
_TEMPERATURE: dict[str, float] = {
    "title": 0.8,
    "description": 0.65,
    "theme": 0.55,
    "genre": 0.45,
}

_VALID_STEPS = {"title", "description", "theme", "genre"}


# ── 请求体 Schema ─────────────────────────────────────────────

class GenerateOptionsRequest(BaseModel):
    step: str
    context: dict[str, Any] = {}


class RefineOptionsRequest(BaseModel):
    step: str
    context: dict[str, Any] = {}
    feedback: str = ""
    previous_options: list[str] = []


class QuickGenerateRequest(BaseModel):
    title: str = ""
    description: str = ""
    theme: str = ""
    genre: list[str] = []


# ── 内部工具函数 ──────────────────────────────────────────────

def _clean_json(text: str) -> str:
    """去除 markdown 代码块标记，提取纯 JSON。"""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _validate_options(result: dict[str, Any], step: str) -> tuple[bool, str]:
    """校验 AI 返回的 {prompt, options} 格式。"""
    if "options" not in result:
        return False, "缺少 options 字段"
    options = result["options"]
    if not isinstance(options, list):
        return False, "options 必须是数组"
    if len(options) < 3:
        return False, f"选项数量不足，至少需要 3 个，当前 {len(options)} 个"
    if len(options) > 10:
        return False, "选项数量过多，最多 10 个"
    for i, opt in enumerate(options):
        if not isinstance(opt, str) or not opt.strip():
            return False, f"第 {i + 1} 个选项为空或非字符串"
        if len(opt) > 500:
            return False, f"第 {i + 1} 个选项过长"
    if step == "genre":
        for opt in options:
            if len(opt) > 10:
                return False, f"类型标签「{opt}」过长，应在 2-10 字之间"
    return True, ""


async def _get_config(admin_repo: AdminRepoDep) -> AdminConfig:
    config = await admin_repo.get()
    if not config or not config.ai_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI 服务未配置，请先在设置中填写 API Key",
        )
    return config


def _build_service(config: AdminConfig, temperature: float, system_prompt: str = "") -> LangChainService:
    return LangChainService(
        provider=config.ai_provider,
        model=config.ai_model,
        api_key=config.ai_api_key,
        base_url=config.ai_base_url,
        temperature=temperature,
        max_tokens=config.max_tokens,
        system_prompt=system_prompt or None,
    )


async def _call_with_retry(
    config: AdminConfig,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    step: str,
    max_retries: int = 3,
) -> dict[str, Any]:
    """带重试机制调用 AI，解析并校验 JSON 选项列表。"""
    for attempt in range(max_retries):
        extra = (
            f"\n\n⚠️ 这是第 {attempt + 1} 次生成，请务必严格按照 JSON 格式返回，"
            "确保 options 数组包含 6 个有效选项！"
            if attempt > 0
            else ""
        )
        ai = _build_service(config, temperature, system_prompt + extra)
        raw = await ai.generate(user_prompt)
        try:
            result = json.loads(_clean_json(raw))
            ok, err = _validate_options(result, step)
            if ok:
                result.setdefault("prompt", f"请选择{step}：")
                return result
            if attempt == max_retries - 1:
                return {
                    "prompt": f"请为「{step}」提供内容：",
                    "options": ["让 AI 重新生成", "我自己输入"],
                    "error": f"AI 生成格式错误（{err}），已重试 {max_retries} 次",
                }
        except json.JSONDecodeError:
            if attempt == max_retries - 1:
                return {
                    "prompt": f"请为「{step}」提供内容：",
                    "options": ["让 AI 重新生成", "我自己输入"],
                    "error": "AI 返回格式错误，请手动重试",
                }
    return {"prompt": "请重试", "options": [], "error": "生成失败"}


# ── 路由 ──────────────────────────────────────────────────────

@router.post("/generate-options", summary="生成步骤选项")
async def generate_options(
    data: GenerateOptionsRequest,
    _: CurrentUser,
    admin_repo: AdminRepoDep,
) -> dict[str, Any]:
    """根据当前步骤和已收集的上下文生成 6 个候选选项。"""
    if data.step not in _VALID_STEPS:
        raise HTTPException(status_code=400, detail=f"不支持的步骤: {data.step}")

    config = await _get_config(admin_repo)
    ctx = data.context
    system_prompt = prompt_loader.render(
        f"inspiration_{data.step}",
        initial_idea=ctx.get("initial_idea", ""),
        title=ctx.get("title", ""),
        description=ctx.get("description", ""),
        theme=ctx.get("theme", ""),
    )
    user_prompt = "请根据以上信息生成 6 个候选选项，以 JSON 格式返回。"

    return await _call_with_retry(config, system_prompt, user_prompt, _TEMPERATURE[data.step], data.step)


@router.post("/refine-options", summary="根据反馈重新生成选项")
async def refine_options(
    data: RefineOptionsRequest,
    _: CurrentUser,
    admin_repo: AdminRepoDep,
) -> dict[str, Any]:
    """根据用户反馈重新生成选项，支持多轮对话调整。"""
    if data.step not in _VALID_STEPS:
        raise HTTPException(status_code=400, detail=f"不支持的步骤: {data.step}")

    config = await _get_config(admin_repo)
    ctx = data.context
    system_prompt = prompt_loader.render(
        f"inspiration_{data.step}",
        initial_idea=ctx.get("initial_idea", ""),
        title=ctx.get("title", ""),
        description=ctx.get("description", ""),
        theme=ctx.get("theme", ""),
    )
    prev_list = "\n".join(f"- {o}" for o in data.previous_options) if data.previous_options else "（无）"
    system_prompt += (
        f"\n\n用户对之前的选项不满意，反馈如下：\n「{data.feedback}」\n\n"
        f"之前生成的选项：\n{prev_list}\n\n"
        "请根据反馈调整方向，生成更符合期望的 6 个新选项。"
    )
    user_prompt = "请根据用户反馈重新生成 6 个候选选项，以 JSON 格式返回。"
    temperature = min(_TEMPERATURE[data.step] + 0.1, 0.9)

    return await _call_with_retry(config, system_prompt, user_prompt, temperature, data.step)


@router.post("/quick-generate", summary="智能补全小说信息")
async def quick_generate(
    data: QuickGenerateRequest,
    _: CurrentUser,
    admin_repo: AdminRepoDep,
) -> dict[str, Any]:
    """根据用户已提供的部分字段，AI 自动补全其余字段。"""
    config = await _get_config(admin_repo)

    existing_lines: list[str] = []
    if data.title:
        existing_lines.append(f"- 书名：{data.title}")
    if data.description:
        existing_lines.append(f"- 简介：{data.description}")
    if data.theme:
        existing_lines.append(f"- 主题：{data.theme}")
    if data.genre:
        existing_lines.append(f"- 类型：{', '.join(data.genre)}")
    existing_text = "\n".join(existing_lines) if existing_lines else "暂无信息"

    system_prompt = prompt_loader.render("inspiration_quick_complete", existing=existing_text)
    ai = _build_service(config, temperature=0.7, system_prompt=system_prompt)

    for attempt in range(3):
        raw = await ai.generate("请补全小说信息。")
        try:
            result = json.loads(_clean_json(raw))
            return {
                "title": data.title or result.get("title", ""),
                "description": data.description or result.get("description", ""),
                "theme": data.theme or result.get("theme", ""),
                "genre": data.genre or result.get("genre", []),
            }
        except json.JSONDecodeError:
            if attempt == 2:
                raise HTTPException(status_code=500, detail="AI 返回格式错误，请重试")

    raise HTTPException(status_code=500, detail="智能补全失败")
