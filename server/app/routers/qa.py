"""问答（读者/研究者线）：提问 → 检索 → 生成 → 落成条目 → 起核验。

一次提问落成一份 `kind='qa'` 的稿件：

    manuscripts(Q-0001, kind='qa')
      └── manuscript_versions(v1)
            ├── manuscript_paragraphs(seq=1..n)   答案正文，按空行切段
            ├── entries(no=1..n)                  答案里每条引用
            └── citations                         角标在答案中的位置

这样后续核验**完全复用** `verifier.start_verification` —— 三层判定、五态推导、
证据快照、审计日志都不用重写一遍。问答与投稿两条线共用同一套检测装置，
论文里"系统用的就是实验验证的那套方法"这句话才成立。

生成侧也复用 `generation.rag_llm` 的函数（`retrieve_contexts` / `build_user` /
`system_prompt`），prompt 口径与第 4.3 节 RAG 实验完全一致（口径 A，中性）。

已知取舍：
  * 引用位置靠字符串回找。模型若改写标题（大小写、空格、缩写），可能定位不到，
    此时角标退化为"该段末尾零宽插入"，不影响判定，只影响角标画在哪。
  * 抽不到任何引用时**不硬凑**：如实记 citationCount=0、不起核验。模型没给引用
    本身就是结论（检测器盲区），论文第 4 章要交代。
"""

from __future__ import annotations

import json
import re
import sqlite3
import sys
import threading
import time
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..db import get_db, now
from ..serializers import collect_manuscripts
from ..verifier import _sentence_at, start_verification

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

router = APIRouter(prefix="/api", tags=["qa"])

# 进程级单例：检索器要载 2.3GB 嵌入模型，绝不能每个请求载一次。
# 加载失败要记下来，避免每次请求都重试一遍（重试一次要几十秒）。
_state: dict = {"retriever": None, "corpus": None, "client": None, "error": "", "loaded_at": 0.0}
_load_lock = threading.Lock()
# sentence-transformers 的 encode 不保证线程安全，检索串行化。演示量级够用。
_search_lock = threading.Lock()

MAX_QUESTION = 500
DEFAULT_TOP_K = 5
TEMPERATURE = 0.2


class AskIn(BaseModel):
    question: str = Field(..., min_length=2, max_length=MAX_QUESTION)
    topK: int = Field(DEFAULT_TOP_K, ge=1, le=20)
    tag: str | None = None
    userId: int | None = None
    # 与核验任务同一套开关：离线演示时关掉 remote，第一层只用本地语料
    remote: bool = True
    useLlm: bool = True


def _ensure_ready(tag: str | None = None) -> dict:
    """首次调用加载检索器 / 语料 / LLM 客户端，之后复用。"""
    if _state["retriever"] is not None:
        return _state

    with _load_lock:
        if _state["retriever"] is not None:
            return _state
        started = time.time()
        try:
            from common.corpus import Corpus
            from common.llm_client import LLMClient
            from retrieval.retriever import Retriever

            retriever = Retriever.load(tag)
            _state["corpus"] = Corpus.load()
            _state["client"] = LLMClient(temperature=TEMPERATURE)
            _state["retriever"] = retriever
            _state["error"] = ""
            _state["loaded_at"] = round(time.time() - started, 1)
        except Exception as exc:  # noqa: BLE001
            _state["error"] = f"{type(exc).__name__}: {exc}"
            raise HTTPException(
                status_code=503,
                detail=f"检索依赖未就绪（首次加载失败）：{_state['error']}",
            ) from exc
    return _state


def _split_paragraphs(answer: str) -> list[str]:
    """按空行切段；模型常输出 markdown 列表，单个换行留在段内。"""
    parts = [p.strip() for p in re.split(r"\n\s*\n", answer or "") if p.strip()]
    return parts or [(answer or "").strip()]


# 模型回答几乎必然带 markdown。正文渲染器只按纯文本 + 角标切，星号会原样露出来，
# 所以入库前先剥掉标记。**只剥格式标记，不动文字**，否则抽取与角标偏移会错位。
_MD_BOLD = re.compile(r"\*\*([^*\n]+?)\*\*")
_MD_ITALIC = re.compile(r"(?<!\*)\*([^*\n]+?)\*(?!\*)")
_MD_UNDER = re.compile(r"__([^_\n]+?)__")
_MD_CODE = re.compile(r"`([^`\n]+)`")
_MD_HEAD = re.compile(r"^\s{0,3}#{1,6}\s*", re.M)


