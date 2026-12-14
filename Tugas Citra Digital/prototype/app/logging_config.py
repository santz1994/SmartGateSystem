"""Konfigurasi logging aplikasi terpusat dengan rotasi file dan filter sanitasi kredensial.

Menyediakan:
- ``RotatingFileHandler`` untuk ``data/logs/smartgate.log`` (INFO+) dan ``data/logs/error.log`` (ERROR+).
- ``SensitiveDataFilter`` yang otomatis menyamarkan kredensial RTSP
  (``rtsp://user:pass@host`` -> ``rtsp://user:********@host``), token QR ``SGS1.*``,
  serta pola ``password=...`` sebelum pesan ditulis ke console maupun file log.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import config

_WIB = timezone(timedelta(hours=7), name="WIB")

_RTSP_CRED_RE = re.compile(r"((?:rtsp|rtsps|http|https)://[^:/@\s]+:)([^@\s]+)(@)", re.IGNORECASE)
_STICKER_TOKEN_RE = re.compile(r"SGS1\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+")
_PASSWORD_KV_RE = re.compile(r"(password\s*[=:]\s*)([^\s,;'\"]+)", re.IGNORECASE)

_CONFIGURED = False


def sanitize_log_text(text: str) -> str:
    """Samarkan kredensial RTSP, token stiker, dan password dari teks log."""
    if not text:
        return text
    out = _RTSP_CRED_RE.sub(r"\1********\3", text)
    out = _STICKER_TOKEN_RE.sub("SGS1.<REDACTED>", out)
    out = _PASSWORD_KV_RE.sub(r"\1********", out)
    return out


class SensitiveDataFilter(logging.Filter):
    """Filter logging yang menyamarkan kredensial pada pesan & argumen sebelum ditulis."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            rendered = record.getMessage()
        except Exception:
            rendered = str(record.msg)
        record.msg = sanitize_log_text(rendered)
        record.args = ()
        return True


def setup_logging(log_dir: Path | None = None, *, force: bool = False) -> logging.Logger:
    """Inisialisasi logger ``smartgate`` dengan rotasi file & filter sanitasi (idempoten)."""
    global _CONFIGURED
    logger = logging.getLogger("smartgate")
    if _CONFIGURED and not force:
        return logger

    target_dir = log_dir or config.LOG_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        try:
            handler.close()
        except Exception:
            pass

    logger.setLevel(logging.INFO)
    logger.propagate = False

    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    fmt.converter = lambda secs=None: datetime.fromtimestamp(  # type: ignore[assignment]
        secs if secs is not None else datetime.now(_WIB).timestamp(), _WIB
    ).timetuple()
    sanit_filter = SensitiveDataFilter()

    console = logging.StreamHandler()
    console.setLevel(logging.INFO)
    console.setFormatter(fmt)
    console.addFilter(sanit_filter)

    app_file = RotatingFileHandler(
        target_dir / "smartgate.log",
        maxBytes=10_000_000,
        backupCount=5,
        encoding="utf-8",
    )
    app_file.setLevel(logging.INFO)
    app_file.setFormatter(fmt)
    app_file.addFilter(sanit_filter)

    err_file = RotatingFileHandler(
        target_dir / "error.log",
        maxBytes=10_000_000,
        backupCount=5,
        encoding="utf-8",
    )
    err_file.setLevel(logging.ERROR)
    err_file.setFormatter(fmt)
    err_file.addFilter(sanit_filter)

    logger.addHandler(console)
    logger.addHandler(app_file)
    logger.addHandler(err_file)
    _CONFIGURED = True
    return logger
