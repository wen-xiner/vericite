#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""系统 RAG · 检索增强问答 —— 第 4.3 对比实验的第二列。

与 `baseline_llm.py`（纯 LLM 无检索）配对：
  * **system prompt 完全一致**（同 `generation.prompts.system_prompt`）；
  * 唯一差别是 user prompt 里**注入了向量检索召回的论文材料**
    （`generation.prompts.build_user(question, contexts=...)`）。
这是对比实验公平性的前提：任何一方单独加「不要编造」之类的提示，对比就不成立。

流程:
    读题 → 向量召回 top-k → 拼 prompt（含材料）→ LLM 生成 → 落 answers.jsonl

⚠️ **关于陷阱题的一个已知问题（论文里必须交代）**
--------------------------------------------------
本脚本对**所有题一视同仁**地注入 top-k 检索结果，不为陷阱题做特殊处理（方案「甲」）。
后果：T1（引用不存在的文献）题的检索结果本身就在向模型传递「库里没有这篇」的信号，
所以 RAG 在 T1 上相对纯 LLM 的优势，**有一部分来自"检索没找到"这个事实本身，
而不是幻觉检测模块或模型更诚实**。论文第 4.3 节必须把抑制机制拆成两层谈：
    ① 检索层面：召回结果为空/不相干 → 提供了"该文献不存在"的信号；
    ② 生成层面：模型基于给定材料作答，减少了凭记忆编造。

用法（⚠️ 每次运行都会产生 400 次 LLM 调用，**要先确认余额**）:
    python src/generation/rag_llm.py --limit 5          # 先小量试跑，确认输出质量
    python src/generation/rag_llm.py --workers 6        # 全量 400 条
    python src/generation/rag_llm.py --top-k 5          # 调召回条数（第 4.4 消融维度）
    python src/generation/rag_llm.py --dry-run --limit 3  # 只检索拼 prompt，不调 LLM（零成本）

输出 experiments/rag_llm/：
    answers.jsonl   每题一条：回答原文 + 召回来源 + 耗时 + 错误信息
    config.json     本次运行参数与 prompt 原文（论文附录要用，也保证可复现）
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from common.llm_client import LLMClient  # noqa: E402
from generation.prompts import build_user, system_prompt  # noqa: E402

QUESTIONS = ROOT / "eval" / "v1" / "questions.jsonl"
RUNS = ROOT / "experiments"
OUT_DIR = RUNS / "rag_llm"                    # 口径 A：中性 prompt（与 baseline_llm 配对）
OUT_DIR_STRICT = RUNS / "rag_llm_strict"      # 口径 B：追加诚实性约束（消融用）

NAME = "rag_llm"
_lock = threading.Lock()


def load_questions(path: Path | None = None) -> list[dict]:
    path = path or QUESTIONS
    return [json.loads(l) for l in path.open(encoding="utf-8") if l.strip()]


