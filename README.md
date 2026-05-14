# VIC Skill - Value Investors Club 文章爬取工具

从 [valueinvestorsclub.com](https://valueinvestorsclub.com/) 按关键词搜索并下载投资分析文章，保存为 Markdown 格式。支持增量下载，不重复抓取已有文章。

## 功能特性

- **关键词搜索**：支持公司名、股票代码、行业主题等关键词
- **完整内容获取**：通过 cookies 登录后可获取文章完整正文
- **Markdown 输出**：文章保存为结构化 Markdown，含财务数据表格
- **增量下载**：自动跳过已下载文章，支持断点续抓
- **自然语言调用**：通过 `skill.md` 封装，agent 可直接理解用户意图并调用

## 安装

### 1. 克隆项目

```bash
git clone https://github.com/LeXrLt/vic_skill.git
cd vic_skill
```

### 2. 初始化虚拟环境

```bash
python3 -m venv .venv
.venv/bin/pip install requests beautifulsoup4
```

### 3. 配置 Cookies（获取完整文章内容）

网站使用 Cloudflare Turnstile 保护，无法自动登录。需要在浏览器中手动登录后导出 cookies。

> **如果不配置 cookies，脚本仍可运行**，但文章正文描述部分将无法获取。

#### 在 Chrome 浏览器中导出 Cookies

**第一步：安装 Cookie-Editor 扩展**

1. 打开 Chrome，访问 [Cookie-Editor 扩展页面](https://chromewebstore.google.com/detail/cookie-editor/hlkenndednhfkekhgcdicdfddnkalmdm)
2. 点击「添加至 Chrome」安装扩展
3. 安装完成后，浏览器右上角会出现一个 🍪 饼干图标

**第二步：登录 Value Investors Club**

1. 在 Chrome 中访问 https://valueinvestorsclub.com/login
2. 输入你的账号密码，完成 Cloudflare 人机验证，点击登录
3. 确认登录成功（页面跳转到首页）

**第三步：导出 Cookies**

1. 在 valueinvestorsclub.com 页面上，点击浏览器右上角的 🍪 Cookie-Editor 图标
2. 在弹出的面板中，点击底部的 **「Export」** 按钮
3. 选择导出格式为 **「Netscape HTTP Cookie File」**（不是 JSON）
4. 复制导出的内容

**第四步：保存到项目**

1. 在项目根目录下创建 `cookies.txt` 文件
2. 将复制的内容粘贴进去并保存

文件内容格式如下：

```
# Netscape HTTP Cookie File
#HttpOnly_.valueinvestorsclub.com	TRUE	/	TRUE	1813327151	LOGIN_NAME	eyJpdiI6...
#HttpOnly_.valueinvestorsclub.com	TRUE	/	FALSE	1813327151	remember_web_...	eyJpdiI6...
#HttpOnly_.valueinvestorsclub.com	TRUE	/	FALSE	1778777953	vic_session	eyJpdiI6...
```

> **注意**：`vic_session` cookie 有效期约 30 天，过期后需重新登录并导出。`LOGIN_NAME` 和 `remember_web_*` cookies 有效期约 1 年。

## 使用方式

本项目设计为通过 AI agent 使用自然语言调用，无需手动执行命令行。

### 自然语言对话示例

| 用户说 | agent 执行 |
|--------|-----------|
| 帮我搜索 google 相关的 VIC 文章 | `vic_crawler.py google` |
| 搜索苹果公司的分析，下载前 5 篇 | `vic_crawler.py apple -n 5` |
| 搜索 TSLA，要 20 篇 | `vic_crawler.py TSLA -n 20` |
| 搜索 Berkshire，保存到 research 目录 | `vic_crawler.py berkshire -o research` |

agent 会根据 `skill.md` 中的规则自动解析你的意图并调用对应脚本。

### 参数说明

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `keyword` | 搜索关键词（必填） | - |
| `-n`, `--num` | 下载文章数量 | 10 |
| `-o`, `--output` | 输出根目录 | `output` |
| `-c`, `--cookies` | cookies 文件路径 | `cookies.txt` |
| `--delay` | 请求间隔（秒） | 1.0 |

## 输出结构

```
output/
└── google/                             # 按关键词分文件夹
    ├── downloaded.json                 # 已下载记录（增量控制）
    ├── GOOGLE_INC_GOOGLE_INC_6558931386.md
    ├── GOOGLE_INC_GOOGLE_INC_3254385460.md
    └── GOOGLE_GOOGLE_4973683011.md
```

每篇 Markdown 文件包含：

- **元信息**：公司名、发布时间、URL、方向（Long/Short）、标签
- **财务数据**：两个表格（绝对值 + 估值比率/按年份）
- **正文描述**：完整的投资分析文章（需 cookies）
- **相关 Ideas**：关联文章链接

## 项目结构

```
vic_skill/
├── vic_crawler.py      # 爬虫主程序
├── skill.md            # Skill 定义（agent 调用接口）
├── README.md           # 本文件
├── cookies.txt         # Cookies 文件（需用户自行导出，不纳入版本控制）
├── .gitignore
└── output/             # 文章输出目录（不纳入版本控制）
```

## License

MIT
