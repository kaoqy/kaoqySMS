# kaoqySMS

自托管的**个人号码与短信收件箱面板**。
把你**自己名下、自己付费**的海外号码，做成一个可视化面板：免登录看号码与短信、后台一键注册账号、
选号下单拿支付宝付款链接、付款后自动开通、短信自动入库并推送到 Telegram。

`v0.1.0` · MIT · Docker 一键部署 · **零 env 配置**（首次启动走进导向导，之后全在后台设置里改）

> ### 这是「我自己的号、我自己看」的工具
> * 只管理**你本人注册并付费**的账号，密码由你自己持有；
> * 号码全部通过上游官方接口**真实购买**，不绕过支付；
> * 只接收**你自己购买的号码**收到的短信，**不代收、不转售、不共享给第三方**；
> * 前台公开功能**默认关闭**，是「我在手机上看一下」的便利，不是对外接码服务；
> * 对上游全程限速（最小间隔 300ms、并发 ≤2、账号操作串行），做一个守规矩的客户端；
> * 邮箱走 temp-mail **官方管理员 API**（有凭据、走鉴权），不破解任何验证码。

---

## 一键安装

```bash
curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/install.sh | bash
```

Windows（PowerShell）：

```powershell
irm https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/install.ps1 | iex
```

脚本会：检查 docker → 建 `~/kaoqysms` → 写 `docker-compose.yml` → 拉镜像 → 启动 → 等健康检查 → 打印访问地址。
可选变量：`KAOQYSMS_DIR`（安装目录）、`KAOQYSMS_PORT`（默认 8000）、`KAOQYSMS_TAG`（默认 `latest`，也可钉 `0.1.0`）、`KAOQYSMS_GHCR_TOKEN`（GHCR 包还是私有时用它登录）。

> **镜像可见性**：GHCR 的 package 默认是私有的。如果 `docker pull` 报 403/unauthorized，
> 要么去 GitHub → Packages → kaoqysms → Settings 把可见性改成 Public，
> 要么先登录：`echo <你的PAT> | docker login ghcr.io -u kaoqy --password-stdin`。

### 首次启动：初始化向导（不需要任何 env）

打开 `http://<你的IP>:8000`，会自动跳到 **`/setup`**：

1. **管理员**：用户名 + 密码（≥8 位）
2. **邮箱接口**：temp-mail 地址 + 管理员密码 + 域名（**可以留空**，之后在设置里补）
3. 完成后自动登录进入后台

> 实例密钥（JWT 签名 / 字段加密）首次启动自动生成并存到 `data/instance.json`，
> 重启后复用 —— 所以**不需要配置 `SESSION_SECRET` / `FERNET_KEY`**。

之后所有配置都在后台 **设置** 页：Telegram、temp-mail、轮询间隔、保活窗口、上游套餐与支付方式、管理员密码。
**改完立即生效，不用重启容器。**

---

## 手动安装（docker compose）

```bash
git clone https://github.com/kaoqy/kaoqySMS.git && cd kaoqySMS
docker compose up -d          # 不需要 .env
```

或者直接：

```bash
docker run -d --name kaoqysms -p 8000:8000 \
  -e TZ=Asia/Shanghai -e DATA_DIR=/data \
  -v $(pwd)/data:/data \
  ghcr.io/kaoqy/kaoqysms:0.1.0
```

---

## 功能

**前台（免登录）**
- 号码卡片墙：号码 / 国家 / 剩余天数 / 短信条数 / 最后一条时间
- 点进号码看短信列表，5 秒冷却的「刷新」，可开自动刷新
- 命中验证码自动高亮成可点复制的 chip
- 只显示你主动设为 `is_public` 的号码；`public_slug` 用 nanoid，不可遍历

**后台（管理员）**
- 账号池：一键注册（temp-mail 建箱 → 取邮箱码 → OCR 图形验证码 → 注册 → 自动登录）
- 选号下单：拉一批号码 → 换一批 → 选套餐（$1 试用档自动推荐）→ 下单 → 支付宝付款链接
- 「已完成支付」：自动查渠道结果 + 二次确认订单生效 → 号码进入「我的号码」
- 我的号码：公开开关、短信查看/抓取、订单信息
- 设置：Telegram、temp-mail、轮询参数、保活窗口、上游套餐/支付方式、改密码
- 审计日志：谁在什么时候做了什么

**后台任务（APScheduler）**
- 短信轮询：热号 5s、温号 60s、冷号按需
- 订单轮询：待支付单自动查结果，20 分钟窗口过期自动取消并释放
- 每日保活：每个账号在 02:00–06:00 窗口内**随机时刻**重新登录（先探活，省一次 OCR）
- 邮箱健康检查、号码过期清扫

---

## 配置（全部可在后台改）

| 位置 | 内容 |
|---|---|
| `/setup` 向导 | 管理员账号、temp-mail 地址/管理员密码/域名（首次启动） |
| 后台「设置」 | Telegram、temp-mail、短信/订单轮询间隔、前台限流、保活开关与窗口、$1 套餐 ID、默认支付方式、最小请求间隔/并发、管理员密码 |
| `data/instance.json` | 自动生成的实例密钥（JWT / 加密），**别删**，删了会导致已存密码解不开 |
| 环境变量（可选） | 只有 `TZ` / `DATA_DIR` / `PORT` 值得设；其余都能在界面上改 |

