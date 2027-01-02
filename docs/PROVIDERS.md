# 上游 Provider 插件开发指南（v0.4.0）

kaoqySMS 是可扩展的在线接码平台：每个上游是一个**内置插件**，平台层
（routers / services / jobs）只经插件接口与注册表访问上游，不直接依赖
某个上游的 client。现有插件：KiteSim（v0.3.0 拆分）、Dial（v0.4.0）。

## 架构

```
backend/app/providers/
  base.py            # ApiError、ProviderMeta/AccountField 声明、Provider 门面、
                     # ProviderClient 接口、归一化约定
  registry.py        # 注册表：内置注册、启停（settings.providers_enabled）、
                     # 未知插件抛 UNKNOWN_PROVIDER
  kitesim/
    client.py        # KiteSim HTTP 传输 + ProviderClient 实现（节流/代理/支付组装）
    provider.py      # KitesimProvider：元信息/表单、OCR 登录、邮箱注册、订单同步
  dial/
    client.py        # Dial HTTP 传输（前缀回退/宽容解析）+ 认领/伪支付/到期估算
    provider.py      # DialProvider：元信息/表单、key 校验登录、同步、guided 注册
  <your_provider>/   # 新插件照此结构
```

平台路由方式：`Account.provider` / `Number.provider` / `Order.provider`
记录插件 id（旧数据迁移回填 `kitesim`）；选号、下单、续费、支付确认、
短信轮询、保活、同步、代理探测都按行上的 provider 经注册表分发。

兼容垫片：`backend/app/services/kitesim.py` 是指向
`providers/kitesim/client.py` 的模块别名，旧 import 与 monkeypatch
继续有效；新代码不要再 import 它。

## 新增一个插件

### 1. 实现 Client（单账号会话）

继承 `ProviderClient`，实现需要的 canonical 方法。构造时拿到
`ClientContext(token, proxy, account_id)`：token 已解密、proxy 已按
账号绑定解析（`httpx.Proxy | None`），client 不要自己查库。

```python
# backend/app/providers/example/client.py
from ..base import ApiError, ProviderClient

class ExampleClient(ProviderClient):
    provider_id = "example"

    def __init__(self, token=None, proxy=None):
        self.token, self.proxy = token, proxy

    def status(self):            # -> {"id": 上游用户id, "balance": 余额}
        ...
    def available_numbers(self, country):   # -> [{"phone_number", "buy_price"}]
        ...
    def packages(self, country, phone_number):
        # -> [{"id", "buy_price", "duration_type", "duration_value"}]
        ...
    def buy(self, country, phone_number, package_id):
        # -> {"order_no", "phone_number", "country_code", "paid_amount", ...}
        ...
    def order_detail(self, order_no): ...
    def create_payment(self, *, order_no, amount, pay_method_id=None):
        # -> {"pay_url", "pay_form_html", "out_trans_no", "out_trade_no",
        #     "channel_amount", "channel_currency"}
        ...
    def check_payment(self, out_trans_no):
        # -> {"return_code", "result_code", "message", "raw"}
        # 约定：return_code/result_code == "0000" 支付成功；
        #       result_code in ("P000", "9997") 处理中；其余失败。
        ...
    def poll_sms(self, order_id, phone_number):
        # -> {"messages": [{"remote_id", "sender", "receiver",
        #                   "content", "send_time"}], "order_info": {...}|None}
        ...
```

失败统一抛 `ApiError(code, message)`。平台对 code 的通用语义：
`401` token 失效（触发重登）、`429` 限流（带 `retry_after` 进冷却）、
`PROXY_*` 代理错误透传、其余按上游错误处理。未实现的方法默认抛
`PROVIDER_UNSUPPORTED`。

归一化键约定见 `providers/base.py` 文件头；插件可在归一化 dict 里
额外透传原始字段，平台只依赖归一化键。旧版方法名
（`number_packages/buy_number/payment_query/sms/user_info/order_page/
delete_order`）是兼容别名，门面会自动委托，新插件只写 canonical 名。

### 2. 实现 Provider 门面（元信息 + 表单 + 账号级语义）

