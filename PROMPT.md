# kaoqySMS — 项目规范（v0.1.9 增补）

> 下列增补是 v0.1.9 的当前规范；后文为历史 v0.1.0 基线，冲突时以增补、[API](docs/API.md)和[部署指南](docs/DEPLOY.md)为准。不得把发放自有号码理解成绕过上游规则、代收或转售。

## v0.1.9 增补

- **私有轮询固定区间**：后台只轮询 `is_public=false` 且已分配的私有号码；每个号码独立计时，统一随机 `sms_poll_min`–`sms_poll_max`（默认 25–45 秒），不再使用峰谷或空闲放宽。公开开关变化时同步清理排期与公开快照。
- **短信批量去重**：抓取一批短信时先用一次 `IN` 查询取回已有 `remote_id`，再在内存中过滤，禁止逐条查询数据库。
- **账号代理**：`AccountCreate`/`RegisterIn` 支持 `proxy_id`；注册任务与手动添加创建的账号直接绑定代理。账号列表返回 `numbers_count`/`proxy_name` 并支持 `has_numbers` 过滤；选号页自动排除持有号码的账号。
- **Cloudflare 旋转门**：`cf_turnstile_enabled/site_key/secret` 设置，站点登录/注册携带 `turnstile_token` 并由服务端 `siteverify` 校验；未启用不影响现有流程。Secret 属于 SECRET_KEYS。
- **后台概览**：`/api/admin/stats` 需提供今日短信/查询/新用户/兑换、账号状态、空账号、7 天内到期与旋转门开关。

## v0.1.8 增补

- **公开号码纯缓存**：公开收件箱接口不得同步访问上游。请求立即返回内存快照；仅当距上次尝试超过 `public_refresh_interval`（默认 40 秒，最低 30）且无在途查询时，启动后台线程查询一次。成功后整体替换快照，失败保留旧快照。公开前台不得显示刷新按钮、自动刷新或倒计时。
- **OAuth 对外地址**：回调依次使用显式 `nodeloc_oauth_redirect_uri`、`public_base_url`、同主机 `Origin/Referer`、`Forwarded`、`X-Forwarded-Proto/Host`、TLS 提示、`request.base_url`；公网域名无头时按 https 生成。`/api/site/oauth/nodeloc/status` 返回 `callback_url` 供设置页核对。

## v0.1.7 增补

- **公开号码按需刷新**：`is_public=True` 且未分配的号码不得进入后台轮询队列。公开短信接口在访客请求时按 `public_refresh_interval`（默认 40 秒，最低 40）最多查询一次上游；间隔内或查询进行中返回已入库缓存，并保证并发不重复查询。`numbers.poll_count` 记录累计上游查询次数。
- **私有号码密度**：后台只轮询 `owner_user_id IS NOT NULL` 的号码。高密度窗口 `sms_dense_start`–`sms_dense_end`（默认 6–23 点）使用 `sms_dense_min`–`sms_dense_max`（25–40 秒），其余时间使用 `sms_sparse_min`–`sms_sparse_max`（35–60 秒）；连续 `sms_idle_after` 轮没有新短信后按 `sms_idle_factor` 放宽，最高到窗口上限的倍数。
- **代理**：`proxies.scheme` 支持 `socks5`/`http`/`https`。订阅导入必须解析机场常见格式（Clash YAML `proxies:`、Base64 URI 列表、纯文本），导入 SOCKS5 与 HTTP(S)，跳过并统计 ss/vmess/trojan 等不支持的协议。
- **前台**：`GET /api/site/available-numbers` 免登录；`/shop` 可匿名浏览，兑换时才要求登录。公开目录在登录且持有私有号码时单列「我的私有号码」分组。
- **OAuth 回调**：新增 `public_base_url`（站点公开地址），回调地址按“显式 redirect_uri → public_base_url → X-Forwarded-Proto/Host → request.base_url”生成，修复反代后的回调不符。

## v0.1.6 增补

- **双有效期**：`numbers.expire_at` 是 KiteSim 真实服务期，只允许出现在管理端接口与页面；`numbers.user_expire_at` 是站点用户按月计费的使用期，兑换时按兑换码 `duration_days` 从兑换时刻开始计算，续期时从「现在/原使用期较晚者」累加。前台 API（库存、我的号码、兑换结果、兑换记录、MCP）不得返回上游到期时间；库存筛选仍要求上游剩余大于 30 天。
- **续期与提醒**：`POST /api/site/my/numbers/{id}/renew` 使用兑换码延长使用期，要求号码归属当前用户且上游仍生效；同一用户、号码、兑换码重放不重复扣次数。用户使用期超过上游服务期（或上游已到期）时，管理端 `needs_upstream_renewal=true`，并触发 Telegram 即时提醒与每日 09:10 汇总；用户续期从不自动到上游下单。
- **MCP / API Key**：用户可创建 `ksms_` Key，仅哈希入库，绑定创建者与号码范围（`number_ids=null` 表示全部）。`/api/mcp` 使用 Bearer 或 `X-API-Key`，实现 MCP Streamable HTTP 的 `initialize`、`tools/list`、`tools/call`，工具只能读取授权号码与归属期短信，返回站点使用期而非上游日期。Key 撤销/过期/用户禁用后立即 401。
- **即时刷新**：MCP 或前台刷新绕过后台轮询直接调用一次短信抓取，受 Key 维度与号码维度限流，并共享上游节流；完成后让该号码的后台轮询从当前时刻重新排期。`PollPlan` 的共享状态必须线程安全。
- **后台管理**：站点用户详情与强制下线/解绑 OAuth，号码归属与待真实续费筛选，管理员调整使用期与收回号码，API Key 总览与撤销；概览展示站点用户、Key 与待续费数量。
- **OAuth 可选配置**：未启用 `nodeloc_oauth_enabled` 时，空的 Issuer/Scopes/Client ID/Secret 不得阻止保存其它设置；显式启用时仍要求完整凭据。

## v0.1.5 增补

- **NodeLoc OAuth2/OIDC**：管理员配置 `nodeloc_oauth_*`（Issuer、Client ID、Secret、Scopes、回调）。授权码登录使用一次性 state/nonce/PKCE，服务端验证 ID Token 的 RS256 签名、issuer、audience、有效期和 nonce；从 userinfo 同步用户名、已验证邮箱与头像。新用户 `password_set=false`，必须先完成 `/set-password` 才能访问号码、短信和 Telegram；已验证邮箱可关联已有本地账号，但不覆盖原密码。
- **选号与商店**：后台选号改为可筛选的号码台账，展示价格、套餐可用性并避免原生下拉覆盖；前台兑换页为响应式卡片目录，保留 Signal Desk 令牌。
- **SOCKS 订阅**：`POST /api/admin/proxies/subscription` 接受 HTTP(S) 订阅 URL，解析 `socks5://`、`host:port[:user:pass]` 或 Base64；重复线路跳过，凭据加密，不返回 Secret。
- **注册与用户管理**：`site_register_daily_limit` / `site_register_hourly_limit`（0 为不限制）限制站点注册；新增管理员 `/api/admin/site-users` 列表与禁用/启用。禁用递增 `auth_version` 使会话立即失效。
- **可兑换库存**：公开/兑换池只展示到期时间大于 30 天的未分配私有号码。已分配号码剩余不足 30 天时，管理端返回 `renewal_pending` 与续费提示。

## v0.1.4 数据模型 / 接口 / 页面增补

- **数据模型**：`site_users` 独立账号和会话版本；`redeem_codes` 存短码摘要、脱敏文本、套装限制和次数；`user_redemptions` 记录兑换流水；`numbers.owner_user_id` 与 `sms.owner_user_id` 归属隔离，`sms.owner_pushed_at` 单独记录用户推送，`sms.was_public` 屏蔽曾公开的内容；`proxies` 保存经验证的代理地址和加密密码，`accounts.proxy_id` 绑定。`telegram_bindings` 保存共享 Bot 的验证私聊，`telegram_challenges` 保存短期验证码摘要，`telegram_reports` 按日期去重。旧表通过启动时的加法迁移兼容，并保留裸时间。
- **站点接口**：`/api/site/{register,login,logout,me,change-password,available-numbers,redeem}`、`/api/site/my/{numbers,redemptions}`、所属号码 `/sms` 与 `/refresh`、`/api/site/me/telegram` 及 `/bind`、`/verify`、`/test`。普通站点 Cookie 不可当作管理会话。号码只分配运营者预付的未公开有效资源，兑换不下单，只有完整授予后才可读取完整号码。旧短信不分配。
- **管理接口**：`/api/admin/redeem/redeem-codes` 批量生成 / 编辑 / 禁用，`/api/admin/site-orders` 站点流水（与支付订单分开），`/api/admin/proxies` 和账号 `/proxy` 管理。代理失效禁止回退直连。
- **页面**：`/login`、`/register`、`/shop`、`/me`，以及 `/admin/redeem-codes`、`/admin/site-orders`、`/admin/proxies`，未知页面为 NotFound。
- **调度与推送**：页面 GET、刷新操作只读本地短信（只标记高频）；后台在上海白天每轮 10–30 秒、00:00–05:00 每轮 30–60 秒，叠加号码抖动。一个共享 Telegram Bot：仅验证后的私聊接收归属期新短信，公开号码不推送；管理员可配置私有号码白名单或上海 09:00 汇总日报。

> **这份文件本身就是要交给编码 Agent 的提示词。**
> 直接整份贴给 Agent，或放进仓库根目录作为 `PROMPT.md` / `docs/SPEC.md`，
> 让 Agent 按第 17 节的「模型分工」自行拆任务执行。
>
> 一切以本文件为准。Agent 不得自行改变技术栈、目录结构、接口路径、状态机取值；
> 需要偏离时先在 `docs/DECISIONS.md` 里记 ADR，再动手。

---

## 0. 定位与合规边界（先读这一节）

本项目属于**个人自用的账号与号码资产管理工具**，合规基线如下，实现时必须原样写进 README：

1. **账号归属**：只管理运营者本人实名/实名邮箱注册的账号，密码由运营者自己持有；平台不采集、
   不分发任何第三方账号。
2. **号码来源**：所有号码通过上游官方接口购买，**真实付费**，不绕过支付、不伪造订单。
3. **短信归属**：只接收你自己购买的号码收到的短信；**不做代收、转售、共享给第三方**。
   前台公开功能默认关闭，开关是「我自己要在手机上看」的便利，不是对外服务。
4. **礼貌访问**：对上游全局限速（最小间隔 300ms、并发 ≤2、账号操作串行），
   目的是做「一个守规矩的客户端」，不是压榨对方接口。
