# Findix24

Local-first ERP and CRM workstation built for small businesses that want to manage customer acquisition, pipeline stages, outreach campaigns, territory mapping, and digital audits privately on their own computer (`127.0.0.1`).

Findix24 stores every lead, timeline note, follow-up task, and campaign log locally in SQLite (WAL mode) with zero external SaaS lock-in, reading all company identities, SMTP/IMAP accounts, and optional AI keys exclusively from your local `.env` file.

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
- **Lead Discovery & Contact Enrichment**: Discovers regional businesses via keyless OpenStreetMap Overpass/Nominatim queries or Selenium Google Maps automation, scoring every prospect (`Hot` / `Warm` / `Cold`) and crawling public websites for contact emails while blocking private/SSRF ranges.
- **Pipeline CRM, Tasks & Multi-Format Exports**: Organizes leads across seven stages (`New`, `Interested`, `In Discussion`, `Proposal Sent`, `Follow-Up`, `Won`, `Lost`) in Kanban and sortable List views with deal values, tags, timeline logging, follow-up tasks, WhatsApp click-to-chat links, hot SQLite `.db` online backups, JSON snapshots, vCard 3.0 `.vcf` contacts, Google Ads CSV, and formula-safe Excel/CSV workbooks.
- **Internal Team Chat, Auto-Grouping & WhatsApp Bridge**: Auto-creates structured channels (`#general`, `#wa-dispatch`, per-company workspaces, and department groups) from local operator and profile rosters, runs on-demand channel write/read health checks, and converts `/task` commands or composer dispatches into synced SQLite tasks plus one-click employee (`wa.me`) and WhatsApp Group (`chat.whatsapp.com`) announcements.
- **Customizable Inventory, Connected Websites, Logo ERP & Trendyol Sync**: Supports user-defined custom product attributes (`attributes_json`), linked multi-channel stock rules (`shared`, safety `buffer`, `dedicated`), atomic channel stock deduction with an immutable `stock_movements` audit ledger, Logo Tiger 3 / GO 3 (`LG_XXX_ITEMS` / Objects REST `api/v1.0/items`) XML/JSON/CSV mapping, Trendyol Seller API `price-and-inventory` batch pushes (with 15-minute duplicate skip protection), and token-authenticated inbound website checkout webhooks (`/api/webhooks/channel-order`).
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
│   ├── database/               # SQLite WAL engine, CRM pipeline, tasks, outbox tables
│   ├── services/               # Scrapers, SMTP/IMAP, OpenFreeMap bridge, SEO/GEO, PDF
│   ├── web/                    # Threaded 127.0.0.1 REST server and SPA assets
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
