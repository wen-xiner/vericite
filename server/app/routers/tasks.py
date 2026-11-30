"""核验任务的发起与进度查询。

任务在后台线程跑，接口立刻返回；前端轮询 /api/tasks/{id} 看进度。
这样核验跑几十秒也不会把 HTTP 请求挂死，页面还能正常离开再回来。
"""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..db import get_db
from ..serializers import current_version_id
from ..verifier import DEPS_ERROR, DEPS_READY, start_verification

router = APIRouter(prefix="/api", tags=["tasks"])


class VerifyIn(BaseModel):
    # 默认都开；离线演示时把 remote 关掉，就只用本地语料判存在性
    remote: bool = True
    useLlm: bool = True


def _task_payload(row: sqlite3.Row) -> dict:
    return {
        "taskId": row["id"],
        "state": row["state"],
        "done": row["done"],
        "total": row["total"],
        "degraded": row["degraded"],
        "startedAt": row["started_at"] or "",
        "finishedAt": row["finished_at"] or "",
        "error": row["error"] or "",
    }


@router.post("/manuscripts/{ms_id}/verify")
def verify(ms_id: str, payload: VerifyIn | None = None, con: sqlite3.Connection = Depends(get_db)) -> dict:
    if not DEPS_READY:
        raise HTTPException(status_code=503, detail=f"核验依赖未就绪：{DEPS_ERROR}")

    ms = con.execute("SELECT * FROM manuscripts WHERE id = ?", (ms_id,)).fetchone()
    if not ms:
        raise HTTPException(status_code=404, detail="稿件不存在")
    if ms["status"] == "issued":
        raise HTTPException(status_code=409, detail="稿件已签发，不再重跑核验")

    version_id = current_version_id(con, ms)
    opts = payload or VerifyIn()

    # 已核验过的条目：允许重跑（会覆盖结论），但要说清楚这一点
    try:
        info = start_verification(con, ms_id, version_id, remote=opts.remote, use_llm=opts.useLlm)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return {**info, "manuscriptId": ms_id}


@router.get("/tasks/{task_id}")
def read_task(task_id: int, con: sqlite3.Connection = Depends(get_db)) -> dict:
    row = con.execute("SELECT * FROM verification_tasks WHERE id = ?", (task_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="任务不存在")
    payload = _task_payload(row)

    # 完成时带上结论分布，前端不用再等一次 bootstrap 就能给反馈
    if row["state"] == "done":
        dist = con.execute(
            """SELECT v.verdict, COUNT(*) AS n
                 FROM verifications v
                 JOIN entries e ON e.id = v.entry_id
                WHERE e.version_id = ? AND v.layer = 'existence'
                GROUP BY v.verdict""",
            (row["version_id"],),
        ).fetchall()
        payload["existence"] = {r["verdict"] or "unknown": r["n"] for r in dist}
    return payload


@router.get("/manuscripts/{ms_id}/tasks")
def list_tasks(ms_id: str, con: sqlite3.Connection = Depends(get_db)) -> dict:
    ms = con.execute("SELECT * FROM manuscripts WHERE id = ?", (ms_id,)).fetchone()
    if not ms:
        raise HTTPException(status_code=404, detail="稿件不存在")
    version_id = current_version_id(con, ms)
    rows = con.execute(
        "SELECT * FROM verification_tasks WHERE version_id = ? ORDER BY id DESC LIMIT 10",
        (version_id,),
    ).fetchall()
    return {"tasks": [_task_payload(r) for r in rows]}
