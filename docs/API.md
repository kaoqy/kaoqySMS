# kaoqySMS API

Base：`/api`。响应统一 `{ok:true,data:...}` / `{ok:false,error:{code,message}}`。
管理端使用 `kaoqysms_session`，站点用户使用 `site_session`（均为 HttpOnly、SameSite=Lax）。站点写接口与新管理接口拒绝跨站请求。

## 初始化向导（免登录，仅在没有管理员时可用）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/public/setup-status` | `{needs_setup, version, app_name}`；前端据此决定是否跳 `/setup` |
| POST | `/api/public/setup` | 创建管理员 + 写入 temp-mail 配置，返回并下发登录 cookie |

```json
POST /api/public/setup
{
  "username": "admin",
  "password": "Strong#2026",
  "mail_base": "https://temp-mail.api.kaoqy.me",
  "mail_admin_password": "xxx",
  "mail_domain": "kaoqy.me",
  "tg_bot_token": "",
  "tg_chat_id": ""
}
→ {"ok":true,"data":{"username":"admin","token":"...","saved":["mail_base",...]}}
```

- 已经初始化过 → `409 CONFLICT`（重新初始化请删 admin 行或跑 `scripts/seed_admin.py`）
- 不填 mail_* 也能通过，之后在设置里补

## 公共（免登录）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/public/health` | 健康检查 |
| GET | `/api/public/turnstile` | Cloudflare Turnstile 配置 `{enabled,site_key}`（未启用时 site_key 为空） |
| GET | `/api/public/numbers` | 公开号码列表（60 次/分/IP），只读库 |
| GET | `/api/public/numbers/{slug}` | 号码详情（与列表条目同结构），只读库 |
| GET | `/api/public/numbers/{slug}/sms?limit=50` | 短信（默认 **6 次/分/IP**）；始终返回快照，后台按间隔刷新上游 |

只返回已公开、未分配且有效的号码。列表与详情只读本地数据库；**短信接口只读快照，不会等待上游**。当距上次尝试超过 `public_refresh_interval`（默认 40 秒，最低 30）且没有在途刷新时，服务端在后台线程查询一次上游，完成后整体替换快照；查询失败保留旧快照。因此页面刷新、并发访客都不会被上游拖慢或重复请求。达到已知截止时间或取消公开后，详情及短信接口返回 404；未知到期时间不等于过期。公开号码相关响应使用 `Cache-Control: no-store`。被限流时响应为 HTTP `429 RATE_LIMITED`，`Retry-After` 头给出等待秒数。

公开号码不进入后台轮询队列；号码记录中的 `poll_count` 累计其上游查询次数，管理端可查看。

`/api/public/numbers` 响应：

```json
{"ok":true,"data":{"items":[{"slug":"k7Qm2xTd9aBc","country_code":"CA",
 "phone_number":"16134907519","phone_display":"+1 6134907519","label":"CA-01",
 "sms_count":12,"last_sms_at":"2026-12-12T01:31:02+00:00","expire_at":"2026-12-12T17:32:00+08:00",
 "days_left":0,"remaining_seconds":28800,"expired":false,"expiring_soon":true}],
 "updated_at":"2026-12-12T09:32:00+08:00","next_refresh_after":2}}
```

`/api/public/numbers/{slug}/sms` 响应（不含账号/订单信息）：

```json
{"ok":true,"data":{"number":{"slug":"...","phone_display":"+1 6134907519",
  "expire_at":"2026-12-12T17:32:00+08:00","days_left":0,"remaining_seconds":28800,
  "expired":false,"expiring_soon":true},
 "items":[{"id":8231,"sender":"+14165550100","content":"Your code is 48213",
           "code":"48213","send_time":"2026-12-12 09:31:02"}],
 "total":12,"cached":true,"refreshing":true,"fetched_at":"2026-12-12T01:32:00+00:00",
 "next_refresh_after":30}}
```

`total` 是全部已存条数；`items` 受 `limit` 限制。短信详情的 `next_refresh_after` 至少 10 秒，结合 IP 剩余配额计算，与上游冷却无关；公开目录列表使用独立的 60 次/分限额，建议间隔可低至 2 秒。`fetched_at` 是本地读取时刻（缓存命中时保留快照时刻），不代表上游送达。

