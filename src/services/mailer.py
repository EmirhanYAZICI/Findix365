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
  apply_spintax,
  build_plain_text_template,
  generate_subject,
  personalize_template,
  render_html_template,
  select_sector_template,
)

logger = get_logger("mailer")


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

    if not host_str or host_str.lower() == "webmail":
      if "@" in sender_str:
        host_str = f"mail.{sender_str.split('@')[1]}"
        port = 465
        ssl = True

    if sender_str and ("gmail.com" in sender_str.lower() or host_str.lower() == "gmail"):
      host_str = "smtp.gmail.com"
      port = 587
      ssl = False

    try:
      port_int = int(port)
    except (TypeError, ValueError):
      port_int = 465

    use_ssl = ssl if ssl is not None else (port_int == 465)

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

        smtp.login(sender_str, password)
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
    raw_subject = subject_override.strip() if subject_override and subject_override.strip() else generate_subject(profile=prof)
    tpl_dict = select_sector_template(query)

    if custom_plain_text and custom_plain_text.strip():
      raw_text = custom_plain_text.replace("{business_name}", business_name)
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
    sender_domain = clean_sender.split("@", 1)[1].strip() if "@" in clean_sender else "local.findix24"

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
      return (code == 250), f"SMTP connection and authentication succeeded (Code: {code})."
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
