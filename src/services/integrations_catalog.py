"""Honest, practical integrations catalog and SSRF-guarded webhook tester."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from src.services.scraper import normalize_and_validate_url


INTEGRATIONS_CATALOG: list[dict] = [
    # Ready / Real Native Integrations
    {
        "id": "zoho_mail",
        "name": "Zoho Mail",
        "category": "mail",
        "tier": "ready",
        "open_model": True,
        "protocol": "SMTP / IMAP (SSL/TLS)",
        "summary_en": "Full real email sending, App Password auth, and read-only IMAP reply/bounce sync (.com, .eu, .in).",
        "summary_tr": "Gerçek e-posta gönderimi, Uygulama Şifresi ve salt-okunur IMAP yanıt/bounce takibi (.com, .eu, .in).",
        "setup_view": "settings",
    },
    {
        "id": "google_gmail",
        "name": "Google / Gmail",
        "category": "mail",
        "tier": "ready",
        "open_model": True,
        "protocol": "SMTP STARTTLS / IMAP",
        "summary_en": "Direct Gmail preset with App Password plus OpenStreetMap/Maps lead discovery tools.",
        "summary_tr": "Uygulama Şifresi ile hazır Gmail bağlantısı ve harita tabanlı müşteri keşfi.",
        "setup_view": "settings",
    },
    {
        "id": "office365",
        "name": "Office 365 / Outlook",
        "category": "mail",
        "tier": "ready",
        "open_model": True,
        "protocol": "SMTP 587 / IMAP 993",
        "summary_en": "Real Microsoft 365 mailbox preset (requires SMTP AUTH enabled by tenant admin).",
        "summary_tr": "Gerçek Microsoft 365 posta kutusu ayarı (yöneticide SMTP AUTH açık olmalıdır).",
        "setup_view": "settings",
    },
    {
        "id": "chatgpt",
        "name": "ChatGPT (OpenAI)",
        "category": "ai",
        "tier": "ready",
        "open_model": False,
        "protocol": "OpenRouter / REST API",
        "summary_en": "Connect GPT models through your OpenRouter API key for SEO, outreach drafts, and site chat.",
        "summary_tr": "OpenRouter API anahtarınızla SEO, e-posta taslağı ve site analizi için GPT modellerini kullanın.",
        "setup_view": "settings",
    },
    {
        "id": "claude",
        "name": "Claude (Anthropic)",
        "category": "ai",
        "tier": "ready",
        "open_model": False,
        "protocol": "OpenRouter / REST API",
        "summary_en": "Select Anthropic Claude models directly in Settings via OpenRouter.",
        "summary_tr": "Ayarlar bölümünden OpenRouter üzerinden Claude modellerini seçip çalıştırın.",
        "setup_view": "settings",
    },
    {
        "id": "gemini",
        "name": "Gemini (Google AI)",
        "category": "ai",
        "tier": "ready",
        "open_model": False,
        "protocol": "OpenRouter / REST API",
        "summary_en": "Available in OpenRouter model selector (supports free-tier Flash variants when offered).",
        "summary_tr": "OpenRouter model seçicisinde aktif (uygun olduğunda ücretsiz Flash seçenekleriyle).",
        "setup_view": "settings",
    },
    {
        "id": "deepseek",
        "name": "DeepSeek",
        "category": "ai",
        "tier": "ready",
        "open_model": True,
        "protocol": "OpenRouter / Open Weights",
        "summary_en": "Open-weight model family usable at low cost via OpenRouter or local compatible endpoints.",
        "summary_tr": "Açık ağırlıklı model ailesi; OpenRouter veya uyumlu yerel uçlarla düşük maliyetle kullanılabilir.",
        "setup_view": "settings",
    },
    {
        "id": "grok",
        "name": "Grok (xAI)",
        "category": "ai",
        "tier": "ready",
        "open_model": False,
        "protocol": "OpenRouter / REST API",
        "summary_en": "Usable directly by choosing an xAI Grok model slug in OpenRouter settings.",
        "summary_tr": "OpenRouter ayarlarında Grok model adını seçerek doğrudan kullanabilirsiniz.",
        "setup_view": "settings",
    },
    {
        "id": "perplexity",
        "name": "Perplexity",
        "category": "ai",
        "tier": "ready",
        "open_model": False,
        "protocol": "OpenRouter Sonar API",
        "summary_en": "Callable via OpenRouter Sonar model IDs for web-grounded research prompts.",
        "summary_tr": "Web destekli araştırma için OpenRouter Sonar modelleriyle kullanılabilir.",
        "setup_view": "settings",
    },
    {
        "id": "logo_erp",
        "name": "Logo Yazılım (Tiger / GO)",
        "category": "erp",
        "tier": "ready",
        "open_model": False,
        "protocol": "XML / CSV / REST Bridge",
        "summary_en": "Built-in Logo XML export, XML/JSON/CSV import, and optional Logo Object REST sync.",
        "summary_tr": "Dahili Logo XML dışa aktarım, XML/JSON/CSV içe aktarım ve opsiyonel Logo REST senkronu.",
        "setup_view": "inventory",
    },
    {
        "id": "trendyol",
        "name": "Trendyol Marketplace",
        "category": "erp",
        "tier": "ready",
        "open_model": False,
        "protocol": "Seller REST API",
        "summary_en": "Sync SKU inventory counts with safety buffers and dry-run verification.",
        "summary_tr": "Güvenlik stoku ve deneme modu (dry-run) ile Trendyol stok senkronizasyonu.",
        "setup_view": "inventory",
    },
    {
        "id": "whatsapp",
        "name": "WhatsApp (Links & Groups)",
        "category": "messaging",
        "tier": "ready",
        "open_model": True,
        "protocol": "wa.me / Group Bridge",
        "summary_en": "Single-source task dispatch to employees and WhatsApp group invite links (no paid BSP needed).",
        "summary_tr": "Ücretli API gerektirmeden tek kaynaktan çalışanlara ve WhatsApp gruplarına görev aktarımı.",
        "setup_view": "team",
    },
    {
        "id": "github",
        "name": "GitHub",
        "category": "collab",
        "tier": "ready",
        "open_model": True,
        "protocol": "REST API / Webhooks",
        "summary_en": "Open REST API for issues, releases, and repository webhooks.",
        "summary_tr": "Açık REST API ve webhook desteği ile sürüm, issue ve depo takibi.",
        "setup_view": "integrations",
    },
    # Bridge / Webhook Feasible
    {
        "id": "slack",
        "name": "Slack",
        "category": "messaging",
        "tier": "bridge",
        "open_model": False,
        "protocol": "Incoming Webhook",
        "summary_en": "Supported directly with the Webhook Test tool below for CRM & team alerts.",
        "summary_tr": "CRM ve ekip uyarıları için aşağıdaki Webhook Test aracıyla doğrudan bağlanabilir.",
        "setup_view": "integrations",
    },
    {
        "id": "teams",
        "name": "Microsoft Teams",
        "category": "messaging",
        "tier": "bridge",
        "open_model": False,
        "protocol": "Incoming Webhook",
        "summary_en": "Connect channel workflow webhook URLs to push CRM lead and task updates.",
        "summary_tr": "Kanal webhook bağlantısı ile CRM ve görev bildirimleri aktarılabilir.",
        "setup_view": "integrations",
    },
    {
        "id": "meta",
        "name": "Meta (Pixel / Ads CSV)",
        "category": "marketing",
        "tier": "bridge",
        "open_model": False,
        "protocol": "Pixel Detection + Audience CSV",
        "summary_en": "Audits Meta Pixel presence on websites and exports hashed-ready Ads audience CSV.",
        "summary_tr": "Sitelerde Meta Pixel tespiti yapar ve reklam hedef kitle CSV çıktısı üretir.",
        "setup_view": "seo",
    },
    {
        "id": "stripe",
        "name": "Stripe",
        "category": "payments",
        "tier": "bridge",
        "open_model": False,
        "protocol": "Webhook / REST API",
        "summary_en": "Can forward payment status events via token-authenticated webhooks.",
        "summary_tr": "Token korumalı webhook ile ödeme durumu olaylarını aktarabilir.",
        "setup_view": "inventory",
    },
    {
        "id": "notion",
        "name": "Notion",
        "category": "collab",
        "tier": "bridge",
        "open_model": False,
        "protocol": "Official REST API",
        "summary_en": "Needs a user-supplied Notion integration token and database ID to sync notes/leads.",
        "summary_tr": "Not ve müşteri senkronu için kullanıcıya ait Notion API token ve veritabanı ID gerekir.",
        "setup_view": "integrations",
    },
    {
        "id": "jira",
        "name": "Jira",
        "category": "collab",
        "tier": "bridge",
        "open_model": False,
        "protocol": "REST API / Webhook",
        "summary_en": "Feasible with Atlassian API token for pushing high-priority tasks as issues.",
        "summary_tr": "Atlassian API token ile öncelikli görevleri issue olarak açmak için uygundur.",
        "setup_view": "integrations",
    },
    {
        "id": "asana",
        "name": "Asana",
        "category": "collab",
        "tier": "bridge",
        "open_model": False,
        "protocol": "REST API / PAT",
        "summary_en": "Optional bridge using a Personal Access Token for task exports.",
        "summary_tr": "Kişisel erişim tokeni (PAT) ile görev aktarımı için ek bağlantı olarak kurulabilir.",
        "setup_view": "integrations",
    },
    {
        "id": "zoom",
        "name": "Zoom",
        "category": "collab",
        "tier": "bridge",
        "open_model": False,
        "protocol": "OAuth S2S App",
        "summary_en": "Requires registering a Zoom Marketplace Server-to-Server OAuth app.",
        "summary_tr": "Zoom Marketplace üzerinden Server-to-Server OAuth uygulaması oluşturmayı gerektirir.",
        "setup_view": "integrations",
    },
    {
        "id": "linkedin",
        "name": "LinkedIn",
        "category": "marketing",
        "tier": "bridge",
        "open_model": False,
        "protocol": "Public URLs & Schema Only",
        "summary_en": "Direct scraping is restricted; Findix 24 safely reads public links and Schema.org data.",
        "summary_tr": "Doğrudan veri kazıma kısıtlıdır; yalnızca açık bağlantı ve Schema.org bilgileri okunur.",
        "setup_view": "domain",
    },
    {
        "id": "copilot",
        "name": "Microsoft Copilot",
        "category": "ai",
        "tier": "enterprise",
        "open_model": False,
        "protocol": "M365 Tenant License",
        "summary_en": "Tied to enterprise Microsoft 365 licenses; no open self-hosted API equivalent.",
        "summary_tr": "Kurumsal Microsoft 365 lisansına bağlıdır; açık kaynaklı doğrudan API erişimi yoktur.",
        "setup_view": "",
    },
    # Closed / Enterprise / Commercial Contract Required
    {
        "id": "amazon",
        "name": "Amazon (SP-API)",
        "category": "erp",
        "tier": "enterprise",
        "open_model": False,
        "protocol": "SP-API Approval",
        "summary_en": "Requires Amazon Seller Central developer approval and AWS IAM signing.",
        "summary_tr": "Amazon Seller Central geliştirici onayı ve AWS IAM yetkilendirmesi gerektirir.",
        "setup_view": "",
    },
    {
        "id": "sap",
        "name": "SAP",
        "category": "erp",
        "tier": "enterprise",
        "open_model": False,
        "protocol": "Enterprise OData / RFC",
        "summary_en": "Enterprise license & private network access required (use CSV/XML import locally).",
        "summary_tr": "Kurumsal lisans ve özel ağ erişimi gerekir (yerelde CSV/XML içe aktarım önerilir).",
        "setup_view": "inventory",
    },
    {
        "id": "oracle",
        "name": "Oracle ERP",
        "category": "erp",
        "tier": "enterprise",
        "open_model": False,
        "protocol": "Enterprise REST / SOAP",
        "summary_en": "Commercial tenant credentials required; CSV/XML snapshot import works out of the box.",
        "summary_tr": "Ticari kurumsal lisans gerektirir; CSV/XML aktarımı doğrudan çalışır.",
        "setup_view": "inventory",
    },
    {
        "id": "salesforce",
        "name": "Salesforce",
        "category": "crm",
        "tier": "enterprise",
        "open_model": False,
        "protocol": "Paid API Edition",
        "summary_en": "Use Findix 24 CSV/vCard export to migrate contacts unless you hold an API-enabled edition.",
        "summary_tr": "API yetkili paket yoksa Findix 24 CSV/vCard dışa aktarımı ile kişi aktarımı yapılır.",
        "setup_view": "crm",
    },
    {
        "id": "figma",
        "name": "Figma",
        "category": "collab",
        "tier": "enterprise",
        "open_model": False,
        "protocol": "Design Token API",
        "summary_en": "Design tool outside core CRM/ERP workflows; low practical value inside Findix 24.",
        "summary_tr": "Tasarım aracıdır; CRM/ERP çekirdek iş akışında doğrudan bağlantı gereksinimi düşüktür.",
        "setup_view": "",
    },
    {
        "id": "okta",
        "name": "Okta (SSO)",
        "category": "security",
        "tier": "enterprise",
        "open_model": False,
        "protocol": "SAML / OIDC Enterprise",
        "summary_en": "Findix 24 uses local PBKDF2-SHA256 SQLite operators for offline reliability instead of cloud SSO.",
        "summary_tr": "Findix 24 çevrimdışı güvenlik için bulut SSO yerine yerel PBKDF2-SHA256 hesaplarını kullanır.",
        "setup_view": "settings",
    },
    {
        "id": "tabby",
        "name": "Tabby",
        "category": "payments",
        "tier": "enterprise",
        "open_model": False,
        "protocol": "Merchant Contract",
        "summary_en": "Regional BNPL provider requiring an approved merchant contract.",
        "summary_tr": "Bölgesel ödeme servisidir; onaylı üye işyeri sözleşmesi gerektirir.",
        "setup_view": "",
    },
    {
        "id": "telr",
        "name": "Telr",
        "category": "payments",
        "tier": "enterprise",
        "open_model": False,
        "protocol": "Merchant Contract",
        "summary_en": "Regional payment gateway requiring an approved merchant account.",
        "summary_tr": "Bölgesel ödeme geçididir; onaylı üye işyeri hesabı gerektirir.",
        "setup_view": "",
    },
    {
        "id": "job_boards",
        "name": "Indeed / Glassdoor / Monster / Bayt / GulfTalent",
        "category": "hr",
        "tier": "enterprise",
        "open_model": False,
        "protocol": "Closed / Partner APIs",
        "summary_en": "Closed HR boards; public APIs are partner-gated and automated scraping violates ToS.",
        "summary_tr": "Kapalı İK portallarıdır; resmi API'ler partner onaylıdır ve otomatik kazıma kurallara aykırıdır.",
        "setup_view": "",
    },
]


def get_integrations_catalog() -> dict:
    ready = sum(1 for i in INTEGRATIONS_CATALOG if i["tier"] == "ready")
    bridge = sum(1 for i in INTEGRATIONS_CATALOG if i["tier"] == "bridge")
    enterprise = sum(1 for i in INTEGRATIONS_CATALOG if i["tier"] == "enterprise")
    return {
        "counts": {"total": len(INTEGRATIONS_CATALOG), "ready": ready, "bridge": bridge, "enterprise": enterprise},
        "items": INTEGRATIONS_CATALOG,
    }


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Block HTTP redirects pointing to loopback, private, link-local, or non-HTTP(S) targets."""

    max_redirections = 3

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        safe_next = normalize_and_validate_url(newurl)
        if not safe_next:
            raise urllib.error.URLError("Unsafe redirect target blocked by SSRF policy.")
        return super().redirect_request(req, fp, code, msg, headers, safe_next)


def send_webhook_test(url: str, message: str = "Findix 24 webhook connectivity check.", timeout: int = 8) -> tuple[bool, str, int]:
    """Send an SSRF-guarded JSON POST payload to a Slack/Teams/generic webhook URL."""
    safe_url = normalize_and_validate_url(url)
    if not safe_url:
        return False, "Webhook URL must be a valid public HTTPS/HTTP endpoint (private/loopback blocked).", 0

    payload = json.dumps(
        {
            "text": str(message or "Findix 24 webhook connectivity check.")[:500],
            "source": "findix24-local",
        },
        ensure_ascii=False,
    ).encode("utf-8")
    req = urllib.request.Request(
        safe_url,
        data=payload,
        method="POST",
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "Findix24/3.2",
        },
    )
    opener = urllib.request.build_opener(_SafeRedirectHandler())
    try:
        with opener.open(req, timeout=timeout) as resp:
            status = int(getattr(resp, "status", 200))
            return (200 <= status < 300), f"Webhook responded with HTTP {status}.", status
    except urllib.error.HTTPError as exc:
        return False, f"Webhook endpoint returned HTTP {exc.code}.", int(exc.code)
    except Exception as exc:
        return False, f"Webhook connection failed: {exc}", 0