5. **不绕过任何安全控制**：登录/注册用的是上游自己的图形验证码，运营者对自己的账号本来就有
   登录权；邮箱用的是 temp-mail 官方提供的**管理员 API**（有凭据、走鉴权），不是破解 Turnstile。
6. **不做的事**：不用于注册他人平台以规避风控、不用于伪造身份、不生成虚假账号池用于对外出售、
   不收集任何第三方的个人信息。

> 一句话：**这是「我自己的号、我自己看」的自动化面板。** 任何会超出这个边界的需求
> （比如替别人收码、把号码当商品分发）都不在 v0.1.0 范围内，也不应被实现。

## 0.1 一句话目标

**kaoqySMS**：一个自托管的「个人号码与短信收件箱面板」。

> **它管理的是运营者本人名下的账号与号码。** 平台本身不提供号码来源、不转售号码、
> 不代他人接收短信；所有账号由运营者用自己真实邮箱在自己的名下创建并付费，
> 所有号码由运营者调用上游官方接口购买。前台展示默认关闭，只在你主动开启并确认
> 「这个号码的短信属于我」之后才会对外可见。

- 访客**免登录**就能看到管理员公开出来的海外手机号，并随时点刷新查看该号码收到的短信；
- 管理员**登录后台**，可以一键自动注册 Kitesim 账号、自动选号下单拿支付宝付款 URL、付款后自动开通号码、自动抓短信；
- 支持 Telegram 推送，支持每日不定时自动重新登录保活；
- 纯 Docker 部署，镜像发布到 GitHub Container Registry，版本 `v0.1.0`，仓库 `github.com/kaoqy/kaoqySMS`。

一句话概括产品价值：**把「注册账号 → 买号 → 收码」这套人工动作，做成一个有前台的自动化服务。**

---

## 1. 角色与核心场景

### 1.1 访客（免登录）

| 场景 | 期望 |
|---|---|
| 打开首页 | 立刻看到管理员开放出来的号码卡片列表（号码、国家、到期时间、最新一条短信时间、短信条数） |
| 点某张卡片 | 进入该号码详情，展示短信列表（最新在上） |
| 点「刷新」 | 拉取该号码的最新短信（服务端带 5s 缓存，前端不再自己打上游） |
| 复制号码 | 一键复制 `+1 613xxxxxxx` |

访客**看不到**：账号邮箱、账号密码、订单号、支付链接、其它未公开的号码。

### 1.2 管理员（登录后台）

| 场景 | 期望 |
|---|---|
| 登录 | 用户名 + 密码，签发 HttpOnly cookie 的 JWT，默认 7 天 |
| 账号池 | 列表 / 详情 / 「一键注册」新账号 / 手动重新登录 / 启停 / 删除 |
| 一键注册 | 选国家与数量 → 自动建 temp-mail 邮箱 → 自动向 Kitesim 发验证码 → 自动收邮件取 6 位码 → 自动过图形验证码（OCR）→ 提交注册 → 自动登录 → 落库 |
| 选号 | 选一个账号 → 拉该账号在指定国家的可买号码（一批）→ 点「换一批」重新拉 → 勾一个 → 显示套餐（默认选 $1 试用档） |
| 下单 | 点「下单」→ 返回订单号、应付金额、**支付宝付款 URL（可点击/可复制）**、支付截止倒计时 |
| 已完成支付 | 点按钮 → 后端轮询 `payment/query` + 订单详情 → 若成功，号码进入「我的号码」栏，状态 `active` |
| 我的号码 | 列表 + 公开开关 + 点击进入看短信 + 手动刷新 + 删除/释放 |
| 短信 | 号码详情里展示全量短信（按上游 `id` 去重），可开「自动刷新」 |
| 设置 | Telegram bot token / chat_id / 各类推送开关 / 轮询间隔 / temp-mail 配置 / 修改管理员密码 |
| 保活 | 查看每个账号最近登录时间、下次保活时间、保活结果；可手动触发一次 |

---

## 2. 硬性约束（不可协商）

| 项 | 决定 |
|---|---|
| 项目名 | `kaoqySMS`（仓库目录 `kaoqySMS`，Python 包名 `kaoqysms`，镜像名 `kaoqysms`） |
| 版本 | `v0.1.0`（`pyproject.toml`、`package.json`、镜像 tag、GitHub Release 四处一致） |
| 仓库 | `github.com/kaoqy/kaoqySMS` |
| 后端 | Python 3.12 + **FastAPI** + SQLAlchemy 2.x（同步 Session）+ SQLite（默认）/ PostgreSQL（可选，同一套代码） |
| 前端 | **Vue 3 + Vite + TypeScript + Pinia + Naive UI**（移动端优先，响应式，暗色适配） |
| 调度 | APScheduler（进程内，`BackgroundScheduler`），不引入 Redis/Celery |
| OCR | 复用 `kitesim-tool` 的 `kitesim/ocr.py` + `data/model.npz`（颜色分字 + 模板最近邻） |
| Kitesim 客户端 | 复用 `kitesim-tool` 的 `kitesim/client.py`，**不要重写**，只允许在其上包一层 `KitesimService` |
| 部署 | 单镜像 = 前端静态产物 + uvicorn 同容器；`docker-compose.yml` 挂一个 volume 放 SQLite |
| 镜像 | `ghcr.io/kaoqy/kaoqysms:v0.1.0`，多架构 `linux/amd64,linux/arm64` |
| License | MIT |
| 语言 | 界面中文（预留 i18n，`zh-CN` 默认，`en-US` 可留空实现） |

---

## 3. 业务硬事实（逆向 Kitesim 得出，直接决定架构）

> 这些是**已线上实测**的事实，不是猜测。Agent 不要怀疑、不要再去验证，直接按此设计。
> 详细报文见随附的 `kitesim-tool/docs/API.md`（13 节）与 `kitesim-tool` 源码。

1. **账号 = 一个号（上游限制，非设计选择）**：一个 Kitesim 账号只要有一张**已支付且未到期**的号码卡订单，再买任何号码 + 任何套餐都会返回
   `9116 该套餐每个账号限购一次`（实测 2 套餐 × 3 号码全中，且发生在号码校验之前）。
   → 所以平台按「一个自有账号 ↔ 一个生效号码」一对一建模：想再加一个号码，就要再加一个
   **你自己名下、你自己付费**的账号；不存在「一个账号无限开号」的做法。
2. **$1 试用档每个账号只能用一次（运营者自己付费）**：CA 号码套餐
   `1958014808238002177`（`durationType=2` 季 / `durationValue=3`，`buyPrice=1.0 USD`，原价 15.8 划线）；
   另一档 `1958014854161436673`（半年 / 6，`28.8 USD`）。
   → 新账号一律优先用 $1 档，用完即失效。
3. **一个账号同时只能有一张未支付订单**：否则 `9108`。
4. **号码被别人买走**：`9105 The phone number has already been purchased`，列表是脏的，要换号重试。
5. **支付窗口**：号码卡订单 `orderExpireTime = createTime + 20 分钟`（eSIM 是 30 分钟），过期作废。
6. **`payment/create` 不幂等**：同一订单反复调会生成多个渠道单号，只以最后一次的 `payInfo` 为准。
7. **订单列表 `status` 参数不可靠**：要 `status=0..6` 全拉一遍，再用返回体里的 `orderStatus` 自己筛。
8. **付款金额两套**：`paidAmount`/`currency` 是报价（USD），`channelPayAmount`/`channelCurrency` 是渠道实收（HKD）。
   CA $1 档实收 `7.75 HKD`。
9. **短信只能轮询**：没有推送、没有 websocket；上游前端也是 5 秒轮询。
10. **`tradeInformation` 必须是紧凑 JSON**，带空格 → `0012 Failed to verify signature`。
11. **短信接口的两个参数都必填**：`orderId`（订单主键 `id`，不是 `orderNo`）+ `phoneNumber`（含国家码完整号码）。
12. **登录接口先查账号后验验证码**：账号不存在回 `1100`，可用来探测账号是否存在。

---

## 4. 系统架构

```
                        ┌──────────────────────────────┐
  访客（免登录）  ────▶  │  Nginx(可选) / uvicorn :8000 │
  管理员（cookie） ───▶  │  FastAPI                     │
                        │   ├─ /api/public/*  免鉴权    │
                        │   ├─ /api/admin/*   鉴权      │
                        │   └─ /  (SPA 静态产物)        │
                        │  APScheduler                 │
                        │   ├─ keepalive_login         │
                        │   ├─ sms_poller              │
                        │   ├─ order_watcher           │
                        │   └─ mailbox_health          │
                        │  SQLite  /data/kaoqysms.db   │
                        └───────────┬──────────────────┘
                                    │ httpx
              ┌─────────────────────┼──────────────────────┐
              ▼                     ▼                      ▼
     api.kitesim.co        temp-mail.api.kaoqy.me    api.telegram.org
     （账号/号码/支付/短信）  （建邮箱/取验证码）        （推送）
```

### 4.1 目录结构（必须照此创建）

