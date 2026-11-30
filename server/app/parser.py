"""稿件解析：从 docx 里抽出正文段落、参考文献条目，以及正文中的引用位置。

这层是**规则解析**，不是模型抽取，原因有两个：
  * 稿件解析的误差会直接污染后续三层核验，用一个不稳定环节打底不划算；
  * 规则的行为可复现、可解释，出错时能定位到具体一条正则。

能处理的是学术论文里最常见的两类著录格式（GB/T 7714 中英文条目），
处理不了的不猜：直接标 parse_status=failed 进待补录清单，带原因。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from docx import Document

# 参考文献段落的小标题
REF_HEADING = re.compile(
    r"^\s*(参\s*考\s*文\s*献|references|bibliography|reference list)\s*[:：]?\s*$", re.I
)

# 条目起始：`[1] xxx` / `1. xxx` / `1、xxx` / `1) xxx`
ENTRY_START = re.compile(r"^\s*(?:\[(\d+)\]|(\d+)\s*[\.、\)）])\s*")

# 正文引用标记：`[3]` / `[3,5]` / `[3-5]` / `[3–5]`
CITE = re.compile(r"\[(\d+(?:\s*[,，\-–—]\s*\d+)*)\]")

YEAR = re.compile(r"(?<!\d)(19|20)\d{2}(?!\d)")
ARXIV = re.compile(r"arXiv:\s*(\d{4}\.\d{4,5})", re.I)
DOI = re.compile(r"10\.\d{4,9}/[^\s,;，；]+")

# 章节标题：`3` / `3.1` / `三、` 开头且不长
HEADING_LIKE = re.compile(r"^\s*(?:\d+(?:\.\d+)*[\.、\s]|[一二三四五六七八九十]+[、\.])")


@dataclass
class ParseResult:
    paragraphs: list[dict] = field(default_factory=list)
    entries: list[dict] = field(default_factory=list)
    citations: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok_count(self) -> int:
        return sum(1 for e in self.entries if e["status"] == "ok")

    @property
    def failed_count(self) -> int:
        return sum(1 for e in self.entries if e["status"] != "ok")


def expand_numbers(inner: str) -> list[int]:
    """把 `3,5` / `3-5` 展开成编号列表。"""
    nums: list[int] = []
    for part in re.split(r"[,，]", inner):
        part = part.strip()
        if not part:
            continue
        pieces = re.split(r"[-–—]", part)
        if len(pieces) == 2:
            try:
                lo, hi = int(pieces[0]), int(pieces[1])
            except ValueError:
                continue
            # 区间过大多半是页码之类的误匹配，不展开
            if 0 < lo and 0 < hi - lo <= 50:
                nums.extend(range(lo, hi + 1))
        else:
            try:
                nums.append(int(part))
            except ValueError:
                continue
    return nums


def split_entries(lines: list[str]) -> list[tuple[int | None, str]]:
    """把参考文献段落切成 (编号, 原文)。编号取不到的返回 None，由调用方按顺序补。"""
    out: list[tuple[int | None, str]] = []
    for line in lines:
        text = line.strip()
        if not text:
            continue
        m = ENTRY_START.match(text)
        if m:
            no = int(m.group(1) or m.group(2))
            out.append((no, text))
        elif out:
            # 没有编号行 = 上一条的续行（题名折行很常见）
            out[-1] = (out[-1][0], out[-1][1] + " " + text)
        else:
            out.append((None, text))
    return out


def parse_entry_fields(raw: str) -> dict:
    """尽力拆出作者 / 题名 / 年份 / 编号。拆不出题名就算失败，不硬凑。"""
    text = ENTRY_START.sub("", raw).strip()
    text = re.sub(r"\s+", " ", text)

    # 去掉文献类型标识 [J] [C] [D] [EB/OL] 之类，避免干扰切分
    cleaned = re.sub(r"\[(?:J|C|D|M|N|R|S|P|G|EB/OL|Z)\]", ".", text)

    # 作者段 → 题名段：按第一个句点切
    parts = re.split(r"\.\s*", cleaned, maxsplit=2)
    authors = parts[0].strip(" .") if parts else ""
    title = parts[1].strip(" .") if len(parts) > 1 else ""
    rest = parts[2].strip(" .") if len(parts) > 2 else ""

    year_m = YEAR.search(rest) or YEAR.search(cleaned)
    arxiv_m = ARXIV.search(cleaned)
    doi_m = DOI.search(cleaned)

    # 出版信息：年份之前那一截通常就是刊名/会议名
    venue = ""
    if year_m:
        head = rest[: year_m.start()].strip(" .,;，；")
        venue = head[:60]

    status, error = "ok", None
    if not title:
        status, error = "failed", "未能切出题名：条目缺少句点分隔或格式非常见著录样式"
    elif len(title) < 8:
        status, error = "failed", f"题名过短（{title}），疑似切分位置错误"
    elif not (year_m or arxiv_m or doi_m):
        status, error = "failed", "缺少年份与文献编号，无法进入存在性核验"

    return {
        "raw": raw,
        "title": title,
        "authors": authors if status == "ok" else "",
        "year": year_m.group(0) if year_m else "",
        "venue": venue,
        "doi": doi_m.group(0) if doi_m else "",
        "arxiv_id": arxiv_m.group(1) if arxiv_m else "",
        "status": status,
        "error": error,
    }


def strip_citations(text: str, valid_nos: set[int]) -> tuple[str, list[tuple[int, int]]]:
    """从正文里摘掉引用标记，返回（纯文本, [(条目号, 插入位置)])。

    只认编号落在参考文献表里的标记——正文里的 `[1]` 也可能是图表编号或数学区间，
    一律当引用会把角标插到莫名其妙的地方。
    """
    pieces: list[str] = []
    cites: list[tuple[int, int]] = []
    last = 0
    consumed = 0  # 已输出文本长度，用来算偏移

    for m in CITE.finditer(text):
        nums = [n for n in expand_numbers(m.group(1)) if n in valid_nos]
        if not nums:
            continue
        chunk = text[last : m.start()]
        pieces.append(chunk)
        consumed += len(chunk)
        for n in nums:
            cites.append((n, consumed))
        last = m.end()

    pieces.append(text[last:])
    return "".join(pieces), cites


def looks_like_heading(text: str) -> bool:
    t = text.strip()
    if not t or len(t) > 32:
        return False
    if re.search(r"[。．.!?；;：:]$", t):
        return False
    return bool(HEADING_LIKE.match(t))


def parse_docx(path: Path) -> ParseResult:
    doc = Document(str(path))
    lines = [p.text.strip() for p in doc.paragraphs]

    ref_idx = next((i for i, t in enumerate(lines) if REF_HEADING.match(t)), None)
    body_lines = lines[:ref_idx] if ref_idx is not None else lines
    ref_lines = lines[ref_idx + 1 :] if ref_idx is not None else []

    result = ParseResult()
    if ref_idx is None:
        result.warnings.append("没有找到「参考文献」小标题，全文按正文处理，未抽出任何条目")

    # ---- 参考文献条目 ----
    next_no = 1
    for no, raw in split_entries(ref_lines):
        if no is None:
            no = next_no
        next_no = max(next_no, no + 1)
        fields = parse_entry_fields(raw)
        result.entries.append({"no": no, **fields})

    valid_nos = {e["no"] for e in result.entries}

    # ---- 正文段落 + 引用位置 ----
    seq = 0
    pending_heading = ""
    first_content = True
    for raw in body_lines:
        text = raw.strip()
        if not text:
            continue

        # 文档标题：第一个非空段落，短且不带句末标点。单独成段，只出标题不出正文
        if first_content and len(text) <= 40 and not re.search(r"[。．.]", text):
            seq += 1
            result.paragraphs.append({"seq": seq, "heading": text, "text": ""})
            first_content = False
            continue
        first_content = False

        if looks_like_heading(text):
            seq += 1
            result.paragraphs.append({"seq": seq, "heading": text, "text": ""})
            pending_heading = ""
            continue

        plain, cites = strip_citations(text, valid_nos)
        if not plain.strip():
            continue
        seq += 1
        result.paragraphs.append(
            {"seq": seq, "heading": pending_heading, "text": plain}
        )
        pending_heading = ""  # 标题只挂在该标题后的第一段
        for entry_no, pos in cites:
            result.citations.append(
                {"entryNo": entry_no, "paragraphSeq": seq, "charStart": pos, "charEnd": pos}
            )

    if result.entries and not result.citations:
        result.warnings.append("抽到了条目，但正文里没有匹配到任何引用标记，正文与条目可能对不上")
    if not result.entries:
        result.warnings.append("没有抽到参考文献条目，请检查文末是否有「参考文献」一节")

    return result
