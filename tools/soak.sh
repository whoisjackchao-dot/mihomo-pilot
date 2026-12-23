#!/bin/sh
# B06 soak：每 10 分钟记一行容器内存、健康状态与 pilot 的 /api/status 状态，供 24h 长稳性判读。
# healthz 只说明进程活着；status 才说明最近一轮是否正常（controller_error 等会在此显形）。
# 安装：crontab（/etc/crontabs/root）加一行 */10 * * * * /root/mihomo-pilot/tools/soak.sh
LOG=/root/mihomo-pilot/soak.log
TS=$(date '+%Y-%m-%d %H:%M:%S')
STAT=$(docker stats --no-stream --format '{{.MemUsage}} {{.CPUPerc}}' mihomo-pilot 2>/dev/null)
HC=$(curl -s -m 5 -o /dev/null -w '%{http_code}' http://127.0.0.1:8787/healthz 2>/dev/null)
STATE=$(curl -s -m 5 http://127.0.0.1:8787/api/status 2>/dev/null \
    | grep -o '"status":"[^"]*"' | head -n 1 | cut -d'"' -f4)
[ -z "$STATE" ] && STATE="unknown"
[ -z "$STAT" ] && STAT="container-missing"
echo "$TS | $STAT | healthz=$HC | status=$STATE" >> "$LOG"
# 超过 2000 行时滚动，避免日志无限增长
LINES=$(wc -l < "$LOG" 2>/dev/null || echo 0)
if [ "$LINES" -gt 2000 ]; then
    tail -n 1000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"
fi