## 认证

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/admin/login` | `{username,password}` → set-cookie；5 次失败锁 15 分钟 |
| POST | `/api/admin/logout` | 清 cookie |
| GET | `/api/admin/me` | 当前管理员 |
| POST | `/api/admin/password` | `{old_password,new_password}` |

## 账号池

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/admin/accounts?page=&size=&status=&q=&has_numbers=` | 列表（含 register_state 进度、`numbers_count`、`proxy_name`）；`has_numbers=false` 只返回未持有号码的账号 |
| POST | `/api/admin/accounts/register` | `{count,password?,invite?,country?,proxy_id?}` → `{task_id,account_ids}`；新账号直接绑定该代理 |
| POST | `/api/admin/accounts` | **手动添加账号** `{email,password,note?,country?,try_login?,proxy_id?}` → `{account,login:{ok,message}}`；无效代理返回 404 |
| GET | `/api/admin/accounts/{id}/password` | **查看账号密码**（明文，写审计日志） |
| POST | `/api/admin/accounts/{id}/sync-numbers` | **同步上游已有号码订单** → `{imported,updated,total}` |
| GET | `/api/admin/accounts/{id}` | 详情（含名下号码） |
| POST | `/api/admin/accounts/{id}/relogin` | 手动重新登录（OCR） |
| POST | `/api/admin/accounts/{id}/verify` | 探活 token |
| PATCH | `/api/admin/accounts/{id}` | `{status?,note?}` |
| DELETE | `/api/admin/accounts/{id}?force=1` | 删除 |
| GET | `/api/admin/accounts/{id}/available-numbers?country=CA&limit=30` | 拉一批待选号码 |
| GET | `/api/admin/number-packages?country=CA&phone=` | 号码套餐 |

账号对象里带 `has_password` / `has_token` 两个布尔位（列表不返回明文密码）：

```json
{"ok":true,"data":{"account":{"id":4,"email":"a@b.com","status":"need_relogin",
  "register_state":"none","has_password":true,"has_token":false,"balance":null,
  "last_error":null,"note":"手动加的"},"login":{"ok":false,"message":"已添加，但登录失败：..."}}}
```

`GET /api/admin/accounts/{id}/password` 响应：

```json
{"ok":true,"data":{"email":"a@b.com","password":"Ks!9fA2mQz7#"}}
```

`available-numbers` 响应：

```json
{"ok":true,"data":{"batch_id":"b_094000","fetched_at":"...","items":[
 {"phone_number":"16134907387","phone_display":"+1 6134907387","buy_price":1.0,
  "packages":[{"id":"1958014808238002177","buy_price":1.0,"duration_type":2,
               "duration_value":3,"label":"季×3","recommended":true,
               "already_bought":false}]}]}}
```

## 订单 / 支付

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/admin/orders` | `{account_id,phone_number,country,package_id,pay_method_id}` → 含 `pay_url` |
| GET | `/api/admin/orders?page=&size=&status=` | 列表 |
| GET | `/api/admin/orders/{order_no}` | 详情 |
| POST | `/api/admin/orders/{order_no}/check` | 「已完成支付」→ `paid/pending/expired/failed` |
| POST | `/api/admin/orders/{order_no}/cancel` | 取消未支付 |
| GET | `/api/admin/orders/{order_no}/pay-url` | 重新生成付款链接（旧链接作废） |

`POST /orders` 响应：

```json
{"ok":true,"data":{"order_no":"2131377262970933248","order_id":103588,
 "phone_display":"+1 6134907387","paid_amount":1.0,"currency":"USD",
 "channel_amount":7.75,"channel_currency":"HKD",
 "pay_url":"https://api-sea-global.alipayplus.com/gateway.do?...",
 "expire_at":"2026-12-11T21:35:13+08:00","status":"pending"}}
```

`POST /orders/{order_no}/check` 响应：

```json
{"ok":true,"data":{"status":"paid","order_no":"...","paid_at":"...",
 "channel_amount":7.75,"channel_currency":"HKD",
 "upstream":{"result_code":"0000","pay_time":"20261211 21:15:14"},
 "number":{"id":12,"phone_display":"+1 6134907387","status":"active",
           "expire_at":"2027-03-11T21:17:55+08:00","is_public":false,
           "public_slug":"k7Qm2xTd9aBc"}}}
