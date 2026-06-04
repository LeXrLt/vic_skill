"""
Value Investors Club Crawler — 主入口
- 从 PostgreSQL 获取爬取目标（crawl_targets 表，source_type='vic'）
- 搜索并下载文章详情，写入 vic_ideas 表
- 支持 -f 指定文件保存根路径（保存 Markdown 文件）
- 通过 financial_hub_postgres 上报爬取生命周期
"""

import argparse
import json
import os
import re
import sys
import time
from http.cookiejar import MozillaCookieJar

import psycopg2
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from financial_hub_postgres import FinancialHubClient

import config
import db


load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))


# ---------------------------------------------------------------------------
# Scraper helpers (ported from vic_crawler.py)
# ---------------------------------------------------------------------------

def search_ideas(keyword: str, session: requests.Session) -> list:
    """搜索关键词，返回匹配的 ideas 列表（合并两个端点，去重）。"""
    results = []
    seen_links = set()

    # 端点1: JSON API（公司/股票精确匹配）
    try:
        resp = session.get(f"{config.BASE_URL}/search?query={keyword}", timeout=30)
        data = resp.json()
        if data.get("success") and data.get("result"):
            for item in data["result"]:
                link = item.get("link", "")
                if link and link not in seen_links:
                    seen_links.add(link)
                    results.append({
                        "company": item.get("comp", ""),
                        "symbol": item.get("symbol", ""),
                        "date": item.get("add_date", ""),
                        "link": link,
                        "direction": "Long" if item.get("l") else "Short",
                        "source": "exact_match",
                        "snippet": "",
                        "author": "",
                    })
    except (json.JSONDecodeError, requests.RequestException) as e:
        print(f"[WARN] JSON search failed: {e}")

    # 端点2: 全文关键词搜索
    try:
        resp = session.get(f"{config.BASE_URL}/search/ideas?q={keyword}", timeout=30)
        soup = BeautifulSoup(resp.text, "html.parser")
        tables = soup.find_all("table")
        if len(tables) > 1:
            ideas_table = tables[1]
            rows = ideas_table.find_all("tr")[1:]
            for row in rows:
                link_tag = row.find("a", href=lambda x: x and "/idea/" in x)
                if not link_tag:
                    continue
                link = link_tag.get("href", "")
                if link in seen_links:
                    continue
                seen_links.add(link)
                cell_text = row.get_text(strip=True)
                company = link_tag.get_text(strip=True)
                symbol, author, date, snippet = _parse_search_row(cell_text, company)
                results.append({
                    "company": company,
                    "symbol": symbol,
                    "date": date,
                    "link": link,
                    "direction": "",
                    "source": "keyword_search",
                    "snippet": snippet,
                    "author": author,
                })
    except requests.RequestException as e:
        print(f"[WARN] Keyword search failed: {e}")

    return results


def _parse_search_row(cell_text: str, company: str) -> tuple:
    """从搜索结果行文本中提取 symbol, author, date, snippet。"""
    text = cell_text
    if text.startswith(company):
        text = text[len(company):]
    match = re.match(r"([A-Z0-9.\-]+)\s*(\w+)\s*(\d{1,2}/\d{1,2}/\d{4})(.*)", text)
    if match:
        return match.group(1), match.group(2), match.group(3), match.group(4).strip().lstrip(".")
    date_match = re.search(r"(\d{1,2}/\d{1,2}/\d{4})", text)
    date = date_match.group(1) if date_match else ""
    return "", "", date, text[:200]


def load_cookies(session: requests.Session, cookie_file: str) -> bool:
    """加载 Netscape 格式的 cookies.txt 到 session。"""
    if not os.path.exists(cookie_file):
        return False
    try:
        cj = MozillaCookieJar(cookie_file)
        cj.load(ignore_discard=True, ignore_expires=True)
        session.cookies = cj
        print(f"[*] Loaded {len(cj)} cookies from {cookie_file}")
        return True
    except Exception as e:
        print(f"[WARN] Failed to load cookies: {e}")
        return False


