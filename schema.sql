-- VIC Skill 爬虫数据表
-- 用于记录每条抓取到的 Value Investors Club idea，支持断点续传和去重

CREATE TABLE IF NOT EXISTS vic_ideas (
    id              SERIAL PRIMARY KEY,
    article_id      VARCHAR(200)    NOT NULL,
    keyword         VARCHAR(500)    NOT NULL DEFAULT '',
    company         VARCHAR(500)    NOT NULL DEFAULT '',
    symbol          VARCHAR(50)     NOT NULL DEFAULT '',
    direction       VARCHAR(20)     NOT NULL DEFAULT '',
    author          VARCHAR(255)    NOT NULL DEFAULT '',
    published_date  VARCHAR(50)     DEFAULT NULL,
    tags            JSONB           NOT NULL DEFAULT '[]',
    url             VARCHAR(1000)   NOT NULL DEFAULT '',
    link            VARCHAR(500)    NOT NULL DEFAULT '',
    title           VARCHAR(1000)   NOT NULL DEFAULT '',
    description     TEXT            NOT NULL DEFAULT '',
    financials      JSONB           NOT NULL DEFAULT '{}',
    related_ideas   JSONB           NOT NULL DEFAULT '[]',
    local_path      VARCHAR(2000)   DEFAULT NULL,
    status          VARCHAR(50)     NOT NULL DEFAULT 'ready',
    raw_data        JSONB           NOT NULL DEFAULT '{}',
    created_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_vic_ideas_article_id UNIQUE (article_id)
);

-- 索引
CREATE INDEX IF NOT EXISTS idx_vic_ideas_keyword
    ON vic_ideas (keyword);
CREATE INDEX IF NOT EXISTS idx_vic_ideas_symbol
    ON vic_ideas (symbol);
CREATE INDEX IF NOT EXISTS idx_vic_ideas_company
    ON vic_ideas (company);
CREATE INDEX IF NOT EXISTS idx_vic_ideas_author
    ON vic_ideas (author);
CREATE INDEX IF NOT EXISTS idx_vic_ideas_direction
    ON vic_ideas (direction);
CREATE INDEX IF NOT EXISTS idx_vic_ideas_published
    ON vic_ideas (published_date DESC NULLS LAST);
CREATE INDEX IF NOT EXISTS idx_vic_ideas_status
    ON vic_ideas (status);
