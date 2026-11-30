# ball-knowledge

An end-to-end football analytics pipeline that scrapes per-match statistics from [Understat](https://understat.com), processes them through a medallion architecture (Bronze → Silver → Gold), and surfaces insights through an interactive dashboard.

Covers EPL, La Liga, Bundesliga, Serie A, Ligue 1, and RFPL. Tracks goals, assists, xG, and xA at both team and player level across full seasons.

## Architecture

Data flows in one direction: scrape → store → transform → serve.

![Architecture](architecture.png)

```
understat.com
     │  Playwright headless Chromium + BeautifulSoup
     ▼
 Bronze layer          data/bronze/raw/*.json        (raw match records)
     │  DuckDB upserts
     ▼
 Silver layer          data/silver.duckdb            (matches, players, per-match stats)
     │  SQL aggregations
     ▼
 Gold layer            data/gold.duckdb              (team season stats, player season stats)
     │
     ▼
 Reflex dashboard      http://localhost:3000
```

Two control surfaces sit above the pipeline:

- **Orchestrator** (`src/orchestrator/`) — automated weekly run over all configured leagues
- **Scrape Controller** (`src/controller/`) — ad-hoc web UI for backfills and single-league runs, with live SSE progress streaming

## Tech Stack

| Layer | Tool |
|---|---|
| Browser automation | Playwright (headless Chromium) |
| HTML parsing | BeautifulSoup + lxml |
| Storage & transforms | DuckDB (file-embedded, no server) |
| API / streaming | FastAPI + Server-Sent Events |
| Dashboard | Reflex (Radix UI + Recharts) |
| Text-to-SQL assistant | Anthropic Claude API |
| Dependency management | uv |
| Scheduling | schedule |
| Logging | loguru (console + rotating file) |

## Data Model

### Bronze

Raw JSON files in `data/bronze/raw/`. Each file is a dict of match records keyed by `match_id`. After a successful silver load, files move to `processed/`; on error they move to `failed/`.

### Silver (`data/silver.duckdb`)

Normalized relational tables. Only completed matches reach silver — fixtures with no score are rejected at load time.

| Table | Key columns |
|---|---|
| `matches` | `match_id`, `date`, `home_team`, `away_team`, `home_score`, `away_score`, `result`, `league`, `season`, `gameweek` |
| `teams` | `team_name` |
| `players` | `player_id`, `player_name` |
| `match_player_stats` | `match_id`, `player_id`, `team_name`, `is_home`, `is_starter`, `minutes_played`, `goals`, `assists`, `xG`, `xA`, `shots`, `key_passes` |

`v_team_match_stats` is a view over `matches` that presents one row per team per match, flipping `goals_scored`/`goals_conceded` for the away side.

### Gold (`data/gold.duckdb`)

Season-level aggregates rebuilt from scratch on each pipeline run.

| Table | Key columns |
|---|---|
| `team_season_stats` | `team_name`, `league`, `season`, `games`, `wins`, `draws`, `losses`, `goals_scored`, `goals_conceded`, `goal_diff`, `points`, `xG`, `xGA` |
| `player_season_stats` | `player_id`, `player_name`, `league`, `season`, `games`, `starts`, `minutes`, `goals`, `assists`, `xG`, `xA`, `shots`, `key_passes` |

## Prerequisites

- Python 3.12+
- [uv](https://github.com/astral-sh/uv)

## Getting Started

```bash
uv sync
uv run playwright install chromium
```

Copy `.env.example` to `.env`:

```bash
BRONZE_DIR=data/bronze
SILVER_DIR=data/silver.duckdb
GOLD_DIR=data/gold.duckdb
LOG_LEVEL=INFO      # DEBUG | INFO | WARNING | ERROR
LOG_DIR=logs        # rotating log files are written here
ANTHROPIC_API_KEY=  # optional — enables the dashboard's Assistant tab
```

## Project Structure

```
ball-knowledge/
├── src/
│   ├── ingest/
│   │   ├── bronze.py        # ingest entry point — ingest(url, timeframe)
│   │   ├── scraper.py       # Playwright + BeautifulSoup scraper (root: scrape_understat)
│   │   └── storer.py        # writes raw JSON to data/bronze/raw/
│   ├── transform/
│   │   ├── silver.py        # schema creation + upserts (bronze → silver)
│   │   └── gold.py          # season-level aggregations (silver → gold)
│   ├── orchestrator/
│   │   ├── pipeline.py      # silver → gold runner
│   │   ├── __init__.py      # full weekly run: scrape → silver → gold
│   │   ├── scheduler.py     # long-running weekly trigger
│   │   └── config.json      # leagues, season, schedule_time
│   ├── controller/
│   │   ├── __init__.py      # FastAPI app — SSE scrape endpoint
│   │   └── static/
│   │       └── index.html   # web control panel
│   └── utils/
│       ├── db_engine.py       # DuckDB connection helpers
│       └── logging_config.py  # loguru setup — console + rotating file sinks
├── dashboard/                # Reflex app (app_name = "dashboard")
│   ├── dashboard.py         # app + page layout, shared league/season filters
│   ├── state.py             # Reflex state: filters, tab data, LLM state
│   ├── views.py             # Overview / Team / Player / Assistant tab components
│   ├── data.py              # read-only DuckDB queries over silver + gold
│   └── llm.py               # Claude text-to-SQL with SELECT-only guard
├── rxconfig.py               # Reflex config (theme, no Reflex-managed DB)
├── reflex.lock/              # pinned frontend dependencies for Reflex
├── data/
│   ├── bronze/
│   │   ├── raw/             # scraped JSON (pending load)
│   │   ├── processed/       # moved here after successful load
│   │   └── failed/          # moved here on error
│   ├── silver.duckdb
│   └── gold.duckdb
├── logs/                     # rotating log files (git-ignored)
└── pyproject.toml
```

## Usage

### Scheduled Weekly Run

Start the scheduler — runs the full pipeline every Monday at `schedule_time`:

```bash
uv run scheduler
```

Configure leagues, season, and run time in `src/orchestrator/config.json`:

```json
{
  "leagues": ["EPL", "La_liga", "Bundesliga", "Serie_A", "Ligue_1", "RFPL"],
  "season": 2026,
  "schedule_time": "08:00"
}
```

To trigger a one-shot run immediately:

```bash
uv run orchestrate
```

### Scrape Controller (Ad-hoc)

Launch the web control panel for backfills or single-league runs:

```bash
uv run controller
```

Opens at `http://localhost:8001`. Choose a league, season, and timeframe, then click **Scrape** — progress streams live over Server-Sent Events.

| Mode | Timeframe | Description |
|---|---|---|
| `last_week` | 0 | Most recently completed gameweek |
| `this_week` | 1 | Current calendar view |
| `all_time` | 2 | Every available gameweek (full backfill) |

### Transform Only

Run silver → gold against whatever is already in `bronze/raw/`:

```bash
uv run pipeline
```

### Dashboard

```bash
uv run reflex run
```

Run from the project root (where `rxconfig.py` lives). Opens at `http://localhost:3000`; the Reflex backend listens on `:8000`. The dashboard reads DuckDB read-only, so it can stay up while the pipeline runs.

A shared league + season filter drives four tabs:

| Tab | Contents |
|---|---|
| Overview | xG-adjusted league table (xGD, G−xG), attack-vs-defense quadrant (xG vs xGA), top scorers vs xG |
| Team | Cumulative points vs cumulative xGD by match, full match log with per-match xG/xGA |
| Player | League-wide finishing scatter (goals vs xG, ≥90 min), per-90 profile card, G+A vs xG+xA leaders |
| Assistant | Plain-English questions → Claude-generated DuckDB `SELECT` → results (needs `ANTHROPIC_API_KEY`) |

## Logging

All entry points log through [loguru](https://github.com/Delgan/loguru), configured once in `src/utils/logging_config.py`. Two sinks are attached:

- **Console** — colorized, human-readable output to stderr.
- **File** — `logs/ball-knowledge.log`, rotated at 10 MB, kept 14 days, old files compressed to `.zip`.

Both sinks honor `LOG_LEVEL` (default `INFO`) and write to `LOG_DIR` (default `logs/`). The file sink is process-safe (`enqueue=True`), so it works correctly with the background scrape executors in the controller and orchestrator.

## License

MIT