```
kaoqySMS/
├── README.md
├── LICENSE                        MIT
├── PROMPT.md                      本文件
├── Makefile                       dev/test/build/run 快捷命令
├── pyproject.toml                 ruff + pytest + version = 0.1.0
├── requirements.txt               运行期依赖（锁版本）
├── .env.example
├── .gitignore
├── Dockerfile                     多阶段：node 构建前端 → python 运行
├── docker-compose.yml
├── .dockerignore
├── .github/
│   └── workflows/
│       ├── ci.yml                 ruff + pytest + 前端 build
│       └── docker-publish.yml     buildx 多架构 → ghcr.io/kaoqy/kaoqysms
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                FastAPI 实例、静态挂载、启动钩子
│   │   ├── config.py              pydantic-settings
│   │   ├── db.py                  engine/session/Base
│   │   ├── models.py              ORM
│   │   ├── schemas.py             pydantic I/O
│   │   ├── security.py            密码哈希、JWT、加密(Fernet)、限流
│   │   ├── deps.py                依赖注入（require_admin / get_db）
│   │   ├── routers/
│   │   │   ├── public.py
│   │   │   ├── auth.py
│   │   │   ├── accounts.py
│   │   │   ├── numbers.py
│   │   │   ├── orders.py
│   │   │   ├── sms.py
│   │   │   └── settings.py
│   │   ├── services/
│   │   │   ├── kitesim.py         包 kitesim.client → KitesimService
│   │   │   ├── mailbox.py         temp-mail 建箱 + 取码
│   │   │   ├── register.py        一键注册编排（状态机）
│   │   │   ├── order.py           下单 + 支付 URL + 查询
│   │   │   ├── sms.py             短信抓取与去重
│   │   │   ├── notify.py          Telegram 推送
│   │   │   └── keepalive.py       保活
│   │   ├── jobs.py                APScheduler 任务注册
│   │   └── vendor/
│   │       └── kitesim/           ← 从 kitesim-tool 原样拷入 client.py / ocr.py
│   ├── data/model.npz             ← 从 kitesim-tool/data 拷入（35KB）
│   ├── tests/
│   │   ├── conftest.py
│   │   ├── test_api_public.py
│   │   ├── test_api_admin.py
│   │   ├── test_register_flow.py  mock upstream
│   │   ├── test_order_flow.py     mock upstream
│   │   └── test_ocr.py            用真实验证码图断言
│   └── alembic/                   可选，v0.1.0 用 create_all 即可
├── frontend/
│   ├── package.json               version 0.1.0
│   ├── vite.config.ts             proxy /api → :8000，build → outDir ../backend/app/static
│   ├── tsconfig.json
│   ├── index.html
│   └── src/
│       ├── main.ts
│       ├── App.vue
│       ├── api/                   axios 封装 + 类型
│       ├── stores/                pinia：auth / numbers / settings
│       ├── router/
│       ├── layouts/               PublicLayout / AdminLayout
│       ├── views/
│       │   ├── public/Home.vue
│       │   ├── public/NumberDetail.vue
│       │   ├── admin/Login.vue
│       │   ├── admin/Dashboard.vue
│       │   ├── admin/Accounts.vue
│       │   ├── admin/Numbers.vue
│       │   ├── admin/NumberDetail.vue
│       │   ├── admin/Orders.vue
│       │   └── admin/Settings.vue
│       └── components/            NumberCard / SmsList / Countdown / CopyButton / StatusTag
├── docs/
│   ├── API.md                     对外 + 管理端接口说明
│   ├── UPSTREAM.md                实测的上游报文存档（Kitesim + temp-mail）
│   ├── DECISIONS.md               ADR
│   └── DEPLOY.md
└── scripts/
    ├── probe_temp_mail.py         探测 temp-mail 建箱能力（见 §9）
    ├── probe_kitesim.py           冒烟：登录/列号/套餐
    └── seed_admin.py              首次启动创建管理员
```

---

## 5. 数据模型

> 用 SQLAlchemy 声明式模型；默认 SQLite（`/data/kaoqysms.db`），时间统一存 UTC（`DateTime(timezone=True)`），
> 出参统一 ISO8601 + 时区。敏感字段加密存储（§12）。

### 5.1 `admin_users`

| 列 | 类型 | 说明 |
|---|---|---|
| id | int PK | |
| username | str unique | 默认 `admin` |
| password_hash | str | argon2id |
| totp_secret | str? | 预留 2FA |
| last_login_at | datetime? | |
| failed_count / locked_until | int / datetime? | 连续 5 次失败锁 15 分钟 |
| created_at | datetime | |

### 5.2 `mailboxes`（temp-mail 邮箱池）

| 列 | 类型 | 说明 |
|---|---|---|
| id | int PK | |
| address | str unique | `xxx@kaoqy.me` |
| jwt | str | Address JWT（加密存） |
| provider | str | `cf_temp_mail` |
| status | enum | `available` / `used` / `invalid` |
| used_by_account_id | int? FK accounts | |
| created_at / last_checked_at | datetime | |

### 5.3 `accounts`（Kitesim 账号）

| 列 | 类型 | 说明 |
|---|---|---|
| id | int PK | |
| email | str unique | 即邮箱地址 |
| password_enc | str | Fernet 加密 |
| kitesim_user_id | int? | `user/info`.id |
| token | str? | 32 位 hex（加密存） |
| token_updated_at | datetime? | |
| status | enum | `active` / `banned` / `need_relogin` / `disabled` |
| register_state | enum | `none/fetching_mail/mail_created/code_sent/code_received/signed_up/logged_in`（供「一键注册」进度展示） |
| last_error | str? | 最近一次失败原因（给后台展示） |
| balance | float? | 缓存 `user/info`.balance |
| last_login_at | datetime? | |
| next_keepalive_at | datetime? | 保活计划时间 |
| note | str? | |
| created_at / updated_at | datetime | |

约束：`email` 唯一；同一时间一个账号最多一张 `active` 号码（业务层保证，DB 加部分唯一索引可选）。

### 5.4 `numbers`（已购/待购号码）

| 列 | 类型 | 说明 |
|---|---|---|
| id | int PK | |
| account_id | int FK | |
| country_code | str | `CA` |
| phone_number | str | `16134907519`（含国家码，无 `+`） |
| phone_display | str | `+1 6134907519`（展示用，冗余） |
| order_no | str? | Kitesim `orderNo` |
| order_id | int? | Kitesim 订单主键 `id`（**取短信必须**） |
| package_id | str? | |
| status | enum | `selected/unpaid/paid/active/expired/released/refunded` |
| is_public | bool | 是否在免登录前台展示 |
| public_slug | str unique | `nanoid(12)`，前台 URL 用，防止遍历 |
| expire_at | datetime? | 上游 `expireTime` |
| sms_count | int | 冗余计数 |
| last_sms_at | datetime? | 冗余 |
| last_polled_at | datetime? | 短信/订单轮询时间 |
| created_at / updated_at | datetime | |

### 5.5 `orders`（下单与支付记录）

| 列 | 类型 | 说明 |
|---|---|---|
| id | int PK | |
| account_id | int FK | |
| number_id | int? FK numbers | |
| phone_number | str | |
| order_no | str unique | |
| order_id | int? | |
| package_id | str | |
| amount | float | 报价 USD |
| currency | str | `USD` |
| channel_amount | float? | 实收（HKD） |
| channel_currency | str? | |
| pay_method_id | int | 默认 2 = 内陆支付宝 |
| pay_url | text? | 支付宝付款 URL（GET 版） |
| pay_form_html | text? | 备用：表单 POST 版 |
| out_trans_no | str? | `payment/create`.outTransNo |
| out_trade_no | str? | 支付宝 `out_trade_no` |
| status | enum | `created/pending/paid/expired/cancelled/failed` |
| upstream_result_code | str? | `0000/P000/9997/...` |
| error_msg | str? | |
| expire_at | datetime? | 20 分钟窗口 |
| paid_at | datetime? | |
| created_at / updated_at | datetime | |

### 5.6 `sms`

| 列 | 类型 | 说明 |
|---|---|---|
| id | int PK | |
| number_id | int FK | |
| remote_id | str | 上游短信 `id`（做幂等） |
| sender | str? | `caller` |
| receiver | str? | `callee` |
| content | text | 正文 |
| code | str? | 正则抽出的验证码（4–8 位） |
| send_time | str? | 上游 `sendTime` 原样 |
| fetched_at | datetime | |
| pushed_at | datetime? | TG 推送状态 |

唯一索引：`(number_id, remote_id)`。

### 5.7 `settings`（键值）

`key TEXT PK, value JSON, updated_at`。内置键：
`tg_enabled, tg_bot_token, tg_chat_id, tg_on_sms, tg_on_order_paid, tg_on_register, tg_on_error,
mail_base, mail_admin_password, mail_domain, mail_use_admin_api,
sms_poll_interval (s, 默认 5), sms_poll_idle_interval (s, 默认 60),
order_poll_interval (s, 默认 10), order_poll_timeout (s, 默认 1800),
keepalive_enabled, keepalive_window_start (默认 02:00), keepalive_window_end (默认 06:00),
public_rate_limit (默认 6 次/分钟/IP), register_default_country (CA), register_concurrency (默认 1)`

### 5.8 `audit_logs`

`id, actor(text: admin/visitor/system), action, target_type, target_id, payload JSON, ip, created_at`。
所有写操作（注册/登录/下单/取消/公开开关/设置变更）都要落一条。

---

## 6. 状态机

### 6.1 账号

```
            ┌──────────────┐  一键注册成功   ┌──────────┐
   (new) ──▶│ register_state │──────────────▶│  active  │
            └──────────────┘                └────┬─────┘
                      │ 失败                     │ token 401 / 上游报错
                      ▼                          ▼
                 status=need_relogin       keepalive 成功 → active
                                                 │ 多次失败
                                                 ▼
                                            status=banned / disabled（人工）
```

### 6.2 号码

```
selected ──下单──▶ unpaid ──"已完成支付"且 resultCode=0000──▶ paid ──▶ active
                     │                                          │
                     │ 20 分钟超时 / 手动取消                     │ expire_at 到
                     ▼                                          ▼
                  expired                                    expired/released
```

### 6.3 订单

```
created ──▶ pending ──▶ paid
   │            │
   │            ├──▶ expired（20 分钟）
   │            └──▶ failed（0012/渠道错误）
   └──▶ cancelled（用户中途换号）
```
---

## 7. 接口设计（本系统自己的 API）

约定：

- 所有响应 `{"ok": true, "data": ...}` / `{"ok": false, "error": {"code": "...", "message": "..."}}`
- 时间 ISO8601 带时区；金额 `float` 保留 2 位；号码一律给 `phone_number`（纯数字）+ `phone_display`（`+1 ...`）
- 管理端全部走 `/api/admin/*`，鉴权 = `Cookie: kaoqysms_session=<JWT>`（HttpOnly, SameSite=Lax, Secure 可选）
- 写操作要求 `X-Requested-With: fetch`（简单 CSRF 防护）
- 错误码：`AUTH_REQUIRED(401) / AUTH_FAILED(401) / FORBIDDEN(403) / NOT_FOUND(404) / RATE_LIMITED(429) / UPSTREAM_ERROR(502) / VALIDATION(422) / CONFLICT(409)`

### 7.1 公共（免登录，限流 6 次/分钟/IP）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/public/numbers` | 公开号码列表 |
| GET | `/api/public/numbers/{slug}` | 单个号码详情 |
| GET | `/api/public/numbers/{slug}/sms?limit=50` | 短信列表（服务端 5s 缓存） |
| GET | `/api/public/health` | 存活探针 |

`GET /api/public/numbers` 响应：

```json
{
  "ok": true,
  "data": {
    "items": [
      {
        "slug": "k7Qm2xTd9aBc",
        "country_code": "CA",
        "phone_number": "16134907519",
        "phone_display": "+1 6134907519",
        "expire_at": "2027-03-11T21:17:55+08:00",
        "days_left": 90,
        "sms_count": 12,
        "last_sms_at": "2026-12-12T09:31:02+08:00",
        "label": "CA-01"
      }
    ],
    "updated_at": "2026-12-12T09:32:00+08:00"
  }
}
```

`GET /api/public/numbers/{slug}/sms` 响应（**不返回 orderId、账号、token**）：

