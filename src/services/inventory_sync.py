"""
src/services/inventory_sync.py
------------------------------
Live connector & field mapping engine for:
  1. Connected Websites & WooCommerce / Admin Panels
  2. Trendyol Seller API (apigw.trendyol.com / stageapigw.trendyol.com)
  3. Logo Yazilim Tiger 3 / GO 3 (Logo Objects REST API & LG_XXX_ITEMS XML/JSON/CSV)
"""
from __future__ import annotations

import base64
import csv
import io
import json
import os
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET

import requests

from src.core.logger import get_logger
from src.core.paths import get_data_path
from src.services.scraper import normalize_and_validate_url

logger = get_logger("inventory_sync")

_CRED_FILE = os.path.join("logs", "channel_credentials.json")
_LEGACY_CRED_FILE = "channel_credentials.json"


def _cred_path() -> str:
  return get_data_path(_CRED_FILE)


def load_channel_credentials() -> dict[str, dict]:
  """Load gitignored channel API credentials from logs/channel_credentials.json."""
  path = _cred_path()
  if not os.path.isfile(path):
    legacy = get_data_path(_LEGACY_CRED_FILE)
    if os.path.isfile(legacy):
      path = legacy
    else:
      return {}
  try:
    with open(path, "r", encoding="utf-8") as f:
      data = json.load(f)
      return data if isinstance(data, dict) else {}
  except Exception as exc:
    logger.warning("Failed reading channel credentials: %s", exc)
    return {}


def save_channel_credentials(creds: dict[str, dict]) -> None:
  path = _cred_path()
  parent = os.path.dirname(path)
  if parent:
    os.makedirs(parent, exist_ok=True)
  with open(path, "w", encoding="utf-8") as f:
    json.dump(creds, f, ensure_ascii=False, indent=2)


def delete_channel_secret(slug: str) -> None:
  cslug = (slug or "").strip().lower()
  if not cslug:
    return
  all_creds = load_channel_credentials()
  if cslug in all_creds:
    all_creds.pop(cslug, None)
    save_channel_credentials(all_creds)


def set_channel_secret(slug: str, api_key: str = "", api_secret: str = "", bearer_token: str = "", extra: dict | None = None) -> None:
  """Update credentials for a sales/ERP/integration channel without losing unchanged secrets."""
  cslug = (slug or "").strip().lower()
  if not cslug:
    return
  all_creds = load_channel_credentials()
  entry = dict(all_creds.get(cslug) or {})
  for k_name, raw_v in (("api_key", api_key), ("api_secret", api_secret), ("bearer_token", bearer_token)):
    v = (raw_v or "").strip()
    if v and not v.startswith("••••"):
      entry[k_name] = v
  if isinstance(extra, dict):
    for ek, ev in extra.items():
      if ek in ("api_key", "api_secret", "bearer_token"):
        continue
      sv = str(ev if ev is not None else "").strip()
      if sv and not sv.startswith("••••"):
        entry[ek] = sv
      elif ek in entry and ev == "":
        entry.pop(ek, None)
  all_creds[cslug] = entry
  save_channel_credentials(all_creds)


def get_channel_secret(slug: str) -> dict:
  return dict(load_channel_credentials().get((slug or "").strip().lower()) or {})


def mask_channel_secret(slug: str) -> dict:
  sec = get_channel_secret(slug)
  key = str(sec.get("api_key") or sec.get("bearer_token") or sec.get("webhook_url") or "")
  has_sec = bool(sec.get("api_secret"))
  hint = ""
  if key:
    hint = f"••••{key[-2:]}" if len(key) > 6 else "••••"
  return {
    "has_credentials": bool(key or has_sec),
    "credential_hint": hint or ("••••" if has_sec else "Not set"),
    "has_api_key": bool(sec.get("api_key")),
    "has_api_secret": has_sec,
    "has_bearer_token": bool(sec.get("bearer_token")),
    "seller_id": str(sec.get("seller_id") or ""),
    "base_url": str(sec.get("base_url") or ""),
    "webhook_url_set": bool(sec.get("webhook_url")),
    "webhook_url_hint": f"••••{sec['webhook_url'][-6:]}" if sec.get("webhook_url") and len(sec["webhook_url"]) > 10 else ("••••" if sec.get("webhook_url") else ""),
    "pixel_id": str(sec.get("pixel_id") or ""),
  }


# ── Logo Yazilim (Tiger 3 / GO 3) Objects REST & LG_XXX_ITEMS Mapping ────────
def build_logo_rest_item_payload(item: dict) -> dict:
  """Map a Findix365 inventory item to Logo Objects REST v1.0 `items` schema."""
  sale_p = float(item.get("sale_price") or 0.0)
  return {
    "code": str(item.get("logo_code") or item.get("sku") or "").strip(),
    "name": str(item.get("name") or "").strip(),
    "cardType": 1,  # Commercial Goods (Ticari Mal)
    "active": 0,
    "unitCode": str(item.get("unit") or "ADET").strip(),
    "vat": 20,
    "producerCode": str(item.get("barcode") or "").strip(),
    "specCode": str(item.get("logo_spec_code") or "").strip(),
    "stGrpCode": str(item.get("category") or "GENERAL").strip(),
    "trackType": 0,
    "onHand": int(item.get("quantity") or 0),
    "salePrice": round(sale_p, 2),
    "warehouse": str(item.get("warehouse") or "Main Warehouse").strip(),
  }


