import csv
import re
import pandas as pd

from src.core.logger import get_logger

logger = get_logger("exporter")

_URL_PATTERN = re.compile(r"^(https?://|www\.)[^\s\"'<>]+$", re.IGNORECASE)
_UNSAFE_PREFIXES = ("=", "@", "\t", "\r")
_PHONE_LIKE = re.compile(r"^[+\-]\d[\d\s()\-]{6,}$")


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
