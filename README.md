# kaoqySMS · 信号簿

[![CI](https://github.com/kaoqy/kaoqySMS/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/kaoqy/kaoqySMS/actions/workflows/ci.yml) [![Docker 发布](https://github.com/kaoqy/kaoqySMS/actions/workflows/docker-publish.yml/badge.svg)](https://github.com/kaoqy/kaoqySMS/actions/workflows/docker-publish.yml) [![GitHub Release](https://img.shields.io/github/v/release/kaoqy/kaoqySMS)](https://github.com/kaoqy/kaoqySMS/releases/latest)

自托管的**个人号码与短信收件箱**。管理自己注册、自己付费的号码，按需查看收到的短信，并通过 Telegram 接收通知。公开号码目录默认不展示任何号码，必须由管理员逐号开启；一旦公开，访客无需登录即可查看该号的短信。不要公开包含私人消息或验证码的号码。

| 公开号码目录 | 管理工作台 |
|---|---|
| ![号码目录](docs/screenshots/v0.1.3/public-directory.jpg) | ![管理工作台](docs/screenshots/v0.1.3/admin-overview.jpg) |

[查看手机收件箱 · 深色模式](docs/screenshots/v0.1.3/mobile-inbox.jpg)（截图均使用本地模拟数据）

## v0.1.3 有什么变化

- **信号簿 UI**：前台目录、收件箱、后台、登录和初始化重新排版，保留明暗模式，适配手机。
- **号码有效期**：前后台统一使用带时区的截止时间；剩余不足一天显示小时或分钟，区分「已过期」和「到期时间未知」。付款截止不再拿来当号码有效期。
- **刷新与限流**：前台按服务端建议刷新，默认至少 10 秒一次；遇到 429 按 `Retry-After` 等待，已读取的短信不会清空。上游限流会进入共享冷却，不自动重放写入。默认公开短信配额仍为每 IP 每分钟 6 次。

[完整变更与升级说明](docs/releases/v0.1.3.md)

## 快速开始

需要 Docker（推荐 Compose v2）。[GHCR 镜像](https://github.com/kaoqy/kaoqySMS/pkgs/container/kaoqysms)支持 `linux/amd64` 和 `linux/arm64`。正式版镜像使用 `0.1.3`（也提供 `v0.1.3`），`latest` 指向最新经验证的稳定版。

```bash
docker run -d --name kaoqysms --restart unless-stopped \
  -p 127.0.0.1:8000:8000 -v "$PWD/data:/data" \
  ghcr.io/kaoqy/kaoqysms:0.1.3
```

打开 [127.0.0.1:8000](http://127.0.0.1:8000)，按 `/setup` 向导创建管理员。邮箱接口可留空，之后到设置里填写。实例首次启动自动生成密钥，不需要先写环境变量。上例只监听本机；如果要经反向代理访问，请先读[部署说明](docs/DEPLOY.md)。如果镜像包仍受访问限制，需先 `docker login ghcr.io`，使用有权读取该包的 GitHub 凭据。

### 一键安装与更新

Linux / macOS：

```bash
# 安装
curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/v0.1.3/install.sh | KAOQYSMS_TAG=0.1.3 bash
# 更新已有的一键安装实例
curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/v0.1.3/update.sh | KAOQYSMS_TAG=0.1.3 bash
```

Windows（PowerShell）：

```powershell
$env:KAOQYSMS_TAG = "0.1.3"
irm https://raw.githubusercontent.com/kaoqy/kaoqySMS/v0.1.3/install.ps1 | iex
# 更新已有实例时改用 update.ps1
```

一键脚本默认使用 `latest`，支持通过 `KAOQYSMS_TAG` 固定版本；安装默认目录为 `~/kaoqysms`、端口为 `8000`。更新前请备份整个 `data/`，特别是 `instance.json` 和 SQLite 数据库。使用 Compose 的实例可备份后更新镜像 tag，再执行 `docker compose pull && docker compose up -d`。

## 功能

| 前台 | 后台 |
|---|---|
| 查找已公开并处于有效期内的号码 | 管理已有账号、同步已购号码 |
| 查看短信用量、到期时间和短信收件箱 | 选号、续费、管理支付订单 |
| 复制号码、短信或识别出的验证码 | 管理逐号公开状态、短信轮询、推送与审计日志 |

仅用于你本人拥有的账号和号码。不要代收、转售或共享短信；请遵守上游服务条款。

## 升级与部署边界

- **v0.1.2 → v0.1.3 没有数据库迁移**。存量号码若缺有效期，可在「账号池」重新同步；数据库和实例密钥不要删除。
- 镜像默认不信任客户端转发头。反代环境按[部署指南](docs/DEPLOY.md#2-反向代理caddy-示例)设置 `FORWARDED_ALLOW_IPS` 为实际可信代理的 IP/CIDR，直连留空。
- 限流、刷新合并和调度都在单实例内，当前不支持多个应用实例共享同一数据库。

## 开发与发布

```bash
python -m pip install -r requirements-dev.txt
python -m pytest backend/tests -q
(cd frontend && npm ci && npm run typecheck && npm test && npm run build)
docker build -t kaoqysms:local .
```

[CI](.github/workflows/ci.yml)检查 Python 和 Vue。正式版本将匹配代码版本的 `vX.Y.Z` tag 推到仓库；[发布工作流](.github/workflows/docker-publish.yml)先运行 CI，再构建、验证两种架构的镜像。只有两个架构都通过容器健康检查，才合并 GHCR 镜像、更新稳定标签并创建 GitHub Release。可在 Actions 里对指定 tag 重跑；普通 `main` 提交不覆盖 `latest`。

[API 契约](docs/API.md) · [部署指南](docs/DEPLOY.md) · [历史版本](https://github.com/kaoqy/kaoqySMS/releases)

MIT © 2026 kaoqy
