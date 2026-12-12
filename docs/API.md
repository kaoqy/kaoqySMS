# kaoqySMS API

Base：`/api`。响应统一 `{ok:true,data:...}` / `{ok:false,error:{code,message}}`。
管理端用 Cookie `kaoqysms_session`（HttpOnly, SameSite=Lax），写操作要求 `X-Requested-With: fetch`。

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
| GET | `/api/public/numbers` | 公开号码列表（60 次/分/IP） |
| GET | `/api/public/numbers/{slug}` | 号码详情（与列表条目同结构） |
| GET | `/api/public/numbers/{slug}/sms?limit=50` | 短信（默认 **6 次/分/IP**，计入缓存命中；5 秒服务端缓存） |

只返回已公开且有效的号码。达到已知截止时间或取消公开后，详情及短信接口返回 404；未知到期时间不等于过期。公开号码相关响应使用 `Cache-Control: no-store`，不影响服务端内部缓存。被限流时响应为 HTTP `429 RATE_LIMITED`，`Retry-After` 头给出等待秒数。

`/api/public/numbers` 响应：

```json
{"ok":true,"data":{"items":[{"slug":"k7Qm2xTd9aBc","country_code":"CA",
 "phone_number":"16134907519","phone_display":"+1 6134907519","label":"CA-01",
 "sms_count":12,"last_sms_at":"2026-12-12T01:31:02+00:00","expire_at":"2026-12-12T17:32:00+08:00",
 "days_left":0,"remaining_seconds":28800,"expired":false,"expiring_soon":true}],
 "updated_at":"2026-12-12T09:32:00+08:00"}}
```

`/api/public/numbers/{slug}/sms` 响应（不含账号/订单信息）：

```json
{"ok":true,"data":{"number":{"slug":"...","phone_display":"+1 6134907519",
  "expire_at":"2026-12-12T17:32:00+08:00","days_left":0,"remaining_seconds":28800,
  "expired":false,"expiring_soon":true},
 "items":[{"id":8231,"sender":"+14165550100","content":"Your code is 48213",
           "code":"48213","send_time":"2026-12-12 09:31:02"}],
 "cached":false,"fetched_at":"2026-12-12T01:32:00+00:00","next_refresh_after":10}}
```

`next_refresh_after` 是等待秒数，由最小缓存间隔、公网配额、当前剩余额度及已知上游冷却共同决定。上游暂时不可用时仍可能返回本地已保存的短信；`fetched_at` 不代表短信刚由上游送达。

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
| GET | `/api/admin/accounts?page=&size=&status=&q=` | 列表（含 register_state 进度） |
| POST | `/api/admin/accounts/register` | `{count,password?,invite?,country?}` → `{task_id,account_ids}` |
| POST | `/api/admin/accounts` | **手动添加账号** `{email,password,note?,country?,try_login?}` → `{account,login:{ok,message}}` |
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
| GET | `/api/admin/numbers?page=&size=&status=&public=` | 列表 |
| GET | `/api/admin/numbers/{id}` | 详情（含订单 + 短信预览） |
| PATCH | `/api/admin/numbers/{id}` | `{is_public?,label?}` |
| DELETE | `/api/admin/numbers/{id}` | 释放（仅 expired/released） |
| GET | `/api/admin/numbers/{id}/sms?live=1&limit=` | 短信（`live=1` 强制打上游） |
| POST | `/api/admin/numbers/{id}/sms/poll` | 手动抓一次 |
| GET | `/api/admin/numbers/{id}/stats` | 统计 |
| GET | `/api/admin/numbers/{id}/renew-options` | **续费套餐** → `{phone_number,country_code,packages:[…]}` |
| POST | `/api/admin/numbers/{id}/renew` | **生成续费支付链接** `{package_id,pay_method_id?}` → 同下单响应 |

`GET /admin/numbers` 的每条记录额外带：

```json
{"expire_at":"2026-12-12T17:32:00+08:00","days_left":0,"remaining_seconds":28800,
 "expired":false,"renewable":true,"expiring_soon":true}
```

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
| GET | `/api/admin/stats` | 账号/号码/短信/订单/支付成功率 |
| GET | `/api/admin/jobs` | 调度任务与下次执行时间 |
| POST | `/api/admin/jobs/{id}/run` | 手动触发 |
| GET | `/api/admin/audit-logs?page=&size=` | 审计日志 |

可写设置键：`tg_*`、`mail_provider`、`mail_base`、`mail_admin_password`、`mail_admin_header`、
`mail_domain`、`sms_poll_interval`、`sms_poll_idle_interval`、`order_poll_interval`、
`order_poll_timeout`、`keepalive_*`、`public_rate_limit`、`register_default_country`、
`register_concurrency`、`kitesim_pay_method_id`、`kitesim_trial_package_id`、
`kitesim_fallback_package_id`、`kitesim_min_interval_ms`、`kitesim_max_concurrency`。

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
| `9105/9108/9116` | 400 | 上游业务错误（原样透传，前端可分支处理） |
