"""Settings, company profile (.env), and OpenRouter API configuration tab mixin."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from src.core import config as app_config
from src.services.cache import maps_cache


class ApiTabMixin:
    """Manage company SMTP/IMAP profiles and OpenRouter keys persisted only in local .env."""

    def _build_api_tab(self, parent: ttk.Frame) -> None:
        prof = app_config.active_profile()

        prof_box = ttk.LabelFrame(parent, text="Active Company Profile (.env backed)", padding=10)
        prof_box.pack(fill="x", padx=10, pady=8)

        self._api_prof_vars = {
            "display_name": tk.StringVar(value=prof.get("display_name", "")),
            "smtp_email": tk.StringVar(value=prof.get("smtp_email", "")),
            "smtp_password": tk.StringVar(value=""),
            "smtp_host": tk.StringVar(value=prof.get("smtp_host", "")),
            "smtp_port": tk.StringVar(value=str(prof.get("smtp_port", 465))),
            "imap_host": tk.StringVar(value=prof.get("imap_host", "")),
            "website": tk.StringVar(value=prof.get("website", "")),
            "phone": tk.StringVar(value=prof.get("phone", "")),
        }
        fields = [
            ("Display Name", "display_name", False),
            ("SMTP Email", "smtp_email", False),
            ("SMTP Password (blank keeps existing)", "smtp_password", True),
            ("SMTP Host", "smtp_host", False),
            ("SMTP Port", "smtp_port", False),
            ("IMAP Host", "imap_host", False),
            ("Website", "website", False),
            ("Phone", "phone", False),
        ]
        for idx, (label, key, is_secret) in enumerate(fields):
            r, c = divmod(idx, 2)
            ttk.Label(prof_box, text=label + ":").grid(row=r, column=c * 2, sticky="w", padx=6, pady=3)
            ent = ttk.Entry(prof_box, textvariable=self._api_prof_vars[key], width=30, show="*" if is_secret else "")
            ent.grid(row=r, column=c * 2 + 1, sticky="ew", padx=6, pady=3)
        prof_box.columnconfigure(1, weight=1)
        prof_box.columnconfigure(3, weight=1)

        ttk.Button(prof_box, text="Save Company Profile to .env", command=self._save_profile_settings).grid(
            row=4, column=0, columnspan=2, sticky="w", padx=6, pady=(8, 0)
        )

        keys_box = ttk.LabelFrame(parent, text="OpenRouter Models & Masked API Keys (.env backed)", padding=10)
        keys_box.pack(fill="x", padx=10, pady=8)

        self._api_key_vars: dict[str, tuple[tk.StringVar, tk.StringVar]] = {}
        for row_idx, (role, info) in enumerate(app_config.API_KEYS.items()):
            model_var = tk.StringVar(value=info.get("model", ""))
            key_var = tk.StringVar(value="")
            self._api_key_vars[role] = (model_var, key_var)
            status_hint = "configured" if (info.get("key") or "").strip() else "unset"
            ttk.Label(keys_box, text=f"{role.upper()} Model:").grid(row=row_idx, column=0, sticky="w", padx=4, pady=3)
            ttk.Entry(keys_box, textvariable=model_var, width=28).grid(row=row_idx, column=1, sticky="ew", padx=4, pady=3)
            ttk.Label(keys_box, text=f"New Key ({status_hint}):").grid(row=row_idx, column=2, sticky="w", padx=4, pady=3)
            ttk.Entry(keys_box, textvariable=key_var, width=28, show="*").grid(row=row_idx, column=3, sticky="ew", padx=4, pady=3)
        keys_box.columnconfigure(1, weight=1)
        keys_box.columnconfigure(3, weight=1)

        bottom = ttk.Frame(parent, padding=10)
        bottom.pack(fill="x")
        ttk.Button(bottom, text="Save AI Keys to .env", command=self._save_api_key_settings).pack(side="left", padx=4)
        ttk.Button(bottom, text="Clear Maps Cache", command=self._clear_local_cache).pack(side="left", padx=4)

    def _save_profile_settings(self) -> None:
        prof = app_config.COMPANY_PROFILES.get(app_config.ACTIVE_COMPANY)
        if not prof:
            return
        for key, var in self._api_prof_vars.items():
            val = var.get().strip()
            if key == "smtp_password":
                if val:
                    prof["smtp_password"] = val
                    var.set("")
            elif key == "smtp_port":
                prof["smtp_port"] = app_config._safe_int(val, 465)
            else:
                prof[key] = val
        app_config.save_profiles()
        self._refresh_dashboard()
        messagebox.showinfo("Settings", "Company profile saved cleanly to local .env.")

    def _save_api_key_settings(self) -> None:
        for role, (model_var, key_var) in self._api_key_vars.items():
            if role in app_config.API_KEYS:
                app_config.API_KEYS[role]["model"] = model_var.get().strip()
                new_key = key_var.get().strip()
                if new_key:
                    app_config.API_KEYS[role]["key"] = new_key
                    key_var.set("")
        app_config.save_api_keys()
        messagebox.showinfo("Settings", "OpenRouter models and keys saved cleanly to local .env.")

    def _clear_local_cache(self) -> None:
        try:
            cache_file = Path(maps_cache.cache_file)
            if cache_file.is_file():
                cache_file.unlink()
            maps_cache.data = {}
            messagebox.showinfo("Cache", "Local discovery cache cleared.")
        except Exception as exc:
            messagebox.showerror("Cache", str(exc))
