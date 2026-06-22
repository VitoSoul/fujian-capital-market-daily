#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SITE_PATH = ROOT / "data" / "site.json"
LISTED_DATA_DIR = ROOT / "v1" / "福建省上市公司日报v1" / "data"
PRIVATE_DATA_DIR = ROOT / "v1" / "福建省证券私募日报v1" / "data"
MA_DATA_DIR = ROOT / "v1" / "福建省收并购日报v1" / "data"
TENDER_DATA_DIR = ROOT / "v1" / "福建省金融招投标项目v1" / "data"

WEEKDAYS = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
HIGH_VALUE_KEYWORDS = [
    "诉讼", "仲裁", "回购", "收购", "并购", "重组", "股权", "质押", "担保", "分红", "权益分派",
    "激励", "减持", "增持", "可转债", "短期融资券", "超短期融资券", "监管", "问询", "风险提示",
    "业绩", "利润分配", "重大合同", "对外投资"
]
MA_KEYWORDS = [
    "收购", "并购", "重组", "购买资产", "出售资产", "股权转让", "股权收购", "资产收购",
    "对外投资", "投资设立", "合资", "增资", "控制权", "权益变动", "要约"
]
TENDER_KEYWORDS = [
    "中标", "招标", "投标", "采购", "项目", "承销", "主承销", "债券", "融资券",
    "短期融资券", "超短期融资券", "公司债", "可转债", "募集资金", "授信", "贷款"
]
LISTED_CATEGORIES = {
    "分红与权益分派": ["分红", "权益分派", "利润分配", "派息"],
    "回购与增减持": ["回购", "减持", "增持"],
    "并购投资与资产交易": ["收购", "并购", "重组", "股权转让", "出售资产", "对外投资", "增资"],
    "债券融资与授信": ["可转债", "债券", "融资券", "募集资金", "授信", "贷款"],
    "担保诉讼与监管": ["担保", "诉讼", "仲裁", "风险提示", "问询", "监管"],
    "治理激励与会议": ["激励", "股东大会", "董事会", "监事会"],
}
OFFICIAL_PRIORITY = ["并购资产交易", "担保授信", "回购增减持", "分红权益", "债券融资", "监管风险"]


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def weekday(date: str) -> str:
    return WEEKDAYS[datetime.strptime(date, "%Y-%m-%d").weekday()]


def cn_date(date: str) -> str:
    dt = datetime.strptime(date, "%Y-%m-%d")
    return f"{dt.year}年{dt.month}月{dt.day}日"


def title_of(row: dict[str, Any]) -> str:
    return row.get("announcementTitle") or row.get("shortTitle") or row.get("title") or ""


def company_of(row: dict[str, Any]) -> str:
    return row.get("secName") or row.get("companyName") or row.get("secCode") or "未标注公司"


def counter_line(counter: Counter, unit: str, limit: int = 6) -> str:
    return "、".join(f"{name}{count}{unit}" for name, count in counter.most_common(limit)) or "待统计"


def classify_title(title: str) -> list[str]:
    return [name for name, words in LISTED_CATEGORIES.items() if any(word in title for word in words)]


def category_counter(rows: list[dict[str, Any]]) -> Counter:
    counter: Counter = Counter()
    for row in rows:
        title = title_of(row)
        categories = classify_title(title) or ["其他披露"]
        for category in categories:
            counter[category] += 1
    return counter


def match_cninfo_rows(rows: list[dict[str, Any]], keywords: list[str]) -> list[dict[str, Any]]:
    matched: list[dict[str, Any]] = []
    for row in rows:
        title = title_of(row)
        hit = [keyword for keyword in keywords if keyword in title]
        if hit:
            matched.append({
                "secCode": row.get("secCode", ""),
                "secName": company_of(row),
                "title": title,
                "keywords": hit,
                "pdfUrl": row.get("pdfUrl", ""),
                "source": "CNINFO",
            })
    return matched


def listed_official_for(date: str) -> tuple[dict[str, Any] | None, Path]:
    path = LISTED_DATA_DIR / "curated" / f"listed-official-{date}.json"
    if path.exists():
        return read_json(path), path
    return None, path


