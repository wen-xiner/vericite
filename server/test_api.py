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
import time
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


def make_docx(path: Path) -> None:
    """现场生成一份测试稿件，测试不依赖外部文件。"""
    from docx import Document

    doc = Document()
    doc.add_heading("解析测试稿件", 0)
    doc.add_paragraph("摘要：用于测试解析链路的样例文本。")
    doc.add_paragraph("1 引言")
    doc.add_paragraph("检索增强生成缓解了时效性问题[3]，并在开放域问答上取得收益[7]。")
    doc.add_paragraph("2 相关工作")
    doc.add_paragraph("幻觉主要来源于语义鸿沟[12]，在长文档下更显著[1,2]。")
    doc.add_paragraph("自反思机制被用于压缩差距[5]，但缺乏评估[6]。")
    doc.add_paragraph("参考文献")
    for line in [
        "[1] Guu K, Lee K, Tung Z, et al. REALM: Retrieval-Augmented Language Model Pre-Training. In: ICML, 2020, 6893-6902.",
        "[2] Karpukhin V, Oguz B, Min S, et al. Dense Passage Retrieval for Open-Domain Question Answering. In: EMNLP, 2020.",
        "[3] Lewis P, Perez E, Piktus A, et al. Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks. In: NeurIPS, 2020.",
        "[7] Gao Y, Xiong Y, Gao X, et al. Retrieval-Augmented Generation for Large Language Models: A Survey. arXiv:2312.10997, 2023.",
        "[12] Zhang H, Liu Q. Long-context Retrieval Degradation in Retrieval-Augmented Generation. arXiv:2409.12345, 2024.",
        "[5] 内部技术报告. 检索噪声下的自反思鲁棒性评估.",
        "[6] 王某某. 面向中文的检索增强问答系统研究[D]. 2023.",
    ]:
        doc.add_paragraph(line)
    doc.save(str(path))


