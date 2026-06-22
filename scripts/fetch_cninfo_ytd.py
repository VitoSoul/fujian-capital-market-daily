#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from fetch_cninfo_listed import OUT_DIR, fetch_company_announcements, load_companies, sync_org_ids


def run(target_date: str, start_date: str | None = None) -> Path:
    year = target_date[:4]
    start = start_date or f"{year}-01-01"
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
        "source": "CNINFO hisAnnouncement/query + szse_stock.json 年初以来窗口",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / f"cninfo-fujian-announcements-ytd-{target_date}.json"
    out_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {out_path} with {len(announcements)} YTD announcements, {len(errors)} errors")
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch Fujian listed-company YTD announcements from CNINFO.")
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    parser.add_argument("--start-date")
    args = parser.parse_args()
    run(args.date, args.start_date)


if __name__ == "__main__":
    main()
