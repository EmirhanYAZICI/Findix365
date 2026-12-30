# Security Policy

## Local-First Architecture

Findix24 is designed as a single-user local workstation:

- The built-in HTTP server binds strictly to loopback (`127.0.0.1`) unless explicitly overridden in `.env`.
- Cross-origin `POST` requests are rejected with HTTP `403`.
- Sensitive configuration (`.env`, `profiles.json`, `api_config.json`) and SQLite databases (`logs/*.db`) are ignored by Git and never returned in plaintext over the local API.
- SMTP and IMAP connections enforce TLS certificate verification (`ssl.create_default_context()`).
- Outbound scraping requests validate target URLs against SSRF (private, loopback, link-local, and non-HTTP schemes are blocked).
- Excel and CSV exports neutralize spreadsheet formula injection.

## Reporting a Vulnerability

If you discover a security vulnerability, please do not open a public issue with exploit details or credentials. Report it privately to the repository maintainer via GitHub Security Advisories on `EmirhanYAZICI/findix24`.
