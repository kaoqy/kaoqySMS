#!/usr/bin/env bash
# kaoqySMS 一键更新：备份数据库 → 拉新镜像 → 重启容器（数据不丢）
#   curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/update.sh | bash
# 可选环境变量：
#   KAOQYSMS_DIR     安装目录（不设则自动检测：当前目录/容器/常见位置）
#   KAOQYSMS_TAG     目标版本（默认 latest，也可钉版本如 0.2.1）
#   KAOQYSMS_IMAGE   完全自定义镜像地址
#   KAOQYSMS_GHCR_TOKEN / KAOQYSMS_GHCR_USER  私有包登录用
set -euo pipefail

SCRIPT_NAME="update.sh"
DIR="${KAOQYSMS_DIR:-}"
TAG="${KAOQYSMS_TAG:-latest}"
IMAGE="${KAOQYSMS_IMAGE:-ghcr.io/kaoqy/kaoqysms:${TAG}}"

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

# 1) 更新前备份 SQLite（保留最近 5 份）
if [ -f data/kaoqysms.db ]; then
  mkdir -p data/backups
  STAMP="$(date +%Y%m%d-%H%M%S)"
  cp data/kaoqysms.db "data/backups/kaoqysms-${STAMP}.db"
  say "→ 已备份数据库：data/backups/kaoqysms-${STAMP}.db"
  ls -1t data/backups/*.db 2>/dev/null | tail -n +6 | xargs -r rm -f
fi

# 2) 把 compose 里的镜像改成目标 tag
python3 - "$IMAGE" <<'PY' 2>/dev/null || sed -i.bak "s#image: ghcr.io/kaoqy/kaoqysms:.*#image: ${IMAGE}#" docker-compose.yml
import re, sys
img = sys.argv[1]
p = "docker-compose.yml"
s = open(p, encoding="utf-8").read()
s2 = re.sub(r"image:\s*ghcr\.io/kaoqy/kaoqysms:\S+", "image: " + img, s)
open(p, "w", encoding="utf-8").write(s2)
PY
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
for i in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:${PORT}/api/public/health" >/dev/null 2>&1; then
    say "✅ 更新完成，服务已就绪"
    curl -fsS "http://127.0.0.1:${PORT}/api/public/setup-status" || true
    echo
    exit 0
  fi
  sleep 2
done
warn "健康检查未通过，执行 $COMPOSE logs -f 查看日志；数据与备份都在 $DIR/data"
exit 1
