#!/usr/bin/env bash
# kaoqySMS 一键恢复：校验备份 → 自动备份当前库 → 停容器 → 替换 → 启容器 → 等健康检查
#   curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/restore.sh | bash -s -- /path/to/kaoqysms-20270101-120000.db
#   不带参数运行则列出 data/backups/ 下可选备份。
# 可选环境变量：
#   KAOQYSMS_DIR               安装目录（不设则自动检测：当前目录/容器/常见位置）
#   KAOQYSMS_YES=1             跳过全部确认（无交互终端时必须设置）
#   KAOQYSMS_RESTORE_INSTANCE  1=同时恢复同名 .instance.json 副本，0=不恢复
#                              （不设：交互询问；KAOQYSMS_YES=1 时默认恢复，保持密钥与 DB 成对）
#   KAOQYSMS_CONTAINER         容器名（默认 kaoqysms）
#   KAOQYSMS_HEALTH_TRIES      健康检查轮询次数（默认 60，每次间隔 2 秒）
set -euo pipefail

SCRIPT_NAME="restore.sh"
DIR="${KAOQYSMS_DIR:-}"
CONTAINER="${KAOQYSMS_CONTAINER:-kaoqysms}"
YES="${KAOQYSMS_YES:-0}"
HEALTH_TRIES="${KAOQYSMS_HEALTH_TRIES:-60}"

say()  { printf '\033[1;36m%s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m%s\033[0m\n' "$*"; }
die()  { printf '\033[1;31m%s\033[0m\n' "$*" >&2; exit 1; }

usage() {
  cat <<TXT
用法：restore.sh [备份db路径]
  不带参数：列出安装目录 data/backups/ 下可选备份
  带参数  ：从该备份恢复（也可以只写文件名，在 data/backups/ 下查找）
环境变量：KAOQYSMS_DIR / KAOQYSMS_YES=1 / KAOQYSMS_RESTORE_INSTANCE=0|1
TXT
}

case "${1:-}" in
  -h|--help) usage; exit 0 ;;
esac
[ "$#" -le 1 ] || { usage >&2; die "参数过多，只接受一个备份 db 路径"; }
case "$HEALTH_TRIES" in
  ''|*[!0-9]*|0) die "KAOQYSMS_HEALTH_TRIES 必须是正整数，当前值：$HEALTH_TRIES" ;;
esac
case "${KAOQYSMS_RESTORE_INSTANCE:-}" in
  ''|0|1) ;;
  *) die "KAOQYSMS_RESTORE_INSTANCE 只能是 0 或 1，当前值：$KAOQYSMS_RESTORE_INSTANCE" ;;
esac

