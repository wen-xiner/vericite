"""登录与启动数据。

骨架阶段的鉴权边界：这里只按角色返回一个账号，不校验密码。
真实实现要换成 POST /api/auth/login(username, password) → 签发 token，
后续所有接口用 Depends(require_role(...)) 校验，前端把 token 放进 Authorization。
在那个之前，任何"前端藏起来"的权限都不算权限。
"""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from ..db import get_db
from ..schemas import LoginIn
from ..serializers import collect_manuscripts, get_rule

router = APIRouter(prefix="/api", tags=["bootstrap"])


@router.post("/auth/login")
def login(payload: LoginIn, con: sqlite3.Connection = Depends(get_db)) -> dict:
    # 优先取「只拥有这一个角色」的账号，其次才是兼岗的。
    # 否则 editor 会命中同时具备核查权限的那个兼岗账号，撞出错误身份。
    row = con.execute(
        """SELECT u.id, u.display_name,
                  (SELECT COUNT(*) FROM user_roles r2 WHERE r2.user_id = u.id) AS role_count
             FROM users u JOIN user_roles r ON r.user_id = u.id
            WHERE r.role_code = ?
            ORDER BY role_count ASC, u.id
            LIMIT 1""",
        (payload.role,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"没有角色为 {payload.role} 的账号")
    return {"role": payload.role, "name": row["display_name"], "userId": row["id"]}


@router.get("/bootstrap")
def bootstrap(con: sqlite3.Connection = Depends(get_db)) -> dict:
    """一次性返回启动数据：稿件（含当前版本的段落、引用锚点、条目）与生效规则。

    单机部署、稿件量几十篇，全量返回比每页各自请求简单。数据量涨上来后再分页。
    """
    return {"manuscripts": collect_manuscripts(con), "rule": get_rule(con)}
