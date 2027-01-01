#!/usr/bin/env bash
# kaoqySMS 一键在线备份：SQLite backup API 一致性快照 + instance.json 副本
#   curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/backup.sh | bash
# 可选环境变量：
#   KAOQYSMS_DIR          安装目录（不设则自动检测：当前目录/容器/常见位置）
#   KAOQYSMS_BACKUP_KEEP  保留最近几份备份（默认 10）
#   KAOQYSMS_CONTAINER    容器名（默认 kaoqysms）
# 产物：<安装目录>/data/backups/kaoqysms-<时间戳>.db（+ 同名 .instance.json，权限 600）
set -euo pipefail

SCRIPT_NAME="backup.sh"
DIR="${KAOQYSMS_DIR:-}"
KEEP="${KAOQYSMS_BACKUP_KEEP:-10}"
CONTAINER="${KAOQYSMS_CONTAINER:-kaoqysms}"

say()  { printf '\033[1;36m%s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m%s\033[0m\n' "$*"; }
die()  { printf '\033[1;31m%s\033[0m\n' "$*" >&2; exit 1; }

case "$KEEP" in
  ''|*[!0-9]*|0) die "KAOQYSMS_BACKUP_KEEP 必须是正整数，当前值：$KEEP" ;;
esac

# ---- 安装目录自动探测（update.sh 探测逻辑的精简版：取第一个命中）----
_is_install_dir() {
  [ -f "$1/docker-compose.yml" ] && grep -q 'kaoqysms' "$1/docker-compose.yml" 2>/dev/null
}
detect_install_dir() {
  local label="" mount_src="" p d
  p="$PWD"
  while :; do
    if _is_install_dir "$p"; then DIR="$p"; say "→ 检测到安装目录：$DIR"; return 0; fi
    [ "$p" = "/" ] && break
    p="$(dirname "$p")"
  done
  if command -v docker >/dev/null 2>&1; then
    label="$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' "$CONTAINER" 2>/dev/null || true)"
    [ "$label" = "<no value>" ] && label=""
    if [ -z "$label" ]; then
      mount_src="$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Source}}{{end}}{{end}}' "$CONTAINER" 2>/dev/null || true)"
      [ -n "$mount_src" ] && label="$(dirname "$mount_src")"
    fi
    if [ -n "$label" ] && { _is_install_dir "$label" || [ -f "$label/data/kaoqysms.db" ]; }; then
      DIR="$label"; say "→ 检测到安装目录：$DIR"; return 0
    fi
  fi
  for d in "$HOME/kaoqysms" /opt/kaoqysms /srv/kaoqysms /root/kaoqysms "$HOME"/*/; do
    d="${d%/}"
    if _is_install_dir "$d"; then DIR="$d"; say "→ 检测到安装目录：$DIR"; return 0; fi
  done
  die "检测不到 kaoqySMS 安装目录。请确认已安装，或手动指定目录后重试：
  curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/${SCRIPT_NAME} | KAOQYSMS_DIR=/你的/安装目录 bash"
}

[ -n "$DIR" ] || detect_install_dir
[ -d "$DIR" ] || die "安装目录 $DIR 不存在，请检查 KAOQYSMS_DIR 或先跑 install.sh"
DB="$DIR/data/kaoqysms.db"
[ -f "$DB" ] || die "$DB 不存在，还没有数据库可备份（服务至少启动过一次才会生成）"

mkdir -p "$DIR/data/backups"
STAMP="$(date +%Y%m%d-%H%M%S)"
DEST="$DIR/data/backups/kaoqysms-${STAMP}.db"
[ -e "$DEST" ] && DEST="$DIR/data/backups/kaoqysms-${STAMP}-$$.db"

# SQLite 在线备份：backup API 保证 WAL 下也是一致快照，备份后做 integrity_check
PY_BACKUP='
import sqlite3, sys
src, dst = sys.argv[1], sys.argv[2]
try:
    s = sqlite3.connect(src, timeout=30)
    d = sqlite3.connect(dst)
    try:
        s.backup(d)
    finally:
        d.close(); s.close()
    c = sqlite3.connect(dst)
    try:
        result = c.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        c.close()
except sqlite3.Error as exc:
    print(f"在线备份失败：{exc}", file=sys.stderr)
    sys.exit(1)
print(result)
sys.exit(0 if result == "ok" else 1)
'

container_running() {
  command -v docker >/dev/null 2>&1 \
    && [ "$(docker inspect -f '{{.State.Running}}' "$CONTAINER" 2>/dev/null || true)" = "true" ]
}

DONE=0
if container_running; then
  say "→ 容器运行中，经 docker exec 在线备份"
  if docker exec "$CONTAINER" python -c "$PY_BACKUP" /data/kaoqysms.db "/data/backups/$(basename "$DEST")" \
     && [ -f "$DEST" ]; then
    DONE=1
  else
    warn "docker exec 在线备份失败，回退宿主 python3 备份"
    rm -f "$DEST"
  fi
fi
if [ "$DONE" != "1" ]; then
  command -v python3 >/dev/null 2>&1 \
    || die "容器未运行且宿主没有 python3，无法做一致性备份；请先启动容器或安装 python3"
  say "→ 宿主 python3 在线备份"
  if ! python3 -c "$PY_BACKUP" "$DB" "$DEST"; then
    rm -f "$DEST"
    die "备份失败或 integrity_check 未通过，已删除不完整备份：$DEST"
  fi
fi
chmod 600 "$DEST" 2>/dev/null || true

# instance.json 含实例密钥（加密 DB 内配置），必须与 DB 成对备份
INSTANCE_DEST="${DEST%.db}.instance.json"
if [ -f "$DIR/data/instance.json" ]; then
  cp "$DIR/data/instance.json" "$INSTANCE_DEST"
  chmod 600 "$INSTANCE_DEST"
  say "→ 已备份 instance.json：$INSTANCE_DEST（权限 600）"
else
  warn "未找到 $DIR/data/instance.json，跳过（恢复到新机器时加密配置可能无法解密）"
fi

# 只保留最近 KEEP 份 kaoqysms-*.db（pre-restore-* 不参与轮转），连同 instance 副本一起删
ls -1t "$DIR"/data/backups/kaoqysms-*.db 2>/dev/null | tail -n "+$((KEEP + 1))" | while IFS= read -r old; do
  rm -f "$old" "${old%.db}.instance.json" "${old%.db}.json"
done

SIZE="$(wc -c < "$DEST" | tr -d ' ')"
if command -v sha256sum >/dev/null 2>&1; then
  SHA="$(sha256sum "$DEST" | awk '{print $1}')"
elif command -v shasum >/dev/null 2>&1; then
  SHA="$(shasum -a 256 "$DEST" | awk '{print $1}')"
else
  SHA="$(python3 -c 'import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$DEST")"
fi

say "✅ 备份完成（integrity_check: ok）"
echo "   路径：$DEST"
echo "   大小：${SIZE} bytes"
echo "   sha256：$SHA"
echo "   保留最近 ${KEEP} 份，恢复用 restore.sh $DEST"
