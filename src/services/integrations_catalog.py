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
        "summary_en": "Forward paid order events via token-protected webhook into Findix365 inventory.",
        "summary_tr": "Ödeme onay olaylarını token korumalı webhook ile Findix365 stoğuna aktarabilirsiniz.",
        "setup_view": "inventory",
    },
]


def _default_fields_for(item: dict) -> list[dict]:
    cid = item.get("id", "")
    if cid in ("zoho_mail", "google_gmail", "office365"):
        return [
            {"key": "smtp_email", "label_tr": "E-posta Adresi", "label_en": "Email Address", "type": "email", "placeholder": "iletisim@sirket.com"},
            {"key": "smtp_password", "label_tr": "Uygulama Şifresi", "label_en": "App Password", "type": "password", "placeholder": "16 haneli uygulama şifresi"},
            {"key": "smtp_host", "label_tr": "SMTP Sunucusu", "label_en": "SMTP Host", "type": "text", "placeholder": "smtp.zoho.eu / smtp.gmail.com"},
            {"key": "smtp_port", "label_tr": "SMTP Port", "label_en": "SMTP Port", "type": "number", "placeholder": "465"},
            {"key": "imap_host", "label_tr": "IMAP Sunucusu", "label_en": "IMAP Host", "type": "text", "placeholder": "imap.zoho.eu / imap.gmail.com"},
        ]
    if cid in ("chatgpt", "claude", "gemini", "deepseek", "grok", "perplexity"):
        presets = {
            "chatgpt": "openai/gpt-4o-mini",
            "claude": "anthropic/claude-3.5-sonnet",
            "gemini": "google/gemini-2.0-flash-001",
            "deepseek": "deepseek/deepseek-chat",
            "grok": "x-ai/grok-2-1212",
            "perplexity": "perplexity/sonar",
        }
        return [
            {"key": "ai_role", "label_tr": "Kullanım Alanı", "label_en": "Target Role", "type": "select",
             "options": [("seo", "SEO & Analiz"), ("content", "AI Sohbet & İçerik"), ("crm", "CRM & Teklif"), ("fallback", "Yedek Hat")]},
            {"key": "model", "label_tr": "Model Kodu (OpenRouter)", "label_en": "Model Slug (OpenRouter)", "type": "text", "placeholder": presets.get(cid, "openrouter/free"), "default": presets.get(cid, "")},
            {"key": "api_key", "label_tr": "API Anahtarı (OpenRouter)", "label_en": "API Key (OpenRouter)", "type": "password", "placeholder": "OpenRouter API anahtarınız"},
        ]
    if cid == "trendyol":
        return [
            {"key": "seller_id", "label_tr": "Satıcı ID (Seller ID)", "label_en": "Seller ID", "type": "text", "placeholder": "123456"},
            {"key": "api_key", "label_tr": "API Key", "label_en": "API Key", "type": "password", "placeholder": "Trendyol API Key"},
            {"key": "api_secret", "label_tr": "API Secret", "label_en": "API Secret", "type": "password", "placeholder": "Trendyol API Secret"},
            {"key": "base_url", "label_tr": "API Adresi", "label_en": "Base URL", "type": "url", "placeholder": "https://apigw.trendyol.com", "default": "https://apigw.trendyol.com"},
        ]
    if cid == "hepsiburada":
        return [
            {"key": "seller_id", "label_tr": "Mağaza ID (Merchant ID)", "label_en": "Merchant ID", "type": "text", "placeholder": "00000000-0000-0000-0000-000000000000"},
            {"key": "api_key", "label_tr": "Servis Kullanıcı Adı (API Key)", "label_en": "Service Username", "type": "password", "placeholder": "Hepsiburada API Key"},
            {"key": "api_secret", "label_tr": "Servis Şifresi (API Secret)", "label_en": "Service Password", "type": "password", "placeholder": "Hepsiburada API Secret"},
            {"key": "base_url", "label_tr": "API Adresi", "label_en": "Base URL", "type": "url", "placeholder": "https://listing-external.hepsiburada.com", "default": "https://listing-external.hepsiburada.com"},
        ]
    if cid == "n11":
        return [
            {"key": "api_key", "label_tr": "AppKey", "label_en": "AppKey", "type": "password", "placeholder": "n11 AppKey"},
            {"key": "api_secret", "label_tr": "AppSecret", "label_en": "AppSecret", "type": "password", "placeholder": "n11 AppSecret"},
        ]
    if cid == "shopier":
        return [
            {"key": "bearer_token", "label_tr": "Personal Access Token", "label_en": "Personal Access Token", "type": "password", "placeholder": "Shopier API Token"},
            {"key": "api_secret", "label_tr": "Webhook İmza Anahtarı (opsiyonel)", "label_en": "Webhook Signing Secret", "type": "password", "placeholder": "Webhook secret"},
        ]
    if cid == "logo_erp":
        return [
            {"key": "base_url", "label_tr": "Logo REST API Adresi", "label_en": "Logo REST Base URL", "type": "url", "placeholder": "https://erp.sirket.com:32001/api/v1.0"},
            {"key": "bearer_token", "label_tr": "Bearer Token / Anahtar", "label_en": "Bearer Token", "type": "password", "placeholder": "Logo REST token"},
        ]
    if cid == "woocommerce":
        return [
            {"key": "base_url", "label_tr": "Mağaza URL", "label_en": "Store URL", "type": "url", "placeholder": "https://magaza.com"},
            {"key": "api_key", "label_tr": "Consumer Key (ck_...)", "label_en": "Consumer Key", "type": "password", "placeholder": "ck_..."},
            {"key": "api_secret", "label_tr": "Consumer Secret (cs_...)", "label_en": "Consumer Secret", "type": "password", "placeholder": "cs_..."},
        ]
    if cid in ("slack", "teams"):
        return [
            {"key": "webhook_url", "label_tr": "Incoming Webhook URL", "label_en": "Incoming Webhook URL", "type": "password", "placeholder": "https://hooks.slack.com/services/..."},
        ]
    if cid == "meta":
        return [
            {"key": "pixel_id", "label_tr": "Meta Pixel ID", "label_en": "Meta Pixel ID", "type": "text", "placeholder": "123456789012345"},
            {"key": "bearer_token", "label_tr": "Conversions API Token (opsiyonel)", "label_en": "Conversions API Token", "type": "password", "placeholder": "EAAG..."},
        ]
    if cid == "stripe":
        return [
            {"key": "api_key", "label_tr": "Stripe Secret Key", "label_en": "Stripe Secret Key", "type": "password", "placeholder": "sk_live_... veya sk_test_..."},
            {"key": "api_secret", "label_tr": "Webhook Signing Secret", "label_en": "Webhook Signing Secret", "type": "password", "placeholder": "whsec_..."},
        ]
    if cid == "whatsapp":
        return [
            {"key": "webhook_url", "label_tr": "Varsayılan Grup Davet Linki", "label_en": "Default Group Invite Link", "type": "url", "placeholder": "https://chat.whatsapp.com/..."},
        ]
    return []


