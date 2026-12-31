#!/usr/bin/env bash
# kaoqySMS 一键卸载：停并删除容器与 compose 配置，默认保留数据目录
#   curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/uninstall.sh | bash
# 可选环境变量：
#   KAOQYSMS_DIR           安装目录（默认 ~/kaoqysms）
#   KAOQYSMS_PURGE=1       连数据目录一起彻底删除（不可恢复，默认不删）
#   KAOQYSMS_REMOVE_IMAGE=1  同时删除本地镜像（默认保留）
set -euo pipefail

DIR="${KAOQYSMS_DIR:-$HOME/kaoqysms}"
PURGE="${KAOQYSMS_PURGE:-0}"
REMOVE_IMAGE="${KAOQYSMS_REMOVE_IMAGE:-0}"

say()  { printf '\033[1;36m%s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m%s\033[0m\n' "$*"; }
die()  { printf '\033[1;31m%s\033[0m\n' "$*" >&2; exit 1; }

# 安全护栏：拒绝把系统目录/家目录本身当安装目录删
case "$DIR" in
  ""|"/"|"$HOME"|"$HOME/"|"/root"|"/home"|"/usr"|"/etc"|"/var"|"/opt")
    die "KAOQYSMS_DIR=$DIR 不像是安装目录，已拒绝执行" ;;
esac

# 交互终端下询问是否彻底删除；curl | bash 时 stdin 是管道，不询问、默认保留数据
if [ "$PURGE" != "1" ] && [ -t 0 ] && [ -d "$DIR/data" ]; then
  printf '是否连数据目录 %s 一起彻底删除？删除后号码/短信/配置不可恢复 [y/N] ' "$DIR/data"
  read -r ans || ans=""
  case "$ans" in y|Y|yes|YES) PURGE=1 ;; esac
fi
if [ "$REMOVE_IMAGE" != "1" ] && [ -t 0 ]; then
  printf '是否同时删除本地 Docker 镜像？[y/N] '
  read -r ans || ans=""
  case "$ans" in y|Y|yes|YES) REMOVE_IMAGE=1 ;; esac
fi

IMAGE=""
if [ -f "$DIR/docker-compose.yml" ]; then
  IMAGE="$(sed -n 's/^[[:space:]]*image:[[:space:]]*//p' "$DIR/docker-compose.yml" | head -n 1)"
fi

if command -v docker >/dev/null 2>&1; then
  if docker compose version >/dev/null 2>&1; then
    COMPOSE="docker compose"
  elif command -v docker-compose >/dev/null 2>&1; then
    COMPOSE="docker-compose"
  else
    COMPOSE=""
  fi
  if [ -n "$COMPOSE" ] && [ -f "$DIR/docker-compose.yml" ]; then
    say "→ 停止并删除容器（$DIR）"
    (cd "$DIR" && $COMPOSE down --remove-orphans) || warn "compose down 失败，尝试直接删除容器"
  fi
  docker rm -f kaoqysms >/dev/null 2>&1 || true
  if [ "$REMOVE_IMAGE" = "1" ] && [ -n "$IMAGE" ]; then
    say "→ 删除镜像 ${IMAGE}"
    docker rmi "$IMAGE" >/dev/null 2>&1 || warn "镜像 ${IMAGE} 删除失败（可能仍被其他容器引用），可手动 docker rmi"
  fi
else
  warn "没有找到 docker，跳过容器删除"
fi

if [ "$PURGE" = "1" ]; then
  say "→ 彻底删除安装目录 ${DIR}（含数据）"
  rm -rf "$DIR"
  say "✅ 已卸载，数据已删除"
else
  rm -f "$DIR/docker-compose.yml"
  say "✅ 已卸载（容器与 compose 配置已删除）"
  if [ -d "$DIR/data" ]; then
    cat <<TXT
   数据已保留：${DIR}/data
   重新安装会自动复用这份数据；确认不要了再手动删除：
     rm -rf ${DIR}
TXT
  fi
fi
