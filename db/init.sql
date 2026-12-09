-- Research agent schema. Runs once when the Postgres container is first created.
-- To re-run after changes: docker compose down -v && docker compose up -d

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Projects group runs so a user can continue research later (Version 1 success criterion).
CREATE TABLE IF NOT EXISTS projects (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name        text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);

-- One row per research run. Status follows the lifecycle in docs/ARCHITECTURE.md.
CREATE TABLE IF NOT EXISTS runs (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id        uuid REFERENCES projects(id) ON DELETE SET NULL,
    question          text NOT NULL,
    status            text NOT NULL DEFAULT 'submitted',
    brief             text,
    plan              jsonb,
    report            text,
    error             text,
    cancel_requested  boolean NOT NULL DEFAULT false,
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS run_events (
    run_id      uuid NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    seq         integer NOT NULL,
    kind        text NOT NULL,
    message     text NOT NULL,
    data        jsonb,
    created_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (run_id, seq)
);

-- ---------------------------------------------------------------------------
-- Research library (Milestone 3). Tables exist now so the schema is stable;
-- the library MCP server and ingestion fill them later.
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS documents (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    title         text NOT NULL,
    source_url    text,
    doi           text,
    authors       text[],
    published_at  date,
    access        text NOT NULL DEFAULT 'open',   -- 'open' = full text stored; 'paywalled' = metadata + abstract/intro only
    file_path     text,                           -- original file in file storage
    abstract      text,
    created_at    timestamptz NOT NULL DEFAULT now()
);

-- Passages for hybrid retrieval: full-text (tsvector) + vector similarity.
-- vector(1536) matches openai/text-embedding-3-small; change if you pick another embedding model.
CREATE TABLE IF NOT EXISTS chunks (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id  uuid NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    ord          integer NOT NULL,
    section      text,
    content      text NOT NULL,
    embedding    vector(1536),
    tsv          tsvector GENERATED ALWAYS AS (to_tsvector('english', content)) STORED
);

CREATE INDEX IF NOT EXISTS chunks_tsv_idx ON chunks USING gin (tsv);
CREATE INDEX IF NOT EXISTS chunks_embedding_idx ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS chunks_document_idx ON chunks (document_id);
