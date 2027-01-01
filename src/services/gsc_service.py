"""Google Search Console (GSC) integration service for Findix365.

Supports four 100% real official data ingestion modes (zero fake metrics):
1. Google Cloud Service Account JSON (permanent RS256 JWT -> OAuth2 token -> searchAnalytics/query)
2. Google OAuth 2.0 Refresh Token (client_id + client_secret + refresh_token -> searchAnalytics/query)
3. Direct OAuth 2.0 Bearer access token (ya29... -> searchAnalytics/query)
4. Direct GSC CSV Export import (English & Turkish Search Console headers)

All credentials stay inside gitignored logs/channel_credentials.json.
All ingested rows are persisted in SQLite (`gsc_snapshots` table).
"""

from __future__ import annotations

import base64
import csv
import datetime
import hashlib
import io
import json
import re
import sqlite3
import time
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
    sa_raw = str(sec.get("service_account_json") or "")
    sa_email = ""
    if sa_raw:
        try:
            sa_email = str((json.loads(sa_raw) or {}).get("client_email") or "")
        except Exception:
            sa_email = ""
    ref_tok = str(sec.get("refresh_token") or "")
    cli_id = str(sec.get("client_id") or "")
    auth_mode = str(sec.get("auth_mode") or ("service_account" if sa_raw else ("oauth_refresh" if ref_tok else "service_account")))
    return {
        "property_url": str(sec.get("base_url") or ""),
        "auth_mode": auth_mode,
        "has_service_account": bool(sa_raw and sa_email),
        "service_account_email": sa_email,
        "client_id": cli_id,
        "has_client_secret": bool(sec.get("api_secret")),
        "has_refresh_token": bool(ref_tok),
        "has_token": bool(tok),
        "token_hint": f"••••{tok[-4:]}" if len(tok) > 8 else ("••••" if tok else ""),
    }


def save_gsc_config(
    property_url: str,
    access_token: str = "",
    auth_mode: str = "",
    service_account_json: str = "",
    client_id: str = "",
    client_secret: str = "",
    refresh_token: str = "",
) -> dict[str, Any]:
    prop = str(property_url or "").strip()
    extra: dict[str, Any] = {}
    if prop:
        extra["base_url"] = prop
    if auth_mode in ("service_account", "oauth_refresh", "bearer"):
        extra["auth_mode"] = auth_mode
    sa_clean = str(service_account_json or "").strip()
    if sa_clean and not sa_clean.startswith("••••"):
        parsed_sa = json.loads(sa_clean)
        if not isinstance(parsed_sa, dict) or not parsed_sa.get("client_email") or not parsed_sa.get("private_key"):
            raise ValueError("Invalid Service Account JSON: requires 'client_email' and 'private_key'.")
        extra["service_account_json"] = json.dumps(parsed_sa)
        extra.setdefault("auth_mode", "service_account")
    cid = str(client_id or "").strip()
    if cid:
        extra["client_id"] = cid
    rtok = str(refresh_token or "").strip()
    if rtok and not rtok.startswith("••••"):
        extra["refresh_token"] = rtok
    set_channel_secret(
        "gsc",
        api_secret=str(client_secret or "").strip(),
        bearer_token=str(access_token or "").strip(),
        extra=extra,
    )
    return get_gsc_config()


def _der_read_tlv(buf: bytes, pos: int) -> tuple[int, bytes, int]:
    if pos + 2 > len(buf):
        raise ValueError("Truncated ASN.1 DER key")
    tag = buf[pos]
    first = buf[pos + 1]
    pos += 2
    if first < 0x80:
        length = first
    else:
        nbytes = first & 0x7F
        if nbytes == 0 or pos + nbytes > len(buf):
            raise ValueError("Invalid ASN.1 DER length")
        length = int.from_bytes(buf[pos : pos + nbytes], "big")
        pos += nbytes
    if pos + length > len(buf):
        raise ValueError("ASN.1 DER value exceeds buffer")
    return tag, buf[pos : pos + length], pos + length


