#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import urllib.request
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
LISTED_DATA_DIR = ROOT / "v1" / "福建省上市公司日报v1" / "data"
LISTED_OUTPUT_DIR = ROOT / "v1" / "福建省上市公司日报v1" / "outputs"
STATIC_CNINFO = "https://static.cninfo.com.cn/"

FOCUS_RULES = {
    "分红权益": ["权益分派", "利润分配", "分红", "派息"],
    "回购增减持": ["回购", "减持", "增持"],
    "并购资产交易": ["收购", "并购", "重组", "股权转让", "出售资产", "购买资产", "对外投资", "增资"],
    "债券融资": ["可转债", "债券", "融资券", "募集资金", "现金管理"],
    "担保授信": ["担保", "授信", "贷款"],
    "监管风险": ["诉讼", "仲裁", "问询", "监管", "风险提示", "异常波动"],
    "治理激励": ["激励", "员工持股", "股东大会", "股东会", "董事会", "监事会"],
}

VALUE_PATTERNS = [
    r"\d+(?:,\d{3})*(?:\.\d+)?\s*万元",
    r"\d+(?:,\d{3})*(?:\.\d+)?\s*亿元",
    r"\d+(?:,\d{3})*(?:\.\d+)?\s*元",
    r"\d+(?:,\d{3})*(?:\.\d+)?\s*万股",
    r"\d+(?:,\d{3})*(?:\.\d+)?\s*股",
    r"\d+(?:\.\d+)?%",
    r"\d+(?:\.\d+)?\s*元/股",
    r"每\s*10\s*股\s*派\s*\d+(?:\.\d+)?\s*元",
    r"每\s*10\s*股\s*转\s*\d+(?:\.\d+)?\s*股",
    r"20\d{2}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日",
    r"20\d{2}-\d{1,2}-\d{1,2}",
]


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def title_of(row: dict[str, Any]) -> str:
    return row.get("announcementTitle") or row.get("shortTitle") or ""


def company_of(row: dict[str, Any]) -> str:
    return row.get("secName") or row.get("companyName") or row.get("companyCode") or "未标注公司"


def pdf_url(row: dict[str, Any]) -> str:
    if row.get("pdfUrl"):
        return row["pdfUrl"]
    adjunct = row.get("adjunctUrl") or ""
    if adjunct.startswith("http"):
        return adjunct
    return STATIC_CNINFO + adjunct.lstrip("/")


def safe_stem(row: dict[str, Any], idx: int) -> str:
    code = row.get("secCode") or row.get("companyCode") or "unknown"
    digest = hashlib.sha1((row.get("adjunctUrl") or title_of(row) or str(idx)).encode("utf-8")).hexdigest()[:10]
    return f"{idx:03d}-{code}-{digest}"


def request_bytes(url: str) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0",
            "Referer": "https://www.cninfo.com.cn/new/index",
        },
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        return resp.read()


def download_pdf(row: dict[str, Any], out_path: Path) -> tuple[bool, str]:
    if out_path.exists() and out_path.stat().st_size > 1024:
        return True, "cached"
    try:
        payload = request_bytes(pdf_url(row))
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"
    if not payload.startswith(b"%PDF"):
        return False, "downloaded payload is not a PDF"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(payload)
    return True, "downloaded"


def extract_with_pdfplumber(path: Path) -> str:
    import pdfplumber  # type: ignore

    parts: list[str] = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            text = page.extract_text(x_tolerance=1, y_tolerance=3) or ""
            if text:
                parts.append(text)
    return "\n".join(parts)


def extract_with_pypdf(path: Path) -> str:
    from pypdf import PdfReader  # type: ignore

    reader = PdfReader(str(path))
    parts = [(page.extract_text() or "") for page in reader.pages]
    return "\n".join(part for part in parts if part)


def extract_text(path: Path) -> tuple[str, str]:
    try:
        text = extract_with_pdfplumber(path)
        if text.strip():
            return text, "pdfplumber"
    except Exception:
        pass
    try:
        text = extract_with_pypdf(path)
        if text.strip():
            return text, "pypdf"
    except Exception as exc:
        return "", f"extract_failed: {type(exc).__name__}: {exc}"
    return "", "extract_empty"


def compact_text(value: str) -> str:
    value = re.sub(r"\s+", " ", value)
    value = value.replace("", "").replace("√", "")
    return value.strip()


def focus_tags(title: str, text: str) -> list[str]:
    title_tags = [name for name, words in FOCUS_RULES.items() if any(word in title for word in words)]
    if title_tags:
        return title_tags
    return ["其他披露"]


def extract_values(text: str, limit: int = 8) -> list[str]:
    values: list[str] = []
    seen: set[str] = set()
    for pattern in VALUE_PATTERNS:
        for match in re.finditer(pattern, text):
            value = re.sub(r"\s+", "", match.group(0))
            if value not in seen:
                seen.add(value)
                values.append(value)
            if len(values) >= limit:
                return values
    return values


