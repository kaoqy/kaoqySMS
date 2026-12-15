# kaoqySMS 全量改造提示词（给实现 Agent）

> **v0.1.9 增补**：私有号码轮询改为每号独立 25–45 秒固定区间（去峰谷），公开号码保持只读快照与 30 秒后台刷新；短信批量去重；账号池支持创建时选代理、号码计数与空账号过滤；选号自动隐藏占号账号；新增 Cloudflare Turnstile（旋转门）开关与站点登录/注册校验；概览补充今日与账号状态数据；前台加入路由进度条、骨架屏与个人工作台概览。以 `PROMPT.md` 的 v0.1.9 增补和 `docs/API.md` 为准。

> **v0.1.8 增补**：修复反代后 OAuth 回调误用 http（多级推导 + 公网域名自动 https）；公开号码改为纯快照读取，后台按 30 秒以上间隔异步刷新，公开前台移除刷新按钮/自动刷新/倒计时，避免页面卡住。以 `PROMPT.md` 的 v0.1.8 增补和 `docs/API.md` 为准。

> **v0.1.7 增补**：公开号码退出后台轮询、改为 40 秒节流的按需刷新；私有号码轮询密度可在后台按高/低密度时段配置并支持空闲放宽；代理订阅解析支持 Clash YAML 与 SOCKS5/HTTP(S)；兑换目录免登录浏览；号码目录增加“我的私有号码”分组；公开号码累计查询次数统计；新增站点公开地址修复 OAuth 回调不符。以 `PROMPT.md` 的 v0.1.7 增补和 `docs/API.md` 为准。

> **v0.1.6 增补**：在 v0.1.5 基础上增加双有效期（KiteSim 真实服务期仅管理端可见，用户按兑换码获得按月计费的使用期）、用户续期与管理员真实续费提醒、用户 API Key 与 `/api/mcp` MCP 接入（号码范围授权、即时刷新与限速、后台排期重置）、后台站点用户详情/使用期调整/收回号码/API Key 管理，并修复未启用 NodeLoc 时无法保存设置的问题。以 `PROMPT.md` 的 v0.1.6 增补和 `docs/API.md` 为准。

> **v0.1.5 增补**：在 A–F 完成后增加 NodeLoc OAuth2/OIDC（后台配置、同步用户名/邮箱、首次强制设密）、管理员站点用户列表、每日/每小时注册限额、代理 SOCKS 订阅 URL 导入；选号与前台商店改用新台账/卡片布局；兑换池只展示到期时间大于 30 天的号码，私有号码不足 30 天在管理端显示续费 pending 提示。以 `PROMPT.md` 的 v0.1.5 增补和 `docs/API.md` 为准。

> 使用方式：把本文档作为任务提示词交给实现 Agent（需有本仓库写权限）。按阶段顺序执行，每阶段结束跑对应测试。
> 项目根目录：`/home/dsh/Documents/KiteSim/kaoqySMS`
> 技术栈：FastAPI + SQLAlchemy(SQLite WAL) + APScheduler + Vue3/Pinia/VueRouter + Vite。
> 关键约定：响应统一 `{ok, data}` / `{ok:false,error:{code,message}}`；时间库统一走 `backend/app/expiry.py` 与 `frontend/src/utils/time.ts`；DB 初始化是 `Base.metadata.create_all`（只加表/列，不改列类型），新增字段必须给默认值以兼容已有库。

---

## 0. 先读这些源码再动手（必读清单）

