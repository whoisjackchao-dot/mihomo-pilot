"""Prometheus text exposition.

Kept separate from the web layer so the formatting can be unit-tested without
starting a server.
"""

from __future__ import annotations

from typing import Any, Iterable


def escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _fmt(value: float | int | None) -> str:
    if value is None:
        return "NaN"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, int):
        return str(value)
    return f"{value:.1f}"


def _line(name: str, value: float | int | None, labels: dict[str, str] | None = None) -> str:
    if labels:
        rendered = ",".join(f'{k}="{escape_label(str(v))}"' for k, v in labels.items())
        return f"{name}{{{rendered}}} {_fmt(value)}"
    return f"{name} {_fmt(value)}"


def render(snapshot: dict[str, Any]) -> str:
    """Render the engine snapshot as Prometheus exposition format (v0.0.4)."""

    out: list[str] = []

    def family(name: str, help_text: str, kind: str, samples: Iterable[str]) -> None:
        rows = list(samples)
        if not rows:
            return
        out.append(f"# HELP {name} {help_text}")
        out.append(f"# TYPE {name} {kind}")
        out.extend(rows)

    up = 1 if snapshot.get("status") == "ok" else 0
    family("mihomo_pilot_controller_up", "1 when the last evaluation round completed", "gauge", [_line("mihomo_pilot_controller_up", up)])
    family("mihomo_pilot_dry_run", "1 when switches are logged but not applied", "gauge", [_line("mihomo_pilot_dry_run", bool(snapshot.get("dry_run")))])
    family("mihomo_pilot_uptime_seconds", "Process uptime", "counter", [_line("mihomo_pilot_uptime_seconds", float(snapshot.get("uptime_s") or 0))])

    round_ = snapshot.get("round") or {}
    if round_.get("finished_at"):
        duration = (round_["finished_at"] or 0) - (round_.get("started_at") or 0)
        family("mihomo_pilot_round_timestamp_seconds", "Start time of the last round", "gauge", [_line("mihomo_pilot_round_timestamp_seconds", float(round_.get("started_at") or 0))])
        family("mihomo_pilot_round_duration_seconds", "Duration of the last round", "gauge", [_line("mihomo_pilot_round_duration_seconds", float(duration))])

    groups = {k: v for k, v in (round_.get("groups") or {}).items() if not k.startswith("_")}
    family(
        "mihomo_pilot_group_current_e2e_ms",
        "End-to-end median TTFB of the node a managed group currently uses",
        "gauge",
        [
            _line("mihomo_pilot_group_current_e2e_ms", v.get("current_e2e_ms"), {"group": g})
            for g, v in groups.items()
        ],
    )
    family(
        "mihomo_pilot_group_best_e2e_ms",
        "Best end-to-end median TTFB measured this round",
        "gauge",
        [_line("mihomo_pilot_group_best_e2e_ms", v.get("best_e2e_ms"), {"group": g}) for g, v in groups.items()],
    )

    measurements = (round_.get("groups") or {}).get("_measurements") or {}
    family(
        "mihomo_pilot_node_e2e_ms",
        "End-to-end median TTFB per measured node",
        "gauge",
        [_line("mihomo_pilot_node_e2e_ms", m.get("e2e_ms"), {"node": n}) for n, m in measurements.items()],
    )
    family(
        "mihomo_pilot_node_api_delay_ms",
        "Controller-reported handshake delay per measured node",
        "gauge",
        [_line("mihomo_pilot_node_api_delay_ms", m.get("api_delay_ms"), {"node": n}) for n, m in measurements.items()],
    )
    family(
        "mihomo_pilot_node_probe_failures",
        "Failed end-to-end samples for the node in the last round",
        "gauge",
        [_line("mihomo_pilot_node_probe_failures", m.get("failures"), {"node": n}) for n, m in measurements.items()],
    )

    counts = snapshot.get("switch_counts") or {}
    family(
        "mihomo_pilot_switches_total",
        "Switch attempts since process start, by group and result",
        "counter",
        [
            _line("mihomo_pilot_switches_total", count, {"group": key.split("|", 1)[0], "result": key.split("|", 1)[1]})
            for key, count in sorted(counts.items())
        ],
    )
    return "\n".join(out) + "\n"
