"""
VIC Skill 数据库只读查询工具。

提供 CLI 接口查询 vic_ideas 表，严格 SELECT-only，不做任何写操作。

Usage:
    python query_db.py keywords
    python query_db.py ideas [--keyword KW] [--symbol SYM] [--company NAME]
                             [--direction long|short] [--author AUTHOR]
                             [--search KEYWORD] [--since YYYY-MM-DD] [--until YYYY-MM-DD]
                             [--limit N] [--offset N] [--id ID] [--full]
    python query_db.py stats [--keyword KW]
"""

import os
import json
import argparse

import psycopg2
import psycopg2.extras
from dotenv import load_dotenv


load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))


def get_db_connection():
    """使用 .env 中的只读用户创建数据库连接。"""
    conn = psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        user=os.getenv("POSTGRES_READONLY_USER", "hub_readonly"),
        password=os.getenv("POSTGRES_READONLY_PASSWORD", "hub_password"),
        dbname=os.getenv("POSTGRES_DB", "financial_hub"),
    )
    conn.set_session(readonly=True, autocommit=True)
    return conn


# ---------------------------------------------------------------------------
# Output formatting — stable structure for AI Agent consumption
# ---------------------------------------------------------------------------

ITEM_SEPARATOR = "\n" + "=" * 60 + "\n"


def format_keyword(row: dict) -> str:
    """格式化单条关键词聚合记录。"""
    lines = [
        f"关键词: {row.get('keyword') or '(未知)'}",
        f"文章数量: {row.get('cnt', 0)}",
        f"最早发布: {row.get('earliest') or 'N/A'}",
        f"最新发布: {row.get('latest') or 'N/A'}",
    ]
    return "\n".join(lines)


def format_idea(row: dict, full: bool = False) -> str:
    """格式化单条 idea 记录。"""
    lines = [
        f"ID: {row.get('id')}",
        f"标题: {row.get('title') or '(无标题)'}",
        f"来源: vic",
        f"公司: {row.get('company') or ''}",
        f"股票代码: {row.get('symbol') or ''}",
        f"方向: {row.get('direction') or ''}",
        f"作者: {row.get('author') or ''}",
        f"发布日期: {row.get('published_date') or ''}",
        f"搜索关键词: {row.get('keyword') or ''}",
        f"原始链接: {row.get('url') or ''}",
        f"状态: {row.get('status') or ''}",
    ]

    tags = row.get("tags") or []
    if isinstance(tags, str):
        try:
            tags = json.loads(tags)
        except json.JSONDecodeError:
            tags = []
    if tags:
        lines.append(f"标签: {', '.join(tags)}")

    local_path = row.get("local_path")
    if local_path:
        lines.append(f"本地文件: {local_path}")

    description = row.get("description") or ""
    if full:
        lines.append("")
        lines.append("--- 正文 ---")
        lines.append(description if description else "(无正文)")
    else:
        preview = description[:200].replace("\n", " ") if description else "(无正文)"
        if len(description) > 200:
            preview += "..."
        lines.append(f"正文预览: {preview}")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Query functions
# ---------------------------------------------------------------------------

def cmd_keywords(conn, args):
    """列出所有已爬取的搜索关键词及文章统计。"""
    with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(
            """
            SELECT keyword,
                   COUNT(*) AS cnt,
                   MIN(published_date) AS earliest,
                   MAX(published_date) AS latest
            FROM vic_ideas
            GROUP BY keyword
            ORDER BY cnt DESC
            """
        )
        rows = cur.fetchall()

    if not rows:
        print("没有找到任何关键词记录。")
        return

    print(f"共 {len(rows)} 个关键词:\n")
    print(ITEM_SEPARATOR.join(format_keyword(r) for r in rows))


def cmd_ideas(conn, args):
    """按条件查询 ideas。"""
    conditions = []
    params = []

    if args.id:
        conditions.append("id = %s")
        params.append(args.id)

    if args.keyword:
        conditions.append("keyword ILIKE %s")
        params.append(f"%{args.keyword}%")

    if args.symbol:
        conditions.append("symbol ILIKE %s")
        params.append(f"%{args.symbol}%")

    if args.company:
        conditions.append("company ILIKE %s")
        params.append(f"%{args.company}%")

    if args.direction:
        conditions.append("direction ILIKE %s")
        params.append(f"%{args.direction}%")

    if args.author:
        conditions.append("author ILIKE %s")
        params.append(f"%{args.author}%")

    if args.search:
        conditions.append("(title ILIKE %s OR description ILIKE %s)")
        pattern = f"%{args.search}%"
        params.extend([pattern, pattern])

    if args.since:
        conditions.append("published_date >= %s")
        params.append(args.since)

    if args.until:
        conditions.append("published_date <= %s")
        params.append(args.until)

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    limit = min(args.limit, 500)
    offset = args.offset

    sql = f"""
        SELECT *
        FROM vic_ideas
        {where}
        ORDER BY published_date DESC NULLS LAST, id DESC
        LIMIT %s OFFSET %s
    """
    query_params = params + [limit, offset]

    with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(sql, query_params)
        rows = cur.fetchall()

    if not rows:
        print("没有找到匹配的文章。")
        return

    count_sql = f"SELECT COUNT(*) FROM vic_ideas {where}"
    with conn.cursor() as cur:
        cur.execute(count_sql, params)
        total = cur.fetchone()[0]

    print(f"查询结果: {len(rows)} 条 (共 {total} 条匹配, "
          f"offset={offset}, limit={limit})\n")
    print(ITEM_SEPARATOR.join(format_idea(r, full=args.full) for r in rows))


