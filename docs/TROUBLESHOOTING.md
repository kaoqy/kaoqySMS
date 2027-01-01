# 故障排查

以下命令默认安装在 `~/kaoqysms`、宿主端口 `8000`、容器名 `kaoqysms`；装在别处或改过端口时替换成实际值。处理任何数据类故障前，先想清楚再动手：**不要删除 `data/` 里的任何文件**（尤其是 `instance.json` 和数据库旁的 `-wal` / `-shm`），先备份或改名留证。

## 先看这三样

多数问题靠状态、日志、健康检查就能定位：

```bash
cd ~/kaoqysms
docker compose ps                              # 容器在不在、是否 (healthy)
docker compose logs --tail=200                 # 最近日志（跟随看加 -f）
curl -i http://127.0.0.1:8000/api/public/health   # 200 正常；503 数据库不可用；连不上=容器没起来或端口不对
```

能登录后台时，先看「设置 → 运维与备份」自检面板（版本 / 数据库 / 磁盘 / 调度器 / 最近备份），哪一项异常就往对应章节查。

## 1. 容器起不来 / 健康检查失败

**症状**：`docker compose ps` 显示 `Restarting` / `Exited` / `(unhealthy)`，页面打不开，健康检查连不上或返回 503。

**排查**：

```bash
cd ~/kaoqysms
docker compose ps -a
docker compose logs --tail=200
docker inspect -f '{{json .State.Health}}' kaoqysms   # 健康检查最近几次的输出
df -h data                                            # 磁盘是否写满
ls -l data                                            # 数据文件是否齐全、权限是否异常
```

**解决**：按日志里的报错对号入座——

- `instance.json` 损坏 / 缺少密钥、拒绝覆盖：见第 3 节，不要删文件硬启动。
- 数据库损坏（`database disk image is malformed`、`file is not a database`）、健康检查 503：见第 4 节。
- `no space left on device`：见第 5 节，先腾空间再 `docker compose up -d`。
- `address already in use` / 端口绑定失败：见第 2 节。
- 镜像拉取失败（`pull access denied`、超时）：检查网络与镜像 tag 是否存在，重跑更新脚本或 `docker compose pull`；私有包需先 `docker login ghcr.io`。
- 数据目录权限不对（日志报无法写 `/data`）：确认 `data/` 存在且容器可写，不要把 `data/` 设成只读挂载。

改完后 `docker compose up -d`，再用上面的健康检查确认返回 200。反复重启时先 `docker compose stop` 停住，避免日志刷屏和数据库反复打开。

## 2. 端口占用

**症状**：启动报 `bind: address already in use`，或打开 8000 端口看到的不是 kaoqySMS。

**排查**：

```bash
ss -tlnp | grep ':8000'        # 谁在监听 8000（无权限看进程名时加 sudo）
docker ps --format '{{.Names}}\t{{.Ports}}'
```

**解决**：二选一——停掉占用 8000 的进程 / 容器；或给 kaoqySMS 换宿主端口：改安装目录 `docker-compose.yml` 里的端口映射左侧数字（如 `"8080:8000"`），再重建容器，并同步修改反向代理的上游端口：

```bash
cd ~/kaoqysms
# 编辑 docker-compose.yml，把 "8000:8000" 改成 "8080:8000"
docker compose up -d
curl -i http://127.0.0.1:8080/api/public/health
```

## 3. instance.json 损坏或丢失

**症状**：容器启动失败，日志提示 `instance.json` 损坏、缺少密钥或拒绝覆盖；或能启动但上游账号凭据、Telegram Token 等加密字段解密失败。

**背景**：`data/instance.json` 含 JWT 与字段加密密钥，首次启动自动生成。它和数据库是一对：密钥丢了，历史加密字段（上游凭据、各类 Token/Secret）**无法恢复**；换一份别的实例的 `instance.json` 也解不开。应用发现文件损坏会拒绝覆盖、宁可启动失败，就是为了不把旧数据彻底锁死。

**排查**（不要把文件内容贴到公开渠道，它是密钥）：

