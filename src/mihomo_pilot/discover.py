"""Rule-based discovery of the managed group(s).

Subscriptions rename groups when they are refreshed (2026-12-20: ``Google`` /
``YouTube`` / ``全球代理`` disappeared and ``🔰国外流量`` became the shared exit).
Writing the name in the config breaks silently after such a refresh, so the
pilot can derive the name from mihomo's own rule table instead.

The rule is derived from data the controller already exposes (``GET /rules``):
every rule whose target is a group is followed through ``now`` links.  Chains
that end at a concrete node are proxied traffic; the deepest Selector shared by
all of them is the exit group (``🔰国外流量`` in the 2026-12-20 subscription).
If no common Selector exists we fall back to the last Selector of the
``Match`` rule's chain.
"""

from __future__ import annotations

from typing import Any

GROUP_TYPES = frozenset({"selector", "urltest", "fallback", "loadbalance", "relay"})
BUILTIN_TARGETS = frozenset({"DIRECT", "REJECT", "REJECT-DROP", "PASS", "COMPATIBLE"})
MAX_HOPS = 16


def _walk(proxies: dict[str, dict[str, Any]], target: Any) -> tuple[list[str], str | None]:
    """Follow ``now`` from *target*.

    Returns ``(selectors, terminal)``: every Selector group on the way and the
    final concrete node (or built-in like ``DIRECT``).  ``terminal`` is None
    when the chain is broken or ends at a group without a ``now``.
    """

    chain: list[str] = []
    seen: set[str] = set()
    name = target if isinstance(target, str) else None
    while name and name not in seen and len(seen) < MAX_HOPS:
        seen.add(name)
        meta = proxies.get(name)
        if not isinstance(meta, dict):
            return [], None
        gtype = str(meta.get("type", "")).lower()
        if gtype not in GROUP_TYPES:
            return chain, name
        if gtype == "selector":
            chain.append(name)
        nxt = meta.get("now")
        if not isinstance(nxt, str) or not nxt:
            return chain, None
        name = nxt
    return chain, None


def discover_rule_groups(
    proxies: dict[str, dict[str, Any]], rules: list[dict[str, Any]]
) -> list[str]:
    """Return the Selector group(s) that the rule table sends proxied traffic to."""

    if not isinstance(rules, list) or not rules:
        return []
    paths: list[list[str]] = []
    match_chain: list[str] = []
    for rule in rules:
        if not isinstance(rule, dict):
            continue
        chain, terminal = _walk(proxies, rule.get("proxy"))
        if str(rule.get("type", "")).lower() == "match" and terminal is not None:
            match_chain = chain
        if chain and terminal and terminal not in BUILTIN_TARGETS:
            paths.append(chain)
    if paths:
        common = set(paths[0])
        for path in paths[1:]:
            common &= set(path)
        if common:
            # 纵深共享：多个公共 Selector 时取最靠近节点的那一个（真正的出口）。
            return [name for name in paths[0] if name in common][-1:]
    if match_chain:
        return [match_chain[-1]]
    return []
