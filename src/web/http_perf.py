"""Lightweight HTTP performance primitives for Findix365.

Provides:
- FastThreadingHTTPServer with TCP_NODELAY and graceful disconnect handling
- StaticAssetCache with in-memory bytes, ETag/304, and pre-compressed gzip
- Thread-safe TTLCache for expensive read-only diagnostics
- Response gzip negotiation for JSON/HTML/JS/CSS payloads
"""

from __future__ import annotations

import ctypes
import gzip
import hashlib
import mimetypes
import os
import socket
import sys
import threading
import time
from collections import OrderedDict
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

_COMPRESSIBLE_PREFIXES = (
    "application/json",
    "text/",
    "application/javascript",
    "application/xml",
    "image/svg+xml",
)


def is_compressible(content_type: str) -> bool:
    ctype = (content_type or "").split(";", 1)[0].strip().lower()
    return ctype.startswith(_COMPRESSIBLE_PREFIXES)


def accepts_gzip(headers: Any) -> bool:
    enc = (headers.get("Accept-Encoding") or "").lower() if headers is not None else ""
    if not enc:
        return False
    explicit_gzip: float | None = None
    wildcard_q: float | None = None
    for part in enc.split(","):
        token = part.strip()
        if not token:
            continue
        segs = [s.strip() for s in token.split(";")]
        coding = segs[0]
        if coding not in ("gzip", "*"):
            continue
        q = 1.0
        for param in segs[1:]:
            if param.startswith("q="):
                try:
                    q = float(param[2:])
                except ValueError:
                    q = 0.0
        if coding == "gzip":
            explicit_gzip = q
        elif coding == "*":
            wildcard_q = q
    if explicit_gzip is not None:
        return explicit_gzip > 0.0
    if wildcard_q is not None:
        return wildcard_q > 0.0
    return False


def etag_matches(if_none_match: str, etag: str) -> bool:
    """RFC 9110 weak comparison for If-None-Match (handles lists, weak W/ prefix, and '*')."""
    raw = (if_none_match or "").strip()
    if not raw or not etag:
        return False
    if raw == "*":
        return True
    target = etag.strip()
    if target.startswith("W/"):
        target = target[2:].strip()
    for candidate in raw.split(","):
        tok = candidate.strip()
        if tok.startswith("W/"):
            tok = tok[2:].strip()
        if tok == target:
            return True
    return False


def compress_gzip(data: bytes, level: int = 4) -> bytes:
    if not data:
        return b""
    return gzip.compress(data, compresslevel=level)


def maybe_gzip(data: bytes, content_type: str, headers: Any, min_bytes: int = 1024) -> tuple[bytes, bool]:
    """Compress response body with gzip when beneficial and accepted by client."""
    if len(data) < min_bytes or not is_compressible(content_type) or not accepts_gzip(headers):
        return data, False
    gz = compress_gzip(data, level=4)
    if len(gz) < len(data):
        return gz, True
    return data, False


class FastThreadingHTTPServer(ThreadingHTTPServer):
    """Low-latency loopback HTTP server with TCP_NODELAY and quiet disconnect handling."""

    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 128

    def finish_request(self, request, client_address) -> None:
        try:
            request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass
        super().finish_request(request, client_address)

    def handle_error(self, request, client_address) -> None:
        exc = None
        try:
            import sys
            exc = sys.exc_info()[1]
        except Exception:
            pass
        if isinstance(exc, (ConnectionResetError, BrokenPipeError, ConnectionAbortedError, TimeoutError)):
            return
        if isinstance(exc, OSError) and getattr(exc, "winerror", None) in (10053, 10054):
            return
        super().handle_error(request, client_address)


def get_process_memory_mb() -> dict[str, float]:
    """Return current and peak process RAM (Working Set / RSS) in MB without external deps."""
    rss_mb = 0.0
    peak_mb = 0.0
    if sys.platform == "win32":
        try:
            class _PMC(ctypes.Structure):
                _fields_ = [
                    ("cb", ctypes.c_ulong),
                    ("PageFaultCount", ctypes.c_ulong),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            pmc = _PMC()
            pmc.cb = ctypes.sizeof(_PMC)
            kernel32 = ctypes.windll.kernel32
            kernel32.GetCurrentProcess.restype = ctypes.c_void_p
            proc = kernel32.GetCurrentProcess()
            psapi = ctypes.windll.psapi
            psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(_PMC), ctypes.c_ulong]
            psapi.GetProcessMemoryInfo.restype = ctypes.c_int
            ok = psapi.GetProcessMemoryInfo(proc, ctypes.byref(pmc), pmc.cb)
            if ok:
                rss_mb = pmc.WorkingSetSize / (1024.0 * 1024.0)
                peak_mb = pmc.PeakWorkingSetSize / (1024.0 * 1024.0)
        except Exception:
            pass
    else:
        try:
            import resource
            usage = resource.getrusage(resource.RUSAGE_SELF)
            rss_mb = (usage.ru_maxrss / 1024.0) if sys.platform != "darwin" else (usage.ru_maxrss / (1024.0 * 1024.0))
            peak_mb = rss_mb
        except Exception:
            pass
    return {"rss_mb": round(rss_mb, 2), "peak_mb": round(peak_mb, 2)}