def priority_official_items(items: list[dict[str, Any]], limit: int = 10) -> list[dict[str, Any]]:
    selected = [
        item for item in items
        if any(tag in item.get("focus", []) for tag in OFFICIAL_PRIORITY)
    ]
    selected.sort(
        key=lambda item: min(
            (OFFICIAL_PRIORITY.index(tag) for tag in item.get("focus", []) if tag in OFFICIAL_PRIORITY),
            default=len(OFFICIAL_PRIORITY),
        )
    )
    if len(selected) < limit:
        selected.extend(item for item in items if item not in selected)
    return selected[:limit]


def high_value_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    selected = []
    for row in rows:
        title = row.get("announcementTitle") or row.get("shortTitle") or ""
        if any(keyword in title for keyword in HIGH_VALUE_KEYWORDS):
            selected.append(row)
    return selected


def listed_report(date: str) -> dict[str, Any]:
    data_path = LISTED_DATA_DIR / f"cninfo-fujian-announcements-{date}.json"
    data = read_json(data_path) if data_path.exists() else {
        "window": {"start": date, "end": date},
        "company_count": 0,
        "announcement_count": 0,
        "error_count": 0,
        "announcements": [],
        "errors": [],
    }
    rows = data.get("announcements", [])
    official, official_path = listed_official_for(date)
    official_items = official.get("items", []) if official else []
    priority_items = priority_official_items(official_items)
    companies = sorted({row.get("secName") or row.get("companyName") or row.get("secCode") for row in rows if row.get("secCode")})
    pdf_count = sum(1 for row in rows if str(row.get("adjunctType", "")).upper() == "PDF")
    important = high_value_rows(rows)
    top_rows = important[:10] or rows[:10]

    if priority_items:
        items = [item.get("conclusion", "") for item in priority_items if item.get("conclusion")]
    elif top_rows:
        items = []
        for row in top_rows:
            title = title_of(row)
            categories = "、".join(classify_title(title) or ["其他披露"])
            items.append(f"{company_of(row)}：{title}（关注点：{categories}）")
    else:
        items = [
            "本统计窗口内暂未抓取到福建上市公司公告；已保留公司池、接口错误和运行时间，便于复核是否为非交易日或接口空窗。",
            "若后续补充人工精读 JSON，页面会自动把本节替换为公告原文级结论。"
        ]

    city_counter = Counter(row.get("companyCity") or "未标注" for row in rows)
    company_counter = Counter(company_of(row) for row in rows)
    official_focus_counter = Counter()
    if official_items:
        official_focus_counter.update(tag for item in official_items for tag in item.get("focus", []))
    category_line = (
        counter_line(official_focus_counter, "条")
        if official_focus_counter
        else counter_line(category_counter(important or rows), "条")
    )
    city_line = counter_line(city_counter, "条")
    company_line = counter_line(company_counter, "条", limit=8)
    follow_items: list[str] = []
    official_text = " ".join(" ".join(item.get("focus", [])) + item.get("title", "") for item in official_items)
    source_for_follow = official_text if official_text else " ".join(title_of(row) for row in important)
    if any(keyword in source_for_follow for keyword in ("权益分派", "利润分配", "分红", "派息", "分红权益")):
        follow_items.append("分红权益类公告：跟踪股权登记日、除权除息日、现金红利金额、可转债转股价格调整和差异化分红核查意见。")
    if "回购" in source_for_follow:
        follow_items.append("回购类公告：跟踪回购比例、累计回购金额、回购用途、价格区间和后续实施进度。")
    if any(keyword in source_for_follow for keyword in ("收购", "股权转让", "对外投资", "增资", "出售资产", "并购资产交易")):
        follow_items.append("并购投资类公告：跟踪交易作价、付款安排、工商变更、并表时间和是否触发关联交易或重大资产重组。")
    if any(keyword in source_for_follow for keyword in ("担保", "授信", "贷款")):
        follow_items.append("担保授信类公告：跟踪被担保主体、担保余额、授信期限、反担保安排和股东会审议节点。")
    if any(keyword in source_for_follow for keyword in ("诉讼", "仲裁", "问询", "监管", "风险提示", "异常波动")):
        follow_items.append("风险监管类公告：跟踪涉案金额、问询回复截止日、监管措施、信息披露风险和对经营结果的影响。")
    if not follow_items:
        follow_items.append("本期重点公告以常规披露为主，后续关注是否出现交易、融资、风险和监管类更新。")
    official_note = (
        f"PDF 原文已下载 {official.get('downloaded_pdf_count', 0)} 份，抽取文本 {official.get('text_extracted_count', 0)} 份，正式图使用 curated JSON 精读结构化数据生成。"
        if official
        else "当前尚未生成 PDF 精读 JSON，本期使用公告标题和附件信息生成。"
    )

    return {
        "id": f"listed-{date}",
        "channel": "listed",
        "date": date,
        "weekday": weekday(date),
        "title": "福建上市公司公告早报",
        "archive_title": f"福建上市公司公告早报｜{cn_date(date)}",
        "summary": f"统计窗口 {data.get('window', {}).get('start', date)} 至 {date}，覆盖福建上市公司池，抓取公告、PDF 附件和重点公告线索。",
        "intro": (
            f"统计窗口：{data.get('window', {}).get('start', date)} 至 {date}。"
            f"CNINFO 逐公司检索覆盖 {data.get('company_count', 0)} 家福建上市公司，"
            f"取得 {len(rows)} 条公告、{len(companies)} 家公司有披露，接口错误 {data.get('error_count', 0)} 条；"
            f"{official_note}"
        ),
        "tags": ["上市公司公告", "公告早报"],
        "keywords": f"福建上市公司公告早报 {date} 上市公司 公告 早报 CNINFO",
        "metrics": [
            {"value": f"{len(rows)}条", "label": f"CNINFO 逐公司检索公告，覆盖公司池 {data.get('company_count', 0)} 家"},
            {"value": f"{len(companies)}家", "label": "本窗口发布公告的福建上市公司家数"},
            {
                "value": f"{len(priority_items) if priority_items else len(important)}条",
                "label": "PDF精读优先事项或关键词筛出的高价值公告"
            },
            {
                "value": f"{official.get('text_extracted_count', pdf_count) if official else pdf_count}份",
                "label": f"PDF 文本抽取数量；接口错误 {data.get('error_count', 0)} 条"
            }
        ],
        "sections": [
            {"heading": "高价值精读结论" if official_items else "高价值公告线索", "items": items},
            {"heading": "公告结构与覆盖", "items": [
                f"重点公告分类：{category_line}。",
                f"城市分布：{city_line}。",
                f"公告数量靠前公司：{company_line}。",
                f"PDF 附件 {pdf_count} 份；{official_note}"
            ]},
            {"heading": "后续跟踪清单", "items": follow_items},
            {"heading": "PDF原文与输出", "items": [
                f"原始抓取结果：v1/福建省上市公司日报v1/data/cninfo-fujian-announcements-{date}.json。",
                f"PDF目录：v1/福建省上市公司日报v1/data/pdfs-{date}。",
                f"抽取文本目录：v1/福建省上市公司日报v1/data/pdf-text-{date}。",
                f"VR精读工作台：v1/福建省上市公司日报v1/outputs/fujian-listed-vr-workbench-{date}.csv。",
                f"正式精读JSON：v1/{official_path.relative_to(ROOT / 'v1')}。"
            ]}
        ],
        "outputs": {
            "html": f"福建省上市公司日报v1/outputs/fujian-listed-company-morning-{date}-publish.html",
            "markdown": f"福建省上市公司日报v1/outputs/fujian-listed-company-morning-{date}.md",
            "png": f"福建省上市公司日报v1/outputs/{cn_date(date)}福建上市公司早报.png"
        }
    }