```json
{
  "ok": true,
  "data": {
    "number": { "slug": "k7Qm2xTd9aBc", "phone_display": "+1 6134907519" },
    "items": [
      { "id": 8231, "sender": "+14165550100",
        "content": "Your Telegram code is 48213", "code": "48213",
        "send_time": "2026-12-12 09:31:02" }
    ],
    "cached": true,
    "fetched_at": "2026-12-12T09:32:00+08:00",
    "total": 1,
    "next_refresh_after": 10
  }
}
```

> v0.1.4 起冷缓存也只查本地数据库；`total` 为已入库总数。5 秒窗口内共享读结果，返回 `cached: true`。

### 7.2 认证

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/admin/login` | `{username, password}` → set-cookie |
| POST | `/api/admin/logout` | 清 cookie |
| GET | `/api/admin/me` | 当前管理员信息 |
| POST | `/api/admin/password` | `{old_password, new_password}` |

### 7.3 账号池

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/admin/accounts?page=&size=&status=&q=` | 分页列表 |
| POST | `/api/admin/accounts/register` | **一键注册**（异步任务，立即返回 task_id） |
| GET | `/api/admin/accounts/{id}` | 详情（含最近一次错误、保活记录） |
| POST | `/api/admin/accounts/{id}/relogin` | 手动重新登录 |
| PATCH | `/api/admin/accounts/{id}` | 改 note / status（enable/disable） |
| DELETE | `/api/admin/accounts/{id}` | 删除（有 active 号码时拒绝，除非 `?force=1`） |
| POST | `/api/admin/accounts/{id}/verify` | 拉 `user/info` 校验 token 是否有效 |

`POST /api/admin/accounts/register` 请求：

```json
{ "count": 1, "password": null, "invite": "", "mail_provider": "cf_temp_mail" }
```

响应（异步）：

```json
{ "ok": true, "data": { "task_id": "reg_01HQ...", "count": 1 } }
```

> 注册是长流程（建箱 → 发码 → 等邮件 → OCR → 提交 → 登录），必须**异步 + 可观测**：
> `register_state` 存在 `accounts` 行上，前端轮询 `GET /api/admin/accounts?ids=...` 或 SSE `GET /api/admin/tasks/{task_id}/stream` 看进度。

### 7.4 选号 / 下单

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/admin/accounts/{id}/available-numbers?country=CA&limit=30` | **拉一批待选号码** |
| GET | `/api/admin/number-packages?country=CA&phone=16134907519` | 该号码可买套餐 |
| POST | `/api/admin/orders` | 下单，返回支付 URL |
| GET | `/api/admin/orders?page=&size=&status=` | 订单列表 |
| GET | `/api/admin/orders/{order_no}` | 订单详情（含 pay_url / 倒计时） |
| POST | `/api/admin/orders/{order_no}/check` | 主动查支付结果（幂等） |
| POST | `/api/admin/orders/{order_no}/cancel` | 取消未支付订单 |
| GET | `/api/admin/orders/{order_no}/pay-url` | 重新生成付款 URL（会新建渠道单，旧链接作废） |

`GET .../available-numbers` 响应：

```json
{
  "ok": true,
  "data": {
    "batch_id": "b_01HQ8Z...",
    "fetched_at": "2026-12-12T09:40:00+08:00",
    "items": [
      { "phone_number": "16134907387", "phone_display": "+1 6134907387",
        "buy_price": 1.0, "packages": [
          { "id": "1958014808238002177", "buy_price": 1.0,
            "duration_type": 2, "duration_value": 3, "label": "季×3（$1 试用）",
            "recommended": true, "already_bought": false },
          { "id": "1958014854161436673", "buy_price": 28.8,
            "duration_type": 3, "duration_value": 6, "label": "半年×6",
            "recommended": false, "already_bought": false }
        ] }
    ]
  }
}
```

> 「换一批」= 前端再调一次本接口（`nocache=1`）。后端**必须每次真打上游**，因为号码池是共享资源，别人也在买。
> 若该账号已买过 $1 档，`already_bought=true`，前端自动选中另一档并提示（对应 9116）。

`POST /api/admin/orders` 请求：

```json
{ "account_id": 3, "phone_number": "16134907387",
  "country": "CA", "package_id": "1958014808238002177", "pay_method_id": 2 }
```

响应：

```json
{
  "ok": true,
  "data": {
    "order_no": "2131377262970933248",
    "order_id": 103588,
    "phone_display": "+1 6134907387",
    "paid_amount": 1.0, "currency": "USD",
    "channel_amount": 7.75, "channel_currency": "HKD",
    "pay_url": "https://api-sea-global.alipayplus.com/gateway.do?_input_charset=UTF-8&...",
    "expire_at": "2026-12-12T09:59:41+08:00",
    "status": "pending"
  }
}
```

`POST /api/admin/orders/{order_no}/check` 响应：

```json
{
  "ok": true,
  "data": {
    "status": "paid",
    "upstream": { "result_code": "0000", "result_msg": "Successful trade",
                  "pay_time": "20261211 21:15:14",
                  "trans_no": "2026121177109422" },
    "number": { "id": 12, "phone_display": "+1 6134907387",
                "status": "active", "expire_at": "2027-03-11T21:17:55+08:00",
                "is_public": false }
  }
}
```

> 「已完成支付」按钮 → 调本接口。后端逻辑见 §8.6。
> `status` 可能值：`pending / paid / expired / failed`。`pending` 时前端展示「还在处理中，请稍后再点（或等待自动轮询）」。

### 7.5 我的号码 / 短信

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/admin/numbers?page=&size=&status=&public=` | 号码列表 |
| GET | `/api/admin/numbers/{id}` | 号码详情 + 订单 + 短信预览 |
| PATCH | `/api/admin/numbers/{id}` | `{is_public, label}` 公开开关 |
| DELETE | `/api/admin/numbers/{id}` | 释放（仅 `expired/released`） |
| GET | `/api/admin/numbers/{id}/sms?limit=` | 本地已入库短信 |
| POST | `/api/admin/numbers/{id}/sms/poll` | 标记高频，交给后台轮询 |
| GET | `/api/admin/numbers/{id}/stats` | 短信条数、最后一条、最近 7 天趋势（简单聚合） |

### 7.6 设置 / 系统

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/admin/settings` | 所有设置（敏感值打码，如 bot token 只回 `1234****abcd`） |
| PUT | `/api/admin/settings` | 批量更新 `{key: value}` |
| POST | `/api/admin/settings/tg/test` | 发一条测试消息 |
| GET | `/api/admin/stats` | 账号数/号码数/短信数/今日注册/今日下单/支付成功率 |
| GET | `/api/admin/jobs` | 调度任务列表（下次执行时间、上次结果） |
| POST | `/api/admin/jobs/{job_id}/run` | 手动触发（keepalive / sms / order watcher） |
| GET | `/api/admin/audit-logs?page=` | 操作日志 |

---

## 8. Kitesim 上游契约（实现时照抄，禁止自行改写）

Base：`https://api.kitesim.co`；鉴权头 `token: <32位hex>`；响应信封 `{code,message,data}`，`code==200` 成功。
详细报文见 `kitesim-tool/docs/API.md`。

### 8.1 认证与邮件

| 用途 | 接口 |
|---|---|
| 图形验证码 | `GET /index/captcha-image-base64` → `{captchaKey, captchaImageBase64}`（**无信封**） |
| 发邮箱码 | `POST /index/send-email` `{email}` |
| 注册 | `POST /index/sign-up` `{email, pass, code, invite, captchaCode, captchaKey, deviceId}` → `data:null` |
| 登录 | `POST /index/sign-in` `{email, pass, captchaCode, captchaKey}` → `data: "<token>"` |
| 用户信息 | `GET /user/info` → `{id, passport, balance, inviteCode, ...}` |

### 8.2 号码与套餐

| 用途 | 接口 |
|---|---|
| 可买号码 | `GET /countryCode/getPhoneNumber/{country}` → `[{countryCode, phoneCode, phoneNumber, buyPrice}]` |
| 号码套餐 | `GET /package/getNumberPackageList?countryCode=CA&phoneNumber=...` → `[{id, durationType, durationValue, buyPrice, originalPrice, autoRenewPrice}]` |

`durationType`：`1=月 2=季 3=半年`。

### 8.3 下单

```
POST /userPhonePurchase/buyPhoneNumberOrder
{"countryCode":"CA","phoneNumber":"16134907519","packageId":"1958014808238002177",
 "couponId":null,"autoRenew":0,"isSelected":0,"couponType":null,"type":1,"serviceId":""}
→ {orderNo, phoneNumber, durationType, durationValue, packagePrice, autoRenewPrice,
   discountAmount, paidAmount}
```

错误：`9105` 号码已被买 → 换号；`9108` 有待支付单 → 先取消；`9116` 账号已有生效号码 → 该账号不可再买。

### 8.4 号码卡订单

| 用途 | 接口 |
|---|---|
| 订单详情（拿主键 id） | `GET /userPhonePurchase/getOrderDetail?orderNo=` → `{id, orderNo, phoneNumber, orderStatus, paidAmount, paymentTime, expireTime, channelPayAmount, channelCurrency, ...}` |
| 订单列表 | `GET /userPhonePurchase/getOrderPage?page=1&size=50&status=&phone=`（**必须** `page/size`） |
| 取消 | `GET /userPhonePurchase/deleteOrder?id=<主键id>` |

`orderStatus`：`1`=待支付，`2`=已支付/生效（实测），`6`=已取消（实测）。

### 8.5 支付

| 用途 | 接口 |
|---|---|
| 支付方式 | `GET /rechargeMethod/list/H5` → 见下表 |
| 建支付单 | `POST /payment/create` |
| 查结果 | `POST /payment/query {originalOrderNo:<outTransNo>, thirdPartyPayChannel}` |

支付方式（实测）：

| id | methodName | methodType | payWay | payChannelCode | walletType | transType |
|---|---|---|---|---|---|---|
| 1 | 账户余额 | 1 | – | – | – | – |
| 2 | 支付宝 | 2 | ALIPAY | `allinpay` | `ALIPAYCN` | `ALIPAY_H5` |
| 5 | 代币 | 5 | – | – | – | – |
| 9 | 香港支付宝 | 6 | ALIPAY | `mbpay` | `""` | `HK_ALIPAY_H5` |
| 22 | 银行卡 | 8 | – | `onlypay` | `""` | `""` |

`POST /payment/create`（号码卡）：

```json
{
  "transBusinessType": 1,
  "orderNo": "2131377262970933248",
  "amount": 1.0,
  "currency": "HKD",
  "transType": "ALIPAY_H5",
  "thirdPartyPayChannel": "allinpay",
  "returnUrl": "https://h5.kitesim.co/#/pages/successful/successful?type=number&back=/pages/order/order",
  "referUrl": "https://h5.kitesim.co",
  "paymentInstitution": "ALIPAYCN",
  "goodsDetail": "number",
  "osType": "IOS",
  "tradeInformation": "{\"business_type\":\"5\",\"other_business_type\":\"number\"}"
}
```

