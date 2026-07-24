"""Weekly pipeline orchestrator: scrape all leagues → silver → gold.

Entry points:
    uv run orchestrate   → run once now
    uv run scheduler     → long-running weekly schedule
"""

import json
import time
from pathlib import Path

from loguru import logger

from src.utils.logging_config import setup_logging

_CONFIG_PATH = Path(__file__).parent / "config.json"


def load_config() -> dict:
    with open(_CONFIG_PATH) as f:
        return json.load(f)


def run() -> None:
    setup_logging()
    cfg = load_config()
    leagues: list[str] = cfg["leagues"]
    season: int = cfg["season"]

    logger.info(f"=== orchestrator start: {len(leagues)} league(s), season {season} ===")
    t0 = time.monotonic()

    from src.ingest.bronze import ingest

    for league in leagues:
        url = f"https://understat.com/league/{league}/{season}"
        logger.info(f"Ingesting {league} {season} ...")
        try:
            ingest(url, timeframe=0)
            logger.info(f"Ingested {league} {season}")
        except Exception:
            logger.exception(f"Failed to ingest {league} {season} — skipping")

    from src.orchestrator import pipeline
    exit_code = pipeline.main()
    if exit_code != 0:
        logger.error(f"Pipeline returned non-zero exit code: {exit_code}")

    logger.info(f"=== orchestrator done in {time.monotonic() - t0:.1f}s ===")


def main() -> None:
    run()
