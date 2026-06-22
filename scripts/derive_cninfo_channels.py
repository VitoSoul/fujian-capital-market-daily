#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
LISTED_DATA_DIR = ROOT / "v1" / "福建省上市公司日报v1" / "data"
MA_DIR = ROOT / "v1" / "福建省收并购日报v1" / "data"
TENDER_DIR = ROOT / "v1" / "福建省金融招投标项目v1" / "data"

MA_KEYWORDS = [
    "收购", "并购", "重组", "购买资产", "出售资产", "股权转让", "股权收购", "资产收购",
    "对外投资", "投资设立", "合资", "增资", "控制权", "权益变动", "要约"
]
TENDER_KEYWORDS = [
    "中标", "招标", "投标", "采购", "项目", "承销", "主承销", "债券", "融资券",
    "短期融资券", "超短期融资券", "公司债", "可转债", "募集资金", "授信", "贷款"
]


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def match_rows(rows: list[dict[str, Any]], keywords: list[str]) -> list[dict[str, Any]]:
    matched = []
    for row in rows:
        title = row.get("announcementTitle") or row.get("shortTitle") or ""
        hit = [keyword for keyword in keywords if keyword in title]
        if hit:
            item = {
                "secCode": row.get("secCode", ""),
                "secName": row.get("secName") or row.get("companyName", ""),
                "title": title,
                "noticeTime": row.get("announcementTime"),
                "date": datetime.fromtimestamp((row.get("announcementTime") or 0) / 1000).strftime("%Y-%m-%d") if row.get("announcementTime") else "",
                "keywords": hit,
                "pdfUrl": row.get("pdfUrl", ""),
                "source": "CNINFO",
            }
            matched.append(item)
    return matched


def write_channel(path: Path, date: str, title: str, rows: list[dict[str, Any]], keywords: list[str]) -> None:
    output = {
        "region": "福建",
        "date": date,
        "title": title,
        "item_count": len(rows),
        "keywords": keywords,
        "items": rows,
        "source": "CNINFO 福建上市公司公告标题关键词筛选",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {path} with {len(rows)} items")


def run(date: str) -> None:
    listed_path = LISTED_DATA_DIR / f"cninfo-fujian-announcements-{date}.json"
    listed = read_json(listed_path)
    rows = listed.get("announcements", [])
    write_channel(
        MA_DIR / f"cninfo-fujian-ma-events-{date}.json",
        date,
        "福建辖区收并购市场动态观察",
        match_rows(rows, MA_KEYWORDS),
        MA_KEYWORDS,
    )
    write_channel(
        TENDER_DIR / f"cninfo-fujian-finance-opportunities-{date}.json",
        date,
        "福建金融类招投标项目观察",
        match_rows(rows, TENDER_KEYWORDS),
        TENDER_KEYWORDS,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Derive M&A and finance opportunity channels from CNINFO announcements.")
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    args = parser.parse_args()
    run(args.date)


if __name__ == "__main__":
    main()
