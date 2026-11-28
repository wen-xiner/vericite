#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""PDF 解析 + 文档切分 —— 全文级知识库的第二步（毕设大纲 3.2）。

**解析器选型：pdfplumber（本机唯一可行方案）**
--------------------------------------------
大纲原本写的是「GROBID 优先 / pdfplumber 回退」。本机实测**无 Docker、无 Java**，
而 GROBID 必须跑在 Docker 容器或本地 Java 服务里（2026-09-10 核实）→ GROBID 在本环境
不可用。所以直接走 pdfplumber（已装），并在论文里写明这个取舍的工程原因。
这是一处**工程约束下的降级**，不是没考虑：GROBID 的优势在于能识别章节结构
（title/abstract/section/body/reference），pdfplumber 只能出连续文本流。

**切分策略**
-----------
按字符窗口滑动切分，带重叠。默认 `size=1000 / overlap=200`（约 250 词 / 50 词重叠）。
不用固定 token 是因为本模块刻意不依赖 tokenizer（保持零重依赖，纯文本处理）。
切分粒度是第 4.4 节消融实验的一维，故 size/overlap 都做成参数。

**清理**
-------
pdfplumber 常把页眉页脚、参考文献区、行内换行一起吐出来。这里做轻量清理：
  * 合并被硬换行截断的句子（行尾无句末标点且下一行小写开头 → 接上）；
  * 丢弃纯数字/纯符号行（页码）；
  * 丢弃明显的参考文献条目行（以 `[n]` 开头）。
**不做**过度加工 —— 保留原文，让切分粒度的差异能被实验测出来。

用法:
    python src/ingest/parse_pdfs.py --limit 3       # 试跑 3 篇，看切分质量
    python src/ingest/parse_pdfs.py                 # 全量
    python src/ingest/parse_pdfs.py --size 1500 --overlap 300   # 消融：更大切片

输出 corpus/fulltext/<arxiv_id>.jsonl（每行一个切片），以及 corpus/fulltext/_stats.json。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

PDF_DIR = ROOT / "data" / "pdfs"
SOURCE = ROOT / "data" / "arxiv_raw.jsonl"
OUT_DIR = ROOT / "corpus" / "fulltext"

DEFAULT_SIZE = 1000
DEFAULT_OVERLAP = 200

# 页码行：纯数字，或 "12 / 34" 这类
_PAGE_NUM = re.compile(r"^\s*(page\s*)?\d{1,4}(\s*/\s*\d{1,4})?\s*$", re.I)
# 参考文献条目（pdfplumber 常把它们混进正文）
_REF_LINE = re.compile(r"^\s*\[\d{1,3}\]\s")
# 行尾是句末标点 → 这个换行是正常的段落边界，不该合并
_SENT_END = re.compile(r"[.!?:;)\]\u201d\u2019]\s*$")


def clean_text(raw: str) -> str:
    """轻量清理：丢页码 / 参考文献行，合并硬换行。"""
    lines: list[str] = []
    for ln in raw.split("\n"):
        s = ln.strip()
        if not s:
            lines.append("")          # 保留空行作为段落边界
            continue
        if _PAGE_NUM.match(s):
            continue
        if _REF_LINE.match(s):
            continue
        lines.append(s)

    out: list[str] = []
    for s in lines:
        if s == "":
            out.append("\n")
            continue
        if out and out[-1] != "\n" and not _SENT_END.search(out[-1]):
            # 上一行没有句末标点，且这一行以小写/逗号开头 → 是被硬换行截断的句子
            if s[:1].islower() or s[:1] in ",;":
                out[-1] = out[-1] + " " + s
                continue
        out.append(s)

    text = "\n".join(out)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# ⚠️ **必须显式调 x_tolerance，否则词间空格会大面积丢失。**
# 2026-10-10 实测：pdfplumber 默认 x_tolerance 在 arXiv 双栏/紧排模板下，会把相邻词粘成
#   "LargeLanguageModels(LLMs)oftenproduce"、"TeagueMcMillan" —— 严重影响嵌入质量
#   （bge-m3 见到的是"不存在的长词"）。
# 改成 x_tolerance=1.5 后恢复正常："Large Language Models (LLMs) of"、"Teague McMillan"。
# 这是 pdfplumber 在这类 PDF 上的默认行为缺陷，不是我们的代码 bug，但**必须绕开**。
X_TOLERANCE = 1.5
Y_TOLERANCE = 3


def extract_pdf(path: Path) -> tuple[str, int]:
    """返回 (全文, 页数)。页眉页脚已通过丢弃页码行做了粗略处理。"""
    import pdfplumber

    pages: list[str] = []
    with pdfplumber.open(path) as pdf:
        n = len(pdf.pages)
        for page in pdf.pages:
            t = page.extract_text(x_tolerance=X_TOLERANCE, y_tolerance=Y_TOLERANCE) or ""
            if t.strip():
                pages.append(t)
    return "\n".join(pages), n