def private_data_for(date: str) -> tuple[dict[str, Any], str]:
    exact = PRIVATE_DATA_DIR / f"amac-fujian-private-managers-{date}.json"
    if exact.exists():
        return read_json(exact), exact.name
    candidates = sorted(PRIVATE_DATA_DIR.glob("amac-fujian-private-managers-*.json"), reverse=True)
    if candidates:
        return read_json(candidates[0]), candidates[0].name
    return {
        "manager_count": 0,
        "with_product_count": 0,
        "special_tip_count": 0,
        "city_distribution": {},
        "type_distribution": {},
        "managers": [],
        "source": "中国证券投资基金业协会 私募基金管理人分类查询公示",
        "source_url": "https://gs.amac.org.cn/amac-infodisc/res/pof/manager/managerlistFormap.html?province=%E7%A6%8F%E5%BB%BA",
    }, f"amac-fujian-private-managers-{date}.json"


def private_dynamic_for(date: str) -> tuple[dict[str, Any] | None, str]:
    path = PRIVATE_DATA_DIR / f"amac-fujian-private-dynamic-{date}.json"
    if path.exists():
        return read_json(path), path.name
    return None, path.name


def private_report(date: str) -> dict[str, Any]:
    data, source_file = private_data_for(date)
    dynamic, dynamic_file = private_dynamic_for(date)
    managers = data.get("managers", [])
    total_products = sum(int(item.get("fundCount") or 0) for item in managers)
    top_managers = sorted(managers, key=lambda item: int(item.get("fundCount") or 0), reverse=True)[:10]
    dynamic_top = dynamic.get("security_product_top", []) if dynamic else []
    items = [
        item.get("summary", "")
        for item in dynamic_top[:10]
        if item.get("summary")
    ] or [
        f"{item.get('managerName')}：登记编号 {item.get('registerNo')}，注册地 {item.get('registerCity') or '未标注'}，管理产品 {item.get('fundCount', 0)} 只，类型：{item.get('primaryInvestType') or '未标注'}。"
        for item in top_managers
    ] or ["中基协福建私募管理人接口本次未返回记录，请检查接口访问或抓取日志。"]
    city_line = "、".join(f"{city}{count}家" for city, count in list(data.get("city_distribution", {}).items())[:8]) or "待统计"
    type_line = "、".join(f"{kind}{count}家" for kind, count in list(data.get("type_distribution", {}).items())[:5]) or "待统计"
    with_product = data.get("with_product_count", 0)
    manager_count = data.get("manager_count", 0)
    special_count = data.get("special_tip_count", 0)
    product_rate = f"{with_product / manager_count:.1%}" if manager_count else "待统计"
    special_rate = f"{special_count / manager_count:.1%}" if manager_count else "待统计"
    top_city = next(iter(data.get("city_distribution", {}) or {}), "待统计")
    special_managers = sorted(
        [item for item in managers if item.get("hasSpecialTips") or item.get("hasCreditTips")],
        key=lambda item: int(item.get("fundCount") or 0),
        reverse=True,
    )[:8]
    special_lines = [
        f"{item.get('managerName')}：产品 {item.get('fundCount', 0)} 只，注册地 {item.get('registerCity') or '未标注'}，提示状态需结合协会详情页复核。"
        for item in special_managers
    ] or ["本次快照未识别到特别提示或诚信提示管理人。"]
    concentration = sum(int(item.get("fundCount") or 0) for item in top_managers[:5])
    concentration_rate = f"{concentration / total_products:.1%}" if total_products else "待统计"
    new_security = dynamic.get("new_security_managers_ytd", []) if dynamic else []
    new_security_lines = [
        item.get("summary", "")
        for item in new_security[:12]
        if item.get("summary")
    ] or [f"{date[:4]}年初以来未识别到福建注册地证券私募管理人新增登记。"]
    security_manager_count = dynamic.get("security_manager_count", 0) if dynamic else sum(1 for item in managers if "私募证券" in (item.get("primaryInvestType") or ""))
    new_security_count = dynamic.get("new_security_manager_ytd_count", 0) if dynamic else 0
    security_tip_count = dynamic.get("security_special_tip_count", 0) if dynamic else 0
    security_city_line = "、".join(
        f"{city}{count}家" for city, count in list((dynamic or {}).get("security_city_distribution", {}).items())[:6]
    ) or city_line
    return {
        "id": f"private-{date}",
        "channel": "private",
        "date": date,
        "weekday": weekday(date),
        "title": "福建证券私募行业动态日报",
        "archive_title": f"福建证券私募行业动态日报（{date}）",
        "summary": "基于中国证券投资基金业协会私募基金管理人分类查询公示，跟踪福建证券私募管理人基数、年内新增、产品集中度和提示状态。",
        "intro": (
            f"统计窗口：{date[:4]}-01-01 至 {date}。中基协快照显示福建注册地私募基金管理人 {manager_count} 家，"
            f"其中证券私募管理人 {security_manager_count} 家，年内新增证券私募 {new_security_count} 家；"
            f"全量私募产品数量合计 {total_products} 只，提示状态机构 {special_count} 家（{special_rate}）。"
        ),
        "tags": ["证券私募", "协会公示"],
        "keywords": f"福建证券私募行业动态日报 {date} 管理人 中基协 私募基金",
        "metrics": [
            {"value": f"{security_manager_count}家", "label": "中基协公示福建注册地证券私募管理人"},
            {"value": f"{new_security_count}家", "label": f"{date[:4]}年初以来新增证券私募管理人"},
            {"value": f"{security_tip_count}家", "label": "证券私募中存在特别提示或诚信提示的管理人"},
            {"value": f"{total_products}只", "label": "管理人公示产品数量合计"}
        ],
        "sections": [
            {"heading": "今日口径结论", "items": [
                f"福建证券私募管理人城市分布：{security_city_line}。",
                f"{date[:4]}年初以来新增证券私募管理人 {new_security_count} 家；证券私募提示状态机构 {security_tip_count} 家。",
                f"全量私募产品数量前 5 家合计管理 {concentration} 只产品，占全省公示产品数 {concentration_rate}，产品集中度需重点关注。"
            ]},
            {"heading": "年内新增证券私募管理人", "items": new_security_lines},
            {"heading": "产品数量靠前证券私募管理人", "items": items},
            {"heading": "分布与来源", "items": [
                f"城市分布：{city_line}。",
                f"管理类型分布：{type_line}。",
                f"原始抓取结果：v1/福建省证券私募日报v1/data/{source_file}。",
                f"动态加工结果：v1/福建省证券私募日报v1/data/{dynamic_file}。",
                f"数据来源：{data.get('source')}。"
            ]},
            {"heading": "提示状态观察", "items": special_lines},
            {"heading": "后续跟踪清单", "items": [
                "对产品数量靠前且带提示状态的管理人，优先复核协会详情页、产品备案变化和办公地信息。",
                "已预留协会已注销管理人和私募基金产品备案接口字段；接口稳定后可补充退出/注销清单、托管券商和基金编号。"
            ]}
        ],
        "outputs": {
            "html": f"福建省证券私募日报v1/outputs/security-private-fund-daily-{date}-publish.html",
            "markdown": f"福建省证券私募日报v1/outputs/security-private-fund-daily-{date}.md",
            "png": f"福建省证券私募日报v1/outputs/{cn_date(date)}福建证券私募行业动态日报.png"
        }
    }


