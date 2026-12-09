-- 벡터 검색(3단계)에서 쓸 pgvector 확장. 확장 설치는 스키마 변경과 같은 경로(Flyway)로 관리한다.
CREATE EXTENSION IF NOT EXISTS vector;

-- 수집 출처: Hacker News API 하나와 RSS 피드 여러 개
CREATE TABLE sources (
    id              BIGSERIAL    PRIMARY KEY,
    type            VARCHAR(10)  NOT NULL CHECK (type IN ('hn', 'rss')),
    name            VARCHAR(100) NOT NULL,
    url             TEXT         NOT NULL UNIQUE,
    enabled         BOOLEAN      NOT NULL DEFAULT TRUE,
    last_fetched_at TIMESTAMPTZ,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- 수집한 글. 같은 글이 여러 출처에 올라와도 한 번만 저장한다.
CREATE TABLE articles (
    id           BIGSERIAL   PRIMARY KEY,
    source_id    BIGINT      NOT NULL REFERENCES sources (id),
    url          TEXT        NOT NULL,
    -- 정규화한 URL의 SHA-256(hex 64자). URL 길이와 상관없이 고정 길이 키로 중복을 판정한다.
    url_hash     CHAR(64)    NOT NULL UNIQUE,
    title        TEXT        NOT NULL,
    summary      TEXT,
    lang         VARCHAR(8),
    -- RSS에 따라 발행 시각이 없을 수 있다
    published_at TIMESTAMPTZ,
    collected_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    hn_score     INTEGER,
    hn_comments  INTEGER
);

-- 최신순 피드(2단계)와 출처별 조회용
CREATE INDEX idx_articles_published_at ON articles (published_at DESC);
CREATE INDEX idx_articles_source_id ON articles (source_id);
