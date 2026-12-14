"""Environment loading and project-wide constants.

Secrets live only in environment variables / .env (never committed).
Booleans that may change between a test and a run are exposed as functions so
they are read live rather than frozen at import time.
"""
from __future__ import annotations

import os
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

# Load core/.env explicitly (next to the package) so it is found regardless of
# the current working directory, then fall back to a CWD search. Never raises.
_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(_ENV_PATH)
load_dotenv()

# ---- Constants -------------------------------------------------------------
IST = ZoneInfo("Asia/Kolkata")
DEFAULT_WINDOW_DAYS = 60

# Approximate FX only, for prize estimates. Labelled approximate wherever shown.
USD_TO_INR_APPROX = 83

# The six sources (order also used as the dedup field-preference order elsewhere).
SOURCES = ["devfolio", "unstop", "devpost", "luma", "ctftime", "mlh"]

INTERESTS = [
    "ai_ml", "web", "web3", "security", "design",
    "mobile", "data", "iot_hardware", "open",
]
MODES = ["online", "hybrid", "onsite", "not stated"]


# ---- Helpers ---------------------------------------------------------------
def _get(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def _get_bool(name: str, default: bool = False) -> bool:
    v = os.environ.get(name)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


# ---- Static-ish config (safe to read at import) ----------------------------
GEMINI_MODEL = _get("GEMINI_MODEL", "gemini-2.5-flash")


def cors_origins() -> list[str]:
    raw = _get("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000")
    return [o.strip() for o in raw.split(",") if o.strip()]


# ---- Live-read config (read each call) -------------------------------------
def tinyfish_api_key() -> str:
    return os.environ.get("TINYFISH_API_KEY", "")


def gemini_api_key() -> str:
    return os.environ.get("GEMINI_API_KEY", "")


def tinyfish_key_set() -> bool:
    return bool(tinyfish_api_key())


def gemini_key_set() -> bool:
    return bool(gemini_api_key())


def allow_agent_fallback() -> bool:
    return _get_bool("ALLOW_AGENT_FALLBACK", False)


def dev_cache_enabled() -> bool:
    return _get_bool("DEV_CACHE", False)


def selftest_enabled() -> bool:
    """M1 connectivity self-test (one free search) on run start. Default on."""
    return _get_bool("RADAR_SELFTEST", True)
