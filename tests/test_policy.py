from __future__ import annotations

from mihomo_pilot.config import PolicyConfig
from mihomo_pilot.models import Measurement
from mihomo_pilot.policy import Policy


def mk(node: str, ms: float | None) -> Measurement:
    return Measurement(node=node, e2e_samples=() if ms is None else (ms,))


def policy(**kwargs) -> Policy:
    base = dict(margin_ms=40.0, confirmations=2, cooldown_s=300.0, max_switch_per_hour=6)
    base.update(kwargs)
    return Policy(PolicyConfig(**base))


def test_no_measurement_holds():
    d = policy().decide("Google", "A", 500.0, [], now=0)
    assert d.action == "hold" and d.reason == "no_measurement"


def test_current_unknown_holds():
    d = policy().decide("Google", None, None, [mk("B", 100)], now=0)
    assert d.reason == "current_unknown"


def test_current_unmeasured_holds():
    d = policy().decide("Google", "A", None, [mk("B", 100)], now=0)
    assert d.reason == "current_unmeasured"


def test_current_is_best_holds():
    d = policy().decide("Google", "A", 100, [mk("A", 100), mk("B", 200)], now=0)
    assert d.reason == "current_is_best"


def test_below_margin_holds():
    d = policy().decide("Google", "A", 130, [mk("B", 100)], now=0)
    assert d.reason == "below_margin" and d.improvement_ms == 30


def test_requires_confirmations_then_switches():
    p = policy(confirmations=2)
    ranked = [mk("B", 100)]
    first = p.decide("Google", "A", 600, ranked, now=0)
    assert first.reason == "awaiting_confirmation"
    second = p.decide("Google", "A", 600, ranked, now=60)
    assert second.action == "switch" and second.target == "B"
    assert second.improvement_ms == 500


def test_pending_resets_when_best_flips():
    p = policy(confirmations=2)
    p.decide("Google", "A", 600, [mk("B", 100)], now=0)
    p.decide("Google", "A", 600, [mk("C", 40)], now=60)
    third = p.decide("Google", "A", 600, [mk("B", 100)], now=120)
    assert third.reason == "awaiting_confirmation", "换目标必须重新计数，避免抖动即切换"


def test_noise_flip_keeps_confirmation_count():
    """两个候选只差几毫秒时不能清零计数，否则永远攒不满确认、组再也不切换。"""

    p = policy(confirmations=2, margin_ms=40)
    p.decide("Google", "A", 690, [mk("B", 170)], now=0)
    second = p.decide("Google", "A", 690, [mk("C", 173), mk("B", 170)], now=60)
    assert second.action == "switch", "169ms 与 173ms 交替不应让确认永远从头开始"
    assert second.target == "C"


def test_cooldown_blocks_repeat_switch():
    p = policy(confirmations=1, cooldown_s=300)
    p.record_switch("Google", now=10)
    d = p.decide("Google", "A", 600, [mk("B", 100)], now=100)
    assert d.reason == "cooldown"


def test_hourly_cap_blocks():
    p = policy(confirmations=1, cooldown_s=0, max_switch_per_hour=2)
    p.record_switch("Google", now=0)
    p.record_switch("YouTube", now=1)
    d = p.decide("Google", "A", 600, [mk("B", 100)], now=2)
    assert d.reason == "hourly_cap"


def test_switch_clears_pending_and_records():
    p = policy(confirmations=1)
    d = p.decide("Google", "A", 600, [mk("B", 100)], now=5)
    assert d.action == "switch"
    assert p.pending("Google") is None
    p.record_switch("Google", now=5)
    assert p.snapshot()["switches_last_hour"] == 1


def test_failed_node_without_samples_is_not_ranked():
    measured = Measurement(node="A", e2e_samples=(120.0, 130.0))
    failed = Measurement(node="B", e2e_samples=(), failures=3)
    ranked = [m for m in (measured, failed) if m.measured]
    d = policy().decide("Google", "C", 900, ranked, now=0)
    assert d.target == "A"
