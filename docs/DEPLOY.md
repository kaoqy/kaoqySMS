# 部署

## 0. 首次启动（不用写任何 env）

```bash
docker run -d --name kaoqysms -p 8000:8000 -v $(pwd)/data:/data \
  ghcr.io/kaoqy/kaoqysms:0.1.3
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
# 已发布镜像可用时：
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

v0.1.3 默认**不信任转发头**。直连无需配置；在反向代理后部署时，把 `FORWARDED_ALLOW_IPS` 设置为 Uvicorn 实际看到的可信代理对端 IP（多个地址用逗号分隔，也接受 CIDR）。仓库中的 Compose 会传入这个变量；自行维护的 Compose 需要在服务的 `environment` 里加上，`docker run` 可用 `-e`。不要设为 `*`，也不要信任普通客户端可直连的网段；尽量只让反代访问应用端口。

HTTPS 反代可另外把 `COOKIE_SECURE=true` 作为容器环境变量传入，使会话 Cookie 仅经 HTTPS 发送。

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

v0.1.3 仍以**单进程、单实例**部署为前提：限流、缓存、调度器、注册串行锁都在进程内。
需要横向扩展时要换 Redis（限流 + 分布式锁）并把调度器独立成单实例 worker。

## 6. 健康检查

```
GET /api/public/health   → {"ok": true, "data": {"status": "up", ...}}
```

Dockerfile 已内置 HEALTHCHECK（30s 间隔、20s 启动宽限）。
