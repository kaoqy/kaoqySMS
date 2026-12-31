#!/usr/bin/env bash
# kaoqySMS 一键安装脚本
#   curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/install.sh | bash
# 可选环境变量：
#   KAOQYSMS_DIR    安装目录（默认 ~/kaoqysms）
#   KAOQYSMS_PORT   宿主端口（默认 8000）
#   KAOQYSMS_TAG    镜像 tag（默认 latest，也可钉版本如 0.2.3）
#   KAOQYSMS_IMAGE  完全自定义镜像地址
set -euo pipefail

DIR="${KAOQYSMS_DIR:-$HOME/kaoqysms}"
PORT="${KAOQYSMS_PORT:-8000}"
TAG="${KAOQYSMS_TAG:-latest}"
IMAGE="${KAOQYSMS_IMAGE:-ghcr.io/kaoqy/kaoqysms:${TAG}}"

say()  { printf '\033[1;36m%s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m%s\033[0m\n' "$*"; }
die()  { printf '\033[1;31m%s\033[0m\n' "$*" >&2; exit 1; }

command -v docker >/dev/null 2>&1 || die "没有找到 docker，请先安装 Docker Engine / Docker Desktop"

if docker compose version >/dev/null 2>&1; then
  COMPOSE="docker compose"
elif command -v docker-compose >/dev/null 2>&1; then
  COMPOSE="docker-compose"
else
  die "没有找到 docker compose 插件，请升级 Docker（需要 compose v2）"
fi

# 已有容器装在别处时提示，避免重复安装冲突
if [ -z "${KAOQYSMS_DIR:-}" ]; then
  EXISTING="$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' kaoqysms 2>/dev/null || true)"
  if [ -n "$EXISTING" ] && [ "$EXISTING" != "<no value>" ] && [ "$EXISTING" != "$DIR" ]; then
    die "检测到 kaoqySMS 已安装在 $EXISTING。更新请跑 update.sh（会自动检测该目录）；确要在 $DIR 新装请显式指定：KAOQYSMS_DIR=$DIR bash install.sh"
  fi
fi

say "→ 安装目录：$DIR"
mkdir -p "$DIR/data"
cd "$DIR"

cat > docker-compose.yml <<YAML
services:
  kaoqysms:
    image: ${IMAGE}
    container_name: kaoqysms
    restart: unless-stopped
    ports:
      - "${PORT}:8000"
    environment:
      TZ: ${TZ:-Asia/Shanghai}
      DATA_DIR: /data
    volumes:
      - ./data:/data
    healthcheck:
      test: ["CMD", "curl", "-fsS", "http://127.0.0.1:8000/api/public/health"]
      interval: 30s
      timeout: 5s
      retries: 3
      start_period: 20s
YAML

# 私有包（GHCR 默认私有）需要先登录：export KAOQYSMS_GHCR_TOKEN=<PAT>
if [ -n "${KAOQYSMS_GHCR_TOKEN:-}" ]; then
  say "→ 登录 ghcr.io（使用 KAOQYSMS_GHCR_TOKEN）"
  printf '%s' "$KAOQYSMS_GHCR_TOKEN" | docker login ghcr.io -u "${KAOQYSMS_GHCR_USER:-kaoqy}" --password-stdin
fi

say "→ 拉取镜像 ${IMAGE}"
$COMPOSE pull

say "→ 启动容器"
$COMPOSE up -d

say "→ 等待服务就绪"
for i in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:${PORT}/api/public/health" >/dev/null 2>&1; then
    READY=1; break
  fi
  sleep 2
done
[ "${READY:-0}" = "1" ] || warn "健康检查还没通过，可以用 $COMPOSE logs -f 看日志（首次启动约需 10-20 秒）"

IP="$( { hostname -I 2>/dev/null || true; } | awk '{print $1}' )"
[ -n "${IP:-}" ] || IP="127.0.0.1"

cat <<TXT

  ✅ kaoqySMS 已启动

     本机访问 : http://127.0.0.1:${PORT}
     局域网   : http://${IP}:${PORT}

  ⚠️  第一次打开会进入「初始化向导」（/setup）：
       1. 设置管理员用户名 + 密码
       2. 填 temp-mail 接口地址与管理员密码（可留空，之后在设置里补）
     其余所有配置（Telegram / 轮询 / 套餐 / 保活）都在后台「设置」页里改，不需要 env、不需要重启。

  常用命令：
     cd ${DIR}
     $COMPOSE logs -f          # 看日志
     $COMPOSE restart          # 重启
     $COMPOSE pull && $COMPOSE up -d   # 升级
  数据目录：${DIR}/data（备份这个目录即可）

TXT
