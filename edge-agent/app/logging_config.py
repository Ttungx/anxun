"""Shared logging configuration for edge-agent modules.

Previously, ``setup_logger()`` was duplicated verbatim in main.py,
flow_processor.py, and traffic_tokenizer.py.  This module is the single
source — import and call :func:`setup_logger` with the service name.
"""

from __future__ import annotations

import os
import sys

from loguru import logger

LOG_FORMAT = (
    "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
    "<level>{level: <8}</level> | "
    "<cyan>{service}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
    "<level>{message}</level>"
)

_JSON_FORMAT = (
    '{"timestamp": "{time:YYYY-MM-DDTHH:mm:ss.SSSZ}", '
    '"level": "{level}", "service": "{service}", '
    '"function": "{function}", "line": {line}, "message": "{message}"}'
)


def setup_logger(service: str = "edge-agent"):
    """Configure the global loguru logger and return a bound logger.

    Parameters
    ----------
    service:
        Name shown in the ``service`` field (e.g. ``"edge-agent"``,
        ``"svm-filter"``).
    """
    logger.remove()
    log_level = os.environ.get("LOG_LEVEL", "INFO").upper()
    log_format = os.environ.get("LOG_FORMAT", "console").lower()

    format_str = _JSON_FORMAT if log_format == "json" else LOG_FORMAT.replace("{service}", service)

    logger.add(
        sink=sys.stdout,
        format=format_str,
        level=log_level,
        colorize=(log_format != "json"),
        enqueue=True,
    )
    return logger.bind(service=service)
