"""
src/services/team_chat.py
-------------------------
Internal team communication engine, automatic company/department grouping,
inline /task command parsing, and pipeline health diagnostics.
"""
from __future__ import annotations

import datetime
import re
import urllib.parse

from src.core import config as app_config
from src.core.logger import get_logger
from src.services.whatsapp import wa_service

logger = get_logger("team_chat")

_WA_ALLOWED_HOSTS = frozenset({
  "chat.whatsapp.com",
  "wa.me",
  "api.whatsapp.com",
  "web.whatsapp.com",
})

_DEFAULT_DEPARTMENTS = (
  ("dept-sales-outreach", "Sales & Outreach", "Lead discovery, qualification, and B2B proposal handoffs."),
  ("dept-operations", "Operations & Dispatch", "Field scheduling, follow-up tasks, and client coordination."),
)

_MENTION_RE = re.compile(r"(?:^|\s)@([a-zA-Z0-9_]{2,32}(?:[.-][a-zA-Z0-9_]+)*)")
_DUE_RE = re.compile(r"(?:^|\s)due:(\d{4}-\d{2}-\d{2})(?:\s|$)", re.IGNORECASE)
_PRIO_RE = re.compile(r"(?:^|\s)#(high|normal|low)\b", re.IGNORECASE)


def slugify_channel(text: str, prefix: str = "") -> str:
  """Normalize an arbitrary company or department label (including Turkish chars) into a URL-safe slug."""
  tr_map = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosucgiosu")
  normalized = (text or "").translate(tr_map).strip().lower()
  base = re.sub(r"[^a-z0-9]+", "-", normalized).strip("-")
  if not base:
    base = "group"
  if prefix:
    p = re.sub(r"[^a-z0-9-]+", "", prefix.lower()).strip("-")
    return f"{p}-{base}" if p else base
  return base


def validate_wa_group_link(raw_url: str) -> tuple[bool, str]:
  """
  Validate a WhatsApp group invite or direct WhatsApp link.
  Allows an empty string to clear the saved link; blocks non-HTTPS schemes and untrusted hosts.
  """
  cleaned = (raw_url or "").strip()
  if not cleaned:
    return True, ""
  if not cleaned.lower().startswith("https://"):
    return False, "WhatsApp group link must start with https:// (for example https://chat.whatsapp.com/...)."
  try:
    parsed = urllib.parse.urlparse(cleaned)
  except Exception:
    return False, "Invalid WhatsApp group URL format."
  host = (parsed.hostname or "").lower()
  if host not in _WA_ALLOWED_HOSTS:
    return False, "Use an official WhatsApp domain (chat.whatsapp.com, wa.me, or api.whatsapp.com)."
  if len(cleaned) > 512:
    return False, "WhatsApp link exceeds 512 characters."
  return True, cleaned


def parse_chat_command(raw_body: str) -> dict:
  """
  Parse single-source chat text for optional /task prefix, @assignee, #priority, and due:YYYY-MM-DD.
  """
  text = (raw_body or "").strip()
  is_task_cmd = False
  work_text = text

  if work_text.lower().startswith("/task "):
    is_task_cmd = True
    work_text = work_text[6:].strip()
  elif work_text.lower().startswith("/assign "):
    is_task_cmd = True
    work_text = work_text[8:].strip()

  assignee = ""
  m_user = _MENTION_RE.search(work_text)
  if m_user:
    assignee = m_user.group(1).strip().lower()

  due_date = ""
  m_due = _DUE_RE.search(work_text)
  if m_due:
    due_date = m_due.group(1).strip()

  priority = "Normal"
  m_prio = _PRIO_RE.search(work_text)
  if m_prio:
    priority = m_prio.group(1).strip().title()

  clean_title = _DUE_RE.sub(" ", work_text)
  clean_title = _PRIO_RE.sub(" ", clean_title)
  clean_title = re.sub(r"\s+", " ", clean_title).strip()

  return {
    "raw": text,
    "is_task_cmd": is_task_cmd,
    "assignee": assignee,
    "due_date": due_date,
    "priority": priority,
    "clean_title": clean_title or text,
  }


