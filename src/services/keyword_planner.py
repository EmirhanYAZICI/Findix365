"""Advanced SEO Keyword Idea & Trend Planner (Zero-Key Open Sources).

Uses strictly real, public endpoints (no fabricated monthly search volumes):
1. Google Autocomplete / Suggest API (seed + intent modifiers for TR/EN/DE/FR/etc.)
2. Google Trends relative interest curve (0-100) and rising related queries via trendspyg
3. Deterministic intent classification & content angle suggestions
4. SQLite persistence (`keyword_plans`) for saved research & CSV export
"""

from __future__ import annotations

import concurrent.futures
import csv
import datetime
import io
import json
import sqlite3
from typing import Any

import requests

from src.core.logger import get_logger

logger = get_logger("keyword_planner")

_MODIFIERS_TR = ("nedir", "nasıl", "fiyat", "en iyi", "tavsiye", "alternatif", "firma")
_MODIFIERS_EN = ("what is", "how to", "price", "best", "guide", "alternative", "company")


def ensure_keyword_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS keyword_plans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            seed_keyword TEXT NOT NULL,
            country TEXT NOT NULL DEFAULT 'TR',
            lang TEXT NOT NULL DEFAULT 'tr',
            trend_status TEXT DEFAULT '',
            trend_series_json TEXT DEFAULT '[]',
            rising_json TEXT DEFAULT '[]',
            keywords_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )


def classify_intent(keyword: str, lang: str = "tr") -> tuple[str, str]:
    kw = (keyword or "").lower()
    if any(w in kw for w in ("fiyat", "satın", "sipariş", "teklif", "ucuz", "ücret", "price", "buy", "cost", "quote", "order", "discount", "kiralık", "satılık")):
        return "transactional", ("Ürün/fiyat karşılaştırma ve teklif sayfası" if lang == "tr" else "Pricing / product conversion page")
    if any(w in kw for w in ("en iyi", "tavsiye", "karşılaştırma", "alternatif", "vs", "yorum", "öneri", "best", "top", "review", "compare", "alternative", "firma", "company", "hizmet")):
        return "commercial", ("Seçim rehberi ve rakip kıyas tablosu" if lang == "tr" else "Comparison guide & shortlist")
    if any(w in kw for w in ("nedir", "nasıl", "ne işe", "neden", "örnek", "rehber", "ne zaman", "what is", "how to", "why", "guide", "tutorial", "meaning")):
        return "informational", ("Soru-cevap / GEO uyumlu blog rehberi" if lang == "tr" else "FAQ & GEO-ready blog article")
    return "informational", ("Kapsamlı giriş ve konu kümesi içeriği" if lang == "tr" else "Pillar explainer & topic cluster")


def _suggest_query(query: str, lang: str, country: str, timeout: float = 5.0) -> list[str]:
    try:
        r = requests.get(
            "https://suggestqueries.google.com/complete/search",
            params={"client": "firefox", "hl": lang, "gl": country, "q": query},
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Findix365/6.2"},
            timeout=timeout,
        )
        if r.status_code == 200:
            payload = r.json()
            if isinstance(payload, list) and len(payload) >= 2 and isinstance(payload[1], list):
                return [str(x).strip() for x in payload[1] if str(x).strip()]
    except Exception:
        pass
    return []


