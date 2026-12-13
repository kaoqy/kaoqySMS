# kaoqySMS · 信号簿

[部署指南](docs/DEPLOY.md) · [API 文档](docs/API.md) · [v0.1.6 发行说明](docs/releases/v0.1.6.md)

自托管的号码管理与短信收件箱。只管理你有权使用、合法购买的号码；仅向获授权的站点用户分配号码。**公开是逐号开启的**，公开后访客无需登录即可看短信。不要公开包含个人信息或敏感验证码的号码，也不要用于规避第三方平台的风控或条款。

## 界面截图

以下为 v0.1.6 的实际页面截图，号码、短信和账号均为演示数据。

### 号码兑换

兑换目录不显示 KiteSim 的真实到期时间；兑换后的使用期按兑换码时长从兑换时开始计算。

![号码兑换：卡片目录、脱敏号码与按月计费](docs/screenshots/v0.1.6/exchange.jpg)

### Agent 接入

在用户中心创建带号码范围的 API Key，把 MCP 端点交给 Agent；刷新受速率限制，并会重排该号码的后台轮询。

![API / MCP 接入：端点、Key 范围与客户端配置](docs/screenshots/v0.1.6/me-api.jpg)

### 管理后台

号码清单把上游服务期和用户使用期分列，并标出需要去 KiteSim 真实续费的号码；详情页可调整使用期或收回号码。

| 号码清单：双有效期与真实续费提醒 | 号码详情：站点使用期 |
| --- | --- |
| ![管理后台号码清单](docs/screenshots/v0.1.6/admin-numbers.jpg) | ![号码详情：上游服务期与站点使用期分开](docs/screenshots/v0.1.6/admin-number-detail.jpg) |

<details>
<summary>查看手机工作台与站点用户详情</summary>

用户工作台只展示站点使用期、续期入口与服务状态；管理端站点用户详情汇总持有号码、API Key 和账号操作。

![手机工作台：使用期、续期与服务状态](docs/screenshots/v0.1.6/me-numbers-mobile.jpg)

![站点用户详情：持有号码、API Key 与强制下线](docs/screenshots/v0.1.6/admin-site-user.jpg)

</details>

## v0.1.6 更新

- **两条有效期各归其位**：`KiteSim` 的真实到期时间只出现在管理后台；站点用户看到的是兑换/续期得到的「使用期」，按兑换码时长从兑换时开始计算。前台可兑换库存仍只展示真实剩余大于 30 天的号码，但页面不再显示任何上游日期。
- **用户续期与真实续费提醒**：用户可在「我的号码」用新的兑换码续期，只延长本站使用期。管理员号码清单会标出使用期已超过上游服务期的号码，每天 09:10 汇总提醒，用户续期时也会即时推送 Telegram；真实续费仍由管理员到 KiteSim 完成。
- **MCP / Agent 接入**：用户中心新增「API / MCP」，可创建带号码范围的 API Key（全部或指定号码）。MCP 端点 `/api/mcp` 支持 `list_numbers`、`list_messages`、`get_latest_code`、`wait_for_code`、`refresh_number`；即时刷新绕过后台轮询直接抓取一次，受每分钟与同号间隔限制，并让该号码的后台排期重新计时。
- **后台管理增强**：站点用户详情（持有号码、Key、强制下线、解除 OAuth 绑定）、号码归属/待真实续费筛选、管理员调整使用期与收回号码、API Key 总览与撤销、概览新增站点用户与待续费指标。
- **修复**：未启用 NodeLoc 登录时，空的 OAuth 字段不再阻止保存其它设置。
- **兼容 v0.1.5**：首次启动自动增加 `numbers.user_expire_at`、允许同一号码多次续期的兑换流水重建、`api_keys` 表；已分配号码一次性继承原到期时间，之后的续期与上游分开计算。

## v0.1.5 更新

- **NodeLoc 登录**：管理员在后台填写 Issuer、Client ID 和 Client Secret，站点用户可直接使用 NodeLoc OAuth2/OIDC 登录。首次登录会同步用户名与已验证邮箱，并要求设置本站密码；设置完成后才能进入用户主页、兑换号码或读取私人短信。
- **选号与商店界面**：后台「选号下单」的号码下拉改为可筛选、可键盘操作的可滚动号码台账，选中的线路与套餐层级更清楚；前台号码兑换改为响应式卡片目录，保留 Signal Desk 的纸张、墨绿与细线语言。
- **SOCKS 订阅导入**：代理页可直接粘贴 http(s) 订阅地址，服务端解析常见的 `socks5://` 行或 Base64 订阅并导入，重复线路自动跳过；代理密码仍加密保存。
- **用户与注册管理**：后台新增站点用户列表，可搜索、查看持有数量并禁用账号；可设置每日/每小时注册上限。兑换池只展示有效期大于 30 天的号码；私有号码剩余不足 30 天时在号码列表显示 `pending · 待续费`，提醒管理员及时续费。
- **兼容 v0.1.4**：原有站点密码登录、共享 Telegram Bot、兑换码、私有短信和账号代理功能继续可用；数据库升级只补表与列。