返回：`{returnCode:"0000", resultCode:"P000", outTransNo:"P_<orderNo>_<userId>_<rand>", payInfo:"<JSON字符串>", codeUrl:null}`

**付款 URL 生成**（必须严格照做）：

```python
pi = json.loads(pay["payInfo"])
action = pi.pop("action")          # https://api-sea-global.alipayplus.com/gateway.do?_input_charset=UTF-8
pi.pop("method", None)
pay_url = action + "&" + urllib.parse.urlencode(pi)
```

- `total_fee` / `currency` 是渠道实收（如 `7.75 HKD`），**展示给管理员看的是这个**；
- `tradeInformation` 必须 `json.dumps(..., separators=(",",":"))`，否则 `0012`。

### 8.6 「已完成支付」判定算法（后端必须照此实现）

```
POST /api/admin/orders/{order_no}/check 时的步骤：

1. 本地 orders 行；若 status == paid → 直接返回（幂等）。
2. 若 expire_at 已过且未支付 → 标记 expired，同时调上游 deleteOrder 释放号码，返回 expired。
3. 调 POST /payment/query {originalOrderNo: out_trans_no, thirdPartyPayChannel}
   a. returnCode != "0000" → status=failed，记录 returnMsg。
   b. resultCode == "0000" → 支付成功，进入 4。
   c. resultCode in {"P000","9997"} → status=pending（"处理中/结果未知"），返回 pending，让前端稍后再点，
      并要求后台 order_watcher 继续轮询。
   d. resultCode in {"9996","0029","R000","9998"} → status=failed，带人类可读原因。
4. 支付成功后：
   a. GET /userPhonePurchase/getOrderDetail?orderNo= 确认 orderStatus == 2（部分渠道回调有秒级延迟，
      若仍是 1，等 3s 重试 3 次）;
   b. 更新 orders：status=paid, paid_at, channel_amount/currency, out_trade_no, upstream_result_code;
   c. 更新或创建 numbers 行：status=active, order_id(主键), expire_at=上游 expireTime, is_public=false,
      生成 public_slug;
   d. 标记号码高频访问，下轮后台扫描后入库;
   e. 写审计日志；付款计数纳入可选日报;
   f. 返回 {status:"paid", number:{...}}。
```

### 8.7 短信

```
GET /userPhonePurchase/seePhoneNubmerSms?orderId=<订单主键id>&phoneNumber=<完整号码>
→ { "orderInfo": {...}, "noteList": [ {"id":1,"caller":"+1...","callee":"1613...",
      "content":"...","sendTime":"2026-12-11 21:40:12","createTime":"...","sign":"..."} ] }
```

- **两个参数必填**，少一个 → `500 Server Exception`；
- `orderId` 是订单**主键 id**（如 `103588`），不是 `orderNo`；
- 未支付时 `noteList` 恒为空 → 可用来判断订单是否生效；
- 没有推送/websocket，只能轮询（前端 5s）；
- `noteList` 是全量列表，按 `id` 去重入库。

### 8.8 eSIM（v0.1.0 作为可选扩展，不阻塞主线）

`GET /esimIpCountry/page` → 国家列表（共用 `categoryId=1975382302728593412`）；
`GET /esimPackage/esimPackageListByCategoryId?...`；
`POST /esimOrder/createEsimOrder`；`payment/create` 用 `transBusinessType=2` + `goodsDetail="network"`。
**v0.1.0 可以只在 `services/kitesim.py` 里留接口、UI 不暴露**，标记 `TODO(v0.2.0)`。

---

## 9. temp-mail 全自动建箱（本项目的关键难点，已实测）

目标：**不依赖人工、不依赖浏览器、不过 Turnstile**，自动创建邮箱并读取 Kitesim 验证码邮件。

### 9.1 实测结论（2026-12 对 `https://temp-mail.api.kaoqy.me` 探测）

| 探测 | 结果 | 结论 |
|---|---|---|
| `GET /api/settings`（带地址 JWT） | `200 {address, send_balance}` | 读信件必须带地址 JWT |
| `POST /api/new_address`（无凭据） | `400 人机验证检查失败` | **公开建箱被 Turnstile 挡住，不可用** |
| `GET /admin/address?limit=1` | `401 您需要提供管理员密码才能访问此页面` | 管理端接口存在，需管理员密码 |
| `POST /admin/new_address` | `401 同上` | 同上 |
| `GET /admin/user_mail` / `GET /admin/statistics` | `401 同上` | 管理域存在 |
| `GET /openapi.json` | `404` | 无 OpenAPI 文档，需按源码/实测来 |

→ **走上游官方提供的管理员接口：用管理员密码调 `/admin/*` 建箱，再拿返回的地址 JWT 走 `/api/*` 读信。**
这条路是 temp-mail 官方设计给部署者的管理能力（你部署/你有密码才可用），不是绕过 Turnstile。

### 9.2 管理员建箱（实现方案 A，首选；走官方鉴权接口）

```
POST {MAIL_BASE}/admin/new_address
Header: x-admin-auth: {MAIL_ADMIN_PASSWORD}
        Content-Type: application/json
Body:  {"name": "ksms01", "domain": "kaoqy.me", "enablePrefix": true}
```

预期返回（cloudflare_temp_email 上游实现）：

```json
{ "id": 1234, "address": "ksms01@kaoqy.me", "jwt": "<Address JWT>" }
```

**实现要求：**

1. 先写 `scripts/probe_temp_mail.py`：用 `.env` 里的 `MAIL_ADMIN_PASSWORD` 打一次 `/admin/new_address`，
   把**真实响应原文**存到 `docs/UPSTREAM.md` 的「temp-mail」节（字段名以实测为准）。
2. 若返回里**没有** `jwt`，按顺序兜底：
   a. `GET /admin/address?limit=20&offset=0&query=<address>` → 在结果里找该地址的 `id`；
   b. `GET /admin/user_mail?...` 拿信；
   c. 读信同样需要 JWT 时，用 `POST /api/address_auth`（或该版本等价的「按地址换 JWT」接口）拿到；
   d. 都不行 → 退到方案 B。
3. 请求头兼容：默认 `x-admin-auth`；若该地址一律回 401 且已在 `docs/UPSTREAM.md` 记录过，
   允许配置 `MAIL_ADMIN_HEADER`（默认 `x-admin-auth`，可改 `Authorization`），并且 `Authorization` 时自动加 `Bearer ` 前缀。
4. 建箱失败重试 3 次（指数退避 1s/3s/7s），仍失败则把 `mailboxes.status=invalid` 并报错给前端。

### 9.3 读信取验证码

```
GET {MAIL_BASE}/api/parsed_mails?limit=20&offset=0
Header: Authorization: Bearer <Address JWT>
        User-Agent: Mozilla/5.0 ...   ← 缺 UA 会 403（实测）
```

- 主题固定：`KiteSim verification code`，发件人 `notice@dm.maillinkpay.com`；
- 正文在 `text`/`html`，验证码 6 位数字，正则 `\b(\d{6})\b`；
- 轮询纪律：3s 起，指数退避封顶 10s，总超时 180s；`429` 退避重试；按 `id` 去重。
- 拿到码后立刻把 `mailboxes.status=used`，并解绑该 JWT（该地址不再复用）。

### 9.4 方案 B（兜底，v0.1.0 可不做但要留接口）

`MailboxProvider` 抽象层，允许三种实现，配置 `MAIL_PROVIDER`：

| provider | 行为 |
|---|---|
| `cf_admin_api` | 方案 A（默认） |
| `static_pool` | 从 `MAIL_STATIC_POOL`（逗号分隔的 `address:jwt`）取现成邮箱，用尽则报错 |
| `manual` | 后台手工粘贴 `address` + `jwt` 建箱（前端一个表单），用于临时救急 |

> 把这个抽象**从一开始就做出来**（`services/mailbox.py` 里 `class MailboxProvider(Protocol)`），
> 否则后续换 provider 会牵连注册流程。

### 9.5 一键注册编排（`services/register.py`）

```python
def register_one(account_row, *, password, invite="") -> None:
    # 1) 建箱
    mb = provider.create(name=f"ks{int(time.time())}", domain=settings.mail_domain)
    account_row.email = mb.address; account_row.register_state = "mail_created"; commit()

    # 2) 发码
    kite.send_email_code(mb.address)                    # POST /index/send-email
    account_row.register_state = "code_sent"; commit()

    # 3) 等邮件取码（最多 180s）
    code = provider.wait_code(mb.jwt, timeout=180)
    if not code: raise RegisterError("邮件超时")
    account_row.register_state = "code_received"; commit()

    # 4) 图形验证码 + 提交注册（最多 20 次，遇 9004 换图重试）
    for _ in range(20):
        cap, key = ocr.solve_captcha(kite.raw)          # 内部已带门控重试
        try:
            kite.sign_up(mb.address, password, code, cap, key, invite=invite,
                         device_id=f"web-{uuid4().hex[:12]}")
            break
        except ApiError as e:
            if e.code != 9004: raise
    else:
        raise RegisterError("验证码连续不通过")
    account_row.register_state = "signed_up"; commit()

    # 5) 立即登录拿 token
    token = kite.login_with_captcha(mb.address, password)   # 内部 20 次重试 + 保存
    account_row.token = encrypt(token)
    account_row.token_updated_at = now()
    account_row.status = "active"
    account_row.register_state = "logged_in"
    account_row.last_login_at = now()
    account_row.next_keepalive_at = schedule_next_keepalive()
    commit()
```

要求：
- **并发**：`register_concurrency` 默认 1（避免上游风控），任务队列串行执行；前端可一次提交 count=3，后端排队。
- **可观测**：每一步写 `register_state`，前端能显示「建邮箱中 / 等待邮件 / 验证码识别 / 提交注册 / 登录中」。
- **失败率统计**：`register_state=failed` 时把 `last_error` 写入并 TG 告警（`tg_on_error`）。
- **密码策略**：8–15 位，含大小写字母+数字+符号，形如 `Ks!{6位随机}{大写}{2位数字}`，用 `secrets` 生成，落库前加密。

---

## 10. 验证码 OCR（复用，别重写）

直接把 `kitesim-tool/kitesim/ocr.py` 与 `data/model.npz` 拷进 `backend/app/vendor/kitesim/`，只做两件事：

1. 把 `_MODEL_PATH` 改成从 `backend/data/model.npz` 读取（用 `importlib.resources` 或基于 `__file__` 定位）；
2. 暴露 `solve_captcha(client)` 供注册/登录复用（已实现：取图 → 识别 → 门控 → 失败自动重取）。

