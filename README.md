# kaoqySMS · 信号簿

可扩展的自托管在线接码平台：把你合法购买的号码集中管理，后台自动轮询收短信；可逐号开启公开分享，也可把号码通过兑换码分配给站点用户，支持 Telegram 推送与 MCP / API Key 接入。

## 架构：上游插件

每个上游是一个**内置插件**，平台层（路由、服务、后台任务）只经插件接口与注册表访问上游，不直接依赖某个上游的客户端。账号、号码、订单都记录所属插件，选号、下单、续费、短信轮询、保活与同步都按记录上的上游分发；插件可在管理后台「设置 → 上游插件」启停，停用后不能新增账号、选号或下单，已有账号的登录、保活与短信不受影响。

- **内置插件 KiteSim**：CA / US / AU 三国同屏选号下单（加拿大挑具体号码，美国、澳大利亚随机分配），支持自动注册与手动添加账号、账号级 SOCKS5 / HTTP(S) 代理（支持订阅导入）、保活与到期提醒
- **添加账号子弹窗**：账号池「添加账号」分三步——选上游插件 → 选添加方式（自动注册 / 手动添加，按插件声明）→ 按插件声明生成的表单填写信息并选择代理方式（不使用 / 随机 / 指定）
- **号码按上游分组**：号码页按上游插件分组展示并可按上游筛选；选号页先选上游插件（或全部上游），账号按插件分组，国家选项来自插件声明
- **短信收件箱**：后台有界并行轮询、公开号码快照缓存、验证码快速查看；公开是**逐号开启**的，开启后访客无需登录即可看短信
- **站点用户**：注册 / NodeLoc OAuth 登录、兑换码领取与续期、私有号码隔离、Telegram 私聊推送
- **Agent 接入**：MCP 端点 `/api/mcp` 与带号码范围的 API Key（查号码、读短信、等验证码）

新增上游插件的开发说明（插件接口、表单声明、注册与启停）见 [docs/PROVIDERS.md](docs/PROVIDERS.md)。

> 只管理你有权使用、合法购买的号码；仅向获授权的站点用户分配号码。不要公开包含个人信息或敏感验证码的号码，也不要用于规避第三方平台的风控或条款。

文档：[部署指南](docs/DEPLOY.md) · [API 文档](docs/API.md) · [上游插件开发](docs/PROVIDERS.md) · 更新日志见 [GitHub Releases](https://github.com/kaoqy/kaoqySMS/releases)

## 界面截图

以下为 v0.3.0 离线演示的实际页面截图；账号、号码和短信均为合成数据（号码为 555-01xx 虚构号段），演示环境不会连接真实上游。全部截图（含平板与深色主题）见 [docs/screenshots/v0.3.0/](docs/screenshots/v0.3.0/)。

### 添加账号子弹窗：选上游 → 选方式 → 填表单与代理

![添加账号第一步：选上游插件](docs/screenshots/v0.3.0/add-account-provider-desktop.png)

![添加账号第三步：手动添加表单与代理方式](docs/screenshots/v0.3.0/add-account-form-desktop.png)

### 账号池与号码按上游分组

![桌面端管理账号池（上游徽标与筛选）](docs/screenshots/v0.3.0/admin-accounts-desktop.png)

![号码页按上游插件分组](docs/screenshots/v0.3.0/admin-numbers-desktop.png)

### 选号下单：先选上游，CA / US / AU 三国同屏

![选上游后三国分组选号：CA 挑号、US/AU 随机分配](docs/screenshots/v0.3.0/admin-order-new-desktop.png)

![手机端选号下单](docs/screenshots/v0.3.0/admin-order-new-mobile.png)

![深色主题选号下单](docs/screenshots/v0.3.0/admin-order-new-dark.png)

### 设置页上游插件启停

![设置页上游插件区](docs/screenshots/v0.3.0/admin-settings-providers-desktop.png)

## 一键安装

需要先装好 Docker（含 compose v2 插件）。一条命令完成拉镜像、生成 compose、启动并等待健康检查：

```bash
curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/install.sh | bash
```

默认安装到 `~/kaoqysms`，访问 http://127.0.0.1:8000 ，第一次打开会进入初始化向导（`/setup`）设置管理员账号。远程服务器部署请按[部署指南](docs/DEPLOY.md)配置 HTTPS 反向代理。

自定义目录 / 端口 / 版本：

```bash
curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/install.sh | KAOQYSMS_DIR=/opt/kaoqysms KAOQYSMS_PORT=8080 KAOQYSMS_TAG=0.3.0 bash
```

## 一键更新

自动备份数据库（保留最近 5 份）→ 拉最新镜像 → 重启容器，数据不丢：

```bash
curl -fsSL https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/update.sh | bash
```

脚本会自动检测安装位置（当前目录、运行中的容器、常见目录），装在非默认目录也可直接跑；检测不到时用 `KAOQYSMS_DIR=/你的/安装目录` 指定。钉版本更新：`... | KAOQYSMS_TAG=0.3.0 bash`。升级前仍建议手动备份整个 `data/` 目录（尤其是 `data/instance.json` 密钥文件，损坏或丢失会导致历史加密字段无法解密）。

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
| `KAOQYSMS_TAG` | `latest` | 镜像 tag，可钉版本如 `0.3.0` |
| `KAOQYSMS_IMAGE` | `ghcr.io/kaoqy/kaoqysms:<tag>` | 完全自定义镜像地址 |
| `KAOQYSMS_PURGE` | `0` | 卸载时设为 `1` 连数据一起删 |
| `KAOQYSMS_REMOVE_IMAGE` | `0` | 卸载时设为 `1` 同时删除本地镜像 |

其余配置（Telegram、轮询间隔、套餐、保活、Turnstile、NodeLoc 登录等）都在管理后台「设置」页修改，不需要改 env、不需要重启。站点用户入口 `/register`、`/login`，兑换在 `/shop`，私有收件箱在 `/me`，管理端 `/admin`（站点账号没有管理权限）。

## 从源码启动

```bash
git clone https://github.com/kaoqy/kaoqySMS.git && cd kaoqySMS
docker build -t kaoqysms:0.3.0 .
docker run -d --name kaoqysms --restart unless-stopped \
  -p 127.0.0.1:8000:8000 -v "$PWD/data:/data" kaoqysms:0.3.0
```

打开 http://127.0.0.1:8000 按 `/setup` 创建管理员。

## 开发与发布

```bash
python -m pip install -r requirements-dev.txt
python -m pytest backend/tests
(cd frontend && npm ci && npm run typecheck && npm test && npm run build)
python scripts/check_release.py 0.3.0   # 校验各处版本号一致
```

发布：在 `main` 对应提交打 `vX.Y.Z` 标签，CI 与镜像冒烟测试通过后自动发布 GHCR 双架构镜像（`linux/amd64` / `linux/arm64`）并创建 GitHub Release，更新日志写在 Release 页面，仓库里不再维护发行说明文件。

## 许可证

[MIT](LICENSE)
