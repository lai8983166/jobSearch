"""structlog setup — JSON Lines output to data/logs/collector-YYYYMMDD.jsonl."""

from __future__ import annotations

import logging
import sys
from datetime import UTC, datetime
from pathlib import Path

import structlog


def configure_logging(logs_dir: Path | str = "data/logs", level: str = "INFO") -> None:
    """Configure structlog + stdlib logging to emit JSON Lines per-day."""
    logs_path = Path(logs_dir)
    logs_path.mkdir(parents=True, exist_ok=True)
    log_file = logs_path / f"collector-{datetime.now(UTC).strftime('%Y%m%d')}.jsonl"

    # Reset root handlers so reconfigure is idempotent in tests.
    root = logging.getLogger()
    for h in list(root.handlers):
        root.removeHandler(h)

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(logging.Formatter("%(message)s"))

    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S")
    )

    logging.basicConfig(level=level, handlers=[file_handler, console_handler], force=True)

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(ensure_ascii=False),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, level.upper(), logging.INFO)
        ),
        logger_factory=structlog.PrintLoggerFactory(file=logging.getLogger().handlers[0]),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str | None = None):
    """Return a structlog logger bound to name."""
    return structlog.get_logger(name) if name else structlog.get_logger()
