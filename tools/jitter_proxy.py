"""抖动注入代理（G3 用）：链到真实 mixed-port，给每个 CONNECT 请求叠加随机延迟。

用途：`probe` 走这个代理时，同一个节点每次采样都会得到"真值 ± j"的噪声，
用来观察策略在噪声下的切换行为（`G3`）。

用法：
    python tools/jitter_proxy.py --upstream 192.168.31.138:7893 --jitter 0.3 --base-ms 180 --port 8899

实现要点（都是踩过的坑）：
- 只能"链式代理"：本机直连 google 不存在，CONNECT 必须先跟真实代理握手再盲转发。
- 延迟加在 CONNECT 建链之后、转发数据之前，模拟握手期抖动；不影响隧道内的后续字节。
- 用线程处理每个连接，`daemon_threads` 让进程能退出。
"""

from __future__ import annotations

import argparse
import base64
import random
import socket
import socketserver
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler


class _ProxyHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    upstream: tuple[str, int] = ("192.168.31.138", 7893)
    auth_header: str = ""
    jitter: float = 0.3
    base_ms: float = 180.0
    delays: list[float] = []
    lock = threading.Lock()

    def log_message(self, fmt: str, *args) -> None:  # noqa: D401 - 静默，避免刷屏
        return

    def _open_upstream(self, host: str, port: int) -> socket.socket:
        up = socket.create_connection(self.upstream, timeout=10)
        req = f"CONNECT {host}:{port} HTTP/1.1\r\nHost: {host}:{port}\r\n"
        if self.auth_header:
            req += f"{self.auth_header}\r\n"
        up.sendall((req + "\r\n").encode("latin-1"))
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = up.recv(4096)
            if not chunk:
                raise ConnectionError("上游代理在 CONNECT 阶段断开")
            buf += chunk
        head = buf.split(b"\r\n", 1)[0].decode("latin-1", "replace")
        if " 200" not in head:
            up.close()
            raise ConnectionError(f"上游 CONNECT 失败: {head}")
        return up

    def _inject(self) -> float:
        delay = self.base_ms * random.uniform(-self.jitter, self.jitter) / 1000.0
        delay = max(0.0, delay)
        with self.lock:
            self.delays.append(delay)
        time.sleep(delay)
        return delay

    def do_CONNECT(self) -> None:  # noqa: N802
        host, _, port_s = self.path.partition(":")
        try:
            up = self._open_upstream(host, int(port_s or 443))
        except Exception as exc:  # noqa: BLE001 - 返回给客户端即可
            self.send_error(502, f"upstream: {exc}")
            return
        self._inject()
        self.send_response(200, "Connection Established")
        self.end_headers()
        client = self.connection
        threads = [
            threading.Thread(target=self._pipe, args=(client, up), daemon=True),
            threading.Thread(target=self._pipe, args=(up, client), daemon=True),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        up.close()

    def _pipe(self, src: socket.socket, dst: socket.socket) -> None:
        try:
            while True:
                data = src.recv(65536)
                if not data:
                    break
                dst.sendall(data)
        except OSError:
            pass
        finally:
            try:
                dst.shutdown(socket.SHUT_WR)
            except OSError:
                pass


class JitterProxy:
    """可嵌入测试脚本的抖动代理（后台线程）。"""

    def __init__(self, upstream: str, jitter: float, base_ms: float, port: int, secret: str = "",
                 username: str = "", password: str = "") -> None:
        host, _, port_s = upstream.partition(":")
        auth = ""
        if username:
            token = base64.b64encode(f"{username}:{password}".encode()).decode()
            auth = f"Proxy-Authorization: Basic {token}"
        handler = type("_H", (_ProxyHandler,), {
            "upstream": (host, int(port_s or 7893)),
            "auth_header": auth,
            "jitter": jitter,
            "base_ms": base_ms,
        })
        self._server = socketserver.ThreadingTCPServer(("127.0.0.1", port), handler, bind_and_activate=False)
        self._server.allow_reuse_address = True
        self._server.server_bind()
        self._server.server_activate()
        self._server.daemon_threads = True
        self._handler = handler
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        host, port = self._server.server_address[:2]
        return f"http://{host}:{port}"

    def start(self) -> "JitterProxy":
        self._thread.start()
        return self

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()

    def delays(self) -> list[float]:
        with self._handler.lock:
            return list(self._handler.delays)

    def reset(self) -> None:
        with self._handler.lock:
            self._handler.delays.clear()


def main() -> int:
    ap = argparse.ArgumentParser(description="给探测请求叠加随机延迟的链式代理")
    ap.add_argument("--upstream", default="192.168.31.138:7893")
    ap.add_argument("--port", type=int, default=8899)
    ap.add_argument("--jitter", type=float, default=0.3)
    ap.add_argument("--base-ms", type=float, default=180.0)
    ap.add_argument("--username", default="")
    ap.add_argument("--password", default="")
    args = ap.parse_args()
    proxy = JitterProxy(args.upstream, args.jitter, args.base_ms, args.port, args.username, args.password).start()
    print(f"抖动代理监听 {proxy.url} → 上游 {args.upstream}，±{args.jitter:.0%}（基准 {args.base_ms:.0f}ms）")
    try:
        while True:
            time.sleep(5)
            ds = proxy.delays()
            if ds:
                print(f"已完成 {len(ds)} 次 CONNECT，平均注入 {sum(ds)/len(ds)*1000:.0f}ms")
                proxy.reset()
    except KeyboardInterrupt:
        proxy.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
