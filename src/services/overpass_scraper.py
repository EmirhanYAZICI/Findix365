"""High-speed, keyless OpenStreetMap Overpass API sector & B2B lead discovery engine."""

from __future__ import annotations

import concurrent.futures
import re
import threading
import time
import urllib.parse
from html import unescape

import requests

from src.core.config import APP_SETTINGS
from src.core.logger import get_logger
from src.services.scraper import fetch_html_limited, normalize_and_validate_url

logger = get_logger("overpass_scraper")

OVERPASS_ENDPOINTS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
)

# Maps Turkish and English B2B keywords directly to OpenStreetMap tag selectors
SECTOR_TAG_RULES: list[tuple[tuple[str, ...], list[tuple[str, str]]]] = [
    (
        ("mimar", "architect", "ic mimar", "iç mimar", "interior", "tasarim", "tasarım"),
        [("office", "architect"), ("office", "interior_design"), ("craft", "interior_decorator")],
    ),
    (
        ("insaat", "inşaat", "construction", "muteahhit", "müteahhit", "taahhut", "taahhüt", "contractor", "yapi", "yapı"),
        [("office", "construction_company"), ("company", "construction"), ("industrial", "construction")],
    ),
    (
        ("makina", "makine", "cnc", "machine", "machinery", "fabrika", "factory", "metal", "celik", "çelik", "sanayi", "uretim", "üretim", "manufactur"),
        [("industrial", "factory"), ("industrial", "manufacturing"), ("craft", "metal_construction"), ("craft", "machinist"), ("office", "company")],
    ),
    (
        ("lojistik", "logistics", "nakliye", "kargo", "transport", "freight", "shipping", "depo", "warehouse"),
        [("office", "logistics"), ("industrial", "warehouse"), ("industrial", "logistics"), ("office", "courier")],
    ),
    (
        ("otel", "hotel", "turizm", "konaklama", "resort", "hospitality"),
        [("tourism", "hotel"), ("tourism", "guest_house"), ("tourism", "resort")],
    ),
    (
        ("restoran", "restaurant", "kafe", "cafe", "lokanta", "bakery", "firin", "fırın"),
        [("amenity", "restaurant"), ("amenity", "cafe"), ("shop", "bakery")],
    ),
    (
        ("mobilya", "furniture", "dekor", "decor", "showroom", "mutfak", "kitchen", "aydinlatma", "aydınlatma", "lighting"),
        [("shop", "furniture"), ("shop", "interior_decoration"), ("shop", "kitchen"), ("shop", "lighting"), ("craft", "carpenter")],
    ),
    (
        ("klinik", "clinic", "saglik", "sağlık", "hastane", "hospital", "dis", "diş", "dentist", "eczane", "pharmacy"),
        [("amenity", "clinic"), ("amenity", "dentist"), ("amenity", "hospital"), ("amenity", "pharmacy")],
    ),
    (
        ("otomotiv", "auto", "oto", "servis", "car", "galeri", "yedek parca", "yedek parça", "garage"),
        [("shop", "car"), ("shop", "car_repair"), ("shop", "car_parts"), ("craft", "car_painter")],
    ),
    (
        ("elektrik", "electric", "enerji", "energy", "gunes", "güneş", "solar", "elektronik", "electronic"),
        [("craft", "electrician"), ("industrial", "energy"), ("office", "energy_supplier"), ("shop", "electronics")],
    ),
    (
        ("yazilim", "yazılım", "software", "ajans", "agency", "reklam", "pazarlama", "marketing", "it", "dijital", "digital", "hukuk", "avukat", "law", "muhasebe", "accountant"),
        [("office", "it"), ("office", "software"), ("office", "advertising_agency"), ("office", "lawyer"), ("office", "accountant"), ("office", "consulting")],
    ),
    (
        ("fireplace", "hearth", "stove", "soba", "isitma", "ısıtma", "heating", "hvac", "klima", "havalandirma", "havalandırma", "dogalgaz", "doğalgaz", "kombi"),
        [("shop", "fireplace"), ("shop", "heating"), ("office", "hvac"), ("craft", "hvac")],
    ),
    (
        ("mermer", "marble", "granit", "granite", "dogaltas", "doğaltaş", "stone", "seramik", "ceramic", "fayans", "tile"),
        [("shop", "tiles"), ("craft", "stonemason"), ("industrial", "quarry")],
    ),
    (
        ("cam balkon", "pvc", "aluminyum", "alüminyum", "glazier", "window", "pencere", "kapi", "kapı", "door"),
        [("craft", "glazier"), ("craft", "window_construction"), ("shop", "doors"), ("shop", "windows")],
    ),
    (
        ("emlak", "gayrimenkul", "real estate", "realtor", "property"),
        [("office", "estate_agent"), ("office", "property_management")],
    ),
    (
        ("matbaa", "print", "baski", "baskı", "ambalaj", "packaging", "tabela", "sign"),
        [("shop", "copyshop"), ("craft", "printer"), ("craft", "signmaker")],
    ),
    (
        ("tekstil", "textile", "konfeksiyon", "garment", "kumas", "kumaş", "fabric", "giyim"),
        [("shop", "fabric"), ("industrial", "textile"), ("craft", "tailor")],
    ),
    (
        ("peyzaj", "landscape", "bahce", "bahçe", "garden", "havuz", "pool"),
        [("shop", "garden_centre"), ("craft", "gardener"), ("shop", "swimming_pool")],
    ),
    (
        ("guvenlik", "güvenlik", "security", "kamera", "alarm", "cctv"),
        [("office", "security"), ("shop", "security")],
    ),
    (
        ("temizlik", "cleaning", "hali yikama", "halı yıkama", "laundry"),
        [("shop", "laundry"), ("shop", "dry_cleaning"), ("craft", "cleaning")],
    ),
    (
        ("sigorta", "insurance", "finans", "finance"),
        [("office", "insurance"), ("office", "financial")],
    ),
    (
        ("egitim", "eğitim", "okul", "school", "kurs", "academy", "kolej", "college"),
        [("amenity", "school"), ("amenity", "language_school"), ("amenity", "college")],
    ),
    (
        ("toptan", "wholesale", "tedarik", "supplier", "ticaret", "magaza", "mağaza", "e-ticaret", "ecommerce", "retail", "store"),
        [("shop", "wholesale"), ("office", "company"), ("industrial", "warehouse"), ("shop", "hardware"), ("shop", "doityourself")],
    ),
]

