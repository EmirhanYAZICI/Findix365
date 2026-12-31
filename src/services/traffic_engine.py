import datetime
import re
import time
import urllib.parse

import requests
from bs4 import BeautifulSoup

from src.core.logger import get_logger
from src.services.scraper import fetch_html_limited, normalize_and_validate_url

logger = get_logger("traffic_engine")

_STOPWORDS = frozenset({
  "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
  "have", "has", "had", "not", "but", "you", "your", "our", "out", "all",
  "can", "will", "more", "about", "into", "than", "then", "also", "just",
  "over", "such", "only", "most", "very", "some", "what", "when", "where",
  "which", "who", "how", "why", "its", "their", "they", "them", "been",
  "being", "each", "other", "here", "there", "home", "page", "contact",
})


class TrafficEngine:
  def __init__(self):
    self.headers = {
      "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
      ),
      "Accept": "application/json, text/plain, */*",
      "Accept-Language": "en-US,en;q=0.9",
      "Referer": "https://www.similarweb.com/",
    }

  def clean_domain(self, url: str) -> str:
    """Extract normalized root hostname from a URL (e.g. https://www.example.com/test -> example.com)."""
    try:
      raw = (url or "").strip()
      if not raw:
        return ""
      if "://" not in raw:
        raw = "https://" + raw
      netloc = urllib.parse.urlparse(raw).netloc.lower()
      if ":" in netloc:
        netloc = netloc.split(":", 1)[0]
      if netloc.startswith("www."):
        netloc = netloc[4:]
      return netloc
    except Exception:
      return url

  def analyze_traffic(self, url: str) -> dict:
    """Query SimilarWeb public API with local HTTPS speed/CMS/SEO signal fallback."""
    domain = self.clean_domain(url)
    if not domain or "." not in domain or not normalize_and_validate_url(f"https://{domain}"):
      return {"error": "Invalid or local-only web address."}

    result = {
      "domain": domain,
      "total_visits": "Unknown",
      "bounce_rate": "Unknown",
      "pages_per_visit": "Unknown",
      "avg_visit_duration": "Unknown",
      "global_rank": "Unknown",
      "category_rank": "Unknown",
      "country_rank": "Unknown",
      "top_country": "Unknown",
    }

    sw_url = f"https://data.similarweb.com/api/v1/data?domain={urllib.parse.quote(domain)}"

    try:
      resp = requests.get(sw_url, headers=self.headers, timeout=10)
      if resp.status_code == 200:
        data = resp.json()
        eng = data.get("Engagments", {})

        visits = float(eng.get("Visits", 0) or 0)
        if visits > 1_000_000:
          result["total_visits"] = f"{visits / 1_000_000:.1f}M"
        elif visits > 1_000:
          result["total_visits"] = f"{visits / 1000:.1f}K"
        else:
          result["total_visits"] = str(int(visits)) if visits > 0 else "< 5K"

        br = float(eng.get("BounceRate", 0) or 0)
        result["bounce_rate"] = f"{br * 100:.1f}%" if br > 0 else "Unknown"
        result["pages_per_visit"] = f"{float(eng.get('PagePerVisit', 0) or 0):.1f}"

        duration = float(eng.get("TimeOnSite", 0) or 0)
        result["avg_visit_duration"] = f"{int(duration // 60)}m {int(duration % 60)}s"
        result["global_rank"] = f"#{data.get('GlobalRank', 'N/A')}"

        country_shares = data.get("CountryShares", [])
        if country_shares:
          top_c = sorted(country_shares, key=lambda x: x.get("Value", 0), reverse=True)[0]
          ccode = data.get("CountryInfo", {}).get(str(top_c.get("Country")), "Unknown")
          result["top_country"] = f"{ccode} ({top_c.get('Value', 0) * 100:.1f}%)"

        return result

      if resp.status_code == 404:
        return {"error": "No public traffic data found for this domain (volume may be low)."}

      logger.warning(
        "SimilarWeb returned HTTP %s for %s; switching to local SEO/speed audit.",
        resp.status_code,
        domain,
      )
      return self._fallback_seo_analysis(domain)

    except Exception as exc:
      logger.error("Traffic analysis error: %s", exc)
      return self._fallback_seo_analysis(domain)

  def detect_cms(self, html_text: str, headers_dict: dict | None = None) -> dict:
    """Detect CMS platform and client-side tech stack from HTML and HTTP headers."""
    if headers_dict is None:
      headers_dict = {}

    html_low = (html_text or "").lower()
    x_powered = str(headers_dict.get("X-Powered-By", "")).lower()
    x_generator = str(headers_dict.get("X-Generator", "")).lower()
    generator_meta = ""
    try:
      soup_tmp = BeautifulSoup((html_text or "")[:50000], "html.parser")
      gen = soup_tmp.find("meta", attrs={"name": "generator"})
      if gen:
        generator_meta = str(gen.get("content", "")).lower()
    except Exception:
      pass

    cms = "Custom Stack"
    cms_tag = "WEB"
    cms_color = "#607d8b"
    is_wordpress = False

    if (
      "wp-content" in html_low
      or "wp-includes" in html_low
      or "wordpress" in generator_meta
      or "wordpress" in x_generator
    ):
      cms, cms_tag, cms_color, is_wordpress = "WordPress", "WP", "#21759b", True
    elif "joomla" in html_low or "joomla" in generator_meta or "joomla" in x_powered:
      cms, cms_tag, cms_color = "Joomla", "JML", "#4a73ab"
    elif "drupal" in html_low or "drupal" in generator_meta:
      cms, cms_tag, cms_color = "Drupal", "DRP", "#0678be"
    elif "shopify" in html_low or "shopify" in x_powered or "myshopify.com" in html_low:
      cms, cms_tag, cms_color = "Shopify", "SHP", "#5c6ac4"
    elif (
      "static.parastorage.com" in html_low
      or "wixsite.com" in html_low
      or "wix.com" in html_low
      or "_wix_" in html_low
    ):
      cms, cms_tag, cms_color = "Wix", "WIX", "#0f172a"
    elif "squarespace.com" in html_low or "squarespace" in generator_meta:
      cms, cms_tag, cms_color = "Squarespace", "SQS", "#222222"
    elif "webflow.com" in html_low or "webflow.io" in html_low:
      cms, cms_tag, cms_color = "Webflow", "WF", "#4353ff"
    elif "ghost.io" in html_low or 'content="ghost"' in html_low:
      cms, cms_tag, cms_color = "Ghost", "GH", "#738a94"
    elif "opencart" in html_low or "route=common" in html_low or "opencart" in generator_meta:
      cms, cms_tag, cms_color = "OpenCart", "OC", "#23adef"
    elif "prestashop" in html_low or "presta_shop" in html_low:
      cms, cms_tag, cms_color = "PrestaShop", "PS", "#df0067"
    elif "php" in x_powered:
      cms, cms_tag, cms_color = "PHP (Custom)", "PHP", "#8892bf"
    elif "asp.net" in x_powered or "asp.net" in html_low:
      cms, cms_tag, cms_color = "ASP.NET", "NET", "#512bd4"
    elif "next.js" in html_low or "__next" in html_low:
      cms, cms_tag, cms_color = "Next.js", "NEXT", "#0f172a"
    elif "react" in html_low and ("root" in html_low or "__react" in html_low):
      cms, cms_tag, cms_color = "React SPA", "REACT", "#0284c7"

    technologies = []
    if cms == "WordPress":
      if "woocommerce" in html_low:
        technologies.append("WooCommerce (E-commerce)")
      if "elementor" in html_low:
        technologies.append("Elementor Page Builder")
      if "wpml" in html_low:
        technologies.append("WPML Multilingual")
    if "googletagmanager.com" in html_low:
      technologies.append("Google Tag Manager")
    if "connect.facebook.net" in html_low or "fbq(" in html_low:
      technologies.append("Meta Pixel")
    if "google-analytics.com" in html_low or "gtag(" in html_low:
      technologies.append("Google Analytics")
    if "cloudflare.com" in html_low or "__cfduid" in html_low:
      technologies.append("Cloudflare CDN")
    if "recaptcha.net" in html_low or "g-recaptcha" in html_low:
      technologies.append("Google reCAPTCHA")
    if "jquery" in html_low:
      technologies.append("jQuery")
    if "bootstrap" in html_low:
      technologies.append("Bootstrap CSS")

    return {
      "cms": cms,
      "cms_tag": cms_tag,
      "cms_color": cms_color,
      "is_wordpress": is_wordpress,
      "technologies": technologies,
    }

  def _fetch_domain_home(self, domain: str) -> tuple[requests.Response | None, float]:
    """Measure live response latency trying HTTPS first with HTTP fallback (SSRF-safe)."""
    for scheme in ("https", "http"):
      target = f"{scheme}://{domain}"
      if not normalize_and_validate_url(target):
        continue
      try:
        start_time = time.time()
        resp = fetch_html_limited(target, timeout=10)
        load_time = time.time() - start_time
        if resp and resp.status_code == 200 and normalize_and_validate_url(resp.url):
          return resp, load_time
      except Exception:
        continue
    return None, 0.0

  def query_tranco_rank(self, domain: str) -> dict:
    """Query Tranco public research Top-1M ranking API (open data, zero API key)."""
    clean = self.clean_domain(domain)
    if not clean:
      return {"ranked": False, "rank": None, "source": "Tranco Top 1M"}
    try:
      resp = requests.get(f"https://tranco-list.eu/api/ranks/domain/{urllib.parse.quote(clean)}", timeout=6)
      if resp.status_code == 200:
        ranks = (resp.json() or {}).get("ranks") or []
        if ranks and isinstance(ranks[0], dict) and ranks[0].get("rank"):
          return {"ranked": True, "rank": int(ranks[0]["rank"]), "source": "Tranco Top 1M Research API"}
    except Exception as exc:
      logger.debug("Tranco lookup note (%s): %s", clean, exc)
    return {"ranked": False, "rank": None, "source": "Unranked in Tranco Top 1M"}

  def query_crtsh_footprint(self, domain: str) -> dict:
    """Query crt.sh Certificate Transparency logs for real SSL certs and public subdomains."""
    clean = self.clean_domain(domain)
    if not clean:
      return {"cert_count": 0, "subdomains": [], "subdomain_count": 0, "source": "crt.sh CT Logs"}
    try:
      url = f"https://crt.sh/?q=%25.{urllib.parse.quote(clean)}&output=json"
      resp = requests.get(url, headers={"User-Agent": "Findix365/4.0 (OSINT Domain Check)"}, timeout=8)
      if resp.status_code == 200:
        data = resp.json()
        if isinstance(data, list):
          subs: set[str] = set()
          for entry in data[:250]:
            for raw_sub in str(entry.get("name_value") or "").splitlines():
              s = raw_sub.strip().lower().lstrip("*.")
              if s and s.endswith(clean) and " " not in s:
                subs.add(s)
          sorted_subs = sorted(subs)
          return {
            "cert_count": len(data),
            "subdomains": sorted_subs[:40],
            "subdomain_count": len(sorted_subs),
            "source": "crt.sh Certificate Transparency",
          }
    except Exception as exc:
      logger.debug("crt.sh lookup note (%s): %s", clean, exc)
    return {"cert_count": 0, "subdomains": [], "subdomain_count": 0, "source": "crt.sh Unavailable"}

  def count_sitemap_urls(self, domain: str) -> int:
    """Count declared URLs inside a site's public /sitemap.xml file (SSRF-safe)."""
    clean = self.clean_domain(domain)
    if not clean or not normalize_and_validate_url(f"https://{clean}"):
      return 0
    for path in ("/sitemap.xml", "/sitemap_index.xml"):
      try:
        r = fetch_html_limited(f"https://{clean}{path}", max_bytes=450_000, timeout=5)
        if r is not None and r.status_code == 200 and "<loc>" in r.text.lower():
          return len(re.findall(r"<loc>\s*https?://", r.text, re.IGNORECASE))
      except Exception:
        continue
    return 0

  def _open_source_telemetry(self, domain: str) -> dict:
    """Measure genuine open-source domain metrics (no synthetic visitor/backlink fabrication)."""
    try:
      resp, load_time = self._fetch_domain_home(domain)
      if resp is None:
        return {"error": "Site is unreachable or offline."}

      html_text = resp.text
      html_len = len(html_text)
      soup = BeautifulSoup(html_text, "html.parser")

      cms_info = self.detect_cms(html_text, dict(resp.headers))
      cms_name = cms_info["cms"]
      speed_label = "Fast" if load_time < 1.5 else ("Normal" if load_time < 3.5 else "Slow")
      cms_and_speed = f"{cms_name} | {speed_label} ({load_time:.2f}s)"

      meta_desc = soup.find("meta", attrs={"name": "description"})
      h1_tags = soup.find_all("h1")
      seo_status = "Complete Meta & H1" if (meta_desc and h1_tags) else ("Partial Meta Tags" if (meta_desc or h1_tags) else "Missing Core Meta")

      tranco = self.query_tranco_rank(domain)
      crtsh = self.query_crtsh_footprint(domain)
      sitemap_urls = self.count_sitemap_urls(domain)
      cc_status = self.commoncrawl_count(domain)

      tranco_label = f"#{tranco['rank']} (Tranco 1M)" if tranco.get("ranked") else "Not in Tranco Top 1M"
      ct_label = f"{crtsh['subdomain_count']} subdomains ({crtsh['cert_count']} CT certs)" if crtsh["cert_count"] else "No public CT records found"
      sitemap_label = f"{sitemap_urls} URLs in sitemap.xml" if sitemap_urls else "No public sitemap.xml"

      freshness_status = f"{round(html_len / 1024.0, 1)} KB HTML"
      if str(datetime.datetime.now().year) in html_text:
        freshness_status += " | Current Year Active"

      return {
        "fallback_mode": False,
        "measured_only": True,
        "domain": domain,
        "cms": cms_name,
        "cms_info": cms_info,
        "response_ms": int(round(load_time * 1000)),
        "tranco": tranco,
        "crtsh": crtsh,
        "sitemap_urls": sitemap_urls,
        "commoncrawl": cc_status,
        "total_visits": ("Tranco Global Rank", tranco_label),
        "bounce_rate": ("Certificate Logs (crt.sh)", ct_label),
        "pages_per_visit": ("Stack & Speed", cms_and_speed),
        "avg_visit_duration": ("Meta & Heading Tags", seo_status),
        "global_rank": ("Indexed Sitemap", sitemap_label),
        "top_country": ("Payload & Freshness", freshness_status),
      }
    except Exception as exc:
      logger.error("Open telemetry error: %s", exc)
      return {"error": "Live inspection failed (site unreachable or protected)."}

  def _fallback_seo_analysis(self, domain: str) -> dict:
    """Delegate legacy fallback calls to real measured open-source telemetry."""
    return self._open_source_telemetry(domain)

  def commoncrawl_count(self, domain: str) -> str:
    """Query the latest CommonCrawl CDX index for indexed page count."""
    from src.services.seo_engine import seo_engine
    domain = self.clean_domain(domain)
    try:
      cc_idx = seo_engine._latest_commoncrawl_index()
      url = (
        f"https://index.commoncrawl.org/{cc_idx}"
        f"?url={urllib.parse.quote(domain)}/*&output=json&limit=1&showNumPages=true"
      )
      resp = requests.get(url, timeout=8)
      if resp.status_code == 200:
        pages = resp.json().get("pages", 0)
        if pages == 0:
          return f"Not indexed in CommonCrawl ({cc_idx})"
        return f"~{pages * 5} URLs indexed ({cc_idx})"
      return "CommonCrawl unavailable"
    except Exception as exc:
      logger.warning("CommonCrawl lookup error: %s", exc)
      return "CommonCrawl lookup failed"

  def extract_keywords(self, domain: str) -> list:
    """Extract weighted keywords from title, meta tags, headings, and body copy."""
    domain = self.clean_domain(domain)
    try:
      resp, _ = self._fetch_domain_home(domain)
      if resp is None:
        return []

      soup = BeautifulSoup(resp.content, "html.parser")
      word_freq: dict[str, int] = {}

      def add_words(text: str, weight: int = 1):
        if not text:
          return
        words = re.findall(r"[a-zA-Z]{3,}", text.lower())
        for w in words:
          if w not in _STOPWORDS and len(w) > 2:
            word_freq[w] = word_freq.get(w, 0) + weight

      title = soup.find("title")
      if title:
        add_words(title.get_text(), 5)

      mk = soup.find("meta", attrs={"name": "keywords"})
      if mk:
        add_words(mk.get("content", ""), 4)

      md = soup.find("meta", attrs={"name": "description"})
      if md:
        add_words(md.get("content", ""), 3)

      for tag in soup.find_all("h1"):
        add_words(tag.get_text(), 4)

      for tag in soup.find_all("h2"):
        add_words(tag.get_text(), 3)

      for tag in soup.find_all(["strong", "b"]):
        add_words(tag.get_text(), 2)

      body = soup.get_text(separator=" ", strip=True)[:3000]
      add_words(body, 1)

      sorted_kw = sorted(word_freq.items(), key=lambda x: x[1], reverse=True)
      return sorted_kw[:20]

    except Exception as exc:
      logger.warning("Keyword extraction error: %s", exc)
      return []


traffic_engine = TrafficEngine()