def parse_logo_xml_or_csv_records(raw_text: str) -> list[dict]:
  """
  Parse exported Logo Yazilim XML (`<ITEMS><ITEM>...</ITEM></ITEMS>`), JSON array,
  or CSV (`CODE;NAME;SPECODE;STGRPCODE;PRODUCERCODE;ONHAND;PRICE;UNITCODE`).
  """
  text = (raw_text or "").lstrip("\ufeff").strip()
  if not text:
    return []

  # JSON format (Logo Objects REST output or JSON list)
  if text.startswith(("{", "[")):
    try:
      data = json.loads(text)
      items = data.get("items") if isinstance(data, dict) else data
      if isinstance(items, list):
        return [dict(x) for x in items if isinstance(x, dict)]
    except Exception:
      pass

  # XML format (Logo XML export: <ITEMS><ITEM><CODE>...</CODE>...</ITEM></ITEMS>)
  if text.startswith("<"):
    try:
      root = ET.fromstring(text)
      out: list[dict] = []
      for node in root.findall(".//ITEM") or root.findall(".//item") or list(root):
        row: dict = {}
        for child in node:
          tag = child.tag.split("}")[-1].strip()
          row[tag] = (child.text or "").strip()
        if row.get("CODE") or row.get("code") or row.get("NAME") or row.get("name"):
          out.append(row)
      return out
    except ET.ParseError as exc:
      logger.warning("Logo XML parse note: %s", exc)
      return []

  # CSV format (supports semicolon or comma)
  try:
    sample = text[:1024]
    delim = ";" if sample.count(";") > sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    return [dict(r) for r in reader if any(str(v or "").strip() for v in r.values())]
  except Exception:
    return []


def _parse_locale_num(val: object) -> float:
  raw = str(val or "0").strip()
  if not raw:
    return 0.0
  if "," in raw and "." in raw:
    if raw.rfind(",") > raw.rfind("."):
      raw = raw.replace(".", "").replace(",", ".")
    else:
      raw = raw.replace(",", "")
  elif "," in raw:
    raw = raw.replace(",", ".")
  try:
    return float(raw)
  except (TypeError, ValueError):
    return 0.0


def map_logo_items_to_inventory(raw_records: list[dict], warehouse: str = "Main Warehouse") -> list[dict]:
  """Normalize Logo Tiger 3 / GO 3 item rows (XML/REST/CSV) into Findix365 inventory dicts."""
  mapped: list[dict] = []
  for r in raw_records or []:
    if not isinstance(r, dict):
      continue
    low = {str(k).lstrip("\ufeff").strip().lower(): v for k, v in r.items()}
    sku = str(low.get("code") or low.get("sku") or "").strip().upper()
    name = str(low.get("name") or low.get("definition") or "").strip()
    if not sku or not name:
      continue
    qty = int(_parse_locale_num(low.get("onhand") or low.get("quantity") or low.get("actualstock") or 0))
    sale_p = _parse_locale_num(low.get("saleprice") or low.get("sale_price") or low.get("price") or 0)
    cost_p = _parse_locale_num(low.get("costprice") or low.get("cost_price") or low.get("purchprice") or 0)

    mapped.append({
      "sku": sku,
      "logo_code": sku,
      "name": name,
      "barcode": str(low.get("producercode") or low.get("producer_code") or low.get("barcode") or "").strip(),
      "category": str(low.get("stgrpcode") or low.get("group_code") or low.get("category") or "Logo ERP").strip(),
      "logo_spec_code": str(low.get("speccode") or low.get("specode") or low.get("auxil_code") or "").strip(),
      "unit": str(low.get("unitcode") or low.get("unitset_code") or low.get("unit") or "PCS").strip().upper(),
      "warehouse": str(low.get("warehouse") or warehouse or "Main Warehouse").strip(),
      "quantity": max(0, qty),
      "sale_price": max(0.0, sale_p),
      "cost_price": max(0.0, cost_p),
      "attributes": {
        "logo_card_type": str(low.get("cardtype") or low.get("card_type") or "1"),
        "logo_spec": str(low.get("speccode") or low.get("specode") or low.get("auxil_code") or "").strip(),
      },
      "source_channel": "logo-erp",
      "movement_type": "LOGO_IMPORT",
      "note": "Synced from Logo Yazilim item mapping",
    })
  return mapped


