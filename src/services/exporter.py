import csv
import json
import re

from src.core.logger import get_logger

logger = get_logger("exporter")

_URL_PATTERN = re.compile(r"^(https?://|www\.)[^\s\"'<>]+$", re.IGNORECASE)
_UNSAFE_PREFIXES = ("=", "@", "\t", "\r")
_PHONE_LIKE = re.compile(r"^[+\-]\d[\d\s()\-]{6,}$")


def _escape_vcard_val(val: object) -> str:
  text = str(val or "").replace("\r\n", "\n").replace("\r", "\n").strip()
  text = text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
  return text.replace("\n", "\\n")


def _sanitize_excel_cell(val: object) -> object:
  """
  Neutralize Excel formula injection (=CMD, @SUM, +CMD, -CMD).
  Preserves international phone numbers (+1..., +44...) and wraps valid URLs
  in safe HYPERLINK formulas.
  """
  if val is None or isinstance(val, (int, float, bool)):
    return val

  raw = str(val)
  stripped = raw.strip()
  if not stripped:
    return ""

  if _URL_PATTERN.match(stripped):
    url = stripped if stripped.lower().startswith("http") else f"https://{stripped}"
    safe_url = url.replace('"', '""')
    safe_label = stripped.replace('"', '""')
    return f'=HYPERLINK("{safe_url}", "{safe_label}")'

  if stripped.startswith(_UNSAFE_PREFIXES):
    return f"'{raw}"

  if stripped.startswith(("+", "-")) and not _PHONE_LIKE.match(stripped):
    return f"'{raw}"

  return raw


def _sanitize_csv_cell(val: object) -> str:
  text = str(val or "").strip()
  if not text:
    return ""
  if text[0] in ("=", "+", "-", "@", "\t", "\r"):
    return f"'{text}"
  return text


