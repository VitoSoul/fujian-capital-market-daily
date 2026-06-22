#!/usr/bin/env python3
from __future__ import annotations

import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PUBLIC_ROOT = ROOT / "v1"
SITE_PATH = ROOT / "data" / "site.json"


def main() -> None:
    data = json.loads(SITE_PATH.read_text(encoding="utf-8"))
    missing: list[str] = []
    for report in data["reports"]:
        if report.get("channel") == "ma" and report.get("outputs", {}).get("png"):
            missing.append(f"{report['id']} should not expose PNG output for M&A dashboard")
        for kind, rel in report.get("outputs", {}).items():
            path = PUBLIC_ROOT / rel
            if not path.exists():
                missing.append(f"{report['id']} {kind}: {rel}")
    html = (PUBLIC_ROOT / "index.html").read_text(encoding="utf-8")
    hrefs = re.findall(r'href="([^"#][^"]*)"', html)
    srcs = re.findall(r'src="([^"]*)"', html)
    for rel in hrefs + srcs:
        if rel.startswith(("http://", "https://", "mailto:")):
            continue
        if not (PUBLIC_ROOT / rel).exists():
            missing.append(f"index asset/link: {rel}")
    if missing:
        print("Missing files:")
        for item in missing:
            print(f"- {item}")
        raise SystemExit(1)
    print(f"Validation passed: {len(data['reports'])} reports, {len(hrefs)} links checked")


if __name__ == "__main__":
    main()
