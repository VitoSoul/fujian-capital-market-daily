#!/usr/bin/env python3
from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable


def run_step(args: list[str], required: bool = True) -> None:
    print("+", " ".join(args))
    result = subprocess.run(args, cwd=ROOT)
    if required and result.returncode != 0:
        raise SystemExit(result.returncode)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Fujian daily report pipeline.")
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    parser.add_argument("--skip-fetch", action="store_true", help="Skip CNINFO fetch and use existing source JSON.")
    parser.add_argument("--skip-ytd", action="store_true", help="Skip yearly CNINFO announcement refresh for M&A dashboard.")
    parser.add_argument("--skip-pdf", action="store_true", help="Skip listed-company PDF download/text extraction.")
    parser.add_argument("--refresh-company-pool", action="store_true", help="Refresh the Fujian listed-company pool before fetching CNINFO.")
    parser.add_argument("--start-date", help="Override CNINFO announcement window start date.")
    args = parser.parse_args()

    if args.refresh_company_pool:
        run_step([PYTHON, "scripts/build_fujian_company_pool.py"])
    if not args.skip_fetch:
        fetch_cmd = [PYTHON, "scripts/fetch_cninfo_listed.py", "--date", args.date]
        if args.start_date:
            fetch_cmd.extend(["--start-date", args.start_date])
        run_step(fetch_cmd)
        if not args.skip_ytd:
            run_step([PYTHON, "scripts/fetch_cninfo_ytd.py", "--date", args.date])
        run_step([PYTHON, "scripts/fetch_amac_private.py", "--date", args.date])
        run_step([PYTHON, "scripts/derive_cninfo_channels.py", "--date", args.date])
    run_step([PYTHON, "scripts/build_private_dynamic.py", "--date", args.date])
    run_step([PYTHON, "scripts/build_ma_yearly.py", "--date", args.date])
    if not args.skip_pdf:
        run_step([PYTHON, "scripts/build_listed_official.py", "--date", args.date])
    run_step([PYTHON, "scripts/update_site_from_sources.py", "--date", args.date])
    run_step([PYTHON, "scripts/generate_site.py"])
    run_step([PYTHON, "scripts/validate_site.py"])


if __name__ == "__main__":
    main()
