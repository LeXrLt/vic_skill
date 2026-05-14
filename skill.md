---
description: 搜索并下载 Value Investors Club (valueinvestorsclub.com) 上的投资分析文章，支持关键词搜索、增量下载、Markdown 格式保存
---

# VIC Skill - Value Investors Club 文章爬取

## 功能

在 valueinvestorsclub.com 上按关键词搜索投资分析文章，下载文章详情（含财务数据、正文描述、相关Ideas），保存为 Markdown 文件。支持增量下载，不会重复抓取已有文章。

## 前置条件

- 项目根目录下存在 Python 虚拟环境 `.venv`，已安装依赖（`requests`, `beautifulsoup4`）
- 若需获取文章完整正文，需在项目根目录放置 `cookies.txt`（Netscape 格式，从浏览器导出）

## 使用方式

用户通过自然语言描述需求，agent 解析意图后调用脚本。以下是典型对话示例和对应的执行命令。

### 示例 1：搜索关键词并下载文章

> 用户：帮我在 VIC 上搜索 "google" 相关的文章

执行：
```bash
.venv/bin/python vic_crawler.py google
```

### 示例 2：指定下载数量

> 用户：搜索苹果公司的分析，下载前 5 篇

执行：
```bash
.venv/bin/python vic_crawler.py apple -n 5
```

### 示例 3：搜索股票代码

> 用户：搜索 TSLA 的投资分析文章，要 20 篇

执行：
```bash
.venv/bin/python vic_crawler.py TSLA -n 20
```

### 示例 4：指定输出目录

> 用户：搜索 Microsoft 的文章，保存到 research 文件夹

执行：
```bash
.venv/bin/python vic_crawler.py microsoft -o research
```

### 示例 5：使用自定义 cookies 文件

> 用户：用 my_cookies.txt 登录，搜索 Berkshire

执行：
```bash
.venv/bin/python vic_crawler.py berkshire -c my_cookies.txt
```

## 参数说明

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `keyword` | 搜索关键词（公司名、股票代码或主题），必填 | - |
| `-n`, `--num` | 下载文章数量 | 10 |
| `-o`, `--output` | 输出根目录 | `output` |
| `-c`, `--cookies` | Netscape 格式 cookies 文件路径 | `cookies.txt` |
| `--delay` | 请求间隔（秒） | 1.0 |

## 意图解析规则

agent 应从用户自然语言中提取以下信息：

1. **关键词**（必须）：公司名、股票代码、行业、主题等
2. **数量**（可选）：如"前5篇"、"下载20个"、"all" → 对应 `-n` 参数
3. **输出目录**（可选）：如"保存到xxx文件夹" → 对应 `-o` 参数
4. **cookies 文件**（可选）：如"用xxx登录" → 对应 `-c` 参数

若用户未指定可选参数，使用默认值即可。

## 输出结构

```
output/
└── <keyword>/
    ├── downloaded.json          # 已下载记录（增量控制）
    ├── COMPANY_A_1234567890.md  # 文章 Markdown 文件
    ├── COMPANY_B_9876543210.md
    └── ...
```

每篇 Markdown 文件包含：
- 文章标题和元信息（公司、发布时间、URL、方向、标签）
- 财务数据表格（绝对值 + 估值比率）
- 完整正文描述（需 cookies 登录）
- 相关 Ideas 链接

## 注意事项

- 首次使用需确认 `.venv` 环境已就绪，若未初始化则先执行环境搭建
- 若无 `cookies.txt`，脚本仍可运行，但文章正文会显示 `[LOGIN REQUIRED]`
- 同一关键词重复搜索时，已下载的文章会自动跳过（增量模式）
- 搜索间隔默认 1 秒，避免请求过于频繁
