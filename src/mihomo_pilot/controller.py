"""Thin synchronous client for the mihomo external-controller REST API.

Only the endpoints the pilot needs are implemented. Every write goes through
:meth:`Controller.switch`, which refuses groups outside the configured
whitelist and refuses built-in targets.
"""

from __future__ import annotations

from typing import Any

import httpx

BUILTIN_TARGETS = frozenset({"DIRECT", "REJECT", "REJECT-DROP", "PASS", "COMPATIBLE"})


class ControllerError(RuntimeError):
    """Controller replied with an error or an unusable payload."""


class ControllerUnreachable(ControllerError):
    """Transport-level failure: connection refused, timeout, DNS."""


class GroupNotManaged(PermissionError):
    """A write was attempted for a group outside the whitelist."""


class Controller:
    def __init__(self, url: str, secret: str = "", timeout_s: float = 5.0) -> None:
        headers = {"Authorization": f"Bearer {secret}"} if secret else {}
        self._client = httpx.Client(
            base_url=url.rstrip("/"),
            headers=headers,
            timeout=timeout_s,
            trust_env=False,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "Controller":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- reads ----------------------------------------------------------
    def version(self) -> dict[str, Any]:
        return self._get("/version")

    def proxies(self) -> dict[str, dict]:
        data = self._get("/proxies")
        proxies = data.get("proxies")
        if not isinstance(proxies, dict):
            raise ControllerError("/proxies 返回缺少 proxies 字段")
        return proxies

    def group(self, name: str) -> dict[str, Any]:
        data = self._get("/proxies/" + name)
        if not isinstance(data, dict):
            raise ControllerError(f"组 {name!r} 返回不是对象")
        return data

    def connections(self) -> dict[str, Any]:
        return self._get("/connections")

    def rules(self) -> list[dict[str, Any]]:
        """The live rule table (read-only; used by rule-based group discovery)."""

        data = self._get("/rules")
        rules = data.get("rules")
        if not isinstance(rules, list):
            raise ControllerError("/rules 返回缺少 rules 字段")
        return rules

    def delay(self, node: str, url: str, timeout_ms: int = 5000) -> float | None:
        """Server-side handshake latency in ms; ``None`` when the node failed."""

        try:
            data = self._get(
                f"/proxies/{node}/delay",
                params={"url": url, "timeout": timeout_ms},
            )
        except ControllerError:
            return None
        value = data.get("delay")
        return float(value) if isinstance(value, (int, float)) else None

    # -- writes ---------------------------------------------------------
    def switch(self, group: str, node: str, allowed_groups: tuple[str, ...]) -> None:
        if group not in allowed_groups:
            raise GroupNotManaged(f"{group!r} 不在托管白名单 {allowed_groups} 内，拒绝写入")
        if node in BUILTIN_TARGETS:
            raise GroupNotManaged(f"拒绝把组切换到内置目标 {node!r}")
        self._request("PUT", "/proxies/" + group, json={"name": node})

    # -- transport ------------------------------------------------------
    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        response = self._request("GET", path, params=params)
        try:
            data = response.json()
        except ValueError as exc:
            raise ControllerError(f"{path} 返回不是 JSON") from exc
        if not isinstance(data, dict):
            raise ControllerError(f"{path} 返回不是对象")
        return data

    def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        try:
            response = self._client.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise ControllerUnreachable(f"{method} {path} 失败: {exc}") from exc
        if response.status_code >= 400:
            raise ControllerError(
                f"{method} {path} 返回 {response.status_code}: {response.text[:200]}"
            )
        return response
