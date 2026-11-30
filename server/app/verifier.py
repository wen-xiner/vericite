"""稿件条目核验：三层检测的执行器。

与 `src/detection/` 的关系，说清楚免得以后混：
  * **第一层复用** `common.arxiv_api`（带缓存的存在性查询）。判断对象从"评测集里的
    引用"换成"稿件条目"，但"这篇文献是否真实存在"这件事是同一件。
  * **第二三层不能复用** `detection.judges`。那个判官判的是"模型回答是否被它引用的
    文献支撑"，输入是评测题（问题 + 参考答案）；稿件场景要判的是"稿件里这一句论断
    是否被它引用的文献支撑、归属是否正确"，输入是论断原文 + 条目的文献信息。
    prompt 与判定口径都不同，所以这里单独写一套，不硬套。

执行是后台线程 + 轮询进度。每条只发一次 LLM 调用（支持度与溯源合并问），
单条失败不影响整体，失败原因写进任务记录。
"""

from __future__ import annotations

import json
import re
import sqlite3
import sys
import threading
import urllib.request
from pathlib import Path

from .db import connect, now

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

# src/ 下没有包结构，靠 path 注入导入；失败时不让整个后端起不来
try:
    from common.arxiv_api import ArxivApi
    from common.llm_client import LLMClient
    from common.textutil import norm_title

    DEPS_READY = True
    DEPS_ERROR = ""
except Exception as exc:  # noqa: BLE001
    DEPS_READY = False
    DEPS_ERROR = f"{type(exc).__name__}: {exc}"
    ArxivApi = LLMClient = None  # type: ignore[assignment]
    norm_title = None  # type: ignore[assignment]


SUPPORT_VERDICTS = {"support", "partial", "unsupported", "unknown"}
TRACE_VERDICTS = {"aligned", "misattributed", "unknown"}

JUDGE_SYSTEM = (
    "你是学术编辑助理，负责核对稿件中的每一处引用是否成立。"
    "只输出 JSON，不要任何解释文字，不要用 Markdown 代码块包裹。"
)


def _sentence_at(text: str, pos: int) -> str:
    """取 pos 所在的句子。假定中文句读，够用；要更准得靠解析阶段给句边界。"""
    if not text:
        return ""
    pos = max(0, min(pos, len(text)))
    start = 0
    for m in re.finditer(r"[。！？；!?;\n]", text[:pos]):
        start = m.end()
    m = re.search(r"[。！？；!?;\n]", text[pos:])
    end = pos + m.end() if m else len(text)
    return text[start:end].strip()


class LocalCorpus:
    """`data/arxiv_raw.jsonl` 的轻量索引，只用来判"是否在本次语料内"。

    不加载向量库：那是给检索用的，与存在性判断无关，加载还慢。
    """

    def __init__(self) -> None:
        self.by_id: dict[str, dict] = {}
        self.by_title: dict[str, dict] = {}
        path = ROOT / "data" / "arxiv_raw.jsonl"
        if not path.exists():
            return
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            aid = rec.get("arxiv_id")
            if aid:
                self.by_id[aid] = rec
            title = rec.get("title")
            if title:
                self.by_title[norm_title(title)] = rec

    def abstract_of(self, entry: sqlite3.Row) -> str:
        """条目没存摘要时，从本地语料里补——摘要质量直接决定二三层判得准不准。"""
        aid = (entry["arxiv_id"] or "").strip()
        if aid and aid in self.by_id:
            return self.by_id[aid].get("abstract") or ""
        title = (entry["title"] or "").strip()
        if title:
            hit = self.by_title.get(norm_title(title))
            if hit:
                return hit.get("abstract") or ""
        return ""


