<p align="center">
  <img src="assets/brand/findix365-logo-light.png" alt="Findix365 Logo" width="520" />
</p>

<h1 align="center">Findix365</h1>

<p align="center">
  <strong>Findix365 — Plan it, track it, grow. One simple place to run the show.</strong>
</p>

<p align="center">
  A free and open-source CRM &amp; ERP platform built to help small businesses organize their work, manage customers, and grow.
</p>

<p align="center">
  <a href="https://github.com/EmirhanYAZICI/Findix365/actions"><img src="https://github.com/EmirhanYAZICI/Findix365/actions/workflows/ci.yml/badge.svg" alt="CI Status" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-0e4a9e.svg" alt="MIT License" /></a>
  <img src="https://img.shields.io/badge/Database-SQLite%20WAL%20%2B%20FTS5-0891b2.svg" alt="SQLite WAL and FTS5" />
  <img src="https://img.shields.io/badge/Languages-TR%20%7C%20EN-059669.svg" alt="Bilingual Turkish and English" />
  <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20Local--First-0f172a.svg" alt="Local-First Desktop" />
</p>

<p align="center">
  <a href="https://github.com/EmirhanYAZICI/Findix365/releases/latest/download/Findix365.exe">
    <img src="https://img.shields.io/badge/Download%20Windows%20EXE-Latest%20Release-0166f7?style=for-the-badge&amp;logo=windows" alt="Download Latest Findix365.exe" />
  </a>
  &nbsp;
  <a href="https://github.com/EmirhanYAZICI/Findix365/releases/latest">
    <img src="https://img.shields.io/badge/Release%20Notes%20%26%20SHA--256-GitHub%20Releases-020d32?style=for-the-badge" alt="Latest Release Notes" />
  </a>
</p>

---

## Quick Start — Windows EXE (No Python Required)

