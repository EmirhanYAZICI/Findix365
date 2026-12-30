"""
src/services/lead_scoring.py
----------------------------
Lead priority scoring based on business rating and contact readiness.
"""

_INVALID_VALUES = frozenset({
  "", "-", "--", "nan", "none", "null", "n/a",
  "not found", "not found (checked)", "unavailable", "no website",
})


def _is_valid_field(val: object) -> bool:
  if val is None:
    return False
  cleaned = str(val).strip()
  return bool(cleaned) and cleaned.lower() not in _INVALID_VALUES


def calculate_lead_score(rating, email, phone, website) -> int:
  """Compute a 0-100 lead score from rating and reachable contact fields."""
  score = 0
  try:
    r = float(str(rating).replace(",", ".").strip())
    if r >= 4.5:
      score += 40
    elif r >= 4.0:
      score += 30
    elif r >= 3.5:
      score += 20
    elif r > 0:
      score += 10
  except (TypeError, ValueError):
    pass

  if _is_valid_field(email) and "@" in str(email):
    score += 25
  if _is_valid_field(website):
    score += 20
  if _is_valid_field(phone):
    score += 15

  return score


def lead_label(score: int) -> str:
  if score >= 70:
    return "Hot"
  if score >= 40:
    return "Warm"
  return "Cold"


def lead_tag(score: int) -> str:
  if score >= 70:
    return "hot"
  if score >= 40:
    return "warm"
  return "cold"
