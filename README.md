# 福建资本市场日报库

这是一个对齐 `shaanxi-capital-market-daily` 形态的福建版静态日报库。当前版本已经能生成：

- `v1/index.html` 聚合入口页
- 四个频道的示例 Markdown 日报
- 四个频道的示例 HTML 日报页，其中收并购频道为年度案例网页表格
- 三张业务 PNG 看板和四张入口页预览图

## 一键生成

使用带有 Pillow、pandas、pdf 工具的 Codex bundled Python：

```bash
/Users/houmw/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 scripts/run_daily.py --date 2026-06-17
```

这条命令会执行：

1. 逐家公司调用巨潮资讯公告接口。
2. 单独抓取年初以来巨潮公告快照，生成收并购年度案例底稿。
3. 调用中基协私募基金管理人分类查询公示，抓取福建注册地私募管理人。
4. 从中基协管理人快照生成福建证券私募动态 JSON，包括证券私募基数、年内新增、提示状态和产品数量靠前管理人。
5. 从巨潮福建公告中按关键词筛出收并购线索和金融项目机会线索，并生成收并购年度 HTML 案例表。
6. 下载上市公司公告 PDF，抽取文本，生成 `curated/listed-official-日期.json` 和 VR 精读工作台 CSV。
7. 更新 `data/site.json`。
8. 生成入口页、日报 HTML、Markdown、非收并购 PNG 看板和预览图。
9. 校验入口页全部本地链接。

只重新生成页面、不重新抓巨潮：

```bash
/Users/houmw/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 scripts/run_daily.py --date 2026-06-17 --skip-fetch
```

只重新生成页面、跳过 PDF 下载/抽取：

```bash
/Users/houmw/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 scripts/run_daily.py --date 2026-06-17 --skip-fetch --skip-pdf
```

需要刷新福建上市公司池时：

```bash
/Users/houmw/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 scripts/run_daily.py --date 2026-06-17 --refresh-company-pool
```

## 第一阶段数据接入顺序

1. 上市公司频道已经接入 CNINFO 公告检索、PDF 下载、PDF 文本抽取、正式精读 JSON 和 VR 精读工作台 CSV。
2. 证券私募频道已经接入中基协福建注册地管理人公示，并生成福建证券私募年内新增、提示状态和产品数量动态。
3. 收并购频道当前从 CNINFO 福建上市公司年初以来公告标题按关键词筛选，输出年度案例 HTML 表格、复核口径和后续跟踪，不再以 PNG 图片作为主看板。
4. 金融项目频道当前从 CNINFO 福建上市公司公告标题按承销、债券、融资券、中标、招标、采购等关键词筛选，并区分候选线索和可投项目。
5. 后续如要完全等同陕西金融招投标频道，需要补福建政府采购网/公共资源交易平台的稳定项目检索接口。

## 公司池口径

`data/fujian_listed_companies.json` 当前由公开上市公司表按“注册地包含福建”筛选，并用巨潮股票基础数据补 `orgId`。这个口径适合先跑通系统，但正式对外使用前建议替换成福建证监局或内部确认的辖区上市公司名单，以剔除历史、退市或迁址公司。

## 发布

当前是纯静态站点，直接打开 `v1/index.html` 即可预览。要公开访问时，把仓库推送到 GitHub 并启用 GitHub Pages，发布目录选择仓库根目录或 `v1` 所在分支即可。
