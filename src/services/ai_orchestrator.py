import requests

import src.core.config as cfg
from src.core.logger import get_logger

logger = get_logger("ai_orchestrator")


def _extract_choice_content(data: object) -> tuple[str | None, str | None]:
  """
  Safely extract the assistant message content from an OpenRouter JSON payload.
  Catches HTTP 200 responses that contain an 'error' field or empty 'choices'.
  """
  if not isinstance(data, dict):
    return None, "Invalid API response format."

  if data.get("error"):
    err = data["error"]
    if isinstance(err, dict):
      return None, str(err.get("message") or err)
    return None, str(err)

  choices = data.get("choices")
  if not isinstance(choices, list) or not choices:
    return None, "API response returned an empty 'choices' list."

  first = choices[0]
  if not isinstance(first, dict):
    return None, "Unexpected choice structure in API response."

  msg = first.get("message")
  if not isinstance(msg, dict):
    return None, "Message body missing in API response."

  content = msg.get("content")
  if content is None or not str(content).strip():
    return None, "API returned empty content (rate limit or safety filter)."

  return str(content), None


class AIOrchestrator:
  def __init__(self):
    self.base_url = "https://openrouter.ai/api/v1/chat/completions"
    self.headers = {
      "HTTP-Referer": "http://localhost",
      "X-Title": "Findix365",
      "Content-Type": "application/json",
    }

  def _send_messages(self, api_type: str, messages: list[dict], timeout: int = 35) -> dict:
    api_keys = cfg.API_KEYS
    if api_type not in api_keys:
      api_type = "fallback"

    section = api_keys.get(api_type, {})
    model = section.get("model") or "openrouter/free"
    key = (section.get("key") or "").strip()

    if not key:
      if api_type != "fallback":
        logger.warning("%s API key is not configured; trying fallback.", api_type)
        return self._send_messages("fallback", messages, timeout=timeout)
      # Final rescue: use any other configured role key so single-key setups still work
      for alt_role, alt_sec in api_keys.items():
        alt_k = (alt_sec.get("key") or "").strip()
        if alt_k:
          key = alt_k
          if not model:
            model = alt_sec.get("model") or "openrouter/free"
          break
      if not key:
        return {"error": "No OpenRouter API key configured."}

    headers = self.headers.copy()
    headers["Authorization"] = f"Bearer {key}"
    payload = {"model": model, "messages": messages}

    try:
      logger.info("Sending AI request (%s): %s", api_type, model)
      resp = requests.post(self.base_url, headers=headers, json=payload, timeout=timeout)
      if resp.status_code == 200:
        content, parse_err = _extract_choice_content(resp.json())
        if content is not None:
          return {"result": content}
        logger.warning("AI (%s) returned invalid/empty content: %s", api_type, parse_err)
        if api_type != "fallback":
          return self._send_messages("fallback", messages, timeout=timeout)
        return {"error": parse_err or "All configured API profiles returned empty responses."}

      logger.error("AI API error (%s - %s): %s", api_type, resp.status_code, resp.text[:300])
      if api_type != "fallback":
        logger.warning("%s failed; trying fallback profile.", api_type)
        return self._send_messages("fallback", messages, timeout=timeout)
      return {"error": f"Fallback API returned HTTP {resp.status_code}."}
    except Exception as exc:
      logger.error("AI request exception (%s): %s", api_type, exc)
      if api_type != "fallback":
        return self._send_messages("fallback", messages, timeout=timeout)
      return {"error": str(exc)}

  def _make_request(
    self,
    api_type: str,
    prompt: str,
    system_prompt: str = "You are a professional business AI assistant.",
  ) -> dict:
    messages = [
      {"role": "system", "content": system_prompt},
      {"role": "user", "content": prompt},
    ]
    return self._send_messages(api_type, messages, timeout=30)

  def _make_chat_request(self, api_type: str, messages: list[dict]) -> dict:
    return self._send_messages(api_type, messages, timeout=45)

  def analyze_sector_and_keywords(self, title: str, h1s: list[str]) -> dict:
    system_prompt = (
      "You are a senior SEO, Market Research, and Data Analytics specialist.\n"
      "SCOPE: Inspect only the provided Title and H1 tags to identify the website's "
      "primary sector and suggest 5 high-intent long-tail keywords with manageable competition.\n"
      "RULES:\n"
      "1. Never write code or engage in off-topic chat.\n"
      "2. Respond concisely in the same language as the user's request.\n"
      "REQUIRED OUTPUT FORMAT:\n"
      "Sector: [Detected Sector]\n"
      "1. [Keyword 1]\n"
      "2. [Keyword 2]\n"
      "3. [Keyword 3]\n"
      "4. [Keyword 4]\n"
      "5. [Keyword 5]"
    )
    prompt = (
      f"Website Title: {title}\n"
      f"H1 Headings: {', '.join(h1s)}\n\n"
      "Identify the business sector and generate 5 high-intent long-tail keywords."
    )
    return self._make_request("seo", prompt, system_prompt)

  def chat_with_domain(self, html_text: str, chat_history: list[dict]) -> dict:
    system_prompt = (
      "You are a Company Research, Technical SEO, and Domain Intelligence Analyst.\n"
      "The user has loaded a website's content and is asking questions about the business.\n\n"
      "RESPONSIBILITIES:\n"
      "1. Analyze facts present in the extracted website content.\n"
      "2. Where details are omitted, provide grounded industry-standard inferences clearly labeled as estimates.\n"
      "3. Answer questions on positioning, target audience, SEO, marketing, SERP, and digital strategy.\n\n"
      "STYLE:\n"
      "- Keep responses clear, professional, and match the user's language (Turkish if asked in Turkish, English if asked in English).\n"
      "- Use concise bullet points where helpful.\n\n"
      f"LOADED WEBSITE CONTENT:\n{(html_text or '')[:10000]}"
    )

    messages = [{"role": "system", "content": system_prompt}]
    messages.extend(chat_history)
    return self._make_chat_request("content", messages)

  def generate_seo_strategy(self, own_domain: str, own_data: dict, competitors: list[dict], keyword: str) -> dict:
    system_prompt = (
      "You are a senior Technical SEO and Growth Strategist.\n"
      "TASK: Compare the user's website metrics against analyzed competitors and deliver "
      "an actionable plan to outrank them in organic search.\n\n"
      "RULES:\n"
      "1. Focus strictly on SEO, Domain Authority, content structure, and backlink strategy.\n"
      "2. Compare Age, DA, SERP rank, and backlink estimates concretely.\n"
      "3. End with a prioritized 5-step SEO action plan matching the user's language."
    )

    prompt = (
      f"Target Keyword: {keyword}\n\n"
      f"[OUR WEBSITE]\n"
      f"Domain: {own_domain}\n"
      f"Age (Years): {own_data.get('age', '?')}\n"
      f"DA Score: {own_data.get('da', '?')}\n"
      f"SERP Position: {own_data.get('serp', '?')}\n"
      f"Estimated Backlinks: {own_data.get('backlinks', '?')}\n\n"
      f"[COMPARED COMPETITORS]\n"
    )

    if not competitors:
      prompt += "(No competitors listed; audit our domain directly and provide a growth roadmap.)\n"
    else:
      for r in competitors:
        prompt += (
          f"- Domain: {r.get('domain', '?')}\n"
          f"  Age (Years): {r.get('age', '?')}, DA Score: {r.get('da', '?')}, "
          f"SERP Position: {r.get('serp', '?')}, Est. Backlinks: {r.get('backlinks', '?')}\n"
        )
      prompt += "\nProvide competitive findings and a 5-step action plan."

    return self._make_request("seo", prompt, system_prompt)

  def generate_macro_market_strategy(self, own_data: dict, industry_avg: dict, keyword: str) -> dict:
    system_prompt = (
      "You are a Digital Market Researcher and Growth Strategist.\n"
      "TASK: Compare the user's website metrics against the first-page SERP industry benchmark "
      "and recommend a macro SEO and positioning strategy.\n\n"
      "RULES:\n"
      "1. If the top-page average is high, recommend long-tail and niche entry wedges.\n"
      "2. If the average is moderate/low, highlight immediate market gaps.\n"
      "3. Conclude with a 5-point tactical execution plan matching the user's language."
    )

    prompt = (
      f"Target Market / Keyword: {keyword}\n\n"
      f"[INDUSTRY BENCHMARK (PAGE 1 SERP)]\n"
      f"Sites Analyzed: {industry_avg.get('sites_analyzed', 8)}\n"
      f"Average Age: {industry_avg.get('avg_age', '?')} years\n"
      f"Average DA Score: {industry_avg.get('avg_da', '?')}/100\n"
      f"Average Backlinks: {industry_avg.get('avg_backlinks', '?')}\n\n"
      f"[OUR WEBSITE]\n"
      f"Domain: {own_data.get('domain', '?')}\n"
      f"Age: {own_data.get('age', '?')} years\n"
      f"DA Score: {own_data.get('da', '?')}/100\n"
      f"Estimated Backlinks: {own_data.get('backlinks', '?')}\n\n"
      "Compare our website with the benchmark and provide a macro growth plan."
    )

    return self._make_request("seo", prompt, system_prompt)


ai_orchestrator = AIOrchestrator()
