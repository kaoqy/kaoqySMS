#!/usr/bin/env bash
# kaoqySMS 一键安装脚本
#   curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/install.sh | bash
# 可选环境变量：
#   KAOQYSMS_DIR    安装目录（默认 ~/kaoqysms）
#   KAOQYSMS_PORT   宿主端口（默认 8000）
#   KAOQYSMS_TAG    镜像 tag（默认 latest，也可钉版本如 0.3.1）
#   KAOQYSMS_IMAGE  完全自定义镜像地址
#   KAOQYSMS_HEALTH_TRIES  健康检查轮询次数（默认 60，每次间隔 2 秒）
set -euo pipefail

DIR="${KAOQYSMS_DIR:-$HOME/kaoqysms}"
PORT="${KAOQYSMS_PORT:-8000}"
TAG="${KAOQYSMS_TAG:-latest}"
IMAGE="${KAOQYSMS_IMAGE:-ghcr.io/kaoqy/kaoqysms:${TAG}}"
HEALTH_TRIES="${KAOQYSMS_HEALTH_TRIES:-60}"

say()  { printf '\033[1;36m%s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m%s\033[0m\n' "$*"; }
die()  { printf '\033[1;31m%s\033[0m\n' "$*" >&2; exit 1; }

# 端口必须是 1-65535 的整数（先校验再写 compose，避免生成无效配置）
case "$PORT" in
  ''|*[!0-9]*) die "KAOQYSMS_PORT 必须是数字端口，当前值：$PORT" ;;
esac
# 去掉前导零后再比范围（避免 08 被当八进制/超长数字溢出）
PORT_NUM="$(printf '%s' "$PORT" | sed 's/^0*//')"
[ -n "$PORT_NUM" ] || PORT_NUM=0
if [ "${#PORT_NUM}" -gt 5 ] || [ "$PORT_NUM" -lt 1 ] || [ "$PORT_NUM" -gt 65535 ]; then
  die "KAOQYSMS_PORT 必须在 1-65535 之间，当前值：$PORT"
fi
PORT="$PORT_NUM"
case "$HEALTH_TRIES" in
  ''|*[!0-9]*|0) die "KAOQYSMS_HEALTH_TRIES 必须是正整数，当前值：$HEALTH_TRIES" ;;
esac

command -v docker >/dev/null 2>&1 || die "没有找到 docker，请先安装 Docker Engine / Docker Desktop"
docker info >/dev/null 2>&1 \
  || die "docker 命令存在但 daemon 不可达：请先启动 Docker（systemctl start docker / 打开 Docker Desktop），或确认当前用户有 docker 权限（加入 docker 组后重新登录）"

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

# 已有 compose（重装/手动改过端口、挂载等）不盲目覆盖：先备份再写新模板
if [ -f docker-compose.yml ]; then
  COMPOSE_BAK="docker-compose.yml.bak-$(date +%Y%m%d-%H%M%S)"
  cp docker-compose.yml "$COMPOSE_BAK"
  warn "已存在 docker-compose.yml，已备份为 $DIR/$COMPOSE_BAK 后写入新模板；如有自定义改动请对照合并"
fi

cat > docker-compose.yml <<YAML
services:
  kaoqysms:
    image: ${IMAGE}
    container_name: kaoqysms
    restart: unless-stopped
    stop_grace_period: 30s
    ports:
      - "${PORT}:8000"
    environment:
      TZ: ${TZ:-Asia/Shanghai}
      DATA_DIR: /data
      FORWARDED_ALLOW_IPS: "\${FORWARDED_ALLOW_IPS:-}"
    volumes:
      - ./data:/data
    logging:
      driver: json-file
      options:
        max-size: "10m"
        max-file: "3"
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/public/health', timeout=3)"]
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
health_ok() {
  if command -v curl >/dev/null 2>&1; then
    curl -fsS "http://127.0.0.1:${PORT}/api/public/health" >/dev/null 2>&1
  elif command -v python3 >/dev/null 2>&1; then
    python3 -c 'import sys,urllib.request;urllib.request.urlopen(sys.argv[1],timeout=3)' \
      "http://127.0.0.1:${PORT}/api/public/health" >/dev/null 2>&1
  else
    [ "$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{end}}' kaoqysms 2>/dev/null || true)" = "healthy" ]
  fi
}
READY=0
i=1
while [ "$i" -le "$HEALTH_TRIES" ]; do
  if health_ok; then READY=1; break; fi
  [ "$i" -lt "$HEALTH_TRIES" ] && sleep 2
  i=$((i + 1))
done
if [ "$READY" != "1" ]; then
  warn "健康检查未通过（已等待约 $((HEALTH_TRIES * 2)) 秒），容器可能启动失败或端口 ${PORT} 被占用"
  warn "查看日志：cd $DIR && $COMPOSE logs -f"
  warn "查看状态：cd $DIR && $COMPOSE ps"
  exit 1
fi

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
  数据目录：${DIR}/data（在线备份：curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/backup.sh | bash）

TXT