def import_from_logo_rest(db, channel: dict, bearer_token: str = "") -> tuple[bool, str, dict]:
  """Pull real items from a configured Logo Objects REST endpoint (`/api/v1.0/items`)."""
  base = (channel.get("base_url") or "").strip().rstrip("/")
  if not base:
    return False, "Set Logo REST base URL first (e.g. https://erp.yourcompany.com:32001/api/v1.0).", {}
  safe = normalize_and_validate_url(base)
  if not safe:
    return False, "Logo REST URL must be a valid public HTTP(S) address (or upload exported Logo XML/JSON/CSV directly).", {}
  endpoint = base if base.lower().endswith("/items") else f"{base}/items"
  creds = get_channel_secret(channel.get("slug", ""))
  tok = (bearer_token or creds.get("bearer_token") or creds.get("api_key") or "").strip()
  headers = {"Accept": "application/json", "User-Agent": "Findix365-LogoBridge/1.0"}
  if tok:
    headers["Authorization"] = tok if tok.lower().startswith("bearer ") else f"Bearer {tok}"

  try:
    resp = requests.get(endpoint, headers=headers, timeout=12, allow_redirects=False)
    if 300 <= resp.status_code < 400:
      msg = "Logo REST redirected unexpectedly; blocked by SSRF policy."
      db.update_sales_channel_sync_status(channel["slug"], msg)
      return False, msg, {}
    if resp.status_code >= 400:
      msg = f"Logo REST returned HTTP {resp.status_code}: {resp.text[:160]}"
      db.update_sales_channel_sync_status(channel["slug"], msg)
      return False, msg, {}
    raw = resp.json()
    records = raw.get("items") if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
    mapped = map_logo_items_to_inventory(records, warehouse=channel.get("warehouse") or "Main Warehouse")
    saved = 0
    for row in mapped:
      if db.upsert_inventory_item(row):
        saved += 1
    msg = f"Imported {saved} Logo ERP item(s) from {endpoint}."
    db.update_sales_channel_sync_status(channel["slug"], msg)
    return True, msg, {"imported": saved, "endpoint": endpoint}
  except Exception as exc:
    db.update_sales_channel_sync_status(channel["slug"], f"Logo sync error: {exc}")
    return False, str(exc), {}


# ── Trendyol Seller API Connector (apigw.trendyol.com) ────────────────────────
def build_trendyol_headers(seller_id: str, api_key: str, api_secret: str) -> dict[str, str]:
  token_bytes = f"{api_key}:{api_secret}".encode("utf-8")
  b64 = base64.b64encode(token_bytes).decode("ascii")
  return {
    "Authorization": f"Basic {b64}",
    "User-Agent": f"{seller_id} - SelfIntegration",
    "Content-Type": "application/json",
    "Accept": "application/json",
  }


def build_trendyol_price_inventory_payload(items: list[dict], skip_unchanged: bool = True) -> tuple[list[dict], list[str]]:
  """
  Prepare up to 1,000 Trendyol `price-and-inventory` payloads per request.
  Automatically skips stagnant SKUs (`channel_qty == last_pushed_qty`) to avoid Trendyol's
  15-minute identical-request block.
  """
  payload_items: list[dict] = []
  skipped_notes: list[str] = []
  for it in items:
    barcode = str(it.get("barcode") or it.get("sku") or "").strip()
    if not barcode:
      skipped_notes.append(f"{it.get('sku', 'UNKNOWN')}: missing barcode")
      continue
    ch_qty = max(0, int(it.get("channel_qty") if it.get("channel_qty") is not None else it.get("quantity", 0)))
    last_pushed = int(it.get("last_pushed_qty") if it.get("last_pushed_qty") is not None else -1)
    if skip_unchanged and last_pushed == ch_qty:
      continue
    sale_p = round(max(0.01, float(it.get("channel_price") or it.get("sale_price") or 1.0)), 2)
    list_p = round(max(sale_p, float(it.get("list_price") or sale_p)), 2)
    payload_items.append({
      "barcode": barcode,
      "quantity": min(20000, ch_qty),
      "salePrice": sale_p,
      "listPrice": list_p,
      "_sku": str(it.get("sku") or barcode).upper(),
    })
    if len(payload_items) >= 1000:
      break
  return payload_items, skipped_notes


