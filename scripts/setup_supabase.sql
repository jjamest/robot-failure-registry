CREATE TABLE IF NOT EXISTS failure_records (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    failure_type        TEXT NOT NULL,
    robot_task          TEXT NOT NULL,
    cause               TEXT,
    attempted_solutions TEXT,
    outcome             TEXT,
    source              TEXT NOT NULL,
    source_type         TEXT NOT NULL DEFAULT 'arxiv',
    keywords            TEXT[],
    arxiv_id            TEXT,
    paper_title         TEXT,
    created_at          TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS failure_records_fts ON failure_records
    USING gin(to_tsvector('english',
        coalesce(cause,'') || ' ' ||
        coalesce(robot_task,'') || ' ' ||
        coalesce(failure_type,'')
    ));
