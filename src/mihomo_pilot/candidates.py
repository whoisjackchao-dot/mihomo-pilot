"""Candidate selection: which proxy names may be considered as switch targets.

Kept free of I/O so the rules can be tested without a controller.
"""

from __future__ import annotations

import re
from functools import lru_cache

from .config import CandidatesConfig

#: mihomo resource types that are concrete outbound nodes. Groups and built-ins
#: are deliberately absent: switching a group to another group is how the
#: subscription's own url-test gets silently re-enabled.
#:
#: Compared case-insensitively: mihomo reports ``Vmess``/``Vless``/``Wireguard``
#: while documentation and older configs use ``VMess``/``VLESS``/``WireGuard``.
NODE_TYPES = frozenset(
    name.lower()
    for name in (
        "Shadowsocks",
        "ShadowsocksR",
        "VMess",
        "VLESS",
        "Trojan",
        "Hysteria",
        "Hysteria2",
        "Tuic",
        "WireGuard",
        "Snell",
        "Mieru",
        "AnyTLS",
        "SSH",
        "Socks5",
        "Http",
    )
)

BUILTIN_TARGETS = frozenset({"DIRECT", "REJECT", "REJECT-DROP", "PASS", "COMPATIBLE"})


class CandidateError(ValueError):
    """Raised when configured include/exclude patterns are not valid regexes."""


@lru_cache(maxsize=32)
def _patterns(patterns: tuple[str, ...]) -> tuple[re.Pattern[str], ...]:
    try:
        return tuple(re.compile(p) for p in patterns)
    except re.error as exc:
        raise CandidateError(f"候选规则不是合法正则: {exc}") from exc


def is_candidate(name: str, proxy_type: str | None, cfg: CandidatesConfig) -> bool:
    """Return True when *name* may be used as a switch target."""

    # Compile first: an invalid pattern must fail loudly even for names that
    # would otherwise be filtered out earlier.
    include = _patterns(cfg.include)
    exclude = _patterns(cfg.exclude)

    if not name or name in BUILTIN_TARGETS:
        return False
    if proxy_type is not None and proxy_type.lower() not in NODE_TYPES:
        return False
    if include and not any(p.search(name) for p in include):
        return False
    if any(p.search(name) for p in exclude):
        return False
    return True


def select_candidates(proxies: dict[str, dict], cfg: CandidatesConfig) -> list[str]:
    """Filter a ``/proxies`` payload down to switchable node names."""

    return [
        name
        for name, meta in proxies.items()
        if is_candidate(name, (meta or {}).get("type"), cfg)
    ]


_FLAG_RE = re.compile(r"^[\U0001F1E6-\U0001F1FF]{2}")


def region_key(name: str) -> str:
    """Best-effort region bucket used to keep the shortlist diverse.

    Why this exists: mihomo's own ``delay`` endpoint ranks US nodes far ahead of
    Asian ones (small handshake RTT) while their real end-to-end latency is 2–4×
    worse. A plain "top N by API delay" shortlist therefore never even measures
    the HK/JP nodes that would win (docs/07-evidence-log.md, E08).
    """

    match = _FLAG_RE.match(name)
    if match:
        return match.group(0)
    head = re.split(r"[\s\-_|【]", name.strip(), maxsplit=1)[0]
    return head or name


def shortlist(ordered: list[str], per_region: int, limit: int) -> list[str]:
    """Take up to *per_region* nodes per region, overall capped at *limit*.

    *ordered* is expected to be sorted by API delay, so the per-region keep is
    the best one within that region.
    """

    picks: list[str] = []
    counts: dict[str, int] = {}
    for name in ordered:
        region = region_key(name)
        if counts.get(region, 0) >= per_region:
            continue
        counts[region] = counts.get(region, 0) + 1
        picks.append(name)
        if len(picks) >= limit:
            break
    return picks
