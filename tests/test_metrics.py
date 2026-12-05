from __future__ import annotations

from mihomo_pilot.metrics import escape_label, render

SNAPSHOT = {
    "status": "ok",
    "dry_run": True,
    "uptime_s": 12.7,
    "round": {
        "started_at": 100.0,
        "finished_at": 104.0,
        "groups": {
            "Google": {"current_e2e_ms": 181.0, "best_e2e_ms": 181.0},
            "_measurements": {
                '🇭🇰 HK "short"': {"e2e_ms": 181.0, "api_delay_ms": 45.0, "failures": 0},
                "bad": {"e2e_ms": None, "api_delay_ms": None, "failures": 3},
            },
        },
    },
    "switch_counts": {"Google|applied": 2, "YouTube|dry_run": 1},
}


def test_escape_label():
    assert escape_label('a"b\\c') == 'a\\"b\\\\c'


def test_render_has_expected_series():
    text = render(SNAPSHOT)
    assert "mihomo_pilot_controller_up 1" in text
    assert 'mihomo_pilot_group_current_e2e_ms{group="Google"} 181.0' in text
    assert 'mihomo_pilot_node_e2e_ms{node="bad"} NaN' in text, "未测到必须是 NaN，不是 0"
    assert 'mihomo_pilot_switches_total{group="Google",result="applied"} 2' in text
    assert "mihomo_pilot_round_duration_seconds 4.0" in text


def test_undisclosed_round_does_not_emit_round_metrics():
    text = render({"status": "starting", "dry_run": True, "round": None, "uptime_s": 0.0})
    assert "mihomo_pilot_round_timestamp_seconds" not in text
    assert "mihomo_pilot_controller_up 0" in text


def test_every_line_is_parseable():
    for line in render(SNAPSHOT).splitlines():
        if line.startswith("#") or not line.strip():
            continue
        name, _, value = line.rpartition(" ")
        assert name and value, line
        float(value.replace("NaN", "nan")) if value != "NaN" else None