```

## 号码 / 短信

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/admin/numbers?page=&size=&status=&public=&owner=&renewal=&q=` | 列表；每条含 `poll_count`（累计上游查询次数）；`owner=owned\|free`，`renewal=true` 仅返回用户使用期超过上游或上游已到期的号码 |
| GET | `/api/admin/numbers/{id}` | 详情（含订单 + 短信预览） |
| PATCH | `/api/admin/numbers/{id}` | `{is_public?,label?}` |
| DELETE | `/api/admin/numbers/{id}` | 释放（仅 expired/released） |
| GET | `/api/admin/numbers/{id}/sms?limit=` | 已入库短信，不访问上游 |
| POST | `/api/admin/numbers/{id}/sms/poll` | 标记为高频号码，返回 `{queued:true}` |
| GET | `/api/admin/numbers/{id}/stats` | 统计 |
| GET | `/api/admin/numbers/{id}/renew-options` | **续费套餐** → `{phone_number,country_code,packages:[…]}` |
| POST | `/api/admin/numbers/{id}/renew` | **生成续费支付链接** `{package_id,pay_method_id?}` → 同下单响应 |
| POST | `/api/admin/numbers/{id}/entitlement` | `{days:-3650..3650}`，调整站点使用期（正数延长、负数缩短，最短到当前时间），不触碰上游 |
| POST | `/api/admin/numbers/{id}/release` | 收回已分配号码：清除站点归属与使用期，上游号码保留 |

`GET /admin/numbers` 的每条记录额外带：

```json
{"expire_at":"2026-12-12T17:32:00+08:00","days_left":0,"remaining_seconds":28800,
 "expired":false,"renewable":true,"expiring_soon":true,
 "user_expire_at":"2027-01-11T17:32:00+08:00","user_days_left":30,"user_expired":false,
 "needs_upstream_renewal":true,"upstream_expiring":true,"service_state":"ok",
 "owner_username":"demo-user","renewal_hint":"用户使用期已超过该号码在 KiteSim 的真实服务期…"}
```

`expire_at`/`days_left` 是上游 KiteSim 的真实服务期，仅管理端可见；`user_expire_at`/`user_days_left`
是站点用户按月计费的使用期，也是前台唯一展示的时间。`needs_upstream_renewal=true` 表示用户使用期
已超过上游服务期（或上游已到期），需要管理员到上游真实续费。

- `expire_at`：带偏移的号码服务截止时间，未知为 `null`。订单响应的同名字段表示支付截止时间。
- `days_left` / `remaining_seconds`：有符号的剩余天数/秒数（向下取整），未知为 `null`。是否到期用 `expired` 判断，不能以 `days_left == 0` 判断。
- `renewable`：号码仍有效且已知到期时间。`expiring_soon`：仍有效且距离到期不超过 7 天。

`POST /admin/numbers/{id}/renew` 响应（与下单同构，可直接给 `check` 用）：

```json
{"ok":true,"data":{"order_no":"2131576923354779648","order_id":null,"number_id":3,
 "phone_number":"16134907519","phone_display":"+1 6134907519",
 "paid_amount":1.0,"currency":"USD","channel_amount":7.75,"channel_currency":"HKD",
 "pay_url":"https://api-sea-global.alipayplus.com/gateway.do?...",
 "expire_at":"2026-12-12T03:08:36+08:00","status":"pending"}}
```

支付确认复用 `POST /admin/orders/{order_no}/check`；确认成功后号码的 `expire_at` 会被上游新的到期时间覆盖
（`paid` 返回里 `number.expire_at` 已更新）。

