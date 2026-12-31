"""Leads without email recovery tab mixin (deep crawl + WhatsApp outreach)."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox, ttk

from src.services.lead_scoring import calculate_lead_score
from src.services.scraper import (
    extract_emails_from_html,
    fetch_html_limited,
    find_contact_subpages,
    normalize_and_validate_url,
)
from src.services.whatsapp import wa_service
from src.ui.theme import polish_desktop_tree


class NoEmailTabMixin:
    """Identify CRM prospects lacking emails, crawl contact pages, or reach via WhatsApp."""

    def _build_no_email_tab(self, parent: ttk.Frame) -> None:
        bar = ttk.Frame(parent, padding=10)
        bar.pack(fill="x")
        ttk.Button(bar, text="Refresh List", command=self._refresh_no_email_list).pack(side="left", padx=4)
        ttk.Button(bar, text="Crawl Websites for Emails", command=self._crawl_missing_emails).pack(side="left", padx=4)
        ttk.Button(bar, text="Open WhatsApp for Selected", command=self._whatsapp_no_email_selected).pack(side="left", padx=4)

        cols = ("business_name", "phone", "website", "stage")
        self._no_email_tree = ttk.Treeview(parent, columns=cols, show="headings", height=16)
        for col, title, width in (
            ("business_name", "Business Name", 240),
            ("phone", "Phone", 150),
            ("website", "Website", 260),
            ("stage", "Stage", 120),
        ):
            self._no_email_tree.heading(col, text=title)
            self._no_email_tree.column(col, width=width, anchor="w")
        self._no_email_tree.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        polish_desktop_tree(self._no_email_tree)
        self._refresh_no_email_list()

    def _refresh_no_email_list(self) -> None:
        if not hasattr(self, "_no_email_tree"):
            return
        for cid in self._no_email_tree.get_children():
            self._no_email_tree.delete(cid)
        rows = [l for l in self.db.get_leads() if not (l.get("email") or "").strip()]
        for idx, row in enumerate(rows):
            tag = "even" if idx % 2 else "odd"
            self._no_email_tree.insert(
                "",
                "end",
                values=(row.get("business_name", ""), row.get("phone", ""), row.get("website", ""), row.get("stage", "New")),
                tags=(tag,),
            )

    def _crawl_missing_emails(self) -> None:
        candidates = [
            l for l in self.db.get_leads() if not (l.get("email") or "").strip() and (l.get("website") or "").strip()
        ]
        if not candidates:
            messagebox.showinfo("Email Finder", "No leads with a website and missing email were found.")
            return

        def worker():
            found_count = 0
            for idx, lead in enumerate(candidates, 1):
                url = normalize_and_validate_url(lead["website"])
                if not url:
                    continue
                self._set_status(f"Scanning website ({idx}/{len(candidates)}): {url}")
                resp = fetch_html_limited(url)
                if not resp:
                    continue
                emails = extract_emails_from_html(resp.text)
                if not emails:
                    for sub_url in find_contact_subpages(url, resp.text):
                        sub_resp = fetch_html_limited(sub_url)
                        if sub_resp:
                            emails.extend(extract_emails_from_html(sub_resp.text))
                            if emails:
                                break
                if emails:
                    best = emails[0]
                    new_score = calculate_lead_score(lead.get("rating", 0), best, lead.get("phone", ""), url)
                    self.db.upsert_lead({**lead, "email": best, "score": new_score})
                    found_count += 1
            self.root.after(0, lambda: (self._refresh_no_email_list(), self._load_crm_table(), self._refresh_dashboard()))
            self._set_status(f"Deep email crawl completed: recovered {found_count} email(s).")

        threading.Thread(target=worker, daemon=True).start()

    def _whatsapp_no_email_selected(self) -> None:
        sel = self._no_email_tree.selection()
        if not sel:
            messagebox.showinfo("WhatsApp", "Select a business first.")
            return
        vals = self._no_email_tree.item(sel[0], "values")
        bname, phone = vals[0], vals[1]
        digits = wa_service.clean_phone(phone)
        if not digits:
            messagebox.showwarning("WhatsApp", "No valid phone number available for this record.")
            return
        wa_service.open_link(digits, wa_service.build_message(bname))
