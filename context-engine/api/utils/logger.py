"""
api/utils/logger.py

Structured JSON logging via structlog.

Usage anywhere in the codebase:

    from api.utils.logger import get_logger

    log = get_logger(__name__)
    log.info("intent_extracted", source="browser", intent="recipe")
"""

import logging
import sys
from typing import Any

import structlog

from api.utils.config import get_settings


def _configure_structlog() -> None:
    """Configure structlog once at import time."""
    settings = get_settings()
    log_level = getattr(logging, settings.log_level.upper(), logging.INFO)

    # Standard library root logger — required for add_logger_name processor
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=log_level,
    )

    shared_processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        # NOTE: add_logger_name is only compatible with stdlib.LoggerFactory
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
    ]

    if settings.app_env == "production":
        shared_processors.append(structlog.processors.JSONRenderer())
    else:
        shared_processors.append(structlog.dev.ConsoleRenderer())

    structlog.configure(
        processors=shared_processors,
        wrapper_class=structlog.make_filtering_bound_logger(log_level),
        context_class=dict,
        # Use stdlib logger factory so add_logger_name works correctly
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )


_configure_structlog()


def get_logger(name: str) -> structlog.BoundLogger:
    """Return a named structlog logger bound to the given module name."""
    return structlog.get_logger(name)