`.env.example` 里列的是**可选覆盖项**，不填完全能跑。想用 env 固定某些值（比如 CI 里自动建管理员）也可以，
env 只作为默认值，界面上的设置优先。

---

## 架构

```
访客 / 管理员 ──▶ FastAPI (uvicorn :8000)
                  ├── /api/public/*   免登录（限流 + 5s 缓存）+ /setup 初始化向导
                  ├── /api/admin/*    Cookie JWT
                  ├── /              SPA 静态产物
                  ├── APScheduler    短信/订单/保活/清扫
                  └── SQLite /data/kaoqysms.db
                        │
        ┌───────────────┼────────────────┐
   api.kitesim.co   temp-mail         api.telegram.org
```

```
backend/app/
  config.py db.py models.py schemas.py security.py deps.py errors.py
  routers/   public setup auth accounts orders numbers settings
  services/  kitesim mailbox register account_ops order sms notify keepalive
             settings_store instance bootstrap
  vendor/kitesim/  ocr.py  ← 验证码识别（颜色分字 + 模板最近邻 + 置信度门控）
  data/model.npz   ← 1600 个字符模板，35KB
frontend/src/      Vue 3 + Vite + TS + Naive UI（含 /setup 向导）
docs/              API.md UPSTREAM.md DECISIONS.md DEPLOY.md
scripts/           seed_admin.py probe_temp_mail.py probe_kitesim.py
install.sh / install.ps1   一键安装
```

---

## 上游依赖（已实测，不要再逆向）

| 用途 | 接口 |
|---|---|
| 图形验证码 | `GET /index/captcha-image-base64`（无信封） |
| 发邮箱码 / 注册 / 登录 | `POST /index/send-email`、`/index/sign-up`、`/index/sign-in` |
| 可买号码 / 套餐 | `GET /countryCode/getPhoneNumber/CA`、`/package/getNumberPackageList` |
| 下单 | `POST /userPhonePurchase/buyPhoneNumberOrder` |
| 订单详情 / 取消 | `GET /userPhonePurchase/getOrderDetail?orderNo=`、`/deleteOrder?id=` |
| 支付方式 / 建单 / 查单 | `GET /rechargeMethod/list/H5`、`POST /payment/create`、`POST /payment/query` |
| 短信 | `GET /userPhonePurchase/seePhoneNubmerSms?orderId=&phoneNumber=` |

关键约束（详见 `PROMPT.md` §3）：**一个账号同一时间只能持有一个生效号码**（`9116`）、
一个账号只能有一张待支付单（`9108`）、号码会被别人买走（`9105`）、支付窗口 20 分钟、
`payment/create` 不幂等、`tradeInformation` 必须是紧凑 JSON。

---

## 常见问题

| 现象 | 处理 |
|---|---|
| 打开首页直接跳 `/setup` | 正常：还没初始化。填完就进后台 |
| 忘了管理员密码 | 删掉 `data/kaoqysms.db` 里的 `admin_users` 行后重新访问 `/setup`；或跑 `python scripts/seed_admin.py --password 新密码` |
| 一键注册一直 `fetching_mail` | temp-mail 管理员密码不对，或该版本不返回 JWT。跑 `scripts/probe_temp_mail.py` 看真实响应 |
| 下单报 `9116` | 这个账号已经有生效号码了 —— 换一个账号（一号一账号） |
| 下单报 `9108` | 该账号有未支付订单，去「订单」页取消 |
| 下单报 `9105` | 号码被别人买走了，点「换一批」 |
| 付款链接打不开 | 20 分钟窗口过期，用「换链接」重新生成（旧链接作废） |
| 「已完成支付」一直 `pending` | 渠道处理中，后台会自动轮询；也可以再点一次 |
| 短信一直空 | 号码没收到短信而已。把它拿去注册服务，对方发了才会出现 |
| 保活失败 | 看账号 `last_error`；OCR 模型缺失或被改会导致验证码失败 |
| 中文乱码（Windows 本地跑） | `chcp 65001` 或 `set PYTHONUTF8=1` |

---

## 开发

```bash
pip install -r requirements-dev.txt
cd frontend && npm install && cd ..
make test          # pytest（全部 mock，不碰真实上游）
make lint          # ruff
make dev           # vite dev server（代理 /api 到 :8000）
make run           # uvicorn --reload
cd frontend && npm run build   # 产物在 frontend/dist，Docker 里会拷到 backend/app/static
```

测试红线：CI 里**不允许**打真实上游；需要真实调用的用例打 `@pytest.mark.live`，默认跳过。

---

## 版本

`v0.1.0` —— 首个可运行版本：初始化向导、账号池、选号下单、支付判定、号码公开、短信、保活、
TG 推送、Docker/CI/一键安装。eSIM 侧接口已在 `services/kitesim.py` 预留（`TODO(v0.2.0)`），UI 未暴露。

## License

MIT © 2026 kaoqy
