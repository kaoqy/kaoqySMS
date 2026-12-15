# 架构决策记录（ADR）

## ADR-001 上游传输层用 httpx 而不是复用 urllib 客户端

`kitesim-tool` 里的客户端是 stdlib `urllib`。本项目换成 `httpx`，理由：

1. 统一超时/重试语义（`httpx.HTTPError` 一处捕获）；
2. 测试能用 `respx` 打桩，CI 不需要网络；
3. 与 temp-mail、Telegram 的调用共用一套依赖。

**契约不变**：方法名、路径、请求体、错误码映射与 `kitesim-tool` 完全一致，
`PROMPT.md` §8 是唯一事实来源。

## ADR-002 验证码识别复用 kitesim-tool 的实现

`backend/app/vendor/kitesim/ocr.py` 与 `kitesim-tool/kitesim/ocr.py` 同源，
只把模型路径改成 `backend/data/model.npz`。识别策略（颜色分字 → 20x26 → 1600 模板最近邻 → 门控）
经过实测：单图 78%，门控换图重试后 15/15。

## ADR-003 同步 SQLAlchemy + 同步调度器

v0.1.0 不引入 async ORM 与 Celery：单实例自托管场景，APScheduler + 同步 Session 足够，
且后台任务里可以直接复用同步客户端。多实例部署需要换 Redis + 分布式锁（记在 §20 风险）。

## ADR-004 注册任务用后台线程 + 全局串行锁

`register_batch` 立即返回 `task_id`，实际执行在 `threading.Thread`，用模块级 `_batch_lock` 串行。
理由：注册是长时间多步流程（建箱 → 等邮件 → OCR → 提交 → 登录），不能占用请求线程；
串行是为了做礼貌节流（`register_concurrency` 默认 1）。

## ADR-005 号码卡片在「下单时」就入库，付款成功才置 active

`orders` 与 `numbers` 分离：下单即建 `numbers` 行（`status=unpaid`），
支付确认后才 `active`。好处是后台能直接看到「待支付」的号码与对应订单，
过期时把号码置 `released` 释放，符合上游 20 分钟窗口的语义。

## ADR-006 前台短信走服务端 5 秒缓存 + 按 IP 限流

前端不直连上游。公开接口使用线程安全的进程内滑动窗口；`public_rate_limit` 默认 6 次/分钟/IP，缓存命中同样计入配额。相同号码在窗口内共享一次刷新结果，按客户端的 `limit` 截取。响应提供 `next_refresh_after`，实际拒绝返回 HTTP 429 与 `Retry-After`。上游 429 后进程共享冷却，不自动重放支付等请求。v0.1.4 将上游抓取移出所有短信读取请求，集中到单实例后台错峰任务。

## ADR-007 设置以 DB 为准、env 为默认

`settings_store.DEFAULTS` 来自 env，`settings` 表覆盖。敏感项（bot token、邮箱密码）读取时打码，
写入时若含 `*` 则视为「未修改」。好处：管理员改配置不用重启容器。


## ADR-008 时间语义：到期时间按上海时间兼容存量，API 带偏移

- 无偏移的上游服务时间与既有有效期数据库裸值按 Asia/Shanghai 解释，带偏移的上游值先转换。对外 `expire_at` 统一返回带时区偏移的 ISO 8601；不依赖部署机或浏览器所在时区。
- 区分号码服务期和订单付款截止。服务期优先取 `serviceExpireTime`，兼容已支付订单中的 `expireTime`；不把 `orderExpireTime` 写入号码有效期。
- `remaining_seconds` / `days_left` 是向下取整的 API 快照；到期判断基于精确时刻，前端以绝对截止时间持续更新显示。未知有效期保留为 `null`。
- 其余内部事件时间（例如 `created_at`）仍沿用 UTC 存储，不进行全库时间迁移。


## ADR-009 私有预付池与加法迁移（v0.1.4）

