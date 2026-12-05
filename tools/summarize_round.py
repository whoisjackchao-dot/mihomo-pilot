"""Print a compact summary of a saved ``--once`` round JSON."""

import json
import sys

path = sys.argv[1]
with open(path, encoding="utf-8") as fh:
    data = json.load(fh)

groups = data["groups"]
print(f"controller_ok={data['controller_ok']} error={data['error']!r}")
print(f"duration={data['finished_at'] - data['started_at']:.1f}s candidates={groups.get('_candidates_total')}")
measured = groups.get("_measurements", {})
print(f"measured={len(measured)}")
for name, item in measured.items():
    print(f"  e2e={str(item['e2e_ms']):>7} ms  api={str(item['api_delay_ms']):>5}  fail={item['failures']}  {name}")
for group, entry in groups.items():
    if group.startswith("_"):
        continue
    print(f"[{group}] current={entry.get('current')} ({entry.get('current_e2e_ms')} ms)")
    print(f"  best={entry.get('best')} ({entry.get('best_e2e_ms')} ms)")
    print(f"  decision={entry.get('decision')}")
    if entry.get("switch"):
        print(f"  switch={entry['switch']}")
