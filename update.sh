#!/usr/bin/env bash
# kaoqySMS 一键更新：备份数据库 → 拉新镜像 → 重启容器（数据不丢）
#   curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/update.sh | bash
# 可选环境变量：
#   KAOQYSMS_DIR     安装目录（默认 ~/kaoqysms）
#   KAOQYSMS_TAG     目标版本（默认 latest，也可钉版本如 0.2.1）
#   KAOQYSMS_IMAGE   完全自定义镜像地址
#   KAOQYSMS_GHCR_TOKEN / KAOQYSMS_GHCR_USER  私有包登录用
set -euo pipefail

DIR="${KAOQYSMS_DIR:-$HOME/kaoqysms}"
TAG="${KAOQYSMS_TAG:-latest}"
IMAGE="${KAOQYSMS_IMAGE:-ghcr.io/kaoqy/kaoqysms:${TAG}}"

say()  { printf '\033[1;36m%s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m%s\033[0m\n' "$*"; }
die()  { printf '\033[1;31m%s\033[0m\n' "$*" >&2; exit 1; }

[ -d "$DIR" ] || die "找不到安装目录 $DIR，请先跑 install.sh"
cd "$DIR"
[ -f docker-compose.yml ] || die "$DIR 下没有 docker-compose.yml，请先跑 install.sh"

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
