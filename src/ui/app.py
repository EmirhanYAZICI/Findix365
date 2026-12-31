"""Fallback Tkinter desktop application entrypoint for Findix24."""

from __future__ import annotations

import threading
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk

from src.core import config as app_config
from src.core.logger import get_logger
from src.database.db_core import db as default_db
from src.services.imap_service import decode_mime_header_safe, imap_service
from src.services.mailer import MailerService
from src.services.map_server import map_server
from src.ui.tabs import (
    ApiTabMixin,
    CRMTabMixin,
    ChatTabMixin,
    CompetitorTabMixin,
    DashboardTabMixin,
    DomainTabMixin,
    MailTabMixin,
    NoEmailTabMixin,
    RankingsTabMixin,
    ScrapeTabMixin,
    TemplateTabMixin,
    TrafficTabMixin,
)
from src.ui.theme import setup_desktop_theme

logger = get_logger("DesktopUI")


def _decode_mime_header(val: str) -> str:
    """Decode RFC-2047 encoded MIME header values cleanly."""
    return decode_mime_header_safe(val)


class BusinessCRMApp(
    DashboardTabMixin,
    ScrapeTabMixin,
    CRMTabMixin,
    MailTabMixin,
    NoEmailTabMixin,
    TemplateTabMixin,
    CompetitorTabMixin,
    TrafficTabMixin,
    DomainTabMixin,
    RankingsTabMixin,
    ChatTabMixin,
    ApiTabMixin,
):
    """Fallback multi-tab Tkinter desktop workstation for Findix24."""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.db = default_db
        self.mailer = MailerService()
        self.scraper = None
        self.is_scraping = False
        self.is_mailing = False
        self.stop_mail_flag = threading.Event()
        self.scraped_leads: list[dict] = []
        self.crm_leads: list[dict] = []
        self._embedded_web_port: int | None = None

        self.root.title("Findix24 - Local ERP & CRM Workstation")
        self.root.geometry("1280x820")
        self.root.minsize(1040, 680)
        self.theme = setup_desktop_theme(self.root)

        self.status_var = tk.StringVar(value="Ready")
        self.company_var = tk.StringVar(value=app_config.ACTIVE_COMPANY)

        self._build_topbar()
        self._build_notebook()
        self._build_statusbar()

    def _build_topbar(self) -> None:
        bar = ttk.Frame(self.root, padding=(12, 8))
        bar.pack(fill="x")

        ttk.Label(bar, text="Findix24 Workstation", style="Header.TLabel").pack(side="left")

        right = ttk.Frame(bar)
        right.pack(side="right")

        ttk.Label(right, text="Active Company:").pack(side="left", padx=(0, 6))
        cb = ttk.Combobox(
            right,
            textvariable=self.company_var,
            values=list(app_config.COMPANY_PROFILES.keys()),
            state="readonly",
            width=22,
        )
        cb.pack(side="left", padx=(0, 8))
        cb.bind("<<ComboboxSelected>>", lambda _e: self._switch_company(self.company_var.get()))

        ttk.Button(right, text="Check IMAP Inbox", command=self._run_imap_check).pack(side="left", padx=4)
        ttk.Button(right, text="OpenFreeMap 3D", command=lambda: map_server.open_in_browser(mode="crm")).pack(
            side="left", padx=4
        )
        ttk.Button(right, text="Launch Web UI", command=self._open_web_workstation).pack(side="left", padx=4)

    def _build_notebook(self) -> None:
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=(0, 6))

        tabs = [
            ("Dashboard", self._build_dashboard_tab),
            ("Discovery", self._build_scrape_tab),
            ("CRM Pipeline", self._build_crm_tab),
            ("Mail Outreach", self._build_mail_tab),
            ("No-Email Leads", self._build_no_email_tab),
            ("Templates", self._build_template_tab),
            ("Competitors", self._build_competitor_tab),
            ("Traffic & CMS", self._build_traffic_tab),
            ("Domain & GEO", self._build_domain_tab),
            ("Compare & Trends", self._build_rankings_tab),
            ("AI Site Chat", self._build_chat_tab),
            ("Settings & .env", self._build_api_tab),
        ]
        for label, builder in tabs:
            frame = ttk.Frame(self.notebook)
            self.notebook.add(frame, text=label)
            builder(frame)

    def _build_statusbar(self) -> None:
        sb = ttk.Frame(self.root, padding=(12, 4))
        sb.pack(fill="x")
        ttk.Label(sb, textvariable=self.status_var, style="Muted.TLabel").pack(side="left")

    def _set_status(self, msg: str) -> None:
        logger.info("%s", msg)
        try:
            self.root.after(0, lambda m=msg: self.status_var.set(m))
        except Exception:
            pass

    def _switch_company(self, company_name: str) -> None:
        if company_name not in app_config.COMPANY_PROFILES:
            return
        app_config.set_active_company(company_name)
        self._refresh_dashboard()
        self._set_status(f"Switched active company profile to {company_name}.")

    def _run_imap_check(self) -> None:
        self._set_status("Scanning IMAP inbox for replies and bounces...")

        def worker():
            res = imap_service.check_inbox_once(target_db=self.db)
            summary = (
                f"IMAP scan finished: replies={res.get('human_replies', 0)}, "
                f"auto_replies={res.get('auto_replies', 0)}, bounces={res.get('bounces', 0)}"
            )
            self._set_status(summary)
            self.root.after(0, self._refresh_dashboard)

        threading.Thread(target=worker, daemon=True).start()

    def _open_web_workstation(self) -> None:
        if self._embedded_web_port is None:
            from src.web.server import Findix24Server

            srv = Findix24Server(target_db=self.db)
            self._embedded_web_port = srv.start(
                host=app_config.APP_SETTINGS["host"],
                port=app_config.APP_SETTINGS["port"],
            )
        url = f"http://{app_config.APP_SETTINGS['host']}:{self._embedded_web_port}/"
        webbrowser.open(url)
        self._set_status(f"Opened web workstation at {url}")


GoogleMapsApp = BusinessCRMApp
