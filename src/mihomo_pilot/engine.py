"""Evaluation engine: one round = measure, rank, decide, maybe switch.

The engine owns all mutable runtime state; the web layer only reads snapshots.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from .candidates import select_candidates, shortlist
from .config import Config
from .controller import Controller, ControllerError, ControllerUnreachable
from .discover import discover_rule_groups
from .models import Measurement, Round, SwitchRecord
from .policy import Policy
from .prober import Prober

log = logging.getLogger("mihomo_pilot.engine")

HISTORY_LIMIT = 200

REASON_TEXT = {
    "no_measurement": "本轮没有可用测量",
    "current_unknown": "当前节点未知，不敢切",
    "current_unmeasured": "当前节点未测到，无法证明更差",
    "current_is_best": "当前已是最优",
    "below_margin": "提升未超过阈值",
    "cooldown": "冷却期内",
    "hourly_cap": "每小时切换次数已达上限",
    "awaiting_confirmation": "等待连续确认",
    "confirmed_better": "连续确认后判定更优",
}


def resolve_node(proxies: dict[str, dict], name: str | None, depth: int = 0) -> str | None:
    """Follow ``now`` links until a concrete node is reached."""

    if not name or depth > 8:
        return name
    meta = proxies.get(name)
    if not isinstance(meta, dict) or not meta.get("now"):
        return name
    return resolve_node(proxies, meta["now"], depth + 1)


class Engine:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.policy = Policy(cfg.policy)
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._history: deque[SwitchRecord] = deque(maxlen=HISTORY_LIMIT)
        self._round: Round | None = None
        self._status = "starting"
        self._error = ""
        self._started_at = time.time()
        self._next_run_at: float | None = time.time()
        self._measurements: dict[str, Measurement] = {}
        self._controller_version = ""
        self._switch_counts: dict[str, int] = {}
        self._managed_groups: tuple[str, ...] = tuple(cfg.groups)
        self._owner = threading.get_ident()

    # -- lifecycle ------------------------------------------------------
    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, name="pilot-engine", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 10.0) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.run_once()
            except Exception as exc:  # keep the daemon alive; state carries the reason
                log.exception("评估轮次异常: %s", exc)
                with self._lock:
                    self._status = "error"
                    self._error = str(exc)
            with self._lock:
                self._next_run_at = time.time() + self.cfg.interval_s
            if self._stop.wait(self.cfg.interval_s):
                break

    # -- one round ------------------------------------------------------
    def run_once(self, now: float | None = None) -> Round:
        now = now if now is not None else time.time()
        round_ = Round(started_at=now)
        cfg = self.cfg
        controller = Controller(cfg.controller.url, cfg.controller.secret, cfg.controller.timeout_s)
        prober = Prober(cfg.proxy.url, cfg.proxy.username, cfg.proxy.password, cfg.probe.timeout_s)
        try:
            round_ = self._evaluate(controller, prober, round_, now)
            status, error = "ok", ""
        except ControllerUnreachable as exc:
            status, error = "controller_down", str(exc)
        except ControllerError as exc:
            status, error = "controller_error", str(exc)
        except Exception as exc:  # noqa: BLE001 - reported, not swallowed silently
            log.exception("评估失败")
            status, error = "error", str(exc)
        finally:
            controller.close()
            prober.close()

        round_.finished_at = time.time()
        round_.error = error
        round_.controller_ok = status == "ok"
        with self._lock:
            self._status = status
            self._error = error
            self._round = round_
        if status != "ok":
            log.warning("本轮结束于 %s: %s", status, error)
        return round_

    def _evaluate(self, controller: Controller, prober: Prober, round_: Round, now: float) -> Round:
        cfg = self.cfg
        proxies = controller.proxies()
        managed = list(cfg.groups)
        if cfg.group_discovery == "rule":
            try:
                discovered = discover_rule_groups(proxies, controller.rules())
            except ControllerError as exc:
                # /rules 不可用时退回显式 groups；两者都没有会在下面直接报错。
                log.warning("按规则发现分组失败，退回显式 groups: %s", exc)
                discovered = []
            for name in discovered:
                if name not in managed:
                    managed.append(name)
            if discovered:
                log.info("按规则发现托管组: %s", ", ".join(discovered))
        with self._lock:
            self._managed_groups = tuple(managed)
        candidates = select_candidates(proxies, cfg.candidates)
        if not candidates:
            raise ControllerError("没有匹配到任何候选节点，请检查 candidates 配置")

        v = controller.version().get("version")
        with self._lock:
            self._controller_version = str(v or "")

        delays = self._api_delays(controller, candidates)
        ordered = sorted(candidates, key=lambda n: (delays.get(n) is None, delays.get(n) or 0.0))

        currents: dict[str, tuple[str | None, str | None]] = {}
        for group in managed:
            meta = proxies.get(group)
            if not isinstance(meta, dict):
                round_.groups[group] = {"error": f"组 {group!r} 不存在"}
                continue
            currents[group] = (meta.get("now"), resolve_node(proxies, meta.get("now")))
        if not currents:
            if not managed:
                raise ControllerError("没有任何可托管的组：groups 为空且规则发现无结果，拒绝继续")
            raise ControllerError("托管组全部不存在，拒绝继续")

        probe_group = next(iter(currents))
        probe_original = currents[probe_group][0]
        # 每个托管组当前的节点都必须被测到，否则那个组永远只能"当前未测到→不动"。
        probe_targets = [resolved for _, resolved in currents.values() if resolved]
        # 分区抽样的理由见 candidates.region_key：纯按 API 延迟取前 N 名会系统性偏向
        # 美国节点，实测 400ms+ 的节点会挤掉 180ms 的香港节点（E08）。
        probe_targets += shortlist(ordered, cfg.probe.per_region, cfg.probe.top_n)
        probe_targets = [n for i, n in enumerate(probe_targets) if n and n not in probe_targets[:i]]

        measurements = self._measure(
            controller, prober, probe_group, probe_original, probe_targets, delays, round_, managed
        )
        ranked = sorted(
            [m for m in measurements.values() if m.measured],
            key=lambda m: m.e2e_ms or float("inf"),
        )

        for group, (now_node, resolved) in currents.items():
            if group not in round_.groups or "error" in round_.groups.get(group, {}):
                pass
            current_ms = measurements[resolved].e2e_ms if resolved in measurements else None
            decision = self.policy.decide(group, resolved, current_ms, ranked, now)
            entry: dict[str, Any] = {
                "now": now_node,
                "current": resolved,
                "current_e2e_ms": None if current_ms is None else round(current_ms, 1),
                "decision": decision.to_dict(),
                "reason_text": REASON_TEXT.get(decision.reason, decision.reason),
                "best": ranked[0].node if ranked else None,
                "best_e2e_ms": round(ranked[0].e2e_ms, 1) if ranked and ranked[0].e2e_ms else None,
            }
            if decision.action == "switch" and decision.target:
                entry.update(self._apply(controller, decision, now, managed))
            round_.groups[group] = entry

        round_.groups["_measurements"] = {
            name: m.to_dict() for name, m in sorted(measurements.items(), key=lambda kv: kv[1].e2e_ms or 1e9)
        }
        round_.groups["_candidates_total"] = len(candidates)
        with self._lock:
            self._measurements = measurements
        return round_

    def _api_delays(self, controller: Controller, nodes: list[str]) -> dict[str, float | None]:
        url = self.cfg.probe.url

        def one(node: str) -> float | None:
            try:
                return controller.delay(node, url, int(self.cfg.probe.timeout_s * 1000))
            except Exception:  # noqa: BLE001 - a failed node is data, not a crash
                return None

        with ThreadPoolExecutor(max_workers=self.cfg.probe.max_concurrency) as pool:
            values = list(pool.map(one, nodes))
        return dict(zip(nodes, values))

    def _measure(
        self,
        controller: Controller,
        prober: Prober,
        group: str,
        original: str | None,
        targets: list[str],
        delays: dict[str, float | None],
        round_: Round | None = None,
        allowed_groups: tuple[str, ...] | list[str] | None = None,
    ) -> dict[str, Measurement]:
        allowed = self.cfg.groups if allowed_groups is None else allowed_groups
        measurements: dict[str, Measurement] = {}
        try:
            for node in targets:
                try:
                    controller.switch(group, node, allowed)
                except ControllerError as exc:
                    log.warning("临时切到 %s 失败: %s", node, exc)
                    measurements[node] = Measurement(node=node, api_delay_ms=delays.get(node), failures=1)
                    continue
                samples, failures = prober.sample(self.cfg.probe.url, self.cfg.probe.samples)
                measurements[node] = Measurement(
                    node=node,
                    api_delay_ms=delays.get(node),
                    e2e_samples=samples,
                    failures=failures,
                )
        finally:
            if original:
                # 还原失败最坏的后果是组停在某个候选节点上（测量期的钉住没解开），
                # 所以必须重试，并且把最终失败显式记到 round 里让人看见（G9）。
                for attempt in range(1, 4):
                    try:
                        controller.switch(group, original, allowed)
                        break
                    except ControllerError as exc:
                        if attempt == 3:
                            message = f"{group} 还原到 {original} 失败（已重试 3 次）: {exc}"
                            log.error("%s", message)
                            if round_ is not None:
                                round_.restore_errors.append(message)
                        else:
                            log.warning("还原 %s → %s 第 %d 次失败，重试: %s", group, original, attempt, exc)
                            time.sleep(0.2)
        return measurements

    def _apply(
        self,
        controller: Controller,
        decision,
        now: float,
        allowed_groups: tuple[str, ...] | list[str] | None = None,
    ) -> dict[str, Any]:
        allowed = self.cfg.groups if allowed_groups is None else allowed_groups
        record = SwitchRecord(
            at=now,
            group=decision.group,
            from_node=decision.current,
            to_node=decision.target or "",
            reason=decision.reason,
            improvement_ms=decision.improvement_ms,
            result="dry_run" if self.cfg.dry_run else "applied",
        )
        if not self.cfg.dry_run:
            try:
                controller.switch(decision.group, decision.target or "", allowed)
                self.policy.record_switch(decision.group, now)
            except ControllerError as exc:
                record.result = "failed"
                record.detail = str(exc)
                log.error("切换 %s → %s 失败: %s", decision.group, decision.target, exc)
        log.info(
            "%s %s: %s → %s (提升 %sms, %s)",
            "DRY-RUN" if self.cfg.dry_run else "SWITCH",
            record.group,
            record.from_node,
            record.to_node,
            record.improvement_ms,
            record.result,
        )
        with self._lock:
            self._history.append(record)
            key = f"{record.group}|{record.result}"
            self._switch_counts[key] = self._switch_counts.get(key, 0) + 1
        return {"switch": record.to_dict()}

    # -- read side ------------------------------------------------------
    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "status": self._status,
                "error": self._error,
                "dry_run": self.cfg.dry_run,
                "uptime_s": round(time.time() - self._started_at, 1),
                "controller_version": self._controller_version,
                "next_run_at": self._next_run_at,
                "interval_s": self.cfg.interval_s,
                "groups": list(self._managed_groups),
                "configured_groups": list(self.cfg.groups),
                "group_discovery": self.cfg.group_discovery,
                "probe_url": self.cfg.probe.url,
                "thresholds": {
                    "margin_ms": self.cfg.policy.margin_ms,
                    "confirmations": self.cfg.policy.confirmations,
                    "cooldown_s": self.cfg.policy.cooldown_s,
                },
                "round": self._round.to_dict() if self._round else None,
                "history": [r.to_dict() for r in reversed(self._history)],
                "switch_counts": dict(self._switch_counts),
                "policy": self.policy.snapshot(),
            }

    def measurements(self) -> dict[str, Measurement]:
        with self._lock:
            return dict(self._measurements)