def ma_yearly_for(date: str) -> tuple[dict[str, Any], Path]:
    path = MA_DATA_DIR / f"fujian-ma-yearly-cases-{date[:4]}.json"
    if path.exists():
        return read_json(path), path
    return {
        "region": "福建",
        "year": date[:4],
        "through_date": date,
        "window": {"start": f"{date[:4]}-01-01", "end": date},
        "case_count": 0,
        "company_count": 0,
        "event_type_distribution": {},
        "keyword_distribution": {},
        "company_distribution": {},
        "cases": [],
        "source_files": [],
        "source": "CNINFO 福建上市公司公告收并购关键词筛选年度汇总",
    }, path


def ma_case_line(item: dict[str, Any]) -> str:
    company = item.get("secName") or item.get("secCode") or "未标注公司"
    title = item.get("title") or "未标注公告标题"
    keywords = "、".join(item.get("keywords", [])) or "未标注"
    event_type = item.get("eventType") or "其他并购线索"
    return f"{item.get('date') or '未标注日期'}｜{company}：{title}（类型：{event_type}；命中：{keywords}）"


def distribution_line(distribution: dict[str, int], unit: str = "条", limit: int = 8) -> str:
    items = list(distribution.items())[:limit]
    return "、".join(f"{name}{count}{unit}" for name, count in items) or "待统计"


