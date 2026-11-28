#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""arXiv PDF 批量下载 —— 全文级知识库的第一步（毕设大纲 3.2）。

**为什么需要全文级**
------------------
摘要级知识库（`corpus/index/bge-m3-title_abstract/`）的 Recall@1 高达 93.2%，
但那是**装置造成的天花板**：`eval/v1` 的 250 道正常题，证据字段本来就是从摘要里
逐字摘的（`evidence_verbatim_in_abstract` 全为 True），知识库粒度也是摘要 → 两者同源。
要论证切分粒度 / top-k / 重排序的优劣，必须有**全文级**这一档做对照。

**不花 LLM 的钱**：arXiv PDF 免费，下载后本地解析，全程零 API 调用。

用法:
    python src/ingest/fetch_pdfs.py --limit 5      # 试下 5 篇
    python src/ingest/fetch_pdfs.py                # 全量 143 篇
    python src/ingest/fetch_pdfs.py --missing-only # 只补缺失的（断点续跑）

输出 data/pdfs/<arxiv_id>.pdf（体量大，不入库；.gitignore 已忽略 data/*）。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data" / "arxiv_raw.jsonl"
PDF_DIR = ROOT / "data" / "pdfs"

# arXiv 对 PDF 下载没有 API 那么严的限流，但仍要克制：间隔 2 秒，避免被封。
SLEEP_BETWEEN = 2.0
UA = "VeriCite/0.1 (academic research; contact via project repo)"


def load_ids(path: Path) -> list[tuple[str, str]]:
    """返回 [(arxiv_id, pdf_url)]。"""
    out: list[tuple[str, str]] = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            aid = r["arxiv_id"]
            url = r.get("pdf_url") or f"https://arxiv.org/pdf/{aid}"
            out.append((aid, url))
    return out


def fetch_pdf(url: str, dst: Path, retries: int = 4) -> tuple[bool, str]:
    """下载单个 PDF。返回 (是否成功, 说明)。已存在且是合法 PDF 则直接跳过。"""
    if dst.exists() and dst.stat().st_size > 1024:
        with dst.open("rb") as f:
            if f.read(5) == b"%PDF-":
                return True, f"已存在 {dst.stat().st_size // 1024}KB"

    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = resp.read()
            if not data.startswith(b"%PDF-"):
                # arXiv 有时返回 HTML 错误页
                return False, f"非 PDF 内容（{len(data)} 字节）"
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)
            return True, f"{len(data) // 1024}KB"
        except Exception as exc:  # noqa: BLE001
            if attempt == retries:
                return False, f"{type(exc).__name__}: {str(exc)[:60]}"
            time.sleep(3 * attempt)
    return False, "重试耗尽"


def main() -> int:
    ap = argparse.ArgumentParser(description="批量下载 arXiv PDF（全文级知识库用）")
    ap.add_argument("--source", type=Path, default=SOURCE)
    ap.add_argument("--out-dir", type=Path, default=PDF_DIR)
    ap.add_argument("--limit", type=int, default=None, help="只下前 N 篇")
    ap.add_argument("--missing-only", action="store_true", help="只补缺失的")
    ap.add_argument("--sleep", type=float, default=SLEEP_BETWEEN)
    args = ap.parse_args()

    papers = load_ids(args.source)
    if args.missing_only:
        papers = [(a, u) for a, u in papers
                  if not (args.out_dir / f"{a}.pdf").exists()]
    if args.limit:
        papers = papers[:args.limit]

    if not papers:
        print("没有需要下载的 PDF ✅")
        return 0

    print(f"待下载 {len(papers)} 篇 | 输出 {args.out_dir}")
    ok = fail = 0
    failures: list[tuple[str, str]] = []

    for i, (aid, url) in enumerate(papers, 1):
        dst = args.out_dir / f"{aid}.pdf"
        good, note = fetch_pdf(url, dst)
        if good:
            ok += 1
            print(f"  [{i}/{len(papers)}] {aid} OK {note}")
        else:
            fail += 1
            failures.append((aid, note))
            print(f"  [{i}/{len(papers)}] {aid} 失败: {note}")
        if i < len(papers):
            time.sleep(args.sleep)

    total_bytes = sum(p.stat().st_size for p in args.out_dir.glob("*.pdf"))
    manifest = {
        "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "requested": len(papers),
        "ok": ok,
        "failed": fail,
        "failures": [{"arxiv_id": a, "reason": r} for a, r in failures],
        "total_bytes": total_bytes,
        "source": str(args.source.relative_to(ROOT).as_posix()),
    }
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print("\n===== 下载完成 =====")
    print(f"成功 {ok} | 失败 {fail} | 总体积 {total_bytes / 1e6:.1f} MB")
    if failures:
        print("失败清单:")
        for a, r in failures:
            print(f"  {a}: {r}")
    print(f"清单: {args.out_dir / '_manifest.json'}")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