- 后端：`app/models.py` `app/main.py` `app/deps.py` `app/security.py` `app/config.py` `app/jobs.py` `app/services/sms.py` `app/services/order.py` `app/services/kitesim.py` `app/services/notify.py` `app/services/settings_store.py` `app/services/account_ops.py` `app/routers/{public,auth,numbers,orders,settings}.py` `app/traffic.py` `app/upstream_throttle.py`
- 前端：`src/router/index.ts` `src/stores/auth.ts` `src/api/{client,types}.ts` `src/layouts/{PublicLayout,AdminLayout}.vue` `src/views/public/{Home,NumberDetail}.vue` `src/views/admin/{Login,OrderNew,Orders,Numbers,Settings}.vue` `src/utils/{time,refresh,useRefreshGate}.ts` `src/components/{SmsList,RefreshButton,ThemeSwitch,CopyButton}.vue`
- 文档：`PROMPT.md` `docs/DEPLOY.md` `docs/DECISIONS.md`；测试：`backend/tests/test_api_public.py` `test_order_flow.py` `test_expiry_and_traffic_core.py`

---

## 阶段 A：公开页「多号码不一起刷新 + 后台轮询 + 上海时段浮动间隔」★最高优先级

### A.1 现状（必须理解，别改错）
- `public.py:list_numbers()` 只查库返回，**不抓短信**；`number_sms()` 每次请求会 `_load_sms()` → `sms_service.fetch_and_store()` 同步抓一次，然后 5 秒 `RefreshCache`。
- `sms_service.poll_hot()` 已是后台调度：`mark_access()` 标记的号码 15s 级高频（`sms_poll_interval` 默认 5s），其余空闲号 60s 一次。
- 用户担心的是：公开详情页访问时若把每个号码都触发 `fetch_and_store`，会与后台轮询/限流叠加，多个号码同时打到上游。

### A.2 目标行为（严格实现）
1. **公开接口只读库，不触发抓取。** `GET /api/public/numbers/{slug}/sms` 删除 `sms_service.fetch_and_store()` 调用，只从 `Sms` 表读取已入库短信；`mark_access(number.id)` 保留（用于后台知道该号被访问，提升后台轮询频率）。`_cache`/`RefreshCache` 可保留 2-5s 短缓存做读聚合，但**不得在请求内调上游**。
2. **抓取一律由后台 scheduler 负责。** 公开访问只做标记；`poll_hot()` 继续按 hot/idle 抓取。前端在公开详情页每次「刷新短信」按钮只请求本地 `GET .../sms`，不再隐含触发上游。
3. **调度器时区与浮动间隔：** `jobs.py:start_scheduler()` 里 `BackgroundScheduler(timezone=...)` 由 `"UTC"` 改成 `settings.tz`（`Asia/Shanghai`），让 `IntervalTrigger`/`CronTrigger` 按上海时间解释。短信轮询 job 改成自定义错峰：
   - 写一个 `sms_interval_seconds()`（放 `services/sms.py` 或新 `app/schedule.py`）：用 `secrets.randbelow` 在白天 **10~30 秒**随机取一个整数；上海本地时间 00:00–05:00 之间取 **30~60 秒**。用 `shanghai_now().hour` 判断。
   - APScheduler 的 `IntervalTrigger` 不支持每次运行后变间隔：改成在 job 函数 `_sms_job()` 末尾用 `sched.modify_job(job_id='sms_poller', trigger=IntervalTrigger(seconds=sms_interval_seconds()))`，或在 `jobs.py` 里自建一个循环调度 `sched.add_job(_sms_job, 'date', run_date=...)` 每次执行后重新安排下一次 run_date=now+浮动秒。二选一，但要**确保配置里已有的 `sms_poll_interval` 语义不冲突**：把设置项说明改为「高频号码最快间隔」，并把真正轮询间隔改为浮动函数（可在 settings 里加 `sms_poll_jitter_day_min/day_max/night_min/night_max`，默认 10/30/30/60）。
   - **多个号码不要都间隔 15s 同时对上游发请求**：`poll_hot()` 里对每个号码再叠加一个 per-number 抖动：每个号码维护 `next_poll_at[number_id]`（进程内 dict），只有 `now >= next_poll_at` 才抓；抓完（无论成功失败）设置 `next_poll_at = monotonic() + jitter`，jitter 在上述时段区间内随机，并对初始时间用 `secrets.randbelow` 打散，避免所有号码同拍。hot 号码取较小区间（如 10~20s），idle 号取较大（如 30~60s），夜间全部 ×2 但不超过 60s。
