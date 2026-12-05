"""G3 真机抖动注入实验：基线一轮组 → 注入噪声再跑 → 判定是否误切。

这不是模型回放：探测请求真的经过 `tools/jitter_proxy.py`（链式到真实 mixed-port），
每个采样被叠加 ±j 的随机延迟，策略看到的就是被污染的测量值。

判据（对应 `docs/02-requirements.md` 的 `G3`）：
1. 用基线阶段（无注入）的每节点中位延迟作为"真值"；
2. 抖动阶段每次 `switch` 记一次切换；若目标节点的真值比"真值最优"差超过 `margin_ms`，
   记为**误切**（说明是噪声把差的节点推上来了）；
3. 输出误切率与折算换手（次/小时）。

用法：
    python tools/g3_live.py --config config.g3.yaml --baseline-rounds 6 --jitter-rounds 20
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from jitter_proxy import JitterProxy  # noqa: E402
from mihomo_pilot.config import ProxyConfig, load_config  # noqa: E402
from mihomo_pilot.engine import Engine  # noqa: E402


def _round_summary(round_) -> dict:
    out = {}
    for group, entry in round_.groups.items():
        if group.startswith("_"):
            continue
        decision = entry.get("decision") or {}
        out[group] = {
            "now": entry.get("now"),
            "current_e2e_ms": entry.get("current_e2e_ms"),
            "best": entry.get("best"),
            "best_e2e_ms": entry.get("best_e2e_ms"),
            "action": decision.get("action"),
            "reason": decision.get("reason"),
            "target": decision.get("target"),
            "improvement_ms": decision.get("improvement_ms"),
        }
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="G3 真机抖动注入")
    ap.add_argument("--config", default="config.g3.yaml")
    ap.add_argument("--baseline-rounds", type=int, default=6)
    ap.add_argument("--jitter-rounds", type=int, default=20)
    ap.add_argument("--jitter", type=float, default=0.30)
    ap.add_argument("--base-ms", type=float, default=180.0)
    ap.add_argument("--port", type=int, default=8899)
    ap.add_argument("--out", default=r"D:\DSH\tmp\g3-live.json")
    # 凭据不落盘：默认读环境变量（config.py 只支持 MIHOMO_PILOT_DRY_RUN，所以这里自己读）
    ap.add_argument("--controller-secret", default=os.environ.get("G3_CONTROLLER_SECRET", ""))
    ap.add_argument("--proxy-password", default=os.environ.get("G3_PROXY_PASSWORD", ""))
    args = ap.parse_args()

    # Config 是 frozen dataclass，改配置必须用 dataclasses.replace
    base = load_config(args.config)
    cfg = dataclasses.replace(
        base,
        dry_run=False,
        controller=dataclasses.replace(base.controller, secret=args.controller_secret or base.controller.secret),
        proxy=dataclasses.replace(base.proxy, password=args.proxy_password or base.proxy.password),
    )
    group = cfg.groups[0]
    real_proxy = (cfg.proxy.url, cfg.proxy.username, cfg.proxy.password)
    print(f"托管组 {cfg.groups}｜margin={cfg.policy.margin_ms}ms｜confirmations={cfg.policy.confirmations}｜真实代理 {real_proxy[0]}")

    engine = Engine(cfg)
    baseline: dict[str, list[float]] = {}
    log: list[dict] = []

    print("\n=== 阶段 A：基线（无注入）===")
    for i in range(args.baseline_rounds):
        round_ = engine.run_once()
        if round_.error:
            print(f"  A{i+1} 失败: {round_.error}")
            continue
        for node, m in engine.measurements().items():
            if m.e2e_ms is not None:
                baseline.setdefault(node, []).append(m.e2e_ms)
        s = _round_summary(round_).get(group, {})
        print(f"  A{i+1}: now={str(s.get('now'))[:24]} cur={s.get('current_e2e_ms')} best={str(s.get('best'))[:24]} {s.get('best_e2e_ms')} -> {s.get('action')}/{s.get('reason')}")
        log.append({"phase": "A", "round": i + 1, **s})

    truth = {n: statistics.median(v) for n, v in baseline.items() if v}
    if not truth:
        print("基线没有拿到任何有效测量，终止")
        return 2
    best_truth = min(truth.values())
    print("\n基线真值（中位）：")
    for n, v in sorted(truth.items(), key=lambda kv: kv[1]):
        print(f"  {n[:34]:36s} {v:7.1f}ms  {'← 最优' if v == best_truth else ''}")

    proxy = JitterProxy(
        upstream=f"{real_proxy[0].split('//')[1].rsplit(':', 1)[0]}:7893",
        jitter=args.jitter,
        base_ms=args.base_ms,
        port=args.port,
        username=real_proxy[1],
        password=real_proxy[2],
    ).start()
    cfg_j = dataclasses.replace(cfg, proxy=ProxyConfig(url=proxy.url))
    engine_j = Engine(cfg_j)
    print(f"\n=== 阶段 B：注入 ±{args.jitter:.0%}（{proxy.url} → 真实代理）===")

    switches: list[dict] = []
    last_now = None
    for i in range(args.jitter_rounds):
        round_ = engine_j.run_once()
        if round_.error:
            print(f"  B{i+1} 失败: {round_.error}")
            continue
        s = _round_summary(round_).get(group, {})
        now = s.get("now")
        if s.get("action") == "switch" or (now and last_now and now != last_now and s.get("action") == "switch"):
            switches.append({**s, "round": i + 1})
        print(f"  B{i+1}: now={str(now)[:24]} cur={s.get('current_e2e_ms')} best={str(s.get('best'))[:24]} {s.get('best_e2e_ms')} -> {s.get('action')}/{s.get('reason')}")
        last_now = now
        log.append({"phase": "B", "round": i + 1, **s})

    proxy.stop()
    delays = proxy.delays()

    mis = []
    for sw in switches:
        target = sw.get("target") or sw.get("now")
        t_truth = truth.get(target)
        if t_truth is None:
            mis.append({**sw, "verdict": "目标不在基线里"})
        elif t_truth - best_truth > cfg.policy.margin_ms:
            mis.append({**sw, "verdict": f"误切（真值 {t_truth:.1f} vs 最优 {best_truth:.1f}）"})

    hours = max(args.jitter_rounds * cfg.interval_s, 1) / 3600
    print("\n=== 结论 ===")
    print(f"注入延迟样本 {len(delays)} 个，平均 {sum(delays)/len(delays)*1000:.0f}ms" if delays else "注入延迟样本 0 个（探测没走代理？）")
    print(f"抖动阶段 {args.jitter_rounds} 轮，切换 {len(switches)} 次，其中误切 {len(mis)} 次")
    if switches:
        print(f"折算换手 {len(switches)/hours:.2f} 次/小时（G8 门槛 ≤6）；误切率 {len(mis)/len(switches):.1%}")
    for m in mis:
        print(f"  ✗ 第 {m['round']} 轮 → {str(m.get('target'))[:34]} {m['verdict']}")

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps({
        "config": args.config, "jitter": args.jitter, "base_ms": args.base_ms,
        "baseline_rounds": args.baseline_rounds, "jitter_rounds": args.jitter_rounds,
        "truth": truth, "switches": switches, "mis_switches": mis, "log": log,
        "injected_samples": len(delays),
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n明细写到 {args.out}")
    return 0 if not mis else 1


if __name__ == "__main__":
    sys.exit(main())
