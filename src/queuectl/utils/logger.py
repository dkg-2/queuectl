"""Structured logging utility for QueueCTL."""

import logging
import os
import sys
from pathlib import Path


def get_logger(name: str = "queuectl") -> logging.Logger:
    """Get a configured logger instance.

    Args:
        name: Logger name, typically the module name or worker ID.

    Returns:
        Configured logging.Logger instance.
    """
    logger = logging.getLogger(name)

    # Avoid adding duplicate handlers if already configured
    if logger.handlers:
        return logger

    log_level = os.environ.get("QUEUECTL_LOG_LEVEL", "INFO").upper()
    logger.setLevel(getattr(logging, log_level, logging.INFO))

    # Console handler
    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setLevel(logging.DEBUG)
    console_format = logging.Formatter(
        fmt="[%(asctime)s] [%(name)s] [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    console_handler.setFormatter(console_format)
    logger.addHandler(console_handler)

    # File handler (optional — only if log directory exists)
    try:
        log_dir = Path.home() / ".queuectl"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / "queuectl.log"

        file_handler = logging.FileHandler(str(log_file), encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_format = logging.Formatter(
            fmt="[%(asctime)s] [%(name)s] [%(levelname)s] %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S",
        )
        file_handler.setFormatter(file_format)
        logger.addHandler(file_handler)
    except OSError:
        # If we can't create the log file, just use console
        pass

    return logger
