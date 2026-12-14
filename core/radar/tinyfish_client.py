"""Thin wrapper over the TinyFish async SDK.

Responsibilities (PLAN.md section 3):
  * search() / fetch() / agent() with a uniform interface
  * per-run in-memory cache so a URL is never fetched twice in one run
  * optional disk cache under cache/ when DEV_CACHE=1 (dev only)
  * a call counter: {"search", "fetch_urls", "agent", "paid_calls"}
  * a trace hook: every call emits a tool_call event to the run's stream
  * free-allowance exhaustion surfaced as a distinct, catchable error
  * agent() is disabled unless ALLOW_AGENT_FALLBACK=true

Verified against tinyfish 0.11.1:
  client.search.query(query, *, location, language, page, ...) -> SearchQueryResponse(.results)
  client.fetch.get_contents(urls, *, format, links, per_url_timeout_ms, ...) -> FetchResponse(.results, .errors)
  client.agent.run(*, goal, url, output_schema, browser_profile) -> AgentRunResponse
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Awaitable, Callable, Optional

from tinyfish import (
    AsyncTinyFish,
    BrowserProfile,
    FetchError,
    FetchResponse,
    FetchResult,
    RateLimitError,
    SearchQueryResponse,
)

from . import config

TraceCb = Callable[[dict], Awaitable[None]]

CACHE_DIR = Path("cache")


class TinyFishAllowanceExhausted(Exception):
    """Raised when TinyFish reports the free daily allowance is used up."""


def _chunks(seq: list, n: int):
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def _opts_key(opts: dict) -> tuple:
    return tuple(sorted((k, repr(v)) for k, v in opts.items()))


class RadarTinyFish:
    def __init__(self, trace_cb: Optional[TraceCb] = None):
        self._trace_cb = trace_cb
        self._client: Optional[AsyncTinyFish] = None
        self.counters: dict[str, int] = {
            "search": 0, "fetch_urls": 0, "agent": 0, "paid_calls": 0,
        }
        # Per-run in-memory caches (live objects).
        self._search_cache: dict[tuple, SearchQueryResponse] = {}
        self._fetch_cache: dict[tuple, tuple[Optional[FetchResult], Optional[FetchError]]] = {}
        self._dev_cache = config.dev_cache_enabled()
        if self._dev_cache:
            CACHE_DIR.mkdir(exist_ok=True)

    # ---- plumbing ----------------------------------------------------------
    @property
    def calls(self) -> dict[str, int]:
        return dict(self.counters)

    def _sdk(self) -> AsyncTinyFish:
        if not config.tinyfish_key_set():
            raise RuntimeError("TINYFISH_API_KEY is not set")
        if self._client is None:
            self._client = AsyncTinyFish(api_key=config.tinyfish_api_key())
        return self._client

    async def _trace(self, tool: str, target: str, t0: float, ok: bool, error: Optional[str]):
        if self._trace_cb is None:
            return
        await self._trace_cb({
            "type": "tool_call",
            "tool": tool,
            "target": target,
            "ms": int((time.monotonic() - t0) * 1000),
            "ok": ok,
            "error": error,
            "calls_so_far": dict(self.counters),
        })

    @staticmethod
    def _maybe_allowance(err: Exception):
        blob = f"{err} {getattr(err, 'body', '') or ''}".lower()
        if "free_allowance_exhausted" in blob or ("allowance" in blob and "exhaust" in blob):
            raise TinyFishAllowanceExhausted("TinyFish daily allowance exhausted") from err

    # ---- disk cache (dev only) --------------------------------------------
    def _disk_path(self, key: tuple) -> Path:
        h = hashlib.sha256(repr(key).encode("utf-8")).hexdigest()[:24]
        return CACHE_DIR / f"{h}.json"

    def _disk_read(self, key: tuple) -> Optional[Any]:
        if not self._dev_cache:
            return None
        p = self._disk_path(key)
        if not p.exists():
            return None
        try:
            return json.loads(p.read_text())
        except Exception:
            return None

    def _disk_write(self, key: tuple, obj: Any):
        if not self._dev_cache:
            return
        try:
            self._disk_path(key).write_text(json.dumps(obj))
        except Exception:
            pass

    # ---- search ------------------------------------------------------------
    async def search(self, query: str, *, bypass_cache: bool = False, **kw) -> SearchQueryResponse:
        key = ("search", query, _opts_key(kw))
        if not bypass_cache:
            if key in self._search_cache:
                return self._search_cache[key]
            disk = self._disk_read(key)
            if disk is not None:
                resp = SearchQueryResponse.model_validate(disk)
                self._search_cache[key] = resp
                return resp

        t0 = time.monotonic()
        try:
            resp = await self._sdk().search.query(query, **kw)
        except RateLimitError as e:
            self._maybe_allowance(e)
            await self._trace("search", query, t0, False, str(e))
            raise
        except Exception as e:
            await self._trace("search", query, t0, False, str(e))
            raise

        self.counters["search"] += 1
        await self._trace("search", query, t0, True, None)
        if not bypass_cache:
            self._search_cache[key] = resp
            self._disk_write(key, resp.model_dump(mode="json"))
        return resp

    # ---- fetch -------------------------------------------------------------
    async def fetch(
        self,
        urls: list[str],
        *,
        bypass_cache: bool = False,
        format: str = "markdown",
        links: bool = True,
        per_url_timeout_ms: int = 45_000,
        **kw,
    ) -> FetchResponse:
        # de-duplicate URLs, preserve order
        urls = list(dict.fromkeys(urls))
        opts = {"format": format, "links": links, "per_url_timeout_ms": per_url_timeout_ms, **kw}
        opt_key = _opts_key(opts)

        results: list[FetchResult] = []
        errors: list[FetchError] = []
        to_fetch: list[str] = []

        for u in urls:
            if bypass_cache:
                to_fetch.append(u)
                continue
            ck = ("fetch", u, opt_key)
            if ck in self._fetch_cache:
                r, e = self._fetch_cache[ck]
                if r is not None:
                    results.append(r)
                if e is not None:
                    errors.append(e)
                continue
            disk = self._disk_read(ck)
            if disk is not None:
                r = FetchResult.model_validate(disk["result"]) if disk.get("result") else None
                e = FetchError.model_validate(disk["error"]) if disk.get("error") else None
                self._fetch_cache[ck] = (r, e)
                if r is not None:
                    results.append(r)
                if e is not None:
                    errors.append(e)
                continue
            to_fetch.append(u)

        for chunk in _chunks(to_fetch, 10):  # SDK accepts 1-10 URLs per call
            target = chunk[0] if len(chunk) == 1 else f"{len(chunk)} urls"
            t0 = time.monotonic()
            try:
                resp = await self._sdk().fetch.get_contents(
                    chunk, format=format, links=links,
                    per_url_timeout_ms=per_url_timeout_ms, **kw,
                )
            except RateLimitError as e:
                self._maybe_allowance(e)
                await self._trace("fetch", target, t0, False, str(e))
                raise
            except Exception as e:
                await self._trace("fetch", target, t0, False, str(e))
                raise

            self.counters["fetch_urls"] += len(chunk)
            await self._trace("fetch", target, t0, True, None)

            for r in resp.results:
                results.append(r)
                ck = ("fetch", r.url, opt_key)
                self._fetch_cache[ck] = (r, None)
                self._disk_write(ck, {"result": r.model_dump(mode="json"), "error": None})
            for e in resp.errors:
                errors.append(e)
                ck = ("fetch", e.url, opt_key)
                self._fetch_cache[ck] = (None, e)
                self._disk_write(ck, {"result": None, "error": e.model_dump(mode="json")})

        return FetchResponse(results=results, errors=errors)

    # ---- agent (paid, off by default) -------------------------------------
    async def agent(self, *, goal: str, url: str, output_schema: Optional[dict] = None):
        if not config.allow_agent_fallback():
            raise RuntimeError("Agent fallback is disabled (set ALLOW_AGENT_FALLBACK=true)")

        last_exc: Optional[Exception] = None
        for profile in (BrowserProfile.LITE, BrowserProfile.STEALTH):
            t0 = time.monotonic()
            try:
                resp = await self._sdk().agent.run(
                    goal=goal, url=url, output_schema=output_schema,
                    browser_profile=profile,
                )
            except Exception as e:
                last_exc = e
                await self._trace("agent", url, t0, False, str(e))
                continue

            self.counters["agent"] += 1
            self.counters["paid_calls"] += 1
            await self._trace("agent", url, t0, True, None)

            if profile is BrowserProfile.LITE and self._looks_blocked(resp):
                continue  # retry once with STEALTH
            return resp

        if last_exc is not None:
            raise last_exc
        raise RuntimeError("Agent run returned a blocked result on both profiles")

    @staticmethod
    def _looks_blocked(resp: Any) -> bool:
        blob = str(resp).lower()
        return any(m in blob for m in ("captcha", "access denied", "are you a robot", "forbidden"))
