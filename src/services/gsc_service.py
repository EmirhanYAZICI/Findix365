"""Google Search Console (GSC) integration service for Findix365.

Supports two 100% real data ingestion modes (zero fake metrics):
1. Live GSC API (OAuth 2.0 Bearer access token -> searchAnalytics/query)
2. Direct GSC CSV Export import (English & Turkish Search Console headers)

All credentials stay inside gitignored logs/channel_credentials.json.
All ingested rows are persisted in SQLite (`gsc_snapshots` table).
"""

from __future__ import annotations

import csv
import datetime
import io
import json
import re
import sqlite3
import urllib.parse
from typing import Any

import requests

from src.core.logger import get_logger
from src.services.inventory_sync import get_channel_secret, set_channel_secret

logger = get_logger("gsc_service")

GSC_DIMENSIONS = ("date", "query", "page", "country", "device")


def ensure_gsc_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS gsc_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            property_url TEXT NOT NULL,
            dimension TEXT NOT NULL,
            dim_key TEXT NOT NULL,
            clicks INTEGER NOT NULL DEFAULT 0,
            impressions INTEGER NOT NULL DEFAULT 0,
            ctr REAL NOT NULL DEFAULT 0.0,
            position REAL NOT NULL DEFAULT 0.0,
            date_start TEXT DEFAULT '',
            date_end TEXT DEFAULT '',
            source TEXT DEFAULT 'csv',
            imported_at TEXT NOT NULL,
            UNIQUE(property_url, dimension, dim_key, date_start, date_end)
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_gsc_prop_dim ON gsc_snapshots(property_url, dimension)"
    )


def get_gsc_config() -> dict[str, Any]:
    sec = get_channel_secret("gsc")
    tok = str(sec.get("bearer_token") or "")
    return {
        "property_url": str(sec.get("base_url") or ""),
        "has_token": bool(tok),
        "token_hint": f"••••{tok[-4:]}" if len(tok) > 8 else ("••••" if tok else ""),
    }


def save_gsc_config(property_url: str, access_token: str = "") -> dict[str, Any]:
    prop = str(property_url or "").strip()
    set_channel_secret(
        "gsc",
        bearer_token=str(access_token or "").strip(),
        extra={"base_url": prop} if prop else {},
    )
    return get_gsc_config()


def _parse_num(raw: Any) -> float:
    s = str(raw if raw is not None else "0").strip().replace("%", "").replace("\u00a0", "").replace(" ", "")
    if not s:
        return 0.0
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        # Handle Turkish decimal comma vs thousands comma
        parts = s.split(",")
        if len(parts) == 2 and len(parts[1]) <= 2:
            s = s.replace(",", ".")
        else:
            s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return 0.0


def _normalize_col(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "").lstrip("\ufeff").strip().lower())


def parse_gsc_csv_import(raw_text: str, filename_hint: str = "") -> tuple[str, list[dict[str, Any]]]:
    """Parse real Google Search Console CSV export (English or Turkish columns)."""
    text = (raw_text or "").lstrip("\ufeff").strip()
    if not text:
        return "query", []

    sample = text[:2048]
    delim = ";" if sample.count(";") > sample.count(",") else ("\t" if sample.count("\t") > sample.count(",") else ",")
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    if not reader.fieldnames:
        return "query", []

    headers = {_normalize_col(h): h for h in reader.fieldnames}

    dim_candidates = [
        ("date", ("date", "tarih", "gün")),
        ("query", ("top queries", "query", "queries", "en çok yapılan sorgular", "sorgular", "sorgu", "anahtar kelime")),
        ("page", ("top pages", "page", "pages", "en popüler sayfalar", "sayfalar", "sayfa", "url")),
        ("country", ("country", "countries", "ülke", "ülkeler")),
        ("device", ("device", "devices", "cihaz", "cihazlar")),
    ]

    dim_name = ""
    dim_col = ""
    for dname, aliases in dim_candidates:
        for al in aliases:
            if al in headers:
                dim_name, dim_col = dname, headers[al]
                break
        if dim_col:
            break

    if not dim_col:
        # Fallback to first column + filename hint
        dim_col = reader.fieldnames[0]
        fh = (filename_hint or "").lower()
        if "date" in fh or "tarih" in fh or "chart" in fh:
            dim_name = "date"
        elif "page" in fh or "sayfa" in fh:
            dim_name = "page"
        elif "countr" in fh or "ulke" in fh or "ülke" in fh:
            dim_name = "country"
        elif "device" in fh or "cihaz" in fh:
            dim_name = "device"
        else:
            dim_name = "query"

    def find_metric(aliases: tuple[str, ...]) -> str | None:
        for al in aliases:
            if al in headers:
                return headers[al]
        for hk, orig in headers.items():
            if any(al in hk for al in aliases):
                return orig
        return None

    col_clicks = find_metric(("clicks", "tıklamalar", "tiklamalar", "tıklama"))
    col_impr = find_metric(("impressions", "gösterimler", "gosterimler", "gösterim"))
    col_ctr = find_metric(("ctr", "to", "tıklama oranı"))
    col_pos = find_metric(("position", "konum", "sıra", "sira"))

    rows: list[dict[str, Any]] = []
    for raw_r in reader:
        key_val = str(raw_r.get(dim_col) or "").strip()
        if not key_val:
            continue
        clicks = int(round(_parse_num(raw_r.get(col_clicks, 0)))) if col_clicks else 0
        impressions = int(round(_parse_num(raw_r.get(col_impr, 0)))) if col_impr else 0
        raw_ctr_str = str(raw_r.get(col_ctr, "") or "") if col_ctr else ""
        if raw_ctr_str:
            ctr_val = _parse_num(raw_ctr_str)
            if "%" not in raw_ctr_str and 0 < ctr_val <= 1.0:
                ctr_val = ctr_val * 100.0
        elif impressions > 0:
            ctr_val = (clicks / impressions) * 100.0
        else:
            ctr_val = 0.0
        pos_val = _parse_num(raw_r.get(col_pos, 0)) if col_pos else 0.0
        rows.append({
            "dimension": dim_name,
            "dim_key": key_val[:260],
            "clicks": max(0, clicks),
            "impressions": max(0, impressions),
            "ctr": round(max(0.0, min(100.0, ctr_val)), 2),
            "position": round(max(0.0, pos_val), 2),
        })
    return dim_name, rows


