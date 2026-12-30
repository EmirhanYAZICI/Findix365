import datetime
import re
import time
import urllib.parse

import requests
from bs4 import BeautifulSoup

from src.core.logger import get_logger
from src.services.scraper import normalize_and_validate_url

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
      cms, cms_tag, cms_color = "Joomla", "JML", "#f4803f"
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
    """Measure live response latency trying HTTPS first with HTTP fallback."""
    for scheme in ("https", "http"):
      target = f"{scheme}://{domain}"
      if not normalize_and_validate_url(target):
        continue
      try:
        start_time = time.time()
        resp = requests.get(target, headers=self.headers, timeout=10)
        load_time = time.time() - start_time
        if resp.status_code == 200:
          return resp, load_time
      except Exception:
        continue
    return None, 0.0

  def _fallback_seo_analysis(self, domain: str) -> dict:
    """Estimate digital presence score locally using speed, CMS, meta tags, and freshness."""
    try:
      resp, load_time = self._fetch_domain_home(domain)
      if resp is None:
        return {"error": "Site is unreachable or offline."}

      html_text = resp.text
      html_len = len(html_text)
      soup = BeautifulSoup(html_text, "html.parser")

      cms_info = self.detect_cms(html_text, dict(resp.headers))
      cms_name = cms_info["cms"]
      is_wp = cms_info["is_wordpress"]

      score = 0
      if is_wp:
        score += 10
      elif html_len > 200000:
        score += 15

      speed_label = "Normal"
      if load_time < 1.0:
        score += 15
        speed_label = "Very Fast"
      elif load_time < 3.0:
        score += 10
        speed_label = "Fast"
      elif load_time > 5.0:
        score -= 10
        speed_label = "Slow"

      cms_and_speed = f"{cms_name} | {speed_label} ({load_time:.1f}s)"

      meta_desc = soup.find("meta", attrs={"name": "description"})
      meta_keys = soup.find("meta", attrs={"name": "keywords"})
      h1_tags = soup.find_all("h1")

      seo_count = 0
      if meta_desc:
        score += 10
        seo_count += 1
      if meta_keys:
        score += 5
        seo_count += 1
      if h1_tags:
        score += 10
        seo_count += 1

      if seo_count == 3:
        seo_status = "Strong (Complete Tags)"
      elif seo_count == 2:
        seo_status = "Good (Core Tags Present)"
      else:
        seo_status = "Weak (Missing Tags)"

      links = soup.find_all("a")
      link_count = len(links)

      freshness_status = "Static (No Current Year)"
      current_year = str(datetime.datetime.now().year)
      if current_year in html_text:
        score += 10
        freshness_status = "Active (Updated)"

      if any("blog" in (a.get("href", "")).lower() for a in links):
        score += 10
        freshness_status += " + Blog"

      if link_count > 500 and html_len > 300000:
        score += 20

      score = max(0, min(100, score))

      if link_count > 500 and html_len > 300000 and score >= 85:
        tier = "Enterprise / Marketplace"
        est_visits = "1M+ (High Volume)"
        est_backlinks = "Very High Authority (10K+ Links)"
      elif score >= 80:
        tier = "Established Corporate"
        est_visits = "10K - 100K (High)"
        est_backlinks = "High Authority (Sector Leader)"
      elif score >= 50:
        tier = "Standard Business"
        est_visits = "1K - 10K (Moderate)"
        est_backlinks = "Medium Authority (Organic Profile)"
      else:
        tier = "Early / Low Footprint"
        est_visits = "< 1K (Low)"
        est_backlinks = "Low Authority (Minimal Backlinks)"

      return {
        "fallback_mode": True,
        "domain": domain,
        "cms_info": cms_info,
        "total_visits":       ("Estimated Traffic", est_visits),
        "bounce_rate":        ("Backlinks & Authority", est_backlinks),
        "pages_per_visit":    ("Stack & Speed", cms_and_speed),
        "avg_visit_duration": ("Meta & SEO Health", seo_status),
        "global_rank":        ("Content Freshness", freshness_status),
        "top_country":        ("Digital Presence Score", f"{score}/100 ({tier})"),
      }
    except Exception as exc:
      logger.error("Fallback SEO analysis error: %s", exc)
      return {"error": "Analysis failed (site unreachable or protected)."}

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
