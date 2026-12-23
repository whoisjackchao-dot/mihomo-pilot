"""Contract tests against a fake mihomo controller.

Scope: the HTTP surface the pilot depends on (``/version``, ``/proxies``,
``/proxies/{name}``, ``/proxies/{name}/delay``, ``PUT /proxies/{group}``).
The end-to-end prober is substituted with a deterministic stub, so these tests
prove *controller contract + decision wiring*, not real latency behaviour.
"""

from __future__ import annotations

import json
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

import pytest

from mihomo_pilot import engine as engine_mod
from mihomo_pilot.config import parse_config


class FakeMihomo:
    def __init__(self) -> None:
        self.groups = {"Google": "自动选择", "YouTube": "手动选择", "自动选择": "A"}
        self.delays = {"A": 300.0, "B": 200.0, "C": 120.0}
        self.e2e = {"A": 700.0, "B": 250.0, "C": 180.0}
        self.puts: list[tuple[str, str]] = []
        #: None = 全部成功；N = 前 N 次 PUT 成功，之后一律 500（用于复现还原失败）
        self.fail_put_after: int | None = None
        #: None = /rules 返回 404；list = 原样作为 rules 字段返回
        self.rules: list[dict] | None = []

    def proxies(self) -> dict:
        payload = {
            "DIRECT": {"type": "Direct"},
            "REJECT": {"type": "Reject"},
            "手动选择": {"type": "Selector", "now": "A", "all": ["A", "B", "C"]},
            "自动选择": {"type": "URLTest", "now": self.groups["自动选择"], "all": ["A", "B", "C"]},
            "YouTube": {"type": "Selector", "now": self.groups["YouTube"], "all": ["A", "B", "C"]},
            "Google": {"type": "Selector", "now": self.groups["Google"], "all": ["自动选择", "A", "B", "C"]},
        }
        for node in ("A", "B", "C"):
            payload[node] = {"type": "Shadowsocks"}
        return payload


def serve(fake: FakeMihomo) -> tuple[ThreadingHTTPServer, str]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # silence test output
            return

        def _json(self, payload: dict, status: int = 200) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):  # noqa: N802 - http.server API
            parsed = urlparse(self.path)
            parts = [unquote(p) for p in parsed.path.strip("/").split("/")]
            if parts == ["version"]:
                return self._json({"version": "fake-1.0"})
            if parts == ["connections"]:
                return self._json({"connections": []})
            if parts == ["rules"]:
                if fake.rules is None:
                    return self._json({"message": "not found"}, status=404)
                return self._json({"rules": fake.rules})
            if parts == ["proxies"]:
                return self._json({"proxies": fake.proxies()})
            if len(parts) == 3 and parts[0] == "proxies" and parts[2] == "delay":
                delay = fake.delays.get(parts[1])
                if delay is None:
                    return self._json({"message": "node missing"}, status=503)
                assert parse_qs(parsed.query).get("url"), "delay 请求必须带 url 参数"
                return self._json({"delay": delay})
            if len(parts) == 2 and parts[0] == "proxies":
                name = parts[1]
                proxies = fake.proxies()
                if name not in proxies:
                    return self._json({"message": "not found"}, status=404)
                return self._json(proxies[name])
            return self._json({"message": "not found"}, status=404)

        def do_PUT(self):  # noqa: N802 - http.server API
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length) or b"{}")
            name = unquote(urlparse(self.path).path.strip("/").split("/")[-1])
            if fake.fail_put_after is not None and len(fake.puts) >= fake.fail_put_after:
                fake.puts.append((name, "<rejected>"))
                self._json({"message": "injected write failure"}, status=500)
                return
            fake.puts.append((name, body.get("name", "")))
            fake.groups[name] = body.get("name", "")
            self.send_response(204)
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"


class StubProber:
    """Deterministic stand-in for the real end-to-end prober."""

    fake: FakeMihomo

    def __init__(self, *args, **kwargs) -> None:
        pass

    def check(self, url: str) -> None:
        return None

    def sample(self, url: str, samples: int):
        node = StubProber.fake.groups.get("Google")
        value = StubProber.fake.e2e.get(node)
        return ((value,) * samples, 0) if value else ((), samples)

    def close(self) -> None:
        return None


@pytest.fixture()
def fake(monkeypatch):
    fake = FakeMihomo()
    server, url = serve(fake)
    monkeypatch.setattr(engine_mod, "Prober", StubProber)
    monkeypatch.setattr(StubProber, "fake", fake, raising=False)
    yield fake, url
    server.shutdown()


def config_for(url: str, dry_run: bool):
    return parse_config(
        {
            "controller": {"url": url, "timeout_s": 2},
            "groups": ["Google"],
            "probe": {"samples": 1, "top_n": 5, "timeout_s": 2},
            "policy": {"margin_ms": 10, "confirmations": 1, "cooldown_s": 0},
            "dry_run": dry_run,
        }
    )


def test_dry_run_pins_while_measuring_then_restores(fake):
    fake_state, url = fake
    engine = engine_mod.Engine(config_for(url, dry_run=True))
    round_ = engine.run_once(now=1000.0)

    assert round_.controller_ok
    assert fake_state.puts, "测量阶段必须临时切换组"
    assert fake_state.puts[-1] == ("Google", "自动选择"), "干跑结束后必须恢复原节点"
    assert fake_state.groups["Google"] == "自动选择"
    history = engine.snapshot()["history"]
    assert history and history[0]["result"] == "dry_run"
    assert history[0]["to"] == "C", "最优节点应为端到端最快的 C"