def main() -> None:
    con = build_db.build(TMP_DB)
    build_db.seed(con)
    con.close()

    print("== 登录与注册 ==")
    r = client.post("/api/auth/login", json={"username": "example_reviewer", "password": "demo1234"})
    check(r.status_code == 200 and r.json()["name"] == "示例核查员", "核查员登录", r.text)
    check(r.json()["role"] == "reviewer", "兼岗账号默认取先授的角色", r.json())
    r = client.post("/api/auth/login", json={"username": "example_editor", "password": "demo1234"})
    check(r.status_code == 200 and r.json()["name"] == "示例终审编辑", "终审编辑登录", r.text)
    r = client.post("/api/auth/login", json={"username": "example_reviewer", "password": "wrong-pass"})
    check(r.status_code == 401, "密码错误返回 401", r.status_code)
    r = client.post("/api/auth/login", json={"username": "nobody", "password": "demo1234"})
    check(r.status_code == 401, "账号不存在也返回 401，不暴露用户是否存在", r.status_code)

    r = client.post(
        "/api/auth/register",
        json={"username": "tester_01", "password": "pass1234", "displayName": "测试读者", "role": "reader"},
    )
    check(r.status_code == 200 and r.json()["role"] == "reader", "注册读者成功", r.text)
    new_uid = r.json()["userId"]
    r = client.post(
        "/api/auth/register",
        json={"username": "tester_01", "password": "pass1234", "role": "author"},
    )
    check(r.status_code == 409, "用户名重复被拒", r.status_code)
    r = client.post(
        "/api/auth/register",
        json={"username": "tester_02", "password": "123", "role": "author"},
    )
    check(r.status_code == 422, "密码过短被拒", r.status_code)
    r = client.post(
        "/api/auth/register",
        json={"username": "tester_03", "password": "pass1234", "role": "admin"},
    )
    check(r.status_code == 422, "自助注册不允许选管理员", r.status_code)
    r = client.post("/api/auth/login", json={"username": "tester_01", "password": "pass1234"})
    check(r.status_code == 200 and r.json()["userId"] == new_uid, "新注册账号可登录", r.text)

    print("== 启动数据 ==")
    data = bootstrap()
    ms = data["manuscripts"][0]
    check(ms["id"] == "A-0142", "稿件 ID")
    check(len(ms["paragraphs"]) == 3, "正文段落 3 段")
    check(len(ms["citations"]) == 5, "引用锚点 5 处", len(ms["citations"]))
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

    print("== 上传与解析 ==")
    docx_path = TMP_DB.parent / "稿件.docx"
    make_docx(docx_path)
    with docx_path.open("rb") as fh:
        r = client.post(
            "/api/manuscripts/upload",
            files={"file": (docx_path.name, fh, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            data={"title": "解析测试稿件", "author": "示例作者"},
        )
    check(r.status_code == 200, "上传并解析成功", r.text[:200])
    up = r.json()
    msp, parse = up["manuscript"], up["parse"]
    check(parse["total"] == 7, "抽出 7 条条目", parse["total"])
    check(parse["failed"] == 1, "缺年份的那条被判失败", parse["failed"])
    check(parse["citations"] == 7, "正文引用位置 7 处", parse["citations"])
    check(msp["status"] == "uploaded", "新稿件状态为待核验", msp["status"])
    check(all(e["verified"] is False for e in msp["entries"]), "条目一律标为未核验")
    check(all(e["parseStatus"] == "failed" or e["title"] for e in msp["entries"]), "成功条目都有题名")
    titles = [p["heading"] for p in msp["paragraphs"] if p["text"] == ""]
    check(any("引言" in h for h in titles), "章节标题被识别为标题段", titles)
    no5 = next(e for e in msp["entries"] if e["no"] == 5)
    check(no5["parseError"].startswith("缺少年份"), "失败原因写清", no5["parseError"])

    r = client.post(
        "/api/manuscripts/upload",
        files={"file": ("x.pdf", b"%PDF-1.4", "application/pdf")},
        data={"title": "t"},
    )
    check(r.status_code == 415, "PDF 明确拒绝而不是静默失败", r.status_code)

    print("== 核验任务（离线模式，不联网不调模型）==")
    new_id = msp["id"]
    r = client.post(f"/api/manuscripts/{new_id}/verify", json={"remote": False, "useLlm": False})
    check(r.status_code == 200, "发起核验成功", r.text[:200])
    tid = r.json()["taskId"]
    task = {}
    for _ in range(50):
        time.sleep(0.2)
        task = client.get(f"/api/tasks/{tid}").json()
        if task["state"] in ("done", "failed"):
            break
    check(task["state"] == "done", "离线模式也能跑完，不卡在重试", task["state"])
    check(task["done"] == task["total"], "进度走满", (task["done"], task["total"]))
    check(task["degraded"] == task["total"], "离线时全部标未核验，不硬猜", task["degraded"])

    ms_new = next(m for m in client.get("/api/bootstrap").json()["manuscripts"] if m["id"] == new_id)
    check(all(e["verified"] for e in ms_new["entries"] if e["parseStatus"] == "ok"), "条目已标记为核验过")
    check(
        all(e["layers"]["existence"] == "unverified" for e in ms_new["entries"] if e["parseStatus"] == "ok"),
        "第一层结论如实记为未核验",
    )
    check(ms_new["status"] == "reviewing", "核验后进入复核态", ms_new["status"])

    r = client.post("/api/manuscripts/A-0142/verify", json={"remote": False, "useLlm": False})
    check(r.status_code == 409, "已签发稿件拒绝重跑核验", r.status_code)

    print("== 问答（读者线）：只验参数与空库，不加载检索器、不调模型 ==")
    r = client.post("/api/ask", json={"question": "a"})
    check(r.status_code == 422, "问题过短被拒，不会去加载模型", r.status_code)

    r = client.get("/api/qa")
    check(r.status_code == 200 and r.json()["sessions"] == [], "问答列表初始为空", r.text[:120])

    r = client.get("/api/qa/9999")
    check(r.status_code == 404, "不存在的问答记录返回 404", r.status_code)

    ms_a = next(m for m in bootstrap()["manuscripts"] if m["id"] == "A-0142")
    check(ms_a["kind"] == "manuscript", "稿件带 kind 字段，投稿线为 manuscript", ms_a.get("kind"))

    print("== 可见范围与审计 ==")
    r = client.get("/api/bootstrap?role=reviewer&userId=2")
    check(
        all(m["kind"] == "manuscript" for m in r.json()["manuscripts"]),
        "核查员看不到问答线",
        [m["kind"] for m in r.json()["manuscripts"]],
    )
    r = client.get("/api/bootstrap?role=author&userId=1")
    check(
        all(m["ownerId"] == 1 for m in r.json()["manuscripts"]),
        "作者只能拿到自己的稿件",
        [m["ownerId"] for m in r.json()["manuscripts"]],
    )
    r = client.get("/api/audit")
    check(
        r.status_code == 200 and isinstance(r.json().get("logs"), list),
        "审计日志接口可用",
        r.status_code,
    )

    print(f"\n全部 {passed} 项通过")


if __name__ == "__main__":
    main()