def save_gsc_rows(
    db,
    property_url: str,
    rows: list[dict[str, Any]],
    date_start: str = "",
    date_end: str = "",
    source: str = "csv",
) -> int:
    if not rows:
        return 0
    prop = (property_url or "imported-site").strip()
    now_ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    saved = 0
    with db._get_connection() as conn:
        ensure_gsc_tables(conn)
        for r in rows:
            dim = str(r.get("dimension") or "query").strip().lower()
            if dim not in GSC_DIMENSIONS:
                continue
            dkey = str(r.get("dim_key") or "").strip()[:260]
            if not dkey:
                continue
            conn.execute(
                """
                INSERT INTO gsc_snapshots (
                    property_url, dimension, dim_key, clicks, impressions, ctr, position,
                    date_start, date_end, source, imported_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(property_url, dimension, dim_key, date_start, date_end) DO UPDATE SET
                    clicks=excluded.clicks,
                    impressions=excluded.impressions,
                    ctr=excluded.ctr,
                    position=excluded.position,
                    source=excluded.source,
                    imported_at=excluded.imported_at
                """,
                (
                    prop, dim, dkey,
                    int(r.get("clicks") or 0),
                    int(r.get("impressions") or 0),
                    float(r.get("ctr") or 0.0),
                    float(r.get("position") or 0.0),
                    date_start, date_end, source, now_ts,
                ),
            )
            saved += 1
        conn.commit()
    return saved