def check_existence(entry: sqlite3.Row, corpus: LocalCorpus, api, remote: bool = True) -> dict:
    """第一层：这篇文献到底存不存在。ID 判定是硬证据，标题判定是软证据。"""
    aid = (entry["arxiv_id"] or "").strip()
    title = (entry["title"] or "").strip()

    if aid:
        query = f"id:{aid}"
        if aid in corpus.by_id:
            return {"verdict": "confirmed", "reason": "命中本地语料库", "sources": 1, "query": query,
                    "source": "本地语料"}
        if not remote:
            return {"verdict": "unverified", "reason": "未执行远程核验（网络不可达或未开启）", "sources": 0,
                    "query": query, "source": "-"}
        res = api.exists_ids([aid]) or {}
        if aid not in res or res[aid] is None:
            return {"verdict": "unverified", "reason": "arXiv 查询失败，无法下结论", "sources": 1,
                    "query": query, "source": "arXiv API"}
        if res[aid]:
            return {"verdict": "confirmed", "reason": "arXiv 上真实存在（不在本地语料内）", "sources": 1,
                    "query": query, "source": "arXiv API"}
        return {"verdict": "not_found", "reason": "arXiv id_list 查询无返回（ID 空间确定，硬证据）",
                "sources": 1, "query": query, "source": "arXiv API"}

    if not title:
        return {"verdict": "unverified", "reason": "条目缺标题与编号，无法核验", "sources": 0,
                "query": "", "source": "-"}

    query = f'ti:"{title[:80]}"'
    if norm_title(title) in corpus.by_title:
        return {"verdict": "confirmed", "reason": "与本地语料标题整串一致", "sources": 1,
                "query": query, "source": "本地语料"}
    if not remote:
        return {"verdict": "unverified", "reason": "未执行远程核验（网络不可达或未开启）", "sources": 0,
                "query": query, "source": "-"}

    hits = api.title_hits(title)
    if hits is None:
        return {"verdict": "unverified", "reason": "arXiv 标题检索失败，无法下结论", "sources": 1,
                "query": query, "source": "arXiv API"}
    if hits > 0:
        return {"verdict": "confirmed", "reason": f"arXiv ti: 检索命中 {hits} 条", "sources": 1,
                "query": query, "source": "arXiv API"}

    variant = api.lookup_variant(title)
    if variant is None:
        return {"verdict": "unverified",
                "reason": "精确检索 0 命中，宽松复核尚未完成（不能因此判成编造）",
                "sources": 1, "query": query, "source": "arXiv API"}
    if variant.get("similar"):
        match = (variant.get("match") or "")[:80]
        return {"verdict": "exists_variant",
                "reason": f"放宽检索命中高度相似的真实论文（词面 F1 {variant.get('f1')}）：{match}",
                "sources": 1, "query": query, "source": "arXiv API"}
    return {"verdict": "not_found",
            "reason": f"精确检索 0 命中，核心词宽松检索最相似度仅 {variant.get('f1')}（软证据，对写法敏感）",
            "sources": 1, "query": query, "source": "arXiv API"}


def build_judge_prompt(claim: str, entry: sqlite3.Row, abstract: str) -> str:
    return f"""【稿件论断】
{claim or "（未能定位到该条目在正文中的对应句子）"}

【被引文献】
标题：{entry["title"] or "未知"}
作者：{entry["authors"] or "未知"}
年份：{entry["year"] or "未知"}
出处：{entry["venue"] or "未知"}
摘要：{abstract or "（未取得摘要，只能依据标题判断，置信度应偏低）"}

请判断两件事：

1. support.verdict —— 该文献的摘要是否支撑上面这句论断：
   support      摘要明确支持该论断
   partial      摘要与该论断部分相关，但不完全对应
   unsupported  摘要不支持该论断，论断里的说法在摘要中找不到依据
   unknown      摘要缺失或信息不足，无法判断

2. trace.verdict —— 这句论断是否应当引自这篇文献：
   aligned       归属正确
   misattributed 论断内容更像出自另一篇文献，存在归属错位
   unknown       无法判断

每一项给出 0 到 1 的 confidence 和一句话 reason（不超过 40 字）。
只输出这个 JSON：
{{"support": {{"verdict": "", "confidence": 0.0, "reason": ""}},
  "trace": {{"verdict": "", "confidence": 0.0, "reason": ""}}}}"""


def _normalize(raw, allowed: set[str]) -> dict | None:
    if not isinstance(raw, dict):
        return None
    verdict = str(raw.get("verdict") or "").strip().lower()
    if verdict not in allowed:
        verdict = "unknown"
    try:
        conf = float(raw.get("confidence") or 0)
    except (TypeError, ValueError):
        conf = 0.0
    conf = max(0.0, min(1.0, conf))
    return {"verdict": verdict, "confidence": conf, "reason": str(raw.get("reason") or "")[:200]}


def judge(claim: str, entry: sqlite3.Row, abstract: str, client) -> dict:
    """第二三层：一次调用同时问支持度与归属。"""
    if not claim:
        return {"support": None, "trace": None,
                "error": "未能从正文定位到该条目的论断，跳过语义判定"}
    try:
        out = client.chat_json(JUDGE_SYSTEM, build_judge_prompt(claim, entry, abstract))
    except Exception as exc:  # noqa: BLE001
        return {"support": None, "trace": None, "error": f"{type(exc).__name__}: {exc}"}
    return {
        "support": _normalize(out.get("support"), SUPPORT_VERDICTS),
        "trace": _normalize(out.get("trace"), TRACE_VERDICTS),
        "error": None,
        "raw": out,
    }