## 设置 / 系统

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/admin/settings` | 全部设置（敏感项打码） |
| PUT | `/api/admin/settings` | `{values:{...}}`，未知键 422 |
| POST | `/api/admin/settings/tg/test` | 发测试消息 |
| GET | `/api/admin/stats` | 账号/号码/短信/订单/支付成功率，另含站点用户、API Key 与 `renewals_needed` |
| GET | `/api/admin/jobs` | 调度任务与下次执行时间 |
| POST | `/api/admin/jobs/{id}/run` | 手动触发订单、保活或到期任务；短信扫描和日报自动运行 |
| GET | `/api/admin/audit-logs?page=&size=` | 审计日志 |

可写设置键：`tg_*`、`mail_provider`、`mail_base`、`mail_admin_password`、`mail_admin_header`、
`mail_domain`、`sms_poll_interval`、`sms_poll_idle_interval`、`order_poll_interval`、
`order_poll_timeout`、`keepalive_*`、`public_rate_limit`、`register_default_country`、
`register_concurrency`、`kitesim_pay_method_id`、`kitesim_trial_package_id`、
`kitesim_fallback_package_id`、`kitesim_min_interval_ms`、`kitesim_max_concurrency`、
`site_register_daily_limit`、`site_register_hourly_limit`、`nodeloc_oauth_enabled`、
`nodeloc_oauth_issuer`、`nodeloc_oauth_client_id`、`nodeloc_oauth_client_secret`、
`nodeloc_oauth_scopes`、`nodeloc_oauth_redirect_uri`、`mcp_enabled`、`mcp_refresh_limit`、
`mcp_refresh_interval`、`site_api_key_limit`、`renewal_reminder_enabled`、`public_base_url`、
`sms_poll_min`、`sms_poll_max`（私有号码固定区间，默认 25–45 秒）、`public_refresh_interval`（公开快照最小刷新间隔，默认 40、最低 30）、
`cf_turnstile_enabled`、`cf_turnstile_site_key`、`cf_turnstile_secret`（密钥加密保存且不回显）。未启用
`nodeloc_oauth_enabled` 时，OAuth 的 Issuer/Scopes/Client ID/Secret 允许留空，以便保存其它设置；
显式启用时才要求完整凭据。

## 站点用户与预付号码兑换

以下表中带 `/api/site` 的接口均读写站点会话；除注册、登录、退出外均要求登录。分页使用 `page`、`size` 并返回 `{items,total,page,size}`。

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/site/register` | `{username,password,email?,turnstile_token?}`，不自动登录，冲突 409；启用旋转门时缺少/未通过校验返回 400 `TURNSTILE_FAILED` |
| POST | `/api/site/login` | `{username,password,turnstile_token?}`，只下发 `site_session`，失败尝试受限；启用旋转门时同样校验 |
| GET / POST | `/api/site/me` / `/api/site/logout` | 当前账号 / 清除站点会话；`me` 返回 `{username,email,avatar_url,password_set,oauth,last_login_at}` |
| POST | `/api/site/change-password` | `{old_password,new_password}`，刷新本站 Cookie、使其他站点会话失效；未设密用户返回 403 |
| GET | `/api/site/oauth/nodeloc/status` | 公共能力探测，返回 `{enabled,provider,email_scope}`，不含客户端凭据 |
| GET | `/api/site/oauth/nodeloc/start?next=/me` | 302 跳转 NodeLoc 授权页；生成一次性 state、nonce 与 PKCE，`next` 只接受 `/me` 或 `/shop` |
| GET | `/api/site/oauth/nodeloc/callback` | NodeLoc 回调：服务端交换授权码、验证 ID Token，设置站点 Cookie 后 303 到 `/set-password` 或 `next`；失败重定向 `/login?oauth_error=...` |
| POST | `/api/site/complete-password` | 首次 OAuth 用户 `{new_password}`；设密后 `password_set=true`，轮换站点会话 |
| GET | `/api/site/available-numbers?country=&page=&size=` | **无需登录**；仅未分配、未公开、仍生效且**上游真实剩余大于 30 天**的号码；返回 `id`（不透明 slug）、`phone_masked`、`country_code`、`package_id` 与分页、`countries`。**不返回任何 KiteSim 到期时间**；隐藏末四位、无完整号码 |
| POST | `/api/site/redeem` | `{code,number_id}`（兑换清单 `id`），一次事务分配预付号码；成功返回 `number_id,phone_display,expire_at,entitlement_days,sms_count,order_no,already_redeemed`。这里的 `expire_at` 是**站点使用期**，不是上游到期时间；不下上游订单 |
| POST | `/api/site/my/numbers/{id}/renew` | `{code}`，用新兑换码延长同上号码的站点使用期；返回 `expire_at,entitlement_days,already_renewed`。上游服务已结束返回 409 `UPSTREAM_INACTIVE`；同码重放不重复延长 |
| GET | `/api/site/my/numbers` | 仅该用户的号码，返回完整号码、`status`、站点使用期（`expire_at,days_left,remaining_seconds,expired,expiring_soon`）、`entitlement_active`、`service_state`（`ok`/`ended`）、`renewable` 和归属期短信数；不含上游日期 |
| GET | `/api/site/my/numbers/{id}/sms` | 读取已入库的归属期短信；使用期结束返回 403 `ENTITLEMENT_EXPIRED`。格式 `{number,items,total,fetched_at,refreshed,added,next_refresh_after}` |
| POST | `/api/site/my/numbers/{id}/refresh` | 立即向上游抓取一次（绕过后台排期），受每用户与同号间隔限流；随后该号码的后台轮询从当前时刻重新计时。上游冷却返回 429 `UPSTREAM_BUSY` |
| GET | `/api/site/my/redemptions` | 兑换与续期流水；`kind` 为 `redeem`/`renew`，含 `days` 与使用期快照 `expire_at`；号码和码均已脱敏 |
| GET / POST | `/api/site/api-keys` | 列出 / 创建用户 API Key，创建返回一次性明文 `key`；`{name,number_ids?,expires_in_days?}`，`number_ids:null` 表示全部号码 |
| PATCH / DELETE | `/api/site/api-keys/{id}` | 修改 `{name?,number_ids?}` 或撤销；撤销后 Bearer 立即返回 401 |
| GET / DELETE | `/api/site/me/telegram` | 读取 / 解除绑定；`{bot_ready,bot_username,tg_chat_id,verified}`，不含 Token |
| POST | `/api/site/me/telegram/bind` | `{chat_id}`（正整数私聊 ID 字符串）；共用 Bot 发 8 位码，返回 `{expires_in:600}` |
| POST | `/api/site/me/telegram/verify` | `{code}`（8 位字符串），验证后更新绑定；同一私聊不可绑到多个用户 |
| POST | `/api/site/me/telegram/test` | 给已验证绑定发送不含短信正文的测试消息 |

