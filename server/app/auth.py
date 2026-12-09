"""密码哈希与校验。

算法必须与 `build_db.py` 的 `hash_password` 完全一致（pbkdf2-hmac-sha256，12 万次迭代），
否则种子账号登录不上。改算法时两边一起改。
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

ITERATIONS = 120_000


def hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), ITERATIONS
    ).hex()


def new_salt() -> str:
    return secrets.token_hex(8)


def verify_password(password: str, salt: str, expected_hash: str) -> bool:
    # compare_digest 防时序侧信道；这里虽然不是高安全场景，但没理由不用
    return hmac.compare_digest(hash_password(password, salt), expected_hash or "")