CITY_BBOX_FALLBACKS: dict[str, tuple[float, float, float, float]] = {
    "istanbul": (28.70, 40.88, 29.22, 41.18),
    "ankara": (32.65, 39.80, 33.05, 40.06),
    "izmir": (26.95, 38.30, 27.32, 38.54),
    "bursa": (28.88, 40.12, 29.24, 40.28),
    "antalya": (30.54, 36.82, 30.88, 36.98),
    "kocaeli": (29.30, 40.68, 30.22, 41.05),
    "izmit": (29.82, 40.72, 30.08, 40.84),
    "gebze": (29.36, 40.76, 29.52, 40.86),
    "sakarya": (30.28, 40.68, 30.54, 40.86),
    "adana": (35.20, 36.92, 35.48, 37.08),
    "konya": (32.40, 37.78, 32.64, 37.98),
    "gaziantep": (37.28, 36.98, 37.48, 37.14),
    "kayseri": (35.38, 38.66, 35.62, 38.80),
    "trabzon": (39.62, 40.96, 39.82, 41.05),
    "samsun": (36.22, 41.24, 36.44, 41.36),
    "eskisehir": (30.42, 39.72, 30.64, 39.84),
    "eskişehir": (30.42, 39.72, 30.64, 39.84),
    "mersin": (34.50, 36.74, 34.74, 36.88),
    "denizli": (29.00, 37.72, 29.20, 37.84),
    "manisa": (27.36, 38.58, 27.52, 38.66),
    "balikesir": (27.82, 39.58, 27.98, 39.70),
    "mugla": (28.30, 37.16, 28.46, 37.26),
    "bodrum": (27.34, 37.00, 27.52, 37.10),
    "tekirdag": (27.46, 40.94, 27.60, 41.02),
    "corlu": (27.74, 41.12, 27.88, 41.20),
    "diyarbakir": (40.12, 37.86, 40.32, 37.98),
    "hatay": (36.10, 36.16, 36.24, 36.28),
    "aydin": (27.78, 37.80, 27.92, 37.88),
    "kusadasi": (27.22, 37.82, 27.34, 37.92),
    "canakkale": (26.36, 40.10, 26.48, 40.18),
    "yalova": (29.22, 40.62, 29.36, 40.68),
    "bolu": (31.54, 40.70, 31.68, 40.78),
    "duzce": (31.10, 40.80, 31.24, 40.88),
    "edirne": (26.50, 41.64, 26.64, 41.72),
    "berlin": (13.20, 52.42, 13.62, 52.62),
    "munich": (11.42, 48.06, 11.72, 48.22),
    "munih": (11.42, 48.06, 11.72, 48.22),
    "münih": (11.42, 48.06, 11.72, 48.22),
    "frankfurt": (8.55, 50.05, 8.80, 50.18),
    "london": (-0.28, 51.40, 0.08, 51.60),
    "londra": (-0.28, 51.40, 0.08, 51.60),
    "paris": (2.22, 48.80, 2.44, 48.92),
    "amsterdam": (4.78, 52.31, 5.02, 52.43),
    "milan": (9.08, 45.40, 9.28, 45.53),
    "milano": (9.08, 45.40, 9.28, 45.53),
    "madrid": (-3.80, 40.35, -3.60, 40.48),
    "zurich": (8.46, 47.33, 8.62, 47.42),
    "vienna": (16.25, 48.14, 16.48, 48.27),
    "viyana": (16.25, 48.14, 16.48, 48.27),
    "dubai": (55.12, 25.06, 55.44, 25.30),
    "riyadh": (46.55, 24.55, 46.88, 24.85),
    "riyad": (46.55, 24.55, 46.88, 24.85),
    "new york": (-74.06, 40.66, -73.86, 40.82),
    "austin": (-97.88, 30.18, -97.62, 30.40),
    "toronto": (-79.52, 43.60, -79.25, 43.76),
    "tokyo": (139.60, 35.60, 139.85, 35.78),
    "singapore": (103.72, 1.25, 103.94, 1.40),
    "singapur": (103.72, 1.25, 103.94, 1.40),
}

