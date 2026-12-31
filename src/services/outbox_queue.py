"""
src/services/outbox_queue.py
----------------------------
Persistent SQLite anti-spam mail queue, spam/DNS (MX/SPF/DMARC) diagnostics,
and 3 safe dispatch modes:
  1) Manual Draft Mode (.eml X-Unsent: 1, mailto:, or single confirmed send)
  2) Controlled Batch Mode (fixed count with randomized delays, then auto-stop)
  3) Smart Drip Scheduler (spreads high-volume lists via hourly/daily quotas)
"""
from __future__ import annotations

import datetime
import math
import random
import re
import smtplib
import threading
import time
import urllib.parse

import requests

from src.core.config import active_profile
from src.core.logger import get_logger
from src.database.db_core import db
from src.services.mailer import MailerService
from src.services.templates import (
  build_plain_text_template,
  generate_subject,
  personalize_template,
  render_html_template,
  select_sector_template,
)

logger = get_logger("outbox_queue")

_SPAM_TRIGGER_WORDS = (
  "100% free",
  "act now",
  "click here",
  "guaranteed profit",
  "limited time",
  "urgent offer",
  "free money",
  "buy now",
  "cash bonus",
  "winner",
  "last chance",
  "risk free",
)

_FREE_WEBMAIL_DOMAINS = frozenset({
  "gmail.com", "hotmail.com", "outlook.com", "yahoo.com", "yandex.com", "icloud.com", "live.com",
})


def analyze_spam_risk(
  subject: str,
  body_text: str,
  sender_email: str = "",
  mail_format: str = "clean_logo",
) -> dict:
  """Compute a 0-100 deliverability risk score (lower is safer) from content and sender signals."""
  risk = 0
  warnings: list[str] = []
  good_signals: list[str] = []

  subj = (subject or "").strip()
  body = (body_text or "").strip()
  combined_low = f"{subj} {body}".lower()

  if not subj:
    risk += 25
    warnings.append("Subject line is empty (filters penalize blank subjects).")
  elif len(subj) > 78:
    risk += 10
    warnings.append("Subject line exceeds 78 characters.")
  else:
    good_signals.append("Subject length is within business standards.")

  letters = [c for c in subj if c.isalpha()]
  if len(letters) >= 6 and sum(1 for c in letters if c.isupper()) / len(letters) > 0.55:
    risk += 22
    warnings.append("Excessive UPPERCASE letters in subject line.")

  if subj.count("!") >= 2 or body.count("!") >= 4 or "??" in combined_low:
    risk += 15
    warnings.append("Multiple exclamation/question marks (!! / ??) trigger spam filters.")

  hit_words = [w for w in _SPAM_TRIGGER_WORDS if w in combined_low]
  if hit_words:
    risk += min(35, 12 * len(hit_words))
    warnings.append(f"Promotional trigger phrases found: {', '.join(hit_words[:4])}")
  else:
    good_signals.append("No aggressive promotional spam phrases detected.")

  links = re.findall(r"https?://[^\s<>\"']+", body)
  if len(links) > 2:
    risk += 18
    warnings.append(f"Body contains {len(links)} links (keep cold B2B emails to at most 1 signature link).")
  else:
    good_signals.append("Link density is natural and minimal.")

  words = body.split()
  if len(words) < 15:
    risk += 12
    warnings.append("Message is very short (<15 words), which can resemble automated blasts.")
  elif len(words) > 230:
    risk += 10
    warnings.append("Message is long (>230 words); concise outreach improves reply rates.")

  if mail_format == "newsletter":
    risk += 16
    warnings.append("Card-style HTML newsletters are more likely to route to Promotions or Spam tabs.")
  else:
    good_signals.append("Plain-text-style layout reads like direct human correspondence.")

  if "@" in (sender_email or ""):
    dom = sender_email.split("@", 1)[1].strip().lower()
    if dom in _FREE_WEBMAIL_DOMAINS:
      risk += 15
      warnings.append(f"Free webmail ({dom}) should be capped at 30-50 emails per day.")
    else:
      good_signals.append(f"Using custom business domain ({dom}).")

  risk = min(100, max(0, risk))
  if risk >= 50:
    level = "High"
  elif risk >= 25:
    level = "Medium"
  else:
    level = "Low"

  return {
    "risk_score": risk,
    "safety_score": 100 - risk,
    "level": level,
    "warnings": warnings,
    "good_signals": [s.strip() for s in good_signals],
  }


