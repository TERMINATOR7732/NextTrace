"""Structured local logging with mandatory secret redaction."""

from __future__ import annotations

import logging
import re
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from nexttrace_agent.platform.permissions import (
    restrict_directory_permissions,
    restrict_file_permissions,
)

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE),
    re.compile(r"(ntda?_[A-Za-z0-9_\-]+)"),
    re.compile(r"(NT-AG-[A-Za-z0-9_\-]+)"),
    re.compile(r"(ntec_[A-Za-z0-9_\-]+)"),
    re.compile(
        r'("(?:device_token|enrollment_code|authorization|token)"\s*:\s*")[^"]+(")',
        re.IGNORECASE,
    ),
)


def redact_secrets(text: str) -> str:
    """Redact known bearer tokens, enrollment codes, and credential fields from text."""
    redacted = text
    redacted = _SECRET_PATTERNS[0].sub(r"\1[REDACTED]", redacted)
    redacted = _SECRET_PATTERNS[1].sub("[REDACTED_DEVICE_TOKEN]", redacted)
    redacted = _SECRET_PATTERNS[2].sub("[REDACTED_ENROLLMENT_CODE]", redacted)
    redacted = _SECRET_PATTERNS[3].sub("[REDACTED_ENROLLMENT_CODE]", redacted)
    redacted = _SECRET_PATTERNS[4].sub(r"\1[REDACTED]\2", redacted)
    return redacted


class SecretRedactionFilter(logging.Filter):
    """Logging filter that redacts secrets before records reach any handler."""

    def filter(self, record: logging.LogRecord) -> bool:
        rendered = record.getMessage()
        sanitized = redact_secrets(rendered)
        if sanitized != rendered:
            record.msg = sanitized
            record.args = ()
        if record.exc_info and record.exc_text:
            record.exc_text = redact_secrets(record.exc_text)
        return True


def configure_logging(log_dir: Path, *, verbose: bool = False) -> logging.Logger:
    """Configure the NextTrace agent logger with console and rotating file output."""
    restrict_directory_permissions(log_dir)
    log_path = log_dir / "nexttrace-agent.log"

    logger = logging.getLogger("nexttrace_agent")
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    logger.handlers.clear()
    logger.propagate = False

    formatter = logging.Formatter(
        fmt="%(asctime)s %(levelname)s %(name)s - %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
    )
    redactor = SecretRedactionFilter()

    file_handler = RotatingFileHandler(
        log_path,
        maxBytes=1_048_576,
        backupCount=3,
        encoding="utf-8",
    )
    restrict_file_permissions(log_path)
    file_handler.setLevel(logging.DEBUG if verbose else logging.INFO)
    file_handler.setFormatter(formatter)
    file_handler.addFilter(redactor)

    logger.addHandler(file_handler)
    if sys.stderr is not None:
        stream_handler = logging.StreamHandler()
        stream_handler.setLevel(logging.DEBUG if verbose else logging.INFO)
        stream_handler.setFormatter(formatter)
        stream_handler.addFilter(redactor)
        logger.addHandler(stream_handler)
    return logger
