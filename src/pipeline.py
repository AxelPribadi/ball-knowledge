"""Pipeline orchestrator: silver → gold.

Entry point: `uv run pipeline` (defined in pyproject.toml [project.scripts]).
Skips the gold transform if silver produced zero new records.
"""

import logging
import sys
import time

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger(__name__)


def run_silver() -> int:
    from src.transform.silver import run
    log.info("Running silver transform ...")
    t0 = time.monotonic()
    count = run()
    log.info("Silver complete in %.1fs", time.monotonic() - t0)
    return count


def run_gold():
    from src.transform.gold import run
    log.info("Running gold transform ...")
    t0 = time.monotonic()
    run()
    log.info("Gold complete in %.1fs", time.monotonic() - t0)


def main():
    print("\n========================================\n")
    log.info("=== pipeline start ===")
    t0 = time.monotonic()
    try:
        count = run_silver()
        if count == 0:
            log.info("No new records from silver — skipping gold")
        else:
            run_gold()
    except Exception:
        log.exception("Pipeline failed")
        return 1
    log.info("=== pipeline complete in %.1fs ===", time.monotonic() - t0)
    print("\n========================================\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
