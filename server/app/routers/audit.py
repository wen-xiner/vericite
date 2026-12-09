"""审计日志：只读，只追加，不提供修改与删除入口。

前端原先读的是条目上的 `log` 字段，只能看到人工判定，登录、上传、签发、提问
全都不在。这里直接读 `audit_logs` 表，把整条业务链路都露出来。
"""

from __future__ import annotations

import json
import sqlite3

from fastapi import APIRouter, Depends

from ..db import get_db

router = APIRouter(prefix="/api", tags=["audit"])

ACTION_LABEL = {
    "login": "登录",
    "register": "注册",
    "upload": "上传稿件",
    "decide": "人工判定",
    "refill": "补录",
    "issue": "签发",
    "ask": "提问",
    "rule_update": "修改规则",
}

STATE_LABEL = {
    "verified": "核实无误",
    "unsupported": "存在但不支持",
    "misattributed": "归属错位",
    "not_found": "疑似不存在",
    "unverifiable": "无法核验",
    "pending": "待人工确认",
}


def _payload_summary(raw: str | None) -> str:
    """把 payload 压成一行可读文字。不把整段 JSON 糊在表格里。"""
    if not raw:
        return ""
    try:
        d = json.loads(raw)
    except (ValueError, TypeError):
        return str(raw)[:120]
    if not isinstance(d, dict):
        return str(d)[:120]

    if "state" in d:
        state = STATE_LABEL.get(d.get("state"), d.get("state"))
        bits = [f"结论 {state}"]
        if d.get("changed"):
            bits.append("改判")
        if "no" in d:
            bits.insert(0, f"条目 #{d['no']}")
        return " · ".join(bits)
    if "version" in d and "entries" in d:
        return f"第 {d['version']} 版 · {d['entries']} 条条目"
    if "action" in d and "opinion" not in d:
        return "签发通过" if d["action"] == "pass" else "退回作者"
    if "question" in d:
        return f"{d.get('question', '')[:60]}（引用 {d.get('citations', 0)} 条）"
    if "title" in d and "no" in d:
        return f"条目 #{d['no']} · {d.get('title', '')[:50]}"
    return " · ".join(f"{k}={v}" for k, v in list(d.items())[:3])[:120]


@router.get("/audit")
def list_audit(
    limit: int = 200,
    action: str = "",
    con: sqlite3.Connection = Depends(get_db),
) -> dict:
    # 条目类的 target_id 存的是 entries.id（数字），直接显示没法看。
    # 这里 join 回稿件号与条目号，表格里显示成 A-0142#12 这种可读标识。
    sql = """SELECT a.id, a.user_id, a.action, a.target_type, a.target_id,
                    a.payload_json, a.ip, a.created_at, u.display_name AS user_name,
                    e.no AS entry_no, mv.manuscript_id AS entry_ms
               FROM audit_logs a
               LEFT JOIN users u ON u.id = a.user_id
               LEFT JOIN entries e
                      ON a.target_type = 'entry' AND e.id = CAST(a.target_id AS INTEGER)
               LEFT JOIN manuscript_versions mv ON mv.id = e.version_id"""
    args: list = []
    if action:
        sql += " WHERE a.action = ?"
        args.append(action)
    sql += " ORDER BY a.created_at DESC, a.id DESC LIMIT ?"
    args.append(max(1, min(limit, 1000)))

    rows = con.execute(sql, args).fetchall()
    out = []
    for r in rows:
        if r["entry_ms"]:
            target = f"{r['entry_ms']}#{r['entry_no']}"
        else:
            target = r["target_id"] or ""
        out.append(
            {
                "id": r["id"],
                "at": r["created_at"],
                "action": r["action"],
                "actionLabel": ACTION_LABEL.get(r["action"], r["action"]),
                "user": r["user_name"] or "—",
                "targetType": r["target_type"] or "",
                "targetId": target,
                "detail": _payload_summary(r["payload_json"]),
                "ip": r["ip"] or "",
            }
        )
    return {"logs": out}