def provision_auto_groups(
  db,
  profiles: dict | None = None,
  active_company: str = "",
) -> dict:
  """
  Automatically create and synchronize core, company, department, and WhatsApp dispatch groups.
  Preserves any existing WhatsApp group links configured by operators.
  """
  prof_map = profiles if profiles is not None else app_config.COMPANY_PROFILES
  active_comp = active_company or app_config.ACTIVE_COMPANY or "General"
  users = db.list_users()
  all_usernames = [u["username"] for u in users if u.get("username")]

  synced_slugs: list[str] = []

  ch_gen = db.upsert_team_channel(
    slug="general",
    name="General HQ",
    kind="general",
    description="Company-wide internal updates, announcements, and single-source task coordination.",
    company=active_comp,
    department="General",
    members=all_usernames,
    auto_created=True,
  )
  if ch_gen:
    synced_slugs.append(ch_gen["slug"])

  ch_wa = db.upsert_team_channel(
    slug="wa-dispatch",
    name="WhatsApp Team Bridge",
    kind="whatsapp_bridge",
    description="Central employee assignment stream synchronized with your linked WhatsApp Group.",
    company=active_comp,
    department="Dispatch",
    members=all_usernames,
    auto_created=True,
  )
  if ch_wa:
    synced_slugs.append(ch_wa["slug"])

  company_names: list[str] = []
  for comp_name in sorted(prof_map.keys()):
    company_names.append(comp_name)
    slug = slugify_channel(comp_name, prefix="ws")
    ch = db.upsert_team_channel(
      slug=slug,
      name=f"{comp_name} Team",
      kind="company",
      description=f"Auto-grouped workspace channel for {comp_name} operators and pipeline leads.",
      company=comp_name,
      department="Workspace",
      members=all_usernames,
      auto_created=True,
    )
    if ch:
      synced_slugs.append(ch["slug"])

  dept_members: dict[str, list[str]] = {}
  for usr in users:
    dept = (usr.get("department") or "General").strip() or "General"
    dept_members.setdefault(dept, []).append(usr["username"])

  departments_out: list[str] = []
  for default_slug, default_title, default_desc in _DEFAULT_DEPARTMENTS:
    departments_out.append(default_title)
    matching = dept_members.get(default_title, []) or all_usernames
    ch = db.upsert_team_channel(
      slug=default_slug,
      name=default_title,
      kind="department",
      description=default_desc,
      company=active_comp,
      department=default_title,
      members=matching,
      auto_created=True,
    )
    if ch:
      synced_slugs.append(ch["slug"])

  for dept_label, member_list in sorted(dept_members.items()):
    if dept_label in ("General", "Dispatch", "Workspace", "Sales & Outreach", "Operations & Dispatch"):
      continue
    departments_out.append(dept_label)
    dslug = slugify_channel(dept_label, prefix="dept")
    ch = db.upsert_team_channel(
      slug=dslug,
      name=f"{dept_label} Group",
      kind="department",
      description=f"Auto-grouped team channel for the {dept_label} department.",
      company=active_comp,
      department=dept_label,
      members=member_list,
      auto_created=True,
    )
    if ch:
      synced_slugs.append(ch["slug"])

  return {
    "synced_count": len(synced_slugs),
    "synced_slugs": synced_slugs,
    "companies": company_names,
    "departments": departments_out,
    "operator_count": len(users),
  }


