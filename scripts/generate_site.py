#!/usr/bin/env python3
from __future__ import annotations

import json
import textwrap
from datetime import datetime
from html import escape
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "site.json"
PUBLIC_ROOT = ROOT / "v1"
FULL_IMAGE_SIZE = (1242, 1760)
PREVIEW_IMAGE_SIZE = (620, round(FULL_IMAGE_SIZE[1] * 620 / FULL_IMAGE_SIZE[0]))

TONE = {
    "blue": {"main": "#16324f", "soft": "#eaf2ff", "ink": "#2f6fbd"},
    "teal": {"main": "#17746f", "soft": "#e6f5f2", "ink": "#17746f"},
    "amber": {"main": "#8f5b18", "soft": "#fff1dc", "ink": "#b26b18"},
    "steel": {"main": "#2f5f8f", "soft": "#e8f1f8", "ink": "#2f5f8f"},
}


def load_data() -> dict:
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.strip() + "\n", encoding="utf-8")


def h(value: object) -> str:
    return escape(str(value), quote=True)


def parse_date(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d")


def fmt_date_cn(value: str) -> str:
    dt = parse_date(value)
    return f"{dt.year}年{dt.month}月{dt.day}日"


def month_day(value: str) -> str:
    dt = parse_date(value)
    return f"{dt.month:02d}-{dt.day:02d}"


def channel_map(data: dict) -> dict:
    return {channel["id"]: channel for channel in data["channels"]}


def sorted_reports(data: dict) -> list[dict]:
    return sorted(data["reports"], key=lambda item: (item["date"], item["id"]), reverse=True)


def latest_by_channel(data: dict) -> dict[str, dict]:
    latest: dict[str, dict] = {}
    for report in sorted_reports(data):
        latest.setdefault(report["channel"], report)
    return latest


def report_output(report: dict, kind: str) -> str | None:
    return report.get("outputs", {}).get(kind)


def primary_output(report: dict) -> str:
    for kind in ("html", "png", "markdown"):
        value = report_output(report, kind)
        if value:
            return value
    raise ValueError(f"Report {report['id']} has no output")


def tag_class(tone: str) -> str:
    return {
        "blue": "blue",
        "teal": "teal",
        "amber": "amber",
        "steel": "steel"
    }.get(tone, "blue")


def report_intro(report: dict) -> str:
    return report.get("intro") or f"统计日期：{fmt_date_cn(report['date'])}。本日报依据公开信息和本地结构化数据生成。"


def md_cell(value: object) -> str:
    return str(value or "").replace("|", "/").replace("\n", " ").strip()


def case_company(case: dict) -> str:
    name = case.get("secName") or "未标注公司"
    code = case.get("secCode") or ""
    return f"{name}（{code}）" if code else name


def markdown_case_table(report: dict) -> list[str]:
    cases = report.get("cases") or []
    if not cases:
        return []
    lines = [
        "",
        "## 年度案例表",
        "",
        "| 日期 | 公司 | 事件类型 | 公告标题 | 关键词 | 状态/跟踪 | 公告 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for case in cases:
        pdf_url = case.get("pdfUrl") or ""
        link = f"[公告]({pdf_url})" if pdf_url else "待补"
        lines.append(
            "| "
            + " | ".join([
                md_cell(case.get("date")),
                md_cell(case_company(case)),
                md_cell(case.get("eventType") or "其他并购线索"),
                md_cell(case.get("title")),
                md_cell("、".join(case.get("keywords", []))),
                md_cell(case.get("followUp") or case.get("status") or "候选线索"),
                link,
            ])
            + " |"
        )
    return lines


def case_table_html(report: dict) -> str:
    cases = report.get("cases") or []
    if not cases:
        return ""
    rows: list[str] = []
    for case in cases:
        keywords = case.get("keywords", [])
        keyword_html = "".join(f'<span class="keyword-chip">{h(keyword)}</span>' for keyword in keywords) or "未标注"
        pdf_url = case.get("pdfUrl") or ""
        link = (
            f'<a class="case-link" href="{h(pdf_url)}" target="_blank" rel="noopener">公告</a>'
            if pdf_url else
            '<span class="case-empty">待补</span>'
        )
        company_name = case.get("secName") or "未标注公司"
        company_code = case.get("secCode") or ""
        rows.append(f"""
          <tr>
            <td class="date-cell">{h(case.get('date') or '')}</td>
            <td class="company-cell"><strong>{h(company_name)}</strong><span>{h(company_code)}</span></td>
            <td>{h(case.get('eventType') or '其他并购线索')}</td>
            <td class="case-title">{h(case.get('title') or '')}</td>
            <td><div class="case-keywords">{keyword_html}</div></td>
            <td>{h(case.get('followUp') or case.get('status') or '候选线索')}</td>
            <td>{link}</td>
          </tr>
        """)
    return f"""
        <section class="section case-section">
          <h2>年度案例表</h2>
          <div class="case-table-wrap">
            <table class="case-table">
              <thead>
                <tr>
                  <th>日期</th>
                  <th>公司</th>
                  <th>事件类型</th>
                  <th>公告标题</th>
                  <th>关键词</th>
                  <th>状态/跟踪</th>
                  <th>公告</th>
                </tr>
              </thead>
              <tbody>
                {''.join(rows)}
              </tbody>
            </table>
          </div>
        </section>
    """


def markdown_for_report(report: dict, channel: dict, site: dict) -> str:
    lines = [
        f"# {report['archive_title']}",
        "",
        report_intro(report),
        "",
        "## 核心指标",
        "",
    ]
    for metric in report["metrics"]:
        lines.append(f"- {metric['value']}：{metric['label']}")
    for section in report["sections"]:
        lines.extend(["", f"## {section['heading']}", ""])
        for item in section["items"]:
            lines.append(f"- {item}")
    lines.extend(markdown_case_table(report))
    lines.extend([
        "",
        "## 输出文件",
        "",
    ])
    for label, kind in (("网页正文", "html"), ("Markdown 底稿", "markdown"), ("PNG 看板", "png")):
        output = report_output(report, kind)
        if output:
            lines.append(f"- {label}：`v1/{output}`")
    lines.extend([
        "",
        f"资料来源：{site['region']}地区公开信息整理。{site['disclaimer']}",
    ])
    return "\n".join(lines)


def report_html(report: dict, channel: dict, site: dict) -> str:
    tone = TONE[channel["tone"]]
    metrics = "\n".join(
        f"""
        <div class="kpi">
          <div class="num">{h(metric['value'])}</div>
          <div class="label">{h(metric['label'])}</div>
        </div>
        """
        for metric in report["metrics"]
    )
    sections = "\n".join(
        f"""
        <section class="section">
          <h2>{h(section['heading'])}</h2>
          <ul>
            {''.join(f"<li>{h(item)}</li>" for item in section['items'])}
          </ul>
        </section>
        """
        for section in report["sections"]
    )
    case_table = case_table_html(report)
    output_links = "\n".join(
        f'<a href="../../{h(output)}">{h(label)}</a>'
        for label, kind in (("HTML", "html"), ("Markdown", "markdown"), ("PNG", "png"))
        if (output := report_output(report, kind))
    )
    return f"""
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{h(report['archive_title'])}</title>
  <style>
    :root {{
      --main: {tone['main']};
      --soft: {tone['soft']};
      --ink: #172033;
      --muted: #667085;
      --line: #d8dee8;
      --paper: #ffffff;
      --wash: #e9eef5;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: var(--wash);
      color: var(--ink);
      font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", Arial, sans-serif;
    }}
    .page {{
      width: min(1242px, 100%);
      min-height: 1720px;
      margin: 0 auto;
      background: #fff;
    }}
    .topbar {{
      background: var(--main);
      color: #fff;
      padding: 38px 54px 30px;
      display: grid;
      grid-template-columns: minmax(0, 1.35fr) minmax(260px, .65fr);
      gap: 28px;
      align-items: end;
    }}
    h1 {{
      margin: 0;
      font-size: clamp(38px, 5vw, 58px);
      line-height: 1.08;
      letter-spacing: 0;
    }}
    .subtitle {{
      margin-top: 16px;
      color: #d8e3f3;
      font-size: 22px;
      line-height: 1.5;
    }}
    .source {{
      text-align: right;
      color: #d8e3f3;
      font-size: 18px;
      line-height: 1.55;
    }}
    .source strong {{
      display: block;
      color: #fff;
      font-size: 28px;
      margin-bottom: 4px;
    }}
    .content {{
      padding: 22px 42px 34px;
    }}
    .kpis {{
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 12px;
      margin-bottom: 16px;
    }}
    .kpi {{
      min-height: 96px;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--soft);
      padding: 16px;
    }}
    .num {{
      font-size: 28px;
      line-height: 1.1;
      font-weight: 800;
      color: var(--main);
      overflow-wrap: anywhere;
    }}
    .label {{
      margin-top: 8px;
      color: var(--muted);
      font-size: 15px;
      line-height: 1.45;
    }}
    .section {{
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 22px 24px;
      margin-top: 14px;
      background: var(--paper);
    }}
    .section h2 {{
      margin: 0 0 14px;
      font-size: 26px;
      line-height: 1.2;
      color: var(--main);
    }}
    .case-section {{
      padding: 22px 0 0;
      overflow: hidden;
    }}
    .case-section h2 {{
      padding: 0 24px;
    }}
    .case-table-wrap {{
      width: 100%;
      overflow-x: auto;
      border-top: 1px solid var(--line);
    }}
    .case-table {{
      width: 100%;
      min-width: 1060px;
      border-collapse: collapse;
      font-size: 14px;
      line-height: 1.45;
    }}
    .case-table th {{
      background: var(--main);
      color: #fff;
      text-align: left;
      padding: 12px 14px;
      font-size: 13px;
      font-weight: 800;
      white-space: nowrap;
    }}
    .case-table td {{
      padding: 13px 14px;
      border-bottom: 1px solid var(--line);
      vertical-align: top;
      color: #344054;
    }}
    .date-cell {{
      white-space: nowrap;
      color: var(--main);
      font-weight: 800;
    }}
    .company-cell strong {{
      display: block;
      color: #172033;
    }}
    .company-cell span {{
      display: block;
      margin-top: 3px;
      color: var(--muted);
      font-size: 12px;
    }}
    .case-title {{
      min-width: 280px;
      font-weight: 700;
      color: #172033;
    }}
    .case-keywords {{
      display: flex;
      flex-wrap: wrap;
      gap: 5px;
      min-width: 130px;
    }}
    .keyword-chip {{
      display: inline-flex;
      align-items: center;
      min-height: 24px;
      padding: 3px 7px;
      border-radius: 6px;
      background: var(--soft);
      color: var(--main);
      font-size: 12px;
      font-weight: 800;
      white-space: nowrap;
    }}
    .case-link {{
      display: inline-flex;
      align-items: center;
      min-height: 30px;
      padding: 6px 9px;
      border-radius: 6px;
      background: var(--main);
      color: #fff;
      text-decoration: none;
      font-size: 13px;
      font-weight: 800;
      white-space: nowrap;
    }}
    .case-empty {{
      color: var(--muted);
      white-space: nowrap;
    }}
    ul {{
      margin: 0;
      padding-left: 22px;
      color: #344054;
      font-size: 18px;
      line-height: 1.75;
    }}
    li + li {{ margin-top: 8px; }}
    .footer {{
      margin-top: 18px;
      border-top: 1px solid var(--line);
      padding-top: 18px;
      color: var(--muted);
      font-size: 15px;
      line-height: 1.7;
      display: grid;
      grid-template-columns: minmax(0, 1fr) auto;
      gap: 20px;
      align-items: center;
    }}
    .links {{
      display: flex;
      flex-wrap: wrap;
      justify-content: flex-end;
      gap: 8px;
    }}
    .links a {{
      min-height: 36px;
      padding: 9px 12px;
      border: 1px solid var(--line);
      border-radius: 6px;
      color: var(--main);
      text-decoration: none;
      font-weight: 700;
      font-size: 14px;
    }}
    @media (max-width: 760px) {{
      .topbar {{
        grid-template-columns: 1fr;
        padding: 28px 24px 24px;
      }}
      .source {{ text-align: left; }}
      .content {{ padding: 18px 16px 26px; }}
      .kpis {{ grid-template-columns: 1fr; }}
      .footer {{ grid-template-columns: 1fr; }}
      .links {{ justify-content: flex-start; }}
      ul {{ font-size: 16px; }}
      .case-section h2 {{ padding: 0 16px; }}
    }}
  </style>
</head>
<body>
  <article class="page">
    <header class="topbar">
      <div>
        <h1>{h(report['title'])}</h1>
        <div class="subtitle">{h(report_intro(report))}</div>
      </div>
      <div class="source">
        <strong>{h(fmt_date_cn(report['date']))}</strong>
        {h(channel['label'])}<br>
        {h(site['region'])}资本市场日报库
      </div>
    </header>
    <main class="content">
      <section class="kpis" aria-label="核心指标">
        {metrics}
      </section>
      {case_table}
      {sections}
      <div class="footer">
        <div>{h(site['disclaimer'])}</div>
        <div class="links">{output_links}</div>
      </div>
    </main>
  </article>
</body>
</html>
"""


def archive_actions(report: dict) -> str:
    actions = []
    for label, kind in (("HTML", "html"), ("Markdown", "markdown"), ("PNG", "png")):
        output = report_output(report, kind)
        if output:
            actions.append(f'<a class="button" href="{h(output)}">{label}</a>')
    return "\n".join(actions)


def latest_card(report: dict, channel: dict, large: bool = False) -> str:
    tone = tag_class(channel["tone"])
    preview = f"assets/previews/{report['id']}.png"
    href = primary_output(report)
    tags = "".join(f'<span class="tag {tone if idx == 0 else ""}">{h(tag)}</span>' for idx, tag in enumerate(report["tags"]))
    if large:
        facts = "\n".join(
            f'<div class="fact"><b>{h(metric["value"])}</b><span>{h(metric["label"])}</span></div>'
            for metric in report["metrics"]
        )
        return f"""
        <article class="lead-report">
          <div class="lead-content">
            <div class="tag-row">{tags}<span class="tag">{h(report['date'])}</span></div>
            <h3 class="report-title">{h(report['title'])}</h3>
            <p class="report-summary">{h(report['summary'])}</p>
            <div class="fact-list">{facts}</div>
            <div class="hero-actions">
              <a class="button" href="{h(href)}">打开日报</a>
              <button class="button" type="button" data-share-url="{h(href)}" data-share-report="{h(report['id'])}" aria-live="polite">复制分享链接</button>
            </div>
          </div>
          <a class="lead-image" href="{h(href)}" aria-label="打开{h(report['title'])}">
            <img src="{h(preview)}" alt="{h(report['title'])}预览" width="{PREVIEW_IMAGE_SIZE[0]}" height="{PREVIEW_IMAGE_SIZE[1]}" loading="eager" decoding="async">
          </a>
        </article>
        """
    return f"""
    <article class="compact-report">
      <a class="compact-media" href="{h(href)}" aria-label="打开{h(report['title'])}">
        <img src="{h(preview)}" alt="{h(report['title'])}预览" width="{PREVIEW_IMAGE_SIZE[0]}" height="{PREVIEW_IMAGE_SIZE[1]}" loading="lazy" decoding="async">
      </a>
      <div class="compact-body">
        <div class="tag-row">{tags}<span class="tag">{h(report['date'])}</span></div>
        <h3>{h(report['title'])}</h3>
        <p>{h(report['summary'])}</p>
        <a class="text-link" href="{h(href)}">打开日报</a>
      </div>
    </article>
    """


def index_html(data: dict) -> str:
    site = data["site"]
    channels = sorted(data["channels"], key=lambda item: item["order"])
    cmap = channel_map(data)
    reports = sorted_reports(data)
    latest = latest_by_channel(data)
    latest_reports = [latest[channel["id"]] for channel in channels if channel["id"] in latest]
    lead = latest.get("listed", latest_reports[0])
    side = [report for report in latest_reports if report["id"] != lead["id"]]

    report_count = len(reports)
    shape_count = len({kind for report in reports for kind in report.get("outputs", {})})
    latest_date = max(report["date"] for report in reports)

    latest_side = "\n".join(latest_card(report, cmap[report["channel"]]) for report in side)
    def channel_card(channel: dict) -> str:
        channel_latest = latest.get(channel["id"])
        latest_date_text = channel_latest.get("date", "待更新") if channel_latest else "待更新"
        latest_href = primary_output(channel_latest) if channel_latest else "#archive"
        return f"""
        <article class="channel-card">
          <div class="channel-top {h(channel['id'])}">
            <small>Channel {channel['order']:02d}</small>
            <h3>{h(channel['title'])}</h3>
          </div>
          <div class="channel-body">
            <p>{h(channel['summary'])}</p>
            <div class="mini-facts">
              <div><span>最新日期</span><strong>{h(latest_date_text)}</strong></div>
              <div><span>历史数量</span><strong>{sum(1 for report in reports if report['channel'] == channel['id'])} 期</strong></div>
              <div><span>内容形态</span><strong>{h(channel['content_shape'])}</strong></div>
            </div>
            <div class="channel-actions">
              <a class="button" href="{h(latest_href)}">打开最新</a>
              <a class="button subtle" href="#archive" data-channel-filter="{h(channel['id'])}">查看归档</a>
            </div>
          </div>
        </article>
        """

    channel_cards = "\n".join(channel_card(channel) for channel in channels)
    archive_rows = "\n".join(
        f"""
        <article class="archive-row" data-type="{h(report['channel'])}" data-search="{h(report['keywords'])}">
          <div class="date-block">
            <strong>{h(month_day(report['date']))}</strong>
            {h(parse_date(report['date']).year)} · {h(report['weekday'])}
          </div>
          <div class="archive-main">
            <div class="tag-row">
              {''.join(f'<span class="tag {tag_class(cmap[report["channel"]]["tone"]) if idx == 0 else ""}">{h(tag)}</span>' for idx, tag in enumerate(report['tags']))}
            </div>
            <h3>{h(report['archive_title'])}</h3>
            <p>{h(report['summary'])}</p>
          </div>
          <div class="archive-actions">{archive_actions(report)}</div>
        </article>
        """
        for report in reports
    )
    filter_buttons = "\n".join(
        f'<button type="button" data-filter="{h(channel["id"])}" aria-pressed="false">{h(channel["label"])}</button>'
        for channel in channels
    )
    return f"""
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="#f2f5f8">
  <title>{h(site['title'])}</title>
  <link rel="preload" as="image" href="assets/previews/{h(lead['id'])}.png" fetchpriority="high">
  <style>
    :root {{
      --ink: #17212b;
      --muted: #5f6b78;
      --subtle: #88929d;
      --line: #d8dee6;
      --line-soft: #e8ecf1;
      --paper: #ffffff;
      --paper-soft: #f7f9fb;
      --wash: #f2f5f8;
      --navy: #17212b;
      --navy-2: #2463d4;
      --blue: #2463d4;
      --teal: #00877c;
      --amber: #b86b12;
      --steel: #4d6575;
      --focus: #2463d4;
      --signal: #d75a4a;
      --shadow: 0 10px 28px rgba(31, 45, 61, .08);
    }}
    * {{ box-sizing: border-box; }}
    html {{ scroll-behavior: smooth; }}
    html, body {{ overflow-x: hidden; }}
    body {{
      margin: 0;
      color: var(--ink);
      background: var(--wash);
      font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans CJK SC", Arial, sans-serif;
      -webkit-tap-highlight-color: rgba(0, 87, 255, .16);
    }}
    a {{ color: inherit; text-decoration: none; }}
    a, button, input {{ touch-action: manipulation; }}
    :focus:not(:focus-visible) {{ outline: none; }}
    :focus-visible {{
      outline: 3px solid rgba(0, 87, 255, .38);
      outline-offset: 3px;
      border-radius: 6px;
    }}
    .skip-link {{
      position: fixed;
      left: 18px;
      top: 14px;
      z-index: 20;
      transform: translateY(-140%);
      padding: 10px 14px;
      border-radius: 6px;
      background: #fff;
      color: var(--navy);
      font-weight: 800;
      box-shadow: var(--shadow);
      transition: transform .18s ease;
    }}
    .skip-link:focus-visible {{ transform: translateY(0); }}
    .top-strip {{
      background: var(--paper);
      color: var(--ink);
      border-bottom: 1px solid var(--line);
      box-shadow: 0 1px 8px rgba(31,45,61,.04);
    }}
    .nav {{
      width: min(1180px, calc(100% - 40px));
      min-height: 62px;
      margin: 0 auto;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 18px;
    }}
    .brand strong {{
      color: var(--ink);
      font-size: 18px;
      letter-spacing: 0;
      white-space: nowrap;
    }}
    .brand {{ display: inline-flex; align-items: center; gap: 10px; }}
    .brand::before {{
      content: "";
      width: 10px;
      height: 28px;
      border-radius: 3px;
      background: var(--blue);
      box-shadow: 5px 0 0 #b9d5ff;
    }}
    .nav-links {{
      display: flex;
      gap: 6px;
      align-items: center;
      flex-wrap: wrap;
      justify-content: flex-end;
    }}
    .nav-links a {{
      min-height: 36px;
      padding: 9px 12px;
      border-radius: 6px;
      color: var(--muted);
      font-size: 14px;
      transition: background-color .18s ease, color .18s ease;
    }}
    .nav-links a:hover {{ background: #edf3fc; color: var(--blue); }}
    .hero {{
      background: var(--wash);
      color: var(--ink);
      border-bottom: 1px solid var(--line);
    }}
    .hero-inner {{
      width: min(1180px, calc(100% - 40px));
      min-height: 242px;
      margin: 0 auto;
      display: grid;
      grid-template-columns: minmax(360px,.72fr) minmax(0,1.28fr);
      gap: 32px;
      align-items: center;
      padding: 28px 0;
    }}
    .issue-line {{
      display: flex;
      align-items: center;
      gap: 10px;
      margin-bottom: 10px;
      color: var(--blue);
      font-size: 12px;
      font-weight: 900;
      letter-spacing: .04em;
      text-transform: uppercase;
    }}
    .issue-line::before {{
      content: "";
      width: 24px;
      height: 2px;
      background: var(--teal);
    }}
    .eyebrow {{
      display: inline-flex;
      align-items: center;
      min-height: 28px;
      padding: 5px 9px;
      border: 1px solid #cddbf2;
      border-radius: 6px;
      color: var(--blue);
      font-size: 12px;
      font-weight: 700;
      background: #edf3fc;
    }}
    h1 {{
      margin: 10px 0 0;
      max-width: 760px;
      font-size: clamp(30px, 3.5vw, 42px);
      line-height: 1.16;
      letter-spacing: 0;
      overflow-wrap: anywhere;
      text-wrap: balance;
    }}
    .hero-copy {{
      max-width: 660px;
      margin: 12px 0 0;
      color: var(--muted);
      font-size: 15px;
      line-height: 1.6;
      overflow-wrap: anywhere;
    }}
    .hero-actions {{
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      margin-top: 18px;
    }}
    .button {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      min-height: 44px;
      max-width: 100%;
      padding: 11px 16px;
      border: 1px solid var(--line);
      border-radius: 6px;
      background: var(--paper);
      color: var(--ink);
      font-weight: 700;
      font-size: 14px;
      cursor: pointer;
      white-space: normal;
      text-align: center;
      transition: background-color .18s ease, border-color .18s ease, color .18s ease, box-shadow .18s ease, transform .18s ease;
    }}
    .button:hover {{ border-color: #aeb9c6; box-shadow: 0 6px 14px rgba(31,45,61,.09); transform: translateY(-1px); }}
    .button:active {{ transform: translateY(0); box-shadow: none; }}
    .button.primary {{ border-color: var(--blue); background: var(--blue); color: #fff; }}
    .button.ghost {{ border-color: var(--line); background: #fff; color: var(--ink); }}
    .button.ghost:hover {{ background: #edf3fc; border-color: #c4d6f0; color: var(--blue); }}
    .hero-panel {{
      align-self: center;
      min-height: 112px;
      display: grid;
      grid-template-columns: 1fr;
      gap: 10px;
    }}
    .hero-monogram {{
      display: none;
    }}
    .metric-grid {{
      display: grid;
      grid-template-columns: repeat(4,minmax(0,1fr));
      gap: 10px;
    }}
    .metric {{
      min-height: 112px;
      padding: 16px;
      border: 1px solid var(--line);
      border-radius: 7px;
      background: #fff;
      color: var(--ink);
      box-shadow: 0 4px 14px rgba(31,45,61,.05);
    }}
    .metric:nth-child(1) {{ border-top: 3px solid var(--blue); }}
    .metric:nth-child(2) {{ border-top: 3px solid var(--teal); background: #f4fbfa; }}
    .metric:nth-child(3) {{ border-top: 3px solid var(--amber); background: #fffaf2; }}
    .metric:nth-child(4) {{ border-top: 3px solid var(--signal); background: #fff7f5; }}
    .metric b {{
      display: block;
      font-size: 28px;
      line-height: 1;
      color: var(--blue);
      font-variant-numeric: tabular-nums;
    }}
    .metric span {{
      display: block;
      margin-top: 8px;
      color: var(--muted);
      font-size: 14px;
      line-height: 1.45;
    }}
    .metric:nth-child(2) b {{ color: var(--teal); }}
    .metric:nth-child(3) b {{ color: var(--amber); }}
    .metric:nth-child(4) b {{ color: var(--signal); }}
    .band {{
      padding: 38px 0;
      border-bottom: 1px solid var(--line-soft);
      background: var(--paper);
    }}
    section[id] {{ scroll-margin-top: 78px; }}
    .band:nth-of-type(2n) {{
      background: var(--wash);
    }}
    .wrap {{
      width: min(1180px, calc(100% - 40px));
      margin: 0 auto;
    }}
    .section-head {{
      display: flex;
      align-items: end;
      justify-content: space-between;
      gap: 20px;
      margin-bottom: 18px;
      padding-bottom: 0;
      border-bottom: 0;
    }}
    .section-kicker {{
      display: block;
      margin-bottom: 5px;
      color: var(--blue);
      font-size: 12px;
      font-weight: 800;
      letter-spacing: .04em;
    }}
    h2 {{
      margin: 0;
      font-size: 23px;
      line-height: 1.18;
      color: var(--ink);
      letter-spacing: 0;
      text-wrap: balance;
    }}
    .section-head p {{
      margin: 8px 0 0;
      max-width: 680px;
      color: var(--muted);
      font-size: 15px;
      line-height: 1.65;
    }}
    .featured-grid {{
      display: grid;
      grid-template-columns: minmax(0,1.34fr) minmax(340px,.86fr);
      gap: 16px;
      align-items: stretch;
    }}
    .lead-report {{
      min-height: 458px;
      border-radius: 7px;
      overflow: hidden;
      display: grid;
      grid-template-columns: minmax(0,1fr) minmax(250px,38%);
      align-items: stretch;
      background: #fff;
      border: 1px solid var(--line);
      box-shadow: var(--shadow);
      transition: border-color .18s ease, box-shadow .18s ease;
    }}
    .lead-report:hover {{ border-color: #b9c5d2; box-shadow: 0 14px 32px rgba(31,45,61,.11); }}
    .lead-content {{
      padding: 24px;
      display: flex;
      flex-direction: column;
      min-width: 0;
      border-right: 1px solid var(--line-soft);
    }}
    .tag-row {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 18px; }}
    .tag {{
      display: inline-flex;
      align-items: center;
      min-height: 26px;
      padding: 5px 8px;
      border-radius: 5px;
      color: #334155;
      background: #eef2f7;
      font-size: 12px;
      font-weight: 700;
    }}
    .tag.blue {{ background: #e7efff; color: var(--blue); }}
    .tag.teal {{ background: #dff4f0; color: var(--teal); }}
    .tag.amber {{ background: #ffeadf; color: var(--amber); }}
    .tag.steel {{ background: #e4eef0; color: var(--steel); }}
    .report-title {{ margin: 0; font-size: 27px; line-height: 1.25; letter-spacing: 0; }}
    .report-summary {{ margin: 14px 0 0; color: #475467; font-size: 15px; line-height: 1.7; }}
    .fact-list {{
      display: grid;
      grid-template-columns: repeat(2,minmax(0,1fr));
      gap: 10px;
      margin: 24px 0 20px;
    }}
    .fact {{
      min-height: 88px;
      border: 1px solid var(--line-soft);
      border-radius: 6px;
      padding: 13px 14px;
      background: var(--paper-soft);
    }}
    .fact b {{ display: block; font-size: 20px; color: var(--blue); overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }}
    .fact span {{ display: block; margin-top: 7px; color: var(--muted); font-size: 13px; line-height: 1.35; }}
    .lead-image {{
      align-self: stretch;
      margin: 0;
      border: 0;
      border-radius: 0;
      background: #edf2f7;
      padding: 16px;
      overflow: hidden;
      display: flex;
      align-items: flex-start;
      justify-content: center;
    }}
    .lead-image img {{
      width: 100%;
      height: 100%;
      object-fit: contain;
      object-position: top center;
      display: block;
      background: #fff;
      transition: transform .24s ease;
    }}
    .lead-report:hover .lead-image img {{ transform: scale(1.018); }}
    .side-stack {{ display: grid; gap: 14px; }}
    .compact-report {{
      min-height: 152px;
      border: 1px solid var(--line);
      border-radius: 7px;
      background: #fff;
      overflow: hidden;
      display: grid;
      grid-template-columns: 132px minmax(0,1fr);
      gap: 14px;
      align-items: center;
      padding: 12px;
      transition: border-color .18s ease, box-shadow .18s ease;
    }}
    .side-stack .compact-report:nth-child(1) {{ border-left: 4px solid var(--teal); }}
    .side-stack .compact-report:nth-child(2) {{ border-left: 4px solid var(--amber); }}
    .side-stack .compact-report:nth-child(3) {{ border-left: 4px solid var(--signal); }}
    .compact-report:hover {{ border-color: #b9c5d2; box-shadow: 0 8px 22px rgba(31,45,61,.08); }}
    .compact-media {{
      width: 132px;
      height: 126px;
      border: 1px solid #d7dde8;
      border-radius: 5px;
      background: #dfe7f0;
      overflow: hidden;
    }}
    .compact-media img {{
      width: 100%;
      height: 100%;
      object-fit: cover;
      object-position: top center;
      display: block;
      transform: scale(1.08);
      transform-origin: top center;
    }}
    .compact-body {{ padding: 0 4px 0 0; min-width: 0; }}
    .compact-body h3 {{ margin: 0; font-size: 19px; line-height: 1.35; letter-spacing: 0; }}
    .compact-body p {{
      margin: 10px 0 14px;
      color: var(--muted);
      font-size: 14px;
      line-height: 1.55;
      display: -webkit-box;
      -webkit-line-clamp: 2;
      -webkit-box-orient: vertical;
      overflow: hidden;
    }}
    .text-link {{ color: var(--blue); font-weight: 800; font-size: 14px; }}
    .channel-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit,minmax(240px,1fr));
      gap: 14px;
    }}
    .channel-card {{
      min-height: 318px;
      border: 1px solid var(--line);
      border-radius: 7px;
      background: #fff;
      overflow: hidden;
      display: flex;
      flex-direction: column;
      box-shadow: 0 4px 16px rgba(31,45,61,.05);
      transition: border-color .18s ease, box-shadow .18s ease, transform .18s ease;
    }}
    .channel-card:hover {{ border-color: #b9c5d2; box-shadow: 0 10px 24px rgba(31,45,61,.09); transform: translateY(-1px); }}
    .channel-top {{
      min-height: 104px;
      padding: 18px 20px;
      color: var(--ink);
      background: #fff;
      border-top: 4px solid var(--blue);
      border-bottom: 1px solid var(--line-soft);
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 12px;
    }}
    .channel-top.listed {{ border-top-color: var(--blue); }}
    .channel-top.private {{ border-top-color: var(--teal); }}
    .channel-top.ma {{ border-top-color: var(--amber); }}
    .channel-top.tender {{ border-top-color: var(--signal); }}
    .channel-top small {{ color: var(--subtle); font-weight: 700; }}
    .channel-top h3 {{ margin: 0; font-size: 21px; line-height: 1.24; letter-spacing: 0; }}
    .channel-body {{
      padding: 18px 20px 20px;
      display: flex;
      flex-direction: column;
      gap: 16px;
      flex: 1;
    }}
    .channel-body p {{ margin: 0; color: #475467; font-size: 15px; line-height: 1.65; }}
    .mini-facts {{ display: grid; gap: 8px; margin-top: auto; }}
    .mini-facts div {{
      display: flex;
      justify-content: space-between;
      gap: 14px;
      padding: 9px 0;
      border-top: 1px solid var(--line-soft);
      color: var(--muted);
      font-size: 14px;
    }}
    .mini-facts strong {{ color: var(--ink); text-align: right; }}
    .channel-actions {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 10px;
      margin-top: 2px;
    }}
    .channel-actions .button {{
      min-height: 40px;
      padding: 9px 12px;
      font-size: 13px;
    }}
    .channel-actions .button.subtle {{
      background: var(--paper-soft);
      color: var(--muted);
    }}
    .toolbar {{
      display: grid;
      grid-template-columns: minmax(240px,1fr) auto;
      gap: 14px;
      align-items: center;
      margin-bottom: 16px;
    }}
    .archive-status {{
      margin: -4px 0 14px;
      color: var(--muted);
      font-size: 13px;
      font-variant-numeric: tabular-nums;
    }}
    .search {{
      width: 100%;
      min-height: 44px;
      padding: 11px 14px;
      border: 1px solid var(--line);
      border-radius: 6px;
      background: #fff;
      color: var(--ink);
      font: inherit;
      font-size: 15px;
    }}
    .segmented {{
      display: flex;
      gap: 8px;
      padding: 5px;
      border: 1px solid var(--line);
      border-radius: 7px;
      background: #fff;
      flex-wrap: wrap;
    }}
    .segmented button {{
      min-height: 34px;
      border: 0;
      border-radius: 5px;
      background: transparent;
      color: var(--muted);
      padding: 8px 12px;
      font: inherit;
      font-size: 14px;
      cursor: pointer;
      transition: background-color .18s ease, color .18s ease;
    }}
    .segmented button:hover {{ background: #e7efff; color: var(--blue); }}
    .segmented button.active {{ background: var(--blue); color: #fff; }}
    .archive-list {{ display: grid; gap: 8px; }}
    .archive-row {{
      display: grid;
      grid-template-columns: 148px minmax(0,1fr) 150px;
      gap: 18px;
      align-items: center;
      min-height: 106px;
      padding: 18px;
      border: 1px solid var(--line);
      border-radius: 7px;
      background: #fff;
      transition: border-color .18s ease, box-shadow .18s ease;
    }}
    .archive-row:hover {{ border-color: #b8c8df; box-shadow: 0 7px 18px rgba(31,45,61,.07); }}
    .date-block {{ color: var(--muted); font-size: 13px; line-height: 1.35; }}
    .date-block strong {{ display: block; margin-bottom: 3px; color: var(--blue); font-size: 22px; line-height: 1; font-variant-numeric: tabular-nums; }}
    .archive-main h3 {{ margin: 0; font-size: 20px; line-height: 1.35; letter-spacing: 0; }}
    .archive-main p {{ margin: 7px 0 0; color: var(--muted); font-size: 14px; line-height: 1.55; }}
    .archive-actions {{ display: grid; gap: 8px; }}
    .archive-actions .button {{ min-height: 38px; padding: 9px 12px; font-size: 13px; }}
    .fixed-link {{ background: #17212b; color: #fff; border-top: 4px solid var(--teal); }}
    .fixed-link .wrap {{
      display: grid;
      grid-template-columns: minmax(0,1fr) minmax(320px,.75fr);
      gap: 34px;
      align-items: center;
      padding: 42px 0;
    }}
    .fixed-link h2 {{ color: #fff; }}
    .fixed-link p {{ margin: 10px 0 0; color: #c5d2e2; font-size: 15px; line-height: 1.7; }}
    .contact-list {{ display: grid; gap: 10px; }}
    .contact-item {{
      display: grid;
      grid-template-columns: 72px minmax(0,1fr);
      gap: 12px;
      align-items: center;
      padding: 12px;
      border: 1px solid rgba(255,255,255,.14);
      border-radius: 6px;
      background: rgba(255,255,255,.06);
    }}
    .contact-item span {{ color: #9eb0c4; font-size: 13px; font-weight: 700; }}
    .contact-item strong, .contact-item a {{ color: #fff; font-size: 15px; font-weight: 800; overflow-wrap: anywhere; }}
    .empty-state {{
      display: none;
      padding: 28px;
      border: 1px dashed var(--line);
      border-radius: 7px;
      color: var(--muted);
      background: #fff;
      text-align: center;
    }}
    .site-footer {{ padding: 24px 0 34px; color: var(--subtle); font-size: 13px; line-height: 1.55; }}
    @media (prefers-reduced-motion: reduce) {{
      *, *::before, *::after {{
        scroll-behavior: auto !important;
        transition-duration: .01ms !important;
        animation-duration: .01ms !important;
        animation-iteration-count: 1 !important;
      }}
    }}
    @media (max-width: 980px) {{
      .hero-inner, .featured-grid, .fixed-link .wrap {{ grid-template-columns: 1fr; }}
      .lead-report {{ grid-template-columns: 1fr; }}
      .lead-image {{ height: 230px; margin: 0; border: 0; border-radius: 0; order: -1; }}
      .lead-content {{ border-right: 0; border-top: 1px solid var(--line-soft); }}
      .channel-grid {{ grid-template-columns: 1fr; }}
    }}
    @media (max-width: 720px) {{
      .nav {{ width: min(100% - 28px, 1180px); min-height: 58px; }}
      .nav-links {{ display: none; }}
      .hero-inner, .wrap {{ width: min(100% - 28px, 1180px); }}
      .hero-inner {{ min-height: 0; padding: 26px 0; gap: 24px; }}
      h1 {{ font-size: 34px; line-height: 1.12; }}
      .hero-copy {{ font-size: 16px; line-height: 1.65; max-width: calc(100vw - 28px); word-break: break-word; }}
      .metric-grid {{ grid-template-columns: repeat(2,minmax(0,1fr)); }}
      .fact-list {{ grid-template-columns: 1fr; }}
      .metric {{ min-height: 88px; padding: 13px; }}
      .band {{ padding: 34px 0; }}
      .hero-panel {{ display: grid; }}
      .section-head {{ display: block; }}
      .lead-content, .channel-body, .channel-top {{ padding: 20px; }}
      .report-title {{ font-size: 25px; }}
      .compact-report {{ grid-template-columns: 94px minmax(0,1fr); min-height: 180px; }}
      .compact-media {{ width: 94px; height: 142px; }}
      .toolbar {{ grid-template-columns: 1fr; }}
      .archive-row {{ grid-template-columns: 1fr; gap: 12px; }}
      .archive-actions {{ grid-template-columns: 1fr 1fr; }}
      .fixed-link .wrap {{ padding: 34px 0; }}
    }}
    @media (max-width: 420px) {{
      .archive-actions {{ grid-template-columns: 1fr; }}
      .compact-report {{ grid-template-columns: 1fr; }}
      .compact-media {{ width: 100%; height: 150px; }}
    }}
  </style>
</head>
<body>
  <a class="skip-link" href="#main">跳到主要内容</a>
  <div class="top-strip">
    <nav class="nav" aria-label="日报库导航">
      <a class="brand" href="#"><strong>{h(site['title'])}</strong></a>
      <div class="nav-links">
        <a href="#latest">最新日报</a>
        <a href="#channels">日报频道</a>
        <a href="#archive">历史归档</a>
        <a href="#contact">联系我们</a>
      </div>
    </nav>
  </div>

  <header class="hero">
    <div class="hero-inner">
      <div>
        <div class="issue-line"><span>Fujian Capital Market Daily</span></div>
        <span class="eyebrow">{h(latest_date)} 更新</span>
        <h1>{h(site['hero_title'])}</h1>
        <p class="hero-copy">{h(site['hero_copy'])}</p>
        <div class="hero-actions">
          <a class="button primary" href="#latest">查看最新日报</a>
          <a class="button ghost" href="#archive">浏览历史归档</a>
        </div>
      </div>
      <div class="hero-panel" aria-label="日报库概览">
        <div class="hero-monogram" aria-hidden="true">
          <strong>FJ</strong>
          <span>CAPITAL<br>MARKET<br>DAILY</span>
        </div>
        <div class="metric-grid">
          <div class="metric"><b>{len(channels)}</b><span>个日报频道已纳入入口页</span></div>
          <div class="metric"><b>{report_count}</b><span>份现有日报/看板可直接打开</span></div>
          <div class="metric"><b>{shape_count}</b><span>种内容形态：网页正文、Markdown 与图片看板</span></div>
          <div class="metric"><b>1</b><span>个固定入口，适合微信和移动端传播</span></div>
        </div>
      </div>
    </div>
  </header>

  <main id="main">
    <section id="latest" class="band">
      <div class="wrap">
        <div class="section-head"><div><span class="section-kicker">01 / LATEST</span><h2>最新日报</h2></div></div>
        <div class="featured-grid">
          {latest_card(lead, cmap[lead['channel']], large=True)}
          <div class="side-stack">{latest_side}</div>
        </div>
      </div>
    </section>

    <section id="channels" class="band">
      <div class="wrap">
        <div class="section-head">
          <div>
            <span class="section-kicker">02 / CHANNELS</span>
            <h2>日报频道</h2>
            <p>四个频道独立更新，入口页负责聚合、导读和历史检索，方便按主题快速查看。</p>
          </div>
        </div>
        <div class="channel-grid">{channel_cards}</div>
      </div>
    </section>

    <section id="archive" class="band">
      <div class="wrap">
        <div class="section-head">
          <div>
            <span class="section-kicker">03 / ARCHIVE</span>
            <h2>历史归档</h2>
            <p>按频道筛选或输入关键词即可回看日报，后续可继续扩展全文检索和订阅提醒。</p>
          </div>
        </div>
        <div class="toolbar">
          <input class="search" type="search" id="searchInput" name="archive-search" autocomplete="off" placeholder="搜索标题、频道或关键词…" aria-label="搜索历史日报">
          <div class="segmented" aria-label="频道筛选">
            <button class="active" type="button" data-filter="all" aria-pressed="true">全部</button>
            {filter_buttons}
          </div>
        </div>
        <div class="archive-status" id="archiveStatus" aria-live="polite"></div>
        <div class="archive-list" id="archiveList">{archive_rows}</div>
        <div class="empty-state" id="emptyState" role="status" aria-live="polite">没有匹配的日报，请更换频道或关键词。</div>
      </div>
    </section>

    <section id="contact" class="fixed-link">
      <div class="wrap">
        <div>
          <h2>固定入口</h2>
          <p>后续只需要更新日报产物和归档数据，入口地址保持不变，适合放入收藏、工作群和日报推送模板。</p>
        </div>
        <div class="contact-list">
          <div class="contact-item"><span>联系人</span><strong>{h(site['contact_name'])}</strong></div>
          <div class="contact-item"><span>邮箱</span><a href="mailto:{h(site['contact_email'])}">{h(site['contact_email'])}</a></div>
        </div>
      </div>
    </section>
  </main>

  <footer class="site-footer">
    <div class="wrap">{h(site['disclaimer'])}</div>
  </footer>

  <script>
    const filterButtons = Array.from(document.querySelectorAll("[data-filter]"));
    const searchInput = document.querySelector("#searchInput");
    const rows = Array.from(document.querySelectorAll(".archive-row"));
    const emptyState = document.querySelector("#emptyState");
    const archiveStatus = document.querySelector("#archiveStatus");
    const initialParams = new URLSearchParams(window.location.search);
    const requestedFilter = initialParams.get("channel");
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    let activeFilter = filterButtons.some((button) => button.dataset.filter === requestedFilter) ? requestedFilter : "all";
    searchInput.value = initialParams.get("q") || "";

    function syncArchiveState() {{
      const params = new URLSearchParams(window.location.search);
      if (activeFilter === "all") params.delete("channel");
      else params.set("channel", activeFilter);
      const keyword = searchInput.value.trim();
      if (keyword) params.set("q", keyword);
      else params.delete("q");
      const query = params.toString();
      history.replaceState(null, "", `${{window.location.pathname}}${{query ? `?${{query}}` : ""}}${{window.location.hash}}`);
    }}

    function updateArchive(syncUrl = false) {{
      const keyword = searchInput.value.trim().toLowerCase();
      let visibleCount = 0;
      rows.forEach((row) => {{
        const typeMatch = activeFilter === "all" || row.dataset.type === activeFilter;
        const textMatch = !keyword || row.dataset.search.toLowerCase().includes(keyword);
        const isVisible = typeMatch && textMatch;
        row.style.display = isVisible ? "grid" : "none";
        if (isVisible) visibleCount += 1;
      }});
      emptyState.style.display = visibleCount ? "none" : "block";
      archiveStatus.textContent = `当前显示 ${{visibleCount}} 份日报`;
      if (syncUrl) syncArchiveState();
    }}

    filterButtons.forEach((button) => {{
      const isActive = button.dataset.filter === activeFilter;
      button.classList.toggle("active", isActive);
      button.setAttribute("aria-pressed", String(isActive));
    }});
    updateArchive();

    filterButtons.forEach((button) => {{
      button.addEventListener("click", () => {{
        activeFilter = button.dataset.filter;
        filterButtons.forEach((item) => {{
          const isActive = item === button;
          item.classList.toggle("active", isActive);
          item.setAttribute("aria-pressed", String(isActive));
        }});
        updateArchive(true);
      }});
    }});
    searchInput.addEventListener("input", () => updateArchive(true));

    document.querySelectorAll("[data-channel-filter]").forEach((link) => {{
      link.addEventListener("click", (event) => {{
        event.preventDefault();
        activeFilter = link.dataset.channelFilter;
        filterButtons.forEach((item) => {{
          const isActive = item.dataset.filter === activeFilter;
          item.classList.toggle("active", isActive);
          item.setAttribute("aria-pressed", String(isActive));
        }});
        searchInput.value = "";
        updateArchive(true);
        document.querySelector("#archive").scrollIntoView({{ behavior: reducedMotion.matches ? "auto" : "smooth", block: "start" }});
      }});
    }});

    document.addEventListener("click", (event) => {{
      const button = event.target.closest("[data-share-url]");
      if (!button) return;
      const shareUrl = new URL(button.dataset.shareUrl, window.location.href).toString();
      navigator.clipboard?.writeText(shareUrl);
      button.textContent = "已复制";
      setTimeout(() => {{ button.textContent = "复制分享链接"; }}, 1200);
    }});
  </script>
</body>
</html>
"""


def find_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/Library/Fonts/Arial Unicode.ttf",
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def wrap_text(text: str, width: int, font: ImageFont.ImageFont) -> list[str]:
    lines: list[str] = []
    for paragraph in text.split("\n"):
        current = ""
        for char in paragraph:
            test = current + char
            if font.getlength(test) <= width:
                current = test
            else:
                if current:
                    lines.append(current)
                current = char
        if current:
            lines.append(current)
    return lines


def draw_text_block(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, font: ImageFont.ImageFont, fill: str, max_width: int, line_gap: int) -> int:
    x, y = xy
    for line in wrap_text(text, max_width, font):
        draw.text((x, y), line, font=font, fill=fill)
        y += font.size + line_gap
    return y


def draw_text_block_limited(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    font: ImageFont.ImageFont,
    fill: str,
    max_width: int,
    line_gap: int,
    max_y: int,
) -> tuple[int, bool]:
    x, y = xy
    lines = wrap_text(text, max_width, font)
    line_height = font.size + line_gap
    max_lines = max(0, (max_y - y) // line_height)
    visible_lines = lines[:max_lines]
    truncated = len(visible_lines) < len(lines)
    if truncated and visible_lines:
        last_line = visible_lines[-1].rstrip("。；，、 ") + "…"
        while last_line and font.getlength(last_line) > max_width:
            last_line = last_line[:-2].rstrip() + "…"
        visible_lines[-1] = last_line
    for line in visible_lines:
        draw.text((x, y), line, font=font, fill=fill)
        y += line_height
    return y, truncated


def draw_report_image(path: Path, report: dict, channel: dict, site: dict, preview: bool = False) -> None:
    width, height = PREVIEW_IMAGE_SIZE if preview else FULL_IMAGE_SIZE
    scale = width / FULL_IMAGE_SIZE[0]
    tone = TONE[channel["tone"]]
    img = Image.new("RGB", (width, height), "#ffffff")
    draw = ImageDraw.Draw(img)

    title_font = find_font(int(56 * scale))
    subtitle_font = find_font(int(24 * scale))
    label_font = find_font(int(19 * scale))
    small_font = find_font(int(16 * scale))
    body_font = find_font(int(22 * scale))
    metric_font = find_font(int(34 * scale))

    pad = int(54 * scale)
    top_h = int(250 * scale)
    draw.rectangle((0, 0, width, top_h), fill=tone["main"])
    draw_text_block(draw, (pad, int(40 * scale)), report["title"], title_font, "#ffffff", width - pad * 2, int(6 * scale))
    draw_text_block(draw, (pad, int(125 * scale)), report["summary"], subtitle_font, "#d8e3f3", width - pad * 2, int(6 * scale))
    draw.text((pad, top_h - int(44 * scale)), f"{fmt_date_cn(report['date'])} · {channel['label']}", font=label_font, fill="#ffffff")

    y = top_h + int(28 * scale)
    metric_w = (width - pad * 2 - int(24 * scale)) // 2
    metric_h = int(112 * scale)
    for idx, metric in enumerate(report["metrics"]):
        col = idx % 2
        row = idx // 2
        x = pad + col * (metric_w + int(24 * scale))
        yy = y + row * (metric_h + int(18 * scale))
        draw.rounded_rectangle((x, yy, x + metric_w, yy + metric_h), radius=int(8 * scale), fill=tone["soft"], outline="#d8dee8")
        draw.text((x + int(18 * scale), yy + int(18 * scale)), str(metric["value"]), font=metric_font, fill=tone["main"])
        draw_text_block(draw, (x + int(18 * scale), yy + int(62 * scale)), metric["label"], small_font, "#667085", metric_w - int(36 * scale), int(3 * scale))
    y += 2 * (metric_h + int(18 * scale)) + int(12 * scale)

    for section in report["sections"]:
        if y > height - int(210 * scale):
            break
        draw.rounded_rectangle((pad, y, width - pad, y + int(52 * scale)), radius=int(8 * scale), fill=tone["main"])
        draw.text((pad + int(18 * scale), y + int(12 * scale)), section["heading"], font=label_font, fill="#ffffff")
        y += int(76 * scale)
        for item in section["items"]:
            if y > height - int(120 * scale):
                break
            draw.ellipse((pad, y + int(10 * scale), pad + int(8 * scale), y + int(18 * scale)), fill=tone["main"])
            y, truncated = draw_text_block_limited(
                draw,
                (pad + int(22 * scale), y),
                item,
                body_font,
                "#344054",
                width - pad * 2 - int(22 * scale),
                int(8 * scale),
                height - int(96 * scale),
            )
            y += int(10 * scale)
            if truncated:
                break
        y += int(12 * scale)

    footer_y = height - int(80 * scale)
    draw.line((pad, footer_y, width - pad, footer_y), fill="#d8dee8", width=max(1, int(2 * scale)))
    draw.text((pad, footer_y + int(22 * scale)), site["disclaimer"], font=small_font, fill="#667085")
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)


def generate() -> None:
    data = load_data()
    site = data["site"]
    cmap = channel_map(data)

    write_text(PUBLIC_ROOT / "index.html", index_html(data))

    for report in data["reports"]:
        channel = cmap[report["channel"]]
        markdown = markdown_for_report(report, channel, site)
        if output := report_output(report, "markdown"):
            write_text(PUBLIC_ROOT / output, markdown)
        if output := report_output(report, "html"):
            write_text(PUBLIC_ROOT / output, report_html(report, channel, site))
        if output := report_output(report, "png"):
            draw_report_image(PUBLIC_ROOT / output, report, channel, site, preview=False)
        draw_report_image(PUBLIC_ROOT / "assets" / "previews" / f"{report['id']}.png", report, channel, site, preview=True)

    print(f"Generated {len(data['reports'])} reports into {PUBLIC_ROOT}")


if __name__ == "__main__":
    generate()