def push_trendyol_inventory(db, channel: dict, dry_run: bool = False) -> tuple[bool, str, dict]:
  """Push updated inventory levels to Trendyol `updatePriceAndInventory` endpoint."""
  cslug = channel.get("slug", "")
  seller_id = (channel.get("seller_id") or "").strip()
  inv = db.get_inventory_items()
  channel_items: list[dict] = []
  for row in inv:
    link = next((l for l in (row.get("channel_links") or []) if l.get("channel_slug") == cslug), None)
    channel_items.append({
      **row,
      "channel_qty": link["channel_qty"] if link else row["quantity"],
      "channel_price": link["channel_price"] if link else row["sale_price"],
      "last_pushed_qty": link["last_pushed_qty"] if link else -1,
    })

  built, skipped = build_trendyol_price_inventory_payload(channel_items, skip_unchanged=True)
  clean_api_items = [{k: v for k, v in x.items() if not k.startswith("_")} for x in built]
  base_gw = (channel.get("base_url") or "https://apigw.trendyol.com").strip().rstrip("/")
  parsed_gw = urllib.parse.urlparse(base_gw)
  gw_host = (parsed_gw.hostname or "").lower()
  if parsed_gw.scheme.lower() != "https" or not (gw_host == "trendyol.com" or gw_host.endswith(".trendyol.com")):
    base_gw = "https://apigw.trendyol.com"
  endpoint = f"{base_gw}/integration/inventory/sellers/{urllib.parse.quote(seller_id or '0')}/products/price-and-inventory"

  if dry_run:
    return True, f"Dry-run validated {len(clean_api_items)} changed SKU(s) for Trendyol.", {
      "dry_run": True,
      "endpoint": endpoint,
      "count": len(clean_api_items),
      "items": clean_api_items,
      "skipped": skipped,
    }

  if not seller_id:
    return False, "Trendyol Seller ID is required before live sync.", {}
  creds = get_channel_secret(cslug)
  api_key = creds.get("api_key", "")
  api_secret = creds.get("api_secret", "")
  if not api_key or not api_secret:
    return False, "Save Trendyol API Key and API Secret before live push (or run Dry-Run preview).", {}
  if not clean_api_items:
    return True, "All Trendyol SKUs are already synced (0 changed quantities to push).", {"count": 0}

  headers = build_trendyol_headers(seller_id, api_key, api_secret)
  try:
    resp = requests.post(endpoint, headers=headers, json={"items": clean_api_items}, timeout=15)
    if resp.status_code >= 400:
      err_msg = f"Trendyol HTTP {resp.status_code}: {resp.text[:180]}"
      db.update_sales_channel_sync_status(cslug, err_msg)
      return False, err_msg, {}
    data = resp.json() if resp.text else {}
    pushed_map = {x["_sku"]: x["quantity"] for x in built}
    db.mark_channel_links_pushed(cslug, pushed_map)
    batch_id = data.get("batchRequestId", "")
    ok_msg = f"Pushed {len(clean_api_items)} SKU(s) to Trendyol (batchRequestId={batch_id or 'accepted'})."
    db.update_sales_channel_sync_status(cslug, ok_msg)
    return True, ok_msg, {"count": len(clean_api_items), "batchRequestId": batch_id, "endpoint": endpoint}
  except Exception as exc:
    db.update_sales_channel_sync_status(cslug, f"Trendyol error: {exc}")
    return False, str(exc), {}


# ── Connected Website / WooCommerce / Admin Storefront Probes ────────────────
def check_website_channel(db, channel: dict) -> tuple[bool, str, dict]:
  """Probe a connected website, WooCommerce Store/REST API, or admin endpoint live."""
  cslug = channel.get("slug", "")
  ctype = (channel.get("channel_type") or "website").lower()
  raw_url = (channel.get("base_url") or "").strip()

  if ctype == "trendyol":
    seller_id = (channel.get("seller_id") or "").strip()
    creds = get_channel_secret(cslug)
    if not seller_id or not creds.get("api_key") or not creds.get("api_secret"):
      msg = "Trendyol Seller ID / API Key / Secret not yet configured locally."
      db.update_sales_channel_sync_status(cslug, msg)
      return False, msg, {"configured": False}
    gw = (raw_url or "https://apigw.trendyol.com").rstrip("/")
    parsed_gw = urllib.parse.urlparse(gw)
    gw_host = (parsed_gw.hostname or "").lower()
    if parsed_gw.scheme.lower() != "https" or not (gw_host == "trendyol.com" or gw_host.endswith(".trendyol.com")):
      gw = "https://apigw.trendyol.com"
    test_url = f"{gw}/integration/product/sellers/{urllib.parse.quote(seller_id)}/products?page=0&size=1"
    headers = build_trendyol_headers(seller_id, creds["api_key"], creds["api_secret"])
    try:
      r = requests.get(test_url, headers=headers, timeout=10, allow_redirects=False)
      ok = r.status_code == 200
      msg = f"Trendyol API authenticated (HTTP {r.status_code})." if ok else f"Trendyol HTTP {r.status_code}: {r.text[:140]}"
      db.update_sales_channel_sync_status(cslug, msg)
      return ok, msg, {"status_code": r.status_code, "endpoint": test_url}
    except Exception as exc:
      msg = f"Trendyol connection failed: {exc}"
      db.update_sales_channel_sync_status(cslug, msg)
      return False, msg, {}

  safe_url = normalize_and_validate_url(raw_url)
  if not safe_url:
    return False, "Provide a valid public HTTPS/HTTP store URL to run live connection check.", {}

  try:
    t0 = time.perf_counter()
    cur_url = safe_url
    resp = None
    for _ in range(4):
      resp = requests.get(cur_url, headers={"User-Agent": "Findix365-ChannelCheck/1.0"}, timeout=10, allow_redirects=False)
      if 300 <= resp.status_code < 400 and resp.headers.get("Location"):
        nxt = urllib.parse.urljoin(cur_url, resp.headers["Location"])
        safe_nxt = normalize_and_validate_url(nxt)
        if not safe_nxt:
          msg = "Connection redirected to a disallowed non-public or unsafe URL."
          db.update_sales_channel_sync_status(cslug, msg)
          return False, msg, {}
        cur_url = safe_nxt
        continue
      break
    if resp is None or not normalize_and_validate_url(resp.url):
      msg = "Connection redirected to a disallowed non-public or unsafe URL."
      db.update_sales_channel_sync_status(cslug, msg)
      return False, msg, {}
    ms = int(round((time.perf_counter() - t0) * 1000))
    from src.services.traffic_engine import traffic_engine
    cms = traffic_engine.detect_cms(resp.text, dict(resp.headers))
    woo_products = None
    if ctype == "woocommerce" or "WooCommerce" in " ".join(cms.get("technologies") or []):
      base_root = f"{urllib.parse.urlparse(resp.url).scheme}://{urllib.parse.urlparse(resp.url).netloc}"
      woo_url = f"{base_root}/wp-json/wc/store/v1/products?per_page=10"
      if normalize_and_validate_url(woo_url):
        try:
          wr = requests.get(woo_url, headers={"User-Agent": "Findix365/4.0"}, timeout=6, allow_redirects=False)
          if normalize_and_validate_url(wr.url) and wr.status_code == 200 and isinstance(wr.json(), list):
            woo_products = len(wr.json())
        except Exception:
          pass
    ok = resp.status_code < 400
    msg = (
      f"Connected to {urllib.parse.urlparse(resp.url).netloc} (HTTP {resp.status_code}, {ms} ms, Stack: {cms['cms']})"
      + (f" | Woo Store API: {woo_products} products" if woo_products is not None else "")
    )
    db.update_sales_channel_sync_status(cslug, msg)
    return ok, msg, {"status_code": resp.status_code, "response_ms": ms, "cms": cms, "woo_store_products": woo_products}
  except Exception as exc:
    msg = f"Connection check failed: {exc}"
    db.update_sales_channel_sync_status(cslug, msg)
    return False, msg, {}


