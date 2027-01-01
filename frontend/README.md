# kaoqySMS 前端工程说明

Vue 3 + Vite + Pinia + Vue Router，**零 UI 组件库、零 HTTP 库**：
反馈（toast/确认框）与请求层均为自研，图标为内联 SVG 路径。
设计语言「Signal Desk / 信号簿」：纸面、墨色、信号绿，令牌见 `src/theme/tokens.css`。

## 常用命令

```bash
npm run dev        # 开发（/api 代理到 127.0.0.1:8000）
npm run typecheck  # vue-tsc
npm test           # runtime 纯逻辑测试（node --test）
npm run build      # 生产构建到 dist/
npm run budget     # 体积预算守门（build 后运行，超限退出码 1）
```

离线演示（合成数据、不连外网）：仓库根目录
`python scripts/preview_demo.py --port 8120`，先 build 前端。

## 架构约定

| 区域 | 约定 |
|---|---|
| `src/api/client.ts` | 唯一请求入口。GET 并发去重、可选短缓存（`cacheTtlMs`）、网关错误退避重试（写操作与 429 永不自动重试）、超时与 `AbortSignal`、写后按资源前缀失效缓存。错误统一抛 `ApiError(code/message/status/retryAfter)`。 |
| `src/api/httpCore.ts` | 请求层纯逻辑（拼 URL/重试判定/退避/缓存失效），无框架依赖，runtime 测试直接加载。 |
| `src/feedback/` | toast + 确认框单例。`useMessage()` / `useDialog()` API 与旧 Naive UI 兼容；危险确认默认聚焦取消、异步确认带 loading、Esc/焦点归还、aria-live。 |
| `src/utils/useLatest.ts` | 「只认最新请求」编排：真取消旧请求、卸载自动取消、loading 只由最新请求收尾。新列表页优先用它，不要手写 ticket。 |
| `src/utils/useQueryFilters.ts` | 筛选条件与 URL query 双向同步（replace、只写非默认值），刷新/分享/后退可恢复。 |
| `src/components/SkeletonRows.vue` | 统一骨架屏；列表首载用它，不要各页手写 skeleton 结构。 |
| `src/components/CommandPalette.vue` | 管理后台 Ctrl/⌘+K 快速导航，菜单数据来自 AdminLayout。 |
| `src/theme/` | 主题/强调色状态与令牌；`index.html` 内联引导防暗色闪白，改存储键时两处同步。 |
| 路由 | 页面全部懒加载；AdminLayout 空闲预取常用页；部署后旧 chunk 失效自动刷新一次；筛选页 query 同步见上。 |
| 分包 | `vendor`（vue/router/pinia）独立 chunk 长缓存；单页 chunk gzip 预算 16KB，超了先想懒加载/拆组件，而不是调预算。 |

## 可访问性基线

- 可点控件 ≥44px 触控高（`--touch`），粗指针下输入字号 ≥16px 防 iOS 缩放
- 焦点可见（`:focus-visible` 全局环），跳到内容链接、aria-current、tablist 键盘模型
- toast/确认框/命令面板/骨架屏均有正确的 live region 与角色
- `prefers-reduced-motion` 全局降级动画

## 新增页面检查单

1. 路由懒加载 + meta title/subtitle；管理页加进 AdminLayout 菜单（含 keywords 供命令面板搜索）
2. 数据加载走 `useLatest` + `apiGet(signal)`；筛选走 `useQueryFilters`
3. 首载骨架屏、空状态 `EmptyState`、错误可重试；危险操作走 `useDialog`
4. 三端（1440/768/390）+ 暗色截图目检，无横向溢出
5. `typecheck + test + build + budget` 全绿再提交

## 后台（admin）约定（第二阶段）

- 大页面拆分：Accounts（composables + `components/admin/accounts/`）、
  Settings（`utils/settingsForm.ts` 纯逻辑 + `components/admin/settings/` 区块），
  页面文件只做装配，子文件 <300 行。
- 仪表盘健康告警/比例条纯逻辑在 `utils/dashboardHealth.ts`；告警项必须可点跳对应筛选页。
- 列表排序走 `utils/sortRows.ts` + `useListSort` + `SortHeader/ListSortBar`；
  服务端分页页（号码/订单/日志）用「加载更多」追加，不静默截断；
  导出 CSV 走 `utils/csvExport.ts`（纯前端，只导出已加载数据并在按钮文案注明）。
- 键盘：Ctrl/⌘+K 命令面板；`g`+字母两段式导航（d/n/a/o/r/s/l）；`/` 聚焦本页搜索框。
  输入框内不触发单键快捷键。
- 移动端后台底部导航（概览/号码/选号/订单/全部）+ safe-area，桌面侧栏 hover/focus 预加载 chunk。
- 路由级 `ErrorBoundary` 兜底渲染崩溃（chunk 失效仍走自动刷新自愈）。
- 长列表行加 `cv-row`（content-visibility）做轻量虚拟化。

