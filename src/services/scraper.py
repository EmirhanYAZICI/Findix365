"""
src/services/scraper.py
-----------------------
Hardened Google Maps and website contact scraper.

Features:
- JSON cache integration (7-day TTL)
- SSRF-guarded URL validation with mailto: and contact subpage discovery
- Parameterized Selenium window.open(arguments[0]) (no JS string injection)
- Thread-safe cancellation via threading.Event
"""
from __future__ import annotations

import ipaddress
import re
import threading
import urllib.parse

import requests
from bs4 import BeautifulSoup

from src.core.config import APP_SETTINGS
from src.core.logger import get_logger
from src.services.cache import maps_cache

logger = get_logger("scraper")

_SELENIUM_LOADED = False
webdriver = None
Service = None
By = None
Keys = None
EC = None
WebDriverWait = None
ChromeDriverManager = None


def _ensure_selenium() -> None:
  """Load Selenium and webdriver_manager lazily on first browser launch."""
  global _SELENIUM_LOADED, webdriver, Service, By, Keys, EC, WebDriverWait, ChromeDriverManager
  if _SELENIUM_LOADED:
    return
  from selenium import webdriver as _webdriver
  from selenium.webdriver.chrome.service import Service as _Service
  from selenium.webdriver.common.by import By as _By
  from selenium.webdriver.common.keys import Keys as _Keys
  from selenium.webdriver.support import expected_conditions as _EC
  from selenium.webdriver.support.ui import WebDriverWait as _WebDriverWait
  from webdriver_manager.chrome import ChromeDriverManager as _ChromeDriverManager

  webdriver = _webdriver
  Service = _Service
  By = _By
  Keys = _Keys
  EC = _EC
  WebDriverWait = _WebDriverWait
  ChromeDriverManager = _ChromeDriverManager
  _SELENIUM_LOADED = True

_MAIL_FILTER: frozenset = frozenset({
  "example", "sentry", "wix", "schema", "webpack",
  "noreply", "no-reply", "info@google", "w3.org",
  "schema.org", "jquery", "png", "jpg", "jpeg", "webp", "svg", "gif", "css", "js",
})
_MAIL_REGEX = re.compile(
  r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}"
)
_CONTACT_SLUGS = (
  "contact", "contact-us", "get-in-touch", "reach-us", "about", "about-us",
)
_MAX_HTML_BYTES = 1_500_000

_INTENT_KEYWORDS: list[str] = [
  "quote", "estimate", "project", "renovation", "construction", "commercial",
  "architecture", "design", "contractor", "hotel", "residential", "upgrade",
  "replace", "looking for", "need help", "proposal", "service",
]


