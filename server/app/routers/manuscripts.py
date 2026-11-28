"""稿件相关的写操作：人工判定、补录、签发。

三条约束必须由服务端守住（前端拦只是体验，不是约束）：
  1. 判定理由必填——报告里每条结论都要有人负责；
  2. 报告有未定结论时不允许签发；
  3. 已签发的稿件不接受新的判定写入。
"""

from __future__ import annotations

import json
import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from ..db import get_db, now
from ..schemas import DecideIn, IssueIn, RefillIn
from ..serializers import collect_entry, resolve_user_id

router = APIRouter(prefix="/api/manuscripts", tags=["manuscripts"])


def _ms_or_404(con: sqlite3.Connection, ms_id: str) -> sqlite3.Row:
    row = con.execute("SELECT * FROM manuscripts WHERE id = ?", (ms_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="稿件不存在")
    return row


def _current_version_id(con: sqlite3.Connection, ms: sqlite3.Row) -> int:
    row = con.execute(
        "SELECT id FROM manuscript_versions WHERE manuscript_id = ? AND version_no = ?",
        (ms["id"], ms["current_version_no"]),
    ).fetchone()
    if not row:
        row = con.execute(
            "SELECT id FROM manuscript_versions WHERE manuscript_id = ? ORDER BY version_no DESC LIMIT 1",
            (ms["id"],),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=409, detail="该稿件还没有任何版本")
    return row["id"]


def _entry_or_404(con: sqlite3.Connection, version_id: int, no: int) -> sqlite3.Row:
    row = con.execute(
        "SELECT * FROM entries WHERE version_id = ? AND no = ?", (version_id, no)
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"条目 #{no} 不存在")
    return row


def _pending_count(con: sqlite3.Connection, version_id: int) -> int:
    return con.execute(
        """SELECT COUNT(*) FROM conclusions c JOIN entries e ON e.id = c.entry_id
            WHERE e.version_id = ? AND (c.final_state IS NULL OR c.final_state = '')""",
        (version_id,),
    ).fetchone()[0]


def _recompute_status(con: sqlite3.Connection, ms_id: str) -> str:
    ms = con.execute("SELECT * FROM manuscripts WHERE id = ?", (ms_id,)).fetchone()
    if not ms:
        return ""
    if ms["status"] == "issued":
        return ms["status"]
    version_id = _current_version_id(con, ms)
    status = "reviewing" if _pending_count(con, version_id) else "reviewed"
    con.execute("UPDATE manuscripts SET status = ?, updated_at = ? WHERE id = ?", (status, now(), ms_id))
    return status


def _audit(con: sqlite3.Connection, user_id: int, action: str, target_type: str, target_id, payload: dict) -> None:
    con.execute(
        "INSERT INTO audit_logs (user_id, action, target_type, target_id, payload_json, ip, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (user_id, action, target_type, str(target_id), json.dumps(payload, ensure_ascii=False), "127.0.0.1", now()),
    )


def _assert_not_issued(ms: sqlite3.Row) -> None:
    if ms["status"] == "issued":
        raise HTTPException(status_code=409, detail="稿件已签发，不能修改条目结论")


@router.post("/{ms_id}/entries/{no}/decide")
def decide(ms_id: str, no: int, payload: DecideIn, con: sqlite3.Connection = Depends(get_db)) -> dict:
    ms = _ms_or_404(con, ms_id)
    _assert_not_issued(ms)
    version_id = _current_version_id(con, ms)
    entry = _entry_or_404(con, version_id, no)

    user_id = resolve_user_id(con, payload.reviewer, "reviewer")
    concl = con.execute("SELECT * FROM conclusions WHERE entry_id = ?", (entry["id"],)).fetchone()
    machine_state = concl["machine_state"] if concl else None
    ts = now()
    changed = 1 if machine_state and machine_state != payload.state else 0

    # 复核流水只追加，原判定单独记，供改判统计
    con.execute(
        "INSERT INTO reviews (entry_id, reviewer_id, state, original_state, reason, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (entry["id"], user_id, payload.state, machine_state, payload.reason, ts),
    )
    con.execute(
        """INSERT INTO conclusions (entry_id, machine_state, final_state, origin, decided_by, decided_at, reason, rule_version, changed)
           VALUES (?, ?, ?, 'human', ?, ?, ?, ?, ?)
           ON CONFLICT(entry_id) DO UPDATE SET
             final_state = excluded.final_state,
             origin = 'human',
             decided_by = excluded.decided_by,
             decided_at = excluded.decided_at,
             reason = excluded.reason,
             changed = excluded.changed""",
        (entry["id"], machine_state, payload.state, user_id, ts, payload.reason, ms["rule_version"], changed),
    )
    _audit(con, user_id, "decide", "entry", entry["id"], {"no": no, "state": payload.state, "changed": bool(changed)})

    status = _recompute_status(con, ms_id)
    con.commit()
    return {
        "entry": collect_entry(con, entry["id"]),
        "decidedAt": ts,
        "status": status,
        "changed": bool(changed),
    }


@router.post("/{ms_id}/entries/{no}/refill")
def refill(ms_id: str, no: int, payload: RefillIn, con: sqlite3.Connection = Depends(get_db)) -> dict:
    ms = _ms_or_404(con, ms_id)
    _assert_not_issued(ms)
    version_id = _current_version_id(con, ms)
    entry = _entry_or_404(con, version_id, no)

    p = payload.patch
    if not p.title or not p.authors:
        raise HTTPException(status_code=422, detail="标题与作者必填")

    con.execute(
        """UPDATE entries SET title = ?, authors = ?, year = ?, venue = ?, doi = ?, arxiv_id = ?,
                  parse_status = 'ok', parse_error = ''
            WHERE id = ?""",
        (p.title, p.authors, p.year, p.venue, p.doi, p.arxivId, entry["id"]),
    )
    # 旧核验结论作废：字段变了，之前的判定不再对应同一份材料
    con.execute("DELETE FROM verifications WHERE entry_id = ?", (entry["id"],))
    con.execute(
        """INSERT INTO conclusions (entry_id, machine_state, final_state, origin, rule_version, changed)
           VALUES (?, NULL, NULL, NULL, ?, 0)
           ON CONFLICT(entry_id) DO UPDATE SET
             machine_state = NULL, final_state = NULL, origin = NULL,
             decided_by = NULL, decided_at = NULL, reason = NULL, changed = 0""",
        (entry["id"], ms["rule_version"]),
    )

    user_id = resolve_user_id(con, "", "reviewer")
    _audit(con, user_id, "refill", "entry", entry["id"], {"no": no, "title": p.title})

    # 补录后要重新核验，状态回到 verifying
    con.execute("UPDATE manuscripts SET status = 'verifying', updated_at = ? WHERE id = ?", (now(), ms_id))
    con.commit()
    return {"entry": collect_entry(con, entry["id"]), "status": "verifying"}


@router.post("/{ms_id}/issue")
def issue(ms_id: str, payload: IssueIn, con: sqlite3.Connection = Depends(get_db)) -> dict:
    ms = _ms_or_404(con, ms_id)
    version_id = _current_version_id(con, ms)

    if payload.action == "pass":
        pending = _pending_count(con, version_id)
        if pending:
            raise HTTPException(status_code=409, detail=f"尚有 {pending} 条待人工确认，结论不完整，不能签发")
        if not payload.opinion.strip():
            raise HTTPException(status_code=422, detail="签发需要填写意见")

    user_id = resolve_user_id(con, payload.by, "editor")
    ts = now()
    conclusion = "同意送外审" if payload.action == "pass" else None
    con.execute(
        """INSERT INTO issuances (manuscript_id, version_id, action, conclusion, opinion, signed_by, rule_version, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (ms_id, version_id, payload.action, conclusion, payload.opinion.strip(), user_id, ms["rule_version"], ts),
    )
    status = "issued" if payload.action == "pass" else "reviewing"
    con.execute("UPDATE manuscripts SET status = ?, updated_at = ? WHERE id = ?", (status, now(), ms_id))
    _audit(con, user_id, "issue", "manuscript", ms_id, {"action": payload.action})

    signer = con.execute("SELECT display_name FROM users WHERE id = ?", (user_id,)).fetchone()["display_name"]
    con.commit()

    record = {"by": signer, "at": ts, "opinion": payload.opinion.strip(), "action": payload.action}
    return {
        "record": record,
        "status": status,
        "issued": {"by": signer, "at": ts, "conclusion": conclusion, "opinion": record["opinion"]}
        if payload.action == "pass"
        else None,
        "returned": None if payload.action == "pass" else {"by": signer, "at": ts, "opinion": record["opinion"]},
    }
