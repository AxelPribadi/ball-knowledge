"""Weekly pipeline orchestrator: scrape all leagues → silver → gold.

Entry points:
    uv run orchestrate   → run once now
    uv run scheduler     → long-running weekly schedule
"""

import json
import logging
import time
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger(__name__)

_CONFIG_PATH = Path(__file__).parent / "config.json"


def load_config() -> dict:
    with open(_CONFIG_PATH) as f:
        return json.load(f)


def run() -> None:
    cfg = load_config()
    leagues: list[str] = cfg["leagues"]
    season: int = cfg["season"]

    log.info("=== orchestrator start: %d league(s), season %s ===", len(leagues), season)
    t0 = time.monotonic()

    from src.ingest.bronze import ingest_gameweek

    for league in leagues:
        url = f"https://understat.com/league/{league}/{season}"
        log.info("Ingesting %s %s ...", league, season)
        try:
            ingest_gameweek(url, prev_week=True)
            log.info("Ingested %s %s", league, season)
        except Exception:
            log.exception("Failed to ingest %s %s — skipping", league, season)

    from src.orchestrator import pipeline
    exit_code = pipeline.main()
    if exit_code != 0:
        log.error("Pipeline returned non-zero exit code: %s", exit_code)

    log.info("=== orchestrator done in %.1fs ===", time.monotonic() - t0)


def main() -> None:
    run()
