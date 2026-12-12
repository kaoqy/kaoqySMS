/**
 * 首屏主题引导：必须作为 main.ts 的第一个 import。
 * 它在任何样式/组件求值之前把 data-theme / data-accent 写到 <html>，
 * 配合 tokens.css 的 `html:not([data-theme])` 兜底，做到零闪烁。
 */
import { applyTheme, readTheme } from './index'

applyTheme(readTheme())