class ExporterService:
  @staticmethod
  def export_to_excel(path: str, data: list, columns: list) -> tuple[bool, str]:
    """Export table rows to Excel while neutralizing spreadsheet formula injection."""
    try:
      import pandas as pd
      processed_data = [
        [_sanitize_excel_cell(val) for val in row]
        for row in data
      ]
      pd.DataFrame(processed_data, columns=columns).to_excel(path, index=False)
      return True, f"Excel exported:\n{path}"
    except Exception as exc:
      logger.error("Excel export error: %s", exc)
      return False, str(exc)

  @staticmethod
  def import_from_excel(path: str):
    """Read an Excel workbook into a DataFrame with empty strings for NaN cells."""
    try:
      import pandas as pd
      df = pd.read_excel(path).fillna("")
      return True, df
    except Exception as exc:
      logger.error("Excel import error: %s", exc)
      return False, str(exc)

  @staticmethod
  def export_ads_csv(path: str, emails: list[dict]) -> tuple[bool, str]:
    """Export a Google Ads Customer Match compatible CSV file."""
    try:
      written = 0
      with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Email Address"])
        for m in emails:
          raw_mail = str(m.get("Email", "")).strip()
          if "@" not in raw_mail:
            continue
          writer.writerow([_sanitize_csv_cell(raw_mail)])
          written += 1
      return (
        True,
        f"Saved {written} email addresses.\n\n"
        "Google Ads -> Tools -> Audience Manager -> Customer List -> Upload CSV",
      )
    except Exception as exc:
      logger.error("Ads CSV export error: %s", exc)
      return False, str(exc)

  @staticmethod
  def export_crm_csv(path: str, rows: list, columns: list) -> tuple[bool, str]:
    """Export full CRM rows as UTF-8-SIG CSV with formula-injection neutralization."""
    try:
      with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow([str(c) for c in columns])
        for row in rows:
          writer.writerow([_sanitize_csv_cell(val) for val in row])
      return True, f"CSV exported ({len(rows)} row(s)): {path}"
    except Exception as exc:
      logger.error("CRM CSV export error: %s", exc)
      return False, str(exc)

  @staticmethod
  def export_crm_json(path: str, bundle: dict) -> tuple[bool, str]:
    """Write a formatted portable JSON snapshot of CRM data."""
    try:
      with open(path, "w", encoding="utf-8") as f:
        json.dump(bundle, f, ensure_ascii=False, indent=2, default=str)
      return True, f"JSON snapshot exported: {path}"
    except Exception as exc:
      logger.error("JSON export error: %s", exc)
      return False, str(exc)

  @staticmethod
  def export_contacts_vcf(path: str, leads: list[dict]) -> tuple[bool, str]:
    """Export CRM leads as standard vCard 3.0 (.vcf) entries for phone/desktop contacts."""
    try:
      cards: list[str] = []
      for lead in leads:
        name = str(lead.get("business_name") or "").strip()
        if not name:
          continue
        lines = [
          "BEGIN:VCARD",
          "VERSION:3.0",
          f"FN:{_escape_vcard_val(name)}",
          f"ORG:{_escape_vcard_val(name)}",
        ]
        phone = str(lead.get("phone") or "").strip()
        email_addr = str(lead.get("email") or "").strip()
        website = str(lead.get("website") or "").strip()
        address = str(lead.get("address") or "").strip()
        notes = str(lead.get("notes") or "").strip()
        stage = str(lead.get("stage") or "").strip()
        if phone:
          lines.append(f"TEL;TYPE=WORK,VOICE:{_escape_vcard_val(phone)}")
        if email_addr:
          lines.append(f"EMAIL;TYPE=PREF,INTERNET:{_escape_vcard_val(email_addr)}")
        if website:
          clean_url = str(website).replace("\r", "").replace("\n", "").strip()
          lines.append(f"URL:{_escape_vcard_val(clean_url)}")
        if address:
          lines.append(f"ADR;TYPE=WORK:;;{_escape_vcard_val(address)};;;;")
        note_parts = [p for p in (f"Stage: {stage}" if stage else "", notes) if p]
        if note_parts:
          lines.append(f"NOTE:{_escape_vcard_val(' | '.join(note_parts))}")
        lines.append("END:VCARD")
        cards.append("\r\n".join(lines))

      content = "\r\n".join(cards) + ("\r\n" if cards else "")
      with open(path, "w", encoding="utf-8") as f:
        f.write(content)
      return True, f"Exported {len(cards)} vCard contact(s): {path}"
    except Exception as exc:
      logger.error("vCard export error: %s", exc)
      return False, str(exc)

  @staticmethod
  def export_logo_xml(path: str, logo_items: list[dict]) -> tuple[bool, str]:
    """Export inventory items in Logo Tiger 3 / GO 3 compatible ITEMS XML structure."""
    try:
      from xml.sax.saxutils import escape as xml_escape

      lines = ['<?xml version="1.0" encoding="utf-8"?>', "<ITEMS>"]
      for it in logo_items or []:
        code = xml_escape(str(it.get("code") or it.get("sku") or "").strip())
        name = xml_escape(str(it.get("name") or "").strip())
        if not code or not name:
          continue
        lines.extend([
          '  <ITEM DBOP="INS">',
          f"    <CARD_TYPE>{int(it.get('cardType', 1) or 1)}</CARD_TYPE>",
          f"    <CODE>{code}</CODE>",
          f"    <NAME>{name}</NAME>",
          f"    <UNITSET_CODE>{xml_escape(str(it.get('unitCode') or 'ADET'))}</UNITSET_CODE>",
          f"    <PRODUCER_CODE>{xml_escape(str(it.get('producerCode') or ''))}</PRODUCER_CODE>",
          f"    <AUXIL_CODE>{xml_escape(str(it.get('specCode') or ''))}</AUXIL_CODE>",
          f"    <GROUP_CODE>{xml_escape(str(it.get('stGrpCode') or ''))}</GROUP_CODE>",
          f"    <VAT>{int(float(it.get('vat', 20) or 20))}</VAT>",
          f"    <ONHAND>{int(float(it.get('onHand', 0) or 0))}</ONHAND>",
          f"    <SALE_PRICE>{float(it.get('salePrice', 0) or 0):.2f}</SALE_PRICE>",
          "  </ITEM>",
        ])
      lines.append("</ITEMS>")
      with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
      return True, f"Exported {len(logo_items or [])} Logo XML item(s): {path}"
    except Exception as exc:
      logger.error("Logo XML export error: %s", exc)
      return False, str(exc)
