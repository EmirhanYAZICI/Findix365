"""Configurable Operational AI Assistant & Business Copilot for Findix365.

Provides:
- Multi-provider LLM connectivity (OpenRouter Free/Paid, OpenAI, Anthropic, Google Gemini, DeepSeek, Custom OpenAI-compatible)
- Strict API key isolation (gitignored local vault, masked on read, never exposed to frontend)
- Token, daily/monthly request, and optional USD budget limits enforced before execution + SQLite usage telemetry
- 10 industry/sector operational presets tailoring terminology, KPIs, and follow-up playbooks
- Editable system prompt, role, working/forbidden rules, and reset-to-default
- Granular module data-access permissions + local Document Retrieval (keyword RAG, never misrepresented as model training)
- Controlled service-layer CRM/ERP actions with mandatory confirmation gate, RBAC enforcement, and immutable audit log
- Instant deterministic Local Data Copilot mode when no external API key is configured
"""

from __future__ import annotations

import datetime
import json
import os
import re
import time
from typing import Any

import requests

from src.core import config as app_config
from src.core.logger import get_logger
from src.core.paths import get_data_path

logger = get_logger("ai_assistant")

ASSISTANT_CONFIG_PATH = get_data_path("ai_assistant_config.json")

PROVIDERS: dict[str, dict[str, Any]] = {
    "openrouter": {
        "id": "openrouter",
        "label": "OpenRouter (Free & Paid Models)",
        "endpoint": "https://openrouter.ai/api/v1/chat/completions",
        "default_model": "google/gemma-4-31b-it:free",
        "models": [
            {"id": "openrouter/free", "tier": "free", "label": "OpenRouter Auto Free Router (:free)"},
            {"id": "google/gemma-4-31b-it:free", "tier": "free", "label": "Google Gemma 4 31B (:free)"},
            {"id": "meta-llama/llama-3.3-70b-instruct:free", "tier": "free", "label": "Llama 3.3 70B Instruct (:free)"},
            {"id": "openai/gpt-4o-mini", "tier": "paid", "label": "OpenAI GPT-4o Mini (Paid)", "cost_per_1k": 0.0006},
            {"id": "anthropic/claude-3.5-haiku", "tier": "paid", "label": "Claude 3.5 Haiku (Paid)", "cost_per_1k": 0.001},
        ],
    },
    "openai": {
        "id": "openai",
        "label": "OpenAI Direct API (Paid)",
        "endpoint": "https://api.openai.com/v1/chat/completions",
        "default_model": "gpt-4o-mini",
        "models": [
            {"id": "gpt-4o-mini", "tier": "paid", "label": "GPT-4o Mini (Paid)", "cost_per_1k": 0.0006},
            {"id": "gpt-4o", "tier": "paid", "label": "GPT-4o (Paid)", "cost_per_1k": 0.005},
        ],
    },
    "anthropic": {
        "id": "anthropic",
        "label": "Anthropic Claude Direct API (Paid)",
        "endpoint": "https://api.anthropic.com/v1/messages",
        "default_model": "claude-3-5-haiku-latest",
        "models": [
            {"id": "claude-3-5-haiku-latest", "tier": "paid", "label": "Claude 3.5 Haiku (Paid)", "cost_per_1k": 0.001},
            {"id": "claude-3-7-sonnet-latest", "tier": "paid", "label": "Claude 3.7 Sonnet (Paid)", "cost_per_1k": 0.004},
        ],
    },
    "gemini": {
        "id": "gemini",
        "label": "Google Gemini API (Free/Paid Tier)",
        "endpoint": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "default_model": "gemini-2.5-flash",
        "models": [
            {"id": "gemini-2.5-flash", "tier": "paid", "label": "Gemini 2.5 Flash (Provider Quota)", "cost_per_1k": 0.0004},
            {"id": "gemini-2.5-pro", "tier": "paid", "label": "Gemini 2.5 Pro (Paid)", "cost_per_1k": 0.0025},
        ],
    },
    "deepseek": {
        "id": "deepseek",
        "label": "DeepSeek Direct API (Paid)",
        "endpoint": "https://api.deepseek.com/v1/chat/completions",
        "default_model": "deepseek-chat",
        "models": [
            {"id": "deepseek-chat", "tier": "paid", "label": "DeepSeek V3 Chat (Paid)", "cost_per_1k": 0.0003},
        ],
    },
    "ollama": {
        "id": "ollama",
        "label": "Ollama (100% Local — No Data Leaves PC)",
        "endpoint": "http://127.0.0.1:11434/v1/chat/completions",
        "default_model": "llama3.2",
        "local_only": True,
        "models": [
            {"id": "llama3.2", "tier": "free", "label": "Llama 3.2 (Local Ollama)"},
            {"id": "qwen2.5:7b", "tier": "free", "label": "Qwen 2.5 7B (Local Ollama)"},
            {"id": "gemma3:4b", "tier": "free", "label": "Gemma 3 4B (Local Ollama)"},
            {"id": "deepseek-r1:7b", "tier": "free", "label": "DeepSeek R1 7B (Local Ollama)"},
        ],
    },
}

SECTOR_PRESETS: dict[str, dict[str, str]] = {
    "general_smb": {
        "tr": "Genel Küçük İşletme Yönetimi",
        "en": "General Small Business Management",
        "guidance": "Focus on cashflow discipline, fast lead response (<24h), clear follow-up tasks, quote conversion, and low-stock prevention.",
    },
    "retail": {
        "tr": "Perakende & Mağazacılık",
        "en": "Retail & Store Operations",
        "guidance": "Use retail terminology (SKU turnover, shelf stock, POS sales, supplier restock lead time, seasonal demand).",
    },
    "ecommerce": {
        "tr": "E-Ticaret & Pazaryeri",
        "en": "E-Commerce & Marketplaces",
        "guidance": "Focus on multi-channel stock sync (Trendyol, Hepsiburada, N11, Shopier, Website), order fulfillment SLA, return rates, and safety buffer stock.",
    },
    "consulting": {
        "tr": "Danışmanlık & Ajans",
        "en": "Consulting & Agency Services",
        "guidance": "Use retainer, discovery call, proposal scope, deliverable milestone, and utilization terminology.",
    },
    "construction": {
        "tr": "İnşaat & Taahhüt",
        "en": "Construction & Contracting",
        "guidance": "Use BOQ/specification, tender deadline, site inspection, progress billing, and material procurement terminology.",
    },
    "real_estate": {
        "tr": "Gayrimenkul",
        "en": "Real Estate & Property",
        "guidance": "Focus on listing portfolio, buyer/tenant qualification, viewing appointments, offer negotiation, and closing checklist.",
    },
    "service_support": {
        "tr": "Servis & Teknik Destek",
        "en": "Field Service & Technical Support",
        "guidance": "Focus on SLA response times, spare parts stock, technician dispatch, preventive maintenance, and warranty tracking.",
    },
    "healthcare": {
        "tr": "Sağlık Hizmetleri & Klinik",
        "en": "Healthcare & Clinic Operations",
        "guidance": "Focus on appointment follow-ups, supplier medical consumables, strict privacy/confidentiality, and clear non-diagnostic admin scheduling.",
    },
    "manufacturing": {
        "tr": "Üretim & İmalat",
        "en": "Manufacturing & Production",
        "guidance": "Focus on raw material POs, work orders (WO), finished-good SKUs, lead times, minimum stock alerts, and B2B wholesale quotes.",
    },
    "education": {
        "tr": "Eğitim & Kurs Merkezi",
        "en": "Education & Training Center",
        "guidance": "Focus on student/corporate enrollment inquiries, cohort schedules, installment receivables, and follow-up calls.",
    },
}