def test_live_mode_switches_to_best_node(fake):
    fake_state, url = fake
    engine = engine_mod.Engine(config_for(url, dry_run=False))
    engine.run_once(now=1000.0)

    assert fake_state.groups["Google"] == "C"
    assert fake_state.puts[-1] == ("Google", "C")
    history = engine.snapshot()["history"]
    assert history[0]["result"] == "applied"
    assert history[0]["from"] == "A" and history[0]["to"] == "C"


def test_only_whitelisted_group_is_written(fake):
    fake_state, url = fake
    engine = engine_mod.Engine(config_for(url, dry_run=False))
    engine.run_once(now=1000.0)

    written = {group for group, _ in fake_state.puts}
    assert written == {"Google"}, f"只允许写白名单组，实际写了 {written}"
    assert all(node not in {"DIRECT", "REJECT"} for _, node in fake_state.puts)


def test_group_entries_are_reported(fake):
    _, url = fake
    engine = engine_mod.Engine(config_for(url, dry_run=True))
    engine.run_once(now=1000.0)
    entry = engine.snapshot()["round"]["groups"]["Google"]
    assert entry["current"] == "A", "组指向组时要解析到具体节点"
    assert entry["current_e2e_ms"] == 700.0
    assert entry["best"] == "C"


def test_controller_down_is_reported_not_raised(fake):
    fake_state, _ = fake
    engine = engine_mod.Engine(config_for("http://127.0.0.1:1", dry_run=True))
    round_ = engine.run_once(now=1000.0)
    assert round_.controller_ok is False
    assert engine.snapshot()["status"] == "controller_down"
    assert fake_state.puts == []


def test_unknown_managed_group_is_skipped(fake):
    fake_state, url = fake
    cfg = config_for(url, dry_run=True)
    cfg = replace(cfg, groups=("Google", "不存在组"))
    engine = engine_mod.Engine(cfg)
    round_ = engine.run_once(now=1000.0)
    assert "error" in round_.groups["不存在组"]
    assert round_.groups["Google"]["best"] == "C"


def test_every_managed_group_current_node_is_measured(fake):
    """每个组的当前节点都必须实测，否则该组永远停在"当前未测到→不动"。"""

    fake_state, url = fake
    fake_state.groups["YouTube"] = "B"
    cfg = config_for(url, dry_run=True)
    cfg = replace(
        cfg,
        groups=("Google", "YouTube"),
        probe=replace(cfg.probe, top_n=1),  # 只让初筛留 1 个，B 不可能靠初筛进来
    )
    engine = engine_mod.Engine(cfg)
    round_ = engine.run_once(now=1000.0)

    assert "B" in round_.groups["_measurements"], "YouTube 的当前节点必须被加入探测队列"
    assert round_.groups["YouTube"]["current_e2e_ms"] == 250.0
    assert round_.groups["YouTube"]["decision"]["reason"] != "current_unmeasured"

def test_restore_failure_is_retried_and_recorded(fake):
    """G9：还原写失败要重试，最终失败必须显式暴露，且不能误记一次切换。"""
    fake_state, url = fake
    fake_state.fail_put_after = 1  # 第一次钉住成功，之后所有 PUT 被 500 拒绝
    engine = engine_mod.Engine(config_for(url, dry_run=False))

    round_ = engine.run_once(now=1000.0)

    assert round_.controller_ok is True
    assert len(round_.restore_errors) == 1
    assert "Google" in round_.restore_errors[0]
    # 还原一共重试 3 次：首次 + 两次重试
    rejected = [p for p in fake_state.puts if p[1] == "<rejected>"]
    assert len(rejected) >= 3
    # 写失败不能被记成一次成功切换
    assert engine.snapshot()["history"] == []
    assert round_.to_dict()["restore_errors"] == round_.restore_errors


def test_rule_discovery_manages_group_when_named_group_is_empty(fake):
    """groups: [] + group_discovery: rule → 组名从 /rules 推出来，无需写死。"""

    fake_state, url = fake
    fake_state.rules = [{"type": "Match", "payload": "", "proxy": "Google"}]
    cfg = parse_config(
        {
            "controller": {"url": url, "timeout_s": 2},
            "groups": [],
            "group_discovery": "rule",
            "probe": {"samples": 1, "top_n": 5, "timeout_s": 2},
            "policy": {"margin_ms": 10, "confirmations": 1, "cooldown_s": 0},
            "dry_run": False,
        }
    )
    engine = engine_mod.Engine(cfg)
    round_ = engine.run_once(now=1000.0)

    assert round_.controller_ok
    assert round_.groups["Google"]["best"] == "C"
    assert fake_state.groups["Google"] == "C"
    assert {group for group, _ in fake_state.puts} == {"Google"}
    assert engine.snapshot()["groups"] == ["Google"]
    assert engine.snapshot()["group_discovery"] == "rule"


def test_rule_discovery_failure_falls_back_to_explicit_groups(fake):
    fake_state, url = fake
    fake_state.rules = None  # /rules → 404
    engine = engine_mod.Engine(replace(config_for(url, dry_run=True), group_discovery="rule"))
    round_ = engine.run_once(now=1000.0)

    assert round_.controller_ok
    assert round_.groups["Google"]["best"] == "C"
