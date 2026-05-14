# ball-knowledge

An end-to-end football analytics pipeline that scrapes per-gameweek match statistics from [Understat](https://understat.com), transforms them through a medallion architecture (Bronze → Silver → Gold), and surfaces insights through an interactive Dash dashboard.

## Architecture

![Architecture](architecture.png)

## Prerequisites

- Python 3.12+
- [uv](https://github.com/astral-sh/uv)

## Getting Started

```bash
uv sync
uv run playwright install chromium
```

Copy `.env.example` to `.env` and fill in the data paths:

```bash
BRONZE_DIR=data/bronze
SILVER_DIR=data/silver/silver.duckdb
GOLD_DIR=data/gold/gold.duckdb
```

## Project Structure

```
ball-knowledge/
├── src/
│   ├── ingest/
│   │   ├── bronze.py        # entry point — scrape and store a gameweek
│   │   ├── scraper.py       # Playwright scraping + HTML parsing
│   │   └── loader.py        # writes raw JSON to data/bronze/raw/
│   ├── transform/
│   │   ├── silver.py        # DuckDB schema creation and upserts
│   │   └── gold.py          # season-level aggregations into gold.duckdb
│   ├── analytics/
│   │   └── app.py           # Dash dashboard (standings, xG charts)
│   ├── utils/
│   │   └── db_engine.py     # DuckDB connect helpers
│   └── pipeline.py          # orchestrator: silver → gold
├── data/
│   ├── bronze/
│   │   ├── raw/             # unprocessed JSON files
│   │   ├── processed/       # moved here after successful load
│   │   └── failed/          # moved here on load error
│   ├── silver/              # silver.duckdb
│   └── gold/                # gold.duckdb
└── pyproject.toml
```

## Usage

**1. Ingest a gameweek** (scrape → bronze):

```python
from src.ingest.bronze import ingest_gameweek

ingest_gameweek("https://understat.com/league/EPL/2025", gameweek=32)
```

Writes `data/bronze/raw/EPL_2025_Gameweek32.json`.

**2. Run the pipeline** (bronze → silver → gold):

```bash
uv run pipeline
```

Loads all files from `bronze/raw/` into silver, then builds gold aggregations. Skips the gold step automatically if no new records were loaded.

You can also run each layer individually:

```bash
uv run python -m src.transform.silver
uv run python -m src.transform.gold
```

**3. Launch the analytics dashboard**:

```bash
uv run python -m src.analytics.app
```

Opens at `http://localhost:8050` — league standings, xG vs goals scatter, top scorers, and player xG charts. Filter by league and season via the dropdowns.

## License

MIT

