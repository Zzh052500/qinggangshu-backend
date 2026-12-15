#!/usr/bin/env bash
# 青杠树服务中台 SQLite 备份脚本
# 用法：scripts/backup.sh
# 定时（每天 23:00，crontab -e）：
#   0 23 * * * /home/aitech/qinggangshu-backend/scripts/backup.sh >> /home/aitech/qinggangshu-backend/backups/backup.log 2>&1
# 说明：
#   - 用 sqlite3 的 .backup（在线热备份，兼容 WAL，不会拷到半截事务）
#   - 若项目下有 maps/ 目录，一并拷到 backups/maps-<时间戳>/
#   - 备份后校验 PRAGMA integrity_check 和各表 count 与源库一致
#   - 环境变量：DB_PATH（默认 ./data/qinggangshu.db）、KEEP（保留份数，默认 14，0=不清理）
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DB_PATH="${DB_PATH:-$ROOT/data/qinggangshu.db}"
BACKUP_DIR="${BACKUP_DIR:-$ROOT/backups}"
KEEP="${KEEP:-14}"
TS="$(date +%Y%m%d-%H%M%S)"
DEST="$BACKUP_DIR/qinggangshu-$TS.db"

mkdir -p "$BACKUP_DIR"

if [ ! -f "$DB_PATH" ]; then
  echo "[$TS] ERROR: 源库不存在: $DB_PATH" >&2
  exit 1
fi

echo "[$TS] 备份 $DB_PATH -> $DEST"
sqlite3 "$DB_PATH" ".backup '$DEST'"

# 完整性校验
CHECK="$(sqlite3 "$DEST" 'PRAGMA integrity_check;')"
if [ "$CHECK" != "ok" ]; then
  echo "[$TS] ERROR: integrity_check 失败: $CHECK" >&2
  exit 1
fi

# 各表行数一致（对源库和备份库逐表 count）
TABLES="$(sqlite3 "$DB_PATH" "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name;")"
SUMMARY=""
for t in $TABLES; do
  src_n="$(sqlite3 "$DB_PATH" "SELECT COUNT(*) FROM \"$t\";")"
  dst_n="$(sqlite3 "$DEST" "SELECT COUNT(*) FROM \"$t\";")"
  if [ "$src_n" != "$dst_n" ]; then
    echo "[$TS] ERROR: 表 $t 行数不一致: 源=$src_n 备份=$dst_n" >&2
    exit 1
  fi
  SUMMARY="$SUMMARY $t=$dst_n"
done

# 拷贝 maps 目录（若存在）
if [ -d "$ROOT/maps" ]; then
  MAPS_DEST="$BACKUP_DIR/maps-$TS"
  cp -a "$ROOT/maps" "$MAPS_DEST"
  echo "[$TS] maps 已备份 -> $MAPS_DEST"
fi

# 清理旧备份（只动本脚本生成的 qinggangshu-*.db 与 maps-* 目录）
if [ "$KEEP" -gt 0 ]; then
  shopt -s nullglob
  dbs=("$BACKUP_DIR"/qinggangshu-*.db)
  if [ "${#dbs[@]}" -gt "$KEEP" ]; then
    mapfile -t old_dbs < <(ls -1t "${dbs[@]}" | tail -n +"$((KEEP + 1))")
    if [ "${#old_dbs[@]}" -gt 0 ]; then rm -f -- "${old_dbs[@]}"; fi
  fi
  maps=("$BACKUP_DIR"/maps-*)
  if [ "${#maps[@]}" -gt "$KEEP" ]; then
    mapfile -t old_maps < <(ls -1dt "${maps[@]}" | tail -n +"$((KEEP + 1))")
    if [ "${#old_maps[@]}" -gt 0 ]; then rm -rf -- "${old_maps[@]}"; fi
  fi
fi

echo "[$TS] OK: $DEST ($(du -h "$DEST" | cut -f1)) 行数:$SUMMARY"