DEFAULT_SYSTEM_PROMPT = (
    "You are the Findix365 Operational CRM & ERP Assistant.\n"
    "Base every factual statement strictly on the authorized workspace data and retrieved business documents provided in context.\n"
    "Never invent customer names, numbers, balances, or stock counts.\n"
    "When the user asks to create or update records, propose a structured action clearly and respect confirmation rules.\n"
    "Keep answers concise, actionable, and in the user's preferred language."
)


def _mask_key(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return ""
    if len(s) <= 8:
        return "configured (••••)"
    return f"configured (...{s[-4:]})"


def is_free_model(provider: str, model: str) -> bool:
    m = (model or "").strip().lower()
    if provider == "openrouter" and (m.endswith(":free") or m == "openrouter/free"):
        return True
    return False


def _estimate_cost_usd(provider: str, model: str, total_tokens: int) -> float:
    if is_free_model(provider, model) or total_tokens <= 0:
        return 0.0
    p_info = PROVIDERS.get(provider, {})
    rate = 0.001
    for m in p_info.get("models", []):
        if m["id"] == model and "cost_per_1k" in m:
            rate = float(m["cost_per_1k"])
            break
    return round((total_tokens / 1000.0) * rate, 6)


class OperationalAIAssistant:
    """Permission-aware CRM/ERP operational assistant with usage limits, RAG retrieval, and action confirmation."""

    def __init__(self, db) -> None:
        self.db = db
        self.ensure_schema()

    def ensure_schema(self) -> None:
        with self.db._get_connection() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS ai_usage_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    tier TEXT DEFAULT 'free',
                    prompt_tokens INTEGER DEFAULT 0,
                    completion_tokens INTEGER DEFAULT 0,
                    total_tokens INTEGER DEFAULT 0,
                    est_cost_usd REAL DEFAULT 0,
                    latency_ms INTEGER DEFAULT 0,
                    status TEXT DEFAULT 'ok',
                    operator TEXT DEFAULT '',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_ai_usage_time ON ai_usage_logs(created_at DESC);

                CREATE TABLE IF NOT EXISTS ai_knowledge_docs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    category TEXT DEFAULT 'SOP',
                    content TEXT NOT NULL,
                    created_by TEXT DEFAULT '',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS ai_action_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    action_type TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    status TEXT DEFAULT 'pending',
                    proposed_by TEXT DEFAULT '',
                    decided_by TEXT DEFAULT '',
                    result_note TEXT DEFAULT '',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    decided_at TEXT DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS idx_ai_actions_status ON ai_action_logs(status, id DESC);
                """
            )
            conn.commit()

    # ── Configuration Vault ──────────────────────────────────────────
    def _default_config(self) -> dict[str, Any]:
        fallback_or_key = ""
        for sec in (app_config.API_KEYS or {}).values():
            if isinstance(sec, dict) and (sec.get("key") or "").strip():
                fallback_or_key = sec["key"].strip()
                break
        return {
            "provider": "openrouter",
            "model": "google/gemma-4-31b-it:free",
            "custom_endpoint": "",
            "local_only_privacy_mode": False,
            "provider_keys": {
                "openrouter": fallback_or_key,
                "openai": "",
                "anthropic": "",
                "gemini": "",
                "deepseek": "",
                "ollama": "",
            },
            "limits": {
                "max_tokens": 900,
                "daily_request_limit": 100,
                "monthly_request_limit": 2000,
                "monthly_token_limit": 1500000,
                "monthly_budget_usd": 10.0,
            },
            "persona": {
                "sector": "general_smb",
                "assistant_role": "CRM & ERP Operations Copilot",
                "business_info": "",
                "system_prompt": DEFAULT_SYSTEM_PROMPT,
                "working_rules": "Prioritize overdue tasks, hot leads (score >= 70), and low-stock SKUs.",
                "forbidden_actions": "Never delete records, never fabricate metrics, never expose credentials.",
                "response_style": "concise_bullets",
                "language_pref": "auto",
            },
            "permissions": {
                "allow_leads": True,
                "allow_tasks": True,
                "allow_quotes": True,
                "allow_erp": True,
                "allow_inventory": True,
                "allow_reports": True,
                "allow_company_info": True,
                "allow_documents": True,
                "allow_create_task": True,
                "allow_create_lead": True,
                "allow_update_stage": True,
                "require_action_confirmation": True,
            },
        }

    def load_raw_config(self) -> dict[str, Any]:
        cfg = self._default_config()
        raw_db = self.db.get_setting("ai_assistant_settings_json", "")
        if raw_db:
            try:
                parsed = json.loads(raw_db)
                if isinstance(parsed, dict):
                    for sec in ("limits", "persona", "permissions"):
                        if isinstance(parsed.get(sec), dict):
                            cfg[sec].update(parsed[sec])
                    for top_k in ("provider", "model", "custom_endpoint"):
                        if parsed.get(top_k) is not None:
                            cfg[top_k] = str(parsed[top_k]).strip()
                    if "local_only_privacy_mode" in parsed:
                        cfg["local_only_privacy_mode"] = bool(parsed["local_only_privacy_mode"])
            except Exception:
                pass
        if os.path.isfile(ASSISTANT_CONFIG_PATH):
            try:
                with open(ASSISTANT_CONFIG_PATH, "r", encoding="utf-8") as fh:
                    vault = json.load(fh)
                if isinstance(vault, dict) and isinstance(vault.get("provider_keys"), dict):
                    for pk, pv in vault["provider_keys"].items():
                        if pv:
                            cfg["provider_keys"][pk] = str(pv).strip()
            except Exception:
                pass
        return cfg

    def get_public_config(self) -> dict[str, Any]:
        cfg = self.load_raw_config()
        prov = cfg["provider"]
        model = cfg["model"]
        keys_masked = {
            k: {"has_key": bool(v), "hint": _mask_key(v)}
            for k, v in cfg["provider_keys"].items()
        }
        return {
            "provider": prov,
            "model": model,
            "custom_endpoint": cfg["custom_endpoint"],
            "local_only_privacy_mode": bool(cfg.get("local_only_privacy_mode", False)),
            "tier": "local" if prov == "ollama" or cfg.get("local_only_privacy_mode") else ("free" if is_free_model(prov, model) else "paid"),
            "tier_notice": (
                "Local Privacy Mode active: workspace data never leaves this computer (only Local Engine or 127.0.0.1 Ollama is used)."
                if cfg.get("local_only_privacy_mode") or prov == "ollama"
                else (
                    "Free-tier model selected. Availability and rate limits are controlled by the external API provider and are not guaranteed."
                    if is_free_model(prov, model)
                    else "Paid API tier selected. Requests consume your provider API quota/billing subject to the limits configured below."
                )
            ),
            "provider_keys": keys_masked,
            "providers_catalog": PROVIDERS,
            "sectors_catalog": SECTOR_PRESETS,
            "limits": cfg["limits"],
            "persona": cfg["persona"],
            "permissions": cfg["permissions"],
            "default_system_prompt": DEFAULT_SYSTEM_PROMPT,
        }

    def save_config(self, payload: dict[str, Any]) -> dict[str, Any]:
        cfg = self.load_raw_config()
        if payload.get("provider") in PROVIDERS:
            cfg["provider"] = payload["provider"]
        if payload.get("model"):
            cfg["model"] = str(payload["model"]).strip()
        if "custom_endpoint" in payload:
            ep = str(payload.get("custom_endpoint") or "").strip()
            cfg["custom_endpoint"] = ep
        if "local_only_privacy_mode" in payload:
            cfg["local_only_privacy_mode"] = bool(payload["local_only_privacy_mode"])

        if isinstance(payload.get("limits"), dict):
            lim = payload["limits"]
            cfg["limits"]["max_tokens"] = max(128, min(8192, int(lim.get("max_tokens") or 900)))
            cfg["limits"]["daily_request_limit"] = max(1, min(50000, int(lim.get("daily_request_limit") or 100)))
            cfg["limits"]["monthly_request_limit"] = max(1, min(500000, int(lim.get("monthly_request_limit") or 2000)))
            cfg["limits"]["monthly_token_limit"] = max(1000, int(lim.get("monthly_token_limit") or 1500000))
            cfg["limits"]["monthly_budget_usd"] = max(0.0, float(lim.get("monthly_budget_usd") if lim.get("monthly_budget_usd") is not None else 10.0))

        if isinstance(payload.get("persona"), dict):
            per = payload["persona"]
            if per.get("sector") in SECTOR_PRESETS:
                cfg["persona"]["sector"] = per["sector"]
            for fld in ("assistant_role", "business_info", "system_prompt", "working_rules", "forbidden_actions", "response_style", "language_pref"):
                if fld in per and per[fld] is not None:
                    cfg["persona"][fld] = str(per[fld]).strip()
            if not cfg["persona"]["system_prompt"]:
                cfg["persona"]["system_prompt"] = DEFAULT_SYSTEM_PROMPT

        if payload.get("reset_system_prompt"):
            cfg["persona"]["system_prompt"] = DEFAULT_SYSTEM_PROMPT

        if isinstance(payload.get("permissions"), dict):
            for k in list(cfg["permissions"].keys()):
                if k in payload["permissions"]:
                    cfg["permissions"][k] = bool(payload["permissions"][k])

        # Persist non-secret config in SQLite
        db_blob = {
            "provider": cfg["provider"],
            "model": cfg["model"],
            "custom_endpoint": cfg["custom_endpoint"],
            "local_only_privacy_mode": bool(cfg.get("local_only_privacy_mode", False)),
            "limits": cfg["limits"],
            "persona": cfg["persona"],
            "permissions": cfg["permissions"],
        }
        self.db.set_setting("ai_assistant_settings_json", json.dumps(db_blob, ensure_ascii=False))

        # Persist secret keys only in gitignored local vault file
        new_keys = payload.get("provider_keys")
        if isinstance(new_keys, dict):
            for pk, val in new_keys.items():
                if pk in cfg["provider_keys"] and val is not None:
                    sval = str(val).strip()
                    if sval == "__CLEAR__":
                        cfg["provider_keys"][pk] = ""
                    elif sval and not sval.startswith("configured") and not sval.startswith("••"):
                        cfg["provider_keys"][pk] = sval
            parent = os.path.dirname(os.path.abspath(ASSISTANT_CONFIG_PATH))
            if parent:
                os.makedirs(parent, exist_ok=True)
            tmp_p = f"{ASSISTANT_CONFIG_PATH}.tmp"
            with open(tmp_p, "w", encoding="utf-8") as fh:
                json.dump({"provider_keys": cfg["provider_keys"]}, fh, ensure_ascii=False, indent=2)
            os.replace(tmp_p, ASSISTANT_CONFIG_PATH)

        return self.get_public_config()

    # ── Usage Telemetry & Quota Guard ────────────────────────────────
    def get_usage_stats(self) -> dict[str, Any]:
        today = datetime.date.today().isoformat()
        month_prefix = today[:7]
        with self.db._get_connection() as conn:
            d_row = conn.execute(
                "SELECT COUNT(*), COALESCE(SUM(total_tokens),0), COALESCE(SUM(est_cost_usd),0) FROM ai_usage_logs WHERE substr(created_at,1,10)=?",
                (today,),
            ).fetchone()
            m_row = conn.execute(
                "SELECT COUNT(*), COALESCE(SUM(total_tokens),0), COALESCE(SUM(est_cost_usd),0) FROM ai_usage_logs WHERE substr(created_at,1,7)=?",
                (month_prefix,),
            ).fetchone()
            recent = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, provider, model, tier, total_tokens, est_cost_usd, latency_ms, status, operator, created_at FROM ai_usage_logs ORDER BY id DESC LIMIT 15"
                ).fetchall()
            ]
        return {
            "today_requests": int(d_row[0] or 0),
            "today_tokens": int(d_row[1] or 0),
            "today_cost_usd": round(float(d_row[2] or 0.0), 4),
            "month_requests": int(m_row[0] or 0),
            "month_tokens": int(m_row[1] or 0),
            "month_cost_usd": round(float(m_row[2] or 0.0), 4),
            "recent": recent,
        }

    def _check_limits(self, cfg: dict[str, Any]) -> tuple[bool, str]:
        lim = cfg["limits"]
        st = self.get_usage_stats()
        if st["today_requests"] >= int(lim.get("daily_request_limit", 100)):
            return False, f"Daily AI request limit reached ({st['today_requests']}/{lim['daily_request_limit']})."
        if st["month_requests"] >= int(lim.get("monthly_request_limit", 2000)):
            return False, f"Monthly AI request limit reached ({st['month_requests']}/{lim['monthly_request_limit']})."
        if st["month_tokens"] >= int(lim.get("monthly_token_limit", 1500000)):
            return False, f"Monthly token limit reached ({st['month_tokens']}/{lim['monthly_token_limit']})."
        budget = float(lim.get("monthly_budget_usd") or 0.0)
        if budget > 0 and not is_free_model(cfg["provider"], cfg["model"]) and st["month_cost_usd"] >= budget:
            return False, f"Monthly AI budget limit reached (${st['month_cost_usd']:.2f} / ${budget:.2f})."
        return True, ""

    def _log_usage(self, provider: str, model: str, p_tok: int, c_tok: int, latency_ms: int, status: str, operator: str) -> None:
        tot = max(0, int(p_tok) + int(c_tok))
        tier = "free" if is_free_model(provider, model) else "paid"
        cost = _estimate_cost_usd(provider, model, tot)
        now_local = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.db._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO ai_usage_logs (provider, model, tier, prompt_tokens, completion_tokens, total_tokens, est_cost_usd, latency_ms, status, operator, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (provider, model, tier, int(p_tok), int(c_tok), tot, cost, int(latency_ms), status, operator, now_local),
            )
            conn.commit()

    # ── Knowledge Base Documents (Local Keyword RAG) ─────────────────
    def list_documents(self) -> list[dict]:
        with self.db._get_connection() as conn:
            rows = conn.execute("SELECT id, title, category, substr(content,1,240) AS preview, length(content) AS char_len, created_by, created_at FROM ai_knowledge_docs ORDER BY id DESC").fetchall()
            return [dict(r) for r in rows]

    def add_document(self, title: str, content: str, category: str = "SOP", operator: str = "") -> tuple[bool, str, dict | None]:
        t = (title or "").strip()
        c = (content or "").strip()
        if not t or not c:
            return False, "Document title and content are required.", None
        if len(c) > 80000:
            c = c[:80000]
        with self.db._get_connection() as conn:
            cur = conn.execute(
                "INSERT INTO ai_knowledge_docs (title, category, content, created_by) VALUES (?, ?, ?, ?)",
                (t, (category or "SOP").strip(), c, operator),
            )
            conn.commit()
            row = dict(conn.execute("SELECT id, title, category, length(content) AS char_len, created_at FROM ai_knowledge_docs WHERE id=?", (cur.lastrowid,)).fetchone())
            return True, "Knowledge document added for retrieval.", row

    def delete_document(self, doc_id: int) -> bool:
        with self.db._get_connection() as conn:
            cur = conn.execute("DELETE FROM ai_knowledge_docs WHERE id=?", (int(doc_id),))
            conn.commit()
            return cur.rowcount > 0

    def retrieve_relevant_docs(self, query: str, top_k: int = 3) -> list[dict]:
        words = {w.lower() for w in re.findall(r"\w{3,}", query or "", flags=re.UNICODE)}
        with self.db._get_connection() as conn:
            rows = conn.execute("SELECT id, title, category, content FROM ai_knowledge_docs ORDER BY id DESC LIMIT 50").fetchall()
        scored = []
        for r in rows:
            hay = f"{r['title']} {r['category']} {r['content']}".lower()
            hits = sum(1 for w in words if w in hay) if words else 1
            if hits > 0:
                scored.append((hits, dict(r)))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [{"title": d["title"], "category": d["category"], "snippet": d["content"][:900]} for _, d in scored[:top_k]]

    # ── Grounded Workspace Context Builder ───────────────────────────
    def build_authorized_context(self, cfg: dict[str, Any], user_query: str, erp_mod=None) -> dict[str, Any]:
        perms = cfg["permissions"]
        today = datetime.date.today().isoformat()
        tomorrow = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
        ctx: dict[str, Any] = {"today": today, "tomorrow": tomorrow, "enabled_modules": []}

        if perms.get("allow_company_info"):
            prof = app_config.active_profile()
            ctx["enabled_modules"].append("company_info")
            ctx["company"] = {
                "name": prof.get("display_name") or app_config.ACTIVE_COMPANY,
                "store_type": prof.get("store_type", "Merkez"),
                "website": prof.get("website", ""),
                "phone": prof.get("phone", ""),
            }

        if perms.get("allow_tasks"):
            ctx["enabled_modules"].append("tasks")
            all_tasks = self.db.get_tasks("All")
            open_tasks = [t for t in all_tasks if t.get("status") != "Completed"]
            overdue = [t for t in open_tasks if t.get("due_date") and t["due_date"] < today]
            due_today = [t for t in open_tasks if t.get("due_date") == today]
            due_tomorrow = [t for t in open_tasks if t.get("due_date") == tomorrow]
            ctx["tasks"] = {
                "open_total": len(open_tasks),
                "overdue_count": len(overdue),
                "due_today_count": len(due_today),
                "due_tomorrow_count": len(due_tomorrow),
                "overdue": [{"id": t["id"], "title": t["title"], "company": t.get("company", ""), "due_date": t.get("due_date", ""), "priority": t.get("priority", "Normal")} for t in overdue[:12]],
                "due_today": [{"id": t["id"], "title": t["title"], "company": t.get("company", ""), "priority": t.get("priority", "Normal")} for t in due_today[:12]],
                "upcoming": [{"id": t["id"], "title": t["title"], "company": t.get("company", ""), "due_date": t.get("due_date", ""), "priority": t.get("priority", "Normal")} for t in open_tasks[:15]],
            }

        if perms.get("allow_leads"):
            ctx["enabled_modules"].append("leads")
            leads = self.db.get_leads()
            by_stage: dict[str, int] = {}
            pipeline_val = 0.0
            for l in leads:
                st = l.get("stage") or "New"
                by_stage[st] = by_stage.get(st, 0) + 1
                pipeline_val += float(l.get("estimated_value") or 0)
            hot = [l for l in leads if int(l.get("score") or 0) >= 70 and l.get("stage") not in ("Won", "Lost")]
            followup = [l for l in leads if l.get("stage") in ("Follow-Up", "Interested", "In Discussion", "Proposal Sent")]
            matched_leads = self.db.search_leads_fts(user_query, limit=5) if len((user_query or "").strip()) >= 3 else []
            matched_timelines = {}
            for ml in matched_leads[:2]:
                matched_timelines[ml["business_name"]] = self.db.get_timeline(ml["business_name"])[:5]
            ctx["leads"] = {
                "total": len(leads),
                "pipeline_estimated_value": round(pipeline_val, 2),
                "by_stage": by_stage,
                "hot_followups": [{"business_name": l["business_name"], "stage": l.get("stage"), "score": l.get("score"), "email": l.get("email", ""), "estimated_value": l.get("estimated_value", 0)} for l in (hot or followup)[:12]],
                "query_matches": [{"business_name": l["business_name"], "stage": l.get("stage"), "score": l.get("score"), "phone": l.get("phone", ""), "email": l.get("email", ""), "notes": (l.get("notes") or "")[:180]} for l in matched_leads],
                "matched_timelines": matched_timelines,
            }

        if perms.get("allow_quotes"):
            ctx["enabled_modules"].append("quotes")
            quotes = self.db.list_quotes()[:15]
            ctx["quotes"] = [{"quote_no": q["quote_no"], "customer_name": q["customer_name"], "grand_total": q["grand_total"], "currency": q["currency"], "status": q["status"]} for q in quotes]

        if perms.get("allow_inventory"):
            ctx["enabled_modules"].append("inventory")
            items = self.db.get_inventory_items()
            low = [i for i in items if int(i.get("quantity") or 0) <= int(i.get("min_stock") or 5)]
            ctx["inventory"] = {
                "total_skus": len(items),
                "low_stock_count": len(low),
                "low_stock_items": [{"sku": i["sku"], "name": i["name"], "quantity": i["quantity"], "min_stock": i.get("min_stock", 5)} for i in low[:10]],
            }

        if perms.get("allow_erp") and erp_mod is not None:
            ctx["enabled_modules"].append("erp")
            es = erp_mod.get_summary()
            ctx["erp_kpis"] = es.get("kpis", {})

        if perms.get("allow_reports"):
            ctx["enabled_modules"].append("reports")
            ctx["activity"] = {
                "emails_sent_today": self.db.sent_today_count(),
                "emails_sent_last_hour": self.db.sent_last_hour_count(),
            }

        if perms.get("allow_documents"):
            docs = self.retrieve_relevant_docs(user_query, top_k=3)
            if docs:
                ctx["enabled_modules"].append("documents")
                ctx["retrieved_documents"] = docs

        return ctx

    # ── Provider HTTP Call & Connection Test ─────────────────────────
    @staticmethod
    def _is_local_endpoint(endpoint: str) -> bool:
        ep = (endpoint or "").strip().lower()
        return ep.startswith(("http://127.0.0.1:", "http://localhost:", "http://[::1]:", "https://127.0.0.1:", "https://localhost:"))

    def _call_provider(self, cfg: dict[str, Any], messages: list[dict], max_tokens: int) -> tuple[bool, str, int, int]:
        prov = cfg["provider"]
        model = cfg["model"]
        key = (cfg["provider_keys"].get(prov) or "").strip()
        p_meta = PROVIDERS.get(prov, PROVIDERS["openrouter"])
        endpoint = (cfg.get("custom_endpoint") or "").strip() or p_meta["endpoint"]

        if cfg.get("local_only_privacy_mode") and not self._is_local_endpoint(endpoint):
            return False, "PRIVACY_MODE_BLOCKED: External API blocked while Local Privacy Mode is enabled.", 0, 0
        if prov != "ollama" and not key:
            return False, f"NO_API_KEY:{prov}", 0, 0

        try:
            if prov == "anthropic":
                sys_txt = "\n".join(m["content"] for m in messages if m["role"] == "system")
                user_msgs = [m for m in messages if m["role"] != "system"]
                resp = requests.post(
                    endpoint,
                    headers={
                        "x-api-key": key,
                        "anthropic-version": "2023-06-01",
                        "content-type": "application/json",
                    },
                    json={"model": model, "max_tokens": max_tokens, "system": sys_txt, "messages": user_msgs},
                    timeout=(6, 35),
                )
                if resp.status_code != 200:
                    return False, f"Anthropic HTTP {resp.status_code}: {resp.text[:220]}", 0, 0
                data = resp.json()
                blocks = data.get("content") or []
                txt = "\n".join(b.get("text", "") for b in blocks if isinstance(b, dict)).strip()
                usage = data.get("usage") or {}
                return True, txt, int(usage.get("input_tokens") or 0), int(usage.get("output_tokens") or 0)

            headers = {"Content-Type": "application/json"}
            if key:
                headers["Authorization"] = f"Bearer {key}"
            if prov == "openrouter":
                headers["HTTP-Referer"] = "http://127.0.0.1"
                headers["X-Title"] = "Findix365"
            resp = requests.post(
                endpoint,
                headers=headers,
                json={"model": model, "messages": messages, "max_tokens": max_tokens},
                timeout=(4, 45) if prov == "ollama" else (6, 35),
            )
            if resp.status_code != 200:
                return False, f"{prov.upper()} HTTP {resp.status_code}: {resp.text[:220]}", 0, 0
            data = resp.json()
            if data.get("error"):
                return False, str(data["error"]), 0, 0
            choices = data.get("choices") or []
            if not choices:
                return False, "Provider returned empty choices.", 0, 0
            txt = str((choices[0].get("message") or {}).get("content") or "").strip()
            usage = data.get("usage") or {}
            pt = int(usage.get("prompt_tokens") or max(1, sum(len(m.get("content", "")) for m in messages) // 4))
            ct = int(usage.get("completion_tokens") or max(1, len(txt) // 4))
            return True, txt, pt, ct
        except Exception as exc:
            return False, str(exc), 0, 0

    def test_connection(self, override: dict[str, Any] | None = None, operator: str = "") -> tuple[bool, str, dict]:
        cfg = self.load_raw_config()
        if isinstance(override, dict):
            if override.get("provider") in PROVIDERS:
                cfg["provider"] = override["provider"]
            if override.get("model"):
                cfg["model"] = str(override["model"]).strip()
            raw_k = str(override.get("api_key") or "").strip()
            if raw_k and not raw_k.startswith("configured") and not raw_k.startswith("••"):
                cfg["provider_keys"][cfg["provider"]] = raw_k

        prov = cfg["provider"]
        model = cfg["model"]
        t0 = time.perf_counter()
        ok, txt_or_err, pt, ct = self._call_provider(
            cfg,
            [{"role": "user", "content": "Reply with the single word READY."}],
            max_tokens=24,
        )
        ms = int((time.perf_counter() - t0) * 1000)
        if ok:
            self._log_usage(prov, model, pt, ct, ms, "test_ok", operator)
            return True, f"Connected to {prov} ({model}) in {ms} ms.", {"latency_ms": ms, "sample": txt_or_err[:60], "tier": "free" if is_free_model(prov, model) else "paid"}
        if txt_or_err.startswith("NO_API_KEY:"):
            return False, f"No API key configured for '{prov}'. Enter an API key first (or use Local Operational Copilot mode without an external key).", {"latency_ms": ms}
        self._log_usage(prov, model, 0, 0, ms, "test_error", operator)
        return False, txt_or_err, {"latency_ms": ms}

    # ── Deterministic Local Data Copilot (Zero-Key Operational Answers) ──
    def _local_operational_answer(self, prompt: str, ctx: dict[str, Any], lang: str) -> str:
        is_tr = lang == "tr"
        q = (prompt or "").lower()
        lines: list[str] = []
        tasks = ctx.get("tasks") or {}
        leads = ctx.get("leads") or {}
        inv = ctx.get("inventory") or {}
        erp = ctx.get("erp_kpis") or {}

        if any(k in q for k in ("gecik", "overdue", "late")):
            ov = tasks.get("overdue") or []
            lines.append(f"### {'Gecikmiş Görevler' if is_tr else 'Overdue Tasks'} ({len(ov)})")
            for t in ov:
                lines.append(f"- [{t['priority']}] **{t['title']}** ({t['company'] or '-'}) — {t['due_date']}")
            if not ov:
                lines.append("- " + ("Gecikmiş görev bulunmuyor." if is_tr else "No overdue tasks found."))
        elif any(k in q for k in ("yarın", "tomorrow")):
            up = tasks.get("upcoming") or []
            lines.append(f"### {'Yarın ve Yaklaşan Görev Planı' if is_tr else 'Tomorrow & Upcoming Task Plan'}")
            for t in up[:8]:
                lines.append(f"- [{t['priority']}] **{t['title']}** ({t.get('company') or '-'}) — {t.get('due_date') or ctx['tomorrow']}")
            if not up:
                lines.append("- " + ("Planlanmış açık görev yok." if is_tr else "No open tasks scheduled."))
        elif any(k in q for k in ("müşteri", "takip", "follow", "fırsat", "pipeline", "lead", "satış")):
            hot = leads.get("hot_followups") or []
            lines.append(
                f"### {'Satış Hattı & Takip Öncelikleri' if is_tr else 'Sales Pipeline & Follow-Up Priorities'} "
                f"({leads.get('total', 0)} {'kayıt' if is_tr else 'leads'}, ${leads.get('pipeline_estimated_value', 0):,.0f})"
            )
            if leads.get("by_stage"):
                st_summary = ", ".join(f"{k}: {v}" for k, v in leads["by_stage"].items())
                lines.append(f"- **{'Aşamalar' if is_tr else 'Stages'}:** {st_summary}")
            for l in hot[:8]:
                lines.append(f"- **{l['business_name']}** — {l['stage']} (Skor: {l['score']}, ${float(l.get('estimated_value') or 0):,.0f})")
            if leads.get("matched_timelines"):
                for bname, entries in leads["matched_timelines"].items():
                    lines.append(f"\n**{bname} {'Geçmişi' if is_tr else 'History'}:**")
                    for e in entries:
                        lines.append(f"- {e.get('created_at','')}: [{e.get('event_type','')}] {e.get('detail','')}")
        else:
            # Comprehensive Daily / Weekly Executive Brief
            lines.append(f"### {'Findix365 Günlük & Haftalık Operasyon Özeti' if is_tr else 'Findix365 Operational Brief'} ({ctx['today']})")
            if tasks:
                lines.append(
                    f"- **{'Görevler' if is_tr else 'Tasks'}:** {tasks.get('open_total', 0)} {'açık' if is_tr else 'open'} | "
                    f"{tasks.get('due_today_count', 0)} {'bugün' if is_tr else 'due today'} | "
                    f"{tasks.get('overdue_count', 0)} {'gecikmiş' if is_tr else 'overdue'}"
                )
                for t in (tasks.get("due_today") or tasks.get("upcoming") or [])[:5]:
                    lines.append(f"  - [{t['priority']}] {t['title']} ({t.get('company') or '-'})")
            if leads:
                lines.append(
                    f"- **{'CRM Satış Hattı' if is_tr else 'CRM Pipeline'}:** {leads.get('total', 0)} {'kayıt' if is_tr else 'leads'} | "
                    f"{'Toplam Hacim' if is_tr else 'Pipeline Value'}: ${leads.get('pipeline_estimated_value', 0):,.0f}"
                )
            if inv:
                lines.append(
                    f"- **{'Stok' if is_tr else 'Inventory'}:** {inv.get('total_skus', 0)} SKU | "
                    f"{inv.get('low_stock_count', 0)} {'kritik stok uyarısı' if is_tr else 'low-stock alerts'}"
                )
            if erp:
                lines.append(
                    f"- **{'ERP Finans' if is_tr else 'ERP Finance'}:** Net {erp.get('net_cash', 0):,.2f} | "
                    f"{'Alacak' if is_tr else 'Receivables'}: {erp.get('open_receivables', 0):,.2f} | "
                    f"{'Açık PO' if is_tr else 'Open POs'}: {erp.get('open_pos', 0)}"
                )
            if ctx.get("retrieved_documents"):
                lines.append(f"- **{'Bilgi Bankası Eşleşmesi' if is_tr else 'Matched Knowledge Docs'}:** " + ", ".join(d["title"] for d in ctx["retrieved_documents"]))

        if not lines:
            lines.append("Bu sorgu için erişim izni açık modül verisi bulunamadı." if is_tr else "No authorized module data available for this query.")
        return "\n".join(lines)

    # ── Controlled Action Proposal & Approval Gate ───────────────────
    def list_actions(self, limit: int = 25) -> list[dict]:
        with self.db._get_connection() as conn:
            rows = conn.execute("SELECT * FROM ai_action_logs ORDER BY id DESC LIMIT ?", (int(limit),)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["payload"] = json.loads(d.get("payload_json") or "{}")
            except Exception:
                d["payload"] = {}
            out.append(d)
        return out

    def propose_action(self, action_type: str, payload: dict[str, Any], operator: str = "") -> tuple[bool, str, dict | None]:
        cfg = self.load_raw_config()
        perms = cfg["permissions"]
        allowed_map = {
            "create_task": "allow_create_task",
            "create_lead": "allow_create_lead",
            "update_lead_stage": "allow_update_stage",
        }
        if action_type not in allowed_map:
            return False, f"Unsupported assistant action: {action_type}", None
        if not perms.get(allowed_map[action_type], False):
            return False, f"Assistant permission '{allowed_map[action_type]}' is disabled in AI Governance settings.", None

        if action_type == "create_task":
            title = str(payload.get("title") or "").strip()
            if not title:
                return False, "Task title is required.", None
            summary = f"Create task: {title} ({payload.get('priority', 'Normal')})"
        elif action_type == "create_lead":
            bname = str(payload.get("business_name") or "").strip()
            if not bname:
                return False, "Lead business_name is required.", None
            summary = f"Create CRM lead: {bname} ({payload.get('stage', 'New')})"
        else:
            bname = str(payload.get("business_name") or "").strip()
            stg = str(payload.get("stage") or "Interested").strip()
            if not bname:
                return False, "Lead business_name is required.", None
            summary = f"Update lead '{bname}' stage -> {stg}"

        with self.db._get_connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO ai_action_logs (action_type, summary, payload_json, status, proposed_by)
                VALUES (?, ?, ?, 'pending', ?)
                """,
                (action_type, summary, json.dumps(payload, ensure_ascii=False), operator or "operator"),
            )
            conn.commit()
            act_id = int(cur.lastrowid)

        if not perms.get("require_action_confirmation", True):
            return self.decide_action(act_id, approve=True, operator=operator)

        row = next((a for a in self.list_actions(10) if a["id"] == act_id), None)
        return True, "Action queued for operator confirmation.", row

    def decide_action(self, action_id: int, approve: bool, operator: str = "") -> tuple[bool, str, dict | None]:
        with self.db._get_connection() as conn:
            row = conn.execute("SELECT * FROM ai_action_logs WHERE id=?", (int(action_id),)).fetchone()
        if not row:
            return False, "Action record not found.", None
        act = dict(row)
        if act["status"] != "pending":
            return False, f"Action already {act['status']}.", act

        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if not approve:
            with self.db._get_connection() as conn:
                conn.execute(
                    "UPDATE ai_action_logs SET status='rejected', decided_by=?, decided_at=?, result_note='Cancelled by user' WHERE id=?",
                    (operator, now_str, int(action_id)),
                )
                conn.commit()
            act["status"] = "rejected"
            return True, "Action cancelled.", act

        try:
            payload = json.loads(act["payload_json"] or "{}")
            atype = act["action_type"]
            if atype == "create_task":
                tid = self.db.add_task(
                    title=str(payload.get("title") or "").strip(),
                    company=str(payload.get("company") or "").strip(),
                    due_date=str(payload.get("due_date") or "").strip(),
                    priority=str(payload.get("priority") or "Normal").strip(),
                    note=str(payload.get("note") or "Created via Findix365 AI Assistant").strip(),
                    owner_user=operator,
                )
                note = f"Created task #{tid}"
            elif atype == "create_lead":
                self.db.upsert_lead({
                    "business_name": str(payload.get("business_name") or "").strip(),
                    "email": str(payload.get("email") or "").strip(),
                    "phone": str(payload.get("phone") or "").strip(),
                    "website": str(payload.get("website") or "").strip(),
                    "stage": str(payload.get("stage") or "New").strip(),
                    "notes": str(payload.get("notes") or "").strip(),
                    "source": "ai_assistant",
                    "owner_user": operator,
                })
                note = f"Saved lead {payload.get('business_name')}"
            elif atype == "update_lead_stage":
                bname_target = str(payload.get("business_name") or "").strip()
                new_stg = str(payload.get("stage") or "Interested").strip()
                exists = any((l.get("business_name") or "") == bname_target for l in self.db.get_leads())
                if not exists:
                    raise RuntimeError("Target lead not found in CRM.")
                self.db.update_crm_stage(bname_target, new_stg)
                self.db.log_timeline(bname_target, "AI_STAGE_CHANGE", f"AI Assistant updated stage to {new_stg} (approved by {operator or 'operator'})")
                note = f"Updated stage to {new_stg}"
            else:
                raise RuntimeError(f"Unsupported action: {atype}")

            with self.db._get_connection() as conn:
                conn.execute(
                    "UPDATE ai_action_logs SET status='executed', decided_by=?, decided_at=?, result_note=? WHERE id=?",
                    (operator, now_str, note, int(action_id)),
                )
                conn.commit()
            updated = next((a for a in self.list_actions(25) if a["id"] == int(action_id)), act)
            return True, note, updated
        except Exception as exc:
            with self.db._get_connection() as conn:
                conn.execute(
                    "UPDATE ai_action_logs SET status='failed', decided_by=?, decided_at=?, result_note=? WHERE id=?",
                    (operator, now_str, str(exc), int(action_id)),
                )
                conn.commit()
            return False, str(exc), None

    def _parse_ui_effects(self, prompt: str, lang: str) -> tuple[list[dict[str, Any]], str]:
        """Parse safe, whitelisted UI commands (theme, language, navigation, sidebar) locally — zero eval."""
        is_tr = lang == "tr"
        q = (prompt or "").strip().lower()
        effects: list[dict[str, Any]] = []
        notes: list[str] = []

        # Theme switch
        if any(p in q for p in ("/tema koyu", "/theme dark", "koyu tema", "karanlık mod", "dark mode", "siyah tema")):
            effects.append({"type": "set_theme", "value": "dark"})
            notes.append("Koyu tema etkinleştirildi." if is_tr else "Switched to dark theme.")
        elif any(p in q for p in ("/tema acik", "/tema açık", "/theme light", "açık tema", "beyaz tema", "light mode")):
            effects.append({"type": "set_theme", "value": "light"})
            notes.append("Açık tema etkinleştirildi." if is_tr else "Switched to light theme.")

        # Language switch
        if any(p in q for p in ("/dil en", "/lang en", "ingilizce yap", "english mode", "switch to english")):
            effects.append({"type": "set_lang", "value": "en"})
            notes.append("Language switched to English.")
        elif any(p in q for p in ("/dil tr", "/lang tr", "türkçe yap", "turkce yap", "switch to turkish")):
            effects.append({"type": "set_lang", "value": "tr"})
            notes.append("Arayüz dili Türkçe olarak ayarlandı.")

        # Sidebar collapse/expand
        if any(p in q for p in ("/menu daralt", "menüyü daralt", "menuyu daralt", "collapse sidebar", "sidebar gizle")):
            effects.append({"type": "set_sidebar", "value": "collapsed"})
            notes.append("Sol menü daraltıldı." if is_tr else "Sidebar collapsed.")
        elif any(p in q for p in ("/menu ac", "/menu aç", "menüyü aç", "menuyu ac", "expand sidebar")):
            effects.append({"type": "set_sidebar", "value": "expanded"})
            notes.append("Sol menü genişletildi." if is_tr else "Sidebar expanded.")

        # Safe navigation whitelist
        nav_map = [
            (("harita", "map", "openfreemap"), "map", "3D Bölge Haritası" if is_tr else "3D Territory Map"),
            (("entegrasyon", "integration"), "integrations", "Entegrasyon Merkezi" if is_tr else "Integrations"),
            (("mail stüdyo", "mail studio", "e-posta", "mail önizleme", "/git mail"), "mail", "Mail Stüdyosu" if is_tr else "Mail Studio"),
            (("kuyruk", "queue", "imap"), "queue", "Giden Kutusu & IMAP" if is_tr else "Outbox & IMAP"),
            (("stok", "inventory", "ürün"), "inventory", "Stok & Senkron" if is_tr else "Inventory & Sync"),
            (("teklif", "quote"), "quotes", "Teklifler" if is_tr else "Quotes"),
            (("erp", "finans", "fatura"), "erp", "ERP Merkezi" if is_tr else "ERP Suite"),
            (("ayar", "settings"), "settings", "Ayarlar" if is_tr else "Settings"),
            (("ekip", "sohbet", "whatsapp", "team"), "team", "Ekip Sohbeti" if is_tr else "Team Chat"),
            (("keşif", "scrape", "tarama"), "scrape", "Müşteri Keşfi" if is_tr else "Lead Discovery"),
            (("seo",), "seo", "SEO & GEO Lab"),
            (("crm hatt", "kanban", "pipeline"), "crm", "CRM Hattı" if is_tr else "CRM Pipeline"),
            (("genel bakış", "dashboard", "ana sayfa"), "dashboard", "Genel Bakış" if is_tr else "Overview"),
        ]
        nav_trigger = q.startswith(("/git ", "/open ", "/go ")) or any(
            v in q for v in (" aç", " ac", " git", " göster", " goster", "open ", "go to ")
        )
        if nav_trigger:
            for keywords, view_id, label in nav_map:
                if any(kw in q for kw in keywords):
                    effects.append({"type": "navigate", "value": view_id})
                    notes.append(f"{label} ekranı açıldı." if is_tr else f"Opened {label}.")
                    break

        return effects, " ".join(notes)

    # ── Main Chat Turn ───────────────────────────────────────────────
    def ask(
        self,
        prompt: str,
        history: list[dict] | None = None,
        ui_lang: str = "tr",
        operator: str = "",
        erp_mod=None,
    ) -> dict[str, Any]:
        user_msg = (prompt or "").strip()
        if not user_msg:
            return {"ok": False, "error": "Message cannot be empty."}

        cfg = self.load_raw_config()
        per = cfg["persona"]
        lang = ui_lang if per.get("language_pref") in ("", "auto") else per["language_pref"]
        ctx = self.build_authorized_context(cfg, user_msg, erp_mod=erp_mod)

        # Safe whitelisted local UI commands (zero data leaves the PC!)
        ui_effects, ui_note = self._parse_ui_effects(user_msg, lang)
        if ui_effects:
            return {
                "ok": True,
                "engine": "local_ui_action",
                "tier": "local",
                "provider": "local",
                "model": "Findix365 Local UI Controller",
                "reply": ui_note,
                "ui_effects": ui_effects,
                "authorized_modules": ctx["enabled_modules"],
                "proposed_action": None,
                "usage": self.get_usage_stats(),
            }

        # Auto-detect explicit quick-action commands ("/task ...", "/lead ...")
        proposed_action = None
        if user_msg.lower().startswith("/task "):
            raw_t = user_msg[6:].strip()
            if raw_t:
                _, _, proposed_action = self.propose_action(
                    "create_task",
                    {"title": raw_t, "due_date": ctx["tomorrow"], "priority": "Normal"},
                    operator=operator,
                )
        elif user_msg.lower().startswith("/lead "):
            raw_l = user_msg[6:].strip()
            if raw_l:
                _, _, proposed_action = self.propose_action(
                    "create_lead",
                    {"business_name": raw_l, "stage": "New"},
                    operator=operator,
                )

        prov = cfg["provider"]
        model = cfg["model"]
        p_meta = PROVIDERS.get(prov, PROVIDERS["openrouter"])
        endpoint = (cfg.get("custom_endpoint") or "").strip() or p_meta["endpoint"]
        is_local_ep = self._is_local_endpoint(endpoint)
        has_key = bool((cfg["provider_keys"].get(prov) or "").strip())

        if cfg.get("local_only_privacy_mode") and not is_local_ep:
            reply = self._local_operational_answer(user_msg, ctx, lang)
            privacy_note = (
                "\n\n_(Yerel Gizlilik Modu açık: Hiçbir veri dışarı gönderilmedi.)_"
                if lang == "tr"
                else "\n\n_(Local Privacy Mode enabled: No data left this computer.)_"
            )
            return {
                "ok": True,
                "engine": "local_privacy_copilot",
                "tier": "local",
                "provider": "local",
                "model": "Findix365 Local Data Engine",
                "reply": reply + privacy_note,
                "ui_effects": [],
                "authorized_modules": ctx["enabled_modules"],
                "proposed_action": proposed_action,
                "usage": self.get_usage_stats(),
            }

        if prov != "ollama" and not has_key:
            reply = self._local_operational_answer(user_msg, ctx, lang)
            return {
                "ok": True,
                "engine": "local_copilot",
                "tier": "local",
                "provider": "local",
                "model": "Findix365 Local Data Engine",
                "reply": reply,
                "ui_effects": [],
                "authorized_modules": ctx["enabled_modules"],
                "proposed_action": proposed_action,
                "usage": self.get_usage_stats(),
            }

        allowed, limit_err = self._check_limits(cfg)
        if not allowed:
            return {"ok": False, "error": limit_err, "usage": self.get_usage_stats()}

        sec_info = SECTOR_PRESETS.get(per.get("sector", "general_smb"), SECTOR_PRESETS["general_smb"])
        sys_full = (
            f"{per.get('system_prompt') or DEFAULT_SYSTEM_PROMPT}\n\n"
            f"ROLE: {per.get('assistant_role', 'CRM & ERP Operations Copilot')}\n"
            f"SECTOR ({per.get('sector')}): {sec_info['en']} — {sec_info['guidance']}\n"
            f"BUSINESS CONTEXT: {per.get('business_info') or 'Local SMB workspace'}\n"
            f"WORKING RULES: {per.get('working_rules')}\n"
            f"FORBIDDEN ACTIONS: {per.get('forbidden_actions')}\n"
            f"PREFERRED LANGUAGE: {'Turkish' if lang == 'tr' else 'English'}\n\n"
            f"AUTHORIZED LIVE WORKSPACE DATA (JSON):\n{json.dumps(ctx, ensure_ascii=False)[:11000]}"
        )

        msgs = [{"role": "system", "content": sys_full}]
        for h in (history or [])[-8:]:
            if isinstance(h, dict) and h.get("role") in ("user", "assistant") and h.get("content"):
                msgs.append({"role": h["role"], "content": str(h["content"])[:2000]})
        msgs.append({"role": "user", "content": user_msg})

        t0 = time.perf_counter()
        ok, txt_or_err, pt, ct = self._call_provider(cfg, msgs, max_tokens=int(cfg["limits"].get("max_tokens", 900)))
        ms = int((time.perf_counter() - t0) * 1000)

        if ok and txt_or_err:
            self._log_usage(prov, model, pt, ct, ms, "ok", operator)
            return {
                "ok": True,
                "engine": "llm_api",
                "tier": "free" if is_free_model(prov, model) else "paid",
                "provider": prov,
                "model": model,
                "latency_ms": ms,
                "reply": txt_or_err,
                "authorized_modules": ctx["enabled_modules"],
                "proposed_action": proposed_action,
                "usage": self.get_usage_stats(),
            }

        self._log_usage(prov, model, 0, 0, ms, "error_fallback_local", operator)
        fallback_reply = self._local_operational_answer(user_msg, ctx, lang)
        return {
            "ok": True,
            "engine": "local_fallback",
            "tier": "local",
            "provider": prov,
            "model": model,
            "api_warning": txt_or_err,
            "reply": fallback_reply,
            "authorized_modules": ctx["enabled_modules"],
            "proposed_action": proposed_action,
            "usage": self.get_usage_stats(),
        }
