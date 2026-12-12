/**
 * 极光深空主题引擎
 * ---------------------------------------------------------------------------
 * 两个维度：mode（dark | light）× accent（aurora | sunset | mint）。
 * 落盘在 localStorage['kaoqysms_theme']，形如 {"mode":"dark","accent":"aurora"}。
 * 首屏无闪烁靠两点：
 *   1. tokens.css 里 `html:not([data-theme])` 先跟随 prefers-color-scheme；
 *   2. main.ts 在 createApp 之前同步调用 bootTheme() 写入 data-theme/data-accent。
 */
import { computed, readonly, ref, type ComputedRef } from 'vue'

export type ThemeMode = 'dark' | 'light'
export type AccentKey = 'aurora' | 'sunset' | 'mint'

export interface ThemeState {
  mode: ThemeMode
  accent: AccentKey
}

export interface AccentMeta {
  key: AccentKey
  label: string
  /** 面板上那枚圆点用的两色渐变 */
  swatch: string
}

export const STORAGE_KEY = 'kaoqysms_theme'

export const ACCENTS: readonly AccentMeta[] = [
  {
    key: 'aurora',
    label: '极光',
    swatch: 'linear-gradient(135deg, #38e8ff, #8b7cff)',
  },
  {
    key: 'sunset',
    label: '落日',
    swatch: 'linear-gradient(135deg, #ffb057, #ff6f91)',
  },
  {
    key: 'mint',
    label: '薄荷',
    swatch: 'linear-gradient(135deg, #4ce6b0, #35c7e8)',
  },
] as const

export const MODES: readonly { key: ThemeMode; label: string }[] = [
  { key: 'dark', label: '深空' },
  { key: 'light', label: '日光' },
] as const

const ACCENT_KEYS: readonly AccentKey[] = ACCENTS.map((a) => a.key)
const MODE_KEYS: readonly ThemeMode[] = MODES.map((m) => m.key)

function isMode(v: unknown): v is ThemeMode {
  return typeof v === 'string' && (MODE_KEYS as readonly string[]).includes(v)
}

function isAccent(v: unknown): v is AccentKey {
  return typeof v === 'string' && (ACCENT_KEYS as readonly string[]).includes(v)
}

export function systemMode(): ThemeMode {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return 'dark'
  return window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark'
}

/** 读取持久化状态；坏数据一律回落到系统偏好 + 极光 */
export function readTheme(): ThemeState {
  const fallback: ThemeState = { mode: systemMode(), accent: 'aurora' }
  if (typeof localStorage === 'undefined') return fallback
  const raw = localStorage.getItem(STORAGE_KEY)
  if (!raw) return fallback
  try {
    const parsed: unknown = JSON.parse(raw)
    if (typeof parsed !== 'object' || parsed === null) return fallback
    const obj = parsed as Record<string, unknown>
    return {
      mode: isMode(obj.mode) ? obj.mode : fallback.mode,
      accent: isAccent(obj.accent) ? obj.accent : fallback.accent,
    }
  } catch {
    return fallback
  }
}

export function saveTheme(state: ThemeState): void {
  if (typeof localStorage === 'undefined') return
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state))
  } catch {
    /* 隐私模式下写失败不影响渲染 */
  }
}

/** 把状态写到 <html>，纯同步，可安全地在挂载前调用 */
export function applyTheme(state: ThemeState): void {
  if (typeof document === 'undefined') return
  const root = document.documentElement
  root.setAttribute('data-theme', state.mode)
  root.setAttribute('data-accent', state.accent)
  root.style.colorScheme = state.mode
}

/* ────────────────────────────── 共享单例 ─────────────────────────────────── */

const state = ref<ThemeState>(readTheme())

/** 用户是否亲手选过（选过就不再跟随系统） */
let userPinned = typeof localStorage !== 'undefined' && localStorage.getItem(STORAGE_KEY) !== null

let following = false

function followSystem(): void {
  if (following) return
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return
  following = true
  const mq = window.matchMedia('(prefers-color-scheme: light)')
  mq.addEventListener('change', (e: MediaQueryListEvent) => {
    if (userPinned) return
    state.value = { ...state.value, mode: e.matches ? 'light' : 'dark' }
    applyTheme(state.value)
  })
}

/** 首屏调用：写 DOM，并（在用户未选择时）跟随系统 */
export function bootTheme(): ThemeState {
  state.value = readTheme()
  applyTheme(state.value)
  followSystem()
  return state.value
}

export interface ThemeApi {
  state: Readonly<ThemeState>
  mode: ComputedRef<ThemeMode>
  accent: ComputedRef<AccentKey>
  isDark: ComputedRef<boolean>
  setMode: (mode: ThemeMode) => void
  setAccent: (accent: AccentKey) => void
  toggleMode: () => void
  reset: () => void
}

/** 组件里用：const { mode, setAccent } = useTheme() */
export function useTheme(): ThemeApi {
  const mode = computed(() => state.value.mode)
  const accent = computed(() => state.value.accent)
  const isDark = computed(() => state.value.mode === 'dark')

  function commit(next: ThemeState): void {
    state.value = next
    userPinned = true
    applyTheme(next)
    saveTheme(next)
  }

  return {
    state: readonly(state) as unknown as Readonly<ThemeState>,
    mode,
    accent,
    isDark,
    setMode: (m: ThemeMode) => commit({ ...state.value, mode: m }),
    setAccent: (a: AccentKey) => commit({ ...state.value, accent: a }),
    toggleMode: () => commit({ ...state.value, mode: state.value.mode === 'dark' ? 'light' : 'dark' }),
    reset: () => {
      userPinned = false
      if (typeof localStorage !== 'undefined') localStorage.removeItem(STORAGE_KEY)
      commit({ mode: systemMode(), accent: 'aurora' })
      userPinned = false
    },
  }
}

/* ────────────────────────── naive-ui 配色同步 ────────────────────────────── */

interface NaivePalette {
  primary: string
  primaryHover: string
  primaryPressed: string
  primarySuppl: string
}

const PALETTE: Record<AccentKey, { dark: NaivePalette; light: NaivePalette }> = {
  aurora: {
    dark: {
      primary: '#38e8ff',
      primaryHover: '#6ff0ff',
      primaryPressed: '#12c8e4',
      primarySuppl: '#8b7cff',
    },
    light: {
      primary: '#0d8fa8',
      primaryHover: '#0aa3bf',
      primaryPressed: '#0a768c',
      primarySuppl: '#5b46d6',
    },
  },
  sunset: {
    dark: {
      primary: '#ffb057',
      primaryHover: '#ffc47e',
      primaryPressed: '#e8953c',
      primarySuppl: '#ff6f91',
    },
    light: {
      primary: '#b45309',
      primaryHover: '#c9600f',
      primaryPressed: '#94440a',
      primarySuppl: '#be1e5a',
    },
  },
  mint: {
    dark: {
      primary: '#4ce6b0',
      primaryHover: '#77eec4',
      primaryPressed: '#31c895',
      primarySuppl: '#35c7e8',
    },
    light: {
      primary: '#0a7a58',
      primaryHover: '#0b8a63',
      primaryPressed: '#08664a',
      primarySuppl: '#0b6f95',
    },
  },
}

/** naive-ui 只能吃 JS 值，这里按当前 mode+accent 给出配套色 */
export function naivePalette(mode: ThemeMode, accent: AccentKey): NaivePalette {
  return PALETTE[accent][mode]
}

/** 供 App.vue 直接读取的只读快照（避免重复解构） */
export function currentTheme(): Readonly<ThemeState> {
  return state.value
}
