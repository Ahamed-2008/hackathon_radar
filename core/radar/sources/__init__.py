"""Source registry: name -> async collect(ctx) -> list[RawEvent].

Each source does its best and swallows per-item parse errors; a hard failure
(e.g. the fetch itself fails) may raise and is turned into a SourceReport
(ok=False) by the pipeline orchestrator.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Awaitable, Callable

from ..models import Profile, RawEvent
from ..tinyfish_client import RadarTinyFish


@dataclass
class SourceContext:
    client: RadarTinyFish
    profile: Profile
    today: date
    now: datetime


Collect = Callable[[SourceContext], Awaitable[list[RawEvent]]]


def strip_html(html: str | None) -> str:
    """Crude tag strip + entity unescape, enough for keeping raw_text."""
    if not html:
        return ""
    import html as _html

    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.I | re.S)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</(p|div|li|h[1-6])>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = _html.unescape(text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


# Populated at import time below.
SOURCES: dict[str, Collect] = {}


def _register():
    from . import ctftime, devfolio, devpost, luma, mlh, unstop  # noqa: WPS433

    SOURCES.update({
        "devpost": devpost.collect,
        "unstop": unstop.collect,
        "devfolio": devfolio.collect,
        "ctftime": ctftime.collect,
        "mlh": mlh.collect,
        "luma": luma.collect,
    })


_register()