**验收标准**（写进 `tests/test_ocr.py`）：

- 用仓库里 10 张真实样本断言识别结果与人工标注一致（把样本放 `backend/tests/fixtures/captcha/*.png` + `labels.json`）；
- 断言 `read_captcha()` 对「不可信」样本返回 `weak=True`（门控不能形同虚设）；
- 连续 10 次真实登录（`@pytest.mark.live`，默认跳过）成功率 ≥ 90%。

**已知性能**：单图识别 ~30–60ms（1600 模板 × 9 位移）；不要在主线程里跑按需创建账号（本人持有）的 OCR，放到 `run_in_threadpool`。

---

## 11. 定时任务（APScheduler）

统一在 `jobs.py` 注册，`misfire_grace_time=60`，`max_instances=1`，`coalesce=True`。

### 11.1 `keepalive_login`（每日不定时保活）

目标：让每个账号的 token 始终新鲜，避免长会话被上游踢掉。

```
间隔：每天一次，时间点随机落在 [keepalive_window_start, keepalive_window_end)（默认 02:00–06:00）
抖动：每账号独立随机 minute（0-59），并叠加 0-15 分钟随机偏移
执行：对每个 status=active 的账号：
   1) 先 GET /user/info 探活
   2) 200 → 更新 last_login_at / balance，下一次时间重新随机，结束（省一次 OCR）
   3) 401（或 token 为空）→ 走完整登录：OCR 验证码 + /index/sign-in，成功则更新 token
   4) 登录失败 → 重试 2 次（间隔 5/15 分钟）；仍失败 → status=need_relogin + TG 告警
记录：accounts.next_keepalive_at、中华一条 audit_logs（actor=system）
```

实现要点：
- 用 `scheduler.add_job(func, "cron", hour=2, minute=random) `**不行**（每账号时间不同）→ 用
  `scheduler.add_job(..., "date", run_date=<next_keepalive_at>)` 逐账号排，执行完再排下一次；
- 启动时对 `next_keepalive_at is null` 的账号补排；
- 提供 `GET /api/admin/jobs` 展示每账号的下次保活时间，`POST /api/admin/accounts/{id}/relogin` 手动插队。

### 11.2 `sms_poller`（短信抓取）

策略（避免把上游打爆）：

```
热号（最近 15 分钟内被前端访问过 / 或 is_public 且被打开过）：每 sms_poll_interval（默认 5s）抓一次
温号（今天有新短信但 15 分钟没被访问）：每 sms_poll_idle_interval（默认 60s）
空闲号：按长间隔独立错峰；上方固定周期仅为旧版说明
```

- 每次抓取：`seePhoneNubmerSms(orderId, phoneNumber)`，按 `(number_id, remote_id)` 幂等入库；
- 新短信 → 更新 `numbers.sms_count/last_sms_at` → `notify.push_sms()`（若 `tg_on_sms`）；
- 任意上游错误：记录 `last_error`，指数退避，不抛出（避免 job 被杀）。

### 11.3 `order_watcher`（支付轮询）

- 每 `order_poll_interval`（默认 10s）扫 `orders.status in (created,pending)`；
- 对每单执行 §8.6 的判定；超过 `order_poll_timeout`（默认 1800s）或 20 分钟窗口 → `expired` + 尝试释放号码；
- 说明：**这是"已完成支付"按钮的自动版**，保证管理员忘了点也能自动开通。

### 11.4 `mailbox_health`

- 每天一次，对 `mailboxes.status=available` 的 JWT 打 `GET /api/settings`，401 的标记 `invalid`。

### 11.5 其它约束

- 所有 job 内部 **try/except 全包**，异常写 `audit_logs` + TG，绝不让调度器崩；
- 所有上游请求超时 15s，重试 2 次（网络错误才重试，业务错误不重试）；
- 任务执行期间用 `max_instances=1` 防止重叠；`sms_poller` 内部按号码粒度去重。

---

## 12. Telegram 推送

```
POST https://api.telegram.org/bot{token}/sendMessage
{"chat_id": "...", "text": "...", "parse_mode": "HTML", "disable_web_page_preview": true}
```

消息模板（`services/notify.py`，全部走模板函数）：

| 事件 | 模板 |
|---|---|
| 新短信 | `📩 <b>{label}</b> {phone_display}\n\n{code_block}\n\n`<i>{sender} · {send_time}</i>` |
| 验证码高亮 | 若抽出 6 位码：`🔑 验证码：<code>{code}</code>` 放最上面 |
| 订单已支付 | `✅ 支付成功\n订单 {order_no}\n号码 {phone_display}\n实付 {channel_amount} {channel_currency}` |
| 注册成功 | `🆕 账号注册成功\n{email}\nuserId {kitesim_user_id}` |
| 错误告警 | `⚠️ {module} 失败\n{error}\n时间 {ts}` |

要求：
- `content` 里的 HTML 特殊字符必须转义（`html.escape`），否则 TG 报 `can't parse entities`；
- 发送失败重试 2 次（1s/3s），仍失败只记日志；
- `pushed_at` 置位后再也不会重复推；`tg_enabled=false` 时直接跳过；
- `POST /api/admin/settings/tg/test` 发一条固定测试消息用于验证配置。
---

## 13. 安全与合规（必须实现）

| 项 | 要求 |
|---|---|
| 密码哈希 | admin 用 `argon2id`（`argon2-cffi`），禁止明文/MD5 |
| 会话 | JWT（HS256，`SESSION_SECRET` 32+ 字节）放 HttpOnly cookie，`SameSite=Lax`，`Secure` 由 `COOKIE_SECURE` 控制（反代 HTTPS 时开） |
| 登录风控 | 同 IP+用户名 5 次失败锁 15 分钟；登录成功清零；审计落库 |
| 存储加密 | Kitesim 密码、token、temp-mail JWT 一律用 Fernet（`FERNET_KEY`）加密入库，日志里禁止出现 |
| 日志脱敏 | 打印手机号用 `_mask()`（`+1 613****519`）；token 只打印前 6 位 |
| 公共接口 | 按 IP 限流（默认 6 次/分钟），`public_slug` 用 `nanoid(12)` 不可遍历；响应体**绝不**含账号/订单信息 |
| 越权 | 所有 `/api/admin/*` 除 `login` 外强制鉴权；按 id 取资源时校验归属 |
| CSRF | 写操作要求 `X-Requested-With: fetch` 且 `Origin` 命中白名单（`ALLOWED_ORIGINS`） |
| 上传/依赖 | 不引入任何 CDN 资源（离线可用）；`pip-audit`/`npm audit` 进 CI（允许失败但告警） |
| 隐私 | 平台只处理「自己购买的号码」收到的短信；README 明确写出「仅限自有账号自用」 |
| 速率 | 对 Kitesim 上游：单账号串行、全局并发 ≤ 2、每请求最小间隔 300ms |

**合规声明（写进 README 顶部）**：
> 本项目用于个人自有账号的自动化与技术研究。号码与短信仅限本人购买、本人使用；
> 不得用于绕过第三方平台的风控、按需创建账号（本人持有）他人服务、或任何侵犯他人隐私的用途。
> 使用者需自行承担合规责任。

---

## 14. 前端设计

### 14.1 页面清单

| 路由 | 页面 | 鉴权 | 关键交互 |
|---|---|---|---|
| `/` | 公共号码墙 | 否 | 卡片网格；每张卡显示号码/国家/剩余天数/最后短信时间/短信数；点刷新按钮拉最新；空态友好提示 |
| `/n/:slug` | 号码详情（公共） | 否 | 短信气泡列表（最新在上）；「刷新」按钮带 5s 冷却环；自动刷新开关；复制号码 |
| `/admin/login` | 管理员登录 | 否 | 用户名密码；错误提示；回车提交 |
| `/admin` | 概览 | 是 | 统计卡（账号/号码/短信/今日注册）；最近事件流；快捷入口 |
| `/admin/accounts` | 账号池 | 是 | 表格 + 「一键注册」弹窗（数量、密码留空则自动）；每行状态徽标 + 注册进度条 + 手动重登 |
| `/admin/orders/new` | 选号下单 | 是 | 左侧选账号 → 右侧号码网格（「换一批」按钮）→ 点号显示套餐单选（$1 档默认推荐）→ 「下单」→ 弹出支付面板 |
| `/admin/numbers` | 我的号码 | 是 | 表格：号码/账号/状态/到期/公开开关（Switch）/短信数/操作（看短信、复制、释放） |
| `/admin/numbers/:id` | 号码详情 | 是 | 短信列表 + 手动刷新 + 自动刷新（5s）+ 公开开关 + 订单信息抽屉 + 复制验证码 |
| `/admin/orders` | 订单列表 | 是 | 状态筛选；「已完成支付」按钮（pending 时显示）；查看 pay_url（复制/新窗口打开）；取消 |
| `/admin/settings` | 设置 | 是 | 分区：Telegram / temp-mail / 轮询参数 / 保活 / 修改密码；每区独立保存 + 测试按钮 |
| `/admin/logs` | 审计日志 | 是 | 分页表格 |

### 14.2 选号下单页的状态机（前端）

```
[idle] --选账号--> [loading_numbers] --有数据--> [numbers_ready]
                        │                            │
                        └--空/失败--> [empty]         ├--点「换一批」--> [loading_numbers]
                                                     └--选中号码--> [package_ready]
                                                                  │
                                                      点「下单」--> [ordering] --成功--> [pay_panel]
                                                                  │            │
                                                                  失败提示      ├--点「已完成支付」--> [checking] --paid--> [done: 跳号码详情]
                                                                                └--倒计时结束--> [expired]
[pay_panel] 必须展示：应付（channel_amount + channel_currency）、订单号、20 分钟倒计时、「复制链接」「打开支付宝付款」
```

### 14.3 UI 细节要求

- **移动端优先**：`375px` 起可用，卡片单列；`≥768px` 双列；`≥1200px` 三列。
- 暗色模式跟随系统（Naive UI `darkTheme`），公共页尤其要能在手机上单手点。
- 「刷新」按钮必须有三态：`idle / loading(旋转) / cooldown(5s 倒计时)`，防止用户连点打爆我们（后端也有限流）。
- 短信列表：每 5 条一轮虚拟滚动；命中 4–8 位数字时该行**高亮并把数字做成可点复制 chip**。
- 复制统一用 `navigator.clipboard` + 失败回退 `document.execCommand`，成功给 toast。
- 所有金额展示 `¥` 不要乱加，直接 `7.75 HKD`。
- 所有时间展示本地时区 + `MM-DD HH:mm`，hover 显示完整 ISO。
- 空态文案要具体：「还没有公开号码 —— 管理员在后台把号码设为公开后会出现在这里」。
- 全部请求走 `src/api/` 的封装：自动带 cookie（`withCredentials`）、401 → 跳登录、error → toast、支持 `AbortController`。

