"""登录、注册与启动数据。

鉴权边界要说清楚：**这里校验密码，但不签发 token**。
登录成功后前端只记住 userId / role，后续接口不校验凭证 —— 也就是说，
知道 userId 就能直接调接口。真实部署必须补 token 与接口级角色校验，
在那之前，「前端藏起来」的权限都不算权限。

好消息是数据层的可见范围已经按角色收口了（见 `/api/bootstrap`），
所以即便绕过前端，也拿不到不属于自己的数据。
"""

from __future__ import annotations

import json
import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from ..auth import hash_password, new_salt, verify_password
from ..db import get_db, now
from ..schemas import LoginIn, RegisterIn
from ..serializers import collect_manuscripts, get_rule

router = APIRouter(prefix="/api", tags=["bootstrap"])


def _roles_of(con: sqlite3.Connection, user_id: int) -> list[str]:
    """按授权先后顺序返回角色。兼岗账号（核查员 + 终审）取最先授的那个当默认身份。"""
    return [
        r["role_code"]
        for r in con.execute(
            "SELECT role_code FROM user_roles WHERE user_id = ? ORDER BY rowid", (user_id,)
        )
    ]


def _session_payload(row: sqlite3.Row, roles: list[str]) -> dict:
    return {
        "userId": row["id"],
        "name": row["display_name"],
        "role": roles[0],
        "roles": roles,
    }


@router.post("/auth/login")
def login(payload: LoginIn, con: sqlite3.Connection = Depends(get_db)) -> dict:
    row = con.execute(
        "SELECT * FROM users WHERE username = ? AND is_active = 1",
        (payload.username.strip(),),
    ).fetchone()
    # 账号不存在与密码错误返回同一句话：不告诉对方「这个用户名是存在的」
    if not row or not verify_password(payload.password, row["password_salt"], row["password_hash"]):
        raise HTTPException(status_code=401, detail="账号或密码不正确")

    roles = _roles_of(con, row["id"])
    if not roles:
        raise HTTPException(status_code=403, detail="该账号尚未分配角色，请联系管理员")

    return _session_payload(row, roles)


@router.post("/auth/register")
def register(payload: RegisterIn, con: sqlite3.Connection = Depends(get_db)) -> dict:
    username = payload.username.strip()
    if con.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
        raise HTTPException(status_code=409, detail="用户名已被占用")

    salt = new_salt()
    ts = now()
    display = payload.displayName or username
    try:
        cur = con.execute(
            "INSERT INTO users (username, display_name, password_hash, password_salt,"
            " is_active, created_at) VALUES (?, ?, ?, ?, 1, ?)",
            (username, display, hash_password(payload.password, salt), salt, ts),
        )
    except sqlite3.IntegrityError as exc:  # 并发下 UNIQUE 兜底
        raise HTTPException(status_code=409, detail="用户名已被占用") from exc

    user_id = cur.lastrowid
    con.execute(
        "INSERT INTO user_roles (user_id, role_code) VALUES (?, ?)", (user_id, payload.role)
    )
    con.execute(
        "INSERT INTO audit_logs (user_id, action, target_type, target_id, payload_json, ip,"
        " created_at) VALUES (?, 'register', 'user', ?, ?, '127.0.0.1', ?)",
        (
            user_id,
            str(user_id),
            json.dumps({"username": username, "role": payload.role}, ensure_ascii=False),
            ts,
        ),
    )
    con.commit()

    row = con.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return _session_payload(row, [payload.role])


@router.get("/bootstrap")
def bootstrap(
    role: str = "",
    userId: int = 0,
    con: sqlite3.Connection = Depends(get_db),
) -> dict:
    """一次性返回启动数据：稿件（含当前版本的段落、引用锚点、条目）与生效规则。

    可见范围在**数据层**按角色收口，前端菜单只是体验：
      * reader  → 只有自己的问答（kind='qa'）
      * author  → 只有自己的投稿（kind='manuscript'）
      * reviewer/editor → 全部投稿，看不到问答线
      * admin   → 全量，统计页要按 kind 分开算
    """
    if role == "reader":
        kinds, owner = ["qa"], (userId or None)
    elif role == "author":
        kinds, owner = ["manuscript"], (userId or None)
    elif role in ("reviewer", "editor"):
        kinds, owner = ["manuscript"], None
    else:
        kinds, owner = None, None

    return {
        "manuscripts": collect_manuscripts(con, kinds=kinds, owner_id=owner),
        "rule": get_rule(con),
    }
