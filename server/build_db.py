#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""建库脚本：按 schema.sql 生成 SQLite 库，可选灌一份演示数据。

用法:
    python server/build_db.py                 # 只建空表
    python server/build_db.py --seed          # 建表 + 灌演示数据（A-0142）
    python server/build_db.py --check         # 建完后跑一组校验查询

设计说明:
  * 建表用纯 SQL（schema.sql），不引 ORM —— 表结构要能直接贴进论文，也便于人工 review；
  * 演示数据的字段名与前端 web/src/mock/manuscripts.js 保持一致，接后端时能逐字段对上；
  * 演示密码统一为 demo1234，仅为跑通登录，不要用于任何真实部署。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCHEMA = ROOT / "schema.sql"
DEFAULT_DB = ROOT / "vericite.db"

DEMO_PASSWORD = "demo1234"
DEMO_SALT = "9f2c1b7a4e6d8035"


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def hash_password(password: str, salt: str) -> str:
    """与后端登录校验保持同一算法；换实现时要同步改两边。"""
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), 120_000).hex()


def build(db_path: Path) -> sqlite3.Connection:
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(db_path)
    con.executescript(SCHEMA.read_text(encoding="utf-8"))
    con.execute("PRAGMA foreign_keys = ON")
    return con


def seed(con: sqlite3.Connection) -> None:
    ts = now()
    pwd = hash_password(DEMO_PASSWORD, DEMO_SALT)

    # ---- 账号与角色 ----
    con.executemany(
        "INSERT INTO roles (code, name) VALUES (?, ?)",
        [
            ("author", "作者"),
            ("reviewer", "核查员"),
            ("editor", "终审编辑"),
            ("admin", "系统管理员"),
            ("reader", "读者/研究者"),
        ],
    )
    users = [
        ("example_author", "示例作者", "author"),
        ("example_reviewer", "示例核查员", "reviewer"),
        ("example_editor", "示例终审编辑", "editor"),
        ("example_admin", "示例管理员", "admin"),
        ("example_reader", "示例读者", "reader"),
    ]
    for i, (uname, dname, role) in enumerate(users, start=1):
        con.execute(
            "INSERT INTO users (id, username, display_name, password_hash, password_salt, is_active, created_at)"
            " VALUES (?, ?, ?, ?, ?, 1, ?)",
            (i, uname, dname, pwd, DEMO_SALT, ts),
        )
        con.execute("INSERT INTO user_roles (user_id, role_code) VALUES (?, ?)", (i, role))
    # 兼岗示例：核查员同时具备终审权限
    con.execute("INSERT INTO user_roles (user_id, role_code) VALUES (2, 'editor')")

    # ---- 规则版本 ----
    con.execute(
        "INSERT INTO rule_versions (version, config_json, note, created_by, created_at, is_active)"
        " VALUES (?, ?, ?, ?, ?, 1)",
        (
            "v3",
            json.dumps(
                {
                    "autoPassSupportConfidence": 0.8,
                    "autoPassTraceConfidence": 0.75,
                    "minSourcesForNotFound": 2,
                },
                ensure_ascii=False,
            ),
            "初始规则",
            4,
            ts,
        ),
    )

    # ---- 稿件与版本 ----
    con.execute(
        "INSERT INTO manuscripts (id, title, authors_json, owner_id, status, kind,"
        " rule_version, current_version_no, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "A-0142",
            "检索增强生成中的引用可靠性",
            json.dumps(["作者一", "作者二"], ensure_ascii=False),
            1,
            "reviewing",
            "manuscript",
            "v3",
            2,
            "2026-11-24 09:12:00",
            ts,
        ),
    )
    con.executemany(
        "INSERT INTO manuscript_versions (id, manuscript_id, version_no, file_name, entry_count, uploaded_at, uploaded_by)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (1, "A-0142", 1, "A-0142-v1.docx", 46, "2026-11-24 09:12:00", 1),
            (2, "A-0142", 2, "A-0142-v2.docx", 12, "2026-11-27 15:40:00", 1),
        ],
    )

    # ---- 正文段落（v2）----
    # 文本是纯文本，不带任何引用标记；引用位置全部由 citations 表给。
    # 这里的文本与 web/src/mock/manuscripts.js 保持一致，偏移也一并核对过。
    paras = [
        (1, 1, "3.1 检索增强的基本形态", "检索增强生成把外部知识引入生成过程，缓解了参数化记忆的时效性问题。"),
        (2, 2, "3.2 幻觉的成因", "引入检索并不消除幻觉，只是把错误来源从参数化记忆转移到上下文。RAG 系统的幻觉主要来源于检索结果与生成器之间的语义鸿沟，该问题在长文档场景下更为显著。"),
        (3, 3, "3.3 自我修正的边界", "自反思与自我修正机制被用于压缩这一差距，但其在检索噪声下的鲁棒性仍缺乏系统评估。另有工作把该差距归因于解码策略，并主张在训练阶段引入引用约束。"),
    ]
    con.executemany(
        "INSERT INTO manuscript_paragraphs (id, version_id, seq, heading, text) VALUES (?, 2, ?, ?, ?)",
        paras,
    )

    # ---- 条目（v2）----
    entries = [
        (1, 3, "Lewis P, et al. Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks. NeurIPS, 2020.",
         "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks", "Lewis et al.", "2020", "NeurIPS", None, "2005.11401",
         "Large pre-trained language models store factual knowledge in their parameters, but their ability to access and "
         "precisely manipulate that knowledge is limited. We explore RAG models which combine parametric and non-parametric "
         "memory for language generation.", "ok", None),
        (2, 12, "Gao Y, et al. Retrieval-Augmented Generation for Large Language Models: A Survey. arXiv:2312.10997, 2023.",
         "Retrieval-Augmented Generation for Large Language Models: A Survey", "Gao et al.", "2023", "arXiv", None, "2312.10997",
         "This survey reviews the paradigms of RAG, including naive, advanced and modular approaches, and summarizes "
         "evaluation methods and open challenges.", "ok", None),
        (3, 18, "Zhang H, Liu Q. Long-context Retrieval Degradation in Retrieval-Augmented Generation. arXiv:2409.xxxxx, 2024.",
         "Long-context Retrieval Degradation in Retrieval-Augmented Generation", "Zhang & Liu", "2024", "arXiv", None, "2409.xxxxx",
         None, "ok", None),
        (4, 8, "Karpukhin V, et al. Dense Passage Retrieval for Open-Domain Question Answering. EMNLP, 2020.",
         None, None, None, None, None, None, None, "failed", "著录格式缺少年份与会议名，规则未能切分"),
        (5, 31, "Liu Y, et al. Training with Citation Constraints for Faithful Generation. arXiv:2411.xxxxx, 2024.",
         "Training with Citation Constraints for Faithful Generation", "Liu et al.", "2024", "arXiv", None, "2411.xxxxx",
         None, "ok", None),
        (6, 24, "内部技术报告. 检索噪声下的自反思鲁棒性评估. 2024.",
         "检索噪声下的自反思鲁棒性评估", "未署名", "2024", "内部报告", None, None,
         None, "ok", None),
    ]
    for eid, no, raw, title, authors, year, venue, doi, aid, abstract, status, err in entries:
        con.execute(
            "INSERT INTO entries (id, version_id, no, raw_text, title, authors, year, venue, doi, arxiv_id,"
            " abstract, parse_status, parse_error, created_at) VALUES (?, 2, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (eid, no, raw, title, authors, year, venue, doi, aid, abstract, status, err, ts),
        )

    # ---- 引用位置 ----
    # 偏移是相对整段的 UTF-16 下标，零宽（start == end）= 在此处插入角标。
    # 这批数字不是估的：先把段落文本里的标记位置量出来，再填进来。
    # 只登记种子数据里真实存在的条目号（外键约束 + 报告要能对上条目）。
    citations = [
        (2, 3, 1, 32, 32),
        (2, 12, 2, 60, 60),
        (2, 18, 2, 75, 75),
        (2, 24, 3, 39, 39),
        (2, 31, 3, 70, 70),
    ]
    con.executemany(
        "INSERT INTO citations (version_id, entry_no, paragraph_seq, char_start, char_end) VALUES (?, ?, ?, ?, ?)",
        citations,
    )

    # ---- 核验任务 ----
    con.execute(
        "INSERT INTO verification_tasks (id, version_id, state, total, done, degraded, rule_version, started_at, finished_at, created_at)"
        " VALUES (1, 2, 'done', 10, 10, 1, 'v3', '2026-11-27 15:41:00', '2026-11-27 15:58:00', ?)",
        (ts,),
    )

    # ---- 三层核验结果 + 证据快照 ----
    verifications = [
        (1, 1, "existence", "confirmed", None, "两个数据源均命中，标题逐字一致。", 2),
        (2, 1, "support", "support", 0.91, "摘要明确说明将参数化与非参数化记忆结合用于生成。", None),
        (3, 1, "trace", "aligned", 0.86, "关键词与论断一致。", None),
        (4, 2, "existence", "confirmed", None, "两个数据源均命中。", 2),
        (5, 2, "support", "partial", 0.62, "摘要只描述三类范式与流程，未涉及「语义鸿沟」这一因果判断。", None),
        (6, 2, "trace", "aligned", 0.81, "主题相关。", None),
        (7, 3, "existence", "not_found", None, "三个数据源精确标题检索均返回 0 条。", 3),
        (8, 6, "existence", "unverified", None, "HTTP 429，命中配额上限，按降级规则处理。", 0),
        (9, 5, "existence", "exists_variant", None, "精确检索 0 条；放宽后命中 3 条近似标题，均非逐字一致。", 2),
    ]
    for vid, eid, layer, verdict, conf, reason, sources in verifications:
        con.execute(
            "INSERT INTO verifications (id, entry_id, layer, verdict, confidence, reason, sources_queried,"
            " rule_version, task_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, 'v3', 1, ?)",
            (vid, eid, layer, verdict, conf, reason, sources, ts),
        )

    snapshots = [
        (1, json.dumps({"query": 'ti:"Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks"'}, ensure_ascii=False),
         "arXiv API", 200, "命中 1 条，arXiv:2005.11401。", "2026-11-27 15:43:00", "k-a1"),
        (4, json.dumps({"query": 'ti:"Retrieval-Augmented Generation for Large Language Models: A Survey"'}, ensure_ascii=False),
         "arXiv API", 200, "命中 1 条，arXiv:2312.10997。", "2026-11-27 15:44:00", "k-a2"),
        (7, json.dumps({"query": 'ti:"Long-context Retrieval Degradation in Retrieval-Augmented Generation"'}, ensure_ascii=False),
         "arXiv API + Crossref", 200, "三个数据源精确标题检索均返回 0 条。", "2026-11-27 15:45:00", "k-b2"),
        (8, json.dumps({"query": 'ti:"检索噪声下的自反思鲁棒性评估"'}, ensure_ascii=False),
         "arXiv API", 429, "HTTP 429，命中配额上限。", "2026-11-27 15:47:00", "k-c3"),
        (9, json.dumps({"query": 'ti:"Training with Citation Constraints for Faithful Generation"'}, ensure_ascii=False),
         "arXiv API", 200, "精确检索 0 条；放宽后命中 3 条近似标题。", "2026-11-27 15:49:00", "k-d4"),
    ]
    con.executemany(
        "INSERT INTO evidence_snapshots (verification_id, request_json, source, status_code, response_text, fetched_at, cache_key)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        snapshots,
    )

    # ---- 人工复核 ----
    con.execute(
        "INSERT INTO reviews (entry_id, reviewer_id, state, original_state, reason, created_at)"
        " VALUES (2, 2, 'unsupported', 'unsupported', ?, '2026-11-27 16:20:00')",
        ("摘要仅描述范式分类，未把幻觉归因于语义鸿沟；论断越出原文范围。",),
    )

    # ---- 结论物化 ----
    # 机器判定的条目 decided_by 为 NULL：来源已经由 origin 标明，不该挂一个"处理人"
    conclusions = [
        (1, "verified", "verified", "machine", None, "2026-11-27 15:58:00", "三层均通过且置信度过阈值。", 0),
        (2, "unsupported", "unsupported", "human", 2, "2026-11-27 16:20:00", "摘要仅描述范式分类，论断越出原文范围。", 0),
        (3, "not_found", "not_found", "machine", None, "2026-11-27 15:58:00", "多源无命中且无写法偏差。", 0),
        # 解析失败的 #8 没有任何结论：它进的是待补录清单，不是"核验通过"
        (6, "unverifiable", "unverifiable", "machine", None, "2026-11-27 15:58:00", "接口限流，降级。", 0),
        # 机器给不出结论：machine_state 与 final_state 都为空，等人工
        (5, None, None, None, None, None, None, 0),
    ]
    con.executemany(
        "INSERT INTO conclusions (entry_id, machine_state, final_state, origin, decided_by, decided_at, reason, rule_version, changed)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, 'v3', ?)",
        conclusions,
    )

    con.execute(
        "INSERT INTO audit_logs (user_id, action, target_type, target_id, payload_json, ip, created_at)"
        " VALUES (1, 'upload', 'manuscript', 'A-0142', ?, '127.0.0.1', ?)",
        (json.dumps({"version": 2, "entries": 12}, ensure_ascii=False), ts),
    )
    con.execute(
        "INSERT INTO audit_logs (user_id, action, target_type, target_id, payload_json, ip, created_at)"
        " VALUES (2, 'decide', 'entry', '2', ?, '127.0.0.1', '2026-11-27 16:20:00')",
        (json.dumps({"state": "unsupported"}, ensure_ascii=False),),
    )
    con.commit()


