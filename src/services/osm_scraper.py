"""
src/services/osm_scraper.py
---------------------------
Fast, zero-browser business lead scraper backed by OpenStreetMap (Nominatim).
Shares SSRF-safe URL validation and contact subpage email extraction.
"""
import re
import threading
import requests

from src.core.config import APP_SETTINGS
from src.core.logger import get_logger
from src.services.overpass_scraper import split_query_and_city
from src.services.scraper import (
  extract_emails_from_html,
  fetch_html_limited,
  find_contact_subpages,
  normalize_and_validate_url,
)

logger = get_logger("osm_scraper")


def _osm_headers() -> dict:
  lang = APP_SETTINGS.get("search_lang", "en")
  return {
    "User-Agent": "Findix365/4.0 (LocalMapScraper)",
    "Accept-Language": f"{lang},en-US;q=0.9,en;q=0.8",
  }


class OsmScraper:
  """
  Collect business listings from OpenStreetMap Nominatim API.
  Implements the same interface as GoogleMapsScraper.
  """
  def __init__(self, headless: bool = True):
    self._stop = threading.Event()
    self._cached_items: dict[str, dict] = {}
    logger.info("OpenStreetMap scraper initialized.")

  def close(self) -> None:
    self._stop.set()
    logger.info("OpenStreetMap scraper closed.")

  def stop(self) -> None:
    self._stop.set()
    logger.info("OpenStreetMap scraper stopped.")

  def _wait(self, seconds: float) -> None:
    self._stop.wait(timeout=seconds)

  def collect_search_urls(
    self,
    queries: list,
    quotas: list,
    ui_callback_status=None,
    viewbox: tuple[float, float, float, float] | None = None,
  ) -> list:
    all_ids: list[str] = []

    def cb(msg: str, color: str = "blue"):
      if ui_callback_status:
        ui_callback_status(msg, color)

    session = requests.Session()
    session.headers.update(_osm_headers())

    for idx, (query, quota) in enumerate(zip(queries, quotas)):
      if self._stop.is_set():
        cb("Stopped.", "muted")
        break

      kw_part, city_hint = split_query_and_city(query)
      effective_query = f"{kw_part} {city_hint}".strip() if (kw_part and city_hint) else query
      cb(f"OSM search {idx+1}/{len(queries)}: '{effective_query}' ({quota} businesses)...", "blue")

      url = "https://nominatim.openstreetmap.org/search"
      sc_code = (APP_SETTINGS.get("search_country") or "").strip().lower()
      params = {
        "q": effective_query,
        "format": "jsonv2",
        "addressdetails": 1,
        "extratags": 1,
        "limit": min(max(quota, 10), 50),
      }
      if len(sc_code) == 2:
        params["countrycodes"] = sc_code
      if viewbox and len(viewbox) == 4:
        params["viewbox"] = f"{viewbox[0]},{viewbox[1]},{viewbox[2]},{viewbox[3]}"
        params["bounded"] = 1

      try:
        self._wait(1.5)
        if self._stop.is_set():
          break

        resp = session.get(url, params=params, timeout=10)
        if resp.status_code == 200:
          results = resp.json()
          collected = 0
          for item in results:
            if self._stop.is_set() or collected >= quota:
              break

            osm_id = str(item.get("osm_id", ""))
            if not osm_id or osm_id in all_ids:
              continue

            if item.get("category") in ("boundary", "place", "highway"):
              continue

            self._cached_items[osm_id] = item
            all_ids.append(osm_id)
            collected += 1
        else:
          logger.error("OSM API error: %s", resp.status_code)
          cb(f"OSM API Error: {resp.status_code}", "red")
      except Exception as exc:
        logger.error("OSM request error: %s", exc)
        cb(f"OSM Request Error: {exc}", "red")

    return all_ids

  def fetch_place_details(self, osm_id: str) -> dict:
    details = {
      "name": "Unavailable",
      "address": "Unavailable",
      "phone": "Unavailable",
      "website": "",
      "rating": 0.0,
      "email": "Not found",
      "review_score": 0,
      "hot_keywords": [],
      "lat": None,
      "lng": None,
    }

    item = self._cached_items.get(osm_id)
    if not item:
      return details

    try:
      if item.get("lat") is not None and item.get("lon") is not None:
        details["lat"] = float(item["lat"])
        details["lng"] = float(item["lon"])
    except (TypeError, ValueError):
      pass

    name = item.get("name", "")
    if not name and "display_name" in item:
      name = item["display_name"].split(",")[0]
    details["name"] = name or "Unavailable"
    details["address"] = item.get("display_name", "Unavailable")

    extratags = item.get("extratags") or {}

    phone = extratags.get("phone", extratags.get("contact:phone", "Unavailable"))
    if phone and phone != "Unavailable":
      raw_p = phone.strip()
      if raw_p.startswith("+"):
        details["phone"] = raw_p
      else:
        digits = re.sub(r"\D", "", raw_p)
        sc_code = (APP_SETTINGS.get("search_country") or "").strip().upper()
        cc_map = {"TR": "90", "DE": "49", "GB": "44", "US": "1", "AE": "971", "FR": "33", "NL": "31", "IT": "39", "ES": "34"}
        cc = cc_map.get(sc_code, APP_SETTINGS.get("default_phone_code", "1"))
        if digits.startswith("0") and len(digits) == 11 and cc == "90":
          details["phone"] = f"+90{digits[1:]}"
        elif len(digits) == 10:
          details["phone"] = f"+{cc}{digits}"
        else:
          details["phone"] = raw_p

    web = extratags.get("website", extratags.get("contact:website", ""))
    details["website"] = web

    saved_email = extratags.get("email", extratags.get("contact:email", ""))
    if saved_email and "@" in saved_email:
      details["email"] = saved_email

    if details["website"] and details["email"] == "Not found" and not self._stop.is_set():
      details["email"] = self._email_fast(details["website"])

    return details

  def _email_fast(self, website_url: str) -> str:
    safe_url = normalize_and_validate_url(website_url)
    if not safe_url:
      return "Not found"

    session = requests.Session()
    session.headers.update(_osm_headers())

    try:
      self._wait(0.8)
      if self._stop.is_set():
        return "Not found"

      home_html = fetch_html_limited(session, safe_url, timeout=8)
      if home_html:
        mails = extract_emails_from_html(home_html)
        if mails:
          return mails[0]

        for sub_url in find_contact_subpages(safe_url, home_html, limit=1):
          if self._stop.is_set():
            break
          sub_html = fetch_html_limited(session, sub_url, timeout=6)
          sub_mails = extract_emails_from_html(sub_html)
          if sub_mails:
            return sub_mails[0]
    except Exception as exc:
      logger.debug("OSM email fetch error (%s): %s", safe_url, exc)

    return "Not found"
