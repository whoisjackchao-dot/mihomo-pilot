"""End-to-end probing *through* the mihomo proxy port.

This is the second half of the two-stage criterion (``R03``): the API delay only
tells us how fast the node handshakes from the router, so we additionally time
the first byte of a real request that traverses whatever the measured group
currently points at.
"""

from __future__ import annotations

import time
from urllib.parse import quote, urlsplit, urlunsplit

import httpx


class ProbeError(RuntimeError):
    """The proxy port itself is unusable (bad credentials, refused)."""


def build_proxy_url(url: str, username: str = "", password: str = "") -> str:
    """Inject credentials into a proxy URL without leaking them elsewhere."""

    if not username and not password:
        return url
    parts = urlsplit(url)
    auth = f"{quote(username, safe='')}:{quote(password, safe='')}"
    host = parts.hostname or ""
    netloc = f"{auth}@{host}"
    if parts.port:
        netloc += f":{parts.port}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


class Prober:
    def __init__(self, proxy_url: str, username: str = "", password: str = "", timeout_s: float = 5.0) -> None:
        self._proxy = build_proxy_url(proxy_url, username, password)
        self._timeout = timeout_s
        self._client = httpx.Client(
            proxy=self._proxy,
            timeout=timeout_s,
            trust_env=False,
            follow_redirects=False,
            headers={"Connection": "close", "User-Agent": "mihomo-pilot/0.1"},
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "Prober":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def check(self, url: str) -> None:
        """Raise :class:`ProbeError` when the proxy rejects us outright."""

        try:
            response = self._client.get(url)
        except httpx.HTTPError as exc:
            raise ProbeError(f"探测端口不可用: {exc}") from exc
        if response.status_code == 407:
            raise ProbeError("探测端口要求代理认证，请检查 proxy.username/password")
        if response.status_code >= 400:
            raise ProbeError(f"探测端口返回 {response.status_code}")

    def time_to_first_byte(self, url: str) -> float:
        """Return TTFB in milliseconds for one request through the proxy."""

        started = time.perf_counter()
        with self._client.stream("GET", url) as response:
            if response.status_code >= 400:
                raise ProbeError(f"探测目标返回 {response.status_code}")
            ttfb = (time.perf_counter() - started) * 1000.0
            response.read()
        return ttfb

    def sample(self, url: str, samples: int) -> tuple[tuple[float, ...], int]:
        """Take *samples* measurements; return (ok values, failure count).

        Failures are not retried: a node that answers 0/3 must show up as such,
        and the denominator is never trimmed (``G2`` measurement rules).
        """

        values: list[float] = []
        failures = 0
        for _ in range(samples):
            try:
                values.append(self.time_to_first_byte(url))
            except (httpx.HTTPError, ProbeError):
                failures += 1
        return tuple(values), failures
