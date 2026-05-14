"""
Value Investors Club Crawler
- 支持灵活关键词搜索
- 支持通过 cookies.txt 登录（Netscape格式），获取完整文章描述
- 默认下载前10篇文章（含财务数据、元信息、描述正文）
"""
import argparse
import json
import os
import re
import time
from http.cookiejar import MozillaCookieJar

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://valueinvestorsclub.com"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}


def search_ideas(keyword: str, session: requests.Session) -> list[dict]:
    """
    搜索关键词，返回匹配的 ideas 列表。
    使用两个端点:
      1. /search?query=xxx  -> JSON，按公司名/股票代码精确匹配
      2. /search/ideas?q=xxx -> HTML，全文关键词搜索
    合并去重后返回。
    """
    results = []
    seen_links = set()

    # 端点1: JSON API（公司/股票精确匹配）
    try:
        resp = session.get(f"{BASE_URL}/search?query={keyword}")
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
        resp = session.get(f"{BASE_URL}/search/ideas?q={keyword}")
        soup = BeautifulSoup(resp.text, "html.parser")
        tables = soup.find_all("table")

        # Ideas table is typically at index 1
        if len(tables) > 1:
            ideas_table = tables[1]
            rows = ideas_table.find_all("tr")[1:]  # skip header
            for row in rows:
                link_tag = row.find("a", href=lambda x: x and "/idea/" in x)
                if not link_tag:
                    continue
                link = link_tag.get("href", "")
                if link in seen_links:
                    continue
                seen_links.add(link)

                cell_text = row.get_text(strip=True)
                # Parse: CompanyName SYMBOL Author Date ...snippet
                company = link_tag.get_text(strip=True)
                # Extract symbol, author, date from cell text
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


def _parse_search_row(cell_text: str, company: str) -> tuple[str, str, str, str]:
    """从搜索结果行文本中提取 symbol, author, date, snippet"""
    # Remove company name prefix
    text = cell_text
    if text.startswith(company):
        text = text[len(company):]

    # Pattern: SYMBOL Author MM/DD/YYYY ...snippet
    match = re.match(r"([A-Z0-9.\-]+)\s*(\w+)\s*(\d{1,2}/\d{1,2}/\d{4})(.*)", text)
    if match:
        symbol = match.group(1)
        author = match.group(2)
        date = match.group(3)
        snippet = match.group(4).strip().lstrip(".")
        return symbol, author, date, snippet

    # Fallback: try to extract date
    date_match = re.search(r"(\d{1,2}/\d{1,2}/\d{4})", text)
    date = date_match.group(1) if date_match else ""
    return "", "", date, text[:200]


def load_cookies(session: requests.Session, cookie_file: str) -> bool:
    """加载 Netscape 格式的 cookies.txt 到 session"""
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
    """获取单篇 idea 的详细信息（登录后可获取完整描述）"""
    url = f"{BASE_URL}{link}"
    resp = session.get(url)
    soup = BeautifulSoup(resp.text, "html.parser")

    detail = {"url": url}

    # 标题和代码
    title_tag = soup.find("title")
    detail["title"] = title_tag.get_text(strip=True) if title_tag else ""

    # 公司名 & 代码
    idea_name = soup.find("div", class_="idea_name")
    if idea_name:
        text = idea_name.get_text(strip=True)
        detail["company_symbol"] = text

    # 发布信息
    idea_by = soup.find("div", class_="idea_by")
    if idea_by:
        detail["published"] = idea_by.get_text(strip=True)

    # 财务数据表
    detail["financials"] = _parse_financials(soup)

    # 文章正文描述（需要登录cookies）
    detail["description"] = _parse_description(soup)

    # 标签
    tags = []
    tag_elements = soup.find_all("a", href=lambda x: x and "/ideas/tag/" in x if x else False)
    for tag in tag_elements:
        tags.append(tag.get_text(strip=True))
    detail["tags"] = tags

    # 相关 Ideas
    related = []
    related_section = soup.find_all("a", href=lambda x: x and "/idea/" in x if x else False)
    for r in related_section:
        href = r.get("href", "")
        if href != link:  # exclude self
            text = r.get_text(strip=True)
            if text and len(text) > 2:
                related.append({"text": text, "link": href})
    detail["related_ideas"] = related[:10]

    return detail