4. **前端公开页刷新节奏配合后台：** `public/Home.vue` / `NumberDetail.vue` 的 `RefreshButton` 倒计时由后端 `next_refresh_after` / 本地 gate 控制（10~30 秒）即可，不要低于 10 秒；`useRefreshGate` 的 cooldown 与后端 `public_rate_limit` 保持一致。详情页文案说明「短信由后台统一轮询，页面只读取已收到的短信」。
5. **测试：** 新增/改 `test_api_public.py`：mock `sms_service.fetch_and_store`，断言调 `GET .../sms` 时它**不被调用**、只 `mark_access`；`test_expiry_and_traffic_core.py` 加 `sms_interval_seconds()` 白天/夜间区间断言和 per-number 抖动断言。

---

## 阶段 B：修复前面列出的免登录页面问题

按前面清单修（源码位置已核实）：
1. `Home.vue:60` `shortTime(n.expire_at,'upstream')` → `fullTime(...,'upstream')` 显示完整年份（详情页已用 fullTime，保持一致）。
2. `Home.vue:19` 目录更新 `clockTime(updatedAt)` → 显示 `YYYY-MM-DD HH:mm`（用 `fullTime` 或新 `dateTime()`），或保留 `title`。
3. `ThemeSwitch.vue` toggle 变体加 `:aria-pressed="isDark"`（panel 变体已有）。
4. `router/index.ts` 定义 title 但从未写 `document.title`：在全局 `router.afterEach(to => { document.title = `${to.meta.title || ''} · ${settings.app_name}` })`（前端 app_name 可硬编码 kaoqySMS），首页/详情/登录分开。
5. `SmsList.vue:11` 短信时间 `12-12 12:36` 无年份：加完整年份（用 fullTime 或保留缩写在 title 放完整）。
6. `NumberDetail.vue:33` 短信计数 `items.length`：固定 `limit=50` 会误显示为总数 → 后端 `PublicSmsResponse` 增加 `total` 字段（`_load_sms` 返回时带上 `db.query(Sms).filter(...).count()`），前端显示 `total` 并在 `items.length < total` 时标注「最近 50 条」。
7. 未知路径 `router/index.ts:117` `redirect:'/'` 改成渲染一个 NotFound 页（建 `views/NotFound.vue`），保留「返回号码目录」按钮。
8. `Login.vue:38` 去掉预填 `username='admin'`，改成空字符串。
9. 号码展示分组：统一用 `formatPhone()` 显示 `+1 (613) 490-7519`（`utils/format.ts`），复制仍用 `phone_number` 原值。
10. `NumberDetail.vue:63` 最近读取加日期；`Home.vue` 桌面端 Hero 区可压缩；`累计短信` 改名 `公开短信`。
11. 加 `<meta name="theme-color">` 随主题切换更新（`theme/index.ts` toggle 时同步 `document.querySelector('meta[name=theme-color]')?.setAttribute('content', ...)`），已有则忽略。
12. 所有改动保持 `lang="zh-CN"`、favicon、reduced-motion 正常。

---

## 阶段 C：普通用户注册 / 登录（site 用户，独立于 Admin）

### C.1 新模型（`models.py`，全部给默认值，create_all 兼容旧库）
- `User` 表 `site_users`：`id`, `username`(unique, 3-32), `email`(unique, nullable), `password_hash`, `status`('active'/'disabled'), `created_at`, `last_login_at`。
- `RedeemCode` 表 `redeem_codes`：`id`, `code`(unique, index, 大写短码), `package_id`(str, 可空=任意套餐), `duration_days`(int, 默认30), `credit`(int, 该码可兑换次数默认1), `used_count`(int, 0), `max_uses`(int, 默认1), `expires_at`(nullable), `note`, `created_by_admin_id`, `created_at`, `used_at`。
- `UserRedemption` 表 `user_redemptions`：`id`, `user_id`(FK site_users), `code_id`(FK redeem_codes), `number_id`(FK numbers, nullable), `order_no`, `created_at` —— 记录每个用户用哪个码买了哪个号。
- `Number` 增加 `owner_user_id`(int nullable, index) —— 归属站点用户；`is_public` 继续独立控制公开。
- `Account` 增加 `proxy_id`(int nullable) 见阶段 E。
- 用户 session 与 Admin 隔离：`security.create_session_token(subject, kind='user')` 加 `role` claim='user'/'admin'；解出时校验 role。`deps.current_user()` 类似 `current_admin()` 但校验 `role=='user'`，读 `site_users`。新增 cookie `site_session`（httponly, samesite=lax, secure 跟 cookie_secure）。