def fetch_idea_detail(link: str, session: requests.Session) -> dict:
    """获取单篇 idea 的详细信息（登录后可获取完整描述）。"""
    url = f"{config.BASE_URL}{link}"
    resp = session.get(url, timeout=30)
    soup = BeautifulSoup(resp.text, "html.parser")

    detail = {"url": url}

    title_tag = soup.find("title")
    detail["title"] = title_tag.get_text(strip=True) if title_tag else ""

    idea_name = soup.find("div", class_="idea_name")
    if idea_name:
        detail["company_symbol"] = idea_name.get_text(strip=True)

    idea_by = soup.find("div", class_="idea_by")
    if idea_by:
        detail["published"] = idea_by.get_text(strip=True)

    detail["financials"] = _parse_financials(soup)
    detail["description"] = _parse_description(soup)

    tags = []
    for tag in soup.find_all("a", href=lambda x: x and "/ideas/tag/" in x if x else False):
        tags.append(tag.get_text(strip=True))
    detail["tags"] = tags

    related = []
    for r in soup.find_all("a", href=lambda x: x and "/idea/" in x if x else False):
        href = r.get("href", "")
        if href != link:
            text = r.get_text(strip=True)
            if text and len(text) > 2:
                related.append({"text": text, "link": href})
    detail["related_ideas"] = related[:10]

    return detail


def _parse_description(soup: BeautifulSoup) -> str:
    """提取文章正文描述内容。"""
    tab_content = soup.find("div", class_="tab-content")
    if not tab_content:
        return ""
    text = tab_content.get_text(separator="\n", strip=True)
    if "Sign up or Log In" in text and "free guest access" in text:
        return "[LOGIN REQUIRED] Description not accessible without valid cookies."
    for marker in ["show\nAll\nFavorites", "showAllFavoritessort"]:
        idx = text.find(marker)
        if idx > 0:
            text = text[:idx].strip()
            break
    if text.startswith("Description"):
        text = text[len("Description"):].strip()
    return text


def _parse_financials(soup: BeautifulSoup) -> dict:
    """解析财务数据表（左侧绝对值 + 右侧比率，并排布局）。"""
    financials = {"left": [], "right": [], "years": []}
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if not rows:
            continue
        table_text = table.get_text()
        if "Price:" not in table_text and "EPS" not in table_text:
            continue
        header_cells = rows[0].find_all(["td", "th"])
        financials["years"] = [c.get_text(strip=True) for c in header_cells if c.get_text(strip=True)]
        for row in rows[1:]:
            cells = row.find_all("td")
            cell_texts = [c.get_text(strip=True) for c in cells]
            if len(cell_texts) == 8:
                left_key, left_val = cell_texts[0], cell_texts[2]
                right_key = cell_texts[4]
                right_vals = [cell_texts[6], cell_texts[7]]
                if left_key:
                    financials["left"].append((left_key, left_val))
                if right_key:
                    financials["right"].append((right_key, right_vals))
            elif len(cell_texts) >= 2:
                non_empty = [t for t in cell_texts if t]
                if len(non_empty) >= 2:
                    financials["left"].append((non_empty[0], non_empty[1]))
        if financials["left"] or financials["right"]:
            break
    return financials


# ---------------------------------------------------------------------------
# File save helpers
# ---------------------------------------------------------------------------

def _make_safe_filename(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*]', '_', name)
    name = re.sub(r'\s+', '_', name).strip('_')
    return name[:120] if name else 'untitled'


def _get_article_id(link: str) -> str:
    parts = link.strip('/').split('/')
    if len(parts) >= 2:
        return '_'.join(parts[-2:])
    return _make_safe_filename(link)


