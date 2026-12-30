"""AI site analysis chat tab mixin for fallback Tkinter desktop mode."""

from __future__ import annotations

import re
import threading
import tkinter as tk
from tkinter import ttk

from bs4 import BeautifulSoup

from src.services.ai_orchestrator import ai_orchestrator
from src.services.scraper import fetch_html_limited, normalize_and_validate_url


def _insert_inline_bold(text_widget: tk.Text, line: str) -> None:
    """Render simple **bold** spans cleanly inside a Tk Text widget."""
    parts = re.split(r"(\*\*[^*]+\*\*)", line)
    for part in parts:
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            text_widget.insert("end", part[2:-2], ("bold",))
        else:
            text_widget.insert("end", part)


def _render_markdown_to_text(text_widget: tk.Text, md_text: str) -> None:
    """Render headings and bold emphasis cleanly into a read-only Tk Text widget."""
    text_widget.tag_configure("h", font=("Segoe UI", 10, "bold"), foreground="#0f4fb8")
    text_widget.tag_configure("bold", font=("Segoe UI", 10, "bold"))
    for line in (md_text or "").splitlines():
        stripped = line.lstrip()
        if stripped.startswith("#"):
            text_widget.insert("end", stripped.lstrip("#").strip() + "\n", ("h",))
        else:
            _insert_inline_bold(text_widget, line)
            text_widget.insert("end", "\n")


class ChatTabMixin:
    """Load any target domain and ask OpenRouter AI sales or research questions."""

    def _build_chat_tab(self, parent: ttk.Frame) -> None:
        top = ttk.Frame(parent, padding=10)
        top.pack(fill="x")
        ttk.Label(top, text="Target Website URL:").pack(side="left", padx=(0, 6))
        self._chat_url = tk.StringVar(value="https://example.com")
        ttk.Entry(top, textvariable=self._chat_url, width=42).pack(side="left", padx=4)
        ttk.Button(top, text="Load Site Content", command=self._chat_load_site).pack(side="left", padx=6)

        self._chat_log = tk.Text(parent, wrap="word", state="disabled", padx=10, pady=10)
        self._chat_log.pack(fill="both", expand=True, padx=10, pady=(0, 8))

        ask_bar = ttk.Frame(parent, padding=(10, 0, 10, 10))
        ask_bar.pack(fill="x")
        self._chat_prompt = tk.StringVar()
        ent = ttk.Entry(ask_bar, textvariable=self._chat_prompt)
        ent.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ent.bind("<Return>", lambda _e: self._chat_send_prompt())
        ttk.Button(ask_bar, text="Ask AI", command=self._chat_send_prompt).pack(side="left")

        self._chat_context = ""
        self._chat_history: list[dict] = []

    def _append_chat(self, speaker: str, content: str) -> None:
        self._chat_log.configure(state="normal")
        self._chat_log.insert("end", f"{speaker}:\n", ("bold",))
        _render_markdown_to_text(self._chat_log, content)
        self._chat_log.insert("end", "\n")
        self._chat_log.configure(state="disabled")
        self._chat_log.see("end")

    def _chat_load_site(self) -> None:
        url = normalize_and_validate_url(self._chat_url.get())
        if not url:
            return
        self._set_status(f"Fetching {url}...")

        def worker():
            resp = fetch_html_limited(url, max_bytes=1_500_000, timeout=12)
            if not resp:
                self._set_status(f"Could not load website content from {url}.")
                return
            soup = BeautifulSoup(resp.text, "html.parser")
            for tag in soup(["script", "style", "noscript"]):
                tag.decompose()
            text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))[:12000]
            self._chat_context = text
            self.root.after(0, lambda: self._append_chat("SYSTEM", f"Loaded {len(text)} characters from {url}."))
            self._set_status(f"Loaded website text from {url}.")

        threading.Thread(target=worker, daemon=True).start()

    def _chat_send_prompt(self) -> None:
        question = self._chat_prompt.get().strip()
        if not question:
            return
        if not self._chat_context:
            self._append_chat("SYSTEM", "Load a target website URL first.")
            return
        self._chat_prompt.set("")
        self._append_chat("YOU", question)
        self._chat_history.append({"role": "user", "content": question})

        def worker():
            res = ai_orchestrator.chat_with_domain(self._chat_context, self._chat_history)
            answer = res.get("result") or res.get("error") or "No response returned."
            if res.get("result"):
                self._chat_history.append({"role": "assistant", "content": answer})
            self.root.after(0, lambda: self._append_chat("AI ASSISTANT", answer))

        threading.Thread(target=worker, daemon=True).start()