# ── Hepsiburada, n11 & Shopier Marketplace Connectors ────────────────────────
def _collect_channel_rows(db, cslug: str) -> list[dict]:
  rows: list[dict] = []
  for row in db.get_inventory_items():
    link = next((l for l in (row.get("channel_links") or []) if l.get("channel_slug") == cslug), None)
    rows.append({
      **row,
      "channel_qty": link["channel_qty"] if link else row["quantity"],
      "channel_price": link["channel_price"] if link else row["sale_price"],
      "last_pushed_qty": link["last_pushed_qty"] if link else -1,
    })
  return rows


def push_hepsiburada_inventory(db, channel: dict, dry_run: bool = False) -> tuple[bool, str, dict]:
  """Prepare or push inventory updates to Hepsiburada Merchant Listing API."""
  cslug = channel.get("slug", "")
  merchant_id = (channel.get("seller_id") or "").strip()
  raw_rows = _collect_channel_rows(db, cslug)
  items = [
    {
      "merchantSku": str(r.get("sku") or "").upper(),
      "hepsiburadaSku": str(r.get("barcode") or r.get("sku") or ""),
      "availableStock": max(0, int(r.get("channel_qty") or 0)),
      "price": round(max(0.01, float(r.get("channel_price") or r.get("sale_price") or 1.0)), 2),
    }
    for r in raw_rows
    if r.get("sku")
  ]
  base_gw = (channel.get("base_url") or "https://listing-external.hepsiburada.com").strip().rstrip("/")
  parsed = urllib.parse.urlparse(base_gw)
  host = (parsed.hostname or "").lower()
  if parsed.scheme.lower() != "https" or not (host == "hepsiburada.com" or host.endswith(".hepsiburada.com")):
    base_gw = "https://listing-external.hepsiburada.com"
  endpoint = f"{base_gw}/listings/merchantid/{urllib.parse.quote(merchant_id or 'MERCHANT_ID')}/inventory-uploads"

  if dry_run:
    return True, f"Hepsiburada dry-run validated {len(items)} SKU(s).", {
      "marketplace": "hepsiburada",
      "dry_run": True,
      "endpoint": endpoint,
      "count": len(items),
      "items": items[:50],
    }

  creds = get_channel_secret(cslug)
  if not merchant_id or not creds.get("api_key") or not creds.get("api_secret"):
    msg = "Hepsiburada Merchant ID, Username (API Key) and Password (API Secret) required for live push."
    db.update_sales_channel_sync_status(cslug, msg)
    return False, msg, {"configured": False}
  if not items:
    return True, "No SKUs to push to Hepsiburada.", {"count": 0}
  token = base64.b64encode(f"{creds['api_key']}:{creds['api_secret']}".encode("utf-8")).decode("ascii")
  headers = {
    "Authorization": f"Basic {token}",
    "User-Agent": "Findix365/4.0",
    "Content-Type": "application/json",
  }
  try:
    resp = requests.post(endpoint, headers=headers, json=items, timeout=15)
    ok = resp.status_code < 400
    msg = f"Hepsiburada HTTP {resp.status_code}: {len(items)} SKU(s) submitted." if ok else f"Hepsiburada HTTP {resp.status_code}: {resp.text[:160]}"
    db.update_sales_channel_sync_status(cslug, msg)
    if ok:
      db.mark_channel_links_pushed(cslug, {x["merchantSku"]: x["availableStock"] for x in items})
    return ok, msg, {"count": len(items), "endpoint": endpoint}
  except Exception as exc:
    msg = f"Hepsiburada error: {exc}"
    db.update_sales_channel_sync_status(cslug, msg)
    return False, msg, {}


