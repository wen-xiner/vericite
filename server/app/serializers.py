"""把数据库的横向行拼成前端直接可用的 JSON 形状。

原则：
  * 后端只给"原始事实"——三层各自的子状态、人工复核记录、证据快照；
  * 三层到五态的推导**不在后端做**，仍然只在前端 domain/layers.js 一处实现，
    避免同一套判定逻辑出现两个版本、慢慢跑偏；
  * conclusions 表是物化结果，供服务端统计与导出使用，不参与 bootstrap。
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

STATE_CODES = ("verified", "unsupported", "misattributed", "not_found", "unverifiable")


def _in(seq: list[Any]) -> str:
    return ",".join("?" * len(seq))


def _jloads(text: str | None, default):
    if not text:
        return default
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        return default


def _query(con: sqlite3.Connection, sql: str, args: list) -> list[sqlite3.Row]:
    """空集合直接返回空，避免 IN () 语法错误。"""
    if not args:
        return []
    return con.execute(sql, args).fetchall()


def build_entry(
    row: sqlite3.Row,
    verifs: list[sqlite3.Row],
    snaps: dict[int, list[sqlite3.Row]],
    review: sqlite3.Row | None,
) -> dict:
    layers: dict[str, Any] = {
        "existence": None,
        "sourcesQueried": 0,
        "support": None,
        "trace": None,
    }
    for v in verifs:
        if v["layer"] == "existence":
            layers["existence"] = v["verdict"]
            layers["sourcesQueried"] = v["sources_queried"] or 0
        elif v["layer"] in ("support", "trace"):
            layers[v["layer"]] = {
                "verdict": v["verdict"],
                "confidence": v["confidence"] if v["confidence"] is not None else 0,
                "reason": v["reason"] or "",
            }

    # 证据取第一条带快照的层（存在性优先，因为它是硬证据）
    evidence = None
    for v in sorted(verifs, key=lambda r: 0 if r["layer"] == "existence" else 1):
        rows = snaps.get(v["id"]) or []
        if rows:
            s = rows[0]
            evidence = {
                "query": _jloads(s["request_json"], {}).get("query", ""),
                "source": s["source"],
                "fetchedAt": s["fetched_at"],
                "response": s["response_text"] or "",
                "statusCode": s["status_code"],
            }
            break

    return {
        "no": row["no"],
        "raw": row["raw_text"],
        "title": row["title"] or "",
        "authors": row["authors"] or "",
        "year": row["year"] or "",
        "venue": row["venue"] or "",
        "doi": row["doi"] or "",
        "arxivId": row["arxiv_id"] or "",
        "abstract": row["abstract"] or "",
        "parseStatus": row["parse_status"],
        "parseError": row["parse_error"] or "",
        # 是否已执行过机器核验。为 false 时前端显示「待核验」，
        # 不能混进复核队列——那是人判的活，机器还没干活。
        "verified": bool(verifs),
        "layers": layers,
        # 人工结论与机器初判分列：机器结果在 layers 里，人的在下面这几项
        "humanState": review["state"] if review else None,
        "humanReason": (review["reason"] if review else "") or "",
        "reviewer": (review["reviewer_name"] if review else "") or "",
        "decidedAt": (review["created_at"] if review else "") or "",
        "evidence": evidence,
    }


def collect_manuscripts(
    con: sqlite3.Connection,
    only_id: str | None = None,
    kinds: list[str] | None = None,
    owner_id: int | None = None,
) -> list[dict]:
    """取稿件视图。

    kinds / owner_id 是数据层的可见范围约束，不是「前端藏起来」——
    bootstrap 必须按角色传这两个参数，否则改个请求就能拿到别人的稿。
    """
    where: list[str] = []
    args: list = []
    if only_id:
        where.append("id = ?")
        args.append(only_id)
    if kinds:
        where.append(f"kind IN ({_in(list(kinds))})")
        args.extend(kinds)
    if owner_id is not None:
        where.append("owner_id = ?")
        args.append(owner_id)

    sql = "SELECT * FROM manuscripts"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY updated_at DESC"
    ms_rows = con.execute(sql, args).fetchall()
    if not ms_rows:
        return []

    ms_ids = [r["id"] for r in ms_rows]

    ver_rows = _query(
        con,
        f"SELECT * FROM manuscript_versions WHERE manuscript_id IN ({_in(ms_ids)}) ORDER BY version_no",
        ms_ids,
    )
    versions_by_ms: dict[str, list[sqlite3.Row]] = {}
    for v in ver_rows:
        versions_by_ms.setdefault(v["manuscript_id"], []).append(v)

    # 每篇稿件的"当前版本"：报告与界面都基于它
    current: dict[str, sqlite3.Row] = {}
    for r in ms_rows:
        vs = versions_by_ms.get(r["id"], [])
        if not vs:
            continue
        hit = next((v for v in vs if v["version_no"] == r["current_version_no"]), vs[-1])
        current[r["id"]] = hit

    cur_ids = [v["id"] for v in current.values()]

    para_rows = _query(
        con,
        f"SELECT * FROM manuscript_paragraphs WHERE version_id IN ({_in(cur_ids)}) ORDER BY seq",
        cur_ids,
    )
    para_by_ver: dict[int, list[sqlite3.Row]] = {}
    for p in para_rows:
        para_by_ver.setdefault(p["version_id"], []).append(p)

    cite_rows = _query(
        con,
        f"SELECT * FROM citations WHERE version_id IN ({_in(cur_ids)}) ORDER BY paragraph_seq, char_start",
        cur_ids,
    )
    cite_by_ver: dict[int, list[sqlite3.Row]] = {}
    for c in cite_rows:
        cite_by_ver.setdefault(c["version_id"], []).append(c)

    entry_rows = _query(
        con,
        f"SELECT * FROM entries WHERE version_id IN ({_in(cur_ids)}) ORDER BY no",
        cur_ids,
    )
    entries_by_ver: dict[int, list[sqlite3.Row]] = {}
    for e in entry_rows:
        entries_by_ver.setdefault(e["version_id"], []).append(e)

    task_rows = _query(
        con,
        f"SELECT * FROM verification_tasks WHERE version_id IN ({_in(cur_ids)}) ORDER BY id",
        cur_ids,
    )
    task_by_ver = {t["version_id"]: t for t in task_rows}  # 后者覆盖前者 = 最新一条

    issue_rows = _query(
        con,
        f"""SELECT i.*, u.display_name AS by_name
              FROM issuances i LEFT JOIN users u ON u.id = i.signed_by
             WHERE i.manuscript_id IN ({_in(ms_ids)})
             ORDER BY i.created_at, i.id""",
        ms_ids,
    )
    last_issue = {r["manuscript_id"]: r for r in issue_rows}

    entry_ids = [e["id"] for e in entry_rows]
    verif_rows = _query(
        con,
        f"SELECT * FROM verifications WHERE entry_id IN ({_in(entry_ids)})",
        entry_ids,
    )
    verif_by_entry: dict[int, list[sqlite3.Row]] = {}
    for v in verif_rows:
        verif_by_entry.setdefault(v["entry_id"], []).append(v)

    verif_ids = [v["id"] for v in verif_rows]
    snap_rows = _query(
        con,
        f"SELECT * FROM evidence_snapshots WHERE verification_id IN ({_in(verif_ids)}) ORDER BY fetched_at DESC",
        verif_ids,
    )
    snaps_by_verif: dict[int, list[sqlite3.Row]] = {}
    for s in snap_rows:
        snaps_by_verif.setdefault(s["verification_id"], []).append(s)

    rev_rows = _query(
        con,
        f"""SELECT r.*, u.display_name AS reviewer_name
              FROM reviews r LEFT JOIN users u ON u.id = r.reviewer_id
             WHERE r.entry_id IN ({_in(entry_ids)})
             ORDER BY r.created_at, r.id""",
        entry_ids,
    )
    review_by_entry = {r["entry_id"]: r for r in rev_rows}  # 最新一条

    out: list[dict] = []
    for r in ms_rows:
        cur = current.get(r["id"])
        vrows = versions_by_ms.get(r["id"], [])
        task = task_by_ver.get(cur["id"]) if cur else None
        iss = last_issue.get(r["id"])

        issued = None
        returned = None
        if iss:
            if iss["action"] == "pass":
                issued = {
                    "by": iss["by_name"] or "",
                    "at": iss["created_at"],
                    "conclusion": iss["conclusion"] or "",
                    "opinion": iss["opinion"] or "",
                }
            else:
                returned = {
                    "by": iss["by_name"] or "",
                    "at": iss["created_at"],
                    "opinion": iss["opinion"] or "",
                }

        entries = [
            build_entry(
                e,
                verif_by_entry.get(e["id"], []),
                snaps_by_verif,
                review_by_entry.get(e["id"]),
            )
            for e in (entries_by_ver.get(cur["id"], []) if cur else [])
        ]

        out.append(
            {
                "id": r["id"],
                "title": r["title"],
                "authors": _jloads(r["authors_json"], []),
                "ownerId": r["owner_id"],
                "demo": bool(entries),
                # manuscript 投稿稿件 / qa 读者提问。前端据此隐藏签发、上传新版本等动作
                "kind": r["kind"],
                "status": r["status"],
                "ruleVersion": r["rule_version"],
                "currentVersion": r["current_version_no"],
                "versions": [
                    {
                        "no": v["version_no"],
                        "uploadedAt": v["uploaded_at"],
                        "entryCount": v["entry_count"],
                    }
                    for v in vrows
                ],
                "issued": issued,
                "returned": returned,
                "task": {
                    "state": task["state"] if task else "idle",
                    "done": task["done"] if task else 0,
                    "total": task["total"] if task else 0,
                    "degraded": task["degraded"] if task else 0,
                    "startedAt": (task["started_at"] if task else "") or "",
                    "finishedAt": (task["finished_at"] if task else "") or "",
                },
                "paragraphs": [
                    {
                        "id": p["seq"],
                        "seq": p["seq"],
                        "heading": p["heading"] or "",
                        "text": p["text"],
                    }
                    for p in (para_by_ver.get(cur["id"], []) if cur else [])
                ],
                # 结构化引用锚点：前端按 (paragraphSeq, charStart..charEnd) 就地插角标，
                # 不依赖正文里的任何标记文本
                "citations": [
                    {
                        "entryNo": c["entry_no"],
                        "paragraphSeq": c["paragraph_seq"],
                        "charStart": c["char_start"],
                        "charEnd": c["char_end"],
                    }
                    for c in (cite_by_ver.get(cur["id"], []) if cur else [])
                ],
                "entries": entries,
            }
        )
    return out


def collect_entry(con: sqlite3.Connection, entry_id: int) -> dict | None:
    """单条目的完整视图，与 bootstrap 里的条目同构，供写操作后局部替换。"""
    row = con.execute("SELECT * FROM entries WHERE id = ?", (entry_id,)).fetchone()
    if not row:
        return None
    verifs = con.execute("SELECT * FROM verifications WHERE entry_id = ?", (entry_id,)).fetchall()
    snaps: dict[int, list[sqlite3.Row]] = {}
    if verifs:
        vids = [v["id"] for v in verifs]
        for s in con.execute(
            f"SELECT * FROM evidence_snapshots WHERE verification_id IN ({_in(vids)}) ORDER BY fetched_at DESC",
            vids,
        ).fetchall():
            snaps.setdefault(s["verification_id"], []).append(s)
    review = con.execute(
        """SELECT r.*, u.display_name AS reviewer_name
             FROM reviews r LEFT JOIN users u ON u.id = r.reviewer_id
            WHERE r.entry_id = ? ORDER BY r.created_at DESC, r.id DESC LIMIT 1""",
        (entry_id,),
    ).fetchone()
    return build_entry(row, verifs, snaps, review)


def current_version_id(con: sqlite3.Connection, ms: sqlite3.Row) -> int:
    """稿件当前版本。current_version_no 对不上时回落到最大版本号。"""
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
        raise ValueError("该稿件还没有任何版本")
    return row["id"]


def get_rule(con: sqlite3.Connection) -> dict:
    row = con.execute(
        "SELECT * FROM rule_versions WHERE is_active = 1 ORDER BY created_at DESC LIMIT 1"
    ).fetchone()
    if not row:
        return {"version": "v0"}
    cfg = _jloads(row["config_json"], {})
    return {"version": row["version"], **cfg}


def resolve_user_id(con: sqlite3.Connection, display_name: str, fallback_role: str) -> int:
    """把界面上的显示名映射回 user_id。映射不到就回落到该角色的第一个账号。"""
    if display_name:
        row = con.execute("SELECT id FROM users WHERE display_name = ?", (display_name,)).fetchone()
        if row:
            return row["id"]
    row = con.execute(
        "SELECT u.id FROM users u JOIN user_roles r ON r.user_id = u.id WHERE r.role_code = ? LIMIT 1",
        (fallback_role,),
    ).fetchone()
    if row:
        return row["id"]
    raise ValueError("数据库里没有可用的账号，先跑 build_db.py --seed")
