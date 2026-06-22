#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
COMPANY_PATH = ROOT / "data" / "fujian_listed_companies.json"
OUT_DIR = ROOT / "v1" / "福建省上市公司日报v1" / "data"
CNINFO_STOCKS = "https://www.cninfo.com.cn/new/data/szse_stock.json"
CNINFO_QUERY = "https://www.cninfo.com.cn/new/hisAnnouncement/query"


def request_json(url: str, data: dict[str, str] | None = None) -> dict[str, Any]:
    headers = {
        "User-Agent": "Mozilla/5.0",
        "Referer": "https://www.cninfo.com.cn/new/index",
    }
    body = None
    if data is not None:
        body = urllib.parse.urlencode(data).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def load_companies() -> list[dict[str, Any]]:
    return json.loads(COMPANY_PATH.read_text(encoding="utf-8"))


def market_for_code(code: str) -> tuple[str, str]:
    if code.startswith(("0", "2", "3")):
        return "szse", "sz"
    if code.startswith(("6", "9")):
        return "sse", "sh"
    if code.startswith(("4", "8")):
        return "bj", "bj"
    return "", ""


def sync_org_ids(companies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    stock_data = request_json(CNINFO_STOCKS)
    by_code = {item["code"]: item for item in stock_data.get("stockList", [])}
    merged = []
    for company in companies:
        code = str(company["code"]).zfill(6)
        stock = by_code.get(code, {})
        item = dict(company)
        item["code"] = code
        item["name"] = stock.get("zwjc") or item.get("name", "")
        item["orgId"] = stock.get("orgId") or item.get("orgId", "")
        item["category"] = stock.get("category") or item.get("category", "")
        column, plate = market_for_code(code)
        item["column"] = column
        item["plate"] = plate
        merged.append(item)
    return merged


def fetch_company_announcements(company: dict[str, Any], start: str, end: str) -> tuple[list[dict[str, Any]], str | None]:
    if not company.get("orgId"):
        return [], "missing_org_id"
    column = company.get("column", "")
    plate = company.get("plate", "")
    if not column:
        return [], "unknown_market"

    all_rows: list[dict[str, Any]] = []
    page = 1
    while True:
        payload = {
            "stock": f"{company['code']},{company['orgId']}",
            "tabName": "fulltext",
            "pageSize": "30",
            "pageNum": str(page),
            "column": column,
            "category": "",
            "plate": plate,
            "seDate": f"{start}~{end}",
            "searchkey": "",
            "secid": "",
            "sortName": "",
            "sortType": "",
            "isHLtitle": "true",
        }
        try:
            data = request_json(CNINFO_QUERY, payload)
        except Exception as exc:
            return all_rows, f"{type(exc).__name__}: {exc}"
        rows = data.get("announcements") or []
        for row in rows:
            row["companyCode"] = company["code"]
            row["companyName"] = company["name"]
            row["companyCity"] = company.get("city") or company.get("region", "")
            row["pdfUrl"] = "https://static.cninfo.com.cn/" + row.get("adjunctUrl", "")
        all_rows.extend(rows)
        if not data.get("hasMore"):
            break
        page += 1
        time.sleep(0.2)
    return all_rows, None


def run(target_date: str, start_date: str | None = None) -> Path:
    end_dt = datetime.strptime(target_date, "%Y-%m-%d")
    start = start_date or (end_dt - timedelta(days=1)).strftime("%Y-%m-%d")
    companies = sync_org_ids(load_companies())
    announcements: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    for idx, company in enumerate(companies, start=1):
        rows, error = fetch_company_announcements(company, start, target_date)
        announcements.extend(rows)
        if error:
            errors.append({"code": company["code"], "name": company.get("name", ""), "error": error})
        if idx % 10 == 0:
            time.sleep(0.4)

    announcements.sort(key=lambda item: (item.get("announcementTime") or 0, item.get("secCode") or ""), reverse=True)
    output = {
        "region": "福建",
        "date": target_date,
        "window": {"start": start, "end": target_date},
        "company_count": len(companies),
        "announcement_count": len(announcements),
        "error_count": len(errors),
        "companies": companies,
        "announcements": announcements,
        "errors": errors,
        "source": "CNINFO hisAnnouncement/query + szse_stock.json",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / f"cninfo-fujian-announcements-{target_date}.json"
    out_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {out_path} with {len(announcements)} announcements, {len(errors)} errors")
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch Fujian listed-company announcements from CNINFO.")
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    parser.add_argument("--start-date")
    args = parser.parse_args()
    run(args.date, args.start_date)


if __name__ == "__main__":
    main()
