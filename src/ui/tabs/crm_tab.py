"""CRM pipeline tab mixin for fallback Tkinter desktop mode."""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from src.core import config as app_config
from src.services.exporter import ExporterService
from src.services.lead_scoring import calculate_lead_score
from src.services.map_server import map_server
from src.services.whatsapp import wa_service
from src.ui.theme import polish_desktop_tree

CRM_STAGES = ["New", "Interested", "In Discussion", "Proposal Sent", "Follow-Up", "Won", "Lost"]


class CRMTabMixin:
    """CRM table, stage management, Excel import/export, and OpenFreeMap integration."""

    def _build_crm_tab(self, parent: ttk.Frame) -> None:
        bar = ttk.Frame(parent, padding=(10, 8))
        bar.pack(fill="x")

        ttk.Label(bar, text="Filter Stage:").pack(side="left", padx=(0, 6))
        self._crm_stage_filter = tk.StringVar(value="All")
        cb = ttk.Combobox(
            bar,
            textvariable=self._crm_stage_filter,
            values=["All"] + CRM_STAGES,
            state="readonly",
            width=16,
        )
        cb.pack(side="left", padx=(0, 10))
        cb.bind("<<ComboboxSelected>>", lambda _e: self._load_crm_table())

        ttk.Label(bar, text="Search:").pack(side="left", padx=(0, 6))
        self._crm_search_var = tk.StringVar()
        self._crm_search_var.trace_add("write", lambda *_a: self._load_crm_table())
        ttk.Entry(bar, textvariable=self._crm_search_var, width=26).pack(side="left", padx=(0, 10))

        ttk.Button(bar, text="+ Add Lead", command=self._crm_add_dialog).pack(side="left", padx=3)
        ttk.Button(bar, text="Update Stage", command=self._crm_change_stage_dialog).pack(side="left", padx=3)
        ttk.Button(bar, text="WhatsApp", command=self._crm_open_whatsapp).pack(side="left", padx=3)
        ttk.Button(bar, text="Show on Map", command=self._crm_focus_map).pack(side="left", padx=3)
        ttk.Button(bar, text="Import Excel", command=self._crm_import_excel).pack(side="left", padx=3)
        ttk.Button(bar, text="Export Excel", command=self._crm_export_excel).pack(side="left", padx=3)
        ttk.Button(bar, text="Delete", command=self._crm_delete_selected).pack(side="right", padx=3)

        cols = ("business_name", "stage", "score", "email", "phone", "website", "notes")
        self._crm_tree = ttk.Treeview(parent, columns=cols, show="headings", height=16)
        for col, title, width in (
            ("business_name", "Business Name", 220),
            ("stage", "Stage", 110),
            ("score", "Score", 65),
            ("email", "Email", 190),
            ("phone", "Phone", 130),
            ("website", "Website", 170),
            ("notes", "Notes", 240),
        ):
            self._crm_tree.heading(col, text=title)
            self._crm_tree.column(col, width=width, anchor="w" if col != "score" else "center")
        self._crm_tree.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        polish_desktop_tree(self._crm_tree)
        self._load_crm_table()

    def _load_crm_table(self) -> None:
        if not hasattr(self, "_crm_tree"):
            return
        for row_id in self._crm_tree.get_children():
            self._crm_tree.delete(row_id)
        leads = self.db.get_leads()
        self.crm_leads = leads
        st_filter = self._crm_stage_filter.get() if hasattr(self, "_crm_stage_filter") else "All"
        q = self._crm_search_var.get().strip().lower() if hasattr(self, "_crm_search_var") else ""

        idx = 0
        for row in leads:
            if st_filter != "All" and (row.get("stage") or "New") != st_filter:
                continue
            hay = f"{row.get('business_name','')} {row.get('email','')} {row.get('website','')} {row.get('notes','')}".lower()
            if q and q not in hay:
                continue
            tag = "even" if idx % 2 else "odd"
            self._crm_tree.insert(
                "",
                "end",
                values=(
                    row.get("business_name", ""),
                    row.get("stage", "New"),
                    row.get("score", 0),
                    row.get("email", ""),
                    row.get("phone", ""),
                    row.get("website", ""),
                    row.get("notes", ""),
                ),
                tags=(tag,),
            )
            idx += 1

    def _selected_crm_name(self) -> str | None:
        sel = self._crm_tree.selection()
        if not sel:
            return None
        vals = self._crm_tree.item(sel[0], "values")
        return vals[0] if vals else None

    def _crm_add_dialog(self) -> None:
        bname = simpledialog.askstring("Add CRM Lead", "Business Name:")
        if not bname or not bname.strip():
            return
        email = simpledialog.askstring("Add CRM Lead", "Email Address (optional):") or ""
        phone = simpledialog.askstring("Add CRM Lead", "Phone Number (optional):") or ""
        website = simpledialog.askstring("Add CRM Lead", "Website URL (optional):") or ""
        address = simpledialog.askstring("Add CRM Lead", "Address (optional):") or ""
        score = calculate_lead_score(0, email, phone, website)
        self.db.upsert_lead(
            {
                "business_name": bname.strip(),
                "email": email.strip(),
                "phone": phone.strip(),
                "website": website.strip(),
                "address": address.strip(),
                "score": score,
                "stage": "New",
                "company": app_config.ACTIVE_COMPANY,
            }
        )
        self._load_crm_table()
        self._refresh_dashboard()

    def _crm_change_stage_dialog(self) -> None:
        bname = self._selected_crm_name()
        if not bname:
            messagebox.showinfo("CRM", "Select a lead row first.")
            return
        stage = simpledialog.askstring("Update Stage", f"Enter stage ({', '.join(CRM_STAGES)}):")
        if not stage or stage.strip() not in CRM_STAGES:
            return
        self.db.update_crm_stage(bname, stage.strip())
        self.db.log_timeline(bname, "STAGE_CHANGE", f"Moved to {stage.strip()}")
        self._load_crm_table()
        self._refresh_dashboard()

    def _crm_open_whatsapp(self) -> None:
        bname = self._selected_crm_name()
        if not bname:
            messagebox.showinfo("CRM", "Select a lead row first.")
            return
        lead = next((l for l in self.crm_leads if l.get("business_name") == bname), None)
        if not lead:
            return
        digits = wa_service.clean_phone(lead.get("phone", ""))
        if not digits:
            messagebox.showwarning("WhatsApp", "Selected lead does not have a valid phone number.")
            return
        msg = wa_service.build_message(bname)
        wa_service.open_link(digits, msg)

    def _crm_focus_map(self) -> None:
        bname = self._selected_crm_name()
        if not bname:
            map_server.open_in_browser(mode="crm")
            return
        lead = next((l for l in self.crm_leads if l.get("business_name") == bname), None)
        lat = lead.get("lat") if lead else None
        lng = lead.get("lng") if lead else None
        map_server.open_in_browser(mode="crm", focus_name=bname, lat=lat, lng=lng)

    def _crm_import_excel(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("Excel Files", "*.xlsx")])
        if not path:
            return
        ok, df_or_err = ExporterService.import_from_excel(path)
        if not ok:
            messagebox.showerror("Import Error", f"Failed to import Excel file:\n{df_or_err}")
            return
        col_aliases = {
            "business name": "business_name",
            "business_name": "business_name",
            "company": "business_name",
            "name": "business_name",
            "stage": "stage",
            "score": "score",
            "email": "email",
            "phone": "phone",
            "website": "website",
            "address": "address",
            "notes": "notes",
            "rating": "rating",
        }
        records = df_or_err.to_dict(orient="records") if hasattr(df_or_err, "to_dict") else list(df_or_err)
        imported = 0
        for raw_row in records:
            item = {
                col_aliases.get(str(k).strip().lower(), str(k).strip().lower()): v
                for k, v in raw_row.items()
            }
            bname = str(item.get("business_name") or "").strip()
            if bname:
                self.db.upsert_lead({**item, "business_name": bname, "company": app_config.ACTIVE_COMPANY})
                imported += 1
        self._load_crm_table()
        self._refresh_dashboard()
        messagebox.showinfo("Import", f"Imported {imported} lead records.")

    def _crm_export_excel(self) -> None:
        leads = self.db.get_leads()
        if not leads:
            messagebox.showinfo("Export", "No CRM leads to export.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel Workbook", "*.xlsx")])
        if not path:
            return
        col_map = [
            ("Business Name", "business_name"),
            ("Stage", "stage"),
            ("Score", "score"),
            ("Email", "email"),
            ("Phone", "phone"),
            ("Website", "website"),
            ("Address", "address"),
            ("Notes", "notes"),
        ]
        headers = [hdr for hdr, _k in col_map]
        rows = [[lead.get(key, "") for _hdr, key in col_map] for lead in leads]
        ok, msg = ExporterService.export_to_excel(path, rows, headers)
        messagebox.showinfo("Export Excel", msg if ok else f"Error: {msg}")

    def _crm_delete_selected(self) -> None:
        bname = self._selected_crm_name()
        if not bname:
            return
        if messagebox.askyesno("Delete Lead", f"Delete '{bname}' from local CRM?"):
            self.db.delete_lead(bname)
            self._load_crm_table()
            self._refresh_dashboard()