## 后台深化约定（第三阶段）

- 仪表盘趋势图：后端 `stats.trend_14d`（14 个上海自然日序列）+
  `utils/trendChart.ts` 纯几何 + `TrendChart.vue` 纯 SVG（柱+线共用纵轴，
  不引图表库）；必须带数据表折叠区供读屏/核对数值。
- 乐观更新：开关/状态类操作先改本地、失败回滚，并用
  `useMessage().undo(text, run)` 给撤销入口（toast 动作 6.5s、悬停暂停）。
  不可逆操作（取消订单）不做撤销，只做乐观+回滚。
- 批量操作：顺序执行带进度、确认框汇总影响范围、部分失败保留选中并
  汇总报告；操作后局部 patch 行/详情，不整表重载丢滚动与选择。
- 审计日志：分类筛选（`utils/auditSummary.ts`）+ payload 摘要 chips
  （敏感键脱敏），原始 JSON 折叠保留；新增 audit action 必须同步
  `auditLabels.ts` 中文标签。
- 设置搜索：`utils/settingsSearch.ts` 索引（标题+同义词），回车跳首个
  结果、跳转高亮并聚焦首个字段；新增设置分组必须登记索引。
- 会话过期：请求层识别 `/admin/*` 401 鉴权错误（`isAdminSessionExpired`），
  路由层统一提示一次并跳登录带 `next` 回跳；站点用户 401 不走此路。

## 后台收官约定（第四阶段）

- 批量选择走 `utils/useSelection.ts`（顺序逐个单条接口、进度、部分失败保留
  选中、汇总 toast）；可逆批量全成功给 undo，不可逆（删除/撤销 Key）不给。
- 文案口径：站点侧「我的工作台」、管理员侧「管理后台」；「私有」号码/短信；
  账号/站点用户「已禁用」、代理/兑换码「已停用」；API Key「撤销」；
  「解除绑定」「收回号码」「选填」；时区只写「上海时间/本机时间」；
  Turnstile 统一「Turnstile 人机验证」（搜索同义词可保留旋转门）。
- 例外：SiteOrders 搜索词不同步 URL（防脱敏兑换码片段进历史/分享链接）。
- 离线走查：`python scripts/preview_demo.py --data /tmp/<fresh>` 全新数据目录，
  Playwright 三端截图存 `docs/screenshots/next/`，发版时迁版本目录。

## 前台与工作台约定（v0.3.0 后）

- 前台顶部 bar：`PublicLayout` 粘性毛玻璃顶栏，品牌 / 胶囊主导航 /
  用户芯片（头像首字母）/ 主题切换；移动端两行紧凑排布（品牌+头像芯片/
  退出/主题一行、导航整行均分一行），长用户名不挤行、不横向溢出。
- 前台号码：公开目录与私有号码统一卡片化（大号号码、国家芯片、状态、
  有效期/短信/最近短信三格元信息、复制与查看短信主操作），国家筛选芯片
  由目录数据动态生成，与搜索叠加。
- 我的工作台：指标卡（首卡深色、临期告警色）+ 号码状态一览
  （复用概览请求前三条，不新增接口）+ 胶囊标签栏；分区入口只走标签栏、
  兑换只走页头主按钮，不再设与标签重复的快捷入口卡；我的号码移动端
  卡片化，操作区等分网格。卡片密度走令牌（`--card-pad`/`--page-gap`/
  `--row-pad-y`），新卡片内边距对齐首页/工作台的紧凑档。
- 后台号码清单移动端：筛选/计数/排序各自成卡，号码行卡片化，四格元信息
  （上游服务期/用户使用期/短信/前台公开），操作两列等分。
- 兑换页三步条（选号码/输兑换码/进工作台）；号码卡信号条+可用点+主按钮。
- 短信列表（`SmsList`）：>3 条显示本地筛选（`utils/smsFilter.ts` 纯逻辑，
  按发送方/正文/验证码，不发请求），首条「最新」徽章（后端 id 倒序）。
- 号码详情/收件箱弹窗/API 端点统一深色 desk hero 卡（点阵+光晕），
  暗色下靠令牌自动适配；登录注册移动端保留品牌横幅+表单卡。
- 工作台深挖：API 配额进度条、Key 有效期/使用中状态、配置一键复制；
  Telegram 三步绑定指示；改密码强度条（`passwordStrength`）。
- 后台移动端卡片化一致性：`styles.css` 全局模式（≤760px）统一
  订单/代理/账号/API Key/站点用户/日志/兑换码/用户兑换订单——
  头部筛选计数各自成卡、行独立卡片、操作等分网格；各页容器查询
  仍负责列布局。新增后台列表页沿用既有 class 命名即可自动获得。
- 空状态插画感：信号环+点阵背景（`EmptyState`），动画受
  `prefers-reduced-motion` 全局降级。
