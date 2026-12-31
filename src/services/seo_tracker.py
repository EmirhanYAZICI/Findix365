"""Connected Own-Website Open-Source SEO Monitoring & Historical Audit Tracker for Findix365.

Combines SSRF-safe single-pass technical inspection with zero-key open-source intelligence:
- On-page SEO (title, meta description, canonical, H1, img alt coverage, viewport, lang, noindex guard)
- AI Search / GEO readiness (robots.txt AI crawlers, llms.txt, Schema.org JSON-LD entities)
- Security headers & TLS certificate expiry days (stdlib ssl)
- Recursive sitemap.xml URL discovery (robots.txt Sitemap: + <sitemapindex> sampling)
- Cloudflare DNS-over-HTTPS (A, MX, SPF/DMARC TXT) + Tranco Top 1M + crt.sh CT subdomains + IETF RDAP
- SQLite `seo_tracked_sites` + `seo_site_audits` history with score deltas over time
"""

from __future__ import annotations

import concurrent.futures
import datetime
import json
import re
import socket
import ssl
import time
import urllib.parse
from typing import Any

import requests
from bs4 import BeautifulSoup

from src.core.logger import get_logger
from src.services.scraper import normalize_and_validate_url

logger = get_logger("seo_tracker")

_UA = "Mozilla/5.0 (compatible; Findix365-OpenSEO/4.0; +https://github.com/EmirhanYAZICI/Findix365)"


def safe_http_get(
    url: str,
    max_bytes: int = 524288,
    timeout: tuple[float, float] = (4.0, 8.0),
    max_redirects: int = 4,
) -> tuple[bool, int, str, dict[str, str], bytes, int]:
    """SSRF-safe HTTP GET enforcing allow_redirects=False, per-hop validation, and byte cap."""
    t0 = time.perf_counter()
    current = url
    for _ in range(max_redirects + 1):
        clean_url = normalize_and_validate_url(current)
        if not clean_url:
            return False, 0, "Invalid or disallowed local/private URL.", {}, b"", int((time.perf_counter() - t0) * 1000)
        try:
            resp = requests.get(
                clean_url,
                headers={"User-Agent": _UA, "Accept": "text/html,application/xhtml+xml,application/xml,text/plain,*/*"},
                timeout=timeout,
                allow_redirects=False,
                stream=True,
            )
        except Exception as exc:
            return False, 0, str(exc), {}, b"", int((time.perf_counter() - t0) * 1000)

        try:
            if resp.status_code in (301, 302, 303, 307, 308):
                loc = (resp.headers.get("Location") or "").strip()
                resp.close()
                if not loc:
                    break
                current = urllib.parse.urljoin(clean_url, loc)
                continue

            chunks: list[bytes] = []
            read_b = 0
            for chunk in resp.iter_content(chunk_size=16384):
                if not chunk:
                    continue
                chunks.append(chunk)
                read_b += len(chunk)
                if read_b >= max_bytes:
                    break
            hdrs = {k.lower(): v for k, v in resp.headers.items()}
            body = b"".join(chunks)[:max_bytes]
            status = int(resp.status_code)
            resp.close()
            return True, status, clean_url, hdrs, body, int((time.perf_counter() - t0) * 1000)
        finally:
            try:
                resp.close()
            except Exception:
                pass
    return False, 0, "Too many redirects", {}, b"", int((time.perf_counter() - t0) * 1000)


def _check_tls_days_remaining(hostname: str) -> int | None:
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((hostname, 443), timeout=4.0) as sock:
            with ctx.wrap_socket(sock, server_hostname=hostname) as ssock:
                cert = ssock.getpeercert()
        not_after = cert.get("notAfter") if isinstance(cert, dict) else None
        if not not_after:
            return None
        exp_dt = datetime.datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=datetime.timezone.utc)
        delta = exp_dt - datetime.datetime.now(datetime.timezone.utc)
        return max(0, int(delta.days))
    except Exception:
        return None


def _doh_records(domain: str, rtype: str) -> list[str]:
    try:
        r = requests.get(
            "https://cloudflare-dns.com/dns-query",
            params={"name": domain, "type": rtype},
            headers={"Accept": "application/dns-json"},
            timeout=(3.0, 5.0),
        )
        if r.status_code == 200:
            ans = (r.json() or {}).get("Answer") or []
            return [str(a.get("data") or "").strip('"') for a in ans if isinstance(a, dict)]
    except Exception:
        pass
    return []


