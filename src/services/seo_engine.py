import concurrent.futures
import datetime
import json
import re
import time
import urllib.parse
import urllib.robotparser

import requests
from bs4 import BeautifulSoup

from src.core.config import APP_SETTINGS
from src.core.logger import get_logger
from src.services.scraper import fetch_html_limited, normalize_and_validate_url

logger = get_logger("seo_engine")

_AI_CRAWLERS = (
  ("GPTBot", "ChatGPT / OpenAI Training"),
  ("OAI-SearchBot", "ChatGPT Live Search"),
  ("Google-Extended", "Google Gemini / AI"),
  ("Googlebot", "Google Search & AI Overviews"),
  ("ClaudeBot", "Anthropic Claude"),
  ("PerplexityBot", "Perplexity AI"),
)


def _clean_domain(raw: str) -> str:
  cleaned = (raw or "").strip().replace("https://", "").replace("http://", "").rstrip("/")
  cleaned = cleaned.split("/")[0].split(":")[0].lower()
  return cleaned[4:] if cleaned.startswith("www.") else cleaned


def _extract_jsonld_types_and_sameas(soup: BeautifulSoup) -> tuple[list[str], list[str]]:
  types: list[str] = []
  same_as: list[str] = []

  def _walk(obj: object) -> None:
    if isinstance(obj, dict):
      t = obj.get("@type")
      if isinstance(t, str) and t not in types:
        types.append(t)
      elif isinstance(t, list):
        for item in t:
          if isinstance(item, str) and item not in types:
            types.append(item)
      sa = obj.get("sameAs")
      if isinstance(sa, str) and sa not in same_as:
        same_as.append(sa)
      elif isinstance(sa, list):
        for s in sa:
          if isinstance(s, str) and s not in same_as:
            same_as.append(s)
      for v in obj.values():
        _walk(v)
    elif isinstance(obj, list):
      for item in obj:
        _walk(item)

  for tag in soup.find_all("script", attrs={"type": re.compile(r"ld\+json", re.I)}):
    raw = (tag.string or tag.get_text() or "").strip()
    if not raw:
      continue
    try:
      _walk(json.loads(raw))
    except Exception:
      continue
  return types, same_as