def check(con: sqlite3.Connection) -> None:
    def q(sql, args=()):
        return con.execute(sql, args).fetchall()

    print("== 表与外键 ==")
    tables = q("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")
    print(f"表数量 {len(tables)}：{', '.join(t[0] for t in tables)}")
    fk = q("PRAGMA foreign_key_check")
    print("外键检查:", "通过" if not fk else f"发现 {len(fk)} 处异常 {fk}")

    print("\n== 行数 ==")
    for (t,) in tables:
        n = q(f"SELECT COUNT(*) FROM {t}")[0][0]
        print(f"  {t:<24} {n}")

    print("\n== 报告行（条目 + 结论 + 证据来源）==")
    rows = q(
        """
        SELECT e.no, c.final_state, c.origin, c.changed, u.display_name,
               (SELECT COUNT(*) FROM evidence_snapshots s
                  JOIN verifications v ON v.id = s.verification_id
                 WHERE v.entry_id = e.id) AS ev
          FROM entries e
          JOIN conclusions c ON c.entry_id = e.id
          LEFT JOIN users u ON u.id = c.decided_by
         ORDER BY e.no
        """
    )
    for no, state, origin, changed, who, ev in rows:
        print(
            f"  #{no:<3} {(state or '待人工确认'):<13} {(origin or '—'):<8}"
            f" 改判={changed} 处理人={who or '—'} 证据={ev}"
        )

    print("\n== 待人工处理（无生效结论）==")
    todo = q("SELECT e.no, c.machine_state FROM conclusions c JOIN entries e ON e.id=c.entry_id WHERE c.final_state IS NULL")
    print("  " + ("无" if not todo else ", ".join(f"#{no}({ms})" for no, ms in todo)))

    print("\n== 五态分布 ==")
    for state, n in q(
        "SELECT COALESCE(final_state, '待人工确认') AS s, COUNT(*) FROM conclusions GROUP BY s ORDER BY 2 DESC"
    ):
        print(f"  {state:<14} {n}")

    print("\n== 待补录（解析失败）==")
    for no, err in q("SELECT no, parse_error FROM entries WHERE parse_status='failed'"):
        print(f"  #{no} {err}")

    print("\n== 稿件类型 ==")
    for kind, n in q("SELECT kind, COUNT(*) FROM manuscripts GROUP BY kind"):
        print(f"  {kind:<12} {n}")

    print("\n== 角色 ==")
    for code, name in q("SELECT code, name FROM roles ORDER BY code"):
        print(f"  {code:<10} {name}")

    print("\n== 问答会话 ==")
    n_qa = q("SELECT COUNT(*) FROM qa_sessions")[0][0]
    print(f"  {n_qa} 条")

    print("\n== 正文引用 ↔ 条目 关联（▮ = 角标插入点）==")
    for seq, no, s, e, text in q(
        """SELECT c.paragraph_seq, c.entry_no, c.char_start, c.char_end, p.text
             FROM citations c
             JOIN manuscript_paragraphs p
               ON p.version_id = c.version_id AND p.seq = c.paragraph_seq
            ORDER BY c.paragraph_seq, c.char_start"""
    ):
        flag = "" if 0 <= s <= len(text) else "  ⚠ 偏移越界"
        around = text[max(0, s - 12):s] + "▮" + text[s:s + 12]
        print(f"  段落{seq} @{s} → 条目#{no}  …{around}…{flag}")


def main() -> None:
    ap = argparse.ArgumentParser(description="VeriCite 建库")
    ap.add_argument("--db", type=Path, default=DEFAULT_DB, help="数据库文件路径")
    ap.add_argument("--seed", action="store_true", help="灌入演示数据（A-0142）")
    ap.add_argument("--check", action="store_true", help="建库后跑校验查询")
    args = ap.parse_args()

    con = build(args.db)
    print(f"已建库：{args.db}（{len(con.execute('SELECT name FROM sqlite_master WHERE type=\"table\"').fetchall())} 张表）")
    if args.seed:
        seed(con)
        print(f"已灌入演示数据；演示账号 example_author / example_reviewer / example_editor，密码 {DEMO_PASSWORD}")
    if args.check:
        print()
        check(con)
    con.close()


if __name__ == "__main__":
    main()