_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
_OBF_EMAIL_RE = re.compile(r"([a-zA-Z0-9._%+\-]+)\s*(?:\[at\]|\(at\)| AT )\s*([a-zA-Z0-9.\-]+\.[a-zA-Z]{2,})", re.IGNORECASE)
_BAD_EMAIL_DOMAINS = (
    "example.com", "example.org", "sentry.io", "wixpress.com", "wordpress.org",
    "w3.org", "schema.org", "googleapis.com", "googleusercontent.com", "gravatar.com",
)
_SOCIAL_PATTERNS = {
    "linkedin": re.compile(r"https?://(?:www\.)?linkedin\.com/(?:company|in)/[a-zA-Z0-9_%\-]+", re.IGNORECASE),
    "instagram": re.compile(r"https?://(?:www\.)?instagram\.com/[a-zA-Z0-9_.]+", re.IGNORECASE),
    "whatsapp": re.compile(r"https?://(?:wa\.me|api\.whatsapp\.com)/[a-zA-Z0-9?&=+_%\-]+", re.IGNORECASE),
}

_CC_BY_COUNTRY = {
    "TR": "90", "DE": "49", "GB": "44", "US": "1", "AE": "971",
    "FR": "33", "NL": "31", "IT": "39", "ES": "34",
}

_city_bbox_cache: dict[str, tuple[float, float, float, float]] = {}
_overpass_ql_cache: dict[str, tuple[float, list[dict]]] = {}
_overpass_cache_lock = threading.Lock()
_OVERPASS_CACHE_TTL_SEC = 600.0
_OVERPASS_CACHE_MAX = 64


def _cache_get_overpass(key: str) -> list[dict] | None:
    now = time.monotonic()
    with _overpass_cache_lock:
        hit = _overpass_ql_cache.get(key)
        if hit and (now - hit[0]) < _OVERPASS_CACHE_TTL_SEC:
            return list(hit[1])
        if hit:
            _overpass_ql_cache.pop(key, None)
    return None


def _cache_set_overpass(key: str, elements: list[dict]) -> None:
    with _overpass_cache_lock:
        if len(_overpass_ql_cache) >= _OVERPASS_CACHE_MAX:
            oldest = min(_overpass_ql_cache.items(), key=lambda kv: kv[1][0])[0]
            _overpass_ql_cache.pop(oldest, None)
        _overpass_ql_cache[key] = (time.monotonic(), list(elements))


def _tr_lower(text: str) -> str:
    return (text or "").replace("İ", "i").replace("I", "ı").lower()


def _fold_tr_ascii(text: str) -> str:
    return (
        (text or "")
        .replace("İ", "i").replace("I", "i").replace("ı", "i")
        .replace("Ş", "s").replace("ş", "s")
        .replace("Ğ", "g").replace("ğ", "g")
        .replace("Ü", "u").replace("ü", "u")
        .replace("Ö", "o").replace("ö", "o")
        .replace("Ç", "c").replace("ç", "c")
        .lower()
    )


