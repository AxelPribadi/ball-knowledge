"""Pipeline orchestrator: silver → gold.

Entry point: `uv run pipeline` (defined in pyproject.toml [project.scripts]).
Skips the gold transform if silver produced zero new records.
"""

import sys
import time

from loguru import logger

from src.utils.logging_config import setup_logging


def run_silver() -> int:
    from src.transform.silver import run
    logger.info("Running silver transform ...")
    t0 = time.monotonic()
    count = run()
    logger.info(f"Silver complete in {time.monotonic() - t0:.1f}s")
    return count


def run_gold():
    from src.transform.gold import run
    logger.info("Running gold transform ...")
    t0 = time.monotonic()
    run()
    logger.info(f"Gold complete in {time.monotonic() - t0:.1f}s")


def main():
    setup_logging()
    logger.info("=== pipeline start ===")
    t0 = time.monotonic()
    try:
        count = run_silver()
        if count == 0:
            logger.info("No new records from silver — skipping gold")
        else:
            run_gold()
    except Exception:
        logger.exception("Pipeline failed")
        return 1
    logger.info(f"=== pipeline complete in {time.monotonic() - t0:.1f}s ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