```python
# backend/app/providers/example/provider.py
from ..base import AccountField, ClientContext, Provider, ProviderMeta
from .client import ExampleClient

class ExampleProvider(Provider):
    meta = ProviderMeta(
        id="example",                       # 全局唯一，落库 provider 字段
        name="Example 上游",
        description="一句话说明",
        version="1",
        countries=(
            {"code": "CA", "name": "加拿大", "assignment": "selected"},
            {"code": "US", "name": "美国", "assignment": "random"},
        ),
        capabilities=("manual_account", "available_numbers", "packages",
                      "buy", "renew", "payment", "sms_poll",
                      "keepalive", "balance", "sync_numbers", "proxy"),
        modes=("manual",),                  # 支持的添加模式 auto/manual
        account_fields=(
            AccountField("email", "邮箱", type="email", modes=("manual",),
                         required_modes=("manual",)),
            AccountField("password", "密码", type="password", secret=True,
                         required_modes=("manual",)),
            AccountField("api_key", "API Key", modes=("manual",), secret=True),
            AccountField("country", "默认国家", type="select",
                         options=({"value": "CA", "label": "加拿大 CA"},)),
        ),
    )

    def create_client(self, context: ClientContext):
        return ExampleClient(token=context.token, proxy=context.proxy)

    def login(self, client, email, password) -> str:
        return client.login(email, password)   # 返回 token，平台落库
```

按需覆写的门面方法（默认实现委托 client）：

| 方法 | 说明 |
| --- | --- |
| `login(client, email, password) -> token` | 账号登录（验证码等上游语义放这里） |
| `register_account(db, account, password, invite, client, hooks)` | 自动注册；`hooks` 提供状态推进/邮箱工厂/登录落库回调 |
| `sync_numbers(db, account, client, hooks)` | 同步上游已有号码，返回 `{imported, updated, total}` |
| `status/balance/keepalive(client)` | 探活与余额 |
| `available_numbers/packages/buy/renew/order_detail/list_orders/cancel_order` | 默认委托 client，可覆写做归一化 |
| `create_payment/check_payment/poll_sms` | 同上 |
| `assignment_for_country(country)` | 默认读 `meta.countries` |
| `is_random_assignment_notice(exc)` | 随机分配提示识别（默认 False） |
| `error_hint(exc)` | 错误码 → 管理员提示文案 |
| `default_pay_method_id()` / `recommended_package_id()` | 默认支付方式 / 推荐套餐 |
| `cooldown_remaining()` / `probe_proxy(proxy)` | 限流冷却 / 代理连通性探测 |
| `validate_account_fields(mode, values)` | 默认按声明校验，可覆写追加语义校验 |

表单声明 `AccountField`：`name/label/type(text|password|email|select|
textarea)/required/modes/required_modes/placeholder/help/secret/options`。
前端按声明动态渲染添加账号表单；后端按声明校验（未声明字段、模式不符、
必填缺失、select 越界、非字符串都报 `422 VALIDATION`）。

### 3. 注册

在 `providers/registry.py` 的 `ensure_builtins()` 里加一行内置注册
（与 kitesim 并列）。运行时也可 `register_provider(ExampleProvider())`
（测试常用），重复注册抛 `ValueError`，`replace=True` 可替换。

## 启停语义

启停状态存 settings 键 `providers_enabled`（`{provider_id: bool}`，
未配置默认启用），经 `PATCH /api/admin/providers/{id}` 修改。
停用后：不能新增账号、自动注册、选号、购买/续费下单
（`409 PROVIDER_DISABLED`）；已有账号的登录、保活、短信轮询、
支付确认、同步、列表筛选不受影响，避免数据 stranded。

## API 契约（前端对接）

所有响应沿用信封 `{ok: true, data: ...}` / `{ok: false, error: {code, message}}`，
管理员接口需登录。现有路径/字段不变，只增字段。

### 插件列表与启停

`GET /api/admin/providers` → `data: {items: [Provider], total}`
`GET /api/admin/providers/{id}` → `data: Provider`（未知 404 `UNKNOWN_PROVIDER`）
`PATCH /api/admin/providers/{id}` body `{enabled: bool}` → `data: Provider`

```jsonc
// Provider
{
  "id": "kitesim", "name": "KiteSim", "description": "...", "version": "1",
  "countries": [{"code": "CA", "name": "加拿大", "assignment": "selected"},
                {"code": "US", "name": "美国", "assignment": "random"}],
  "capabilities": ["auto_register", "manual_account", "available_numbers",
                   "packages", "buy", "renew", "payment", "sms_poll",
                   "keepalive", "balance", "sync_numbers", "proxy"],
  "modes": ["auto", "manual"],
  "account_fields": [{"name": "email", "label": "邮箱", "type": "email",
                      "required": false, "modes": ["manual"],
                      "required_modes": ["manual"], "placeholder": "...",
                      "help": "...", "secret": false, "options": []}],
  "enabled": true,
  "accounts_count": 3, "numbers_count": 2, "orders_count": 5
}
```

### 添加账号（统一接口）

`POST /api/admin/accounts/add`

```jsonc
{
  "provider": "kitesim",          // 插件 id，默认 kitesim
  "mode": "manual",               // auto | manual
  // manual: email/password/note/try_login
  "email": "a@example.com", "password": "...", "note": "", "try_login": true,
  // auto: count/password(可空随机生成)/invite/country
  "count": 1, "invite": "", "country": "CA",
  // 代理选择（三选一）
  "proxy_mode": "random",         // none=直连 specified=指定 random=启用池随机
  "proxy_id": null,               // 仅 specified 时传
  // 插件声明的额外字段（与顶层同名合并，顶层优先）
  "fields": {"api_key": "..."}
}
```

