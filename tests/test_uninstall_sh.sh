#!/usr/bin/env bash
# uninstall.sh 离线测试：mock docker，验证默认保留数据、PURGE 才删、镜像可选删。
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/bin"
cat > "$TMP/bin/docker" <<'MOCK'
#!/usr/bin/env bash
echo "docker $*" >> "$MOCK_LOG"
if [ "$1 $2" = "compose version" ]; then echo "Docker Compose version v2"; fi
exit 0
MOCK
chmod +x "$TMP/bin/docker"
export PATH="$TMP/bin:$PATH"
PASS=0
check() { if eval "$2"; then PASS=$((PASS+1)); echo "ok - $1"; else echo "FAIL - $1"; exit 1; fi; }

setup() {
  rm -rf "$TMP/app"; mkdir -p "$TMP/app/data"
  echo "db" > "$TMP/app/data/kaoqysms.db"
  printf 'services:\n  kaoqysms:\n    image: ghcr.io/kaoqy/kaoqysms:latest\n' > "$TMP/app/docker-compose.yml"
  : > "$TMP/docker.log"; export MOCK_LOG="$TMP/docker.log"
}

# 1) 默认（非交互）：删容器与 compose，保留数据与镜像
setup
KAOQYSMS_DIR="$TMP/app" bash "$ROOT/uninstall.sh" </dev/null >/dev/null
check "默认保留数据"        '[ -f "$TMP/app/data/kaoqysms.db" ]'
check "默认删除 compose"    '[ ! -f "$TMP/app/docker-compose.yml" ]'
check "执行 compose down"   'grep -q "compose down" "$MOCK_LOG"'
check "默认不删镜像"        '! grep -q "rmi" "$MOCK_LOG"'

# 2) PURGE=1：连数据一起删
setup
KAOQYSMS_DIR="$TMP/app" KAOQYSMS_PURGE=1 bash "$ROOT/uninstall.sh" </dev/null >/dev/null
check "PURGE 删除整个目录"  '[ ! -d "$TMP/app" ]'

# 3) REMOVE_IMAGE=1：删镜像但保留数据
setup
KAOQYSMS_DIR="$TMP/app" KAOQYSMS_REMOVE_IMAGE=1 bash "$ROOT/uninstall.sh" </dev/null >/dev/null
check "REMOVE_IMAGE 删镜像" 'grep -q "rmi ghcr.io/kaoqy/kaoqysms:latest" "$MOCK_LOG"'
check "删镜像仍保留数据"    '[ -f "$TMP/app/data/kaoqysms.db" ]'

# 4) 安全护栏：DIR=/ 拒绝
if KAOQYSMS_DIR=/ KAOQYSMS_PURGE=1 bash "$ROOT/uninstall.sh" </dev/null >/dev/null 2>&1; then
  echo "FAIL - DIR=/ 应拒绝"; exit 1
else
  PASS=$((PASS+1)); echo "ok - DIR=/ 拒绝执行"
fi

echo "全部通过：$PASS 项"