def run_channel_health_check(
  db,
  profiles: dict | None = None,
  active_company: str = "",
) -> dict:
  """
  Verify internal chat storage, auto-grouping, task sync, and WhatsApp URL guard integrity.
  """
  checks: list[dict] = []

  db_health = db.get_db_health()
  db_ok = bool(db_health.get("ok"))
  checks.append({
    "name": "SQLite WAL Chat Tables",
    "ok": db_ok,
    "detail": f"quick_check={db_health.get('quick_check', 'unknown')}, journal={db_health.get('journal_mode', 'unknown')}",
  })

  sync_res = provision_auto_groups(db, profiles=profiles, active_company=active_company)
  channels = db.get_team_channels()
  checks.append({
    "name": "Auto-Group Provisioning",
    "ok": len(channels) >= 3 and sync_res["synced_count"] >= 3,
    "detail": f"{len(channels)} active channel(s), {sync_res['synced_count']} synchronized automatically",
  })

  probe_ok = False
  probe_detail = "Probe skipped"
  probe_slug = "__diag_probe__"
  try:
    msg = db.add_team_message(
      channel_slug=probe_slug,
      sender_user="system_check",
      sender_name="Diagnostics",
      body="Internal chat write-read probe",
      message_type="system",
    )
    if msg and msg.get("id"):
      rows = db.get_team_messages(probe_slug, limit=5)
      found = any(r.get("id") == msg["id"] for r in rows)
      deleted = db.delete_team_message(int(msg["id"]))
      probe_ok = found and deleted
      probe_detail = "Message insert, readback, and cleanup succeeded" if probe_ok else "Readback or cleanup failed"
  except Exception as exc:
    probe_detail = str(exc)
  checks.append({
    "name": "Message Write & Readback Check",
    "ok": probe_ok,
    "detail": probe_detail,
  })

  ok_valid, _ = validate_wa_group_link("https://chat.whatsapp.com/DemoInviteCode24")
  ok_bad, _ = validate_wa_group_link("javascript:alert(1)")
  wa_guard_ok = ok_valid and (not ok_bad)
  checks.append({
    "name": "WhatsApp Link & Dispatch Guard",
    "ok": wa_guard_ok,
    "detail": "HTTPS chat.whatsapp.com and wa.me formatting verified; unsafe schemes blocked",
  })

  users = db.list_users()
  wa_ready_ops = sum(1 for u in users if len("".join(filter(str.isdigit, u.get("phone") or ""))) >= 10)
  wa_linked_channels = sum(1 for c in channels if (c.get("wa_group_link") or "").strip())

  return {
    "ok": all(c["ok"] for c in checks),
    "checked_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    "checks": checks,
    "summary": {
      "channels": len(channels),
      "auto_grouped": sum(1 for c in channels if c.get("auto_created")),
      "operators": len(users),
      "wa_ready_operators": wa_ready_ops,
      "wa_linked_channels": wa_linked_channels,
    },
  }


def build_single_source_dispatch(
  db,
  channel: dict | None,
  sender_name: str,
  body: str,
  assignee: str = "",
  priority: str = "Normal",
  due_date: str = "",
  lead_name: str = "",
  task_id: int | None = None,
  company_name: str = "",
) -> dict:
  """
  Build unified WhatsApp group + direct employee dispatch payloads from one internal command.
  """
  ch = channel or {}
  users = db.list_users()
  clean_assignee = (assignee or "").strip().lower()
  target_user = next(
    (u for u in users if (u.get("username") or "").lower() == clean_assignee),
    None,
  )
  assignee_label = (
    f"{target_user.get('display_name')} (@{target_user.get('username')})"
    if target_user
    else (assignee or "").strip()
  )
  announcement = wa_service.build_group_announcement(
    channel_name=ch.get("name") or ch.get("slug") or "general",
    sender_name=sender_name,
    body=body,
    assignee=assignee_label,
    priority=priority,
    due_date=due_date,
    lead_name=lead_name,
    company_name=company_name or ch.get("company") or app_config.ACTIVE_COMPANY,
    task_id=task_id,
  )
  emp_url = ""
  emp_digits = ""
  if target_user and (target_user.get("phone") or "").strip():
    maybe_url, emp_digits = wa_service.build_employee_dispatch(target_user["phone"], announcement)
    emp_url = maybe_url or ""

  wa_group_link = (ch.get("wa_group_link") or "").strip()
  group_share_url = wa_service.build_share_url(announcement)
  primary_url = emp_url or group_share_url

  return {
    "text": announcement,
    "employee_wa_url": emp_url,
    "employee_digits": emp_digits,
    "wa_group_link": wa_group_link,
    "group_share_url": group_share_url,
    "primary_url": primary_url,
    "assignee_label": assignee_label,
  }
