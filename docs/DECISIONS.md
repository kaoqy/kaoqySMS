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

## ADR-006 前台短信走服务端 5s 缓存 + 按 IP 限流

前端不再直连上游。服务端每次冷缓存时同步拉一次上游，5s 内复用，`public_rate_limit` 默认 6 次/分钟/IP。
避免公开页被刷爆，也避免我们的上游账号被限流。

## ADR-007 设置以 DB 为准、env 为默认

`settings_store.DEFAULTS` 来自 env，`settings` 表覆盖。敏感项（bot token、邮箱密码）读取时打码，
写入时若含 `*` 则视为「未修改」。好处：管理员改配置不用重启容器。


## ADR-008 时间语义：内部 UTC，面向用户/上游用「本地裸值」

上游返回的 `expireTime / orderExpireTime / paymentTime` 都是**服务器本地时间的裸字符串**
（无时区），前端直接 `new Date(str)` 会按浏览器本地时区解析。所以：

* **存储**：我们自己生成的时间（`created_at` 等）用 UTC naive（`account_ops.utcnow()`）。
* **与上游时间比较、写会展示给用户的到期时间**：必须用 `account_ops.local_naive()`（服务器本地）。
  否则差 8 小时，会出现「刚下单就提示已过期」或「剩余天数算错」。
* v0.1.2 起：`check_paid` 的过期判断、`numbers.days_left`、`expire_stale`、续费订单的 20 分钟窗口
  全部改用 `local_naive()`；`paid_at/created_at` 等纯展示字段仍保留 UTC（差 8h 仅影响展示文案，
  已在 v0.2.0 计划里统一成带时区 ISO）。
