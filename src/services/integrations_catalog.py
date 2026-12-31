"""Configurable integrations catalog (only usable, real connectors) and SSRF-guarded webhook tester."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from src.services.scraper import normalize_and_validate_url


INTEGRATIONS_CATALOG: list[dict] = [
    # Ready / Real Native Connectors
    {
        "id": "zoho_mail",
        "name": "Zoho Mail",
        "category": "mail",
        "tier": "ready",
        "open_model": True,
        "protocol": "SMTP / IMAP (SSL/TLS)",
        "summary_en": "Real email sending, App Password auth, and read-only IMAP reply/bounce sync (.com, .eu, .in).",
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
        "summary_en": "Ready Gmail preset with App Password plus map-based lead discovery.",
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
        "name": "Trendyol Pazaryeri",
        "category": "erp",
        "tier": "ready",
        "open_model": False,
        "protocol": "Seller REST API",
        "summary_en": "Sync SKU inventory counts with safety buffers and dry-run verification.",
        "summary_tr": "Güvenlik stoku ve deneme modu (dry-run) ile Trendyol stok senkronizasyonu.",
        "setup_view": "inventory",
    },
    {
        "id": "hepsiburada",
        "name": "Hepsiburada",
        "category": "erp",
        "tier": "ready",
        "open_model": False,
        "protocol": "Merchant REST API",
        "summary_en": "Listing inventory & price sync connector (`listing-external.hepsiburada.com`) with dry-run preview.",
        "summary_tr": "Deneme modu (dry-run) ve güvenlik stoku ile Hepsiburada mağaza stok/fiyat senkronizasyonu.",
        "setup_view": "inventory",
    },
    {
        "id": "n11",
        "name": "n11 Pazaryeri",
        "category": "erp",
        "tier": "ready",
        "open_model": False,
        "protocol": "Seller API (AppKey/Secret)",
        "summary_en": "n11 seller stock/price payload connector with dry-run preview and linked channel deduction.",
        "summary_tr": "AppKey/Secret ile n11 satıcı stok/fiyat ön izleme (dry-run) ve bağlı kanal stok düşümü.",
        "setup_view": "inventory",
    },
    {
        "id": "shopier",
        "name": "Shopier",
        "category": "erp",
        "tier": "ready",
        "open_model": False,
        "protocol": "REST API / Order Webhook",
        "summary_en": "Connect Shopier product stock & auto-deduct inventory via inbound order webhook.",
        "summary_tr": "Shopier sipariş webhook'u ve REST API ön izlemesiyle otomatik stok düşümü.",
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
        "id": "woocommerce",
        "name": "WooCommerce / Web Sitesi",
        "category": "erp",
        "tier": "ready",
        "open_model": True,
        "protocol": "Store REST / Webhook",
        "summary_en": "Probe storefront stack, read Woo Store API, and auto-deduct shared inventory on web orders.",
        "summary_tr": "Web sitenizi canlı kontrol eder, Woo Store API okur ve gelen siparişlerde ortak stoğu düşürür.",
        "setup_view": "inventory",
    },
    # Configurable Webhook / Notification Bridges
    {
        "id": "slack",
        "name": "Slack",
        "category": "messaging",
        "tier": "bridge",
        "open_model": False,
        "protocol": "Incoming Webhook",
        "summary_en": "Test and send CRM / team alerts using the Webhook Test tool below.",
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
        "summary_en": "Connect Teams workflow webhook URLs to receive CRM and task alerts.",
        "summary_tr": "Kanal webhook bağlantısı ile CRM ve görev bildirimleri aktarılabilir.",
        "setup_view": "integrations",
    },
    {
        "id": "meta",
        "name": "Meta (Pixel / Ads CSV)",
        "category": "marketing",
        "tier": "bridge",
        "open_model": False,
        "protocol": "Pixel Detection + Ads CSV",
        "summary_en": "Audits Meta Pixel presence on websites and exports Ads audience CSV.",
        "summary_tr": "Sitelerde Meta Pixel tespiti yapar ve reklam hedef kitle CSV çıktısı üretir.",
        "setup_view": "seo",
    },
    {
        "id": "stripe",
        "name": "Stripe / Ödeme Webhook",
        "category": "payments",
        "tier": "bridge",
        "open_model": False,
        "protocol": "Token Webhook",
        "summary_en": "Forward paid order events via token-protected webhook into Findix 24 inventory.",
        "summary_tr": "Ödeme onay olaylarını token korumalı webhook ile Findix 24 stoğuna aktarabilirsiniz.",
        "setup_view": "inventory",
    },
]


def get_integrations_catalog() -> dict:
    ready = sum(1 for i in INTEGRATIONS_CATALOG if i["tier"] == "ready")
    bridge = sum(1 for i in INTEGRATIONS_CATALOG if i["tier"] == "bridge")
    return {
        "counts": {"total": len(INTEGRATIONS_CATALOG), "ready": ready, "bridge": bridge, "enterprise": 0},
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
            "User-Agent": "Findix24/3.3",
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