def push_n11_inventory(db, channel: dict, dry_run: bool = False) -> tuple[bool, str, dict]:
  """Prepare or push stock updates to n11 Seller API."""
  cslug = channel.get("slug", "")
  raw_rows = _collect_channel_rows(db, cslug)
  items = [
    {
      "stockCode": str(r.get("sku") or "").upper(),
      "quantity": max(0, int(r.get("channel_qty") or 0)),
      "salePrice": round(max(0.01, float(r.get("channel_price") or r.get("sale_price") or 1.0)), 2),
      "currencyType": "TL",
    }
    for r in raw_rows
    if r.get("sku")
  ]
  endpoint = "https://api.n11.com/ms/product/tasks/price-stock-update"
  if dry_run:
    return True, f"n11 dry-run validated {len(items)} SKU(s).", {
      "marketplace": "n11",
      "dry_run": True,
      "endpoint": endpoint,
      "count": len(items),
      "items": items[:50],
    }

  creds = get_channel_secret(cslug)
  if not creds.get("api_key") or not creds.get("api_secret"):
    msg = "n11 AppKey (API Key) and AppSecret (API Secret) required for live push."
    db.update_sales_channel_sync_status(cslug, msg)
    return False, msg, {"configured": False}
  if not items:
    return True, "No SKUs to push to n11.", {"count": 0}
  headers = {
    "appkey": creds["api_key"],
    "appsecret": creds["api_secret"],
    "Content-Type": "application/json",
    "User-Agent": "Findix365/4.0",
  }
  try:
    resp = requests.post(endpoint, headers=headers, json={"payload": {"integrator": "Findix365", "skus": items}}, timeout=15)
    ok = resp.status_code < 400
    msg = f"n11 HTTP {resp.status_code}: {len(items)} SKU(s) submitted." if ok else f"n11 HTTP {resp.status_code}: {resp.text[:160]}"
    db.update_sales_channel_sync_status(cslug, msg)
    if ok:
      db.mark_channel_links_pushed(cslug, {x["stockCode"]: x["quantity"] for x in items})
    return ok, msg, {"count": len(items), "endpoint": endpoint}
  except Exception as exc:
    msg = f"n11 error: {exc}"
    db.update_sales_channel_sync_status(cslug, msg)
    return False, msg, {}


def push_shopier_inventory(db, channel: dict, dry_run: bool = False) -> tuple[bool, str, dict]:
  """Prepare or verify Shopier REST/webhook inventory payload."""
  cslug = channel.get("slug", "")
  raw_rows = _collect_channel_rows(db, cslug)
  items = [
    {
      "sku": str(r.get("sku") or "").upper(),
      "title": str(r.get("name") or ""),
      "stockQuantity": max(0, int(r.get("channel_qty") or 0)),
      "price": round(max(0.01, float(r.get("channel_price") or r.get("sale_price") or 1.0)), 2),
      "currency": "TRY",
    }
    for r in raw_rows
    if r.get("sku")
  ]
  endpoint = "https://api.shopier.com/v1/products"
  if dry_run:
    return True, f"Shopier dry-run validated {len(items)} SKU(s).", {
      "marketplace": "shopier",
      "dry_run": True,
      "endpoint": endpoint,
      "count": len(items),
      "items": items[:50],
    }

  creds = get_channel_secret(cslug)
  tok = creds.get("bearer_token") or creds.get("api_key") or ""
  if not tok:
    msg = "Shopier Personal Access Token (API Key) required for live API check (or use inbound webhook)."
    db.update_sales_channel_sync_status(cslug, msg)
    return False, msg, {"configured": False}
  headers = {
    "Authorization": f"Bearer {tok}",
    "Accept": "application/json",
    "User-Agent": "Findix365/4.0",
  }
  try:
    resp = requests.get(endpoint, headers=headers, timeout=12, allow_redirects=False)
    if 300 <= resp.status_code < 400:
      msg = "Shopier API redirected unexpectedly; blocked by SSRF policy."
      db.update_sales_channel_sync_status(cslug, msg)
      return False, msg, {}
    ok = resp.status_code == 200
    msg = f"Shopier API verified (HTTP {resp.status_code})." if ok else f"Shopier HTTP {resp.status_code}: {resp.text[:160]}"
    db.update_sales_channel_sync_status(cslug, msg)
    return ok, msg, {"status_code": resp.status_code, "endpoint": endpoint, "sku_count": len(items)}
  except Exception as exc:
    msg = f"Shopier error: {exc}"
    db.update_sales_channel_sync_status(cslug, msg)
    return False, msg, {}


def _pick_secret(fields: dict, saved: dict, key: str) -> str:
  raw = str(fields.get(key) or "").strip()
  if raw and not raw.startswith("••••") and not raw.startswith("configured"):
    return raw
  return str(saved.get(key) or "").strip()


