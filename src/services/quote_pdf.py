"""Commercial Turkish/English quote & proforma PDF generator using ReportLab + DejaVuSans."""

from __future__ import annotations

import datetime
import math
import os
import re
from xml.sax.saxutils import escape as xml_escape

from src.core.logger import get_logger
from src.services.pdf_factory import _register_fonts, _safe_hex

logger = get_logger("quote_pdf")

_CURR_SYMBOLS = {"TRY": "₺", "USD": "$", "EUR": "€"}


def _esc(val: object) -> str:
    return xml_escape(str(val if val is not None else ""))


def _esc_nl(val: object) -> str:
    return _esc(val).replace("\r\n", "\n").replace("\r", "\n").replace("\n", "<br/>")


def _fmt_money(val: object, currency: str = "TRY") -> str:
    try:
        num = float(val or 0.0)
        if not math.isfinite(num):
            num = 0.0
    except (TypeError, ValueError):
        num = 0.0
    sym = _CURR_SYMBOLS.get((currency or "TRY").upper(), currency or "₺")
    s = f"{num:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{s}\u00a0{sym}"


def generate_quote_pdf(quote: dict, profile: dict, dest_path: str) -> bool:
    """Render a commercial B2B quote PDF with company brand logo, tax IDs, VAT breakdown, and disclaimer."""
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import (
            HRFlowable,
            Image,
            Paragraph,
            SimpleDocTemplate,
            Spacer,
            Table,
            TableStyle,
        )

        font_n, font_b = _register_fonts()
        accent_hex = _safe_hex((profile or {}).get("color"), "#0891b2")
        navy = colors.HexColor("#061b3a")
        accent = colors.HexColor(accent_hex)
        muted = colors.HexColor("#475569")
        border = colors.HexColor("#cbd5e1")
        soft_bg = colors.HexColor("#f1f9fb")

        st_title = ParagraphStyle("qTitle", fontName=font_b, fontSize=18, textColor=navy, leading=22)
        st_sub = ParagraphStyle("qSub", fontName=font_n, fontSize=9, textColor=muted, leading=13)
        st_sec = ParagraphStyle("qSec", fontName=font_b, fontSize=10, textColor=navy, spaceBefore=6, spaceAfter=4)
        st_body = ParagraphStyle("qBody", fontName=font_n, fontSize=8.5, textColor=colors.HexColor("#0f172a"), leading=12, wordWrap="CJK")
        st_body_b = ParagraphStyle("qBodyB", fontName=font_b, fontSize=8.5, textColor=colors.HexColor("#0f172a"), leading=12, wordWrap="CJK")
        st_right = ParagraphStyle("qRight", fontName=font_n, fontSize=8.5, textColor=colors.HexColor("#0f172a"), leading=12, alignment=2)
        st_right_b = ParagraphStyle("qRightB", fontName=font_b, fontSize=9.5, textColor=navy, leading=13, alignment=2)
        st_legal = ParagraphStyle("qLegal", fontName=font_n, fontSize=7.3, textColor=muted, leading=10)

        parent_dir = os.path.dirname(os.path.abspath(dest_path))
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)
        tmp_path = f"{dest_path}.tmp.{os.getpid()}"

        doc = SimpleDocTemplate(
            tmp_path,
            pagesize=A4,
            leftMargin=14 * mm,
            rightMargin=14 * mm,
            topMargin=14 * mm,
            bottomMargin=16 * mm,
            title=f"Teklif {quote.get('quote_no', '')}",
        )

        comp_name = str(profile.get("display_name") or quote.get("company") or "Findix365").strip()
        store_type = str(profile.get("store_type") or "Merkez").strip()
        curr = str(quote.get("currency") or "TRY").upper()
        quote_no = str(quote.get("quote_no") or "FX-DRAFT")
        created_at = str(quote.get("created_at") or datetime.datetime.now().strftime("%Y-%m-%d"))[:10]
        valid_until = str(quote.get("valid_until") or "").strip() or "-"

        # Header with optional local brand logo
        logo_cell = Paragraph(f"<b>{_esc(comp_name)}</b><br/><font size='8' color='#0891b2'>{_esc(store_type)}</font>", st_title)
        logo_local = str(profile.get("logo_local") or "").strip()
        if logo_local and os.path.isfile(logo_local) and os.path.splitext(logo_local)[1].lower() in (".png", ".jpg", ".jpeg"):
            try:
                img = Image(logo_local, width=28 * mm, height=18 * mm, kind="proportional")
                logo_cell = Table([[img, Paragraph(f"<b>{_esc(comp_name)}</b><br/><font size='8' color='#0891b2'>{_esc(store_type)}</font>", st_body_b)]], colWidths=[31 * mm, 72 * mm])
                logo_cell.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]))
            except Exception:
                pass

        meta_html = (
            f"<b><font size='13' color='#061b3a'>TİCARİ TEKLİF</font></b><br/>"
            f"<b>Teklif No:</b> {_esc(quote_no)}<br/>"
            f"<b>Tarih:</b> {_esc(created_at)}<br/>"
            f"<b>Geçerlilik:</b> {_esc(valid_until)}<br/>"
            f"<b>Durum:</b> {_esc(quote.get('status') or 'Taslak')}"
        )
        head_tbl = Table([[logo_cell, Paragraph(meta_html, st_right)]], colWidths=[112 * mm, 70 * mm])
        head_tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))

        elems = [
            head_tbl,
            Spacer(1, 3 * mm),
            HRFlowable(width="100%", thickness=2, color=accent),
            Spacer(1, 4 * mm),
        ]

        # Seller vs Buyer info boxes
        seller_lines = [
            f"<b>{_esc(comp_name)}</b> ({_esc(store_type)})",
            _esc(profile.get("address") or "-"),
            f"Tel: {_esc(profile.get('phone') or '-')} | E-posta: {_esc(profile.get('smtp_email') or '-')}",
            f"Web: {_esc(profile.get('website') or '-')}",
        ]
        tax_bits = []
        if profile.get("tax_office"):
            tax_bits.append(f"VD: {_esc(profile['tax_office'])}")
        if profile.get("tax_id"):
            tax_bits.append(f"VKN: {_esc(profile['tax_id'])}")
        if profile.get("mersis_no"):
            tax_bits.append(f"MERSİS: {_esc(profile['mersis_no'])}")
        if tax_bits:
            seller_lines.append(" | ".join(tax_bits))

        buyer_lines = [
            f"<b>{_esc(quote.get('customer_name') or '-')}</b>",
            _esc(quote.get("customer_address") or "-"),
            f"Tel: {_esc(quote.get('customer_phone') or '-')} | E-posta: {_esc(quote.get('customer_email') or '-')}",
        ]
        if quote.get("customer_tax_id"):
            buyer_lines.append(f"VKN / TC: {_esc(quote['customer_tax_id'])}")

        parties_tbl = Table(
            [
                [Paragraph("TEKLİF VEREN FİRMA", st_sec), Paragraph("MÜŞTERİ / ALICI BİLGİLERİ", st_sec)],
                [Paragraph("<br/>".join(seller_lines), st_body), Paragraph("<br/>".join(buyer_lines), st_body)],
            ],
            colWidths=[91 * mm, 91 * mm],
        )
        parties_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), soft_bg),
            ("BOX", (0, 0), (0, -1), 0.7, border),
            ("BOX", (1, 0), (1, -1), 0.7, border),
            ("LINEBELOW", (0, 0), (-1, 0), 0.7, border),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        elems.extend([parties_tbl, Spacer(1, 5 * mm)])

        # Line items table
        hdr = [
            Paragraph("<b>Kod</b>", ParagraphStyle("th", fontName=font_b, fontSize=8, textColor=colors.white)),
            Paragraph("<b>Ürün / Hizmet</b>", ParagraphStyle("th", fontName=font_b, fontSize=8, textColor=colors.white)),
            Paragraph("<b>Miktar</b>", ParagraphStyle("thr", fontName=font_b, fontSize=8, textColor=colors.white, alignment=2)),
            Paragraph("<b>Birim Fiyat</b>", ParagraphStyle("thr", fontName=font_b, fontSize=8, textColor=colors.white, alignment=2)),
            Paragraph("<b>İsk.%</b>", ParagraphStyle("thr", fontName=font_b, fontSize=8, textColor=colors.white, alignment=2)),
            Paragraph("<b>KDV%</b>", ParagraphStyle("thr", fontName=font_b, fontSize=8, textColor=colors.white, alignment=2)),
            Paragraph("<b>Satır Toplam</b>", ParagraphStyle("thr", fontName=font_b, fontSize=8, textColor=colors.white, alignment=2)),
        ]
        rows = [hdr]
        for ln in quote.get("items") or []:
            qty = float(ln.get("qty") or 0)
            price = float(ln.get("unit_price") or 0)
            disc = float(ln.get("discount_pct") or 0)
            vat = float(ln.get("vat_rate") or 0)
            net = qty * price * (1.0 - max(0.0, min(100.0, disc)) / 100.0)
            line_tot = net * (1.0 + max(0.0, vat) / 100.0)
            rows.append([
                Paragraph(_esc(ln.get("sku") or "-"), st_body),
                Paragraph(_esc(ln.get("name") or "-"), st_body),
                Paragraph(f"{qty:g} {_esc(ln.get('unit') or 'ADET')}", st_right),
                Paragraph(_fmt_money(price, curr), st_right),
                Paragraph(f"%{disc:g}", st_right),
                Paragraph(f"%{vat:g}", st_right),
                Paragraph(_fmt_money(line_tot, curr), st_right),
            ])

        items_tbl = Table(rows, colWidths=[20 * mm, 62 * mm, 21 * mm, 24 * mm, 14 * mm, 14 * mm, 27 * mm], repeatRows=1)
        items_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), navy),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("GRID", (0, 0), (-1, -1), 0.5, border),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        elems.extend([items_tbl, Spacer(1, 4 * mm)])

        # Totals block
        tot_rows = [
            [Paragraph("Ara Toplam (KDV Hariç):", st_right), Paragraph(_fmt_money(quote.get("subtotal"), curr), st_right)],
            [Paragraph("İskonto Toplamı:", st_right), Paragraph(f"-{_fmt_money(quote.get('discount_total'), curr)}", st_right)],
            [Paragraph("KDV Toplamı:", st_right), Paragraph(_fmt_money(quote.get("vat_total"), curr), st_right)],
            [Paragraph("<b>GENEL TOPLAM:</b>", st_right_b), Paragraph(f"<b>{_fmt_money(quote.get('grand_total'), curr)}</b>", st_right_b)],
        ]
        tot_tbl = Table(tot_rows, colWidths=[46 * mm, 32 * mm])
        tot_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 3), (-1, 3), soft_bg),
            ("LINEABOVE", (0, 3), (-1, 3), 1.2, accent),
            ("BOX", (0, 0), (-1, -1), 0.7, border),
            ("LEFTPADDING", (0, 0), (-1, -1), 7),
            ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        wrap_tot = Table([["", tot_tbl]], colWidths=[104 * mm, 78 * mm])
        wrap_tot.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
        elems.extend([wrap_tot, Spacer(1, 5 * mm)])

        # Terms, IBAN & Signatures
        terms_bits = []
        if quote.get("payment_terms"):
            terms_bits.append(f"<b>Ödeme &amp; Teslim Şartları:</b> {_esc_nl(quote['payment_terms'])}")
        if profile.get("iban"):
            terms_bits.append(f"<b>Banka / IBAN:</b> {_esc(profile['iban'])}")
        if quote.get("notes"):
            terms_bits.append(f"<b>Açıklama:</b> {_esc_nl(quote['notes'])}")
        if terms_bits:
            elems.append(Paragraph("<br/>".join(terms_bits), st_body))
            elems.append(Spacer(1, 6 * mm))

        sig_tbl = Table(
            [
                [Paragraph("<b>TEKLİF VEREN (KAŞE / İMZA)</b>", st_body_b), Paragraph("<b>MÜŞTERİ ONAYI (KAŞE / İMZA)</b>", st_body_b)],
                [Paragraph(f"<br/><br/>{_esc(profile.get('signature_title') or comp_name)}", st_sub), Paragraph("<br/><br/>Ad Soyad / Tarih / İmza", st_sub)],
            ],
            colWidths=[91 * mm, 91 * mm],
        )
        sig_tbl.setStyle(TableStyle([
            ("BOX", (0, 0), (0, -1), 0.6, border),
            ("BOX", (1, 0), (1, -1), 0.6, border),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ]))
        elems.extend([
            sig_tbl,
            Spacer(1, 5 * mm),
            HRFlowable(width="100%", thickness=0.6, color=border),
            Spacer(1, 2 * mm),
            Paragraph(
                "Ticari Bilgilendirme: Bu belge bilgilendirme ve ticari teklif (proforma) amaçlıdır; "
                "213 sayılı VUK kapsamında resmi GİB e-Fatura veya e-Arşiv mali fatura yerine geçmez. "
                "Fiyatlar belirtilen geçerlilik tarihine kadar opsiyonludur.",
                st_legal,
            ),
        ])

        doc.build(elems)
        if os.path.isfile(tmp_path) and os.path.getsize(tmp_path) > 500:
            os.replace(tmp_path, dest_path)
            return True
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass
        return False
    except Exception as exc:
        logger.error("Quote PDF generation failed: %s", exc, exc_info=True)
        try:
            if "tmp_path" in locals() and os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass
        return False
