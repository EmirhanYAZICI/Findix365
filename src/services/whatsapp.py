import urllib.parse
import webbrowser

from src.core.config import APP_SETTINGS, active_profile
from src.core.logger import get_logger

logger = get_logger("whatsapp")


class WhatsAppService:
  def __init__(self):
    self._wa_template = (
      "Hello {business_name} Team,\n\n"
      "We are reaching out from {company_name} regarding potential collaboration "
      "and B2B solutions tailored to your upcoming projects.\n\n"
      "Would you be open to a brief introductory call this week?\n\n"
      "{website}\n"
      "{phone}"
    )

  def get_template(self) -> str:
    return self._wa_template

  def set_template(self, new_template: str) -> None:
    self._wa_template = new_template

  def clean_phone(self, phone_str: str) -> str | None:
    """Normalize a phone string to E.164-like digits for wa.me links."""
    raw = str(phone_str or "").strip()
    digits = "".join(filter(str.isdigit, raw))
    if len(digits) < 10:
      return None
    if raw.startswith("+") or len(digits) > 10:
      return digits
    cc = APP_SETTINGS.get("default_phone_code", "1")
    return f"{cc}{digits[-10:]}"

  def build_message(self, business_name: str, sector: str = "general") -> str:
    """Render a personalized WhatsApp message from the active company profile."""
    p = active_profile()
    fallback_tpl = (
      "Hello {business_name} Team,\n\n"
      "We are reaching out from {company_name} to share how we can support your "
      "business operations.\n\n{website}\n{phone}"
    )

    try:
      return self._wa_template.format(
        business_name=business_name,
        company_name=p.get("display_name", "Our Company"),
        website=p.get("website", ""),
        phone=p.get("phone", ""),
      )
    except KeyError as exc:
      logger.warning("WhatsApp template variable error (%s); using fallback.", exc)
      try:
        return fallback_tpl.format(
          business_name=business_name,
          company_name=p.get("display_name", "Our Company"),
          website=p.get("website", ""),
          phone=p.get("phone", ""),
        )
      except Exception:
        return fallback_tpl

  def build_url(self, phone_digits: str, message: str) -> str:
    """Build a WhatsApp Web click-to-chat URL."""
    return f"https://wa.me/{phone_digits}?text={urllib.parse.quote(message)}"

  def build_share_url(self, message: str) -> str:
    """Build a pre-filled WhatsApp Web compose URL ready to pick a team group."""
    return f"https://api.whatsapp.com/send?text={urllib.parse.quote(message)}"

  def build_task_announcement(self, task: dict, company_name: str = "", lang: str = "tr") -> str:
    """Format a structured emoji-free WhatsApp message for a detailed calendar task/event."""
    comp = (company_name or task.get("company") or active_profile().get("display_name") or "Findix365").strip()
    is_tr = str(lang or "tr").lower().startswith("tr")
    type_labels = (
      {"task": "Görev", "call": "Arama", "meeting": "Toplantı", "email": "E-posta", "visit": "Saha Ziyareti", "whatsapp": "WhatsApp"}
      if is_tr
      else {"task": "Task", "call": "Call", "meeting": "Meeting", "email": "Email", "visit": "Site Visit", "whatsapp": "WhatsApp"}
    )
    a_type = type_labels.get(str(task.get("activity_type") or "task"), "Plan")
    lines = [f"[{comp} | {a_type}] {task.get('title', '').strip()}"]
    dt_line = str(task.get("due_date") or "").strip()
    st = str(task.get("start_time") or "").strip()
    et = str(task.get("end_time") or "").strip()
    if st and et:
      dt_line = f"{dt_line} ({st} - {et})".strip()
    elif st:
      dt_line = f"{dt_line} ({st})".strip()
    if dt_line:
      lines.append(f"{'Tarih' if is_tr else 'Date'}: {dt_line}")
    if task.get("priority"):
      lines.append(f"{'Öncelik' if is_tr else 'Priority'}: {task.get('priority')}")
    if task.get("owner_user"):
      lines.append(f"{'Sorumlu' if is_tr else 'Owner'}: @{str(task.get('owner_user')).lstrip('@')}")
    if task.get("group_name"):
      lines.append(f"{'Ekip / Grup' if is_tr else 'Group'}: #{task.get('group_name')}")
    if task.get("lead_name"):
      lines.append(f"{'Müşteri' if is_tr else 'Lead'}: {task.get('lead_name')}")
    if task.get("participants"):
      lines.append(f"{'Katılımcılar' if is_tr else 'Participants'}: {task.get('participants')}")
    if task.get("location"):
      lines.append(f"{'Konum' if is_tr else 'Location'}: {task.get('location')}")
    if task.get("meeting_url"):
      lines.append(f"{'Toplantı Linki' if is_tr else 'Meeting URL'}: {task.get('meeting_url')}")
    rem = int(task.get("reminder_minutes") or 0)
    if rem > 0:
      lines.append(f"{'Hatırlatıcı' if is_tr else 'Reminder'}: {rem} {'dk önce' if is_tr else 'min before'}")
    rec = str(task.get("recurrence") or "none")
    if rec != "none":
      lines.append(f"{'Tekrar' if is_tr else 'Repeat'}: {rec}")
    if task.get("note"):
      lines.append("")
      lines.append(str(task.get("note")).strip())
    return "\n".join(lines).strip()

  def build_group_announcement(
    self,
    channel_name: str,
    sender_name: str,
    body: str,
    assignee: str = "",
    priority: str = "Normal",
    due_date: str = "",
    lead_name: str = "",
    company_name: str = "",
    task_id: int | None = None,
  ) -> str:
    """Format a structured, emoji-free WhatsApp dispatch notice from an internal team chat item."""
    comp = (company_name or active_profile().get("display_name") or "Findix365").strip()
    lines = [f"[{comp} | #{channel_name or 'general'}]"]
    if task_id:
      lines.append(f"Assignment #{task_id} ({priority or 'Normal'} Priority)")
    if assignee:
      lines.append(f"Assignee: {assignee}")
    if due_date:
      lines.append(f"Due Date: {due_date}")
    if lead_name:
      lines.append(f"Account: {lead_name}")
    lines.append("")
    lines.append((body or "").strip())
    lines.append("")
    lines.append(f"Issued via Findix365 by {sender_name or 'Team Lead'}")
    return "\n".join(lines).strip()

  def build_employee_dispatch(self, phone_str: str, announcement: str) -> tuple[str | None, str]:
    """Build a direct wa.me dispatch URL for an operator phone when valid digits exist."""
    digits = self.clean_phone(phone_str)
    if not digits:
      return None, ""
    return self.build_url(digits, announcement), digits

  def open_link(self, phone_digits: str, message: str) -> bool:
    """Open WhatsApp Web in the user's default browser."""
    url = self.build_url(phone_digits, message)
    try:
      webbrowser.open(url)
      return True
    except Exception as exc:
      logger.error("Failed to open WhatsApp link: %s", exc)
      return False


wa_service = WhatsAppService()
