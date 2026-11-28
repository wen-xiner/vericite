#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""接口冒烟测试（断言版）。

用法（在 server 目录下）：
    python test_api.py

每次运行都会用一个临时数据库，不碰 server/vericite.db。
覆盖核心链路：登录 → 启动数据 → 判定校验 → 复核 → 签发拦截 → 签发 → 签发后只读。
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_db  # noqa: E402

# 必须在 import app 之前指定临时库，db.py 在连接时才读这个变量
TMP_DB = Path(tempfile.mkdtemp(prefix="vericite-test-")) / "test.db"
os.environ["VERICITE_DB"] = str(TMP_DB)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)
passed = 0


def check(cond: bool, label: str, extra: object = "") -> None:
    global passed
    if cond:
        passed += 1
        print(f"  [通过] {label}")
    else:
        print(f"  [失败] {label} {extra}")
        raise SystemExit(1)


def bootstrap() -> dict:
    return client.get("/api/bootstrap").json()


def main() -> None:
    con = build_db.build(TMP_DB)
    build_db.seed(con)
    con.close()

    print("== 登录 ==")
    r = client.post("/api/auth/login", json={"role": "reviewer"})
    check(r.status_code == 200 and r.json()["name"] == "示例核查员", "核查员登录", r.text)
    r = client.post("/api/auth/login", json={"role": "editor"})
    check(r.status_code == 200 and r.json()["name"] == "示例终审编辑", "终审编辑登录不落到兼岗账号", r.text)
    check(client.post("/api/auth/login", json={"role": "ghost"}).status_code == 404, "不存在的角色返回 404")

    print("== 启动数据 ==")
    data = bootstrap()
    ms = data["manuscripts"][0]
    check(ms["id"] == "A-0142", "稿件 ID")
    check(len(ms["paragraphs"]) == 3, "正文段落 3 段")
    check(len(ms["citations"]) == 3, "引用锚点 3 处")
    check(all("charStart" in c and "charEnd" in c for c in ms["citations"]), "锚点是结构化区间而非文本标记")
    failed = [e["no"] for e in ms["entries"] if e["parseStatus"] == "failed"]
    check(failed == [8], "解析失败条目单独列出", failed)
    e8 = next(e for e in ms["entries"] if e["no"] == 8)
    check(e8["layers"]["existence"] is None, "解析失败条目没有任何核验结论")

    print("== 签发前置 ==")
    r = client.post("/api/manuscripts/A-0142/issue", json={"action": "pass", "opinion": "同意", "by": "示例终审编辑"})
    check(r.status_code == 409, "有未定结论时拒绝签发", r.text)

    print("== 判定参数校验 ==")
    r = client.post("/api/manuscripts/A-0142/entries/31/decide", json={"state": "verified", "reason": "   "})
    check(r.status_code == 422, "理由为空被拒", r.text)
    r = client.post("/api/manuscripts/A-0142/entries/31/decide", json={"state": "whatever", "reason": "x"})
    check(r.status_code == 422, "非法状态被拒", r.text)

    print("== 复核 ==")
    r = client.post(
        "/api/manuscripts/A-0142/entries/31/decide",
        json={"state": "not_found", "reason": "放宽命中的三条标题均非同一篇。", "reviewer": "示例核查员"},
    )
    check(r.status_code == 200, "人工判定写入", r.text)
    body = r.json()
    check(body["status"] == "reviewed", "最后一条判完后稿件转待签发", body["status"])
    ms = bootstrap()["manuscripts"][0]
    e31 = next(e for e in ms["entries"] if e["no"] == 31)
    check(e31["humanState"] == "not_found" and e31["reviewer"] == "示例核查员", "人工结论与处理人落库")
    check(e31["layers"]["existence"] == "exists_variant", "机器初判未被人工结论覆盖")

    print("== 签发 ==")
    r = client.post(
        "/api/manuscripts/A-0142/issue",
        json={"action": "pass", "opinion": "报告完整，同意送外审。", "by": "示例终审编辑"},
    )
    check(r.status_code == 200, "签发成功", r.text)
    ms = bootstrap()["manuscripts"][0]
    check(ms["status"] == "issued", "稿件转已签发", ms["status"])
    check(ms["issued"]["by"] == "示例终审编辑", "签发人记录正确")

    print("== 签发后只读 ==")
    r = client.post("/api/manuscripts/A-0142/entries/3/decide", json={"state": "verified", "reason": "x"})
    check(r.status_code == 409, "已签发稿件拒绝修改条目结论", r.text)

    print("== 规则 ==")
    r = client.patch("/api/rules", json={"version": "v4", "autoPassSupportConfidence": 0.85})
    check(r.status_code == 200 and r.json()["rule"]["version"] == "v4", "阈值调整升版本", r.text)
    check(bootstrap()["rule"]["autoPassSupportConfidence"] == 0.85, "新阈值进入启动数据")

    print("== 流水 ==")
    edits = {}
    for row in client.get("/api/bootstrap").json()["manuscripts"][0]["entries"]:
        edits[row["no"]] = row
    check(edits[12]["humanState"] == "unsupported", "种子里的历史复核记录可读回")

    print(f"\n全部 {passed} 项通过")


if __name__ == "__main__":
    main()
