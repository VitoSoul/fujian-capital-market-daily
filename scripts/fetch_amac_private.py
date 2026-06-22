#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import random
import subprocess
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "v1" / "福建省证券私募日报v1" / "data"
AMAC_API = "https://gs.amac.org.cn/amac-infodisc/api/pof/manager"
AMAC_REFERER = "https://gs.amac.org.cn/amac-infodisc/res/pof/manager/managerlistFormap.html?province=%E7%A6%8F%E5%BB%BA"


def fetch_page(page: int, size: int) -> dict[str, Any]:
    url = f"{AMAC_API}?rand={random.random()}&page={page}&size={size}"
    body = json.dumps({"registerProvince": "福建"}, ensure_ascii=False)
    cmd = [
        "curl",
        "--http1.1",
        "--compressed",
        "-L",
        "-s",
        url,
        "-H", "Accept: application/json, text/javascript, */*; q=0.01",
        "-H", "Accept-Language: zh-CN,zh;q=0.9,en;q=0.8",
        "-H", "Content-Type: application/json;charset=UTF-8",
        "-H", "X-Requested-With: XMLHttpRequest",
        "-H", "Origin: https://gs.amac.org.cn",
        "-H", f"Referer: {AMAC_REFERER}",
        "-H", "User-Agent: Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
        "--data-raw", body,
    ]
    result = subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True, text=True)
    return json.loads(result.stdout)


def ms_to_date(value: Any) -> str:
    if not value:
        return ""
    return datetime.fromtimestamp(int(value) / 1000).strftime("%Y-%m-%d")


def normalize(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": item.get("id", ""),
        "managerName": item.get("managerName", ""),
        "registerNo": item.get("registerNo", ""),
        "artificialPersonName": item.get("artificialPersonName", ""),
        "primaryInvestType": item.get("primaryInvestType", ""),
        "registerDate": ms_to_date(item.get("registerDate")),
        "establishDate": ms_to_date(item.get("establishDate")),
        "registerAddress": item.get("registerAddress", ""),
        "registerCity": item.get("registerCity") or item.get("regAdrAgg", ""),
        "officeCity": item.get("officeCity") or item.get("officeAdrAgg", ""),
        "fundCount": item.get("fundCount") or 0,
        "memberType": item.get("memberType", ""),
        "orgForm": item.get("orgForm", ""),
        "managerHasProduct": item.get("managerHasProduct"),
        "hasSpecialTips": item.get("hasSpecialTips"),
        "hasCreditTips": item.get("hasCreditTips"),
        "url": "https://gs.amac.org.cn/amac-infodisc/res/pof/manager/" + item.get("url", ""),
    }


def run(target_date: str, size: int = 100) -> Path:
    first = fetch_page(0, size)
    total = int(first.get("totalElements") or len(first.get("content") or []))
    pages = max(1, (total + size - 1) // size)
    rows = [normalize(item) for item in first.get("content", [])]
    for page in range(1, pages):
        time.sleep(0.2)
        payload = fetch_page(page, size)
        rows.extend(normalize(item) for item in payload.get("content", []))

    city_counter = Counter(row.get("registerCity") or "未标注" for row in rows)
    type_counter = Counter(row.get("primaryInvestType") or "未标注" for row in rows)
    with_product = sum(1 for row in rows if row.get("managerHasProduct") is True)
    special = sum(1 for row in rows if row.get("hasSpecialTips") or row.get("hasCreditTips"))
    output = {
        "region": "福建",
        "date": target_date,
        "manager_count": len(rows),
        "with_product_count": with_product,
        "special_tip_count": special,
        "city_distribution": dict(city_counter.most_common()),
        "type_distribution": dict(type_counter.most_common()),
        "managers": rows,
        "source": "中国证券投资基金业协会 私募基金管理人分类查询公示",
        "source_url": AMAC_REFERER,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / f"amac-fujian-private-managers-{target_date}.json"
    out_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {out_path} with {len(rows)} managers")
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch Fujian private fund managers from AMAC.")
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    args = parser.parse_args()
    run(args.date)


if __name__ == "__main__":
    main()