def sentence_candidates(text: str, values: list[str], tags: list[str], limit: int = 3) -> list[str]:
    text = compact_text(text)
    chunks = re.split(r"(?<=[。；;])", text)
    keywords = [word for tag in tags for word in FOCUS_RULES.get(tag, [])]
    selected: list[str] = []
    boilerplate = ("虚假记载", "误导性陈述", "重大遗漏", "证券代码", "证券简称", "公告编号", "法律意见书")
    for chunk in chunks:
        if len(chunk) < 20:
            continue
        if any(word in chunk for word in boilerplate):
            continue
        has_value = any(value in chunk.replace(" ", "") for value in values[:5])
        has_keyword = any(keyword in chunk for keyword in keywords)
        if has_value or has_keyword:
            selected.append(chunk[:140] + ("..." if len(chunk) > 140 else ""))
        if len(selected) >= limit:
            break
    return selected


def conclusion(company: str, title: str, text: str, values: list[str], tags: list[str]) -> str:
    title_clean = re.sub(r"\s+", "", title)
    values_text = "，关键数字：" + "、".join(values[:5]) if values else ""
    sentences = sentence_candidates(text, values, tags, limit=1)
    detail = f"；{sentences[0]}" if sentences else ""
    return f"{company}：{title_clean}（关注：{'、'.join(tags)}{values_text}）{detail}"


def build(date: str, max_pdfs: int | None = None) -> Path:
    source_path = LISTED_DATA_DIR / f"cninfo-fujian-announcements-{date}.json"
    data = read_json(source_path)
    rows = data.get("announcements", [])
    pdf_dir = LISTED_DATA_DIR / f"pdfs-{date}"
    text_dir = LISTED_DATA_DIR / f"pdf-text-{date}"
    curated_dir = LISTED_DATA_DIR / "curated"
    workbench_path = LISTED_OUTPUT_DIR / f"fujian-listed-vr-workbench-{date}.csv"
    official_path = curated_dir / f"listed-official-{date}.json"

    items: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    pdf_rows = [row for row in rows if str(row.get("adjunctType", "")).upper() == "PDF" or row.get("adjunctUrl")]
    if max_pdfs is not None:
        pdf_rows = pdf_rows[:max_pdfs]

    for idx, row in enumerate(pdf_rows, start=1):
        stem = safe_stem(row, idx)
        pdf_path = pdf_dir / f"{stem}.pdf"
        text_path = text_dir / f"{stem}.txt"
        ok, status = download_pdf(row, pdf_path)
        if not ok:
            errors.append({"company": company_of(row), "title": title_of(row), "error": status})
            continue
        text = text_path.read_text(encoding="utf-8") if text_path.exists() else ""
        method = "cached_text" if text else ""
        if not text:
            text, method = extract_text(pdf_path)
            text_path.parent.mkdir(parents=True, exist_ok=True)
            text_path.write_text(text, encoding="utf-8")
        title = title_of(row)
        tags = focus_tags(title, text)
        values = extract_values(text)
        item = {
            "company": company_of(row),
            "secCode": row.get("secCode") or row.get("companyCode") or "",
            "title": title,
            "focus": tags,
            "key_values": values,
            "conclusion": conclusion(company_of(row), title, text, values, tags),
            "pdf": f"v1/福建省上市公司日报v1/data/pdfs-{date}/{pdf_path.name}",
            "text": f"v1/福建省上市公司日报v1/data/pdf-text-{date}/{text_path.name}",
            "pdf_url": pdf_url(row),
            "extract_method": method,
            "text_chars": len(text),
            "download_status": status,
        }
        items.append(item)

    focus_counter = Counter(tag for item in items for tag in item["focus"])
    official = {
        "region": "福建",
        "date": date,
        "window": data.get("window", {"start": date, "end": date}),
        "company_count": data.get("company_count", 0),
        "announcement_count": len(rows),
        "pdf_count": len(pdf_rows),
        "downloaded_pdf_count": len(items),
        "text_extracted_count": sum(1 for item in items if item.get("text_chars", 0) > 0),
        "focus_distribution": dict(focus_counter.most_common()),
        "items": items,
        "errors": errors,
        "outputs": {
            "pdf_dir": f"v1/福建省上市公司日报v1/data/pdfs-{date}",
            "text_dir": f"v1/福建省上市公司日报v1/data/pdf-text-{date}",
            "workbench_csv": f"v1/福建省上市公司日报v1/outputs/fujian-listed-vr-workbench-{date}.csv",
        },
        "source": "CNINFO公告 PDF 原文下载与文本抽取",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }
    write_json(official_path, official)

    workbench_path.parent.mkdir(parents=True, exist_ok=True)
    with workbench_path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=["company", "secCode", "title", "focus", "key_values", "conclusion", "pdf", "text", "pdf_url"],
        )
        writer.writeheader()
        for item in items:
            writer.writerow({
                "company": item["company"],
                "secCode": item["secCode"],
                "title": item["title"],
                "focus": "、".join(item["focus"]),
                "key_values": "、".join(item["key_values"]),
                "conclusion": item["conclusion"],
                "pdf": item["pdf"],
                "text": item["text"],
                "pdf_url": item["pdf_url"],
            })

    print(
        f"Wrote {official_path} with {len(items)} extracted PDFs, "
        f"{len(errors)} download/extract errors"
    )
    return official_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Download CNINFO PDFs and build listed-company official curated JSON.")
    parser.add_argument("--date", required=True)
    parser.add_argument("--max-pdfs", type=int, help="Limit PDF downloads for quick tests.")
    args = parser.parse_args()
    build(args.date, args.max_pdfs)


if __name__ == "__main__":
    main()