def _tranco_rank(domain: str) -> int | None:
    try:
        r = requests.get(f"https://tranco-list.eu/api/ranks/domain/{domain}", timeout=(3.0, 5.0))
        if r.status_code == 200:
            ranks = (r.json() or {}).get("ranks") or []
            if ranks and isinstance(ranks[0], dict):
                return int(ranks[0].get("rank"))
    except Exception:
        pass
    return None


def _crtsh_subdomains(domain: str) -> int:
    try:
        r = requests.get(
            "https://crt.sh/",
            params={"q": f"%.{domain}", "output": "json"},
            headers={"User-Agent": _UA},
            timeout=(3.0, 6.0),
        )
        if r.status_code == 200:
            names = set()
            for item in (r.json() or [])[:400]:
                for line in str(item.get("name_value") or "").splitlines():
                    cl = line.strip().lower().lstrip("*.")
                    if cl.endswith(domain):
                        names.add(cl)
            return len(names)
    except Exception:
        pass
    return 0


def _discover_sitemap_count(base_origin: str, robots_txt: str) -> int:
    candidates: list[str] = []
    for line in (robots_txt or "").splitlines():
        if line.lower().startswith("sitemap:"):
            sm = line.split(":", 1)[1].strip()
            if sm:
                candidates.append(sm)
    if not candidates:
        candidates.append(f"{base_origin}/sitemap.xml")

    total_urls = 0
    visited = set()
    queue = candidates[:3]
    while queue and len(visited) < 5:
        sm_url = queue.pop(0)
        if sm_url in visited:
            continue
        visited.add(sm_url)
        ok, st, _, _, raw, _ = safe_http_get(sm_url, max_bytes=350000, timeout=(3.0, 5.0))
        if not ok or st != 200 or not raw:
            continue
        txt = raw.decode("utf-8", errors="ignore")
        if "<sitemapindex" in txt.lower():
            locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", txt, flags=re.I)
            for child in locs[:3]:
                if child not in visited:
                    queue.append(child)
        else:
            total_urls += len(re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", txt, flags=re.I))
    return total_urls


class SeoSiteTracker:
    """SQLite-backed own-website SEO monitoring and open-source intelligence tracker."""

    def __init__(self, db) -> None:
        self.db = db
        self.ensure_schema()

    def ensure_schema(self) -> None:
        with self.db._get_connection() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS seo_tracked_sites (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    domain TEXT UNIQUE NOT NULL,
                    url TEXT NOT NULL,
                    label TEXT DEFAULT '',
                    company TEXT DEFAULT '',
                    target_keywords TEXT DEFAULT '',
                    last_audited_at TEXT DEFAULT '',
                    last_overall_score INTEGER DEFAULT 0,
                    last_seo_score INTEGER DEFAULT 0,
                    last_geo_score INTEGER DEFAULT 0,
                    last_delta INTEGER DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS seo_site_audits (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    site_id INTEGER NOT NULL,
                    overall_score INTEGER DEFAULT 0,
                    seo_score INTEGER DEFAULT 0,
                    geo_score INTEGER DEFAULT 0,
                    security_score INTEGER DEFAULT 0,
                    response_ms INTEGER DEFAULT 0,
                    http_status INTEGER DEFAULT 0,
                    word_count INTEGER DEFAULT 0,
                    schema_count INTEGER DEFAULT 0,
                    sitemap_urls INTEGER DEFAULT 0,
                    tls_days_left INTEGER,
                    tranco_rank INTEGER,
                    ct_subdomains INTEGER DEFAULT 0,
                    issues_count INTEGER DEFAULT 0,
                    delta_overall INTEGER DEFAULT 0,
                    metrics_json TEXT DEFAULT '{}',
                    issues_json TEXT DEFAULT '[]',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(site_id) REFERENCES seo_tracked_sites(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_seo_audits_site ON seo_site_audits(site_id, id DESC);
                """
            )
            conn.commit()

    def list_sites(self) -> list[dict]:
        with self.db._get_connection() as conn:
            rows = conn.execute("SELECT * FROM seo_tracked_sites ORDER BY id DESC").fetchall()
            return [dict(r) for r in rows]

    def add_site(self, url: str, label: str = "", keywords: str = "", company: str = "") -> tuple[bool, str, dict | None]:
        clean_or_err = normalize_and_validate_url(url)
        if not clean_or_err:
            return False, "Invalid or disallowed local/private URL.", None
        parsed = urllib.parse.urlparse(clean_or_err)
        domain = (parsed.hostname or "").lower().lstrip("www.")
        if not domain:
            return False, "Invalid domain.", None
        clean_url = f"{parsed.scheme}://{parsed.netloc}"
        with self.db._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO seo_tracked_sites (domain, url, label, company, target_keywords)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(domain) DO UPDATE SET
                    url=excluded.url,
                    label=CASE WHEN excluded.label != '' THEN excluded.label ELSE seo_tracked_sites.label END,
                    target_keywords=CASE WHEN excluded.target_keywords != '' THEN excluded.target_keywords ELSE seo_tracked_sites.target_keywords END
                """,
                (domain, clean_url, (label or domain).strip(), company, (keywords or "").strip()),
            )
            conn.commit()
            row = dict(conn.execute("SELECT * FROM seo_tracked_sites WHERE domain=?", (domain,)).fetchone())
        return True, f"Connected website {domain}.", row

    def delete_site(self, site_id: int) -> bool:
        with self.db._get_connection() as conn:
            cur = conn.execute("DELETE FROM seo_tracked_sites WHERE id=?", (int(site_id),))
            conn.commit()
            return cur.rowcount > 0

    def get_history(self, site_id: int, limit: int = 20) -> list[dict]:
        with self.db._get_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM seo_site_audits WHERE site_id=? ORDER BY id DESC LIMIT ?",
                (int(site_id), int(limit)),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["metrics"] = json.loads(d.get("metrics_json") or "{}")
            except Exception:
                d["metrics"] = {}
            try:
                d["issues"] = json.loads(d.get("issues_json") or "[]")
            except Exception:
                d["issues"] = []
            out.append(d)
        return out

    def run_audit(self, site_id: int | None = None, url: str = "", company: str = "") -> tuple[bool, str, dict | None]:
        site = None
        if site_id:
            with self.db._get_connection() as conn:
                r = conn.execute("SELECT * FROM seo_tracked_sites WHERE id=?", (int(site_id),)).fetchone()
                if r:
                    site = dict(r)
        if not site and url:
            ok, msg, site = self.add_site(url, company=company)
            if not ok or not site:
                return False, msg, None
        if not site:
            return False, "Tracked website not found.", None

        target_url = site["url"]
        parsed = urllib.parse.urlparse(target_url)
        host = (parsed.hostname or "").lower()
        apex = host.lstrip("www.")
        origin = f"{parsed.scheme}://{parsed.netloc}"

        ok, status, final_url, hdrs, body, resp_ms = safe_http_get(target_url)
        if not ok:
            return False, f"Could not reach {target_url}: {final_url}", None

        html_txt = body.decode("utf-8", errors="ignore")
        soup = BeautifulSoup(html_txt, "html.parser")

        # 1. On-page Technical SEO
        title_txt = soup.title.get_text(" ", strip=True) if soup.title else ""
        meta_desc = ""
        meta_robots = ""
        has_viewport = False
        has_og = False
        for m in soup.find_all("meta"):
            nm = str(m.get("name") or "").strip().lower()
            pr = str(m.get("property") or "").strip().lower()
            ct = str(m.get("content") or "").strip()
            if nm == "description" and not meta_desc:
                meta_desc = ct
            elif nm == "robots":
                meta_robots = ct.lower()
            elif nm == "viewport" and ct:
                has_viewport = True
            if pr.startswith("og:") and ct:
                has_og = True

        has_canonical = any(
            "canonical" in [str(x).lower() for x in (lnk.get("rel") if isinstance(lnk.get("rel"), list) else [lnk.get("rel")])]
            and str(lnk.get("href") or "").strip()
            for lnk in soup.find_all("link")
        )
        html_tag = soup.find("html")
        html_lang = str(html_tag.get("lang") or "").strip() if html_tag else ""
        h1s = [h.get_text(" ", strip=True) for h in soup.find_all("h1") if h.get_text(" ", strip=True)]
        imgs = soup.find_all("img")
        missing_alt = sum(1 for im in imgs if not str(im.get("alt") or "").strip())
        schemas = soup.find_all("script", attrs={"type": re.compile(r"ld\+json", re.I)})

        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        words = re.findall(r"\w+", soup.get_text(" ", strip=True), flags=re.UNICODE)
        word_count = len(words)

        # 2. Parallel open-source checks (robots.txt, llms.txt, TLS, DNS, Tranco, crt.sh)
        def _get_robots():
            ok_r, st_r, _, _, b_r, _ = safe_http_get(f"{origin}/robots.txt", max_bytes=65536, timeout=(3.0, 5.0))
            return b_r.decode("utf-8", errors="ignore") if (ok_r and st_r == 200) else ""

        def _get_llms():
            ok_l, st_l, _, _, b_l, _ = safe_http_get(f"{origin}/llms.txt", max_bytes=65536, timeout=(3.0, 5.0))
            return ok_l and st_l == 200 and len(b_l) > 20

        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            f_rob = pool.submit(_get_robots)
            f_llm = pool.submit(_get_llms)
            f_tls = pool.submit(_check_tls_days_remaining, host)
            f_mx = pool.submit(_doh_records, apex, "MX")
            f_txt = pool.submit(_doh_records, apex, "TXT")
            f_dmarc = pool.submit(_doh_records, f"_dmarc.{apex}", "TXT")
            f_tranco = pool.submit(_tranco_rank, apex)
            f_crt = pool.submit(_crtsh_subdomains, apex)

            robots_txt = f_rob.result()
            has_llms_txt = f_llm.result()
            tls_days = f_tls.result()
            mx_recs = f_mx.result()
            txt_recs = f_txt.result()
            dmarc_recs = f_dmarc.result()
            tranco = f_tranco.result()
            ct_subs = f_crt.result()

        sitemap_urls = _discover_sitemap_count(origin, robots_txt)
        has_spf = any("v=spf1" in t.lower() for t in txt_recs)
        has_dmarc = any("v=dmarc1" in t.lower() for t in dmarc_recs)
        blocks_ai = bool(re.search(r"user-agent:\s*(gptbot|claudebot|google-extended|perplexitybot)[\s\S]{0,80}?disallow:\s*/\s*$", robots_txt, flags=re.I | re.M))

        # 3. Scoring & Actionable Issues
        issues: list[dict[str, str]] = []
        seo_pts = 0
        if 20 <= len(title_txt) <= 65:
            seo_pts += 18
        elif title_txt:
            seo_pts += 10
            issues.append({"severity": "medium", "tr": f"Sayfa başlığı uzunluğu ({len(title_txt)} kr) 30-60 karakter aralığında olmalı.", "en": f"Title length ({len(title_txt)} chars) should be 30-60 characters."})
        else:
            issues.append({"severity": "high", "tr": "Sayfada <title> etiketi eksik.", "en": "Missing <title> tag."})

        if 60 <= len(meta_desc) <= 165:
            seo_pts += 16
        elif meta_desc:
            seo_pts += 9
            issues.append({"severity": "low", "tr": f"Meta açıklama uzunluğu ({len(meta_desc)} kr) 70-160 karakter olmalı.", "en": f"Meta description ({len(meta_desc)} chars) should be 70-160 characters."})
        else:
            issues.append({"severity": "high", "tr": "Meta description etiketi eksik.", "en": "Missing meta description."})

        if len(h1s) == 1:
            seo_pts += 14
        elif len(h1s) > 1:
            seo_pts += 8
            issues.append({"severity": "low", "tr": f"Birden fazla H1 başlığı ({len(h1s)}) bulundu; tek ana H1 önerilir.", "en": f"Multiple H1 headings ({len(h1s)}) found; prefer a single primary H1."})
        else:
            issues.append({"severity": "high", "tr": "Ana H1 başlığı bulunamadı.", "en": "Missing primary H1 heading."})

        if "noindex" in meta_robots:
            issues.append({"severity": "high", "tr": "Meta robots 'noindex' içeriyor — arama motorları sayfayı dizine eklemez!", "en": "Meta robots contains 'noindex' — search engines cannot index this page!"})
        else:
            seo_pts += 10

        if has_canonical:
            seo_pts += 10
        else:
            issues.append({"severity": "medium", "tr": "Canonical URL etiketi eksik.", "en": "Missing rel='canonical' link tag."})

        if has_viewport:
            seo_pts += 8
        if html_lang:
            seo_pts += 6
        else:
            issues.append({"severity": "low", "tr": "<html lang='...'> dil bildirimi eksik.", "en": "Missing <html lang='...'> attribute."})

        if not imgs or missing_alt == 0:
            seo_pts += 8
        elif missing_alt > 0:
            seo_pts += 4
            issues.append({"severity": "low", "tr": f"{missing_alt}/{len(imgs)} görselde alt metni eksik.", "en": f"{missing_alt}/{len(imgs)} images missing alt text."})

        if sitemap_urls > 0:
            seo_pts += 10
        else:
            issues.append({"severity": "medium", "tr": "sitemap.xml bulunamadı veya boş.", "en": "sitemap.xml missing or empty."})

        # GEO / AI Readiness score
        geo_pts = 0
        if len(schemas) > 0:
            geo_pts += 35
        else:
            issues.append({"severity": "medium", "tr": "Schema.org JSON-LD yapısal verisi bulunamadı (AI arama görünürlüğü için önerilir).", "en": "No Schema.org JSON-LD structured data detected."})
        if robots_txt and not blocks_ai:
            geo_pts += 25
        if has_llms_txt:
            geo_pts += 20
        if has_og:
            geo_pts += 10
        if word_count >= 250:
            geo_pts += 10

        # Security, TLS & Domain Health score
        sec_pts = 0
        if final_url.startswith("https://"):
            sec_pts += 25
        if tls_days is not None and tls_days > 14:
            sec_pts += 20
        elif tls_days is not None:
            issues.append({"severity": "high", "tr": f"SSL sertifikasının bitmesine {tls_days} gün kaldı.", "en": f"TLS certificate expires in {tls_days} days."})
        if hdrs.get("strict-transport-security"):
            sec_pts += 15
        if hdrs.get("x-content-type-options") or hdrs.get("content-security-policy"):
            sec_pts += 15
        if mx_recs:
            sec_pts += 10
        if has_spf and has_dmarc:
            sec_pts += 15
        elif mx_recs:
            issues.append({"severity": "low", "tr": "Alan adında SPF veya DMARC DNS kaydı eksik.", "en": "Domain is missing SPF or DMARC DNS TXT records."})

        seo_score = min(100, seo_pts)
        geo_score = min(100, geo_pts)
        sec_score = min(100, sec_pts)
        overall = int(round(seo_score * 0.50 + geo_score * 0.25 + sec_score * 0.25))

        prev_rows = self.get_history(site["id"], limit=1)
        prev_overall = int(prev_rows[0]["overall_score"]) if prev_rows else overall
        delta = overall - prev_overall

        metrics = {
            "final_url": final_url,
            "title": title_txt[:120],
            "title_len": len(title_txt),
            "meta_desc_len": len(meta_desc),
            "h1_count": len(h1s),
            "images_total": len(imgs),
            "images_missing_alt": missing_alt,
            "has_canonical": has_canonical,
            "has_viewport": has_viewport,
            "has_og": has_og,
            "html_lang": html_lang,
            "has_robots_txt": bool(robots_txt),
            "has_llms_txt": has_llms_txt,
            "has_spf": has_spf,
            "has_dmarc": has_dmarc,
            "mx_count": len(mx_recs),
            "content_encoding": hdrs.get("content-encoding", "none"),
            "open_source_tools": ["On-Page HTML Parser", "Schema.org JSON-LD", "robots.txt & Recursive Sitemap", "llms.txt GEO Probe", "TLS X.509 Inspector", "Cloudflare DoH (MX/SPF/DMARC)", "Tranco Top 1M", "crt.sh CT Logs"],
        }

        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.db._get_connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO seo_site_audits (
                    site_id, overall_score, seo_score, geo_score, security_score,
                    response_ms, http_status, word_count, schema_count, sitemap_urls,
                    tls_days_left, tranco_rank, ct_subdomains, issues_count, delta_overall,
                    metrics_json, issues_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    site["id"], overall, seo_score, geo_score, sec_score,
                    resp_ms, status, word_count, len(schemas), sitemap_urls,
                    tls_days, tranco, ct_subs, len(issues), delta,
                    json.dumps(metrics, ensure_ascii=False),
                    json.dumps(issues, ensure_ascii=False),
                ),
            )
            conn.execute(
                """
                UPDATE seo_tracked_sites
                SET last_audited_at=?, last_overall_score=?, last_seo_score=?, last_geo_score=?, last_delta=?
                WHERE id=?
                """,
                (now_str, overall, seo_score, geo_score, delta, site["id"]),
            )
            conn.commit()
            audit_id = int(cur.lastrowid)

        latest = next((a for a in self.get_history(site["id"], limit=5) if a["id"] == audit_id), None)
        return True, f"Audit complete for {site['domain']} ({overall}/100).", {
            "site": next((s for s in self.list_sites() if s["id"] == site["id"]), site),
            "audit": latest,
            "history": self.get_history(site["id"], limit=12),
        }