def check_domain_deliverability_dns(email_or_domain: str) -> dict:
  """Query live MX, SPF, and DMARC records via Cloudflare DNS-over-HTTPS (DoH)."""
  raw = (email_or_domain or "").strip().lower()
  domain = raw.split("@", 1)[1] if "@" in raw else raw
  domain = domain.replace("https://", "").replace("http://", "").split("/")[0].strip()
  if domain.startswith("www."):
    domain = domain[4:]

  if not domain or "." not in domain:
    return {
      "ok": False,
      "domain": domain,
      "error": "No valid sender email or domain configured.",
    }

  headers = {"accept": "application/dns-json"}

  def _query_doh(qname: str, qtype: str) -> list[str]:
    url = f"https://cloudflare-dns.com/dns-query?name={urllib.parse.quote(qname)}&type={qtype}"
    resp = requests.get(url, headers=headers, timeout=6)
    if resp.status_code != 200:
      return []
    answers = resp.json().get("Answer") or []
    return [str(a.get("data") or "").strip().strip('"') for a in answers if a.get("data")]

  checks: list[dict] = []
  score = 0

  try:
    mx_records = _query_doh(domain, "MX")
    if mx_records:
      score += 30
      checks.append({"name": "MX (Mail Exchanger)", "ok": True, "detail": mx_records[0][:90]})
    else:
      checks.append({"name": "MX (Mail Exchanger)", "ok": False, "detail": "No MX record found."})

    txt_records = _query_doh(domain, "TXT")
    spf_list = [t for t in txt_records if "v=spf1" in t.lower()]
    if spf_list:
      spf = spf_list[0]
      strict = ("-all" in spf.lower()) or ("~all" in spf.lower())
      score += 35 if strict else 20
      checks.append({"name": "SPF Record", "ok": True, "detail": spf[:110]})
    else:
      checks.append({
        "name": "SPF Record",
        "ok": False,
        "detail": "Missing. Add a TXT record such as 'v=spf1 a mx ~all' to prevent spoofing flags.",
      })

    dmarc_records = _query_doh(f"_dmarc.{domain}", "TXT")
    dmarc_list = [t for t in dmarc_records if "v=dmarc1" in t.lower()]
    if dmarc_list:
      score += 35
      checks.append({"name": "DMARC Record", "ok": True, "detail": dmarc_list[0][:110]})
    else:
      checks.append({
        "name": "DMARC Record",
        "ok": False,
        "detail": f"Missing. Recommended TXT record at '_dmarc.{domain}': 'v=DMARC1; p=quarantine; rua=mailto:info@{domain}'.",
      })

    return {
      "ok": True,
      "domain": domain,
      "dns_score": score,
      "status": "Strong Corporate DNS" if score >= 80 else ("Partial Configuration" if score >= 45 else "High Deliverability Risk (Missing DNS)"),
      "checks": checks,
    }
  except Exception as exc:
    logger.warning("DNS DoH query failed (%s): %s", domain, exc)
    return {
      "ok": False,
      "domain": domain,
      "dns_score": 0,
      "status": f"DNS lookup failed: {exc}",
      "checks": checks,
    }


