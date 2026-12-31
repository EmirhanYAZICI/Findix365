"""
src/core/logger.py
------------------
Centralized logging configuration.
- Writes rotating debug logs to logs/app.log (5 MB max, 3 backups).
- Emits WARNING+ (or LOG_LEVEL from .env) to console.
- Suppresses verbose third-party loggers (selenium, urllib3, WDM, charset_normalizer).
"""
import logging
from logging.handlers import RotatingFileHandler
import os
import sys

from src.core.paths import get_data_path

_LOG_DIR = get_data_path("logs")
os.makedirs(_LOG_DIR, exist_ok=True)

_LOG_FILE = os.path.join(_LOG_DIR, "app.log")

_NOISY_LOGGERS = (
  "selenium",
  "selenium.webdriver.remote.remote_connection",
  "urllib3",
  "urllib3.connectionpool",
  "WDM",
  "charset_normalizer",
)

_configured = False


def _pick_console_stream():
  """Return a writable console stream, or None in windowed PyInstaller builds."""
  for candidate in (sys.stderr, sys.stdout):
    if candidate is not None and hasattr(candidate, "write"):
      return candidate
  return None


def get_logger(name: str) -> logging.Logger:
  """Configure root handlers once and return a named logger."""
  global _configured

  root = logging.getLogger()
  if not _configured:
    root.setLevel(logging.DEBUG)

    fh = RotatingFileHandler(
      _LOG_FILE,
      maxBytes=5 * 1024 * 1024,
      backupCount=3,
      encoding="utf-8",
    )
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(logging.Formatter(
      "%(asctime)s [%(levelname)-8s] %(name)s: %(message)s",
      datefmt="%Y-%m-%d %H:%M:%S",
    ))
    root.addHandler(fh)

    stream = _pick_console_stream()
    if stream is not None:
      env_lvl = os.getenv("LOG_LEVEL", "WARNING").strip().upper()
      console_level = getattr(logging, env_lvl, logging.WARNING)
      ch = logging.StreamHandler(stream)
      ch.setLevel(console_level)
      ch.setFormatter(logging.Formatter(
        "[%(levelname)s] %(name)s: %(message)s"
      ))
      root.addHandler(ch)

    for noisy in _NOISY_LOGGERS:
      logging.getLogger(noisy).setLevel(logging.WARNING)

    _configured = True

  return logging.getLogger(name)
