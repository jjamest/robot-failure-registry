CREATE TABLE IF NOT EXISTS papers (
  arxiv_id  TEXT PRIMARY KEY,
  title     TEXT,
  abstract  TEXT,
  authors   TEXT[],
  pdf_url   TEXT
);
