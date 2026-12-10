"""LLM access through the company Portkey gateway.

Configure with environment variables (or Streamlit secrets with the same names):
  PORTKEY_API_KEY   required to turn AI mode on
  PORTKEY_PROVIDER  AI provider slug from the Portkey Model Catalog, e.g. "@openai-prod"
  PORTKEY_VIRTUAL_KEY  older setups: the provider's virtual key (used if no provider slug)
  PORTKEY_CONFIG    optional: a config id ("cf-...") instead of a provider
  PORTKEY_BASE_URL  optional: your company's self-hosted gateway URL
  LLM_MODEL         model name, e.g. "gpt-4o-mini" (default)

With no PORTKEY_API_KEY the app runs in offline demo mode (rule-based extraction),
so a live demo never depends on network access.
"""
import json
import re

from .config import setting as _setting


_client = None
_last_error = ""


def is_enabled() -> bool:
    return bool(_setting("PORTKEY_API_KEY"))


def last_error() -> str:
    return _last_error


def _get_client():
    global _client
    if _client is not None:
        return _client
    from portkey_ai import Portkey

    kwargs = {"api_key": _setting("PORTKEY_API_KEY")}
    if _setting("PORTKEY_BASE_URL"):
        kwargs["base_url"] = _setting("PORTKEY_BASE_URL")
    if _setting("PORTKEY_CONFIG"):
        kwargs["config"] = _setting("PORTKEY_CONFIG")
    elif _setting("PORTKEY_PROVIDER"):
        kwargs["provider"] = _setting("PORTKEY_PROVIDER")
    elif _setting("PORTKEY_VIRTUAL_KEY"):
        kwargs["virtual_key"] = _setting("PORTKEY_VIRTUAL_KEY")
    _client = Portkey(**kwargs)
    return _client


def _parse_json(text: str):
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1)
    start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=0)
    return json.loads(text[start:])


def chat_json(system: str, user: str, temperature: float = 0.1):
    """Ask the model for JSON. Returns parsed JSON, or None on any failure (caller falls back)."""
    global _last_error
    if not is_enabled():
        return None
    try:
        resp = _get_client().chat.completions.create(
            model=_setting("LLM_MODEL", "gpt-4o-mini"),
            temperature=temperature,
            messages=[
                {"role": "system", "content": system + "\nRespond with valid JSON only."},
                {"role": "user", "content": user},
            ],
        )
        _last_error = ""
        return _parse_json(resp.choices[0].message.content)
    except Exception as e:  # network, auth, bad JSON: never break the demo
        _last_error = f"{type(e).__name__}: {e}"[:300]
        return None