| 方法 | 路径 | 管理端说明 |
|---|---|---|
| POST / GET | `/api/admin/redeem/redeem-codes` | 批量创建 `{count,package_id?,duration_days?,max_uses?,expires_at?,note?}`，仅创建时返回明文 `codes`；列表支持 `status` 和分页，只回 `code_masked` |
| PATCH / DELETE | `/api/admin/redeem/redeem-codes/{id}` | 修改 `{disabled?,max_uses?,expires_at?}` 或禁用；`expires_at:null` 清除到期限制 |
| GET | `/api/admin/site-orders?q=&page=&size=` | 站点兑换流水，按用户名 / 脱敏码片段搜索；不含上游支付订单 |
| GET | `/api/admin/site-users?q=&status=&page=&size=` | 站点用户列表；返回持有号码/兑换/私有短信/API Key 计数、OAuth 来源与最近登录；`q` 搜索用户名或邮箱 |
| GET | `/api/admin/site-users/{id}` | 用户详情：账号资料、持有号码（站点使用期与 `needs_upstream_renewal`）、有效 API Key |
| PATCH | `/api/admin/site-users/{id}` | `{status:"active"\|"disabled"}`；禁用会递增 `auth_version`，现有站点会话立即失效 |
| POST | `/api/admin/site-users/{id}/logout` | 强制下线：递增 `auth_version`，不改变账号状态 |
| POST | `/api/admin/site-users/{id}/unbind-oauth` | 解除 NodeLoc 绑定；未设置站点密码的账号返回 409 |
| GET | `/api/admin/api-keys?q=&state=&page=&size=` | 全部用户 API Key；只返回前缀、号码范围与使用计数 |
| DELETE | `/api/admin/api-keys/{id}` | 管理员撤销任意用户的 Key |
| GET / POST | `/api/admin/proxies` | 代理清单 / 创建（`name,scheme,host,port,username?,password?,status?,note?`）；`scheme` 支持 `socks5`/`http`/`https`，响应仅含 `has_auth`，不返回凭据 |
| PATCH / DELETE | `/api/admin/proxies/{id}` | 更新 / 删除，已绑定的代理必须先解绑 |
| POST | `/api/admin/proxies/{id}/test` | 连接固定的已配置 KiteSim HTTPS 来源，不发账号凭据、不跟随跳转 |
| POST | `/api/admin/proxies/subscription` | `{url,prefix?}`，服务端抓取并解析机场订阅（Clash YAML、Base64、纯文本），导入 SOCKS5 与 HTTP(S)；返回 `{imported,skipped,total,unsupported,socks5,http}`，重复线路跳过，响应不含凭据 |
| GET / PATCH | `/api/admin/accounts/{id}/proxy` | 查询 / 修改绑定，`{proxy_id:null}` 表示解绑 |

