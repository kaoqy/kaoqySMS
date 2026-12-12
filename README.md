# kaoqySMS · 信号簿

[部署指南](docs/DEPLOY.md) · [API 文档](docs/API.md) · [v0.1.4 发行说明](docs/releases/v0.1.4.md)

自托管的号码管理与短信收件箱。只管理你有权使用、合法购买的号码；仅向获授权的站点用户分配号码。**公开是逐号开启的**，公开后访客无需登录即可看短信。不要公开包含个人信息或敏感验证码的号码，也不要用于规避第三方平台的风控或条款。

## 界面截图

以下为 v0.1.4 实际页面截图，号码、短信和账号均为演示数据。

### 公开号码目录

![公开号码目录：各记录显示各自的号码，北美号码用括号分隔区号](docs/screenshots/v0.1.4/public-directory.jpg)

### 号码兑换与管理

| 号码兑换（末四位隐藏） | 管理后台（公开与私有状态） |
| --- | --- |
| ![号码兑换目录](docs/screenshots/v0.1.4/exchange.jpg) | ![管理后台号码清单](docs/screenshots/v0.1.4/admin-numbers.jpg) |

<details>
<summary>查看手机短信收件箱 · 深色模式</summary>

![手机短信收件箱：号码、有效期和演示短信](docs/screenshots/v0.1.4/mobile-inbox.jpg)

</details>

## v0.1.4 更新

- **后台错峰收取短信**：浏览和刷新只读数据库。上海时间 05:00–24:00 每轮间隔 10–30 秒，00:00–05:00 为 30–60 秒；各号码独立排期，访问只提高该号码的后台优先级。
- **目录与收件箱**：日期含年份，短信总数与最近 50 条分开显示，北美号码按实际号码分组，格式示例：`+1 (613) 490-7519`。只改变显示方式，复制仍是原始号码。
- **独立站点用户**：用户用兑换码领取管理员已付款的私有号码；兑换前隐藏末四位。兑换不会创建支付单或延长上游到期日。用户只能查看自己兑换后的短信；管理员单独管理兑换码和站点兑换订单。
- **共享 Telegram Bot**：管理员配置一次 Bot Token。用户只验证自己的私聊 Chat ID；可选给管理员推送每日汇总、指定私有号码的短信。公开号码的短信不推送。
- **账号级 SOCKS5**：受信任的代理可测试并绑定到账户；绑定失效时不回退直连。额外依赖随 Dockerfile 安装。

## 从源码 ZIP 启动

解压进入项目目录，在装有 Docker 的机器执行：

```bash
docker build -t kaoqysms:0.1.4 .
docker run -d --name kaoqysms --restart unless-stopped \
  -p 127.0.0.1:8000:8000 -v "$PWD/data:/data" kaoqysms:0.1.4
```

打开 [127.0.0.1:8000](http://127.0.0.1:8000)，按照 `/setup` 创建管理员。部署在远程服务器时，按[部署说明](docs/DEPLOY.md#2-反向代理)配置 HTTPS 和可信反代。

站点用户从 `/register` 和 `/login` 进入，登录后可在 `/shop` 兑换、在 `/me` 查看私有收件箱并绑定 Telegram。管理端入口是 `/admin`，站点账号没有管理权限。

## 升级提醒

从 v0.1.3 升级，**先备份 SQLite 和 `data/instance.json`**。首次启动会保留旧表和数据，自动添加新表、可空归属/代理字段以及短信隔离字段；旧版到期时间仍按上海时间解释。已有管理员与号码公开开关不变。

已有 Telegram Bot Token 和管理员 Chat ID 可继续使用，但**旧版的全量短信和事件通知开关不再生效**。请在「管理后台 → 设置」中明确启用日报或填写要接收的私有号码 ID；用户需通过共享机器人重新验证私聊。未公开的号码只有在管理员备好号码、另行发放兑换码后才会被领取。

## 开发与发布

```bash
python -m pip install -r requirements-dev.txt
python -m pytest backend/tests
(cd frontend && npm ci && npm run typecheck && npm test && npm run build)
```

ZIP 包含[CI](.github/workflows/ci.yml)和[双架构镜像发布工作流](.github/workflows/docker-publish.yml)。需要正式发布时，在 `main` 对应提交打 `v0.1.4` 标签；CI 及镜像冒烟测试通过后才会更新 GHCR 与 GitHub Release。**源码 ZIP 本身不是已发布的 GHCR 镜像。**

## 许可证

[MIT](LICENSE)
