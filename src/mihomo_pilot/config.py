"""Configuration loading for mihomo-pilot.

Design notes
------------
* Every default lives here, so the reason for a value is readable in one place.
* Unknown keys are rejected: a typo in ``margin_ms`` must not silently fall back
  to the default and produce a policy the operator never chose.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import yaml

# 必须是 HTTPS 端点：明文 HTTP 的 204 只花 1 个 RTT，会把"TLS 握手要 5 个 RTT、
# 真实打开 google 要 800ms"的节点也判成好节点（docs/07-evidence-log.md E10/E11）。
DEFAULT_PROBE_URL = "https://www.google.com/generate_204"
DEFAULT_GROUPS = ("Google", "YouTube", "全球代理")
GROUP_DISCOVERY_MODES = ("off", "rule")


class ConfigError(ValueError):
    """Raised when the configuration file is absent, malformed or inconsistent."""


@dataclass(frozen=True)
class ControllerConfig:
    url: str = "http://127.0.0.1:9090"
    secret: str = ""
    timeout_s: float = 5.0


@dataclass(frozen=True)
class ProxyConfig:
    url: str = "http://127.0.0.1:7893"
    username: str = ""
    password: str = ""


@dataclass(frozen=True)
class CandidatesConfig:
    include: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ("DIRECT", "REJECT", "PASS", "COMPATIBLE")


@dataclass(frozen=True)
class PolicyConfig:
    margin_ms: float = 40.0
    confirmations: int = 2
    cooldown_s: float = 300.0
    max_switch_per_hour: int = 6


@dataclass(frozen=True)
class ProbeConfig:
    url: str = DEFAULT_PROBE_URL
    samples: int = 3
    timeout_s: float = 5.0
    top_n: int = 10
    per_region: int = 2
    max_concurrency: int = 6


@dataclass(frozen=True)
class ServerConfig:
    host: str = "0.0.0.0"
    port: int = 8787


@dataclass(frozen=True)
class Config:
    controller: ControllerConfig = field(default_factory=ControllerConfig)
    proxy: ProxyConfig = field(default_factory=ProxyConfig)
    groups: tuple[str, ...] = DEFAULT_GROUPS
    group_discovery: str = "off"
    candidates: CandidatesConfig = field(default_factory=CandidatesConfig)
    policy: PolicyConfig = field(default_factory=PolicyConfig)
    probe: ProbeConfig = field(default_factory=ProbeConfig)
    server: ServerConfig = field(default_factory=ServerConfig)
    interval_s: float = 60.0
    dry_run: bool = True
    log_level: str = "INFO"


def _section(raw: dict[str, Any], name: str, allowed: set[str]) -> dict[str, Any]:
    value = raw.get(name, {})
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ConfigError(f"配置段 {name!r} 必须是映射，实际是 {type(value).__name__}")
    unknown = set(value) - allowed
    if unknown:
        raise ConfigError(f"配置段 {name!r} 含未知键: {sorted(unknown)}")
    return value


def _positive(value: Any, name: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{name} 必须是数字，实际是 {value!r}") from exc
    if number <= 0:
        raise ConfigError(f"{name} 必须大于 0，实际是 {number}")
    return number


def _str_tuple(value: Any, name: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    if not isinstance(value, (list, tuple)) or not all(isinstance(v, str) for v in value):
        raise ConfigError(f"{name} 必须是字符串或字符串列表")
    return tuple(value)


def parse_config(raw: dict[str, Any]) -> Config:
    """Build a :class:`Config` from already-parsed YAML data."""

    if not isinstance(raw, dict):
        raise ConfigError("配置文件顶层必须是映射")

    known = {
        "controller", "proxy", "groups", "group_discovery", "candidates", "policy",
        "probe", "server", "interval_s", "dry_run", "log_level",
    }
    unknown = set(raw) - known
    if unknown:
        raise ConfigError(f"配置含未知顶层键: {sorted(unknown)}")

    controller_raw = _section(raw, "controller", {"url", "secret", "timeout_s"})
    proxy_raw = _section(raw, "proxy", {"url", "username", "password"})
    candidates_raw = _section(raw, "candidates", {"include", "exclude"})
    policy_raw = _section(raw, "policy", {"margin_ms", "confirmations", "cooldown_s", "max_switch_per_hour"})
    probe_raw = _section(raw, "probe", {"url", "samples", "timeout_s", "top_n", "per_region", "max_concurrency"})
    server_raw = _section(raw, "server", {"host", "port"})

    controller = ControllerConfig(
        url=str(controller_raw.get("url", ControllerConfig.url)),
        secret=str(controller_raw.get("secret", "")),
        timeout_s=_positive(controller_raw.get("timeout_s", 5.0), "controller.timeout_s"),
    )
    proxy = ProxyConfig(
        url=str(proxy_raw.get("url", ProxyConfig.url)),
        username=str(proxy_raw.get("username", "")),
        password=str(proxy_raw.get("password", "")),
    )
    candidates = CandidatesConfig(
        include=_str_tuple(candidates_raw.get("include"), "candidates.include"),
        exclude=_str_tuple(candidates_raw.get("exclude", CandidatesConfig.exclude), "candidates.exclude"),
    )
    policy = PolicyConfig(
        margin_ms=_positive(policy_raw.get("margin_ms", 40.0), "policy.margin_ms"),
        confirmations=int(policy_raw.get("confirmations", 2)),
        cooldown_s=float(policy_raw.get("cooldown_s", 300.0)),
        max_switch_per_hour=int(policy_raw.get("max_switch_per_hour", 6)),
    )
    if policy.confirmations < 1:
        raise ConfigError("policy.confirmations 必须 ≥ 1")
    if policy.max_switch_per_hour < 1:
        raise ConfigError("policy.max_switch_per_hour 必须 ≥ 1")

    probe = ProbeConfig(
        url=str(probe_raw.get("url", DEFAULT_PROBE_URL)),
        samples=int(probe_raw.get("samples", 3)),
        timeout_s=_positive(probe_raw.get("timeout_s", 5.0), "probe.timeout_s"),
        top_n=int(probe_raw.get("top_n", 10)),
        per_region=int(probe_raw.get("per_region", 2)),
        max_concurrency=int(probe_raw.get("max_concurrency", 6)),
    )
    if probe.samples < 1:
        raise ConfigError("probe.samples 必须 ≥ 1")
    if probe.top_n < 1:
        raise ConfigError("probe.top_n 必须 ≥ 1")
    if probe.per_region < 1:
        raise ConfigError("probe.per_region 必须 ≥ 1")
    if probe.max_concurrency < 1:
        raise ConfigError("probe.max_concurrency 必须 ≥ 1")

    server = ServerConfig(
        host=str(server_raw.get("host", ServerConfig.host)),
        port=int(server_raw.get("port", ServerConfig.port)),
    )
    if not 0 < server.port < 65536:
        raise ConfigError("server.port 必须在 1–65535")

    gd_raw = raw.get("group_discovery", "off")
    # YAML 1.1 把未加引号的 off 解析成布尔 False（config.example.yaml 曾因此启动失败）。
    if gd_raw is False:
        gd_raw = "off"
    group_discovery = str(gd_raw).strip().lower()
    if group_discovery not in GROUP_DISCOVERY_MODES:
        raise ConfigError(
            f"group_discovery 只能是 {GROUP_DISCOVERY_MODES} 之一，实际是 {group_discovery!r}"
        )
    groups = _str_tuple(raw.get("groups", DEFAULT_GROUPS), "groups")
    if not groups and group_discovery == "off":
        raise ConfigError("groups 不能为空：本程序只对白名单组执行切换（或设置 group_discovery: rule 自动发现）")

    config = Config(
        controller=controller,
        proxy=proxy,
        groups=groups,
        group_discovery=group_discovery,
        candidates=candidates,
        policy=policy,
        probe=probe,
        server=server,
        interval_s=_positive(raw.get("interval_s", 60.0), "interval_s"),
        dry_run=bool(raw.get("dry_run", True)),
        log_level=str(raw.get("log_level", "INFO")).upper(),
    )

    env_dry_run = os.environ.get("MIHOMO_PILOT_DRY_RUN")
    if env_dry_run is not None:
        config = replace(config, dry_run=env_dry_run.strip().lower() not in {"0", "false", "no", "off"})
    return config


def load_config(path: str | Path | None = None) -> Config:
    """Load configuration from *path* (or ``$MIHOMO_PILOT_CONFIG``), else defaults."""

    resolved = path or os.environ.get("MIHOMO_PILOT_CONFIG")
    if not resolved:
        return parse_config({})
    file = Path(resolved)
    if not file.is_file():
        raise ConfigError(f"配置文件不存在: {file}")
    try:
        raw = yaml.safe_load(file.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"配置文件不是合法 YAML: {exc}") from exc
    return parse_config(raw)