响应 `data`：

```jsonc
{"mode": "manual", "provider": "kitesim", "account_ids": [12],
 "task_id": null, "account": { /* 账号对象，含 provider/proxy_id */ },
 "login": {"ok": true, "message": "..."}, "proxy_ids": [null]}
// auto 时 account/login 为 null，task_id 为注册任务 id，
// proxy_ids 为每账号实际绑定的代理（random 时逐个抽取结果）
```

旧接口保持兼容并同样支持 `provider/proxy_mode/fields`：
`POST /api/admin/accounts`（manual，响应 `{account, login}`）、
`POST /api/admin/accounts/register`（auto，响应
`{task_id, account_ids, provider, proxy_ids}`）。

`proxy_mode` 省略时保持旧行为：有 `proxy_id` 等于 specified、无等于 none。
冲突组合（none/random 带 proxy_id、specified 缺 proxy_id）报
`422 VALIDATION`；random 但代理池无启用且配置有效的代理报
`422 PROXY_POOL_EMPTY`（不静默直连）。

### 列表筛选与 provider 字段

`GET /api/admin/accounts|numbers|orders?provider=<id>` 按插件筛选
（未知 id 报 `422 UNKNOWN_PROVIDER`；停用的插件仍可筛选）。
账号/号码/订单对象均带 `provider` 字段；账号另带
`upstream_user_id`（与旧 `kitesim_user_id` 同值）。
选号 `GET /api/admin/accounts/{id}/available-numbers` 响应 `data.provider`
及每个 item 的 `provider` 为账号所属插件；下单/续费/支付确认/重新生成
支付链接的响应同样带 `provider`。下单按账号 provider 路由，无需传参。

### 错误码

| code | HTTP | 场景 |
| --- | --- | --- |
| `UNKNOWN_PROVIDER` | 422（插件详情/启停为 404） | provider id 未注册 |
| `PROVIDER_DISABLED` | 409 | 插件已停用仍尝试新增/选号/下单 |
| `PROVIDER_UNSUPPORTED` | 422 | 插件不支持该能力/模式 |
| `VALIDATION` | 422 | 表单字段校验失败、代理选择冲突 |
| `PROXY_POOL_EMPTY` | 422 | random 模式代理池为空 |

## Dial 插件（getdial.ai，v0.4.0）

Dial 是美国 Virtual 号上游：**每账号仅一个手机号，注册/添加账号即
领取号码，不做选号下单**（后台选号页不出现 Dial）。月租 $1.50
自动从 credit wallet 余额扣费续期（auto-renew from balance），注册
赠金 $5（开通扣首月后余额 $3.50，约可用 3 个月）；余额变负后
Virtual 号 7 天宽限（期间继续扣费、号码可用），宽限结束仍为负则
释放且不可恢复，充值回正重置宽限；Dial 会提前约 7 天及余额归零时
邮件提醒。无绑卡自动充值证据（saved payment methods 用于手动
top-up）。平台侧续费只是延长认领/使用时长，绝不新购上游号码。

### 接入方式

1. **手动 API Key**（`mode=manual`）：填邮箱 + `sk_live_` key
   （`fields.api_key`，加密存 `accounts.provider_fields_enc`）。
   平台用 `GET /account` + `GET /billing` 校验后自动同步号码。
2. **Guided pending 注册**（管理员专用端点，逐步推进）：
   `POST /api/admin/accounts/dial/register/start {email, coupon?}` →
   `/verify-email {account_id, code}` →
   `/register-number {account_id, phone_number}` →
   `/verify-number {account_id, code}`。
   状态存 `register_state` 的 `dial_pending_coupon` /
   `dial_awaiting_email_code` / `dial_awaiting_phone` /
   `dial_awaiting_sms_code`；`registrationId`/`verificationId`/
   API Key/coupon 加密存 `provider_fields_enc`，审计日志绝不记录
   code/key/coupon。当前上游新注册暂停（403，需 coupon，
   disposable 域名被拒）：start 遇 403 时账号留在
   `dial_pending_coupon` 并返回提示，拿到 coupon 后用同一邮箱再次
   start 续跑；平台不绕过 coupon/风控。邮箱验证码一步若已拿到
   API Key 且手机号已验证，直接激活+同步；否则绑定手机号收短信码，
   验证成功保存 key、激活并同步。每账号一手机号、同号不能绑多账号
   （上游校验）。邮箱全局唯一：pending 账号可续跑，其余冲突友好报错。

### 同步与真实到期估算