def _pick_field(fields: dict, saved: dict, key: str, default: str = "") -> str:
  raw = str(fields.get(key) or "").strip()
  if raw:
    return raw
  return str(saved.get(key) or default or "").strip()


def _validate_marketplace_host(raw_url: str, allowed_suffix: str, fallback: str) -> str:
  candidate = (raw_url or fallback).strip().rstrip("/")
  parsed = urllib.parse.urlparse(candidate)
  host = (parsed.hostname or "").lower()
  if parsed.scheme.lower() != "https" or not (host == allowed_suffix or host.endswith(f".{allowed_suffix}")):
    return fallback
  return candidate


def test_integration_connection(cid: str, fields: dict | None = None, saved: dict | None = None, timeout: int = 10) -> tuple[bool, str, int]:
  """Perform a real, SSRF-guarded live connectivity/auth probe for ERP, marketplace, payment, meta, and WhatsApp connectors."""
  f = fields if isinstance(fields, dict) else {}
  s = saved if isinstance(saved, dict) else {}
  clean_id = (cid or "").strip().lower()

  try:
    if clean_id == "trendyol":
      seller_id = _pick_field(f, s, "seller_id")
      api_key = _pick_secret(f, s, "api_key")
      api_secret = _pick_secret(f, s, "api_secret")
      if not seller_id or not api_key or not api_secret:
        return False, "Trendyol test needs Seller ID, API Key, and API Secret.", 0
      base_gw = _validate_marketplace_host(_pick_field(f, s, "base_url"), "trendyol.com", "https://apigw.trendyol.com")
      url = f"{base_gw}/integration/product/sellers/{urllib.parse.quote(seller_id)}/products?page=0&size=1"
      r = requests.get(url, headers=build_trendyol_headers(seller_id, api_key, api_secret), timeout=timeout, allow_redirects=False)
      ok = r.status_code == 200
      return ok, (f"Trendyol API authenticated (HTTP {r.status_code})." if ok else f"Trendyol HTTP {r.status_code}: {r.text[:140]}"), int(r.status_code)

    if clean_id == "hepsiburada":
      merchant_id = _pick_field(f, s, "seller_id")
      api_key = _pick_secret(f, s, "api_key")
      api_secret = _pick_secret(f, s, "api_secret")
      if not merchant_id or not api_key or not api_secret:
        return False, "Hepsiburada test needs Merchant ID, Service Username (API Key), and Password (API Secret).", 0
      base_gw = _validate_marketplace_host(_pick_field(f, s, "base_url"), "hepsiburada.com", "https://listing-external.hepsiburada.com")
      token = base64.b64encode(f"{api_key}:{api_secret}".encode("utf-8")).decode("ascii")
      url = f"{base_gw}/listings/merchantid/{urllib.parse.quote(merchant_id)}?limit=1"
      r = requests.get(url, headers={"Authorization": f"Basic {token}", "User-Agent": "Findix365/6.0", "Accept": "application/json"}, timeout=timeout, allow_redirects=False)
      ok = r.status_code == 200
      return ok, (f"Hepsiburada API authenticated (HTTP {r.status_code})." if ok else f"Hepsiburada HTTP {r.status_code}: {r.text[:140]}"), int(r.status_code)

    if clean_id == "n11":
      api_key = _pick_secret(f, s, "api_key")
      api_secret = _pick_secret(f, s, "api_secret")
      if not api_key or not api_secret:
        return False, "n11 test needs AppKey and AppSecret.", 0
      r = requests.get(
        "https://api.n11.com/rest/delivery/v1/shipmentCompanies",
        headers={"appkey": api_key, "appsecret": api_secret, "Accept": "application/json", "User-Agent": "Findix365/6.0"},
        timeout=timeout,
        allow_redirects=False,
      )
      ok = r.status_code == 200
      return ok, (f"n11 Seller API authenticated (HTTP {r.status_code})." if ok else f"n11 HTTP {r.status_code}: {r.text[:140]}"), int(r.status_code)

    if clean_id == "shopier":
      tok = _pick_secret(f, s, "bearer_token") or _pick_secret(f, s, "api_key")
      if not tok:
        return False, "Shopier test needs a Personal Access Token.", 0
      r = requests.get(
        "https://api.shopier.com/v1/products?limit=1",
        headers={"Authorization": f"Bearer {tok}", "Accept": "application/json", "User-Agent": "Findix365/6.0"},
        timeout=timeout,
        allow_redirects=False,
      )
      if 300 <= r.status_code < 400:
        return False, "Shopier API redirected unexpectedly; blocked by SSRF policy.", int(r.status_code)
      ok = r.status_code == 200
      return ok, (f"Shopier API verified (HTTP {r.status_code})." if ok else f"Shopier HTTP {r.status_code}: {r.text[:140]}"), int(r.status_code)

    if clean_id == "logo_erp":
      base_url = _pick_field(f, s, "base_url").rstrip("/")
      if not base_url:
        return False, "Enter a Logo Objects REST API base URL first (or use XML/CSV import in Inventory).", 0
      safe = normalize_and_validate_url(base_url)
      if not safe:
        return False, "Logo REST URL must be a valid public HTTP(S) endpoint (loopback/private blocked).", 0
      endpoint = safe if safe.lower().endswith("/items") else f"{safe}/items?limit=1"
      headers = {"Accept": "application/json", "User-Agent": "Findix365-LogoBridge/1.0"}
      tok = _pick_secret(f, s, "bearer_token") or _pick_secret(f, s, "api_key")
      if tok:
        headers["Authorization"] = tok if tok.lower().startswith("bearer ") else f"Bearer {tok}"
      r = requests.get(endpoint, headers=headers, timeout=timeout, allow_redirects=False)
      if 300 <= r.status_code < 400:
        return False, "Logo REST redirected unexpectedly; blocked by SSRF policy.", int(r.status_code)
      ok = 200 <= r.status_code < 300
      return ok, (f"Logo REST responded (HTTP {r.status_code})." if ok else f"Logo REST HTTP {r.status_code}: {r.text[:140]}"), int(r.status_code)

    if clean_id == "woocommerce":
      base_url = _pick_field(f, s, "base_url").rstrip("/")
      if not base_url:
        return False, "Enter your WooCommerce store URL first.", 0
      safe = normalize_and_validate_url(base_url)
      if not safe:
        return False, "Store URL must be a valid public HTTP(S) endpoint (loopback/private blocked).", 0
      ck = _pick_secret(f, s, "api_key")
      cs = _pick_secret(f, s, "api_secret")
      parsed = urllib.parse.urlparse(safe)
      root_url = f"{parsed.scheme}://{parsed.netloc}"
      if ck and cs:
        url = f"{root_url}/wp-json/wc/v3/system_status"
        r = requests.get(url, auth=(ck, cs), headers={"Accept": "application/json", "User-Agent": "Findix365/6.0"}, timeout=timeout, allow_redirects=False)
        ok = r.status_code == 200
        return ok, (f"WooCommerce REST API authenticated (HTTP {r.status_code})." if ok else f"WooCommerce REST HTTP {r.status_code}: {r.text[:140]}"), int(r.status_code)
      url = f"{root_url}/wp-json/wc/store/v1/products?per_page=1"
      r = requests.get(url, headers={"Accept": "application/json", "User-Agent": "Findix365/6.0"}, timeout=timeout, allow_redirects=False)
      ok = r.status_code == 200
      return ok, (f"WooCommerce Store API reachable (HTTP {r.status_code})." if ok else f"WooCommerce Store HTTP {r.status_code}: {r.text[:140]}"), int(r.status_code)

    if clean_id == "stripe":
      api_key = _pick_secret(f, s, "api_key")
      if not api_key:
        return False, "Stripe test needs a Secret Key (sk_test_... or sk_live_...).", 0
      if not (api_key.startswith("sk_test_") or api_key.startswith("sk_live_") or api_key.startswith("rk_")):
        return False, "Stripe key should start with sk_test_, sk_live_, or rk_.", 0
      r = requests.get(
        "https://api.stripe.com/v1/balance",
        auth=(api_key, ""),
        headers={"User-Agent": "Findix365/6.0"},
        timeout=timeout,
        allow_redirects=False,
      )
      ok = r.status_code == 200
      return ok, (f"Stripe API key verified (HTTP {r.status_code})." if ok else f"Stripe HTTP {r.status_code}: {r.text[:140]}"), int(r.status_code)

    if clean_id == "meta":
      pixel_id = _pick_field(f, s, "pixel_id")
      tok = _pick_secret(f, s, "bearer_token")
      if not pixel_id or not re.fullmatch(r"\d{8,20}", pixel_id):
        return False, "Enter a valid numeric Meta Pixel ID (8-20 digits).", 0
      if tok:
        url = f"https://graph.facebook.com/v20.0/{pixel_id}?fields=id,name"
        r = requests.get(url, headers={"Authorization": f"Bearer {tok}", "User-Agent": "Findix365/6.0"}, timeout=timeout, allow_redirects=False)
        ok = r.status_code == 200
        return ok, (f"Meta Graph API verified Pixel {pixel_id} (HTTP {r.status_code})." if ok else f"Meta Graph HTTP {r.status_code}: {r.text[:140]}"), int(r.status_code)
      return True, f"Meta Pixel ID {pixel_id} format validated (add Conversions API Token for live Graph API check).", 200

    if clean_id == "whatsapp":
      wa_link = _pick_field(f, s, "webhook_url")
      if not wa_link:
        return False, "Enter a WhatsApp group invite link (https://chat.whatsapp.com/...).", 0
      from src.services.team_chat import validate_wa_group_link
      ok_link, err_link = validate_wa_group_link(wa_link)
      if not ok_link:
        return False, err_link or "WhatsApp link must be https://chat.whatsapp.com/...", 0
      return True, "WhatsApp group invite link format verified.", 200

    return False, f"No live test handler available for integration '{clean_id}'.", 0
  except Exception as exc:
    return False, f"{clean_id} connection test failed: {exc}", 0
