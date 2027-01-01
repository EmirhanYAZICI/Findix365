# Findix365 Backend Architecture & Evolution Report

**Status:** Beta / Trial Release (`v6.6.0`)  
**Audience:** Contributors, backend engineers, and small-business self-hosters evaluating or extending Findix365.

This document is an honest technical assessment of Findix365's current local-first architecture, its known bottlenecks under growth, and a staged roadmap for moving the backend forward through open-source contributions.

---

## 1. Current Architecture Summary

Findix365 ships today as a **single-process, zero-daemon Windows desktop workstation** packaged with PyInstaller:

```text
Browser UI (Vanilla JS / CSS / SVG + MapLibre GL JS)
        |  Same-origin HTTP/JSON (127.0.0.1 ephemeral port)
Python ThreadedHTTPServer (src/web/server.py)
  |-- Auth / Session Cookies / Email OTP Allowlist
  |-- CRM / Quotes / ERP / Inventory / Team Chat / Worktime
  |-- Mail Studio / SMTP Drip Queue / IMAP Bounce Poller
  |-- Discovery Engine (Overpass Pro + Nominatim + optional Selenium)
  |-- SEO & Google Search Console (RS256 Service Account / OAuth / CSV)
  |-- Operational AI Assistant (Local SQL Engine / Ollama / OpenRouter)
        |
SQLite 3 (WAL + FTS5 + BEGIN IMMEDIATE + Rolling Hot Backups)
```

### Strengths Today
- **Zero infrastructure cost:** Works out of the box from a single EXE with no Docker, Redis, or PostgreSQL installation.
- **Fast local reads:** SQLite WAL + FTS5 keeps search and dashboard loads snappy on 50–65 MB idle RAM.
- **Strong local safety defaults:** Loopback-only binding, same-origin CSRF checks, SSRF guards on outbound probes/webhooks, CSV/Excel formula-injection neutralization, and strict Google OAuth `token_uri` pinning.
- **Atomic single-node transactions:** Quotes, PO stock receipts, bulk lead grouping, and shift/break time logs stay consistent on disk.

---

## 2. Current Limitations & Bottlenecks

| Area | Current Constraint | Impact at Scale |
| :--- | :--- | :--- |
| **HTTP Layer** | `src/web/server.py` is a large single-file `BaseHTTPRequestHandler` router (~4,500 lines). | Harder to test routes independently, enforce uniform schemas, or generate OpenAPI docs. |
| **Database Concurrency** | SQLite single-writer lock (`WAL` + `BEGIN IMMEDIATE`). | Smooth for 1–8 operators on one machine; concurrent multi-branch writes (15+ users) need a client/server database. |
| **Background Jobs** | Daemon Python threads inside the web process (`_start_scrape_job`, outbox queue, IMAP poller). | Jobs pause when the EXE closes; no durable retry queue or horizontal workers. |
| **Real-Time Updates** | Frontend polls REST endpoints (`1.8s` scrape status, periodic queue/IMAP). | Slight delay and extra loopback traffic compared to Server-Sent Events (SSE) or WebSockets. |
| **Discovery Coverage** | OpenStreetMap tags vary widely by country and niche industry. | Niche local businesses sometimes require supplemental sources or user-provided API keys (e.g., Google Places). |
| **Binary Trust** | Unsigned PyInstaller EXE (`NotSigned`). | Windows SmartScreen displays an unknown-publisher warning until official Code Signing is configured. |

---

## 3. Staged Backend Evolution Plan (Help Wanted)

### Stage 1 — Modular API & Typed Schemas (Near-Term)
- Split `src/web/server.py` route handlers into domain routers (`leads`, `discovery`, `mail`, `erp`, `quotes`, `worktime`, `seo`, `assistant`, `auth`).
- Introduce request/response schema validation (Pydantic or `dataclasses`) and auto-generated OpenAPI documentation.
- Add structured versioned migration scripts instead of inline `ALTER TABLE` guards inside `db_core.py`.

### Stage 2 — Durable Jobs & Real-Time Push (Mid-Term)
- Replace ad-hoc `setInterval` polling with **SSE (`/api/events`)** so live discovery pins, mail queue progress, and employee shift/break transitions push immediately.
- Persist scrape jobs and outbound campaign steps in a durable SQLite job table (resumable after app restart), keeping the portable EXE experience intact.
- Add optional **FastAPI / Uvicorn** server runner alongside the zero-dependency stdlib server for LAN / Docker team deployments.

### Stage 3 — Multi-Branch & Enterprise Readiness (Long-Term)
- Abstract database access behind a repository layer supporting both **SQLite** (portable single-user/small team) and **PostgreSQL** (multi-office teams).
- Support Redis/RQ or Celery workers for high-volume mail, scheduled SEO crawls, and webhook retries.
- Add granular row-level RBAC (branch/department/owner scoping) and immutable audit log exports.
- Integrate **Windows Code Signing** (SignPath.io open-source program or Azure Trusted Signing) and an Inno Setup signed installer wizard.

---

## 4. How Contributors Can Help Right Now

Every item above maps directly to focused, reviewable pull requests:
- Extract one domain router from `src/web/server.py` with matching `unittest` coverage.
- Expand regional OpenStreetMap sector tag mappings in `src/services/overpass_scraper.py`.
- Add integration adapters (official WhatsApp Business Cloud API, two-way IMAP threads, e-Invoice providers, Google Places API optional connector).
- Add CSV/XLSX export for the new **Worktime & Break Admin Monitor** (`work_sessions` / `work_breaks`).
- Help set up reproducible Windows signing and Inno Setup packaging scripts.

See [CONTRIBUTING.md](../CONTRIBUTING.md) and [ACKNOWLEDGEMENTS.md](../ACKNOWLEDGEMENTS.md) to get started.
