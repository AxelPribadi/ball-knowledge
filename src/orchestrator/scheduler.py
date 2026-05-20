"""Long-running weekly scheduler. Entry point: `uv run scheduler`."""

import logging
import time

import schedule

from src.orchestrator import load_config, run

log = logging.getLogger(__name__)


def main() -> None:
    cfg = load_config()
    schedule_time: str = cfg.get("schedule_time", "08:00")
    log.info("Scheduling weekly pipeline every Monday at %s", schedule_time)
    schedule.every().monday.at(schedule_time).do(run)
    log.info("Scheduler running — Ctrl-C to stop")
    while True:
        schedule.run_pending()
        time.sleep(60)
