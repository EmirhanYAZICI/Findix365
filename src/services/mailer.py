from email.header import Header
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate, make_msgid
import os
import smtplib
import ssl as ssl_lib
import time

from src.core.config import active_profile
from src.core.logger import get_logger
from src.services.templates import (
  _inject_company,
  apply_spintax,
  build_plain_text_template,
  generate_subject,
  personalize_template,
  render_html_template,
  select_sector_template,
)

logger = get_logger("mailer")

MAIL_PROVIDER_PRESETS: dict[str, dict] = {
  "zoho_com": {
    "id": "zoho_com",
    "label": "Zoho Mail (Global .com)",
    "smtp_host": "smtp.zoho.com",
    "smtp_port": 465,
    "imap_host": "imap.zoho.com",
    "imap_port": 993,
    "use_ssl": True,
    "note": "Use a Zoho App Password when 2FA is enabled.",
  },
  "zoho_eu": {
    "id": "zoho_eu",
    "label": "Zoho Mail (Europe .eu)",
    "smtp_host": "smtp.zoho.eu",
    "smtp_port": 465,
    "imap_host": "imap.zoho.eu",
    "imap_port": 993,
    "use_ssl": True,
    "note": "Recommended for EU/TR Zoho Mail accounts hosted in Europe.",
  },
  "zoho_in": {
    "id": "zoho_in",
    "label": "Zoho Mail (India .in)",
    "smtp_host": "smtp.zoho.in",
    "smtp_port": 465,
    "imap_host": "imap.zoho.in",
    "imap_port": 993,
    "use_ssl": True,
    "note": "Use a Zoho App Password when 2FA is enabled.",
  },
  "gmail": {
    "id": "gmail",
    "label": "Google / Gmail",
    "smtp_host": "smtp.gmail.com",
    "smtp_port": 587,
    "imap_host": "imap.gmail.com",
    "imap_port": 993,
    "use_ssl": False,
    "note": "Requires a 16-character Google App Password (2-Step Verification).",
  },
  "office365": {
    "id": "office365",
    "label": "Microsoft 365 / Outlook",
    "smtp_host": "smtp.office365.com",
    "smtp_port": 587,
    "imap_host": "outlook.office365.com",
    "imap_port": 993,
    "use_ssl": False,
    "note": "Enable SMTP AUTH in Microsoft 365 Admin Center for the mailbox.",
  },
  "yandex": {
    "id": "yandex",
    "label": "Yandex Mail",
    "smtp_host": "smtp.yandex.com",
    "smtp_port": 465,
    "imap_host": "imap.yandex.com",
    "imap_port": 993,
    "use_ssl": True,
    "note": "Use an App Password generated in Yandex ID Security settings.",
  },
  "roundcube": {
    "id": "roundcube",
    "label": "Roundcube / Own Domain",
    "smtp_host": "",
    "smtp_port": 465,
    "imap_host": "",
    "imap_port": 993,
    "use_ssl": True,
    "note": "Roundcube is a webmail UI: enter mail.yourdomain.com (SSL 465 / IMAP 993 or TLS 587) with your mailbox password.",
  },
  "custom": {
    "id": "custom",
    "label": "Custom SMTP / IMAP",
    "smtp_host": "",
    "smtp_port": 465,
    "imap_host": "",
    "imap_port": 993,
    "use_ssl": True,
    "note": "Enter your hosting provider SMTP/IMAP server details.",
  },
}


def _normalize_smtp_host(raw_host: str) -> str:
  """Strip accidental http(s):// schemes, trailing paths, or inline :port from SMTP host input."""
  h = str(raw_host or "").strip()
  if "://" in h:
    h = h.split("://", 1)[1]
  if "/" in h:
    h = h.split("/", 1)[0]
  if ":" in h and not h.startswith("["):
    h = h.rsplit(":", 1)[0]
  return h.strip()