### C.2 后端接口（新建 `app/routers/site.py`，`main.py` 挂 `API+'/site'`）
- `POST /api/site/register` `{username,password,email?}` → argon2 hash，`status=active`；返回 `{username}`。用户名/邮箱重复报 409。
- `POST /api/site/login` → 校验密码，设 `site_session` cookie，返回 `{username}`；失败计数锁定复用 Admin 策略（简化版即可）。
- `POST /api/site/logout` / `GET /api/site/me`。
- `POST /api/site/change-password`。
- Pydantic schema 加到 `schemas.py`（`SiteRegisterIn`, `SiteLoginIn` 等），密码 8-128 位。

### C.3 前端
- 新 `src/views/site/{SiteLogin,SiteRegister}.vue`（复用 `AuthFrame`），路由 `/login` `/register`（`meta.title`），免登录可达。
- `src/stores/siteAuth.ts`（仿 auth.ts，用 `/api/site/*`），`markSiteAuthed()` 写 localStorage `kaoqysms_site_authed`。
- `PublicLayout.vue` 顶部导航：未登录显示「登录 / 注册」；已登录显示用户名 +「我的后台」+ 退出。
- 路由 guard：`/me` 路由 `meta.site=true`，未登录跳 `/login?next=...`；`/login`/`/register` 已登录跳 `/me`。

---

## 阶段 D：Admin 创建兑换码 + 用户用兑换码购买号码 + 用户后台

### D.1 Admin 兑换码管理
- 后端 `app/routers/redeem.py` 挂 `/api/admin/redeem`：
  - `POST /redeem-codes` 批量生成 `{count, package_id?, duration_days?, max_uses?, expires_at?, note?}` → 返回明文 code 列表（只此一次可读）。
  - `GET /redeem-codes` 列表（页码、状态、已用次数、创建人），脱敏不返回完整码（只显示前4后4）。
  - `PATCH /redeem-codes/{id}` 禁用/改 max_uses/延长过期；`DELETE` 软删（加 `disabled` bool 字段）。
- 前端 `src/views/admin/RedeemCodes.vue`：生成表单 + 列表 + 复制码；`AdminLayout` 导航加「兑换码」组（看 `src/layouts/AdminLayout.vue` 的 `menu` / `groups` computed 数组）。

### D.2 可购买号码（未使用、未公开、隐藏后四位）
- 后端新增 `GET /api/site/available-numbers`：
  - 查 `Number` 表：`status=active`、`is_public=False`、`owner_user_id IS NULL`、`effective_status==active`、未过期；支持 `country`, `page`, `size`。
  - 用 `security.mask_phone()` 隐藏末四位，例如 `+1 (613) 490-****`；返回字段 `{id(不透明 slug), phone_masked, country_code, package_id, label, expire_at}`，**不返回完整 phone_number**。兑换前任意文本标签不返回内容。
- 前端 `src/views/site/Shop.vue`：展示可购买号码列表（脱敏），按国家筛选，点「购买」弹窗确认消耗 1 个兑换码。