def save_article_md(idea: dict, detail: dict, file_path: str, keyword: str) -> str:
    """将单篇文章保存为 Markdown 文件，返回文件路径。"""
    safe_kw = _make_safe_filename(keyword)
    kw_dir = os.path.join(file_path, safe_kw)
    os.makedirs(kw_dir, exist_ok=True)

    article_id = _get_article_id(idea['link'])
    company = _make_safe_filename(
        idea.get('company', '') or detail.get('company_symbol', '') or article_id
    )
    filename = f"{company}_{article_id}.md"
    filepath = os.path.join(kw_dir, filename)

    lines = []
    title = detail.get('title', idea.get('company', ''))
    lines.append(f"# {title.strip()}")
    lines.append('')

    lines.append('| Field | Value |')
    lines.append('|-------|-------|')
    if detail.get('company_symbol'):
        lines.append(f"| **Company** | {detail['company_symbol']} |")
    if detail.get('published'):
        lines.append(f"| **Published** | {detail['published']} |")
    lines.append(f"| **URL** | {detail.get('url', '')} |")
    if idea.get('direction'):
        lines.append(f"| **Direction** | {idea['direction']} |")
    if detail.get('tags'):
        lines.append(f"| **Tags** | {', '.join(detail['tags'])} |")
    lines.append('')

    fin = detail.get('financials', {})
    left = fin.get('left', [])
    right = fin.get('right', [])
    years = fin.get('years', [])
    if left or right:
        lines.append('## Financials')
        lines.append('')
        if left:
            lines.append('| Metric | Value |')
            lines.append('|--------|------:|')
            for key, val in left:
                lines.append(f'| {key} | {val} |')
            lines.append('')
        if right and years:
            header = ['Metric'] + years
            lines.append('| ' + ' | '.join(header) + ' |')
            lines.append('|' + '|'.join(['---:' if i > 0 else '---' for i in range(len(header))]) + '|')
            for key, vals in right:
                row = [key] + (vals if isinstance(vals, list) else [str(vals)])
                while len(row) < len(header):
                    row.append('')
                lines.append('| ' + ' | '.join(row) + ' |')
            lines.append('')
        elif right:
            for key, vals in right:
                val_str = ', '.join(vals) if isinstance(vals, list) else str(vals)
                lines.append(f'- **{key}**: {val_str}')
            lines.append('')

    desc = detail.get('description', '')
    if desc:
        lines.append('## Description')
        lines.append('')
        lines.append(desc)
        lines.append('')

    related = detail.get('related_ideas', [])
    if related:
        lines.append('## Related Ideas')
        lines.append('')
        for r in related:
            lines.append(f"- [{r['text']}]({config.BASE_URL}{r['link']})")
        lines.append('')

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))

    return os.path.abspath(filepath)


# ---------------------------------------------------------------------------
# Database connection
# ---------------------------------------------------------------------------

def get_db_connection():
    return psycopg2.connect(
        host=config.POSTGRES_HOST,
        port=config.POSTGRES_PORT,
        user=config.POSTGRES_USER,
        password=config.POSTGRES_PASSWORD,
        dbname=config.POSTGRES_DB,
    )


# ---------------------------------------------------------------------------
# Crawl logic
# ---------------------------------------------------------------------------

