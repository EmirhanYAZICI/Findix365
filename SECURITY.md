# Security Policy

## Local-First Architecture

Findix365 is designed as a privacy-first local CRM and ERP workstation:

- The built-in HTTP server binds strictly to loopback (`127.0.0.1` / `localhost`).
- Cross-origin `POST` requests are rejected with HTTP `403`.
- Sensitive configuration (`.env`, `profiles.json`, `api_config.json`, `ai_assistant_config.json`, `logs/channel_credentials.json`) and SQLite databases (`logs/*.db`) are ignored by Git and masked when returned over the local API.
- AI Assistant actions use structured service-layer permissions with operator confirmation gates and never execute raw SQL.
- SMTP and IMAP connections enforce TLS certificate verification (`ssl.create_default_context()`).
- Outbound HTTP requests validate every hop (`allow_redirects=False`) against SSRF (private, loopback, link-local, metadata, and non-HTTP schemes are blocked).
- Excel and CSV exports neutralize spreadsheet formula injection.

## Reporting a Vulnerability

If you discover a security vulnerability, please do not open a public issue with exploit details or credentials. Report it privately to the repository maintainer via GitHub Security Advisories on `EmirhanYAZICI/Findix365`.