def ma_yearly_report(date: str) -> dict[str, Any]:
    data, data_path = ma_yearly_for(date)
    year = data.get("year") or date[:4]
    window = data.get("window", {})
    start = window.get("start", f"{year}-01-01")
    end = window.get("end", date)
    cases = data.get("cases", [])
    companies = sorted({item.get("secName") for item in cases if item.get("secName")})
    type_distribution = data.get("event_type_distribution", {})
    keyword_distribution = data.get("keyword_distribution", {})
    company_distribution = data.get("company_distribution", {})
    source_files = data.get("source_files", [])
    type_line = distribution_line(type_distribution)
    keyword_line = distribution_line(keyword_distribution, "次")
    company_line = distribution_line(company_distribution, "条", limit=10)
    top_cases = [ma_case_line(item) for item in cases[:12]] or [
        f"截至 {end}，年度案例库尚未筛出收并购候选事项；请先运行年初以来公告抓取和年度案例构建脚本。"
    ]
    conclusion = (
        f"截至 {end}，从 {start} 以来福建上市公司公告中筛出 {len(cases)} 条收并购候选案例，"
        f"涉及 {len(companies)} 家公司；本页直接以网页表格展示年度案例，不再使用图片看板。"
        if cases else
        f"截至 {end}，年度案例库未识别到收并购候选案例；本页保留检索口径、底稿路径和后续复核项。"
    )
    source_lines = [
        f"年度窗口：{start} 至 {end}。",
        f"关键词池：{'、'.join(MA_KEYWORDS)}。",
        f"年度案例库：v1/{data_path.relative_to(ROOT / 'v1')}。",
        f"公告来源：{data.get('source')}。"
    ]
    if source_files:
        source_lines.append("参与汇总底稿：" + "；".join(source_files[:6]) + ("；……" if len(source_files) > 6 else "。"))

    return {
        "id": f"ma-{date}",
        "channel": "ma",
        "date": date,
        "weekday": weekday(date),
        "title": "福建辖区收并购事件年度案例看板",
        "archive_title": f"福建辖区收并购事件年度案例看板（{year}，截至{date}）",
        "summary": f"汇总{year}年以来福建上市公司公告中的收购、资产交易、重组、对外投资和权益变动候选案例。",
        "intro": f"观察窗口：{start} 至 {end}。{conclusion}",
        "tags": ["收并购", "年度案例", "网页看板"],
        "keywords": f"福建 收并购 年度案例 看板 {date} CNINFO 网页表格",
        "metrics": [
            {"value": f"{len(cases)}条", "label": f"{year}年初以来收并购候选案例"},
            {"value": f"{len(companies)}家", "label": "涉及福建上市公司家数"},
            {"value": f"{len(type_distribution)}类", "label": "按收购并购、资产出售、投资增资等类型归类"},
            {"value": "HTML", "label": "主看板为网页表格，归档不再挂 PNG 图片"}
        ],
        "sections": [
            {"heading": "年度结论", "items": [conclusion]},
            {"heading": "类型与命中分布", "items": [
                f"事件类型分布：{type_line}。",
                f"关键词命中分布：{keyword_line}。",
                f"公司案例分布：{company_line}。"
            ]},
            {"heading": "近期重点案例", "items": top_cases},
            {"heading": "数据底稿与口径", "items": source_lines},
            {"heading": "后续跟踪", "items": follow_lines("ma")}
        ],
        "cases": cases,
        "outputs": {
            "html": f"福建省收并购日报v1/outputs/fujian-ma-yearly-cases-{date}-publish.html",
            "markdown": f"福建省收并购日报v1/outputs/fujian-ma-yearly-cases-{date}.md"
        }
    }


