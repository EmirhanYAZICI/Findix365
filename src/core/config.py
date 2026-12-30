"""
src/core/config.py
------------------
Environment-driven company profiles and runtime application configuration.
Reads credentials and settings from `.env` first, with optional local JSON
overrides (`profiles.json`, `api_config.json`) created by the settings UI.
"""
import json
import os
from dotenv import load_dotenv

from src.core.logger import get_logger
from src.core.paths import get_data_path

logger = get_logger("config")

# Load environment variables from `.env` in the writable data directory
load_dotenv(get_data_path(".env"))


def _safe_int(raw_val: str | int | None, default: int = 465) -> int:
  if raw_val is None:
    return default
  try:
    cleaned = str(raw_val).strip()
    return int(cleaned) if cleaned else default
  except (TypeError, ValueError):
    return default


def _build_app_settings() -> dict:
  raw_host = os.getenv("APP_HOST", "127.0.0.1").strip() or "127.0.0.1"
  if raw_host not in ("127.0.0.1", "localhost"):
    raw_host = "127.0.0.1"
  return {
    "host": raw_host,
    "port": max(0, _safe_int(os.getenv("APP_PORT"), 0)),
    "log_level": (os.getenv("LOG_LEVEL", "INFO").strip() or "INFO").upper(),
    "default_city": os.getenv("DEFAULT_CITY", "New York").strip() or "New York",
    "default_phone_code": "".join(filter(str.isdigit, os.getenv("DEFAULT_PHONE_CODE", "1"))) or "1",
    "search_lang": os.getenv("SEARCH_LANG", "en").strip() or "en",
    "search_country": os.getenv("SEARCH_COUNTRY", "us").strip() or "us",
    "imap_poll_interval": max(60, _safe_int(os.getenv("IMAP_POLL_INTERVAL"), 300)),
    "db_name": os.getenv("DB_NAME", "crm_database.db").strip() or "crm_database.db",
    "auth_required": os.getenv("AUTH_REQUIRED", "false").strip().lower() in ("1", "true", "yes", "on"),
  }


APP_SETTINGS: dict = _build_app_settings()


def _build_profile(prefix: str, default_name: str, default_sig: str) -> dict:
  """Construct a company profile dictionary from `<prefix>_*` environment variables."""
  display = os.getenv(f"{prefix}_DISPLAY_NAME", default_name).strip() or default_name
  return {
    "smtp_email": os.getenv(f"{prefix}_SMTP_EMAIL", "").strip(),
    "smtp_password": os.getenv(f"{prefix}_SMTP_PASSWORD", "").strip(),
    "smtp_host": os.getenv(f"{prefix}_SMTP_HOST", "").strip(),
    "smtp_port": _safe_int(os.getenv(f"{prefix}_SMTP_PORT"), 465),
    "imap_host": os.getenv(f"{prefix}_IMAP_HOST", "").strip(),
    "display_name": display,
    "phone": os.getenv(f"{prefix}_PHONE", "").strip(),
    "website": os.getenv(f"{prefix}_WEBSITE", "").strip(),
    "address": os.getenv(f"{prefix}_ADDRESS", "").strip(),
    "logo_url": os.getenv(f"{prefix}_LOGO_URL", "").strip(),
    "logo_local": os.getenv(f"{prefix}_LOGO_LOCAL", "").strip(),
    "instagram": os.getenv(f"{prefix}_INSTAGRAM", "").strip(),
    "color": os.getenv(f"{prefix}_COLOR", "#0b66c3").strip() or "#0b66c3",
    "signature_title": os.getenv(f"{prefix}_SIGNATURE_TITLE", "Sales & Business Development").strip(),
    "default_mail_format": "clean_logo",
    "signature_text": default_sig,
  }


def _env_default_profiles() -> dict[str, dict]:
  profiles: dict[str, dict] = {}
  for idx in range(1, 11):
    prefix = f"COMPANY_{idx}"
    has_env = any(
      os.getenv(f"{prefix}_{suffix}", "").strip()
      for suffix in ("DISPLAY_NAME", "SMTP_EMAIL", "WEBSITE")
    )
    if not has_env and idx > 2:
      continue
    fallback_name = f"Company {idx}" if idx > 2 else ("Company One" if idx == 1 else "Company Two")
    prof = _build_profile(
      prefix,
      fallback_name,
      f"{fallback_name}\nSales & Business Development",
    )
    if idx == 2 and not os.getenv("COMPANY_2_COLOR", "").strip():
      prof["color"] = "#1e293b"
    profiles[prof["display_name"]] = prof
  return profiles


DEFAULT_PROFILES: dict[str, dict] = _env_default_profiles()