def fetch_gsc_search_analytics(
    property_url: str,
    access_token: str = "",
    days: int = 28,
    row_limit: int = 250,
    timeout: int = 12,
) -> tuple[bool, str, dict[str, Any]]:
    """Query live Google Search Console API (`searchAnalytics/query`) using an OAuth 2.0 Bearer token."""
    prop = str(property_url or "").strip()
    sec = get_channel_secret("gsc")
    tok = str(access_token or "").strip()
    if not tok or tok.startswith("••••"):
        tok = str(sec.get("bearer_token") or "").strip()
    if not prop:
        return False, "Enter a Search Console property URL (e.g. sc-domain:example.com or https://example.com/).", {}
    if not tok:
        return False, "Enter a Google OAuth 2.0 Access Token (scope: webmasters.readonly) or import a GSC CSV export.", {}

    d_count = max(7, min(365, int(days or 28)))
    end_d = datetime.date.today() - datetime.timedelta(days=2)
    start_d = end_d - datetime.timedelta(days=d_count - 1)
    s_str = start_d.isoformat()
    e_str = end_d.isoformat()

    encoded_site = urllib.parse.quote(prop, safe="")
    endpoint = f"https://www.googleapis.com/webmasters/v3/sites/{encoded_site}/searchAnalytics/query"
    headers = {
        "Authorization": f"Bearer {tok}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    all_rows: list[dict[str, Any]] = []
    try:
        for dim in GSC_DIMENSIONS:
            body = {
                "startDate": s_str,
                "endDate": e_str,
                "dimensions": [dim],
                "rowLimit": min(500, max(10, int(row_limit))),
            }
            resp = requests.post(endpoint, headers=headers, json=body, timeout=timeout, allow_redirects=False)
            if resp.status_code != 200:
                return False, f"Google Search Console API HTTP {resp.status_code}: {resp.text[:180]}", {"status_code": resp.status_code}
            items = (resp.json() or {}).get("rows") or []
            for it in items:
                keys = it.get("keys") or [""]
                clicks = int(round(float(it.get("clicks") or 0)))
                impr = int(round(float(it.get("impressions") or 0)))
                ctr_pct = round(float(it.get("ctr") or 0.0) * 100.0, 2)
                pos = round(float(it.get("position") or 0.0), 2)
                all_rows.append({
                    "dimension": dim,
                    "dim_key": str(keys[0] or "")[:260],
                    "clicks": clicks,
                    "impressions": impr,
                    "ctr": ctr_pct,
                    "position": pos,
                })
        return True, f"Fetched {len(all_rows)} rows from Search Console ({s_str} .. {e_str}).", {
            "property_url": prop,
            "date_start": s_str,
            "date_end": e_str,
            "rows": all_rows,
        }
    except Exception as exc:
        logger.warning("GSC live query error: %s", exc)
        return False, f"GSC connection failed: {exc}", {}


def get_gsc_dashboard_summary(db, property_url: str = "") -> dict[str, Any]:
    """Build real aggregated KPIs, date chart series, and dimension tables from SQLite `gsc_snapshots`."""
    with db._get_connection() as conn:
        ensure_gsc_tables(conn)
        props = [r[0] for r in conn.execute("SELECT DISTINCT property_url FROM gsc_snapshots ORDER BY property_url").fetchall()]
        active_prop = property_url if (property_url and property_url in props) else (props[0] if props else "")
        if not active_prop:
            return {
                "properties": [],
                "active_property": "",
                "config": get_gsc_config(),
                "summary": {"clicks": 0, "impressions": 0, "avg_ctr": 0.0, "avg_position": 0.0, "last_import": ""},
                "dates": [],
                "queries": [],
                "pages": [],
                "countries": [],
                "devices": [],
            }
        raw = conn.execute(
            "SELECT dimension, dim_key, clicks, impressions, ctr, position, source, imported_at "
            "FROM gsc_snapshots WHERE property_url=? ORDER BY clicks DESC, impressions DESC",
            (active_prop,),
        ).fetchall()

    buckets: dict[str, list[dict[str, Any]]] = {d: [] for d in GSC_DIMENSIONS}
    last_import = ""
    for dim, dkey, clicks, impr, ctr, pos, src, imp_at in raw:
        if imp_at and imp_at > last_import:
            last_import = imp_at
        if dim in buckets:
            buckets[dim].append({
                "key": dkey,
                "clicks": int(clicks),
                "impressions": int(impr),
                "ctr": float(ctr),
                "position": float(pos),
                "source": src,
            })

    # Sort date series chronologically
    buckets["date"].sort(key=lambda x: x["key"])

    # Aggregate totals from date -> query -> page (avoid double-counting across dimensions!)
    ref_rows = buckets["date"] or buckets["query"] or buckets["page"] or buckets["country"]
    tot_clicks = sum(r["clicks"] for r in ref_rows)
    tot_impr = sum(r["impressions"] for r in ref_rows)
    avg_ctr = round((tot_clicks / tot_impr) * 100.0, 2) if tot_impr > 0 else 0.0
    if ref_rows:
        w_sum = sum(r["position"] * max(1, r["impressions"]) for r in ref_rows)
        w_tot = sum(max(1, r["impressions"]) for r in ref_rows)
        avg_pos = round(w_sum / max(1, w_tot), 2)
    else:
        avg_pos = 0.0

    return {
        "properties": props,
        "active_property": active_prop,
        "config": get_gsc_config(),
        "summary": {
            "clicks": tot_clicks,
            "impressions": tot_impr,
            "avg_ctr": avg_ctr,
            "avg_position": avg_pos,
            "last_import": last_import,
            "row_count": len(raw),
        },
        "dates": buckets["date"][-180:],
        "queries": buckets["query"][:150],
        "pages": buckets["page"][:150],
        "countries": buckets["country"][:60],
        "devices": buckets["device"][:20],
    }


def export_gsc_csv(db, property_url: str = "") -> str:
    data = get_gsc_dashboard_summary(db, property_url=property_url)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["property_url", "dimension", "key", "clicks", "impressions", "ctr_pct", "position"])
    prop = data["active_property"]
    for dim, col_name in (("date", "dates"), ("query", "queries"), ("page", "pages"), ("country", "countries"), ("device", "devices")):
        for r in data[col_name]:
            w.writerow([prop, dim, r["key"], r["clicks"], r["impressions"], r["ctr"], r["position"]])
    return buf.getvalue()
