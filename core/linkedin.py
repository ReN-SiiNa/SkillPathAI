"""LinkedIn Learning Content API: pull the real course catalog.

Configure (environment variables or Streamlit secrets with the same names):
  LIL_CLIENT_ID       required   LinkedIn Learning API client id
  LIL_CLIENT_SECRET   required   client secret
  LIL_BASE_URL        optional   default https://api.linkedin.com/v2
  LIL_VERSION         optional   LinkedIn-Version header, e.g. "202506" (needed on /rest endpoints)
  LIL_MAX_ASSETS      optional   how many assets to pull, default 1000

With no credentials the app keeps using the sample catalog in data/catalog.csv,
so the demo works before the key arrives.

Auth is 2-legged OAuth: client credentials -> access token (scope r_learningapi).

NOTE: field names below follow the public Content API shape. Tenants and API
versions differ, so if a pull returns 0 usable rows, run

    python -m core.linkedin --probe

to print one raw asset and adjust _asset_to_row to match what your tenant sends.
"""
import time
from urllib.parse import quote_plus

import pandas as pd

from .config import setting
from .taxonomy import SKILLS

TOKEN_URL = "https://www.linkedin.com/oauth/v2/accessToken"
DEFAULT_BASE = "https://api.linkedin.com/v2"
PAGE = 100

LEVEL_MAP = {"BEGINNER": 1, "INTERMEDIATE": 2, "ADVANCED": 3, "GENERAL": 1}
COLUMNS = ["course_id", "title", "skill_id", "level", "hours", "url"]

_token = {"value": "", "expires": 0.0}
_last_error = ""


def is_enabled() -> bool:
    return bool(setting("LIL_CLIENT_ID") and setting("LIL_CLIENT_SECRET"))


def last_error() -> str:
    return _last_error


# ---------------------------------------------------------------- skill mapping
# Longest alias first, so "azure openai" wins over "azure" and "apache spark" over "spark".
_ALIASES = sorted(
    ((alias.lower(), sid) for sid, s in SKILLS.items() for alias in s["aliases"]),
    key=lambda p: -len(p[0]),
)


def map_skill(*texts: str) -> str:
    """Map LinkedIn classification names / a course title onto a taxonomy skill id ('' if none)."""
    for text in texts:
        low = (text or "").lower()
        if not low:
            continue
        for alias, sid in _ALIASES:
            if alias in low:
                return sid
    return ""


# ---------------------------------------------------------------- HTTP
def _request(method: str, url: str, **kw):
    import requests
    kw.setdefault("timeout", 30)
    r = requests.request(method, url, **kw)
    r.raise_for_status()
    return r.json()


def _access_token() -> str:
    """Cached 2-legged OAuth token (refreshed a minute before expiry)."""
    if _token["value"] and time.time() < _token["expires"]:
        return _token["value"]
    data = _request("POST", TOKEN_URL, data={
        "grant_type": "client_credentials",
        "client_id": setting("LIL_CLIENT_ID"),
        "client_secret": setting("LIL_CLIENT_SECRET"),
    })
    _token["value"] = data["access_token"]
    _token["expires"] = time.time() + int(data.get("expires_in", 3600)) - 60
    return _token["value"]


def _headers() -> dict:
    h = {"Authorization": f"Bearer {_access_token()}", "X-Restli-Protocol-Version": "2.0.0"}
    if setting("LIL_VERSION"):
        h["LinkedIn-Version"] = setting("LIL_VERSION")
    return h


def fetch_assets(max_assets: int = 0) -> list[dict]:
    """Page through learningAssets and return the raw elements."""
    base = setting("LIL_BASE_URL", DEFAULT_BASE).rstrip("/")
    limit = max_assets or int(setting("LIL_MAX_ASSETS", "1000"))
    out, start = [], 0
    while len(out) < limit:
        data = _request("GET", f"{base}/learningAssets", headers=_headers(), params={
            "q": "criteria",
            "assetFilteringCriteria.assetTypes[0]": "COURSE",
            "assetPresentationCriteria.includeDetails": "true",
            "start": start,
            "count": min(PAGE, limit - len(out)),
        })
        elements = data.get("elements") or []
        out.extend(elements)
        if len(elements) < PAGE:
            break
        start += len(elements)
    return out[:limit]