def crawl_target(conn, client: FinancialHubClient, target, session: requests.Session,
                 num: int, file_path: str, delay: float):
    """对单个 crawl target 执行完整爬取周期。"""
    keyword = target.target_identifier
    print(f"\n{'─' * 60}")
    print(f"Target: [{target.id}] {target.target_name} (keyword={keyword})")
    print(f"{'─' * 60}")

    run = client.notify_crawl_start(
        target_id=target.id,
        component_name=config.COMPONENT_NAME,
        metadata={"num": num, "file_path": file_path},
    )
    print(f"[crawl_run] id={run.id}, status=running")

    start_time = time.time()
    items_found = 0
    items_new = 0
    items_failed = 0

    try:
        print(f"[1/3] Searching: '{keyword}' ...")
        ideas = search_ideas(keyword, session)
        items_found = min(num, len(ideas))
        print(f"      Found {len(ideas)} results, will process top {items_found}")

        existing_ids = db.get_existing_article_ids(conn, keyword)

        print(f"[2/3] Fetching details ...")
        for i, idea in enumerate(ideas[:num], 1):
            article_id = _get_article_id(idea['link'])

            if article_id in existing_ids:
                print(f"  [{i}/{items_found}] SKIP (exists): {idea['company']}")
                continue

            print(f"  [{i}/{items_found}] Fetching: {idea['company']} ({idea['link']})")
            try:
                detail = fetch_idea_detail(idea["link"], session)

                local_path = None
                if file_path:
                    local_path = save_article_md(idea, detail, file_path, keyword)
                    print(f"    Saved MD: {local_path}")

                inserted = db.insert_idea(
                    conn=conn,
                    article_id=article_id,
                    keyword=keyword,
                    idea=idea,
                    detail=detail,
                    local_path=local_path,
                    status="ready",
                )
                if inserted:
                    items_new += 1
                    print(f"    DB: inserted (new)")
                else:
                    print(f"    DB: updated (conflict resolved)")

            except Exception as e:
                items_failed += 1
                print(f"    [ERROR] {e}")

            if i < items_found:
                time.sleep(delay)

        duration_ms = int((time.time() - start_time) * 1000)

        print(f"[3/3] notify_crawl_end ...")
        client.notify_crawl_end(
            run_id=run.id,
            target_id=target.id,
            component_name=config.COMPONENT_NAME,
            success=True,
            items_found=items_found,
            items_new=items_new,
            items_failed=items_failed,
            duration_ms=duration_ms,
        )
        print(f"\n  ✓ Done: found={items_found}, new={items_new}, "
              f"failed={items_failed}, duration={duration_ms}ms")

    except Exception as e:
        duration_ms = int((time.time() - start_time) * 1000)
        client.notify_crawl_end(
            run_id=run.id,
            target_id=target.id,
            component_name=config.COMPONENT_NAME,
            success=False,
            error_message=str(e),
            duration_ms=duration_ms,
        )
        print(f"\n  ✗ Failed: {e} (duration={duration_ms}ms)")


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Value Investors Club Crawler")
    parser.add_argument(
        "--target-id", type=int, default=None,
        help="指定 crawl_target ID（不指定则从数据库查询 vic 类型的所有启用目标）",
    )
    parser.add_argument(
        "-n", "--num", type=int, default=config.DEFAULT_NUM,
        help=f"每个目标下载文章数量（默认 {config.DEFAULT_NUM}）",
    )
    parser.add_argument(
        "-f", "--file-path", type=str, default=None,
        help="Markdown 文件保存根路径（不指定则只写数据库，不保存文件）",
    )
    parser.add_argument(
        "-c", "--cookies", default=config.COOKIES_FILE,
        help=f"Netscape 格式 cookies 文件路径（默认 {config.COOKIES_FILE}）",
    )
    parser.add_argument(
        "--delay", type=float, default=config.REQUEST_DELAY,
        help=f"请求间隔秒数（默认 {config.REQUEST_DELAY}）",
    )
    args = parser.parse_args()

    file_path = None
    if args.file_path:
        file_path = os.path.abspath(args.file_path)
        os.makedirs(file_path, exist_ok=True)
        print(f"[*] Files will be saved to: {file_path}")

    print("=" * 60)
    print(" Value Investors Club Crawler")
    print("=" * 60)

    # 初始化 HTTP session
    session = requests.Session()
    session.headers.update(config.HEADERS)
    has_cookies = load_cookies(session, args.cookies)
    if not has_cookies:
        print("[WARN] No cookies loaded. Article descriptions will require login.")

    # 连接数据库
    conn = get_db_connection()
    client = FinancialHubClient(conn)

    try:
        db.ensure_tables(conn)

        if args.target_id:
            target = client.get_crawl_target_by_id(args.target_id)
            if not target:
                print(f"[ERROR] 未找到 target_id={args.target_id}", file=sys.stderr)
                sys.exit(1)
            targets = [target]
        else:
            targets = client.get_crawl_targets(source_type="vic", enabled=True)

        if not targets:
            print("[ERROR] 数据库中没有找到可用的 vic 抓取目标，终止运行", file=sys.stderr)
            sys.exit(1)

        print(f"\n=== 发现 {len(targets)} 个目标 ===")
        for t in targets:
            print(f"  [{t.id}] {t.target_name} ({t.target_identifier})")

        for target in targets:
            crawl_target(
                conn=conn,
                client=client,
                target=target,
                session=session,
                num=args.num,
                file_path=file_path,
                delay=args.delay,
            )

        print(f"\n{'=' * 60}")
        print("=== 最终目标状态 ===")
        print(f"{'=' * 60}")
        for target in targets:
            t = client.get_crawl_target_by_id(target.id)
            if t:
                print(f"\n  [{t.id}] {t.target_name}")
                print(f"    last_crawl_status: {t.last_crawl_status}")
                print(f"    last_crawl_at:     {t.last_crawl_at}")
                print(f"    last_error:        {t.last_error}")
                print(f"    total_items:       {t.total_items}")

    finally:
        conn.close()
        print("\nDone.")


if __name__ == "__main__":
    main()
