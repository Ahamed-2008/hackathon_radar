"""Source registry: name -> async collect(ctx) -> list[RawEvent].

Populated from M2 onward (devfolio, unstop, devpost, luma, ctftime, mlh).
Kept empty in M1 so the pipeline skeleton and API can run end to end.
"""
from __future__ import annotations

from typing import Awaitable, Callable

# name -> async collect(ctx) -> list[RawEvent]
SOURCES: dict[str, Callable[..., Awaitable[list]]] = {}
