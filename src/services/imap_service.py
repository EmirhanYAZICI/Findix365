"""
src/services/imap_service.py
----------------------------
RFC 3501 / RFC 2047 compliant read-only IMAP reply and bounce tracker.
Uses readonly=True and BODY.PEEK so personal inbox messages stay unread while
distinguishing real customer replies, RFC 3834 auto-replies, and DSN bounces.
"""
from __future__ import annotations

import email as emaillib
from email.header import decode_header
from email.utils import parseaddr
import imaplib
import re
import ssl
import threading
import time
from collections import OrderedDict

from src.core.config import APP_SETTINGS, active_profile
from src.core.logger import get_logger
from src.database.db_core import db

logger = get_logger("imap_service")

_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
_YANDEX_DOMAINS = frozenset({"yandex.com", "yandex.ru", "yandex.com.tr", "yandex.by", "yandex.kz", "yandex.ua", "ya.ru"})
_SEEN_KEYS_MAX = 5000


def decode_mime_header_safe(raw_val: str | None) -> str:
  """Decode RFC 2047 MIME headers safely into UTF-8 text."""
  if not raw_val:
    return ""
  parts: list[str] = []
  try:
    for chunk, enc in decode_header(raw_val):
      if isinstance(chunk, bytes):
        charset = enc or "utf-8"
        try:
          parts.append(chunk.decode(charset, errors="replace"))
        except LookupError:
          parts.append(chunk.decode("utf-8", errors="replace"))
      else:
        parts.append(str(chunk))
    return "".join(parts).strip()
  except Exception:
    return str(raw_val).strip()


def detect_imap_host(smtp_email: str, smtp_host: str = "", explicit_imap: str = "") -> str:
  if explicit_imap and explicit_imap.strip():
    return explicit_imap.strip()
  email_lower = (smtp_email or "").strip().lower()
  email_domain = email_lower.rsplit("@", 1)[1].strip() if "@" in email_lower else ""
  srv_lower = (smtp_host or "").strip().lower()
  if email_domain in ("gmail.com", "googlemail.com") or srv_lower == "smtp.gmail.com":
    return "imap.gmail.com"
  if email_domain in ("outlook.com", "hotmail.com", "live.com", "office365.com") or email_domain.endswith(".onmicrosoft.com") or "office365" in srv_lower:
    return "outlook.office365.com"
  if email_domain in _YANDEX_DOMAINS or srv_lower in ("smtp.yandex.com", "imap.yandex.com", "smtp.yandex.ru", "imap.yandex.ru", "yandex"):
    return "imap.yandex.com"
  if email_domain in ("yahoo.com", "yahoo.com.tr"):
    return "imap.mail.yahoo.com"
  if email_domain == "zoho.eu" or email_domain.endswith(".zoho.eu") or "zoho.eu" in srv_lower or "zoho_eu" in srv_lower:
    return "imap.zoho.eu"
  if email_domain == "zoho.in" or email_domain.endswith(".zoho.in") or "zoho.in" in srv_lower or "zoho_in" in srv_lower:
    return "imap.zoho.in"
  if email_domain == "zoho.com.au" or email_domain.endswith(".zoho.com.au") or "zoho.com.au" in srv_lower or "zoho_au" in srv_lower:
    return "imap.zoho.com.au"
  if email_domain == "zoho.com" or email_domain.endswith(".zoho.com") or "zoho.com" in srv_lower or srv_lower in ("zoho", "zoho_com"):
    return "imap.zoho.com"
  if srv_lower.startswith("smtp."):
    return "imap." + srv_lower[5:]
  if srv_lower.startswith("mail."):
    return srv_lower
  if email_domain:
    return f"mail.{email_domain}"
  return srv_lower