def _parse_rsa_private_key_pem(pem_text: str) -> tuple[int, int, int]:
    """Extract RSA (n, e, d) from PKCS#8 or PKCS#1 PEM private key using pure Python stdlib."""
    clean = re.sub(r"-----BEGIN [A-Z0-9 ]+-----|-----END [A-Z0-9 ]+-----|\s+", "", str(pem_text or ""))
    if not clean:
        raise ValueError("Empty RSA private key")
    der = base64.b64decode(clean)
    tag, seq, _ = _der_read_tlv(der, 0)
    if tag != 0x30:
        raise ValueError("Expected outer ASN.1 SEQUENCE")
    t0, _ver, p = _der_read_tlv(seq, 0)
    if t0 != 0x02:
        raise ValueError("Expected ASN.1 version INTEGER")
    t1, v1, p2 = _der_read_tlv(seq, p)
    if t1 == 0x30:
        # PKCS#8 PrivateKeyInfo -> next field is OCTET STRING wrapping PKCS#1 RSAPrivateKey
        t2, pkcs1_bytes, _ = _der_read_tlv(seq, p2)
        if t2 != 0x04:
            raise ValueError("Expected PKCS#8 privateKey OCTET STRING")
        ptag, seq, _ = _der_read_tlv(pkcs1_bytes, 0)
        if ptag != 0x30:
            raise ValueError("Expected inner PKCS#1 SEQUENCE")
        _, _, p = _der_read_tlv(seq, 0)
        t_n, n_bytes, p = _der_read_tlv(seq, p)
    else:
        # Already PKCS#1 RSAPrivateKey -> v1 is modulus n
        t_n, n_bytes, p = t1, v1, p2
    t_e, e_bytes, p = _der_read_tlv(seq, p)
    t_d, d_bytes, _ = _der_read_tlv(seq, p)
    if (t_n, t_e, t_d) != (0x02, 0x02, 0x02):
        raise ValueError("Malformed RSA INTEGER components")
    return (
        int.from_bytes(n_bytes, "big"),
        int.from_bytes(e_bytes, "big"),
        int.from_bytes(d_bytes, "big"),
    )


