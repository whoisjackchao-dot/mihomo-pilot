"""Compare client latency: direct (tproxy via gateway) vs explicit proxy 7893."""

import ssl
import sys
import time
import urllib.request

URL = "https://www.google.com/generate_204"
PROXY = "http://Clash:<PROXY_PASSWORD>@192.168.31.138:7893"
ctx = ssl.create_default_context()


def measure(opener: urllib.request.OpenerDirector, label: str, n: int = 3) -> None:
    samples = []
    for _ in range(n):
        req = urllib.request.Request(URL, headers={"User-Agent": "ttfb-probe/1.0", "Connection": "close"})
        started = time.perf_counter()
        try:
            with opener.open(req, timeout=15) as response:
                status = response.status
                response.read(1)
            samples.append((time.perf_counter() - started) * 1000)
            print(f"  {label} #{len(samples)} {samples[-1]:7.1f} ms  HTTP {status}")
        except Exception as exc:  # noqa: BLE001 - probe
            print(f"  {label} FAILED {type(exc).__name__}: {str(exc)[:100]}")
    if samples:
        print(f"  {label} median={sorted(samples)[len(samples) // 2]:.1f} ms")


proxy_handler = urllib.request.ProxyHandler({"https": PROXY, "http": PROXY})
direct = urllib.request.build_opener(urllib.request.HTTPSHandler(context=ctx))
via_proxy = urllib.request.build_opener(proxy_handler, urllib.request.HTTPSHandler(context=ctx))

which = sys.argv[1] if len(sys.argv) > 1 else "both"
if which in {"both", "direct"}:
    print("direct / tproxy (gateway .138):")
    measure(direct, "direct")
if which in {"both", "proxy"}:
    print("explicit proxy 7893 (current Google group node):")
    measure(via_proxy, "proxy")