def _fetch_pytrends(seed: str, country: str, lang: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str]:
    try:
        from trendspyg.compat.request import TrendReq
    except Exception:
        return [], [], "trendspyg not available"

    hl_code = f"{lang.lower()}-{country.upper()}" if lang.lower() != "en" else ("en-US" if country.upper() == "US" else "en-GB")
    geo_code = "" if country.upper() == "GLOBAL" else country.upper()
    try:
        pt = TrendReq(hl=hl_code, tz=180, timeout=(5, 10))
        pt.build_payload([seed], cat=0, timeframe="today 12-m", geo=geo_code)
        df = pt.interest_over_time()
        series: list[dict[str, Any]] = []
        if df is not None and not df.empty and seed in df.columns:
            # Downsample cleanly to <= 26 points for sharp SVG line chart
            raw_pts = [(idx.strftime("%Y-%m-%d"), int(val)) for idx, val in df[seed].items()]
            step = max(1, len(raw_pts) // 24)
            series = [{"date": d, "score": sc} for d, sc in raw_pts[::step]]
            if raw_pts and series and series[-1]["date"] != raw_pts[-1][0]:
                series.append({"date": raw_pts[-1][0], "score": raw_pts[-1][1]})

        rising: list[dict[str, Any]] = []
        try:
            rel = pt.related_queries()
            r_df = (rel.get(seed) or {}).get("rising") if isinstance(rel, dict) else None
            if r_df is not None and not r_df.empty:
                for _, row in r_df.head(12).iterrows():
                    q_txt = str(row.get("query") or "").strip()
                    val = str(row.get("value") or "").strip()
                    if q_txt:
                        rising.append({"query": q_txt, "growth": val})
        except Exception:
            pass

        if len(series) >= 6:
            early = sum(p["score"] for p in series[:3]) / 3.0
            late = sum(p["score"] for p in series[-3:]) / 3.0
            if late >= early + 8:
                status = "rising"
            elif late <= early - 8:
                status = "falling"
            else:
                status = "steady"
        elif series:
            status = "steady"
        else:
            status = "no_data"
        return series, rising, status
    except Exception as exc:
        msg = str(exc)
        if "429" in msg:
            return [], [], "rate_limited"
        logger.debug("trendspyg unavailable for %s: %s", seed, msg)
        return [], [], "unavailable"


def expand_keyword_ideas(
    seed: str,
    country: str = "TR",
    lang: str = "tr",
    include_trends: bool = True,
) -> dict[str, Any]:
    """Generate real keyword suggestions from Google Suggest + optional Google Trends curve."""
    clean_seed = str(seed or "").strip()
    if not clean_seed:
        return {"ok": False, "error": "Enter a seed keyword first."}
    c_code = str(country or "TR").strip().upper()[:6]
    l_code = str(lang or "tr").strip().lower()[:4]
    mods = _MODIFIERS_TR if l_code == "tr" else _MODIFIERS_EN
    queries = [clean_seed] + [f"{clean_seed} {m}" for m in mods]

    seen: set[str] = set()
    collected: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        fut_map = {ex.submit(_suggest_query, q, l_code, c_code if c_code != "GLOBAL" else "US"): q for q in queries}
        for fut in concurrent.futures.as_completed(fut_map):
            src_q = fut_map[fut]
            for sug in fut.result() or []:
                low = sug.lower()
                if low in seen:
                    continue
                seen.add(low)
                intent, angle = classify_intent(sug, l_code)
                wc = len(sug.split())
                collected.append({
                    "keyword": sug,
                    "intent": intent,
                    "word_count": wc,
                    "tail": "long" if wc >= 3 else "head",
                    "content_angle": angle,
                    "source": "google_suggest",
                    "seed_variant": src_q,
                })

    # Always include the seed itself at top if absent
    if clean_seed.lower() not in seen:
        intent, angle = classify_intent(clean_seed, l_code)
        collected.insert(0, {
            "keyword": clean_seed,
            "intent": intent,
            "word_count": len(clean_seed.split()),
            "tail": "long" if len(clean_seed.split()) >= 3 else "head",
            "content_angle": angle,
            "source": "seed",
            "seed_variant": clean_seed,
        })

    trend_series: list[dict[str, Any]] = []
    rising: list[dict[str, Any]] = []
    trend_status = "skipped"
    if include_trends:
        trend_series, rising, trend_status = _fetch_pytrends(clean_seed, c_code, l_code)
        for rq in rising:
            low = rq["query"].lower()
            if low not in seen:
                seen.add(low)
                intent, angle = classify_intent(rq["query"], l_code)
                collected.append({
                    "keyword": rq["query"],
                    "intent": intent,
                    "word_count": len(rq["query"].split()),
                    "tail": "long" if len(rq["query"].split()) >= 3 else "head",
                    "content_angle": angle,
                    "source": f"trends_rising ({rq['growth']})",
                    "seed_variant": clean_seed,
                })

    # Sort: rising trends first, then commercial/transactional, then long-tail clarity
    intent_order = {"transactional": 0, "commercial": 1, "informational": 2}
    collected.sort(key=lambda x: (0 if "rising" in x["source"] else 1, intent_order.get(x["intent"], 3), -x["word_count"]))

    counts = {
        "total": len(collected),
        "transactional": sum(1 for k in collected if k["intent"] == "transactional"),
        "commercial": sum(1 for k in collected if k["intent"] == "commercial"),
        "informational": sum(1 for k in collected if k["intent"] == "informational"),
        "long_tail": sum(1 for k in collected if k["tail"] == "long"),
    }
    return {
        "ok": True,
        "seed": clean_seed,
        "country": c_code,
        "lang": l_code,
        "trend_status": trend_status,
        "trend_series": trend_series,
        "rising_queries": rising,
        "counts": counts,
        "keywords": collected[:120],
        "note": "Real Google Suggest & Trends data. No synthetic search volumes are generated.",
    }


def save_keyword_plan(db, plan: dict[str, Any]) -> int:
    now_ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with db._get_connection() as conn:
        ensure_keyword_tables(conn)
        cur = conn.execute(
            """
            INSERT INTO keyword_plans (seed_keyword, country, lang, trend_status, trend_series_json, rising_json, keywords_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(plan.get("seed") or ""),
                str(plan.get("country") or "TR"),
                str(plan.get("lang") or "tr"),
                str(plan.get("trend_status") or ""),
                json.dumps(plan.get("trend_series") or [], ensure_ascii=False),
                json.dumps(plan.get("rising_queries") or [], ensure_ascii=False),
                json.dumps(plan.get("keywords") or [], ensure_ascii=False),
                now_ts,
            ),
        )
        conn.commit()
        return int(cur.lastrowid or 0)


def list_keyword_plans(db, limit: int = 30) -> list[dict[str, Any]]:
    with db._get_connection() as conn:
        ensure_keyword_tables(conn)
        rows = conn.execute(
            "SELECT id, seed_keyword, country, lang, trend_status, trend_series_json, rising_json, keywords_json, created_at "
            "FROM keyword_plans ORDER BY id DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
    out = []
    for rid, seed, cc, ll, tst, tsj, rj, kj, cat in rows:
        kws = json.loads(kj or "[]")
        out.append({
            "id": rid,
            "seed": seed,
            "country": cc,
            "lang": ll,
            "trend_status": tst,
            "trend_series": json.loads(tsj or "[]"),
            "rising_queries": json.loads(rj or "[]"),
            "keywords": kws,
            "counts": {
                "total": len(kws),
                "transactional": sum(1 for k in kws if k.get("intent") == "transactional"),
                "commercial": sum(1 for k in kws if k.get("intent") == "commercial"),
                "informational": sum(1 for k in kws if k.get("intent") == "informational"),
            },
            "created_at": cat,
        })
    return out


def delete_keyword_plan(db, plan_id: int) -> bool:
    with db._get_connection() as conn:
        ensure_keyword_tables(conn)
        cur = conn.execute("DELETE FROM keyword_plans WHERE id=?", (int(plan_id),))
        conn.commit()
        return cur.rowcount > 0


def export_keyword_plan_csv(db, plan_id: int | None = None) -> str:
    plans = list_keyword_plans(db, limit=50)
    if plan_id:
        plans = [p for p in plans if p["id"] == int(plan_id)]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["seed", "country", "lang", "keyword", "intent", "word_count", "tail", "source", "content_angle"])
    for p in plans:
        for kw in p.get("keywords") or []:
            w.writerow([
                p["seed"], p["country"], p["lang"],
                kw.get("keyword", ""), kw.get("intent", ""),
                kw.get("word_count", 0), kw.get("tail", ""),
                kw.get("source", ""), kw.get("content_angle", ""),
            ])
    return buf.getvalue()
