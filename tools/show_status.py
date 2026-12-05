import json
import sys

path = sys.argv[1] if len(sys.argv) > 1 else r"D:\DSH\tmp\status2.json"
with open(path, encoding="utf-8") as fh:
    d = json.load(fh)

print("state", d["status"], "dry", d["dry_run"], "uptime", round(d["uptime_s"]))
r = d.get("round") or {}
print("round_ok", r.get("controller_ok"), "dur", round((r.get("finished_at") or 0) - (r.get("started_at") or 0), 1))
measurements = (r.get("groups") or {}).get("_measurements") or {}
print("measured", len(measurements))
for group, value in (r.get("groups") or {}).items():
    if group.startswith("_"):
        continue
    print(f"[{group}] now={value['now']} current={value['current']} cur_ms={value['current_e2e_ms']} best={value['best']} best_ms={value['best_e2e_ms']}")
    print("   decision:", json.dumps(value["decision"], ensure_ascii=False))
    if value.get("switch"):
        print("   switch:", json.dumps(value["switch"], ensure_ascii=False))
print("history:", json.dumps(d.get("history", [])[:3], ensure_ascii=False))
print("policy:", json.dumps(d.get("policy", {}), ensure_ascii=False))