## v0.1.4 更新

- **后台错峰收取短信**：浏览和刷新只读数据库。上海时间 05:00–24:00 每轮间隔 10–30 秒，00:00–05:00 为 30–60 秒；各号码独立排期，访问只提高该号码的后台优先级。
- **目录与收件箱**：日期含年份，短信总数与最近 50 条分开显示，北美号码按实际号码分组，格式示例：`+1 (613) 490-7519`。只改变显示方式，复制仍是原始号码。
- **独立站点用户**：用户用兑换码领取管理员已付款的私有号码；兑换前隐藏末四位。兑换不会创建支付单或延长上游到期日。用户只能查看自己兑换后的短信；管理员单独管理兑换码和站点兑换订单。
- **共享 Telegram Bot**：管理员配置一次 Bot Token。用户只验证自己的私聊 Chat ID；可选给管理员推送每日汇总、指定私有号码的短信。公开号码的短信不推送。
- **账号级 SOCKS5**：受信任的代理可测试并绑定到账户；绑定失效时不回退直连。额外依赖随 Dockerfile 安装。

## 从源码 ZIP 启动

解压进入项目目录，在装有 Docker 的机器执行：

```bash
docker build -t kaoqysms:0.1.6 .
docker run -d --name kaoqysms --restart unless-stopped \
  -p 127.0.0.1:8000:8000 -v "$PWD/data:/data" kaoqysms:0.1.6
```

打开 [127.0.0.1:8000](http://127.0.0.1:8000)，按照 `/setup` 创建管理员。部署在远程服务器时，按[部署说明](docs/DEPLOY.md#2-反向代理)配置 HTTPS 和可信反代。

站点用户从 `/register` 和 `/login` 进入；启用 NodeLoc 后，`/login` 会提供 OAuth 入口，首次授权后进入 `/set-password` 设置本站密码，再进入 `/me`。登录后可在 `/shop` 兑换、在 `/me` 查看私有收件箱并绑定 Telegram。管理端入口是 `/admin`，站点账号没有管理权限。

OAuth 需要先在 [NodeLoc 开放登录](https://www.nodeloc.com/oauth/apps)登记回调地址，通常是 `https://你的域名/api/site/oauth/nodeloc/callback`，再把同一地址、Client ID 和 Secret 填入「管理后台 → 设置 → NodeLoc 登录」。不要把 Secret 写进前端或公开仓库。

## 升级提醒

从 v0.1.5 升级，**先备份 SQLite 和 `data/instance.json`**。首次启动会保留旧表和数据，自动增加用户使用期列、重建兑换流水以允许同一号码续期，并创建 API Key 表；已分配号码的使用期一次性继承原到期时间，随后两条时间轴分开计算。管理员、公开开关、兑换码、NodeLoc 配置和代理配置不变。

升级后请检查「管理后台 → 我的号码」中的「待真实续费」筛选：用户续期只延长本站使用期，不会改变 KiteSim 的真实服务期，需要管理员到上游完成续费。MCP 默认启用，可在「设置 → MCP 与接口」关闭或调整刷新限制；站点用户的 Key 只在其名下号码范围内生效。

已有 Telegram Bot Token 和管理员 Chat ID 可继续使用；真实续费提醒复用同一机器人，可在设置中关闭。未公开的号码只有在管理员备好号码、另行发放兑换码后才会被领取。

## 开发与发布

```bash
python -m pip install -r requirements-dev.txt
python -m pytest backend/tests
(cd frontend && npm ci && npm run typecheck && npm test && npm run build)
```

ZIP 包含[CI](.github/workflows/ci.yml)和[双架构镜像发布工作流](.github/workflows/docker-publish.yml)。需要正式发布时，在 `main` 对应提交打 `v0.1.6` 标签；CI 及镜像冒烟测试通过后才会更新 GHCR 与 GitHub Release。**源码 ZIP 本身不是已发布的 GHCR 镜像。**

## 许可证

[MIT](LICENSE)