def listed_source_for(date: str) -> dict[str, Any]:
    path = LISTED_DATA_DIR / f"cninfo-fujian-announcements-{date}.json"
    if path.exists():
        return read_json(path)
    return {"window": {"start": date, "end": date}, "announcements": [], "company_count": 0}


def exclusion_lines(channel: str, announcements: list[dict[str, Any]], rows: list[dict[str, Any]]) -> list[str]:
    if channel == "ma":
        excluded = [
            f"{company_of(row)}：{title_of(row)}"
            for row in high_value_rows(announcements)
            if not any(keyword in title_of(row) for keyword in MA_KEYWORDS)
        ][:6]
        if excluded:
            return [f"{line}；该事项偏分红、担保、诉讼、监管或经营披露，暂不作为新增并购案例。" for line in excluded]
        return ["未发现需要从主表排除的相近并购候选项；后续仍需关注标题未含并购词但正文涉及资产交易的公告。"]
    excluded = []
    for item in rows[:6]:
        title_text = item.get("title", "")
        if any(word in title_text for word in ("转股价格", "受托管理事务报告", "现金管理", "担保", "权益分派")):
            excluded.append(f"{item.get('secName')}：{title_text}；作为金融市场线索保留，但不等同新增证券公司可投招标项目。")
    if excluded:
        return excluded
    return ["未发现需要剔除的近似项目；当前口径仍需接入福建公共资源交易、政府采购和招投标平台进行项目级复核。"]