`site_register_daily_limit` / `site_register_hourly_limit`（0 为不限制）和 `nodeloc_oauth_*` 可在设置接口写入；OAuth 的 Client Secret 与其它敏感配置在读取时打码、写库时加密。兑换码期限字段 `duration_days` 仅供运营记录，不覆盖号码上游期限；`expires_at` 不带时区时按上海时间。Telegram 设置字段为 `tg_enabled`、`tg_bot_token`、`tg_bot_username`、`tg_chat_id`、`tg_daily_report` 与 `tg_sms_number_ids`。号码白名单默认为空，无论名单如何配置都不发送公开号码短信。


## MCP 与用户 API Key

用户中心创建的 Key 形如 `ksms_...`，服务端只保存 SHA-256，明文仅在创建响应中出现一次。Key 绑定创建者
账号，只能访问该账号名下、且在 Key 号码范围内的号码；不返回其它用户的号码或短信，也不返回 KiteSim
真实到期时间。

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/mcp` | MCP Streamable HTTP（JSON-RPC 2.0），认证头 `Authorization: Bearer ksms_...` 或 `X-API-Key` |
| GET | `/api/mcp` | 返回 405 与使用提示；本端点不支持 SSE 长连接 |

支持的方法：`initialize`（协议版本 `2025-06-18`/`2025-03-26`/`2024-11-05`）、`ping`、`tools/list`、
`tools/call`，以及无响应的 `notifications/*`。也接受 JSON-RPC 批量数组；全部是通知时返回 202。

| 工具 | 参数 | 说明 |
|---|---|---|
| `list_numbers` | — | 授权范围内的号码、站点使用期天数与服务状态 |
| `get_number` | `{number_id}` | 单个号码详情 |
| `list_messages` | `{number_id,limit?=20,refresh?=true}` | 归属期短信；`refresh` 先即时抓取一次 |
| `get_latest_code` | `{number_id,refresh?=false}` | 最近一条含验证码的短信 |
| `wait_for_code` | `{number_id,timeout_seconds?=30}` | 最多 60 秒等待新验证码，期间按间隔刷新 |
| `refresh_number` | `{number_id}` | 立即刷新一次并重排后台轮询 |

即时刷新同时受 `mcp_refresh_limit`（默认每 Key 每分钟 6 次）与 `mcp_refresh_interval`（默认同号 10 秒）
限制；超限的工具结果带 `isError:true` 与 `retry_after`，`list_messages` 在限流时仍返回已入库短信并附带
`refresh_error`。每次成功刷新后，该号码的后台短信排期从当前时刻重新计算。上游冷却时返回
`isError` 结果（HTTP 200）；管理员关闭 `mcp_enabled` 时整个端点返回 HTTP 403。Key 无效、过期或撤销
返回 HTTP 401；单 Key 的 JSON-RPC 请求总量限制为每分钟 240 次。

## 错误码

| code | HTTP | 场景 |
|---|---|---|
| `AUTH_REQUIRED` | 401 | 未登录 |
| `AUTH_FAILED` | 401 | 密码错 / 被锁 |
| `RATE_LIMITED` | 429 | 公共接口超频 |
| `NOT_FOUND` | 404 | 资源不存在 |
| `CONFLICT` | 409 | 已初始化 / 号码已占用 / 订单已支付 |
| `VALIDATION` | 422 | 参数不合法 |
| `UPSTREAM_ERROR` | 502 | 上游异常 |
| `PASSWORD_SETUP_REQUIRED` | 403 | OAuth 首次登录尚未设置站点密码 |
| `REGISTRATION_LIMIT` | 429 | 达到每日或每小时站点注册上限 |
| `OAUTH_DISABLED` | 404 | 管理员未启用 NodeLoc 登录 |
| `ENTITLEMENT_EXPIRED` | 403 | 站点使用期已结束，需先续期 |
| `UPSTREAM_INACTIVE` | 409 | 号码上游服务已结束，无法续期 |
| `API_KEY_INVALID` | 401 | MCP / API Key 无效、过期或已撤销 |
| `MCP_DISABLED` | 403 | 管理员关闭了 MCP 接入 |
| `KEY_LIMIT` | 409 | 每个账号保留的 API Key 达到上限 |
| `SUBSCRIPTION_INVALID` | 422 | SOCKS 订阅地址或内容无法解析 |
| `PROXY_UNAVAILABLE` | 502/409 | 绑定代理失效或删除仍被绑定的代理 |
| `9105/9108/9116` | 400 | 上游业务错误（原样透传，前端可分支处理） |
