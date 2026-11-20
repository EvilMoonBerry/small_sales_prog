-- Tables used to replicate shared data from PostgresSQL to MongoDB

-- The change log
CREATE TABLE IF NOT EXISTS outbox (
    id BIGSERIAL PRIMARY KEY,
    entity TEXT NOT NULL CHECK (entity IN ('purchases', 'data_table')),
    record_id TEXT NOT NULL,
    op TEXT NOT NULL CHECK (op IN ('upsert','delete')),
    version INTEGER NOT NULL,
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    processed_at TIMESTAMPTZ
);

-- Statements IF NOT EXSIS / ON CONFLICT helps to run  file again when database has these tables already
CREATE INDEX IF NOT EXISTS idx_outbox_pending ON outbox (id) WHERE processed_at IS NULL;

-- The worker looks for unprocessed rows
CREATE TABLE IF NOT EXISTS worker_control (
    id INTEGER PRIMARY KEY CHECK (id=1),
    paused BOOLEAN NOT NULL DEFAULT false
);

-- Create the single control row  if it does not exist
INSERT into worker_control (id, paused) VALUES (1, false) ON CONFLICT (id) DO NOTHING;