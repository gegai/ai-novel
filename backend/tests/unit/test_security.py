"""
安全模块单元测试。

测试 JWT 生成/验证和密码哈希/校验的核心逻辑。
这些是纯函数测试，不需要数据库。
"""
import pytest

from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


class TestPassword:
    def test_hash_and_verify(self):
        """密码哈希后能正确校验。"""
        plain = "my_secret_password"
        hashed = hash_password(plain)

        assert hashed != plain               # 哈希值不是明文
        assert verify_password(plain, hashed)  # 正确密码校验通过

    def test_wrong_password_fails(self):
        """错误密码校验失败。"""
        hashed = hash_password("correct_password")
        assert not verify_password("wrong_password", hashed)

    def test_different_hashes_for_same_password(self):
        """相同密码每次哈希结果不同（bcrypt 加盐）。"""
        plain = "same_password"
        hash1 = hash_password(plain)
        hash2 = hash_password(plain)
        assert hash1 != hash2  # 每次加不同的盐


class TestJWT:
    def test_create_and_decode(self):
        """生成 token 后能正确解码出 subject。"""
        token = create_access_token("admin")
        subject = decode_access_token(token)
        assert subject == "admin"

    def test_invalid_token_returns_none(self):
        """无效 token 返回 None，不抛异常。"""
        result = decode_access_token("totally.invalid.token")
        assert result is None

    def test_tampered_token_returns_none(self):
        """篡改过的 token 验证失败。"""
        token = create_access_token("admin")
        # 修改 token 中间部分（payload）
        parts = token.split(".")
        parts[1] = parts[1] + "tampered"
        tampered = ".".join(parts)
        assert decode_access_token(tampered) is None
