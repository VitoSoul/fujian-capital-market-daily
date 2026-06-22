#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import urllib.parse
import urllib.request
from io import StringIO
from pathlib import Path
from typing import Any

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
OUT_PATH = ROOT / "data" / "fujian_listed_companies.json"
CNINFO_STOCKS = "https://www.cninfo.com.cn/new/data/szse_stock.json"
SOURCES = [
    "https://zh.wikipedia.org/wiki/深圳证券交易所主板上市公司列表",
    "https://zh.wikipedia.org/wiki/上海证券交易所主板上市公司列表",
    "https://zh.wikipedia.org/wiki/创业板上市公司列表",
    "https://zh.wikipedia.org/wiki/上海证券交易所科创板上市公司列表",
    "https://zh.wikipedia.org/wiki/北京证券交易所上市公司列表",
]


def flatten_columns(df: pd.DataFrame) -> pd.DataFrame:
    if isinstance(df.columns, pd.MultiIndex):
        df = df.copy()
        df.columns = ["".join(str(part) for part in col if str(part) != "nan") for col in df.columns]
    else:
        df = df.copy()
        df.columns = [str(col) for col in df.columns]
    return df


def first_column(df: pd.DataFrame, candidates: list[str]) -> str | None:
    for exact in candidates:
        for col in df.columns:
            if col == exact:
                return col
    for token in candidates:
        for col in df.columns:
            if token in col:
                return col
    return None


def clean_code(value: Any) -> str:
    text = str(value).strip()
    if text.endswith(".0"):
        text = text[:-2]
    digits = "".join(ch for ch in text if ch.isdigit())
    return digits.zfill(6) if digits else ""


def exchange_for_code(code: str) -> str:
    if code.startswith(("0", "2", "3")):
        return "SZ"
    if code.startswith(("6", "9")):
        return "SH"
    if code.startswith(("4", "8")):
        return "BJ"
    return ""


def city_from_region(region: str) -> str:
    text = str(region)
    for part in text.replace("福建省", "").split():
        if "市" in part:
            return part.split("市", 1)[0] + "市"
    if "市" in text:
        return text.replace("福建省", "").split("市", 1)[0] + "市"
    return text.replace("福建省", "") or "福建"


def fetch_cninfo_stock_map() -> dict[str, dict[str, Any]]:
    req = urllib.request.Request(CNINFO_STOCKS, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    return {item["code"]: item for item in payload.get("stockList", [])}


def extract_from_tables() -> dict[str, dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    for url in SOURCES:
        parsed = urllib.parse.urlsplit(url)
        encoded_url = urllib.parse.urlunsplit((
            parsed.scheme,
            parsed.netloc,
            urllib.parse.quote(parsed.path),
            parsed.query,
            parsed.fragment,
        ))
        try:
            req = urllib.request.Request(encoded_url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                html = resp.read().decode("utf-8", errors="replace")
            tables = pd.read_html(StringIO(html), flavor="lxml")
        except Exception as exc:
            print(f"Skip {url}: {type(exc).__name__}: {exc}")
            continue
        for table in tables:
            df = flatten_columns(table)
            region_col = first_column(df, ["注册地", "地区"])
            if not region_col:
                continue
            code_col = first_column(df, ["A股代码", "证券代码", "公司代码", "代码"])
            name_col = first_column(df, ["A股简称", "证券简称", "公司简称", "简称"])
            full_col = first_column(df, ["公司全称", "公司名称"])
            if not code_col:
                continue
            for _, row in df.iterrows():
                region = str(row.get(region_col, "")).strip()
                if "福建" not in region:
                    continue
                code = clean_code(row.get(code_col, ""))
                if len(code) != 6:
                    continue
                name = str(row.get(name_col, "") or "").strip()
                full_name = str(row.get(full_col, "") or "").strip()
                if name in ("nan", ""):
                    name = full_name
                records[code] = {
                    "code": code,
                    "name": name,
                    "full_name": "" if full_name == "nan" else full_name,
                    "region": region,
                    "city": city_from_region(region),
                    "exchange": exchange_for_code(code),
                    "source": url,
                }
    return records


def build() -> list[dict[str, Any]]:
    records = extract_from_tables()
    cninfo = fetch_cninfo_stock_map()
    for code, item in records.items():
        stock = cninfo.get(code, {})
        if stock:
            item["name"] = stock.get("zwjc") or item["name"]
            item["orgId"] = stock.get("orgId", "")
            item["category"] = stock.get("category", "")
            item["pinyin"] = stock.get("pinyin", "")
    return [records[code] for code in sorted(records)]


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Fujian listed-company pool from public tables.")
    parser.add_argument("--output", default=str(OUT_PATH))
    args = parser.parse_args()
    companies = build()
    output = Path(args.output)
    if not companies:
        raise SystemExit("No Fujian companies were extracted; keep the existing company pool unchanged.")
    output.write_text(json.dumps(companies, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(companies)} companies to {output}")


if __name__ == "__main__":
    main()
