"""Rule-based group discovery: pure logic, no I/O."""

from __future__ import annotations

from mihomo_pilot.discover import discover_rule_groups


def make_proxies() -> dict[str, dict]:
    return {
        "⚓️其他流量": {"type": "Selector", "now": "🔰代理出口", "all": ["🔰代理出口"]},
        "🎬ai": {"type": "Selector", "now": "🔰代理出口", "all": ["🔰代理出口"]},
        "Ⓜ️微软服务": {"type": "Selector", "now": "DIRECT", "all": ["DIRECT"]},
        "🔰代理出口": {"type": "Selector", "now": "♻️自动选择", "all": ["♻️自动选择", "A"]},
        "♻️自动选择": {"type": "URLTest", "now": "A", "all": ["A", "B"]},
        "A": {"type": "Vmess"},
        "B": {"type": "Vless"},
        "DIRECT": {"type": "Direct"},
    }


def make_rules() -> list[dict]:
    return [
        {"type": "DomainSuffix", "payload": "steamcontent.com", "proxy": "DIRECT"},
        {"type": "Domain", "payload": "ai.com", "proxy": "🎬ai"},
        {"type": "DomainSuffix", "payload": "microsoft.com", "proxy": "Ⓜ️微软服务"},
        {"type": "GeoIP", "payload": "cn", "proxy": "DIRECT"},
        {"type": "Match", "payload": "", "proxy": "⚓️其他流量"},
    ]


def test_common_selector_of_proxied_rules_is_found():
    assert discover_rule_groups(make_proxies(), make_rules()) == ["🔰代理出口"]


def test_match_chain_is_used_when_no_common_selector_exists():
    rules = [{"type": "Match", "payload": "", "proxy": "⚓️其他流量"}]
    assert discover_rule_groups(make_proxies(), rules) == ["🔰代理出口"]


def test_rules_going_direct_are_not_discovered():
    proxies = {
        "Ⓜ️微软服务": {"type": "Selector", "now": "DIRECT"},
        "DIRECT": {"type": "Direct"},
    }
    rules = [
        {"type": "Domain", "payload": "a", "proxy": "Ⓜ️微软服务"},
        {"type": "Match", "payload": "", "proxy": "DIRECT"},
    ]
    assert discover_rule_groups(proxies, rules) == []


def test_empty_or_missing_rules_return_nothing():
    assert discover_rule_groups(make_proxies(), []) == []


def test_cycle_is_broken_without_hanging():
    proxies = {
        "A": {"type": "Selector", "now": "B"},
        "B": {"type": "Selector", "now": "A"},
    }
    assert discover_rule_groups(proxies, [{"type": "Match", "proxy": "A"}]) == []


def test_selector_pointing_directly_to_node():
    proxies = {"G": {"type": "Selector", "now": "N"}, "N": {"type": "Vmess"}}
    assert discover_rule_groups(proxies, [{"type": "Match", "proxy": "G"}]) == ["G"]