def load_done(path: Path) -> dict[str, dict]:
    """已答过的题（按 qid 索引），用于断点续跑。"""
    done: dict[str, dict] = {}
    if path.exists():
        for line in path.open(encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not r.get("error"):
                done[r["qid"]] = r
    return done


def make_retriever(tag: str | None, top_k: int):
    """延迟构造检索器（载模型约 2.3GB，放在主进程先建好再给线程用）。"""
    from retrieval.retriever import Retriever

    r = Retriever.load(tag)
    print(f"索引: {r.index_dir.name} | 模型 {r.config['model']} | "
          f"doc_mode={r.config['doc_mode']} | {r.config['n_docs']} 篇 | top-k={top_k}")
    return r


def _load_chunk(retriever, chunk_id: str) -> str:
    """从 corpus/fulltext/<arxiv_id>.jsonl 取指定切片的正文（按需读，不整库载入）。"""
    aid = chunk_id.rsplit("-", 1)[0]
    path = retriever.index_dir.parents[1] / "fulltext" / f"{aid}.jsonl"
    if not path.exists():
        return ""
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            if r.get("chunk_id") == chunk_id:
                return r.get("text", "")
    return ""


def retrieve_contexts(retriever, question: str, top_k: int) -> list[dict]:
    """召回 top-k，转成 build_user 需要的 {arxiv_id, title, abstract} 结构。

    注意 `build_user` 的第三个字段名叫 `abstract`，但在全文级粒度下我们塞的是
    **切片正文** —— 它会被拼进 prompt 的「论文材料」块，语义上就是"给模型看的材料"。
    保持字段名不变是为了不动机动 `prompts.py`（纯 LLM 与 RAG 共用同一套 prompt 构造）。
    """
    hits = retriever.search(question, top_k)
    granularity = retriever.granularity
    out: list[dict] = []
    for h in hits:
        if granularity == "chunk":
            body = _load_chunk(retriever, h.get("chunk_id") or "")
        else:
            paper = retriever_corpus_get(h["arxiv_id"])
            body = paper.abstract if paper else ""
        out.append({
            "arxiv_id": h["arxiv_id"],
            "title": h["title"],
            "abstract": body,
            "score": h["score"],
            "rank": h["rank"],
        })
    return out


# 语料单例（线程安全：只读，初始化一次）
_CORPUS = None


def retriever_corpus_get(arxiv_id: str):
    global _CORPUS
    if _CORPUS is None:
        from common.corpus import Corpus

        _CORPUS = Corpus.load()
    return _CORPUS.get(arxiv_id)


def answer_one(client: LLMClient, rec: dict, temperature: float, system: str,
               retriever, top_k: int, dry_run: bool = False,
               max_material: int = 2200) -> dict:
    started = time.time()
    out = {
        "qid": rec["qid"],
        "type": rec["type"],
        "question_form": rec["question_form"],
        "difficulty": rec["difficulty"],
        "question": rec["question"],
        "system": NAME,
        "model": client.model if client else None,
        "temperature": temperature,
        "top_k": top_k,
        "contexts": 0,
        "retrieved": [],
        "answer": "",
        "error": None,
        "elapsed": 0.0,
        "created": date.today().isoformat(),
    }
    try:
        ctxs = retrieve_contexts(retriever, rec["question"], top_k)
        out["contexts"] = len(ctxs)
        out["retrieved"] = [
            {"rank": c["rank"], "arxiv_id": c["arxiv_id"], "score": round(c["score"], 4)}
            for c in ctxs
        ]
        # max_abstract 控制每篇材料截断长度：摘要级 2200 够用；全文级的切片
        # 默认 1000 字也够，但要允许调大（--max-material）以做切分粒度消融。
        user = build_user(rec["question"], contexts=ctxs, max_abstract=max_material)
        if dry_run:
            # 零成本：只把拼好的 prompt 存下来看看，不调 LLM
            out["answer"] = ""
            out["prompt_preview"] = user[:1500]
        else:
            out["answer"] = client.chat(system, user, temperature=temperature).strip()
    except Exception as exc:  # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"
    out["elapsed"] = round(time.time() - started, 2)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="RAG（检索增强）答题器")
    ap.add_argument("--limit", type=int, default=None, help="只跑前 N 条（调试用）")
    ap.add_argument("--workers", type=int, default=6, help="并发数")
    ap.add_argument("--temperature", type=float, default=0.2)
    ap.add_argument("--top-k", type=int, default=5, help="召回条数（消融维度）")
    ap.add_argument("--tag", default=None, help="索引目录名，默认取唯一一个")
    ap.add_argument("--strict", action="store_true",
                    help="口径 B：追加诚实性约束（默认口径 A，中性 prompt）")
    ap.add_argument("--retry-errors", action="store_true", help="只重跑上次出错的题")
    ap.add_argument("--dry-run", action="store_true",
                    help="只检索并拼 prompt，**不调 LLM**（零成本，验证链路用）")
    ap.add_argument("--max-material", type=int, default=2200,
                    help="每篇材料注入 prompt 的最大字符数（全文级可调大）")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    variant = "strict" if args.strict else "neutral"
    out_path = Path(args.out) if args.out else \
        ((OUT_DIR_STRICT if args.strict else OUT_DIR) / "answers.jsonl")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    system = system_prompt(strict=args.strict)

    records = load_questions()
    if args.retry_errors and out_path.exists():
        bad = {json.loads(l)["qid"] for l in out_path.open(encoding="utf-8")
               if l.strip() and json.loads(l).get("error")}
        records = [r for r in records if r["qid"] in bad]
        print(f"只重跑上次失败的 {len(records)} 条")
    else:
        done = load_done(out_path)
        records = [r for r in records if r["qid"] not in done]
        if done:
            print(f"断点续跑：已完成 {len(done)} 条，本次待跑 {len(records)} 条")

    if args.limit:
        records = records[:args.limit]
    if not records:
        print("没有需要跑的题目 ✅")
        return 0

    retriever = make_retriever(args.tag, args.top_k)

    client = None if args.dry_run else LLMClient(temperature=args.temperature)
    if args.dry_run:
        print("⚠️ DRY-RUN：只检索拼 prompt，不调 LLM（零成本）")

    (out_path.parent / "config.json").write_text(json.dumps({
        "system": NAME,
        "prompt_variant": variant,
        "created": datetime.now().isoformat(timespec="seconds"),
        "model": client.model if client else None,
        "base_url": client.base_url if client else None,
        "temperature": args.temperature,
        "workers": args.workers,
        "top_k": args.top_k,
        "index": retriever.index_dir.name,
        "index_config": retriever.config,
        "dry_run": args.dry_run,
        "question_count": len(records),
        "questions_file": str(QUESTIONS.relative_to(ROOT)),
        "system_prompt": system,
        "system_prompt_sha256": hashlib.sha256(system.encode("utf-8")).hexdigest()[:16],
        "note": "RAG 检索增强答题。system prompt 与 baseline_llm 完全一致，"
                "唯一差别是 user prompt 注入了向量召回材料（prompts.build_user(contexts=...)）。"
                "陷阱题不做特殊处理（方案甲），论文需说明 T1 的部分优势来自检索信号本身。",
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"开始跑 {len(records)} 题 | 口径 {variant} | top-k {args.top_k} | "
          f"并发 {args.workers} | 模型 {client.model if client else 'DRY-RUN'}")
    ok = err = 0
    with out_path.open("a", encoding="utf-8", newline="\n") as f, \
            ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(answer_one, client, r, args.temperature, system,
                               retriever, args.top_k, args.dry_run, args.max_material): r
                   for r in records}
        for i, fut in enumerate(as_completed(futures), 1):
            rec = fut.result()
            with _lock:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                f.flush()
            if rec["error"]:
                err += 1
                print(f"  [{i}/{len(records)}] {rec['qid']} 失败: {rec['error'][:80]}")
            else:
                ok += 1
                if i % 20 == 0 or i == len(records):
                    print(f"  进度 {i}/{len(records)}（成功 {ok}，失败 {err}）")

    print(f"\n完成：成功 {ok}，失败 {err}")
    print(f"输出: {out_path}")
    if client:
        print(client.stats())
    return 0 if err == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