def follow_lines(channel: str) -> list[str]:
    if channel == "ma":
        return [
            "对命中收购、股权转让、对外投资和增资的公告，继续复核交易作价、付款安排、股东会审批、工商变更和是否并表。",
            "对标题未命中但包含重大合同、资产处置、债务重组、控制权安排的 PDF 正文，后续应纳入人工精读候选池。",
            "持续维护既有案例台账，跟踪交割、业绩承诺、补偿安排和后续股份收购。"
        ]
    return [
        "继续关注福建省公共资源交易、政府采购、招标投标平台中与债券承销、财务顾问、ABS、受托管理人和投顾服务相关的项目。",
        "对 CNINFO 中的债券、授信、募集资金、可转债事项，区分存量融资披露、发行结果和新增可投项目，避免把结果公告误判为招标机会。",
        "若公告正文明确证券公司、证券期货经营机构、主承销商、财务顾问或联合体资格，再纳入项目主表并补充报名截止、预算金额和采购人。"
    ]


def cninfo_derived_report(
    date: str,
    channel: str,
    data_dir: Path,
    filename: str,
    title: str,
    archive_title: str,
    summary: str,
    tags: list[str],
    outputs: dict[str, str],
    match_keywords: list[str],
) -> dict[str, Any]:
    path = data_dir / filename
    listed = listed_source_for(date)
    announcements = listed.get("announcements", [])
    if path.exists():
        data = read_json(path)
    else:
        data = {
            "item_count": 0,
            "items": match_cninfo_rows(announcements, match_keywords),
            "keywords": match_keywords,
            "source": "CNINFO 福建上市公司公告标题关键词筛选",
        }
    rows = data.get("items", [])
    top_items = rows[:10]
    item_lines = [
        f"{item.get('secName')}：{item.get('title')}（命中：{'、'.join(item.get('keywords', []))}）"
        for item in top_items
    ] or [f"本期未确认可纳入主表的{tags[0]}新增事项，重点保留复核范围、排除项和后续跟踪。"]
    companies = sorted({item.get("secName") for item in rows if item.get("secName")})
    keyword_hits = Counter(keyword for item in rows for keyword in item.get("keywords", []))
    keyword_line = "、".join(f"{keyword}{count}次" for keyword, count in keyword_hits.most_common(8)) or "无命中"
    window = listed.get("window", {})
    start = window.get("start", date)
    conclusion = (
        f"本期从 {start} 至 {date} 的福建上市公司公告中筛出 {len(rows)} 条{tags[0]}候选线索，"
        f"涉及 {len(companies)} 家公司；线索仍需结合公告 PDF 正文和外部公开网页复核后再进入正式项目主表。"
        if rows else
        f"本期从 {start} 至 {date} 复核福建上市公司公告 {len(announcements)} 条，未发现可确认新增的{tags[0]}主表事项；"
        "日报保留检索范围、排除口径和下一步跟踪项，避免空白页。"
    )
    scope_items = [
        f"公告窗口：{start} 至 {date}；CNINFO 公告样本 {len(announcements)} 条，覆盖公司池 {listed.get('company_count', 0)} 家。",
        f"关键词池：{'、'.join(data.get('keywords', match_keywords))}。",
        f"关键词命中：{keyword_line}。",
        f"来源路径：v1/{data_dir.relative_to(ROOT / 'v1')}/{filename}。"
    ]
    return {
        "id": f"{channel}-{date}",
        "channel": channel,
        "date": date,
        "weekday": weekday(date),
        "title": title,
        "archive_title": archive_title,
        "summary": summary,
        "intro": f"观察窗口：{start} 至 {date}。{conclusion}",
        "tags": tags,
        "keywords": f"福建 {title} {date} {' '.join(tags)} CNINFO",
        "metrics": [
            {"value": f"{len(rows)}条", "label": "从福建上市公司公告中筛出的候选线索"},
            {"value": f"{len(companies)}家", "label": "涉及福建上市公司家数"},
            {"value": f"{len(data.get('keywords', []))}个", "label": "关键词池规模"},
            {"value": "CNINFO", "label": "来源为巨潮资讯公告标题、附件链接和待复核主表"}
        ],
        "sections": [
            {"heading": "今日结论", "items": [conclusion]},
            {"heading": "公告线索", "items": item_lines},
            {"heading": "检索与复核范围", "items": scope_items},
            {"heading": "后续跟踪", "items": follow_lines(channel)},
            {"heading": "未纳入事项", "items": exclusion_lines(channel, announcements, rows)}
        ],
        "outputs": outputs
    }


