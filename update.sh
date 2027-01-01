#!/usr/bin/env bash
# kaoqySMS 一键更新：备份数据库 → 拉新镜像 → 重启容器（数据不丢）
#   curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/update.sh | bash
# 可选环境变量：
#   KAOQYSMS_DIR     安装目录（不设则自动检测：当前目录/容器/常见位置）
#   KAOQYSMS_TAG     目标版本（默认 latest，也可钉版本如 0.3.1）
#   KAOQYSMS_IMAGE   完全自定义镜像地址
#   KAOQYSMS_GHCR_TOKEN / KAOQYSMS_GHCR_USER  私有包登录用
#   KAOQYSMS_HEALTH_TRIES  健康检查轮询次数（默认 60，每次间隔 2 秒）
set -euo pipefail

SCRIPT_NAME="update.sh"
DIR="${KAOQYSMS_DIR:-}"
TAG="${KAOQYSMS_TAG:-latest}"
IMAGE="${KAOQYSMS_IMAGE:-ghcr.io/kaoqy/kaoqysms:${TAG}}"
HEALTH_TRIES="${KAOQYSMS_HEALTH_TRIES:-60}"

say()  { printf '\033[1;36m%s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m%s\033[0m\n' "$*"; }
die()  { printf '\033[1;31m%s\033[0m\n' "$*" >&2; exit 1; }

