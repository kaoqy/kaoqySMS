#!/usr/bin/env bash
# kaoqySMS 一键卸载：停并删除容器与 compose 配置，默认保留数据目录
#   curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/uninstall.sh | bash
# 可选环境变量：
#   KAOQYSMS_DIR           安装目录（不设则自动检测：当前目录/容器/常见位置）
#   KAOQYSMS_PURGE=1       连数据目录一起彻底删除（不可恢复，默认不删）
#   KAOQYSMS_REMOVE_IMAGE=1  同时删除本地镜像（默认保留）
set -euo pipefail

SCRIPT_NAME="uninstall.sh"
DIR="${KAOQYSMS_DIR:-}"
PURGE="${KAOQYSMS_PURGE:-0}"
REMOVE_IMAGE="${KAOQYSMS_REMOVE_IMAGE:-0}"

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