def _parse_description(soup: BeautifulSoup) -> str:
    """提取文章正文描述内容"""
    tab_content = soup.find("div", class_="tab-content")
    if not tab_content:
        return ""

    text = tab_content.get_text(separator="\n", strip=True)

    # 如果未登录会显示登录提示
    if "Sign up or Log In" in text and "free guest access" in text:
        return "[LOGIN REQUIRED] Description not accessible without valid cookies."

    # 清理文本：移除评论区部分（从 "show All Favorites" 开始）
    markers = ["show\nAll\nFavorites", "showAllFavoritessort"]
    for marker in markers:
        idx = text.find(marker)
        if idx > 0:
            text = text[:idx].strip()
            break

    # 移除开头的 "Description" 标签
    if text.startswith("Description"):
        text = text[len("Description"):].strip()

    return text


def _parse_financials(soup: BeautifulSoup) -> dict:
    """解析财务数据表（左侧绝对值 + 右侧比率，并排布局）"""
    financials = {"left": [], "right": [], "years": []}
    tables = soup.find_all("table")

    for table in tables:
        rows = table.find_all("tr")
        if not rows:
            continue
        table_text = table.get_text()
        if "Price:" not in table_text and "EPS" not in table_text:
            continue

        # 表头行：年份在最后几个有内容的 cell
        header_cells = rows[0].find_all(["td", "th"])
        years = [c.get_text(strip=True) for c in header_cells if c.get_text(strip=True)]
        financials["years"] = years

        for row in rows[1:]:
            cells = row.find_all("td")
            cell_texts = [c.get_text(strip=True) for c in cells]

            if len(cell_texts) == 8:
                # 并排布局: [metric, spacer, value, spacer, metric, spacer, val1, val2]
                left_key = cell_texts[0]
                left_val = cell_texts[2]
                right_key = cell_texts[4]
                right_vals = [cell_texts[6], cell_texts[7]]
                if left_key:
                    financials["left"].append((left_key, left_val))
                if right_key:
                    financials["right"].append((right_key, right_vals))
            elif len(cell_texts) >= 2:
                # 单列布局 fallback
                non_empty = [t for t in cell_texts if t]
                if len(non_empty) >= 2:
                    financials["left"].append((non_empty[0], non_empty[1]))

        if financials["left"] or financials["right"]:
            break

    return financials


def _make_safe_filename(name: str) -> str:
    """将字符串转为安全的文件名"""
    name = re.sub(r'[<>:"/\\|?*]', '_', name)
    name = re.sub(r'\s+', '_', name).strip('_')
    return name[:120] if name else 'untitled'


def _get_article_id(link: str) -> str:
    """从链接中提取唯一文章ID（如 /idea/GOOGLE_INC/6558931386 -> GOOGLE_INC_6558931386）"""
    parts = link.strip('/').split('/')
    if len(parts) >= 2:
        return '_'.join(parts[-2:])
    return _make_safe_filename(link)


def get_keyword_dir(keyword: str, output_dir: str) -> str:
    """获取关键词对应的输出目录"""
    safe_kw = _make_safe_filename(keyword)
    kw_dir = os.path.join(output_dir, safe_kw)
    os.makedirs(kw_dir, exist_ok=True)
    return kw_dir


def load_downloaded(kw_dir: str) -> set:
    """加载已下载文章的ID集合（增量下载用）"""
    record_file = os.path.join(kw_dir, "downloaded.json")
    if os.path.exists(record_file):
        with open(record_file, 'r', encoding='utf-8') as f:
            return set(json.load(f))
    return set()


def save_downloaded(kw_dir: str, downloaded_ids: set):
    """保存已下载文章ID记录"""
    record_file = os.path.join(kw_dir, "downloaded.json")
    with open(record_file, 'w', encoding='utf-8') as f:
        json.dump(sorted(downloaded_ids), f, indent=2)


def save_article_md(idea: dict, detail: dict, kw_dir: str) -> str:
    """将单篇文章保存为 Markdown 文件，返回文件路径"""
    article_id = _get_article_id(idea['link'])
    company = _make_safe_filename(idea.get('company', '') or detail.get('company_symbol', '') or article_id)
    filename = f"{company}_{article_id}.md"
    filepath = os.path.join(kw_dir, filename)

    lines = []

    # 标题
    title = detail.get('title', idea.get('company', ''))
    lines.append(f"# {title.strip()}")
    lines.append('')

    # 元信息表格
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

    # 财务数据 Markdown 表格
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

    # 正文描述
    desc = detail.get('description', '')
    if desc:
        lines.append('## Description')
        lines.append('')
        lines.append(desc)
        lines.append('')

    # 相关ideas
    related = detail.get('related_ideas', [])
    if related:
        lines.append('## Related Ideas')
        lines.append('')
        for r in related:
            lines.append(f"- [{r['text']}]({BASE_URL}{r['link']})")
        lines.append('')

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))

    return filepath


