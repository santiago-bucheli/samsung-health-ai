CREATE EXTENSION IF NOT EXISTS vector;
CREATE SCHEMA IF NOT EXISTS telemetry;
CREATE SCHEMA IF NOT EXISTS knowledge;

CREATE TABLE IF NOT EXISTS telemetry.running_sessions (
    id            BIGSERIAL PRIMARY KEY,
    started_at    TIMESTAMPTZ NOT NULL UNIQUE,
    ended_at      TIMESTAMPTZ NOT NULL,
    duration_s    INTEGER NOT NULL,
    distance_m    REAL NOT NULL,
    avg_pace_s_km REAL,
    avg_hr        SMALLINT,
    max_hr        SMALLINT,
    avg_cadence   SMALLINT,          -- pasos/min
    vo2max        REAL,              -- ml/kg/min
    calories      REAL,
    hr_zone1_s    INTEGER DEFAULT 0, -- segundos en cada zona de FC
    hr_zone2_s    INTEGER DEFAULT 0,
    hr_zone3_s    INTEGER DEFAULT 0,
    hr_zone4_s    INTEGER DEFAULT 0,
    hr_zone5_s    INTEGER DEFAULT 0,
    source        TEXT DEFAULT 'health_connect',
    updated_at    TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS telemetry.sleep_stages (
    id          BIGSERIAL PRIMARY KEY,
    session_id  TEXT,
    stage_start TIMESTAMPTZ NOT NULL UNIQUE,
    stage_end   TIMESTAMPTZ NOT NULL,
    stage       TEXT NOT NULL CHECK (stage IN ('awake','light','deep','rem')),
    updated_at  TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_sleep_stage_start ON telemetry.sleep_stages (stage_start);

CREATE TABLE IF NOT EXISTS telemetry.daily_metrics (
    date            DATE PRIMARY KEY,
    steps           INTEGER,
    resting_hr      SMALLINT,
    avg_hrv_ms      REAL,
    active_calories REAL,
    distance_m      REAL,
    vo2max          REAL,
    weight_kg       REAL,
    spo2_avg        REAL,
    updated_at      TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS telemetry.nutrition_logs (
    id         BIGSERIAL PRIMARY KEY,
    logged_at  TIMESTAMPTZ NOT NULL,
    meal_type  TEXT NOT NULL DEFAULT 'unknown',
    calories   REAL,
    protein_g  REAL,
    carbs_g    REAL,
    fat_g      REAL,
    water_ml   REAL,
    supplements_notes TEXT,
    updated_at TIMESTAMPTZ DEFAULT now(),
    UNIQUE (logged_at, meal_type)
);

CREATE TABLE IF NOT EXISTS knowledge.scientific_chunks (
    id         BIGSERIAL PRIMARY KEY,
    source     TEXT NOT NULL,
    title      TEXT,
    chunk_index INTEGER NOT NULL DEFAULT 0,
    content    TEXT NOT NULL,
    metadata   JSONB DEFAULT '{}'::jsonb,
    embedding  vector(768),  -- Gemini text-embedding-004
    created_at TIMESTAMPTZ DEFAULT now(),
    UNIQUE (source, chunk_index)
);
CREATE INDEX IF NOT EXISTS idx_chunks_embedding
    ON knowledge.scientific_chunks USING hnsw (embedding vector_cosine_ops);

CREATE TABLE IF NOT EXISTS telemetry.daily_briefings (
    date            DATE PRIMARY KEY,
    readiness_score INT,
    summary_md      TEXT,
    mcp_traces      JSONB,
    rag_sources     JSONB,
    created_at      TIMESTAMPTZ DEFAULT now()
);
