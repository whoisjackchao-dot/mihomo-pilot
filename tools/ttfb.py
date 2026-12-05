"""Measure TLS+first-byte latency from this machine to a URL (no proxy env)."""

import ssl
import sys
import time
import urllib.request

url = sys.argv[1] if len(sys.argv) > 1 else "https://www.google.com/generate_204"
n = int(sys.argv[2]) if len(sys.argv) > 2 else 3

ctx = ssl.create_default_context()
samples = []
for i in range(n):
    req = urllib.request.Request(url, headers={"User-Agent": "ttfb-probe/1.0", "Connection": "close"})
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as response:
            status = response.status
            ttfb = (time.perf_counter() - started) * 1000
            response.read(1)
        samples.append(ttfb)
        print(f"  #{i + 1} {ttfb:7.1f} ms  HTTP {status}")
    except Exception as exc:  # noqa: BLE001 - probe, not production code
        print(f"  #{i + 1} FAILED {type(exc).__name__}: {str(exc)[:120]}")

if samples:
    ordered = sorted(samples)
    median = ordered[len(ordered) // 2]
    print(f"median={median:.1f} ms  min={ordered[0]:.1f}  max={ordered[-1]:.1f}  n={len(samples)}/{n}")
else:
    print("no successful sample")
    sys.exit(1)