```bash
cd ~/kaoqysms
ls -l data/instance.json data/backups/
python3 -m json.tool data/instance.json > /dev/null && echo "JSON 格式正常" || echo "JSON 已损坏"
docker compose logs --tail=100 | grep -i instance
```

**解决**：

1. **有备份（首选）**：用一键恢复选一份备份，数据库与 `instance.json` 成对恢复，恢复前会自动备份现状、恢复后自动健康检查：

   ```bash
   curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/restore.sh | bash
   ```

   也可以在后台「设置 → 运维与备份」下载过的备份里找 `instance.json` 副本，停容器后放回 `data/instance.json` 再启动——但必须与当前数据库是同一时期的配对，否则加密字段仍解不开。
2. **密钥由环境变量提供**：若部署时设置了 `SESSION_SECRET` 与 `FERNET_KEY` 两个环境变量，应用不依赖 `instance.json`，按原值恢复环境变量即可，不要新生成。
3. **彻底丢失且无备份（最后手段）**：先把整个 `data/` 复制一份留证，再把损坏的 `instance.json` **改名**（不要删除）后重启，应用会生成新密钥。代价：所有历史加密字段作废，需要重新填写上游账号凭据、Telegram Token、OAuth Secret 等，所有登录会话失效需重新登录；号码、短信等非加密数据保留。

   ```bash
   cd ~/kaoqysms
   cp -a data "data.bak-$(date +%Y%m%d-%H%M%S)"
   docker compose stop
   mv data/instance.json data/instance.json.broken
   docker compose up -d
   curl -i http://127.0.0.1:8000/api/public/health
   ```

## 4. 数据库损坏恢复

**症状**：健康检查返回 503，日志出现 `database disk image is malformed`、`file is not a database`、`database is locked` 持续不恢复，页面大面积报错。

**排查**：

```bash
cd ~/kaoqysms
docker compose logs --tail=200 | grep -iE 'malformed|not a database|locked|sqlite'
ls -lh data/kaoqysms.db*
# 只读完整性检查（容器可不停；结果应为 ok）
python3 -c "import sqlite3; c=sqlite3.connect('file:data/kaoqysms.db?mode=ro', uri=True); print(c.execute('PRAGMA integrity_check').fetchone()[0])"
```

**解决**：

1. **有备份（首选）**：一键恢复到最近一份完好备份（数据库与 `instance.json` 成对，恢复前自动备份现状）：

   ```bash
   curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/restore.sh | bash
   ```

   恢复会丢弃备份时间点之后的新数据（短信、订单等），这是损坏恢复的固有代价。
2. **只是 `database is locked`**：多为有旧实例 / 多 worker 共用同一数据卷，或备份、恢复进行中。确认只运行一个实例：`docker ps` 看有没有第二个 kaoqySMS 容器挂同一 `data/`，停掉多余的后重启。不要单独删除 `kaoqysms.db-wal` / `-shm`，那会丢已提交数据甚至加剧损坏。
3. **无可用备份**：先整目录复制留证，再尝试用 SQLite 抢救导出（需要宿主机装有 `sqlite3` 命令行）：

   ```bash
   cd ~/kaoqysms
   docker compose stop
   cp -a data "data.bak-$(date +%Y%m%d-%H%M%S)"
   sqlite3 data/kaoqysms.db ".recover" > recovered.sql   # 尽力恢复，能导出多少算多少
   ```

   抢救出的 SQL 需人工检查后再导入新库；实在无法恢复只能删库重建（数据全丢、需重新初始化），动手前务必保留上面的留证副本。

恢复后确认健康检查返回 200，并登录后台看自检面板的数据库项与最近备份，再补做一次一键备份。

## 5. 磁盘满

**症状**：健康检查 503、写入报错 `no space left on device`、容器起不来、备份失败。

**排查**：

```bash
df -h ~/kaoqysms/data
du -sh ~/kaoqysms/data ~/kaoqysms/data/backups
docker system df
docker inspect -f '{{.LogPath}}' kaoqysms   # 容器日志文件位置，再 ls -lh 看大小（可能需 sudo）
```

**解决**：