### D.3 兑换码购买流程（核心，幂等）
- 后端 `POST /api/site/redeem` `{code, number_id}`：
  1. `current_user` 鉴权。
  2. 事务内 `SELECT ... FOR UPDATE`（SQLite 用 `BEGIN IMMEDIATE` 或依赖单进程串行锁 `threading.Lock`）查 `RedeemCode`：未禁用、未过期、`used_count < max_uses`、package_id 匹配号码套餐（或任意）；号码仍 `owner_user_id IS NULL, is_public=False, status=active, 未过期`。
  3. **不生成上游支付宝支付单**：这是管理员用真实资金预先买好的号池，用户用兑换码直接把号码归属改到 `user.id`：`number.owner_user_id = user.id`，`number.is_public` 保持 false（或按需求默认不公开），`code.used_count += 1`，写 `UserRedemption`，写 `AuditLog(actor='user:xxx', action='redeem')`。
  4. 返回 `{number_id, phone_display(完整), expire_at, sms_count}`（**只在购买成功后才返回完整号码**）。
  5. 并发用全局 `threading.Lock` 或 DB 条件 UPDATE（`UPDATE redeem_codes SET used_count=used_count+1 WHERE id=? AND used_count<max_uses`）保证不超卖；失败整体 rollback。
- 购买后短信查询：`GET /api/site/my/numbers`、`GET /api/site/my/numbers/{id}/sms`（只查库，不抓上游；同阶段 A 原则），`POST /api/site/my/numbers/{id}/refresh` 仅标记访问 + 返回当前缓存，不触发上游。
- 用户后台 `src/views/site/Me.vue`：Tab「我的号码」「收到的短信」「兑换记录」「TG 推送设置」「改密」；号码列表显示完整号码（已购买）、有效期、短信数、查看短信抽屉。

### D.4 全站共用 Telegram Bot（按最终需求）
- 管理员配置一个站点 Bot Token 和可选机器人用户名，用户不提供 Token。用户在 Telegram 启动 Bot 后，输入私聊 Chat ID，回填 Bot 发来的 8 位限时验证码以证明接收权限。
- 接口 `GET/DELETE /api/site/me/telegram` 查看/解绑，以及 `POST /api/site/me/telegram/{bind,verify,test}`。更换私聊验证完成之前旧绑定仍有效。
- 用户只收归属期间新短信，公开号码或已公开过的短信不推送。管理员可选开启每天 09:00（上海时间）的汇总日报，或按私有号码 #ID 白名单接收指定号码短信。用户与管理员的发送记录独立去重。

### D.5 Admin 查看用户订单
- 后端 `GET /api/admin/site-orders`（或复用 `/admin/orders` 加 `owner_user_id` 过滤）：返回 `UserRedemption` join `User` join `Number` join `RedeemCode`，字段 `{id, username, code(脱敏), phone_masked, created_at, expire_at}`；支持按 username/code 搜索。
- 前端 `src/views/admin/SiteOrders.vue`，导航加入口。Admin 的 `/admin/orders` 页保留（上游支付订单），新页单独展示站点用户兑换订单。

---

## 阶段 E：Admin SOCKS 功能并绑定账号

### E.1 数据模型
- 新表 `Proxy` `proxies`：`id`, `name`, `scheme`(默认 socks5), `host`, `port`, `username`(nullable), `password_enc`(nullable, 用 `security.encrypt`), `status`('active'/'disabled'), `note`, `created_at`。
- `Account.proxy_id` FK nullable（迁移默认 NULL 即可）。

### E.2 Admin API（`app/routers/proxies.py` 挂 `/api/admin/proxies`）
- CRUD：`GET /proxies` 列表（密码脱敏）；`POST /proxies`；`PATCH /proxies/{id}`；`DELETE /proxies/{id}`；`POST /proxies/{id}/test` → 用 httpx 通过代理请求 `settings.kitesim_origin`（或固定 `https://api.ipify.org` 校验出口 IP），返回 `{ok, ip?, error?}`，**不要打印密码到日志**。
- `GET /api/admin/accounts/{id}/proxy` / `PATCH /api/admin/accounts/{id}/proxy` `{proxy_id: int|null}` 绑定/解绑。