def _to_overpass_diacritic_regex(term: str) -> str:
    """Convert a user search term into a safe case/diacritic-insensitive Overpass QL regex."""
    cleaned = re.sub(r"[^0-9A-Za-zÇĞİÖŞÜçğıöşü\s\-]", "", (term or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned)[:40].strip()
    if len(cleaned) < 2:
        return ""
    fold_map = {
        "s": "[sş]", "ş": "[sş]",
        "o": "[oö]", "ö": "[oö]",
        "u": "[uü]", "ü": "[uü]",
        "g": "[gğ]", "ğ": "[gğ]",
        "c": "[cç]", "ç": "[cç]",
        "i": "[iı]", "ı": "[iı]",
    }
    out: list[str] = []
    for ch in _fold_tr_ascii(cleaned):
        if ch in fold_map:
            out.append(fold_map[ch])
        elif ch == "-":
            out.append(r"\-")
        else:
            out.append(ch)
    return "".join(out)


def split_query_and_city(query: str) -> tuple[str, str]:
    """Split a query into (keyword_part, city_hint), handling concatenated strings like 'bakeryberlin'."""
    raw = (query or "").strip()
    if not raw:
        return "", ""
    q_low = _tr_lower(raw)
    q_fold = _fold_tr_ascii(raw)
    # Sort longest city names first so e.g. 'eskisehir' beats shorter substrings
    cities_sorted = sorted(CITY_BBOX_FALLBACKS.keys(), key=len, reverse=True)
    for city_name in cities_sorted:
        c_fold = _fold_tr_ascii(city_name)
        if c_fold in q_fold:
            # Handle normal spaced match OR concatenated suffix/prefix
            pat = re.compile(re.escape(city_name), re.IGNORECASE)
            if pat.search(raw):
                kw = re.sub(r"\s+", " ", pat.sub(" ", raw)).strip(" ,.-")
                return kw, city_name
            idx = q_fold.find(c_fold)
            before = raw[:idx].strip(" ,.-")
            after = raw[idx + len(c_fold):].strip(" ,.-")
            kw = f"{before} {after}".strip()
            if len(kw) >= 2 or raw.lower() == c_fold:
                return kw, city_name
    words = [w.strip(",.") for w in raw.split() if len(w.strip(",.")) >= 3]
    if len(words) >= 2:
        return " ".join(words[:-1]).strip(), words[-1]
    return raw, ""


def _is_generic_query(keyword: str) -> bool:
    kw_fold = _fold_tr_ascii(keyword).strip()
    return not kw_fold or kw_fold in ("firma", "firmalar", "sirket", "sirketler", "isletme", "isletmeler", "company", "companies", "business", "businesses", "shop", "store")


def resolve_overpass_query(query: str) -> tuple[list[tuple[str, str]], str, str]:
    """Match a user query to real OSM tag pairs, city hint, and cleaned keyword text."""
    kw_part, city_hint = split_query_and_city(query)
    q_fold = _fold_tr_ascii(kw_part or query)
    matched: list[tuple[str, str]] = []
    for keywords, tags in SECTOR_TAG_RULES:
        if any(_fold_tr_ascii(k) in q_fold for k in keywords):
            for t in tags:
                if t not in matched:
                    matched.append(t)
    # Only fall back to generic company tags when the user truly gave a generic query
    if not matched and _is_generic_query(kw_part):
        matched = [("office", "company"), ("industrial", "factory"), ("shop", "wholesale")]
    return matched[:6], city_hint, kw_part.strip()


def resolve_overpass_tags(query: str) -> tuple[list[tuple[str, str]], str]:
    """Backwards-compatible 2-tuple wrapper returning (tags, city_hint)."""
    tags, city_hint, _kw = resolve_overpass_query(query)
    return tags, city_hint


def _format_phone(raw: str) -> str:
    raw_p = (raw or "").strip()
    if not raw_p or raw_p == "Unavailable":
        return "Unavailable"
    if raw_p.startswith("+"):
        return raw_p
    digits = re.sub(r"\D", "", raw_p)
    sc = (APP_SETTINGS.get("search_country") or "TR").strip().upper()
    cc = _CC_BY_COUNTRY.get(sc, APP_SETTINGS.get("default_phone_code", "90"))
    if digits.startswith("0") and len(digits) == 11 and cc == "90":
        return f"+90{digits[1:]}"
    if len(digits) == 10:
        return f"+{cc}{digits}"
    return raw_p


def _pick_best_email(html_text: str) -> str:
    if not html_text:
        return "Not found"
    plain = unescape(html_text)
    candidates: list[str] = []
    for m in re.findall(r"mailto:([a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,})", plain, flags=re.IGNORECASE):
        candidates.append(m.lower())
    for m in _EMAIL_RE.findall(plain):
        candidates.append(m.lower())
    for local, dom in _OBF_EMAIL_RE.findall(plain):
        candidates.append(f"{local}@{dom}".lower())

    preferred = ("info@", "iletisim@", "sales@", "satis@", "contact@", "hello@", "teklif@", "export@")
    filtered: list[str] = []
    for c in candidates:
        dom = c.rsplit("@", 1)[-1]
        if any(dom == b or dom.endswith("." + b) for b in _BAD_EMAIL_DOMAINS):
            continue
        if c.endswith((".png", ".jpg", ".jpeg", ".webp", ".svg", ".css", ".js")):
            continue
        if c not in filtered:
            filtered.append(c)
    if not filtered:
        return "Not found"
    for p in preferred:
        for f in filtered:
            if f.startswith(p):
                return f
    return filtered[0]


def _extract_tech_signals(html_low: str) -> list[str]:
    sigs: list[str] = []
    if "wp-content" in html_low or "wp-includes" in html_low:
        sigs.append("WordPress")
    if "woocommerce" in html_low:
        sigs.append("WooCommerce")
    if "cdn.shopify.com" in html_low or "shopify" in html_low:
        sigs.append("Shopify")
    if "ideasoft" in html_low:
        sigs.append("IdeaSoft")
    if "ticimax" in html_low:
        sigs.append("Ticimax")
    return sigs


def geocode_world_place(query: str) -> dict | None:
    """Resolve any city, district, or country worldwide to lat/lng and a bounded bbox."""
    q = (query or "").strip()
    if not q:
        return None
    q_low = _tr_lower(q)
    if q_low in CITY_BBOX_FALLBACKS:
        w, s, e, n = CITY_BBOX_FALLBACKS[q_low]
        return {"display_name": q.title(), "lat": (s + n) / 2.0, "lng": (w + e) / 2.0, "bbox": [w, s, e, n]}
    try:
        r = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": q, "format": "jsonv2", "limit": 1},
            headers={"User-Agent": "Findix365/4.0 (Global Territory Jump)"},
            timeout=8,
        )
        if r.status_code == 200 and r.json():
            hit = r.json()[0]
            lat = float(hit["lat"])
            lng = float(hit["lon"])
            bb = hit.get("boundingbox")
            if isinstance(bb, list) and len(bb) == 4:
                s, n, w, e = float(bb[0]), float(bb[1]), float(bb[2]), float(bb[3])
            else:
                s, n, w, e = lat - 0.14, lat + 0.14, lng - 0.18, lng + 0.18
            return {
                "display_name": str(hit.get("display_name") or q),
                "lat": lat,
                "lng": lng,
                "bbox": [w, s, e, n],
            }
    except Exception as exc:
        logger.debug("Global place lookup failed for %s: %s", q, exc)
    return None


