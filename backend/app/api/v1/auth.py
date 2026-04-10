"""
认证 API。

只支持用户名 + 密码登录，返回 JWT Bearer token。
单管理员账号，首次启动时从 .env 自动创建。
"""
from fastapi import APIRouter, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from fastapi import Depends
from pydantic import BaseModel

from app.api.deps import AdminRepoDep, CurrentUser, SessionDep
from app.core.security import create_access_token, hash_password, verify_password
from app.models import AdminConfig

router = APIRouter(prefix="/auth", tags=["认证"])


# ── 响应 Schema ───────────────────────────────────────────────

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str


class MeResponse(BaseModel):
    username: str
    ai_provider: str
    ai_model: str


# ── 路由 ──────────────────────────────────────────────────────

@router.post("/login", response_model=TokenResponse, summary="用户名密码登录")
async def login(
    # OAuth2PasswordRequestForm 会解析 form-data 中的 username / password
    form: OAuth2PasswordRequestForm = Depends(),
    repo: AdminRepoDep = ...,
) -> TokenResponse:
    """
    使用用户名和密码登录，返回 JWT access token。

    前端请求格式（Content-Type: application/x-www-form-urlencoded）：
        username=admin&password=xxx
    """
    config = await repo.get()

    # 账号不存在或密码错误时统一返回相同错误（防止枚举攻击）
    if config is None or not verify_password(form.password, config.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
        )

    if config.username != form.username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
        )

    token = create_access_token(config.username)
    return TokenResponse(access_token=token, username=config.username)


@router.get("/me", response_model=MeResponse, summary="获取当前用户信息")
async def get_me(
    current_user: CurrentUser,
    repo: AdminRepoDep,
) -> MeResponse:
    """返回当前登录用户的基本信息和 AI 配置。"""
    config = await repo.get()
    if config is None:
        raise HTTPException(status_code=404, detail="配置不存在")

    return MeResponse(
        username=config.username,
        ai_provider=config.ai_provider,
        ai_model=config.ai_model,
    )


@router.post("/change-password", summary="修改密码")
async def change_password(
    current_user: CurrentUser,
    repo: AdminRepoDep,
    session: SessionDep,
    old_password: str,
    new_password: str,
) -> dict[str, str]:
    """修改管理员密码。"""
    config = await repo.get()
    if config is None or not verify_password(old_password, config.hashed_password):
        raise HTTPException(status_code=400, detail="原密码错误")

    config.hashed_password = hash_password(new_password)
    await repo.upsert(config)
    await session.commit()
    return {"message": "密码修改成功"}


# ── 内部工具：首次启动时创建管理员账号 ──────────────────────

async def ensure_admin_exists(session: SessionDep) -> None:
    """
    确保管理员账号存在。
    在 main.py 的 lifespan 中调用，首次启动时自动创建。
    """
    from app.core.config import settings

    repo = AdminRepoDep.__args__[0](session)  # type: ignore[attr-defined]
    # AdminConfigRepository 不是通过 Depends 实例化，直接 new
    from app.repositories import AdminConfigRepository
    repo = AdminConfigRepository(session)

    existing = await repo.get()
    if existing is not None:
        return  # 已存在，不重复创建

    config = AdminConfig(
        id="singleton",
        username=settings.admin_username,
        hashed_password=hash_password(settings.admin_password),
        ai_provider=settings.default_ai_provider,
        ai_model=settings.openai_default_model,
        ai_api_key=settings.openai_api_key,
        ai_base_url=settings.openai_base_url,
        temperature=settings.default_temperature,
        max_tokens=settings.default_max_tokens,
    )
    await repo.upsert(config)
    await session.commit()
