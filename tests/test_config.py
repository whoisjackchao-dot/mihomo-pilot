from __future__ import annotations

import pytest

from mihomo_pilot.config import ConfigError, parse_config


def test_defaults_are_safe():
    cfg = parse_config({})
    assert cfg.dry_run is True, "默认必须是 dry-run：首次部署不应直接写线上组"
    assert cfg.groups == ("Google", "YouTube", "全球代理")
    assert cfg.probe.samples == 3
    assert cfg.server.port == 8787


def test_unknown_top_level_key_is_rejected():
    with pytest.raises(ConfigError, match="未知顶层键"):
        parse_config({"intervl_s": 60})


def test_unknown_section_key_is_rejected():
    with pytest.raises(ConfigError, match="未知键"):
        parse_config({"policy": {"margins_ms": 40}})


def test_empty_groups_is_rejected():
    with pytest.raises(ConfigError, match="groups"):
        parse_config({"groups": []})


def test_group_discovery_defaults_off():
    assert parse_config({}).group_discovery == "off"


def test_rule_group_discovery_allows_empty_groups():
    cfg = parse_config({"groups": [], "group_discovery": "rule"})
    assert cfg.groups == ()
    assert cfg.group_discovery == "rule"


def test_rule_group_discovery_requires_known_mode():
    with pytest.raises(ConfigError, match="group_discovery"):
        parse_config({"group_discovery": "magic"})


def test_negative_margin_is_rejected():
    with pytest.raises(ConfigError, match="大于 0"):
        parse_config({"policy": {"margin_ms": 0}})


def test_string_group_becomes_tuple():
    cfg = parse_config({"groups": "Google"})
    assert cfg.groups == ("Google",)


def test_env_dry_run_can_be_disabled(monkeypatch):
    monkeypatch.setenv("MIHOMO_PILOT_DRY_RUN", "false")
    assert parse_config({"dry_run": True}).dry_run is False


def test_bad_port_is_rejected():
    with pytest.raises(ConfigError, match="port"):
        parse_config({"server": {"port": 70000}})


def test_missing_file_raises(tmp_path):
    from mihomo_pilot.config import load_config

    with pytest.raises(ConfigError, match="不存在"):
        load_config(tmp_path / "nope.yaml")


def test_yaml_off_for_group_discovery_is_accepted():
    # YAML 1.1 把未加引号的 off 解析成布尔 False（config.example.yaml 曾因此启动失败）
    cfg = parse_config({"group_discovery": False})
    assert cfg.group_discovery == "off"