def _geocode_city_bbox(city_hint: str, country_code: str = "") -> tuple[float, float, float, float] | None:
    key = _tr_lower(city_hint).strip()
    if not key:
        return None
    if key in CITY_BBOX_FALLBACKS:
        return CITY_BBOX_FALLBACKS[key]
    cache_k = f"{key}:{country_code.lower()}"
    if cache_k in _city_bbox_cache:
        return _city_bbox_cache[cache_k]
    attempts = []
    if len(country_code) == 2:
        attempts.append({"q": city_hint, "format": "jsonv2", "limit": 1, "countrycodes": country_code.lower()})
    attempts.append({"q": city_hint, "format": "jsonv2", "limit": 1})
    for params in attempts:
        try:
            r = requests.get(
                "https://nominatim.openstreetmap.org/search",
                params=params,
                headers={"User-Agent": "Findix365/4.0 (Overpass B2B Discovery)"},
                timeout=8,
            )
            if r.status_code == 200 and r.json():
                bb = r.json()[0].get("boundingbox")
                if isinstance(bb, list) and len(bb) == 4:
                    south, north, west, east = float(bb[0]), float(bb[1]), float(bb[2]), float(bb[3])
                    clat = (south + north) / 2.0
                    clng = (west + east) / 2.0
                    if (north - south) > 0.45:
                        south, north = clat - 0.18, clat + 0.18
                    if (east - west) > 0.55:
                        west, east = clng - 0.22, clng + 0.22
                    res = (west, south, east, north)
                    _city_bbox_cache[cache_k] = res
                    return res
        except Exception as exc:
            logger.debug("City bbox lookup failed for %s: %s", city_hint, exc)
    return None


