# AURORA DEEP / 极光深空

> **设计主张**：界面是海面之下的深空，唯一的信号是极光。
> 近黑是底，青紫的极光只出现在"有生命"的地方——主行动、数据、焦点、当前状态。
> 其余一切退成静默的三档墨色。克制优先，可读性优先。

---

## 1. 文件

| 文件 | 作用 |
| --- | --- |
| `theme/tokens.css` | 全部设计令牌（唯一真源） |
| `theme/index.ts` | 主题引擎：`applyTheme()` / `useTheme()` / 强调色、持久化、naive-ui 配色同步 |
| `theme/boot.ts` | 首屏引导：`main.ts` 的第一个 import，写 `data-theme` 后才加载样式 |
| `../styles.css` | 全局层：重置、极光背景场、`.card/.btn/.pill/.notice` 等语义类 |
| `../components/ThemeSwitch.vue` | 切换入口：后台 2×3 面板 / 前台仅明暗 |

## 2. 令牌结构（三层）

```
原始层 raw        --raw-ink-1, --raw-glass, --acc-aurora-1 …   每套主题各定义一次
   ↓
语义层 semantic   --ink-1, --glass-bg, --acc, --grad …         组件只消费这一层
   ↓
兼容层 legacy     --text-dim, --panel-2, --brand …             v0.1.1 旧名别名，防遗漏
```

组件里**只准**出现语义层令牌；出现 `#hex` 或 `rgba()` 硬编码视为缺陷（背景场与品牌渐变例外）。

### 颜色

| 令牌 | 深空 dark | 日光 light | 用途 |
| --- | --- | --- | --- |
| `--bg` | `#04050a` | `#eef2f9` | 页面底 |
| `--surface` | `#0b0e17` | `#ffffff` | 卡片实底、弹窗 |
| `--ink-1` | `#e8eef7` (~16:1) | `#0a1220` (~17:1) | 主文本 |
| `--ink-2` | `#9dafc4` (~9:1) | `#3d4b60` (~8:1) | 次文本 |
| `--ink-3` | `#74849a` (~5.3:1) | `#56637a` (~5.3:1) | 弱文本（下限） |
| `--line` / `--line-strong` | 冷白 10% / 20% | 冷蓝 10% / 20% | 描边 |
| `--ok/warn/bad/info` | 亮色 | 压暗色 | 语义，全部 ≥4.5:1 |
| `--acc` | 强调色文字 | 强调色文字 | 语义强调 |
| `--acc-1/--acc-2` | 强调色渐变两端 | 深色版 | 主按钮、焦点、数据 |
| `--acc-soft/-2` | `color-mix(--acc-1 14%/8%)` | 同 | 选中底色 |
| `--on-acc` | `#05070c` | `#ffffff` | 强调色上的前景 |

三档墨色是硬性上限：**不允许出现第四种文本灰度**。

### 字号 / 行高
`--fs-10/11/12/13/14/16/18/21/26/34` · `--lh-tight 1.15 / snug 1.35 / base 1.6 / loose 1.75` · `--fw-regular…bold` · `--ls-tight -0.02em / caps 0.1em`。
正文 13–14px，标签 11px（大写 + 字距），数字一律 `--font-mono` + `tabular-nums`。

### 间距
`--sp-1 4` → `--sp-10 72`，全部 4 的倍数。页面垂直节奏 `--sp-3`，卡片内 `--sp-4`，段落之间 `--sp-5`。

### 圆角
`--r-xs 6 / sm 9 / md 12 / lg 16 / xl 22 / 2xl 28 / full 999`。卡片 lg，输入 sm，弹窗 xl，胶囊 full。

### 阴影 / 模糊
`--sh-1`（悬浮层）、`--sh-2`（弹窗/抽屉）、`--sh-glow`（发光描边）、`--sh-acc`（强调投影）、`--sh-focus`（焦点外圈）；`--blur-sm 6 / md 12 / lg 22`。玻璃：`--glass-bg` + `backdrop-filter: blur(var(--blur-md))`。

### 动效
`--dur-1 90ms`、`--dur-2 140ms`、`--dur-3 200ms`，缓动 `--ease-out cubic-bezier(.22,.8,.3,1)`。
**所有状态过渡 ≤200ms**。循环指示器（加载 spinner、倒计时环、呼吸圆点）不属于过渡动效，且在 `prefers-reduced-motion` 下全部停用。

### 层级
`--z-behind -1`（背景场）/ `base 0` / `raised 1` / `sticky 10` / `header 40` / `drawer 60` / `overlay 70` / `modal 80` / `toast 90` / `tooltip 100`。

## 3. 主题切换

```ts
import { applyTheme, useTheme, bootTheme } from '@/theme'

applyTheme({ mode: 'light', accent: 'mint' })   // 纯同步，可在挂载前调用
bootTheme()                                     // main.ts 里调用：读存档 + 跟随系统

const { mode, accent, isDark, setMode, setAccent, toggleMode, reset } = useTheme()
```

- 两个维度：`mode: 'dark' | 'light'` × `accent: 'aurora' | 'sunset' | 'mint'`。
- 持久化：`localStorage['kaoqysms_theme'] = {"mode":"dark","accent":"aurora"}`；坏数据自动回落到「系统偏好 + 极光」。
- 用户没选过时跟随 `prefers-color-scheme`，选过之后不再被系统覆盖（面板里的「跟随系统」可解除）。
- 落地方式：`<html data-theme="dark" data-accent="aurora">`，CSS 用属性选择器切换整批变量。

### 首屏无闪烁
1. `theme/boot.ts` 是 `main.ts` 的第一个 import，在样式与组件求值之前写入 `data-theme / data-accent`；
2. `tokens.css` 里 `html:not([data-theme])` 先跟随系统偏好兜底；
3. 因此在 JS 执行前后，底色与墨色始终一致。

## 4. 使用规则

1. **渐变预算**：一个页面最多 2 处渐变——品牌标记（`BrandMark` 的核心光点）与主行动（`.btn-primary`，或首页大标题的品牌渐变）。其余全部用 `--acc-soft` / 实色。
2. **发光描边**只给"当前/被选中/需要救一眼"的对象（`.edge-glow`、`--sh-glow`）。
3. **焦点可见**：全局 `:focus-visible` 为 2px 实色 + 2px 偏移，禁止 `outline: none` 而不用替代环。
4. **对比度**：任何文本 ≥ 4.5:1；语义色直接用作文字时用压暗/提亮后的 `--ok/--warn/--bad/--info`。
5. **动效**：只用 `--t` / `--t-slow`；一次性入场 ≤200ms；不用 `transition: all`。
6. **新增组件**：先查语义令牌，缺什么先往 `tokens.css` 加，不要在组件里写死颜色。
