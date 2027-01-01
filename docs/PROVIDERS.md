# 上游 Provider 插件开发指南（v0.3.0）

kaoqySMS 是可扩展的在线接码平台：每个上游是一个**内置插件**，平台层
（routers / services / jobs）只经插件接口与注册表访问上游，不直接依赖
某个上游的 client。现有 KiteSim 已拆为第一个内置插件。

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

## 数据迁移

`accounts/numbers/orders` 新增 `provider VARCHAR(32) NOT NULL
DEFAULT 'kitesim'`。`init_db` 幂等加列（旧行由 DEFAULT 回填）+
空串兜底回填 + 建索引；新库由 ORM 直接建列。无需手工迁移，
升级后首次启动自动完成，重复启动无副作用。