1. **Download:** Grab **[`Findix365.exe`](https://github.com/EmirhanYAZICI/Findix365/releases/latest/download/Findix365.exe)** (and optional [`SHA256SUMS.txt`](https://github.com/EmirhanYAZICI/Findix365/releases/latest/download/SHA256SUMS.txt)) from the [Latest Release](https://github.com/EmirhanYAZICI/Findix365/releases/latest).
2. **Place in its own folder:** Put `Findix365.exe` inside a dedicated folder (for example, `C:\Findix365\` or `Desktop\Findix365\`). On first launch, it creates its local SQLite database and settings right next to the EXE.
3. **Run & Verify:** Double-click `Findix365.exe`. If Windows SmartScreen warns about an unsigned open-source binary, choose **More info -> Run anyway**. You can verify file integrity anytime in PowerShell:

```powershell
Get-FileHash .\Findix365.exe -Algorithm SHA256
```

> **Safe Upgrades:** Replacing only `Findix365.exe` with a newer release keeps your `.env`, `profiles.json`, `api_config.json`, `logs/channel_credentials.json`, and `logs/crm_database.db` untouched.

---

## 1. Project Overview

Findix365 is a lightweight, local-first B2B CRM, ERP, inventory sync, territory mapping, outreach, open-source SEO monitoring, and configurable AI operations workstation. All customer records, quotes, invoices, stock ledgers, team chat threads, and audit logs live on your own machine inside a hardened SQLite WAL + FTS5 database (`logs/crm_database.db`), keeping memory usage low (`~50-65 MB` typical idle RSS) without forcing small businesses into monthly cloud SaaS subscriptions.

Canonical brand assets live inside the repository at:
- `assets/brand/findix365-logo.png` (256x256 borderless Velzon indigo square app emblem: bold white `F` + cyan clock accent)
- `assets/brand/findix365-symbol.svg` (scalable master vector symbol)
- `assets/brand/findix365-logo-light.png` & `assets/brand/findix365-logo-dark.png` (light/dark horizontal lockups with indigo `365` + cyan clock emblem)
- `assets/brand/findix365-logo-light.svg` & `assets/brand/findix365-logo-dark.svg` (scalable lockup vectors)
- `assets/brand/findix365-logo-motion.mp4` (Remotion 1080p animated brand reveal sting with synthesized SFX)
- `assets/brand/findix365-v60.ico` & `assets/brand/findix365.ico` (9-frame pixel-snapped PNG-in-ICO with dedicated small-size cuts for `16-40px` taskbar clarity)

<p align="center">
  <img src="docs/architecture.svg" alt="Findix365 CRM and ERP Workflow" width="900" />
</p>

---

## 2. Purpose

Small and growing businesses frequently juggle spreadsheets for leads, separate apps for quotes and cashbook entries, disconnected marketplace stock counts, and expensive SaaS tools for SEO checks or email outreach. Findix365 unifies those daily workflows into a single local workspace that owners and small teams can install, understand immediately through built-in tooltips and step-by-step Quick Guides, and own completely.

---

## 3. Benefits for Small Businesses

- **Zero Mandatory Cloud Fees:** Runs locally on Windows or any Python 3.12+ workstation; free tier supports up to 5 active operator accounts on one workspace (optional signed Pro seat license key unlocks 5+ seats).
- **Private & Local-First Data Ownership:** No third-party vendor locks your customer list, financials, or API credentials. Hot backups (`database.db`), JSON snapshots, CSV, XLSX, and vCard (`.vcf`) exports are always one click away.
- **Fast Startup & Low Memory Footprint:** Built with lazy-loaded heavy dependencies (Selenium, Pandas), bounded static/logo caches with ETag/304 responses, and one-click RAM/SQLite WAL optimization.
- **Accessible for Non-Technical Teams:** Every screen includes a toggleable **Quick Guide (`?`)** and hover/focus/tap button tooltips in both Turkish and English, plus a skippable interactive onboarding tour.
- **Honest Status & Security:** Integrations clearly distinguish ready connectors, webhook bridges, and closed enterprise APIs. Unimplemented features are never presented as working.

---

## 4. CRM Features

- **Kanban Board & Sortable List View:** Seven pipeline stages (`New`, `Interested`, `In Discussion`, `Proposal Sent`, `Follow-Up`, `Won`, `Lost`) with drag-and-drop updates, estimated deal values, quick deal creation, and stage/group filters.
- **Full-Text Search (SQLite FTS5):** Instant indexed search across business names, emails, phones, websites, addresses, tags, and notes via `/api/leads/search`.
- **Lead Scoring & Activity Timeline:** Deterministic score tiers (`Hot`, `Warm`, `Cold`), editable account drawers, tags, WhatsApp links, and chronological timeline logs.
- **Bulk Actions & Multi-Format Exports:** Bulk stage moves, bulk email queue enrollment, bulk deletion, and formula-injection-safe exports (`XLSX`, `CSV`, `Ads CSV`, `vCard .vcf`, `JSON`, hot `SQLite .db`).
- **Multi-Company / Multi-Store Profiles:** Manage separate branches, brands, tax IDs (`VKN`/`MERSIS`/`IBAN`), logos (auto-compressed `<= 384x384`), and SMTP/IMAP mailboxes under one application.
- **Internal Team Chat & WhatsApp Dispatch:** Channel-based workspace chat (`#general`, auto-grouped company/department channels) with `/task` assignment parsing, SQLite persistence, and one-click WhatsApp employee/group message dispatch.
- **Local Multi-User RBAC & Seat Management:** PBKDF2-HMAC-SHA256 password hashing, optional workspace login lock, admin/member roles, admin password reset, brute-force rate limiting, and signup policy (`open` or `admin_only`).

---

## 5. ERP Features

- **Commercial Quotes & Proforma PDF:** Sequential quotes (`FX-YYYY-NNNN`), multi-currency (`TRY`, `USD`, `EUR`), Inventory SKU insertion, live discount % and VAT % calculation, Unicode DejaVuSans PDF rendering (`reportlab`), and automatic CRM promotion to `Won` when marked `Approved`. *Note: Generated PDFs are commercial quotes/proformas, not statutory tax e-invoices.*
- **Modular 6-Pillar Enterprise ERP Suite:**
  1. **Accounts & Vendors:** Customer/supplier cards with tax IDs, IBAN, and payment terms.
  2. **Procurement (PO):** Purchase orders with atomic **Receive** action (`BEGIN IMMEDIATE`) that increments linked Inventory SKU stock and logs a supplier expense.
  3. **Invoices:** Manual invoice ledger or one-click conversion from quotes (unique partial index prevents duplicate active conversions); marking **Paid** atomically records cashbook income.
  4. **Finance & Cashbook:** Income/expense ledger with category, payment channel, running net cash KPIs, and CSV export.
  5. **HR & Basic Payroll:** Employee directory, leave day tracking, and payroll expense posting to the cashbook.
  6. **Production & Work Orders:** Planned manufacturing orders whose completion atomically adds finished-good SKU quantity into stock.
- **Customizable Inventory & Multi-Channel Sync:** User-defined SKU attributes, immutable stock movement audit ledger, safety buffers, Logo Yazilim (Tiger/GO) XML/CSV/REST bridge, inbound checkout webhook (`POST /api/webhooks/channel-order`), and marketplace connectors for Trendyol, Hepsiburada, N11, Shopier, and WooCommerce (with dry-run preview payloads).

---

## 6. Scraper & Data Collection Features

- **Keyless B2B Discovery (Global & Local):** Discover businesses by ordered niche queries and target quotas across Turkey, Europe, UK, US, and UAE using **OSM Overpass Pro** (parallel 6-worker keyless queries), **OpenStreetMap Nominatim**, or optional **Google Maps (Selenium)**.
- **3D OpenFreeMap Territory Routing:** Visualize CRM leads and regional competitors on MapLibre/OpenFreeMap vector styles (`Liberty`, `Positron`, `Dark`, `Bright`, `Fiord`) with clustering, heatmaps, nearest-neighbor route calculation, and missing-address geocoding.
- **Validated CSV / JSON Import & Deduplication Preview:** Dry-run parser (`/api/leads/import-preview`) flags malformed emails, missing business names, and duplicate names/emails before atomically committing clean records (`/api/leads/import-commit`).
- **Regional Competitor Audit & PDF Brief:** Discovers local competitors, runs SEO/GEO audits, places pins on the 3D map, and exports a downloadable PDF report.
- **Compliance & Guardrails:** Respects site terms and public access boundaries. Findix365 never implements CAPTCHA solving, login bypassing, or unauthorized access. All outbound URL probes enforce SSRF protection (`allow_redirects=False`, per-hop DNS/IP validation, and byte caps).

---

## 7. AI Assistant & Open-Source SEO Tracker

### Configurable Operational AI Assistant
- **Multi-Provider API Panel + 100% Local Ollama:** Supports **Ollama (`127.0.0.1:11434`, zero data leaves your PC)**, **OpenRouter** (`:free` and paid models), **OpenAI**, **Anthropic Claude**, **Google Gemini**, **DeepSeek**, and custom OpenAI-compatible endpoints.
- **Local Privacy Mode (`local_only_privacy_mode`):** One-click toggle that strictly blocks all external cloud AI calls so workspace CRM/ERP data stays on your machine (routing only to the Local Data Engine or local Ollama).
- **Safe Whitelisted UI Commands:** Control the interface directly from chat with `/tema koyu`, `/tema acik`, `/dil en`, `/dil tr`, `/menu daralt`, `/git harita`, `/git entegrasyon` (zero `eval`, zero raw JS/SQL execution).
- **Zero-Key Local Data Engine:** Works out of the box without an external API key by answering operational questions (today's tasks, tomorrow's plan, overdue items, hot follow-ups, pipeline value, low-stock SKUs, ERP net cash) directly from live authorized SQLite tables.
- **Usage Limits & Telemetry:** Configurable max output tokens, daily/monthly request caps, monthly token cap, and optional USD budget cap enforced prior to execution (`HTTP 429`), with live telemetry logged in `ai_usage_logs`.
- **10 Sector Presets & Editable System Prompt:** Presets for General SMB, Retail, E-Commerce, Consulting, Construction, Real Estate, Field Service/Support, Healthcare, Manufacturing, and Education — plus editable role, working rules, forbidden actions, language preference, and one-click reset to default.
- **Knowledge Base (Document Retrieval / RAG) & Governance:** Granular checkboxes control which CRM/ERP modules the assistant can read. Uploaded SOP/policy documents are matched at query time via keyword retrieval (**RAG — explicitly not model training or fine-tuning**).
- **Controlled Service-Layer Actions:** Supports `/task` and `/lead` proposals (`create_task`, `create_lead`, `update_lead_stage`) through a confirmation gate (`pending` -> Approve/Cancel) with an immutable `ai_action_logs` audit trail. Raw SQL execution is strictly disallowed.

### Connected Own-Website Open-Source SEO Tracker
- Connect your own websites inside **SEO & GEO Lab** to run 8 zero-key open-source checks in parallel:
  1. On-page HTML parser (title/meta length, H1, canonical, viewport, `lang`, `noindex`, image `alt`)
  2. Schema.org JSON-LD structured data detection
  3. `robots.txt` AI crawler rules & recursive `sitemap.xml` URL discovery
  4. `llms.txt` GEO readiness probe
  5. TLS/SSL X.509 certificate expiry days (`stdlib ssl`)
  6. Cloudflare DNS-over-HTTPS (`MX`, `SPF`, `DMARC` TXT checks)
  7. Tranco Top 1M research ranking lookup
  8. `crt.sh` Certificate Transparency subdomain footprint
- Stores historical snapshots in `seo_site_audits` and highlights score deltas over time.

### Google Search Console Analytics & SEO Keyword Planner
- **Google Search Console (`SEO & GEO Lab -> Google Search Console`):** Pull live Search Analytics (`Clicks`, `Impressions`, `CTR`, `Position`) via permanent **Google Cloud Service Account JSON** (stdlib RS256 JWT assertion), permanent **OAuth 2.0 Refresh Token** (`client_id` + `client_secret` + `refresh_token`), direct **OAuth 2.0 Bearer Token** (`webmasters.readonly`), or official Search Console CSV exports (English or Turkish headers) directly into SQLite (`gsc_snapshots`). Renders KPI cards, dual-axis SVG Clicks/Impressions area charts, filterable `Queries / Pages / Countries / Devices` tables, and CSV export.
- **Keyword & Trend Planner (`SEO & GEO Lab -> Anahtar Kelime Planlayıcı`):** Expands seed terms via real Google Autocomplete suggestions (`TR/EN/DE/FR/GB/AE`), fetches 12-month relative trend curves and rising queries via `pytrends` (graceful fallback on `429` rate limits), classifies search intent (`Transactional`, `Commercial`, `Informational`), suggests content angles, saves plans in SQLite (`keyword_plans`), and exports CSV. *No synthetic search volumes are fabricated.*

---

## 8. Turkish & English Language Support

- Centralized `src/web/static/i18n.js` with verified **1-to-1 key parity** between `tr` and `en` dictionaries (enforced automatically by `tests/test_findix365_v4.py`).
- Instant **TR | EN** toggle in the top header with no restart required; preference persists in `localStorage` and SQLite `app_settings`.
- Covers navigation, subtabs, KPIs, Kanban/list CRM, dialogs (`New Lead`, `Auth`, `Reset Password`, `API Modal`, `Pro Plan`), tooltips, step-by-step Quick Guides, guided tour, AI Assistant, SEO Tracker, Inventory, Team Chat, ERP Suite, Quotes, and Settings. User-entered business names and notes are never auto-translated.

---

## 9. Local-First Database Architecture & Comparison

Findix365 ships on **SQLite 3 in WAL mode with FTS5 full-text search** (`PRAGMA user_version = 365`, `schema_migrations`, bounded connection pool, `BEGIN IMMEDIATE` write guards, atomic verified hot backups, and rolling local snapshots):

| Criteria | SQLite WAL + FTS5 (Chosen) | Embedded PostgreSQL | DuckDB |
| --- | --- | --- | --- |
| Deployment footprint | Single file, zero daemon, ~50-65 MB app RAM | Requires server binary + initdb (~150-300+ MB) | Single file, geared for OLAP scans |
| Concurrent local reads/writes | Excellent for 1-15 office users (WAL + `BEGIN IMMEDIATE`) | Highest write concurrency (multi-server) | Weak for frequent row-level OLTP updates |
| Windows EXE portability | Zero-config single `.exe` + atomic `.db` copy | Complex packaging & upgrade migrations | Good, but poor fit for CRM CRUD/locks |
| Full-text lead search | Built-in `FTS5` virtual table + sync triggers | Built-in `tsvector` | Extension-based |
| Backup safety | `sqlite3.backup()` + `PRAGMA quick_check` + atomic swap | `pg_dump` | File copy |

---

## 10. Technology Stack

- **Backend & Local HTTP Workstation:** Python 3.12+ standard `http.server` with gzip compression, ETag/304 caching, CSRF origin protection, SSRF-safe HTTP client, and threaded background workers.
- **Database:** SQLite 3 (WAL + FTS5 + `schema_migrations` + verified rolling snapshots).
- **Frontend SPA:** Vanilla HTML5, CSS3 design tokens (`Inter` + `Outfit` + `Plus Jakarta Sans`), **Glass Blue & Cyan Gradient** dark theme (`#0B1220` / `#101C35` / `#121F39` / `#182B49` / `#3478F6` / `#426CFF` / `#37C9F5` / `#2A4165`, `#233FCB -> #17283A -> #52C8F0` ambient gradient canvas) with matching soft **Ice-Blue** light theme, sharp geometric cards (`2px` border-radius) paired with luminous thin-border buttons (`8px` border-radius, subtle cyan-blue hover glow), real SQLite-backed Analytics Dashboard (2x2 KPIs, region dot map, horizontal stage bars, 12-month dual vertical bars, day-by-month activity heatmap, drag-and-drop calendar & visual arrow flow planner), Bitrix24-style F11-responsive collapsible sidebar (`236px–276px <-> 64px` icon rail with unclipped inline header toggle & `Alt+S`), bottom-underline workspace subtabs, borderless company switcher, 20 official offline PNG integration logos (`/api/integration-logo/<id>.png`) with CSP-safe SVG fallback and SQLite enable/disable switches, and sanitized Shadow DOM live Desktop/Mobile HTML email preview with live Cloudflare DoH `MX / SPF / DMARC` verification.
- **Reporting & Media:** ReportLab (`DejaVuSans` Unicode PDF), OpenPyXL (XLSX), Pillow (auto-compressed brand logos).
- **Discovery & Maps:** MapLibre GL / OpenFreeMap vector tiles, OpenStreetMap Overpass & Nominatim, optional Selenium ChromeDriver.
- **Packaging & CI:** PyInstaller (`Findix365.spec`), GitHub Actions CI (`ci.yml`, `release-please.yml`).

---

## 11. Screenshots

All screenshots are captured from a clean, anonymized demo workspace (`Acme Systems Group`) in the unified **Glass Blue Dark** & **Soft Ice-Blue Light** `v6.4.5` design system.

| Analytics Dashboard (Midnight Indigo Dark) | Analytics Dashboard (Ice-Cobalt Light) |
| :---: | :---: |
| ![Analytics Dashboard Dark](docs/screenshots/dashboard-dark.png) | ![Analytics Dashboard Light](docs/screenshots/dashboard-light.png) |

| Borderless Tool Hub (`v6.4.3`) | CRM Kanban Pipeline & Multi-Export |
| :---: | :---: |
| ![Tool Hub Dark](docs/screenshots/tool-hub-dark.png) | ![CRM Kanban Pipeline](docs/screenshots/crm-pipeline-dark.png) |

| 20 Official PNG Integrations Catalog | Google Search Console (Service Account & Charts) |
| :---: | :---: |
| ![Integrations Catalog](docs/screenshots/integrations-dark.png) | ![Google Search Console](docs/screenshots/seo-gsc-dark.png) |

| 3-Step Mail Studio & Live SPF / DMARC Check | Visual Calendar & Dependency Flow Planner |
| :---: | :---: |
| ![Mail Studio](docs/screenshots/mail-studio-dark.png) | ![Visual Calendar Flow Planner](docs/screenshots/calendar-flow-dark.png) |

---

## 12. Installation (From Source)

```bash
git clone https://github.com/EmirhanYAZICI/Findix365.git
cd Findix365

python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
python main.py
```

---

## 13. Development & Testing

```bash
# Syntax checks
python -m compileall -q main.py src tests
node --check src/web/static/i18n.js
node --check src/web/static/app.js

# Full unit & integration test suite (80 tests)
python -m unittest discover -s tests -v

# Headless server mode (without opening a browser window)
python main.py --no-browser

# Legacy Tkinter desktop mode
python main.py --desktop
```

---

## 14. Windows Executable (EXE) Build & Usage

Build a standalone portable Windows executable using `Findix365.spec`:

```powershell
pyinstaller --clean -y Findix365.spec
```

Runtime data (`logs/`, `exports/`, `logos/`, `.env`, `ai_assistant_config.json`, `channel_credentials.json`) is stored alongside `Findix365.exe` so upgrading the binary never deletes your business data. Pre-built release artifacts include `SHA256SUMS.txt` verification hashes.

---

## 15. Configuration & API Settings

Copy `.env.example` to `.env` or configure directly inside the app:
- **Mail Presets (SMTP/IMAP):** Zoho Mail (`.com`, `.eu`, `.in`), Gmail (App Password), Office 365/Outlook, Yandex, or custom SMTP/IMAP.
- **AI Assistant Vault:** API keys entered in **AI Assistant -> API & Quotas** are stored locally in `ai_assistant_config.json` (gitignored) and returned masked (`configured (...1234)`).
- **Marketplace & ERP Keys:** Stored locally in `logs/channel_credentials.json` (gitignored); webhook tokens are masked after initial creation.
- **Optional Pro Seat License:** Set `FINDIX365_LICENSE_SECRET` in `.env` when issuing HMAC-signed `FINDIX365-PRO-<SEATS>-<SIG>` seat licenses.

---

## 16. Security & Privacy

- All sensitive files (`.env`, `.env.*`, `profiles.json`, `api_config.json`, `ai_assistant_config.json`, `channel_credentials.json`, `logs/`, `exports/`, `logos/`, `*.db`) are excluded via `.gitignore`.
- **SSRF Protection:** Outbound web probes, SEO audits, and webhooks enforce `http`/`https` schemes, block loopback/private/metadata IP ranges (including DNS rebinding checks), validate every redirect hop (`allow_redirects=False`), and cap response byte size.
- **CSRF & XSS Protections:** Mutating POST endpoints enforce same-origin checks and `application/json`; user content is escaped in UI rendering; uploaded SVGs are served with strict sandbox CSP headers.
- **Safe Exports:** CSV and Excel exports sanitize spreadsheet formula-injection prefixes (`=`, `+`, `-`, `@`).

---

## 17. Contributing

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md) before opening a pull request. Use Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`), keep PRs focused on a branch, and ensure `python -m unittest discover -s tests -v` and `node --check` pass before submitting.

---

## 18. Open-Source Ecosystem & Attribution

Findix365 is proudly built on open-source software and open public datasets. See the complete package, version, license, and upstream list in **[ACKNOWLEDGEMENTS.md](ACKNOWLEDGEMENTS.md)**.

Key upstream projects we rely on and encourage contributing back to:

- [OpenFreeMap](https://github.com/hyperknot/openfreemap) (`openfreemap.org`) — keyless 3D vector map tiles
- [MapLibre GL JS](https://github.com/maplibre/maplibre-gl-js) — interactive WebGL 3D vector map renderer
- [OpenStreetMap & Overpass API](https://www.openstreetmap.org/) — global open business discovery (`© OpenStreetMap contributors`)
- [Nominatim](https://github.com/osm-search/Nominatim) — open geocoding & coordinate resolution
- [Natural Earth / world.geo.json](https://github.com/johan/world.geo.json) — public-domain 110m landmass coordinates powering our offline dotted world map
- [Common Crawl](https://commoncrawl.org/), [Wayback Machine CDX](https://web.archive.org/), [crt.sh](https://crt.sh/), [Tranco List](https://tranco-list.eu/), [RDAP](https://rdap.org/), and [Cloudflare DNS-over-HTTPS](https://developers.cloudflare.com/1.1.1.1/encryption/dns-over-https/)
- Core Python stack: `requests`, `beautifulsoup4`, `openpyxl`, `pandas`, `numpy`, `pillow`, `reportlab`, `selenium`, `pytrends`, `python-dotenv`, `certifi`, and `pyinstaller` (full versions & licenses in [ACKNOWLEDGEMENTS.md](ACKNOWLEDGEMENTS.md)).

## 19. License

Findix365 is released under the [MIT License](LICENSE). Third-party open-source packages remain governed by their respective upstream licenses (see [ACKNOWLEDGEMENTS.md](ACKNOWLEDGEMENTS.md)).