def classify_incoming_headers(
  from_hdr: str,
  subject_hdr: str,
  auto_submitted: str = "",
  precedence: str = "",
  x_autoreply: str = "",
) -> str:
  """
  Classify incoming message headers into:
  - 'bounce': Delivery Status Notification / Mailer-Daemon / Postmaster failure
  - 'auto_reply': Vacation / Out-of-Office / RFC 3834 automated response
  - 'human_reply': Genuine reply from a contact
  """
  from_low = (from_hdr or "").lower()
  subj_low = (subject_hdr or "").lower()
  auto_low = (auto_submitted or "").strip().lower()
  prec_low = (precedence or "").strip().lower()
  xauto_low = (x_autoreply or "").strip().lower()

  bounce_senders = ("mailer-daemon", "postmaster@", "mail delivery subsystem", "noreply-dmarc")
  bounce_subjects = (
    "delivery status notification",
    "undeliverable",
    "undelivered mail",
    "mail delivery failed",
    "returned mail",
    "failure notice",
  )
  if any(b in from_low for b in bounce_senders) or any(b in subj_low for b in bounce_subjects):
    return "bounce"

  ooo_subjects = (
    "automatic reply",
    "auto-reply",
    "autoreply",
    "out of office",
    "ooo:",
  )
  if (
    (auto_low and auto_low != "no")
    or prec_low in ("bulk", "junk", "list", "auto_reply")
    or xauto_low in ("yes", "true", "1")
    or any(s in subj_low for s in ooo_subjects)
  ):
    return "auto_reply"

  return "human_reply"