def resolve_mail_defaults(sender: str = "", host: str = "", port=None, ssl: bool | None = None) -> tuple[str, int, bool]:
  """Resolve SMTP host, port, and SSL mode with Zoho region, Gmail, Office 365, Yandex, Roundcube & custom SMTP support."""
  sender_low = str(sender or "").strip().lower()
  sender_domain = sender_low.rsplit("@", 1)[1].strip() if "@" in sender_low else ""
  host_str = _normalize_smtp_host(host)
  host_low = host_str.lower()

  port_val = port
  use_ssl = ssl

  if host_low in MAIL_PROVIDER_PRESETS and host_low != "custom":
    preset = MAIL_PROVIDER_PRESETS[host_low]
    return preset["smtp_host"], int(preset["smtp_port"]), bool(preset["use_ssl"])

  if not host_str or host_low == "webmail":
    if sender_domain in ("gmail.com", "googlemail.com"):
      return "smtp.gmail.com", 587, False
    if sender_domain == "zoho.eu" or sender_domain.endswith(".zoho.eu"):
      return "smtp.zoho.eu", 465, True
    if sender_domain == "zoho.in" or sender_domain.endswith(".zoho.in"):
      return "smtp.zoho.in", 465, True
    if sender_domain == "zoho.com.au" or sender_domain.endswith(".zoho.com.au"):
      return "smtp.zoho.com.au", 465, True
    if sender_domain == "zoho.com" or sender_domain.endswith(".zoho.com"):
      return "smtp.zoho.com", 465, True
    if sender_domain in ("outlook.com", "hotmail.com", "live.com", "office365.com") or sender_domain.endswith(".onmicrosoft.com"):
      return "smtp.office365.com", 587, False
    if sender_domain in ("yandex.com", "yandex.ru", "yandex.com.tr", "yandex.by", "yandex.kz", "yandex.ua", "ya.ru"):
      return "smtp.yandex.com", 465, True
    if sender_domain:
      return f"mail.{sender_domain}", 465, True

  if host_low == "gmail" or (sender_domain in ("gmail.com", "googlemail.com") and not host_str):
    return "smtp.gmail.com", 587, False

  if host_low == "zoho":
    return "smtp.zoho.com", 465, True
  if host_low == "office365":
    return "smtp.office365.com", 587, False

  try:
    port_int = int(port_val) if port_val is not None and str(port_val).strip() != "" else (587 if "office365" in host_low else 465)
  except (TypeError, ValueError):
    port_int = 587 if "office365" in host_low else 465

  if use_ssl is None:
    use_ssl = port_int == 465
  elif port_int in (587, 2525, 25):
    use_ssl = False
  elif port_int == 465:
    use_ssl = True

  return host_str, port_int, bool(use_ssl)


def send_verification_code_email(
  to_email: str,
  code: str,
  company_name: str = "Findix365",
  profile: dict | None = None,
) -> tuple[bool, str]:
  """Deliver a 6-digit login verification code via any configured SMTP server (Roundcube/cPanel/Zoho/Gmail/O365/custom)."""
  prof = profile if isinstance(profile, dict) else active_profile()
  sender = str(prof.get("smtp_email") or "").strip()
  login_user = str(prof.get("smtp_username") or sender).strip()
  password = str(prof.get("smtp_password") or "").strip()
  if not sender or not password:
    return False, "SMTP_NOT_CONFIGURED: Configure your company SMTP / Roundcube credentials in Settings -> Mail & Templates."

  host, port, use_ssl = resolve_mail_defaults(
    sender=sender,
    host=str(prof.get("smtp_host") or ""),
    port=prof.get("smtp_port"),
    ssl=prof.get("smtp_ssl"),
  )
  if not host:
    return False, "SMTP_NOT_CONFIGURED: SMTP host is empty. Set mail.yourdomain.com (Port 465 SSL or 587 STARTTLS) or pick a mail preset."

  clean_to = str(to_email or "").strip().lower()
  brand = str(company_name or prof.get("display_name") or "Findix365").strip()
  subj = f"{brand} — Login Verification Code / Giriş Doğrulama Kodu"

  msg = MIMEMultipart("alternative")
  msg["From"] = formataddr((encode_header_safe(brand), sender))
  msg["To"] = clean_to
  msg["Date"] = formatdate(localtime=True)
  msg["Message-ID"] = make_msgid(domain=sender.split("@", 1)[1] if "@" in sender else "findix365.local")
  msg["Subject"] = encode_header_safe(subj)

  plain = (
    f"{brand} — Findix365 Verification Code\n\n"
    f"Your 6-digit sign-in code / 6 haneli giriş kodunuz: {code}\n\n"
    "This code expires in 10 minutes and can only be used once.\n"
    "Bu kod 10 dakika geçerlidir ve yalnızca bir kez kullanılabilir.\n"
  )
  html = (
    f'<div style="font-family:Inter,Arial,sans-serif;max-width:460px;margin:0 auto;padding:24px;'
    f'border:1px solid #e2e8f0;border-radius:10px;background:#ffffff;color:#0f172a">'
    f'<div style="font-size:20px;font-weight:800;margin-bottom:8px">{brand}</div>'
    f'<p style="font-size:13px;color:#475569;margin:0 0 14px">'
    f'Use the code below to verify your authorized email and unlock Findix365:<br/>'
    f'Yetkili e-posta adresinizi doğrulayıp Findix365 oturumunu açmak için aşağıdaki kodu girin:</p>'
    f'<div style="font-size:30px;font-weight:800;letter-spacing:0.22em;text-align:center;'
    f'padding:14px;border-radius:8px;background:#eef4ff;border:1px solid #c8daf8;color:#0837a0">{code}</div>'
    f'<p style="font-size:11.5px;color:#64748b;margin:14px 0 0">'
    f'Expires in 10 minutes · Single-use code · 10 dakika geçerlidir.</p></div>'
  )
  msg.attach(MIMEText(plain, "plain", "utf-8"))
  msg.attach(MIMEText(html, "html", "utf-8"))

  ctx = ssl_lib.create_default_context()
  try:
    if use_ssl:
      with smtplib.SMTP_SSL(host, port, timeout=15, context=ctx) as server:
        server.login(login_user, password)
        server.sendmail(sender, [clean_to], msg.as_string())
    else:
      with smtplib.SMTP(host, port, timeout=15) as server:
        server.ehlo()
        server.starttls(context=ctx)
        server.ehlo()
        server.login(login_user, password)
        server.sendmail(sender, [clean_to], msg.as_string())
    return True, f"Verification email sent to {clean_to} via {host}:{port}."
  except Exception as exc:
    logger.warning("Verification OTP send failed for %s via %s:%s: %s", clean_to, host, port, exc)
    return False, f"SMTP send failed ({host}:{port}): {exc}. Check host (e.g. mail.yourdomain.com), port (465 SSL / 587 TLS), and password."