`sync_numbers` 拉 `GET /numbers` + `GET /billing`，**只导入第一个
号码**，多余号码在结果 `ignored` 里报告；余额写回 `Account.balance`，
号码 `upstream_id` 为上游 numberId（轮询/发送以它为准，
`order_no=dial-{upstream_id 截断}`，不伪造订单号）。

`expire_at` 为真实到期估算（假设不再充值）：真实到期 =
余额耗尽 + 7 天宽限，billing 的 `numbers[].releaseAt` 优先；否则以号码 `createdAt` 为月锚点，当前月已付费到下一锚点，
余额还能覆盖 `floor(balance/1.50)` 个后续锚点，第一个扣费失败的
锚点 +7 天宽限即释放时刻（余额 $3.50 → 开通后约 3 个月 +7 天）；
无 `createdAt` 时从同步时刻起算 `(balance+1.50)/1.50` 个月
（30 天/月，封顶 12 个月）。充值后重新同步即可刷新估算。

### 领取 / 续费 / 伪支付

- 添加账号（手动 key 或 guided 注册完成）即自动同步领取号码；
  后台选号下单不提供 Dial 入口。
- 套餐按剩余真实到期生成：整月 `dial-m<n>` + 到到期日的按天
  `dial-d<n>`，任何套餐结束时间都不超过真实到期；下单/续费时
  服务端再次校验，超期直接报错不下单。
- buy 认领该号码（复用本地号码行），create_payment 为伪支付占位
  （`pay_url=dial-pseudo://...`），check_payment 恒成功、
  order_detail 恒 `order_status=2`，走现有 `check_paid` 激活；
  续费只续平台认领时长，绝不把 `expire_at` 延长过真实到期。

### 短信收发与轮询间隔

- 收短信：`GET /messages?direction=inbound&numberId=...`，上游无
  otpCode，验证码靠平台现有提取。私有号轮询 5–15 秒（kitesim
  保持 25–45 秒）；公开号访问触发刷新，Dial 间隔默认 10 秒、
  下限 5 秒（设置 `dial_public_refresh_interval`，kitesim 保持
  默认 40 秒/下限 30 秒）。
- 发短信权限矩阵（后端拦截，不只是前端隐藏）：
  公开号码 `POST /api/site/public-numbers/{slug}/sms/send`
  必须登录站点用户（未登录 401）；私有号码
  `POST /api/site/my/numbers/{id}/sms/send` 仅持有者
  （非持有者 404）且使用期有效；管理员
  `POST /api/admin/numbers/{id}/sms/send` 任意生效号码。
  校验号码 active + `sms_send` capability（kitesim 不支持，
  前端不显示任何发信/发信箱入口）。
  **配额每上游账号 50 条、所有发送者合并计数**（按
  `direction=outbound` 且 `send_status != failed` 的 Sms 计数，
  达限拦截），成功落库 outbound 并返回 `sms_send_quota
  {used, limit: 50, remaining}`，号码列表/详情序列化同样带
  `can_send` 与该字段。失败记录保留在发信箱
  （`send_status=failed`）但不占配额。
- 发信箱：站点用户 `GET /api/site/my/outbox` 只看自己发送的
  （分页）；管理员 `GET /api/admin/sms/outbox` 看全部（可按
  `number_id` 过滤，带发送者）。outbound 短信绝不进公开页/
  站点收件箱/MCP。注意 Virtual 号向美国号码发短信可能因
  **10DLC** 注册要求被上游拒绝，错误原样透传且不占配额；
  发送非幂等，平台不自动重试。

### 传输与错误分类

Base `https://api.getdial.ai`（`DIAL_BASE` 可覆盖），Bearer key；
路径 `/v1/...`，404 时回退 `/api/v1/...` 并记住成功前缀。响应宽容
解析（裸数组、`phoneNumbers`/`phoneNumber`/`status` 别名、
`balanceCents`/`balance`、嵌套 `account`、error 字符串/对象、
双层 `data`）。错误分类：401 auth、402 余额不足 business、
403 注册暂停 business、409 冲突 business、429 rate_limited
（带 Retry-After）、5xx transient。

## 数据迁移

`accounts/numbers/orders` 新增 `provider VARCHAR(32) NOT NULL
DEFAULT 'kitesim'`。`init_db` 幂等加列（旧行由 DEFAULT 回填）+
空串兜底回填 + 建索引；新库由 ORM 直接建列。无需手工迁移，
升级后首次启动自动完成，重复启动无副作用。

v0.4.0 Dial 另加三列（同样幂等迁移）：`accounts.provider_fields_enc`
（插件 secret/extra 字段加密 JSON，默认空）、`numbers.upstream_id`
（上游号码 id，可空）、`sms.direction`（inbound/outbound，旧行默认
inbound）。