def _request_headers() -> dict:
  lang = APP_SETTINGS.get("search_lang", "en")
  return {
    "User-Agent": (
      "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
      "AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept-Language": f"{lang},en-US;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
  }


_DNS_HOST_SAFETY_CACHE: dict[str, bool] = {}


def _is_unsafe_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
  mapped = getattr(ip_obj, "ipv4_mapped", None)
  target = mapped if mapped is not None else ip_obj
  return bool(
    target.is_private
    or target.is_loopback
    or target.is_link_local
    or target.is_reserved
    or target.is_multicast
    or target.is_unspecified
  )


def _hostname_resolves_to_unsafe_ip(host: str) -> bool:
  """Return True if DNS resolves `host` to any loopback/private/link-local/reserved IP."""
  if host.endswith((".example", ".invalid", ".test")):
    return False
  cached = _DNS_HOST_SAFETY_CACHE.get(host)
  if cached is not None:
    return cached
  import socket
  unsafe = False
  try:
    infos = socket.getaddrinfo(host, None)
    for info in infos:
      sockaddr = info[4]
      if not sockaddr:
        continue
      raw_ip = str(sockaddr[0]).split("%", 1)[0]
      try:
        if _is_unsafe_ip(ipaddress.ip_address(raw_ip)):
          unsafe = True
          break
      except ValueError:
        continue
  except (socket.gaierror, OSError):
    # Offline or unresolvable domains pass syntax validation and fail cleanly at HTTP request time
    return False
  if len(_DNS_HOST_SAFETY_CACHE) > 512:
    _DNS_HOST_SAFETY_CACHE.clear()
  _DNS_HOST_SAFETY_CACHE[host] = unsafe
  return unsafe


def normalize_and_validate_url(raw_url: str) -> str | None:
  """
  Normalize an external URL and reject loopback, private network,
  metadata, or unsafe schemes (file://, javascript:).
  """
  if not raw_url:
    return None
  candidate = str(raw_url).strip()
  if not candidate:
    return None
  if "://" not in candidate:
    candidate = "https://" + candidate

  try:
    parsed = urllib.parse.urlparse(candidate)
  except ValueError:
    return None

  if parsed.scheme.lower() not in ("http", "https"):
    return None

  host = (parsed.hostname or "").strip().lower().strip("[]")
  if (
    not host
    or host in ("localhost", "0.0.0.0", "metadata.google.internal")
    or host.endswith((".local", ".localhost", ".internal"))
  ):
    return None

  try:
    ip = ipaddress.ip_address(host)
    if _is_unsafe_ip(ip):
      return None
  except ValueError:
    if "." not in host:
      return None
    if _hostname_resolves_to_unsafe_ip(host):
      return None

  return candidate


def extract_coords_from_maps_url(url: str) -> tuple[float | None, float | None]:
  """Extract (lat, lng) coordinates from Google Maps URLs (!3dLAT!4dLNG or @LAT,LNG)."""
  if not url:
    return None, None
  for pat in (
    r"!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)",
    r"@(-?\d+\.\d+),(-?\d+\.\d+)",
    r"[?&](?:q|ll)=(-?\d+\.\d+),(-?\d+\.\d+)",
  ):
    m = re.search(pat, url)
    if m:
      try:
        lat, lng = float(m.group(1)), float(m.group(2))
        if -90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0:
          return lat, lng
      except ValueError:
        continue
  return None, None


def extract_emails_from_html(html_text: str) -> list[str]:
  """Extract unique valid email addresses from mailto: links and page text."""
  if not html_text:
    return []

  found: list[str] = []

  for raw_mailto in re.findall(r'mailto:([^\s"\'<>?]+)', html_text, flags=re.IGNORECASE):
    decoded = urllib.parse.unquote(raw_mailto).strip()
    if _MAIL_REGEX.fullmatch(decoded):
      found.append(decoded)

  found.extend(_MAIL_REGEX.findall(html_text))

  clean: list[str] = []
  seen: set[str] = set()
  for m in found:
    low = m.lower()
    if low in seen:
      continue
    if any(f in low for f in _MAIL_FILTER):
      continue
    domain_part = low.split("@")[-1]
    if "." not in domain_part or len(m) >= 80:
      continue
    seen.add(low)
    clean.append(m)
  return clean


class FetchedHtml(str):
  """String subclass carrying `.text`, `.url`, `.status_code`, and `.headers` for both str and response-style callers."""

  url: str
  status_code: int
  headers: dict[str, str]

  def __new__(
    cls,
    text: str,
    url: str = "",
    status_code: int = 0,
    headers: dict[str, str] | None = None,
  ) -> "FetchedHtml":
    obj = super().__new__(cls, text)
    obj.url = url
    obj.status_code = status_code
    obj.headers = dict(headers) if headers else {}
    return obj

  @property
  def text(self) -> str:
    return str(self)


def fetch_html_limited(
  session_or_url: requests.Session | str,
  url: str | None = None,
  timeout: int = 7,
  max_bytes: int = _MAX_HTML_BYTES,
) -> FetchedHtml:
  """
  Fetch HTML safely while enforcing SSRF checks (pre- and post-redirect),
  content type, and maximum byte size.

  Supports both `fetch_html_limited(session, url, ...)` and
  `fetch_html_limited(url, timeout=..., max_bytes=...)`.
  """
  owns_session = False
  if isinstance(session_or_url, str) and url is None:
    target_raw_url = session_or_url
    session = requests.Session()
    session.headers.update(_request_headers())
    owns_session = True
  else:
    session = session_or_url  # type: ignore[assignment]
    target_raw_url = url or ""

  safe_url = normalize_and_validate_url(target_raw_url)
  if not safe_url:
    if owns_session:
      session.close()
    return FetchedHtml("", "", 0)

  byte_cap = max(1024, int(max_bytes or _MAX_HTML_BYTES))
  try:
    cur_url = safe_url
    for _ in range(4):
      with session.get(cur_url, timeout=timeout, allow_redirects=False, stream=True) as resp:
        if 300 <= resp.status_code < 400 and resp.headers.get("Location"):
          import urllib.parse as _up
          nxt = _up.urljoin(cur_url, resp.headers["Location"])
          safe_nxt = normalize_and_validate_url(nxt)
          if not safe_nxt:
            return FetchedHtml("", "", 0)
          cur_url = safe_nxt
          continue
        if resp.status_code != 200:
          return FetchedHtml("", "", int(resp.status_code or 0))
        final_safe = normalize_and_validate_url(resp.url or cur_url)
        if not final_safe:
          return FetchedHtml("", "", 0)
        ctype = (resp.headers.get("Content-Type") or "").lower()
        if ctype and not any(t in ctype for t in ("text/html", "text/plain", "application/xhtml")):
          return FetchedHtml("", final_safe, int(resp.status_code or 200))
        chunks: list[bytes] = []
        read_bytes = 0
        for chunk in resp.iter_content(chunk_size=32768):
          if not chunk:
            continue
          chunks.append(chunk)
          read_bytes += len(chunk)
          if read_bytes >= byte_cap:
            break
        raw_bytes = b"".join(chunks)[:byte_cap]
        encoding = resp.encoding or "utf-8"
        decoded = raw_bytes.decode(encoding, errors="replace")
        return FetchedHtml(decoded, final_safe, int(resp.status_code or 200), dict(resp.headers))
    return FetchedHtml("", "", 0)
  except Exception as exc:
    logger.debug("fetch_html_limited failed (%s): %s", safe_url, exc)
    return FetchedHtml("", "", 0)
  finally:
    if owns_session:
      session.close()


def find_contact_subpages(base_url: str, html_text: str, limit: int = 2) -> list[str]:
  """Find same-origin contact or about subpage URLs from homepage HTML."""
  safe_base = normalize_and_validate_url(base_url)
  if not safe_base or not html_text:
    return []

  base_host = (urllib.parse.urlparse(safe_base).hostname or "").lower().removeprefix("www.")
  candidates: list[str] = []

  try:
    soup = BeautifulSoup(html_text[:200_000], "html.parser")
    for a_tag in soup.find_all("a", href=True):
      href = str(a_tag.get("href", "")).strip()
      if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
        continue
      label = (href + " " + a_tag.get_text(" ", strip=True)).lower()
      if not any(k in label for k in _CONTACT_SLUGS):
        continue
      full_url = urllib.parse.urljoin(safe_base, href)
      safe_target = normalize_and_validate_url(full_url)
      if not safe_target:
        continue
      target_host = (urllib.parse.urlparse(safe_target).hostname or "").lower().removeprefix("www.")
      if target_host == base_host and safe_target not in candidates and safe_target.rstrip("/") != safe_base.rstrip("/"):
        candidates.append(safe_target)
        if len(candidates) >= limit:
          break
  except Exception:
    pass

  return candidates


class GoogleMapsScraper:
  """Selenium-based Google Maps business lead scraper."""

  def __init__(self, headless: bool = False, global_search: bool = True) -> None:
    _ensure_selenium()
    self._stop = threading.Event()
    self.global_search = global_search

    opts = webdriver.ChromeOptions()
    opts.add_argument("--window-size=1280,1024")
    opts.add_argument("--log-level=3")
    opts.add_argument("--disable-notifications")
    opts.add_argument("--disable-infobars")
    opts.add_argument("--disable-extensions")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    if headless:
      opts.add_argument("--headless=new")

    svc = Service(ChromeDriverManager().install())
    self.driver = webdriver.Chrome(service=svc, options=opts)
    logger.info("Chrome driver initialized (headless=%s)", headless)

  def close(self) -> None:
    """Shut down the browser driver safely."""
    self._stop.set()
    try:
      self.driver.quit()
    except Exception:
      pass
    logger.info("Chrome driver closed.")

  def stop(self) -> None:
    """Signal the active scraping loop to halt cleanly."""
    self._stop.set()
    logger.info("Scraper stop signal received.")

  def collect_search_urls(
    self,
    queries: list,
    quotas: list,
    ui_callback_status=None,
  ) -> list:
    all_urls: list = []

    def cb(msg: str, color: str = "blue") -> None:
      if ui_callback_status:
        ui_callback_status(msg, color)

    try:
      cb("Opening Google Maps...", "blue")
      lang = APP_SETTINGS.get("search_lang", "en")
      self.driver.get(f"https://www.google.com/maps?hl={urllib.parse.quote(lang)}")
      self._wait(1.5)
      self._accept_cookies()

      for idx, (query, quota) in enumerate(zip(queries, quotas)):
        if self._stop.is_set():
          cb("Stopped.", "muted")
          break
        cb(
          f"Search {idx+1}/{len(queries)}: '{query}' ({quota} businesses)...",
          "blue",
        )
        urls = self._collect_single_query_urls(query, quota, cb)
        all_urls.extend(urls)

    except Exception as exc:
      logger.error("URL collection error: %s", exc)
      cb(f"URL collection error: {exc}", "red")

    return all_urls

  def fetch_place_details(self, url: str) -> dict:
    cached = maps_cache.get(url)
    if cached:
      logger.debug("Cache hit: %s...", url[:50])
      return cached

    lat_url, lng_url = extract_coords_from_maps_url(url)
    details: dict = {
      "name": "Unavailable",
      "address": "Unavailable",
      "phone": "Unavailable",
      "website": "",
      "rating": 0.0,
      "email": "Not found",
      "review_score": 0,
      "hot_keywords": [],
      "lat": lat_url,
      "lng": lng_url,
    }

    if self._stop.is_set():
      return details

    try:
      self.driver.get(url)
      WebDriverWait(self.driver, 10).until(
        EC.presence_of_element_located((By.CLASS_NAME, "DUwDvf"))
      )
      self._wait(0.6)

      details["name"] = self._extract_text(By.CLASS_NAME, "DUwDvf")
      details["address"] = self._extract_text(
        By.CSS_SELECTOR, "button[data-item-id='address'] .Io6YTe"
      )

      raw_phone = self._extract_text(
        By.CSS_SELECTOR, "button[data-item-id^='phone'] .Io6YTe"
      )
      if raw_phone and raw_phone != "Unavailable":
        if self.global_search or raw_phone.strip().startswith("+"):
          details["phone"] = raw_phone
        else:
          digits = re.sub(r"\D", "", raw_phone)
          cc = APP_SETTINGS.get("default_phone_code", "1")
          details["phone"] = f"+{cc}{digits[-10:]}" if len(digits) >= 10 else raw_phone

      details["website"] = ""
      for web_sel in [
        "a[data-item-id='authority']",
        "a[aria-label*='Website']",
        "a[aria-label*='website']",
        "a[data-tooltip*='Website']",
        "a[data-tooltip*='website']",
        "a.lcr4fd[href^='http']",
      ]:
        try:
          el = self.driver.find_element(By.CSS_SELECTOR, web_sel)
          href = el.get_attribute("href")
          if href:
            details["website"] = href
            break
        except Exception:
          continue

      details["rating"] = self._extract_rating()

      if details["website"] and not self._stop.is_set():
        details["email"] = self._email_fast(details["website"])
        if details["email"] == "Not found" and not self._stop.is_set():
          details["email"] = self._email_selenium(details["website"])

        if details["email"] == "Not found":
          details["email"] = "Not found (checked)"
      else:
        details["email"] = "No website"

      if not self._stop.is_set():
        details["review_score"], details["hot_keywords"] = self._mine_reviews()

      maps_cache.set(url, details)
      logger.debug("Fetched place details: %s", details["name"])

    except Exception as exc:
      logger.error("Place detail error (%s...): %s", url[:40], exc)

    return details

  def _wait(self, seconds: float) -> None:
    self._stop.wait(timeout=seconds)

  def _accept_cookies(self) -> None:
    try:
      btn = WebDriverWait(self.driver, 4).until(
        EC.element_to_be_clickable(
          (
            By.XPATH,
            "//button[contains(.,'Accept') or contains(.,'Agree') or contains(.,'Allow')]",
          )
        )
      )
      btn.click()
      self._wait(0.8)
    except Exception:
      pass

  def _collect_single_query_urls(self, query: str, quota: int, cb) -> list:
    urls: list = []

    box = self._find_search_box()
    if not box:
      cb(f"Search box not found ({query})", "red")
      return urls

    box.click()
    self._wait(0.3)
    box.clear()
    box.send_keys(query)
    self._wait(0.3)
    box.send_keys(Keys.ENTER)

    try:
      WebDriverWait(self.driver, 8).until(
        EC.presence_of_element_located((By.CSS_SELECTOR, "a.hfpxzc"))
      )
    except Exception:
      cb(f"No results found for: {query}", "muted")
      return urls

    self._wait(0.8)

    max_scroll = max(6, quota // 3)
    prev_count = -1
    empty_scrolls = 0

    for _ in range(max_scroll):
      if self._stop.is_set() or len(urls) >= quota:
        break

      items = self.driver.find_elements(By.CSS_SELECTOR, "a.hfpxzc")
      for item in items:
        try:
          href = item.get_attribute("href")
          if href and href not in urls:
            urls.append(href)
        except Exception:
          continue
        if len(urls) >= quota:
          break

      if len(urls) >= quota:
        break

      try:
        feed = self.driver.find_element(By.CSS_SELECTOR, 'div[role="feed"]')
        self.driver.execute_script(
          "arguments[0].scrollTop = arguments[0].scrollHeight", feed
        )
        self._wait(1.0)
      except Exception:
        break

      if len(urls) == prev_count:
        empty_scrolls += 1
        if empty_scrolls >= 2:
          break
      else:
        empty_scrolls = 0
      prev_count = len(urls)

    return urls[:quota]

  def _find_search_box(self):
    for sel in [
      (By.ID, "searchboxinput"),
      (By.CSS_SELECTOR, "input#searchboxinput"),
      (By.CSS_SELECTOR, "input[name='q']"),
      (By.CSS_SELECTOR, "input[type='text']"),
    ]:
      try:
        return WebDriverWait(self.driver, 6).until(EC.element_to_be_clickable(sel))
      except Exception:
        continue
    return None

  def _extract_text(self, by, selector: str, default: str = "Unavailable") -> str:
    try:
      return self.driver.find_element(by, selector).text.strip() or default
    except Exception:
      return default

  def _extract_rating(self) -> float:
    try:
      txt = self.driver.find_element(
        By.CSS_SELECTOR, "div.F7nice span[aria-hidden='true']"
      ).text
      return float(txt.replace(",", "."))
    except Exception:
      pass
    try:
      aria = (
        self.driver.find_element(By.CSS_SELECTOR, "span.ceNzKf").get_attribute("aria-label")
        or ""
      )
      nums = re.findall(r"[\d,\.]+", aria)
      return float(nums[0].replace(",", ".")) if nums else 0.0
    except Exception:
      return 0.0

  def _email_fast(self, website_url: str) -> str:
    """Scan the homepage and contact subpages safely using requests."""
    safe_url = normalize_and_validate_url(website_url)
    if not safe_url:
      return "Not found"

    session = requests.Session()
    session.headers.update(_request_headers())

    try:
      home_html = fetch_html_limited(session, safe_url, timeout=7)
    except Exception:
      home_html = ""

    if home_html:
      mails = extract_emails_from_html(home_html)
      if mails:
        return mails[0]

      for sub_url in find_contact_subpages(safe_url, home_html, limit=2):
        if self._stop.is_set():
          break
        try:
          sub_html = fetch_html_limited(session, sub_url, timeout=6)
          sub_mails = extract_emails_from_html(sub_html)
          if sub_mails:
            return sub_mails[0]
        except Exception:
          continue

    return "Not found"

  def _email_selenium(self, website_url: str) -> str:
    """Parameterized Selenium fallback for JS-rendered websites."""
    safe_url = normalize_and_validate_url(website_url)
    if not safe_url or self._stop.is_set():
      return "Not found"

    orig_window = self.driver.current_window_handle
    try:
      self.driver.execute_script("window.open(arguments[0], '_blank');", safe_url)
      WebDriverWait(self.driver, 8).until(EC.number_of_windows_to_be(2))
      for h in self.driver.window_handles:
        if h != orig_window:
          self.driver.switch_to.window(h)
          break

      self._wait(1.2)
      mails = extract_emails_from_html(self.driver.page_source)
      return mails[0] if mails else "Not found"

    except Exception as exc:
      logger.debug("Selenium email fallback error: %s", exc)
      return "Not found"
    finally:
      try:
        if len(self.driver.window_handles) > 1:
          self.driver.close()
        self.driver.switch_to.window(orig_window)
      except Exception:
        pass

  def _mine_reviews(self) -> tuple:
    score = 0
    matched: list = []
    try:
      try:
        btn = self.driver.find_element(
          By.CSS_SELECTOR,
          "button[jsaction*='pane.reviewChart.moreReviews']",
        )
        btn.click()
        self._wait(0.8)
      except Exception:
        pass

      reviews = self.driver.find_elements(By.CSS_SELECTOR, "span.wiI7pd")[:10]
      full_text = " ".join(r.text.lower() for r in reviews)

      for kw in _INTENT_KEYWORDS:
        if kw in full_text:
          matched.append(kw)
          score += 8
      score = min(score, 30)

    except Exception as exc:
      logger.debug("Review mining error: %s", exc)

    return score, matched

  def collect_low_rating_reviews(self) -> list:
    results: list = []
    for stars in [1, 2, 3]:
      if self._stop.is_set():
        break
      try:
        filter_btn = self.driver.find_element(
          By.XPATH,
          f"//button[contains(@aria-label,'{stars} star')]",
        )
        filter_btn.click()
        self._wait(1.0)

        reviews = self.driver.find_elements(By.CSS_SELECTOR, "span.wiI7pd")[:3]
        for r in reviews:
          text = r.text.strip()
          if len(text) > 20:
            results.append((stars, text, ""))

        filter_btn.click()
        self._wait(0.4)
      except Exception as exc:
        logger.debug("Review filter error (%s star): %s", stars, exc)

    return results[:5]
