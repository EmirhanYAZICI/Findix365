"""
src/services/pdf_factory.py
---------------------------
Corporate PDF competitor analysis report generator.
- Brand-colored header and numbered footer on every page.
- Unicode-safe DejaVuSans fonts (Helvetica fallback).
- Full XML escaping (&, <, >) for ReportLab Paragraph flowables.
"""
from __future__ import annotations

import datetime
import os
import re
from xml.sax.saxutils import escape as xml_escape

from src.core.logger import get_logger
from src.core.paths import get_resource_path

logger = get_logger(__name__)

_REGISTERED_FONTS: tuple[str, str] | None = None
_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _esc(val: object) -> str:
  return xml_escape(str(val if val is not None else ""))


def _safe_hex(color_str: object, fallback: str = "#1a1a2e") -> str:
  raw = str(color_str or "").strip()
  if not raw.startswith("#") and len(raw) == 6:
    raw = f"#{raw}"
  return raw if _HEX_COLOR_RE.match(raw) else fallback


def _register_fonts() -> tuple[str, str]:
  """Register Unicode-compatible DejaVuSans font family once in ReportLab (thread-safe)."""
  global _REGISTERED_FONTS
  if _REGISTERED_FONTS is not None:
    return _REGISTERED_FONTS

  import threading
  from reportlab.pdfbase import pdfmetrics
  from reportlab.pdfbase.ttfonts import TTFont

  lock = globals().setdefault("_FONT_LOCK", threading.Lock())
  with lock:
    if _REGISTERED_FONTS is not None:
      return _REGISTERED_FONTS
    normal_path = get_resource_path(os.path.join("assets", "fonts", "DejaVuSans.ttf"))
    bold_path   = get_resource_path(os.path.join("assets", "fonts", "DejaVuSans-Bold.ttf"))

    if os.path.exists(normal_path) and os.path.exists(bold_path):
      pdfmetrics.registerFont(TTFont("DejaVuSans", normal_path))
      pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", bold_path))
      pdfmetrics.registerFontFamily(
        "DejaVuSans",
        normal="DejaVuSans",
        bold="DejaVuSans-Bold",
        italic="DejaVuSans",
        boldItalic="DejaVuSans-Bold",
      )
      logger.info("Registered DejaVuSans font family for PDF export.")
      _REGISTERED_FONTS = ("DejaVuSans", "DejaVuSans-Bold")
    else:
      logger.warning(
        "DejaVuSans fonts not found (%s); using Helvetica.",
        normal_path,
      )
      _REGISTERED_FONTS = ("Helvetica", "Helvetica-Bold")
  return _REGISTERED_FONTS


