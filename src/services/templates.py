import copy
import datetime
import html as html_lib
import json
import os
import random
import re

from src.core.config import active_profile
from src.core.logger import get_logger
from src.core.paths import get_data_path

logger = get_logger("templates")

_TEMPLATES_JSON_PATH = get_data_path(os.path.join("logs", "custom_templates.json"))

SUBJECT_VARIANTS = [
  "{{COMPANY_NAME}} - {Partnership Inquiry|B2B Project Collaboration|Quick Introduction}",
  "{Solutions for Your Upcoming Projects|Corporate Collaboration Note} - {{COMPANY_NAME}}",
  "{Tailored Support for Your Team|Project Supply & Technical Consultation} - {{COMPANY_NAME}}",
  "{{COMPANY_NAME}} | {Business Introduction|Collaboration Opportunity}",
]

MAIL_FORMATS = ("clean_logo", "plain_text", "newsletter")


def apply_spintax(text: str) -> str:
  if not text:
    return text
  pattern = re.compile(r"\{([^{}]*)\}")
  while True:
    match = pattern.search(text)
    if not match:
      break
    options = match.group(1).split("|")
    text = text[:match.start()] + random.choice(options) + text[match.end():]
  return text


def _inject_company(text: str, profile: dict | None = None) -> str:
  if not text:
    return ""
  if profile is None:
    profile = active_profile()
  company_name = (profile.get("display_name") or "Our Company").strip()
  return text.replace("{{COMPANY_NAME}}", company_name)


def generate_subject(profile: dict | None = None) -> str:
  """Return a Spintax-resolved email subject line for the active company profile."""
  raw = _inject_company(random.choice(SUBJECT_VARIANTS), profile=profile)
  return apply_spintax(raw)