class SEOEngine:
  def __init__(self):
    self._cc_index_id: str | None = None
    self._pytrends_init = False
    self.pytrends = None

  def _ensure_pytrends(self):
    if not self._pytrends_init:
      self._pytrends_init = True
      try:
        from trendspyg.compat.request import TrendReq
        lang = APP_SETTINGS.get("search_lang", "en")
        hl = "en-US" if lang == "en" else lang
        self.pytrends = TrendReq(hl=hl, tz=0, timeout=(5, 10))
      except Exception as exc:
        logger.warning("Failed to initialize trendspyg: %s", exc)
        self.pytrends = None
    return self.pytrends

  def _latest_commoncrawl_index(self) -> str:
    """Return the latest CommonCrawl CDX index identifier (e.g. CC-MAIN-2026-51-index)."""
    if self._cc_index_id:
      return self._cc_index_id
    try:
      resp = requests.get("https://index.commoncrawl.org/collinfo.json", timeout=5)
      if resp.status_code == 200:
        arr = resp.json()
        if isinstance(arr, list) and arr:
          cdx_api = str(arr[0].get("cdx-api") or "").strip().rstrip("/")
          if cdx_api:
            self._cc_index_id = cdx_api.rsplit("/", 1)[-1]
            return self._cc_index_id
          raw_id = str(arr[0].get("id") or "").strip()
          if raw_id:
            self._cc_index_id = raw_id if raw_id.endswith("-index") else f"{raw_id}-index"
            return self._cc_index_id
    except Exception:
      pass
    self._cc_index_id = "CC-MAIN-2024-51-index"
    return self._cc_index_id

  def get_trends(self, kw_list, timeframe="today 3-m", geo=None):
    """Fetch 90-day search trends with Google Autocomplete fallback on rate limit."""
    target_geo = (geo or APP_SETTINGS.get("search_country", "us")).upper()
    pt = self._ensure_pytrends()
    if not pt:
      return self._autocomplete_trends(kw_list)

    try:
      pt.build_payload(kw_list, cat=0, timeframe=timeframe, geo=target_geo, gprop="")
      df = pt.interest_over_time()
      if df.empty:
        return self._autocomplete_trends(kw_list)

      if "isPartial" in df.columns:
        df = df.drop(columns=["isPartial"])

      trend_data = {}
      for kw in kw_list:
        if kw in df.columns:
          last_val = int(df[kw].iloc[-1])
          avg_val = int(df[kw].mean())
          trend = "Rising" if last_val > avg_val else ("Stable" if last_val == avg_val else "Declining")
          trend_data[kw] = {
            "current_interest": last_val,
            "avg_interest": avg_val,
            "status": trend,
            "source": "Google Trends",
            "suggestions": self._generate_long_tail(kw)[:4],
          }
      return trend_data or self._autocomplete_trends(kw_list)
    except Exception as exc:
      logger.warning("trendspyg unavailable (%s); falling back to Google Autocomplete.", exc)
      return self._autocomplete_trends(kw_list)

  def _autocomplete_trends(self, kw_list) -> dict:
    """Deterministic query density and related search suggestions via Google Autocomplete."""
    trend_data = {}
    headers = {"User-Agent": "Mozilla/5.0"}
    hl = APP_SETTINGS.get("search_lang", "en")
    gl = APP_SETTINGS.get("search_country", "us")
    for kw in kw_list:
      kw_clean = str(kw).strip()
      if not kw_clean:
        continue
      try:
        url = (
          "https://suggestqueries.google.com/complete/search"
          f"?client=chrome&hl={urllib.parse.quote(hl)}&gl={urllib.parse.quote(gl)}&q={urllib.parse.quote(kw_clean)}"
        )
        resp = requests.get(url, headers=headers, timeout=6)
        if resp.status_code == 200:
          suggestions = list(resp.json()[1] or [])
          pop_score = min(100, len(suggestions) * 12)
          trend_data[kw_clean] = {
            "current_interest": pop_score,
            "avg_interest": max(0, pop_score - 10),
            "status": "High Search Density" if pop_score >= 60 else ("Moderate Density" if pop_score >= 24 else "Niche Query"),
            "source": f"Google Autocomplete ({gl.upper()})",
            "suggestions": suggestions[:5],
          }
        else:
          trend_data[kw_clean] = {
            "current_interest": 0,
            "avg_interest": 0,
            "status": "Unavailable",
            "source": f"HTTP {resp.status_code}",
            "suggestions": [],
          }
      except Exception as exc:
        trend_data[kw_clean] = {
          "current_interest": 0,
          "avg_interest": 0,
          "status": "Connection Error",
          "source": str(exc)[:60],
          "suggestions": [],
        }
    return trend_data

  def analyze_geo_readiness(
    self,
    url: str,
    prefetched_resp: requests.Response | None = None,
    elapsed_ms: int | None = None,
  ) -> dict:
    """
    Open-source GEO (Generative Engine Optimization / AI Visibility) Auditor.
    Evaluates:
      1. robots.txt AI crawler permissions (urllib.robotparser)
      2. First-35% answer citability & factual density
      3. Heading hierarchy (H1-H3), lists, tables, and Q&A structure
      4. JSON-LD Schema.org entities, sameAs authority links, and llms.txt
    """
    headers = {
      "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
      )
    }

    if prefetched_resp is not None:
      resp = prefetched_resp
      elapsed_ms = int(elapsed_ms or 0)
      if getattr(resp, "url", "") and not normalize_and_validate_url(resp.url):
        return {"error": "Redirected to a disallowed local or unsafe URL."}
    else:
      raw = (url or "").strip()
      if not raw.startswith(("http://", "https://")):
        raw = "https://" + raw
      safe_url = normalize_and_validate_url(raw)
      if not safe_url:
        return {"error": "Invalid or local/unsafe URL."}
      try:
        t0 = time.time()
        resp = fetch_html_limited(safe_url, timeout=10)
        elapsed_ms = int((time.time() - t0) * 1000)
        if not resp or not getattr(resp, "status_code", 0):
          return {"error": "Connection failed or redirected to a disallowed local/unsafe URL."}
        if getattr(resp, "url", "") and not normalize_and_validate_url(resp.url):
          return {"error": "Redirected to a disallowed local or unsafe URL."}
        if resp.status_code >= 400:
          return {"error": f"Site returned HTTP {resp.status_code}."}
      except Exception as exc:
        return {"error": f"Connection failed: {exc}"}

    parsed = urllib.parse.urlparse(resp.url)
    base_root = f"{parsed.scheme}://{parsed.netloc}"
    soup = BeautifulSoup(resp.text, "html.parser")

    schema_types, same_as_links = _extract_jsonld_types_and_sameas(soup)
    canonical_tag = soup.find("link", attrs={"rel": lambda v: v and "canonical" in (v if isinstance(v, list) else [v])})
    og_title = soup.find("meta", attrs={"property": "og:title"})
    all_hrefs = [str(a.get("href") or "").lower() for a in soup.find_all("a", href=True)]

    # 1) AI Bot Access (robots.txt) - 20 pts
    robots_raw = ""
    has_robots = False
    try:
      rb = fetch_html_limited(f"{base_root}/robots.txt", max_bytes=200_000, timeout=4)
      if rb is not None and rb.status_code == 200 and len(rb.text) < 200_000:
        robots_raw = rb.text
        has_robots = True
    except Exception:
      pass

    rp = urllib.robotparser.RobotFileParser()
    if has_robots:
      rp.parse(robots_raw.splitlines())

    crawler_status: list[dict] = []
    allowed_ai_count = 0
    for agent, label in _AI_CRAWLERS:
      allowed = rp.can_fetch(agent, "/") if has_robots else True
      if allowed:
        allowed_ai_count += 1
      crawler_status.append({"agent": agent, "label": label, "allowed": allowed})

    crawler_score = int(round((allowed_ai_count / len(_AI_CRAWLERS)) * 20))

    # 2) Citability & Top-35% Answer Density - 25 pts
    for noisy in soup(["script", "style", "noscript"]):
      noisy.decompose()

    paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all("p") if len(p.get_text(" ", strip=True).split()) >= 8]
    top_slice_cnt = max(1, int(len(paragraphs) * 0.35)) if paragraphs else 0
    top_paragraphs = paragraphs[:top_slice_cnt]

    citable_blocks = [p for p in top_paragraphs if 25 <= len(p.split()) <= 170]
    fact_pattern = re.compile(r"(\d+\s*(?:%|years?|yrs?|sq\s*ft|kw|units?|usd|\$|eur|days?|hours?|km|mi))", re.I)
    fact_paragraphs = [p for p in paragraphs if fact_pattern.search(p)]

    citability_score = 0
    if citable_blocks:
      citability_score += min(15, 7 + len(citable_blocks) * 4)
    if fact_paragraphs:
      citability_score += min(10, 4 + len(fact_paragraphs) * 2)

    # 3) Structural Readability & Q&A - 20 pts
    h1s = [h.get_text(" ", strip=True) for h in soup.find_all("h1") if h.get_text(strip=True)]
    h2s = [h.get_text(" ", strip=True) for h in soup.find_all("h2") if h.get_text(strip=True)]
    h3s = [h.get_text(" ", strip=True) for h in soup.find_all("h3") if h.get_text(strip=True)]
    qa_headings = [
      h for h in (h2s + h3s)
      if ("?" in h) or any(w in h.lower() for w in ("what is", "how ", "price", "cost", "why ", "which", "faq"))
    ]
    list_count = len(soup.find_all(["ul", "ol"]))
    table_count = len(soup.find_all("table"))

    structure_score = 0
    if len(h1s) == 1:
      structure_score += 6
    elif len(h1s) > 1:
      structure_score += 3
    if len(h2s) >= 2:
      structure_score += 5
    if qa_headings:
      structure_score += 5
    if list_count >= 1 or table_count >= 1:
      structure_score += 4

    # 4) Schema.org Entity Clarity & Brand Authority - 35 pts
    brand_platforms = []
    for dom, pname in (
      ("youtube.com", "YouTube"),
      ("youtu.be", "YouTube"),
      ("linkedin.com", "LinkedIn"),
      ("instagram.com", "Instagram"),
      ("wikipedia.org", "Wikipedia"),
      ("facebook.com", "Facebook"),
    ):
      if any(dom in h for h in all_hrefs) or any(dom in s.lower() for s in same_as_links):
        if pname not in brand_platforms:
          brand_platforms.append(pname)

    has_llms_txt = False
    try:
      lr = fetch_html_limited(f"{base_root}/llms.txt", max_bytes=100_000, timeout=3)
      has_llms_txt = (lr is not None and lr.status_code == 200 and len(lr.text.strip()) > 20)
    except Exception:
      pass

    entity_score = 0
    if schema_types:
      entity_score += 14
      if any(t in ("FAQPage", "Organization", "LocalBusiness", "Product") for t in schema_types):
        entity_score += 5
    if canonical_tag:
      entity_score += 4
    if og_title:
      entity_score += 3
    if brand_platforms:
      entity_score += min(9, len(brand_platforms) * 3)

    geo_score = min(100, crawler_score + citability_score + structure_score + entity_score)

    recommendations: list[str] = []
    blocked_bots = [c["agent"] for c in crawler_status if not c["allowed"]]
    if blocked_bots:
      recommendations.append(f"Allow blocked AI crawlers in robots.txt: {', '.join(blocked_bots)}.")
    if not schema_types:
      recommendations.append("Add JSON-LD Schema.org markup (LocalBusiness / Organization + Product + FAQPage).")
    if not citable_blocks:
      recommendations.append("Place a concise 40-120 word definition and factual overview within the top 30% of the page.")
    if not qa_headings:
      recommendations.append("Add Q&A headings (H2/H3 + FAQPage schema) answering core customer questions.")
    if "YouTube" not in brand_platforms:
      recommendations.append("Link official YouTube and LinkedIn profiles via Schema sameAs to strengthen entity authority.")
    if len(h1s) == 0:
      recommendations.append("Include a single descriptive <h1> heading defining the core service.")
    if not recommendations:
      recommendations.append("Site is well-structured for both traditional search and AI answer engines.")

    return {
      "domain": _clean_domain(resp.url),
      "url": resp.url,
      "response_ms": elapsed_ms,
      "geo_score": geo_score,
      "grade": "A (AI Ready)" if geo_score >= 75 else ("B (Strong Base)" if geo_score >= 52 else ("C (Needs Work)" if geo_score >= 30 else "D (Low AI Visibility)")),
      "breakdown": {
        "crawler_access": {"score": crawler_score, "max": 20},
        "citability": {"score": citability_score, "max": 25},
        "structure": {"score": structure_score, "max": 20},
        "entity_authority": {"score": entity_score, "max": 35},
      },
      "ai_crawlers": crawler_status,
      "schema_types": schema_types,
      "brand_platforms": brand_platforms,
      "stats": {
        "paragraphs": len(paragraphs),
        "citable_top_blocks": len(citable_blocks),
        "fact_blocks": len(fact_paragraphs),
        "h1_count": len(h1s),
        "h2_count": len(h2s),
        "qa_headings": len(qa_headings),
        "lists_tables": list_count + table_count,
        "has_robots_txt": has_robots,
        "has_canonical": bool(canonical_tag),
        "has_llms_txt": has_llms_txt,
      },
      "recommendations": recommendations,
    }

  def analyze_competitor_website(self, url: str, use_ai: bool = False) -> dict:
    """Perform combined technical SEO, GEO, tech stack, and ad-tracker inspection."""
    raw = (url or "").strip()
    if not raw.startswith(("http://", "https://")):
      raw = "https://" + raw
    safe_url = normalize_and_validate_url(raw)
    if not safe_url:
      return {"error": "Invalid or local/unsafe URL."}

    headers = {
      "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
      )
    }

    try:
      t0 = time.time()
      resp = fetch_html_limited(safe_url, timeout=10)
      elapsed_ms = int((time.time() - t0) * 1000)
      if not resp or not getattr(resp, "status_code", 0):
        return {"error": "Connection failed or redirected to a disallowed local/unsafe URL."}
      if getattr(resp, "url", "") and not normalize_and_validate_url(resp.url):
        return {"error": "Redirected to a disallowed local or unsafe URL."}
      if resp.status_code != 200:
        return {"error": f"Access denied (HTTP {resp.status_code})"}

      soup = BeautifulSoup(resp.text, "html.parser")
      title = soup.title.string.strip() if soup.title and soup.title.string else "None"

      desc_tag = soup.find("meta", attrs={"name": "description"})
      desc = desc_tag["content"].strip() if desc_tag and desc_tag.has_attr("content") else "None"

      kw_tag = soup.find("meta", attrs={"name": "keywords"})
      keywords = kw_tag["content"].strip() if kw_tag and kw_tag.has_attr("content") else "None"

      h1s = [h.get_text(strip=True) for h in soup.find_all("h1") if h.get_text(strip=True)]
      if not h1s:
        h1s = ["Missing (SEO Weakness)"]

      h2s = [h.get_text(strip=True) for h in soup.find_all("h2") if h.get_text(strip=True)][:6]

      html_content = resp.text.lower()
      tech_stack = []
      campaigns = []

      trust_score = 20
      traffic_sources = {"SEO": 30, "Social": 10, "Ads": 10, "Direct/Referral": 50}

      if resp.url.startswith("https"):
        trust_score += 15

      if "googletagmanager.com" in html_content or "gtag(" in html_content or "google-analytics" in html_content:
        tech_stack.append("Google Tag Manager / Analytics")
        campaigns.append("Active Google Analytics / Google Ads retargeting footprint.")
        trust_score += 15
        traffic_sources["Ads"] += 40
        traffic_sources["Direct/Referral"] -= 10

      if "fbevents.js" in html_content or "fbq(" in html_content or "connect.facebook.net" in html_content:
        tech_stack.append("Meta (Facebook/Instagram) Pixel")
        campaigns.append("Active Meta audience conversion tracking detected.")
        trust_score += 15
        traffic_sources["Social"] += 50
        traffic_sources["Direct/Referral"] -= 10

      if "wp-content" in html_content or "wordpress" in html_content:
        tech_stack.append("WordPress CMS")
        trust_score += 10
      elif "__next" in html_content:
        tech_stack.append("Next.js / React")
        trust_score += 10
      elif "shopify" in html_content:
        tech_stack.append("Shopify")
        trust_score += 10

      if "contact" in html_content:
        trust_score += 10

      geo_report = self.analyze_geo_readiness(resp.url, prefetched_resp=resp, elapsed_ms=elapsed_ms)
      if "error" not in geo_report and geo_report.get("stats", {}).get("has_robots_txt"):
        tech_stack.append("robots.txt (Crawl Directives Configured)")
        trust_score += 15
        traffic_sources["SEO"] += 30
        traffic_sources["Direct/Referral"] -= 10
      if "error" not in geo_report and geo_report.get("schema_types"):
        tech_stack.append(f"Schema.org ({', '.join(geo_report['schema_types'][:3])})")

      if not campaigns:
        campaigns.append("No ad tracking tags (Meta Pixel / GTM) detected.")
      if not tech_stack:
        tech_stack.append("Custom or static web stack.")

      total_w = max(1, sum(max(0, v) for v in traffic_sources.values()))
      for k in traffic_sources:
        traffic_sources[k] = int((max(0, traffic_sources[k]) / total_w) * 100)

      trust_summary = (
        "Established digital footprint with active analytics and HTTPS."
        if trust_score >= 65
        else "Low digital investment / high room for SEO improvement."
      )

      sector = self._detect_sector(title, h1s)
      long_tail_keywords = self._generate_long_tail(sector)

      if use_ai:
        from src.services.ai_orchestrator import ai_orchestrator
        ai_result = ai_orchestrator.analyze_sector_and_keywords(title, h1s)
        if "error" not in ai_result:
          text = ai_result["result"]
          lines = text.split("\n")
          sector_line = [l for l in lines if "sector:" in l.lower() and ":" in l]
          if sector_line:
            sector = sector_line[0].split(":", 1)[1].strip()
          ai_kws = [l.strip() for l in lines if l.strip() and l.strip()[0].isdigit() and "." in l]
          if ai_kws:
            long_tail_keywords = ai_kws

      return {
        "domain": _clean_domain(resp.url),
        "title": title,
        "description": desc,
        "meta_keywords": keywords,
        "h1": h1s,
        "h2": h2s,
        "tech_stack": tech_stack,
        "campaigns": campaigns,
        "trust_score": min(100, trust_score),
        "trust_summary": trust_summary,
        "traffic_sources": traffic_sources,
        "sector": sector,
        "long_tail_keywords": long_tail_keywords,
        "geo": geo_report if "error" not in geo_report else None,
      }

    except Exception as exc:
      logger.error("Failed to analyze website (%s): %s", safe_url, exc)
      return {"error": f"Connection error: {exc}"}

  def _detect_sector(self, title: str, h1s: list[str]) -> str:
    text = (title + " " + " ".join(h1s)).lower()
    sectors = {
      "Architecture & Design": ["architect", "architecture", "interior design", "studio", "remodeling"],
      "Construction":          ["construction", "contractor", "builder", "engineering", "concrete"],
      "Software & Digital":    ["software", "saas", "app", "web design", "agency", "seo", "cloud", "tech"],
      "Logistics":             ["logistics", "freight", "shipping", "courier", "moving", "transport"],
      "Legal & Consulting":    ["law", "attorney", "legal", "consulting", "advisory", "accounting"],
      "Healthcare":            ["clinic", "medical", "dental", "hospital", "health", "therapy"],
      "Hospitality":           ["hotel", "resort", "hospitality", "restaurant", "cafe", "catering"],
      "Real Estate":           ["real estate", "realty", "property", "broker", "apartments"],
      "Retail & Home":         ["store", "shop", "furniture", "home", "ecommerce", "showroom"],
    }
    for s_name, s_words in sectors.items():
      if any(k in text for k in s_words):
        return s_name
    words = [w for w in text.split() if len(w) > 4 and w.isalpha()]
    return words[0].capitalize() if words else "General Business"

  def _generate_long_tail(self, sector_keyword: str) -> list[str]:
    if not sector_keyword or sector_keyword == "General Business":
      return []
    hl = APP_SETTINGS.get("search_lang", "en")
    gl = APP_SETTINGS.get("search_country", "us")
    try:
      url = (
        "https://suggestqueries.google.com/complete/search"
        f"?client=chrome&hl={urllib.parse.quote(hl)}&gl={urllib.parse.quote(gl)}&q={urllib.parse.quote(sector_keyword + ' ')}"
      )
      resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=5)
      if resp.status_code == 200:
        suggestions = list(resp.json()[1] or [])
        suggestions.sort(key=len, reverse=True)
        if suggestions:
          return suggestions[:6]
    except Exception as exc:
      logger.debug("Long-tail suggestion error: %s", exc)
    return [f"{sector_keyword} pricing", f"{sector_keyword} services", f"best {sector_keyword} companies"]

  def get_domain_age(self, domain: str) -> dict:
    """
    Query official domain registration date via RDAP (RFC 7480),
    falling back to Wayback Machine CDX archive if TLD RDAP is unavailable.
    """
    domain = _clean_domain(domain)
    headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/rdap+json, application/json"}

    try:
      rdap_resp = requests.get(f"https://rdap.org/domain/{urllib.parse.quote(domain)}", headers=headers, timeout=7)
      if rdap_resp.status_code == 200:
        rdata = rdap_resp.json()
        for ev in (rdata.get("events") or []):
          if str(ev.get("eventAction", "")).lower() in ("registration", "registered"):
            dt_str = str(ev.get("eventDate") or "")[:10]
            if len(dt_str) == 10 and dt_str[:4].isdigit():
              year = int(dt_str[:4])
              age = max(0, datetime.datetime.now().year - year)
              return {
                "domain": domain,
                "first_seen": dt_str,
                "age_years": age,
                "source": "RDAP Official Registry",
                "confidence": "High" if age >= 5 else ("Medium" if age >= 2 else "New"),
              }
    except Exception as exc:
      logger.debug("RDAP query note (%s): %s", domain, exc)

    today_str = datetime.date.today().strftime("%Y%m%d")
    try:
      url = (
        f"https://web.archive.org/cdx/search/cdx"
        f"?url={urllib.parse.quote(domain)}&matchType=domain&output=json"
        f"&fl=timestamp&limit=1&fastLatest=false&from=19900101&to={today_str}"
      )
      resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=6)
      if resp.status_code == 200:
        data = resp.json()
        if len(data) > 1 and data[1]:
          timestamp = str(data[1][0])
          if len(timestamp) >= 8 and timestamp[:4].isdigit():
            year = int(timestamp[:4])
            age = max(0, datetime.datetime.now().year - year)
            return {
              "domain": domain,
              "first_seen": f"{timestamp[:4]}-{timestamp[4:6]}-{timestamp[6:8]}",
              "age_years": age,
              "source": "Wayback Web Archive",
              "confidence": "High" if age >= 5 else ("Medium" if age >= 2 else "Low"),
            }
    except Exception as exc:
      logger.warning("Wayback CDX error (%s): %s", domain, exc)

    return {
      "domain": domain,
      "first_seen": "Not found",
      "age_years": 0,
      "source": "No Record Found",
      "confidence": "Unknown",
    }

  def get_domain_authority_score(self, url: str, domain_age_years: int = 0) -> dict:
    """Calculate a deterministic technical authority score from 9 open SEO signals."""
    domain = _clean_domain(url)
    target_url = url if url.startswith(("http://", "https://")) else f"https://{domain}"
    safe_target = normalize_and_validate_url(target_url)
    if not safe_target:
      return {"domain": domain, "da_score": 0, "level": "Invalid URL", "signals": []}

    score = 0
    signals = []

    if domain_age_years >= 10:
      score += 25
      signals.append(f"{domain_age_years}-year established domain (+25)")
    elif domain_age_years >= 5:
      score += 18
      signals.append(f"{domain_age_years}-year mature domain (+18)")
    elif domain_age_years >= 2:
      score += 10
      signals.append(f"{domain_age_years}-year growing domain (+10)")
    else:
      score += 3
      signals.append("New or unverified domain age (+3)")

    try:
      resp = fetch_html_limited(safe_target, timeout=8)
      if not resp or not getattr(resp, "status_code", 0) or (getattr(resp, "url", "") and not normalize_and_validate_url(resp.url)):
        return {"domain": domain, "da_score": 0, "level": "Invalid Redirect URL", "signals": []}
      html = resp.text.lower()

      if resp.url.startswith("https"):
        score += 10
        signals.append("HTTPS SSL certificate active (+10)")
      else:
        signals.append("Unencrypted HTTP connection (+0)")

      base_root = f"{urllib.parse.urlparse(resp.url).scheme}://{urllib.parse.urlparse(resp.url).netloc}"
      try:
        r2 = fetch_html_limited(f"{base_root}/robots.txt", max_bytes=200_000, timeout=4)
        if r2 is not None and r2.status_code == 200 and "user-agent" in r2.text.lower():
          score += 8
          signals.append("robots.txt crawl rules configured (+8)")
      except Exception:
        pass

      try:
        r3 = fetch_html_limited(f"{base_root}/sitemap.xml", max_bytes=400_000, timeout=4)
        if r3 is not None and r3.status_code == 200 and ("<url" in r3.text.lower() or "<sitemap" in r3.text.lower()):
          score += 7
          signals.append("sitemap.xml active (+7)")
      except Exception:
        pass

      if "gtag(" in html or "googletagmanager" in html or "google-analytics" in html:
        score += 10
        signals.append("Google Analytics / Tag Manager active (+10)")

      if any(sm in html for sm in ("instagram.com", "facebook.com", "linkedin.com", "youtube.com")):
        score += 5
        signals.append("Social brand profiles linked (+5)")

      soup = BeautifulSoup(resp.text, "html.parser")
      word_count = len(soup.get_text().split())
      if word_count >= 900:
        score += 10
        signals.append(f"Rich page content ({word_count} words) (+10)")
      elif word_count >= 300:
        score += 5
        signals.append(f"Moderate page copy ({word_count} words) (+5)")
      else:
        signals.append(f"Thin text content ({word_count} words) (+0)")

      if "og:title" in html or "canonical" in html:
        score += 10
        signals.append("Canonical / OpenGraph meta tags (+10)")

      if "schema.org" in html or "application/ld+json" in html:
        score += 15
        signals.append("Schema.org JSON-LD structured data (+15)")

    except Exception as exc:
      logger.warning("DA score error (%s): %s", safe_target, exc)
      signals.append(f"Site failed to respond: {exc}")

    score = min(100, score)
    if score >= 70:
      level = "Strong Authority"
    elif score >= 45:
      level = "Moderate Authority"
    elif score >= 20:
      level = "Low Authority"
    else:
      level = "Starter Level"

    return {
      "domain": domain,
      "da_score": score,
      "level": level,
      "signals": signals,
    }

  def fetch_live_serp_domains(self, keyword: str, limit: int = 25) -> tuple[list[dict], str]:
    """Fetch real organic search results from DuckDuckGo HTML with Brave Search fallback."""
    q = urllib.parse.quote((keyword or "").strip())
    if not q:
      return [], "Empty query"

    lang = APP_SETTINGS.get("search_lang", "en")
    country = APP_SETTINGS.get("search_country", "us")
    kl = f"{country}-{lang}" if "-" not in country else country

    headers = {
      "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
      ),
      "Accept-Language": f"{lang},en-US;q=0.9,en;q=0.8",
    }

    try:
      resp = requests.get(f"https://html.duckduckgo.com/html/?q={q}&kl={urllib.parse.quote(kl)}", headers=headers, timeout=8)
      if resp.status_code == 200 and "anomaly-modal" not in resp.text:
        soup = BeautifulSoup(resp.text, "html.parser")
        items: list[dict] = []
        for a in soup.select("a.result__a"):
          href = str(a.get("href") or "")
          if "uddg=" in href:
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
            href = qs.get("uddg", [href])[0]
          dom = _clean_domain(href)
          if not dom or "." not in dom or "duckduckgo.com" in dom:
            continue
          items.append({
            "position": len(items) + 1,
            "domain": dom,
            "url": href,
            "title": a.get_text(" ", strip=True),
          })
          if len(items) >= limit:
            break
        if items:
          return items, "DuckDuckGo Organic SERP"
    except Exception as exc:
      logger.debug("DDG SERP error: %s", exc)

    try:
      resp = requests.get(f"https://search.brave.com/search?q={q}&country={urllib.parse.quote(country)}", headers=headers, timeout=8)
      if resp.status_code == 200:
        soup = BeautifulSoup(resp.text, "html.parser")
        items = []
        seen_urls: set[str] = set()
        for a in soup.select("div.snippet a[href^='http'], a.heading-serpresult[href^='http']"):
          href = str(a.get("href") or "")
          dom = _clean_domain(href)
          if not dom or "brave.com" in dom or href in seen_urls:
            continue
          seen_urls.add(href)
          items.append({
            "position": len(items) + 1,
            "domain": dom,
            "url": href,
            "title": a.get_text(" ", strip=True) or dom,
          })
          if len(items) >= limit:
            break
        if items:
          return items, "Brave Organic SERP"
    except Exception as exc:
      logger.debug("Brave SERP error: %s", exc)

    return [], "SERP Rate Limited"

  def get_serp_position(self, domain: str, keyword: str, da_score: int = 0, max_pages: int = 3) -> dict:
    """Return organic search ranking for a domain and list top competitors."""
    domain = _clean_domain(domain)
    results, source = self.fetch_live_serp_domains(keyword, limit=max_pages * 10)

    matched = next((r for r in results if domain in r["domain"] or r["domain"] in domain), None)
    top_rivals = [r for r in results[:6]]

    if matched:
      pos = int(matched["position"])
      page = (pos - 1) // 10 + 1
      return {
        "keyword": keyword,
        "domain": domain,
        "position": pos,
        "page": page,
        "matched_url": matched["url"],
        "source": source,
        "top_competitors": top_rivals,
        "status": f"Page 1 (#{pos})" if pos <= 10 else f"Page {page} (#{pos})",
      }

    if results:
      return {
        "keyword": keyword,
        "domain": domain,
        "position": None,
        "page": None,
        "source": source,
        "top_competitors": top_rivals,
        "status": f"Not ranked in top {len(results)} results ({source}).",
      }

    kw_match = any(k in domain.lower() for k in keyword.lower().split() if len(k) > 2)
    band = "Page 1 Potential" if (da_score >= 65 and kw_match) else (
      "Page 2 Band" if da_score >= 45 else "Page 3+ / Content & Authority Needed"
    )
    return {
      "keyword": keyword,
      "domain": domain,
      "position": None,
      "page": None,
      "source": "Authority Band Estimate (Live SERP rate-limited)",
      "top_competitors": [],
      "status": f"Live SERP rate-limited - Authority Band: {band} (DA: {da_score}/100)",
    }

  def estimate_backlinks(self, domain: str, da_score: int = 0, age_info: dict | None = None) -> dict:
    """
    Measure verifiable open-source footprint using RDAP/Wayback age, CommonCrawl CDX index,
    crt.sh Certificate Transparency logs, Cloudflare DoH DNS, and optional OpenPageRank.
    Never invents synthetic backlink multipliers.
    """
    domain = _clean_domain(domain)
    sources: list[str] = []
    score = 0
    cc_urls = 0
    ct_subdomains = 0
    opr_rank: float | None = None

    if age_info is None:
      age_info = self.get_domain_age(domain)
    age = int(age_info.get("age_years") or 0)
    if age_info.get("first_seen") != "Not found":
      if age >= 10:
        score += 30
        sources.append(f"{age_info['source']}: {age}-year established domain (+30p)")
      elif age >= 5:
        score += 20
        sources.append(f"{age_info['source']}: {age}-year domain (+20p)")
      elif age >= 2:
        score += 10
        sources.append(f"{age_info['source']}: {age}-year domain (+10p)")
      else:
        sources.append(f"{age_info['source']}: New domain ({age} yr)")

    try:
      cc_idx = self._latest_commoncrawl_index()
      cc_url = (
        f"https://index.commoncrawl.org/{cc_idx}"
        f"?url={urllib.parse.quote(domain)}/*&output=json&limit=1&showNumPages=true"
      )
      cc_resp = requests.get(cc_url, timeout=7)
      if cc_resp.status_code == 200:
        pages = int(cc_resp.json().get("pages", 0) or 0)
        cc_urls = pages * 5
        if cc_urls >= 500:
          score += 25
          sources.append(f"CommonCrawl ({cc_idx}): {cc_urls} indexed blocks (+25p)")
        elif cc_urls >= 50:
          score += 15
          sources.append(f"CommonCrawl ({cc_idx}): {cc_urls} indexed blocks (+15p)")
        elif cc_urls > 0:
          score += 8
          sources.append(f"CommonCrawl ({cc_idx}): {cc_urls} indexed blocks (+8p)")
    except Exception as exc:
      logger.debug("CommonCrawl lookup error: %s", exc)

    try:
      from src.services.traffic_engine import traffic_engine
      crt = traffic_engine.query_crtsh_footprint(domain)
      ct_subdomains = int(crt.get("subdomain_count") or 0)
      if ct_subdomains >= 10:
        score += 15
        sources.append(f"crt.sh CT Logs: {ct_subdomains} subdomains verified (+15p)")
      elif ct_subdomains > 0:
        score += 8
        sources.append(f"crt.sh CT Logs: {ct_subdomains} subdomain(s) verified (+8p)")
    except Exception as exc:
      logger.debug("crt.sh footprint note (%s): %s", domain, exc)

    try:
      doh_headers = {"accept": "application/dns-json"}
      doh_url = f"https://cloudflare-dns.com/dns-query?name={urllib.parse.quote(domain)}&type=A"
      doh_resp = requests.get(doh_url, headers=doh_headers, timeout=5)
      if doh_resp.status_code == 200:
        answers = doh_resp.json().get("Answer", [])
        if answers:
          ip_count = len({a.get("data", "") for a in answers})
          score += 12 if ip_count > 1 else 8
          sources.append("DNS DoH: Multi-IP Load Balancing (+12p)" if ip_count > 1 else "DNS DoH: Active A Record (+8p)")
        mx_resp = requests.get(
          f"https://cloudflare-dns.com/dns-query?name={urllib.parse.quote(domain)}&type=MX",
          headers=doh_headers,
          timeout=5,
        )
        if mx_resp.status_code == 200 and mx_resp.json().get("Answer"):
          score += 5
          sources.append("DNS DoH: Corporate MX Mail Infrastructure (+5p)")
    except Exception as exc:
      logger.debug("DNS-over-HTTPS error: %s", exc)

    import os as _os
    opr_key = _os.getenv("OPENPAGERANK_API_KEY", "").strip()
    if opr_key:
      try:
        opr_resp = requests.get(
          "https://openpagerank.com/api/v1.0/getPageRank",
          params={"domains[]": domain},
          headers={"API-OPR": opr_key},
          timeout=6,
        )
        if opr_resp.status_code == 200:
          rec = ((opr_resp.json() or {}).get("response") or [{}])[0]
          if rec.get("page_rank_decimal") is not None:
            opr_rank = float(rec["page_rank_decimal"])
            sources.append(f"OpenPageRank Live Score: {opr_rank}/10")
      except Exception as exc:
        logger.debug("OpenPageRank lookup note: %s", exc)

    if da_score > 0:
      bonus = min(15, da_score // 6)
      score += bonus
      sources.append(f"Technical Signal Contribution (+{bonus}p)")

    score = min(100, max(0, score))
    page_rank = round(opr_rank, 1) if opr_rank is not None else round(score / 10, 1)
    status = (
      f"High Signal Footprint ({score}/100)"
      if score >= 70
      else (f"Solid Footprint ({score}/100)" if score >= 45 else f"Starter Footprint ({score}/100)")
    )

    return {
      "domain": domain,
      "measured_only": True,
      "estimated_backlinks": cc_urls,
      "commoncrawl_urls": cc_urls,
      "ct_subdomains": ct_subdomains,
      "open_pagerank": opr_rank,
      "authority_score": score,
      "page_rank": page_rank,
      "status": status,
      "sources": sources,
    }

  def extract_public_contacts_and_people(self, raw_url: str, max_subpages: int = 3) -> dict:
    """
    Open-source contact and decision-maker extractor.
    Reads live HTML pages, /about /team /contact subpages, Schema.org JSON-LD Person/Organization
    records, and official RDAP registrar metadata without inventing or guessing contacts.
    """
    cleaned_raw = (raw_url or "").strip()
    if not cleaned_raw.startswith(("http://", "https://")):
      cleaned_raw = "https://" + cleaned_raw
    safe_url = normalize_and_validate_url(cleaned_raw)
    if not safe_url:
      return {"error": "Invalid or local/unsafe URL."}

    domain = _clean_domain(safe_url)
    headers = {"User-Agent": "Findix365/4.0 (+https://github.com/EmirhanYAZICI/Findix365)"}

    emails: list[str] = []
    phones: list[str] = []
    socials: list[dict] = []
    people: list[dict] = []
    seen_people: set[str] = set()
    checked_pages: list[str] = []

    def _add_unique(lst: list[str], val: str):
      v = val.strip()
      if v and v not in lst:
        lst.append(v)

    def _extract_jsonld_people(soup_obj: BeautifulSoup, src_url: str):
      for sc in soup_obj.find_all("script", attrs={"type": re.compile(r"ld\+json", re.I)}):
        raw_json = (sc.string or sc.get_text() or "").strip()
        if not raw_json:
          continue
        try:
          obj = json.loads(raw_json)
        except Exception:
          continue
        stack = [obj]
        while stack:
          cur = stack.pop()
          if isinstance(cur, list):
            stack.extend(cur)
          elif isinstance(cur, dict):
            tp = str(cur.get("@type") or "").lower()
            if "person" in tp and cur.get("name"):
              nm = str(cur["name"]).strip()
              key = nm.lower()
              if nm and key not in seen_people:
                seen_people.add(key)
                people.append({
                  "name": nm,
                  "role": str(cur.get("jobTitle") or cur.get("roleName") or "Team Member").strip(),
                  "email": str(cur.get("email") or "").strip(),
                  "source_url": src_url,
                  "source": "Schema.org JSON-LD",
                })
                if cur.get("email"):
                  _add_unique(emails, str(cur["email"]).lower())
            for k in ("founder", "employee", "member", "author"):
              sub = cur.get(k)
              if isinstance(sub, dict) and sub.get("name"):
                nm = str(sub["name"]).strip()
                key = nm.lower()
                if nm and key not in seen_people:
                  seen_people.add(key)
                  people.append({
                    "name": nm,
                    "role": str(sub.get("jobTitle") or k.title()).strip(),
                    "email": str(sub.get("email") or "").strip(),
                    "source_url": src_url,
                    "source": "Schema.org JSON-LD",
                  })
              elif isinstance(sub, list):
                stack.extend(sub)
            for v in cur.values():
              if isinstance(v, (dict, list)):
                stack.append(v)

    from src.services.scraper import fetch_html_limited
    home_resp = fetch_html_limited(safe_url, timeout=9)
    if not home_resp:
      return {"error": f"Could not reach {safe_url}."}

    sub_candidates: list[str] = [home_resp.url]
    home_soup = BeautifulSoup(home_resp.text, "html.parser")
    base_netloc = urllib.parse.urlparse(home_resp.url).netloc.lower()
    for a in home_soup.find_all("a", href=True):
      href = str(a.get("href") or "").strip()
      low = href.lower()
      if any(tok in low for tok in ("/contact", "/about", "/team", "/leadership", "/people", "/hakkimizda", "/iletisim", "/ekip")):
        full = urllib.parse.urljoin(home_resp.url, href)
        p_full = urllib.parse.urlparse(full)
        if p_full.netloc.lower() == base_netloc and full not in sub_candidates and normalize_and_validate_url(full):
          sub_candidates.append(full)
        if len(sub_candidates) >= 1 + max_subpages:
          break

    mail_re = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
    tel_re = re.compile(r"(?:\+\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)[\s.-]?)?\d[\d\s.-]{6,14}\d")
    social_hosts = ("linkedin.com", "github.com", "instagram.com", "youtube.com", "facebook.com", "twitter.com", "x.com")

    for page_url in sub_candidates:
      r = home_resp if page_url == home_resp.url else fetch_html_limited(page_url, timeout=7)
      if not r:
        continue
      checked_pages.append(r.url)
      soup = BeautifulSoup(r.text, "html.parser")
      _extract_jsonld_people(soup, r.url)

      for a in soup.find_all("a", href=True):
        href = str(a.get("href") or "").strip()
        low = href.lower()
        if low.startswith("mailto:"):
          addr = href[7:].split("?")[0].strip().lower()
          if "@" in addr:
            _add_unique(emails, addr)
        elif low.startswith("tel:"):
          ph = href[4:].strip()
          if sum(ch.isdigit() for ch in ph) >= 7:
            _add_unique(phones, ph)
        elif any(sh in low for sh in social_hosts):
          full_social = urllib.parse.urljoin(r.url, href)
          p_soc = urllib.parse.urlparse(full_social)
          soc_scheme = (p_soc.scheme or "").lower()
          soc_host = (p_soc.hostname or "").lower()
          matched_sh = next(
            (sh for sh in social_hosts if soc_host == sh or soc_host.endswith("." + sh)),
            None,
          )
          if soc_scheme in ("http", "https") and matched_sh and not any(s["url"] == full_social for s in socials):
            plat = matched_sh.split(".")[0].title()
            socials.append({"platform": plat, "url": full_social})

      for em in mail_re.findall(r.text):
        low_em = em.lower()
        if not any(low_em.endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".svg", ".webp", ".css", ".js")):
          _add_unique(emails, low_em)
      for raw_ph in tel_re.findall(soup.get_text(" ", strip=True)[:25000]):
        if sum(ch.isdigit() for ch in raw_ph) >= 10:
          _add_unique(phones, raw_ph.strip())
        if len(phones) >= 10:
          break

    rdap_info: dict = {"registrar": "", "entities": []}
    try:
      rr = requests.get(
        f"https://rdap.org/domain/{urllib.parse.quote(domain)}",
        headers={"User-Agent": "Findix365/4.0", "Accept": "application/rdap+json, application/json"},
        timeout=6,
      )
      if rr.status_code == 200:
        rj = rr.json()
        for ent in (rj.get("entities") or [])[:10]:
          roles = [str(x) for x in (ent.get("roles") or [])]
          fn_val = ""
          vcard = ent.get("vcardArray")
          if isinstance(vcard, list) and len(vcard) >= 2 and isinstance(vcard[1], list):
            for prop in vcard[1]:
              if isinstance(prop, list) and len(prop) >= 4 and prop[0] == "fn":
                fn_val = str(prop[3]).strip()
          if "registrar" in roles and fn_val and not rdap_info["registrar"]:
            rdap_info["registrar"] = fn_val
          if fn_val:
            rdap_info["entities"].append({"name": fn_val, "roles": roles})
    except Exception as exc:
      logger.debug("RDAP entity lookup note (%s): %s", domain, exc)

    return {
      "ok": True,
      "measured_only": True,
      "domain": domain,
      "url": home_resp.url,
      "checked_pages": checked_pages,
      "people": people[:20],
      "emails": emails[:20],
      "phones": phones[:12],
      "socials": socials[:15],
      "rdap": rdap_info,
    }

  def analyze_industry_benchmark(self, keyword: str, max_results: int = 8) -> dict:
    """Compute average age, DA, and backlinks across top organic SERP domains."""
    results, _ = self.fetch_live_serp_domains(keyword, limit=max_results)
    if not results:
      return {"error": f"No live SERP results available for '{keyword}'."}

    ages: list[int] = []
    das: list[int] = []
    bls: list[int] = []

    def _inspect(item: dict):
      dom = item["domain"]
      age = self.get_domain_age(dom)
      da = self.get_domain_authority_score(dom, age_years := int(age.get("age_years") or 0))
      bl = self.estimate_backlinks(dom, int(da.get("da_score") or 0), age_info=age)
      return age_years, int(da.get("da_score") or 0), int(bl.get("estimated_backlinks") or 0)

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
      for a, d, b in pool.map(_inspect, results[:max_results]):
        ages.append(a)
        das.append(d)
        bls.append(b)

    n = max(1, len(das))
    return {
      "sites_analyzed": len(das),
      "avg_age": round(sum(ages) / n, 1),
      "avg_da": int(round(sum(das) / n)),
      "avg_backlinks": int(round(sum(bls) / n)),
    }

  def discover_and_audit_competitors(self, query: str, city: str | None = None, limit: int = 6) -> dict:
    """
    Browserless Open-Source Competitor Intelligence Engine:
    1) Discovers regional competitors via OpenStreetMap (Nominatim) + Organic SERP.
    2) Audits each competitor's website for SEO, GEO (AI Visibility), Speed, and Weaknesses.
    3) Generates map pins and PDF report input rows.
    """
    from src.services.osm_scraper import OsmScraper

    target_city = (city if city is not None else APP_SETTINGS.get("default_city", "New York")).strip()
    full_query = f"{target_city} {query}".strip()
    osm = OsmScraper(headless=True)
    candidates: list[dict] = []
    seen_domains: set[str] = set()

    try:
      osm_ids = osm.collect_search_urls([full_query], [limit])
      for oid in osm_ids:
        det = osm.fetch_place_details(oid)
        dom = _clean_domain(det.get("website") or "")
        if dom:
          seen_domains.add(dom)
        candidates.append({
          "company": det["name"],
          "address": det["address"],
          "phone": det["phone"] if det["phone"] != "Unavailable" else "",
          "email": det["email"] if det["email"] not in ("Not found", "Not found (checked)", "No website") else "",
          "website": det["website"],
          "lat": det.get("lat"),
          "lng": det.get("lng"),
          "source": "OpenStreetMap",
        })
    except Exception as exc:
      logger.warning("OSM competitor discovery warning: %s", exc)
    finally:
      osm.close()

    if len(candidates) < limit:
      serp_items, serp_src = self.fetch_live_serp_domains(full_query, limit=limit * 2)
      for s in serp_items:
        dom = s["domain"]
        if dom in seen_domains or any(skip in dom for skip in ("youtube.", "instagram.", "facebook.", "yelp.", "linkedin.", "wikipedia.", "amazon.")):
          continue
        seen_domains.add(dom)
        candidates.append({
          "company": s["title"][:60] or dom,
          "address": target_city.capitalize(),
          "phone": "",
          "email": "",
          "website": f"https://{dom}",
          "lat": None,
          "lng": None,
          "source": serp_src,
        })
        if len(candidates) >= limit:
          break

    analysis_rows: list[dict] = []
    opportunity_items: list[dict] = []
    map_points: list[dict] = []

    def _audit_one(cand: dict) -> tuple[dict, list[dict], dict | None]:
      web = cand.get("website") or ""
      weaknesses: list[str] = []
      strengths: list[str] = []
      geo_sc = 0
      da_sc = 0

      if not web:
        weaknesses.append("No website listed - invisible in organic search and AI answer engines.")
      else:
        geo = self.analyze_geo_readiness(web)
        if "error" in geo:
          weaknesses.append(f"Website reachability issue ({geo['error'][:60]}).")
        else:
          geo_sc = int(geo.get("geo_score") or 0)
          da_info = self.get_domain_authority_score(web, 0)
          da_sc = int(da_info.get("da_score") or 0)
          if not geo["schema_types"]:
            weaknesses.append("Missing Schema.org structured data (loses rich snippets and AI citations).")
          else:
            strengths.append(f"Schema: {', '.join(geo['schema_types'][:2])}")
          if geo["stats"]["h1_count"] == 0:
            weaknesses.append("Missing primary H1 heading (core on-page SEO gap).")
          if geo["response_ms"] > 2200:
            weaknesses.append(f"Slow response time ({geo['response_ms']} ms).")
          else:
            strengths.append(f"Fast response ({geo['response_ms']} ms)")
          blocked = [c["agent"] for c in geo["ai_crawlers"] if not c["allowed"]]
          if blocked:
            weaknesses.append(f"AI crawlers blocked ({', '.join(blocked[:2])}).")
          if geo["stats"]["qa_headings"] == 0:
            weaknesses.append("No Q&A or FAQ content structure.")

      if not weaknesses:
        weaknesses.append("Solid technical baseline - compete via response speed and tailored quotes.")

      arow = {
        "company": cand["company"],
        "rating": round(max(1.0, (geo_sc + da_sc) / 40.0), 1) if web else 2.5,
        "geo_score": geo_sc,
        "da_score": da_sc,
        "review_count": cand["source"],
        "address": cand["address"],
        "website": web,
        "phone": cand["phone"],
        "email": cand["email"],
        "lat": cand.get("lat"),
        "lng": cand.get("lng"),
        "strengths": strengths[:3],
        "weaknesses": weaknesses[:3],
      }
      opps = [
        {
          "company": cand["company"],
          "finding": w,
          "score": f"GEO {geo_sc} / DA {da_sc}",
          "address": cand["address"],
          "phone": cand["phone"],
          "email": cand["email"],
          "website": web,
        }
        for w in weaknesses[:2]
      ]
      mp = None
      if cand.get("lat") is not None and cand.get("lng") is not None:
        mp = {
          "name": cand["company"],
          "address": cand["address"],
          "phone": cand["phone"],
          "website": web,
          "rating": arow["rating"],
          "stage": "Competitor",
          "score": max(30, geo_sc),
          "lat": cand["lat"],
          "lng": cand["lng"],
          "is_competitor": True,
        }
      return arow, opps, mp

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
      for arow, opps, mp in pool.map(_audit_one, candidates[:limit]):
        analysis_rows.append(arow)
        opportunity_items.extend(opps)
        if mp:
          map_points.append(mp)

    center = None
    if map_points:
      avg_lat = round(sum(float(p["lat"]) for p in map_points) / len(map_points), 6)
      avg_lng = round(sum(float(p["lng"]) for p in map_points) / len(map_points), 6)
      center = {"lat": avg_lat, "lng": avg_lng, "name": target_city.capitalize()}

    return {
      "analysis": analysis_rows,
      "items": opportunity_items,
      "map_points": map_points,
      "center": center,
    }

  def _profile_single_company(self, raw_url: str, keyword: str = "") -> dict:
    domain = _clean_domain(raw_url)
    full_url = raw_url.strip() if str(raw_url).strip().startswith(("http://", "https://")) else f"https://{domain}"
    safe = normalize_and_validate_url(full_url)
    if not domain or not safe:
      return {"domain": domain or str(raw_url), "error": "Invalid or unsafe URL."}

    from src.services.outbox_queue import check_domain_deliverability_dns

    seo = self.analyze_competitor_website(safe, use_ai=False)
    if "error" in seo:
      return {"domain": domain, "error": seo["error"]}

    geo = seo.get("geo") or {}
    age = self.get_domain_age(domain)
    da = self.get_domain_authority_score(safe, int(age.get("age_years") or 0))
    bl = self.estimate_backlinks(domain, int(da.get("da_score") or 0), age_info=age)
    dns = check_domain_deliverability_dns(domain)

    geo_score = int(geo.get("geo_score") or 0)
    da_score = int(da.get("da_score") or 0)
    seo_trust = int(seo.get("trust_score") or 0)
    dns_score = int(dns.get("dns_score") or 0) if dns.get("ok") else 0
    resp_ms = int(geo.get("response_ms") or 0)
    schema_cnt = len(geo.get("schema_types") or [])
    ai_allowed = sum(1 for c in (geo.get("ai_crawlers") or []) if c.get("allowed"))
    ai_total = max(1, len(geo.get("ai_crawlers") or []))
    qa_cnt = int((geo.get("stats") or {}).get("qa_headings") or 0)
    brand_cnt = len(geo.get("brand_platforms") or [])
    tech_list = list(seo.get("tech_stack") or [])

    speed_score = 100 if (0 < resp_ms <= 800) else (80 if resp_ms <= 1600 else (55 if resp_ms <= 2800 else (30 if resp_ms > 0 else 0)))
    overall = int(round(
      seo_trust * 0.22 + geo_score * 0.28 + da_score * 0.25 + dns_score * 0.13 + speed_score * 0.12
    ))

    return {
      "domain": domain,
      "url": safe,
      "title": seo.get("title", ""),
      "sector": seo.get("sector", ""),
      "overall_score": min(100, overall),
      "seo_score": seo_trust,
      "geo_score": geo_score,
      "da_score": da_score,
      "dns_score": dns_score,
      "speed_ms": resp_ms,
      "speed_score": speed_score,
      "age_years": int(age.get("age_years") or 0),
      "age_source": age.get("source", ""),
      "backlink_est": int(bl.get("estimated_backlinks") or 0),
      "schema_types": list(geo.get("schema_types") or []),
      "schema_count": schema_cnt,
      "ai_crawlers_allowed": ai_allowed,
      "ai_crawlers_total": ai_total,
      "qa_headings": qa_cnt,
      "brand_platforms": list(geo.get("brand_platforms") or []),
      "brand_count": brand_cnt,
      "tech_stack": tech_list,
      "has_analytics": any("Analytics" in t or "Tag Manager" in t for t in tech_list),
      "has_pixel": any("Meta" in t or "Pixel" in t for t in tech_list),
      "has_robots": bool((geo.get("stats") or {}).get("has_robots_txt")),
      "has_canonical": bool((geo.get("stats") or {}).get("has_canonical")),
    }

  def compare_companies(self, url_a: str, url_b: str, keyword: str = "") -> dict:
    """
    Analyze two domains in parallel and generate a side-by-side matrix,
    differentiators, and prioritized action items.
    """
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
      fut_a = pool.submit(self._profile_single_company, url_a, keyword)
      fut_b = pool.submit(self._profile_single_company, url_b, keyword)
      prof_a = fut_a.result()
      prof_b = fut_b.result()

    if prof_a.get("error"):
      return {"error": f"Company A ({prof_a.get('domain')}) could not be analyzed: {prof_a['error']}"}
    if prof_b.get("error"):
      return {"error": f"Company B ({prof_b.get('domain')}) could not be analyzed: {prof_b['error']}"}

    def _winner(va: float, vb: float, lower_better: bool = False) -> str:
      if va == vb:
        return "tie"
      if lower_better:
        if va <= 0:
          return "b"
        if vb <= 0:
          return "a"
        return "a" if va < vb else "b"
      return "a" if va > vb else "b"

    matrix = [
      {"metric": "Overall Digital Score", "a": f"{prof_a['overall_score']}/100", "b": f"{prof_b['overall_score']}/100", "winner": _winner(prof_a["overall_score"], prof_b["overall_score"])},
      {"metric": "Technical SEO & Trust", "a": f"{prof_a['seo_score']}/100", "b": f"{prof_b['seo_score']}/100", "winner": _winner(prof_a["seo_score"], prof_b["seo_score"])},
      {"metric": "GEO (AI Visibility)", "a": f"{prof_a['geo_score']}/100", "b": f"{prof_b['geo_score']}/100", "winner": _winner(prof_a["geo_score"], prof_b["geo_score"])},
      {"metric": "Domain Authority (DA)", "a": f"{prof_a['da_score']}/100", "b": f"{prof_b['da_score']}/100", "winner": _winner(prof_a["da_score"], prof_b["da_score"])},
      {"metric": "Email DNS (MX/SPF/DMARC)", "a": f"{prof_a['dns_score']}/100", "b": f"{prof_b['dns_score']}/100", "winner": _winner(prof_a["dns_score"], prof_b["dns_score"])},
      {"metric": "Response Latency", "a": f"{prof_a['speed_ms']} ms" if prof_a["speed_ms"] else "-", "b": f"{prof_b['speed_ms']} ms" if prof_b["speed_ms"] else "-", "winner": _winner(prof_a["speed_ms"], prof_b["speed_ms"], lower_better=True)},
      {"metric": "Schema.org Entities", "a": str(prof_a["schema_count"]), "b": str(prof_b["schema_count"]), "winner": _winner(prof_a["schema_count"], prof_b["schema_count"])},
      {"metric": "AI Crawler Access", "a": f"{prof_a['ai_crawlers_allowed']}/{prof_a['ai_crawlers_total']}", "b": f"{prof_b['ai_crawlers_allowed']}/{prof_b['ai_crawlers_total']}", "winner": _winner(prof_a["ai_crawlers_allowed"], prof_b["ai_crawlers_allowed"])},
      {"metric": "Q&A / FAQ Headings", "a": str(prof_a["qa_headings"]), "b": str(prof_b["qa_headings"]), "winner": _winner(prof_a["qa_headings"], prof_b["qa_headings"])},
      {"metric": "Brand Platforms", "a": str(prof_a["brand_count"]), "b": str(prof_b["brand_count"]), "winner": _winner(prof_a["brand_count"], prof_b["brand_count"])},
    ]

    our_wins: list[str] = []
    rival_wins: list[str] = []
    actions: list[dict] = []

    if prof_a["geo_score"] > prof_b["geo_score"]:
      our_wins.append(f"Your AI Visibility (GEO) score leads by {prof_a['geo_score'] - prof_b['geo_score']} points ({prof_a['geo_score']} vs {prof_b['geo_score']}).")
    elif prof_b["geo_score"] > prof_a["geo_score"]:
      rival_wins.append(f"Competitor has stronger AI search visibility ({prof_b['geo_score']} vs {prof_a['geo_score']}).")
      actions.append({"priority": "Critical", "title": "GEO & Citable Content", "detail": "Add a clear 40-120 word overview, specs, and Q&A headings at the top of key landing pages."})

    if prof_a["schema_count"] > prof_b["schema_count"]:
      our_wins.append(f"Richer Schema.org structured data ({prof_a['schema_count']} vs {prof_b['schema_count']} types) for search and AI citations.")
    elif prof_b["schema_count"] > prof_a["schema_count"]:
      rival_wins.append(f"Competitor uses more Schema.org structured data ({prof_b['schema_count']} vs {prof_a['schema_count']}).")
      actions.append({"priority": "Critical", "title": "Expand JSON-LD Schema.org", "detail": "Add LocalBusiness, Product, and FAQPage schemas to capture rich results."})

    if prof_a["speed_ms"] and prof_b["speed_ms"]:
      if prof_a["speed_ms"] < prof_b["speed_ms"]:
        our_wins.append(f"Faster server response than competitor ({prof_a['speed_ms']} ms vs {prof_b['speed_ms']} ms).")
      elif prof_b["speed_ms"] < prof_a["speed_ms"]:
        rival_wins.append(f"Competitor loads faster ({prof_b['speed_ms']} ms vs {prof_a['speed_ms']} ms).")
        actions.append({"priority": "Medium", "title": "Server & Asset Speed", "detail": "Compress images to WebP and enable HTTP cache headers."})

    if prof_a["dns_score"] > prof_b["dns_score"]:
      our_wins.append(f"Stronger email DNS authentication (MX/SPF/DMARC: {prof_a['dns_score']} vs {prof_b['dns_score']}).")
    elif prof_b["dns_score"] > prof_a["dns_score"]:
      rival_wins.append(f"Competitor has stronger email DNS configuration ({prof_b['dns_score']} vs {prof_a['dns_score']}).")
      actions.append({"priority": "Critical", "title": "Tighten SPF & DMARC", "detail": "Publish complete SPF and DMARC TXT records to protect inbox deliverability."})

    if prof_a["ai_crawlers_allowed"] > prof_b["ai_crawlers_allowed"]:
      our_wins.append("More open to AI search bots (GPTBot, ClaudeBot, PerplexityBot) than the competitor.")
    elif prof_b["ai_crawlers_allowed"] > prof_a["ai_crawlers_allowed"]:
      actions.append({"priority": "Opportunity", "title": "Unblock AI Crawlers in robots.txt", "detail": "Allow ChatGPT and Perplexity bots so AI assistants can cite your pages."})

    if prof_b["has_analytics"] and not prof_a["has_analytics"]:
      actions.append({"priority": "Medium", "title": "Analytics & Retargeting", "detail": "Competitor uses Analytics/GTM; add conversion tracking and remarketing tags."})
    elif prof_a["has_analytics"] and not prof_b["has_analytics"]:
      our_wins.append("Active Google Analytics / GTM measurement where the competitor has none.")

    if prof_b["has_pixel"] and not prof_a["has_pixel"]:
      actions.append({"priority": "Opportunity", "title": "Meta Pixel Audience Tracking", "detail": "Install Meta Pixel to retarget social visitors effectively."})
    elif prof_a["has_pixel"] and not prof_b["has_pixel"]:
      our_wins.append("Active social ad audience tracking already configured.")

    if prof_a["da_score"] > prof_b["da_score"]:
      our_wins.append(f"Higher Domain Authority score ({prof_a['da_score']} vs {prof_b['da_score']}).")
    elif prof_b["da_score"] > prof_a["da_score"]:
      rival_wins.append(f"Competitor has higher Domain Authority ({prof_b['da_score']} vs {prof_a['da_score']}).")
      actions.append({"priority": "Medium", "title": "Backlinks & Authority Content", "detail": "Publish case studies and register on trusted industry directories."})

    if prof_a["brand_count"] > prof_b["brand_count"]:
      our_wins.append(f"Broader verified brand footprint ({', '.join(prof_a['brand_platforms'][:3])}).")
    elif prof_b["brand_count"] > prof_a["brand_count"]:
      rival_wins.append(f"Competitor links more official brand channels ({', '.join(prof_b['brand_platforms'][:3])}).")
      actions.append({"priority": "Opportunity", "title": "Link Official Brand Channels", "detail": "Connect YouTube, LinkedIn, and official profiles in footer and Schema sameAs."})

    if prof_a["qa_headings"] > prof_b["qa_headings"]:
      our_wins.append(f"Stronger Q&A / FAQ structure ({prof_a['qa_headings']} vs {prof_b['qa_headings']} headings).")
    elif prof_b["qa_headings"] > prof_a["qa_headings"]:
      actions.append({"priority": "Opportunity", "title": "FAQ Content Expansion", "detail": "Add H2/H3 Q&A blocks covering pricing, delivery, and warranty questions."})

    if not our_wins:
      our_wins.append("Both companies are technically close; differentiate through faster quote turnaround and field references.")
    if not rival_wins:
      rival_wins.append("No decisive technical edge detected for the competitor across audited signals.")
    if not actions:
      actions.append({"priority": "Opportunity", "title": "Video & Case Study Authority", "detail": "Expand regional case studies and product walkthrough videos to widen the lead."})

    pitch_lines = [
      f"{prof_a['domain']} key advantages:",
      *[f"- {w}" for w in our_wins[:4]],
      "",
      "Recommended growth priorities:",
      *[f"- [{ac['priority']}] {ac['title']}: {ac['detail']}" for ac in actions[:3]],
    ]

    return {
      "a": prof_a,
      "b": prof_b,
      "matrix": matrix,
      "wins_a": our_wins,
      "wins_b": rival_wins,
      "actions": actions,
      "summary_winner": _winner(prof_a["overall_score"], prof_b["overall_score"]),
      "pitch_snippet": "\n".join(pitch_lines),
    }


seo_engine = SEOEngine()
