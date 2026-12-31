#!/usr/bin/env bash
# update.sh / uninstall.sh 安装目录自动探测离线测试：mock docker + curl。
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/bin" "$TMP/home" "$TMP/neutral"
cat > "$TMP/bin/docker" <<'MOCK'
#!/usr/bin/env bash
echo "docker $* @ $PWD" >> "$MOCK_LOG"
case "$1" in
  inspect)
    case "$*" in
      *working_dir*) printf '%s' "${MOCK_LABEL:-}" ;;
      *Mounts*)      printf '%s' "${MOCK_MOUNT:-}" ;;
    esac ;;
  compose)
    [ "$2" = "version" ] && echo "Docker Compose version v2" ;;
esac
exit 0
MOCK
cat > "$TMP/bin/curl" <<'MOCK'
#!/usr/bin/env bash
echo '{}'
exit 0
MOCK
chmod +x "$TMP/bin/docker" "$TMP/bin/curl"
export PATH="$TMP/bin:$PATH" HOME="$TMP/home" MOCK_LOG="$TMP/docker.log"
export KAOQYSMS_NONINTERACTIVE=1
PASS=0
check() { if eval "$2"; then PASS=$((PASS+1)); echo "ok - $1"; else echo "FAIL - $1"; exit 1; fi; }

make_install() { # $1=目录
  mkdir -p "$1/data"
  echo db > "$1/data/kaoqysms.db"
  printf 'services:\n  kaoqysms:\n    image: ghcr.io/kaoqy/kaoqysms:latest\n    container_name: kaoqysms\n    ports:\n      - "8000:8000"\n' > "$1/docker-compose.yml"
}
run_update() { (cd "${RUN_CWD:-$TMP/neutral}" && bash "$ROOT/update.sh" </dev/null); }

# 1) 容器 label 指向自定义目录
make_install "$TMP/custom-place"; : > "$MOCK_LOG"
OUT="$(MOCK_LABEL="$TMP/custom-place" run_update)"
check "label 探测自定义目录" 'grep -q "检测到安装目录：$TMP/custom-place" <<<"$OUT"'
check "在探测目录执行 pull"  'grep -q "compose pull @ $TMP/custom-place" "$MOCK_LOG"'

# 2) 无 label 时用 /data 挂载源父目录
make_install "$TMP/mount-place"; : > "$MOCK_LOG"
OUT="$(MOCK_LABEL= MOCK_MOUNT="$TMP/mount-place/data" run_update)"
check "挂载源探测目录" 'grep -q "检测到安装目录：$TMP/mount-place" <<<"$OUT"'

# 3) 当前目录父级含 compose
make_install "$TMP/cwd-place"; mkdir -p "$TMP/cwd-place/sub"
OUT="$(MOCK_LABEL= RUN_CWD="$TMP/cwd-place/sub" run_update)"
check "当前目录父级探测" 'grep -q "检测到安装目录：$TMP/cwd-place" <<<"$OUT"'

# 4) 常见位置 ~/kaoqysms
make_install "$HOME/kaoqysms"
OUT="$(MOCK_LABEL= run_update)"
check "常见位置探测" 'grep -q "检测到安装目录：$HOME/kaoqysms" <<<"$OUT"'
rm -rf "$HOME/kaoqysms"

# 5) $HOME 下一层其他名字
make_install "$HOME/my-sms"
OUT="$(MOCK_LABEL= run_update)"
check "HOME 下一层探测" 'grep -q "检测到安装目录：$HOME/my-sms" <<<"$OUT"'
rm -rf "$HOME/my-sms"

# 6) 多候选非交互：取容器 label 指向的
make_install "$TMP/multi-a"; make_install "$TMP/multi-b"
OUT="$(MOCK_LABEL="$TMP/multi-b" RUN_CWD="$TMP/multi-a" run_update)"
check "多候选取 label 目录" 'grep -q "检测到安装目录：$TMP/multi-b" <<<"$OUT"'

# 7) 显式 KAOQYSMS_DIR 最高优先级
make_install "$TMP/explicit"
OUT="$(MOCK_LABEL="$TMP/multi-b" KAOQYSMS_DIR="$TMP/explicit" run_update)"
check "显式目录不探测" '! grep -q "检测到安装目录" <<<"$OUT"'

# 8) 找不到：报错并提示 KAOQYSMS_DIR 用法
if OUT="$(MOCK_LABEL= MOCK_MOUNT= run_update 2>&1)"; then
  echo "FAIL - 找不到应报错"; exit 1
fi
check "找不到报错提示用法" 'grep -q "KAOQYSMS_DIR=/你的/安装目录" <<<"$OUT"'

# 9) uninstall 同样按 label 探测，默认保留数据
make_install "$TMP/uninstall-place"; : > "$MOCK_LOG"
OUT="$(cd "$TMP/neutral" && MOCK_LABEL="$TMP/uninstall-place" bash "$ROOT/uninstall.sh" </dev/null)"
check "uninstall label 探测" 'grep -q "检测到安装目录：$TMP/uninstall-place" <<<"$OUT"'
check "uninstall 保留数据"   '[ -f "$TMP/uninstall-place/data/kaoqysms.db" ]'
check "uninstall 删 compose" '[ ! -f "$TMP/uninstall-place/docker-compose.yml" ]'

echo "全部通过：$PASS 项"