def cmd_stats(conn, args):
    """查看统计概览。"""
    kw_filter = ""
    params = []
    if args.keyword:
        kw_filter = "WHERE keyword = %s"
        params = [args.keyword]

    with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(
            f"SELECT COUNT(DISTINCT keyword) AS cnt FROM vic_ideas {kw_filter}",
            params,
        )
        keyword_count = cur.fetchone()["cnt"]

        cur.execute(
            f"SELECT COUNT(*) AS cnt FROM vic_ideas {kw_filter}",
            params,
        )
        total = cur.fetchone()["cnt"]

        cur.execute(
            f"""
            SELECT direction, COUNT(*) AS cnt
            FROM vic_ideas
            {kw_filter}
            GROUP BY direction
            ORDER BY cnt DESC
            """,
            params,
        )
        direction_rows = cur.fetchall()

        cur.execute(
            f"""
            SELECT symbol, COUNT(*) AS cnt
            FROM vic_ideas
            {kw_filter}
            WHERE symbol != ''
            GROUP BY symbol
            ORDER BY cnt DESC
            LIMIT 10
            """,
            params,
        )
        top_symbols = cur.fetchall()

    header = "VIC 统计概览"
    if args.keyword:
        header += f" (关键词: {args.keyword})"

    lines = [
        header,
        f"关键词总数: {keyword_count}",
        f"文章总数: {total}",
        "",
        "按方向统计:",
    ]
    for r in direction_rows:
        lines.append(f"  {r['direction'] or '(未知)'}: {r['cnt']} 篇")

    if top_symbols:
        lines.append("")
        lines.append("Top 10 股票代码:")
        for r in top_symbols:
            lines.append(f"  {r['symbol']}: {r['cnt']} 篇")

    print("\n".join(lines))


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="VIC 数据库只读查询工具",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # --- keywords ---
    subparsers.add_parser("keywords", help="列出所有已爬取的搜索关键词")

    # --- ideas ---
    p_ideas = subparsers.add_parser("ideas", help="查询文章记录")
    p_ideas.add_argument("--id", type=int, default=None, help="按数据库 ID 精确查询单条")
    p_ideas.add_argument("--keyword", type=str, default=None, help="按搜索关键词过滤")
    p_ideas.add_argument("--symbol", type=str, default=None, help="按股票代码过滤（模糊）")
    p_ideas.add_argument("--company", type=str, default=None, help="按公司名称过滤（模糊）")
    p_ideas.add_argument("--direction", type=str, default=None,
                         help="按方向过滤（long / short）")
    p_ideas.add_argument("--author", type=str, default=None, help="按作者过滤（模糊）")
    p_ideas.add_argument("--search", type=str, default=None,
                         help="按关键词搜索标题和正文（模糊）")
    p_ideas.add_argument("--since", type=str, default=None,
                         help="起始日期（含），格式 YYYY-MM-DD 或 MM/DD/YYYY")
    p_ideas.add_argument("--until", type=str, default=None,
                         help="截止日期（含），格式 YYYY-MM-DD 或 MM/DD/YYYY")
    p_ideas.add_argument("--limit", type=int, default=20,
                         help="返回条数上限（默认 20，最大 500）")
    p_ideas.add_argument("--offset", type=int, default=0, help="跳过前 N 条（分页用）")
    p_ideas.add_argument("--full", action="store_true",
                         help="显示完整正文（默认只显示预览）")

    # --- stats ---
    p_stats = subparsers.add_parser("stats", help="查看统计信息")
    p_stats.add_argument("--keyword", type=str, default=None, help="按关键词过滤统计")

    args = parser.parse_args()

    conn = get_db_connection()
    try:
        if args.command == "keywords":
            cmd_keywords(conn, args)
        elif args.command == "ideas":
            cmd_ideas(conn, args)
        elif args.command == "stats":
            cmd_stats(conn, args)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
