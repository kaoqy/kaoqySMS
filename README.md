# kaoqySMS

自托管的**个人号码与短信收件箱面板**。
把你**自己名下、自己付费**的海外号码，做成一个好看的面板：免登录看号码与短信、后台一键注册或手动添加账号、
选号下单拿支付宝付款链接、付款后自动开通、短信自动入库并推送到 Telegram。

`v0.1.2` · MIT · 零 env 配置 · 一条命令部署

> **它管的是你自己的号。** 只管理你本人注册并付费的账号，号码走上游官方接口真实购买，
> 只接收你自己号码的短信，不代收、不转售、不共享；前台公开默认关闭。
> 对上游全程限速（最小间隔 300ms、并发 ≤2），邮箱走 temp-mail 官方管理员 API。

---

## 截图

| 前台号码墙 | 短信详情 |
|---|---|
| ![号码墙](docs/screenshots/01-public-home.png) | ![短信详情](docs/screenshots/02-public-sms.png) |

| 后台概览 | 账号池（含查看密码 / 手动添加） |
|---|---|
| ![概览](docs/screenshots/03-admin-dashboard.png) | ![账号池](docs/screenshots/04-admin-accounts.png) |

| 选号下单 | 生成支付宝付款链接 |
|---|---|
| ![选号](docs/screenshots/05-admin-order-new.png) | ![支付](docs/screenshots/05b-admin-pay.png) |

| 我的号码 | 订单 |
|---|---|
| ![号码](docs/screenshots/06-admin-numbers.png) | ![订单](docs/screenshots/08-admin-orders.png) |

| 设置（全部可改，立即生效） | 初始化向导 |
|---|---|
| ![设置](docs/screenshots/07-admin-settings.png) | ![向导](docs/screenshots/12-setup-wizard.png) |

<details>
<summary>更多截图（订单 / 日志 / 手机端）</summary>

| 审计日志 | 后台登录 |
|---|---|
| ![日志](docs/screenshots/09-admin-logs.png) | ![登录](docs/screenshots/13-admin-login.png) |

| 续费 · 选套餐 | 续费 · 支付宝付款 |
|---|---|
| ![续费套餐](docs/screenshots/14-renew-options.png) | ![续费支付](docs/screenshots/15-renew-pay.png) |

| 查看账号密码 | 手机端 |
|---|---|
| ![密码](docs/screenshots/10-admin-password.png) | ![手机](docs/screenshots/11-mobile-home.png) |

</details>

---

## 一键部署

```bash
curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/install.sh | bash
```

Windows（PowerShell）：

```powershell
irm https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/install.ps1 | iex
```

装完打开 `http://<你的IP>:8000`，会**自动进入 `/setup` 初始化向导**：

1. 设置管理员用户名 + 密码
2. 填 temp-mail 接口地址与管理员密码（可留空，之后在设置里补）
3. 完成即自动登录

**不需要写任何 env 文件。** 实例密钥（JWT 签名 / 字段加密）首次启动自动生成并存到 `data/instance.json`，重启复用。

可选变量：`KAOQYSMS_DIR`（安装目录，默认 `~/kaoqysms`）、`KAOQYSMS_PORT`（默认 8000）、
`KAOQYSMS_TAG`（默认 `latest`，也可钉 `0.1.1`）、`KAOQYSMS_GHCR_TOKEN`（镜像仍是私有时用它登录）。

## 一键更新

```bash
curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/update.sh | bash
```

Windows：

```powershell
irm https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/update.ps1 | iex
```

更新脚本会：**先把 `data/kaoqysms.db` 备份到 `data/backups/`（保留最近 5 份）** → 拉新镜像 → 重启容器 →
等健康检查 → 打印当前版本。数据目录 `./data` 不动，账号、号码、短信、配置全保留。

指定版本：`KAOQYSMS_TAG=0.1.1 curl -fsSL …/update.sh | bash`

---

## 功能

**前台（免登录）**
- 号码卡片墙：大号等宽号码、国家/标签、剩余天数、短信条数、最后短信时间
- 点进号码看聊天气泡式短信列表，5 秒冷却的刷新 + 自动刷新
- 命中验证码自动高亮成可点复制的 chip
- 只显示你设为 `is_public` 的号码，`public_slug` 用 nanoid 不可遍历

**后台**
- **账号池**：一键注册（temp-mail 建箱 → 邮箱取码 → OCR 图形验证码 → 注册 → 自动登录）
- **手动添加账号**：直接填已有邮箱 + 密码，可选立即登录拿 token（不必走自动注册）
- **查看密码**：账号行点眼睛图标 → 明文回显（每次查看都写审计日志）
- **选号下单**：拉一批号码 → 换一批 → 选套餐（$1 试用档自动推荐、已买过的置灰）→ 下单 → 支付宝付款链接 + 倒计时
- **已完成支付**：自动查渠道结果 + 二次确认订单生效 → 号码进入「我的号码」
- **我的号码**：公开开关、短信查看/抓取、订单信息、**剩余天数**（≤7 天警示）
- **同步号码**：手动添加/重新登录的已有账号，自动把上游已买的号码拉进本地（也可手动点「同步号码」）
- **续费**：号码行点「续费」→ 选套餐 → 生成支付宝续费支付链接 → 付款后到期时间自动延长
- **设置**：Telegram、temp-mail、轮询参数、保活窗口、$1 套餐 ID、默认支付方式、限速、改密码 —— 全部存数据库，改完立即生效
- **审计日志**：谁在什么时候做了什么

**后台任务**
- 短信轮询：热号 5s / 温号 60s / 冷号按需
- 订单轮询：待支付单自动查结果，20 分钟窗口过期自动取消并释放
- 每日保活：每个账号在 02:00–06:00 窗口内随机时刻重新登录（先探活省一次 OCR）

---

## 升级说明

`v0.1.2` 相比 `v0.1.1`：**数据库结构未变**（没有新增/删除任何列），`update.sh` 覆盖即可，老数据不用迁移。

- 修复：手动添加的已有账号看不到「我的号码」→ 现在添加/重登后**自动同步**上游订单（也可手动同步）
- 新增：号码**剩余天数**（`days_left` / `renewable` / `expiring_soon`）
- 新增：号码**续费**（`GET /admin/numbers/{id}/renew-options` + `POST /admin/numbers/{id}/renew`），
  生成的支付宝链接与购买走同一套通道，付款确认复用 `/admin/orders/{order_no}/check`
- 全新主题化 UI（所有页面重做）

> v0.1.1 相比 v0.1.0：账号表结构未变，新增手动添加账号与查看密码接口 + 整套新 UI。

---

## 说明

- 数据都在 `./data`：`kaoqysms.db`（SQLite）、`instance.json`（实例密钥）、`backups/`（更新前备份）。备份这个目录即可。
- **千万别删 `data/instance.json`**：账号密码是用它的密钥加密的，删了旧数据就解不开（会显示"该账号没有保存密码"）。
- 忘记管理员密码：跑 `python scripts/seed_admin.py --password 新密码`（容器内），或删掉库里 `admin_users` 行后重新访问 `/setup`。
- 常见问题：`9116` 说明该账号已有生效号码（平台限制一个账号一个号）；`9108` 说明有未支付订单先去订单页取消；`9105` 说明号码被别人买走了，点「换一批」。
- 手动添加的账号如果没看到号码：点该账号上的「同步号码」（正常情况下添加成功后会自动同步一次）。
- 仅供个人自有账号的自动化与学习，请遵守上游服务条款。

## License

MIT © 2026 kaoqy
