"""稿件上传与解析。

上传 → 解析 → 落库在一个请求里同步完成。稿件通常几万字，规则解析在百毫秒级，
为了它单独做一套异步任务队列不划算；等真出现大文件再拆。

解析出的条目一律落库：能拆出字段的进核验流程，拆不出的标 parse_status=failed
进待补录清单——不静默丢弃，也不假装它通过了。
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from ..db import get_db, now
from ..parser import parse_docx
from ..serializers import collect_manuscripts, resolve_user_id

router = APIRouter(prefix="/api/manuscripts", tags=["upload"])

UPLOAD_DIR = Path(__file__).resolve().parents[2] / "uploads"
MAX_BYTES = 20 * 1024 * 1024


def _next_id(con: sqlite3.Connection) -> str:
    biggest = 0
    for (mid,) in con.execute("SELECT id FROM manuscripts"):
        m = re.fullmatch(r"A-(\d+)", mid or "")
        if m:
            biggest = max(biggest, int(m.group(1)))
    return f"A-{biggest + 1:04d}"


@router.post("/upload")
def upload_manuscript(
    file: UploadFile = File(...),
    title: str = Form(""),
    author: str = Form(""),
    con: sqlite3.Connection = Depends(get_db),
) -> dict:
    # 用同步 def 而不是 async：解析与写库都是阻塞操作，交给 FastAPI 的线程池跑，
    # 既不堵事件循环，也让依赖注入与路由处在同一线程（sqlite 连接不跨线程更稳）。
    suffix = Path(file.filename or "").suffix.lower()
    if suffix == ".pdf":
        raise HTTPException(
            status_code=415,
            detail="暂不支持 PDF：PDF 里的段落边界与著录格式难以稳定还原，请上传 Word 文档",
        )
    if suffix != ".docx":
        raise HTTPException(status_code=415, detail=f"只支持 .docx 文件，收到 {suffix or '未知格式'}")

    data = file.file.read()
    if not data:
        raise HTTPException(status_code=422, detail="文件为空")
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="文件超过 20MB")

    ms_id = _next_id(con)
    folder = UPLOAD_DIR / ms_id
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"v1{suffix}"
    dest.write_bytes(data)

    # 先解析，解析不出条目就别建记录——库里不留空壳稿件
    try:
        parsed = parse_docx(dest)
    except Exception as exc:  # docx 结构损坏等
        dest.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=f"文档无法解析：{exc}") from exc

    if not parsed.entries:
        dest.unlink(missing_ok=True)
        raise HTTPException(
            status_code=422,
            detail="没有识别到参考文献条目，请确认文末有「参考文献」小节，且条目为常见著录格式",
        )

    ts = now()
    rule_row = con.execute("SELECT version FROM rule_versions WHERE is_active = 1 LIMIT 1").fetchone()
    rule_version = rule_row["version"] if rule_row else "v1"
    owner_id = resolve_user_id(con, author, "author")
    display_title = title.strip() or parsed.entries[0]["title"] or "未命名稿件"

    try:
        con.execute(
            """INSERT INTO manuscripts (id, title, authors_json, owner_id, status, rule_version,
                                        current_version_no, created_at, updated_at)
               VALUES (?, ?, ?, ?, 'uploaded', ?, 1, ?, ?)""",
            (ms_id, display_title, json.dumps([author] if author.strip() else [], ensure_ascii=False),
             owner_id, rule_version, ts, ts),
        )
        cur = con.execute(
            """INSERT INTO manuscript_versions (manuscript_id, version_no, file_name, file_sha256,
                                                entry_count, uploaded_at, uploaded_by)
               VALUES (?, 1, ?, ?, ?, ?, ?)""",
            (ms_id, file.filename or dest.name, hashlib.sha256(data).hexdigest(),
             len(parsed.entries), ts, owner_id),
        )
        version_id = cur.lastrowid

        con.executemany(
            "INSERT INTO manuscript_paragraphs (version_id, seq, heading, text) VALUES (?, ?, ?, ?)",
            [(version_id, p["seq"], p["heading"], p["text"]) for p in parsed.paragraphs],
        )

        for e in parsed.entries:
            con.execute(
                """INSERT INTO entries (version_id, no, raw_text, title, authors, year, venue, doi,
                                        arxiv_id, parse_status, parse_error, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (version_id, e["no"], e["raw"], e["title"], e["authors"], e["year"], e["venue"],
                 e["doi"], e["arxiv_id"], e["status"], e["error"], ts),
            )

        # 同一条目在同一位置被重复标记时只留一条
        con.executemany(
            """INSERT OR IGNORE INTO citations (version_id, entry_no, paragraph_seq, char_start, char_end)
               VALUES (?, ?, ?, ?, ?)""",
            [(version_id, c["entryNo"], c["paragraphSeq"], c["charStart"], c["charEnd"]) for c in parsed.citations],
        )

        con.execute(
            "INSERT INTO audit_logs (user_id, action, target_type, target_id, payload_json, ip, created_at)"
            " VALUES (?, 'upload', 'manuscript', ?, ?, '127.0.0.1', ?)",
            (owner_id, ms_id, json.dumps({"file": file.filename, "entries": len(parsed.entries)}, ensure_ascii=False), ts),
        )
        con.commit()
    except Exception:
        con.rollback()
        dest.unlink(missing_ok=True)
        raise

    return {
        "manuscript": collect_manuscripts(con, ms_id)[0],
        "parse": {
            "total": len(parsed.entries),
            "ok": parsed.ok_count,
            "failed": parsed.failed_count,
            "paragraphs": len(parsed.paragraphs),
            "citations": len(parsed.citations),
            "warnings": parsed.warnings,
            "failedEntries": [
                {"no": e["no"], "reason": e["error"]}
                for e in parsed.entries
                if e["status"] != "ok"
            ],
        },
    }