def _clean_markdown(text: str) -> str:
    out = _MD_BOLD.sub(r"\1", text or "")
    out = _MD_UNDER.sub(r"\1", out)
    out = _MD_ITALIC.sub(r"\1", out)
    out = _MD_CODE.sub(r"\1", out)
    out = _MD_HEAD.sub("", out)
    return out.strip()


def _expand_brackets(text: str, start: int, end: int) -> tuple[int, int]:
    """把「（arXiv:xxxx，标题）」整段当作角标范围，而不是只盖住 ID。

    模型通常写成「（arXiv:2306.05212，*标题*）」——只替换 ID 会剩下半截标题，
    和角标挤在一起很乱。前后各限一个距离，避免把正常句子吞掉。
    """
    left = max(text.rfind("（", 0, start), text.rfind("(", 0, start))
    if left < 0 or start - left > 60:
        return start, end
    rights = [p for p in (text.find("）", end), text.find(")", end)) if p >= 0]
    if not rights:
        return start, end
    right = min(rights)
    if right - end > 200:
        return start, end
    return left, right + 1


def _next_qa_id(con: sqlite3.Connection) -> str:
    row = con.execute(
        "SELECT id FROM manuscripts WHERE kind = 'qa' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    n = 1
    if row:
        m = re.match(r"Q-(\d+)$", row["id"])
        if m:
            n = int(m.group(1)) + 1
    return f"Q-{n:04d}"


def _active_rule(con: sqlite3.Connection) -> str:
    row = con.execute(
        "SELECT version FROM rule_versions WHERE is_active = 1 ORDER BY created_at DESC LIMIT 1"
    ).fetchone()
    return row["version"] if row else "v1"


def _default_reader(con: sqlite3.Connection) -> int:
    row = con.execute(
        "SELECT u.id FROM users u JOIN user_roles r ON r.user_id = u.id"
        " WHERE r.role_code = 'reader' ORDER BY u.id LIMIT 1"
    ).fetchone()
    return row["id"] if row else 1


def _locate(paragraphs: list[str], display: str, arxiv_id: str) -> tuple[int, int, int] | None:
    """在答案里回找引用的位置。返回 (段序号, 起, 止)，段序号从 1 开始。

    三级回退：整串 → 前 40 字 → arXiv ID。都找不到返回 None，
    调用方退化成"最后一段末尾零宽插入"。
    """
    for i, text in enumerate(paragraphs, 1):
        pos = text.find(display)
        if pos >= 0:
            return i, pos, pos + len(display)

    head = display[:40]
    if len(head) >= 12:
        for i, text in enumerate(paragraphs, 1):
            pos = text.find(head)
            if pos >= 0:
                return i, pos, pos + len(head)

    if arxiv_id:
        for i, text in enumerate(paragraphs, 1):
            pos = text.find(arxiv_id)
            if pos >= 0:
                return i, pos, pos + len(arxiv_id)
    return None


def _dedupe_citations(cites):
    """同一篇文献被「arXiv ID」和「标题」各引一次时，只保留 ID 那条。

    评测侧（run_eval）刻意把 ID 层与标题层分开统计 —— 硬证据与软证据必须分开报，
    这是 README 里定下的口径。但产品侧要回答的是「这篇答案引用了哪几篇文献」，
    同一篇出现两次没有信息量，还会让核验的 LLM 调用白白翻倍，所以这里归并。
    两处口径不同是故意的，不要拿这个去改 run_eval。
    """
    ids = {c.value for c in cites if c.kind == "arxiv_id"}
    out = []
    for c in cites:
        if c.kind == "title" and c.source == "corpus_title" and c.value in ids:
            continue
        out.append(c)
    return out


def _as_text(value) -> str:
    """语料里的 authors 是字符串列表（corpus.Paper 的类型标注写的是 str，与数据不符）。"""
    if isinstance(value, (list, tuple)):
        return ", ".join(str(v) for v in value if v)
    return value or ""


def _entry_fields(cite, corpus) -> dict:
    """把一条抽取结果翻译成 entries 表的字段。语料里有就补齐，没有就留空。"""
    aid = ""
    if cite.kind == "arxiv_id":
        aid = cite.value
    elif cite.source == "corpus_title":
        # corpus_title 的 value 存的就是 arXiv ID（见 extract.extract_citations）
        aid = cite.value

    paper = corpus.get(aid) if aid else None
    title = paper.title if paper else cite.display
    return {
        "raw_text": cite.display,
        "title": title,
        "authors": _as_text(paper.authors) if paper else "",
        "year": (paper.published[:4] if paper else ""),
        "venue": "arXiv" if paper else "",
        "doi": "",
        "arxiv_id": aid,
        "abstract": paper.abstract if paper else "",
    }


@router.post("/qa/warm")
def warm(tag: str | None = None) -> dict:
    """预热检索器。前端进提问页时先调一次，避免第一条提问等几十秒。

    `Retriever.load` 只加载 faiss 索引，嵌入模型是在第一次 `search` 时才载入的。
    所以这里额外做一次极短检索，把模型也顶起来——否则"预热"等于没预热。
    """
    started = time.time()
    st = _ensure_ready(tag)
    r = st["retriever"]
    try:
        with _search_lock:
            r.search("预热", 1)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"检索器预热失败：{exc}") from exc
    return {
        "ready": True,
        "index": r.index_dir.name,
        "granularity": r.granularity,
        "docs": r.config.get("n_docs"),
        "loadSeconds": st["loaded_at"],
        "waitSeconds": round(time.time() - started, 1),
    }