def build_google_service_account_jwt(
    client_email: str,
    private_key_pem: str,
    scope: str = "https://www.googleapis.com/auth/webmasters.readonly",
    token_uri: str = "https://oauth2.googleapis.com/token",
    now_epoch: int | None = None,
) -> str:
    """Sign a Google OAuth 2.0 RS256 JWT assertion in pure Python stdlib (with public-key self-verification)."""
    n, e, d = _parse_rsa_private_key_pem(private_key_pem)
    iat = int(time.time()) if now_epoch is None else int(now_epoch)
    b64u = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")
    hdr = b64u(json.dumps({"alg": "RS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    pld = b64u(
        json.dumps(
            {"iss": client_email, "scope": scope, "aud": token_uri, "iat": iat, "exp": iat + 3600},
            separators=(",", ":"),
        ).encode("utf-8")
    )
    signing_input = f"{hdr}.{pld}".encode("ascii")
    digest_info = bytes.fromhex("3031300d060960864801650304020105000420") + hashlib.sha256(signing_input).digest()
    k = (n.bit_length() + 7) // 8
    ps_len = k - len(digest_info) - 3
    if ps_len < 8:
        raise ValueError("RSA modulus too short for RS256")
    em = b"\x00\x01" + (b"\xff" * ps_len) + b"\x00" + digest_info
    sig_int = pow(int.from_bytes(em, "big"), d, n)
    if pow(sig_int, e, n).to_bytes(k, "big") != em:
        raise ValueError("RSA signature self-verification failed")
    return f"{hdr}.{pld}.{b64u(sig_int.to_bytes(k, 'big'))}"


def _resolve_gsc_access_token(
    access_token: str = "",
    service_account_json: str = "",
    client_id: str = "",
    client_secret: str = "",
    refresh_token: str = "",
    timeout: int = 12,
) -> tuple[str, str]:
    """Resolve a live Google OAuth2 Bearer token from direct token, Service Account JSON, or Refresh Token."""
    direct = str(access_token or "").strip()
    if direct and not direct.startswith("••••"):
        return direct, ""
    sec = get_channel_secret("gsc")
    mode = str(sec.get("auth_mode") or "")

    sa_raw = str(service_account_json or "").strip()
    if not sa_raw or sa_raw.startswith("••••"):
        sa_raw = str(sec.get("service_account_json") or "").strip()
    if sa_raw and (mode in ("", "service_account") or bool(service_account_json)):
        sa = json.loads(sa_raw)
        raw_uri = str(sa.get("token_uri") or "https://oauth2.googleapis.com/token").strip()
        parsed_uri = urllib.parse.urlparse(raw_uri)
        if parsed_uri.scheme != "https" or parsed_uri.netloc not in ("oauth2.googleapis.com", "www.googleapis.com"):
            raise ValueError("Untrusted Service Account token_uri; must be https://oauth2.googleapis.com/token.")
        token_uri = raw_uri
        assertion = build_google_service_account_jwt(
            client_email=str(sa["client_email"]),
            private_key_pem=str(sa["private_key"]),
            token_uri=token_uri,
        )
        r = requests.post(
            token_uri,
            data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion},
            timeout=timeout,
            allow_redirects=False,
        )
        if r.status_code != 200:
            return "", f"Google Service Account token exchange HTTP {r.status_code}: {r.text[:180]}"
        tok = str((r.json() or {}).get("access_token") or "").strip()
        return (tok, "") if tok else ("", "Google token endpoint returned empty access_token.")

    cid = str(client_id or sec.get("client_id") or "").strip()
    csec = str(client_secret or "").strip()
    if not csec or csec.startswith("••••"):
        csec = str(sec.get("api_secret") or "").strip()
    rtok = str(refresh_token or "").strip()
    if not rtok or rtok.startswith("••••"):
        rtok = str(sec.get("refresh_token") or "").strip()
    if cid and csec and rtok and (mode in ("", "oauth_refresh") or bool(refresh_token)):
        r = requests.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": cid,
                "client_secret": csec,
                "refresh_token": rtok,
                "grant_type": "refresh_token",
            },
            timeout=timeout,
            allow_redirects=False,
        )
        if r.status_code != 200:
            return "", f"Google OAuth refresh HTTP {r.status_code}: {r.text[:180]}"
        tok = str((r.json() or {}).get("access_token") or "").strip()
        return (tok, "") if tok else ("", "Google OAuth refresh returned empty access_token.")

    saved_bearer = str(sec.get("bearer_token") or "").strip()
    if saved_bearer:
        return saved_bearer, ""
    return "", "Configure a Google Service Account JSON (recommended), OAuth Refresh Token, Bearer Token, or import a GSC CSV export."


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
    service_account_json: str = "",
    client_id: str = "",
    client_secret: str = "",
    refresh_token: str = "",
    days: int = 28,
    row_limit: int = 250,
    timeout: int = 12,
) -> tuple[bool, str, dict[str, Any]]:
    """Query live Google Search Console API (`searchAnalytics/query`) using Service Account JSON, OAuth Refresh, or Bearer token."""
    prop = str(property_url or "").strip()
    if not prop:
        return False, "Enter a Search Console property URL (e.g. sc-domain:example.com or https://example.com/).", {}
    try:
        tok, err = _resolve_gsc_access_token(
            access_token=access_token,
            service_account_json=service_account_json,
            client_id=client_id,
            client_secret=client_secret,
            refresh_token=refresh_token,
            timeout=timeout,
        )
    except Exception as exc:
        return False, f"GSC credential error: {exc}", {}
    if not tok:
        return False, err, {}

    d_count = max(7, min(365, int(days or 28)))
    end_d = datetime.date.today() - datetime.timedelta(days=2)
    start_d = end_d - datetime.timedelta(days=d_count - 1)
    s_str = start_d.isoformat()
    e_str = end_d.isoformat()

    encoded_site = urllib.parse.quote(prop, safe="")
    endpoint = f"https://searchconsole.googleapis.com/webmasters/v3/sites/{encoded_site}/searchAnalytics/query"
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