# ---- 安装目录自动探测（未设 KAOQYSMS_DIR 时）----
# 优先级：当前目录/父级 compose > kaoqysms 容器 label/挂载 > 常见位置。
# 多个候选：交互终端让用户选；非交互取容器 label 指向的目录。
_is_install_dir() {
  [ -f "$1/docker-compose.yml" ] && grep -q 'kaoqysms' "$1/docker-compose.yml" 2>/dev/null
}
detect_install_dir() {
  local candidates=() label_dir="" d p
  _add_candidate() {
    local c="$1" x
    [ -n "$c" ] && [ -d "$c" ] || return 0
    for x in ${candidates[@]+"${candidates[@]}"}; do [ "$x" = "$c" ] && return 0; done
    candidates+=("$c")
  }
  # a) 当前目录及其父级
  p="$PWD"
  while :; do
    _is_install_dir "$p" && _add_candidate "$p"
    [ "$p" = "/" ] && break
    p="$(dirname "$p")"
  done
  # b) kaoqysms 容器：compose working_dir label，其次 /data 挂载源的父目录
  if command -v docker >/dev/null 2>&1; then
    label_dir="$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' kaoqysms 2>/dev/null || true)"
    [ "$label_dir" = "<no value>" ] && label_dir=""
    if [ -z "$label_dir" ]; then
      local mount_src
      mount_src="$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Source}}{{end}}{{end}}' kaoqysms 2>/dev/null || true)"
      [ -n "$mount_src" ] && label_dir="$(dirname "$mount_src")"
    fi
    _add_candidate "$label_dir"
  fi
  # c) 常见位置 + $HOME 下一层
  for d in "$HOME/kaoqysms" /opt/kaoqysms /srv/kaoqysms /root/kaoqysms; do
    _is_install_dir "$d" && _add_candidate "$d"
  done
  for d in "$HOME"/*/; do
    d="${d%/}"
    _is_install_dir "$d" && _add_candidate "$d"
  done

  if [ "${#candidates[@]}" -eq 0 ]; then
    die "检测不到 kaoqySMS 安装目录。请确认已安装，或手动指定目录后重试：
  curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/${SCRIPT_NAME} | KAOQYSMS_DIR=/你的/安装目录 bash"
  fi
  if [ "${#candidates[@]}" -eq 1 ]; then
    DIR="${candidates[0]}"
  elif [ "${KAOQYSMS_NONINTERACTIVE:-0}" != "1" ] && [ -r /dev/tty ] && [ -w /dev/tty ]; then
    {
      echo "检测到多个 kaoqySMS 安装目录，请选择："
      local i=1
      for d in "${candidates[@]}"; do echo "  $i) $d"; i=$((i+1)); done
      printf '输入序号 [1]: '
    } > /dev/tty
    local choice=""
    read -r choice < /dev/tty || choice=""
    case "$choice" in
      ''|*[!0-9]*) DIR="${candidates[0]}" ;;
      *) if [ "$choice" -ge 1 ] && [ "$choice" -le "${#candidates[@]}" ]; then
           DIR="${candidates[$((choice-1))]}"
         else DIR="${candidates[0]}"; fi ;;
    esac
  elif [ -n "$label_dir" ] && [ -d "$label_dir" ]; then
    DIR="$label_dir"
    warn "检测到多个安装目录（${candidates[*]}），非交互模式使用容器指向的：$DIR"
  else
    DIR="${candidates[0]}"
    warn "检测到多个安装目录（${candidates[*]}），非交互模式使用：$DIR"
  fi
  say "→ 检测到安装目录：$DIR"
}

[ -n "$DIR" ] || detect_install_dir

[ -d "$DIR" ] || die "安装目录 $DIR 不存在，请检查 KAOQYSMS_DIR 或先跑 install.sh"
cd "$DIR"
[ -f docker-compose.yml ] || die "$DIR 下没有 docker-compose.yml，请确认 KAOQYSMS_DIR 指向安装目录"

command -v docker >/dev/null 2>&1 || die "没有找到 docker"

if docker compose version >/dev/null 2>&1; then
  COMPOSE="docker compose"
elif command -v docker-compose >/dev/null 2>&1; then
  COMPOSE="docker-compose"
else
  die "需要 docker compose v2"
fi

case "$HEALTH_TRIES" in
  ''|*[!0-9]*|0) die "KAOQYSMS_HEALTH_TRIES 必须是正整数，当前值：$HEALTH_TRIES" ;;
esac

OLD_IMAGE="$(sed -n 's/^[[:space:]]*image:[[:space:]]*//p' docker-compose.yml | head -n 1)"
BACKUP_FILE=""

# 1) 更新前在线备份 SQLite（保留最近 5 份）：优先 docker exec 容器内
#    python sqlite3 backup API（WAL 下一致快照 + integrity_check），
#    失败回退宿主 python3，再失败才 cp 并警告（cp 在 WAL 写入中可能不一致）。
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
if [ -f data/kaoqysms.db ]; then
  mkdir -p data/backups
  STAMP="$(date +%Y%m%d-%H%M%S)"
  BACKUP_FILE="data/backups/kaoqysms-${STAMP}.db"
  [ -e "$BACKUP_FILE" ] && BACKUP_FILE="data/backups/kaoqysms-${STAMP}-$$.db"
  backup_done=0
  if [ "$(docker inspect -f '{{.State.Running}}' kaoqysms 2>/dev/null || true)" = "true" ]; then
    if docker exec kaoqysms python -c "$PY_BACKUP" /data/kaoqysms.db "/data/backups/$(basename "$BACKUP_FILE")" \
       && [ -f "$BACKUP_FILE" ]; then
      backup_done=1
      say "→ 已在线备份数据库：$BACKUP_FILE"
    else
      warn "docker exec 在线备份失败，回退宿主备份"
      rm -f "$BACKUP_FILE"
    fi
  fi
  if [ "$backup_done" != "1" ] && command -v python3 >/dev/null 2>&1; then
    if python3 -c "$PY_BACKUP" data/kaoqysms.db "$BACKUP_FILE"; then
      backup_done=1
      say "→ 已在线备份数据库：$BACKUP_FILE"
    else
      warn "宿主 python3 在线备份失败，回退 cp（警告：WAL 写入中 cp 可能得到不一致快照）"
      rm -f "$BACKUP_FILE"
    fi
  fi
  if [ "$backup_done" != "1" ]; then
    cp data/kaoqysms.db "$BACKUP_FILE"
    warn "已用 cp 备份数据库：$BACKUP_FILE（警告：未经一致性校验，恢复前请先验证）"
  fi
  chmod 600 "$BACKUP_FILE" 2>/dev/null || true
  # instance.json 含实例密钥，与 DB 成对备份
  if [ -f data/instance.json ]; then
    cp data/instance.json "${BACKUP_FILE%.db}.instance.json"
    chmod 600 "${BACKUP_FILE%.db}.instance.json"
  fi
  ls -1t data/backups/kaoqysms-*.db 2>/dev/null | tail -n +6 | while IFS= read -r old; do
    rm -f "$old" "${old%.db}.instance.json" "${old%.db}.json"
  done
fi

# 2) 把 compose 里的镜像改成目标 tag，并迁移旧 compose：
#    healthcheck curl→python（新镜像无 curl）、补 logging 轮转与 stop_grace_period
if ! python3 - "$IMAGE" <<'PY' 2>/dev/null
import re, sys
img = sys.argv[1]
p = "docker-compose.yml"
s = open(p, encoding="utf-8").read()
s = re.sub(r"image:\s*ghcr\.io/kaoqy/kaoqysms:\S+", "image: " + img, s)
s = re.sub(
    r'test:\s*\["CMD",\s*"curl"[^\n]*',
    'test: ["CMD", "python", "-c", "import urllib.request; '
    "urllib.request.urlopen('http://127.0.0.1:8000/api/public/health', timeout=3)\"]",
    s,
)
m = re.search(r"^([ ]*)container_name:.*$", s, re.M)
if m:
    indent = m.group(1)
    block = ""
    if not re.search(r"^[ ]*stop_grace_period:", s, re.M):
        block += f"{indent}stop_grace_period: 30s\n"
    if not re.search(r"^[ ]*logging:", s, re.M):
        block += (
            f"{indent}logging:\n"
            f"{indent}  driver: json-file\n"
            f"{indent}  options:\n"
            f'{indent}    max-size: "10m"\n'
            f'{indent}    max-file: "3"\n'
        )
    if block:
        s = s[: m.end()] + "\n" + block.rstrip("\n") + s[m.end():]
open(p, "w", encoding="utf-8").write(s)
PY
then
  sed -i.bak "s#image: ghcr.io/kaoqy/kaoqysms:.*#image: ${IMAGE}#" docker-compose.yml
  warn "宿主无 python3，compose 迁移跳过：请手动把 healthcheck 的 curl 换成 python urllib，并补 logging 轮转/stop_grace_period"
fi
say "→ 目标镜像：${IMAGE}"

# 3) 私有包登录
if [ -n "${KAOQYSMS_GHCR_TOKEN:-}" ]; then
  printf '%s' "$KAOQYSMS_GHCR_TOKEN" | docker login ghcr.io -u "${KAOQYSMS_GHCR_USER:-kaoqy}" --password-stdin
fi

# 4) 拉取 + 重启
say "→ 拉取镜像"
$COMPOSE pull
say "→ 重启容器"
$COMPOSE up -d

# 5) 等健康检查（端口从 compose 里读，兼容自定义 KAOQYSMS_PORT 安装）
PORT="$(sed -n 's/.*"\([0-9][0-9]*\):8000".*/\1/p' docker-compose.yml | head -n 1)"
PORT="${PORT:-8000}"
health_ok() {
  if command -v curl >/dev/null 2>&1; then
    curl -fsS "http://127.0.0.1:${PORT}/api/public/health" >/dev/null 2>&1
  elif command -v python3 >/dev/null 2>&1; then
    python3 -c 'import sys,urllib.request;urllib.request.urlopen(sys.argv[1],timeout=3)' \
      "http://127.0.0.1:${PORT}/api/public/health" >/dev/null 2>&1
  else
    return 1
  fi
}
i=1
while [ "$i" -le "$HEALTH_TRIES" ]; do
  if health_ok; then
    say "✅ 更新完成，服务已就绪"
    if command -v curl >/dev/null 2>&1; then
      curl -fsS "http://127.0.0.1:${PORT}/api/public/setup-status" || true
      echo
    fi
    exit 0
  fi
  [ "$i" -lt "$HEALTH_TRIES" ] && sleep 2
  i=$((i + 1))
done
warn "健康检查未通过（已等待约 $((HEALTH_TRIES * 2)) 秒），查看日志：cd $DIR && $COMPOSE logs -f"
warn "回滚到更新前镜像（${OLD_IMAGE:-未知}）："
echo "   cd $DIR"
if [ -n "$OLD_IMAGE" ]; then
  echo "   sed -i.bak 's#image: ghcr.io/kaoqy/kaoqysms:.*#image: ${OLD_IMAGE}#' docker-compose.yml"
  echo "   # 若旧 tag 是 latest 且已被覆盖，改钉上一个版本 tag，例如 image: ghcr.io/kaoqy/kaoqysms:0.3.1"
fi
echo "   $COMPOSE pull && $COMPOSE up -d"
if [ -n "$BACKUP_FILE" ]; then
  warn "如需连数据一起恢复到更新前备份："
  echo "   curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/restore.sh | KAOQYSMS_DIR=$DIR bash -s -- $DIR/$BACKUP_FILE"
fi
exit 1