@router.post("/ask")
def ask(payload: AskIn, con: sqlite3.Connection = Depends(get_db)) -> dict:
    question = (payload.question or "").strip()
    if len(question) < 2:
        raise HTTPException(status_code=422, detail="问题太短")

    st = _ensure_ready(payload.tag)
    retriever, corpus, client = st["retriever"], st["corpus"], st["client"]

    # ---- 1. 检索 + 生成（与 rag_llm 同一套 prompt，口径 A）----
    from detection.extract import extract_citations
    from generation import rag_llm

    try:
        with _search_lock:
            ctxs = rag_llm.retrieve_contexts(retriever, question, payload.topK)
        user_prompt = rag_llm.build_user(question, contexts=ctxs)
        answer = client.chat(
            rag_llm.system_prompt(strict=False), user_prompt, temperature=TEMPERATURE
        ).strip()
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"生成失败：{type(exc).__name__}: {exc}") from exc

    if not answer:
        raise HTTPException(status_code=502, detail="模型返回空答案")

    # 先剥 markdown 再抽取：抽取与角标偏移都基于清洗后的文本，顺序不能反
    answer = _clean_markdown(answer)

    # ---- 2. 抽引用（复用评测同一套抽取层，正文噪声由 looks_like_title 挡掉）----
    cites = _dedupe_citations(extract_citations(answer, corpus))

    # ---- 3. 落库：稿件 → 版本 → 段落 → 条目 → 角标 ----
    paragraphs = _split_paragraphs(answer)
    ms_id = _next_qa_id(con)
    ts = now()
    user_id = payload.userId or _default_reader(con)
    rule_version = _active_rule(con)

    con.execute(
        "INSERT INTO manuscripts (id, title, authors_json, owner_id, status, kind,"
        " rule_version, current_version_no, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, 'uploaded', 'qa', ?, 1, ?, ?)",
        (ms_id, question[:60], json.dumps(["读者提问"], ensure_ascii=False), user_id,
         rule_version, ts, ts),
    )
    cur = con.execute(
        "INSERT INTO manuscript_versions (manuscript_id, version_no, file_name, entry_count,"
        " uploaded_at, uploaded_by) VALUES (?, 1, ?, ?, ?, ?)",
        (ms_id, "qa://ask", len(cites), ts, user_id),
    )
    version_id = cur.lastrowid

    for seq, text in enumerate(paragraphs, 1):
        con.execute(
            "INSERT INTO manuscript_paragraphs (version_id, seq, heading, text)"
            " VALUES (?, ?, '', ?)",
            (version_id, seq, text),
        )

    placed: list[dict] = []
    for no, cite in enumerate(cites, 1):
        info = _entry_fields(cite, corpus)
        cur = con.execute(
            "INSERT INTO entries (version_id, no, raw_text, title, authors, year, venue, doi,"
            " arxiv_id, abstract, parse_status, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ok', ?)",
            (version_id, no, info["raw_text"], info["title"], info["authors"], info["year"],
             info["venue"], info["doi"], info["arxiv_id"], info["abstract"], ts),
        )
        entry_id = cur.lastrowid

        loc = _locate(paragraphs, cite.display, info["arxiv_id"])
        if loc is None:
            seq = len(paragraphs)
            start = end = len(paragraphs[-1])
        else:
            seq, start, end = loc
            # 把整段「（arXiv:xxx，标题）」收进角标范围，避免留下半截标题
            start, end = _expand_brackets(paragraphs[seq - 1], start, end)
        sentence = _sentence_at(paragraphs[seq - 1], start)
        con.execute(
            "INSERT INTO citations (version_id, entry_no, paragraph_seq, char_start, char_end,"
            " sentence) VALUES (?, ?, ?, ?, ?, ?)",
            (version_id, no, seq, start, end, sentence),
        )
        placed.append({
            "no": no,
            "kind": cite.kind,
            "source": cite.source,
            "display": cite.display,
            "arxivId": info["arxiv_id"],
            "title": info["title"],
            "paragraphSeq": seq,
            "charStart": start,
            "charEnd": end,
        })

    con.execute(
        "INSERT INTO qa_sessions (user_id, question, granularity, top_k, rerank, index_tag,"
        " manuscript_id, created_at) VALUES (?, ?, ?, ?, 0, ?, ?, ?)",
        (user_id, question, retriever.granularity, payload.topK, retriever.index_dir.name,
         ms_id, ts),
    )
    session_id = con.execute("SELECT last_insert_rowid()").fetchone()[0]
    con.execute(
        "INSERT INTO audit_logs (user_id, action, target_type, target_id, payload_json, ip,"
        " created_at) VALUES (?, 'ask', 'manuscript', ?, ?, '127.0.0.1', ?)",
        (user_id, ms_id,
         json.dumps({"question": question[:120], "citations": len(cites),
                     "topK": payload.topK, "index": retriever.index_dir.name},
                    ensure_ascii=False), ts),
    )
    con.commit()

    # ---- 4. 起核验（后台线程，前端轮询 /api/tasks/{id}）----
    task = None
    note = ""
    if cites:
        try:
            task = start_verification(
                con, ms_id, version_id, remote=payload.remote, use_llm=payload.useLlm
            )
        except ValueError as exc:
            note = str(exc)
    else:
        note = ("本条答案未识别出可核验的引用（既没有 arXiv ID，也没有可识别的论文标题），"
                "核验未启动。这本身是检测器的一个盲区，第 4 章需交代。")

    return {
        "sessionId": session_id,
        "manuscriptId": ms_id,
        "question": question,
        "answer": answer,
        "paragraphs": [{"seq": i, "text": t} for i, t in enumerate(paragraphs, 1)],
        "retrieved": [
            {"rank": c["rank"], "arxivId": c["arxiv_id"], "title": c["title"],
             "score": round(c["score"], 4)}
            for c in ctxs
        ],
        "citations": placed,
        "citationCount": len(cites),
        "task": task,
        "note": note,
    }


