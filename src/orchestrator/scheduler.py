"""Long-running weekly scheduler. Entry point: `uv run scheduler`."""

import time

import schedule
from loguru import logger

from src.orchestrator import load_config, run
from src.utils.logging_config import setup_logging


def main() -> None:
    setup_logging()
    cfg = load_config()
    schedule_time: str = cfg.get("schedule_time", "08:00")
    logger.info(f"Scheduling weekly pipeline every Monday at {schedule_time}")
    schedule.every().monday.at(schedule_time).do(run)
    logger.info("Scheduler running — Ctrl-C to stop")
    while True:
        schedule.run_pending()
        time.sleep(60)
