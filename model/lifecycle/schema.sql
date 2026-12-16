-- Esquema stateful del M2 (Postgres): historial de versiones, predicciones,
-- valores reales (predicho vs real), peticiones, ingestas y evaluaciones.
-- Aplicar con: psql "$DATABASE_URL" -f model/lifecycle/schema.sql

CREATE TABLE IF NOT EXISTS models (
    id          BIGSERIAL PRIMARY KEY,
    version     TEXT UNIQUE NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    model_type  TEXT NOT NULL,
    artifact_uri TEXT NOT NULL,
    metadata    JSONB NOT NULL,
    metrics     JSONB NOT NULL,
    active      BOOLEAN NOT NULL DEFAULT false
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_model ON models (active) WHERE active;

CREATE TABLE IF NOT EXISTS predictions (
    id            BIGSERIAL PRIMARY KEY,
    emitted_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    target_date   DATE NOT NULL,
    p_spike_total DOUBLE PRECISION,
    p_spike_pico  DOUBLE PRECISION,
    p_spike_resto DOUBLE PRECISION,
    model_version TEXT NOT NULL REFERENCES models(version),
    UNIQUE (target_date, model_version)
);

CREATE TABLE IF NOT EXISTS actuals (
    target_date   DATE PRIMARY KEY,
    cm_operado_max DOUBLE PRECISION,
    spike_total   BOOLEAN,
    spike_pico    BOOLEAN,
    spike_resto   BOOLEAN
);

CREATE TABLE IF NOT EXISTS requests (
    id            BIGSERIAL PRIMARY KEY,
    ts            TIMESTAMPTZ NOT NULL DEFAULT now(),
    endpoint      TEXT NOT NULL,
    status        INTEGER NOT NULL,
    latency_ms    DOUBLE PRECISION,
    model_version TEXT
);

CREATE TABLE IF NOT EXISTS ingestions (
    id         BIGSERIAL PRIMARY KEY,
    ts         TIMESTAMPTZ NOT NULL DEFAULT now(),
    source     TEXT NOT NULL,
    status     TEXT NOT NULL,
    lag_hours  DOUBLE PRECISION
);

CREATE TABLE IF NOT EXISTS evaluations (
    id           BIGSERIAL PRIMARY KEY,
    version      TEXT NOT NULL REFERENCES models(version),
    evaluated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    metrics      JSONB NOT NULL,
    compared_to  TEXT,
    promoted     BOOLEAN NOT NULL DEFAULT false
);

-- Tablero predicho vs real: cruza predictions con actuals.
CREATE OR REPLACE VIEW prediction_accuracy AS
SELECT p.target_date,
       p.model_version,
       p.p_spike_total, a.spike_total,
       p.p_spike_pico,  a.spike_pico,
       p.p_spike_resto, a.spike_resto
FROM predictions p
JOIN actuals a USING (target_date);
