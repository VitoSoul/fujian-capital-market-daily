#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
PRIVATE_DATA_DIR = ROOT / "v1" / "福建省证券私募日报v1" / "data"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def parse_date(value: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.strptime(value[:10], "%Y-%m-%d")
    except ValueError:
        return None


def is_security_manager(item: dict[str, Any]) -> bool:
    return "私募证券" in (item.get("primaryInvestType") or "")


def manager_line(item: dict[str, Any]) -> str:
    return (
        f"{item.get('managerName')}：登记日期 {item.get('registerDate') or '未标注'}，"
        f"登记编号 {item.get('registerNo') or '未标注'}，注册地 {item.get('registerCity') or '未标注'}，"
        f"管理产品 {item.get('fundCount', 0)} 只。"
    )


def build(date: str) -> Path:
    source_path = PRIVATE_DATA_DIR / f"amac-fujian-private-managers-{date}.json"
    data = read_json(source_path)
    managers = data.get("managers", [])
    year_start = datetime.strptime(f"{date[:4]}-01-01", "%Y-%m-%d")
    securities = [item for item in managers if is_security_manager(item)]
    new_ytd = [
        item for item in managers
        if (register_dt := parse_date(item.get("registerDate", ""))) and register_dt >= year_start
    ]
    new_security_ytd = [item for item in new_ytd if is_security_manager(item)]
    securities_with_tips = [item for item in securities if item.get("hasSpecialTips") or item.get("hasCreditTips")]
    product_top = sorted(securities, key=lambda item: int(item.get("fundCount") or 0), reverse=True)[:12]

    output = {
        "region": "福建",
        "date": date,
        "window": {"start": f"{date[:4]}-01-01", "end": date},
        "manager_count": len(managers),
        "security_manager_count": len(securities),
        "new_manager_ytd_count": len(new_ytd),
        "new_security_manager_ytd_count": len(new_security_ytd),
        "security_special_tip_count": len(securities_with_tips),
        "security_city_distribution": dict(Counter(item.get("registerCity") or "未标注" for item in securities).most_common()),
        "new_security_managers_ytd": [
            {
                "managerName": item.get("managerName"),
                "registerNo": item.get("registerNo"),
                "registerDate": item.get("registerDate"),
                "registerCity": item.get("registerCity"),
                "fundCount": item.get("fundCount") or 0,
                "primaryInvestType": item.get("primaryInvestType"),
                "url": item.get("url"),
                "summary": manager_line(item),
            }
            for item in sorted(new_security_ytd, key=lambda item: item.get("registerDate") or "", reverse=True)
        ],
        "security_product_top": [
            {
                "managerName": item.get("managerName"),
                "registerNo": item.get("registerNo"),
                "registerCity": item.get("registerCity"),
                "fundCount": item.get("fundCount") or 0,
                "hasSpecialTips": item.get("hasSpecialTips"),
                "hasCreditTips": item.get("hasCreditTips"),
                "summary": manager_line(item),
            }
            for item in product_top
        ],
        "source": "中国证券投资基金业协会私募基金管理人分类查询公示快照",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }
    out_path = PRIVATE_DATA_DIR / f"amac-fujian-private-dynamic-{date}.json"
    write_json(out_path, output)
    print(f"Wrote {out_path} with {len(new_security_ytd)} YTD new security managers")
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Fujian private-fund dynamic JSON from AMAC manager snapshot.")
    parser.add_argument("--date", required=True)
    args = parser.parse_args()
    build(args.date)


if __name__ == "__main__":
    main()
