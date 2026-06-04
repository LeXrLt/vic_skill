"""VIC Skill 数据库操作模块（读写）"""

import json
import os

import psycopg2


SCHEMA_FILE = os.path.join(os.path.dirname(__file__), "schema.sql")


def ensure_tables(conn):
    """检测并创建数据表（基于 schema.sql）。"""
    with open(SCHEMA_FILE, "r", encoding="utf-8") as f:
        schema_sql = f.read()
    with conn.cursor() as cur:
        cur.execute(schema_sql)
    conn.commit()
    print("[DB] 数据表检查/创建完成")


def get_existing_article_ids(conn, keyword: str = None) -> set:
    """查询已存在的 article_id 集合，用于去重。可按 keyword 过滤。"""
    with conn.cursor() as cur:
        if keyword:
            cur.execute(
                "SELECT article_id FROM vic_ideas WHERE keyword = %s",
                (keyword,),
            )
        else:
            cur.execute("SELECT article_id FROM vic_ideas")
        return {row[0] for row in cur.fetchall()}


def insert_idea(
    conn,
    article_id: str,
    keyword: str,
    idea: dict,
    detail: dict,
    local_path: str = None,
    status: str = "ready",
) -> bool:
    """
    插入一条 idea 记录。如果 article_id 已存在则更新 local_path/status，
    返回 True 表示新插入，False 表示已存在（跳过）。
    """
    if not article_id:
        return False

    tags = detail.get("tags", [])
    financials = detail.get("financials", {})
    related_ideas = detail.get("related_ideas", [])

    raw_data = {
        "idea": idea,
        "detail": {k: v for k, v in detail.items() if k not in ("financials", "related_ideas", "tags")},
    }

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO vic_ideas
                (article_id, keyword, company, symbol, direction, author,
                 published_date, tags, url, link, title, description,
                 financials, related_ideas, local_path, status, raw_data)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s,
                    %s::jsonb, %s::jsonb, %s, %s, %s::jsonb)
            ON CONFLICT (article_id) DO UPDATE SET
                local_path  = EXCLUDED.local_path,
                status      = EXCLUDED.status,
                updated_at  = NOW()
            RETURNING id, (xmax = 0) AS inserted
            """,
            (
                article_id,
                keyword,
                idea.get("company", ""),
                idea.get("symbol", ""),
                idea.get("direction", ""),
                idea.get("author", ""),
                idea.get("date", ""),
                json.dumps(tags, ensure_ascii=False),
                detail.get("url", ""),
                idea.get("link", ""),
                detail.get("title", idea.get("company", "")),
                detail.get("description", ""),
                json.dumps(financials, ensure_ascii=False),
                json.dumps(related_ideas, ensure_ascii=False),
                local_path,
                status,
                json.dumps(raw_data, ensure_ascii=False, default=str),
            ),
        )
        row = cur.fetchone()
    conn.commit()
    if row is None:
        return False
    return bool(row[1])  # inserted = True if xmax == 0 (new row)


def update_idea_status(conn, article_id: str, status: str, local_path: str = None):
    """更新 idea 的状态和本地路径。"""
    if local_path is not None:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE vic_ideas
                SET status = %s, local_path = %s, updated_at = NOW()
                WHERE article_id = %s
                """,
                (status, local_path, article_id),
            )
    else:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE vic_ideas
                SET status = %s, updated_at = NOW()
                WHERE article_id = %s
                """,
                (status, article_id),
            )
    conn.commit()