### E.3 客户端接入（关键）
- `app/services/kitesim.py:KitesimHTTP.request()` 现在用 `httpx.request(...)`；改为支持代理：构造 `httpx.Client(proxy=..., timeout=...)`。代理来自 `KitesimService(account)` 对应的账号。
- `account_ops.get_client(account)`：从 `account.proxy_id` 取 `Proxy` 并解密密码，用 `httpx.Proxy` 的独立认证字段传入凭据，不把密码拼进 URL。没有绑定时直连，绑定失效时不自动降级。
- 影响面：`KitesimHTTP.__init__(..., proxy=None)` 增参数；`login_account()`、`order.py:_kite()`、`sms._fetch_and_store()`、`keepalive`、`register` 都通过 `get_client()`，自动生效；不绕过 `UpstreamThrottle`。
- 依赖：检查 `pyproject.toml`/`requirements`，若缺 `httpx[socks]` 则补上（httpx 的 socks 需 `socksio`）。Dockerfile 构建时确保装上。
- `notify.py` TG 请求**不走**代理（除非用户单独配置），避免混淆。
- 前端 `src/views/admin/Proxies.vue`：列表 + 新增/编辑弹窗 + 测试按钮 + 状态标签；`Accounts.vue` 账号编辑区加「代理」下拉选择（调用 `GET /admin/proxies`）。导航加入口。

---

## 阶段 F：全局收尾（测试 / 文档 / 回归）

1. `backend/tests/` 新增：`test_site_auth.py` `test_redeem_flow.py` `test_proxies.py`；改 `test_api_public.py` `test_expiry_and_traffic_core.py`。重点断言：公开接口不抓上游、兑换码不超卖、用户只能看自己的号/短信、代理绑定后 `get_client` 带 proxy、夜间间隔区间正确。
2. `frontend/tests/runtime.test.cjs` 加新路由可加载的冒烟测试；`npm run build` 必须过（TS 无报错）。
3. `PROMPT.md` §数据模型/§接口/§页面 增补新表/新接口/新页面；`docs/DEPLOY.md` 说明首次迁移（建新表并显式补旧列，无需手工 SQL）、共享 Telegram 配置和 SOCKS 依赖。
4. `docker compose` / `Dockerfile` 若用镜像发布，确认新依赖进镜像；升级说明里提示「改 tag → pull && up -d」前先备份 DB。
5. 回归清单：Admin 登录/下单/公开开关、前台目录/详情/复制/刷新、旧数据（无 owner_user_id、无 proxy_id、裸时间 expire_at）全部正常；`test_api_admin.py` `test_order_flow.py` `test_sms_expiry.py` 全绿。

---

## 实施顺序与依赖

```
A（公开轮询改造，最高优先）
  → B（公开页问题修复）
  → C（site 用户体系）→ D（兑换码/购买/用户后台/TG）
  → E（SOCKS + 绑定账号）
  → F（测试/文档/回归）
```
C/D/E 互不阻塞时可并行，但 A 必须先做（已有线上数据，避免叠加抓取）。

## 验收标准（逐条打勾）
- [ ] 公开详情页任何刷新都不调用上游短信接口；后台日志可见统一轮询仍在工作
- [ ] 白天轮询在 10-30s 浮动、夜间(上海 00-05)在 30-60s；多个号码错峰、不同拍
- [ ] 首页到期时间含年份；目录更新含日期；登录页用户名不预填；未知路径不是空白
- [ ] 用户可注册/登录，且看不到 admin 数据
- [ ] Admin 能批量生成兑换码；用户用码成功把号归到自己名下；并发兑换不超卖
- [ ] 可购列表号码脱敏；购买成功后才在「我的号码」显示完整号
- [ ] 用户只能看自己号码和短信；验证私聊后用同一站点 Bot 接收新私有短信；管理员可选日报或指定私有号码，公开短信不推送
- [ ] Admin 能查看用户兑换订单；能增删改查 SOCKS 并测试连通、绑定到账号，绑定后上游请求走该代理
- [ ] 所有测试与 build 通过，旧库升级不丢数据