class StaticAssetCache:
    """Bounded LRU in-memory static asset cache with mtime invalidation, ETag, and gzip."""

    def __init__(self, max_entries: int = 48) -> None:
        self._lock = threading.Lock()
        self._max_entries = max(8, int(max_entries))
        self._entries: OrderedDict[str, tuple[int, int, str, str, bytes, bytes]] = OrderedDict()

    def get(self, file_path: Path, default_type: str) -> dict | None:
        if not file_path.is_file():
            return None
        key = str(file_path)
        st = file_path.stat()
        mtime_ns = st.st_mtime_ns
        size = st.st_size
        with self._lock:
            cached = self._entries.get(key)
            if cached and cached[0] == mtime_ns and cached[1] == size:
                self._entries.move_to_end(key)
                _, _, ctype, etag, raw, gz = cached
                return {"content_type": ctype, "etag": etag, "raw": raw, "gz": gz}

        raw = file_path.read_bytes()
        suffix = file_path.suffix.lower()
        forced_types = {
            ".js": "application/javascript; charset=utf-8",
            ".mjs": "application/javascript; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".html": "text/html; charset=utf-8",
            ".svg": "image/svg+xml",
            ".json": "application/json; charset=utf-8",
        }
        if suffix in forced_types:
            ctype = forced_types[suffix]
        else:
            mime, _ = mimetypes.guess_type(key)
            ctype = mime or default_type
            if ctype.startswith("text/") or ctype == "application/javascript":
                if "charset=" not in ctype:
                    ctype = f"{ctype}; charset=utf-8"
        etag = f'"{hashlib.sha1(raw).hexdigest()[:20]}"'
        gz = compress_gzip(raw, level=5) if (len(raw) >= 1024 and is_compressible(ctype)) else b""
        if gz and len(gz) >= len(raw):
            gz = b""
        with self._lock:
            self._entries[key] = (mtime_ns, size, ctype, etag, raw, gz)
            self._entries.move_to_end(key)
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)
        return {"content_type": ctype, "etag": etag, "raw": raw, "gz": gz}

    def clear(self) -> int:
        with self._lock:
            count = len(self._entries)
            self._entries.clear()
            return count

    def stats(self) -> dict[str, Any]:
        with self._lock:
            raw_b = sum(len(v[4]) for v in self._entries.values())
            gz_b = sum(len(v[5]) for v in self._entries.values())
            return {
                "entries": len(self._entries),
                "max_entries": self._max_entries,
                "raw_kb": round(raw_b / 1024.0, 1),
                "gz_kb": round(gz_b / 1024.0, 1),
                "total_kb": round((raw_b + gz_b) / 1024.0, 1),
            }


class TTLCache:
    """Bounded thread-safe TTL cache for expensive read-only diagnostics."""

    def __init__(self, max_entries: int = 128) -> None:
        self._lock = threading.Lock()
        self._max_entries = max(16, int(max_entries))
        self._store: OrderedDict[str, tuple[float, Any]] = OrderedDict()

    def get_or_compute(self, key: str, ttl_sec: float, fn: Callable[[], Any], force: bool = False) -> Any:
        now = time.monotonic()
        if not force:
            with self._lock:
                hit = self._store.get(key)
                if hit and hit[0] > now:
                    self._store.move_to_end(key)
                    return hit[1]
        val = fn()
        with self._lock:
            expired = [k for k, (exp, _) in self._store.items() if exp <= now]
            for k in expired:
                self._store.pop(k, None)
            self._store[key] = (now + ttl_sec, val)
            self._store.move_to_end(key)
            while len(self._store) > self._max_entries:
                self._store.popitem(last=False)
        return val

    def invalidate(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._store.clear()
            else:
                self._store.pop(key, None)

    def clear(self) -> int:
        with self._lock:
            count = len(self._store)
            self._store.clear()
            return count

    def stats(self) -> dict[str, int]:
        now = time.monotonic()
        with self._lock:
            valid = sum(1 for exp, _ in self._store.values() if exp > now)
            return {"entries": len(self._store), "valid": valid, "max_entries": self._max_entries}
