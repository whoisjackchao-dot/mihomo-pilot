"""Collect /api/status snapshots for G2/G4 evaluation.

Usage: python tools/collect_cycles.py --minutes 14 --out D:\DSH\tmp\cycles
"""

import argparse
import json
import pathlib
import time
import urllib.request

URL = "http://127.0.0.1:8787/api/status"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=float, default=14)
    ap.add_argument("--every", type=float, default=20)
    ap.add_argument("--url", default=URL)
    ap.add_argument("--out", default="cycles")
    args = ap.parse_args()

    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    deadline = time.time() + args.minutes * 60
    seen_rounds: set[float] = set()
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(args.url, timeout=5) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001 - collection keeps going
            print(f"fetch failed: {type(exc).__name__}: {exc}", flush=True)
            time.sleep(args.every)
            continue
        round_ = payload.get("round") or {}
        started = round_.get("started_at") or 0
        stamp = time.strftime("%H%M%S")
        (out / f"status-{stamp}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        if started and started not in seen_rounds:
            seen_rounds.add(started)
            finished = round_.get("finished_at") or 0
            print(
                f"{stamp} round#{len(seen_rounds)} dur={finished - started:.1f}s "
                f"ok={round_.get('controller_ok')}",
                flush=True,
            )
        time.sleep(args.every)
    print(f"collected {len(seen_rounds)} rounds into {out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