- `create_all` 建新表，启动事务显式增加旧表缺少的列和索引；不用重建旧表，不改服务期时间语义。
- 兑换锁定 SQLite 写入事务，按条件认领号码与扣次数，并写审计和流水；同一用户、号码、兑换码重试不再扣次数。码本体仅存摘要，不可取回明文；用前四、后四做展示。候选展示隐藏后四位，管理员任意文本标签不提前暴露。
- 站点用户和管理员使用隔离会话；分配与公开互斥。私有短信仅对所属用户读取，且必须能确定其时间晚于号码归属时间，不转移历史记录。兑换码 `duration_days` 是运营元数据，不伪造上游有效期。
- 站点 Telegram 只使用同一部署的共享 Bot，私聊需用站外短期码验证；管理员只接收明确选入的私有短信及可选日报。公开过的短信不转发，每条短信的用户/管理员发送状态独立持久化。
- SOCKS5 仅管理员操作，解析到账号后绑定该业务操作；失效不直连、不轮换。探测只连已配置的 KiteSim HTTPS 网站；Telegram 与邮箱各用原有独立传输。

## ADR-010 NodeLoc OIDC、注册配额与可兑换库存（v0.1.5）

- OAuth 使用服务端配置的 client secret，浏览器只接触授权码；state、PKCE verifier、nonce 均落短期表，回调一次性消费。ID Token 必须验签并核对 issuer/audience/expiry/nonce，userinfo 的 `sub` 必须与 ID Token 一致。OAuth 用户以 `(issuer, subject)` 唯一识别；已验证邮箱只用于关联尚未绑定其他 OAuth 身份的本地账号，不覆盖密码。
- 首次 OAuth 登录创建 `password_set=false` 用户，敏感站点接口统一依赖 `current_user_ready`；`complete-password` 完成后轮换 `auth_version`。旧站点用户迁移默认 `password_set=true`，保持原有登录。
- 注册配额默认 0（不限制）以兼容存量部署；每日按上海自然日、每小时为滚动窗口。管理员用户列表禁用账号时递增 `auth_version`，与站点会话校验一致。
- 可兑换池额外要求已知到期时间大于 30 天，避免发放即将到期的库存。管理员号码记录在私有号剩余不足 30 天时返回 `renewal_pending` 提示；不伪造或修改上游服务期。
- 代理订阅只接受管理员提交的 HTTP(S) URL，服务端限时限量读取，不跟随重定向；解析后仍走既有代理校验、加密和去重。导入结果不回显凭据。

## ADR-011 双有效期、用户续期与 MCP（v0.1.6）

- **两条时间轴**：`numbers.expire_at` 只表示 KiteSim 的真实服务期，供库存筛选和管理员操作；`numbers.user_expire_at` 表示站点用户按兑换码时长计费的使用期。前台接口一律用后者生成 `expire_at/days_left`，库存筛选继续依赖前者（> 30 天）。升级时已分配号码一次性把 `expire_at` 复制到 `user_expire_at`，不改变存量用户剩余时间；之后续期只累加用户时间轴。
- **续期幂等**：同一号码允许多条流水，`user_redemptions` 在启动迁移中重建以去掉 `number_id` 唯一约束，并新增 `kind/days/expire_after`。续期要求上游号码仍生效；同一 `(user, number, code)` 重放返回原流水，避免重复延长。上游真实续费仍由管理员发起订单。
- **真实续费提醒是派生状态**：`needs_upstream_renewal = user_expire_at > expire_at 或上游已到期`，不另存布尔值；用户续期成功后通过 BackgroundTasks 发送一次 Telegram 提醒，每日任务再汇总，任务本身不修改任何号码时间。
- **API Key 只存哈希**：`ksms_` + 32 字节随机串，明文只在创建响应出现一次；`number_ids` 为 `null`（全部）或显式列表，鉴权时同时校验 Key 归属、用户状态和号码归属，避免越权读取他人号码。Key 失效统一 401，不泄露具体原因。
- **MCP 直接刷新**：工具调用在请求线程内调用既有 `fetch_and_store`，仍走全局上游节流；成功或失败后都调用 `PollPlan.restart` 把该号码的下一轮排期设为当前时刻 + 间隔，因此不会与后台扫描叠加。`PollPlan` 增加内部锁，因为 MCP/前台线程会与串行 sweep 并发重排同一字典。
- **设置校验按开关生效**：OAuth 的 Issuer/Scopes/Client ID/Secret 只在显式启用时强制合法；未启用时允许空值，修复关闭状态下整页无法保存的问题，同时保留对非空非法值的拒绝。


