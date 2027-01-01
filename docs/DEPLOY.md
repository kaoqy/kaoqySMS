# 部署与升级

## 1. 从源码启动

解压源码后，在目录中运行：

```bash
docker build -t kaoqysms:0.3.2 .
docker run -d --name kaoqysms --restart unless-stopped \
  -p 127.0.0.1:8000:8000 -v "$PWD/data:/data" kaoqysms:0.3.2
```

打开 `/setup` 创建管理员。首次启动会生成 `data/instance.json`，包含 JWT 和字段加密密钥；重启或升级需复用同一份文件。数据库为 `data/kaoqysms.db`，请限制该目录的访问权限。

若使用仓库的 `docker-compose.yml`，可将其中 `image:` 改为刚构建的 `kaoqysms:0.3.2` 后执行 `docker compose up -d`。如果 GHCR 版已由维护者发布，则保留 GHCR 地址、按需先 `docker login ghcr.io` 后启动；收到源码 ZIP 不代表镜像已发布。

容器从运行依赖安装 `httpx[socks]`（包含 `socksio`）和时区数据。部署 SOCKS5 时确认**从容器内部**能访问代理主机；容器的 `localhost` 不等于宿主机。只绑定可信代理；绑定停用、失效或认证失败时，不会自动回退直连。该代理只用于绑定账号的 KiteSim 请求，Telegram 与邮箱不走该账号代理。

## 2. 反向代理

Caddy 示例：

```caddyfile
sms.example.com {
    reverse_proxy 127.0.0.1:8000
}
```

默认不信任转发头。使用反代时，将 `FORWARDED_ALLOW_IPS` 设置为 Uvicorn 实际看到的可信代理对端地址或 CIDR；多个值用逗号分隔，不要设为 `*`。建议让应用端口只被反代访问。HTTPS 部署请把 `COOKIE_SECURE=true` 传入容器。浏览器写操作应同源；需要明确允许的跨源调用时，评估 Cookie 安全后配置 `ALLOWED_ORIGINS`，不要使用通配来源。

## 3. 备份与迁移

**数据库与实例密钥必须成对备份、成对恢复。** `data/kaoqysms.db` 是 SQLite 数据库，`data/instance.json` 含 JWT 与字段加密密钥；只恢复库不恢复密钥（或混用不同快照的库与密钥），历史加密字段将无法解密。备份存放在 `data/backups/`，与数据库同盘，重要备份请再复制一份到异地或异盘。

首选一键备份 / 恢复（自动检测安装位置，检测不到时加 `KAOQYSMS_DIR=/你的/安装目录`）：

```bash
# 一键备份：在线一致备份（不停机）+ instance.json 副本，保留最近 10 份
curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/backup.sh | bash

# 一键恢复：按提示选择备份（或 bash -s -- <备份db路径> 直接指定）；
# 恢复前自动备份当前数据，恢复后自动健康检查；无交互终端时加 KAOQYSMS_YES=1
curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/restore.sh | bash
```

也可以在管理后台「设置 → 运维与备份」在线创建、下载、删除备份；同一面板可自检版本、数据库、磁盘、调度器与最近备份。备份含密钥，下载后妥善保管，不要公开分享。`update.sh` 更新前同样会做在线一致备份（保留最近 5 份）。

迁移到新机器：新机先按一键安装装好（不要急着初始化），把旧机 `data/backups/` 里的备份复制到新机安装目录的 `data/backups/`，再运行 `restore.sh` 选择该备份；恢复后健康检查通过再切流量 / 改反代。也可以整目录迁移：停旧容器后把整个 `data/`（含 `kaoqysms.db`、`instance.json`、`backups/` 及可能存在的 WAL 文件）复制到新机安装目录，再 `docker compose up -d`。

手工兜底（脚本不可用时）：停机复制整个 `data/` 最稳妥；不能停机时用 SQLite 官方备份接口抓一致快照，再单独复制 `instance.json`，两者放同一处保管：

```bash
cd ~/kaoqysms
docker exec kaoqysms python -c 'import sqlite3; src=sqlite3.connect("/data/kaoqysms.db"); dst=sqlite3.connect("/data/backups/manual.db"); src.backup(dst); dst.close(); src.close()'
cp data/instance.json data/backups/instance.json.manual
ls -lh data/backups/
```

已有 `instance.json` 若损坏或缺少密钥，应用会拒绝覆盖并启动失败，以免旧加密数据永久不可读；请恢复备份再启动，不要直接删除该文件（处理办法见[故障排查](TROUBLESHOOTING.md)）。确认备份完整后，GHCR 版执行 `docker compose pull && docker compose up -d`；本地源码版以原有 `data/` 挂载目录重新构建并启动。


首次启动会创建 `site_users`、`redeem_codes`、`user_redemptions`、`proxies`、`telegram_bindings`、`telegram_challenges` 和 `telegram_reports` 表。对存量 SQLite，应用会在启动事务里检查并补齐 `accounts.proxy_id`、`numbers.owner_user_id`、`sms.owner_user_id`、`sms.owner_pushed_at`、`sms.was_public` 与索引；不重写原列类型，不需要手工 SQL。旧数据仍无站点归属和代理，短信不会回填给站点用户。建议以**升级前**的整套备份回滚，不混用不同快照的库与密钥。