def encode_header_safe(text: str) -> str:
  """RFC 2047 UTF-8 safe subject/header encoding."""
  clean = (text or "").replace("\r", " ").replace("\n", " ").strip()
  try:
    clean.encode("ascii")
    return clean
  except UnicodeEncodeError:
    return str(Header(clean, "utf-8"))


def encode_addr_safe(display_name: str, email_addr: str) -> str:
  """RFC 2047 UTF-8 safe From address formatting."""
  clean_name = (display_name or "").replace("\r", " ").replace("\n", " ").strip()
  clean_addr = (email_addr or "").replace("\r", "").replace("\n", "").strip()
  try:
    clean_name.encode("ascii")
    return formataddr((clean_name, clean_addr))
  except UnicodeEncodeError:
    return formataddr((str(Header(clean_name, "utf-8")), clean_addr))


class MailerService:
  @property
  def p(self) -> dict:
    """Always resolve the active profile dynamically so company switches take effect immediately."""
    return active_profile()

  def connect_smtp(self, sender=None, password=None, host=None, port=None, ssl=None):
    """Connect and authenticate to SMTP over TLS; returns (connection, error_msg)."""
    prof = self.p
    if sender is None:
      sender = prof.get("smtp_email", "")
    if password is None:
      password = prof.get("smtp_password", "")
    if host is None:
      host = prof.get("smtp_host", "")
    if port is None:
      port = prof.get("smtp_port", 465)

    sender_str = str(sender).strip() if sender else ""
    host_str   = str(host).strip() if host else ""

    if not sender_str or not password:
      return None, "Sender email address or SMTP password is missing."

    host_str, port_int, use_ssl = resolve_mail_defaults(sender=sender_str, host=host_str, port=port, ssl=ssl)

    attempt = 0
    last_error = "Unknown error"
    tls_ctx = ssl_lib.create_default_context()
    while attempt < 3:
      try:
        if use_ssl:
          smtp = smtplib.SMTP_SSL(host_str, port_int, timeout=12, context=tls_ctx)
          smtp.ehlo()
        else:
          smtp = smtplib.SMTP(host_str, port_int, timeout=12)
          smtp.ehlo()
          smtp.starttls(context=tls_ctx)
          smtp.ehlo()

        smtp.login(str(prof.get("smtp_username") or sender_str).strip(), password)
        return smtp, ""
      except smtplib.SMTPAuthenticationError as exc:
        logger.error("SMTP authentication failed: %s", exc)
        return None, "SMTP authentication failed (check password or App Password)."
      except Exception as exc:
        attempt += 1
        last_error = str(exc)
        logger.warning("SMTP connection failed (attempt %s/3): %s", attempt, last_error)
        time.sleep(2)

    logger.error("Could not connect to SMTP (sender: %s, host: %s): %s", sender_str, host_str, last_error)
    return None, f"Connection failed ({host_str}): {last_error}"

  @staticmethod
  def _local_logo_attachment(profile: dict) -> MIMEImage | None:
    """Attach a local company logo file as an inline MIMEImage (cid:company_logo)."""
    path = str(profile.get("logo_local") or "").strip()
    if not path or not os.path.isfile(path):
      return None
    if os.path.getsize(path) > 2_000_000:
      logger.warning("Local logo exceeds 2 MB limit: %s", path)
      return None
    try:
      with open(path, "rb") as f:
        img = MIMEImage(f.read())
      img.add_header("Content-ID", "<company_logo>")
      img.add_header("Content-Disposition", "inline", filename=os.path.basename(path))
      return img
    except Exception as exc:
      logger.warning("Failed to package local logo (%s): %s", path, exc)
      return None

  def prepare_email(
    self,
    business_name: str,
    email_addr: str,
    query: str = "general",
    sender: str | None = None,
    custom_plain_text: str | None = None,
    mail_format: str | None = None,
    attach_logo: bool = True,
    personalize: bool = False,
    subject_override: str | None = None,
  ) -> MIMEMultipart:
    """
    Build an RFC 5322 / RFC 2047 compliant multipart email.
    Default format 'clean_logo' uses plain-text-style body + inline signature logo.
    """
    prof = self.p
    if sender is None:
      sender = prof.get("smtp_email", "")

    selected_fmt = mail_format or prof.get("default_mail_format") or "clean_logo"
    raw_subj_base = subject_override.strip() if subject_override and subject_override.strip() else generate_subject(profile=prof)
    raw_subject = apply_spintax(_inject_company(raw_subj_base, prof))
    tpl_dict = select_sector_template(query)

    if custom_plain_text and custom_plain_text.strip():
      raw_text = _inject_company(custom_plain_text.replace("{business_name}", business_name), prof)
      plain_content = apply_spintax(raw_text)
    else:
      plain_content = build_plain_text_template(business_name, tpl_dict, profile=prof)

    if personalize and email_addr:
      plain_content, _ = personalize_template(
        plain_content,
        email_addr=email_addr,
        business_name=business_name,
        query=query,
        use_ai=False,
        profile=prof,
      )

    logo_img = self._local_logo_attachment(prof) if (attach_logo and selected_fmt == "clean_logo") else None
    logo_src = "cid:company_logo" if logo_img is not None else prof.get("logo_url", "")

    html_content = render_html_template(
      business_name,
      tpl_dict,
      profile=prof,
      mail_format=selected_fmt,
      attach_logo=attach_logo,
      plain_text_override=plain_content,
      logo_src=logo_src,
    )

    alt_part = MIMEMultipart("alternative")
    alt_part.attach(MIMEText(plain_content, "plain", "utf-8"))
    if html_content:
      alt_part.attach(MIMEText(html_content, "html", "utf-8"))

    if logo_img is not None and html_content:
      msg = MIMEMultipart("related")
      msg.attach(alt_part)
      msg.attach(logo_img)
    else:
      msg = alt_part

    clean_sender = (sender or "").replace("\r", "").replace("\n", "").strip()
    clean_recipient = (email_addr or "").replace("\r", "").replace("\n", "").strip()
    sender_domain = clean_sender.split("@", 1)[1].strip() if "@" in clean_sender else "local.findix365"

    msg["From"]         = encode_addr_safe(prof.get("display_name", ""), clean_sender)
    msg["To"]           = clean_recipient
    msg["Subject"]      = encode_header_safe(raw_subject)
    msg["Date"]         = formatdate(localtime=True)
    msg["Message-ID"]   = make_msgid(domain=sender_domain)
    if clean_sender:
      msg["Reply-To"]   = clean_sender
    msg["MIME-Version"] = "1.0"

    return msg

  def test_smtp_connection(
    self, sender=None, password=None, host=None, port=None, ssl_override=None
  ) -> tuple[bool, str]:
    """Verify SMTP TLS + AUTH + NOOP health without sending an email."""
    smtp, err = self.connect_smtp(sender, password, host, port, ssl_override)
    if not smtp:
      return False, err
    try:
      code, _ = smtp.noop()
      smtp.quit()
      ok = (code == 250)
      msg = f"SMTP connection and authentication succeeded (Code: {code})." if ok else f"SMTP server returned unexpected NOOP code: {code}."
      return ok, msg
    except Exception as exc:
      return False, f"SMTP NOOP error: {exc}"

  def send_test_email(
    self,
    sender: str,
    password: str,
    mail_format: str | None = None,
    attach_logo: bool = True,
    custom_plain_text: str | None = None,
  ) -> tuple[bool, str]:
    """Send a self-addressed test email using the chosen format."""
    smtp, err = self.connect_smtp(sender, password)
    if not smtp:
      return False, f"SMTP connection failed: {err}"

    try:
      prof = self.p
      raw_subject = "TEST - " + generate_subject(profile=prof)
      msg = self.prepare_email(
        business_name="Example Partner LLC",
        email_addr=sender,
        query="general",
        sender=sender,
        custom_plain_text=custom_plain_text,
        mail_format=mail_format,
        attach_logo=attach_logo,
        subject_override=raw_subject,
      )
      smtp.sendmail(sender, sender, msg.as_string())
      return True, "Test email sent successfully."
    except Exception as exc:
      logger.error("Test email failed: %s", exc)
      return False, f"Error: {exc}"
    finally:
      try:
        smtp.quit()
      except Exception:
        pass