- **旧备份**：`data/backups/` 默认保留最近 10 份，数据库大时占用可观。在后台「设置 → 运维与备份」删除不需要的旧备份（至少留最近一份完好的），或先把备份同步到异地再删本地旧份。
- **Docker 占用**：`docker image prune` 清理无用镜像层；`docker system prune` 会删更多（停止的容器、未用网络等），执行前看清提示，不要加 `--volumes`，以免误删数据卷。
- **容器日志**：新版已配置 json-file 轮转（10 MB × 3 份）；若旧容器日志已涨到很大，更新后重建容器即按轮转生效：

  ```bash
  cd ~/kaoqysms
  docker compose up -d --force-recreate
  ```

- **扩容 / 迁移**：数据盘长期高于 80% 就扩容，或按[部署指南](DEPLOY.md)第 3 节把 `data/` 迁到大盘。腾出空间后 `docker compose up -d`，确认健康检查 200，并检查数据库完整性（第 4 节命令）——写满瞬间可能有未完成写入。

## 6. 短信不更新

**症状**：新短信长时间不入库，手动刷新也没用或提示冷却。

**排查**：

```bash
cd ~/kaoqysms
docker compose logs --tail=300 | grep -iE '轮询|冷却|429|cooldown|上游'
docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' kaoqysms | grep -i scheduler
curl -i http://127.0.0.1:8000/api/public/health
```

再看后台：自检面板的调度器状态、概览的下一轮扫描时间、「设置 → 上游插件」的冷却剩余、账号池里对应账号的登录 / 代理状态。

**解决**：按原因对号入座——

- **调度器被关**：环境变量 `KAOQYSMS_DISABLE_SCHEDULER=1` 时不抓新短信。去掉该变量（改 `docker-compose.yml` 后 `docker compose up -d`）恢复。
- **上游限流冷却**：上游返回 429 后会进入全局冷却（最长 1 小时），冷却期内轮询跳过、手动刷新提示「上游限流冷却中」。等冷却结束自动恢复；频繁手动刷新只会加重限流。确需立即恢复可在「设置 → 上游插件」清除冷却，但上游仍在限流时会再次触发。
- **公开号码**：公开号码不进后台轮询，访客访问时才刷新且有冷却间隔，看起来"不更新"多属正常；私有号码才由调度器按 25–45 秒（可调，空轮询会退避）轮询。
- **账号 / 代理失效**：账号登录过期、代理不可达或认证失败时该账号的号码抓不到短信，且不会自动回退直连。去账号池重新登录、检查代理绑定；确认从容器内部能访问代理主机（容器的 `localhost` 不是宿主机）。
- **号码本身**：已到期、已释放或归属变更的号码不再轮询；先在号码页确认状态与归属。

## 7. 登录进不去

**症状**：管理员或站点用户登录失败、登录后立刻被踢回登录页、提示尝试过多。

**排查**：

```bash
cd ~/kaoqysms
docker compose logs --tail=200 | grep -iE 'login|auth|429'
curl -i http://127.0.0.1:8000/api/public/health   # 先确认服务本身活着
```

**解决**：

- **尝试次数过多**：管理员连续失败 5 次锁定 15 分钟（记在数据库里，重启容器不清零）；同一 IP 失败过于频繁会返回 429。等锁定结束再用正确密码登录，不要继续试错延长等待。
- **登录后立刻掉线**：多为 Cookie 没存住。HTTPS 部署应设 `COOKIE_SECURE=true`；反过来，若设了 `COOKIE_SECURE=true` 却用 `http://` 直连访问，浏览器不会保存 Cookie——改用 HTTPS 域名访问，或直连调试时把该变量改回 `false` 后 `docker compose up -d`。同时清掉该站点旧 Cookie 或用无痕窗口重试，确认浏览器与服务器时间无大偏差。
- **管理员密码忘记**：没有自助找回。先一键备份，再在容器内直接重置（密码交互输入，不进 shell 历史；同时解除锁定）：

  ```bash
  curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/backup.sh | bash
  docker exec -it kaoqysms python -c "
  import getpass, sqlite3
  from backend.app.security import hash_password
  user = input('管理员用户名: ')
  pwd = getpass.getpass('新密码: ')
  assert pwd == getpass.getpass('再输一次: ') and len(pwd) >= 8
  c = sqlite3.connect('/data/kaoqysms.db')
  n = c.execute('UPDATE admin_users SET password_hash=?, failed_count=0, locked_until=NULL WHERE username=?', (hash_password(pwd), user)).rowcount
  c.commit(); print('已更新' if n else '未找到该管理员')
  "
  ```