## ADR-012 公开号码按需刷新与私有轮询密度（v0.1.7）

- **分离两类号码的上游成本**：公开号码的短信只服务访客浏览，不再占用后台队列；每次短信请求最多触发一次上游查询，用每号码单调时钟强制至少 40 秒间隔，并用“in-flight 集合 + 缓存直返”保证并发请求不重复。私有号码由用户实际使用，保留后台轮询，但间隔改为可配置的高/低密度窗口，并依据 `idle_polls` 对空闲号码退避。
- **计数落在号码行**：`poll_count` 只在该号码成功解析一次上游响应后加一，失败不计数；`idle_polls` 在无新短信时累加、有新短信时清零。两者由后台与按需刷新共享，管理端据此观察成本。
- **代理订阅按协议过滤**：订阅解析先识别 Clash YAML / Base64 / 纯文本，再只保留 `socks5`、`http`、`https`；其他协议无法被 httpx 使用，计入 `unsupported` 而不是报错。`Proxy.scheme` 参与账号绑定与 `httpx.Proxy` 构造，凭据仍只加密入库。
- **OAuth 对外地址显式化**：反代后的 `request.base_url` 不可信，回调优先使用管理员配置的 `public_base_url`，其次 `X-Forwarded-Proto/Host`，最后才回退请求地址；授权码交换复用同一 `redirect_uri`，避免两处不一致。


## ADR-013 公开号码快照与 OAuth 对外地址（v0.1.8）

- **快照与刷新分离**：公开短信接口只读内存快照，永不等待上游。`public_feed` 以每号码单调时钟控制最小间隔（默认 40 秒，最低 30），到点且无在途查询时启动守护线程；线程使用独立 `session_scope` 调用既有抓取逻辑，成功后整体替换快照，异常保留旧快照。这样前台刷新与并发访问不会被上游超时或限流阻塞。
- **刷新按钮移除**：公开页面不提供手动刷新、自动刷新或倒计时；数据更新由后台查询完成，下次打开页面自然看到新快照。限流仅作为防滥用保护，不再驱动前端倒计时。
- **OAuth 地址推导顺序**：显式配置 > 站点公开地址 > 同主机 Origin/Referer > Forwarded > X-Forwarded-Proto/Host > TLS 提示 > request.base_url；浏览器协议优先于可能写错的代理头。公网域名在无任何可信头时按 https 生成，避免 NodeLoc 登记的 https 回调失配。状态接口返回实际 `callback_url`，设置页据此诊断。


## ADR-014 固定私有轮询与可选 Turnstile（v0.1.9）

- **25–45 秒固定区间**：私有号码各自持有下一次时间，取消时段与空闲倍率，规则简单且每个号码互不拖累；公开开关变化时通过 API 同步清理排期与公开快照，后台 sweep 每轮仍按当前 `is_public=false` 候选裁剪计划。
- **短信去重批量化**：`remote_id` 去重从逐条 `SELECT` 改为一次 `IN` 查询加内存集合；数据库唯一约束保留作为并发兜底。
- **账号代理在创建时绑定**：手动添加与批量注册都在创建账号行时写入 `proxy_id`，后台注册线程沿用既有 `account_ops.get_client` 走代理；无效代理在提交前拒绝。选号以 `has_numbers=false` 过滤，前端再兜底过滤旧接口数据。
- **Turnstile 为可选保护层**：只有启用时才要求站点登录/注册令牌并调用 Cloudflare `siteverify`；失败返回 400，不触碰管理员会话、MCP 与号码接口。Secret 使用既有加密与掩码机制。
