"""规则与阈值。

改阈值不覆盖历史：版本号变了就新起一条记录并置为生效版本，旧版本留着。
已出具的报告锁定签发时的 rule_version，事后调阈值不会改写历史结论。
"""

from __future__ import annotations

import json
import sqlite3

from fastapi import APIRouter, Depends

from ..db import get_db, now
from ..schemas import RulePatch
from ..serializers import get_rule

router = APIRouter(prefix="/api", tags=["rules"])


@router.get("/rules")
def read_rule(con: sqlite3.Connection = Depends(get_db)) -> dict:
    return {"rule": get_rule(con)}


@router.patch("/rules")
def update_rule(patch: RulePatch, con: sqlite3.Connection = Depends(get_db)) -> dict:
    current = get_rule(con)
    row = con.execute(
        "SELECT * FROM rule_versions WHERE is_active = 1 ORDER BY created_at DESC LIMIT 1"
    ).fetchone()

    changed = {k: v for k, v in patch.model_dump(exclude_none=True).items() if k != "version"}
    version = (patch.version or current.get("version") or "v1").strip()
    merged = {k: v for k, v in current.items() if k != "version"}
    merged.update(changed)

    payload = json.dumps(merged, ensure_ascii=False)
    if row and row["version"] == version:
        con.execute("UPDATE rule_versions SET config_json = ? WHERE version = ?", (payload, version))
    else:
        con.execute("UPDATE rule_versions SET is_active = 0")
        con.execute(
            "INSERT INTO rule_versions (version, config_json, note, created_by, created_at, is_active)"
            " VALUES (?, ?, ?, NULL, ?, 1)",
            (version, payload, "阈值调整", now()),
        )
    con.commit()
    return {"rule": get_rule(con)}
