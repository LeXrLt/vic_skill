---
name: vic-query
description: Query Value Investors Club (VIC) investment ideas stored in the local PostgreSQL database using natural language. Search ideas by keyword, symbol, company, direction, author, or date range; list keywords; and view statistics. Read-only — no data modification.
metadata:
  openclaw:
    emoji: "📈"
    requires:
      bins:
        - python3
---

# VIC Database Query Skill

This skill answers natural-language questions about Value Investors Club investment ideas that have been previously crawled and stored in a PostgreSQL database (`vic_ideas` table).

**This skill is strictly read-only. It never inserts, updates, or deletes any data.**

## When to use

Use this skill when the user wants to:
- Read or search VIC investment ideas from the database
- List search keywords that have been crawled
- Find ideas by company name, stock symbol, direction (long/short), author, or keyword
- Search idea content (title or description) by free text
- View the full description of a specific idea
- Get statistics on crawled VIC content

Do **NOT** use this skill when the user wants to crawl/download new content from VIC (that is the crawler workflow in `main.py`).

If the database is not yet set up (no `.venv/` or `.env`, or connection errors), run the **`vic-setup`** skill (`SKILL_SETUP.md`) first.

## How to use

Translate the user's natural-language request into one of the commands below.
All commands share the same base invocation:

```bash
{baseDir}/.venv/bin/python {baseDir}/query_db.py <command> [options]
```

### 1. List keywords

```bash
{baseDir}/.venv/bin/python {baseDir}/query_db.py keywords
```

Returns all crawled search keywords with idea counts and date ranges.

### 2. Query ideas

```bash
{baseDir}/.venv/bin/python {baseDir}/query_db.py ideas [options]
```

Options:
- `--keyword KW` — Filter by search keyword (fuzzy)
- `--symbol SYM` — Filter by stock symbol (fuzzy, e.g. `GOOG`)
- `--company NAME` — Filter by company name (fuzzy, case-insensitive)
- `--direction long|short` — Filter by investment direction
- `--author AUTHOR` — Filter by author username (fuzzy)
- `--search TEXT` — Free-text search in title and description (case-insensitive)
- `--since YYYY-MM-DD` — Start date (inclusive)
- `--until YYYY-MM-DD` — End date (inclusive)
- `--limit N` — Max results (default: 20, max: 500)
- `--offset N` — Skip first N results (for pagination)
- `--id ID` — Fetch a single idea by its database ID
- `--full` — Show complete description instead of preview

### 3. View statistics

```bash
{baseDir}/.venv/bin/python {baseDir}/query_db.py stats [--keyword KW]
```

Returns total idea count, direction breakdown, and top 10 symbols.

## Output format

Each idea is output in a stable structured format:

```
ID: <id>
标题: <title>
来源: vic
公司: <company>
股票代码: <symbol>
方向: <Long|Short>
作者: <author>
发布日期: <date>
搜索关键词: <keyword>
原始链接: <url>
状态: <status>
标签: <tags>             (if present)
本地文件: <path>         (if present)
正文预览: <first 200 chars>   (default)
--- 正文 ---             (with --full flag)
<full description>
```

Items are separated by `============` lines.

## Examples

User says: "VIC 数据库里爬了哪些关键词"
→ Run: `{baseDir}/.venv/bin/python {baseDir}/query_db.py keywords`

User says: "搜索VIC里关于 Google 的文章"
→ Run: `{baseDir}/.venv/bin/python {baseDir}/query_db.py ideas --search Google`

User says: "查一下 TSLA 的 VIC 分析文章"
→ Run: `{baseDir}/.venv/bin/python {baseDir}/query_db.py ideas --symbol TSLA`

User says: "找找 Apple 公司的 VIC 做多分析"
→ Run: `{baseDir}/.venv/bin/python {baseDir}/query_db.py ideas --company Apple --direction long`

User says: "查看ID为42的文章全文"
→ Run: `{baseDir}/.venv/bin/python {baseDir}/query_db.py ideas --id 42 --full`

User says: "2024年的 VIC 做空文章有哪些"
→ Run: `{baseDir}/.venv/bin/python {baseDir}/query_db.py ideas --direction short --since 2024-01-01 --until 2024-12-31`

User says: "VIC 数据库里有多少文章"
→ Run: `{baseDir}/.venv/bin/python {baseDir}/query_db.py stats`

User says: "看看 keyword=berkshire 的统计"
→ Run: `{baseDir}/.venv/bin/python {baseDir}/query_db.py stats --keyword berkshire`

## Setup

This skill shares the virtual environment with the VIC crawler.
If the environment is missing, run the `vic-setup` skill (`SKILL_SETUP.md`).
Database connection is configured via `{baseDir}/.env` (read-only user).