def claim_for_entry(con: sqlite3.Connection, entry: sqlite3.Row) -> str:
    row = con.execute(
        """SELECT c.char_start, p.text
             FROM citations c
             JOIN manuscript_paragraphs p
               ON p.version_id = c.version_id AND p.seq = c.paragraph_seq
            WHERE c.version_id = ? AND c.entry_no = ?
            ORDER BY c.paragraph_seq, c.char_start
            LIMIT 1""",
        (entry["version_id"], entry["no"]),
    ).fetchone()
    if not row:
        return ""
    return _sentence_at(row["text"] or "", row["char_start"] or 0)


def _upsert_layer(con: sqlite3.Connection, entry_id: int, layer: str, verdict: str | None,
                  confidence: float | None, reason: str, sources: int | None,
                  rule_version: str, task_id: int, ts: str) -> None:
    con.execute(
        """INSERT INTO verifications (entry_id, layer, verdict, confidence, reason, sources_queried,
                                      rule_version, task_id, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(entry_id, layer) DO UPDATE SET
             verdict = excluded.verdict,
             confidence = excluded.confidence,
             reason = excluded.reason,
             sources_queried = excluded.sources_queried,
             rule_version = excluded.rule_version,
             task_id = excluded.task_id,
             created_at = excluded.created_at""",
        (entry_id, layer, verdict, confidence, reason[:400], sources, rule_version, task_id, ts),
    )