### 14.4 前端工程约束

- TypeScript strict，禁止 `any`（确实需要时用 `unknown` + 类型守卫）。
- 状态用 Pinia：`useAuthStore`（登录态）、`useSettingsStore`、`useNumbersStore`（公共列表缓存）。
- 组件拆分：`NumberCard.vue`、`SmsList.vue`、`SmsItem.vue`、`Countdown.vue`、`CopyButton.vue`、`StatusTag.vue`、`RefreshButton.vue`。
- 不引 UI 图标字体/CSS 框架（除 Naive UI），图标用 `@vicons/ionicons5`（树摇）。
- `npm run build` 产物必须 < 1.5MB gzip 前（Naive UI 按需引入，禁止全量注册）。

---

## 15. 配置项（`.env.example` 必须与之一致）

```dotenv
# ---- 应用 ----
APP_NAME=kaoqySMS
APP_VERSION=0.1.0
TZ=Asia/Shanghai
HOST=0.0.0.0
PORT=8000
LOG_LEVEL=INFO
DATA_DIR=/data                       # SQLite 与备份放这里
DATABASE_URL=sqlite:////data/kaoqysms.db   # 或 postgresql+psycopg://user:pass@db:5432/kaoqysms
ALLOWED_ORIGINS=http://localhost:8000,http://127.0.0.1:8000

# ---- 安全 ----
SESSION_SECRET=change_me_32_bytes_min
FERNET_KEY=                          # 用 python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())" 生成
COOKIE_SECURE=false
ADMIN_USERNAME=admin
ADMIN_PASSWORD=change_me_strong      # 仅首次启动用于建管理员，之后忽略
PUBLIC_RATE_LIMIT=6                  # 次/分钟/IP

# ---- temp-mail（建邮箱 / 取验证码）----
MAIL_PROVIDER=cf_admin_api           # cf_admin_api | static_pool | manual
MAIL_BASE=https://temp-mail.api.kaoqy.me
MAIL_ADMIN_PASSWORD=                 # temp-mail 部署的 ADMIN_PASSWORD
MAIL_ADMIN_HEADER=x-admin-auth
MAIL_DOMAIN=kaoqy.me
MAIL_STATIC_POOL=                    # address:jwt,address:jwt（provider=static_pool 用）

# ---- Kitesim ----
KITESIM_BASE=https://api.kitesim.co
KITESIM_ORIGIN=https://h5.kitesim.co
KITESIM_DEFAULT_COUNTRY=CA
KITESIM_TRIAL_PACKAGE_ID=1958014808238002177     # $1 试用档
KITESIM_FALLBACK_PACKAGE_ID=1958014854161436673  # $28.8 半年档
KITESIM_PAY_METHOD_ID=2                          # 内陆支付宝
KITESIM_MIN_INTERVAL_MS=300
KITESIM_MAX_CONCURRENCY=2

# ---- 轮询 / 保活 ----
SMS_POLL_INTERVAL=5
SMS_POLL_IDLE_INTERVAL=60
ORDER_POLL_INTERVAL=10
ORDER_POLL_TIMEOUT=1800
KEEPALIVE_ENABLED=true
KEEPALIVE_WINDOW_START=02:00
KEEPALIVE_WINDOW_END=06:00

# ---- Telegram ----
TG_ENABLED=false
TG_BOT_TOKEN=
TG_CHAT_ID=
TG_ON_SMS=true
TG_ON_ORDER_PAID=true
TG_ON_REGISTER=true
TG_ON_ERROR=true
```

规则：`settings` 表里的值**优先于** env（管理员后台可改），env 只作为默认值与启动引导；
敏感项（bot token、admin password、邮箱密码）从 DB 读时打码返回。

---

## 16. 部署

### 16.1 Dockerfile（多阶段，必须能 build 通过）

```dockerfile
# ---------- 前端构建 ----------
FROM node:20-alpine AS fe
WORKDIR /fe
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund || npm install --no-audit --no-fund
COPY frontend/ ./
RUN npm run build          # 产物: /fe/dist

# ---------- 运行 ----------
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TZ=Asia/Shanghai
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends curl \
 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./backend/
COPY --from=fe /fe/dist ./backend/app/static/
RUN mkdir -p /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD curl -fsS http://127.0.0.1:8000/api/public/health || exit 1
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips", "*"]
```

