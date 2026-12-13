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