def main():
    parser = argparse.ArgumentParser(description="Value Investors Club Crawler")
    parser.add_argument("keyword", help="Search keyword (company name, symbol, or topic)")
    parser.add_argument("-n", "--num", type=int, default=10,
                        help="Number of articles to download (default: 10)")
    parser.add_argument("-o", "--output", default="output",
                        help="Output directory (default: output)")
    parser.add_argument("-c", "--cookies", default="cookies.txt",
                        help="Path to Netscape format cookies file (default: cookies.txt)")
    parser.add_argument("--delay", type=float, default=1.0,
                        help="Delay between requests in seconds (default: 1.0)")
    args = parser.parse_args()

    session = requests.Session()
    session.headers.update(HEADERS)

    # 加载 cookies 实现登录态
    has_cookies = load_cookies(session, args.cookies)
    if not has_cookies:
        print("[WARN] No cookies loaded. Article descriptions will not be accessible.")
        print("       Place your cookies in Netscape format at: cookies.txt")

    print(f"[*] Searching for: '{args.keyword}'")
    ideas = search_ideas(args.keyword, session)

    if not ideas:
        print("[!] No results found.")
        return

    # 准备关键词输出目录 & 加载已下载记录（增量支持）
    kw_dir = get_keyword_dir(args.keyword, args.output)
    downloaded_ids = load_downloaded(kw_dir)

    print(f"[*] Found {len(ideas)} results. Downloading top {min(args.num, len(ideas))}...")
    if downloaded_ids:
        print(f"[*] Already downloaded {len(downloaded_ids)} articles (incremental mode)")
    print()

    # Display search results summary
    print(f"{'#':<3} {'Company':<35} {'Symbol':<8} {'Date':<12} {'Source'}")
    print("-" * 80)
    for i, idea in enumerate(ideas[:args.num], 1):
        article_id = _get_article_id(idea['link'])
        skip_mark = " [SKIP]" if article_id in downloaded_ids else ""
        print(f"{i:<3} {idea['company']:<35} {idea['symbol']:<8} "
              f"{idea['date']:<12} {idea['source']}{skip_mark}")

    # Fetch details for top N, skip already downloaded
    new_count = 0
    skip_count = 0
    for i, idea in enumerate(ideas[:args.num], 1):
        article_id = _get_article_id(idea['link'])
        if article_id in downloaded_ids:
            skip_count += 1
            print(f"\n[{i}/{min(args.num, len(ideas))}] SKIP (already downloaded): {idea['company']}")
            continue

        print(f"\n[{i}/{min(args.num, len(ideas))}] Fetching: {idea['company']} ({idea['link']})")
        try:
            detail = fetch_idea_detail(idea["link"], session)
            print(f"  Title: {detail.get('title', 'N/A')}")
            print(f"  Published: {detail.get('published', 'N/A')}")
            fin = detail.get("financials", {})
            fin_left = [k for k, _ in fin.get("left", [])]
            fin_right = [k for k, _ in fin.get("right", [])]
            if fin_left or fin_right:
                print(f"  Financials: {', '.join((fin_left + fin_right)[:5])}...")
            if detail.get("tags"):
                print(f"  Tags: {', '.join(detail['tags'][:5])}")
            desc = detail.get("description", "")
            if desc and "LOGIN REQUIRED" not in desc:
                print(f"  Description: {len(desc)} chars")
            elif "LOGIN REQUIRED" in desc:
                print(f"  Description: [requires login]")

            # 保存为 txt
            filepath = save_article_md(idea, detail, kw_dir)
            print(f"  Saved: {filepath}")
            downloaded_ids.add(article_id)
            new_count += 1
        except Exception as e:
            print(f"  [ERROR] {e}")

        if i < min(args.num, len(ideas)):
            time.sleep(args.delay)

    # 更新已下载记录
    save_downloaded(kw_dir, downloaded_ids)

    print(f"\n[DONE] Keyword '{args.keyword}' -> {kw_dir}")
    print(f"  New: {new_count}, Skipped: {skip_count}, Total: {len(downloaded_ids)}")



if __name__ == "__main__":
    main()
