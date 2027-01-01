#!/usr/bin/env bash
# backup.sh / restore.sh / install.sh / update.sh 离线测试：
# mock docker+curl，数据库用真实 sqlite3 建表验证在线备份与恢复。
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/bin" "$TMP/home"
cat > "$TMP/bin/docker" <<'MOCK'
#!/usr/bin/env bash
echo "docker $* @ $PWD" >> "$MOCK_LOG"
case "$1" in
  info) [ "${MOCK_DAEMON_FAIL:-0}" = "1" ] && exit 1 ;;
  inspect)
    case "$*" in
      *State.Running*) printf '%s' "${MOCK_RUNNING:-false}" ;;
      *working_dir*)   printf '%s' "${MOCK_LABEL:-}" ;;
      *Mounts*)        printf '%s' "${MOCK_MOUNT:-}" ;;
      *Health*)        printf 'healthy' ;;
    esac ;;
  compose)
    [ "$2" = "version" ] && echo "Docker Compose version v2" ;;
  exec)
    [ "${MOCK_EXEC_FAIL:-0}" = "1" ] && exit 1
    shift 2  # exec + 容器名；把容器内 /data 映射到宿主 mock 数据目录后真执行
    args=()
    for a in "$@"; do
      case "$a" in
        python)  a="python3" ;;
        /data)   a="$MOCK_DATA_DIR" ;;
        /data/*) a="$MOCK_DATA_DIR/${a#/data/}" ;;
      esac
      args+=("$a")
    done
    exec "${args[@]}" ;;
esac
exit 0
MOCK
cat > "$TMP/bin/curl" <<'MOCK'
#!/usr/bin/env bash
[ "${MOCK_CURL_FAIL:-0}" = "1" ] && exit 7
echo '{}'
exit 0
MOCK
chmod +x "$TMP/bin/docker" "$TMP/bin/curl"
export PATH="$TMP/bin:$PATH" HOME="$TMP/home" MOCK_LOG="$TMP/docker.log"
PASS=0
check() { if eval "$2"; then PASS=$((PASS+1)); echo "ok - $1"; else echo "FAIL - $1"; exit 1; fi; }
expect_fail() { # $1=名称，其余=命令
  local name="$1"; shift
  if "$@" </dev/null >"$TMP/out.txt" 2>&1; then
    echo "FAIL - $name（应失败却成功）"; exit 1
  fi
  PASS=$((PASS+1)); echo "ok - $name"
}

make_db() { # $1=路径 $2=marker
  python3 - "$1" "$2" <<'PY'
import sqlite3, sys
conn = sqlite3.connect(sys.argv[1])
for t in ["admin_users", "site_users", "accounts", "numbers",
          "orders", "sms", "settings"]:
    conn.execute(f"CREATE TABLE {t} (id INTEGER PRIMARY KEY, v TEXT)")
conn.execute("INSERT INTO settings (v) VALUES (?)", (sys.argv[2],))
conn.commit(); conn.close()
PY
}
db_marker() {
  python3 -c 'import sqlite3,sys;print(sqlite3.connect(sys.argv[1]).execute("SELECT v FROM settings").fetchone()[0])' "$1"
}
perm_of() { stat -c %a "$1" 2>/dev/null || stat -f %Lp "$1"; }

setup() { # 旧式 compose（curl healthcheck）+ 当前库 marker=current
  rm -rf "$TMP/app"; mkdir -p "$TMP/app/data"
  make_db "$TMP/app/data/kaoqysms.db" current
  printf '{"k":"current"}' > "$TMP/app/data/instance.json"
  cat > "$TMP/app/docker-compose.yml" <<'YAML'
services:
  kaoqysms:
    image: ghcr.io/kaoqy/kaoqysms:0.3.0
    container_name: kaoqysms
    restart: unless-stopped
    ports:
      - "8000:8000"
    volumes:
      - ./data:/data
    healthcheck:
      test: ["CMD", "curl", "-fsS", "http://127.0.0.1:8000/api/public/health"]
      interval: 30s
YAML
  : > "$MOCK_LOG"
  export MOCK_RUNNING=false MOCK_EXEC_FAIL=0 MOCK_CURL_FAIL=0 \
         MOCK_DAEMON_FAIL=0 MOCK_LABEL= MOCK_MOUNT= MOCK_DATA_DIR="$TMP/app/data"
}

# ---------- backup.sh ----------
# 1) 容器未运行：宿主 python3 在线备份 + instance 副本(600) + sha256 输出
setup
OUT="$(KAOQYSMS_DIR="$TMP/app" bash "$ROOT/backup.sh" </dev/null)"
BKP="$(ls "$TMP"/app/data/backups/kaoqysms-*.db)"
check "宿主备份文件生成"     '[ -f "$BKP" ]'
check "备份内容一致"         '[ "$(db_marker "$BKP")" = "current" ]'
check "instance 副本生成"    '[ -f "${BKP%.db}.instance.json" ]'
check "instance 副本权限600" '[ "$(perm_of "${BKP%.db}.instance.json")" = "600" ]'
check "输出 sha256"          'grep -q "sha256：" <<<"$OUT"'
check "输出大小"             'grep -q "大小：" <<<"$OUT"'

# 2) 轮转：KEEP=2 只留最近 2 份，连同 instance 副本一起删
setup
mkdir -p "$TMP/app/data/backups"
for d in 20000101-000000 20000102-000000 20000103-000000; do
  make_db "$TMP/app/data/backups/kaoqysms-$d.db" old
  echo '{}' > "$TMP/app/data/backups/kaoqysms-$d.instance.json"
  touch -d "2000-01-${d:6:2}" "$TMP/app/data/backups/kaoqysms-$d.db"
done
KAOQYSMS_DIR="$TMP/app" KAOQYSMS_BACKUP_KEEP=2 bash "$ROOT/backup.sh" </dev/null >/dev/null
check "轮转保留2份"      '[ "$(ls "$TMP"/app/data/backups/kaoqysms-*.db | wc -l)" = "2" ]'
check "最旧备份已删"     '[ ! -f "$TMP/app/data/backups/kaoqysms-20000101-000000.db" ]'
check "最旧instance已删" '[ ! -f "$TMP/app/data/backups/kaoqysms-20000101-000000.instance.json" ]'

# 3) 容器运行中：走 docker exec；exec 失败回退宿主
setup; export MOCK_RUNNING=true
KAOQYSMS_DIR="$TMP/app" bash "$ROOT/backup.sh" </dev/null >/dev/null
check "docker exec 备份" 'grep -q "docker exec kaoqysms python" "$MOCK_LOG"'
setup; export MOCK_RUNNING=true MOCK_EXEC_FAIL=1
OUT="$(KAOQYSMS_DIR="$TMP/app" bash "$ROOT/backup.sh" </dev/null)"
check "exec失败回退宿主" 'grep -q "回退宿主" <<<"$OUT" && ls "$TMP"/app/data/backups/kaoqysms-*.db >/dev/null'

# 4) 参数/环境校验
setup
expect_fail "KEEP=0 拒绝"     env KAOQYSMS_DIR="$TMP/app" KAOQYSMS_BACKUP_KEEP=0 bash "$ROOT/backup.sh"
expect_fail "KEEP=abc 拒绝"   env KAOQYSMS_DIR="$TMP/app" KAOQYSMS_BACKUP_KEEP=abc bash "$ROOT/backup.sh"
expect_fail "安装目录不存在"  env KAOQYSMS_DIR="$TMP/nope" bash "$ROOT/backup.sh"
rm "$TMP/app/data/kaoqysms.db"
expect_fail "无数据库拒绝"    env KAOQYSMS_DIR="$TMP/app" bash "$ROOT/backup.sh"

# 5) 当前目录自动探测安装目录
setup
OUT="$(cd "$TMP/app" && bash "$ROOT/backup.sh" </dev/null)"
check "cwd 探测安装目录" 'grep -q "检测到安装目录：$TMP/app" <<<"$OUT"'

# ---------- restore.sh ----------
# 6) 无参列出可选备份
setup
KAOQYSMS_DIR="$TMP/app" bash "$ROOT/backup.sh" </dev/null >/dev/null
OUT="$(KAOQYSMS_DIR="$TMP/app" bash "$ROOT/restore.sh" </dev/null)"
check "无参列出备份" 'grep -q "kaoqysms-.*\.db" <<<"$OUT"'

# 7) 参数校验：多参/不存在/非db/损坏/缺关键表，当前库不受影响
setup
expect_fail "多参拒绝"     env KAOQYSMS_DIR="$TMP/app" bash "$ROOT/restore.sh" a.db b.db
expect_fail "不存在拒绝"   env KAOQYSMS_DIR="$TMP/app" KAOQYSMS_YES=1 bash "$ROOT/restore.sh" "$TMP/nope.db"
echo x > "$TMP/notdb.txt"
expect_fail "非.db拒绝"    env KAOQYSMS_DIR="$TMP/app" KAOQYSMS_YES=1 bash "$ROOT/restore.sh" "$TMP/notdb.txt"
echo garbage > "$TMP/corrupt.db"
expect_fail "损坏库拒绝"   env KAOQYSMS_DIR="$TMP/app" KAOQYSMS_YES=1 bash "$ROOT/restore.sh" "$TMP/corrupt.db"
python3 -c 'import sqlite3;sqlite3.connect("'"$TMP"'/partial.db").execute("CREATE TABLE settings (v TEXT)")'
expect_fail "缺关键表拒绝" env KAOQYSMS_DIR="$TMP/app" KAOQYSMS_YES=1 bash "$ROOT/restore.sh" "$TMP/partial.db"
check "校验失败当前库未动" '[ "$(db_marker "$TMP/app/data/kaoqysms.db")" = "current" ]'
expect_fail "RESTORE_INSTANCE非法值" env KAOQYSMS_DIR="$TMP/app" KAOQYSMS_RESTORE_INSTANCE=2 bash "$ROOT/restore.sh" "$TMP/corrupt.db"

# 8) 正常恢复：pre-restore 备份、替换、删 wal/shm、instance 成对恢复、停/启容器
setup; export MOCK_RUNNING=true
make_db "$TMP/app/data/backups-src.db" restored 2>/dev/null || { mkdir -p "$TMP/x"; make_db "$TMP/x/src.db" restored; }
mkdir -p "$TMP/app/data/backups"
make_db "$TMP/app/data/backups/kaoqysms-20270101-000000.db" restored
printf '{"k":"restored"}' > "$TMP/app/data/backups/kaoqysms-20270101-000000.instance.json"
echo wal > "$TMP/app/data/kaoqysms.db-wal"; echo shm > "$TMP/app/data/kaoqysms.db-shm"
OUT="$(KAOQYSMS_DIR="$TMP/app" KAOQYSMS_YES=1 bash "$ROOT/restore.sh" kaoqysms-20270101-000000.db </dev/null)"
check "恢复后 marker"      '[ "$(db_marker "$TMP/app/data/kaoqysms.db")" = "restored" ]'
check "pre-restore 已生成" 'ls "$TMP"/app/data/backups/pre-restore-*.db >/dev/null'
check "pre-restore 内容"   '[ "$(db_marker "$(ls "$TMP"/app/data/backups/pre-restore-*.db)")" = "current" ]'
check "wal/shm 已删"       '[ ! -e "$TMP/app/data/kaoqysms.db-wal" ] && [ ! -e "$TMP/app/data/kaoqysms.db-shm" ]'
check "instance 已恢复"    'grep -q restored "$TMP/app/data/instance.json"'
check "instance 权限600"   '[ "$(perm_of "$TMP/app/data/instance.json")" = "600" ]'
check "停并启容器"         'grep -q "compose stop" "$MOCK_LOG" && grep -q "compose up -d" "$MOCK_LOG"'

# 9) RESTORE_INSTANCE=0：只恢复 DB
setup
mkdir -p "$TMP/app/data/backups"
make_db "$TMP/app/data/backups/kaoqysms-20270101-000000.db" restored
printf '{"k":"restored"}' > "$TMP/app/data/backups/kaoqysms-20270101-000000.instance.json"
KAOQYSMS_DIR="$TMP/app" KAOQYSMS_YES=1 KAOQYSMS_RESTORE_INSTANCE=0 \
  bash "$ROOT/restore.sh" "$TMP/app/data/backups/kaoqysms-20270101-000000.db" </dev/null >/dev/null
check "不恢复instance" 'grep -q current "$TMP/app/data/instance.json"'
check "DB 仍恢复"      '[ "$(db_marker "$TMP/app/data/kaoqysms.db")" = "restored" ]'

# 10) 无 YES 且无 tty：拒绝执行
if command -v setsid >/dev/null 2>&1; then
  setup
  mkdir -p "$TMP/app/data/backups"
  make_db "$TMP/app/data/backups/kaoqysms-20270101-000000.db" restored
  expect_fail "无确认拒绝" env KAOQYSMS_DIR="$TMP/app" setsid bash "$ROOT/restore.sh" \
    "$TMP/app/data/backups/kaoqysms-20270101-000000.db"
  check "拒绝后当前库未动" '[ "$(db_marker "$TMP/app/data/kaoqysms.db")" = "current" ]'
fi

# 11) 健康检查失败：非0退出 + 回滚指引含 pre-restore
setup; export MOCK_CURL_FAIL=1
mkdir -p "$TMP/app/data/backups"
make_db "$TMP/app/data/backups/kaoqysms-20270101-000000.db" restored
expect_fail "健康失败非0退出" env KAOQYSMS_DIR="$TMP/app" KAOQYSMS_YES=1 \
  KAOQYSMS_HEALTH_TRIES=1 bash "$ROOT/restore.sh" "$TMP/app/data/backups/kaoqysms-20270101-000000.db"
check "打印回滚指引" 'grep -q "pre-restore-" "$TMP/out.txt" && grep -q "回滚指引" "$TMP/out.txt"'

# ---------- install.sh ----------
# 12) 端口校验
setup
for bad in abc 0 65536 -1 80x 999999; do
  expect_fail "端口 $bad 拒绝" env KAOQYSMS_DIR="$TMP/inst" KAOQYSMS_PORT="$bad" bash "$ROOT/install.sh"
done
check "非法端口未写compose" '[ ! -f "$TMP/inst/docker-compose.yml" ]'

# 13) daemon 不可达
setup; export MOCK_DAEMON_FAIL=1
expect_fail "daemon不可达拒绝" env KAOQYSMS_DIR="$TMP/inst" bash "$ROOT/install.sh"
check "daemon提示" 'grep -q "daemon 不可达" "$TMP/out.txt"'

# 14) 正常安装：模板含 logging/stop_grace/python healthcheck/自定义端口
setup
KAOQYSMS_DIR="$TMP/inst" KAOQYSMS_PORT=18080 bash "$ROOT/install.sh" </dev/null >/dev/null
C="$TMP/inst/docker-compose.yml"
check "模板端口"          'grep -q "\"18080:8000\"" "$C"'
check "模板logging轮转"   'grep -q "max-size: \"10m\"" "$C" && grep -q "max-file: \"3\"" "$C"'
check "模板stop_grace"    'grep -q "stop_grace_period: 30s" "$C"'
check "模板python探活"    'grep -q "urllib.request" "$C" && ! grep -q "\"curl\"" "$C"'
check "执行pull与up"      'grep -q "compose pull" "$MOCK_LOG" && grep -q "compose up -d" "$MOCK_LOG"'

# 15) 已有 compose：备份为 .bak-时间戳 后再写新模板
setup
mkdir -p "$TMP/inst2"; printf '# my-custom-compose\n' > "$TMP/inst2/docker-compose.yml"
OUT="$(KAOQYSMS_DIR="$TMP/inst2" bash "$ROOT/install.sh" </dev/null)"
check "旧compose已备份" 'ls "$TMP"/inst2/docker-compose.yml.bak-* >/dev/null && grep -q my-custom-compose "$TMP"/inst2/docker-compose.yml.bak-*'
check "新模板已写入"    'grep -q "kaoqysms" "$TMP/inst2/docker-compose.yml"'

# 16) 健康未通过：退出码非0 + 日志命令，不打印成功横幅
setup; export MOCK_CURL_FAIL=1
expect_fail "安装健康失败非0" env KAOQYSMS_DIR="$TMP/inst3" KAOQYSMS_HEALTH_TRIES=1 bash "$ROOT/install.sh"
check "给出日志命令"   'grep -q "logs -f" "$TMP/out.txt"'
check "无成功横幅"     '! grep -q "已启动" "$TMP/out.txt"'

# ---------- update.sh ----------
# 17) 在线备份 + compose 迁移（curl→python、补 logging/stop_grace），且幂等
setup; export MOCK_RUNNING=true
KAOQYSMS_DIR="$TMP/app" bash "$ROOT/update.sh" </dev/null >/dev/null
C="$TMP/app/docker-compose.yml"
check "update在线备份"    'ls "$TMP"/app/data/backups/kaoqysms-*.db >/dev/null && grep -q "docker exec kaoqysms python" "$MOCK_LOG"'
check "update备份instance" 'ls "$TMP"/app/data/backups/kaoqysms-*.instance.json >/dev/null'
check "update迁移探活"    'grep -q "urllib.request" "$C" && ! grep -q "\"curl\"" "$C"'
check "update补logging"   'grep -q "max-size" "$C" && grep -q "stop_grace_period: 30s" "$C"'
KAOQYSMS_DIR="$TMP/app" bash "$ROOT/update.sh" </dev/null >/dev/null
check "update迁移幂等"    '[ "$(grep -c "logging:" "$C")" = "1" ] && [ "$(grep -c "stop_grace_period" "$C")" = "1" ]'

# 18) update 健康失败：打印钉旧 tag + restore 备份的回滚命令
setup; export MOCK_CURL_FAIL=1
expect_fail "update健康失败非0" env KAOQYSMS_DIR="$TMP/app" KAOQYSMS_HEALTH_TRIES=1 bash "$ROOT/update.sh"
check "回滚钉旧tag"    'grep -q "image: ghcr.io/kaoqy/kaoqysms:0.3.0" "$TMP/out.txt"'
check "回滚恢复备份"   'grep -q "restore.sh" "$TMP/out.txt" && grep -q "data/backups/kaoqysms-" "$TMP/out.txt"'

echo "全部通过：$PASS 项"
