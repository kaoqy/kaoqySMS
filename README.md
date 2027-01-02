# kaoqySMS · 信号簿

可扩展的自托管在线接码平台：把你合法购买的号码集中管理，后台自动轮询收短信；可逐号开启公开分享，也可把号码通过兑换码分配给站点用户，支持 Telegram 推送与 MCP / API Key 接入。

## 架构：上游插件

每个上游是一个**内置插件**，平台层（路由、服务、后台任务）只经插件接口与注册表访问上游，不直接依赖某个上游的客户端。账号、号码、订单都记录所属插件，选号、下单、续费、短信轮询、保活与同步都按记录上的上游分发；插件可在管理后台「设置 → 上游插件」启停，停用后不能新增账号、选号或下单，已有账号的登录、保活与短信不受影响。

- **内置插件 KiteSim**：CA / US / AU 三国同屏选号下单（加拿大挑具体号码，美国、澳大利亚随机分配），支持自动注册与手动添加账号、账号级 SOCKS5 / HTTP(S) 代理（支持订阅导入）、保活与到期提醒
- **内置插件 Dial**（getdial.ai，美国 Virtual 号，每账号一号，$1.50/月余额扣费）：手动 API Key 或引导注册（邮箱验证码 → 绑定手机号 → 短信验证码，可中断续跑，注册暂停需 coupon）接入；已同步号码认领下单/续费（时长不超过真实到期估算，伪支付自动激活），号码详情显示真实到期倒计时与发短信（每账号配额 50 条，Virtual 号发美国号码可能需 10DLC 注册）
- **添加账号子弹窗**：账号池「添加账号」分三步——选上游插件 → 选添加方式（自动注册 / 手动添加，按插件声明）→ 按插件声明生成的表单填写信息并选择代理方式（不使用 / 随机 / 指定）
- **号码按上游分组**：号码页按上游插件分组展示并可按上游筛选；选号页先选上游插件（或全部上游），账号按插件分组，国家选项来自插件声明
- **短信收件箱**：后台有界并行轮询、公开号码快照缓存、验证码快速查看；公开是**逐号开启**的，开启后访客无需登录即可看短信
- **站点用户**：注册 / NodeLoc OAuth 登录、兑换码领取与续期、私有号码隔离、Telegram 私聊推送
- **Agent 接入**：MCP 端点 `/api/mcp` 与带号码范围的 API Key（查号码、读短信、等验证码）

新增上游插件的开发说明（插件接口、表单声明、注册与启停）见 [docs/PROVIDERS.md](docs/PROVIDERS.md)。

> 只管理你有权使用、合法购买的号码；仅向获授权的站点用户分配号码。不要公开包含个人信息或敏感验证码的号码，也不要用于规避第三方平台的风控或条款。

