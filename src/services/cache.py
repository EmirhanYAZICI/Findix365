"""
src/services/cache.py
---------------------
Thread-safe JSON cache for scraped map place details.

- TTL: 7 days (604,800 seconds)
- Cache key: SHA-256 hash of the place URL or lookup key
- Atomic file replacement via temporary file
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time

from src.core.logger import get_logger
from src.core.paths import get_data_path

logger = get_logger("cache")

_CACHE_TTL: int = 7 * 24 * 3600
_MAX_CACHE_ENTRIES: int = 500


class MapsCacheService:
  """JSON-backed cache for Google Maps and geocoding results."""

  def __init__(self, cache_file: str | None = None) -> None:
    if cache_file:
      self._file = cache_file
      parent = os.path.dirname(self._file)
      if parent:
        os.makedirs(parent, exist_ok=True)
    else:
      cache_dir = get_data_path("cache")
      os.makedirs(cache_dir, exist_ok=True)
      self._file = os.path.join(cache_dir, "maps_cache.json")
    self._lock = threading.RLock()
    self._data: dict = self._load()

  def _load(self) -> dict:
    try:
      if os.path.exists(self._file):
        with open(self._file, "r", encoding="utf-8") as fh:
          loaded = json.load(fh)
          return loaded if isinstance(loaded, dict) else {}
    except Exception as exc:
      logger.warning("Failed to load cache: %s", exc)
    return {}

  def _save(self) -> None:
    tmp_path = f"{self._file}.tmp"
    try:
      with open(tmp_path, "w", encoding="utf-8") as fh:
        json.dump(self._data, fh, ensure_ascii=False, separators=(",", ":"))
      os.replace(tmp_path, self._file)
    except Exception as exc:
      logger.warning("Failed to save cache: %s", exc)
      try:
        if os.path.exists(tmp_path):
          os.remove(tmp_path)
      except OSError:
        pass

  @staticmethod
  def _key(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()

  def _is_valid(self, entry: dict) -> bool:
    return isinstance(entry, dict) and (time.time() - entry.get("ts", 0) < _CACHE_TTL)

  def get(self, url: str) -> dict | None:
    """Return cached data for a URL if valid, otherwise None."""
    with self._lock:
      k = self._key(url)
      entry = self._data.get(k)
      if entry:
        if self._is_valid(entry):
          return entry.get("data")
        del self._data[k]
    return None

  def _prune_unlocked(self, keep_max: int = _MAX_CACHE_ENTRIES) -> int:
    removed = 0
    expired = [k for k, v in self._data.items() if not self._is_valid(v)]
    for k in expired:
      self._data.pop(k, None)
      removed += 1
    if len(self._data) > keep_max:
      ordered = sorted(
        self._data.items(),
        key=lambda kv: kv[1].get("ts", 0) if isinstance(kv[1], dict) else 0,
      )
      for k, _ in ordered[: len(self._data) - keep_max]:
        self._data.pop(k, None)
        removed += 1
    return removed

  def prune_expired(self) -> int:
    """Remove expired or overflow cache entries and compact file on disk."""
    with self._lock:
      removed = self._prune_unlocked()
      if removed > 0:
        self._save()
      return removed

  def set(self, url: str, data: dict) -> None:
    """Store scraped data for a URL in cache."""
    with self._lock:
      self._data[self._key(url)] = {"ts": time.time(), "data": data}
      self._prune_unlocked()
      self._save()
    logger.debug("Cache updated: %s...", url[:50])

  @property
  def cache_file(self) -> str:
    return self._file

  def clear(self) -> None:
    """Clear all cached entries and remove or reset the backing cache file."""
    with self._lock:
      self._data.clear()
      try:
        if os.path.isfile(self._file):
          os.remove(self._file)
      except OSError:
        self._save()
    logger.info("Maps cache cleared.")

  def stats(self) -> dict:
    """Return {'total': N, 'valid': M, 'size_kb': K, 'max_entries': cap}."""
    with self._lock:
      valid = sum(1 for e in self._data.values() if self._is_valid(e))
      size_b = os.path.getsize(self._file) if os.path.isfile(self._file) else 0
      return {
        "total": len(self._data),
        "valid": valid,
        "size_kb": round(size_b / 1024.0, 1),
        "max_entries": _MAX_CACHE_ENTRIES,
      }


maps_cache = MapsCacheService()