PROFILES_JSON = get_data_path("profiles.json")
COMPANY_PROFILES: dict[str, dict] = {}
ACTIVE_COMPANY = ""


def load_profiles() -> None:
  global ACTIVE_COMPANY
  loaded_profiles: dict[str, dict] = {}
  active_name = ""

  if os.path.exists(PROFILES_JSON):
    try:
      with open(PROFILES_JSON, "r", encoding="utf-8") as f:
        data = json.load(f)
        if isinstance(data, dict):
          raw_profiles = data.get("profiles", {})
          if isinstance(raw_profiles, dict):
            loaded_profiles = raw_profiles
          active_name = str(data.get("active", "")).strip()
    except Exception as exc:
      logger.warning("Failed to read profiles.json; falling back to .env defaults: %s", exc)

  if not loaded_profiles:
    loaded_profiles = {k: v.copy() for k, v in _env_default_profiles().items()}

  if not loaded_profiles:
    loaded_profiles = {"Default Company": _build_profile("COMPANY_1", "Default Company", "")}

  for prof in loaded_profiles.values():
    if isinstance(prof, dict):
      prof["smtp_port"] = _safe_int(prof.get("smtp_port"), 465)
      prof.setdefault("imap_host", "")
      prof.setdefault("logo_local", "")
      prof.setdefault("signature_title", "Sales & Business Development")
      prof.setdefault("default_mail_format", "clean_logo")

  COMPANY_PROFILES.clear()
  COMPANY_PROFILES.update(loaded_profiles)

  if active_name not in COMPANY_PROFILES:
    active_name = next(iter(COMPANY_PROFILES.keys()))
  ACTIVE_COMPANY = active_name


def save_profiles() -> None:
  try:
    data = {
      "active": ACTIVE_COMPANY,
      "profiles": COMPANY_PROFILES,
    }
    with open(PROFILES_JSON, "w", encoding="utf-8") as f:
      json.dump(data, f, ensure_ascii=False, indent=4)
  except Exception as exc:
    logger.error("Failed to save profiles.json: %s", exc)


def set_active_company(name: str) -> None:
  global ACTIVE_COMPANY
  if name in COMPANY_PROFILES:
    ACTIVE_COMPANY = name
    save_profiles()


load_profiles()

API_CONFIG_JSON = get_data_path("api_config.json")
API_KEYS: dict[str, dict] = {}


def load_api_keys() -> None:
  """
  Load AI provider keys from `.env` first, then apply optional overrides from
  the gitignored `api_config.json` file if present.
  """
  defaults = {
    "seo": {
      "model": os.getenv("OPENROUTER_SEO_MODEL", "google/gemma-4-31b-it:free"),
      "key": os.getenv("OPENROUTER_SEO_KEY", "").strip(),
    },
    "content": {
      "model": os.getenv("OPENROUTER_CONTENT_MODEL", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"),
      "key": os.getenv("OPENROUTER_CONTENT_KEY", "").strip(),
    },
    "crm": {
      "model": os.getenv("OPENROUTER_CRM_MODEL", "nvidia/nemotron-3.5-content-safety:free"),
      "key": os.getenv("OPENROUTER_CRM_KEY", "").strip(),
    },
    "fallback": {
      "model": os.getenv("OPENROUTER_FALLBACK_MODEL", "openrouter/free"),
      "key": os.getenv("OPENROUTER_FALLBACK_KEY", "").strip(),
    },
  }

  if os.path.exists(API_CONFIG_JSON):
    try:
      with open(API_CONFIG_JSON, "r", encoding="utf-8") as f:
        overrides = json.load(f)
      if isinstance(overrides, dict):
        for section, vals in overrides.items():
          if section in defaults and isinstance(vals, dict):
            if vals.get("model"):
              defaults[section]["model"] = str(vals["model"]).strip()
            if vals.get("key"):
              defaults[section]["key"] = str(vals["key"]).strip()
    except Exception as exc:
      logger.warning("Failed to read api_config.json (.env defaults active): %s", exc)

  API_KEYS.clear()
  API_KEYS.update(defaults)


def save_api_keys() -> None:
  try:
    with open(API_CONFIG_JSON, "w", encoding="utf-8") as f:
      json.dump(API_KEYS, f, ensure_ascii=False, indent=4)
  except Exception as exc:
    logger.error("Failed to save api_config.json: %s", exc)


load_api_keys()


def active_profile() -> dict:
  """Return the currently active company profile dictionary."""
  global ACTIVE_COMPANY
  if ACTIVE_COMPANY not in COMPANY_PROFILES:
    ACTIVE_COMPANY = next(iter(COMPANY_PROFILES.keys()), "")
  return COMPANY_PROFILES.get(ACTIVE_COMPANY, {})
