from __future__ import annotations

from fastapi.testclient import TestClient

from mihomo_pilot.web import create_app


class StubEngine:
    def snapshot(self) -> dict:
        return {
            "status": "ok",
            "dry_run": True,
            "error": "",
            "uptime_s": 1.0,
            "controller_version": "fake",
            "next_run_at": None,
            "interval_s": 60,
            "groups": ["Google"],
            "probe_url": "http://x/",
            "thresholds": {"margin_ms": 40, "confirmations": 2, "cooldown_s": 300},
            "round": {"started_at": 1.0, "finished_at": 2.0, "controller_ok": True, "error": "", "groups": {}},
            "history": [],
            "switch_counts": {},
            "policy": {},
        }


def client() -> TestClient:
    return TestClient(create_app(StubEngine()))


def test_healthz():
    response = client().get("/healthz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_status_is_json():
    response = client().get("/api/status")
    assert response.status_code == 200
    assert response.json()["dry_run"] is True


def test_metrics_content_type():
    response = client().get("/metrics")
    assert response.status_code == 200
    assert "text/plain" in response.headers["content-type"]
    assert "mihomo_pilot_controller_up 1" in response.text


def test_panel_has_no_write_controls():
    html = client().get("/").text
    assert "mihomo-pilot" in html
    for forbidden in ("method=\"post\"", "fetch(\"./api/switch", "fetch('/api/switch"):
        assert forbidden not in html, f"面板不得存在写入口: {forbidden}"


def test_openapi_is_disabled():
    assert client().get("/openapi.json").status_code == 404