# ---------------------------------------------------------------- shaping
def _dig(obj, *path, default=None):
    """Walk nested dicts/lists without raising on an unexpected shape."""
    for key in path:
        if isinstance(obj, dict):
            obj = obj.get(key)
        elif isinstance(obj, list) and isinstance(key, int) and -len(obj) <= key < len(obj):
            obj = obj[key]
        else:
            return default
    return default if obj is None else obj


def _value(obj, default=""):
    """LinkedIn wraps localized strings as {"value": "..."} (sometimes it's already a string)."""
    if isinstance(obj, dict):
        return str(obj.get("value", default))
    return str(obj) if obj is not None else default


def _classification_names(details: dict) -> list[str]:
    names = []
    for c in _dig(details, "classifications", default=[]) or []:
        n = _value(_dig(c, "associatedClassification", "name")) or _value(_dig(c, "name"))
        if n:
            names.append(n)
    return names


def _hours(details: dict) -> float:
    secs = _dig(details, "timeToComplete", "duration", default=0) or 0
    try:
        h = round(float(secs) / 3600, 1)
    except (TypeError, ValueError):
        return 1.0
    return h if h >= 0.1 else 1.0  # a course with no duration still needs a slot in the plan


def _asset_to_row(asset: dict) -> dict | None:
    """One API asset -> one catalog row, or None if we can't place it in the taxonomy."""
    details = asset.get("details") or asset
    title = _value(_dig(details, "title")) or _value(_dig(asset, "title"))
    if not title:
        return None
    skill_id = map_skill(" ".join(_classification_names(details)), title)
    if not skill_id:
        return None  # grounding: a course we can't map can't be recommended
    level = LEVEL_MAP.get(str(_dig(details, "level", default="")).upper())
    if not level:
        low = title.lower()
        level = 3 if "advanced" in low else 1 if ("essential" in low or "started" in low) else 2
    urn = str(asset.get("urn") or _dig(details, "urn") or title)
    url = _value(_dig(details, "urls", "webLaunch")) or _value(_dig(details, "urls", "accessibleWebLaunch"))
    return {
        "course_id": urn.rsplit(":", 1)[-1][:32] or title[:32],
        "title": title,
        "skill_id": skill_id,
        "level": level,
        "hours": _hours(details),
        "url": url or f"https://www.linkedin.com/learning/search?keywords={quote_plus(title)}",
    }


def fetch_catalog(max_assets: int = 0) -> tuple[pd.DataFrame, str]:
    """Pull the catalog. Returns (dataframe, message). An empty frame means: keep the sample."""
    global _last_error
    if not is_enabled():
        return pd.DataFrame(columns=COLUMNS), "No LinkedIn Learning credentials set."
    try:
        assets = fetch_assets(max_assets)
    except Exception as e:
        _last_error = f"{type(e).__name__}: {e}"[:300]
        return pd.DataFrame(columns=COLUMNS), f"LinkedIn Learning API call failed: {_last_error}"
    rows = [r for r in (_asset_to_row(a) for a in assets) if r]
    df = pd.DataFrame(rows, columns=COLUMNS).drop_duplicates("course_id")
    if df.empty:
        msg = (f"Pulled {len(assets)} assets but mapped none onto the taxonomy. "
               "Run `python -m core.linkedin --probe` and check _asset_to_row.")
        _last_error = msg
        return df, msg
    _last_error = ""
    return df, (f"Pulled {len(assets)} assets, kept {len(df)} courses across "
                f"{df['skill_id'].nunique()} skills (unmapped courses are dropped).")


# ---------------------------------------------------------------- CLI
if __name__ == "__main__":  # python -m core.linkedin [--probe|--refresh]
    import json
    import sys

    if not is_enabled():
        print("Set LIL_CLIENT_ID and LIL_CLIENT_SECRET first (env vars or .streamlit/secrets.toml).")
        sys.exit(1)
    if "--probe" in sys.argv:
        assets = fetch_assets(1)
        print(json.dumps(assets[0] if assets else {}, indent=2)[:4000])
        print("\nMapped row:", _asset_to_row(assets[0]) if assets else None)
        sys.exit(0)
    from .catalog import save_live_catalog
    df, msg = fetch_catalog()
    print(msg)
    if not df.empty and "--refresh" in sys.argv:
        print("Written to", save_live_catalog(df))
