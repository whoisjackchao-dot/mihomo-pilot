#!/usr/bin/env python3
"""G3 回放：把真机测到的端到端延迟按 ±30% 抖动重放，数切换次数与误切次数。

为什么是回放而不是真注入：路由器是家里正在用的旁路网关，往链路里塞 `tc netem`
会影响全部设备；所以这里用「真实测量值 + 人工抖动」驱动**真实的 Policy 类**，
回答"在给定抖动幅度下，策略会不会误切"。证据等级记为「模型回放」，不等于真机注入。

误切的定义：切过去的节点在**无抖动基线**里比基线最优差出超过一个 margin —— 也就是
被抖动骗了。

用法：
    python tools/jitter_replay.py --status D:/DSH/tmp/cycles/status-091511.json --rounds 30
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mihomo_pilot.config import PolicyConfig  # noqa: E402
from mihomo_pilot.models import Measurement  # noqa: E402
from mihomo_pilot.policy import Policy  # noqa: E402


def load_baseline(path: Path) -> tuple[str, str, dict[str, float]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    groups = (data.get("round") or {}).get("groups") or {}
    managed = [k for k in groups if not k.startswith("_")]
    if not managed:
        raise SystemExit("状态文件里没有托管组")
    group = managed[0]
    entry = groups[group]
    current = entry.get("current") or entry.get("now")
    baseline = {
        name: float(m["e2e_ms"])
        for name, m in (groups.get("_measurements") or {}).items()
        if m.get("e2e_ms")
    }
    if not baseline:
        raise SystemExit("状态文件里没有可用的端到端测量")
    return group, current, baseline


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", required=True, help="一轮真实 /api/status 的 JSON")
    ap.add_argument("--rounds", type=int, default=30)
    ap.add_argument("--jitter", type=float, default=0.30, help="相对抖动幅度，0.3 = ±30%%")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--interval", type=float, default=120.0)
    ap.add_argument("--margin", type=float, default=40.0)
    ap.add_argument("--current", help="覆盖起始当前节点（用来观察从次优节点收敛）")
    args = ap.parse_args()

    group, current, baseline = load_baseline(Path(args.status))
    true_best = min(baseline, key=baseline.get)  # 无抖动时的真实最优
    policy = Policy(PolicyConfig(margin_ms=args.margin, confirmations=2, cooldown_s=300.0))
    rng = random.Random(args.seed)

    switches = 0
    false_switches = 0
    now = 0.0
    for i in range(args.rounds):
        measured: dict[str, Measurement] = {}
        for name, ms in baseline.items():
            factor = 1.0 + rng.uniform(-args.jitter, args.jitter)
            measured[name] = Measurement(
                node=name, api_delay_ms=ms, e2e_samples=(ms * factor,), failures=0
            )
        ranked = sorted(
            [m for m in measured.values() if m.measured], key=lambda m: m.e2e_ms or float("inf")
        )
        cur_ms = measured[current].e2e_ms if current in measured else None
        decision = policy.decide(group, current, cur_ms, ranked, now)
        if decision.action == "switch" and decision.target:
            switches += 1
            if baseline[decision.target] - baseline[true_best] > args.margin:
                false_switches += 1
                print(
                    f"  round {i:2d}: 误切 {current[:22]} → {decision.target[:22]}"
                    f"（基线差 {baseline[decision.target] - baseline[true_best]:.1f}ms）"
                )
            else:
                print(f"  round {i:2d}: 切 {current[:22]} → {decision.target[:22]}")
            policy.record_switch(group, now)
            current = decision.target
        now += args.interval

    hours = args.rounds * args.interval / 3600
    print(
        f"\n基线 {len(baseline)} 节点 / 抖动 ±{int(args.jitter * 100)}% / "
        f"{args.rounds} 轮 / 周期 {args.interval:.0f}s / seed={args.seed}"
    )
    print(f"切换 {switches} 次，其中误切 {false_switches} 次")
    print(f"折算换手 {switches / hours:.2f} 次/小时（G8 门槛 ≤6）；误切率 {false_switches / max(switches, 1):.0%}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
