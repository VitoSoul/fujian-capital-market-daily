#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
LISTED_DATA_DIR = ROOT / "v1" / "福建省上市公司日报v1" / "data"
MA_DATA_DIR = ROOT / "v1" / "福建省收并购日报v1" / "data"

MA_KEYWORDS = [
    "收购", "并购", "重组", "购买资产", "出售资产", "股权转让", "股权收购", "资产收购",
    "对外投资", "投资设立", "合资", "增资", "控制权", "权益变动", "要约"
]


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def row_date(row: dict[str, Any]) -> str:
    if row.get("date"):
        return row["date"]
    notice_time = row.get("noticeTime") or row.get("announcementTime")
    if notice_time:
        return datetime.fromtimestamp(int(notice_time) / 1000).strftime("%Y-%m-%d")
    return ""


def company_of(row: dict[str, Any]) -> str:
    return row.get("secName") or row.get("companyName") or row.get("secCode") or "未标注公司"


def title_of(row: dict[str, Any]) -> str:
    return row.get("title") or row.get("announcementTitle") or row.get("shortTitle") or ""


def match_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    matched: list[dict[str, Any]] = []
    for row in rows:
        title = title_of(row)
        hits = [keyword for keyword in MA_KEYWORDS if keyword in title]
        if not hits:
            continue
        matched.append({
            "secCode": row.get("secCode") or row.get("companyCode") or "",
            "secName": company_of(row),
            "title": title,
            "date": row_date(row),
            "keywords": hits,
            "pdfUrl": row.get("pdfUrl", ""),
            "source": row.get("source", "CNINFO"),
        })
    return matched


def event_type(item: dict[str, Any]) -> str:
    keywords = set(item.get("keywords", []))
    title = item.get("title", "")
    if keywords & {"重组", "购买资产"}:
        return "重大资产重组"
    if keywords & {"出售资产"}:
        return "资产出售"
    if keywords & {"收购", "股权收购", "资产收购", "并购"}:
        return "收购并购"
    if keywords & {"股权转让", "权益变动", "控制权", "要约"}:
        return "股权与控制权"
    if keywords & {"对外投资", "投资设立", "合资", "增资"} or "投资" in title:
        return "投资增资"
    return "其他并购线索"


def load_ma_items(year: str, through_date: str) -> tuple[list[dict[str, Any]], list[str]]:
    ytd_source = LISTED_DATA_DIR / f"cninfo-fujian-announcements-ytd-{through_date}.json"
    source_files: list[str] = []
    if ytd_source.exists():
        data = read_json(ytd_source)
        source_files.append(f"v1/{ytd_source.relative_to(ROOT / 'v1')}")
        return match_rows(data.get("announcements", [])), source_files

    items: list[dict[str, Any]] = []
    for path in sorted(MA_DATA_DIR.glob(f"cninfo-fujian-ma-events-{year}-*.json")):
        data = read_json(path)
        source_files.append(f"v1/{path.relative_to(ROOT / 'v1')}")
        items.extend(data.get("items", []))
    return items, source_files


def build(date: str) -> Path:
    year = date[:4]
    raw_items, source_files = load_ma_items(year, date)
    deduped: dict[str, dict[str, Any]] = {}
    for item in raw_items:
        if row_date(item) and not row_date(item).startswith(year):
            continue
        key = "|".join([item.get("secCode", ""), item.get("title", ""), row_date(item)])
        normalized = dict(item)
        normalized["date"] = row_date(item)
        normalized["secName"] = company_of(item)
        normalized["title"] = title_of(item)
        normalized["eventType"] = event_type(normalized)
        normalized["status"] = "候选线索"
        normalized["followUp"] = "复核公告正文、交易作价、审批程序、交割和是否并表。"
        deduped.setdefault(key, normalized)

    cases = sorted(deduped.values(), key=lambda item: (item.get("date", ""), item.get("secName", "")), reverse=True)
    company_counter = Counter(item.get("secName") for item in cases)
    type_counter = Counter(item.get("eventType") for item in cases)
    keyword_counter = Counter(keyword for item in cases for keyword in item.get("keywords", []))
    output = {
        "region": "福建",
        "year": year,
        "through_date": date,
        "window": {"start": f"{year}-01-01", "end": date},
        "case_count": len(cases),
        "company_count": len(company_counter),
        "event_type_distribution": dict(type_counter.most_common()),
        "keyword_distribution": dict(keyword_counter.most_common()),
        "company_distribution": dict(company_counter.most_common()),
        "cases": cases,
        "source_files": source_files,
        "source": "CNINFO 福建上市公司公告收并购关键词筛选年度汇总",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }
    out_path = MA_DATA_DIR / f"fujian-ma-yearly-cases-{year}.json"
    write_json(out_path, output)
    print(f"Wrote {out_path} with {len(cases)} yearly M&A cases")
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Fujian yearly M&A case dashboard data.")
    parser.add_argument("--date", required=True)
    args = parser.parse_args()
    build(args.date)


if __name__ == "__main__":
    main()
