"""Mail outreach & queue tab mixin for fallback Tkinter desktop mode."""

from __future__ import annotations

import re
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from src.core import config as app_config
from src.services.mailer import MailerService
from src.services.outbox_queue import analyze_spam_risk, outbox_manager
from src.services.templates import MAIL_FORMATS, SECTOR_TEMPLATES, build_plain_text_template

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def _is_valid_email(addr: str) -> bool:
    """Return True if an email string looks structurally valid."""
    return bool(EMAIL_RE.match((addr or "").strip()))


class MailTabMixin:
    """Compose B2B outreach, check spam risk, send test mails, or queue batch delivery."""

    def _build_mail_tab(self, parent: ttk.Frame) -> None:
        ctrl = ttk.LabelFrame(parent, text="Campaign Configuration", padding=10)
        ctrl.pack(fill="x", padx=10, pady=8)

        ttk.Label(ctrl, text="Sector Template:").grid(row=0, column=0, sticky="w", padx=(0, 6))
        self._mail_sector_var = tk.StringVar(value="general")
        sec_cb = ttk.Combobox(
            ctrl,
            textvariable=self._mail_sector_var,
            values=list(SECTOR_TEMPLATES.keys()),
            state="readonly",
            width=20,
        )
        sec_cb.grid(row=0, column=1, sticky="w", padx=4)
        sec_cb.bind("<<ComboboxSelected>>", lambda _e: self._load_selected_mail_template())

        ttk.Label(ctrl, text="Format:").grid(row=0, column=2, sticky="e", padx=6)
        self._mail_format_var = tk.StringVar(value=app_config.active_profile().get("default_mail_format", "clean_logo"))
        ttk.Combobox(ctrl, textvariable=self._mail_format_var, values=list(MAIL_FORMATS), state="readonly", width=14).grid(
            row=0, column=3, sticky="w", padx=4
        )

        self._mail_attach_logo = tk.BooleanVar(value=True)
        ttk.Checkbutton(ctrl, text="Attach Logo", variable=self._mail_attach_logo).grid(row=0, column=4, padx=10)

        ttk.Label(ctrl, text="Subject:").grid(row=1, column=0, sticky="w", pady=(8, 0))
        self._mail_subject_var = tk.StringVar()
        ttk.Entry(ctrl, textvariable=self._mail_subject_var, width=54).grid(row=1, column=1, columnspan=4, sticky="ew", pady=(8, 0))
        ctrl.columnconfigure(1, weight=1)

        body_box = ttk.LabelFrame(parent, text="Email Body ({business_name} & Spintax {a|b})", padding=10)
        body_box.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        self._mail_body = tk.Text(body_box, height=14, wrap="word")
        self._mail_body.pack(fill="both", expand=True)
        self._load_selected_mail_template()

        actions = ttk.Frame(parent, padding=(10, 0, 10, 10))
        actions.pack(fill="x")
        ttk.Button(actions, text="Check Spam Risk", command=self._check_mail_spam).pack(side="left", padx=4)
        ttk.Button(actions, text="Send Test Email", command=self._send_test_mail).pack(side="left", padx=4)
        ttk.Button(actions, text="Enqueue Eligible CRM Leads", command=self._enqueue_crm_leads).pack(side="left", padx=4)
        ttk.Button(actions, text="Start Bulk Send", command=self._start_bulk_mail).pack(side="left", padx=4)
        ttk.Button(actions, text="Stop", command=self._stop_bulk_mail).pack(side="left", padx=4)

    def _load_selected_mail_template(self) -> None:
        sec = self._mail_sector_var.get()
        tpl = SECTOR_TEMPLATES.get(sec, SECTOR_TEMPLATES["general"])
        text = build_plain_text_template("{business_name}", tpl, app_config.active_profile())
        self._mail_body.delete("1.0", "end")
        self._mail_body.insert("1.0", text)

    def _check_mail_spam(self) -> None:
        res = analyze_spam_risk(self._mail_subject_var.get(), self._mail_body.get("1.0", "end"))
        warnings = "\n".join(f"- {w}" for w in res.get("warnings", [])) or "No spam triggers found."
        messagebox.showinfo(
            "Spam Risk Analysis",
            f"Risk Level: {res.get('level', 'Low')} (Risk Score: {res.get('risk_score', 0)}/100)\n\n{warnings}",
        )

    def _send_test_mail(self) -> None:
        prof = app_config.active_profile()
        if not prof.get("smtp_email") or not prof.get("smtp_password"):
            messagebox.showwarning("SMTP", "Configure SMTP email and password in Settings (.env) first.")
            return
        body_txt = self._mail_body.get("1.0", "end").strip()
        ok, msg = MailerService().send_test_email(
            sender=prof["smtp_email"],
            password=prof["smtp_password"],
            mail_format=self._mail_format_var.get(),
            attach_logo=self._mail_attach_logo.get(),
            custom_plain_text=body_txt or None,
        )
        messagebox.showinfo("Test Email", msg if ok else f"Failed: {msg}")

    def _enqueue_crm_leads(self) -> None:
        leads = [l for l in self.db.get_leads() if _is_valid_email(l.get("email", ""))]
        if not leads:
            messagebox.showinfo("Outbox Queue", "No CRM leads with valid email addresses found.")
            return
        res = outbox_manager.enqueue_targets(
            {
                "targets": leads,
                "subject": self._mail_subject_var.get().strip(),
                "text": self._mail_body.get("1.0", "end").strip(),
                "format": self._mail_format_var.get(),
                "attach_logo": self._mail_attach_logo.get(),
                "personalize": True,
            }
        )
        added_cnt = (res.get("added_report") or {}).get("added", 0)
        skipped_cnt = sum((res.get("added_report") or {}).get(k, 0) for k in ("skipped_cooldown", "skipped_duplicate", "skipped_bounced", "skipped_invalid"))
        messagebox.showinfo("Outbox Queue", f"Enqueued {added_cnt} messages (skipped {skipped_cnt}).")
        self._refresh_dashboard()

    def _start_bulk_mail(self) -> None:
        if self.is_mailing:
            messagebox.showinfo("Bulk Mail", "Mailing worker is already running.")
            return
        prof = app_config.active_profile()
        if not prof.get("smtp_email") or not prof.get("smtp_password"):
            messagebox.showwarning("SMTP", "Configure SMTP credentials in Settings (.env) first.")
            return
        leads = [l for l in self.db.get_leads() if _is_valid_email(l.get("email", ""))]
        if not leads:
            messagebox.showinfo("Bulk Mail", "No valid email recipients in CRM.")
            return

        self.is_mailing = True
        self.stop_mail_flag.clear()
        subj = self._mail_subject_var.get().strip() or None
        body_txt = self._mail_body.get("1.0", "end").strip()
        fmt = self._mail_format_var.get()
        logo = self._mail_attach_logo.get()

        def worker():
            smtp = None
            sent = 0
            try:
                mailer = MailerService()
                smtp, conn_err = mailer.connect_smtp()
                if not smtp:
                    self._set_status(f"SMTP connection failed: {conn_err}")
                    return
                for lead in leads:
                    if self.stop_mail_flag.is_set():
                        break
                    bname = lead.get("business_name", "Partner")
                    to_addr = lead.get("email", "")
                    try:
                        msg = mailer.prepare_email(
                            business_name=bname,
                            email_addr=to_addr,
                            query=lead.get("group_name") or "general",
                            custom_plain_text=body_txt or None,
                            mail_format=fmt,
                            attach_logo=logo,
                            personalize=True,
                            subject_override=subj,
                        )
                        smtp.sendmail(prof["smtp_email"], [to_addr], msg.as_string())
                        self.db.mark_email_sent(bname)
                        self.db.add_campaign_log(bname, to_addr, "MAIL", "SENT", app_config.ACTIVE_COMPANY)
                        sent += 1
                        self._set_status(f"Sent {sent}/{len(leads)}: {bname}")
                    except Exception as exc:
                        self.db.add_campaign_log(bname, to_addr, "MAIL", "BOUNCE", app_config.ACTIVE_COMPANY)
                        self._set_status(f"Failed for {bname}: {exc}")
                    if self.stop_mail_flag.wait(8):
                        break
            except Exception as exc:
                self._set_status(f"SMTP error: {exc}")
            finally:
                self.is_mailing = False
                if smtp is not None:
                    try:
                        smtp.quit()
                    except Exception:
                        pass
                self._set_status(f"Bulk campaign finished: {sent} sent.")

        threading.Thread(target=worker, daemon=True).start()

    def _stop_bulk_mail(self) -> None:
        self.stop_mail_flag.set()
        self._set_status("Stopping bulk mailing worker...")