NEWSLETTER_HTML_BASE = r'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta content="width=device-width, initial-scale=1.0" name="viewport" />
  <style>
    body { margin:0; padding:0; background:#f8f7f6; font-family:'Segoe UI', Arial, sans-serif; }
    .wrapper { max-width:600px; margin:32px auto; background:#fff; border:1px solid #e5e7eb; overflow:hidden; }
    .header { background:#fff; padding:28px 40px; text-align:center; border-bottom:3px solid {{COLOR}}; }
    .header img { max-height:60px; }
    .hero { background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
        padding:42px 40px 32px; text-align:center; }
    .hero h1 { color:#fff; font-size:22px; font-weight:700; margin:0; }
    .intro { padding:32px 40px; text-align:center; border-bottom:1px solid #f3f4f6; }
    .intro h2 { font-size:18px; color:#111827; margin:0 0 12px; }
    .intro p { font-size:14px; color:#6b7280; line-height:1.8; margin:0; }
    .services { padding:32px 40px; background:#f9fafb; }
    .svc-item { display:flex; align-items:flex-start; gap:14px; padding:16px;
          background:#fff; border:1px solid #e5e7eb; border-radius:8px; margin-bottom:12px; }
    .svc-icon { width:36px; height:36px; border-radius:8px; display:flex; align-items:center;
          justify-content:center; font-size:13px; font-weight:700; flex-shrink:0;
          background:{{COLOR}}22; color:{{COLOR}}; }
    .svc-item h3 { font-size:14px; font-weight:700; color:#111827; margin:0 0 4px; }
    .svc-item p { font-size:13px; color:#6b7280; margin:0; line-height:1.6; }
    .cta-section { padding:40px; text-align:center; }
    .cta-btn { display:inline-block; background:{{COLOR}}; color:#fff; text-decoration:none;
          font-weight:700; font-size:15px; padding:14px 36px; border-radius:8px; }
    .cta-note { font-size:12px; color:#9ca3af; margin-top:12px; font-style:italic; }
    .footer-info { padding:28px 40px; background:#fff; border-top:1px solid #f3f4f6; }
    .detail-row { display:flex; font-size:14px; margin-bottom:12px; align-items:center; }
    .detail-row strong { color:#111827; width:90px; }
    .detail-row span { color:#4b5563; }
    .footer-bottom { background:#111827; color:#9ca3af; padding:24px 40px; text-align:center; font-size:12px; }
    .footer-bottom strong { color:#fff; }
  </style>
</head>
<body>
  <div class="wrapper">
    <div class="header">
      <img src="{{LOGO_URL}}" alt="{{COMPANY_NAME}}" />
    </div>
    <div class="hero">
      <h1>{{HERO_TITLE}}</h1>
    </div>
    <div class="intro">
      <h2>{{INTRO_TITLE}}</h2>
      <p>{{INTRO_BODY}}</p>
    </div>
    <div class="services">
      {{BULLETS_HTML}}
    </div>
    <div class="cta-section">
      <a href="https://{{WEB}}" class="cta-btn">Learn More</a>
      <div class="cta-note">{{CLOSING}}</div>
    </div>
    <div class="footer-info">
      <div class="detail-row"><strong>Phone</strong><span>{{PHONE}}</span></div>
      <div class="detail-row"><strong>Email</strong><span>{{EMAIL}}</span></div>
      <div class="detail-row"><strong>Office</strong><span>{{ADDRESS}}</span></div>
    </div>
    <div class="footer-bottom">
      <div>This message was sent for business communication purposes.</div><br>
      <div>&copy; {{YEAR}} <strong>{{COMPANY_NAME}}</strong>. All rights reserved.</div>
    </div>
  </div>
</body>
</html>'''


def _safe_logo_src(url: str | None) -> str:
  val = str(url or "").strip()
  if not val:
    return ""
  if val.startswith("cid:"):
    return val
  if val.lower().startswith(("https://", "http://")):
    return val
  if re.match(r"^data:image/(?:png|jpe?g|webp|gif|svg\+xml);base64,[A-Za-z0-9+/=]+$", val):
    return val
  return ""


def render_clean_logo_html(
  plain_text: str,
  profile: dict | None = None,
  attach_logo: bool = True,
  logo_src: str | None = None,
) -> str:
  """
  Render a natural plain-text-style corporate email without heavy newsletter
  cards, appending only a clean signature block and optional company logo.
  """
  if profile is None:
    profile = active_profile()

  esc = html_lib.escape
  lines = (plain_text or "").strip().splitlines()
  paragraphs_html: list[str] = []
  buf: list[str] = []

  def _flush() -> None:
    if buf:
      content = "<br>\n".join(esc(s) for s in buf)
      paragraphs_html.append(f'<p style="margin:0 0 12px 0;">{content}</p>')
      buf.clear()

  for line in lines:
    if not line.strip():
      _flush()
    else:
      buf.append(line)
  _flush()

  body_html = "\n".join(paragraphs_html) or '<p style="margin:0 0 12px 0;"></p>'
  company_name = esc(str(profile.get("display_name", "") or "").strip())
  sig_title = esc(str(profile.get("signature_title", "") or "").strip())
  phone = esc(str(profile.get("phone", "") or "").strip())
  raw_web = str(profile.get("website", "") or "").strip()
  web_clean = raw_web.replace("https://", "").replace("http://", "").strip("/")
  address = esc(str(profile.get("address", "") or "").strip())

  contact_parts = []
  if phone:
    contact_parts.append(f"Tel: {phone}")
  if web_clean:
    safe_web = esc(f"https://{web_clean}", quote=True)
    contact_parts.append(
      f'<a href="{safe_web}" style="color:#1f2937;text-decoration:underline;">{esc(web_clean)}</a>'
    )
  contact_line = " &nbsp;|&nbsp; ".join(contact_parts)

  chosen_logo = _safe_logo_src(logo_src if logo_src is not None else profile.get("logo_url", ""))
  brand_color = str(profile.get("color") or "#1777f1").strip()
  if not brand_color.startswith("#") or len(brand_color) not in (4, 7):
    brand_color = "#1777f1"
  logo_cell_html = ""
  if attach_logo and chosen_logo:
    logo_cell_html = (
      '<td style="width:40px;vertical-align:top;padding:0 12px 0 0;">'
      f'<img src="{esc(chosen_logo, quote=True)}" alt="{company_name}" '
      'style="width:32px;height:32px;max-height:32px;border-radius:8px;object-fit:contain;display:block;border:0;" />'
      '</td>'
    )

  signature_block = ""
  if company_name or contact_line or logo_cell_html:
    details_html = (
      f'{f"<div style=\"font-weight:700;font-size:13px;color:#0f172a;line-height:1.3;\">{company_name}</div>" if company_name else ""}'
      f'{f"<div style=\"font-size:12px;color:#475569;margin-top:1px;\">{sig_title}</div>" if sig_title else ""}'
      f'{f"<div style=\"margin-top:4px;font-size:12px;color:#334155;\">{contact_line}</div>" if contact_line else ""}'
      f'{f"<div style=\"color:#64748b;font-size:11.5px;margin-top:2px;\">{address}</div>" if address else ""}'
    )
    signature_block = (
      f'<div style="margin-top:22px;padding-top:14px;border-top:2px solid {esc(brand_color, quote=True)}22;'
      'font-size:12.5px;line-height:1.5;color:#475569;">'
      '<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;">'
      f'<tr>{logo_cell_html}<td style="vertical-align:top;padding:0;">{details_html}</td></tr>'
      '</table>'
      '</div>'
    )

  return (
    '<!DOCTYPE html>\n'
    '<html lang="en">\n'
    '<head><meta charset="utf-8" /></head>\n'
    '<body style="margin:0;padding:16px;background-color:#ffffff;color:#1f2937;'
    'font-family:-apple-system,BlinkMacSystemFont,\'Segoe UI\',Roboto,Arial,sans-serif;'
    'font-size:14px;line-height:1.65;">\n'
    '<div style="max-width:640px;">\n'
    f'{body_html}\n'
    f'{signature_block}\n'
    '</div>\n'
    '</body>\n'
    '</html>'
  )


def analyze_recipient_email(email_addr: str, business_name: str = "", query: str = "") -> dict:
  """Infer department, sector, and appropriate greeting from recipient address and context."""
  mail = (email_addr or "").strip().lower()
  local_part = mail.split("@", 1)[0] if "@" in mail else ""
  domain = mail.split("@", 1)[1] if "@" in mail else ""
  context = f"{query} {business_name} {domain}".lower()

  sector = "general"
  for s_key, keywords in SECTOR_KEYWORDS.items():
    if any(k in context for k in keywords):
      sector = s_key
      break

  if any(k in local_part for k in ("project", "projects", "architect", "design", "tech", "engineering")):
    department = "Project & Technical Team"
    focus = "technical specifications, project timelines, and seamless integration"
    greeting = f"Dear {business_name} Project Team," if business_name else "Dear Project Team,"
  elif any(k in local_part for k in ("procurement", "purchasing", "supply", "vendor", "sales", "bids")):
    department = "Procurement & Supply"
    focus = "volume pricing, reliable lead times, and direct B2B fulfillment"
    greeting = f"Dear {business_name} Procurement Team," if business_name else "Dear Procurement Team,"
  elif local_part in ("info", "contact", "hello", "office", "admin", "support", "team"):
    department = "Corporate Inbox"
    focus = "complimentary consultation, product options, and partnership terms"
    greeting = f"Dear {business_name} Team," if business_name else "Hello,"
  elif "." in local_part and not any(ch.isdigit() for ch in local_part):
    first_name = local_part.split(".")[0].capitalize()
    department = "Direct Contact"
    focus = "a brief introduction, reference projects, and a quick call"
    greeting = f"Hi {first_name}," if len(first_name) >= 3 else (f"Dear {business_name} Team," if business_name else "Hello,")
  else:
    department = "General Contact"
    focus = "reliable delivery and dedicated technical support"
    greeting = f"Dear {business_name} Team," if business_name else "Hello,"

  return {
    "sector": sector,
    "department": department,
    "focus": focus,
    "greeting": greeting,
    "domain": domain,
  }


def personalize_template(
  plain_text: str,
  email_addr: str,
  business_name: str = "",
  query: str = "",
  use_ai: bool = False,
  profile: dict | None = None,
) -> tuple[str, str]:
  """
  Adapt an outreach draft to the recipient's mailbox role and business sector.
  Uses AI refinement when use_ai=True and OpenRouter keys are available; otherwise
  uses the deterministic local rule engine.
  """
  if profile is None:
    profile = active_profile()

  analysis = analyze_recipient_email(email_addr, business_name=business_name, query=query)
  clean_biz = (business_name or "").strip()
  if not clean_biz and analysis["domain"]:
    clean_biz = analysis["domain"].split(".")[0].capitalize()

  base_text = (plain_text or "").strip()
  if not base_text:
    base_text = build_plain_text_template(
      clean_biz or "Team",
      select_sector_template(query or analysis["sector"]),
      profile=profile,
    )

  if clean_biz:
    base_text = base_text.replace("{business_name}", clean_biz)

  greeting_pattern = re.compile(r"^(Dear .*?:|Hi .*?,|Hello,)", re.MULTILINE)
  if greeting_pattern.search(base_text):
    base_text = greeting_pattern.sub(analysis["greeting"], base_text, count=1)

  base_text = apply_spintax(_inject_company(base_text, profile=profile))

  if use_ai:
    try:
      from src.services.ai_orchestrator import AIOrchestrator
      ai = AIOrchestrator()
      company_name = (profile.get("display_name") or "Our Company").strip()
      prompt = (
        f"Sender Company: {company_name}\n"
        f"Recipient Email: {email_addr}\n"
        f"Target Business: {clean_biz or 'Unknown'}\n"
        f"Detected Unit / Sector: {analysis['department']} / {analysis['sector']}\n"
        f"Focus: {analysis['focus']}\n\n"
        f"Current Draft:\n{base_text}\n\n"
        "TASK: Rewrite this draft as a concise, respectful plain-text B2B email "
        "tailored to the recipient's department. Avoid promotional jargon or HTML markup. "
        "Return only the revised email body without extra commentary or subject line."
      )
      res = ai._make_request(
        "content",
        prompt,
        system_prompt="You are a B2B corporate communications writer. Output only natural, concise plain-text English email body.",
      )
      if isinstance(res, dict) and res.get("result"):
        return res["result"].strip(), f"AI refined for {analysis['department']} ({analysis['sector']})"
    except Exception as exc:
      logger.debug("AI mail personalization fallback: %s", exc)

  focus_note = f"Note: This message focuses on {analysis['focus']}."
  if analysis["department"] != "General Contact" and analysis["focus"] not in base_text:
    lines = base_text.splitlines()
    for idx, line in enumerate(lines):
      if line.strip().startswith(">>") or line.strip().startswith("---"):
        lines.insert(idx, focus_note + "\n")
        base_text = "\n".join(lines)
        break

  return base_text, f"Tailored for {analysis['department']} ({analysis['sector']})"


def render_html_template(
  business_name: str,
  template_dict: dict,
  profile: dict | None = None,
  mail_format: str = "clean_logo",
  attach_logo: bool = True,
  plain_text_override: str | None = None,
  logo_src: str | None = None,
) -> str | None:
  """
  Render HTML email content according to the selected format:
  - 'plain_text': returns None (text/plain only)
  - 'clean_logo': human-like plain-text layout + signature and logo (default)
  - 'newsletter': structured corporate HTML card layout
  """
  if mail_format == "plain_text":
    return None

  if mail_format == "clean_logo":
    body = (
      plain_text_override.strip()
      if plain_text_override and plain_text_override.strip()
      else build_plain_text_template(business_name, template_dict, profile=profile)
    )
    return render_clean_logo_html(
      body,
      profile=profile,
      attach_logo=attach_logo,
      logo_src=logo_src,
    )

  try:
    if profile is None:
      profile = active_profile()

    esc = html_lib.escape
    bullets_html = ""
    for i, item in enumerate(template_dict.get("bullets", []), start=1):
      bullet_text = esc(apply_spintax(_inject_company(item, profile)))
      bullets_html += (
        f'<div class="svc-item">\n'
        f' <div class="svc-icon">{i:02d}</div>\n'
        f' <div><p>{bullet_text}</p></div>\n'
        f'</div>\n'
      )

    web_url = str(profile.get("website", "") or "").strip()
    if web_url.startswith("http://"):
      web_url = web_url[7:]
    elif web_url.startswith("https://"):
      web_url = web_url[8:]

    color = str(profile.get("color", "#0b66c3") or "#0b66c3").strip()
    if not re.match(r"^#[0-9a-fA-F]{6}$", color):
      color = "#0b66c3"

    hero_title = esc(apply_spintax(_inject_company(template_dict.get("title", ""), profile)))
    intro_body = esc(apply_spintax(_inject_company(template_dict.get("intro", ""), profile)))
    closing    = esc(apply_spintax(_inject_company(template_dict.get("closing", ""), profile)))

    rendered = NEWSLETTER_HTML_BASE
    rendered = rendered.replace("{{COLOR}}",        color)
    raw_logo_url = str(profile.get("logo_url", "") or "").strip()
    safe_logo_url = raw_logo_url if raw_logo_url.lower().startswith(("https://", "http://", "data:image/")) else ""
    rendered = rendered.replace("{{LOGO_URL}}",     esc(safe_logo_url, quote=True))
    rendered = rendered.replace("{{COMPANY_NAME}}", esc(str(profile.get("display_name", ""))))
    rendered = rendered.replace("{{PHONE}}",        esc(str(profile.get("phone", ""))))
    rendered = rendered.replace("{{EMAIL}}",        esc(str(profile.get("smtp_email", ""))))
    rendered = rendered.replace("{{WEB}}",          esc(web_url, quote=True))
    rendered = rendered.replace("{{ADDRESS}}",      esc(str(profile.get("address", ""))))
    rendered = rendered.replace("{{HERO_TITLE}}",   hero_title)
    rendered = rendered.replace("{{INTRO_TITLE}}",  f"Dear {esc(str(business_name))} Team")
    rendered = rendered.replace("{{INTRO_BODY}}",   intro_body)
    rendered = rendered.replace("{{BULLETS_HTML}}", bullets_html)
    rendered = rendered.replace("{{CLOSING}}",      closing)
    rendered = rendered.replace("{{YEAR}}",         str(datetime.date.today().year))
    return rendered
  except Exception as exc:
    logger.error("HTML template rendering error: %s", exc)
    return None


def make_template_dict(title: str, intro: str, bullets: list[str], closing: str) -> dict:
  return {"title": title, "intro": intro, "bullets": bullets, "closing": closing}


def build_plain_text_template(business_name: str, template_dict: dict, profile: dict | None = None) -> str:
  if profile is None:
    profile = active_profile()
  bullets_str = "".join(
    f"- {apply_spintax(_inject_company(m, profile))}\n"
    for m in template_dict.get("bullets", [])
  )
  web_clean = str(profile.get("website", "") or "").replace("https://", "").replace("http://", "").strip("/")
  intro_str = apply_spintax(_inject_company(template_dict.get("intro", ""), profile))
  closing_str = apply_spintax(_inject_company(template_dict.get("closing", ""), profile))
  company_name = (profile.get("display_name") or "").strip()
  sig_title = (profile.get("signature_title") or "").strip()
  phone = (profile.get("phone") or "").strip()

  sig_lines = [company_name] if company_name else []
  if sig_title:
    sig_lines.append(sig_title)
  detail_part = " | ".join(x for x in [phone, f"https://{web_clean}" if web_clean else ""] if x)
  if detail_part:
    sig_lines.append(detail_part)
  sig_block = "\n".join(sig_lines)

  return (
    f"Dear {business_name} Team,\n\n"
    f"{intro_str}\n\n"
    f"Key highlights:\n{bullets_str}\n"
    f"{closing_str}\n\n"
    f"Best regards,\n"
    f"{sig_block}\n"
  )


SECTOR_TEMPLATES = {
  "architecture": make_template_dict(
    title="{Project Partnership Proposal|B2B Support for Design & Architecture Teams|Specification Solutions} - {{COMPANY_NAME}}",
    intro="{{{COMPANY_NAME}} partners with architecture and design studios to deliver specification-grade products, documentation, and reliable project scheduling.|We help architectural practices streamline sourcing and execution across commercial and residential builds.}",
    bullets=[
      "{Dedicated specification support and technical drawings|Custom sizing and documentation packages}",
      "{Priority lead times and consolidated project logistics|Predictable scheduling across multi-phase builds}",
      "{Volume pricing tiers for commercial and studio accounts|Direct B2B pricing for ongoing collaborations}",
      "{Post-installation warranty and technical assistance|Dedicated point of contact from kickoff to handover}",
    ],
    closing="{Let us know if you would like our technical catalog or a brief 10-minute introduction call.|Feel free to reply with your upcoming project timeline so we can share relevant samples.}",
  ),
  "construction": make_template_dict(
    title="{Trade Supply & Subcontracting Partnership|Commercial Project Solutions} - {{COMPANY_NAME}}",
    intro="{{{COMPANY_NAME}} supports general contractors and developers with on-time bulk delivery and end-to-end technical coordination.|We work with construction teams to keep procurement predictable and site installations on schedule.}",
    bullets=[
      "{Contractor volume discounts and scheduled milestone deliveries|Guaranteed inventory allocation for active sites}",
      "{Turnkey technical coordination and compliance documentation|Dedicated project engineering support}",
      "{Flexible phased dispatch tailored to site readiness|Fast turnaround on replacement parts and warranty claims}",
      "{Long-term service backing and post-handover support|Transparent pricing with zero hidden surcharges}",
    ],
    closing="{Reply to request a tailored quote for your active or upcoming tenders.|We would be glad to share our contractor rate sheet and project references.}",
  ),
  "hospitality": make_template_dict(
    title="{Hospitality & Venue Solutions|Guest Experience Upgrades} - {{COMPANY_NAME}}",
    intro="{We help hotels and resorts elevate guest spaces with durable commercial-grade systems and low-disruption installation.|{{COMPANY_NAME}} provides hospitality groups with dependable upgrades and responsive maintenance contracts.}",
    bullets=[
      "{Commercial-grade durability suited for high-traffic lobbies and suites|Low-maintenance solutions built for continuous operation}",
      "{Quiet, off-peak installation planning to avoid guest disruption|Fast deployment aligned with seasonal schedules}",
      "{Scheduled preventive maintenance and priority service SLA|Multi-property volume pricing for hospitality groups}",
    ],
    closing="{We would be happy to arrange a site walkthrough or send a hospitality portfolio.|Let us know a convenient time for a quick introductory call.}",
  ),
  "restaurant": make_template_dict(
    title="{Commercial Venue & Patio Solutions|Hospitality & Dining Partnerships} - {{COMPANY_NAME}}",
    intro="{We work with restaurants and cafes to improve customer comfort, patio usability, and operational reliability.|{{COMPANY_NAME}} delivers commercial installations designed for demanding food-service environments.}",
    bullets=[
      "{Heavy-duty commercial options built for daily service|Solutions engineered for indoor and outdoor dining areas}",
      "{Rapid installation designed around your operating hours|Direct technical support and spare parts availability}",
      "{Custom sizing to fit existing floorplans and patio layouts|Flexible commercial package pricing}",
    ],
    closing="{Reply to schedule a brief consultation or request venue case studies.|We would be glad to prepare a quick estimate for your location.}",
  ),
  "real_estate": make_template_dict(
    title="{Property Value & Development Partner Solutions|Real Estate Showcase Support} - {{COMPANY_NAME}}",
    intro="{We partner with real estate agencies and property developers to enhance unit appeal and accelerate buyer conversions.|{{COMPANY_NAME}} delivers fast-turnaround upgrades for model units and residential developments.}",
    bullets=[
      "{Turnkey packages ideal for model residences and staged listings|Fast installation timelines before listing launch}",
      "{Multi-unit development pricing and consistent finishes|Full compliance documentation for handover packs}",
      "{Dedicated support for property management teams|Reliable post-sale warranty coverage}",
    ],
    closing="{Let us share a brief overview of recent residential projects and partner pricing.|Reply anytime to explore options for your current portfolio.}",
  ),
  "general": make_template_dict(
    title="{Business Collaboration Proposal|Tailored B2B Solutions|{{COMPANY_NAME}} Introduction}",
    intro="{{{COMPANY_NAME}} helps businesses streamline operations, improve project delivery, and reduce vendor overhead with dependable B2B services.|We are reaching out to explore whether our team can support your upcoming projects with reliable supply and technical expertise.}",
    bullets=[
      "{Direct B2B pricing with clear deliverables and SLAs|Tailored solutions matched to your operational goals}",
      "{Complimentary discovery review and requirement scoping|Fast turnaround and transparent project communication}",
      "{Dedicated account support before and after delivery|Proven track record with regional business partners}",
    ],
    closing="{Would you be open to a short 10-minute introductory call next week?|Feel free to reply with any questions or upcoming requirements.}",
  ),
  "followup": make_template_dict(
    title="{Quick Follow-Up on Our Previous Note|Following Up} - {{COMPANY_NAME}}",
    intro="We wanted to briefly follow up on our recent message regarding {{COMPANY_NAME}} in case it was buried in a busy inbox.",
    bullets=[
      "{We can prepare a concise scope and pricing overview in 24 hours|Happy to share relevant examples and case studies}",
      "{A quick 10-minute call or brief email reply is all we need to start|No pressure if the timing is not right this quarter}",
    ],
    closing="Just reply to this email whenever it is convenient for you.",
  ),
  "competitor_switch": make_template_dict(
    title="Reliable Alternative & Dedicated Service Support - {{COMPANY_NAME}}",
    intro="At {{COMPANY_NAME}}, we focus on predictable delivery schedules, transparent communication, and responsive post-delivery support.",
    bullets=[
      "{Guaranteed response windows and dedicated account oversight|Clear timelines with proactive milestone updates}",
      "{Comprehensive warranty coverage and direct technical support|Seamless transition with minimal operational friction}",
    ],
    closing="We would welcome the chance to provide a second quote or comparative review for your team.",
  ),
}

DEFAULT_SECTOR_TEMPLATES = copy.deepcopy(SECTOR_TEMPLATES)

SECTOR_KEYWORDS = {
  "architecture": ["architect", "architecture", "design", "studio", "interior"],
  "construction": ["construction", "contractor", "builder", "development", "engineering"],
  "hospitality":  ["hotel", "resort", "hospitality", "inn", "suites"],
  "restaurant":   ["restaurant", "cafe", "bistro", "dining", "bar", "catering"],
  "real_estate":  ["real estate", "realty", "property", "properties", "housing"],
}


def select_sector_template(query: str) -> dict:
  q = (query or "").strip().lower()
  if q in SECTOR_TEMPLATES:
    return SECTOR_TEMPLATES[q]
  for sector, keywords in SECTOR_KEYWORDS.items():
    if any(k in q for k in keywords):
      return SECTOR_TEMPLATES[sector]
  return SECTOR_TEMPLATES["general"]


MAIL_TEMPLATE = SECTOR_TEMPLATES["general"]


def save_template_json(sector: str, template_dict: dict) -> bool:
  """Persist a custom sector template to JSON."""
  SECTOR_TEMPLATES[sector] = template_dict
  try:
    existing = {}
    if os.path.isfile(_TEMPLATES_JSON_PATH):
      with open(_TEMPLATES_JSON_PATH, "r", encoding="utf-8") as f:
        existing = json.load(f)
    existing[sector] = template_dict
    os.makedirs(os.path.dirname(_TEMPLATES_JSON_PATH), exist_ok=True)
    with open(_TEMPLATES_JSON_PATH, "w", encoding="utf-8") as f:
      json.dump(existing, f, ensure_ascii=False, indent=2)
    return True
  except Exception as exc:
    logger.error("Failed to save custom template JSON: %s", exc)
    return False


def reset_template_default(sector: str) -> dict:
  """Restore a sector template to built-in defaults and remove its JSON override."""
  default_tpl = copy.deepcopy(DEFAULT_SECTOR_TEMPLATES.get(sector, DEFAULT_SECTOR_TEMPLATES["general"]))
  SECTOR_TEMPLATES[sector] = default_tpl
  try:
    if os.path.isfile(_TEMPLATES_JSON_PATH):
      with open(_TEMPLATES_JSON_PATH, "r", encoding="utf-8") as f:
        existing = json.load(f)
      if sector in existing:
        del existing[sector]
        with open(_TEMPLATES_JSON_PATH, "w", encoding="utf-8") as f:
          json.dump(existing, f, ensure_ascii=False, indent=2)
  except Exception as exc:
    logger.warning("Failed to update custom templates JSON on reset: %s", exc)
  return default_tpl


def load_custom_templates_json() -> None:
  """Load saved custom templates from disk at startup."""
  if not os.path.isfile(_TEMPLATES_JSON_PATH):
    return
  try:
    with open(_TEMPLATES_JSON_PATH, "r", encoding="utf-8") as f:
      saved = json.load(f)
    if isinstance(saved, dict):
      for sector, tpl in saved.items():
        if isinstance(tpl, dict):
          SECTOR_TEMPLATES[sector] = tpl
      logger.info("Loaded %s custom template(s) from disk.", len(saved))
  except Exception as exc:
    logger.warning("Could not load custom templates JSON: %s", exc)


load_custom_templates_json()