## 4. Telegram

1. 管理员创建一个本部署专用的 Telegram Bot；到「管理后台 → 设置」填写它的 Bot Token、可选的机器人用户名（不带 `@`），开启总开关。凭据不可放入源码；在设置页新写入的 Token 加密存库，已有明文配置可重新保存同一 Token 转为密文。
2. 用户先在 Telegram 启动该 Bot，在「我的后台 → Telegram 设置」输入自己的**正整数私聊 Chat ID**。回填 Bot 发来的 8 位码完成绑定，验证码 10 分钟失效。不要把绑定码告诉他人；切换为另一个 Bot 后需要重新验证。
3. 管理员可另填接收 Chat ID，开日报（每天 09:00 上海时间，汇总前一天）或在私有号码清单填写接收 `#ID`。日报仅统计，不包含号码或短信正文；空名单不发送管理员短信。请只用可信会话，选入已兑换号码会使其新短信也发送到管理员指定会话。
4. 公开号码不推送；已公开过的短信也不补发。用户只接收归属后新入库、且发送时间可确认在归属之后的短信。未绑定或发送失败时，短信仍可在站点查看；不自动重放已尝试的消息。

无必填的新环境变量。若用环境部署，共用 Bot 可配置 `TG_ENABLED`、`TG_BOT_TOKEN`、`TG_BOT_USERNAME`、`TG_CHAT_ID`、`TG_DAILY_REPORT` 和 `TG_SMS_NUMBER_IDS`（JSON 整数数组，例如 `[12,34]`）；后台保存值优先。旧 `TG_ON_*` 不再控制通知。

## 5. NodeLoc OAuth2 / OIDC

1. 在 [NodeLoc 开放登录](https://www.nodeloc.com/oauth/apps) 创建应用，登记与部署完全一致的回调地址，例如 `https://sms.example.com/api/site/oauth/nodeloc/callback`。只申请 `openid profile`，需要同步邮箱时再加 `email`。
2. 管理员进入「后台 → 设置 → NodeLoc 登录」，填写 Issuer（通常 `https://www.nodeloc.com`）、Client ID、Client Secret（保存后只显示脱敏值）、Scopes 和回调地址。启用后，`/login` 会出现 NodeLoc 登录入口。
3. 第一次 OAuth 登录会按 `iss` + `sub` 建立站点用户，并同步 `preferred_username`、已验证邮箱和头像。用户必须先在 `/set-password` 设置本站密码，之后才能访问号码、短信和 Telegram 设置。已设置密码的站点用户不会被强制改密。
4. 如果使用反向代理，必须把实际外部域名作为回调地址，并正确传递 `X-Forwarded-Proto`/`Host`；后台也可以直接填写固定回调地址，避免自动推导不一致。OAuth 的 Client Secret、state、PKCE verifier 和 ID Token 都只在服务端处理。
5. 回滚或长期停用 OAuth 时，关闭启用开关即可；已有用户和密码登录保留。不要删除 `oauth_states` 表，除非确认没有正在进行的登录。
6. 「注册限制」中的每日/每小时上限默认 0（不限制）。每日按上海自然日、每小时为最近 60 分钟滚动窗口；达到上限的注册请求返回 429 `REGISTRATION_LIMIT`。这些限制只影响新站点注册，不影响管理员登录或已有用户。

## 6. 运行与健康检查

运行一个应用实例、一个 Uvicorn worker。短信调度、按 IP 限流、推送互斥与读缓存都按这一部署方式设计；不要并列运行旧实例或多 worker 共用数据卷。

`GET /api/public/health` 是容器健康探针：正常返回 200，数据库不可用返回 503。外部监控直接探这个地址即可（经反代时探对外域名）：

```bash
curl -i http://127.0.0.1:8000/api/public/health
docker compose ps            # STATUS 里 (healthy) / (unhealthy)
docker compose logs -f --tail=200
```

管理后台「设置 → 运维与备份」的自检面板汇总版本、数据库、磁盘、调度器与最近备份状态；后台概览可查看短信下一轮扫描时间、日报计划等。若设置 `KAOQYSMS_DISABLE_SCHEDULER=1`，公开和私有页面仍可查询已入库数据，但不会抓新短信或发送日报，自检面板的调度器项也会显示为停用。

Docker 日志已配置 json-file 轮转（单文件 10 MB、保留 3 份，约 30 MB 上限），无需手工清理；旧安装更新并重建容器（`docker compose up -d`）后生效。查看日志用 `docker compose logs`，不要直接改 Docker 的日志文件。

磁盘监控建议：数据库与备份同在 `data/`，磁盘写满会导致数据库写入失败、健康检查 503。给数据盘留足余量（建议使用率长期低于 80%），定期看自检面板的磁盘项，或在宿主机巡检：

```bash
df -h ~/kaoqysms/data        # 数据盘剩余空间
du -sh ~/kaoqysms/data ~/kaoqysms/data/backups
docker system df             # 镜像 / 容器 / 日志等 Docker 占用
```

备份默认保留最近 10 份，单份大小约等于数据库大小；数据库较大时按此估算 `backups/` 占用。建议再加一条定期备份（如每周跑一次 `backup.sh`）并把备份同步到异地；具体故障处理见[故障排查](TROUBLESHOOTING.md)。
