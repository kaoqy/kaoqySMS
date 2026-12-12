# 部署

## 0. 首次启动（不用写任何 env）

```bash
docker run -d --name kaoqysms -p 8000:8000 -v $(pwd)/data:/data \
  ghcr.io/kaoqy/kaoqysms:v0.1.0
```

打开 `http://<host>:8000` → 自动跳 `/setup`：

1. 管理员用户名 + 密码
2. temp-mail 地址 / 管理员密码 / 域名（可留空）
3. 完成即自动登录

实例密钥会自动生成在 `data/instance.json`（JWT 签名 + 字段加密），**重启后复用**，
所以不需要 `SESSION_SECRET` / `FERNET_KEY`。之后所有配置都在后台「设置」里改。

> GHCR package 默认私有：`echo <PAT> | docker login ghcr.io -u kaoqy --password-stdin`，
> 或去 Packages → kaoqysms → Settings 改成 Public。

## 1. docker compose（推荐）

```bash
git clone https://github.com/kaoqy/kaoqySMS.git && cd kaoqySMS
cp .env.example .env
# 编辑 .env：SESSION_SECRET / FERNET_KEY / ADMIN_PASSWORD / MAIL_ADMIN_PASSWORD
docker compose up -d
docker compose logs -f --tail=100
```

数据在 `./data/kaoqysms.db`（SQLite WAL）。

## 2. 反向代理（Caddy 示例）

```
sms.example.com {
    reverse_proxy 127.0.0.1:8000
}
```

启用 HTTPS 后，把 `.env` 里的 `COOKIE_SECURE=true` 打开（否则浏览器会因为 Secure 策略不发送 cookie）。

Nginx 关键片段：

```nginx
location / {
    proxy_pass http://127.0.0.1:8000;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

## 3. 备份

```bash
# SQLite 在线备份（安全，不会锁库）
docker exec kaoqysms sh -lc \
  'python -c "import sqlite3,sys; s=sqlite3.connect(\"/data/kaoqysms.db\"); \
   d=sqlite3.connect(\"/data/backup-$(date +%F).db\"); s.backup(d); d.close()"'
```

## 4. 升级

```bash
# 改 docker-compose.yml 里的 tag，或：
docker compose pull && docker compose up -d
```

数据库结构变更在 v0.1.0 用 `create_all`（只新增表，不改列）。跨大版本升级前先备份。

## 5. 多实例

v0.1.0 **不支持**多实例：限流、调度器、注册串行锁都在进程内。
需要横向扩展时要换 Redis（限流 + 分布式锁）并把调度器独立成单实例 worker。

## 6. 健康检查

```
GET /api/public/health   → {"ok": true, "data": {"status": "up", ...}}
```

Dockerfile 已内置 HEALTHCHECK（30s 间隔、20s 启动宽限）。
