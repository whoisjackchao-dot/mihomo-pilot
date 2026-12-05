from __future__ import annotations

import pytest

from mihomo_pilot.candidates import (
    CandidateError,
    is_candidate,
    region_key,
    select_candidates,
    shortlist,
)
from mihomo_pilot.config import CandidatesConfig


def test_selector_group_is_not_a_candidate():
    assert is_candidate("自动选择", "URLTest", CandidatesConfig()) is False
    assert is_candidate("手动选择", "Selector", CandidatesConfig()) is False


@pytest.mark.parametrize("name", ["DIRECT", "REJECT", "PASS", "COMPATIBLE", "REJECT-DROP"])
def test_builtin_targets_are_never_candidates(name):
    assert is_candidate(name, "Direct", CandidatesConfig()) is False


def test_concrete_node_is_candidate():
    assert is_candidate("🇭🇰 Basic-香港-家庭宽带-02|v202611", "Shadowsocks", CandidatesConfig()) is True


def test_exclude_pattern_matches():
    cfg = CandidatesConfig(exclude=("美国",))
    assert is_candidate("🇺🇸 Basic-美国-BGP-12", "Vmess", cfg) is False
    assert is_candidate("🇭🇰 Basic-香港-BGP-09", "Vmess", cfg) is True


def test_include_pattern_is_whitelist():
    cfg = CandidatesConfig(include=(r"香港|HK",))
    assert is_candidate("香港-01", "Vmess", cfg) is True
    assert is_candidate("日本-01", "Vmess", cfg) is False


def test_select_candidates_filters_payload():
    proxies = {
        "DIRECT": {"type": "Direct"},
        "Google": {"type": "Selector", "now": "A"},
        "A": {"type": "Shadowsocks"},
        "B": {"type": "Vmess"},
    }
    assert select_candidates(proxies, CandidatesConfig()) == ["A", "B"]


def test_bad_regex_raises():
    with pytest.raises(CandidateError):
        is_candidate("A", "Vmess", CandidatesConfig(include=("([",)))


def test_region_key_uses_flag_prefix():
    assert region_key("🇭🇰 Basic-香港-BGP-09|v202611") == "🇭🇰"
    assert region_key("🇺🇸 美国-BGP-05【优化】") == "🇺🇸"


def test_region_key_falls_back_to_first_token():
    assert region_key("Basic-香港-BGP-09") == "Basic"
    assert region_key("德国【优化】") == "德国"


def test_shortlist_keeps_each_region_represented():
    ordered = [
        "🇺🇸 A-1", "🇺🇸 A-2", "🇺🇸 A-3",
        "🇭🇰 B-1", "🇭🇰 B-2",
        "🇯🇵 C-1",
    ]
    picks = shortlist(ordered, per_region=1, limit=10)
    assert picks == ["🇺🇸 A-1", "🇭🇰 B-1", "🇯🇵 C-1"], "只按 API 延迟取前 N 会让美国节点挤掉亚洲节点"


def test_shortlist_respects_limit():
    ordered = [f"🇺🇸 A-{i}" for i in range(5)] + ["🇭🇰 B-1"]
    assert shortlist(ordered, per_region=5, limit=3) == ["🇺🇸 A-0", "🇺🇸 A-1", "🇺🇸 A-2"]