文档：[部署指南](docs/DEPLOY.md) · [故障排查](docs/TROUBLESHOOTING.md) · [API 文档](docs/API.md) · [上游插件开发](docs/PROVIDERS.md) · 更新日志见 [GitHub Releases](https://github.com/kaoqy/kaoqySMS/releases)

## 界面截图

以下为离线演示的实际页面截图；账号、号码和短信均为合成数据（号码为 555-01xx 虚构号段），演示环境不会连接真实上游。Dial 插件（v0.4.0）全部截图见 [docs/screenshots/v0.4.0/](docs/screenshots/v0.4.0/)，前台与工作台见 [v0.3.2 截图](docs/screenshots/v0.3.2/)，上游插件与添加账号子弹窗见 [v0.3.0 截图](docs/screenshots/v0.3.0/)。

### Dial 账号池与引导注册（v0.4.0）

![Dial 账号池：pending 继续注册与余额](docs/screenshots/v0.4.0/admin-accounts-dial-desktop.png)

![添加账号选 Dial：手动 API Key / 引导注册](docs/screenshots/v0.4.0/admin-add-account-dial-mode-desktop.png)

![Dial 引导注册：邮箱与 coupon](docs/screenshots/v0.4.0/admin-dial-guided-email-desktop.png)

![手机端 Dial 引导注册](docs/screenshots/v0.4.0/admin-dial-guided-email-mobile.png)

### Dial 号码详情与发短信（v0.4.0）

![Dial 号码详情：真实到期倒计时与发短信配额](docs/screenshots/v0.4.0/admin-number-detail-dial-desktop.png)

![发送短信弹窗：配额与 10DLC 提示](docs/screenshots/v0.4.0/admin-send-sms-dialog-desktop.png)

![手机端发送短信弹窗](docs/screenshots/v0.4.0/admin-send-sms-dialog-mobile.png)

### Dial 认领下单与续费（v0.4.0）

![选号下单认领 Dial 已同步号码](docs/screenshots/v0.4.0/admin-order-new-dial-claim-desktop.png)

![Dial 续费认领：套餐不超过真实到期](docs/screenshots/v0.4.0/admin-renew-dial-desktop.png)

### 前台顶部栏与号码卡片

![前台顶部栏与号码卡片](docs/screenshots/v0.3.2/home-cards-desktop.png)

![手机端前台号码卡片](docs/screenshots/v0.3.2/home-cards-mobile.png)

### 我的工作台与兑换

![我的工作台](docs/screenshots/v0.3.2/me-workbench-desktop.png)

![手机端我的工作台](docs/screenshots/v0.3.2/me-workbench-mobile.png)

![兑换三步流程](docs/screenshots/v0.3.2/shop-steps-desktop.png)

![工作台 API 面板](docs/screenshots/v0.3.2/me-api-panel-desktop.png)

### 后台移动端卡片化

![手机端后台我的号码](docs/screenshots/v0.3.2/admin-numbers-cards-mobile-2.png)

![手机端后台订单](docs/screenshots/v0.3.2/admin-orders-cards-mobile.png)

### 设置标签、侧边栏与运维备份

![设置页标签横滚与侧边栏](docs/screenshots/v0.3.2/admin-settings-tabs-desktop.png)

![手机端设置页标签](docs/screenshots/v0.3.2/admin-settings-tabs-mobile.png)

![运维自检与在线备份](docs/screenshots/v0.3.2/admin-ops-desktop.png)

![手机端运维自检](docs/screenshots/v0.3.2/admin-ops-mobile.png)

## 一键安装

需要先装好 Docker（含 compose v2 插件）。一条命令完成拉镜像、生成 compose、启动并等待健康检查：

```bash
curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/install.sh | bash
```

默认安装到 `~/kaoqysms`，访问 http://127.0.0.1:8000 ，第一次打开会进入初始化向导（`/setup`）设置管理员账号。远程服务器部署请按[部署指南](docs/DEPLOY.md)配置 HTTPS 反向代理。

自定义目录 / 端口 / 版本：

```bash
curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/install.sh | KAOQYSMS_DIR=/opt/kaoqysms KAOQYSMS_PORT=8080 KAOQYSMS_TAG=0.3.1 bash
```

## 一键更新

在线一致备份数据库（不停机，保留最近 5 份）→ 拉最新镜像 → 重启容器，数据不丢：

```bash
curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/update.sh | bash
```

脚本会自动检测安装位置（当前目录、运行中的容器、常见目录），装在非默认目录也可直接跑；检测不到时用 `KAOQYSMS_DIR=/你的/安装目录` 指定。钉版本更新：`... | KAOQYSMS_TAG=0.3.1 bash`。升级前仍建议手动备份整个 `data/` 目录（尤其是 `data/instance.json` 密钥文件，损坏或丢失会导致历史加密字段无法解密）。

## 一键卸载

停并删除容器与 compose 配置，**默认保留数据目录**并打印路径，重新安装可自动复用：

```bash
curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/uninstall.sh | bash
```

同样会自动检测安装位置，装在非默认目录也可直接跑；检测不到时用 `KAOQYSMS_DIR=/你的/安装目录` 指定。彻底删除（含数据，不可恢复）或同时删镜像：

```bash
curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/uninstall.sh | KAOQYSMS_PURGE=1 KAOQYSMS_REMOVE_IMAGE=1 bash
```

## 常用管理与配置

```bash
cd ~/kaoqysms
docker compose logs -f        # 看日志
docker compose restart        # 重启
docker compose ps             # 状态
```

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `KAOQYSMS_DIR` | 安装默认 `~/kaoqysms`；更新/卸载自动检测 | 安装目录（数据在 `$KAOQYSMS_DIR/data`，备份这个目录即可） |
| `KAOQYSMS_PORT` | `8000` | 宿主端口（仅安装时） |
| `KAOQYSMS_TAG` | `latest` | 镜像 tag，可钉版本如 `0.3.1` |
| `KAOQYSMS_IMAGE` | `ghcr.io/kaoqy/kaoqysms:<tag>` | 完全自定义镜像地址 |
| `KAOQYSMS_PURGE` | `0` | 卸载时设为 `1` 连数据一起删 |
| `KAOQYSMS_REMOVE_IMAGE` | `0` | 卸载时设为 `1` 同时删除本地镜像 |

其余配置（Telegram、轮询间隔、套餐、保活、Turnstile、NodeLoc 登录等）都在管理后台「设置」页修改，不需要改 env、不需要重启。站点用户入口 `/register`、`/login`，兑换在 `/shop`，私有收件箱在 `/me`，管理端 `/admin`（站点账号没有管理权限）。

## 运维

管理后台「设置 → 运维与备份」有自检面板（版本 / 数据库 / 磁盘 / 调度器 / 最近备份），也可在线创建、下载、删除备份。备份含密钥，下载后请妥善保管，不要公开分享。

一键备份：在线一致备份（不停机），每份含数据库快照与 `instance.json` 副本，存入 `data/backups/` 并保留最近 10 份：

```bash
curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/backup.sh | bash
```

一键恢复：按提示选择要恢复的备份；恢复前会自动备份当前数据，恢复完成后自动做健康检查。恢复会覆盖当前数据库与 `instance.json`，两者必须成对恢复，不要混用不同备份的库与密钥：

```bash
curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/restore.sh | bash
# 或直接指定备份文件：... | bash -s -- ~/kaoqysms/data/backups/kaoqysms-<时间戳>.db
```

与更新脚本一样会自动检测安装位置；检测不到时用 `KAOQYSMS_DIR=/你的/安装目录` 指定。重要备份请再复制一份到异地或异盘——`data/backups/` 与数据库在同一块盘上，防不了磁盘损坏。

日志与健康检查：

```bash
cd ~/kaoqysms
docker compose logs -f --tail=200          # 看日志
docker compose ps                          # 状态（含健康检查结果）
curl -i http://127.0.0.1:8000/api/public/health   # 200 正常；503 表示数据库不可用
```

Docker 日志已配置 json-file 轮转（单文件 10 MB、保留 3 份），不会无限增长；旧安装更新并重建容器后生效。

数据目录 `data/` 构成：

| 路径 | 说明 |
| --- | --- |
| `data/kaoqysms.db` | SQLite 数据库（旁边的 `-wal` / `-shm` 是其日志文件，不要单独删除） |
| `data/instance.json` | JWT 与字段加密密钥；损坏或丢失会导致历史加密字段无法解密，必须与数据库成对备份 |
| `data/backups/` | 在线 / 一键备份（保留最近 10 份） |

出问题先看[故障排查](docs/TROUBLESHOOTING.md)：容器起不来、端口占用、密钥或数据库损坏、磁盘满、短信不更新、登录与反代问题、升级回滚都有排查命令。

## 从源码启动

```bash
git clone https://github.com/kaoqy/kaoqySMS.git && cd kaoqySMS
docker build -t kaoqysms:0.3.1 .
docker run -d --name kaoqysms --restart unless-stopped \
  -p 127.0.0.1:8000:8000 -v "$PWD/data:/data" kaoqysms:0.3.1
```

打开 http://127.0.0.1:8000 按 `/setup` 创建管理员。

## 开发与发布

```bash
python -m pip install -r requirements-dev.txt
python -m pytest backend/tests
(cd frontend && npm ci && npm run typecheck && npm test && npm run build)
python scripts/check_release.py 0.3.1   # 校验各处版本号一致
```

发布：在 `main` 对应提交打 `vX.Y.Z` 标签，CI 与镜像冒烟测试通过后自动发布 GHCR 双架构镜像（`linux/amd64` / `linux/arm64`）并创建 GitHub Release，更新日志写在 Release 页面，仓库里不再维护发行说明文件。

## 许可证

[MIT](LICENSE)