def get_integrations_catalog() -> dict:
    ready = sum(1 for i in INTEGRATIONS_CATALOG if i["tier"] == "ready")
    bridge = sum(1 for i in INTEGRATIONS_CATALOG if i["tier"] == "bridge")
    enriched = [
        {**item, "credential_fields": item.get("credential_fields") or _default_fields_for(item)}
        for item in INTEGRATIONS_CATALOG
    ]
    return {
        "counts": {"total": len(enriched), "ready": ready, "bridge": bridge, "enterprise": 0},
        "items": enriched,
    }


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Block HTTP redirects pointing to loopback, private, link-local, or non-HTTP(S) targets."""

    max_redirections = 3

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        safe_next = normalize_and_validate_url(newurl)
        if not safe_next:
            raise urllib.error.URLError("Unsafe redirect target blocked by SSRF policy.")
        return super().redirect_request(req, fp, code, msg, headers, safe_next)


def send_webhook_test(url: str, message: str = "Findix365 webhook connectivity check.", timeout: int = 8) -> tuple[bool, str, int]:
    """Send an SSRF-guarded JSON POST payload to a Slack/Teams/generic webhook URL."""
    safe_url = normalize_and_validate_url(url)
    if not safe_url:
        return False, "Webhook URL must be a valid public HTTPS/HTTP endpoint (private/loopback blocked).", 0

    payload = json.dumps(
        {
            "text": str(message or "Findix365 webhook connectivity check.")[:500],
            "source": "findix365-local",
        },
        ensure_ascii=False,
    ).encode("utf-8")
    req = urllib.request.Request(
        safe_url,
        data=payload,
        method="POST",
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "Findix365/4.0",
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