@router.get("/qa")
def list_qa(userId: int | None = None, con: sqlite3.Connection = Depends(get_db)) -> dict:
    sql = ("SELECT s.*, m.title AS ms_title, m.status AS ms_status"
           "  FROM qa_sessions s JOIN manuscripts m ON m.id = s.manuscript_id")
    args: list = []
    if userId is not None:
        sql += " WHERE s.user_id = ?"
        args.append(userId)
    sql += " ORDER BY s.id DESC"
    rows = con.execute(sql, args).fetchall()
    return {
        "sessions": [
            {
                "sessionId": r["id"],
                "manuscriptId": r["manuscript_id"],
                "question": r["question"],
                "title": r["ms_title"],
                "status": r["ms_status"],
                "topK": r["top_k"],
                "granularity": r["granularity"],
                "indexTag": r["index_tag"] or "",
                "createdAt": r["created_at"],
            }
            for r in rows
        ]
    }


@router.get("/qa/{session_id}")
def get_qa(session_id: int, con: sqlite3.Connection = Depends(get_db)) -> dict:
    s = con.execute("SELECT * FROM qa_sessions WHERE id = ?", (session_id,)).fetchone()
    if not s:
        raise HTTPException(status_code=404, detail="问答记录不存在")
    ms = collect_manuscripts(con, s["manuscript_id"])
    return {
        "session": {
            "sessionId": s["id"],
            "manuscriptId": s["manuscript_id"],
            "question": s["question"],
            "topK": s["top_k"],
            "granularity": s["granularity"],
            "indexTag": s["index_tag"] or "",
            "createdAt": s["created_at"],
        },
        # 结构与稿件详情同构，前端可直接复用正文 ↔ 条目双向定位
        "manuscript": ms[0] if ms else None,
    }
