# Findix24

Local-first ERP and CRM workstation built for small businesses that want to manage customer acquisition, pipeline stages, commercial quote PDFs, inventory sync, outreach campaigns, territory mapping, and digital audits privately on their own computer (`127.0.0.1`).

Findix24 stores every lead, quote, timeline note, follow-up task, and campaign log locally in SQLite (WAL mode) with zero external SaaS lock-in, reading optional defaults from `.env` while managing company profiles, logos, mail presets, and API keys locally inside the 6-tab Settings hub.

> **Prebuilt Windows Release:** Download the latest standalone `Findix24.exe` with verified SHA-256 checksums from [GitHub Releases](https://github.com/EmirhanYAZICI/findix24/releases/latest).

---

## Workstation Previews

### Executive Workspace & Pipeline Overview
![Findix24 Workspace Dashboard](docs/screenshots/dashboard.png)

### Drag-and-Drop CRM Pipeline & Lead Drawer
![Findix24 CRM Pipeline](docs/screenshots/crm-pipeline.png)

### B2B Mail Studio & Live HTML Preview
![Findix24 Mail Studio](docs/screenshots/mail-studio.png)

### Commercial Quotes & Proforma PDF
![Findix24 Commercial Quotes](docs/screenshots/quotes.png)

### Modular Enterprise ERP Suite (Accounts, POs, Invoices, Cashbook, HR & Production)
![Findix24 Modular Enterprise ERP Suite](docs/screenshots/erp-suite.png)

### Internal Team Chat & Single-Source WhatsApp Dispatch
![Findix24 Team Chat](docs/screenshots/team-chat.png)

### Customizable Multi-Channel Inventory, Logo ERP & Trendyol Sync
![Findix24 Inventory & Channel Sync](docs/screenshots/inventory.png)

### Integrations Hub & Per-Connector API Dialogs
![Findix24 Integrations Hub](docs/screenshots/integrations.png)

### Brand Logo Studio & Multi-Store Company Settings
![Findix24 Brand Logo Studio](docs/screenshots/settings-logo.png)

### Performance, Memory & SQLite Optimizer
![Findix24 Performance and Memory Optimizer](docs/screenshots/settings-performance.png)

### Open-Source Domain & People Intelligence
![Findix24 Open-Source Domain Intelligence](docs/screenshots/domain-intel.png)

### Unified Tool Hub
![Findix24 Tool Hub](docs/screenshots/tool-hub.png)

---

## Core Capabilities

- **Local-First Architecture (`127.0.0.1`) & Operator Auth**: Launches automatically as a Chromium desktop app window backed by a threaded Python HTTP server and local SQLite WAL persistence (`logs/crm_database.db`), plus an optional fallback Tkinter desktop mode (`--desktop`). Supports optional PBKDF2-HMAC-SHA256 operator accounts with `HttpOnly` sessions and workspace login locking (`AUTH_REQUIRED`).
- **Modular Enterprise ERP Suite (`ERP Suite` / `src/services/erp_module.py`)**: Clean, extensible SQLite core covering all classic enterprise ERP pillars: **Accounts & Vendors** (`CR-YYYY-NNNN` with tax ID, IBAN, payment terms), **Procurement / Purchase Orders** (`PO-YYYY-NNNN` where goods receipt atomically increments Inventory stock and logs supplier expense), **Sales Invoices** (`INV-YYYY-NNNN` with 1-click Quote conversion and payment to cashbook; local ERP tracking record, not statutory e-invoice submission), **Finance & Cashbook** (income/expense ledger, live Net Cash/AR/AP KPIs, formula-safe CSV export), **HR & Employees** (`EMP-YYYY-NNNN`, leave tracking, 1-click salary expense to cashbook), and **Production / Work Orders** (`WO-YYYY-NNNN` where completion atomically increments finished-good SKU stock).
- **Commercial Quotes & Proforma PDF (`Quotes & Offers`)**: Generates auto-numbered commercial offers (`FX-YYYY-NNNN`) in `TRY`, `USD`, or `EUR` with per-line discounts and VAT, CRM lead auto-fill, inventory SKU picker, automatic `Won` lead promotion upon approval, and ReportLab + `DejaVuSans` Unicode PDF exports with company logo, tax office/ID/MERSIS/IBAN, signature box, and explicit non-tax-invoice proforma disclaimer.
- **Brand Logo Studio & Multi-Store Profiles**: Drag-and-drop logo uploader with dual Light/Dark live previews, quick corporate color swatches, per-store logos (`Headquarters`, `Branch`, `Retail Store`, `Warehouse`, `E-Commerce`), automatic Pillow optimization (`<=384x384`, EXIF stripped, stale file cleanup), and SVG monogram fallback.
- **6-Tab Settings & Low-Memory Performance Optimizer**: Reorganizes configuration into `Company & Logo`, `Mail & Templates`, `Performance & Memory`, `AI Models`, `Team & Security`, and `Database & Backup`. Uses bounded LRU caches (`StaticAssetCache`, `TTLCache`, logo cache with `ETag`/`304`, compact maps JSON), lean SQLite WAL pooling (`pool_max=4`, `cache_size=-1024`, `temp_store=MEMORY`, `mmap_size=16MB`), live process RSS monitoring, one-click Optimize/`VACUUM`, and persistent Low Memory / Compact / No-Animation modes.
- **Multi-User Seats & Admin Security**: Free tier supports up to 5 active operator seats (`HTTP 402 SEAT_LIMIT_REACHED` guard), HMAC-signed Pro licensing, admin role promotion/demotion, password reset modal, user deletion with last-active-admin protection, registration policy (`open` or `admin_only`), and brute-force login rate limiting (`HTTP 429`).
- **Lead Discovery & Contact Enrichment**: Discovers regional and global businesses via keyless OpenStreetMap Overpass/Nominatim queries (with 6-worker SSRF-safe website enrichment and worldwide jump) or Selenium Google Maps automation, scoring every prospect (`Hot` / `Warm` / `Cold`).
- **Pipeline CRM, Tasks & Multi-Format Exports**: Organizes leads across seven stages (`New`, `Interested`, `In Discussion`, `Proposal Sent`, `Follow-Up`, `Won`, `Lost`) in Kanban and sortable List views with deal values, tags, timeline logging, follow-up tasks, WhatsApp click-to-chat links, hot SQLite `.db` online backups, JSON snapshots, vCard 3.0 `.vcf` contacts, Google Ads CSV, and formula-safe Excel/CSV workbooks.
- **Internal Team Chat, Auto-Grouping & WhatsApp Bridge**: Auto-creates structured channels (`#general`, `#wa-dispatch`, per-company workspaces, and department groups) from local operator and profile rosters, runs on-demand channel write/read health checks, and converts `/task` commands or composer dispatches into synced SQLite tasks plus one-click employee (`wa.me`) and WhatsApp Group (`chat.whatsapp.com`) announcements.
- **Customizable Inventory, Connected Websites, Logo ERP & Marketplaces**: Supports user-defined custom product attributes (`attributes_json`), linked multi-channel stock rules (`shared`, safety `buffer`, `dedicated`), atomic channel stock deduction with an immutable `stock_movements` audit ledger, Logo Tiger 3 / GO 3 XML/JSON/CSV mapping, Trendyol / Hepsiburada / N11 / Shopier connectors with dedicated API modals, and token-authenticated inbound website checkout webhooks (`/api/webhooks/channel-order`).
- **Open-Source Domain & People Intelligence (Zero Synthetic Metrics)**: Replaces guessed traffic/backlink multipliers with live public standards: IETF RDAP registration records, Certificate Transparency logs (`crt.sh`), Tranco Top 1M research rankings, CommonCrawl CDX index counts, live `/sitemap.xml` URL counts, optional OpenPageRank, and Schema.org JSON-LD `Person`/contact extraction from audited public pages.
- **OpenFreeMap 3D Territory & Route Planner**: Interactive MapLibre GL JS viewer (`Liberty`, `Positron`, `Dark`, `Bright`, `Fiord` vector styles) with background Nominatim geocoding and nearest-neighbor multi-stop field routing.
- **B2B Mail Studio, SMTP Diagnostics & IMAP Tracker**: Spintax-enabled sector templates (`Clean Logo`, `Plain Text`, `Newsletter`), live SMTP SSL/STARTTLS authentication checks, anti-spam scoring, live Cloudflare DNS (`MX`, `SPF`, `DMARC`) checks, human-paced SMTP drip queueing with 7-day cooldown guards, `.eml` manual handoff export, and automated IMAP bounce/reply tracking.
- **Technical SEO, GEO & AI Research Lab**: Evaluates websites for Schema.org JSON-LD entities, `llms.txt`, AI crawler rules, domain archive age (Wayback Machine), CommonCrawl footprint, OpenPageRank backlinks, CMS stack detection, side-by-side company comparison, PDF competitor briefs, and optional OpenRouter AI chat.

---

## Quick Start

### 1. Clone and Install Dependencies

```bash
git clone https://github.com/EmirhanYAZICI/findix24.git
cd findix24
python -m venv .venv
```

Activate the virtual environment and install dependencies:

- **Windows (PowerShell)**:
  ```powershell
  .\.venv\Scripts\Activate.ps1
  pip install -r requirements.txt
  ```
- **macOS / Linux**:
  ```bash
  source .venv/bin/activate
  pip install -r requirements.txt
  ```

### 2. Configure `.env`

Copy the template and populate your own company profile(s), SMTP/IMAP credentials, and optional OpenRouter API keys inside `.env` (which is ignored by Git):

```bash
cp .env.example .env
```

Key environment variables supported in `.env`:

| Group | Variables | Purpose |
| --- | --- | --- |
| Runtime | `APP_HOST`, `APP_PORT`, `LOG_LEVEL`, `DB_NAME`, `AUTH_REQUIRED` | Local server binding (`127.0.0.1`), port, SQLite filename, and optional operator login lock |
| Locale | `DEFAULT_CITY`, `DEFAULT_PHONE_CODE`, `SEARCH_LANG`, `SEARCH_COUNTRY` | Default city, dialing code normalization, and search localization |
| Company 1 / 2 | `COMPANY_1_DISPLAY_NAME`, `COMPANY_1_SMTP_EMAIL`, `COMPANY_1_SMTP_PASSWORD`, `COMPANY_1_SMTP_HOST`, `COMPANY_1_SMTP_PORT`, `COMPANY_1_IMAP_HOST`, `COMPANY_1_PHONE`, `COMPANY_1_WEBSITE`, `COMPANY_1_ADDRESS`, `COMPANY_1_COLOR`, `COMPANY_1_SIGNATURE_TITLE` | Multi-company branding and mail credentials (repeat with `COMPANY_2_*`) |
| AI (Optional) | `OPENROUTER_SEO_KEY`, `OPENROUTER_CONTENT_KEY`, `OPENROUTER_CRM_KEY`, `OPENROUTER_FALLBACK_KEY`, plus corresponding `*_MODEL` variables | Optional OpenRouter analysis and email refinement |

### 3. Run Findix24

```bash
# Default: launch local web workstation window on 127.0.0.1
python main.py

# Headless server without auto-opening a browser window
python main.py --no-browser

# Fallback classic Tkinter desktop interface (--desktop or --tk)
python main.py --desktop
```

---

## Verification & Testing

Run bytecode verification and the automated unit/integration test suite:

```bash
python -m compileall -q main.py src tests
python -m unittest discover -s tests -v
```

---

## Project Layout

```text
findix24/
├── main.py                     # Application entrypoint (Web Workstation or --desktop)
├── .env.example                # Environment variable template (never commit real .env)
├── requirements.txt            # Python runtime dependencies
├── assets/
│   ├── fonts/                  # DejaVu Unicode fonts for PDF reports
│   └── map_viewer/             # MapLibre GL JS + OpenFreeMap 3D HTML viewer
├── docs/screenshots/           # Web workstation preview images
├── src/
│   ├── core/                   # .env config loader, frozen/dev path resolver, logger
│   ├── database/               # SQLite WAL engine, CRM, quotes, tasks, outbox tables
│   ├── services/               # Overpass/Maps scrapers, quote/audit PDFs, SMTP/IMAP, sync
│   ├── web/                    # Threaded 127.0.0.1 REST server, LRU/gzip cache, SPA
│   └── ui/                     # Fallback Tkinter desktop interface and 12 mixins
└── tests/                      # Security, database, mail queue, map, and HTTP tests
```

---

## Security & Open-Source Hygiene

- Never commit `.env`, local SQLite databases (`logs/*.db`), caches, or exported lead sheets.
- SSRF protections validate public HTTP(S) targets before crawling external websites or GEO audits.
- Excel and CSV exports neutralize formula-injection prefixes (`=`, `+`, `-`, `@`).
- See [SECURITY.md](SECURITY.md) for vulnerability reporting and credential hygiene guidelines.

---

## License

Released under the [MIT License](LICENSE). Contributions are welcome via pull request; see [CONTRIBUTING.md](CONTRIBUTING.md).
