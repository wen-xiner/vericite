#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""知识库向量索引构建 —— 毕设大纲 3.2（arXiv 拉取 / PDF 解析 / 切分向量化）的最后一环。

**当前档位：摘要级（document-level）**
--------------------------------------
一个文档单元 = 一篇论文，向量取自「标题 + 摘要」。不依赖 PDF 解析，先打通
「向量召回 → 引用约束生成 → 三层幻觉检测」的端到端闭环。

⚠️ 已知装置局限（论文里必须写明）
--------------------------------
`eval/v1/questions.jsonl` 的 400 条题里，250 道正常题的证据**逐字取自摘要**
（`verification.evidence_verbatim_in_abstract` 全为 True，2026-09-23 全量核实）。
出题粒度 = 摘要，若知识库粒度也用摘要，**检索层会偏容易**，Recall@k 天然偏高，
不能用来论证"检索策略优劣"。全文级（PDF 解析 + 切片）留作后续对照实验。

用法:
    python src/retrieval/build_index.py                          # 默认 bge-m3 + 标题+摘要
    python src/retrieval/build_index.py --doc-mode abstract      # 只摘要（消融用）
    python src/retrieval/build_index.py --tag my-tag             # 自定义产物目录名
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from common.textutil import norm_arxiv_id, norm_space  # noqa: E402
from retrieval.embedder import DEFAULT_MODEL, Embedder, model_slug  # noqa: E402

DEFAULT_SOURCE = ROOT / "data" / "arxiv_raw.jsonl"
DEFAULT_FULLTEXT_DIR = ROOT / "corpus" / "fulltext"
DEFAULT_OUT_ROOT = ROOT / "corpus" / "index"

# 两种粒度（第 4.4 节消融实验的一维）
#   doc   —— 摘要级：一个文档单元 = 一篇论文，文本 = 标题 + 摘要
#   chunk —— 全文级：文档单元 = 一个切片，文本 = 论文标题 + 切片正文
GRANULARITIES = ("doc", "chunk")

# doc 粒度下的文本构造方式
DOC_MODES = ("title_abstract", "abstract")


def build_doc_text(rec: dict, mode: str) -> str:
    title = norm_space(rec.get("title", ""))
    abstract = norm_space(rec.get("abstract", ""))
    if mode == "abstract":
        return abstract
    if mode == "title_abstract":
        return f"{title}\n{abstract}"
    raise ValueError(f"未知 doc-mode: {mode}")


def load_source(path: Path) -> list[dict]:
    recs: list[dict] = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                recs.append(json.loads(line))
    if not recs:
        raise SystemExit(f"语料为空: {path}")
    return recs


