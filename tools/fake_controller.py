#!/usr/bin/env python3
"""故障注入代理：把请求转发给真实的 mihomo 控制器，但可以按需让 PUT 失败。

用途：在真机上验证 `G9`（写失败不误记、不误切、能自愈）而不用去改路由器。
只转发 mihomo 的读端点 + PUT 切组；其它路径一律 404，避免变成通用代理。

运行：
    python tools/fake_controller.py --listen 127.0.0.1:9180 \
        --target http://192.168.31.138:9090 --secret <CONTROLLER_SECRET>

故障开关（把 mode 设成下面之一，默认 forward 表示全部转发）：
    GET /_fault?mode=forward    正常转发
    GET /_fault?mode=put500     PUT 一律 500（模拟 mihomo 拒绝写入）
    GET /_fault?mode=put403     PUT 一律 403（模拟鉴权失败）
    GET /_fault?mode=putslow    PUT 前睡 5 秒（模拟写入卡死）
    GET /_fault?mode=putfail3   前 3 次 PUT 正常转发，之后一律 500（模拟"钉住成功、还原失败"）
    GET /_stats                 返回转发/注入计数，便于断言
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STATE = {"mode": "forward"}
STATS = {"get_ok": 0, "get_err": 0, "put_forwarded": 0, "put_injected": 0}
LOCK = threading.Lock()
ARGS: argparse.Namespace


def _upstream(method: str, path: str, body: bytes | None) -> tuple[int, bytes, str]:
    url = ARGS.target.rstrip("/") + path
    req = urllib.request.Request(url, data=body, method=method)
    req.add_header("Authorization", f"Bearer {ARGS.secret}")
    if body is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=ARGS.timeout) as resp:
            return resp.status, resp.read(), resp.headers.get("Content-Type", "application/json")
    except urllib.error.HTTPError as exc:  # 上游 4xx/5xx 原样回传
        return exc.code, exc.read(), exc.headers.get("Content-Type", "application/json")
    except Exception as exc:  # noqa: BLE001 - 连接类错误统一报 502
        return 502, json.dumps({"message": f"upstream error: {exc}"}).encode(), "application/json"


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args) -> None:  # 安静一点，只留错误
        if args and str(args[1]).startswith(("4", "5")):
            sys.stderr.write("inject %s\n" % (fmt % args))

    def _send(self, status: int, payload: bytes, ctype: str = "application/json") -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _control(self, path: str) -> bool:
        if path.startswith("/_fault"):
            mode = "forward"
            if "mode=" in path:
                mode = path.split("mode=", 1)[1].split("&")[0]
            STATE["mode"] = mode
            with LOCK:  # 每次切换模式都把计数清零，"前 N 次"才有意义
                for key in STATS:
                    STATS[key] = 0
            self._send(200, json.dumps({"mode": mode}).encode())
            return True
        if path.startswith("/_stats"):
            with LOCK:
                self._send(200, json.dumps(STATS).encode())
            return True
        return False

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler 约定
        if self._control(self.path):
            return
        status, payload, ctype = _upstream("GET", self.path, None)
        with LOCK:
            STATS["get_ok" if status < 400 else "get_err"] += 1
        self._send(status, payload, ctype)

    def do_PUT(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        mode = STATE["mode"]
        if mode == "put500":
            with LOCK:
                STATS["put_injected"] += 1
            self._send(500, json.dumps({"message": "injected 500"}).encode())
            return
        if mode == "put403":
            with LOCK:
                STATS["put_injected"] += 1
            self._send(403, json.dumps({"message": "injected 403"}).encode())
            return
        if mode == "putslow":
            with LOCK:
                STATS["put_injected"] += 1
            time.sleep(5)
            self._send(504, json.dumps({"message": "injected timeout"}).encode())
            return
        if mode.startswith("putfail"):
            limit = int(mode[len("putfail") :] or "0")
            with LOCK:
                forwarded = STATS["put_forwarded"]
            if forwarded >= limit:
                with LOCK:
                    STATS["put_injected"] += 1
                self._send(500, json.dumps({"message": "injected 500 after N"}).encode())
                return
        status, payload, ctype = _upstream("PUT", self.path, body)
        with LOCK:
            STATS["put_forwarded"] += 1
        self._send(status, payload, ctype)


def main() -> int:
    global ARGS
    ap = argparse.ArgumentParser()
    ap.add_argument("--listen", default="127.0.0.1:9180")
    ap.add_argument("--target", required=True, help="真实控制器，如 http://192.168.31.138:9090")
    ap.add_argument("--secret", default="")
    ap.add_argument("--timeout", type=float, default=15.0)
    ARGS = ap.parse_args()
    host, port = ARGS.listen.rsplit(":", 1)
    srv = ThreadingHTTPServer((host, int(port)), Handler)
    print(f"fault-injecting controller on http://{ARGS.listen} -> {ARGS.target}", flush=True)
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
