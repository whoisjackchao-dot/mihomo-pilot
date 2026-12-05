"""The switching policy: when is a measured better node worth switching to.

Pure logic with an injected clock so the anti-flap rules (margin, consecutive
confirmations, cooldown, hourly cap) are testable without sleeping.

Rationale for each rule is in the docstring of :meth:`Policy.decide`.
"""

from __future__ import annotations

from .config import PolicyConfig
from .models import Decision, Measurement


class Policy:
    """Stateful decision engine; one instance per process."""

    def __init__(self, cfg: PolicyConfig) -> None:
        self.cfg = cfg
        self._pending: dict[str, tuple[str, int]] = {}
        self._last_switch: dict[str, float] = {}
        self._switch_times: list[float] = []

    # -- public ---------------------------------------------------------
    def decide(
        self,
        group: str,
        current: str | None,
        current_ms: float | None,
        ranked: list[Measurement],
        now: float,
    ) -> Decision:
        """Return the decision for one group.

        Order matters: cheap "do nothing" reasons must be reachable before the
        confirmation counter increments, otherwise a noisy candidate can keep
        the counter alive forever.
        """

        if not ranked:
            return self._hold(group, current, None, "no_measurement")

        best = ranked[0]
        best_ms = best.e2e_ms
        assert best_ms is not None  # ranked only contains measured nodes

        if current is None:
            return self._hold(group, current, best.node, "current_unknown")
        if current_ms is None:
            # We cannot prove the current node is worse, so we must not switch.
            return self._hold(group, current, best.node, "current_unmeasured")
        if best.node == current:
            self._pending.pop(group, None)
            return self._hold(group, current, best.node, "current_is_best")

        improvement = current_ms - best_ms
        if improvement < self.cfg.margin_ms:
            return self._hold(group, current, best.node, "below_margin", improvement)

        last = self._last_switch.get(group)
        if last is not None and now - last < self.cfg.cooldown_s:
            return self._hold(group, current, best.node, "cooldown", improvement)

        recent = [t for t in self._switch_times if now - t < 3600]
        if len(recent) >= self.cfg.max_switch_per_hour:
            return self._hold(group, current, best.node, "hourly_cap", improvement)

        pending_target, count = self._pending.get(group, (None, 0))
        if pending_target is not None and pending_target != best.node:
            # 两个候选只差几毫秒时，每轮"最优"会在它们之间反复翻转。若因此把计数清零，
            # 确认永远攒不满，组就再也不会切换（实测：169.1ms 与 172.8ms 交替，YouTube
            # 一直停在 690ms 的美国节点上）。所以只要旧目标还在噪声范围内、且仍显著优于
            # 当前节点，就继续沿用这个"要换"的意图。
            by_name = {m.node: m for m in ranked}
            prev = by_name.get(pending_target)
            prev_ms = prev.e2e_ms if prev else None
            keep = (
                prev_ms is not None
                and abs(prev_ms - best_ms) <= self.cfg.margin_ms
                and current_ms - prev_ms >= self.cfg.margin_ms
            )
            if not keep:
                pending_target, count = None, 0

        if pending_target is None:
            pending_target = best.node
        count += 1
        self._pending[group] = (pending_target, count)
        if count < self.cfg.confirmations:
            return self._hold(group, current, best.node, "awaiting_confirmation", improvement)

        self._pending.pop(group, None)
        return Decision(
            action="switch",
            group=group,
            current=current,
            target=best.node,
            reason="confirmed_better",
            improvement_ms=improvement,
        )

    def record_switch(self, group: str, now: float) -> None:
        self._last_switch[group] = now
        self._switch_times = [t for t in self._switch_times if now - t < 3600]
        self._switch_times.append(now)

    def pending(self, group: str) -> tuple[str, int] | None:
        return self._pending.get(group)

    def snapshot(self) -> dict:
        return {
            "pending": {g: {"target": t, "count": c} for g, (t, c) in self._pending.items()},
            "last_switch": dict(self._last_switch),
            "switches_last_hour": len(self._switch_times),
        }

    # -- internal -------------------------------------------------------
    def _hold(
        self,
        group: str,
        current: str | None,
        target: str | None,
        reason: str,
        improvement: float | None = None,
    ) -> Decision:
        return Decision(
            action="hold",
            group=group,
            current=current,
            target=target,
            reason=reason,
            improvement_ms=improvement,
        )