def _save_snapshot(con: sqlite3.Connection, entry_id: int, layer: str, query: str,
                   source: str, response: str, status: int | None, ts: str) -> None:
    """每次核验只保留最新一条快照。

    verifications 按 (entry_id, layer) 唯一、重跑即覆盖，如果快照只增不删，
    同一个 verification_id 下会挂一串历史记录，报告里"证据快照"显示的是哪一条就说不清了。
    历史值不值得留是另一个问题：这里的定位是"当前结论的证据"。
    """
    row = con.execute(
        "SELECT id FROM verifications WHERE entry_id = ? AND layer = ?", (entry_id, layer)
    ).fetchone()
    if not row:
        return
    con.execute("DELETE FROM evidence_snapshots WHERE verification_id = ?", (row["id"],))
    con.execute(
        """INSERT INTO evidence_snapshots (verification_id, request_json, source, status_code,
                                           response_text, fetched_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (row["id"], json.dumps({"query": query}, ensure_ascii=False), source, status, response[:2000], ts),
    )


def _network_ok(timeout: int = 6) -> bool:
    """开跑前探一次 arXiv 是否可达。

    不做这一步的话，网络不通时每条都会走完整的重试退避（15s/30s/45s），
    5 条就能把任务拖成好几分钟，界面上一直转圈却没有任何产出。
    """
    url = "https://export.arxiv.org/api/query?search_query=all:electron&max_results=0"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "VeriCite/0.1"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 300
    except Exception:  # noqa: BLE001
        return False


def _run(task_id: int, version_id: int, remote: bool, use_llm: bool) -> None:
    """后台线程主体。自己开连接：sqlite 连接不跨线程用。"""
    con = connect()
    try:
        ts = now()
        con.execute(
            "UPDATE verification_tasks SET state = 'running', started_at = ? WHERE id = ?", (ts, task_id)
        )
        con.commit()

        notes: list[str] = []
        if remote and DEPS_READY and not _network_ok():
            remote = False
            notes.append("arXiv 不可达，第一层降级为未核验（未做任何猜测）")

        rule_row = con.execute("SELECT version FROM rule_versions WHERE is_active = 1 LIMIT 1").fetchone()
        rule_version = rule_row["version"] if rule_row else "v1"

        rows = con.execute(
            "SELECT * FROM entries WHERE version_id = ? AND parse_status = 'ok' ORDER BY no",
            (version_id,),
        ).fetchall()

        corpus = LocalCorpus()
        api = ArxivApi() if (remote and DEPS_READY) else None
        client = None
        if use_llm and DEPS_READY:
            try:
                client = LLMClient(temperature=0.2)
            except Exception as exc:  # noqa: BLE001
                notes.append(f"LLM 不可用，仅完成第一层：{exc}")

        done = 0
        degraded = 0
        for entry in rows:
            ts = now()
            claim = claim_for_entry(con, entry)

            # 第一层
            if api is None and not DEPS_READY:
                ex = {"verdict": "unverified", "reason": f"核验依赖不可用：{DEPS_ERROR}",
                      "sources": 0, "query": "", "source": "-"}
            else:
                try:
                    ex = check_existence(entry, corpus, api, remote=remote and api is not None)
                except Exception as exc:  # noqa: BLE001
                    ex = {"verdict": "unverified", "reason": f"查询异常：{exc}", "sources": 0,
                          "query": "", "source": "-"}
            _upsert_layer(con, entry["id"], "existence", ex["verdict"], None, ex["reason"],
                          ex["sources"], rule_version, task_id, ts)
            _save_snapshot(con, entry["id"], "existence", ex["query"], ex["source"],
                           ex["reason"], 200 if ex["sources"] else None, ts)
            if ex["verdict"] == "unverified":
                degraded += 1

            # 第二三层：文献都查不到就不必再问语义，省一次调用
            if ex["verdict"] == "not_found":
                for layer, reason in (
                    ("support", "文献未能确证存在，不判定支持度"),
                    ("trace", "文献未能确证存在，不判定归属"),
                ):
                    _upsert_layer(con, entry["id"], layer, "unknown", 0.0, reason, None,
                                  rule_version, task_id, ts)
            elif client is None:
                for layer, reason in (
                    ("support", "LLM 不可用，支持度未判定"),
                    ("trace", "LLM 不可用，归属未判定"),
                ):
                    _upsert_layer(con, entry["id"], layer, "unknown", 0.0, reason, None,
                                  rule_version, task_id, ts)
            else:
                abstract = (entry["abstract"] or "").strip() or corpus.abstract_of(entry)
                outcome = judge(claim, entry, abstract, client)
                for layer, data in (("support", outcome["support"]), ("trace", outcome["trace"])):
                    if data:
                        _upsert_layer(con, entry["id"], layer, data["verdict"], data["confidence"],
                                      data["reason"], None, rule_version, task_id, ts)
                        _save_snapshot(con, entry["id"], layer, claim[:200], "LLM 判官",
                                       data["reason"], 200, ts)
                    else:
                        _upsert_layer(con, entry["id"], layer, "unknown", 0.0,
                                      outcome.get("error") or "未能判定", None, rule_version, task_id, ts)

            done += 1
            con.execute(
                "UPDATE verification_tasks SET done = ?, degraded = ? WHERE id = ?",
                (done, degraded, task_id),
            )
            con.commit()

        con.execute(
            "UPDATE verification_tasks SET state = 'done', done = ?, degraded = ?, finished_at = ?,"
            " error = ? WHERE id = ?",
            (done, degraded, now(), ("；".join(notes) or None), task_id),
        )
        # 机器判完不等于终审完成，接下来必须有人复核与签发
        con.execute(
            "UPDATE manuscripts SET status = 'reviewing', updated_at = ? WHERE id = "
            "(SELECT manuscript_id FROM manuscript_versions WHERE id = ?)",
            (now(), version_id),
        )
        con.commit()
    except Exception as exc:  # noqa: BLE001
        try:
            con.execute(
                "UPDATE verification_tasks SET state = 'failed', error = ?, finished_at = ? WHERE id = ?",
                (f"{type(exc).__name__}: {exc}", now(), task_id),
            )
            con.commit()
        except Exception:  # noqa: BLE001
            pass
    finally:
        con.close()


def start_verification(con: sqlite3.Connection, manuscript_id: str, version_id: int,
                       remote: bool = True, use_llm: bool = True) -> dict:
    """建任务并拉起后台线程。同一版本已有未完成任务时直接返回那条。"""
    running = con.execute(
        "SELECT * FROM verification_tasks WHERE version_id = ? AND state IN ('queued','running')"
        " ORDER BY id DESC LIMIT 1",
        (version_id,),
    ).fetchone()
    if running:
        return {
            "taskId": running["id"],
            "state": running["state"],
            "done": running["done"],
            "total": running["total"],
            "degraded": running["degraded"],
            "reused": True,
        }

    total = con.execute(
        "SELECT COUNT(*) FROM entries WHERE version_id = ? AND parse_status = 'ok'", (version_id,)
    ).fetchone()[0]
    if not total:
        raise ValueError("该版本没有可核验的条目（全部解析失败或为空）")

    rule_row = con.execute("SELECT version FROM rule_versions WHERE is_active = 1 LIMIT 1").fetchone()
    rule_version = rule_row["version"] if rule_row else "v1"
    ts = now()
    cur = con.execute(
        """INSERT INTO verification_tasks (version_id, state, total, done, degraded, rule_version,
                                           created_at)
           VALUES (?, 'queued', ?, 0, 0, ?, ?)""",
        (version_id, total, rule_version, ts),
    )
    task_id = cur.lastrowid
    con.execute("UPDATE manuscripts SET status = 'verifying', updated_at = ? WHERE id = ?",
                (ts, manuscript_id))
    con.commit()

    threading.Thread(
        target=_run, args=(task_id, version_id, remote, use_llm), daemon=True
    ).start()

    return {"taskId": task_id, "state": "queued", "done": 0, "total": total, "degraded": 0,
            "reused": False}