# 相对路径按调用时的工作目录解析（后面会 cd 到安装目录）
SRC_ARG="${1:-}"
SRC=""
if [ -n "$SRC_ARG" ]; then
  case "$SRC_ARG" in
    /*) SRC="$SRC_ARG" ;;
    *)  SRC="$PWD/$SRC_ARG" ;;
  esac
fi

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
  curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/${SCRIPT_NAME} | KAOQYSMS_DIR=/你的/安装目录 bash -s -- <备份db路径>"
}

[ -n "$DIR" ] || detect_install_dir
[ -d "$DIR" ] || die "安装目录 $DIR 不存在，请检查 KAOQYSMS_DIR 或先跑 install.sh"
cd "$DIR"
DB="$DIR/data/kaoqysms.db"

# ---- 无参：列出可选备份 ----
if [ -z "$SRC_ARG" ]; then
  say "→ $DIR/data/backups/ 下可选备份（新→旧）："
  found=0
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    found=1
    size="$(wc -c < "$f" | tr -d ' ')"
    inst="无 instance 副本"
    [ -f "${f%.db}.instance.json" ] && inst="有 instance 副本"
    echo "   $f  (${size} bytes, $inst)"
  done <<EOF
$(ls -1t "$DIR"/data/backups/*.db 2>/dev/null || true)
EOF
  [ "$found" = "1" ] || warn "   （空）先跑 backup.sh 生成备份"
  echo "恢复示例：restore.sh <上面的路径>"
  exit 0
fi

# 只写文件名时到 data/backups/ 下找
if [ ! -f "$SRC" ] && [ -f "$DIR/data/backups/$SRC_ARG" ]; then
  SRC="$DIR/data/backups/$SRC_ARG"
fi
[ -f "$SRC" ] || die "备份文件不存在：$SRC_ARG"
case "$SRC" in
  *.db) ;;
  *) die "备份文件应为 .db 文件：$SRC" ;;
esac
[ "$SRC" != "$DB" ] || die "不能把当前数据库本身当作恢复源：$SRC"

command -v python3 >/dev/null 2>&1 \
  || die "宿主需要 python3 来校验备份完整性，请先安装 python3"

# ---- 校验备份：integrity_check + 关键表齐全 ----
say "→ 校验备份：$SRC"
if ! python3 - "$SRC" <<'PY'
import sqlite3, sys
from pathlib import Path
path = Path(sys.argv[1]).resolve()
try:
    conn = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    try:
        result = conn.execute("PRAGMA integrity_check").fetchone()[0]
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        conn.close()
except sqlite3.Error as exc:
    print(f"无法读取为 SQLite 数据库：{exc}", file=sys.stderr)
    sys.exit(1)
if result != "ok":
    print(f"integrity_check 未通过：{result}", file=sys.stderr)
    sys.exit(1)
required = {"admin_users", "site_users", "accounts", "numbers",
            "orders", "sms", "settings"}
missing = sorted(required - tables)
if missing:
    print(f"缺少关键表：{', '.join(missing)}（不像是 kaoqySMS 备份）", file=sys.stderr)
    sys.exit(1)
print(f"   integrity_check: ok，关键表齐全（共 {len(tables)} 张表）")
PY
then
  die "备份校验失败，已中止（当前数据库未做任何改动）"
fi

INSTANCE_SRC="${SRC%.db}.instance.json"
RESTORE_INSTANCE="${KAOQYSMS_RESTORE_INSTANCE:-}"
if [ ! -f "$INSTANCE_SRC" ]; then
  [ "$RESTORE_INSTANCE" = "1" ] && die "要求恢复 instance.json，但副本不存在：$INSTANCE_SRC"
  RESTORE_INSTANCE=0
  warn "该备份没有 instance.json 副本（$INSTANCE_SRC），只恢复数据库"
fi

# ---- 确认 ----
confirm() { # $1=提示语；KAOQYSMS_YES=1 直接通过，无 tty 时拒绝
  [ "$YES" = "1" ] && return 0
  if [ -r /dev/tty ] && [ -w /dev/tty ]; then
    printf '%s [y/N] ' "$1" > /dev/tty
    local ans=""
    read -r ans < /dev/tty || ans=""
    case "$ans" in y|Y|yes|YES) return 0 ;; *) return 1 ;; esac
  fi
  die "没有交互终端可确认。确认无误后加 KAOQYSMS_YES=1 重跑"
}

warn "即将用 $SRC 覆盖当前数据库 $DB（当前库会先自动备份）"
confirm "确认恢复？" || die "已取消，未做任何改动"
if [ -z "$RESTORE_INSTANCE" ]; then
  if [ "$YES" = "1" ]; then
    RESTORE_INSTANCE=1
    say "→ KAOQYSMS_YES=1：同时恢复 instance.json 副本（与 DB 成对）"
  elif confirm "同时恢复 instance.json 副本（实例密钥，与该备份成对）？"; then
    RESTORE_INSTANCE=1
  else
    RESTORE_INSTANCE=0
  fi
fi

# ---- compose / docker 探测 ----
COMPOSE=""
if command -v docker >/dev/null 2>&1; then
  if docker compose version >/dev/null 2>&1; then
    COMPOSE="docker compose"
  elif command -v docker-compose >/dev/null 2>&1; then
    COMPOSE="docker-compose"
  fi
fi
container_running() {
  command -v docker >/dev/null 2>&1 \
    && [ "$(docker inspect -f '{{.State.Running}}' "$CONTAINER" 2>/dev/null || true)" = "true" ]
}

# ---- 恢复前自动备份当前库 ----
mkdir -p "$DIR/data/backups"
STAMP="$(date +%Y%m%d-%H%M%S)"
PRE="$DIR/data/backups/pre-restore-${STAMP}.db"
[ -e "$PRE" ] && PRE="$DIR/data/backups/pre-restore-${STAMP}-$$.db"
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
if [ -f "$DB" ]; then
  say "→ 先备份当前数据库：$PRE"
  pre_done=0
  if container_running; then
    if docker exec "$CONTAINER" python -c "$PY_BACKUP" /data/kaoqysms.db "/data/backups/$(basename "$PRE")" \
       && [ -f "$PRE" ]; then
      pre_done=1
    else
      warn "docker exec 在线备份失败，回退宿主 python3"
      rm -f "$PRE"
    fi
  fi
  if [ "$pre_done" != "1" ]; then
    python3 -c "$PY_BACKUP" "$DB" "$PRE" \
      || { rm -f "$PRE"; die "当前库自动备份失败，已中止恢复（未做任何改动）"; }
  fi
  chmod 600 "$PRE" 2>/dev/null || true
  if [ -f "$DIR/data/instance.json" ]; then
    cp "$DIR/data/instance.json" "${PRE%.db}.instance.json"
    chmod 600 "${PRE%.db}.instance.json"
  fi
else
  PRE=""
  warn "当前没有数据库文件，跳过恢复前备份"
fi

rollback_hint() {
  warn "回滚指引（恢复到操作前状态）："
  echo "   cd $DIR"
  [ -n "$COMPOSE" ] && echo "   $COMPOSE stop"
  if [ -n "$PRE" ]; then
    echo "   cp $PRE data/kaoqysms.db && rm -f data/kaoqysms.db-wal data/kaoqysms.db-shm"
    [ -f "${PRE%.db}.instance.json" ] && \
      echo "   cp ${PRE%.db}.instance.json data/instance.json && chmod 600 data/instance.json"
  fi
  [ -n "$COMPOSE" ] && echo "   $COMPOSE up -d && $COMPOSE logs -f"
}

# ---- 停容器 → 替换 → 启容器 ----
if [ -n "$COMPOSE" ] && [ -f docker-compose.yml ]; then
  say "→ 停止容器"
  $COMPOSE stop || { rollback_hint; die "停止容器失败，已中止（数据库未替换）"; }
elif container_running; then
  say "→ 停止容器 $CONTAINER"
  docker stop "$CONTAINER" >/dev/null || { rollback_hint; die "停止容器失败，已中止（数据库未替换）"; }
else
  warn "未检测到运行中的容器/compose，只替换数据库文件"
fi

say "→ 替换数据库"
mkdir -p "$DIR/data"
TMP_DB="$DIR/data/.kaoqysms.db.restore-$$"
if ! cp "$SRC" "$TMP_DB" || ! mv "$TMP_DB" "$DB"; then
  rm -f "$TMP_DB"
  rollback_hint
  die "替换数据库失败"
fi
rm -f "$DB-wal" "$DB-shm"
if [ "$RESTORE_INSTANCE" = "1" ]; then
  cp "$INSTANCE_SRC" "$DIR/data/instance.json" \
    || { rollback_hint; die "恢复 instance.json 失败"; }
  chmod 600 "$DIR/data/instance.json"
  say "→ 已恢复 instance.json（权限 600）"
fi

if [ -z "$COMPOSE" ] && ! command -v docker >/dev/null 2>&1; then
  warn "没有 docker，数据库已替换，请手动启动服务"
  say "✅ 恢复完成（未启动容器）"
  exit 0
fi

say "→ 启动容器"
if [ -n "$COMPOSE" ] && [ -f docker-compose.yml ]; then
  $COMPOSE up -d || { rollback_hint; die "启动容器失败"; }
else
  docker start "$CONTAINER" >/dev/null || { rollback_hint; die "启动容器失败"; }
fi

PORT="$(sed -n 's/.*"\([0-9][0-9]*\):8000".*/\1/p' docker-compose.yml 2>/dev/null | head -n 1)"
PORT="${PORT:-8000}"
say "→ 等待健康检查（端口 $PORT）"
i=1
while [ "$i" -le "$HEALTH_TRIES" ]; do
  if command -v curl >/dev/null 2>&1; then
    curl -fsS "http://127.0.0.1:${PORT}/api/public/health" >/dev/null 2>&1 && break
  else
    python3 -c 'import sys,urllib.request;urllib.request.urlopen(sys.argv[1],timeout=3)' \
      "http://127.0.0.1:${PORT}/api/public/health" >/dev/null 2>&1 && break
  fi
  [ "$i" -eq "$HEALTH_TRIES" ] && { rollback_hint; die "健康检查未通过，查看日志：cd $DIR && ${COMPOSE:-docker} logs -f"; }
  sleep 2
  i=$((i + 1))
done

say "✅ 恢复完成，服务已就绪"
[ -n "$PRE" ] && echo "   操作前备份保留在：$PRE（确认无误后可手动删除）"