def load_chunks(fulltext_dir: Path) -> list[dict]:
    """载入全文切片。每篇一个 jsonl（corpus/fulltext/<id>.jsonl），跳过 _stats.json。"""
    units: list[dict] = []
    files = sorted(p for p in fulltext_dir.glob("*.jsonl") if not p.name.startswith("_"))
    if not files:
        raise SystemExit(f"{fulltext_dir} 下没有切片，先跑 src/ingest/parse_pdfs.py")
    for p in files:
        with p.open(encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    units.append(json.loads(line))
    return units


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description="构建 VeriCite 向量索引（摘要级 / 全文级）")
    ap.add_argument("--granularity", choices=GRANULARITIES, default="doc",
                    help="doc=摘要级（一篇一个向量）；chunk=全文级（一个切片一个向量）")
    ap.add_argument("--source", type=Path, default=DEFAULT_SOURCE,
                    help="[doc] 语料 jsonl 路径")
    ap.add_argument("--fulltext-dir", type=Path, default=DEFAULT_FULLTEXT_DIR,
                    help="[chunk] 切片目录，由 parse_pdfs.py 产出")
    ap.add_argument("--out-root", type=Path, default=DEFAULT_OUT_ROOT, help="索引根目录")
    ap.add_argument("--model", default=DEFAULT_MODEL, help="嵌入模型（须支持中英跨语）")
    ap.add_argument("--doc-mode", choices=DOC_MODES, default="title_abstract",
                    help="[doc] 文档文本构造方式")
    ap.add_argument("--tag", default=None, help="产物子目录名，默认自动生成")
    ap.add_argument("--batch-size", type=int, default=16)
    ap.add_argument("--max-seq-length", type=int, default=512)
    args = ap.parse_args()

    import faiss  # 延迟导入：--help / 语法检查不该依赖装好 faiss
    import numpy as np

    if args.granularity == "doc":
        recs = load_source(args.source)
        texts = [build_doc_text(r, args.doc_mode) for r in recs]
        units = [{
            "arxiv_id": norm_arxiv_id(r["arxiv_id"]),
            "title": norm_space(r.get("title", "")),
            "primary_category": r.get("primary_category", ""),
            "published": (r.get("published") or "")[:10],
            "abs_len": len(norm_space(r.get("abstract", ""))),
        } for r in recs]
        default_tag = f"{model_slug(args.model)}-{args.doc_mode}"
        unit_name = "paper"
        src_path = args.source
        print(f"语料 {len(recs)} 篇 | doc-mode={args.doc_mode} | 模型={args.model}")
    else:
        chunks = load_chunks(args.fulltext_dir)
        # 切片自带的 title 也进向量：同一篇的各个切片靠标题保持一致的主题锚点
        texts = [f"{c.get('title', '')}\n{c['text']}" for c in chunks]
        units = [{
            "arxiv_id": norm_arxiv_id(c["arxiv_id"]),
            "chunk_id": c.get("chunk_id"),
            "title": norm_space(c.get("title", "")),
            "idx": c.get("idx"),
        } for c in chunks]
        default_tag = f"{model_slug(args.model)}-fulltext"
        unit_name = "chunk"
        src_path = args.fulltext_dir
        n_docs = len({u["arxiv_id"] for u in units})
        print(f"切片 {len(chunks)} 条 / 覆盖 {n_docs} 篇 | 模型={args.model}")

    t0 = time.time()
    emb = Embedder(args.model, max_seq_length=args.max_seq_length)
    vecs = np.asarray(emb.encode(texts, batch_size=args.batch_size), dtype="float32")
    n, dim = vecs.shape
    print(f"编码完成：{n} × {dim}（{time.time() - t0:.1f}s）")

    # 归一化向量 + 内积 == 余弦相似度
    index = faiss.IndexFlatIP(dim)
    index.add(vecs)

    tag = args.tag or default_tag
    out_dir = args.out_root / tag
    out_dir.mkdir(parents=True, exist_ok=True)

    faiss.write_index(index, str(out_dir / "index.faiss"))

    with (out_dir / "meta.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for i, u in enumerate(units):
            rec = {"idx": i}
            rec.update(u)
            rec["text_chars"] = len(texts[i])
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    config = {
        "tag": tag,
        "model": args.model,
        "dim": dim,
        "granularity": args.granularity,
        "doc_mode": args.doc_mode if args.granularity == "doc" else None,
        "n_docs": n,
        "n_papers": len({u["arxiv_id"] for u in units}),
        "max_seq_length": args.max_seq_length,
        "normalize_embeddings": True,
        "index_type": "IndexFlatIP",
        "unit": unit_name,
        "source": str(src_path.relative_to(ROOT).as_posix()),
        "source_sha256": sha256_of(src_path) if src_path.is_file() else None,
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "elapsed_sec": round(time.time() - t0, 1),
    }
    (out_dir / "config.json").write_text(
        json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print("\n===== 索引构建完成 =====")
    print(f"目录: {out_dir}")
    print(f"向量: {n} × {dim} | 单元: {unit_name} | 覆盖 {config['n_papers']} 篇")
    print(f"类型: IndexFlatIP（归一化后内积 = 余弦）")
    if config["source_sha256"]:
        print(f"语料 sha256: {config['source_sha256'][:16]}…")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