def chunk_text(text: str, size: int, overlap: int) -> list[str]:
    """字符窗口滑动切分。优先在段落/句子边界断开，避免把句子切一半。"""
    if not text:
        return []
    chunks: list[str] = []
    start = 0
    n = len(text)
    while start < n:
        end = min(start + size, n)
        if end < n:
            # 在 [end-150, end] 里找最近的段落/句子边界
            window = text[max(start + size // 2, end - 150):end]
            best = -1
            for pat in ("\n\n", "。", ". ", "\n", "；", "; "):
                i = window.rfind(pat)
                if i > best:
                    best = i
            if best > 0:
                end = max(start + size // 2, end - 150) + best + 1
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= n:
            break
        start = max(end - overlap, start + 1)
    return chunks


def arxiv_id_from_pdf(p: Path) -> str:
    """文件名去掉 .pdf。arXiv 的 id 形如 2409.01864，本身就安全，无需再处理。"""
    return p.stem


def main() -> int:
    ap = argparse.ArgumentParser(description="PDF 解析与切分（全文级知识库）")
    ap.add_argument("--pdf-dir", type=Path, default=PDF_DIR)
    ap.add_argument("--source", type=Path, default=SOURCE)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR)
    ap.add_argument("--size", type=int, default=DEFAULT_SIZE, help="切片字符数")
    ap.add_argument("--overlap", type=int, default=DEFAULT_OVERLAP, help="重叠字符数")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--overwrite", action="store_true", help="重解析已存在的")
    args = ap.parse_args()

    if args.overlap >= args.size:
        raise SystemExit("overlap 必须小于 size")

    # 题录：拿标题，便于切片里带上论文题名
    titles: dict[str, str] = {}
    with args.source.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                r = json.loads(line)
                titles[r["arxiv_id"]] = r.get("title", "")

    pdfs = sorted(args.pdf_dir.glob("*.pdf"))
    if not pdfs:
        raise SystemExit(f"{args.pdf_dir} 下没有 PDF，先跑 src/ingest/fetch_pdfs.py")
    if args.limit:
        pdfs = pdfs[:args.limit]

    args.out_dir.mkdir(parents=True, exist_ok=True)
    print(f"待解析 {len(pdfs)} 篇 | size={args.size} overlap={args.overlap} | 输出 {args.out_dir}")

    ok = fail = 0
    failures: list[tuple[str, str]] = []
    stats: list[dict] = []
    t0 = time.time()

    for i, pdf in enumerate(pdfs, 1):
        aid = arxiv_id_from_pdf(pdf)
        out_path = args.out_dir / f"{aid}.jsonl"
        if out_path.exists() and not args.overwrite:
            ok += 1
            continue
        try:
            raw, pages = extract_pdf(pdf)
            text = clean_text(raw)
            if len(text) < 500:
                raise ValueError(f"解析出文本过短（{len(text)} 字符），可能是扫描版")
            chunks = chunk_text(text, args.size, args.overlap)
            with out_path.open("w", encoding="utf-8", newline="\n") as f:
                for ci, ch in enumerate(chunks):
                    f.write(json.dumps({
                        "chunk_id": f"{aid}-{ci:03d}",
                        "arxiv_id": aid,
                        "title": titles.get(aid, ""),
                        "idx": ci,
                        "text": ch,
                        "chars": len(ch),
                    }, ensure_ascii=False) + "\n")
            stats.append({"arxiv_id": aid, "pages": pages, "chars": len(text),
                          "chunks": len(chunks)})
            ok += 1
            print(f"  [{i}/{len(pdfs)}] {aid} {pages}页 {len(text)}字 → {len(chunks)} 片")
        except Exception as exc:  # noqa: BLE001
            fail += 1
            failures.append((aid, f"{type(exc).__name__}: {str(exc)[:70]}"))
            print(f"  [{i}/{len(pdfs)}] {aid} 失败: {type(exc).__name__}: {str(exc)[:70]}")

    summary = {
        "parsed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "chunk_size": args.size,
        "chunk_overlap": args.overlap,
        "parser": "pdfplumber",
        "parser_note": "本机无 Docker / 无 Java，GROBID 不可用（工程约束下的降级）",
        "docs_ok": ok,
        "docs_failed": fail,
        "failures": [{"arxiv_id": a, "reason": r} for a, r in failures],
        "total_chunks": sum(s["chunks"] for s in stats),
        "median_chars": sorted(s["chars"] for s in stats)[len(stats) // 2] if stats else 0,
        "median_chunks": sorted(s["chunks"] for s in stats)[len(stats) // 2] if stats else 0,
        "elapsed_sec": round(time.time() - t0, 1),
        "per_doc": stats,
    }
    (args.out_dir / "_stats.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print("\n===== 解析完成 =====")
    print(f"成功 {ok} | 失败 {fail} | 切片总数 {summary['total_chunks']} | "
          f"耗时 {summary['elapsed_sec']}s")
    print(f"正文中位长度 {summary['median_chars']} 字 | 每篇中位切片数 {summary['median_chunks']}")
    if failures:
        print("失败清单:")
        for a, r in failures:
            print(f"  {a}: {r}")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
