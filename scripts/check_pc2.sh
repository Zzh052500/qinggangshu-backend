#!/usr/bin/env bash
# PC2 巡检脚本（每 30 分钟跑一次；从开发机通过 ssh 检查）
# 用法：scripts/check_pc2.sh [user@host]
#   或设环境变量 PC2_HOST=nvidia@192.168.x.x
# crontab -e（开发机上）：
#   */30 * * * * /home/aitech/qinggangshu-backend/scripts/check_pc2.sh >> /home/aitech/qinggangshu-backend/backups/check_pc2.log 2>&1
# 检查项：
#   1) 容器 qinggangshu-backend 在跑
#   2) GET /health 返回 ok:true 且 rss_mb < 1024
#   3) 近 24 小时 webhook_status='failed' 的工单数（>0 提示）
set -uo pipefail

HOST="${1:-${PC2_HOST:-}}"
if [ -z "$HOST" ]; then
  echo "用法: $0 user@pc2-host   (或设置 PC2_HOST)" >&2
  exit 2
fi

TS="$(date '+%F %T')"
SSH="ssh -o BatchMode=yes -o ConnectTimeout=8"

echo "[$TS] 检查 $HOST"

if ! STATE="$($SSH "$HOST" "podman ps --filter name=^qinggangshu-backend$ --format '{{.State}}' 2>/dev/null" 2>/dev/null)"; then
  echo "[$TS] FAIL: ssh 连不上 $HOST"
  exit 1
fi
if [ "$STATE" != "running" ]; then
  echo "[$TS] FAIL: 容器状态=${STATE:-未找到}"
  exit 1
fi
echo "[$TS] 容器: running"

HEALTH="$($SSH "$HOST" "curl -s -m 5 http://127.0.0.1:8000/health" 2>/dev/null)"
if ! echo "$HEALTH" | python3 -c '
import json, sys
try:
    d = json.load(sys.stdin)
except Exception:
    sys.exit(1)
ok = d.get("ok") is True
rss = d.get("rss_mb")
sys.exit(0 if ok and isinstance(rss, (int, float)) and rss < 1024 else 1)
'; then
  echo "[$TS] FAIL: /health 异常: $HEALTH"
  exit 1
fi
echo "[$TS] /health: $HEALTH"

FAILED_SQL="SELECT COUNT(*) FROM tickets WHERE webhook_status='failed' AND created_at >= datetime('now','-1 day');"
FAILED="$($SSH "$HOST" "sqlite3 /home/aitech/qinggangshu-backend/data/qinggangshu.db \"$FAILED_SQL\"" 2>/dev/null || echo "?")"
if [ "$FAILED" = "?" ]; then
  echo "[$TS] WARN: 查失败工单数出错（sqlite3 或路径）"
elif [ "$FAILED" != "0" ]; then
  echo "[$TS] WARN: 近 24h 飞书 webhook 失败工单数=$FAILED"
else
  echo "[$TS] 近 24h webhook failed=0"
fi
echo "[$TS] PASS"
