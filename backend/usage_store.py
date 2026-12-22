"""Counters that every server instance shares, for limits that must hold across a whole deployment.

On serverless hosting each request may run in a different process, so a counter in memory limits nothing. The limits in
usage_guard.py therefore count in a store outside the process. Two stores have the same small interface:

- RedisRestStore: any Redis reachable over the Upstash-compatible REST protocol (POST <url>/pipeline with a JSON array
  of commands and a bearer token). It is the only place in the backend, besides the OpenAI clients, that opens a network
  connection. Nothing of a user's text is sent to it: only hashed client identifiers, feature names and counts.
- MemoryStore: the same behaviour inside one process. For local development and tests ONLY. It is never used on a
  deployed server, because there it would not be a safeguard.

The interface is two calls: enter() counts a request and takes its concurrency leases in one round trip; leave() gives
the leases back. A lease that is never given back (a crashed or timed-out function) expires by itself.
"""
import asyncio
import json
import logging
import time
import urllib.error
import urllib.request
from typing import List, Optional, Sequence, Tuple
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 2.5
MAX_RESPONSE_BYTES = 64_000

Counter = Tuple[str, int]              # key, seconds until the counting window is forgotten
Lease = Tuple[str, str, float]         # key, this request's id, how long the lease lasts in seconds


class StoreError(Exception):
    """The store could not be asked. The caller decides what that means; for AI endpoints it means "refuse"."""


class MemoryStore:
    """Process-local. Development and tests only: see the module text."""

    def __init__(self, clock=time.time):
        self._clock = clock
        self._counts = {}      # key -> [count, expires_at]
        self._leases = {}      # key -> {member: expires_at}
        self.calls = 0

    async def enter(self, counters: Sequence[Counter], leases: Sequence[Lease]) -> Tuple[List[int], List[int]]:
        self.calls += 1
        now = self._clock()
        counts = []
        for key, ttl in counters:
            entry = self._counts.get(key)
            if entry is None or entry[1] <= now:
                entry = self._counts[key] = [0, now + ttl]
            entry[0] += 1
            counts.append(entry[0])
        sizes = []
        for key, member, seconds in leases:
            held = self._leases.setdefault(key, {})
            for other in [m for m, until in held.items() if until <= now]:
                del held[other]
            held[member] = now + seconds
            sizes.append(len(held))
        return counts, sizes

    async def leave(self, leases: Sequence[Tuple[str, str]]) -> None:
        self.calls += 1
        for key, member in leases:
            self._leases.get(key, {}).pop(member, None)


class RedisRestStore:
    """A Redis database behind the Upstash-compatible REST protocol. One HTTPS request per call, bounded in time."""

    def __init__(self, url: str, token: str):
        parts = urlsplit(url)
        local = parts.hostname in ("127.0.0.1", "localhost", "::1")
        if parts.scheme != "https" and not (parts.scheme == "http" and local):
            raise StoreError("the store address must use https")
        if not parts.hostname or not token:
            raise StoreError("the store address or its token is missing")
        self._url = url.rstrip("/") + "/pipeline"
        self._token = token

    def _post(self, commands: list) -> list:
        request = urllib.request.Request(
            self._url, data=json.dumps(commands).encode("utf-8"), method="POST",
            headers={"Authorization": f"Bearer {self._token}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                body = response.read(MAX_RESPONSE_BYTES + 1)
        except urllib.error.HTTPError as error:
            # The status only: a body or a URL could carry the token back into a log.
            raise StoreError(f"store answered {error.code}") from None
        except Exception as error:
            raise StoreError(f"store not reached ({type(error).__name__})") from None
        if len(body) > MAX_RESPONSE_BYTES:
            raise StoreError("store answer too large")
        try:
            results = json.loads(body)
        except ValueError:
            raise StoreError("store answer not understood") from None
        if not isinstance(results, list) or len(results) != len(commands):
            raise StoreError("store answer has the wrong shape")
        values = []
        for item in results:
            if not isinstance(item, dict) or "error" in item or "result" not in item:
                raise StoreError("a store command failed")
            values.append(item["result"])
        return values

    async def _send(self, commands: list) -> list:
        return await asyncio.to_thread(self._post, commands)

    async def enter(self, counters: Sequence[Counter], leases: Sequence[Lease]) -> Tuple[List[int], List[int]]:
        now = time.time()
        commands: list = []
        for key, ttl in counters:
            # The window starts with its first request: SET NX gives the key its lifetime once, INCR counts.
            commands += [["SET", key, "0", "EX", str(int(ttl)), "NX"], ["INCR", key]]
        for key, member, seconds in leases:
            commands += [["ZREMRANGEBYSCORE", key, "-inf", f"{now:.3f}"], ["ZADD", key, f"{now + seconds:.3f}", member],
                         ["ZCARD", key], ["EXPIRE", key, str(int(seconds) + 60)]]
        values = await self._send(commands)
        try:
            counts = [int(values[2 * i + 1]) for i in range(len(counters))]
            base = 2 * len(counters)
            sizes = [int(values[base + 4 * i + 2]) for i in range(len(leases))]
        except (TypeError, ValueError):
            raise StoreError("store answer has the wrong values") from None
        return counts, sizes

    async def leave(self, leases: Sequence[Tuple[str, str]]) -> None:
        if leases:
            await self._send([["ZREM", key, member] for key, member in leases])


_cached: Optional[Tuple[Tuple[str, str], RedisRestStore]] = None


def shared(url: str, token: str) -> RedisRestStore:
    """One client per address and token for the life of the process."""
    global _cached
    if _cached is None or _cached[0] != (url, token):
        _cached = ((url, token), RedisRestStore(url, token))
    return _cached[1]
