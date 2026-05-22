# ball-knowledge

An end-to-end football analytics pipeline that scrapes per-gameweek match statistics from [Understat](https://understat.com), transforms them through a medallion architecture (Bronze → Silver → Gold), and surfaces insights through an interactive Dash dashboard.

## Architecture

Data flows in one direction: scrape → store → transform → serve.

![Architecture](architecture.png)

```
understat.com
     │  Playwright browser automation
     ▼
 Bronze layer          data/bronze/raw/*.json
     │  DuckDB upserts
     ▼
 Silver layer          data/silver.duckdb     (matches, players, player stats)
     │  Aggregations
     ▼
 Gold layer            data/gold.duckdb       (team season stats, player season stats)
     │
     ▼
 Dash dashboard        http://localhost:8050
```

Two control surfaces sit above this pipeline:

- **Orchestrator** (`src/orchestrator/`) — automated weekly run covering all configured leagues
- **Scrape Controller** (`src/controller/`) — manual web UI for ad-hoc scrapes (backfills, single leagues)

## Prerequisites

- Python 3.12+
- [uv](https://github.com/astral-sh/uv)

## Getting Started

Install dependencies and set up the environment:
```bash
uv sync
uv run playwright install chromium
```

Copy `.env.example` to `.env` and fill in the data paths:

```bash
BRONZE_DIR=data/bronze
SILVER_DIR=data/silver.duckdb
GOLD_DIR=data/gold.duckdb
```

## Project Structure

```
ball-knowledge/
├── src/
│   ├── ingest/
│   │   ├── bronze.py        # ingest entry point — ingest(url, timeframe) for all scrape modes
│   │   ├── scraper.py       # Playwright browser automation + HTML parsing (root: scrape_understat)
│   │   └── storer.py        # writes raw JSON to data/bronze/raw/
│   ├── transform/
│   │   ├── silver.py        # DuckDB schema creation and upserts (bronze → silver)
│   │   └── gold.py          # season-level aggregations (silver → gold)
│   ├── analytics/
│   │   └── app.py           # Dash dashboard (standings, xG charts)
│   ├── orchestrator/
│   │   ├── pipeline.py      # silver → gold transform runner
│   │   ├── __init__.py      # full weekly run: scrape → silver → gold
│   │   ├── scheduler.py     # long-running weekly trigger
│   │   └── config.json      # orchestration configuration (leagues, season, time)
│   ├── controller/
│   │   ├── __init__.py      # FastAPI app — SSE scrape endpoint
│   │   └── static/
│   │       └── index.html   # web control panel
│   └── utils/
│       └── db_engine.py     # DuckDB connection helpers
├── data/
│   ├── bronze/
│   │   ├── raw/             # unprocessed JSON files (scraped content)
│   │   ├── processed/       # moved here after successful load
│   │   └── failed/          # moved here on load error
│   ├── silver.duckdb
│   └── gold.duckdb
└── pyproject.toml
```

## Usage

### Scheduled Job (cron job)

Start the scheduler to run the full pipeline every Monday at 08:00:

```bash
uv run scheduler
```

Configure which leagues and season to scrape in `src/orchestrator/config.json`:

```json
{
  "leagues": ["EPL", "La_liga", "Bundesliga", "Serie_A", "Ligue_1", "RFPL"],
  "season": 2025,
  "schedule_time": "08:00"
}
```

To trigger a one-shot run immediately:

```bash
uv run orchestrate
```

### Manual Scraping (Scrape Controller)

Launch the web control panel to scrape specific leagues, seasons, or gameweek ranges on demand:

```bash
uvicorn src.controller:app --port 8001
```

Opens at `http://localhost:8001`. Select a league, season, and mode, then click **Scrape** — progress streams live.

| Mode | Timeframe | Description |
|---|---|---|
| last_week | 0 | Most recently completed gameweek |
| this_week | 1 | Current calendar view |
| all_time | 2 | Every available gameweek |

### Transform Only

Run the silver → gold pipeline against whatever is already in `bronze/raw/`:

```bash
uv run pipeline
```

### Analytics Dashboard

```bash
uv run python -m src.analytics.app
```

Opens at `http://localhost:8050` — league standings, xG vs goals scatter, top scorers, and player xG charts. Filter by league and season via the dropdowns.

## License

MIT