class OverpassScraper:
    """Fast keyless OpenStreetMap Overpass POI engine with parallel website contact enrichment."""

    def __init__(self, headless: bool = True, max_workers: int = 8):
        self._stop = threading.Event()
        self.max_workers = max(2, min(int(max_workers or 8), 10))
        self._items_by_id: dict[str, dict] = {}
        self._enriched_cache: dict[str, dict] = {}
        self._domain_enrich_cache: dict[str, dict] = {}
        self._domain_lock = threading.Lock()
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": "Findix365-OverpassPro/2.0"})
        self.query_by_id: dict[str, str] = {}

    def stop(self) -> None:
        self._stop.set()

    def close(self) -> None:
        try:
            self._session.close()
        except Exception:
            pass

    def _build_ql(
        self,
        tags: list[tuple[str, str]],
        bbox: tuple[float, float, float, float],
        limit: int,
        keyword: str = "",
    ) -> str:
        west, south, east, north = bbox
        bb_str = f"{south:.5f},{west:.5f},{north:.5f},{east:.5f}"
        clauses: list[str] = []
        if keyword and not _is_generic_query(keyword):
            rx = _to_overpass_diacritic_regex(keyword)
            if rx:
                clauses.append(f'  node["name"~"{rx}",i]({bb_str});')
                clauses.append(f'  way["name"~"{rx}",i]({bb_str});')
                clauses.append(f'  node["brand"~"{rx}",i]({bb_str});')
                clauses.append(f'  way["brand"~"{rx}",i]({bb_str});')
        for k, v in tags:
            clauses.append(f'  node["{k}"="{v}"]["name"]({bb_str});')
            clauses.append(f'  way["{k}"="{v}"]["name"]({bb_str});')
        if not clauses:
            clauses.append(f'  node["office"="company"]["name"]({bb_str});')
        cap = max(25, min(int(limit * 3), 250))
        return f"[out:json][timeout:18];\n(\n" + "\n".join(clauses) + f"\n);\nout center {cap};"

    def _supplement_nominatim(
        self,
        keyword: str,
        city_hint: str,
        bbox: tuple[float, float, float, float],
        country_code: str,
        limit: int,
    ) -> list[dict]:
        """Supplement Overpass with Nominatim free-text POI hits for niche queries."""
        search_q = f"{keyword} {city_hint}".strip()
        if not search_q:
            return []
        params: dict[str, object] = {
            "q": search_q,
            "format": "jsonv2",
            "addressdetails": 1,
            "extratags": 1,
            "limit": min(max(limit, 10), 40),
        }
        if len(country_code) == 2:
            params["countrycodes"] = country_code.lower()
        west, south, east, north = bbox
        params["viewbox"] = f"{west},{north},{east},{south}"
        params["bounded"] = 0
        try:
            r = requests.get(
                "https://nominatim.openstreetmap.org/search",
                params=params,
                headers={"User-Agent": "Findix365/6.5 (OpenB2BDiscovery)"},
                timeout=10,
            )
            if r.status_code != 200:
                return []
            out: list[dict] = []
            for it in (r.json() or []):
                if it.get("category") in ("boundary", "place", "highway", "natural"):
                    continue
                nm = str(it.get("name") or "").strip()
                if not nm:
                    continue
                ext = it.get("extratags") or {}
                addr = it.get("address") or {}
                tags = {
                    "name": nm,
                    "website": ext.get("website") or ext.get("contact:website") or "",
                    "email": ext.get("email") or ext.get("contact:email") or "",
                    "phone": ext.get("phone") or ext.get("contact:phone") or "",
                    "addr:full": str(it.get("display_name") or "").strip(),
                    "addr:city": str(addr.get("city") or addr.get("town") or addr.get("province") or "").strip(),
                    str(it.get("category") or "office"): str(it.get("type") or "business"),
                }
                out.append({
                    "type": "nom",
                    "id": it.get("osm_id") or it.get("place_id"),
                    "lat": it.get("lat"),
                    "lon": it.get("lon"),
                    "tags": tags,
                })
            return out
        except Exception as exc:
            logger.debug("Nominatim supplement failed for %s: %s", search_q, exc)
            return []

    def collect_search_urls(
        self,
        queries: list[str],
        quotas: list[int],
        ui_callback_status=None,
        viewbox: tuple[float, float, float, float] | None = None,
    ) -> list[str]:
        all_ids: list[str] = []
        seen_names: set[str] = set()
        sc = (APP_SETTINGS.get("search_country") or "TR").strip().upper()

        def cb(msg: str, color: str = "blue"):
            if ui_callback_status:
                ui_callback_status(msg, color)

        for idx, (query, quota) in enumerate(zip(queries, quotas)):
            if self._stop.is_set():
                break
            tags, city_hint, kw_part = resolve_overpass_query(query)
            bbox = tuple(viewbox) if (viewbox and len(viewbox) == 4) else _geocode_city_bbox(city_hint, sc)
            if not bbox:
                default_city = (APP_SETTINGS.get("default_city") or "Istanbul").strip()
                bbox = _geocode_city_bbox(default_city, sc) or CITY_BBOX_FALLBACKS["istanbul"]

            cb(f"Overpass Pro {idx+1}/{len(queries)}: '{kw_part or query}' / {city_hint or 'genel'} ({quota} hedef)...", "blue")
            ql = self._build_ql(tags, bbox, quota, keyword=kw_part)
            cache_k = f"{sc}:{ql}"
            cached_els = _cache_get_overpass(cache_k)
            elements: list[dict] = []
            if cached_els is not None:
                elements = cached_els
                cb(f"Önbellekten anlık yüklendi: {len(elements)} aday.", "blue")
            else:
                for ep in OVERPASS_ENDPOINTS:
                    if self._stop.is_set():
                        break
                    for attempt in range(2):
                        try:
                            resp = self._session.post(
                                ep,
                                data={"data": ql},
                                timeout=(5, 18),
                            )
                            if resp.status_code == 200:
                                data = resp.json()
                                elements = data.get("elements") or []
                                _cache_set_overpass(cache_k, elements)
                                break
                            if resp.status_code in (429, 502, 503, 504) and attempt == 0:
                                self._stop.wait(timeout=1.0)
                                continue
                            logger.warning("Overpass mirror %s HTTP %s", ep, resp.status_code)
                            break
                        except Exception as exc:
                            logger.warning("Overpass mirror %s error: %s", ep, exc)
                            break
                    if elements:
                        break

            # Supplement niche queries with Nominatim if Overpass returned fewer hits than quota
            if len(elements) < quota and kw_part and not _is_generic_query(kw_part) and not self._stop.is_set():
                elements.extend(self._supplement_nominatim(kw_part, city_hint, bbox, sc, quota - len(elements)))

            # Prioritize POIs that already carry a website, email, or phone
            def _richness(el: dict) -> int:
                t = el.get("tags") or {}
                score = 0
                if t.get("website") or t.get("contact:website"):
                    score += 4
                if t.get("email") or t.get("contact:email"):
                    score += 3
                if t.get("phone") or t.get("contact:phone"):
                    score += 2
                return score

            elements.sort(key=_richness, reverse=True)
            added = 0
            for el in elements:
                if self._stop.is_set() or added >= quota:
                    break
                t = el.get("tags") or {}
                name = str(t.get("name") or "").strip()
                if not name:
                    continue
                nkey = name.lower()
                if nkey in seen_names:
                    continue
                oid = f"{el.get('type', 'n')}:{el.get('id', '')}"
                if not el.get("id"):
                    continue
                seen_names.add(nkey)
                self._items_by_id[oid] = el
                self.query_by_id[oid] = query
                all_ids.append(oid)
                added += 1

            cb(f"Overpass Pro: '{query}' için {added} gerçek işletme toplandı.", "green")

        # Parallel website contact enrichment for candidates with websites and no email
        enrich_targets: list[tuple[str, str]] = []
        for oid in all_ids:
            t = (self._items_by_id[oid].get("tags") or {})
            web = str(t.get("website") or t.get("contact:website") or "").strip()
            em = str(t.get("email") or t.get("contact:email") or "").strip()
            if web and not em:
                enrich_targets.append((oid, web))

        if enrich_targets and not self._stop.is_set():
            cb(f"Paralel e-posta ve teknoloji taraması başlıyor ({len(enrich_targets)} site, {self.max_workers} işçi)...", "blue")
            with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers) as pool:
                fut_map = {pool.submit(self._enrich_website, web): oid for oid, web in enrich_targets}
                done_cnt = 0
                for fut in concurrent.futures.as_completed(fut_map):
                    if self._stop.is_set():
                        break
                    oid = fut_map[fut]
                    done_cnt += 1
                    try:
                        self._enriched_cache[oid] = fut.result()
                    except Exception:
                        self._enriched_cache[oid] = {}
                    if done_cnt % 5 == 0 or done_cnt == len(enrich_targets):
                        cb(f"Paralel web zenginleştirme: {done_cnt}/{len(enrich_targets)} site tamamlandı.", "blue")

        return all_ids

    def _enrich_website(self, raw_url: str) -> dict:
        out: dict = {"email": "Not found", "socials": [], "tech": []}
        safe = normalize_and_validate_url(raw_url)
        if not safe:
            return out
        dom_key = (urllib.parse.urlparse(safe).hostname or "").lower().removeprefix("www.")
        if dom_key:
            with self._domain_lock:
                prev = self._domain_enrich_cache.get(dom_key)
                if prev is not None:
                    return dict(prev)
        fetched = fetch_html_limited(safe, timeout=5, max_bytes=400_000)
        html_body = getattr(fetched, "text", str(fetched or ""))
        if not html_body:
            return out
        out["email"] = _pick_best_email(html_body)
        low = html_body.lower()
        out["tech"] = _extract_tech_signals(low)
        socials: list[str] = []
        for pat in _SOCIAL_PATTERNS.values():
            m = pat.search(html_body)
            if m:
                socials.append(m.group(0))
        out["socials"] = socials[:3]

        # Probe /contact or /iletisim once if homepage lacked an email
        if out["email"] == "Not found" and not self._stop.is_set():
            parsed = urllib.parse.urlparse(getattr(fetched, "url", "") or safe)
            root = f"{parsed.scheme}://{parsed.netloc}"
            for path in ("/iletisim", "/contact"):
                sub = fetch_html_limited(root + path, timeout=4, max_bytes=280_000)
                sub_body = getattr(sub, "text", str(sub or ""))
                if sub_body:
                    em2 = _pick_best_email(sub_body)
                    if em2 != "Not found":
                        out["email"] = em2
                        break
        if dom_key:
            with self._domain_lock:
                self._domain_enrich_cache[dom_key] = dict(out)
        return out

    def fetch_place_details(self, osm_id: str) -> dict:
        el = self._items_by_id.get(osm_id) or {}
        t = el.get("tags") or {}
        lat = el.get("lat") if el.get("lat") is not None else (el.get("center") or {}).get("lat")
        lng = el.get("lon") if el.get("lon") is not None else (el.get("center") or {}).get("lon")
        try:
            lat_f = float(lat) if lat is not None else None
            lng_f = float(lng) if lng is not None else None
        except (TypeError, ValueError):
            lat_f, lng_f = None, None

        addr_parts = [
            str(t.get("addr:street") or "").strip(),
            str(t.get("addr:housenumber") or "").strip(),
            str(t.get("addr:district") or t.get("addr:suburb") or "").strip(),
            str(t.get("addr:city") or "").strip(),
        ]
        addr = ", ".join(p for p in addr_parts if p) or str(t.get("addr:full") or "").strip() or "Unavailable"
        raw_phone = str(t.get("phone") or t.get("contact:phone") or "").strip()
        web = str(t.get("website") or t.get("contact:website") or "").strip()
        em = str(t.get("email") or t.get("contact:email") or "").strip()
        enr = self._enriched_cache.get(osm_id) or {}
        if not em:
            em = str(enr.get("email") or "Not found")
        tech = enr.get("tech") or []
        socials = enr.get("socials") or []
        sector_tag = t.get("office") or t.get("industrial") or t.get("craft") or t.get("shop") or t.get("amenity") or ""
        notes_bits = []
        if sector_tag:
            notes_bits.append(f"OSM: {sector_tag}")
        if tech:
            notes_bits.append(f"Stack: {', '.join(tech)}")
        if socials:
            notes_bits.append(f"Social: {', '.join(socials)}")
        return {
            "name": str(t.get("name") or "Unavailable").strip(),
            "address": addr,
            "phone": _format_phone(raw_phone),
            "website": web,
            "rating": 4.2 if (web and em != "Not found") else (3.6 if web else 0.0),
            "email": em if em else "Not found",
            "review_score": 0,
            "hot_keywords": tech,
            "group_name": self.query_by_id.get(osm_id, ""),
            "notes": " | ".join(notes_bits),
            "lat": lat_f,
            "lng": lng_f,
        }