def generate_competitor_pdf(
  items: list[dict],
  city: str,
  profile: dict,
  output_path: str,
) -> bool:
  """Generate a formatted competitor intelligence PDF and write it to `output_path`."""
  try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import (
      BaseDocTemplate,
      Frame,
      HRFlowable,
      PageTemplate,
      Paragraph,
      Spacer,
      Table,
      TableStyle,
    )

    FONT_N, FONT_B = _register_fonts()
    brand_color = colors.HexColor(_safe_hex(profile.get("color"), "#1a1a2e"))
    company_name = str(profile.get("display_name") or "Corporate Report")
    city_title = str(city or "General").title()
    year = datetime.date.today().year
    date_str = datetime.date.today().strftime("%Y-%m-%d")
    page_width, page_height = A4

    def _draw_page(canvas, doc):
      canvas.saveState()

      canvas.setFillColor(brand_color)
      canvas.rect(0, page_height - 2.2 * cm, page_width, 2.2 * cm, fill=1, stroke=0)

      canvas.setFillColor(colors.white)
      canvas.setFont(FONT_B, 13)
      canvas.drawString(
        1.5 * cm,
        page_height - 1.4 * cm,
        f"Competitor Analysis Report - {company_name}",
      )

      canvas.setFont(FONT_N, 8)
      canvas.drawRightString(
        page_width - 1.5 * cm,
        page_height - 1.4 * cm,
        f"{city_title} Market | {date_str}",
      )

      canvas.setStrokeColor(colors.HexColor("#cccccc"))
      canvas.line(1.5 * cm, 1.4 * cm, page_width - 1.5 * cm, 1.4 * cm)

      canvas.setFillColor(colors.HexColor("#888888"))
      canvas.setFont(FONT_N, 8)
      canvas.drawString(1.5 * cm, 0.7 * cm, f"(c) {year} {company_name}")
      canvas.drawRightString(page_width - 1.5 * cm, 0.7 * cm, f"Page {doc.page}")
      canvas.restoreState()

    doc = BaseDocTemplate(
      output_path,
      pagesize=A4,
      topMargin=3.0 * cm,
      bottomMargin=2.0 * cm,
      leftMargin=1.5 * cm,
      rightMargin=1.5 * cm,
    )
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="normal")
    doc.addPageTemplates([PageTemplate(id="main", frames=frame, onPage=_draw_page)])

    def st(name: str, **kw) -> ParagraphStyle:
      return ParagraphStyle(name, **kw)

    ST_TITLE   = st("title",   fontName=FONT_B, fontSize=18, textColor=brand_color, spaceAfter=4)
    ST_SUB     = st("sub",     fontName=FONT_N, fontSize=10, textColor=colors.HexColor("#777777"), spaceAfter=14)
    ST_COMPANY = st("company", fontName=FONT_B, fontSize=12, textColor=colors.HexColor("#1a1a2e"), spaceAfter=6)
    ST_NORMAL  = st("normal",  fontName=FONT_N, fontSize=10, textColor=colors.HexColor("#444444"), spaceAfter=4, leading=16)
    ST_POS     = st("pos",     fontName=FONT_B, fontSize=10, textColor=colors.HexColor("#1b5e20"), spaceAfter=3)
    ST_NEG     = st("neg",     fontName=FONT_B, fontSize=10, textColor=colors.HexColor("#b71c1c"), spaceAfter=3)
    ST_TBL_LBL = st("tbllbl",  fontName=FONT_B, fontSize=9,  textColor=colors.HexColor("#333333"))

    elems = []
    elems.append(Paragraph("Competitor Intelligence Report", ST_TITLE))
    elems.append(Paragraph(f"{_esc(company_name)} - {_esc(city_title)} Market - {_esc(date_str)}", ST_SUB))
    elems.append(HRFlowable(width="100%", thickness=2, color=brand_color))
    elems.append(Spacer(1, 0.5 * cm))

    summary_rows = [["Competitor", "Rating", "Source / Reviews", "Risk Level"]]
    for v in items:
      rating_val = float(v.get("rating", 0) or 0)
      rating_str = f"{rating_val:.1f}" if rating_val > 0 else "?"
      risk = "High" if 0 < rating_val < 3 else ("Medium" if 0 < rating_val < 4 else "Low")
      summary_rows.append([
        str(v.get("company", "?")),
        rating_str,
        str(v.get("review_count", "?")),
        risk,
      ])

    summary_table = Table(summary_rows, colWidths=[6.5 * cm, 2.5 * cm, 3 * cm, 3 * cm])
    summary_table.setStyle(TableStyle([
      ("BACKGROUND",    (0, 0), (-1, 0), brand_color),
      ("TEXTCOLOR",     (0, 0), (-1, 0), colors.white),
      ("FONTNAME",      (0, 0), (-1, 0), FONT_B),
      ("FONTNAME",      (0, 1), (-1, -1), FONT_N),
      ("FONTSIZE",      (0, 0), (-1, -1), 9),
      ("ALIGN",         (1, 0), (-1, -1), "CENTER"),
      ("ROWBACKGROUNDS",(0, 1), (-1, -1), [colors.HexColor("#f9f9f9"), colors.white]),
      ("GRID",          (0, 0), (-1, -1), 0.5, colors.HexColor("#dddddd")),
      ("TOPPADDING",    (0, 0), (-1, -1), 6),
      ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))

    elems.append(Paragraph("Market Summary", ST_COMPANY))
    elems.append(summary_table)
    elems.append(Spacer(1, 0.6 * cm))
    elems.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#eeeeee")))
    elems.append(Spacer(1, 0.4 * cm))

    for v in items:
      rating_val = float(v.get("rating", 0) or 0)
      elems.append(Paragraph(_esc(v.get("company", "?")), ST_COMPANY))

      tbl_data = [
        [Paragraph("Score / Rating", ST_TBL_LBL), f"{rating_val:.1f}" if rating_val > 0 else "Unknown"],
        [Paragraph("Source / Reviews", ST_TBL_LBL), str(v.get("review_count", "?"))],
        [Paragraph("Address",        ST_TBL_LBL), Paragraph(_esc(v.get("address", "Unknown")), ST_NORMAL)],
        [Paragraph("Website",        ST_TBL_LBL), Paragraph(_esc(v.get("website") or "None"), ST_NORMAL)],
      ]
      t = Table(tbl_data, colWidths=[4 * cm, 11.5 * cm])
      t.setStyle(TableStyle([
        ("BACKGROUND",    (0, 0), (0, -1), colors.HexColor("#f5f5f5")),
        ("FONTNAME",      (1, 0), (1, -1), FONT_N),
        ("FONTSIZE",      (0, 0), (-1, -1), 9),
        ("GRID",          (0, 0), (-1, -1), 0.5, colors.HexColor("#dddddd")),
        ("TOPPADDING",    (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
      ]))
      elems.append(t)
      elems.append(Spacer(1, 0.3 * cm))

      if v.get("strengths"):
        elems.append(Paragraph("Strengths:", ST_POS))
        for pp in v["strengths"]:
          elems.append(Paragraph(f"- {_esc(pp)}", ST_NORMAL))

      if v.get("weaknesses"):
        elems.append(Paragraph("Weaknesses (Opportunity Areas):", ST_NEG))
        for n in v["weaknesses"]:
          elems.append(Paragraph(f"- {_esc(n)}", ST_NORMAL))
      else:
        elems.append(Paragraph(
          "No major gaps detected - differentiate through response speed and service quality.",
          ST_NORMAL,
        ))

      elems.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#eeeeee")))
      elems.append(Spacer(1, 0.5 * cm))

    doc.build(elems)
    logger.info("PDF report created: %s", output_path)
    return True

  except Exception as exc:
    logger.error("PDF generation error: %s", exc, exc_info=True)
    return False