def upsert_report(site: dict[str, Any], report: dict[str, Any]) -> None:
    reports = [item for item in site["reports"] if item.get("id") != report["id"]]
    reports.append(report)
    site["reports"] = sorted(reports, key=lambda item: (item["date"], item["id"]), reverse=True)


def update_ma_channel(site: dict[str, Any]) -> None:
    for channel in site["channels"]:
        if channel.get("id") != "ma":
            continue
        channel.update({
            "title": "福建辖区收并购事件年度案例看板",
            "summary": "汇总辖区上市公司收并购候选案例，以网页表格沉淀年度台账、复核口径和后续跟踪项。",
            "content_shape": "HTML + Markdown"
        })


def remove_ma_png_outputs(site: dict[str, Any]) -> None:
    for report in site["reports"]:
        if report.get("channel") == "ma":
            report.get("outputs", {}).pop("png", None)


def run(date: str) -> None:
    site = read_json(SITE_PATH)
    site["site"]["updated"] = date
    update_ma_channel(site)
    upsert_report(site, listed_report(date))
    upsert_report(site, private_report(date))
    upsert_report(site, ma_yearly_report(date))
    upsert_report(site, cninfo_derived_report(
        date=date,
        channel="tender",
        data_dir=TENDER_DATA_DIR,
        filename=f"cninfo-fujian-finance-opportunities-{date}.json",
        title="福建金融类项目机会观察",
        archive_title=f"福建金融类项目机会清单（{date}）",
        summary="基于福建上市公司公告标题关键词，跟踪承销、债券、融资券、中标、招标、采购和授信等金融业务机会线索。",
        tags=["金融项目", "公告筛选"],
        outputs={
            "html": f"福建省金融招投标项目v1/outputs/fujian-finance-tender-projects-{date}-publish.html",
            "markdown": f"福建省金融招投标项目v1/outputs/fujian-finance-tender-projects-{date}.md",
            "png": f"福建省金融招投标项目v1/outputs/fujian-finance-tender-projects-{date}.png"
        },
        match_keywords=TENDER_KEYWORDS,
    ))
    remove_ma_png_outputs(site)
    write_json(SITE_PATH, site)
    print(f"Updated {SITE_PATH} for {date}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Update data/site.json from source data files.")
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    args = parser.parse_args()
    run(args.date)


if __name__ == "__main__":
    main()
