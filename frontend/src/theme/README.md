# 信号簿 / SIGNAL DESK

kaoqySMS v0.1.3 的视觉系统：暖色纸底、墨绿色字、细线分组。号码、到期时间、短信内容是信息主体；线框讯号图不表示实际流量。管理后台用深松绿导航和纸面操作区区分导航与操作，窄屏用原生模态对话框承载完整导航。

- `tokens.css` 定义背景、墨色、分隔、语义色和尺寸。组件消费 `--surface` / `--ink-*` / `--line` / `--acc` 等令牌；AppNumber 使用 `--glass-bg`，实际是**不透明**表面。
- `../styles.css` 提供 `.btn`、`.field`、`.notice`、`.eyebrow` 等基础样式。全局可见焦点、44px 主控件、可缩放页面，并尊重 `prefers-reduced-motion`。
- `index.ts` 和 `boot.ts` 同步明暗模式与 Naive UI 配色。保存键 `kaoqysms_theme` 及 `aurora` / `sunset` / `mint` 强调色键兼容旧版，界面现显示松绿 / 陶红 / 水蓝。
- 前台用明暗切换；后台顶栏还有强调色和「随系统」。不访问外部字体或装饰图片服务。
