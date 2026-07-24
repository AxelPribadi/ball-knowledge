"""Central loguru configuration for the pipeline.

Call ``setup_logging()`` once at each entry point (orchestrator, pipeline,
scheduler, controller). Everywhere else, just ``from loguru import logger``
and use ``logger.info(...)`` etc. — the sinks configured here apply globally.

Environment:
    LOG_LEVEL   minimum level for both sinks (default: INFO)
    LOG_DIR     directory for the rotating log file (default: logs)
"""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from loguru import logger

load_dotenv()

_configured = False

_CONSOLE_FORMAT = (
    "<green>{time:YYYY-MM-DD HH:mm:ss}</green> "
    "<level>[{level}]</level> "
    "<cyan>{name}</cyan> - <level>{message}</level>"
)
_FILE_FORMAT = (
    "{time:YYYY-MM-DD HH:mm:ss} [{level}] {name}:{function}:{line} - {message}"
)


def setup_logging(*, force: bool = False) -> None:
    """Configure loguru with a colorized console sink and a rotating file sink.

    Idempotent: repeated calls are no-ops unless ``force=True``, so it is safe
    for nested entry points (scheduler -> orchestrator -> pipeline) to each call it.
    """
    global _configured
    if _configured and not force:
        return

    level = os.getenv("LOG_LEVEL", "INFO").upper()
    log_dir = Path(os.getenv("LOG_DIR", "logs"))
    log_dir.mkdir(parents=True, exist_ok=True)

    logger.remove()
    logger.add(sys.stderr, level=level, format=_CONSOLE_FORMAT, colorize=True)
    logger.add(
        log_dir / "ball-knowledge.log",
        level=level,
        format=_FILE_FORMAT,
        rotation="10 MB",
        retention="14 days",
        compression="zip",
        enqueue=True,  # thread/process-safe — controller & orchestrator run work in executors
        backtrace=True,
        diagnose=False,
    )
    _configured = True