def calculate_delivery_plan(
  pending_count: int,
  min_delay_sec: int,
  max_delay_sec: int,
  hourly_limit: int,
  daily_limit: int,
) -> dict:
  """Calculate a transparent pacing schedule for queued outreach."""
  cnt = max(0, int(pending_count))
  if cnt == 0:
    return {"days": 0, "hours_today": 0.0, "summary": "No pending messages in queue."}

  avg_gap = (max(15, min_delay_sec) + max(min_delay_sec, max_delay_sec)) / 2.0 + 25.0
  pace_per_hour = max(1, min(int(hourly_limit), int(3600 // max(1.0, avg_gap))))
  effective_daily = max(1, int(daily_limit))

  days_needed = int(math.ceil(cnt / effective_daily))
  today_batch = min(cnt, effective_daily)
  hours_today = round(today_batch / max(1, pace_per_hour), 1)

  summary = (
    f"{cnt} emails are paced safely: up to {pace_per_hour}/hour and {effective_daily}/day "
    f"({min_delay_sec}-{max_delay_sec}s randomized delays + batch cooldowns) - "
    f"{today_batch} today (~{hours_today}h), completing over {days_needed} day(s)."
  )
  return {
    "pending": cnt,
    "pace_per_hour": pace_per_hour,
    "daily_limit": effective_daily,
    "today_batch": today_batch,
    "hours_today": hours_today,
    "days_needed": days_needed,
    "summary": summary,
  }


class OutboxQueueManager:
  """Non-blocking background mail queue worker with per-message SMTP session hygiene."""

  def __init__(self, target_db=None, db_getter=None) -> None:
    self._static_db = target_db
    self._db_getter = db_getter
    self._lock = threading.Lock()
    self._stop_event = threading.Event()
    self._worker_thread: threading.Thread | None = None

    self.config: dict = {
      "min_delay_sec": 55,
      "max_delay_sec": 125,
      "batch_pause_every": 5,
      "batch_pause_sec": 150,
      "hourly_limit": 20,
      "daily_limit": 80,
      "cooldown_days": 7,
    }
    self._state: dict = {
      "mode": "idle",  # idle | auto | batch
      "running": False,
      "status": "Ready (Manual Draft or Smart Drip Queue available)",
      "batch_remaining": 0,
      "session_sent": 0,
      "session_errors": 0,
      "next_send_eta_sec": 0,
      "last_sent_to": "",
    }

  @property
  def _db(self):
    if self._db_getter is not None:
      return self._db_getter()
    return self._static_db or db

  def update_config(self, body: dict) -> dict:
    with self._lock:
      if "min_delay_sec" in body:
        self.config["min_delay_sec"] = max(10, min(900, int(body["min_delay_sec"])))
      if "max_delay_sec" in body:
        self.config["max_delay_sec"] = max(self.config["min_delay_sec"], min(1800, int(body["max_delay_sec"])))
      if "hourly_limit" in body:
        self.config["hourly_limit"] = max(1, min(120, int(body["hourly_limit"])))
      if "daily_limit" in body:
        self.config["daily_limit"] = max(1, min(500, int(body["daily_limit"])))
      if "cooldown_days" in body:
        self.config["cooldown_days"] = max(0, min(90, int(body["cooldown_days"])))
      if "batch_pause_every" in body:
        self.config["batch_pause_every"] = max(1, min(50, int(body["batch_pause_every"])))
      if "batch_pause_sec" in body:
        self.config["batch_pause_sec"] = max(15, min(1200, int(body["batch_pause_sec"])))
      return dict(self.config)

  def get_status(self) -> dict:
    summary = self._db.queue_summary()
    with self._lock:
      cfg_copy = dict(self.config)
      st_copy = dict(self._state)
    plan = calculate_delivery_plan(
      pending_count=summary.get("pending", 0),
      min_delay_sec=cfg_copy["min_delay_sec"],
      max_delay_sec=cfg_copy["max_delay_sec"],
      hourly_limit=cfg_copy["hourly_limit"],
      daily_limit=cfg_copy["daily_limit"],
    )
    return {
      "state": st_copy,
      "config": cfg_copy,
      "counts": summary,
      "plan": plan,
      "items": self._db.list_queued_mail(limit=60),
    }

  def enqueue_targets(self, body: dict) -> dict:
    self.update_config(body)
    targets = body.get("targets") or []
    prof = active_profile()
    res = self._db.enqueue_mail_batch(
      items=targets,
      subject=str(body.get("subject") or "").strip(),
      body_text=str(body.get("text") or "").strip(),
      mail_format=str(body.get("format") or prof.get("default_mail_format") or "clean_logo"),
      attach_logo=bool(body.get("attach_logo", True)),
      personalize=bool(body.get("personalize", True)),
      company=str(prof.get("display_name") or ""),
      cooldown_days=self.config["cooldown_days"],
      force=bool(body.get("force", False)),
    )
    return {"ok": True, "added_report": res, "queue": self.get_status()}

  def prepare_item_preview(self, item_id: int | None = None, logo_data_uri: str = "") -> dict | None:
    """Prepare the next queued email for manual review or .eml download."""
    item = self._db.get_next_queued_mail(item_id=item_id)
    if not item:
      return None

    prof = active_profile()
    bname = item["business_name"]
    recipient = item["email"]
    fmt = item.get("mail_format") or "clean_logo"
    attach_logo = bool(item.get("attach_logo", 1))
    subject = (item.get("subject") or "").strip() or generate_subject(profile=prof)
    tpl_dict = select_sector_template("general")

    plain = (item.get("body_text") or "").strip()
    if plain:
      plain = plain.replace("{business_name}", bname)
    else:
      plain = build_plain_text_template(bname, tpl_dict, profile=prof)

    if item.get("personalize", 1):
      plain, rev_note = personalize_template(plain, email_addr=recipient, business_name=bname, profile=prof)
    else:
      rev_note = "Standard copy"

    html = render_html_template(
      bname,
      tpl_dict,
      profile=prof,
      mail_format=fmt,
      attach_logo=attach_logo,
      plain_text_override=plain,
      logo_src=logo_data_uri if attach_logo else "",
    )

    mailto_url = (
      f"mailto:{urllib.parse.quote(recipient)}"
      f"?subject={urllib.parse.quote(subject)}"
      f"&body={urllib.parse.quote(plain)}"
    )

    return {
      "id": item["id"],
      "business_name": bname,
      "email": recipient,
      "subject": subject,
      "text": plain,
      "html": html,
      "format": fmt,
      "attach_logo": attach_logo,
      "rev_note": rev_note,
      "mailto_url": mailto_url,
      "eml_url": f"/api/mail/queue/eml?item_id={item['id']}",
    }

  def build_eml_draft_bytes(self, item_id: int | None = None) -> tuple[str, bytes] | None:
    """Generate an RFC 5322 .eml draft (X-Unsent: 1) ready to open in Outlook or Thunderbird."""
    item = self._db.get_next_queued_mail(item_id=item_id)
    if not item:
      return None
    mailer = MailerService()
    msg = mailer.prepare_email(
      business_name=item["business_name"],
      email_addr=item["email"],
      query="general",
      custom_plain_text=item.get("body_text") or None,
      mail_format=item.get("mail_format") or "clean_logo",
      attach_logo=bool(item.get("attach_logo", 1)),
      personalize=bool(item.get("personalize", 1)),
      subject_override=item.get("subject") or None,
    )
    msg["X-Unsent"] = "1"
    safe_slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", item["business_name"])[:36] or "draft"
    return f"draft_{item['id']}_{safe_slug}.eml", msg.as_bytes()

  def mark_item_manual_done(self, item_id: int, action: str = "sent") -> dict:
    item = self._db.get_next_queued_mail(item_id=item_id)
    if not item:
      return {"ok": False, "error": "Queue item not found."}
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    if action == "skip":
      self._db.update_queue_status(item_id, "skipped", error_msg="Skipped manually")
    else:
      self._db.update_queue_status(item_id, "sent", sent_at=now_str)
      self._db.mark_email_sent(item["business_name"])
      self._db.add_campaign_log(item["business_name"], item["email"], "MAIL", "SENT", active_profile().get("display_name", ""))
      self._db.log_timeline(item["business_name"], "MAIL", f"Manually confirmed corporate email sent ({item['email']}).")
    return {"ok": True, "queue": self.get_status()}

  def send_one_now(
    self,
    item_id: int | None = None,
    override_subject: str | None = None,
    override_text: str | None = None,
  ) -> tuple[bool, str]:
    """Send a single queued email over a fresh SMTP session and close immediately."""
    item = self._db.get_next_queued_mail(item_id=item_id)
    if not item:
      return False, "No pending items remaining in queue."

    prof = active_profile()
    sender = str(prof.get("smtp_email", "")).strip()
    password = str(prof.get("smtp_password", "")).strip()
    mailer = MailerService()
    smtp, err = mailer.connect_smtp(sender, password)
    if not smtp:
      return False, f"SMTP Connection Error: {err}"

    try:
      subject = (override_subject if override_subject is not None else item.get("subject")) or None
      body_txt = (override_text if override_text is not None else item.get("body_text")) or None
      msg = mailer.prepare_email(
        business_name=item["business_name"],
        email_addr=item["email"],
        query="general",
        sender=sender,
        custom_plain_text=body_txt,
        mail_format=item.get("mail_format") or "clean_logo",
        attach_logo=bool(item.get("attach_logo", 1)),
        personalize=bool(item.get("personalize", 1)) and (override_text is None),
        subject_override=subject,
      )
      smtp.sendmail(sender, item["email"], msg.as_string())
      try:
        smtp.quit()
      except Exception:
        pass

      now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
      self._db.update_queue_status(item["id"], "sent", sent_at=now_str)
      self._db.mark_email_sent(item["business_name"])
      self._db.add_campaign_log(item["business_name"], item["email"], "MAIL", "SENT", prof.get("display_name", ""))
      self._db.log_timeline(item["business_name"], "MAIL", f"Outreach email sent -> {item['email']}")
      with self._lock:
        self._state["last_sent_to"] = f"{item['business_name']} ({item['email']})"
      return True, f"Sent: {item['business_name']} ({item['email']})"
    except smtplib.SMTPRecipientsRefused as exc:
      try:
        smtp.quit()
      except Exception:
        pass
      self._db.update_queue_status(item["id"], "bounced", error_msg=f"Recipient refused: {exc}")
      self._db.add_campaign_log(item["business_name"], item["email"], "MAIL", "BOUNCE", prof.get("display_name", ""))
      return False, f"Recipient refused (Bounce): {item['email']}"
    except Exception as exc:
      try:
        smtp.quit()
      except Exception:
        pass
      self._db.update_queue_status(item["id"], "failed", error_msg=str(exc))
      return False, f"Send failed ({item['email']}): {exc}"

  def start_worker(self, mode: str = "auto", batch_size: int = 10) -> tuple[int, dict]:
    with self._lock:
      if self._state["running"]:
        return 409, {"error": "Queue worker is already running."}
      self._stop_event.clear()
      self._state.update({
        "mode": mode,
        "running": True,
        "status": "Queue scheduler started...",
        "batch_remaining": int(batch_size) if mode == "batch" else 0,
        "session_sent": 0,
        "session_errors": 0,
        "next_send_eta_sec": 0,
      })

    def _run() -> None:
      try:
        while not self._stop_event.is_set():
          item = self._db.get_next_queued_mail()
          if not item:
            with self._lock:
              self._state["status"] = "All pending queue items processed."
            break

          with self._lock:
            cur_cfg = dict(self.config)
            cur_mode = self._state["mode"]
            rem = self._state["batch_remaining"]

          if cur_mode == "batch" and rem <= 0:
            with self._lock:
              self._state["status"] = f"Controlled batch finished ({self._state['session_sent']} sent)."
            break

          sent_today = self._db.sent_today_count()
          if sent_today >= cur_cfg["daily_limit"]:
            with self._lock:
              self._state["status"] = (
                f"Daily safety limit reached ({sent_today}/{cur_cfg['daily_limit']}). "
                "Remaining queue items preserved for tomorrow."
              )
            break

          sent_hour = self._db.sent_last_hour_count()
          if sent_hour >= cur_cfg["hourly_limit"]:
            with self._lock:
              self._state["status"] = (
                f"Hourly quota reached ({sent_hour}/{cur_cfg['hourly_limit']}); cooling down for 10 min..."
              )
              self._state["next_send_eta_sec"] = 600
            if self._interruptible_wait(600):
              break
            continue

          ok, msg = self.send_one_now(item_id=item["id"])
          with self._lock:
            if ok:
              self._state["session_sent"] += 1
              if cur_mode == "batch":
                self._state["batch_remaining"] = max(0, self._state["batch_remaining"] - 1)
            else:
              self._state["session_errors"] += 1
            self._state["status"] = msg

          if not ok and "SMTP Connection Error" in msg:
            break

          next_item = self._db.get_next_queued_mail()
          with self._lock:
            done_batch = (cur_mode == "batch" and self._state["batch_remaining"] <= 0)
            sess_sent = self._state["session_sent"]
          if not next_item or done_batch or self._stop_event.is_set():
            continue

          wait_sec = random.randint(cur_cfg["min_delay_sec"], cur_cfg["max_delay_sec"])
          if sess_sent > 0 and (sess_sent % max(1, cur_cfg["batch_pause_every"]) == 0):
            wait_sec += random.randint(max(30, cur_cfg["batch_pause_sec"] - 30), cur_cfg["batch_pause_sec"] + 30)

          if self._interruptible_wait(wait_sec):
            break
      finally:
        with self._lock:
          self._state["running"] = False
          self._state["mode"] = "idle"
          self._state["next_send_eta_sec"] = 0
          if self._stop_event.is_set():
            self._state["status"] = "Queue paused (remaining records preserved)."

    self._worker_thread = threading.Thread(target=_run, daemon=True)
    self._worker_thread.start()
    return 200, {"ok": True, "queue": self.get_status()}

  def _interruptible_wait(self, seconds: int) -> bool:
    for rem in range(max(1, int(seconds)), 0, -1):
      if self._stop_event.is_set():
        return True
      with self._lock:
        self._state["next_send_eta_sec"] = rem
      time.sleep(1.0)
    with self._lock:
      self._state["next_send_eta_sec"] = 0
    return self._stop_event.is_set()

  def requeue_failed(self) -> dict:
    updated = 0
    try:
      with self._db._get_connection() as conn:
        cur = conn.execute("UPDATE mail_queue SET status='pending', error_msg='' WHERE status='failed'")
        conn.commit()
        updated = int(cur.rowcount or 0)
    except Exception as exc:
      logger.error("Failed to requeue failed items: %s", exc)
    return {"ok": True, "requeued": updated, "queue": self.get_status()}

  def pause(self) -> dict:
    self._stop_event.set()
    with self._lock:
      self._state["status"] = "Pausing..."
    return self.get_status()


outbox_manager = OutboxQueueManager()
