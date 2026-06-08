# Robot Failure Registry

A searchable database of documented robotics failures, extracted automatically from arXiv papers and GitHub Issues. Each entry records what broke, why, what was tried, and whether it worked with a link back to the original source.

See [docs/prd/prd.md](docs/prd/prd.md) for the full product spec and [docs/taxonomy.md](docs/taxonomy.md) for the failure taxonomy definitions.

<img width="3525" height="1924" alt="image" src="https://github.com/user-attachments/assets/79ed8b9c-ba96-4848-ad1e-6728a6470377" />

## Features

- Structured failure records classified into nine taxonomy categories (Perception, Planning, Control, Sim-to-Real Gap, Distribution Shift, Reward Misspecification, Data Quality, Hardware, Task Specification)
- Automated extraction pipeline using Claude to read paper sections and GitHub issues and produce structured records
- Streamlit web app with keyword and semantic search, plus filters by category, robot task, and source type
- Supabase/Postgres backend with full-text search indexing

## Project Layout

```
app/         Streamlit web application (search UI)
pipeline/    Collection and extraction pipeline (arXiv + GitHub -> structured records)
scripts/     Database setup (Supabase SQL)
docs/        PRD, taxonomy, and design/implementation plans
data/        Local cache for collected source documents
tests/       Test suite
```

## Setup

1. Install dependencies:
   ```
   pip install -r requirements.txt
   ```
2. Create a `.env` file in the project root with:
   ```
   ANTHROPIC_API_KEY=...
   SUPABASE_URL=...
   SUPABASE_KEY=...
   ```
3. Set up the database schema by running [scripts/setup_supabase.sql](scripts/setup_supabase.sql) against your Supabase project.

## Running the Pipeline

The pipeline collects source documents and extracts structured failure records:

```
python -m pipeline.collect    # fetch arXiv papers / GitHub issues into data/cache
python -m pipeline.extract    # screen and extract failure records via Claude, write to Supabase
```

## Running the App

```
streamlit run app/app.py
```

This launches the search interface at `http://localhost:8501`, backed by the records stored in Supabase.

## Testing

```
pytest
```
