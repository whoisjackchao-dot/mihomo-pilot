"""Small value objects shared by the controller, prober, policy and web layers."""

from __future__ import annotations

import statistics
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Measurement:
    """One candidate node measured in a single evaluation round."""

    node: str
    api_delay_ms: float | None = None
    e2e_samples: tuple[float, ...] = ()
    failures: int = 0

    @property
    def e2e_ms(self) -> float | None:
        return statistics.median(self.e2e_samples) if self.e2e_samples else None

    @property
    def measured(self) -> bool:
        return bool(self.e2e_samples)

    def to_dict(self) -> dict[str, Any]:
        return {
            "node": self.node,
            "api_delay_ms": None if self.api_delay_ms is None else round(self.api_delay_ms, 1),
            "e2e_ms": None if self.e2e_ms is None else round(self.e2e_ms, 1),
            "samples": [round(s, 1) for s in self.e2e_samples],
            "failures": self.failures,
        }


@dataclass(frozen=True)
class Decision:
    """Outcome of one policy evaluation. ``hold`` never issues a write request."""

    action: str  # "switch" | "hold"
    group: str
    current: str | None
    target: str | None
    reason: str
    improvement_ms: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "group": self.group,
            "current": self.current,
            "target": self.target,
            "reason": self.reason,
            "improvement_ms": None if self.improvement_ms is None else round(self.improvement_ms, 1),
        }


@dataclass
class SwitchRecord:
    """Audit trail entry. ``R06`` requires all six fields to survive to the panel."""

    at: float
    group: str
    from_node: str | None
    to_node: str
    reason: str
    improvement_ms: float | None
    result: str  # "applied" | "dry_run" | "failed"
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "at": self.at,
            "at_human": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.at)),
            "group": self.group,
            "from": self.from_node,
            "to": self.to_node,
            "reason": self.reason,
            "improvement_ms": None if self.improvement_ms is None else round(self.improvement_ms, 1),
            "result": self.result,
            "detail": self.detail,
        }


@dataclass
class Round:
    """One evaluation round, as reported to the panel and to /metrics."""

    started_at: float
    finished_at: float | None = None
    controller_ok: bool = True
    error: str = ""
    groups: dict[str, dict[str, Any]] = field(default_factory=dict)
    #: 测量结束后把组还原到原节点失败时记在这里：组此刻停在某个候选节点上，需要人看见。
    restore_errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "controller_ok": self.controller_ok,
            "error": self.error,
            "groups": self.groups,
            "restore_errors": self.restore_errors,
        }