要求：
- `backend/` 必须是可导入的包（`backend/__init__.py`，或 `WORKDIR /app/backend` 后用 `app.main:app` —— **二选一，写死在 README 里，别两头都试**）；
- 镜像体积目标 < 400MB；
- 首次启动自动 `create_all` + 若无管理员则用 env 建一个 + 打印一次性提示「已创建 admin/***，请立即修改密码」。

### 16.2 docker-compose.yml

```yaml
services:
  kaoqysms:
    image: ghcr.io/kaoqy/kaoqysms:v0.1.0
    container_name: kaoqysms
    restart: unless-stopped
    ports:
      - "8000:8000"
    env_file: [.env]
    environment:
      TZ: Asia/Shanghai
    volumes:
      - ./data:/data
    healthcheck:
      test: ["CMD", "curl", "-fsS", "http://127.0.0.1:8000/api/public/health"]
      interval: 30s
      timeout: 5s
      retries: 3
```

附带说明：如何备份（`sqlite3 /data/kaoqysms.db ".backup '/data/backup.db'"`）、如何升级（改 tag → `docker compose pull && up -d`）、
如何反代（Caddy/Nginx 示例放 `docs/DEPLOY.md`，含 HTTPS 与 `COOKIE_SECURE=true`）。

### 16.3 `.github/workflows/docker-publish.yml`

```yaml
name: docker-publish
on:
  push:
    branches: [main]
    tags: ["v*"]
  workflow_dispatch:

permissions:
  contents: read
  packages: write

jobs:
  build-and-push:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: docker/setup-qemu-action@v3
      - uses: docker/setup-buildx-action@v3
      - uses: docker/login-action@v3
        with:
          registry: ghcr.io
          username: ${{ github.actor }}
          password: ${{ secrets.GITHUB_TOKEN }}
      - id: meta
        uses: docker/metadata-action@v5
        with:
          images: ghcr.io/kaoqy/kaoqysms
          tags: |
            type=semver,pattern={{version}}
            type=semver,pattern={{major}}.{{minor}}
            type=ref,event=branch
            type=sha,prefix=sha-,enable=${{ github.ref == 'refs/heads/main' }}
            type=raw,value=latest,enable=${{ startsWith(github.ref, 'refs/tags/v') }}
      - uses: docker/build-push-action@v6
        with:
          context: .
          platforms: linux/amd64,linux/arm64
          push: true
          tags: ${{ steps.meta.outputs.tags }}
          labels: ${{ steps.meta.outputs.labels }}
          cache-from: type=gha
          cache-to: type=gha,mode=max
```

### 16.4 `.github/workflows/ci.yml`

```yaml
name: ci
on: [push, pull_request]
jobs:
  backend:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {python-version: "3.12"}
      - run: pip install -r requirements.txt ruff pytest pytest-cov respx
      - run: ruff check backend
      - run: pytest -q backend/tests
  frontend:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with: {node-version: "20", cache: npm, cache-dependency-path: frontend/package-lock.json}
      - run: cd frontend && npm ci
      - run: cd frontend && npm run typecheck && npm run build
```

### 16.5 仓库初始化（给执行 Agent 的命令清单）

```bash
gh repo create kaoqy/kaoqySMS --public --description "kaoqySMS - self-hosted SMS receiving panel" 
git init -b main && git add -A && git commit -m "feat: kaoqySMS v0.1.0"
git remote add origin git@github.com:kaoqy/kaoqySMS.git
git push -u origin main
git tag -a v0.1.0 -m "v0.1.0: first release" && git push origin v0.1.0
```

注意：**tag 必须叫 `v0.1.0`**（CI 的 semver 规则依赖它），推到 tag 后自动出 `ghcr.io/kaoqy/kaoqysms:v0.1.0` 与 `:0.1.0`、`:latest`。

---

## 17. 分工规则：谁写什么、谁跑命令

> 这是本项目的**强制协作纪律**，目的是省 token、省时间，同时保证核心质量。
> 两个执行体：
> - **`deepseek-v4.1-flash`** —— 执行型：跑命令、搭脚手架、写样板、查资料、跑测试、修 lint。
> - **`gpt-6.2-sol`** —— 决策型：架构、核心业务逻辑、全部前端代码。

### 17.1 分工矩阵（按文件/目录划边界）

| 工作项 | 归属 | 说明 |
|---|---|---|
| 架构、数据模型、状态机设计 | **sol** | 本文件已给，sol 只做校验与落地 |
| `services/kitesim.py`（上游状态机、错误码映射） | **sol** | 核心 |
| `services/register.py`（一键注册编排） | **sol** | 核心 |
| `services/order.py`（下单 + §8.6 支付判定） | **sol** | 核心 |
| `services/keepalive.py`（保活调度与抖动） | **sol** | 核心 |
| `services/mailbox.py`（provider 抽象 + admin 建箱） | **sol** | 核心 |
| `security.py`（JWT/加密/限流/锁） | **sol** | 安全 |
| 前端**全部** `.vue` / `.ts` / 组件 / 样式 | **sol** | 100% 归 sol |
| `routers/*.py`（薄路由层，只做参数校验 + 调 service） | flash 起草 → sol 审 | 契约明确后可批量生成 |
| `models.py` / `schemas.py` / 迁移 | flash | 按 §5 逐字段生成 |
| `jobs.py` 注册与日志 | flash | 业务逻辑在 service 里 |
| Dockerfile / compose / CI YAML / Makefile | flash | 逐字照 §16 |
| `.env.example` / `.gitignore` / `requirements.txt` | flash | 照 §15 |
| 测试骨架、fixtures、`conftest.py` | flash | 断言由 sol 指定 |
| 跑 `pip install` / `npm ci` / `ruff` / `pytest` / `docker build` / `git push` | **flash** | sol 不执行长命令 |
| 抓取/整理上游响应到 `docs/UPSTREAM.md` | flash | 用 `scripts/probe_*.py` |
| README 的安装/部署段（重复性叙述） | flash | 产品叙述由 sol 给要点 |

### 17.2 强制规则

1. **sol 不亲自跑长命令**。需要执行时，sol 只写一条"任务卡"（命令 + 期望输出 + 失败怎么办），交给 flash。
2. **flash 不设计**。遇到「这里该用哪个状态」「这个字段要不要」一律回到 sol，不许自己拍。
3. **以文件为交接面**。不许在对话里贴大段代码：flash 产出**契约文件**（`contracts/api.md`、`contracts/db.md`、函数签名 + `raise NotImplementedError()` 骨架），sol 填充实现。
4. **一人一文件，写作用域登记在任务卡上**（避免并发覆写）。
5. **每一步都要过闸**：flash 每完成一批改动必须执行 `make lint && make test`，把**完整输出尾部 30 行**贴回任务卡；红了先自己修，修不动升级给 sol。
6. **token 预算**：flash 承担 ≥70% 的调用轮次（它便宜且能跑命令），sol 只被调用 ≤30% 轮次，但承担 100% 的核心与前端代码。
7. **禁止重复逆向**：Kitesim / temp-mail 的接口契约已在 §8、§9 给全。任何"我去验证一下上游"的冲动都必须先查 `docs/UPSTREAM.md` 与 `kitesim-tool/`。
8. **不引入新依赖不打招呼**：flash 想加包，先在任务卡写明理由，sol 批准才装。

### 17.3 任务卡模板（flash 执行用）

```markdown
## TASK-<编号> <一句话标题>
**归属**：flash（执行）/ sol（代码）
**写作用域**：backend/app/services/order.py
**输入**：本文件 §8.6、§5.4、§5.5
**要做**：
  1. 按骨架补全 check_paid() 的实现
  2. 补 pytest：正常 paid / pending / expired / failed 四条路径（mock 上游）
**验收**：
  - `pytest backend/tests/test_order_flow.py -q` 全绿
  - `ruff check backend` 无输出
**卡住时**：把报错原文 + 已尝试方案交给 sol，不要自己改设计
```

---

## 18. 里程碑与验收标准

| 里程碑 | 内容 | 验收（必须可复现） |
|---|---|---|
| **M0 骨架** | 目录、配置、DB、`/api/public/health`、前端空壳、Docker 能 build | `docker compose up` 后 `curl :8000/api/public/health` → `{"ok":true}`；首页能打开 |
| **M1 认证** | 管理员登录/登出/改密、cookie、锁、审计 | 错误密码 5 次后锁 15 分钟；正确密码拿 cookie；`/api/admin/me` 回身份 |
| **M2 temp-mail + 注册** | `MailboxProvider` + `scripts/probe_temp_mail.py` + 一键注册 | 后台点一次「一键注册」→ DB 出现 1 条 `status=active`、`register_state=logged_in` 的账号，`/user/info` 可查；`docs/UPSTREAM.md` 有真实报文 |
| **M3 选号 + 下单** | 拉一批号码 / 换一批 / 套餐 / 下单 / pay_url | 后台点「换一批」号码确实变化；下单返回可打开的支付宝 URL（浏览器显示「支付宝付款」） |
| **M4 支付 + 号码栏** | 「已完成支付」+ §8.6 + 号码入库 + 公开开关 | 真实付 1 美元 → 点按钮 → `status=paid` → 号码出现在「我的号码」，`is_public` 打开后公共首页能看到 |
| **M5 短信 + 推送** | 短信抓取/去重/轮询/TG | 给号码发一条测试短信 → 后台与公共页 5s 内可见 → TG 收到同一内容 |
| **M6 保活** | keepalive job + 手动重登 + 计划展示 | 把某账号 token 改成垃圾值 → 手动重登成功；等一次定时保活，`last_login_at` 更新 |
| **M7 发布** | README/docs/LICENSE、CI 绿、tag v0.1.0、镜像可拉 | `docker pull ghcr.io/kaoqy/kaoqysms:v0.1.0` 成功；`docker run` 三分钟后能登录后台 |

**v0.1.0 完成的定义（DoD）**：
1. 上面 8 个里程碑全部验收通过；
2. `ci.yml` 与 `docker-publish.yml` 在 GitHub 上跑绿；
3. 全新机器（只有 docker）按 README 三步能起来并登进后台；
4. 无未处理的 `TODO`（除显式标注 `TODO(v0.2.0)` 的 eSIM UI）；
5. 审计日志里能还原任意一次「注册 / 下单 / 支付 / 公开开关」的全过程。

---

## 19. 测试计划

| 层 | 内容 | 工具 |
|---|---|---|
| 单元 | OCR 样本断言、金额换算、slug 生成、`pay_url` 拼接、状态机转移函数 | pytest |
| 集成（mock 上游） | 注册全流程（成功/邮件超时/9004×N/9105）、下单（成功/9108/9116）、支付判定（0000/P000/9997/0012） | pytest + `respx`（mock httpx） |
| 契约 | 断言 `payment/create` 请求体的 `tradeInformation` 是**紧凑 JSON**；断言短信接口带齐两个参数 | pytest |
| 接口 | `/api/public/*` 限流（第 7 次 429）、`/api/admin/*` 未登录 401 | pytest + `TestClient` |
| 前端 | `npm run typecheck` 必须过；关键组件 Snapshot（可选） | tsc / vitest（可选） |
| 端到端（手工，`@pytest.mark.live`） | 用真实账号跑一次「注册→选号→下单→（小额真付）→看短信」 | 手工清单，结果写 `docs/SMOKE.md` |
| 安全 | 未登录访问管理端、越权取他人号码、错误 Origin 的写请求被拒 | pytest |

测试红线：**任何测试不得在 CI 里打真实上游**（无 `live` 标记的一律 mock）。

---

## 20. 风险登记

| 风险 | 影响 | 缓解 |
|---|---|---|
| Kitesim 上游改接口/改字段 | 全线故障 | 所有上游调用集中 `services/kitesim.py`；字段解析容错（`.get` + 显式报错信息）；`docs/UPSTREAM.md` 记录实测指纹；出问题只改一处 |
| `9116` 一号一账号 | 号码数量受账号数限制 | 产品逻辑就是账号池：注册多少账号就有多少号；前台明确显示"可用号=账号数-已用" |
| temp-mail 管理员密码 / 版本差异 | 建箱失败 | `MailboxProvider` 三实现兜底；启动自检打日志；设置页可切换 provider |
| 号码被别人抢走 (`9105`) | 下单失败 | 「换一批」+ 自动重试下一个号（最多 3 个） |
| 支付窗口 20 分钟 | 订单过期 | 前端倒计时 + 后台 `order_watcher`；过期自动取消并释放 |
| 账号被封 | 号码失效 | 账号状态机 + TG 告警；号码标记 `expired` 并从公开列表移除 |
| 公开号码被滥用 | 隐私/合规 | 默认 `is_public=false`；开关逐号控制；公共接口限流；README 合规声明 |
| TG bot 限流 | 推送失败 | 失败重试 2 次 + 合并同类消息（同一号码 5s 内多条合并） |
| SQLite 并发写 | 偶发 `database is locked` | `PRAGMA journal_mode=WAL`、`busy_timeout=5000`；调度任务串行 |

---

## 21. 交付物清单（PR 必须包含）

- [ ] 完整代码（§4 目录树 100% 覆盖，无空目录）
- [ ] `README.md`：一句话介绍、截图位、三步启动、env 说明、常见问题、合规声明
- [ ] `PROMPT.md`（本文件）
- [ ] `docs/API.md`（本系统接口）、`docs/UPSTREAM.md`（上游实测报文）、`docs/DEPLOY.md`、`docs/DECISIONS.md`
- [ ] `.env.example`、`Dockerfile`、`docker-compose.yml`、`.dockerignore`、`.gitignore`、`Makefile`
- [ ] 两个 workflow YAML
- [ ] `backend/data/model.npz` + `tests/fixtures/captcha/*`
- [ ] `scripts/probe_temp_mail.py`、`scripts/probe_kitesim.py`、`scripts/seed_admin.py`
- [ ] `LICENSE`（MIT，年份 2026，版权人 kaoqy）
- [ ] tag `v0.1.0` + GitHub Release 说明（变更点、镜像地址、升级指引）

---

## 附录 A：错误码速查

### Kitesim 上游

| code | 含义 | 处理 |
|---|---|---|
| 200 | 成功 | – |
| 9004 | 图形验证码错误/过期 | 换图重试（自动） |
| 1100 | 账号不存在 | 注册流程里说明是邮箱码过期/写错 |
| 0012 | 签名校验失败 | `tradeInformation` 必须紧凑 JSON |
| 9105 | 号码已被买 | 换号 |
| 9108 | 存在待支付订单 | 先取消再下单 |
| 9116 | 账号已有生效号码 | 换账号 |
| 401 | token 失效 | 触发重登 |
| 500 | 参数名错 / 服务端异常 | 查 `page/size` 之类的命名 |

### 本系统

| code | HTTP | 场景 |
|---|---|---|
| `AUTH_REQUIRED` | 401 | 未登录访问管理端 |
| `AUTH_FAILED` | 401 | 密码错 / 被锁 |
| `RATE_LIMITED` | 429 | 公共接口超频 |
| `UPSTREAM_ERROR` | 502 | 上游挂了 / 报文异常 |
| `CONFLICT` | 409 | 号码已被占用、订单重复 |
| `VALIDATION` | 422 | 参数不合法 |

---

## 附录 B：Agent 交付前自检（逐条打勾，缺一项打回）

1. [ ] 冷启动能跑：`docker compose up -d` → 打开 `http://localhost:8000` 无报错（浏览器控制台 0 error）
2. [ ] `curl -X POST :8000/api/admin/login -d '{"username":"admin","password":"..."}'` 能拿到 `Set-Cookie`
3. [ ] 未登录 `curl :8000/api/admin/accounts` → 401；公共 `curl :8000/api/public/numbers` → 200
4. [ ] 一键注册真的能生成一个 `status=active` 的账号（不是 mock）
5. [ ] 选号 → 下单 → `pay_url` 在浏览器里是「支付宝付款」页
6. [ ] 「已完成支付」对 pending 单返回 `pending` 且不崩，对 paid 单幂等
7. [ ] 公共首页只显示 `is_public=true` 且 `status=active` 的号码
8. [ ] 短信 5s 内可见，重复刷新不产生重复行（`(number_id, remote_id)` 唯一索引生效）
9. [ ] `.env` 里的密钥全在，代码里没有任何硬编码密码/token
10. [ ] `ruff check` 无输出，`pytest -q` 全绿，`npm run build` 通过且产物体积达标
11. [ ] 镜像 `docker run` + 环境变量就能起，数据落在 `/data`
12. [ ] `v0.1.0` tag 推送后 GHCR 有 `v0.1.0`、`0.1.0`、`latest` 三个 tag
13. [ ] README 按「三步启动」照抄能成功（换一台干净机器实测）

---

**开始干活。第一件事：把 §17 的分工落成任务卡，先把 M0 骨架跑起来。**