- **站点用户**：与管理员账号是两套体系，管理员密码不能登站点用户入口（`/login`），反之亦然；NodeLoc OAuth 登录异常见第 8 节。

## 8. 反向代理后 IP 不对 / 回调失败

**症状**：后台看到的访问 IP 全是 `127.0.0.1` 或 Docker 网关地址、限流误伤所有人；NodeLoc OAuth 回调报地址不匹配；经域名登录掉线。

**排查**：

```bash
cd ~/kaoqysms
docker inspect -f '{{range .NetworkSettings.Networks}}{{.Gateway}}{{end}}' kaoqysms   # 容器看到的网关地址
grep -nE 'FORWARDED_ALLOW_IPS|COOKIE_SECURE' docker-compose.yml
curl -i https://你的域名/api/public/health    # 经反代是否通
curl -i http://127.0.0.1:8000/api/public/health   # 直连是否通（区分反代与应用问题）
```

**解决**：

- **真实 IP**：应用默认不信任转发头。把 `FORWARDED_ALLOW_IPS` 设为 Uvicorn 实际看到的可信代理对端地址或 CIDR（反代在宿主机、经端口映射进来时，通常是上面查到的 Docker 网关地址），多个值逗号分隔，**不要设 `*`**；改完 `docker compose up -d`。同时确保反代传递 `X-Forwarded-For` / `X-Forwarded-Proto` / `Host`（Caddy 默认传递；Nginx 需 `proxy_set_header` 逐项设置）。
- **OAuth 回调**：NodeLoc 应用登记的回调、后台「设置 → NodeLoc 登录」填写的回调、实际访问域名三者必须完全一致，形如 `https://你的域名/api/site/oauth/nodeloc/callback`。自动推导不一致时在后台直接填固定回调地址，并确认反代正确传递 `X-Forwarded-Proto` 与 `Host`。
- **登录掉线**：HTTPS 反代下设 `COOKIE_SECURE=true`；不要混用 `http://IP:8000` 与 `https://域名` 两个入口登录，Cookie 不互通。
- **安全**：反代部署时应用端口只应被反代访问（如只绑定 `127.0.0.1:8000`），不要把 8000 直接暴露公网绕过 HTTPS。

## 9. 升级失败回滚

**症状**：跑完 `update.sh` 后健康检查不过、页面报错、新版功能异常。

**排查**（先留证据，不要反复重跑更新）：

```bash
cd ~/kaoqysms
docker compose ps
docker compose logs --tail=300
ls -lt data/backups/ | head    # 更新前自动备份与一键备份都在这里
```

**解决**：

1. **先回退镜像**：钉回升级前的旧版本重跑更新脚本（它会先在线备份现状，再拉旧镜像重启）：

   ```bash
   curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/update.sh | KAOQYSMS_TAG=旧版本号 bash
   curl -i http://127.0.0.1:8000/api/public/health
   ```

   多数情况数据未被新版改动到不兼容，回退镜像即可恢复。
2. **旧版起不来（新版已迁移数据）**：再一键恢复升级前的那份备份（与旧版成对；恢复前会自动备份现状，恢复后自动健康检查）：

   ```bash
   curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/restore.sh | bash
   ```

   注意：恢复到升级前备份会丢弃升级之后产生的新数据（短信、订单、注册用户等）。
3. **脚本不可用时手工回退**：改 `docker-compose.yml` 里 `image:` 的 tag 为旧版本，`docker compose pull && docker compose up -d`；数据仍不兼容时按第 4 节手工方式停容器、换回备份的数据库与 `instance.json` 再启动。

回滚成功后先做一次一键备份，再带着日志排查新版失败原因，不要直接再次升级。
