"""
安全工具：JWT 生成/验证、密码哈希/校验。

设计原则：
- 本模块只做纯函数计算，不依赖数据库
- FastAPI 的依赖注入（get_current_user）放在 api/deps.py
"""
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings

# bcrypt 密码哈希上下文
_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

ALGORITHM = "HS256"


# ── 密码 ─────────────────────────────────────────────────────

# bcrypt 最多处理 72 字节，超出部分会被截断或报错
_BCRYPT_MAX_BYTES = 72


def _truncate(plain: str) -> str:
    """将密码截断到 bcrypt 支持的最大长度（72 字节）。"""
    encoded = plain.encode("utf-8")
    if len(encoded) > _BCRYPT_MAX_BYTES:
        encoded = encoded[:_BCRYPT_MAX_BYTES]
    return encoded.decode("utf-8", errors="ignore")


def hash_password(plain: str) -> str:
    """将明文密码哈希化，用于存储到数据库。"""
    print(plain)
    return _pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    """校验明文密码与哈希是否匹配。"""
    return _pwd_context.verify(plain, hashed)


# ── JWT ──────────────────────────────────────────────────────


def create_access_token(subject: str) -> str:
    """
    生成 JWT access token。

    Args:
        subject: token 的主体，通常是用户名
    Returns:
        签名后的 JWT 字符串
    """
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.access_token_expire_minutes
    )
    payload = {"sub": subject, "exp": expire}
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def decode_access_token(token: str) -> str | None:
    """
    解码并验证 JWT token。

    Returns:
        token 中的 subject（用户名），验证失败返回 None
    """
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
        return payload.get("sub")
    except JWTError:
        return None