class ImapService:
  """Read-only (INBOX readonly + BODY.PEEK) IMAP reply and bounce monitor."""

  def __init__(self) -> None:
    self._lock = threading.Lock()
    self._seen_keys: OrderedDict[str, None] = OrderedDict()
    self._auto_running = False
    self._stop_event = threading.Event()
    self._thread: threading.Thread | None = None
    self._last_check_at: str = ""
    self._total_bounces: int = 0
    self._total_replies: int = 0
    self._last_result: dict = {
      "ok": True,
      "status": "Idle",
      "human_replies": 0,
      "bounces": 0,
      "auto_replies": 0,
      "matched_leads": [],
    }

  def get_status(self) -> dict:
    with self._lock:
      last_res = dict(self._last_result)
      return {
        "auto_running": self._auto_running,
        "auto_polling": self._auto_running,
        "last_check_at": self._last_check_at,
        "last_check": self._last_check_at,
        "bounces_marked": max(self._total_bounces, int(last_res.get("bounces", 0) or 0)),
        "replies_found": max(self._total_replies, int(last_res.get("human_replies", 0) or 0)),
        "auto_replies_found": int(last_res.get("auto_replies", 0) or 0),
        "last_summary": str(last_res.get("status") or "Idle"),
        "last_result": last_res,
      }

  def test_connection(
    self,
    email_addr: str | None = None,
    password: str | None = None,
    host: str | None = None,
    port: int = 993,
  ) -> tuple[bool, str, dict]:
    prof = active_profile()
    user = (email_addr if email_addr is not None else prof.get("smtp_email", "")).strip()
    pwd = (password if password is not None else prof.get("smtp_password", "")).strip()
    imap_host = detect_imap_host(user, prof.get("smtp_host", ""), explicit_imap=host or prof.get("imap_host", ""))

    if not user or not pwd:
      return False, "Email and password are required to test IMAP.", {"host": imap_host}
    if not imap_host:
      return False, "Could not determine IMAP server hostname.", {"host": ""}

    ctx = ssl.create_default_context()
    conn = None
    try:
      conn = imaplib.IMAP4_SSL(imap_host, int(port or 993), ssl_context=ctx, timeout=12)
      conn.login(user, pwd)
      typ, box_data = conn.select("INBOX", readonly=True)
      total_msgs = int(box_data[0].decode("ascii", errors="ignore")) if (typ == "OK" and box_data and box_data[0]) else 0
      _, unseen_data = conn.uid("search", None, "UNSEEN")
      unseen_count = len(unseen_data[0].split()) if (unseen_data and unseen_data[0]) else 0
      return True, f"IMAP connected ({imap_host}:{int(port or 993)}, Unread: {unseen_count}).", {
        "host": imap_host,
        "total_inbox": total_msgs,
        "unseen": unseen_count,
      }
    except imaplib.IMAP4.error as exc:
      return False, f"IMAP authentication error ({imap_host}): {exc}", {"host": imap_host}
    except Exception as exc:
      return False, f"IMAP connection error ({imap_host}): {exc}", {"host": imap_host}
    finally:
      if conn is not None:
        try:
          conn.logout()
        except Exception:
          pass

  def check_inbox_once(self, target_db=None, max_uids: int = 40) -> dict:
    """
    Scan recent unseen inbox messages via BODY.PEEK without marking personal
    mail as read; routes matched replies and bounces into the CRM database.
    """
    active_db = target_db or db
    prof = active_profile()
    user = str(prof.get("smtp_email", "")).strip()
    pwd = str(prof.get("smtp_password", "")).strip()
    imap_host = detect_imap_host(user, prof.get("smtp_host", ""), explicit_imap=prof.get("imap_host", ""))

    now_str = time.strftime("%Y-%m-%d %H:%M:%S")
    if not user or not pwd:
      res = {
        "ok": False,
        "status": "SMTP/IMAP email or password is not configured.",
        "host": imap_host,
        "human_replies": 0,
        "bounces": 0,
        "auto_replies": 0,
        "matched_leads": [],
      }
      with self._lock:
        self._last_check_at = now_str
        self._last_result = res
      return res

    leads_by_mail: dict[str, dict] = {}
    for lead in active_db.get_leads():
      m = str(lead.get("email") or "").strip().lower()
      if m and "@" in m:
        leads_by_mail[m] = lead

    ctx = ssl.create_default_context()
    human_cnt = 0
    bounce_cnt = 0
    auto_cnt = 0
    matched_names: list[str] = []
    conn = None

    def _is_seen(key: str) -> bool:
      with self._lock:
        return key in self._seen_keys

    def _mark_seen(*keys: str) -> None:
      with self._lock:
        for k in keys:
          self._seen_keys[k] = None
          self._seen_keys.move_to_end(k)
        while len(self._seen_keys) > _SEEN_KEYS_MAX:
          self._seen_keys.popitem(last=False)

    try:
      conn = imaplib.IMAP4_SSL(imap_host, 993, ssl_context=ctx, timeout=14)
      conn.login(user, pwd)
      conn.select("INBOX", readonly=True)
      _, msgs = conn.uid("search", None, "UNSEEN")

      uid_list = msgs[0].split()[-max_uids:] if (msgs and msgs[0]) else []
      for uid_bytes in uid_list:
        uid_str = uid_bytes.decode("ascii", errors="ignore")
        dedup_uid = f"{user}:{uid_str}"
        if _is_seen(dedup_uid):
          continue

        _, data = conn.uid(
          "fetch",
          uid_bytes,
          "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE MESSAGE-ID AUTO-SUBMITTED PRECEDENCE X-AUTOREPLY X-FAILED-RECIPIENTS)])",
        )
        if not data or not isinstance(data[0], tuple):
          continue

        msg = emaillib.message_from_bytes(data[0][1])
        from_hdr = decode_mime_header_safe(msg.get("From", ""))
        subj_hdr = decode_mime_header_safe(msg.get("Subject", ""))
        msg_id = (msg.get("Message-ID") or dedup_uid).strip()
        if _is_seen(msg_id):
          continue

        _mark_seen(dedup_uid, msg_id)

        kind = classify_incoming_headers(
          from_hdr=from_hdr,
          subject_hdr=subj_hdr,
          auto_submitted=msg.get("Auto-Submitted", ""),
          precedence=msg.get("Precedence", ""),
          x_autoreply=msg.get("X-Autoreply", ""),
        )

        _, sender_addr = parseaddr(from_hdr)
        sender_clean = (sender_addr or "").strip().lower()

        if kind == "bounce":
          failed_hdr = decode_mime_header_safe(msg.get("X-Failed-Recipients", ""))
          candidates = [m.lower() for m in _EMAIL_RE.findall(f"{failed_hdr} {subj_hdr}")]
          if not candidates:
            try:
              _, body_data = conn.uid("fetch", uid_bytes, "(BODY.PEEK[TEXT]<0.2048>)")
              if body_data and isinstance(body_data[0], tuple):
                snippet = body_data[0][1].decode("utf-8", errors="ignore")
                candidates = [
                  m.lower() for m in _EMAIL_RE.findall(snippet)
                  if m.lower() != user.lower() and not m.lower().startswith(("mailer-daemon", "postmaster"))
                ]
            except Exception:
              pass
          seen_cands: set[str] = set()
          for cand in candidates:
            if cand in seen_cands:
              continue
            seen_cands.add(cand)
            active_db.mark_queue_bounced(cand, reason=f"IMAP Bounce: {subj_hdr[:120]}")
            if cand in leads_by_mail:
              ln = leads_by_mail[cand]["business_name"]
              active_db.add_campaign_log(ln, cand, "MAIL", "BOUNCE", prof.get("display_name", ""))
              active_db.log_timeline(ln, "MAIL_BOUNCE", f"Delivery failed (Bounce): {subj_hdr[:120]}")
              bounce_cnt += 1
              matched_names.append(ln)
          continue

        if sender_clean not in leads_by_mail:
          continue

        lead_obj = leads_by_mail[sender_clean]
        lead_name = lead_obj["business_name"]

        if kind == "auto_reply":
          auto_cnt += 1
          active_db.log_timeline(lead_name, "AUTO_REPLY", f"Auto-reply detected (stage unchanged): {subj_hdr[:120]}")
        else:
          human_cnt += 1
          matched_names.append(lead_name)
          if (lead_obj.get("stage") or "New") in ("New", "Cold", "Follow-Up"):
            active_db.update_crm_stage(lead_name, "Interested")
          active_db.log_timeline(lead_name, "MAIL_REPLY", f"Lead replied via email ({sender_clean}): {subj_hdr[:140]}")

      res = {
        "ok": True,
        "status": f"IMAP scanned ({imap_host}): {human_cnt} replies, {bounce_cnt} bounces, {auto_cnt} auto-replies.",
        "host": imap_host,
        "human_replies": human_cnt,
        "bounces": bounce_cnt,
        "auto_replies": auto_cnt,
        "matched_leads": matched_names,
      }
    except Exception as exc:
      logger.warning("IMAP scan error (%s): %s", imap_host, exc)
      res = {
        "ok": False,
        "status": f"IMAP error ({imap_host}): {exc}",
        "host": imap_host,
        "human_replies": 0,
        "bounces": 0,
        "auto_replies": 0,
        "matched_leads": [],
      }
    finally:
      if conn is not None:
        try:
          conn.logout()
        except Exception:
          pass

    with self._lock:
      self._last_check_at = now_str
      self._total_bounces += int(res.get("bounces", 0) or 0)
      self._total_replies += int(res.get("human_replies", 0) or 0)
      self._last_result = res
    return res

  def set_auto_polling(self, enabled: bool, interval_sec: int | None = None) -> dict:
    interval = max(60, int(interval_sec or APP_SETTINGS.get("imap_poll_interval", 300)))
    with self._lock:
      if enabled and not self._auto_running:
        self._auto_running = True
        stop_ev = threading.Event()
        self._stop_event = stop_ev

        def _loop(my_stop: threading.Event) -> None:
          while not my_stop.is_set():
            self.check_inbox_once()
            my_stop.wait(timeout=interval)

        self._thread = threading.Thread(target=_loop, args=(stop_ev,), daemon=True)
        self._thread.start()
      elif not enabled and self._auto_running:
        self._auto_running = False
        self._stop_event.set()
    return self.get_status()


imap_service = ImapService()
