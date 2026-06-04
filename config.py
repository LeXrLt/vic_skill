"""VIC Skill 爬虫配置"""

import os
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

# Value Investors Club 基础 URL
BASE_URL = "https://valueinvestorsclub.com"

# HTTP 请求头
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

# 请求间隔（秒）
REQUEST_DELAY = 1.0

# 默认下载文章数量
DEFAULT_NUM = 10

# 默认输出目录（文件模式）
OUTPUT_DIR = "output"

# 默认 cookies 文件路径
COOKIES_FILE = "cookies.txt"

# PostgreSQL 数据库配置（从 .env 读取）
POSTGRES_HOST = os.getenv("POSTGRES_HOST", "127.0.0.1")
POSTGRES_PORT = int(os.getenv("POSTGRES_PORT", "5432"))
POSTGRES_USER = os.getenv("POSTGRES_USER", "")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "")
POSTGRES_DB = os.getenv("POSTGRES_DB", "financial_hub")

# 爬虫组件名称（用于 financial_hub_postgres 生命周期上报）
COMPONENT_NAME = "vic_crawler"
